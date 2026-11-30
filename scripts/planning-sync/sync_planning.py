#!/usr/bin/env python3
"""sync_planning.py — télécharge le lien d'abonnement iCal de TON planning dans un dossier local.

Lecture seule : une seule requête GET vers le lien iCal fourni par le portail. Aucun identifiant,
aucune connexion au compte, aucune écriture côté serveur. Brief élève relit ensuite ce dossier.

  python sync_planning.py --setup     # une fois : colle le lien iCal (non affiché) et choisis le dossier
  python sync_planning.py             # télécharge ; ne crée un fichier que si le planning a changé
  python sync_planning.py --status    # affiche la configuration (lien masqué) et la dernière synchro
  python sync_planning.py --intitules # liste les intitulés de cours trouvés (pour régler la reconnaissance des sections)

Le lien peut aussi venir de la variable d'environnement BRIEF_PLANNING_URL.
Bibliothèque standard uniquement. Python 3.8+.
"""
import argparse, datetime, getpass, hashlib, json, os, pathlib, sys, urllib.error, urllib.parse, urllib.request

CONF = pathlib.Path.home() / ".brief-eleve" / "planning.json"
DEFAULT_DIR = pathlib.Path.home() / "Documents" / "BriefEleve" / "planning"
MAX_BYTES = 10 * 1024 * 1024
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def die(msg, code=2):
    print("ERREUR :", msg, file=sys.stderr)
    sys.exit(code)


def check_url(url):
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    p = urllib.parse.urlparse(url)
    if p.scheme == "https" or (p.scheme == "http" and p.hostname in LOCAL_HOSTS):
        return url
    die("le lien doit commencer par https:// (ou webcal://).", 1)


def masked(url):
    p = urllib.parse.urlparse(url)
    return f"{p.scheme}://{p.hostname}/…  (reste du lien masqué)"


def load_conf():
    conf = json.loads(CONF.read_text(encoding="utf-8")) if CONF.exists() else {}
    env = os.environ.get("BRIEF_PLANNING_URL")
    if env:
        conf["url"] = env
    conf.setdefault("dir", str(DEFAULT_DIR))
    conf.setdefault("keep", 8)
    return conf


def setup():
    print("Colle le lien d'abonnement iCal de ton planning (il ne s'affiche pas), puis Entrée.")
    url = check_url(getpass.getpass("Lien iCal : "))
    d = input(f"Dossier de destination [{DEFAULT_DIR}] : ").strip() or str(DEFAULT_DIR)
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps({"url": url, "dir": d, "keep": 8}, indent=2), encoding="utf-8")
    try:
        os.chmod(CONF, 0o600)  # lisible par toi seul (effet complet sous Linux/macOS ; profil utilisateur sous Windows)
    except OSError:
        pass
    print("Configuration enregistrée dans", CONF)
    print("Lien :", masked(url))


def fetch(url):
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "BriefEleve-planning-sync/1.0", "Accept": "text/calendar, text/plain;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        die(f"le serveur a répondu {e.code}. Lien expiré ou révoqué ? Régénère-le sur le portail puis relance --setup.")
    except urllib.error.URLError as e:
        die(f"connexion impossible ({e.reason}). Réseau, proxy ou VPN de l'établissement ?")
    if len(data) > MAX_BYTES:
        die("réponse trop volumineuse (> 10 Mo) : ce n'est pas un planning.")
    text = data.decode("utf-8", errors="replace")
    if "BEGIN:VCALENDAR" not in text:
        die("la réponse n'est pas un calendrier iCal (page de connexion ?). Ce lien exige d'être connecté : "
            "il faut le lien d'abonnement iCal, pas l'adresse de la page planning.")
    return text


def write_atomic(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def log(folder, line):
    with open(folder / "sync.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} {line}\n")


def sync(conf):
    if not conf.get("url"):
        die("aucun lien configuré : lance d'abord  python sync_planning.py --setup", 1)
    url, folder = check_url(conf["url"]), pathlib.Path(conf["dir"]).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    text = fetch(url)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    latest = folder / "planning-latest.ics"
    n = text.count("BEGIN:VEVENT")
    if latest.exists() and hashlib.sha256(latest.read_bytes()).hexdigest()[:16] == digest:  # octets : préserve les \r\n iCal
        log(folder, f"inchangé ({n} créneaux)")
        print(f"Planning inchangé ({n} créneaux).")
        return 0
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    write_atomic(folder / f"planning-{stamp}.ics", text)
    write_atomic(latest, text)
    versions = sorted(p for p in folder.glob("planning-20*.ics"))
    for old in versions[: max(0, len(versions) - int(conf["keep"]))]:
        old.unlink()
    log(folder, f"mis à jour ({n} créneaux) depuis {urllib.parse.urlparse(url).hostname}")
    print(f"Planning mis à jour : {n} créneaux → {latest}")
    return 0


def intitules(conf):
    """Intitulés distincts (SUMMARY) avec leur nombre et leurs heures : pour créer les règles de sections dans Brief élève."""
    f = pathlib.Path(conf["dir"]).expanduser() / "planning-latest.ics"
    if not f.exists():
        die("aucun planning téléchargé : lance d'abord la synchro.", 1)
    text = f.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
    text = text.replace("\n ", "").replace("\n\t", "")  # lignes iCal repliées
    stats, cur = {}, {}
    for line in text.split("\n"):
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line.startswith("SUMMARY"):
            cur["s"] = line.split(":", 1)[1].replace("\\,", ",").replace("\\;", ";").strip()
        elif line.startswith(("DTSTART", "DTEND")):
            cur[line[:5] == "DTSTA" and "a" or "b"] = line.split(":", 1)[1].strip()
        elif line == "END:VEVENT":
            k = cur.get("s", "(sans titre)"); n, h = stats.get(k, (0, 0.0))
            try:
                fmt = "%Y%m%dT%H%M%S"
                dur = (datetime.datetime.strptime(cur["b"][:15], fmt) - datetime.datetime.strptime(cur["a"][:15], fmt)).total_seconds() / 3600
            except (KeyError, ValueError):
                dur = 0.0
            stats[k] = (n + 1, h + dur)
    for k, (n, h) in sorted(stats.items(), key=lambda x: -x[1][1]):
        print(f"{n:4d} créneaux  {h:6.1f} h   {k}")
    print(f"{len(stats)} intitulés distincts.")
    return 0


def status(conf):
    print("Configuration :", CONF if CONF.exists() else "(aucune)")
    print("Lien :", masked(check_url(conf["url"])) if conf.get("url") else "(non configuré)")
    print("Dossier :", conf["dir"])
    lg = pathlib.Path(conf["dir"]).expanduser() / "sync.log"
    if lg.exists():
        print("Dernière synchro :", lg.read_text(encoding="utf-8").strip().splitlines()[-1])
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Synchronise le lien iCal du planning vers un dossier local (lecture seule).")
    ap.add_argument("--setup", action="store_true", help="configurer le lien iCal et le dossier")
    ap.add_argument("--status", action="store_true", help="afficher la configuration")
    ap.add_argument("--intitules", action="store_true", help="lister les intitulés de cours du dernier planning")
    a = ap.parse_args()
    if a.setup:
        setup(); sys.exit(0)
    c = load_conf()
    sys.exit(status(c) if a.status else intitules(c) if a.intitules else sync(c))
