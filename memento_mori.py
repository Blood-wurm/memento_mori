#!/usr/bin/env python3
"""
Memento Mori — Death Clock Widget
A borderless desktop reminder of mortality with Stoic wisdom.

Run with:  python memento_mori.py
Config is saved to memento_config.json in the same directory.

Dependencies:
  - tkinter  (included with Python)
  - Pillow   (only required for background image)  →  pip install Pillow
"""

import tkinter as tk
from tkinter import font as tkfont
import json
import os
import sys
import random
import platform
from datetime import datetime, date, timedelta
from types import SimpleNamespace

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    from screeninfo import get_monitors
    SCREENINFO_AVAILABLE = True
except ImportError:
    SCREENINFO_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════
#  CONFIGURATION  — all tuneable values live here
# ═══════════════════════════════════════════════════════════════════

# Window geometry
DEFAULT_WIDTH  = 480      # px — starting width
DEFAULT_HEIGHT = 400      # px — starting height
MIN_WIDTH      = 400      # px — minimum resize width
MIN_HEIGHT     = 300      # px — minimum resize height
RESIZE_BORDER  = 8        # px — edge thickness that triggers resize cursor
SNAP_THRESHOLD = 20       # px — distance from screen edge to trigger snap-to-edge

# ── Path helpers — work both from source and from a PyInstaller exe ──

def _resource_path(name: str) -> str:
    """Path to a read-only bundled resource (image, etc.)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def _data_dir() -> str:
    """Directory for user-writable files (config, quotes).
    Source run: alongside this script.  Frozen exe: %APPDATA%\\MementoMori
    (or ~/.config/MementoMori on Linux)."""
    if getattr(sys, "frozen", False):
        if platform.system() == "Windows":
            base = os.environ.get("APPDATA", os.path.expanduser("~"))
        else:
            base = os.path.join(os.path.expanduser("~"), ".config")
        path = os.path.join(base, "MementoMori")
        os.makedirs(path, exist_ok=True)
        return path
    return os.path.dirname(os.path.abspath(__file__))


# Background image
# Looks for memento_mori.png next to the script (or bundled in the exe).
# Set to None to disable, or to an absolute path to use a different image.
BG_IMAGE_PATH  = _resource_path("memento_mori.png")
BG_IMAGE_ALPHA = 0.18     # image opacity (0.0 = invisible, 1.0 = full)
BG_IMAGE_SCALE = 1.0      # image width as a fraction of the window width

# Death-date generation
DEATH_DATE_START = date(2017,  2, 12)   # earliest possible death date
DEATH_DATE_END   = date(2066, 12, 31)   # latest  possible death date
PAST_PROBABILITY = 0.09                 # 9 % chance the date has already passed

# Colors
BG_COLOR   = "#0a0a0a"   # deep black background
FG_PRIMARY = "#e3dac9"   # bone — primary text, numbers
FG_ACCENT  = "#8b1a1a"   # muted red   — unit labels, divider, footer
FG_QUOTE   = "#b0a898"   # warm grey   — quote body
FG_MUTED   = "#ad927b"   # dim taupe   — attribution line

# Fonts — IM Fell English will be used if installed, otherwise Georgia
FONT_SERIF    = "IM Fell English"
FONT_FALLBACK = "Georgia"

# Internal padding
PAD_X = 28   # horizontal inset of the main content frame
PAD_Y = 20   # vertical  inset of the main content frame

# Persistence — JSON files in the data directory (see _data_dir above)
QUOTES_FILE = os.path.join(_data_dir(), "quotes.json")
CONFIG_FILE = os.path.join(_data_dir(), "memento_config.json")


# ═══════════════════════════════════════════════════════════════════
#  MONITOR GEOMETRY — multi-monitor aware positioning
# ═══════════════════════════════════════════════════════════════════

MIN_VISIBLE = 80   # px of the window that must remain visible on a monitor


def _get_monitors(root=None) -> list:
    """All monitors via screeninfo; falls back to Tk's primary screen."""
    if SCREENINFO_AVAILABLE:
        try:
            mons = get_monitors()
            if mons:
                return mons
        except Exception:
            pass
    if root is not None:
        return [SimpleNamespace(
            x=0, y=0,
            width=root.winfo_screenwidth(),
            height=root.winfo_screenheight(),
            is_primary=True,
        )]
    return [SimpleNamespace(x=0, y=0, width=1920, height=1080, is_primary=True)]


