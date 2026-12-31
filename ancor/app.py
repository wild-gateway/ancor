"""Ancor main window (Tkinter). Backups run in a separate process (agent.py), so they keep
going when the window is closed, and the window shows scheduled backups too."""

import copy
import csv
import os
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, __version__, config, engine, launchd
from . import schedule as sched
from . import summary as sm
from . import ui
from . import watch
from .i18n import set_language, t
from .ui import (BG, ERR, ERR_BG, ERR_LINE, INK, LINE, MUT, OFF, OK, RUN, RUN_BG, RUN_LINE, SOFT, TEAL,
                 TEAL_BG, TEAL_TEXT, WARN, WARN_BG, WARN_LINE, WARN_TEXT, WHITE, font)

COLORS = {"run": RUN, "ok": OK, "warn": WARN, "err": ERR, "off": OFF, "none": ui.EMPTY}


def lbl(parent, text="", size=13, weight="normal", fg=INK, anchor="w", **kw):
    return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=fg, font=font(size, weight),
                    anchor=anchor, justify="left", **kw)


def icon_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for p in (os.path.join(base, "ancor", "icon-64.png"), os.path.join(os.path.dirname(__file__), "icon-64.png")):
        if os.path.isfile(p):
            return p
    return None


def agent_command(*args):
    return launchd.program_arguments()[:-1] + list(args)


class Segmented(tk.Canvas):
    def __init__(self, parent, options, value, command):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, height=32)
        self.options, self.value, self.command = options, value, command
        self.f = font(13, "bold")
        self.widths = [ui.text_width(text, self.f) + 34 for _, text in options]
        self.configure(width=sum(self.widths) + 8)
        self.bind("<Button-1>", self._click)
        self.draw()

    def _click(self, e):
        x = 4
        for (key, _), w in zip(self.options, self.widths):
            if x <= e.x < x + w:
                if key != self.value:
                    self.value = key
                    self.draw()
                    self.command(key)
                return
            x += w

    def draw(self):
        self.delete("all")
        total = sum(self.widths) + 8
        ui.round_rect(self, 1, 1, total - 1, 31, 8, fill=SOFT, outline=LINE)
        x = 4
        for (key, text), w in zip(self.options, self.widths):
            on = key == self.value
            if on:
                ui.round_rect(self, x, 4, x + w, 28, 6, fill=WHITE, outline="#E2E7ED")
            self.create_text(x + w / 2, 16, text=text, fill=INK if on else MUT, font=self.f)
            x += w


# --- Main window ----------------------------------------------------------------------------
def bg(fn, *args):
    """Run something slow (launchctl, a disk) without freezing the window."""
    threading.Thread(target=fn, args=args, daemon=True).start()


