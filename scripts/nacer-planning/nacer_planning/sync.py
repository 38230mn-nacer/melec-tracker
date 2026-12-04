"""Pipeline de synchronisation (lecture seule côté portail) et diagnostic compréhensible."""
import csv, io, os, pathlib, re, time, urllib.error, urllib.parse, urllib.request, datetime
from . import classify as C, ical, paris_tz, secret, store

ENGINE = "nacer-planning/4.0"
MAX_BYTES = 15 * 1024 * 1024
LOCAL = {"localhost", "127.0.0.1", "::1"}

# code: (message pour l'utilisateur, action conseillée, transitoire ?)
DIAG = {
    "CONFIG_ABSENTE": ("Aucun lien de planning n'est configuré.", "Lance INSTALLER_PLANNING.cmd.", False),
    "SECRET_ILLISIBLE": ("Le lien protégé ne peut pas être relu sur ce compte.", "Relance l'assistant d'installation et colle à nouveau le lien.", False),
    "LIEN_INVALIDE": ("Le lien doit commencer par https:// ou webcal://.", "Copie le lien d'abonnement iCal depuis le portail.", False),
    "RESEAU_DNS": ("Le nom du portail n'a pas pu être résolu.", "Vérifie la connexion Internet ; nouvel essai automatique dans 2 h.", True),
    "RESEAU_COUPE": ("La connexion a été coupée (pare-feu, proxy ou réseau filtré).", "Essaie depuis le réseau de l'établissement ou ton réseau habituel ; ne pas contourner un filtrage.", True),
    "PROXY": ("Le proxy du réseau demande une authentification.", "Le réseau impose un proxy : synchronise depuis un réseau autorisé.", False),
    "DELAI": ("Le portail n'a pas répondu à temps.", "Nouvel essai automatique ; si cela persiste, le portail est peut-être en maintenance.", True),
    "ACCES_REFUSE": ("Le portail refuse ce lien (401/403).", "Lien révoqué ou régénéré : récupère le nouveau lien iCal et relance l'assistant.", False),
    "LIEN_INTROUVABLE": ("Le lien n'existe plus (404).", "Récupère le nouveau lien iCal sur le portail et relance l'assistant.", False),
    "PORTAIL_INDISPONIBLE": ("Le portail est indisponible (erreur serveur).", "Rien à faire : nouvel essai automatique dans 2 h.", True),
    "PAS_ICAL": ("La réponse n'est pas un calendrier (page de connexion ?).", "Il faut le lien d'abonnement iCal, pas l'adresse de la page planning.", False),
    "INCOMPLET": ("Le calendrier reçu est incomplet (téléchargement interrompu).", "Le planning précédent est conservé ; nouvel essai automatique.", True),
    "TROP_GROS": ("La réponse dépasse 15 Mo : ce n'est pas un planning.", "Vérifie le lien.", False),
    "CHUTE_ANORMALE": ("Le nouveau planning contient beaucoup moins de cours que le précédent.", "Le planning précédent reste actif. Si c'est normal (fin d'année, changement d'emploi du temps), valide avec « Synchroniser » → « Accepter le nouveau planning ».", False),
    "VERROU": ("Une synchronisation est déjà en cours.", "Attends une minute.", False),
    "CSV_ILLISIBLE": ("Le fichier CSV n'a pas les colonnes attendues.", "Colonnes nécessaires : Date, Heure début (idéalement Heure fin, Matière, Groupe, Salle).", False),
    "INTERNE": ("Erreur inattendue.", "Consulte journal.log dans le dossier du planning.", False),
}


class SyncError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, store.mask(detail)

    @property
    def transient(self):
        return DIAG[self.code][2]


def check_url(url):
    url = (url or "").strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    p = urllib.parse.urlparse(url)
    if p.scheme == "https" or (p.scheme == "http" and p.hostname in LOCAL):
        return url
    raise SyncError("LIEN_INVALIDE")


def download(url, attempts=3, waits=(5, 20, 60)):
    """GET seulement. Réessais pour les erreurs transitoires. Le proxy système de Windows est respecté."""
    url = check_url(url)
    if os.environ.get("NACER_PLANNING_FAST_RETRY"):
        waits = (0, 0, 0)
    last = None
    for i in range(attempts):
        try:
            return _download_once(url)
        except SyncError as e:
            last = e
            if not e.transient or i == attempts - 1:
                raise
            time.sleep(waits[min(i, len(waits) - 1)])
    raise last


