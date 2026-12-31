"""The single macOS background job that wakes the scheduler.

One job for all backups: launchd starts `Ancor --agent` every 15 minutes, at login and
whenever a disk is mounted. The agent decides what is due. Editing a backup never
needs to touch launchd; the job is only added when the first backup gets a schedule
and removed when none is left.
"""

import os
import plistlib
import subprocess
import sys

from . import config

LABEL = "com.wildgateway.ancor.agent"
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
INTERVAL = 15 * 60


def program_arguments():
    if getattr(sys, "frozen", False):          # inside Ancor.app
        return [sys.executable, "--agent"]
    entry = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ancor_app.py")
    return [sys.executable, entry, "--agent"]


def wanted_plist():
    os.makedirs(config.LOG_DIR, exist_ok=True)
    return {
        "Label": LABEL,
        "ProgramArguments": program_arguments(),
        "StartInterval": INTERVAL,
        "StartOnMount": True,
        "RunAtLoad": True,
        "ProcessType": "Standard",   # "Background" would throttle disk access and make backups very slow
        "Nice": 5,
        "StandardOutPath": os.path.join(config.LOG_DIR, "agent.log"),
        "StandardErrorPath": os.path.join(config.LOG_DIR, "agent.log"),
    }


def _launchctl(*args):
    try:
        return subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None


def installed():
    return os.path.isfile(PLIST)


def install():
    data = wanted_plist()
    try:
        with open(PLIST, "rb") as f:
            if plistlib.load(f) == data:
                return False                      # already right (also after moving the app: see sync)
    except (OSError, plistlib.InvalidFileException):
        pass
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    domain = f"gui/{os.getuid()}"
    _launchctl("bootout", f"{domain}/{LABEL}")
    with open(PLIST, "wb") as f:
        plistlib.dump(data, f)
    _launchctl("bootstrap", domain, PLIST)
    return True


def remove():
    if not installed():
        return False
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    try:
        os.remove(PLIST)
    except OSError:
        pass
    return True


def sync(profiles):
    """Add or remove the job so it matches the backups. Called by the window at start and on save."""
    if any(p.get("schedule", {}).get("kind", "manual") != "manual" for p in profiles):
        return install()
    return remove()