class AncorApp:
    def __init__(self, root):
        self.t0 = time.monotonic()
        self.root = root
        self.store = config.Store()
        self.watch = watch.DiskWatch(lambda: self.store.profiles)
        self.watch.start()
        set_language(self.store.language)
        self.status = {}
        self.sig = None
        self.watch_done = {}
        self.page = "backups"
        self.row_widgets = {}

        root.title(APP_NAME)
        ui.light(root)
        root.geometry("1180x820")
        root.minsize(1000, 660)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        try:
            root.createcommand("tk::mac::Quit", root.destroy)
            root.createcommand("tkAboutDialog", self.about)
        except tk.TclError:
            pass
        self.icon = None
        p = icon_path()
        if p:
            try:
                self.icon = tk.PhotoImage(file=p).subsample(2, 2)
            except tk.TclError:
                self.icon = None

        self._build_menu()
        self._build_top()
        self.pages = tk.Frame(root, bg=BG)
        self.pages.pack(fill="both", expand=True)
        self.p_backups = ui.Scrollable(self.pages)
        self.p_history = ui.Scrollable(self.pages)
        self.h_profile = tk.StringVar(value="")
        self.h_period = tk.StringVar(value="30")
        self.h_problems = False
        self.show("backups")
        bg(launchd.sync, list(self.store.profiles))
        self._mark("window built")
        self.refresh(force=True)
        self._mark("first page drawn")
        root.after(500, self.poll)
        root.after(50, lambda: self._mark("shown on screen"))

    def _mark(self, what):
        config.write_log(f"startup: {what} after {time.monotonic() - self.t0:.2f}s")

    # ---- layout ------------------------------------------------------------------------
    def _build_menu(self):
        bar = tk.Menu(self.root)
        app_menu = tk.Menu(bar, name="apple")
        app_menu.add_command(label=f"About {APP_NAME}", command=self.about)
        app_menu.add_separator()
        app_menu.add_command(label=t("un_menu"), command=self.uninstall)
        bar.add_cascade(menu=app_menu)
        m = tk.Menu(bar, tearoff=0)
        m.add_command(label=t("new"), command=self.new_profile, accelerator="Cmd+N")
        m.add_command(label=t("tab_history"), command=lambda: self.switch("history"))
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

    def _build_top(self):
        top = tk.Frame(self.root, bg=WHITE, padx=24, pady=14)
        top.pack(fill="x")
        tk.Frame(self.root, bg=LINE, height=1).pack(fill="x")
        if self.icon:
            tk.Label(top, image=self.icon, bg=WHITE).pack(side="left", padx=(0, 10))
        lbl(top, APP_NAME, 17, "bold").pack(side="left")
        self.seg = Segmented(top, [("backups", t("tab_backups")), ("history", t("tab_history"))],
                             "backups", self.switch)
        self.seg.pack(side="left", padx=(26, 0))
        ui.Button(top, t("btn_new"), self.new_profile, "primary").pack(side="right")
        ui.Button(top, t("btn_settings"), self.settings).pack(side="right", padx=(0, 8))

    def switch(self, page):
        self.seg.value = page
        self.seg.draw()
        self.show(page)
        self.refresh(force=True)

    def show(self, page):
        self.page = page
        for p in (self.p_backups, self.p_history):
            p.pack_forget()
        (self.p_backups if page == "backups" else self.p_history).pack(fill="both", expand=True)

    # ---- data ----------------------------------------------------------------------------
    def _signature(self):
        stamps = []
        for f in (config.PROFILES_FILE, config.HISTORY_FILE):
            try:
                stamps.append(os.path.getmtime(f))
            except OSError:
                stamps.append(0)
        st = self.status
        avail = self.watch.version
        return (tuple(stamps), st.get("profile"), tuple(st.get("queued", [])), avail,
                datetime.now().strftime("%Y%m%d%H%M")[:-1], self.page, self.h_profile.get(),
                self.h_period.get(), self.h_problems)

    def poll(self):
        old = self.status.get("profile")
        self.status = self._read_status()
        if old and self.status.get("profile") != old:
            self.root.after(800, lambda pid=old: self._after_run(pid))
        self.refresh()
        self._update_running()
        self.root.after(500, self.poll)

    def _read_status(self):
        st = config.read_status()
        pid = st.get("pid")
        if pid:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                config.write_status({})
                return {}
            except PermissionError:
                pass
        return st

    def refresh(self, force=False):
        sig = self._signature()
        if not force and sig == self.sig:
            return
        self.sig = sig
        self.store = config.Store()
        self.history = config.all_history()
        if self.page == "backups":
            self.render_backups()
        else:
            self.render_history()

    def _after_run(self, profile_id):
        runs = config.history_for(profile_id)
        if runs and runs[-1].get("denied") and messagebox.askyesno(APP_NAME, t("fda_needed")):
            engine.open_full_disk_access()

    # ---- backups page ---------------------------------------------------------------------
    def _swap(self, body, wrap):
        """Show the page built off screen in one go: no flash, no jumping boxes."""
        old = [w for w in body.winfo_children() if w is not wrap]
        body.update_idletasks()
        ui.fit_all(wrap)
        wrap.pack(fill="both", expand=True)
        for w in old:
            w.destroy()

    def render_backups(self):
        body = self.p_backups.body
        self.row_widgets = {}
        wrap = tk.Frame(body, bg=BG, padx=24, pady=22)
        now = datetime.now()
        profiles = self.store.profiles
        st = sm.stats(profiles, self.history, now)

        grid = tk.Frame(wrap, bg=BG)
        grid.pack(fill="x")
        for i in range(3):
            grid.columnconfigure(i, weight=1, uniform="k")
        boxes = [ui.Panel(grid, pad=16, height=110) for _ in range(3)]
        for i, b in enumerate(boxes):
            b.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == 2 else 7))

        b = boxes[0].inner
        lbl(b, t("k_last_ok"), 12, fg=MUT).pack(anchor="w")
        if st["last_ok"]:
            p, e = st["last_ok"]
            lbl(b, sm.when_text(datetime.fromisoformat(e["start"]), now), 21, "bold").pack(anchor="w", pady=(4, 2))
            sub = t("sub_last", name=p["name"], n=sm.thousands(e["files"])) if e.get("files") \
                else t("sub_last_none", name=p["name"])
            lbl(b, sub, 12, fg=MUT).pack(anchor="w")
        else:
            lbl(b, t("v_none"), 20, "bold", wraplength=320).pack(anchor="w", pady=(4, 2))

        b = boxes[1].inner
        lbl(b, t("k_next"), 12, fg=MUT).pack(anchor="w")
        if st["next"]:
            p, dt = st["next"]
            lbl(b, sm.when_text(dt, now), 21, "bold").pack(anchor="w", pady=(4, 2))
            lbl(b, f"{p['name']} · {sm.schedule_text(p['schedule'], p['destination']).lower()}", 12,
                fg=MUT, wraplength=320).pack(anchor="w")
        elif st["connect"]:
            p = st["connect"][0]
            lbl(b, t("v_connect"), 20, "bold", wraplength=320).pack(anchor="w", pady=(4, 2))
            lbl(b, t("sub_next_connect", name=p["name"], disk=sm.dest_label(p["destination"])), 12, fg=MUT,
                wraplength=320).pack(anchor="w")
        else:
            lbl(b, t("v_no_next"), 20, "bold", wraplength=320).pack(anchor="w", pady=(4, 2))

        # the last 30 days get the whole second row
        tl = ui.Panel(wrap, pad=18)
        tl.pack(fill="x", pady=(14, 0))
        head = tk.Frame(tl.inner, bg=WHITE)
        head.pack(fill="x", pady=(0, 12))
        left = tk.Frame(head, bg=WHITE)
        left.pack(side="left")
        lbl(left, t("k_30"), 12, fg=MUT).pack(anchor="w")
        lbl(left, t("v_ok_n", n=st["ok"]), 21, "bold").pack(anchor="w", pady=(4, 0))
        leg = tk.Frame(head, bg=WHITE)
        leg.pack(side="right", anchor="s")
        def plural(n, one, many):
            return t(one) if n == 1 else t(many, n=n)
        for color, text in ((OK, t("leg_ok")), (ERR, plural(st["bad"], "tl_bad1", "tl_badn")),
                            (WARN, plural(st["skipped"], "tl_skip1", "tl_skipn")), (ui.EMPTY, t("leg_none"))):
            ui.Dot(leg, color, 9).pack(side="left", padx=(12, 5))
            lbl(leg, text, 12, fg=MUT).pack(side="left")
        hover = lbl(head, t("tl_hint"), 12.5, fg=MUT)
        hover.pack(side="left", anchor="s", padx=(28, 0))
        days = []
        prev_month = None
        for day, color, counts in st["days"]:
            month = None
            if day.month != prev_month:
                month = f"{day.day} {sm.month_names()[day.month - 1]}"
                prev_month = day.month
            days.append((day, COLORS[color], sm.day_detail(day, counts), day == now.date(), month))

        def on_hover(text, w=hover):
            w.configure(text=text or t("tl_hint"), fg=INK if text else MUT,
                        font=font(12.5, "bold" if text else "normal"))
        line = ui.Timeline(tl.inner, on_hover)
        line.pack(fill="x")
        line.set(days)

        b = boxes[2].inner
        lbl(b, t("k_space"), 12, fg=MUT).pack(anchor="w", pady=(0, 6))
        spaces = sm.spaces(profiles, self.watch.data)
        if not spaces:
            lbl(b, t("v_no_disk"), 13, fg=MUT).pack(anchor="w")
        for name, pct in spaces:
            row = tk.Frame(b, bg=WHITE)
            row.pack(fill="x", pady=3)
            lbl(row, name, 12, fg=MUT, width=10).pack(side="left")
            lbl(row, f"{pct}%", 12, fg=MUT, width=4).pack(side="right")
            bar = ui.Progress(row, track=ui.EMPTY, color=RUN if pct < 90 else ERR, height=7)
            bar.pack(side="left", fill="x", expand=True, padx=8)
            bar.set(pct)

        al = sm.alert(profiles, self.history, self.store.dismissed, now)
        if al:
            p, e, when = al
            skip = e.get("result") == sm.SKIP
            box = ui.Panel(wrap, fill=WARN_BG if skip else ERR_BG, border=WARN_LINE if skip else ERR_LINE, pad=12)
            box.pack(fill="x", pady=(16, 0))
            r = box.inner
            ui.Dot(r, WARN if skip else ERR).pack(side="left", padx=(4, 10))
            when_s = sm.when_text(when, now).lower()
            head = t("alert_skip" if skip else "alert_err", name=p["name"], when=when_s)
            why = t(e["reason"]) if skip and e.get("reason") else sm.result_short(e)
            text = f"{head} {why[:1].upper() + why[1:]}."
            if e.get("retries"):
                text += " " + t("alert_retried")
            lbl(r, text, 13, wraplength=760).pack(side="left", fill="x", expand=True)
            ui.Button(r, t("btn_ignore"), lambda p=p, e=e: self.dismiss(p, e), "link").pack(side="right", padx=(10, 4))
            ui.Button(r, t("btn_run_now"), lambda p=p: self.run_now(p)).pack(side="right")

        lst = ui.Panel(wrap, pad=3)
        lst.pack(fill="x", pady=(16, 0))
        self.render_rows(lst.inner, now)
        if self.status.get("profile"):
            lbl(wrap, t("bg_note"), 12, fg=MUT).pack(anchor="w", pady=(10, 0))
        self._swap(body, wrap)

    def render_rows(self, box, now):
        cols = (3, 3, 3, 3, 0)
        for i, w in enumerate(cols):
            box.columnconfigure(i, weight=w, uniform="c" if w else None)
        heads = (t("col_backup"), t("col_route"), t("col_when"), t("col_last"), "")
        for i, h in enumerate(heads):
            lbl(box, h.upper(), 10.5, "bold", fg=MUT).grid(row=0, column=i, sticky="w",
                                                         padx=(18 if i == 0 else 8, 18 if i == 4 else 8), pady=(11, 9))
        r = 1
        if not self.store.profiles:
            tk.Frame(box, bg=LINE, height=1).grid(row=r, column=0, columnspan=5, sticky="ew")
            lbl(box, t("no_profiles"), 13, fg=MUT).grid(row=r + 1, column=0, columnspan=5, sticky="w", padx=18, pady=22)
            return
        for p in self.store.profiles:
            tk.Frame(box, bg=LINE, height=1).grid(row=r, column=0, columnspan=5, sticky="ew")
            r += 1
            runs = self.history.get(p["id"], [])
            color, sub = sm.state(p, runs, self.status)
            running = color == "run" and self.status.get("profile") == p["id"]
            c0 = tk.Frame(box, bg=WHITE)
            c0.grid(row=r, column=0, sticky="w", padx=(18, 8), pady=14)
            ui.Dot(c0, COLORS[color]).pack(side="left", padx=(0, 10))
            t0 = tk.Frame(c0, bg=WHITE)
            t0.pack(side="left")
            lbl(t0, p["name"], 14, "bold").pack(anchor="w")
            lbl(t0, sub, 12, fg=MUT).pack(anchor="w")

            c1 = tk.Frame(box, bg=WHITE)
            c1.grid(row=r, column=1, sticky="w", padx=8)
            src_ok = self.watch.source(p["source"])
            dst_ok = self.watch.dest(p["destination"]) if p["destination"] in self.watch.data else None
            for path, ok, size, fg, pre in ((p["source"], src_ok, 13, INK, ""),
                                            (p["destination"], dst_ok, 12, MUT, "→ ")):
                line = tk.Frame(c1, bg=WHITE)
                line.pack(anchor="w", pady=1)
                ui.Led(line, "idle" if ok is None else "on" if ok else "off").pack(side="left", padx=(0, 7))
                lbl(line, pre + sm.short_path(path), size, fg=fg, wraplength=190).pack(side="left")
                if ok is False:
                    lbl(line, " · " + t("led_off"), 11.5, "bold", fg=ERR).pack(side="left")

            s = p["schedule"]
            manual = s["kind"] == sched.MANUAL
            chip = ui.Chip(box, sm.schedule_text(s, p["destination"]), SOFT if manual else TEAL_BG,
                           "#33475B" if manual else TEAL_TEXT)
            chip.grid(row=r, column=2, sticky="w", padx=8)

            c3 = tk.Frame(box, bg=WHITE)
            c3.grid(row=r, column=3, sticky="w", padx=8)
            done = [e for e in runs]
            if done:
                last = done[-1]
                lbl(c3, sm.when_text(datetime.fromisoformat(last["start"]), now), 13).pack(anchor="w")
                fg = WARN_TEXT if last.get("result") == sm.SKIP else (ERR if last.get("result") in sm.BAD else MUT)
                lbl(c3, sm.result_short(last), 12, fg=fg, wraplength=200).pack(anchor="w")
            else:
                lbl(c3, "—", 13, fg=MUT).pack(anchor="w")

            c4 = tk.Frame(box, bg=WHITE)
            c4.grid(row=r, column=4, sticky="e", padx=(8, 18))
            if running:
                ui.Button(c4, t("btn_stop"), self.stop, "danger").pack(side="right")
            else:
                more = ui.Button(c4, "⋯", None, padx=10)
                more.command = lambda p=p, w=more: self.more_menu(p, w)
                more.pack(side="right", padx=(6, 0))
                ui.Button(c4, t("btn_edit"), lambda p=p: self.edit_profile(p)).pack(side="right", padx=(6, 0))
                b = ui.Button(c4, t("btn_run_now"), lambda p=p: self.run_now(p))
                b.set_enabled(color != "run")
                b.pack(side="right")
            r += 1
            if running:
                r = self._running_box(box, r)

    def _running_box(self, box, r):
        pnl = ui.Panel(box, fill=RUN_BG, border=RUN_LINE, pad=12, radius=8)
        pnl.grid(row=r, column=0, columnspan=5, sticky="ew", padx=18, pady=(0, 14))
        inner = pnl.inner
        bar = ui.Progress(inner)
        bar.pack(fill="x")
        line = tk.Frame(inner, bg=RUN_BG)
        line.pack(fill="x", pady=(8, 0))
        a = lbl(line, "", 12.5, fg=MUT)
        a.pack(side="left")
        b = lbl(line, "", 12.5, fg=MUT)
        b.pack(side="right")
        line2 = tk.Frame(inner, bg=RUN_BG)
        line2.pack(fill="x", pady=(4, 0))
        f = tk.Label(line2, text="", bg=RUN_BG, fg=MUT, font=ui.mono(11), anchor="w")
        f.pack(side="left", fill="x", expand=True)
        ui.Button(line2, t("show_log"), self.open_log, "link").pack(side="right")
        self.row_widgets = {"bar": bar, "a": a, "b": b, "f": f}
        self._update_running()
        return r + 1

    def _update_running(self):
        w, st = self.row_widgets, self.status
        if not w or not st.get("profile"):
            return
        try:
            if st.get("phase") == "copying":
                w["bar"].set(st.get("pct", 0))
                w["a"].configure(text=t("run_line", pct=st.get("pct", 0), files=sm.thousands(st.get("files", 0)),
                                        speed=sm.speed_text(st.get("speed", ""))))
                w["b"].configure(text=sm.eta_text(st.get("eta", "")))
            else:
                w["bar"].set(0, busy=True)
                w["bar"].step()
                w["a"].configure(text=t("comparing"))
                w["b"].configure(text="")
            w["f"].configure(text=(st.get("file") or "")[-110:])
        except tk.TclError:
            pass

    def more_menu(self, p, widget):
        m = tk.Menu(self.root, tearoff=0)
        if p.get("share_url") and self.watch.source(p["source"]) is False:
            m.add_command(label=t("menu_connect"), command=lambda: self.connect(p))
        if engine.volume_root(p["destination"]) and self.watch.dest(p["destination"]):
            m.add_command(label=t("menu_eject"), command=lambda: self.eject(p))
        m.add_command(label=t("tab_history"), command=lambda: (self.h_profile.set(p["id"]), self.switch("history")))
        m.add_command(label=t("open_log"), command=self.open_log)
        m.add_separator()
        m.add_command(label=t("menu_delete"), command=lambda: self.delete_profile(p))
        m.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())

    # ---- history page ----------------------------------------------------------------------
    def render_history(self):
        body = self.p_history.body
        wrap = tk.Frame(body, bg=BG, padx=24, pady=22)
        now = datetime.now()
        profiles = self.store.profiles
        names = {p["id"]: p["name"] for p in profiles}

        bar = tk.Frame(wrap, bg=BG)
        bar.pack(fill="x")
        opts = [("", t("f_all"))] + [(p["id"], p["name"]) for p in profiles]
        cb = ttk.Combobox(bar, state="readonly", values=[o[1] for o in opts], width=22)
        ids = [o[0] for o in opts]
        cb.current(ids.index(self.h_profile.get()) if self.h_profile.get() in ids else 0)
        cb.bind("<<ComboboxSelected>>", lambda e: (self.h_profile.set(ids[cb.current()]), self.refresh(True)))
        cb.pack(side="left")
        periods = [("7", t("f_7")), ("30", t("f_30")), ("90", t("f_90")), ("0", t("f_ever"))]
        pb = ttk.Combobox(bar, state="readonly", values=[x[1] for x in periods], width=16)
        pk = [x[0] for x in periods]
        pb.current(pk.index(self.h_period.get()))
        pb.bind("<<ComboboxSelected>>", lambda e: (self.h_period.set(pk[pb.current()]), self.refresh(True)))
        pb.pack(side="left", padx=10)
        Segmented(bar, [("all", t("seg_all")), ("problems", t("seg_problems"))],
                  "problems" if self.h_problems else "all", self._set_problems).pack(side="left")
        ui.Button(bar, t("btn_csv"), self.export_csv).pack(side="right")

        rows = []
        days = int(self.h_period.get())
        limit = now - timedelta(days=days) if days else None
        for pid, runs in self.history.items():
            if pid not in names or (self.h_profile.get() and pid != self.h_profile.get()):
                continue
            for e in runs:
                when = datetime.fromisoformat(e["start"])
                if limit and when < limit:
                    continue
                rows.append((when, pid, e))
        rows.sort(key=lambda x: x[0], reverse=True)
        self.h_rows = rows
        ok = sum(1 for _, _, e in rows if e.get("result") in sm.GOOD)
        bad = sum(1 for _, _, e in rows if e.get("result") in sm.BAD)
        skip = sum(1 for _, _, e in rows if e.get("result") == sm.SKIP)
        data = sum(e.get("bytes", 0) or 0 for _, _, e in rows)

        grid = tk.Frame(wrap, bg=BG)
        grid.pack(fill="x", pady=(16, 0))
        vals = ((t("h_runs"), str(len(rows)), INK), (t("h_ok"), str(ok), "#1F8A50"), (t("h_bad"), str(bad), ERR),
                (t("h_skip"), str(skip), WARN_TEXT), (t("h_bytes"), sm.human_bytes(data), INK))
        for i, (k, v, c) in enumerate(vals):
            grid.columnconfigure(i, weight=1, uniform="h")
            pnl = ui.Panel(grid, pad=16)
            pnl.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 4 else 6))
            lbl(pnl.inner, k, 12, fg=MUT).pack(anchor="w")
            lbl(pnl.inner, v, 21, "bold", fg=c).pack(anchor="w", pady=(4, 0))

        lst = ui.Panel(wrap, pad=3)
        lst.pack(fill="x", pady=(16, 0))
        box = lst.inner
        widths = (2, 2, 2, 3, 1, 1, 1)
        for i, w in enumerate(widths):
            box.columnconfigure(i, weight=w, uniform="hc")
        heads = (t("hc_when"), t("hc_backup"), t("hc_how"), t("hc_result"), t("hc_dur"), t("hc_files"), t("hc_data"))
        for i, h in enumerate(heads):
            lbl(box, h.upper(), 10.5, "bold", fg=MUT, anchor="e" if i >= 4 else "w").grid(
                row=0, column=i, sticky="e" if i >= 4 else "w", padx=(18 if i == 0 else 6, 18 if i == 6 else 6), pady=(11, 9))
        r = 1
        st = self.status
        if st.get("profile") and (not self.h_profile.get() or st["profile"] == self.h_profile.get()) \
                and not self.h_problems:
            tk.Frame(box, bg=LINE, height=1).grid(row=r, column=0, columnspan=7, sticky="ew")
            r += 1
            started = datetime.fromisoformat(st["started"])
            cells = (sm.when_text(started, now), names.get(st["profile"], st.get("name", "")),
                     t("tr_" + st.get("trigger", "manual")), None, sm.duration((now - started).total_seconds()),
                     sm.thousands(st.get("files", 0)), "")
            r = self._hrow(box, r, cells, RUN, t("res_running", pct=st.get("pct", 0)))
        shown = 0
        for when, pid, e in rows:
            if self.h_problems and e.get("result") not in sm.BAD + (sm.SKIP,):
                continue
            shown += 1
            if shown > 200:
                break
            tk.Frame(box, bg=LINE, height=1).grid(row=r, column=0, columnspan=7, sticky="ew")
            r += 1
            k = e.get("result")
            color = OK if k in sm.GOOD else WARN if k == sm.SKIP else ERR if k in sm.BAD else OFF
            res = {"res_ok": t("res_ok").split(" ")[0], "res_vanished": t("res_ok").split(" ")[0]}.get(k)
            res = (res[:1].upper() + res[1:]) if res else sm.result_short(e).split(" · ")[0].capitalize()
            skipped = k == sm.SKIP
            cells = (sm.when_text(when, now), names[pid], sm.trigger_text(e), None,
                     "–" if skipped else sm.duration(e.get("seconds")),
                     "–" if skipped else sm.thousands(e.get("files", 0)),
                     "–" if skipped else (sm.human_bytes(e["bytes"]) if e.get("bytes") is not None else "–"))
            r = self._hrow(box, r, cells, color, res)
            if skipped or k in sm.BAD:
                r = self._detail(box, r, e, skipped)
        if not rows and not st.get("profile"):
            tk.Frame(box, bg=LINE, height=1).grid(row=r, column=0, columnspan=7, sticky="ew")
            lbl(box, t("history_empty"), 13, fg=MUT).grid(row=r + 1, column=0, columnspan=7, sticky="w", padx=18, pady=20)
        self._swap(body, wrap)

    def _set_problems(self, key):
        self.h_problems = key == "problems"
        self.refresh(True)

    def _hrow(self, box, r, cells, color, result):
        for i, v in enumerate(cells):
            pad = (18 if i == 0 else 6, 18 if i == 6 else 6)
            if i == 3:
                f = tk.Frame(box, bg=WHITE)
                f.grid(row=r, column=i, sticky="w", padx=pad, pady=11)
                ui.Dot(f, color).pack(side="left", padx=(0, 8))
                lbl(f, result, 13).pack(side="left")
            else:
                lbl(box, v, 13, "bold" if i == 1 else "normal", fg=MUT if i == 2 else INK,
                    anchor="e" if i >= 4 else "w").grid(row=r, column=i, sticky="e" if i >= 4 else "w", padx=pad, pady=11)
        return r + 1

    def _detail(self, box, r, e, skipped):
        pnl = ui.Panel(box, fill=WARN_BG if skipped else ERR_BG, border=WARN_LINE if skipped else ERR_LINE,
                       pad=10, radius=8)
        pnl.grid(row=r, column=0, columnspan=7, sticky="ew", padx=18, pady=(0, 12))
        inner = pnl.inner
        if skipped:
            why = t(e.get("reason", "why_dst"))
            lbl(inner, why[:1].upper() + why[1:] + ".", 12.5, "bold").pack(anchor="w")
            if e.get("retries"):
                times = ", ".join(datetime.fromisoformat(x).strftime("%H:%M") for x in e["retries"])
                lbl(inner, t("d_retried", times=times), 12.5).pack(anchor="w")
        else:
            lbl(inner, sm.result_short(e).capitalize() + ". " + t("d_errors", n=len(e.get("errors", [])) or "?"),
                12.5, "bold").pack(anchor="w")
            for line in e.get("errors", [])[:3]:
                tk.Label(inner, text=line[:150], bg=inner.cget("bg"), fg=MUT, font=ui.mono(11),
                         anchor="w").pack(anchor="w")
            ui.Button(inner, t("open_log"), self.open_log, "link").pack(anchor="w", pady=(4, 0))
        return r + 1

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="ancor-cronologia.csv")
        if not path:
            return
        names = {p["id"]: p["name"] for p in self.store.profiles}
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["start", "backup", "trigger", "result", "reason", "seconds", "files", "bytes"])
            for when, pid, e in getattr(self, "h_rows", []):
                w.writerow([e["start"], names.get(pid, pid), e.get("trigger", ""), e.get("result", ""),
                            e.get("reason", ""), e.get("seconds", 0), e.get("files", 0), e.get("bytes", "")])
        messagebox.showinfo(APP_NAME, t("csv_saved", path=path))

    # ---- actions ----------------------------------------------------------------------------
    def run_now(self, p):
        if self.status.get("profile") == p["id"]:
            return
        # pressed by hand: if the disk is missing, say it now instead of filling the history
        if self.watch.ready and p["destination"] in self.watch.data and not self.watch.dest(p["destination"]):
            self.watch.poke()
            return messagebox.showinfo(APP_NAME, t("run_no_disk", disk=sm.dest_label(p["destination"])))
        try:
            subprocess.Popen(agent_command("--run", p["id"]), start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            return messagebox.showerror(APP_NAME, str(e))
        self.root.after(700, lambda: self.refresh(True))

    def stop(self):
        pid = self.status.get("pid")
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass

    def dismiss(self, p, e):
        self.store.dismissed[p["id"]] = e["start"]
        self.store.save()
        self.refresh(True)

    def connect(self, p):
        """Connect the NAS share in the background; the light turns green when it's there."""
        def work():
            ok = engine.mount_share(p["share_url"], engine.volume_root(p["source"]))
            self.watch.poke()
            if not ok:
                self.root.after(0, lambda: messagebox.showwarning(APP_NAME, t("connect_failed")))
        bg(work)

    def eject(self, p):
        ok, err = engine.eject(p["destination"])
        messagebox.showinfo(APP_NAME, t("ejected") if ok else t("eject_failed", err=err))
        self.refresh(True)

    def new_profile(self):
        ProfileDialog(self.root, config.new_profile(), True, self._saved)

    def edit_profile(self, p):
        ProfileDialog(self.root, copy.deepcopy(p), False, self._saved, on_delete=self.delete_profile)

    def _saved(self, profile, schedule_changed):
        self.store.upsert(profile)
        if schedule_changed:
            now = datetime.now()
            dest = bool(watch.quick(engine.destination_available, profile["destination"], default=False))

            def reset(st):
                st.clear()
                st.update(handled=now.isoformat(timespec="seconds"), dest_was=dest)
            config.update_state(profile["id"], reset)
        bg(launchd.sync, list(self.store.profiles))
        self.watch.poke()
        if profile["schedule"]["kind"] != sched.MANUAL:
            self.check_access(profile)
        self.refresh(True)

    def check_access(self, p):
        """macOS asks permission the first time: better now, with the window open, than at 23:00."""
        def test(path, write):
            if not os.path.isdir(path):
                return "skip"
            try:
                os.listdir(path)
                if write:
                    probe = os.path.join(path, ".ancor-access-test")
                    open(probe, "w").close()
                    os.remove(probe)
            except PermissionError:
                return "denied"
            except OSError:
                return "skip"
            return "ok"
        for path, write in ((p["source"], False), (p["destination"], True)):
            if watch.quick(test, path, write, timeout=5, default="skip") == "denied":
                if messagebox.askyesno(APP_NAME, t("access_fail", path=path)):
                    engine.open_full_disk_access()
                return

    def delete_profile(self, p):
        if self.status.get("profile") == p["id"]:
            return messagebox.showinfo(APP_NAME, t("un_busy"))
        if messagebox.askyesno(APP_NAME, t("confirm_delete", name=p["name"])):
            self.store.delete(p["id"])
            config.remove_history(p["id"])
            bg(launchd.sync, list(self.store.profiles))
            self.refresh(True)
            return True
        return False

    def settings(self):
        SettingsDialog(self.root, self)

    def change_language(self, value=None):
        self.store.language = value or self.v_lang.get()
        self.store.save()
        messagebox.showinfo(APP_NAME, t("restart"))

    def about(self):
        messagebox.showinfo(APP_NAME, t("about", version=__version__))

    def uninstall(self):
        from .uninstall import UninstallDialog
        if self.status.get("profile"):
            return messagebox.showinfo(APP_NAME, t("un_busy"))
        UninstallDialog(self.root, self.root.destroy)

    def open_log(self):
        os.makedirs(config.LOG_DIR, exist_ok=True)
        open(config.LOG_FILE, "a").close()
        subprocess.run(["open", config.LOG_FILE])


# --- Settings -------------------------------------------------------------------------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, app):
        super().__init__(parent, bg=BG)
        ui.light(self)
        self.title(t("set_title"))
        self.transient(parent)
        self.resizable(False, False)
        wrap = tk.Frame(self, bg=BG, padx=20, pady=18)
        wrap.pack(fill="both", expand=True)
        p1 = ui.Panel(wrap, pad=16)
        p1.pack(fill="x")
        lbl(p1.inner, t("set_lang"), 14, "bold").pack(anchor="w", pady=(0, 8))
        v = tk.StringVar(value=app.store.language)
        for value, label in (("auto", t("lang_auto")), ("en", "English"), ("it", "Italiano")):
            row = tk.Frame(p1.inner, bg=WHITE)
            row.pack(anchor="w", pady=2)
            ui.Radio(row, v, value, command=lambda value=value: app.change_language(value)).pack(side="left", padx=(0, 8))
            lbl(row, label, 13).pack(side="left")
        p2 = ui.Panel(wrap, pad=16)
        p2.pack(fill="x", pady=(12, 0))
        on = launchd.installed()
        lbl(p2.inner, t("set_bg_on") if on else t("set_bg_off"), 13, wraplength=380).pack(anchor="w")
        lbl(p2.inner, t("set_fda_d"), 12, fg=MUT, wraplength=380).pack(anchor="w", pady=(12, 6))
        ui.Button(p2.inner, t("set_fda"), engine.open_full_disk_access).pack(anchor="w")
        f = tk.Frame(wrap, bg=BG)
        f.pack(fill="x", pady=(14, 0))
        ui.Button(f, t("close"), self.destroy, "primary").pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())


