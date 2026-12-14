"""Seoul business dates shared by collection, review and delivery."""
import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
CALENDAR = json.loads((Path(__file__).resolve().parents[1] / 'config/kr-holidays.json').read_bytes())


def business_day(day):
    if day.weekday() >= 5:
        return False
    # Do not silently send on an unknown calendar.
    return day.isoformat() not in CALENDAR[str(day.year)] and day.isoformat() not in CALENDAR['extra']


def window(day):
    previous = day - timedelta(days=1)
    while not business_day(previous):
        previous -= timedelta(days=1)
    return tuple(datetime.combine(d, time(6), KST) for d in (previous, day))
