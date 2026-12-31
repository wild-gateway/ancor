"""Small drawn widgets. On macOS, Tk's native buttons ignore colours, so Ancor draws its own."""

import sys
import tkinter as tk
import tkinter.font as tkfont

MAC = sys.platform == "darwin"
FAMILY = ".AppleSystemUIFont" if MAC else "DejaVu Sans"
MONO = "Menlo" if MAC else "DejaVu Sans Mono"
K = 1.0  # sizes are in screen pixels (negative Tk sizes), the same on every Mac

# palette (flat colours only)
INK, MUT, LINE, BG, WHITE = "#13202D", "#5B6B7C", "#DDE3EA", "#F3F5F8", "#FFFFFF"
SOFT = "#EEF1F5"
TEAL, TEAL_DARK, TEAL_BG, TEAL_TEXT = "#17A589", "#128A72", "#E3F4EF", "#0F7A65"
OK, WARN, ERR, RUN, OFF = "#2FB36B", "#E8A317", "#D94B3D", "#2F7BC0", "#A0AAB4"
WARN_BG, WARN_LINE, WARN_TEXT = "#FFF6E3", "#F2D9A0", "#A86F00"
ERR_BG, ERR_LINE = "#FDF2F1", "#F3CFCB"
RUN_BG, RUN_LINE, RUN_TRACK = "#F3F8FD", "#D3E4F4", "#DCE8F4"
EMPTY = "#E1E6EC"


def font(size=13, weight="normal", family=None):
    # a negative size means pixels: Tk on macOS would otherwise scale points by about 1.3
    return (family or FAMILY, -max(8, round(size)), weight)


def mono(size=11):
    return (MONO, -max(8, round(size)))


def text_width(text, f):
    return tkfont.Font(font=f).measure(text)


def round_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, splinesteps=12, **kw)


class Panel(tk.Canvas):
    """A rounded box. Put widgets in .inner (a Frame with the box colour)."""

    def __init__(self, parent, fill=WHITE, border=LINE, radius=10, pad=16, outer=None, **kw):
        outer = outer or parent.cget("bg")
        kw.setdefault("height", 1)       # never start with Tk's default 7 cm: the page would jump
        super().__init__(parent, bg=outer, highlightthickness=0, bd=0, **kw)
        self.fill, self.border, self.radius, self.pad = fill, border, radius, pad
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, window=self.inner, anchor="nw")
        self.bind("<Configure>", self._redraw)
        self.inner.bind("<Configure>", self._fit)
        for ms in (30, 250, 800):          # macOS does not always send <Configure> after the first layout
            self.after(ms, self._fit)

    def set_colors(self, fill=None, border=None):
        self.fill = fill or self.fill
        self.border = border or self.border
        self.inner.configure(bg=self.fill)
        for w in self.inner.winfo_children():
            _recolor(w, self.fill)
        self._redraw()

    def _fit(self, _e=None):
        if not self.winfo_exists():
            return
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if self.winfo_reqheight() != h:     # never read cget("height"): macOS may answer "7c"
            self.configure(height=h)

    def _redraw(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("box")
        round_rect(self, 1, 1, w - 1, h - 1, self.radius, fill=self.fill, outline=self.border, width=1, tags="box")
        self.tag_lower("box")
        self.itemconfigure(self._win, width=max(10, w - 2 * self.pad))


def _recolor(w, bg):
    try:
        if w.cget("bg") not in (WHITE, BG, WARN_BG, RUN_BG, ERR_BG, TEAL_BG, "#F4FBF9", SOFT):
            return
        w.configure(bg=bg)
    except tk.TclError:
        return
    for c in w.winfo_children():
        _recolor(c, bg)


def light(win):
    """Ancor is drawn in light colours: keep macOS native bits (menus, comboboxes) light too,
    even when the Mac is in dark mode."""
    if not MAC:
        return
    try:
        win.tk.call("::tk::unsupported::MacWindowStyle", "appearance", win, "aqua")
    except tk.TclError:
        pass


def fit_all(widget):
    """Size every Panel inside widget to its content, before the page is shown."""
    for w in widget.winfo_children():
        fit_all(w)
        if isinstance(w, Panel):
            w._fit()


class Button(tk.Canvas):
    """Flat rounded button. kind: primary | normal | danger | link"""

    STYLES = {
        "primary": (TEAL, TEAL, "#FFFFFF", TEAL_DARK),
        "normal": (WHITE, LINE, INK, SOFT),
        "danger": (WHITE, "#F0C4BF", ERR, ERR_BG),
        "link": (None, None, TEAL, None),
        "dangerlink": (None, None, ERR, None),
    }

    def __init__(self, parent, text, command=None, kind="normal", size=13, padx=14, pady=7):
        self.bgc = parent.cget("bg")
        super().__init__(parent, bg=self.bgc, highlightthickness=0, bd=0, cursor="hand2" if not MAC else "pointinghand")
        self.text, self.command, self.kind = text, command, kind
        self.f = font(size, "bold")
        self.padx, self.pady = padx, pady
        self.enabled = True
        self.hover = False
        self._size()
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))

    def _size(self):
        tw = text_width(self.text, self.f)
        th = tkfont.Font(font=self.f).metrics("linespace")
        px = 0 if self.kind in ("link", "dangerlink") else self.padx
        self.configure(width=tw + 2 * px + 2, height=th + 2 * self.pady)
        self._draw()

    def set_text(self, text):
        self.text = text
        self._size()

    def set_enabled(self, on):
        self.enabled = on
        self._draw()

    def _hover(self, on):
        self.hover = on
        self._draw()

    def _click(self, _e):
        if self.enabled and self.command:
            self.command()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        fill, line, fg, hover = self.STYLES[self.kind]
        if not self.enabled:
            fg = OFF
            if fill == TEAL:
                fill, line, fg = "#B8DED5", "#B8DED5", "#FFFFFF"
        elif self.hover and hover:
            fill = hover if self.kind != "primary" else TEAL_DARK
        if fill:
            round_rect(self, 1, 1, w - 1, h - 1, 7, fill=fill, outline=line, width=1)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.f)


