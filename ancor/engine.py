"""Everything that touches disks and rsync. No GUI code here."""

import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from . import config

TRASH_DIR = ".ancor-trash"
TRASH_STAMP = "%Y-%m-%d_%H%M%S"
RSYNC_CANDIDATES = [
    os.environ.get("ANCOR_RSYNC", ""),
    os.path.join(getattr(sys, "_MEIPASS", ""), "ancor", "bin", "rsync") if getattr(sys, "_MEIPASS", None) else "",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "rsync"),
    "/opt/homebrew/bin/rsync",
    "/usr/local/bin/rsync",
    "/usr/bin/rsync",
]
RE_PROGRESS = re.compile(r"(\d+)%\s+(\S+/s)\s+(\d+:\d+:\d+)")
RE_PROGRESS_TAIL = re.compile(r"\((?:xfr#\d+, )?(?:to|ir)-chk=\d+/\d+\)\s*$")
RE_STATS = re.compile(r"^(Number of |Total |Literal data|Matched data|File list |sent [\d.,]+ bytes|total size is )")
RE_BYTES = re.compile(r"^Total transferred file size: ([\d.,]+)")
RE_MOUNT = re.compile(r"^(//|)(?:[^@\s]+@)?(\S+) on (/.+?) \((\w+)")

# rsync exit codes Ancor understands
OK, PARTIAL, VANISHED, STOPPED, DISK_FULL = 0, 23, 24, 20, 11


# --- rsync ----------------------------------------------------------------
def find_rsync():
    """Return the path of an rsync 3.x binary, or None."""
    for path in RSYNC_CANDIDATES:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            try:
                out = subprocess.run([path, "--version"], capture_output=True,
                                     text=True, timeout=5).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            m = re.search(r"rsync\s+version\s+v?(\d+)", out)
            if m and int(m.group(1)) >= 3:
                return path
    return None


# --- volumes --------------------------------------------------------------
def volume_root(path):
    """'/Volumes/Disk/a/b' -> '/Volumes/Disk'; paths on the boot disk -> None."""
    parts = os.path.abspath(path).split(os.sep)
    if len(parts) >= 3 and parts[1] == "Volumes":
        return os.sep.join(parts[:3])
    return None


def volume_mounted(path):
    root = volume_root(path)
    return root is None or os.path.ismount(root)


def source_available(path):
    return bool(path) and volume_mounted(path) and os.path.isdir(path)


def destination_available(path):
    """The disk must be mounted; the folder itself may not exist yet."""
    if not path or not volume_mounted(path):
        return False
    parent = path.rstrip(os.sep)
    while parent and not os.path.isdir(parent):
        parent = os.path.dirname(parent)
    return bool(parent)


def free_space(path):
    probe = path
    while probe and not os.path.isdir(probe):
        probe = os.path.dirname(probe)
    try:
        return shutil.disk_usage(probe).free
    except OSError:
        return None


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1000


