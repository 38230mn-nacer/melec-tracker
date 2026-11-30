"""Reconnaissance des créneaux : section, matière, type. Principe : ne jamais inventer.

- « sure »      : section ET matière déterminées sans ambiguïté (ou non requises pour une réunion) ;
- « corrigee »  : décision mémorisée de l'utilisateur (corrections.json) ;
- « ambigue »   : plusieurs possibilités, ou groupe A/C absent → décision demandée (une seule fois par intitulé) ;
- « inconnue »  : rien de reconnaissable (réunion générale, autre activité) → pas de décision demandée.
"""
import re
import unicodedata

SECTIONS = {
    "BTS-1C": "BTS 1C", "BTS-2C": "BTS 2C",
    "1MELEC-A": "Première MELEC A", "1MELEC-C": "Première MELEC C",
    "TMELEC-A": "Terminale MELEC A", "TMELEC-C": "Terminale MELEC C",
}
LEVEL = {"BTS-1C": "BTS1", "BTS-2C": "BTS2", "1MELEC-A": "1MELEC", "1MELEC-C": "1MELEC", "TMELEC-A": "TMELEC", "TMELEC-C": "TMELEC"}
MATIERES = {"maths": "Mathématiques", "sciences-physiques": "Sciences physiques"}
TYPES = ("cours", "ccf", "evaluation", "reunion", "autre")
VERSION = "classify-1"

# Mot qui suit « a »/« c » et prouve que ce n'est pas un groupe (« à la salle », « c'est »)
_NOT_GROUP = r"(?!\s+(?:la|le|les|l|un|une|partir|distance|domicile|rendre|faire|est|etait|sera|venir|voir|reprendre)\b)"
_G = r"(?:\s*([ac])\b" + _NOT_GROUP + r"(?:\s*(?:et|ou|\+)?\s*([ac])\b" + _NOT_GROUP + r")?)?"  # « A », « A et C », « A C »