def _download_once(url):
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": ENGINE, "Accept": "text/calendar, text/plain;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            expected = r.headers.get("Content-Length")
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise SyncError("ACCES_REFUSE", f"HTTP {e.code}")
        if e.code == 404:
            raise SyncError("LIEN_INTROUVABLE")
        if e.code == 407:
            raise SyncError("PROXY")
        if e.code >= 500:
            raise SyncError("PORTAIL_INDISPONIBLE", f"HTTP {e.code}")
        raise SyncError("ACCES_REFUSE", f"HTTP {e.code}")
    except urllib.error.URLError as e:
        reason = str(e.reason).lower()
        if "name or service" in reason or "getaddrinfo" in reason or "nodename" in reason or "11001" in reason:
            raise SyncError("RESEAU_DNS", reason)
        if "timed out" in reason:
            raise SyncError("DELAI", reason)
        raise SyncError("RESEAU_COUPE", reason)
    except (ConnectionError, TimeoutError) as e:
        raise SyncError("DELAI" if isinstance(e, TimeoutError) else "RESEAU_COUPE", str(e))
    except http_incomplete() as e:
        raise SyncError("INCOMPLET", str(e))
    if len(data) > MAX_BYTES:
        raise SyncError("TROP_GROS")
    if expected and expected.isdigit() and int(expected) != len(data):
        raise SyncError("INCOMPLET", f"{len(data)}/{expected} octets")
    head = data[:512].decode("utf-8", "replace").lstrip("﻿ \r\n\t").upper()
    if not head.startswith("BEGIN:VCALENDAR"):
        raise SyncError("PAS_ICAL", "réponse HTML" if "<HTML" in head or "<!DOCTYPE" in head else "format inconnu")
    return data


def http_incomplete():
    import http.client
    return (http.client.IncompleteRead, http.client.RemoteDisconnected)


# ---------------------------------------------------------------- CSV de secours
def parse_csv(text):
    sample = text[:4096]
    sep = max([";", "\t", ","], key=sample.count)
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=sep))
    if not rows:
        raise SyncError("CSV_ILLISIBLE")
    head = [C.normalize(h) for h in rows[0]]

    def col(*names):
        return next((i for i, h in enumerate(head) if any(h.startswith(n) for n in names)), -1)

    cd, cs, ce = col("date", "jour"), col("heure debut", "debut", "heure"), col("heure fin", "fin")
    ct, cg, cl = col("matiere", "intitule", "cours", "module", "libelle", "activite"), col("groupe", "section", "classe", "formation"), col("salle", "lieu")
    if cd < 0 or cs < 0:
        raise SyncError("CSV_ILLISIBLE", "colonnes Date / Heure début absentes")
    out = []
    for r in rows[1:]:
        try:
            d = r[cd].strip()
            m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d) or re.match(r"(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})", d)
            if not m:
                continue
            y, mo, da = (m.group(1), m.group(2), m.group(3)) if "-" in d[:5] else ((m.group(3) if len(m.group(3)) == 4 else "20" + m.group(3)), m.group(2), m.group(1))

            def at(t):
                tm = re.search(r"(\d{1,2})\s*[h:]\s*(\d{2})?", t or "")
                return paris_tz.localize(datetime.datetime(int(y), int(mo), int(da), int(tm.group(1)), int(tm.group(2) or 0))) if tm else None

            s = at(r[cs])
            e = at(r[ce]) if ce >= 0 else None
            if not s:
                continue
            summary = " - ".join(x for x in (r[ct] if ct >= 0 else "", r[cg] if cg >= 0 else "") if x.strip())
            out.append({"cle": "csv-" + store.sha(f"{s.isoformat()}|{summary}"), "uid": "", "start": s, "end": e if e and e > s else s,
                        "summary": summary, "location": r[cl] if cl >= 0 else "", "description": "", "cancelled": False, "all_day": False})
        except (IndexError, ValueError):
            continue
    if not out:
        raise SyncError("CSV_ILLISIBLE", "aucune ligne exploitable")
    return out


# ---------------------------------------------------------------- traitement
def school_year_window(now=None):
    now = now or paris_tz.now_paris()
    y = now.year if now.month >= 8 else now.year - 1
    return paris_tz.localize(datetime.datetime(y, 8, 1)), paris_tz.localize(datetime.datetime(y + 1, 8, 31, 23, 59))


def build_events(occ, corrections, source):
    evs = []
    for o in occ:
        c = C.classify(o["summary"], o.get("description", ""), o.get("location", ""), corrections)
        evs.append({"cle": o["cle"], "debut": o["start"].isoformat(timespec="minutes"), "fin": o["end"].isoformat(timespec="minutes"),
                    "duree_h": round((o["end"] - o["start"]).total_seconds() / 3600, 2), "intitule": o["summary"], "lieu": o.get("location", ""),
                    "statut": "annule" if o.get("cancelled") else "prevu", "journee": o.get("all_day", False),
                    "section": c["section"], "section_libelle": C.SECTIONS.get(c["section"]), "niveau": C.LEVEL.get(c["section"]),
                    "matiere": c["matiere"], "type": c["type"], "reconnaissance": c["reconnaissance"], "cle_intitule": c["cle_intitule"],
                    "candidats": c["candidats"], "source": source})
    return evs


