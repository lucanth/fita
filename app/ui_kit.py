"""Shared look for every Fita page: palette, widgets, drop support."""
import ctypes
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont, ttk
from i18n import tr

BG = "#0A1317"
SIDEBAR = "#060D10"
PANEL = "#111E23"
RAISED = "#18282E"
LINE = "#25393F"
HOVER = "#2F4950"
GLASS_EDGE_TOP = (150, 235, 210, 70)     # rim highlight of glass cards (RGBA)
GLASS_EDGE_BOTTOM = (120, 170, 175, 18)
TEXT = "#F2F7F5"
MUTED = "#9AAFB0"
FAINT = "#7E9497"
ACCENT = "#76E5BA"
ACCENT_HOVER = "#A8F2D6"
ACCENT_SOFT = "#1C3A31"
DARK = "#0D211B"
ERROR = "#FFB5AA"
WARN = "#F5D38A"
AUDIO = "#C9D8FF"
FONT = "Segoe UI"
ICONS = "Segoe Fluent Icons"
DND = False


def setup(root):
    """Fonts, ttk styles and drag-and-drop. Call once after creating the root."""
    global ICONS, DND, FONT
    families = set(tkfont.families(root))
    if ICONS not in families:
        ICONS = "Segoe MDL2 Assets"
    if "Segoe UI Variable Text" in families:
        FONT = "Segoe UI Variable Text"
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Fita.Horizontal.TProgressbar", background=ACCENT, troughcolor=RAISED,
                    bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT, thickness=8)
    style.configure("Thin.Horizontal.TProgressbar", background=ACCENT, troughcolor=LINE,
                    bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT, thickness=4)
    style.configure("Fita.TCombobox", fieldbackground=LINE, background=LINE, foreground=TEXT, arrowcolor=TEXT,
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, padding=4)
    style.map("Fita.TCombobox", fieldbackground=[("readonly", LINE), ("disabled", RAISED)],
              foreground=[("readonly", TEXT), ("disabled", FAINT)], background=[("active", HOVER)])
    style.configure("Fita.Treeview", background=BG, fieldbackground=BG, foreground=TEXT,
                    rowheight=28, borderwidth=0, font=(FONT, 10))
    style.map("Fita.Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", ACCENT)])
    style.configure("Fita.Treeview.Heading", background=RAISED, foreground=MUTED, relief="flat",
                    borderwidth=0, font=(FONT, 9, "bold"), padding=(8, 5))
    style.map("Fita.Treeview.Heading", background=[("active", LINE)])
    style.layout("Fita.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Fita.Vertical.TScrollbar", background=LINE, troughcolor=BG, bordercolor=BG,
                    arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE)
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", DARK)
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(root)
        DND = True
    except Exception:
        DND = False


def text(parent, value="", size=10, *, color=TEXT, bg=BG, bold=False, variable=None, **options):
    if variable is not None:
        options["textvariable"] = variable
    return tk.Label(parent, text=value, bg=bg, fg=color, anchor="w", justify="left",
                    font=(FONT, size, "bold" if bold else "normal"), **options)


def icon(parent, glyph, size=12, *, color=MUTED, bg=BG, **options):
    return tk.Label(parent, text=glyph, bg=bg, fg=color, font=(ICONS, size), **options)


def mix(start, end, t):
    a, b = int(start[1:], 16), int(end[1:], 16)
    channels = [round(((a >> s) & 255) + (((b >> s) & 255) - ((a >> s) & 255)) * t) for s in (16, 8, 0)]
    return "#%02X%02X%02X" % tuple(channels)


