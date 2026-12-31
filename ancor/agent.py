"""Ancor without a window: runs backups for the scheduler and for "Run now".

    Ancor --agent        one scheduler round (started by launchd every 15 minutes,
                         at login and whenever a disk is mounted)
    Ancor --run <id>     run one backup now (used by the window too)

No Tkinter here: nothing appears in the Dock.
"""

import fcntl
import os
import signal
import sys
import time
from datetime import datetime

from . import APP_NAME, config, engine
from . import schedule as sched
from .i18n import set_language, t

# results stored in the history (same keys as the window uses)
SKIPPED = "res_skipped"


def result_key(code, stopped):
    if stopped or code == engine.STOPPED:
        return "res_stopped"
    return {engine.OK: "res_ok", engine.VANISHED: "res_vanished",
            engine.PARTIAL: "res_partial", engine.DISK_FULL: "res_full"}.get(code, "res_error")


def is_problem(key):
    return key in ("res_partial", "res_full", "res_error", SKIPPED)


# --- the global run lock: one backup at a time, the others wait in line ----------
class RunLock:
    def __init__(self):
        os.makedirs(config.DATA_DIR, exist_ok=True)
        self.fh = open(config.LOCK_FILE, "w")

    def acquire(self, wait=True):
        flags = fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB)
        try:
            fcntl.flock(self.fh, flags)
            return True
        except BlockingIOError:
            return False

    def release(self):
        fcntl.flock(self.fh, fcntl.LOCK_UN)


# --- availability -----------------------------------------------------------------
def prepare(profile):
    """Make sure source and destination are there. Returns None or a reason key."""
    if not engine.source_available(profile["source"]):
        if profile.get("share_url") and not engine.volume_mounted(profile["source"]):
            engine.mount_share(profile["share_url"], engine.volume_root(profile["source"]))
        if not engine.source_available(profile["source"]):
            return "why_src"
    if not engine.destination_available(profile["destination"]):
        return "why_dst"
    if engine.overlapping(profile["source"], profile["destination"]):
        return "why_overlap"
    os.makedirs(profile["destination"], exist_ok=True)
    if engine.source_is_empty(profile["source"]) and engine.destination_has_files(profile["destination"]):
        return "why_empty"
    return None


def skip_entry(profile, trigger, reason, when=None):
    return {"start": (when or datetime.now()).isoformat(timespec="seconds"), "result": SKIPPED,
            "reason": reason, "trigger": trigger, "files": 0, "seconds": 0, "bytes": 0, "retries": []}


# --- one backup ---------------------------------------------------------------------
class Job:
    def __init__(self, profile, trigger):
        self.p = profile
        self.trigger = trigger
        self.runner = None
        self.status = {}
        self._last_write = 0

    def _status(self, force=False, **kw):
        self.status.update(kw)
        now = time.monotonic()
        if force or now - self._last_write > 0.5:
            config.write_status(self.status)
            self._last_write = now

    def run(self, rsync):
        """Returns the history entry (already saved)."""
        p = self.p
        start = datetime.now()
        self._status(force=True, profile=p["id"], name=p["name"], pid=os.getpid(), phase="comparing",
                     trigger=self.trigger, started=start.isoformat(timespec="seconds"),
                     pct=0, speed="", eta="", files=0, file="")
        stamp = start.strftime(engine.TRASH_STAMP)
        cmd, trash_run = engine.build_command(rsync, p, stamp)
        config.write_log(t("run_start", name=p["name"], when=start.strftime("%d/%m/%Y %H:%M"))
                         + f" [{self.trigger}]")
        config.write_log("rsync " + " ".join(cmd[1:]))
        t0 = time.monotonic()
        done = {}
        log = open(config.LOG_FILE, "a", encoding="utf-8")

        def on_event(kind, data):
            if kind == "progress":
                pct, speed, eta = data
                self._status(phase="copying", pct=pct, speed=speed, eta=eta, files=self.runner.files)
            elif kind == "line":
                log.write(data + "\n")
                if self.runner.last_file == data:
                    self._status(file=data[-160:], files=self.runner.files)
            elif kind == "done":
                done["code"] = data

        self.runner = engine.Runner(cmd, on_event)
        self.runner.start()
        while "code" not in done:
            time.sleep(0.2)
        log.close()
        code = done["code"]
        key = result_key(code, self.runner.stopped)
        seconds = time.monotonic() - t0
        if trash_run:
            engine.remove_if_empty(trash_run)
            engine.remove_if_empty(engine.trash_root(p))
        if code in (engine.OK, engine.VANISHED, engine.PARTIAL) and p["deleted_mode"] == config.DELETED_SAFETY:
            removed = engine.cleanup_trash(p)
            if removed:
                config.write_log(t("trash_cleaned", n=removed, days=p["retention_days"]))
        entry = {"start": start.isoformat(timespec="seconds"), "end": datetime.now().isoformat(timespec="seconds"),
                 "result": key, "code": code, "trigger": self.trigger, "files": self.runner.files,
                 "seconds": round(seconds), "bytes": self.runner.bytes, "errors": self.runner.error_lines,
                 "denied": self.runner.denied}
        config.add_history(p["id"], entry)
        config.write_log(t("run_end", result=t(key, code=code), files=self.runner.files,
                           duration=f"{round(seconds)}s"))
        config.write_status({})
        return entry

    def stop(self):
        if self.runner:
            self.runner.stop()


