"""When a backup should run. Pure functions, no disk or GUI access: easy to test."""

import calendar
from datetime import datetime, timedelta

MANUAL, DAILY, WEEKDAYS, INTERVAL, MONTHLY, ON_CONNECT = (
    "manual", "daily", "weekdays", "interval", "monthly", "on_connect")
KINDS = (MANUAL, DAILY, WEEKDAYS, INTERVAL, MONTHLY, ON_CONNECT)
TIMED = (DAILY, WEEKDAYS, INTERVAL, MONTHLY)

RETRY_HOURLY = "hourly"      # try again every hour until midnight
RETRY_NOTIFY = "notify"      # just tell the user

GRACE = timedelta(minutes=20)  # a slot is "on time" if we reach it within this window
RETRY_EVERY = timedelta(hours=1)


def default_schedule():
    return {
        "kind": MANUAL,
        "time": "23:00",
        "days": [0, 2, 4],          # Monday = 0
        "every_hours": 4,
        "from": "08:00",
        "to": "20:00",
        "month_day": 1,             # 1..31 or "last"
        "max_per_day": 1,           # on_connect: 1 = at most once a day, 0 = every time
        "catch_up": True,
        "retry": RETRY_HOURLY,
        "ac_only": True,
        "eject_after": False,
        "notify_success": False,
    }


def normalized(raw):
    s = default_schedule()
    if isinstance(raw, dict):
        s.update({k: v for k, v in raw.items() if k in s})
    if s["kind"] not in KINDS:
        s["kind"] = MANUAL
    return s


def parse_hm(text):
    """'21:30' -> (21, 30). Raises ValueError on bad input."""
    h, m = str(text).strip().split(":")
    h, m = int(h), int(m)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(text)
    return h, m


def validate(s):
    """Return an error key for i18n, or None if the schedule is usable."""
    kind = s["kind"]
    try:
        if kind in (DAILY, WEEKDAYS, MONTHLY):
            parse_hm(s["time"])
        if kind == INTERVAL:
            a, b = parse_hm(s["from"]), parse_hm(s["to"])
            if not 1 <= int(s["every_hours"]) <= 23:
                return "sch_err_hours"
            if b <= a:
                return "sch_err_window"
    except (ValueError, TypeError):
        return "sch_err_time"
    if kind == WEEKDAYS and not s["days"]:
        return "sch_err_days"
    if kind == MONTHLY and s["month_day"] != "last":
        try:
            if not 1 <= int(s["month_day"]) <= 31:
                return "sch_err_month_day"
        except (ValueError, TypeError):
            return "sch_err_month_day"
    return None


def _at(day, hm):
    return datetime(day.year, day.month, day.day, hm[0], hm[1])


def slots_on(s, day):
    """All the times a timed schedule fires on a given date, in order."""
    kind = s["kind"]
    if kind == DAILY:
        return [_at(day, parse_hm(s["time"]))]
    if kind == WEEKDAYS:
        return [_at(day, parse_hm(s["time"]))] if day.weekday() in s["days"] else []
    if kind == MONTHLY:
        last = calendar.monthrange(day.year, day.month)[1]
        want = last if s["month_day"] == "last" else min(int(s["month_day"]), last)
        return [_at(day, parse_hm(s["time"]))] if day.day == want else []
    if kind == INTERVAL:
        start, end = _at(day, parse_hm(s["from"])), _at(day, parse_hm(s["to"]))
        step = timedelta(hours=int(s["every_hours"]))
        out, t = [], start
        while t <= end:
            out.append(t)
            t += step
        return out
    return []


def latest_slot(s, now, days_back=62):
    """The most recent slot at or before now, or None."""
    if s["kind"] not in TIMED:
        return None
    day = now.date()
    for _ in range(days_back + 1):
        found = [t for t in slots_on(s, day) if t <= now]
        if found:
            return found[-1]
        day -= timedelta(days=1)
    return None


def next_runs(s, now, n=3, days_ahead=400):
    """The next n slots strictly after now (for the preview in the editor)."""
    if s["kind"] not in TIMED:
        return []
    out, day = [], now.date()
    for _ in range(days_ahead + 1):
        out += [t for t in slots_on(s, day) if t > now]
        if len(out) >= n:
            return out[:n]
        day += timedelta(days=1)
    return out


def end_of_day(t):
    return datetime(t.year, t.month, t.day) + timedelta(days=1)


def decide(s, st, now, env, tick_start=None):
    """What to do for one backup right now.

    s:   the normalized schedule
    st:  the backup's scheduler state (dict, changed in place)
    env: {"dest": bool, "ac": bool}
    Returns (action, info):
      ("run", trigger)            trigger: scheduled | catch_up | retry | connect
      ("skip", reason)            reason:  mac_off | battery
      ("wait", None) / ("none", None)
    """
    kind = s["kind"]
    lateness_ref = tick_start or now
    if kind == MANUAL:
        return "none", None

    if kind == ON_CONNECT:
        dest, was = env["dest"], st.get("dest_was")
        st["dest_was"] = dest
        if not dest:
            return "none", None
        if s["ac_only"] and not env["ac"]:
            st["dest_was"] = was if was is not None else False  # keep the "just connected" edge
            return "wait", None
        today = now.date().isoformat()
        if int(s.get("max_per_day", 1)) == 0:
            if was is False:
                return "run", "connect"
            return "none", None
        if st.get("connect_day") != today:
            return "run", "connect"
        return "none", None

    slot = latest_slot(s, now)
    handled = st.get("handled")
    if handled is None:                       # just enabled: start counting from now
        st["handled"] = now.isoformat(timespec="seconds")
        return "none", None
    handled = datetime.fromisoformat(handled)
    if slot and slot > handled:
        st["slot"] = slot.isoformat(timespec="seconds")
        late = lateness_ref - slot
        in_time = late <= GRACE
        if s["ac_only"] and not env["ac"]:
            if in_time or s["catch_up"]:
                return "wait", None
            return "skip", "battery"
        if in_time:
            return "run", "scheduled"
        if s["catch_up"]:
            return "run", "catch_up"
        return "skip", "mac_off"

    retry_at, until = st.get("retry_at"), st.get("retry_until")
    if retry_at and until:
        retry_at, until = datetime.fromisoformat(retry_at), datetime.fromisoformat(until)
        if now >= until:
            clear_retry(st)
            return "none", "gave_up"
        if now >= retry_at and (env["ac"] or not s["ac_only"]):
            return "run", "retry"
    return "none", None


def mark_handled(st, s, now):
    """Remember that the current slot has been dealt with."""
    slot = st.get("slot")
    st["handled"] = slot or now.isoformat(timespec="seconds")
    if s["kind"] == ON_CONNECT:
        st["connect_day"] = now.date().isoformat()


def plan_retry(st, s, now):
    """After a skip because a disk was missing. Returns True if a retry is planned."""
    if s["retry"] != RETRY_HOURLY or s["kind"] not in TIMED:
        clear_retry(st)
        return False
    until = st.get("retry_until")
    until = datetime.fromisoformat(until) if until else end_of_day(now)
    nxt = now + RETRY_EVERY
    if nxt >= until:
        clear_retry(st)
        return False
    st["retry_at"] = nxt.isoformat(timespec="seconds")
    st["retry_until"] = until.isoformat(timespec="seconds")
    return True


def clear_retry(st):
    st.pop("retry_at", None)
    st.pop("retry_until", None)
