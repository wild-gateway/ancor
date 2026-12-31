"""Scheduler logic: python3 -m pytest tests -q"""
from datetime import datetime

from ancor import schedule as S


def mk(**kw):
    s = S.default_schedule()
    s.update(kw)
    return s


D = datetime  # shorthand
ON = {"dest": True, "ac": True}


def test_daily_slots_and_preview():
    s = mk(kind=S.DAILY, time="23:00")
    assert S.latest_slot(s, D(2026, 12, 31, 22, 0)) == D(2026, 12, 30, 23, 0)
    assert S.next_runs(s, D(2026, 12, 31, 22, 0)) == [D(2026, 12, 31, 23), D(2027, 1, 1, 23), D(2027, 1, 2, 23)]


def test_weekdays():
    s = mk(kind=S.WEEKDAYS, days=[0, 2, 4], time="21:30")   # Mon Wed Fri
    # Thu 31 Dec 2026 -> next Fri 1, Mon 4, Wed 6
    assert S.next_runs(s, D(2026, 12, 31, 12)) == [D(2027, 1, 1, 21, 30), D(2027, 1, 4, 21, 30), D(2027, 1, 6, 21, 30)]
    assert S.latest_slot(s, D(2026, 12, 31, 12)) == D(2026, 12, 30, 21, 30)


def test_interval_window():
    s = mk(kind=S.INTERVAL, every_hours=4, **{"from": "08:00", "to": "20:00"})
    assert [t.hour for t in S.slots_on(s, D(2027, 1, 4).date())] == [8, 12, 16, 20]
    assert S.latest_slot(s, D(2027, 1, 4, 7)) == D(2027, 1, 3, 20)


def test_monthly_clamps_and_last():
    s = mk(kind=S.MONTHLY, month_day=31, time="10:00")
    assert S.next_runs(s, D(2027, 2, 1), n=2) == [D(2027, 2, 28, 10), D(2027, 3, 31, 10)]
    s = mk(kind=S.MONTHLY, month_day="last", time="10:00")
    assert S.next_runs(s, D(2028, 2, 1), n=1) == [D(2028, 2, 29, 10)]


def test_validate():
    assert S.validate(mk(kind=S.DAILY, time="25:00")) == "sch_err_time"
    assert S.validate(mk(kind=S.WEEKDAYS, days=[])) == "sch_err_days"
    assert S.validate(mk(kind=S.INTERVAL, **{"from": "20:00", "to": "08:00"})) == "sch_err_window"
    assert S.validate(mk(kind=S.MONTHLY, month_day=0)) == "sch_err_month_day"
    assert S.validate(mk(kind=S.DAILY)) is None


def test_first_tick_never_runs_old_slots():
    s, st = mk(kind=S.DAILY, time="09:00"), {}
    assert S.decide(s, st, D(2027, 1, 4, 9, 5), ON) == ("none", None)
    assert st["handled"] == "2027-01-04T09:05:00"


def test_on_time_then_handled():
    s, st = mk(kind=S.DAILY, time="23:00"), {"handled": "2027-01-04T10:00:00"}
    assert S.decide(s, st, D(2027, 1, 4, 23, 10), ON) == ("run", "scheduled")
    S.mark_handled(st, s, D(2027, 1, 4, 23, 10))
    assert S.decide(s, st, D(2027, 1, 4, 23, 25), ON) == ("none", None)


def test_mac_was_off_catch_up_or_skip():
    st = {"handled": "2027-01-04T10:00:00"}
    s = mk(kind=S.DAILY, time="23:00", catch_up=True)
    assert S.decide(s, dict(st), D(2027, 1, 5, 8, 41), ON) == ("run", "catch_up")
    s = mk(kind=S.DAILY, time="23:00", catch_up=False)
    assert S.decide(s, dict(st), D(2027, 1, 5, 8, 41), ON) == ("skip", "mac_off")


def test_battery_waits_then_runs():
    s, st = mk(kind=S.DAILY, time="23:00", ac_only=True, catch_up=True), {"handled": "2027-01-04T10:00:00"}
    assert S.decide(s, st, D(2027, 1, 4, 23, 5), {"dest": True, "ac": False}) == ("wait", None)
    assert S.decide(s, st, D(2027, 1, 5, 7, 0), ON) == ("run", "catch_up")
    s2, st2 = mk(kind=S.DAILY, time="23:00", ac_only=True, catch_up=False), {"handled": "2027-01-04T10:00:00"}
    assert S.decide(s2, st2, D(2027, 1, 5, 7, 0), {"dest": True, "ac": False}) == ("skip", "battery")


def test_queue_lateness_uses_tick_start():
    s, st = mk(kind=S.DAILY, time="23:00", catch_up=False), {"handled": "2027-01-04T10:00:00"}
    # the tick started at 23:05 but waited 2 hours behind another backup: still "on time"
    assert S.decide(s, st, D(2027, 1, 5, 1, 5), ON, tick_start=D(2027, 1, 4, 23, 5)) == ("run", "scheduled")


def test_retry_every_hour_until_midnight():
    s, st = mk(kind=S.DAILY, time="21:30", retry=S.RETRY_HOURLY), {"handled": "2027-01-04T10:00:00"}
    now = D(2027, 1, 4, 21, 32)
    assert S.decide(s, st, now, ON)[0] == "run"
    S.mark_handled(st, s, now)
    assert S.plan_retry(st, s, now) is True               # 22:32
    assert S.decide(s, st, D(2027, 1, 4, 22, 0), ON) == ("none", None)
    assert S.decide(s, st, D(2027, 1, 4, 22, 33), ON) == ("run", "retry")
    assert S.plan_retry(st, s, D(2027, 1, 4, 22, 33)) is True   # 23:33
    assert S.plan_retry(st, s, D(2027, 1, 4, 23, 34)) is False  # 00:34 would be tomorrow
    assert "retry_at" not in st


def test_retry_notify_only():
    s, st = mk(kind=S.DAILY, retry=S.RETRY_NOTIFY), {}
    assert S.plan_retry(st, s, D(2027, 1, 4, 23)) is False


def test_on_connect_once_a_day():
    s, st = mk(kind=S.ON_CONNECT, max_per_day=1, ac_only=False), {}
    assert S.decide(s, st, D(2027, 1, 4, 10), {"dest": False, "ac": True}) == ("none", None)
    assert S.decide(s, st, D(2027, 1, 4, 10, 15), ON) == ("run", "connect")
    S.mark_handled(st, s, D(2027, 1, 4, 10, 15))
    assert S.decide(s, st, D(2027, 1, 4, 18), ON) == ("none", None)
    assert S.decide(s, st, D(2027, 1, 5, 9), ON) == ("run", "connect")     # still plugged in next day


def test_on_connect_every_time():
    s, st = mk(kind=S.ON_CONNECT, max_per_day=0, ac_only=False), {}
    assert S.decide(s, st, D(2027, 1, 4, 10), ON) == ("none", None)       # already there at enable time
    S.decide(s, st, D(2027, 1, 4, 11), {"dest": False, "ac": True})
    assert S.decide(s, st, D(2027, 1, 4, 11, 15), ON) == ("run", "connect")


def test_old_profiles_become_manual():
    assert S.normalized(None)["kind"] == S.MANUAL
    assert S.normalized({"kind": "weird"})["kind"] == S.MANUAL
