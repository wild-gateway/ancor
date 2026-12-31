"""What the window shows: states, short texts and statistics. No Tkinter, easy to test."""

import os
from datetime import datetime, timedelta

from . import engine
from . import schedule as sched
from .i18n import t

GOOD = ("res_ok", "res_vanished")
BAD = ("res_partial", "res_full", "res_error")
SKIP = "res_skipped"


def day_names():
    return t("days_short").split(",")          # Mon..Sun


def month_names():
    return t("months_short").split(",")


def when_text(dt, now):
    """'Today, 12:13' / 'Yesterday, 23:14' / 'Wed, 21:30' / '12 Dec'."""
    d = (now.date() - dt.date()).days
    hm = dt.strftime("%H:%M")
    if d == 0:
        return t("today_at", hm=hm)
    if d == 1:
        return t("yesterday_at", hm=hm)
    if d == -1:
        return t("tomorrow_at", hm=hm)
    if -6 <= d < 0 or 1 < d <= 6:
        return f"{day_names()[dt.weekday()]}, {hm}"
    return f"{dt.day} {month_names()[dt.month - 1]}"


def date_text(dt, now):
    """For the preview: 'Tomorrow, 21:30' or 'Mon 4 Jan, 21:30'."""
    if (dt.date() - now.date()).days in (0, 1):
        return when_text(dt, now)
    return f"{day_names()[dt.weekday()]} {dt.day} {month_names()[dt.month - 1]}, {dt:%H:%M}"


def dest_label(path):
    root = engine.volume_root(path)
    if root:
        return os.path.basename(root)
    if "Mobile Documents" in path:
        return "iCloud Drive"
    return t("this_mac")


def short_path(path):
    """'/Volumes/NAS/Archivio/X' -> 'NAS / Archivio / X' (last 2 parts after the disk)."""
    root = engine.volume_root(path)
    if root:
        rest = [x for x in path[len(root):].split(os.sep) if x]
        return " / ".join([os.path.basename(root)] + rest[-2:])
    if "Mobile Documents" in path:
        rest = [x for x in path.split("Mobile Documents", 1)[1].split(os.sep) if x and "~" not in x]
        return " / ".join(["iCloud Drive"] + rest[-2:])
    home = os.path.expanduser("~")
    parts = [x for x in path.replace(home, "", 1).split(os.sep) if x]
    return " / ".join([t("this_mac")] + parts[-2:])


def schedule_text(s, destination=""):
    k = s["kind"]
    if k == sched.MANUAL:
        return t("sch_manual")
    if k == sched.DAILY:
        return t("sch_daily_txt", hm=s["time"])
    if k == sched.WEEKDAYS:
        names = day_names()
        days = ", ".join(names[d] for d in sorted(s["days"]))
        return t("sch_weekdays_txt", days=days[:1].upper() + days[1:].lower(), hm=s["time"])
    if k == sched.INTERVAL:
        return t("sch_interval_txt", n=s["every_hours"], a=s["from"], b=s["to"])
    if k == sched.MONTHLY:
        if s["month_day"] == "last":
            return t("sch_monthly_last_txt", hm=s["time"])
        return t("sch_monthly_txt", d=s["month_day"], hm=s["time"])
    if k == sched.ON_CONNECT:
        return t("sch_connect_txt", disk=dest_label(destination))
    return ""


def result_short(entry):
    k = entry.get("result")
    if k in GOOD:
        n = entry.get("files", 0)
        return t("r_ok_files", n=thousands(n)) if n else t("r_ok_none")
    if k == SKIP:
        return t("r_skipped", why=t("short_" + entry.get("reason", "why_dst")))
    if k == "res_stopped":
        return t("r_stopped")
    if k == "res_partial":
        return t("r_partial")
    if k == "res_full":
        return t("r_full")
    return t("r_error")


def state(profile, runs, status):
    """(colour key, subtitle) for a row. Colour keys: run, ok, warn, err, off."""
    if status.get("profile") == profile["id"]:
        started = status.get("started")
        hm = datetime.fromisoformat(started).strftime("%H:%M") if started else ""
        return "run", t("st_running", hm=hm)
    if profile["id"] in status.get("queued", []):
        return "run", t("st_queued")
    last = runs[-1] if runs else None
    manual = profile["schedule"]["kind"] == sched.MANUAL
    if last and last.get("result") in BAD:
        return "err", t("st_error")
    if last and last.get("result") == SKIP:
        return "warn", t("st_check")
    if not last:
        return ("off" if manual else "ok"), t("st_never")
    return ("off", t("sch_manual")) if manual else ("ok", t("st_ok"))


def _day_color(entries):
    if any(e.get("result") in BAD for e in entries):
        return "err"
    if any(e.get("result") == SKIP for e in entries):
        return "warn"
    if any(e.get("result") in GOOD for e in entries):
        return "ok"
    return "none"