def diff(old, new, plage):
    """Changements entre deux plannings. « Disparu » seulement dans la période couverte par le nouveau fichier."""
    o, n = {e["cle"]: e for e in old}, {e["cle"]: e for e in new}
    ch = []
    for k, e in n.items():
        p = o.get(k)
        if not p:
            ch.append({"type": "ajoute", "cle": k, "debut": e["debut"], "intitule": e["intitule"]})
        elif e["statut"] == "annule" and p["statut"] != "annule":
            ch.append({"type": "annule", "cle": k, "debut": e["debut"], "intitule": e["intitule"]})
        elif (p["debut"], p["fin"]) != (e["debut"], e["fin"]):
            ch.append({"type": "deplace", "cle": k, "debut": e["debut"], "avant": p["debut"], "intitule": e["intitule"]})
        elif (p["intitule"], p["lieu"]) != (e["intitule"], e["lieu"]):
            ch.append({"type": "modifie", "cle": k, "debut": e["debut"], "intitule": e["intitule"], "avant": p["intitule"] if p["intitule"] != e["intitule"] else p["lieu"]})
    for k, p in o.items():
        if k not in n and plage[0] <= p["debut"] <= plage[1] and p["statut"] != "annule" and p.get("source") == (new[0]["source"] if new else None):
            ch.append({"type": "disparu", "cle": k, "debut": p["debut"], "intitule": p["intitule"]})
    return sorted(ch, key=lambda c: c["debut"])


def decisions_from(events):
    """Une décision par intitulé ambigu (jamais une par créneau)."""
    groups = {}
    for e in events:
        if e["reconnaissance"] != "ambigue" or e["statut"] == "annule":
            continue
        g = groups.setdefault(e["cle_intitule"], {"cle_intitule": e["cle_intitule"], "exemple": e["intitule"], "occurrences": 0, "heures": 0.0,
                                                    "premier": e["debut"], "type": e["type"], "proposition": {"section": e["section"], "matiere": e["matiere"]},
                                                    "candidats": e["candidats"]})
        g["occurrences"] += 1
        g["heures"] = round(g["heures"] + e["duree_h"], 2)
    return sorted(groups.values(), key=lambda g: -g["heures"])


def process(raw, source, d, accept_drop=False, now=None):
    """Lit, développe, classe, compare et publie. Idempotent : même entrée + mêmes corrections → aucune écriture du planning."""
    now = now or paris_tz.now_paris()
    corrections = (store.read_json(d / "corrections.json", {}) or {}).get("corrections", {})
    anomalies = []
    win = school_year_window(now)
    if source == "ical":
        try:
            evs_raw, anomalies = ical.parse(raw.decode("utf-8-sig", "replace"))
        except ical.ICalError as e:
            raise SyncError("INCOMPLET" if "tronqué" in str(e) else "PAS_ICAL", str(e))
        occ = ical.expand(evs_raw, win[0], win[1], anomalies)
    else:
        occ = parse_csv(raw.decode("utf-8-sig", "replace"))
    events = build_events(occ, corrections, source)
    if not events:
        raise SyncError("INCOMPLET", "aucun créneau dans la période scolaire")
    fingerprint = store.sha(raw) + "-" + store.sha(repr(sorted(corrections.items()))) + "-" + C.VERSION
    prev = store.read_json(d / "planning-officiel.json", {}) or {}
    etat = store.read_json(d / "etat.json", {}) or {}
    if prev.get("empreinte") == fingerprint:
        return {"statut": "inchange", "nb": len(events), "changements": []}

    plage = (min(e["debut"] for e in events), max(e["debut"] for e in events))
    old = prev.get("evenements", [])
    nowiso = now.isoformat(timespec="minutes")
    # Garde-fou (abonnement iCal = flux complet) : cours des 60 prochains jours, ancien vs nouveau.
    horizon = (now + datetime.timedelta(days=60)).isoformat(timespec="minutes")
    soon = lambda L: [e for e in L if nowiso <= e["debut"] <= horizon and e["statut"] != "annule" and e.get("source") == source]
    fut_old, fut_new = soon(old), soon(events)
    if source == "ical" and not accept_drop and len(fut_old) >= 10 and len(fut_new) < 0.5 * len(fut_old):
        store.write_atomic(d / "ical" / "suspect.bin", raw)
        raise SyncError("CHUTE_ANORMALE", f"{len(fut_new)} cours à venir au lieu de {len(fut_old)}")

    changes = diff(old, events, plage) if old else []  # premier import : rien n'a « changé »
    if source == "ical":
        store.save_version(d, raw)
    (d / "ical" / "suspect.bin").unlink(missing_ok=True)
    doc = {"schema": store.SCHEMA, "moteur": ENGINE, "genere_le": nowiso, "source": source, "empreinte": fingerprint,
           "plage": {"debut": plage[0], "fin": plage[1]}, "sections": C.SECTIONS, "anomalies_lecture": sorted(set(anomalies))[:50],
           "nb_evenements": len(events), "evenements": events}
    store.write_json(d / "planning-officiel.json", doc)
    hist = store.read_json(d / "changements.json", {"schema": "nacer-os/changements@1", "entrees": []})
    if changes:
        hist["entrees"] = ([dict(c, detecte_le=nowiso) for c in changes] + hist["entrees"])[:400]
        store.write_json(d / "changements.json", hist)
    elif not (d / "changements.json").exists():
        store.write_json(d / "changements.json", hist)
    store.write_json(d / "decisions.json", {"schema": "nacer-os/decisions@1", "genere_le": nowiso, "a_valider": decisions_from(events)})
    return {"statut": "mis_a_jour", "nb": len(events), "changements": changes, "anomalies": anomalies}


