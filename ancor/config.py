"""Profiles, preferences and history, stored as JSON in Application Support."""

import contextlib
import fcntl
import json
import os
import uuid
from datetime import datetime

from . import schedule as sched

DATA_DIR = os.path.expanduser("~/Library/Application Support/Ancor")
PROFILES_FILE = os.path.join(DATA_DIR, "profiles.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
STATE_FILE = os.path.join(DATA_DIR, "scheduler.json")    # what the scheduler already did
STATUS_FILE = os.path.join(DATA_DIR, "status.json")      # the backup running right now
LOCK_FILE = os.path.join(DATA_DIR, "run.lock")
LOG_DIR = os.path.expanduser("~/Library/Logs/Ancor")
LOG_FILE = os.path.join(LOG_DIR, "ancor.log")
LOG_MAX_BYTES = 5 * 1024 * 1024
HISTORY_PER_PROFILE = 300

# Always excluded, never shown to the user: macOS and NAS system files
BUILTIN_EXCLUDES = [
    ".DS_Store", "._*", ".Spotlight-V100", ".fseventsd", ".TemporaryItems",
    ".DocumentRevisions-V100", ".smbdelete*", "#snapshot",
    "@eaDir", "@tmp", "~$*",
]
# NAS recycle bins (UGREEN/Synology, QNAP): copied by default, can be turned off per backup
NAS_TRASH_PATTERNS = ["#recycle", "@Recycle"]
# Hidden from the editor when reading profiles saved by older versions
_LEGACY_HIDDEN = set(BUILTIN_EXCLUDES) | {"#recycle"}
# Pre-filled in the editor as an example the user can change
DEFAULT_EXCLUDES = [".Trashes"]

# What happens to files deleted (or replaced) at the source
DELETED_SAFETY = "safety"   # move to Ancor trash, keep N days
DELETED_KEEP = "keep"       # never remove from the backup
DELETED_MIRROR = "mirror"   # exact mirror: remove from the backup too


def new_profile():
    return {
        "id": uuid.uuid4().hex[:12],
        "name": "",
        "source": "",
        "share_url": "",
        "destination": "",
        "deleted_mode": DELETED_SAFETY,
        "retention_days": 30,
        "excludes": list(DEFAULT_EXCLUDES),
        "include_nas_trash": True,
        "schedule": sched.default_schedule(),
    }


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


class Store:
    """Keeps profiles and preferences in memory and saves them on change."""

    def __init__(self):
        data = _read_json(PROFILES_FILE, {})
        self.language = data.get("language", "auto")
        self.last_profile = data.get("last_profile")
        self.dismissed = data.get("dismissed", {})     # banner problems the user dismissed
        self.profiles = []
        for raw in data.get("profiles", []):
            p = new_profile()
            p.update(raw)
            # profiles saved by 1.0 have no schedule: they stay "manual only"
            p["schedule"] = sched.normalized(raw.get("schedule"))
            # profiles saved by 1.0.0 listed the system files too: hide them now
            p["excludes"] = [x for x in p.get("excludes", []) if x not in _LEGACY_HIDDEN]
            self.profiles.append(p)

    def save(self):
        _write_json(PROFILES_FILE, {
            "version": 2,
            "language": self.language,
            "last_profile": self.last_profile,
            "dismissed": self.dismissed,
            "profiles": self.profiles,
        })

    def get(self, profile_id):
        return next((p for p in self.profiles if p["id"] == profile_id), None)

    def upsert(self, profile):
        for i, p in enumerate(self.profiles):
            if p["id"] == profile["id"]:
                self.profiles[i] = profile
                break
        else:
            self.profiles.append(profile)
        self.last_profile = profile["id"]
        self.save()

    def delete(self, profile_id):
        self.profiles = [p for p in self.profiles if p["id"] != profile_id]
        if self.last_profile == profile_id:
            self.last_profile = self.profiles[0]["id"] if self.profiles else None
        self.save()


def history_for(profile_id):
    return _read_json(HISTORY_FILE, {}).get(profile_id, [])


def add_history(profile_id, entry):
    data = _read_json(HISTORY_FILE, {})
    runs = data.get(profile_id, [])
    runs.append(entry)
    data[profile_id] = runs[-HISTORY_PER_PROFILE:]
    _write_json(HISTORY_FILE, data)


def update_last_history(profile_id, changes):
    data = _read_json(HISTORY_FILE, {})
    runs = data.get(profile_id, [])
    if runs:
        runs[-1].update(changes)
        _write_json(HISTORY_FILE, data)


def all_history():
    return _read_json(HISTORY_FILE, {})


@contextlib.contextmanager
def state_lock():
    """Short lock around read-change-write of the scheduler state (GUI and agent share it)."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(STATE_FILE + ".lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def read_state():
    return _read_json(STATE_FILE, {})


def write_state(state):
    _write_json(STATE_FILE, state)


def update_state(profile_id, fn):
    """Run fn(state_of_profile) under the lock and save. Returns fn's result."""
    with state_lock():
        data = read_state()
        st = data.setdefault(profile_id, {})
        out = fn(st)
        write_state(data)
        return out


def read_status():
    return _read_json(STATUS_FILE, {})


def write_status(status):
    if status:
        _write_json(STATUS_FILE, status)
    else:
        try:
            os.remove(STATUS_FILE)
        except OSError:
            pass


def remove_history(profile_id):
    data = _read_json(HISTORY_FILE, {})
    if profile_id in data:
        del data[profile_id]
        _write_json(HISTORY_FILE, data)


def write_log(line, stamp=True):
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        if os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
            os.replace(LOG_FILE, LOG_FILE + ".1")
    except OSError:
        pass
    prefix = f"{datetime.now():%Y-%m-%d %H:%M:%S} " if stamp else ""
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(prefix + line + "\n")