def detect_share_url(path):
    """If path is on a mounted SMB/AFP share, return e.g. 'smb://host/Share'."""
    root = volume_root(path)
    if not root:
        return ""
    try:
        out = subprocess.run(["mount"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in out.splitlines():
        m = RE_MOUNT.match(line)
        if m and m.group(3) == root:
            fstype = m.group(4)
            scheme = {"smbfs": "smb", "afpfs": "afp", "nfs": "nfs"}.get(fstype)
            if scheme:
                return f"{scheme}://{m.group(2)}"
    return ""


def mount_share(url, mount_point, timeout=25):
    """Ask macOS to mount a network share (uses the Keychain password)."""
    safe = url.replace('"', "")
    try:
        subprocess.run(["osascript", "-e", f'mount volume "{safe}"'],
                       capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        pass
    deadline = time.time() + timeout
    while time.time() < deadline:
        if mount_point and os.path.ismount(mount_point):
            return True
        time.sleep(1)
    return bool(mount_point) and os.path.ismount(mount_point)


def eject(path):
    root = volume_root(path)
    if not root:
        return False, "not an external disk"
    try:
        r = subprocess.run(["diskutil", "eject", root], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def on_ac_power():
    """True on a desktop Mac or a MacBook plugged in. If unsure, True."""
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return "Battery Power" not in out


def open_full_disk_access():
    subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"])


def notify(title, message):
    msg = message.replace('"', "'")
    ttl = title.replace('"', "'")
    try:
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{ttl}"'],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


# --- safety checks ----------------------------------------------------------
def overlapping(a, b):
    a, b = os.path.realpath(a), os.path.realpath(b)
    try:
        common = os.path.commonpath([a, b])
    except ValueError:
        return False
    return common in (a, b)


def source_is_empty(path):
    try:
        with os.scandir(path) as it:
            return not any(not e.name.startswith(".") for e in it)
    except OSError:
        return True


def destination_has_files(path):
    try:
        with os.scandir(path) as it:
            return any(e.name not in (TRASH_DIR,) and not e.name.startswith(".") for e in it)
    except OSError:
        return False


# --- trash ---------------------------------------------------------------
def trash_root(profile):
    return os.path.join(profile["destination"], TRASH_DIR)


def cleanup_trash(profile, now=None):
    """Delete trash folders older than retention_days. Returns how many."""
    days = int(profile.get("retention_days") or 0)
    root = trash_root(profile)
    if days <= 0 or not os.path.isdir(root):
        return 0
    limit = (now or datetime.now()) - timedelta(days=days)
    removed = 0
    for name in os.listdir(root):
        try:
            stamp = datetime.strptime(name, TRASH_STAMP)
        except ValueError:
            continue
        if stamp < limit:
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)
            removed += 1
    return removed


def remove_if_empty(path):
    try:
        os.rmdir(path)
    except OSError:
        pass


# --- command -------------------------------------------------------------
def build_command(rsync, profile, run_stamp):
    src = profile["source"].rstrip(os.sep) + os.sep
    dst = profile["destination"].rstrip(os.sep) + os.sep
    cmd = [rsync, "-rlt", "--modify-window=2", "--no-inc-recursive",
           "--info=progress2,name1,del1", "--stats", f"--exclude=/{TRASH_DIR}/"]
    mode = profile.get("deleted_mode", config.DELETED_SAFETY)
    trash_run = None
    if mode == config.DELETED_SAFETY:
        trash_run = os.path.join(trash_root(profile), run_stamp)
        cmd += ["--delete", "--backup", f"--backup-dir={trash_run}"]
    elif mode == config.DELETED_MIRROR:
        cmd += ["--delete"]
    patterns = list(config.BUILTIN_EXCLUDES)
    if not profile.get("include_nas_trash", True):
        patterns += config.NAS_TRASH_PATTERNS
    for pattern in patterns + list(profile.get("excludes", [])):
        pattern = pattern.strip()
        if pattern:
            cmd.append(f"--exclude={pattern}")
    cmd += [src, dst]
    return cmd, trash_run


class Runner:
    """Runs one rsync process and reports events through a callback.

    Events: ("progress", (pct, speed, eta)), ("line", text), ("done", code)
    """

    def __init__(self, cmd, on_event):
        self.cmd = cmd
        self.on_event = on_event
        self.proc = None
        self.paused = False
        self.stopped = False
        self.files = 0
        self.errors = 0
        self.denied = False
        self.bytes = 0
        self.error_lines = []
        self.last_file = ""

    def start(self):
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, start_new_session=True,
                                     env={**os.environ, "LC_ALL": "C"})
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = b""
        fd = self.proc.stdout.fileno()
        while True:
            chunk = os.read(fd, 8192)
            if not chunk:
                break
            buf += chunk
            parts = re.split(rb"[\r\n]", buf)
            buf = parts.pop()
            for raw in parts:
                self._handle(raw.decode("utf-8", errors="replace").strip())
        if buf:
            self._handle(buf.decode("utf-8", errors="replace").strip())
        self.on_event("done", self.proc.wait())

    def _handle(self, line):
        if not line:
            return
        m = RE_PROGRESS.search(line)
        if m:
            self.on_event("progress", (int(m.group(1)), m.group(2), m.group(3)))
            return
        if RE_PROGRESS_TAIL.search(line):
            return
        b = RE_BYTES.match(line)
        if b:
            self.bytes = int(re.sub(r"[.,]", "", b.group(1)))
        if RE_STATS.match(line):
            self.on_event("line", line)
            return
        if line.startswith("rsync:") or line.startswith("rsync error"):
            self.errors += 1
            if len(self.error_lines) < 5:
                self.error_lines.append(line[:300])
            if "Operation not permitted" in line:
                self.denied = True
        elif not line.endswith("/") and not line.startswith("deleting "):
            self.files += 1
            self.last_file = line
        self.on_event("line", line)

    def _signal(self, sig):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), sig)
            except (ProcessLookupError, PermissionError):
                pass

    def pause(self):
        self._signal(signal.SIGSTOP)
        self.paused = True

    def resume(self):
        self._signal(signal.SIGCONT)
        self.paused = False

    def stop(self):
        self.stopped = True
        if self.paused:
            self.resume()
        self._signal(signal.SIGINT)

    def kill(self):
        self._signal(signal.SIGKILL)

    def running(self):
        return self.proc is not None and self.proc.poll() is None