# --- Profile editor ------------------------------------------------------------------------
class OptionCard(ui.Panel):
    def __init__(self, parent, var, value, title, on_pick):
        super().__init__(parent, pad=12, radius=9)
        self.var, self.value, self.on_pick = var, value, on_pick
        row = tk.Frame(self.inner, bg=WHITE)
        row.pack(fill="x")
        self.radio = ui.Radio(row, var, value, command=on_pick)
        self.radio.pack(side="left", anchor="n", padx=(0, 10))
        self.col = tk.Frame(row, bg=WHITE)
        self.col.pack(side="left", fill="x", expand=True)
        lbl(self.col, title, 13.5, "bold").pack(anchor="w")
        var.trace_add("write", lambda *_: self.paint())

    def controls(self):
        f = tk.Frame(self.col, bg=self.fill)
        f.pack(anchor="w", pady=(7, 0))
        return f

    def note(self, text):
        lbl(self.col, text, 12, fg=MUT, wraplength=270).pack(anchor="w", pady=(6, 0))

    def bind_pick(self):
        def walk(w):
            if not isinstance(w, (tk.Entry, ttk.Combobox, ui.Toggle)):
                w.bind("<Button-1>", lambda e: self.pick(), add="+")
            for c in w.winfo_children():
                walk(c)
        walk(self.inner)
        self.bind("<Button-1>", lambda e: self.pick(), add="+")

    def pick(self):
        if self.var.get() != self.value:
            self.var.set(self.value)
            self.on_pick()

    def paint(self):
        on = self.var.get() == self.value
        self.set_colors("#F4FBF9" if on else WHITE, TEAL if on else LINE)
        self.radio.draw()
        for w in self.col.winfo_children():
            for c in w.winfo_children() if isinstance(w, tk.Frame) else []:
                if isinstance(c, ui.Toggle):
                    c.draw()