def finish_notifications(profile, entry):
    s = profile["schedule"]
    key = entry["result"]
    if key in ("res_ok", "res_vanished"):
        if s.get("eject_after") and engine.volume_root(profile["destination"]):
            ok, _ = engine.eject(profile["destination"])
            entry["ejected"] = ok
        if s.get("notify_success"):
            engine.notify(APP_NAME, t("n_ok", name=profile["name"], files=entry["files"]))
    elif key == "res_stopped":
        pass
    elif entry.get("denied"):
        engine.notify(APP_NAME, t("n_denied", name=profile["name"]))
    else:
        engine.notify(APP_NAME, t("n_problem", name=profile["name"], result=t(key, code=entry.get("code", "?"))))


# --- entry points ------------------------------------------------------------------------
_current = {}


def _on_signal(signum, _frame):
    job = _current.get("job")
    if job:
        job.stop()
    else:
        sys.exit(0)


def _setup():
    store = config.Store()
    set_language(store.language)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    return store


def run_now(profile_id):
    """'Run now' from the window: waits in line if another backup is running."""
    store = _setup()
    p = store.get(profile_id)
    if not p:
        return 2
    rsync = engine.find_rsync()
    if not rsync:
        config.add_history(p["id"], skip_entry(p, "manual", "why_rsync"))
        return 3
    lock = RunLock()
    if not lock.acquire(wait=False):
        config.write_status({"queued": [p["id"]], **config.read_status()})
        lock.acquire(wait=True)
    try:
        why = prepare(p)
        if why:
            config.add_history(p["id"], skip_entry(p, "manual", why))
            return 4
        job = Job(p, "manual")
        _current["job"] = job
        entry = job.run(rsync)
        _current.pop("job", None)
        finish_notifications(p, entry)
        return 0
    finally:
        lock.release()


def _env(p):
    return {"dest": engine.destination_available(p["destination"]), "ac": engine.on_ac_power()}


def tick(now_fn=datetime.now):
    """One scheduler round. Runs every due backup, one after the other."""
    store = _setup()
    lock = RunLock()
    tick_start = now_fn()   # lateness is measured from here, even if we wait in line
    lock.acquire(wait=True)
    try:
        rsync = engine.find_rsync()
        done = set()
        while True:
            store = config.Store()
            due = None
            for p in store.profiles:
                if p["id"] in done:
                    continue
                s = p["schedule"]
                env = _env(p)
                now = now_fn()

                def decide(st, s=s, env=env, now=now):
                    return sched.decide(s, st, now, env, tick_start)

                action, info = config.update_state(p["id"], decide)
                if action == "skip":
                    config.add_history(p["id"], skip_entry(p, "scheduled", "why_" + info,
                                                           when=_slot_time(p["id"])))
                    config.update_state(p["id"], lambda st, s=s, now=now: sched.mark_handled(st, s, now))
                    engine.notify(APP_NAME, t("n_skipped", name=p["name"], why=t("why_" + info)))
                elif info == "gave_up":
                    engine.notify(APP_NAME, t("n_gave_up", name=p["name"]))
                if action == "run":
                    due = (p, info)
                    break
            if not due:
                return 0
            p, trigger = due
            done.add(p["id"])
            s, now = p["schedule"], now_fn()
            why = prepare(p) if rsync else "why_rsync"
            if why:
                _handle_unavailable(p, s, trigger, why, now)
                continue
            config.update_state(p["id"], lambda st, s=s, now=now: (sched.mark_handled(st, s, now),
                                                                   sched.clear_retry(st)))
            job = Job(p, trigger)
            _current["job"] = job
            entry = job.run(rsync)
            _current.pop("job", None)
            finish_notifications(p, entry)
    finally:
        lock.release()


def _slot_time(profile_id):
    st = config.read_state().get(profile_id, {})
    return datetime.fromisoformat(st["slot"]) if st.get("slot") else None


def _handle_unavailable(p, s, trigger, why, now):
    """A disk or the NAS was missing. Record it, maybe plan a retry, tell the user."""
    retries_left = config.update_state(p["id"], lambda st: (sched.mark_handled(st, s, now),
                                                            sched.plan_retry(st, s, now))[1])
    if trigger == "retry":
        config.update_last_history(p["id"], {"retries": _retries(p["id"]) + [now.isoformat(timespec="seconds")],
                                             "reason": why})
        if not retries_left:
            engine.notify(APP_NAME, t("n_gave_up", name=p["name"]))
        return
    config.add_history(p["id"], skip_entry(p, trigger, why, when=_slot_time(p["id"]) or now))
    msg = t("n_skipped", name=p["name"], why=t(why))
    if retries_left:
        msg += " " + t("n_retry")
    engine.notify(APP_NAME, msg)


def _retries(profile_id):
    runs = config.history_for(profile_id)
    return list(runs[-1].get("retries", [])) if runs else []


def main(argv):
    if argv[:1] == ["--agent"]:
        return tick()
    if argv[:1] == ["--run"] and len(argv) > 1:
        return run_now(argv[1])
    return 1