class Dot(tk.Canvas):
    def __init__(self, parent, color=OFF, size=10):
        super().__init__(parent, width=size + 2, height=size + 2, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.size = size
        self.set(color)

    def set(self, color, ring=False):
        self.delete("all")
        s = self.size
        if ring:
            self.create_oval(1, 1, s + 1, s + 1, outline=color, width=2)
        else:
            self.create_oval(1, 1, s + 1, s + 1, fill=color, outline="")


class Progress(tk.Canvas):
    def __init__(self, parent, track=RUN_TRACK, color=RUN, height=8):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.track, self.color, self.value, self.busy = track, color, 0, False
        self._phase = 0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, pct, busy=False):
        self.value, self.busy = max(0, min(100, pct)), busy
        self._draw()

    def step(self):
        self._phase = (self._phase + 3) % 100
        if self.busy:
            self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_reqheight()
        round_rect(self, 0, 0, w, h, h / 2, fill=self.track, outline="")
        if self.busy:
            x = w * self._phase / 100
            round_rect(self, x - w * .15, 0, x + w * .15, h, h / 2, fill=self.color, outline="")
        elif self.value > 0:
            round_rect(self, 0, 0, max(h, w * self.value / 100), h, h / 2, fill=self.color, outline="")


class Strip(tk.Canvas):
    """The last N days as small coloured cells."""

    def __init__(self, parent, n=30, height=16):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.cells = [EMPTY] * n
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, colors):
        self.cells = colors
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h, n = self.winfo_width(), self.winfo_reqheight(), len(self.cells)
        gap = 2
        cw = (w - gap * (n - 1)) / max(1, n)
        for i, c in enumerate(self.cells):
            x = i * (cw + gap)
            round_rect(self, x, 0, x + cw, h, 2, fill=c, outline="")


class Check(tk.Frame):
    """A checkbox drawn in the Ancor colours, with a label and an optional hint."""

    def __init__(self, parent, text, var, hint=None, locked=False, command=None):
        super().__init__(parent, bg=parent.cget("bg"))
        self.var, self.locked, self.command = var, locked, command
        self.box = tk.Canvas(self, width=18, height=18, bg=self.cget("bg"), highlightthickness=0, bd=0)
        self.box.grid(row=0, column=0, sticky="nw", padx=(0, 9), pady=(1, 0))
        self.lbl = tk.Label(self, text=text, bg=self.cget("bg"), fg=INK, font=font(13), anchor="w", justify="left")
        self.lbl.grid(row=0, column=1, sticky="w")
        if hint:
            tk.Label(self, text=hint, bg=self.cget("bg"), fg=MUT, font=font(11.5), anchor="w", justify="left",
                     wraplength=560).grid(row=1, column=1, sticky="w")
        for w in (self.box, self.lbl):
            w.bind("<Button-1>", self.toggle)
        var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def toggle(self, _e=None):
        if self.locked:
            return
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def draw(self):
        c = self.box
        c.delete("all")
        on = bool(self.var.get())
        if self.locked:
            round_rect(c, 1, 1, 17, 17, 4, fill="#B9C4D0", outline="#B9C4D0")
        elif on:
            round_rect(c, 1, 1, 17, 17, 4, fill=TEAL, outline=TEAL)
        else:
            round_rect(c, 1, 1, 17, 17, 4, fill=WHITE, outline="#9AA7B4", width=1.5)
        if on or self.locked:
            c.create_line(5, 9.5, 8, 12.5, 13.5, 6, fill=WHITE, width=2, capstyle="round", joinstyle="round")