def tween(widget, option, end, ms=140, steps=7):
    """Ease a colour option (bg/fg) to a new value. Cheap: a few after() calls, cancels the previous run."""
    try:
        start = widget.cget(option)
        if not start.startswith("#") or len(start) != 7:
            widget.configure(**{option: end})
            return
    except tk.TclError:
        return
    job = getattr(widget, "_fita_tween", {}).get(option)
    if job:
        widget.after_cancel(job)

    def step(i):
        t = 1 - (1 - i / steps) ** 3  # ease-out
        try:
            widget.configure(**{option: mix(start, end, t)})
        except tk.TclError:
            return
        if i < steps:
            widget._fita_tween[option] = widget.after(ms // steps, step, i + 1)
        else:
            widget._fita_tween.pop(option, None)

    if not hasattr(widget, "_fita_tween"):
        widget._fita_tween = {}
    step(1)


def stop_tween(widget, option="bg"):
    job = getattr(widget, "_fita_tween", {}).pop(option, None)
    if job:
        widget.after_cancel(job)


def button(parent, label, action, primary=False, small=False, glyph=None):
    normal, hover = (ACCENT, ACCENT_HOVER) if primary else (LINE, HOVER)
    widget = tk.Button(
        parent, text=f"{glyph}  {label}" if glyph else label, command=action, relief="flat", borderwidth=0,
        bg=normal, fg=DARK if primary else TEXT,
        activebackground=hover, activeforeground=DARK if primary else TEXT, disabledforeground=FAINT,
        highlightthickness=0, font=(FONT, 9 if small else 10, "bold"),
        padx=12 if small else 18, pady=4 if small else 8, cursor="hand2",
    )
    widget.bind("<Enter>", lambda _: widget["state"] != "disabled" and tween(widget, "bg", hover))
    widget.bind("<Leave>", lambda _: tween(widget, "bg", normal))
    return widget


class GlassCard(tk.Canvas):
    """Rounded card with a glass rim (light top edge fading down), drawn once per size with Pillow."""

    RADIUS = 16
    INSET = 7

    def __init__(self, parent, expand=False, fill=PANEL, back=None):
        back = back or parent.cget("bg")
        super().__init__(parent, bg=back, highlightthickness=0, borderwidth=0, height=40)
        self.expand, self.fill, self.back = expand, fill, back
        self.inner = tk.Frame(self, bg=fill)
        self.window = self.create_window(self.INSET, self.INSET, window=self.inner, anchor="nw")
        self.image = None
        self.size = None
        self.pending = None
        self.bind("<Configure>", self.resized)
        if not expand:
            self.inner.bind("<Configure>", self.follow, add="+")

    def follow(self, _=None):
        height = self.inner.winfo_reqheight() + 2 * self.INSET
        if int(self.cget("height")) != height:
            self.configure(height=height)

    def resized(self, event):
        width, height = event.width, event.height
        self.itemconfigure(self.window, width=max(1, width - 2 * self.INSET))
        if self.expand:
            self.itemconfigure(self.window, height=max(1, height - 2 * self.INSET))
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(25, self.paint)

    def paint(self):
        self.pending = None
        width, height = self.winfo_width(), self.winfo_height()
        if width < 4 or height < 4 or (width, height) == self.size:
            return
        self.size = (width, height)
        from PIL import Image, ImageDraw, ImageTk
        scale = 2  # draw at 2x and shrink: smooth corners
        w, h, r = width * scale, height * scale, self.RADIUS * scale
        base = Image.new("RGBA", (w, h), self.back)
        draw = ImageDraw.Draw(base)
        draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=self.fill)
        rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, outline=255, width=2 * scale)
        gradient = Image.linear_gradient("L").resize((1, h)).resize((w, h))  # 0 at top → 255 at bottom
        top, bottom = Image.new("RGBA", (w, h), GLASS_EDGE_TOP), Image.new("RGBA", (w, h), GLASS_EDGE_BOTTOM)
        rim = Image.composite(bottom, top, gradient)
        rim.putalpha(Image.composite(rim.getchannel("A"), Image.new("L", (w, h), 0), mask))
        sheen = Image.new("L", (w, h), 0)  # faint light on the upper part of the glass
        ImageDraw.Draw(sheen).rounded_rectangle((2 * scale, 2 * scale, w - 2 * scale, min(h, 46 * scale)),
                                                radius=r, fill=9)
        base = Image.alpha_composite(base, Image.merge("RGBA", [Image.new("L", (w, h), 255)] * 3 + [sheen]))
        base = Image.alpha_composite(base, rim)
        self.image = ImageTk.PhotoImage(base.resize((width, height), Image.LANCZOS))
        self.delete("glass")
        self.create_image(0, 0, image=self.image, anchor="nw", tags="glass")
        self.tag_lower("glass")


