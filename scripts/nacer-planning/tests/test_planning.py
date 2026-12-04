"""Tests du moteur NACER OS planning — données 100 % synthétiques, aucun lien réel.
Lancer :  python -m unittest discover -s scripts/nacer-planning/tests -v
"""
import datetime as dt, http.server, json, os, pathlib, re, socket, sys, tempfile, threading, time, unittest
from xml.etree import ElementTree

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["NACER_PLANNING_FAST_RETRY"] = "1"
os.environ["NACER_PLANNING_NOW"] = "2026-11-30T09:00:00"  # date de référence : tests reproductibles toute l'année
from nacer_planning import classify as C, ical, paris_tz, rapprochement, secret, store, sync, windows  # noqa: E402

SECRET_TOKEN = "0000TEST-SECRET-TOKEN-0000"


def vevent(uid, start, end, summary, extra=""):
    return f"BEGIN:VEVENT\r\nUID:{uid}\r\nDTSTART;TZID=Europe/Paris:{start}\r\nDTEND;TZID=Europe/Paris:{end}\r\nSUMMARY:{summary}\r\n{extra}END:VEVENT\r\n"


def calendar(*events):
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//test//FR\r\n" + "".join(events) + "END:VCALENDAR\r\n").encode()


def weekly_year(year=2026, drop=(), move=None, extra_events=()):
    """Une année scolaire synthétique : 4 séries hebdomadaires + exceptions."""
    evs = [
        vevent("tma", f"{year}0901T080000", f"{year}0901T100000", "MATHEMATIQUES - T MELEC A", f"RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL={year + 1}0630T220000Z\r\n"),
        vevent("tmc", f"{year}0903T100000", f"{year}0903T120000", "Physique-chimie TMELEC C", f"RRULE:FREQ=WEEKLY;BYDAY=TH;UNTIL={year + 1}0630T220000Z\r\n"),
        vevent("bts1", f"{year}0902T133000", f"{year}0902T163000", "Maths BTS 1C", f"RRULE:FREQ=WEEKLY;BYDAY=WE;COUNT=30\r\n"),
        vevent("pma", f"{year}0904T080000", f"{year}0904T100000", "Maths 1ère MELEC A", f"RRULE:FREQ=WEEKLY;BYDAY=FR;UNTIL={year + 1}0630T220000Z\r\n"),
    ]
    for i in range(int(drop[0]) if drop else 0):
        pass
    return calendar(*evs, *extra_events)


