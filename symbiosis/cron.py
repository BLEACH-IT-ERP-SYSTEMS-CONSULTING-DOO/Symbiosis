"""Five-field, local wall-clock cron shared by conversions and legacy jobs."""

from datetime import datetime, timedelta
from functools import lru_cache
import re
import threading


def _field(text, lo, hi):
    result = set()
    for part in text.split(","):
        match = re.fullmatch(r"(\*|[0-9]+)(?:-([0-9]+))?(?:/([0-9]+))?", part)
        if not match:
            raise ValueError("Invalid cron field")
        start, end, stride = match.groups()
        if start == "*" and end:
            raise ValueError("Invalid cron range")
        first = lo if start == "*" else int(start)
        last = int(end) if end else (hi if start == "*" or stride else first)
        step = int(stride or 1)
        if not lo <= first <= last <= hi or step < 1:
            raise ValueError(f"Cron field outside {lo}–{hi} or invalid step")
        result.update(range(first, last + 1, step))
    return frozenset(result)


@lru_cache(maxsize=256)
def parse(expr):
    fields = expr.split()
    if len(fields) != 5 or len(expr) > 120:
        raise ValueError("Expected minute hour day month weekday")
    bounds = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
    minute, hour, day, month, weekday = [_field(f, *b) for f, b in zip(fields, bounds)]
    return (
        minute,
        hour,
        day,
        month,
        {d % 7 for d in weekday},
        (fields[2].startswith("*") or fields[4].startswith("*")),
    )


def matches(expr, dt):
    minutes, hours, days, months, weekdays, both = parse(expr)
    if dt.minute not in minutes or dt.hour not in hours or dt.month not in months:
        return False
    dom = dt.day in days
    dow = dt.isoweekday() % 7 in weekdays
    return (dom and dow) if both else (dom or dow)


def next_time(expr, after):
    minutes, hours, *_ = parse(expr)
    # Check dates first so a yearly schedule doesn't scan half a million minutes.
    for n in range(366 * 8 + 1):
        date = (after + timedelta(days=n)).replace(second=0, microsecond=0)
        if not matches(expr, date.replace(hour=min(hours), minute=min(minutes))):
            continue
        for hour in sorted(hours):
            for minute in sorted(minutes):
                dt = date.replace(hour=hour, minute=minute)
                if dt > after and datetime.fromtimestamp(dt.timestamp()) == dt:
                    return dt
    raise ValueError("No valid date in this schedule")


def due(expr, last, dt):
    try:
        if not matches(expr, dt):
            return False
        if last:
            previous = datetime.fromisoformat(last.replace("Z", "+00:00"))
            if previous.tzinfo:
                previous = previous.astimezone().replace(tzinfo=None)
            if previous.replace(microsecond=0, second=0) >= dt.replace(second=0, microsecond=0):
                return False
        return True
    except (ValueError, TypeError, OverflowError):
        return False


class Dispatch:
    """Claim a minute before starting work, even when the job will fail or run slowly."""

    def __init__(self, limit=4):
        self.lock = threading.Lock()
        self.slots = {}
        self.busy = set()
        self.limit = limit

    def start(self, key, dt, target, *args):
        minute = dt.replace(second=0, microsecond=0)
        with self.lock:
            if key in self.busy or len(self.busy) >= self.limit or self.slots.get(key) == minute:
                return False
            self.slots[key] = minute
            self.busy.add(key)

        def run():
            try:
                target(*args)
            finally:
                with self.lock:
                    self.busy.discard(key)

        threading.Thread(target=run, name="migration-job", daemon=False).start()
        return True
