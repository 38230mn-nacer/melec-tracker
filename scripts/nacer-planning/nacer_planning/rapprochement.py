"""Rapprochement des transcriptions audio et supports pédagogiques avec les séances du planning officiel.

Lecture seule sur les dossiers fournis. Produit des PROPOSITIONS (couches/rapprochements.json), jamais des
liens validés : « probable » (une seule séance compatible), « ambigu » (plusieurs), « aucun ».
Indices utilisés : date/heure dans le nom de fichier, sinon date de modification ; section et matière citées
dans le nom (« TMELEC_A », « maths ») pour départager.
"""
import datetime, hashlib, pathlib, re
from . import classify as C, paris_tz, store

TRANSCRIPTS = {".txt", ".md", ".vtt", ".srt", ".json", ".docx"}
SUPPORTS = {".pdf", ".docx", ".pptx", ".odt", ".odp", ".md", ".html", ".xlsx", ".ggb", ".py", ".ipynb"}
MARGIN = datetime.timedelta(minutes=20)


def _stamp(name, mtime):
    n = name.replace("_", " ")
    m = re.search(r"(20\d{2})[-. ]?(\d{2})[-. ]?(\d{2})(?:[ T-]*(\d{1,2})[hH:.-]?(\d{2}))?", n)
    if m:
        y, mo, d, h, mi = m.groups()
        try:
            return datetime.datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0)), h is not None
        except ValueError:
            pass
    return datetime.datetime.fromtimestamp(mtime), True


def _file_hash(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def match(events, folder, kind):
    folder = pathlib.Path(folder)
    exts = TRANSCRIPTS if kind == "transcription" else SUPPORTS
    cours = [e for e in events if e["type"] in ("cours", "ccf", "evaluation") and e["statut"] != "annule"]
    out = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        when, has_time = _stamp(p.name, p.stat().st_mtime)
        wl = paris_tz.localize(when)
        same_day = [e for e in cours if e["debut"][:10] == wl.date().isoformat()]
        if has_time:
            cands = [e for e in same_day if datetime.datetime.fromisoformat(e["debut"]) - MARGIN <= wl <= datetime.datetime.fromisoformat(e["fin"]) + MARGIN] or same_day
        else:
            cands = same_day
        nn = C.normalize(p.stem)
        secs, _, _ = C.sections_in(nn)
        mat, _ = C.matiere_in(nn)
        if len(cands) > 1 and (secs or mat):
            narrowed = [e for e in cands if (not secs or e["section"] in secs) and (not mat or e["matiere"] == mat)]
            cands = narrowed or cands
        out.append({"fichier": str(p.relative_to(folder)), "racine": kind, "empreinte": _file_hash(p), "horodatage": wl.isoformat(timespec="minutes"),
                    "confiance": "probable" if len(cands) == 1 else "ambigu" if cands else "aucun",
                    "seances": [{"cle": e["cle"], "debut": e["debut"], "section": e["section"], "matiere": e["matiere"]} for e in cands[:5]]})
    return out


def run(transcriptions=None, supports=None, d=None):
    d = d or store.data_dir()
    doc = store.read_json(d / "planning-officiel.json", {}) or {}
    events = doc.get("evenements", [])
    items = []
    if transcriptions:
        items += match(events, transcriptions, "transcription")
    if supports:
        items += match(events, supports, "support")
    prev = store.read_json(d / "couches" / "rapprochements.json", {}) or {}
    validated = {(i["fichier"], i["racine"]): i for i in prev.get("elements", []) if i.get("valide")}
    for i in items:  # une validation humaine n'est jamais écrasée
        v = validated.get((i["fichier"], i["racine"]))
        if v and v.get("empreinte") == i["empreinte"]:
            i.update(valide=True, seances=v["seances"], confiance="valide")
    res = {"schema": "nacer-os/rapprochements@1", "genere_le": paris_tz.now_paris().isoformat(timespec="minutes"), "producteur": "nacer-planning",
           "dossiers": {k: str(v) for k, v in (("transcriptions", transcriptions), ("supports", supports)) if v}, "elements": items}
    store.write_json(d / "couches" / "rapprochements.json", res)
    return res