def normalize(text):
    """Minuscules, sans accents, ponctuation → espaces, variantes d'écriture unifiées."""
    s = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[’'`´]", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\bm e l e c\b", "melec", s)
    s = re.sub(r"\b(?:metiers? de l electricite(?: et de ses environnements connectes)?)\b", "melec", s)
    s = re.sub(r"\belectrotechnique\b", "elt", s)
    s = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", s)          # bts1c -> bts 1 c
    s = re.sub(r"\bt(?=melec)", "t ", s)                                # tmelec -> t melec
    s = re.sub(r"\b(premiere|1 ere|1 re|1 er|1ere|1re)\b", "1", s)
    s = re.sub(r"\b(deuxieme|2 eme|2 e|2eme|2nde|seconde)\b", "2", s)
    s = re.sub(r"\b(terminale|term|tle|tale)\b", "t", s)
    s = re.sub(r"\b(mathematiques?|maths?)\b", "maths", s)
    s = re.sub(r"(?<=melec)(?=[ac]\b)", " ", s)                          # meleca -> melec a
    s = re.sub(r"\bmelec\s*([ac])\b", r"melec \1", s)
    return re.sub(r"\s+", " ", s).strip()


_PATTERNS = [
    ("MELEC", re.compile(r"\b([12t])\s+(?:bac\s+pro\s+)?melec" + _G)),
    ("MELEC", re.compile(r"\bmelec\s+([12t])" + _G)),
    ("MELEC", re.compile(r"\bbac\s+pro\s+melec\s+([12t])" + _G)),
    ("BTS", re.compile(r"\bbts\s+(?:elt\s+)?([12])" + _G)),
    ("BTS", re.compile(r"\belt\s+([12])" + _G)),
    ("BTS", re.compile(r"\b([12])\s+bts(?:\s+elt)?" + _G)),
]


def _code(form, year, grp):
    if form == "BTS":
        return f"BTS-{year}{grp.upper()}" if grp else None
    if year == "2":
        return None
    return f"{year.upper()}MELEC-{grp.upper()}" if grp else None


def sections_in(norm):
    """(sûres, candidates) : sûres = codes complets trouvés ; candidates = codes possibles si le groupe manque."""
    sure, cand, found_any = set(), set(), False
    for form, rx in _PATTERNS:
        for m in rx.finditer(norm):
            found_any = True
            year, grp, grp2 = m.group(1), m.group(2), m.group(3)
            if grp:
                for g in filter(None, (grp, grp2)):  # deux groupes cités → deux codes → ambigu, jamais un seul choisi
                    c = _code(form, year, g)
                    if c in SECTIONS:
                        sure.add(c)
            else:
                for g in "ac":
                    c = _code(form, year, g)
                    if c in SECTIONS:
                        cand.add(c)
    return sure, (cand - sure) if not sure else set(), found_any


def matiere_in(norm):
    maths = bool(re.search(r"\bmaths\b", norm))
    pc = bool(re.search(r"\b(physique|physiques|chimie|spc|pc|sciences? physiques?)\b", norm))
    sciences_seul = bool(re.search(r"\bsciences?\b", norm)) and not pc
    if maths and (pc or sciences_seul):
        return None, ["maths", "sciences-physiques"]           # co-intervention « maths-sciences » : à trancher
    if maths:
        return "maths", []
    if pc:
        return "sciences-physiques", []
    if sciences_seul:
        return None, ["sciences-physiques"]                     # « Sciences » seul : probable, jamais supposé
    return None, []


def type_of(norm):
    if re.search(r"\b(reunion|conseil de classe|conseil|concertation|jury|commission|rencontre parents|journee pedagogique)\b", norm):
        return "reunion"
    if re.search(r"\bccf\b", norm):
        return "ccf"
    if re.search(r"\b(evaluation|eval|examen|controle|ds|devoir surveille|bac blanc|epreuve|partiel)\b", norm):
        return "evaluation"
    return None


def classify(summary, description="", location="", corrections=None):
    key = normalize(summary)
    corr = (corrections or {}).get(key)
    if corr:
        if corr.get("ignorer"):
            return {"cle_intitule": key, "section": None, "matiere": None, "type": "autre", "reconnaissance": "corrigee", "candidats": {}}
        return {"cle_intitule": key, "section": corr.get("section"), "matiere": corr.get("matiere"),
                "type": corr.get("type") or "cours", "reconnaissance": "corrigee", "candidats": {}}
    full = normalize(" ".join([summary or "", location or "", description or ""]))
    sure, cand, found = sections_in(key)
    if not sure and not cand:  # le groupe peut n'apparaître que dans le lieu ou la description
        sure, cand, found2 = sections_in(full)
        found = found or found2
    mat, mat_cand = matiere_in(key)
    if mat is None and not mat_cand:
        mat, mat_cand = matiere_in(full)
    typ = type_of(key) or ("cours" if (mat or mat_cand or sure or cand) else "autre")

    section = next(iter(sure)) if len(sure) == 1 else None
    sec_cand = sorted(sure) if len(sure) > 1 else sorted(cand)
    needs_section = typ in ("cours", "ccf", "evaluation")
    needs_matiere = typ in ("cours", "ccf", "evaluation")
    missing = (needs_section and section is None and (sec_cand or found or mat or mat_cand)) or (needs_matiere and mat is None and (mat_cand or section))
    if typ == "autre" and not (sure or cand):
        etat = "inconnue"
    elif missing:
        etat = "ambigue"
    else:
        etat = "sure"
    return {"cle_intitule": key, "section": section, "matiere": mat, "type": typ, "reconnaissance": etat,
            "candidats": {k: v for k, v in (("section", sec_cand or (sorted(SECTIONS) if needs_section and section is None else [])),
                                             ("matiere", mat_cand or (sorted(MATIERES) if needs_matiere and mat is None else []))) if v} if etat == "ambigue" else {}}
