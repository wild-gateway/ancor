"""Ancor main window (Tkinter)."""

import copy
import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__, config, engine
from .i18n import set_language, t
from .uninstall import UninstallDialog

GREEN, RED, GRAY = "#2EC4B6", "#FF6B5B", "#8A9A9A"
GREEN_TEXT, BLUE, ORANGE = "#16A34A", "#2EA3C4", "#E0A100"
LED_COLORS = {  # (ring, body, highlight)
    "on": ("#0E8F6E", "#22C55E", "#BBF7D0"),
    "off": ("#9F1D1D", "#EF4444", "#FECACA"),
    "idle": ("#4B5563", "#9CA3AF", "#E5E7EB"),
}


class Led(tk.Canvas):
    """A small round LED: green (on), red (off) or gray (idle)."""

    SIZE = 18

    def __init__(self, parent):
        bg = ttk.Style().lookup("TFrame", "background") or parent.winfo_toplevel().cget("bg")
        super().__init__(parent, width=self.SIZE, height=self.SIZE, highlightthickness=0, bd=0)
        try:
            self.configure(bg=bg)
        except tk.TclError:
            pass
        self._led = None
        self.set("idle")

    def set(self, state):
        if state == self._led:
            return
        self._led = state
        ring, body, light = LED_COLORS[state]
        n = self.SIZE
        self.delete("all")
        self.create_oval(1, 1, n - 1, n - 1, fill=ring, outline="")
        self.create_oval(3, 3, n - 3, n - 3, fill=body, outline="")
        self.create_oval(5, 4, n / 2, n / 2 - 1, fill=light, outline="")
LOG_LINES_MAX = 800


def fmt_duration(seconds):
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def result_key(code, stopped):
    if stopped or code == engine.STOPPED:
        return "res_stopped"
    return {engine.OK: "res_ok", engine.VANISHED: "res_vanished",
            engine.PARTIAL: "res_partial", engine.DISK_FULL: "res_full"}.get(code, "res_error")


def result_text(entry):
    return t(entry.get("result", "res_error"), code=entry.get("code", "?"))