def _primary_monitor(mons: list):
    for m in mons:
        if getattr(m, "is_primary", False):
            return m
    return mons[0]


def _monitor_containing(x: int, y: int, w: int, h: int, mons: list):
    """The monitor with the greatest overlap with the rect, or None."""
    best, best_area = None, 0
    for m in mons:
        ox = max(0, min(x + w, m.x + m.width)  - max(x, m.x))
        oy = max(0, min(y + h, m.y + m.height) - max(y, m.y))
        if ox * oy > best_area:
            best, best_area = m, ox * oy
    return best


def _rect_fits_in_monitor(x: int, y: int, w: int, h: int, mons: list) -> bool:
    """True if at least MIN_VISIBLE px of the rect lies on some monitor."""
    for m in mons:
        ox = min(x + w, m.x + m.width)  - max(x, m.x)
        oy = min(y + h, m.y + m.height) - max(y, m.y)
        if ox >= min(MIN_VISIBLE, w) and oy >= min(MIN_VISIBLE, h):
            return True
    return False


def _validate_or_fallback(x, y, w: int, h: int, mons: list) -> tuple:
    """Return (x, y) if the saved position is usable, otherwise the
    top-right corner of the primary monitor."""
    if x is not None and y is not None and _rect_fits_in_monitor(x, y, w, h, mons):
        return x, y
    p = _primary_monitor(mons)
    return p.x + p.width - w - 16, p.y + 16


# ═══════════════════════════════════════════════════════════════════
#  QUOTES — loaded from quotes.json (user copy, then bundled copy)
# ═══════════════════════════════════════════════════════════════════

# Last-resort quote if no quotes.json can be read at all
FALLBACK_QUOTE = (
    "",
    "You could leave life right now.\n"
    "Let that determine what you do and say and think.",
    "Marcus Aurelius",
    "",
)


# ═══════════════════════════════════════════════════════════════════
#  HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════

