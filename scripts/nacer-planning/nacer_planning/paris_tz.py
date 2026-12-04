"""Fuseau Europe/Paris sans dépendance (Windows n'a pas de base IANA sans le paquet tzdata).

Règle de l'Union européenne (en vigueur depuis 1996) : heure d'été du dernier dimanche de mars 01:00 UTC
au dernier dimanche d'octobre 01:00 UTC. Hors de cette période : UTC+1.
"""
from datetime import datetime, timedelta, timezone

CET, CEST = timezone(timedelta(hours=1)), timezone(timedelta(hours=2))


def _last_sunday(year, month):
    nxt = datetime(year + (month == 12), month % 12 + 1, 1)
    d = nxt - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def is_dst_utc(utc_naive):
    y = utc_naive.year
    return _last_sunday(y, 3).replace(hour=1) <= utc_naive < _last_sunday(y, 10).replace(hour=1)


def from_utc(dt):
    """datetime UTC (aware ou naïf) -> heure de Paris (aware)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return (dt + timedelta(hours=2)).replace(tzinfo=CEST) if is_dst_utc(dt) else (dt + timedelta(hours=1)).replace(tzinfo=CET)


def localize(naive):
    """Heure murale de Paris -> aware. Heure ambiguë (octobre) : première occurrence (été).
    Heure inexistante (mars) : décalée d'une heure, comme le font les agendas."""
    if not is_dst_utc(naive - timedelta(hours=2)) and not is_dst_utc(naive - timedelta(hours=1)):
        return naive.replace(tzinfo=CET)
    if is_dst_utc(naive - timedelta(hours=2)):
        return naive.replace(tzinfo=CEST)
    if not is_dst_utc(naive - timedelta(hours=1)):
        return naive.replace(tzinfo=CET)
    return (naive + timedelta(hours=1)).replace(tzinfo=CEST)  # trou de printemps


def to_paris(dt):
    """Tout datetime aware -> Paris."""
    return from_utc(dt)


def now_paris():
    import os
    fixed = os.environ.get("NACER_PLANNING_NOW")  # tests uniquement : date de référence figée
    if fixed:
        return localize(datetime.fromisoformat(fixed))
    return from_utc(datetime.now(timezone.utc))