# --- Profile editor ---------------------------------------------------------
class ProfileDialog(tk.Toplevel):
    def __init__(self, parent, profile, is_new, on_save):
        super().__init__(parent)
        self.profile = profile
        self.on_save = on_save
        self.title(t("title_new") if is_new else t("title_edit"))
        self.resizable(True, False)
        self.transient(parent)

        f = ttk.Frame(self, padding=18)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)

        self.v_name = tk.StringVar(value=profile["name"])
        self.v_src = tk.StringVar(value=profile["source"])
        self.v_url = tk.StringVar(value=profile["share_url"])
        self.v_dst = tk.StringVar(value=profile["destination"])
        self.v_mode = tk.StringVar(value=profile["deleted_mode"])
        self.v_days = tk.StringVar(value=str(profile["retention_days"]))
        self.v_nas_trash = tk.BooleanVar(value=profile.get("include_nas_trash", True))

        r = 0
        ttk.Label(f, text=t("name")).grid(row=r, column=0, sticky="w", pady=4)
        ttk.Entry(f, textvariable=self.v_name, width=46).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(f, text=t("name_hint"), foreground=GRAY).grid(row=r, column=1, columnspan=2, sticky="w")

        r += 1
        ttk.Label(f, text=t("source")).grid(row=r, column=0, sticky="w", pady=(12, 4))
        ttk.Entry(f, textvariable=self.v_src).grid(row=r, column=1, sticky="ew", pady=(12, 4))
        ttk.Button(f, text=t("choose"), command=self.choose_src).grid(row=r, column=2, padx=(8, 0), pady=(12, 4))

        r += 1
        ttk.Label(f, text=t("share_url")).grid(row=r, column=0, sticky="w", pady=4)
        ttk.Entry(f, textvariable=self.v_url).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1
        ttk.Label(f, text=t("share_hint"), foreground=GRAY, wraplength=420).grid(
            row=r, column=1, columnspan=2, sticky="w")

        r += 1
        ttk.Label(f, text=t("destination")).grid(row=r, column=0, sticky="w", pady=(12, 4))
        ttk.Entry(f, textvariable=self.v_dst).grid(row=r, column=1, sticky="ew", pady=(12, 4))
        ttk.Button(f, text=t("choose"), command=self.choose_dst).grid(row=r, column=2, padx=(8, 0), pady=(12, 4))

        r += 1
        box = ttk.LabelFrame(f, text=t("deleted_title"), padding=10)
        box.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(16, 4))
        line = ttk.Frame(box)
        line.pack(anchor="w")
        ttk.Radiobutton(line, text=t("del_safety_a"), value=config.DELETED_SAFETY,
                        variable=self.v_mode).pack(side="left")
        ttk.Spinbox(line, from_=1, to=3650, width=5, textvariable=self.v_days).pack(side="left", padx=6)
        ttk.Label(line, text=t("del_safety_b")).pack(side="left")
        ttk.Radiobutton(box, text=t("del_keep"), value=config.DELETED_KEEP,
                        variable=self.v_mode).pack(anchor="w", pady=(6, 0))
        ttk.Radiobutton(box, text=t("del_mirror"), value=config.DELETED_MIRROR,
                        variable=self.v_mode).pack(anchor="w", pady=(6, 0))

        r += 1
        ttk.Checkbutton(f, text=t("nas_trash"), variable=self.v_nas_trash).grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(12, 0))
        r += 1
        ttk.Label(f, text=t("nas_trash_hint"), foreground=GRAY, wraplength=520).grid(
            row=r, column=0, columnspan=3, sticky="w", padx=(22, 0))

        r += 1
        ttk.Label(f, text=t("excludes")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(12, 4))
        r += 1
        self.txt_ex = tk.Text(f, height=4, width=50, font=("Menlo", 10),
                              highlightthickness=0, borderwidth=0, padx=6, pady=4)
        self.txt_ex.grid(row=r, column=0, columnspan=3, sticky="ew")
        self.txt_ex.insert("1.0", "\n".join(profile.get("excludes", [])))
        r += 1
        ttk.Label(f, text=t("excludes_hint"), foreground=GRAY, wraplength=520).grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(4, 0))

        r += 1
        btns = ttk.Frame(f)
        btns.grid(row=r, column=0, columnspan=3, sticky="e", pady=(16, 0))
        ttk.Button(btns, text=t("cancel"), command=self.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t("save"), command=self.save).pack(side="left")

        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.focus_force()

    def _initial_dir(self, current):
        if current and os.path.isdir(current):
            return current
        return "/Volumes" if os.path.isdir("/Volumes") else os.path.expanduser("~")

    def choose_src(self):
        path = filedialog.askdirectory(parent=self, initialdir=self._initial_dir(self.v_src.get()))
        if path:
            self.v_src.set(path)
            if not self.v_url.get().strip():
                self.v_url.set(engine.detect_share_url(path))
            if not self.v_name.get().strip():
                self.v_name.set(os.path.basename(path.rstrip("/")) or path)

    def choose_dst(self):
        path = filedialog.askdirectory(parent=self, initialdir=self._initial_dir(self.v_dst.get()))
        if path:
            src_name = os.path.basename(self.v_src.get().rstrip("/"))
            # Choosing a whole disk: put the copy in a sub-folder named like the source
            if src_name and engine.volume_root(path) == path.rstrip("/"):
                path = os.path.join(path, src_name)
            self.v_dst.set(path)

    def save(self):
        name, src, dst = self.v_name.get().strip(), self.v_src.get().strip(), self.v_dst.get().strip()
        if not name:
            return messagebox.showwarning(APP_NAME, t("err_name"), parent=self)
        if not src or not dst:
            return messagebox.showwarning(APP_NAME, t("err_paths"), parent=self)
        if engine.overlapping(src, dst):
            return messagebox.showwarning(APP_NAME, t("err_overlap"), parent=self)
        try:
            days = int(self.v_days.get())
            assert 1 <= days <= 3650
        except (ValueError, AssertionError):
            return messagebox.showwarning(APP_NAME, t("err_days"), parent=self)
        mode = self.v_mode.get()
        if (mode == config.DELETED_MIRROR and self.profile["deleted_mode"] != config.DELETED_MIRROR
                and not messagebox.askyesno(APP_NAME, t("mirror_warn"), parent=self)):
            return
        excludes = [x.strip() for x in self.txt_ex.get("1.0", "end").splitlines() if x.strip()]
        self.profile.update(name=name, source=src, destination=dst, share_url=self.v_url.get().strip(),
                            deleted_mode=mode, retention_days=days, excludes=excludes,
                            include_nas_trash=self.v_nas_trash.get())
        self.on_save(self.profile)
        self.destroy()