def entry(parent, var, width=6):
    e = tk.Entry(parent, textvariable=var, width=width, justify="center", relief="flat", bg=WHITE, fg=INK,
                 font=font(13), highlightthickness=1, highlightbackground="#CBD3DD", highlightcolor=TEAL,
                 insertbackground=INK)
    return e


class ProfileDialog(tk.Toplevel):
    def __init__(self, parent, profile, is_new, on_save, on_delete=None):
        super().__init__(parent, bg=BG)
        ui.light(self)
        self.profile = profile
        self.orig_schedule = copy.deepcopy(profile["schedule"])
        self.on_save, self.on_delete = on_save, on_delete
        self.title(t("title_new") if is_new else t("title_edit"))
        self.geometry("800x860")
        self.minsize(720, 520)
        self.transient(parent)
        s = profile["schedule"]

        self.v_name = tk.StringVar(value=profile["name"])
        self.v_src = tk.StringVar(value=profile["source"])
        self.v_url = tk.StringVar(value=profile["share_url"])
        self.v_dst = tk.StringVar(value=profile["destination"])
        self.v_mode = tk.StringVar(value=profile["deleted_mode"])
        self.v_days = tk.StringVar(value=str(profile["retention_days"]))
        self.v_nas_trash = tk.BooleanVar(value=profile.get("include_nas_trash", True))
        self.v_kind = tk.StringVar(value=s["kind"])
        self.v_time = {k: tk.StringVar(value=s["time"]) for k in (sched.DAILY, sched.WEEKDAYS, sched.MONTHLY)}
        self.v_hours = tk.StringVar(value=str(s["every_hours"]))
        self.v_from = tk.StringVar(value=s["from"])
        self.v_to = tk.StringVar(value=s["to"])
        self.v_mday = tk.StringVar(value=t("w_last") if s["month_day"] == "last" else str(s["month_day"]))
        self.v_maxday = tk.StringVar(value=t("w_once_day") if int(s.get("max_per_day", 1)) else t("w_every_time"))
        self.v_catch = tk.BooleanVar(value=s["catch_up"])
        self.v_retry_on = tk.BooleanVar(value=s["retry"] == sched.RETRY_HOURLY)
        self.v_ac = tk.BooleanVar(value=s["ac_only"])
        self.v_eject = tk.BooleanVar(value=s["eject_after"])
        self.v_nok = tk.BooleanVar(value=s["notify_success"])
        self.v_always = tk.BooleanVar(value=True)

        foot = tk.Frame(self, bg=WHITE, padx=24, pady=12)
        foot.pack(side="bottom", fill="x")
        tk.Frame(self, bg=LINE, height=1).pack(side="bottom", fill="x")
        if not is_new and on_delete:
            ui.Button(foot, t("delete_backup"), self.delete, "dangerlink").pack(side="left")
        ui.Button(foot, t("save"), self.save, "primary").pack(side="right")
        ui.Button(foot, t("cancel"), self.destroy).pack(side="right", padx=(0, 8))

        sc = ui.Scrollable(self)
        sc.pack(fill="both", expand=True)
        body = tk.Frame(sc.body, bg=BG, padx=24, pady=20)
        body.pack(fill="both", expand=True)

        def section(title, badge=None, hl=False):
            p = ui.Panel(body, pad=16, border=TEAL if hl else LINE)
            p.pack(fill="x", pady=(0, 14))
            h = tk.Frame(p.inner, bg=WHITE)
            h.pack(fill="x", pady=(0, 10))
            lbl(h, title, 14, "bold").pack(side="left")
            if badge:
                ui.Chip(h, badge, TEAL, WHITE, 10).pack(side="left", padx=8)
            return p.inner

        def field(parent, label, var, button=None, hint=None):
            r = tk.Frame(parent, bg=WHITE)
            r.pack(fill="x", pady=4)
            lbl(r, label, 13, fg=MUT, width=16).pack(side="left")
            if button:
                ui.Button(r, t("choose"), button).pack(side="right", padx=(8, 0))
            e = tk.Entry(r, textvariable=var, relief="flat", bg=WHITE, fg=INK, font=font(13), highlightthickness=1,
                         highlightbackground="#CBD3DD", highlightcolor=TEAL, insertbackground=INK)
            e.pack(side="left", fill="x", expand=True, ipady=5)
            if hint:
                lbl(parent, hint, 12, fg=MUT, wraplength=660).pack(anchor="w", pady=(2, 4))

        b = section(t("sec_what"))
        field(b, t("name"), self.v_name)
        field(b, t("source"), self.v_src, self.choose_src)
        field(b, t("lbl_share"), self.v_url, hint=t("share_hint2"))
        ui.Check(b, t("nas_trash"), self.v_nas_trash, hint=t("nas_trash_hint")).pack(anchor="w", pady=(6, 0))
        b = section(t("sec_where"))
        field(b, t("destination"), self.v_dst, self.choose_dst)
        self.dst_chip = ui.Chip(b, "")
        self.dst_chip.pack(anchor="w", pady=(4, 0))
        self.v_dst.trace_add("write", lambda *_: self.update_dst_chip())
        self.update_dst_chip()

        b = section(t("sec_when"), t("new_badge"), hl=True)
        self._when(b)

        b = section(t("deleted_title"))
        line = tk.Frame(b, bg=WHITE)
        line.pack(anchor="w", pady=2)
        ui.Radio(line, self.v_mode, config.DELETED_SAFETY).pack(side="left", padx=(0, 9))
        lbl(line, t("del_safety_a"), 13).pack(side="left")
        entry(line, self.v_days, 5).pack(side="left", padx=6, ipady=3)
        lbl(line, t("del_safety_b"), 13).pack(side="left")
        for value, key in ((config.DELETED_KEEP, "del_keep"), (config.DELETED_MIRROR, "del_mirror")):
            line = tk.Frame(b, bg=WHITE)
            line.pack(anchor="w", pady=4)
            ui.Radio(line, self.v_mode, value).pack(side="left", padx=(0, 9))
            lbl(line, t(key), 13).pack(side="left")

        b = section(t("sec_excl"))
        self.txt_ex = tk.Text(b, height=4, font=ui.mono(12), relief="flat", bg=WHITE, fg=INK,
                              highlightthickness=1, highlightbackground="#CBD3DD", highlightcolor=TEAL,
                              padx=8, pady=6)
        self.txt_ex.pack(fill="x")
        self.txt_ex.insert("1.0", "\n".join(profile.get("excludes", [])))
        lbl(b, t("excl_hint2"), 12, fg=MUT).pack(anchor="w", pady=(6, 0))

        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.focus_force()

    # --- the "When" section ---
    def _when(self, b):
        s = self.profile["schedule"]
        grid = tk.Frame(b, bg=WHITE)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="o")
        grid.columnconfigure(1, weight=1, uniform="o")
        cards = []

        def card(i, kind, title):
            c = OptionCard(grid, self.v_kind, kind, title, self.update_preview)
            c.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0 if i % 2 == 0 else 5, 5 if i % 2 == 0 else 0), pady=5)
            cards.append(c)
            return c

        c = card(0, sched.MANUAL, t("o_manual"))
        c.note(t("o_manual_d"))
        c = card(1, sched.DAILY, t("o_daily"))
        f = c.controls()
        lbl(f, t("w_at"), 12.5, fg=MUT).pack(side="left", padx=(0, 6))
        entry(f, self.v_time[sched.DAILY]).pack(side="left", ipady=3)
        c = card(2, sched.WEEKDAYS, t("o_weekdays"))
        f = c.controls()
        self.toggles = []
        for i, letter in enumerate(t("days_letters").split(",")):
            tg = ui.Toggle(f, letter, i in s["days"], self.update_preview)
            tg.pack(side="left", padx=(0, 4))
            self.toggles.append(tg)
        f = c.controls()
        lbl(f, t("w_at"), 12.5, fg=MUT).pack(side="left", padx=(0, 6))
        entry(f, self.v_time[sched.WEEKDAYS]).pack(side="left", ipady=3)
        c = card(3, sched.INTERVAL, t("o_interval"))
        f = c.controls()
        lbl(f, t("w_every"), 12.5, fg=MUT).pack(side="left", padx=(0, 6))
        entry(f, self.v_hours, 3).pack(side="left", ipady=3)
        lbl(f, t("w_hours_from"), 12.5, fg=MUT).pack(side="left", padx=5)
        entry(f, self.v_from, 5).pack(side="left", ipady=3)
        lbl(f, t("w_to"), 12.5, fg=MUT).pack(side="left", padx=5)
        entry(f, self.v_to, 5).pack(side="left", ipady=3)
        c.note(t("o_interval_d"))
        c = card(4, sched.MONTHLY, t("o_monthly"))
        f = c.controls()
        lbl(f, t("w_on_day"), 12.5, fg=MUT).pack(side="left", padx=(0, 6))
        ttk.Combobox(f, textvariable=self.v_mday, state="readonly", width=7,
                     values=[str(i) for i in range(1, 32)] + [t("w_last")]).pack(side="left")
        lbl(f, t("w_at"), 12.5, fg=MUT).pack(side="left", padx=6)
        entry(f, self.v_time[sched.MONTHLY]).pack(side="left", ipady=3)
        c.note(t("o_monthly_d"))
        c = card(5, sched.ON_CONNECT, t("o_connect"))
        f = c.controls()
        lbl(f, t("w_at_most"), 12.5, fg=MUT).pack(side="left", padx=(0, 6))
        ttk.Combobox(f, textvariable=self.v_maxday, state="readonly", width=18,
                     values=[t("w_once_day"), t("w_every_time")]).pack(side="left")
        c.note(t("o_connect_d"))
        for c in cards:
            c.bind_pick()
            c.paint()

        prev = ui.Panel(b, fill=TEAL_BG, border=TEAL_BG, pad=10, radius=8)
        prev.pack(fill="x", pady=(10, 0))
        self.lbl_prev = tk.Label(prev.inner, text="", bg=TEAL_BG, fg="#0F5E4E", font=font(12.5, "bold"), anchor="w",
                                 justify="left", wraplength=660)
        self.lbl_prev.pack(anchor="w")
        for v in (*self.v_time.values(), self.v_hours, self.v_from, self.v_to, self.v_mday, self.v_maxday):
            v.trace_add("write", lambda *_: self.update_preview())

        tk.Frame(b, bg=LINE, height=1).pack(fill="x", pady=(14, 12))
        lbl(b, t("if_wrong"), 12.5, "bold").pack(anchor="w", pady=(0, 8))
        ui.Check(b, t("c_catch"), self.v_catch).pack(anchor="w", pady=3)
        r = tk.Frame(b, bg=WHITE)
        r.pack(anchor="w", pady=3)
        lbl(r, t("c_retry"), 13).pack(side="left", padx=(27, 0))
        self.v_retry = tk.StringVar(value=t("retry_hourly") if self.v_retry_on.get() else t("retry_notify"))
        cb = ttk.Combobox(r, textvariable=self.v_retry, state="readonly", width=34,
                          values=[t("retry_hourly"), t("retry_notify")])
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self.v_retry_on.set(self.v_retry.get() == t("retry_hourly")))
        ui.Check(b, t("c_ac"), self.v_ac, hint=t("c_ac_d")).pack(anchor="w", pady=3)
        ui.Check(b, t("c_eject"), self.v_eject, hint=t("c_eject_d")).pack(anchor="w", pady=3)

        tk.Frame(b, bg=LINE, height=1).pack(fill="x", pady=(12, 12))
        lbl(b, t("alerts"), 12.5, "bold").pack(anchor="w", pady=(0, 8))
        ui.Check(b, t("c_n_fail"), self.v_always, hint=t("c_n_fail_d"), locked=True).pack(anchor="w", pady=3)
        ui.Check(b, t("c_n_ok"), self.v_nok).pack(anchor="w", pady=3)
        lbl(b, t("bg_hint"), 12, fg=MUT, wraplength=660).pack(anchor="w", pady=(10, 0))
        self.update_preview()

    def collect_schedule(self):
        s = copy.deepcopy(self.profile["schedule"])
        kind = self.v_kind.get()
        s["kind"] = kind
        if kind in self.v_time:
            s["time"] = self.v_time[kind].get().strip()
        s["days"] = [i for i, tg in enumerate(self.toggles) if tg.on]
        try:
            s["every_hours"] = int(self.v_hours.get())
        except ValueError:
            s["every_hours"] = 0
        s["from"], s["to"] = self.v_from.get().strip(), self.v_to.get().strip()
        md = self.v_mday.get()
        s["month_day"] = "last" if md == t("w_last") else (int(md) if md.isdigit() else 0)
        s["max_per_day"] = 1 if self.v_maxday.get() == t("w_once_day") else 0
        s["catch_up"] = bool(self.v_catch.get())
        s["retry"] = sched.RETRY_HOURLY if self.v_retry_on.get() else sched.RETRY_NOTIFY
        s["ac_only"] = bool(self.v_ac.get())
        s["eject_after"] = bool(self.v_eject.get())
        s["notify_success"] = bool(self.v_nok.get())
        return s

    def update_preview(self):
        if not hasattr(self, "lbl_prev"):
            return
        s = self.collect_schedule()
        if s["kind"] == sched.MANUAL:
            text = t("preview_manual")
        elif s["kind"] == sched.ON_CONNECT:
            text = t("preview_connect", disk=sm.dest_label(self.v_dst.get()))
        elif sched.validate(s):
            text = t(sched.validate(s))
        else:
            now = datetime.now()
            text = t("preview") + "   " + "  ·  ".join(sm.date_text(d, now) for d in sched.next_runs(s, now))
        self.lbl_prev.configure(text=text)

    def update_dst_chip(self):
        path = self.v_dst.get().strip()
        self.update_preview()
        if not path:
            return self.dst_chip.set("")
        self.dst_chip.set("…")

        def work(path=path):
            info = watch.quick(watch._probe, path, default={"dest": False})
            try:
                self.after(0, lambda: self._show_dst(path, info))
            except (tk.TclError, RuntimeError):
                pass
        bg(work)

    def _show_dst(self, path, info):
        if not self.winfo_exists() or self.v_dst.get().strip() != path:
            return
        if info.get("dest"):
            free = info.get("free")
            self.dst_chip.set(f"{sm.dest_label(path)} · " + (t("free", size=sm.human_bytes(free)) if free else t("available")))
        else:
            self.dst_chip.set(t("not_connected"))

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
            if src_name and engine.volume_root(path) == path.rstrip("/"):
                path = os.path.join(path, src_name)
            self.v_dst.set(path)

    def delete(self):
        if self.on_delete and self.on_delete(self.profile):
            self.destroy()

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
        s = self.collect_schedule()
        err = sched.validate(s)
        if err:
            return messagebox.showwarning(APP_NAME, t(err), parent=self)
        mode = self.v_mode.get()
        if (mode == config.DELETED_MIRROR and self.profile["deleted_mode"] != config.DELETED_MIRROR
                and not messagebox.askyesno(APP_NAME, t("mirror_warn"), parent=self)):
            return
        excludes = [x.strip() for x in self.txt_ex.get("1.0", "end").splitlines() if x.strip()]
        timing = ("kind", "time", "days", "every_hours", "from", "to", "month_day", "max_per_day")
        changed = any(s[k] != self.orig_schedule.get(k) for k in timing) or dst != self.profile["destination"]
        self.profile.update(name=name, source=src, destination=dst, share_url=self.v_url.get().strip(),
                            deleted_mode=mode, retention_days=days, excludes=excludes,
                            include_nas_trash=self.v_nas_trash.get(), schedule=s)
        self.destroy()
        self.on_save(self.profile, changed)


def main():
    root = tk.Tk()
    AncorApp(root)
    root.lift()
    root.attributes("-topmost", True)
    root.after(400, lambda: root.attributes("-topmost", False))
    root.mainloop()


if __name__ == "__main__":
    main()
