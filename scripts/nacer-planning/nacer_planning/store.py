"""Source commune locale : emplacements, écritures atomiques, verrou, versions, état, journal masqué."""
import hashlib, json, os, pathlib, re, sys, time, datetime

SCHEMA = "nacer-os/planning-officiel@1"
KEEP_VERSIONS = 8


def data_dir():
    """Dossier partagé par Brief élève, Maths au Cube, NACER OS, DeltaTracker, Second Cerveau."""
    if os.environ.get("NACER_PLANNING_DIR"):
        return pathlib.Path(os.environ["NACER_PLANNING_DIR"])
    return pathlib.Path.home() / "Documents" / "NACER_OS" / "planning"


def config_dir():
    """Configuration privée (lien protégé) : jamais dans le dossier partagé ni dans Git."""
    if os.environ.get("NACER_PLANNING_CONFIG"):
        return pathlib.Path(os.environ["NACER_PLANNING_CONFIG"])
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return pathlib.Path(os.environ["LOCALAPPDATA"]) / "NacerOS" / "planning"
    return pathlib.Path.home() / ".config" / "nacer-os" / "planning"


def ensure_layout(d=None):
    d = d or data_dir()
    for sub in ("", "ical", "import", "import/traite", "couches"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    for leftover in list(d.glob("**/*.part")) + list(d.glob("**/*.tmp")):  # reprise après interruption
        try:
            leftover.unlink()
        except OSError:
            pass
    return d


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()[:16]


def write_atomic(path, data):
    path = pathlib.Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_json(path, obj):
    write_atomic(path, json.dumps(obj, ensure_ascii=False, indent=1))


def read_json(path, default=None):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


class Lock:
    """Verrou de fichier : une seule synchro à la fois ; un verrou de plus de 15 min est périmé (crash)."""
    STALE = 15 * 60

    def __init__(self, d):
        self.path = pathlib.Path(d) / ".verrou"

    def __enter__(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if time.time() - self.path.stat().st_mtime < self.STALE:
                raise LockBusy()
            self.path.unlink(missing_ok=True)
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, f"{os.getpid()} {time.time():.0f}".encode())
        os.close(fd)
        return self

    def __exit__(self, *a):
        self.path.unlink(missing_ok=True)


class LockBusy(Exception):
    pass


_URL = re.compile(r"(https?|webcal)://[^\s\"'<>]+", re.I)


def mask(text):
    """Aucun lien complet ne sort jamais dans un journal ou un message."""
    return _URL.sub(lambda m: m.group(1) + "://" + re.sub(r"^[a-z]+://", "", m.group(0), flags=re.I).split("/")[0] + "/…", str(text))


def log(d, line):
    with open(pathlib.Path(d) / "journal.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {mask(line)}\n")
    p = pathlib.Path(d) / "journal.log"
    if p.stat().st_size > 512 * 1024:  # rotation simple
        lines = p.read_text(encoding="utf-8").splitlines()[-2000:]
        write_atomic(p, "\n".join(lines) + "\n")


def save_version(d, ics_bytes):
    """Garde les 8 dernières versions distinctes ; renvoie le chemin de la version."""
    vdir = pathlib.Path(d) / "ical"
    h = sha(ics_bytes)
    existing = sorted(vdir.glob("planning-*.ics"))
    for p in existing:
        if p.stem.endswith(h):
            return p
    p = vdir / f"planning-{datetime.datetime.now():%Y%m%d-%H%M%S}-{h}.ics"
    write_atomic(p, ics_bytes)
    for old in sorted(vdir.glob("planning-*.ics"))[:-KEEP_VERSIONS]:
        old.unlink()
    write_atomic(vdir / "dernier-valide.ics", ics_bytes)
    return p