# --- History --------------------------------------------------------------
class HistoryDialog(tk.Toplevel):
    def __init__(self, parent, profile):
        super().__init__(parent)
        self.title(t("history_title", name=profile["name"]))
        self.transient(parent)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        cols = ("date", "result", "duration", "files")
        tree = ttk.Treeview(f, columns=cols, show="headings", height=14)
        for col, key, width in zip(cols, ("col_date", "col_result", "col_duration", "col_files"),
                                   (150, 340, 80, 80)):
            tree.heading(col, text=t(key))
            tree.column(col, width=width, anchor="w" if col in ("date", "result") else "e")
        tree.pack(fill="both", expand=True)
        runs = list(reversed(config.history_for(profile["id"])))
        for run in runs:
            when = datetime.fromisoformat(run["start"]).strftime("%d/%m/%Y %H:%M")
            tree.insert("", "end", values=(when, result_text(run), fmt_duration(run.get("seconds", 0)),
                                           run.get("files", 0)))
        if not runs:
            ttk.Label(f, text=t("history_empty"), foreground=GRAY).pack(pady=8)
        ttk.Button(f, text=t("close"), command=self.destroy).pack(anchor="e", pady=(10, 0))
        self.bind("<Escape>", lambda e: self.destroy())


# --- Main window ------------------------------------------------------------
class AncorApp:
    def __init__(self, root):
        self.root = root
        self.store = config.Store()
        set_language(self.store.language)
        self.rsync = engine.find_rsync()
        self.events = queue.Queue()
        self.runner = None
        self.run = {}
        self.pending_log = []
        self.ids = []

        root.title(APP_NAME)
        root.geometry("720x640")
        root.minsize(640, 560)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        try:
            root.createcommand("tk::mac::Quit", self.quit)
            root.createcommand("tkAboutDialog", self.about)
        except tk.TclError:
            pass

        self._build_menu()
        self._build_ui()
        self.reload_profiles()
        if not self.rsync:
            self.log(t("rsync_missing").replace("\n\n", " ").replace("\n", " "))
        root.after(100, self.poll)
        root.after(3000, self.tick)

    # ---- layout ------------------------------------------------------------
    def _build_menu(self):
        bar = tk.Menu(self.root)
        app_menu = tk.Menu(bar, name="apple")
        app_menu.add_command(label=f"About {APP_NAME}", command=self.about)
        app_menu.add_separator()
        app_menu.add_command(label=t("un_menu"), command=self.uninstall)
        bar.add_cascade(menu=app_menu)

        m = tk.Menu(bar, tearoff=0)
        m.add_command(label=t("new"), command=self.new_profile, accelerator="Cmd+N")
        m.add_command(label=t("edit"), command=self.edit_profile, accelerator="Cmd+E")
        m.add_command(label=t("delete"), command=self.delete_profile)
        m.add_command(label=t("history"), command=self.show_history)
        m.add_separator()
        m.add_command(label=t("open_log"), command=self.open_log)
        bar.add_cascade(label=t("menu_backup"), menu=m)

        self.v_lang = tk.StringVar(value=self.store.language)
        lm = tk.Menu(bar, tearoff=0)
        for value, label in (("auto", t("lang_auto")), ("en", "English"), ("it", "Italiano")):
            lm.add_radiobutton(label=label, value=value, variable=self.v_lang, command=self.change_language)
        bar.add_cascade(label=t("menu_language"), menu=lm)
        self.root.configure(menu=bar)
        self.root.bind_all("<Command-n>", lambda e: self.new_profile())
        self.root.bind_all("<Command-e>", lambda e: self.edit_profile())

    def _build_ui(self):
        body = ttk.Frame(self.root, padding=18)
        body.pack(fill="both", expand=True)

        head = ttk.Frame(body)
        head.pack(fill="x")
        ttk.Label(head, text=APP_NAME, font=("Helvetica", 24, "bold")).pack(side="left")
        ttk.Label(head, text="  " + t("tagline"), foreground=GRAY).pack(side="left", pady=(8, 0))

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(14, 6))
        ttk.Label(row, text=t("backup")).pack(side="left")
        self.cb = ttk.Combobox(row, state="readonly")
        self.cb.pack(side="left", padx=8, fill="x", expand=True)
        self.cb.bind("<<ComboboxSelected>>", self.on_select)
        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(0, 8))
        self.btn_new = ttk.Button(actions, text=t("new"), command=self.new_profile)
        self.btn_edit = ttk.Button(actions, text=t("edit"), command=self.edit_profile)
        self.btn_del = ttk.Button(actions, text=t("delete"), command=self.delete_profile)
        self.btn_hist = ttk.Button(actions, text=t("history"), command=self.show_history)
        for b in (self.btn_new, self.btn_edit, self.btn_del, self.btn_hist):
            b.pack(side="left", padx=(0, 6))

        card = ttk.Frame(body)
        card.pack(fill="x", pady=(6, 0))
        card.columnconfigure(1, weight=1)
        self.dot_src = Led(card)
        self.dot_src.grid(row=0, column=0, padx=(0, 8))
        self.lbl_src = ttk.Label(card, text="")
        self.lbl_src.grid(row=0, column=1, sticky="w")
        self.btn_connect = ttk.Button(card, text=t("connect"), command=lambda: self.connect(False))
        self.btn_connect.grid(row=0, column=2, padx=(8, 0))
        self.dot_dst = Led(card)
        self.dot_dst.grid(row=1, column=0, padx=(0, 8), pady=(6, 0))
        self.lbl_dst = ttk.Label(card, text="")
        self.lbl_dst.grid(row=1, column=1, sticky="w", pady=(6, 0))
        self.btn_eject = ttk.Button(card, text=t("eject"), command=self.eject)
        self.btn_eject.grid(row=1, column=2, padx=(8, 0), pady=(6, 0))

        self.lbl_last = ttk.Label(body, text="", foreground=GRAY)
        self.lbl_last.pack(anchor="w", pady=(10, 0))

        ttk.Separator(body).pack(fill="x", pady=12)
        self.bar = ttk.Progressbar(body, maximum=100, mode="determinate")
        self.bar.pack(fill="x")
        self.lbl_progress = ttk.Label(body, text=t("ready"), font=("Helvetica", 15, "bold"))
        self.lbl_progress.pack(anchor="w", pady=(8, 0))
        self.lbl_file = ttk.Label(body, text="", foreground=GRAY)
        self.lbl_file.pack(anchor="w")

        btns = ttk.Frame(body)
        btns.pack(fill="x", pady=12)
        self.btn_start = ttk.Button(btns, text=t("start"), command=self.start)
        self.btn_start.pack(side="left")
        self.btn_pause = ttk.Button(btns, text=t("pause"), command=self.toggle_pause)
        self.btn_pause.pack(side="left", padx=8)
        self.btn_stop = ttk.Button(btns, text=t("stop"), command=self.stop)
        self.btn_stop.pack(side="left")

        ttk.Label(body, text=t("log")).pack(anchor="w")
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.txt = tk.Text(frame, height=10, wrap="none", font=("Menlo", 10), state="disabled",
                           highlightthickness=0, borderwidth=0, padx=8, pady=6)
        sb = ttk.Scrollbar(frame, command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    # ---- helpers -----------------------------------------------------------
    def current(self):
        i = self.cb.current()
        return self.store.get(self.ids[i]) if 0 <= i < len(self.ids) else None

    def busy(self):
        return self.runner is not None

    def log(self, line, to_file=True):
        self.txt.configure(state="normal")
        self.txt.insert("end", line + "\n")
        self._trim_log()
        self.txt.see("end")
        self.txt.configure(state="disabled")
        if to_file:
            config.write_log(line)

    def _trim_log(self):
        lines = int(self.txt.index("end-1c").split(".")[0])
        if lines > LOG_LINES_MAX:
            self.txt.delete("1.0", f"{lines - LOG_LINES_MAX}.0")

    def reload_profiles(self, select_id=None):
        self.ids = [p["id"] for p in self.store.profiles]
        self.cb["values"] = [p["name"] for p in self.store.profiles]
        target = select_id or self.store.last_profile
        if target in self.ids:
            self.cb.current(self.ids.index(target))
        elif self.ids:
            self.cb.current(0)
        else:
            self.cb.set("")
        self.refresh()

    def on_select(self, _event=None):
        p = self.current()
        if p:
            self.store.last_profile = p["id"]
            self.store.save()
        self.refresh()

    def refresh(self):
        p = self.current()
        busy = self.busy()
        has = p is not None
        for b in (self.btn_edit, self.btn_del, self.btn_hist):
            b.state(["!disabled"] if has and not busy else ["disabled"])
        self.btn_new.state(["disabled"] if busy else ["!disabled"])
        self.cb.state(["disabled"] if busy else ["readonly"])
        self.btn_start.state(["!disabled"] if has and not busy else ["disabled"])
        self.btn_pause.state(["!disabled"] if busy else ["disabled"])
        self.btn_stop.state(["!disabled"] if busy else ["disabled"])
        self.btn_pause.configure(text=t("resume") if busy and self.runner.paused else t("pause"))

        if not has:
            self.lbl_src.configure(text="")
            self.lbl_dst.configure(text="")
            self.dot_src.set("idle")
            self.dot_dst.set("idle")
            self.btn_connect.state(["disabled"])
            self.btn_eject.state(["disabled"])
            self.lbl_last.configure(text=t("no_profiles"))
            return

        src_ok = engine.source_available(p["source"])
        self.dot_src.set("on" if src_ok else "off")
        self.lbl_src.configure(text=f"{t('source')}: {p['source']}  —  "
                                    f"{t('available') if src_ok else t('not_available')}")
        self.btn_connect.state(["!disabled"] if (not src_ok and p["share_url"] and not busy) else ["disabled"])

        dst_ok = engine.destination_available(p["destination"])
        if dst_ok:
            free = engine.free_space(p["destination"])
            state = t("free", size=engine.human_size(free)) if free is not None else t("available")
        else:
            state = t("not_connected")
        self.dot_dst.set("on" if dst_ok else "off")
        self.lbl_dst.configure(text=f"{t('destination')}: {p['destination']}  —  {state}")
        can_eject = dst_ok and engine.volume_root(p["destination"]) and not busy
        self.btn_eject.state(["!disabled"] if can_eject else ["disabled"])

        runs = config.history_for(p["id"])
        if runs:
            when = datetime.fromisoformat(runs[-1]["start"]).strftime("%d/%m/%Y %H:%M")
            self.lbl_last.configure(text=t("last", when=when, result=result_text(runs[-1])))
        else:
            self.lbl_last.configure(text=t("never"))

    def status(self, text, color=None):
        self.lbl_progress.configure(text=text, foreground=color or "")

    def bar_busy(self, on):
        if on:
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate")

    def tick(self):
        if not self.busy():
            self.refresh()
        self.root.after(3000, self.tick)

    # ---- profiles ----------------------------------------------------------
    def new_profile(self):
        if self.busy():
            return
        ProfileDialog(self.root, config.new_profile(), True, self._saved)

    def edit_profile(self):
        p = self.current()
        if p and not self.busy():
            ProfileDialog(self.root, copy.deepcopy(p), False, self._saved)

    def _saved(self, profile):
        self.store.upsert(profile)
        self.reload_profiles(profile["id"])

    def delete_profile(self):
        p = self.current()
        if p and not self.busy() and messagebox.askyesno(APP_NAME, t("confirm_delete", name=p["name"])):
            self.store.delete(p["id"])
            config.remove_history(p["id"])
            self.reload_profiles()

    def show_history(self):
        p = self.current()
        if p:
            HistoryDialog(self.root, p)

    def change_language(self):
        self.store.language = self.v_lang.get()
        self.store.save()
        messagebox.showinfo(APP_NAME, t("restart"))

    def about(self):
        messagebox.showinfo(APP_NAME, t("about", version=__version__))

    def uninstall(self):
        if self.busy():
            return messagebox.showinfo(APP_NAME, t("un_busy"))
        UninstallDialog(self.root, self.root.destroy)

    def open_log(self):
        os.makedirs(config.LOG_DIR, exist_ok=True)
        open(config.LOG_FILE, "a").close()
        subprocess.run(["open", config.LOG_FILE])

    # ---- disks -------------------------------------------------------------
    def connect(self, then_start):
        p = self.current()
        if not p or not p["share_url"]:
            return
        self.log(t("connecting", url=p["share_url"]))
        self.btn_connect.state(["disabled"])
        mount_point = engine.volume_root(p["source"])

        def work():
            ok = engine.mount_share(p["share_url"], mount_point)
            self.events.put(("connected", (ok, then_start)))

        threading.Thread(target=work, daemon=True).start()

    def eject(self):
        p = self.current()
        if not p:
            return
        ok, err = engine.eject(p["destination"])
        self.log(t("ejected") if ok else t("eject_failed", err=err))
        self.refresh()

    # ---- backup ------------------------------------------------------------
    def start(self):
        p = self.current()
        if not p or self.busy():
            return
        if not self.rsync:
            self.rsync = engine.find_rsync()
            if not self.rsync:
                return messagebox.showerror(APP_NAME, t("rsync_missing"))
        if not engine.source_available(p["source"]):
            if p["share_url"] and not engine.volume_mounted(p["source"]):
                return self.connect(then_start=True)
            return messagebox.showwarning(APP_NAME, t("src_missing", path=p["source"]))
        if not engine.destination_available(p["destination"]):
            return messagebox.showwarning(APP_NAME, t("dst_missing", path=p["destination"]))
        if engine.overlapping(p["source"], p["destination"]):
            return messagebox.showwarning(APP_NAME, t("err_overlap"))
        os.makedirs(p["destination"], exist_ok=True)
        if engine.source_is_empty(p["source"]) and engine.destination_has_files(p["destination"]):
            self.log(t("src_empty").replace("\n\n", " "))
            return messagebox.showwarning(APP_NAME, t("src_empty"))

        stamp = datetime.now().strftime(engine.TRASH_STAMP)
        cmd, trash_run = engine.build_command(self.rsync, p, stamp)
        self.run = {"profile": p, "trash_run": trash_run, "start": datetime.now(), "t0": time.monotonic()}
        self.bar["value"] = 0
        self.bar_busy(True)
        self.status("⏳  " + t("comparing"), BLUE)
        self.log(t("run_start", name=p["name"], when=datetime.now().strftime("%d/%m/%Y %H:%M")))
        config.write_log("rsync " + " ".join(cmd[1:]))
        self.runner = engine.Runner(cmd, lambda kind, data: self.events.put((kind, data)))
        self.runner.start()
        self.refresh()

    def toggle_pause(self):
        if not self.busy():
            return
        if self.runner.paused:
            self.runner.resume()
            self.log(t("resumed"))
            self.status("🔄  " + t("resumed"), BLUE)
        else:
            self.runner.pause()
            self.log(t("paused"))
            self.status("⏸  " + t("paused_short"), ORANGE)
        self.refresh()

    def stop(self):
        if self.busy():
            self.runner.stop()
            self.log(t("stopping"))
            self.status("■  " + t("stopping"), GRAY)

    def poll(self):
        lines = []
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "progress":
                    pct, speed, eta = data
                    if str(self.bar.cget("mode")) == "indeterminate":
                        self.bar_busy(False)
                    self.bar["value"] = pct
                    self.status("🔄  " + t("progress", pct=pct, speed=speed, eta=eta), BLUE)
                elif kind == "line":
                    lines.append(data)
                elif kind == "done":
                    self._flush(lines)
                    lines = []
                    self.finish(data)
                elif kind == "connected":
                    ok, then_start = data
                    self.log(t("connected") if ok else t("connect_failed"))
                    self.refresh()
                    if ok and then_start:
                        self.start()
        except queue.Empty:
            pass
        self._flush(lines)
        self.root.after(100, self.poll)

    def _flush(self, lines):
        if not lines:
            return
        self.lbl_file.configure(text=lines[-1][-100:])
        self.txt.configure(state="normal")
        self.txt.insert("end", "\n".join(lines[-LOG_LINES_MAX:]) + "\n")
        self._trim_log()
        self.txt.see("end")
        self.txt.configure(state="disabled")
        os.makedirs(config.LOG_DIR, exist_ok=True)
        with open(config.LOG_FILE, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def finish(self, code):
        runner, run = self.runner, self.run
        p = run["profile"]
        key = result_key(code, runner.stopped)
        seconds = time.monotonic() - run["t0"]
        if run["trash_run"]:
            engine.remove_if_empty(run["trash_run"])
            engine.remove_if_empty(engine.trash_root(p))
        if code in (engine.OK, engine.VANISHED, engine.PARTIAL) and p["deleted_mode"] == config.DELETED_SAFETY:
            removed = engine.cleanup_trash(p)
            if removed:
                self.log(t("trash_cleaned", n=removed, days=p["retention_days"]))

        entry = {"start": run["start"].isoformat(timespec="seconds"), "result": key, "code": code,
                 "files": runner.files, "seconds": round(seconds)}
        config.add_history(p["id"], entry)
        text = result_text(entry)
        self.lbl_file.configure(text="")
        self.bar_busy(False)
        ok = code in (engine.OK, engine.VANISHED)
        color = GREEN_TEXT if ok else (GRAY if key == "res_stopped" else RED)
        self.status(f"Backup {text}", color)
        if ok:
            self.bar["value"] = 100
        self.log(t("run_end", result=text, files=runner.files, duration=fmt_duration(seconds)))
        engine.notify(APP_NAME, t("notif", name=p["name"], result=text))

        self.runner = None
        self.run = {}
        self.refresh()
        if runner.denied and messagebox.askyesno(APP_NAME, t("fda_needed")):
            engine.open_full_disk_access()

    def quit(self):
        if self.busy():
            if not messagebox.askyesno(APP_NAME, t("confirm_quit")):
                return
            self.runner.stop()
            deadline = time.time() + 10
            while self.runner.running() and time.time() < deadline:
                time.sleep(0.2)
            if self.runner.running():
                self.runner.kill()
        self.root.destroy()


def main():
    root = tk.Tk()
    AncorApp(root)
    root.lift()
    root.attributes("-topmost", True)
    root.after(400, lambda: root.attributes("-topmost", False))
    root.mainloop()


if __name__ == "__main__":
    main()
