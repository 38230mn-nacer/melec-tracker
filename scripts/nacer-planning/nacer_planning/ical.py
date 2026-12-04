"""Lecture iCalendar (RFC 5545) : sous-ensemble utile aux plannings de formation.

Gère : lignes repliées, paramètres, échappements, DTSTART/DTEND/DURATION, TZID (Paris et alias Windows),
UTC (Z), heures flottantes (= Paris), journées entières, STATUS:CANCELLED, RRULE (DAILY/WEEKLY, INTERVAL,
COUNT, UNTIL, BYDAY), EXDATE, RECURRENCE-ID (occurrence modifiée ou annulée).
Ce qui n'est pas géré (RRULE MONTHLY/YEARLY, RDATE) est signalé en anomalie, jamais inventé.
"""
import re
from datetime import datetime, timedelta, timezone
from . import paris_tz

PARIS_ALIASES = {"europe/paris", "romance standard time", "w. europe standard time", "europe/brussels", "cet", "europe/berlin"}
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
MAX_OCCURRENCES = 3000


class ICalError(ValueError):
    pass


def unfold(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n[ \t]", "", text).split("\n")


def split_line(line):
    """'NAME;P=1;Q="a:b":valeur' -> (NAME, {P: 1, Q: 'a:b'}, valeur) ; ':' entre guillemets ignorés."""
    q, i = False, -1
    for i, ch in enumerate(line):
        if ch == '"':
            q = not q
        elif ch == ":" and not q:
            break
    else:
        return None
    head, value = line[:i], line[i + 1:]
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, value


def unescape(v):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def parse_dt(value, params, anomalies):
    v = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        d = datetime.strptime(v[:8], "%Y%m%d")
        return paris_tz.localize(d), True
    m = re.fullmatch(r"(\d{8}T\d{4})(\d{2})?(Z?)", v)
    if not m:
        raise ICalError(f"date illisible : {v!r}")
    naive = datetime.strptime(m.group(1) + (m.group(2) or "00"), "%Y%m%dT%H%M%S")
    if m.group(3):
        return paris_tz.from_utc(naive.replace(tzinfo=timezone.utc)), False
    tz = params.get("TZID", "")
    if tz and tz.lower() not in PARIS_ALIASES:
        anomalies.append(f"fuseau « {tz} » inconnu : heure lue comme heure de Paris")
    return paris_tz.localize(naive), False


def parse_duration(v):
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return sign * timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def parse(text):
    """Renvoie (événements bruts, anomalies). Lève ICalError si ce n'est pas un calendrier complet."""
    lines = unfold(text)
    body = [l for l in lines if l.strip()]
    if not body or body[0].strip().upper() != "BEGIN:VCALENDAR":
        raise ICalError("ce n'est pas un calendrier iCal")
    if body[-1].strip().upper() != "END:VCALENDAR":
        raise ICalError("calendrier tronqué (END:VCALENDAR absent)")
    events, anomalies, cur, depth = [], [], None, 0
    for line in lines:
        u = line.strip().upper()
        if u == "BEGIN:VEVENT":
            cur, depth = {"exdates": set()}, 0
            continue
        if cur is None:
            continue
        if u.startswith("BEGIN:"):
            depth += 1  # VALARM etc. : ignoré
            continue
        if u.startswith("END:") and u != "END:VEVENT":
            depth -= 1
            continue
        if u == "END:VEVENT":
            if "start" in cur:
                events.append(cur)
            else:
                anomalies.append("événement sans date de début ignoré")
            cur = None
            continue
        if depth:
            continue
        sp = split_line(line)
        if not sp:
            continue
        name, params, value = sp
        try:
            if name == "UID":
                cur["uid"] = value.strip()
            elif name == "DTSTART":
                cur["start"], cur["all_day"] = parse_dt(value, params, anomalies)
            elif name == "DTEND":
                cur["end"], _ = parse_dt(value, params, anomalies)
            elif name == "DURATION":
                cur["duration"] = parse_duration(value)
            elif name == "SUMMARY":
                cur["summary"] = unescape(value).strip()
            elif name == "LOCATION":
                cur["location"] = unescape(value).strip()
            elif name == "DESCRIPTION":
                cur["description"] = unescape(value)
            elif name == "STATUS":
                cur["cancelled"] = value.strip().upper() == "CANCELLED"
            elif name == "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
            elif name == "EXDATE":
                for v in value.split(","):
                    cur["exdates"].add(parse_dt(v, params, anomalies)[0])
            elif name == "RECURRENCE-ID":
                cur["recurrence_id"], _ = parse_dt(value, params, anomalies)
            elif name == "RDATE":
                anomalies.append("RDATE non géré : dates supplémentaires ignorées")
        except ICalError as e:
            anomalies.append(str(e))
    if cur is not None:
        raise ICalError("calendrier tronqué (END:VEVENT manquant)")
    for e in events:
        if "end" not in e:
            e["end"] = e["start"] + (e.get("duration") or (timedelta(days=1) if e.get("all_day") else timedelta(0)))
        e.setdefault("uid", "sans-uid-" + e["start"].strftime("%Y%m%dT%H%M") + "-" + e.get("summary", "")[:40])
    return events, anomalies


def _occurrences(ev, win_start, win_end, anomalies):
    """Démarrages (aware, Paris) d'un événement récurrent, calculés en heure murale pour traverser les changements d'heure."""
    r = ev["rrule"]
    freq = r.get("FREQ", "").upper()
    start = ev["start"]
    if freq not in ("DAILY", "WEEKLY"):
        anomalies.append(f"récurrence {freq or '?'} non gérée pour « {ev.get('summary', '')} » : seule la 1re date est gardée")
        return [start]
    interval = max(1, int(r.get("INTERVAL", "1") or 1))
    count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
    until = None
    if r.get("UNTIL"):
        until = parse_dt(r["UNTIL"], {}, anomalies)[0]
    wall = start.replace(tzinfo=None)
    days = [DAYS.index(d[-2:]) for d in r.get("BYDAY", "").split(",") if d[-2:] in DAYS] if freq == "WEEKLY" else []
    if freq == "WEEKLY" and not days:
        days = [wall.weekday()]
    out, n, k = [], 0, 0
    while k < MAX_OCCURRENCES:
        if freq == "DAILY":
            cands = [wall + timedelta(days=k * interval)]
        else:
            monday = wall - timedelta(days=wall.weekday()) + timedelta(weeks=k * interval)
            cands = [monday + timedelta(days=d) for d in sorted(days)]
        k += 1
        stop = False
        for c in cands:
            if c < wall:
                continue
            aware = paris_tz.localize(c)
            if (until and aware > until) or (count is not None and n >= count) or aware > win_end:
                stop = True
                break
            n += 1
            if aware >= win_start - (ev["end"] - ev["start"]):
                out.append(aware)
        if stop:
            break
    return out


def expand(events, win_start, win_end, anomalies):
    """Occurrences concrètes dans la fenêtre. Clé stable : UID, ou UID@AAAAMMJJTHHMM pour une occurrence de série."""
    overrides = {(e["uid"], e["recurrence_id"].strftime("%Y%m%dT%H%M")): e for e in events if e.get("recurrence_id")}
    out, seen = [], set()

    def emit(src, key, start, end):
        if key in seen:
            return
        seen.add(key)
        if end < win_start or start > win_end:
            return
        out.append({"cle": key, "uid": src["uid"], "start": start, "end": end, "summary": src.get("summary", ""),
                    "location": src.get("location", ""), "description": src.get("description", ""),
                    "cancelled": bool(src.get("cancelled")), "all_day": bool(src.get("all_day"))})

    for e in events:
        if e.get("recurrence_id"):
            continue
        dur = e["end"] - e["start"]
        if not e.get("rrule"):
            emit(e, e["uid"], e["start"], e["end"])
            continue
        for s in _occurrences(e, win_start, win_end, anomalies):
            if s in e["exdates"]:
                continue
            rid = s.strftime("%Y%m%dT%H%M")
            o = overrides.pop((e["uid"], rid), None)
            if o:
                emit(o, f"{e['uid']}@{rid}", o["start"], o["end"])
            else:
                emit(e, f"{e['uid']}@{rid}", s, s + dur)
    for (uid, rid), o in overrides.items():  # occurrence modifiée dont la série est absente
        emit(o, f"{uid}@{rid}", o["start"], o["end"])
    out.sort(key=lambda x: (x["start"], x["cle"]))
    return out