class Radio(tk.Canvas):
    def __init__(self, parent, var, value, command=None):
        super().__init__(parent, width=18, height=18, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.var, self.value, self.command = var, value, command
        self.bind("<Button-1>", self.pick)
        var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def pick(self, _e=None):
        self.var.set(self.value)
        if self.command:
            self.command()

    def draw(self):
        self.delete("all")
        on = self.var.get() == self.value
        self.configure(bg=self.master.cget("bg"))
        self.create_oval(1.5, 1.5, 16.5, 16.5, fill=WHITE, outline=TEAL if on else "#9AA7B4", width=1.5)
        if on:
            self.create_oval(5, 5, 13, 13, fill=TEAL, outline="")


class Toggle(tk.Canvas):
    """Weekday button: L M M G V S D."""

    def __init__(self, parent, text, on=False, command=None):
        super().__init__(parent, width=30, height=27, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.text, self.on, self.command = text, on, command
        self.bind("<Button-1>", self._click)
        self.draw()

    def _click(self, _e):
        self.on = not self.on
        self.draw()
        if self.command:
            self.command()

    def draw(self):
        self.delete("all")
        self.configure(bg=self.master.cget("bg"))
        round_rect(self, 1, 1, 29, 26, 6, fill=TEAL if self.on else WHITE,
                   outline=TEAL if self.on else "#CBD3DD")
        self.create_text(15, 13.5, text=self.text, fill=WHITE if self.on else MUT, font=font(11.5, "bold"))


class Chip(tk.Canvas):
    def __init__(self, parent, text="", fill=SOFT, fg="#33475B", size=11.5):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.f = font(size, "bold" if fill != SOFT else "normal")
        self.set(text, fill, fg)

    def set(self, text, fill=None, fg=None):
        self.text = text
        self.fill = fill or getattr(self, "fill", SOFT)
        self.fg = fg or getattr(self, "fg", "#33475B")
        w = text_width(text, self.f) + 20
        h = tkfont.Font(font=self.f).metrics("linespace") + 9
        self.configure(width=w, height=h, bg=self.master.cget("bg"))
        self.delete("all")
        if text:
            round_rect(self, 0, 0, w, h, 6, fill=self.fill, outline="")
            self.create_text(w / 2, h / 2, text=text, fill=self.fg, font=self.f)


class Scrollable(tk.Frame):
    """A vertically scrolling area. Put widgets in .body"""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.sb.pack(side="right", fill="y")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._scroll(-3), add="+")
        self.bind_all("<Button-5>", lambda e: self._scroll(3), add="+")

    def _inside(self, e):
        w = e.widget
        while w is not None:
            if w is self:
                return True
            w = getattr(w, "master", None)
        return False

    def _wheel(self, e):
        if self._inside(e):
            self._scroll(-e.delta if MAC else -int(e.delta / 120) * 3)

    def _scroll(self, n):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(n, "units")


class Timeline(tk.Canvas):
    """The last 30 days, one big cell per day, day numbers below, hover for details."""

    def __init__(self, parent, on_hover=None):
        super().__init__(parent, height=62, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.days, self.on_hover, self.hit = [], on_hover, []
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._hover(None))
        self.current = None

    def set(self, days):
        """days: [(date, colour, text_for_hover, is_today, month_label_or_None)]"""
        self.days = days
        self._draw()

    def _draw(self):
        self.delete("all")
        self.hit = []
        n = len(self.days)
        if not n:
            return
        w, gap, ch, m = self.winfo_width(), 4, 30, 3      # m: room for the outline of today
        cw = (w - 2 * m - gap * (n - 1)) / n
        for i, (day, color, _text, today, month) in enumerate(self.days):
            x = m + i * (cw + gap)
            tag = f"d{i}"
            round_rect(self, x, 2, x + cw, 2 + ch, 5, fill=color, outline="", tags=(tag, "cell"))
            if today:
                round_rect(self, x - 2, 0, x + cw + 2, 4 + ch, 7, fill="", outline=INK, width=2)
            label = month or str(day.day)
            self.create_text(x + cw / 2, ch + 16, text=label, fill=INK if (today or month) else MUT,
                             font=font(10.5, "bold" if (today or month) else "normal"))
            self.hit.append((x, x + cw + gap))

    def _motion(self, e):
        idx = None
        for i, (a, b) in enumerate(self.hit):
            if a <= e.x < b:
                idx = i
                break
        self._hover(idx)

    def _hover(self, idx):
        if idx == self.current:
            return
        self.current = idx
        if self.on_hover:
            self.on_hover(None if idx is None else self.days[idx][2])


LED_COLORS = {  # (ring, body, highlight), the same lights as Ancor 1.0
    "on": ("#0E8F6E", "#22C55E", "#BBF7D0"),
    "off": ("#9F1D1D", "#EF4444", "#FECACA"),
    "idle": ("#4B5563", "#9CA3AF", "#E5E7EB"),
}


class Led(tk.Canvas):
    """A small round light: on (green), off (red) or idle (gray, still checking)."""

    def __init__(self, parent, state="idle", size=13):
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.size = size
        self.set(state)

    def set(self, state):
        ring, body, light = LED_COLORS[state]
        n = self.size
        self.delete("all")
        self.create_oval(0.5, 0.5, n - 0.5, n - 0.5, fill=ring, outline="")
        self.create_oval(2, 2, n - 2, n - 2, fill=body, outline="")
        self.create_oval(3.5, 3, n / 2 + .5, n / 2 - .5, fill=light, outline="")