def _rgb(color):
    value = int(color[1:], 16)
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


class GlassTile(GlassCard):
    """Inner block with a "liquid glass" look: soft drop shadow, a lit bevel that fades down, a curved
    specular highlight on top and a rim that is bright at the top-left and fades to the bottom-right.
    Active tiles get a mint glow and rim. Rendered once per size/state with Pillow (blurs at 1/4 size)."""

    RADIUS = 12
    INSET = 6

    def __init__(self, parent, expand=False, fill=RAISED, back=None, active=False):
        self.active = active
        super().__init__(parent, expand=expand, fill=fill, back=back)

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.size = None
            self.paint()

    def paint(self):
        self.pending = None
        width, height = self.winfo_width(), self.winfo_height()
        if width < 8 or height < 8 or (width, height) == self.size:
            return
        self.size = (width, height)
        from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk
        s = 2
        w, h, r = width * s, height * s, self.RADIUS * s
        body = (s, 0, w - s - 1, h - 2 * s - 1)  # leave room for the shadow below

        def soft(mask, radius):
            # Blur at a quarter of the size: same look, a fraction of the cost on large tiles.
            small = mask.resize((max(1, w // 4), max(1, h // 4)), Image.BILINEAR)
            return small.filter(ImageFilter.GaussianBlur(radius / 4)).resize((w, h), Image.BILINEAR)

        image = Image.new("RGBA", (w, h), _rgb(self.back) + (255,))
        shadow = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shadow).rounded_rectangle((2 * s, 3 * s, w - 2 * s, h - 1), radius=r, fill=120)
        image.paste((0, 0, 0, 255), mask=soft(shadow, 5 * s))

        shape = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shape).rounded_rectangle(body, radius=r, fill=255)
        # Glass body: a touch lighter at the top, settling to the fill colour.
        top, base = _rgb(mix(self.fill, "#FFFFFF", 0.07)), _rgb(self.fill)
        ramp = Image.linear_gradient("L").resize((1, h)).resize((w, h))
        fill = Image.composite(Image.new("RGB", (w, h), base), Image.new("RGB", (w, h), top),
                               ramp.point(lambda v: min(255, v * 3)))
        image.paste(fill, mask=shape)

        if self.active:  # mint light pooling at the left edge
            glow = Image.new("L", (w, h), 0)
            ImageDraw.Draw(glow).ellipse((-w // 6, -h // 2, w // 5, h + h // 2), fill=95)
            image.paste(_rgb(ACCENT), mask=ImageChops.multiply(soft(glow, 14 * s), shape))

        # Specular highlight: a thin curved band of light just under the top edge.
        spec = Image.new("L", (w, h), 0)
        ImageDraw.Draw(spec).ellipse((body[0] + w // 10, -4 * s, body[2] - w // 10, 9 * s), fill=110)
        image.paste((255, 255, 255), mask=ImageChops.multiply(soft(spec, 4 * s), shape))

        # Rim: bright at the top-left, fading to almost nothing at the bottom-right.
        rim = Image.new("L", (w, h), 0)
        ImageDraw.Draw(rim).rounded_rectangle(body, radius=r, outline=255, width=s + 1)
        down = Image.linear_gradient("L").resize((w, h))                 # 0 top -> 255 bottom
        across = Image.linear_gradient("L").rotate(90).resize((w, h))     # 0 left -> 255 right
        diagonal = Image.blend(down, across, 0.35)                         # mostly vertical, a bit diagonal
        high, low = (230, 30) if self.active else (175, 12)
        rim = ImageChops.multiply(rim, diagonal.point(lambda v: high - (high - low) * min(255, v * 1.6) // 255))
        image.paste(_rgb(ACCENT if self.active else "#E8FBF4"), mask=rim)

        # Inner shade along the bottom edge gives the glass some thickness.
        shade = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shade).rectangle((0, body[3] - 4 * s, w, h), fill=45)
        image.paste((0, 0, 0), mask=ImageChops.multiply(soft(shade, 3 * s), shape))

        self.image = ImageTk.PhotoImage(image.resize((width, height), Image.LANCZOS))
        self.delete("glass")
        self.create_image(0, 0, image=self.image, anchor="nw", tags="glass")
        self.tag_lower("glass")


def tile(parent, expand=False, fill=RAISED, padx=12, pady=8, active=False, **pack):
    """Pack a GlassTile and return (tile, content frame)."""
    shell = GlassTile(parent, expand=expand, fill=fill, active=active)
    shell.pack(fill="both" if expand else "x", expand=expand, **pack)
    shell.inner.configure(padx=padx, pady=pady)
    return shell, shell.inner


def card(parent, title=None, aside=None, expand=False, pady=(0, 12)):
    shell = GlassCard(parent, expand=expand)
    shell.pack(fill="both" if expand else "x", expand=expand, pady=pady)
    box = shell.inner
    box.configure(padx=14, pady=10)
    if title:
        head = tk.Frame(box, bg=PANEL)
        head.pack(fill="x", pady=(0, 10))
        text(head, title, 11, bg=PANEL, bold=True).pack(side="left")
        if aside is not None:
            tk.Label(head, textvariable=aside, bg=PANEL, fg=MUTED, font=(FONT, 9)).pack(side="right")
    return box


def entry(parent, variable, width=None, bg=BG):
    options = {"width": width} if width else {}
    return tk.Entry(parent, textvariable=variable, bg=bg, fg=TEXT, insertbackground=TEXT, relief="flat",
                    font=(FONT, 10), highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT, **options)


def combo(parent, variable, values, width):
    return ttk.Combobox(parent, textvariable=variable, values=values, width=width, style="Fita.TCombobox",
                        state="readonly", font=(FONT, 10))


def check(parent, label, variable, bg=PANEL, color=MUTED, command=None):
    return tk.Checkbutton(parent, text=label, variable=variable, bg=bg, fg=color, selectcolor=BG,
                          activebackground=bg, activeforeground=TEXT, font=(FONT, 9), highlightthickness=0,
                          cursor="hand2", command=command)


class Segmented(tk.Frame):
    """Row of pill buttons bound to a StringVar (one choice)."""

    def __init__(self, parent, variable, options, bg=PANEL, size=9):
        super().__init__(parent, bg=LINE, padx=1, pady=1)
        self.variable = variable
        self.cells = {}
        self.enabled = True
        for index, (key, label) in enumerate(options.items()):
            cell = tk.Label(self, text=label, bg=BG, fg=MUTED, font=(FONT, size, "bold"), padx=12, pady=5,
                            cursor="hand2")
            cell.pack(side="left", fill="x", expand=True, padx=(0 if index == 0 else 1, 0))
            cell.bind("<Button-1>", lambda _, value=key: self.pick(value))
            cell.bind("<Enter>", lambda _, c=cell, value=key: self.hover(c, value, True))
            cell.bind("<Leave>", lambda _, c=cell, value=key: self.hover(c, value, False))
            self.cells[key] = cell
        variable.trace_add("write", lambda *_: self.paint())
        self.paint()

    def pick(self, value):
        if self.enabled:
            self.variable.set(value)

    def hover(self, cell, value, inside):
        if self.enabled and value != self.variable.get():
            tween(cell, "bg", RAISED if inside else BG, ms=100)

    def paint(self):
        for key, cell in self.cells.items():
            stop_tween(cell)
            chosen = key == self.variable.get()
            cell.configure(bg=ACCENT if chosen else BG, fg=DARK if chosen else (MUTED if self.enabled else FAINT))

    def set_enabled(self, enabled):
        self.enabled = enabled
        for cell in self.cells.values():
            cell.configure(cursor="hand2" if enabled else "arrow")
        self.paint()


class FileList(GlassTile):
    """Treeview with an auto-hiding scrollbar and an empty-state drop hint, inside a liquid-glass tile."""

    def __init__(self, parent, columns, empty, height=8, on_click=None):
        super().__init__(parent, expand=True, fill=BG)
        box = self.inner
        self.scrollbar = ttk.Scrollbar(box, orient="vertical", style="Fita.Vertical.TScrollbar")
        self.tree = ttk.Treeview(box, columns=[key for key, *_ in columns[1:]], style="Fita.Treeview",
                                 selectmode="extended", height=height)
        self.tree.configure(yscrollcommand=self.autohide)
        first = columns[0]
        self.tree.heading("#0", text=first[1], anchor="w")
        self.tree.column("#0", stretch=True, width=first[2])
        for key, title, width, anchor in columns[1:]:
            self.tree.heading(key, text=title, anchor=anchor)
            self.tree.column(key, width=width, stretch=False, anchor=anchor)
        for tag, color in (("audio", AUDIO), ("wait", MUTED), ("run", ACCENT), ("ok", TEXT), ("error", ERROR),
                           ("cancel", FAINT), ("skip", WARN)):
            self.tree.tag_configure(tag, foreground=color)
        self.scrollbar.configure(command=self.tree.yview)
        # Empty state replaces the table (no overlay: an overlay left unpainted patches on the heading row).
        self.empty = tk.Label(box, text=empty, bg=BG, fg=FAINT, font=(FONT, 10), justify="center",
                              cursor="hand2" if on_click else "", height=max(4, int(height * 1.6)))
        if on_click:
            self.empty.bind("<Button-1>", lambda _: on_click())
        self.refresh_empty()

    def autohide(self, first, last):
        if float(first) <= 0 and float(last) >= 1:
            self.scrollbar.pack_forget()
        elif not self.scrollbar.winfo_ismapped() and self.tree.winfo_manager():
            self.scrollbar.pack(side="right", fill="y", before=self.tree)
        self.scrollbar.set(first, last)

    def refresh_empty(self):
        if self.tree.get_children():
            if self.empty.winfo_manager():
                self.empty.pack_forget()
            if not self.tree.winfo_manager():
                self.tree.pack(side="left", fill="both", expand=True)
        else:
            if self.tree.winfo_manager():
                self.tree.pack_forget()
                self.scrollbar.pack_forget()
            if not self.empty.winfo_manager():
                self.empty.pack(fill="both", expand=True)


def enable_drop(widget, on_files, on_text=None):
    """Accept files (and optionally text such as links) dropped anywhere on widget or its children."""
    if not DND:
        return
    from tkinterdnd2 import DND_FILES, DND_TEXT

    banner = tk.Label(widget, text=tr("Solte para adicionar"), bg=ACCENT, fg=DARK, font=(FONT, 10, "bold"), pady=7)
    state = {"hide": None}

    def entered(event):
        if state["hide"]:
            widget.after_cancel(state["hide"])
            state["hide"] = None
        if not banner.winfo_ismapped():
            banner.place(relx=0, rely=0, relwidth=1)
            banner.lift()
        return event.action

    def left(event=None):
        # Moving between child widgets fires leave+enter; wait a moment before hiding.
        if not state["hide"]:
            state["hide"] = widget.after(150, hide)
        return event.action if event is not None else None

    def hide():
        state["hide"] = None
        banner.place_forget()

    def dropped(event):
        hide()
        data = event.data or ""
        try:
            items = [Path(item) for item in widget.tk.splitlist(data)]
        except tk.TclError:
            items = []
        if on_text and not any(item.exists() for item in items):
            on_text(data)
        else:
            on_files(items)
        return event.action

    widget._fita_drop = dropped  # kept for tests
    widget._fita_dnd = (entered, left)

    def register(target):
        try:
            target.drop_target_register(*((DND_FILES, DND_TEXT) if on_text else (DND_FILES,)))
            target.dnd_bind("<<Drop>>", dropped)
            target.dnd_bind("<<DropEnter>>", entered)
            target.dnd_bind("<<DropPosition>>", entered)
            target.dnd_bind("<<DropLeave>>", left)
        except tk.TclError:
            pass
        for child in target.winfo_children():
            if not isinstance(child, tk.Toplevel):
                register(child)

    register(widget)


def desktop_folder():
    path = ctypes.create_unicode_buffer(260)
    result = ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, path)
    return Path(path.value) if result == 0 else Path.home()


def downloads_folder():
    # FOLDERID_Downloads
    try:
        guid = (ctypes.c_byte * 16).from_buffer_copy(
            bytes.fromhex("90e24d373f126545916439c4925e467b"))
        pointer = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(pointer)) == 0:
            return Path(pointer.value)
    except Exception:
        pass
    return Path.home() / "Downloads"


def patterns(extensions):
    return " ".join(f"*{item}" for item in sorted(extensions))


def window_chrome(root):
    """Dark Windows 11 title bar in the app's own colour (DWM). Silently ignored on older Windows."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))  # immersive dark mode
        for attribute, colour in ((35, SIDEBAR), (34, LINE)):  # caption and border colour (COLORREF = 0x00BBGGRR)
            value = int(colour[1:], 16)
            ref = ctypes.c_int(((value & 255) << 16) | (value & 0xFF00) | (value >> 16))
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(ref), ctypes.sizeof(ref))
    except Exception:
        pass


class Toast:
    """Small notice that slides up in the bottom-right corner and fades back down."""

    def __init__(self, root):
        self.root = root
        self.queue = []
        self.showing = False

    def show(self, message, kind="ok"):
        self.queue.append((message, kind))
        if not self.showing:
            self.next()

    def next(self):
        if not self.queue:
            self.showing = False
            return
        self.showing = True
        message, kind = self.queue.pop(0)
        colour = {"ok": ACCENT, "error": ERROR, "info": AUDIO}.get(kind, ACCENT)
        box = tk.Frame(self.root, bg=RAISED, highlightthickness=1, highlightbackground=colour)
        tk.Frame(box, bg=colour, width=4).pack(side="left", fill="y")
        tk.Label(box, text=message, bg=RAISED, fg=TEXT, font=(FONT, 10), padx=14, pady=10, justify="left",
                 wraplength=360).pack(side="left")
        box.bind("<Button-1>", lambda _: self.hide(box))
        for child in box.winfo_children():
            child.bind("<Button-1>", lambda _: self.hide(box))
        self.slide(box, 0)

    def slide(self, box, i, steps=9, out=False):
        t = i / steps
        ease = 1 - (1 - t) ** 3
        offset = (ease if not out else 1 - ease) * 86
        box.place(relx=1.0, rely=1.0, x=-22, y=60 - offset, anchor="se")
        box.lift()
        if i < steps:
            box.after(16, self.slide, box, i + 1, steps, out)
        elif out:
            box.destroy()
            self.root.after(80, self.next)
        else:
            box._fita_timer = box.after(3600, self.hide, box)

    def hide(self, box):
        if getattr(box, "_fita_hiding", False) or not box.winfo_exists():
            return
        box._fita_hiding = True
        timer = getattr(box, "_fita_timer", None)
        if timer:
            box.after_cancel(timer)
        self.slide(box, 0, out=True)