def load_config() -> dict:
    """Load persistent configuration from JSON, falling back to defaults."""
    defaults = {
        "window_x":       None,
        "window_y":       None,
        "window_w":       DEFAULT_WIDTH,
        "window_h":       DEFAULT_HEIGHT,
        "death_date":     None,   # ISO-8601 date string
        "death_date_day": None,   # ISO-8601 date — day the death_date was generated
        "height_manual":  False,  # True once the user resizes height by hand
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                defaults.update(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass
    return defaults


def save_config(cfg: dict) -> None:
    """Persist configuration dict to JSON."""
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except OSError:
        pass


def get_or_generate_death_date(cfg: dict) -> date:
    """
    Return today's death date, generating a fresh one when:
      • no date has been stored yet, or
      • the stored date belongs to a previous calendar day.
    The result is written back into cfg (caller must call save_config).
    """
    today_str = date.today().isoformat()
    if cfg.get("death_date") and cfg.get("death_date_day") == today_str:
        return date.fromisoformat(cfg["death_date"])

    today = date.today()

    if random.random() < PAST_PROBABILITY:
        # "already dead" branch — pick a date in the past
        past_end = min(today - timedelta(days=1), DEATH_DATE_END)
        if past_end >= DEATH_DATE_START:
            offset = random.randint(0, (past_end - DEATH_DATE_START).days)
            death  = DEATH_DATE_START + timedelta(days=offset)
        else:
            death = DEATH_DATE_START
    else:
        # Living branch — pick a date in the future
        future_start = max(today + timedelta(days=1), DEATH_DATE_START)
        if future_start <= DEATH_DATE_END:
            offset = random.randint(0, (DEATH_DATE_END - future_start).days)
            death  = future_start + timedelta(days=offset)
        else:
            death = DEATH_DATE_END

    cfg["death_date"]     = death.isoformat()
    cfg["death_date_day"] = today_str
    return death


def _seed_quotes_file() -> None:
    """
    Ensure quotes.json exists in the data directory.  On first run of the
    packaged exe, copies the curated quotes.json bundled inside it.
    No-op when running from source (the data dir IS the source dir).
    """
    if os.path.exists(QUOTES_FILE):
        return
    bundled = _resource_path("quotes.json")
    if bundled == QUOTES_FILE or not os.path.exists(bundled):
        return
    try:
        import shutil
        shutil.copyfile(bundled, QUOTES_FILE)
        print(f"[memento] Seeded quotes file: {QUOTES_FILE}")
    except OSError as e:
        print(f"[memento] Could not seed quotes file: {e}")


def _read_quote_for_today(path: str):
    """Return today's (title, text, author, reflection) from a quotes
    JSON file, or None if the file/key is unusable."""
    key = date.today().strftime("%m-%d")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        entry = data[key]
        return (
            entry.get("title",      ""),
            entry["text"],
            entry["author"],
            entry.get("reflection", ""),
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None


def daily_quote() -> tuple[str, str, str, str]:
    """
    Return (title, text, author, reflection) for today.

    Lookup order:
      1. The user's quotes.json in the data directory  — edit this freely
      2. The bundled quotes.json inside the exe        — pristine copy
      3. FALLBACK_QUOTE                                — last resort
    """
    _seed_quotes_file()

    result = _read_quote_for_today(QUOTES_FILE)
    if result:
        return result

    bundled = _resource_path("quotes.json")
    if bundled != QUOTES_FILE:
        result = _read_quote_for_today(bundled)
        if result:
            return result

    return FALLBACK_QUOTE


def format_duration(td: timedelta) -> tuple[int, int, int, int]:
    """Break the absolute value of a timedelta into (days, hours, minutes, seconds)."""
    total = int(abs(td.total_seconds()))
    d =  total // 86400
    h = (total %  86400) // 3600
    m = (total %   3600) // 60
    s =  total %     60
    return d, h, m, s


def best_serif() -> str:
    """Return the preferred serif font if installed, otherwise the fallback."""
    return FONT_SERIF if FONT_SERIF in tkfont.families() else FONT_FALLBACK


def tracked(text: str, gap: int = 1) -> str:
    """
    Simulate typographic letter-spacing by inserting `gap` spaces between
    every character.  Spaces in the source become gap+1 spaces.
    """
    return (" " * gap).join(text)


# ═══════════════════════════════════════════════════════════════════
#  APPLICATION
# ═══════════════════════════════════════════════════════════════════

class MementoMori(tk.Tk):

    def __init__(self):
        super().__init__()

        self.cfg        = load_config()
        self.death_date = get_or_generate_death_date(self.cfg)
        save_config(self.cfg)

        self._pil_img_orig  = None    # original PIL image (kept for rescaling)
        self._bg_photo      = None    # current PhotoImage (held to prevent GC)
        self._layout_job    = None    # debounce handle for resize events
        self._fitting       = False   # re-entry guard for _fit_height

        self._load_bg_image()
        self._setup_window()
        self._build_canvas()
        self._create_canvas_items()
        self._bind_drag_resize()
        self._build_menu()
        self._schedule_midnight()

        # Defer first layout and tick until the window is actually drawn
        self.after(60, self._layout)
        self.after(80, self._tick)

    # ── Background image ───────────────────────────────────────────

    def _load_bg_image(self) -> None:
        """
        Load BG_IMAGE_PATH with Pillow and pre-multiply the alpha channel
        so it renders at BG_IMAGE_ALPHA opacity over the dark canvas.
        Silently skipped if PIL is unavailable or the path is not set.
        """
        if not BG_IMAGE_PATH or not PIL_AVAILABLE:
            return
        if not os.path.exists(BG_IMAGE_PATH):
            print(f"[memento] Background image not found: {BG_IMAGE_PATH}")
            return
        try:
            img = Image.open(BG_IMAGE_PATH).convert("RGBA")
            *_, a = img.split()
            # Scale the alpha channel by BG_IMAGE_ALPHA to dim the image
            a = a.point(lambda v: int(v * BG_IMAGE_ALPHA))
            img.putalpha(a)
            self._pil_img_orig = img
        except Exception as e:
            print(f"[memento] Could not load background image: {e}")

    def _render_bg_image(self, canvas_w: int, canvas_h: int) -> None:
        """Scale the pre-loaded PIL image to fit the current canvas size and redraw."""
        if not self._pil_img_orig:
            return
        target_w = max(1, int(canvas_w * BG_IMAGE_SCALE))
        ratio    = target_w / self._pil_img_orig.width
        target_h = max(1, int(self._pil_img_orig.height * ratio))
        resized  = self._pil_img_orig.resize((target_w, target_h), Image.LANCZOS)
        self._bg_photo = ImageTk.PhotoImage(resized)
        self.canvas.itemconfig(self._tid_bg, image=self._bg_photo)
        self.canvas.coords(self._tid_bg, canvas_w // 2, canvas_h // 2)
        self.canvas.tag_lower(self._tid_bg)   # keep behind all text items

    # ── Window setup ───────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.overrideredirect(True)
        self.lower()
        self.bind("<FocusIn>", lambda e: self.lower())
        self.configure(bg=BG_COLOR)
        self.title("Memento Mori")

        w = self.cfg["window_w"]
        h = self.cfg["window_h"]

        # Validate the saved position against actual monitor geometry;
        # fall back to the top-right of the primary monitor if invalid.
        mons = _get_monitors(self)
        x, y = _validate_or_fallback(
            self.cfg["window_x"], self.cfg["window_y"], w, h, mons
        )

        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)
        self._set_app_icon()
        self._restore_taskbar_presence()

    def _set_app_icon(self) -> None:
        """Apply the app icon to the window / taskbar button."""
        try:
            ico = _resource_path("memento_mori.ico")
            if platform.system() == "Windows" and os.path.exists(ico):
                self.iconbitmap(ico)
                return
            png = _resource_path("memento_mori.png")
            if os.path.exists(png):
                self._icon_photo = tk.PhotoImage(file=png)  # keep a reference
                self.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _restore_taskbar_presence(self) -> None:
        """Restore the taskbar button removed by overrideredirect (Windows only)."""
        if platform.system() != "Windows":
            return
        try:
            import ctypes
            GWL_EXSTYLE      = -20
            WS_EX_APPWINDOW  = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            self.update_idletasks()
            hwnd  = self.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            self.withdraw()
            self.after(20, self.deiconify)
        except Exception:
            pass

    # ── Canvas & items ─────────────────────────────────────────────

    def _build_canvas(self) -> None:
        """
        The canvas is the single root widget.  It fills the whole window and
        acts as the background layer (image + all text drawn as canvas items).
        Using canvas items — rather than Label widgets — gives true transparency
        so the background image shows behind all text.
        """
        self.canvas = tk.Canvas(self, bg=BG_COLOR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_configure)

    def _create_canvas_items(self) -> None:
        """
        Create every visual element as a canvas item.
        All coordinates start at (0, 0); _layout() positions them correctly.
        """
        serif = best_serif()
        c     = self.canvas

        # Background image placeholder (invisible until _render_bg_image is called)
        self._tid_bg = c.create_image(0, 0, anchor="center")

        # Header
        self._tid_header = c.create_text(
            0, 0,
            text=tracked("REMEMBER. YOU MUST DIE."),
            font=(serif, 15),
            fill=FG_PRIMARY,
            anchor="n",
        )

        # Countdown: four number items + four unit label items
        self._tid_nums  = []
        self._tid_units = []
        for unit in ("d", "h", "m", "s"):
            self._tid_nums.append(
                c.create_text(0, 0, text="0000", font=(serif, 36), fill=FG_PRIMARY, anchor="n")
            )
            self._tid_units.append(
                c.create_text(0, 0, text=unit,   font=(serif, 11), fill=FG_ACCENT,  anchor="n")
            )

        # Death date
        self._tid_date = c.create_text(
            0, 0, text="", font=(serif, 13), fill=FG_PRIMARY, anchor="n"
        )

        # Divider — a horizontal line in accent colour
        self._tid_divider = c.create_line(0, 0, 1, 0, fill=FG_ACCENT)

        # Quote section
        q_title, q_text, q_author, q_reflection = daily_quote()

        # Daily title — tracked uppercase, shown above the quote when non-empty
        self._tid_qtitle = c.create_text(
            0, 0,
            text=tracked(q_title.upper()) if q_title else "",
            font=(serif, 10),
            fill=FG_ACCENT,
            anchor="n",
            state="normal" if q_title else "hidden",
        )

        self._tid_quote = c.create_text(
            0, 0,
            text=q_text,
            font=(serif, 12, "italic"),
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Attribution
        self._tid_author = c.create_text(
            0, 0,
            text=f"— {q_author}",
            font=(serif, 11),
            fill=FG_MUTED,
            anchor="n",
        )

        # Separator between attribution and reflection (hidden when no reflection)
        self._tid_divider2 = c.create_line(0, 0, 1, 0, fill=FG_MUTED, state="hidden")

        # Daily reflection (hidden when empty)
        self._tid_reflection = c.create_text(
            0, 0,
            text=q_reflection,
            font=(serif, 11, "italic"),
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Footer — pinned to the bottom in _layout
        self._tid_footer = c.create_text(
            0, 0,
            text=tracked("MEMENTO MORI"),
            font=(serif, 10),
            fill=FG_ACCENT,
            anchor="s",
        )

    # ── Layout (positions every canvas item) ───────────────────────

    def _layout(self, _=None) -> None:
        """
        Compute and apply the position of every canvas item based on the
        current canvas dimensions.  Called once on startup and again whenever
        the window is resized.
        """
        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 2 or H < 2:
            return  # called before the window is realised — skip

        c  = self.canvas
        cx = W // 2   # horizontal centre

        # ── Background image ───────────────────────────────────────
        self._render_bg_image(W, H)

        # ── Vertical flow — each section advances `y` ──────────────
        y = PAD_Y

        # Header
        c.coords(self._tid_header, cx, y)
        y += 32

        # Countdown row — distribute 4 cells evenly across the inner width
        inner_w = W - PAD_X * 2
        cell_w  = inner_w / 4
        for i in range(4):
            cell_cx = PAD_X + cell_w * i + cell_w / 2
            c.coords(self._tid_nums[i],  cell_cx, y)
            c.coords(self._tid_units[i], cell_cx, y + 50)  # unit label below number
        y += 76

        # Death date
        c.coords(self._tid_date, cx, y)
        y += 32

        # Divider
        c.coords(self._tid_divider, PAD_X, y, W - PAD_X, y)
        y += 16

        # Daily title — shown above quote when non-empty
        quote_width = inner_w - 16
        qtitle = c.itemcget(self._tid_qtitle, "text").strip()
        if qtitle:
            c.itemconfig(self._tid_qtitle, state="normal")
            c.coords(self._tid_qtitle, cx, y)
            y += 20

        # Quote — responsive wrap width
        c.itemconfig(self._tid_quote, width=quote_width)
        c.coords(self._tid_quote, cx, y)
        self.update_idletasks()   # force render so bbox() returns real dimensions
        bbox = c.bbox(self._tid_quote)
        y = (bbox[3] if bbox else y + 34) + 8

        # Attribution
        c.coords(self._tid_author, cx, y)
        bbox = c.bbox(self._tid_author)
        y = (bbox[3] if bbox else y + 16) + 10

        # Reflection separator + text — only shown when non-empty
        reflection = c.itemcget(self._tid_reflection, "text").strip()
        if reflection:
            c.itemconfig(self._tid_divider2,   state="normal")
            c.itemconfig(self._tid_reflection, width=quote_width, state="normal")
            c.coords(self._tid_divider2,   PAD_X + 20, y, W - PAD_X - 20, y)
            y += 14
            c.coords(self._tid_reflection, cx, y)
            self.update_idletasks()
            bbox = c.bbox(self._tid_reflection)
            y = (bbox[3] if bbox else y + 34) + 8
        else:
            c.itemconfig(self._tid_divider2,   state="hidden")
            c.itemconfig(self._tid_reflection, state="hidden")

        # Footer — anchored to the bottom of the canvas
        c.coords(self._tid_footer, cx, H - PAD_Y)

        # Auto-fit height only when content changes, not during a manual resize drag
        if not self._edge:
            self.after(10, lambda: self._fit_to(y))

    def _on_configure(self, _) -> None:
        """
        Debounced handler for canvas resize events.
        Delays the layout call by 40 ms to avoid hammering PIL during a drag.
        """
        if self._layout_job:
            self.after_cancel(self._layout_job)
        self._layout_job = self.after(40, self._layout)

    def _fit_to(self, content_bottom: int) -> None:
        """
        Resize the window height so content_bottom + footer room fits exactly.
        A re-entry guard prevents cascading resize loops.
        """
        if self._fitting:
            return
        footer_bbox = self.canvas.bbox(self._tid_footer)
        footer_h    = (footer_bbox[3] - footer_bbox[1] + PAD_Y * 2) if footer_bbox else 30
        needed_h    = max(MIN_HEIGHT, content_bottom + footer_h)
        current_h   = self.winfo_height()

        # If the user set the height manually, only grow to prevent clipping —
        # never shrink their chosen height. (Reset via right-click menu.)
        if self.cfg.get("height_manual") and needed_h <= current_h:
            return

        if abs(needed_h - current_h) > 3:
            self._fitting = True
            x, w = self.winfo_x(), self.winfo_width()
            self.geometry(f"{w}x{needed_h}+{x}+{self.winfo_y()}")
            self.canvas.coords(self._tid_footer, w // 2, needed_h - PAD_Y)
            self.cfg["window_h"] = needed_h
            save_config(self.cfg)
            self.after(120, self._release_fit_guard)

    def _release_fit_guard(self) -> None:
        self._fitting = False

    # ── Clock & display update ─────────────────────────────────────

    def _tick(self) -> None:
        """Refresh the countdown display every second."""
        now   = datetime.now()
        death = datetime.combine(self.death_date, datetime.min.time())
        delta = death - now
        past  = delta.total_seconds() < 0

        c = self.canvas

        # Swap header text/colour only when crossing between living and
        # borrowed-time modes — not on every tick
        if past != getattr(self, "_last_past", None):
            self._last_past = past
            if past:
                c.itemconfig(self._tid_header, text=tracked("BORROWED TIME."), fill=FG_ACCENT)
            else:
                c.itemconfig(self._tid_header, text=tracked("REMEMBER. YOU MUST DIE."), fill=FG_PRIMARY)

        # Update the four number cells
        d, h, m, s = format_duration(delta)
        day_width   = max(4, len(str(d)))
        for tid, val, w in zip(self._tid_nums, (d, h, m, s), (day_width, 2, 2, 2)):
            c.itemconfig(tid, text=str(val).zfill(w))

        # Death date — "MAR 24, 2043" — update only when it changes
        date_str = self.death_date.strftime("%b %d, %Y").upper()
        if date_str != getattr(self, "_last_date_str", None):
            self._last_date_str = date_str
            c.itemconfig(self._tid_date, text=date_str)

        # Schedule the next tick at the next whole second to avoid drift
        self.after(max(50, 1000 - datetime.now().microsecond // 1000), self._tick)

    def _schedule_midnight(self) -> None:
        now      = datetime.now()
        midnight = datetime(now.year, now.month, now.day) + timedelta(days=1)
        ms_until = int((midnight - now).total_seconds() * 1000)
        self.after(ms_until, self._midnight_refresh)

    def _midnight_refresh(self) -> None:
        self.cfg["death_date_day"] = None
        self.death_date = get_or_generate_death_date(self.cfg)
        save_config(self.cfg)
        q_title, q_text, q_author, q_reflection = daily_quote()
        c = self.canvas
        c.itemconfig(self._tid_qtitle,     text=tracked(q_title.upper()) if q_title else "",
                                           state="normal" if q_title else "hidden")
        c.itemconfig(self._tid_quote,      text=q_text)
        c.itemconfig(self._tid_author,     text=f"— {q_author}")
        c.itemconfig(self._tid_reflection, text=q_reflection)
        self._layout()
        self._schedule_midnight()

    # ── Context menu (right-click) ─────────────────────────────────

    def _build_menu(self) -> None:
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="New fate",        command=self._reroll_fate)
        self.menu.add_command(label="Open quotes file", command=self._open_quotes)
        self.menu.add_command(label="Auto-fit height",  command=self._reset_height)
        self.menu.add_separator()
        self.menu.add_command(label="Quit",             command=self.destroy)
        self.bind_all("<Button-3>", self._show_menu)

    def _show_menu(self, event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _reroll_fate(self) -> None:
        """Generate a fresh death date immediately."""
        self.cfg["death_date_day"] = None
        self.death_date = get_or_generate_death_date(self.cfg)
        save_config(self.cfg)

    def _open_quotes(self) -> None:
        """Open quotes.json in the system default editor."""
        _seed_quotes_file()
        if not os.path.exists(QUOTES_FILE):
            print(f"[memento] No quotes file found at {QUOTES_FILE}")
            return
        try:
            if platform.system() == "Windows":
                os.startfile(QUOTES_FILE)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", QUOTES_FILE])
        except Exception as e:
            print(f"[memento] Could not open quotes file: {e}")

    def _reset_height(self) -> None:
        """Re-enable height auto-fit after a manual resize."""
        self.cfg["height_manual"] = False
        save_config(self.cfg)
        self._layout()

    # ── Drag & resize ──────────────────────────────────────────────

    def _bind_drag_resize(self) -> None:
        self.bind_all("<ButtonPress-1>",   self._on_press)
        self.bind_all("<B1-Motion>",       self._on_drag)
        self.bind_all("<ButtonRelease-1>", self._on_release)
        self.bind_all("<Motion>",          self._on_hover)

        self._press_x = self._press_y = 0
        self._win_x   = self._win_y   = 0
        self._win_w   = self._win_h   = 0
        self._edge: str | None = None

    _CURSORS = {
        "n":  "top_side",             "s":  "bottom_side",
        "e":  "right_side",           "w":  "left_side",
        "ne": "top_right_corner",     "nw": "top_left_corner",
        "se": "bottom_right_corner",  "sw": "bottom_left_corner",
    }

    def _edge_at(self, rx: int, ry: int) -> str | None:
        wx, wy = self.winfo_rootx(), self.winfo_rooty()
        ww, wh = self.winfo_width(),  self.winfo_height()
        lx, ly = rx - wx, ry - wy
        b = RESIZE_BORDER
        L, R = lx < b, lx > ww - b
        T, B = ly < b, ly > wh - b
        if T and L: return "nw"
        if T and R: return "ne"
        if B and L: return "sw"
        if B and R: return "se"
        if L: return "w"
        if R: return "e"
        if T: return "n"
        if B: return "s"
        return None

    def _on_hover(self, event) -> None:
        edge = self._edge_at(event.x_root, event.y_root)
        if edge != getattr(self, "_hover_edge", "unset"):
            self._hover_edge = edge
            self.configure(cursor=self._CURSORS.get(edge, "fleur"))

    def _on_press(self, event) -> None:
        self._press_x = event.x_root
        self._press_y = event.y_root
        self._win_x   = self.winfo_x()
        self._win_y   = self.winfo_y()
        self._win_w   = self.winfo_width()
        self._win_h   = self.winfo_height()
        self._edge    = self._edge_at(event.x_root, event.y_root)

    def _on_drag(self, event) -> None:
        dx   = event.x_root - self._press_x
        dy   = event.y_root - self._press_y
        edge = self._edge

        if edge is None:
            self.geometry(f"+{self._win_x + dx}+{self._win_y + dy}")
            return

        x, y, w, h = self._win_x, self._win_y, self._win_w, self._win_h
        if "e" in edge: w = max(MIN_WIDTH,  w + dx)
        if "s" in edge: h = max(MIN_HEIGHT, h + dy)
        if "w" in edge:
            nw = max(MIN_WIDTH,  w - dx); x += w - nw; w = nw
        if "n" in edge:
            nh = max(MIN_HEIGHT, h - dy); y += h - nh; h = nh
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _on_release(self, _) -> None:
        edge, self._edge = self._edge, None

        # A vertical resize by the user means: stop auto-shrinking the height
        if edge and ("n" in edge or "s" in edge):
            self.cfg["height_manual"] = True

        x = self.winfo_x()
        y = self.winfo_y()
        w = self.winfo_width()
        h = self.winfo_height()

        # Snap to the edges of whichever monitor the window is mostly on
        mons = _get_monitors(self)
        m = _monitor_containing(x, y, w, h, mons) or _primary_monitor(mons)

        if x - m.x < SNAP_THRESHOLD:                    x = m.x
        if y - m.y < SNAP_THRESHOLD:                    y = m.y
        if (m.x + m.width)  - (x + w) < SNAP_THRESHOLD: x = m.x + m.width  - w
        if (m.y + m.height) - (y + h) < SNAP_THRESHOLD: y = m.y + m.height - h

        self.geometry(f"+{x}+{y}")

        self.cfg["window_x"] = self.winfo_x()
        self.cfg["window_y"] = self.winfo_y()
        self.cfg["window_w"] = self.winfo_width()
        self.cfg["window_h"] = self.winfo_height()
        save_config(self.cfg)


# ═══════════════════════════════════════════════════════════════════
#  STARTUP REGISTRATION
# ═══════════════════════════════════════════════════════════════════

APP_NAME   = "MementoMori"
SCRIPT_PATH = os.path.abspath(__file__)


def _install_startup() -> None:
    """Register the app to launch at login (Windows & Linux)."""
    if platform.system() == "Windows":
        _install_startup_windows()
    else:
        _install_startup_linux()


def _uninstall_startup() -> None:
    """Remove the startup registration."""
    if platform.system() == "Windows":
        _uninstall_startup_windows()
    else:
        _uninstall_startup_linux()


def _install_startup_windows() -> None:
    import winreg
    if getattr(sys, "frozen", False):
        # Packaged exe — register the exe itself
        value = f'"{sys.executable}"'
    else:
        # Use pythonw.exe so no console window appears on launch
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pythonw):
            pythonw = sys.executable   # fallback to python.exe if pythonw missing
        value = f'"{pythonw}" "{SCRIPT_PATH}"'
    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0, winreg.KEY_SET_VALUE,
    )
    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, value)
    winreg.CloseKey(key)
    _remove_startup_shortcut()   # avoid double-launch via old .lnk method
    print(f"[memento] Startup registered (Windows registry).\n  {value}")


def _remove_startup_shortcut() -> None:
    """Delete the legacy Startup-folder shortcut if one exists."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return
    lnk = os.path.join(
        appdata, r"Microsoft\Windows\Start Menu\Programs\Startup",
        f"{APP_NAME}.lnk",
    )
    try:
        if os.path.exists(lnk):
            os.remove(lnk)
            print(f"[memento] Removed legacy startup shortcut: {lnk}")
    except OSError:
        pass


def _uninstall_startup_windows() -> None:
    import winreg
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
        winreg.DeleteValue(key, APP_NAME)
        winreg.CloseKey(key)
        print("[memento] Startup entry removed (Windows registry).")
    except FileNotFoundError:
        print("[memento] No startup entry found to remove.")
    _remove_startup_shortcut()


def _install_startup_linux() -> None:
    autostart_dir = os.path.expanduser("~/.config/autostart")
    os.makedirs(autostart_dir, exist_ok=True)
    desktop_path = os.path.join(autostart_dir, f"{APP_NAME}.desktop")
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f'Exec="{sys.executable}" "{SCRIPT_PATH}"\n'
        "Hidden=false\n"
        "NoDisplay=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    with open(desktop_path, "w") as f:
        f.write(content)
    print(f"[memento] Startup registered: {desktop_path}")


def _uninstall_startup_linux() -> None:
    desktop_path = os.path.expanduser(f"~/.config/autostart/{APP_NAME}.desktop")
    if os.path.exists(desktop_path):
        os.remove(desktop_path)
        print(f"[memento] Startup entry removed: {desktop_path}")
    else:
        print("[memento] No startup entry found to remove.")


# ═══════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════

def _enable_windows_dpi_awareness() -> None:
    """Make the process DPI-aware so text renders crisply on scaled
    displays. Must be called before the Tk window is created."""
    if platform.system() != "Windows":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _acquire_single_instance():
    """Return a held lock object, or None if another instance is running.
    The returned object must stay referenced for the app's lifetime."""
    if platform.system() == "Windows":
        try:
            import ctypes
            handle = ctypes.windll.kernel32.CreateMutexW(
                None, False, "MementoMori_SingleInstance"
            )
            ERROR_ALREADY_EXISTS = 183
            if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
                return None
            return handle
        except Exception:
            return object()   # fail open — better to run than to block
    else:
        import socket
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.bind("\0memento_mori_single_instance")   # abstract socket
            return s
        except OSError:
            return None


if __name__ == "__main__":
    if "--install" in sys.argv:
        _install_startup()
    elif "--uninstall" in sys.argv:
        _uninstall_startup()
    else:
        _instance_lock = _acquire_single_instance()
        if _instance_lock is None:
            print("[memento] Another instance is already running — exiting.")
            sys.exit(0)
        _enable_windows_dpi_awareness()
        app = MementoMori()
        app.mainloop()
