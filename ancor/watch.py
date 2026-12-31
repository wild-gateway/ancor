"""Disk checks away from the window.

A NAS share that stopped answering (after sleep, Wi-Fi changes…) can make a simple
"is this folder there?" take tens of seconds. The window must never wait for that, so
every disk check runs here, in the background, with a time limit.
"""

import os
import shutil
import threading

from . import engine

TIMEOUT = 3.0     # seconds: slower than this counts as "not reachable"
EVERY = 4.0       # seconds between rounds


def quick(fn, *args, timeout=TIMEOUT, default=None):
    """Run fn(*args) in a helper thread; give up after `timeout` seconds."""
    box = {}

    def work():
        try:
            box["v"] = fn(*args)
        except Exception:          # noqa: BLE001 - a failing check just means "not available"
            box["v"] = default
    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(timeout)
    return box.get("v", default)


def _probe(dst):
    if not engine.destination_available(dst):
        return {"dest": False}
    probe = dst
    while probe and not os.path.isdir(probe):
        probe = os.path.dirname(probe)
    u = shutil.disk_usage(probe)
    return {"dest": True, "free": u.free, "total": u.total, "used": u.used}


def _visible(data):
    """Only what the window shows: free bytes change all the time during a copy."""
    return {k: (v.get("dest"), round(100 * v["used"] / v["total"]) if v.get("total") else None)
            for k, v in data.items()}


class DiskWatch(threading.Thread):
    def __init__(self, get_profiles):
        super().__init__(daemon=True)
        self.get_profiles = get_profiles
        self.data = {}          # destination path -> {"dest": bool, "free", "total", "used"}
        self.sources = {}       # source path -> True / False
        self.version = 0
        self.ready = False
        self._wake = threading.Event()

    def run(self):
        while True:
            try:
                profiles = list(self.get_profiles())
            except Exception:       # noqa: BLE001
                profiles = []
            paths = {p["destination"] for p in profiles if p.get("destination")}
            srcs = {p["source"] for p in profiles if p.get("source")}
            new = {path: quick(_probe, path, default={"dest": False, "slow": True}) for path in paths}
            new_src = {path: bool(quick(engine.source_available, path, default=False)) for path in srcs}
            changed = _visible(new) != _visible(self.data) or new_src != self.sources
            self.data, self.sources = new, new_src
            if changed:
                self.version += 1
            self.ready = True
            self._wake.wait(EVERY)
            self._wake.clear()

    def poke(self):
        self._wake.set()

    def dest(self, path):
        return bool(self.data.get(path, {}).get("dest"))

    def source(self, path):
        """True / False, or None while the first check is still running."""
        return self.sources.get(path)

    def info(self, path):
        return self.data.get(path, {})
