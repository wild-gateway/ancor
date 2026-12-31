"""'Uninstall Ancor…' dialog: moves Ancor's own files to the Trash. Never touches backups."""

import os
import shutil
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from . import APP_NAME, config
from .i18n import t

GRAY = "#8A9A9A"


def app_bundle():
    """Path of the running Ancor.app, if any."""
    for candidate in (sys.executable, os.path.abspath(sys.argv[0])):
        if ".app/Contents/" in candidate:
            return candidate.split(".app/Contents/")[0] + ".app"
    for path in ("/Applications/Ancor.app", os.path.expanduser("~/Applications/Ancor.app")):
        if os.path.isdir(path):
            return path
    return None


def code_folder():
    """The source folder of a development install (not inside an .app)."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if ".app/Contents/" in root or not os.path.isfile(os.path.join(root, "ancor_app.py")):
        return None
    return root


def move_to_trash(path):
    """Move to the macOS Trash (with "Put Back"). Never deletes permanently.

    Returns True on success, False if the item was left where it is.
    """
    safe = path.replace("\\", "\\\\").replace('"', '\\"')
    try:
        r = subprocess.run(["osascript", "-e",
                            f'tell application "Finder" to delete (POSIX file "{safe}" as alias)'],
                           capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and not os.path.exists(path):
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    trash = os.path.expanduser("~/.Trash")
    name = os.path.basename(path.rstrip("/"))
    stamp = f"{datetime.now():%Y-%m-%d %H.%M.%S}"
    target = os.path.join(trash, f"{name} {stamp}")
    n = 2
    while os.path.exists(target):
        target = os.path.join(trash, f"{name} {stamp} ({n})")
        n += 1
    try:
        shutil.move(path, target)
        return True
    except OSError:
        return False


class UninstallDialog(tk.Toplevel):
    def __init__(self, parent, on_done):
        super().__init__(parent)
        from .ui import light
        light(self)
        self.on_done = on_done
        self.title(t("un_title"))
        self.transient(parent)
        self.resizable(False, False)

        f = ttk.Frame(self, padding=18)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=t("un_intro"), wraplength=460).pack(anchor="w")

        self.items = []
        candidates = [
            ("un_app", app_bundle(), True),
            ("un_settings", config.DATA_DIR, True),
            ("un_logs", config.LOG_DIR, True),
            ("un_code", code_folder(), False),
        ]
        box = ttk.Frame(f)
        box.pack(fill="x", pady=12)
        for key, path, default in candidates:
            if not path or not os.path.exists(path):
                continue
            var = tk.BooleanVar(value=default)
            ttk.Checkbutton(box, text=t(key), variable=var).pack(anchor="w", pady=(6, 0))
            ttk.Label(box, text="    " + path.replace(os.path.expanduser("~"), "~"),
                      foreground=GRAY).pack(anchor="w")
            self.items.append((var, path))
        if code_folder():
            ttk.Label(f, text=t("un_code_warn"), foreground=GRAY, wraplength=460).pack(anchor="w")
        ttk.Label(f, text=t("un_safe"), wraplength=460).pack(anchor="w", pady=(10, 0))

        btns = ttk.Frame(f)
        btns.pack(anchor="e", pady=(16, 0))
        ttk.Button(btns, text=t("cancel"), command=self.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t("un_button"), command=self.run).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def run(self):
        chosen = [path for var, path in self.items if var.get()]
        if not chosen:
            return self.destroy()
        if not messagebox.askyesno(APP_NAME, t("un_confirm", n=len(chosen)), parent=self):
            return
        from . import launchd
        launchd.remove()          # the background job goes first, whatever else is chosen
        failed = [path for path in chosen if not move_to_trash(path)]
        if failed:
            messagebox.showwarning(APP_NAME, t("un_failed", paths="\n".join(failed)), parent=self)
        else:
            messagebox.showinfo(APP_NAME, t("un_done"), parent=self)
        self.destroy()
        self.on_done()