class Server:
    """Serveur HTTP local : répond selon self.mode (normal, html, 404, 403, 500, tronque, reset)."""

    def __init__(self):
        self.body, self.mode, self.hits = b"", "normal", 0
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.hits += 1
                m = outer.mode
                if m == "reset":
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                if m in ("404", "403", "500"):
                    self.send_response(int(m)); self.end_headers(); return
                body = b"<!DOCTYPE html><html>Connexion</html>" if m == "html" else outer.body
                self.send_response(200)
                self.send_header("Content-Type", "text/calendar")
                self.send_header("Content-Length", str(len(body) + (500 if m == "tronque" else 0)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # le moteur ne doit JAMAIS écrire côté serveur
                outer.mode = "POST_RECU"
                self.send_response(405); self.end_headers()

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/ical/{SECRET_TOKEN}/"

    def close(self):
        self.httpd.shutdown()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name) / "data"
        os.environ["NACER_PLANNING_DIR"] = str(self.d)
        os.environ["NACER_PLANNING_CONFIG"] = str(pathlib.Path(self.tmp.name) / "cfg")
        self.srv = Server()
        os.environ["NACER_PLANNING_URL"] = self.srv.url

    def tearDown(self):
        self.srv.close()
        self.tmp.cleanup()
        for k in ("NACER_PLANNING_DIR", "NACER_PLANNING_CONFIG", "NACER_PLANNING_URL"):
            os.environ.pop(k, None)


class TestParisTZ(unittest.TestCase):
    def test_dst(self):
        self.assertEqual(paris_tz.localize(dt.datetime(2027, 1, 12, 8)).utcoffset(), dt.timedelta(hours=1))
        self.assertEqual(paris_tz.localize(dt.datetime(2027, 6, 12, 8)).utcoffset(), dt.timedelta(hours=2))
        self.assertEqual(paris_tz.localize(dt.datetime(2027, 3, 28, 2, 30)).isoformat(), "2027-03-28T03:30:00+02:00")  # trou de printemps
        self.assertEqual(paris_tz.localize(dt.datetime(2026, 10, 25, 2, 30)).utcoffset(), dt.timedelta(hours=2))      # heure ambiguë
        self.assertEqual(paris_tz.from_utc(dt.datetime(2026, 12, 1, 7, 0)).isoformat(), "2026-12-01T08:00:00+01:00")


class TestICal(unittest.TestCase):
    W = (paris_tz.localize(dt.datetime(2026, 8, 1)), paris_tz.localize(dt.datetime(2027, 8, 31)))

    def ev(self, *events):
        evs, an = ical.parse(calendar(*events).decode())
        return ical.expand(evs, *self.W, an), an

    def test_weekly_keeps_local_hour_across_dst(self):
        occ, _ = self.ev(vevent("s", "20261020T080000", "20261020T100000", "Maths TMELEC A", "RRULE:FREQ=WEEKLY;COUNT=3\r\n"))
        self.assertEqual([o["start"].isoformat() for o in occ], ["2026-10-20T08:00:00+02:00", "2026-10-27T08:00:00+01:00", "2026-11-03T08:00:00+01:00"])

    def test_byday_interval_until_exdate_override(self):
        extra = "RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,TH;UNTIL=20261201T230000Z\r\nEXDATE;TZID=Europe/Paris:20261116T080000\r\n"
        moved = "BEGIN:VEVENT\r\nUID:s\r\nRECURRENCE-ID;TZID=Europe/Paris:20261119T080000\r\nDTSTART;TZID=Europe/Paris:20261120T140000\r\nDTEND;TZID=Europe/Paris:20261120T160000\r\nSUMMARY:Maths TMELEC A (déplacé)\r\nEND:VEVENT\r\n"
        cancelled = "BEGIN:VEVENT\r\nUID:s\r\nRECURRENCE-ID;TZID=Europe/Paris:20261130T080000\r\nDTSTART;TZID=Europe/Paris:20261130T080000\r\nDTEND;TZID=Europe/Paris:20261130T100000\r\nSUMMARY:Maths TMELEC A\r\nSTATUS:CANCELLED\r\nEND:VEVENT\r\n"
        occ, _ = self.ev(vevent("s", "20261102T080000", "20261102T100000", "Maths TMELEC A", extra), moved, cancelled)
        got = [(o["start"].strftime("%d/%m %H:%M"), o["cancelled"]) for o in occ]
        self.assertEqual(got, [("02/11 08:00", False), ("05/11 08:00", False), ("20/11 14:00", False), ("30/11 08:00", True)])
        self.assertTrue(all(o["cle"].startswith("s@") for o in occ))
        self.assertEqual(occ[2]["cle"], "s@20261119T0800")  # la clé garde le créneau d'origine → « déplacé », pas « nouveau »

    def test_folding_escapes_utc_allday_alarm_aliases(self):
        txt = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:a\r\nDTSTART:20261201T070000Z\r\nDTEND:20261201T090000Z\r\nSUMMARY:CCF Maths\\, T MELEC A (situation n°\r\n 1)\r\n"
               "BEGIN:VALARM\r\nTRIGGER:-PT10M\r\nSUMMARY:rappel\r\nEND:VALARM\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nUID:b\r\nDTSTART;VALUE=DATE:20261215\r\nSUMMARY:Journée pédagogique\r\nEND:VEVENT\r\n"
               "BEGIN:VEVENT\r\nUID:c\r\nDTSTART;TZID=Romance Standard Time:20270615T080000\r\nDURATION:PT1H30M\r\nSUMMARY:x\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        evs, an = ical.parse(txt)
        occ = ical.expand(evs, *self.W, an)
        a = next(o for o in occ if o["uid"] == "a")
        self.assertEqual(a["summary"], "CCF Maths, T MELEC A (situation n°1)")
        self.assertEqual(a["start"].isoformat(), "2026-12-01T08:00:00+01:00")
        b = next(o for o in occ if o["uid"] == "b")
        self.assertTrue(b["all_day"]) and self.assertEqual(b["end"] - b["start"], dt.timedelta(days=1))
        c = next(o for o in occ if o["uid"] == "c")
        self.assertEqual((c["start"].isoformat(), c["end"] - c["start"]), ("2027-06-15T08:00:00+02:00", dt.timedelta(minutes=90)))
        self.assertEqual(an, [])

    def test_truncated_and_unsupported(self):
        with self.assertRaises(ical.ICalError):
            ical.parse("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:a\r\n")
        with self.assertRaises(ical.ICalError):
            ical.parse("<html>Connexion</html>")
        evs, an = ical.parse(calendar(vevent("m", "20261201T080000", "20261201T090000", "x", "RRULE:FREQ=MONTHLY;COUNT=5\r\n")).decode())
        occ = ical.expand(evs, *self.W, an)
        self.assertEqual(len(occ), 1)
        self.assertTrue(any("MONTHLY" in x for x in an))


class TestClassify(unittest.TestCase):
    SURE = {
        "MATHEMATIQUES - T MELEC A": ("TMELEC-A", "maths", "cours"), "Maths TMELEC-C": ("TMELEC-C", "maths", "cours"),
        "Tle Melec C - Physique-Chimie": ("TMELEC-C", "sciences-physiques", "cours"), "Sciences physiques 1ère MELEC A": ("1MELEC-A", "sciences-physiques", "cours"),
        "1MELECC Maths": ("1MELEC-C", "maths", "cours"), "PREMIERE BAC PRO MELEC C - MATHS": ("1MELEC-C", "maths", "cours"),
        "BTS 1C Mathématiques": ("BTS-1C", "maths", "cours"), "Maths BTS1 C": ("BTS-1C", "maths", "cours"), "BTS ELT 2C - maths": ("BTS-2C", "maths", "cours"),
        "Mathématiques BTS Electrotechnique 2 C": ("BTS-2C", "maths", "cours"), "CCF Mathématiques - T MELEC A": ("TMELEC-A", "maths", "ccf"),
        "Évaluation Physique TMELEC C": ("TMELEC-C", "sciences-physiques", "evaluation"), "M.E.L.E.C. Terminale A Mathématiques": ("TMELEC-A", "maths", "cours"),
        "Conseil de classe TMELEC A": ("TMELEC-A", None, "reunion"), "Réunion pédagogique": (None, None, "reunion"), "BTS 2 C SPC": ("BTS-2C", "sciences-physiques", "cours"),
    }
    AMBIGU = ["Maths 1 MELEC à la salle B12", "Maths TMELEC", "Maths TMELEC A et C", "Sciences TMELEC A", "Maths-Sciences TMELEC A", "Maths BTS 1", "Maths 2nde MELEC A"]

    def test_sure(self):
        for s, exp in self.SURE.items():
            r = C.classify(s)
            with self.subTest(s=s):
                self.assertEqual((r["section"], r["matiere"], r["type"]), exp)
                self.assertEqual(r["reconnaissance"], "sure")

    def test_never_invents(self):
        for s in self.AMBIGU:
            r = C.classify(s)
            with self.subTest(s=s):
                self.assertEqual(r["reconnaissance"], "ambigue")
                self.assertTrue(r["candidats"])
                self.assertTrue(r["section"] is None or r["matiere"] is None)

    def test_corrections_memorised_and_ignore(self):
        key = C.normalize("Maths TMELEC")
        r = C.classify("Maths  T.MELEC", corrections={key: {"section": "TMELEC-C", "matiere": "maths"}})
        self.assertEqual((r["section"], r["reconnaissance"]), ("TMELEC-C", "corrigee"))
        r = C.classify("Surveillance examen", corrections={C.normalize("Surveillance examen"): {"ignorer": True}})
        self.assertEqual((r["section"], r["type"]), (None, "autre"))

    def test_group_in_location(self):
        r = C.classify("Mathématiques", location="Salle B12 - TMELEC A")
        self.assertEqual((r["section"], r["reconnaissance"]), ("TMELEC-A", "sure"))


class TestSync(Base):
    def files_mtime(self):
        return (self.d / "planning-officiel.json").stat().st_mtime_ns

    def test_full_cycle(self):
        self.srv.body = weekly_year()
        r = sync.run(d=self.d)
        self.assertEqual(r["statut"], "mis_a_jour", r)
        doc = json.loads((self.d / "planning-officiel.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], store.SCHEMA)
        secs = {e["section"] for e in doc["evenements"]}
        self.assertEqual(secs, {"TMELEC-A", "TMELEC-C", "BTS-1C", "1MELEC-A"})
        self.assertEqual(sum(1 for e in doc["evenements"] if e["section"] == "BTS-1C"), 30)
        # idempotence : même calendrier → aucune réécriture
        m = self.files_mtime()
        time.sleep(0.01)
        self.assertEqual(sync.run(d=self.d)["statut"], "inchange")
        self.assertEqual(self.files_mtime(), m)
        etat = json.loads((self.d / "etat.json").read_text(encoding="utf-8"))
        self.assertEqual((etat["statut"], etat["etape"]), ("ok", "termine"))
        self.assertNotEqual(self.srv.mode, "POST_RECU")

    def test_changes_detected(self):
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        moved = "BEGIN:VEVENT\r\nUID:tma\r\nRECURRENCE-ID;TZID=Europe/Paris:20261208T080000\r\nDTSTART;TZID=Europe/Paris:20261209T100000\r\nDTEND;TZID=Europe/Paris:20261209T120000\r\nSUMMARY:MATHEMATIQUES - T MELEC A\r\nEND:VEVENT\r\n"
        canc = "BEGIN:VEVENT\r\nUID:tmc\r\nRECURRENCE-ID;TZID=Europe/Paris:20261210T100000\r\nDTSTART;TZID=Europe/Paris:20261210T100000\r\nDTEND;TZID=Europe/Paris:20261210T120000\r\nSUMMARY:Physique-chimie TMELEC C\r\nSTATUS:CANCELLED\r\nEND:VEVENT\r\n"
        new = vevent("ccf1", "20270316T080000", "20270316T100000", "CCF Maths TMELEC A")
        self.srv.body = weekly_year(extra_events=(moved, canc, new))
        r = sync.run(d=self.d)
        kinds = sorted(c["type"] for c in r["changements"])
        self.assertEqual(kinds, ["ajoute", "annule", "deplace"], r["changements"])
        hist = json.loads((self.d / "changements.json").read_text(encoding="utf-8"))
        self.assertEqual(len(hist["entrees"]), 3)

    def test_failures_keep_last_valid(self):
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        ref = (self.d / "planning-officiel.json").read_bytes()
        for mode, code in (("tronque", "INCOMPLET"), ("html", "PAS_ICAL"), ("404", "LIEN_INTROUVABLE"), ("403", "ACCES_REFUSE"), ("500", "PORTAIL_INDISPONIBLE"), ("reset", "RESEAU_COUPE")):
            self.srv.mode, self.srv.hits = mode, 0
            r = sync.run(d=self.d)
            with self.subTest(mode=mode):
                self.assertEqual(r["code"], code, r)
                self.assertEqual((self.d / "planning-officiel.json").read_bytes(), ref)  # dernier planning valide conservé
                self.assertEqual(self.srv.hits, 3 if sync.DIAG[code][2] else 1)          # réessais seulement si transitoire
                etat = json.loads((self.d / "etat.json").read_text(encoding="utf-8"))
                self.assertEqual(etat["code"], code)
                self.assertTrue(etat["action"])

    def test_body_truncated_without_end(self):
        self.srv.body = weekly_year()[:-30]
        r = sync.run(d=self.d)
        self.assertEqual(r["code"], "INCOMPLET")
        self.assertFalse((self.d / "planning-officiel.json").exists())

    def test_abnormal_drop_then_accept(self):
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        self.srv.body = calendar(vevent("x", "20261215T080000", "20261215T090000", "Maths TMELEC A"))
        r = sync.run(d=self.d)
        self.assertEqual(r["code"], "CHUTE_ANORMALE")
        self.assertGreater(json.loads((self.d / "planning-officiel.json").read_text(encoding="utf-8"))["nb_evenements"], 100)
        r = sync.run("suspect", d=self.d)
        self.assertEqual(r["statut"], "mis_a_jour")
        self.assertEqual(json.loads((self.d / "planning-officiel.json").read_text(encoding="utf-8"))["nb_evenements"], 1)

    def test_versions_capped_and_lock(self):
        for i in range(11):
            self.srv.body = weekly_year(extra_events=(vevent(f"e{i}", "20270101T080000", "20270101T090000", "Maths TMELEC A"),))
            sync.run(d=self.d, accept_drop=True)
        self.assertEqual(len(list((self.d / "ical").glob("planning-*.ics"))), store.KEEP_VERSIONS)
        (self.d / ".verrou").write_text("1")
        self.assertEqual(sync.run(d=self.d)["code"], "VERROU")
        os.utime(self.d / ".verrou", (time.time() - 3600, time.time() - 3600))  # verrou périmé (crash) → ignoré
        self.assertNotEqual(sync.run(d=self.d)["statut"], "erreur")

    def test_auto_catch_up_and_resume(self):
        self.srv.mode = "500"
        self.assertEqual(sync.run(auto=True, d=self.d)["statut"], "erreur")      # 6 h 45 : échec
        (self.d / "ical" / "x.part").write_bytes(b"partiel")                      # interruption simulée
        self.srv.mode, self.srv.body = "normal", weekly_year()
        self.assertEqual(sync.run(auto=True, d=self.d)["statut"], "mis_a_jour")   # 8 h 45 : rattrapage
        self.assertFalse((self.d / "ical" / "x.part").exists())
        hits = self.srv.hits
        self.assertEqual(sync.run(auto=True, d=self.d)["statut"], "deja_fait")    # 10 h 45 : rien à faire
        self.assertEqual(self.srv.hits, hits)

    def test_csv_fallback_from_import_folder(self):
        store.ensure_layout(self.d)
        rows = ["Date;Heure début;Heure fin;Matière;Groupe;Salle"] + [f"{d:%d}/{d:%m}/{d:%Y};8h00;10h00;Mathématiques;BTS 2C;A3" for d in (dt.date(2026, 12, 1) + dt.timedelta(weeks=i) for i in range(5))]
        (self.d / "import" / "secours.csv").write_text("\n".join(rows), encoding="utf-8")
        res = sync.import_folder(self.d)
        self.assertEqual(res[0][1]["statut"], "mis_a_jour")
        doc = json.loads((self.d / "planning-officiel.json").read_text(encoding="utf-8"))
        self.assertEqual({(e["section"], e["matiere"], e["source"]) for e in doc["evenements"]}, {("BTS-2C", "maths", "csv")})
        self.assertFalse((self.d / "import" / "secours.csv").exists())
        self.assertEqual(len(list((self.d / "import" / "traite").iterdir())), 1)

    def test_decisions_once_per_title_and_corrections(self):
        self.srv.body = calendar(vevent("amb", "20261201T080000", "20261201T100000", "Maths TMELEC", "RRULE:FREQ=WEEKLY;COUNT=10\r\n"))
        sync.run(d=self.d)
        dec = json.loads((self.d / "decisions.json").read_text(encoding="utf-8"))["a_valider"]
        self.assertEqual(len(dec), 1)
        self.assertEqual((dec[0]["occurrences"], dec[0]["candidats"]["section"]), (10, ["TMELEC-A", "TMELEC-C"]))
        store.write_json(self.d / "corrections.json", {"corrections": {dec[0]["cle_intitule"]: {"section": "TMELEC-C", "matiere": "maths"}}})
        self.assertEqual(sync.run("dernier", d=self.d)["statut"], "mis_a_jour")
        doc = json.loads((self.d / "planning-officiel.json").read_text(encoding="utf-8"))
        self.assertEqual({e["section"] for e in doc["evenements"]}, {"TMELEC-C"})
        self.assertEqual(json.loads((self.d / "decisions.json").read_text(encoding="utf-8"))["a_valider"], [])

    def test_no_secret_in_any_output(self):
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        self.srv.mode = "404"
        sync.run(d=self.d)
        for p in self.d.rglob("*"):
            if p.is_file():
                self.assertNotIn(SECRET_TOKEN, p.read_bytes().decode("utf-8", "ignore"), p)
        self.assertNotIn(SECRET_TOKEN, store.mask(f"erreur sur {self.srv.url} : 404"))


class TestSecretAndWindows(Base):
    def test_secret_roundtrip(self):
        os.environ.pop("NACER_PLANNING_URL")
        secret.save("https://exemple.invalid/ical/" + SECRET_TOKEN)
        self.assertTrue(secret.load().endswith(SECRET_TOKEN))
        if sys.platform != "win32":
            self.assertEqual(oct(secret.path().stat().st_mode & 0o777), "0o600")
        secret.delete()
        self.assertIsNone(secret.load())

    def test_task_xml(self):
        x = windows.task_xml("06:45", user="PC\\prof", python="C:\\Python\\pythonw.exe", script="C:\\nacer\\planning.py")
        root = ElementTree.fromstring(x.split("?>", 1)[1])
        ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
        self.assertTrue(root.find(".//t:StartBoundary", ns).text.endswith("T06:45:00"))
        self.assertEqual(root.find(".//t:StartWhenAvailable", ns).text, "true")
        self.assertEqual(root.find(".//t:Repetition/t:Interval", ns).text, "PT2H")
        self.assertEqual(root.find(".//t:RunLevel", ns).text, "LeastPrivilege")
        self.assertIn("auto", root.find(".//t:Arguments", ns).text)

    def test_windows_functions_degrade_gracefully(self):
        if sys.platform == "win32":
            self.skipTest("hors Windows uniquement")
        for f in (windows.install_task, windows.install_protocol, windows.install_shortcut):
            ok, msg = f()
            self.assertFalse(ok)
            self.assertTrue(msg)


class TestRapprochement(Base):
    def test_match(self):
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        tr = pathlib.Path(self.tmp.name) / "audio"
        sup = pathlib.Path(self.tmp.name) / "supports"
        tr.mkdir(); sup.mkdir()
        (tr / "2026-12-01 08h15 cours.txt").write_text("transcription synthétique")   # mardi 8 h : TMELEC A maths
        (tr / "2026-12-02_seance.md").write_text("x")                                  # mercredi, sans heure : BTS 1C seul ce jour
        (tr / "2026-12-05 note.txt").write_text("x")                                   # samedi : aucun cours
        (sup / "2026-12-03 TMELEC C physique.pdf").write_bytes(b"%PDF-1.4 test")
        r = rapprochement.run(tr, sup, d=self.d)
        by = {i["fichier"]: i for i in r["elements"]}
        self.assertEqual(by["2026-12-01 08h15 cours.txt"]["confiance"], "probable")
        self.assertEqual(by["2026-12-01 08h15 cours.txt"]["seances"][0]["section"], "TMELEC-A")
        self.assertEqual(by["2026-12-02_seance.md"]["seances"][0]["section"], "BTS-1C")
        self.assertEqual(by["2026-12-05 note.txt"]["confiance"], "aucun")
        self.assertEqual(by["2026-12-03 TMELEC C physique.pdf"]["seances"][0]["section"], "TMELEC-C")
        # une validation humaine survit à un nouveau passage
        doc = json.loads((self.d / "couches" / "rapprochements.json").read_text(encoding="utf-8"))
        doc["elements"][0]["valide"] = True
        store.write_json(self.d / "couches" / "rapprochements.json", doc)
        r2 = rapprochement.run(tr, sup, d=self.d)
        self.assertEqual(r2["elements"][0]["confiance"], "valide")


class TestSchemas(Base):
    """Les fichiers produits respectent schemas/nacer-os.schema.json (validateur minimal, sans dépendance)."""
    SCHEMA = json.loads((ROOT.parents[1] / "schemas" / "nacer-os.schema.json").read_text(encoding="utf-8"))

    def check(self, v, sch, where="$"):
        if "$ref" in sch:
            return self.check(v, self.SCHEMA["$defs"][sch["$ref"].split("/")[-1]], where)
        for sub in sch.get("allOf", []):
            self.check(v, sub, where)
        if "const" in sch:
            self.assertEqual(v, sch["const"], where)
        if "enum" in sch:
            self.assertIn(v, sch["enum"], where)
        if "pattern" in sch and isinstance(v, str):
            self.assertRegex(v, sch["pattern"], where)
        types = sch.get("type")
        if types:
            py = {"string": str, "number": (int, float), "array": list, "object": dict, "boolean": bool, "null": type(None)}
            self.assertIsInstance(v, tuple(t for k in ([types] if isinstance(types, str) else types) for t in (py[k] if isinstance(py[k], tuple) else (py[k],))), where)
        if isinstance(v, dict):
            for k in sch.get("required", []):
                self.assertIn(k, v, f"{where}.{k} manquant")
            for k, sub in sch.get("properties", {}).items():
                if k in v:
                    self.check(v[k], sub, f"{where}.{k}")
            if isinstance(sch.get("additionalProperties"), dict):
                for k, x in v.items():
                    self.check(x, sch["additionalProperties"], f"{where}.{k}")
        if isinstance(v, list) and "items" in sch:
            for i, x in enumerate(v[:200]):
                self.check(x, sch["items"], f"{where}[{i}]")

    def test_engine_outputs(self):
        self.srv.body = weekly_year(extra_events=(vevent("amb", "20261201T140000", "20261201T160000", "Maths TMELEC"),))
        sync.run(d=self.d)
        self.srv.body = weekly_year()
        sync.run(d=self.d)
        store.write_json(self.d / "corrections.json", {"corrections": {"maths t melec": {"section": "TMELEC-C", "matiere": "maths", "type": "cours"}}})
        tr = pathlib.Path(self.tmp.name) / "a"; tr.mkdir(); (tr / "2026-12-01 08h00.txt").write_text("x")
        rapprochement.run(tr, None, d=self.d)
        for name, df in (("planning-officiel.json", "planning-officiel"), ("etat.json", "etat"), ("changements.json", "changements"),
                         ("decisions.json", "decisions"), ("corrections.json", "corrections"), ("couches/rapprochements.json", "rapprochements")):
            with self.subTest(fichier=name):
                self.check(json.loads((self.d / name).read_text(encoding="utf-8")), self.SCHEMA["$defs"][df], name)


class TestPrivacy(unittest.TestCase):
    def test_repository_has_no_private_link(self):
        repo = ROOT.parents[1]
        rx = re.compile(r"/ical/[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}", re.I)
        for p in repo.rglob("*"):
            if ".git" in p.parts or not p.is_file() or p.suffix.lower() not in {".py", ".js", ".html", ".md", ".json", ".cmd", ".ps1", ".txt", ".ics", ".csv"}:
                continue
            self.assertIsNone(rx.search(p.read_text(encoding="utf-8", errors="ignore")), p)


if __name__ == "__main__":
    unittest.main()