def set_etat(d, **kw):
    etat = store.read_json(d / "etat.json", {}) or {}
    etat.update(kw, schema="nacer-os/etat@1")
    store.write_json(d / "etat.json", etat)
    return etat


def due_for_auto(d, now=None):
    """Rattrapage : la tâche se déclenche toutes les 2 h de 6 h 45 à 20 h 45 ; seul le premier succès du jour travaille."""
    now = now or paris_tz.now_paris()
    last = (store.read_json(d / "etat.json", {}) or {}).get("derniere_reussite")
    return not (last and last[:10] == now.date().isoformat())


def run(source="url", path=None, auto=False, accept_drop=False, d=None):
    d = store.ensure_layout(d)
    now = paris_tz.now_paris()
    if auto and not due_for_auto(d, now):
        return {"statut": "deja_fait", "message": "Planning déjà synchronisé aujourd'hui."}
    try:
        with store.Lock(d):
            set_etat(d, derniere_tentative=now.isoformat(timespec="minutes"), etape="telechargement")
            if source == "url":
                url = secret.load()
                if not url:
                    raise SyncError("CONFIG_ABSENTE")
                raw, kind = download(url), "ical"
            elif source == "fichier":
                p = pathlib.Path(path)
                raw = p.read_bytes()
                kind = "ical" if raw.lstrip(b"\xef\xbb\xbf \r\n").upper().startswith(b"BEGIN:VCALENDAR") else "csv"
            elif source == "dernier":
                raw, kind = (d / "ical" / "dernier-valide.ics").read_bytes(), "ical"
            elif source == "suspect":
                raw, kind, accept_drop = (d / "ical" / "suspect.bin").read_bytes(), "ical", True
            set_etat(d, etape="traitement")
            res = process(raw, kind, d, accept_drop=accept_drop, now=now)
            if source == "fichier":
                tgt = d / "import" / "traite" / f"{now:%Y%m%d-%H%M%S}-{pathlib.Path(path).name}"
                if pathlib.Path(path).parent.resolve() == (d / "import").resolve():
                    os.replace(path, tgt)
            set_etat(d, etape="termine", statut="ok", code=None, message=None, action=None,
                     derniere_reussite=now.isoformat(timespec="minutes"), source=kind, nb_evenements=res["nb"],
                     derniers_changements=len(res["changements"]))
            store.log(d, f"OK {res['statut']} : {res['nb']} créneaux, {len(res['changements'])} changement(s), source {kind}")
            return res
    except store.LockBusy:
        return {"statut": "erreur", "code": "VERROU", "message": DIAG["VERROU"][0], "action": DIAG["VERROU"][1]}
    except (SyncError, secret.SecretError, OSError) as e:
        if isinstance(e, secret.SecretError):
            e = SyncError("SECRET_ILLISIBLE", str(e))
        elif isinstance(e, OSError) and not isinstance(e, SyncError):
            e = SyncError("INTERNE", f"{type(e).__name__}: {e}")
        msg, action, _ = DIAG[e.code]
        set_etat(d, etape="echec", statut="erreur", code=e.code, message=msg, action=action, detail=e.detail)
        store.log(d, f"ECHEC {e.code} {e.detail}")
        return {"statut": "erreur", "code": e.code, "message": msg, "action": action, "detail": e.detail}


def import_folder(d=None):
    """Fichiers déposés dans import/ (export iCal ou CSV de secours) : traités par ordre d'arrivée."""
    d = store.ensure_layout(d)
    out = []
    for p in sorted((d / "import").glob("*"), key=lambda x: x.stat().st_mtime):
        if p.is_file() and p.suffix.lower() in (".ics", ".csv", ".txt"):
            out.append((p.name, run("fichier", str(p), d=d)))
    return out