def stats(profiles, history, now, days=30):
    """Numbers for the four boxes at the top."""
    ids = {p["id"]: p for p in profiles}
    every = [(pid, e) for pid, runs in history.items() if pid in ids for e in runs]
    start = (now - timedelta(days=days - 1)).date()
    recent = [(pid, e) for pid, e in every if datetime.fromisoformat(e["start"]).date() >= start]
    by_day = {}
    for _, e in recent:
        by_day.setdefault(datetime.fromisoformat(e["start"]).date(), []).append(e)
    strip = [_day_color(by_day.get(start + timedelta(days=i), [])) for i in range(days)]
    detail = []
    for i in range(days):
        day = start + timedelta(days=i)
        es = by_day.get(day, [])
        detail.append((day, strip[i], {"ok": sum(1 for e in es if e.get("result") in GOOD),
                                       "bad": sum(1 for e in es if e.get("result") in BAD),
                                       "skip": sum(1 for e in es if e.get("result") == SKIP)}))

    good = [(pid, e) for pid, e in every if e.get("result") in GOOD]
    last_ok = max(good, key=lambda x: x[1]["start"]) if good else None

    nxt = None
    for p in profiles:
        for dt in sched.next_runs(p["schedule"], now, n=1):
            if nxt is None or dt < nxt[1]:
                nxt = (p, dt)
    connect = [p for p in profiles if p["schedule"]["kind"] == sched.ON_CONNECT]
    return {
        "last_ok": (ids[last_ok[0]], last_ok[1]) if last_ok else None,
        "next": nxt,
        "connect": connect,
        "strip": strip,
        "days": detail,
        "ok": sum(1 for _, e in recent if e.get("result") in GOOD),
        "bad": sum(1 for _, e in recent if e.get("result") in BAD),
        "skipped": sum(1 for _, e in recent if e.get("result") == SKIP),
        "runs": len(recent),
        "bytes": sum(e.get("bytes", 0) or 0 for _, e in recent),
    }


def spaces(profiles, disks):
    """[(label, used_percent)] for each destination disk, without duplicates.
    `disks` comes from the background disk watch: no disk is touched here."""
    seen, out = set(), []
    for p in profiles:
        d = disks.get(p["destination"], {})
        if not d.get("dest") or not d.get("total"):
            continue
        label = dest_label(p["destination"])
        key = (label, d["total"])
        if key in seen:
            continue
        seen.add(key)
        out.append((label, round(100 * d["used"] / d["total"])))
    return out[:4]


def alert(profiles, history, dismissed, now, days=7):
    """The most recent problem worth a banner, or None.

    A problem is skipped once a later run of the same backup went fine, or once dismissed."""
    best = None
    for p in profiles:
        runs = history.get(p["id"], [])
        if not runs:
            continue
        last = runs[-1]
        if last.get("result") not in BAD + (SKIP,):
            continue
        when = datetime.fromisoformat(last["start"])
        if now - when > timedelta(days=days) or dismissed.get(p["id"]) == last["start"]:
            continue
        if best is None or when > best[2]:
            best = (p, last, when)
    return best


def trigger_text(entry):
    return t("tr_" + entry.get("trigger", "manual")) if entry.get("trigger") else t("tr_manual")


def human_bytes(n):
    return engine.human_size(n or 0).replace(".", t("decimal"))


def duration(seconds):
    seconds = int(seconds or 0)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def thousands(n):
    return f"{int(n or 0):,}".replace(",", t("thousands"))


def speed_text(speed):
    """'42.1MB/s' -> '42,1 MB/s'."""
    import re
    m = re.match(r"([\d.]+)([kKMG]?B/s)", speed or "")
    if not m:
        return speed or ""
    return f"{m.group(1).replace('.', t('decimal'))} {m.group(2)}"


def eta_text(eta):
    """rsync's '0:06:12' -> 'about 6 minutes left'."""
    try:
        h, m, s = (int(x) for x in eta.split(":"))
    except (ValueError, AttributeError):
        return ""
    mins = h * 60 + m + (1 if s >= 30 else 0)
    if mins < 1:
        return t("eta_soon")
    if mins < 60:
        return t("eta_min", n=mins)
    return t("eta_h", h=mins // 60, m=mins % 60)


def day_detail(day, counts):
    """'Wed 30 Dec · 1 successful, 1 skipped'."""
    parts = []
    for key, one, many in (("ok", "tl_ok1", "tl_okn"), ("bad", "tl_bad1", "tl_badn"), ("skip", "tl_skip1", "tl_skipn")):
        n = counts.get(key, 0)
        if n:
            parts.append(t(one) if n == 1 else t(many, n=n))
    head = f"{day_names()[day.weekday()]} {day.day} {month_names()[day.month - 1]}"
    return head + " · " + (", ".join(parts) if parts else t("tl_none"))
