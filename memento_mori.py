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
import random
import platform
from datetime import datetime, date, timedelta

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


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

# Background image
# Set BG_IMAGE_PATH to your image file path to enable it, e.g.:
#   BG_IMAGE_PATH = r"C:\Users\Jake\skull.png"
BG_IMAGE_PATH  = r"/home/blood_wurm/Documents/memento_mori/memento_mori.png"    # None = no image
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

# Persistence — JSON files saved alongside this script
QUOTES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "quotes.json",
)
CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "memento_config.json",
)


# ═══════════════════════════════════════════════════════════════════
#  QUOTES — 50 curated public-domain Stoic passages
#  Format: (body_text, author)
# ═══════════════════════════════════════════════════════════════════

QUOTES = [
    # ── Marcus Aurelius — Meditations (items 0–19) ──────────────────
    (
        "You have power over your mind, not outside events.\n"
        "Realize this, and you will find strength.",
        "Marcus Aurelius",
    ),
    (
        "The impediment to action advances action.\n"
        "What stands in the way becomes the way.",
        "Marcus Aurelius",
    ),
    (
        "Dwell on the beauty of life. Watch the stars,\n"
        "and see yourself running with them.",
        "Marcus Aurelius",
    ),
    (
        "If it is not right, do not do it;\n"
        "if it is not true, do not say it.",
        "Marcus Aurelius",
    ),
    (
        "Very little is needed to make a happy life;\n"
        "it is all within yourself, in your way of thinking.",
        "Marcus Aurelius",
    ),
    (
        "Waste no more time arguing about what a good man should be.\n"
        "Be one.",
        "Marcus Aurelius",
    ),
    (
        "The first rule is to keep an untroubled spirit.\n"
        "The second is to look things in the face and know them for what they are.",
        "Marcus Aurelius",
    ),
    (
        "You could leave life right now.\n"
        "Let that determine what you do and say and think.",
        "Marcus Aurelius",
    ),
    (
        "Accept the things to which fate binds you,\n"
        "and love the people with whom fate brings you together.",
        "Marcus Aurelius",
    ),
    (
        "Perfection of character: to live each day as if it were your last,\n"
        "without frenzy, without apathy, without pretense.",
        "Marcus Aurelius",
    ),
    (
        "It never ceases to amaze me: we all love ourselves\n"
        "more than other people, yet care more about their opinion than our own.",
        "Marcus Aurelius",
    ),
    (
        "Receive without pride, relinquish without struggle.",
        "Marcus Aurelius",
    ),
    (
        "Think of yourself as dead. You have lived your life.\n"
        "Now take what's left and live it properly.",
        "Marcus Aurelius",
    ),
    (
        "The object of life is not to be on the side of the majority,\n"
        "but to escape finding oneself in the ranks of the insane.",
        "Marcus Aurelius",
    ),
    (
        "How much more grievous are the consequences of anger\n"
        "than the causes of it.",
        "Marcus Aurelius",
    ),
    (
        "The best revenge is to be unlike him who performed the injury.",
        "Marcus Aurelius",
    ),
    (
        "If someone is able to show me that what I think or do is not right,\n"
        "I will happily change.",
        "Marcus Aurelius",
    ),
    (
        "Never esteem anything as of advantage to you that will make\n"
        "you break your word or lose your self-respect.",
        "Marcus Aurelius",
    ),
    (
        "Not 'This is misfortune,'\n"
        "but 'To bear this worthily is good fortune.'",
        "Marcus Aurelius",
    ),
    (
        "Confine yourself to the present.",
        "Marcus Aurelius",
    ),
    # ── Seneca — Letters & On the Shortness of Life (items 20–34) ───
    (
        "It is not that we have so little time,\n"
        "but that we lose so much.",
        "Seneca",
    ),
    (
        "Luck is what happens when preparation meets opportunity.",
        "Seneca",
    ),
    (
        "He suffers more than necessary,\n"
        "who suffers before it is necessary.",
        "Seneca",
    ),
    (
        "Omnia aliena sunt, tempus tantum nostrum est.\n"
        "All things are alien; time alone is ours.",
        "Seneca",
    ),
    (
        "While we are postponing, life speeds by.",
        "Seneca",
    ),
    (
        "No man is free who is not master of himself.",
        "Seneca",
    ),
    (
        "Nusquam est qui ubique est.\n"
        "He who is everywhere is nowhere.",
        "Seneca",
    ),
    (
        "Do not ask for what you will wish you had not got.",
        "Seneca",
    ),
    (
        "We suffer more in imagination than in reality.",
        "Seneca",
    ),
    (
        "Dum differtur vita transcurrit.\n"
        "While we delay, life passes.",
        "Seneca",
    ),
    (
        "It is not the man who has too little,\n"
        "but the man who craves more, that is poor.",
        "Seneca",
    ),
    (
        "True happiness is to enjoy the present,\n"
        "without anxious dependence upon the future.",
        "Seneca",
    ),
    (
        "Recede in te ipse quantum potes.\n"
        "Retreat within yourself as much as you can.",
        "Seneca",
    ),
    (
        "He who is brave is free.",
        "Seneca",
    ),
    (
        "Whatever can happen at any time\n"
        "can happen today.",
        "Seneca",
    ),
    # ── Epictetus — Enchiridion & Discourses (items 35–49) ───────────
    (
        "Make the best use of what is in your power,\n"
        "and take the rest as it happens.",
        "Epictetus",
    ),
    (
        "He is a wise man who does not grieve for the things which he has not,\n"
        "but rejoices for those which he has.",
        "Epictetus",
    ),
    (
        "First say to yourself what you would be;\n"
        "then do what you have to do.",
        "Epictetus",
    ),
    (
        "Seek not that the things which happen should happen as you wish;\n"
        "but wish the things which happen to be as they are.",
        "Epictetus",
    ),
    (
        "The world turns aside to let any man pass\n"
        "who knows where he is going.",
        "Epictetus",
    ),
    (
        "You become what you give your attention to.",
        "Epictetus",
    ),
    (
        "Wealth consists not in having great possessions,\n"
        "but in having few wants.",
        "Epictetus",
    ),
    (
        "Men are disturbed not by the things which happen,\n"
        "but by the opinions about the things.",
        "Epictetus",
    ),
    (
        "Never say about anything, I have lost it;\n"
        "but, I have returned it.",
        "Epictetus",
    ),
    (
        "Control thy passions lest they take vengeance on thee.",
        "Epictetus",
    ),
    (
        "If you want to improve, be content\n"
        "to be thought foolish and stupid.",
        "Epictetus",
    ),
    (
        "Freedom is the only worthy goal in life.\n"
        "It is won by disregarding things that lie beyond our control.",
        "Epictetus",
    ),
    (
        "It's not what happens to you,\n"
        "but how you react to it that matters.",
        "Epictetus",
    ),
    (
        "Practise yourself, for heaven's sake, in little things;\n"
        "and thence proceed to greater.",
        "Epictetus",
    ),
    (
        "On the occasion of every accident that befalls you,\n"
        "remember to turn to yourself and inquire what power you have\n"
        "for turning it to use.",
        "Epictetus",
    ),
]

assert len(QUOTES) == 50, f"Expected 50 quotes, got {len(QUOTES)}"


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


def _generate_quotes_file() -> None:
    """
    Write a starter quotes.json with all 365 days pre-filled by cycling
    through the built-in QUOTES list.  Only called when the file is missing.
    Each entry includes an empty "reflection" field ready for you to fill in.
    """
    data = {}
    base = date(2000, 1, 1)   # leap year so Feb 29 is included → 366 entries
    for i in range(366):
        d   = base + timedelta(days=i)
        key = d.strftime("%m-%d")
        text, author = QUOTES[i % len(QUOTES)]
        data[key] = {"title": "", "text": text, "author": author, "reflection": ""}
    try:
        with open(QUOTES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def daily_quote() -> tuple[str, str, str, str]:
    """
    Return (title, text, author, reflection) for today.

    Lookup order:
      1. quotes.json keyed by "MM-DD"  — edit this file to customise any day
      2. Built-in QUOTES list cycling by day-of-year  — fallback if key missing

    quotes.json is auto-generated on first run so you have a complete
    template to edit from day one.  "title" and "reflection" are optional —
    leave them as "" to hide them.
    """
    if not os.path.exists(QUOTES_FILE):
        _generate_quotes_file()

    key = date.today().strftime("%m-%d")
    try:
        with open(QUOTES_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if key in data:
            entry = data[key]
            return (
                entry.get("title",      ""),
                entry["text"],
                entry["author"],
                entry.get("reflection", ""),
            )
    except (OSError, json.JSONDecodeError, KeyError):
        pass

    # Fallback — hardcoded list (no title or reflection)
    idx = date.today().timetuple().tm_yday % len(QUOTES)
    return ("", *QUOTES[idx], "")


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

        w  = self.cfg["window_w"]
        h  = self.cfg["window_h"]
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x  = self.cfg["window_x"] if self.cfg["window_x"] is not None else (sw - w) // 2
        y  = self.cfg["window_y"] if self.cfg["window_y"] is not None else (sh - h) // 2

        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)
        self._restore_taskbar_presence()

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
            text=tracked("REMEMBER YOU MUST DIE."),
            font=(serif, 12),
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
            font=(serif, 9),
            fill=FG_ACCENT,
            anchor="n",
            state="normal" if q_title else "hidden",
        )

        self._tid_quote = c.create_text(
            0, 0,
            text=q_text,
            font=(serif, 11, "italic"),
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Attribution
        self._tid_author = c.create_text(
            0, 0,
            text=f"— {q_author}",
            font=(serif, 10),
            fill=FG_MUTED,
            anchor="n",
        )

        # Separator between attribution and reflection (hidden when no reflection)
        self._tid_divider2 = c.create_line(0, 0, 1, 0, fill=FG_MUTED, state="hidden")

        # Daily reflection (hidden when empty)
        self._tid_reflection = c.create_text(
            0, 0,
            text=q_reflection,
            font=(serif, 10, "italic"),
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Footer — pinned to the bottom in _layout
        self._tid_footer = c.create_text(
            0, 0,
            text=tracked("MEMENTO MORI"),
            font=(serif, 8),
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

        # Swap header text and colour depending on living / borrowed-time mode
        if past:
            c.itemconfig(self._tid_header, text=tracked("BORROWED TIME."), fill=FG_ACCENT)
        else:
            c.itemconfig(self._tid_header, text=tracked("REMEMBER YOU MUST DIE."), fill=FG_PRIMARY)

        # Update the four number cells
        d, h, m, s = format_duration(delta)
        day_width   = max(4, len(str(d)))
        for tid, val, w in zip(self._tid_nums, (d, h, m, s), (day_width, 2, 2, 2)):
            c.itemconfig(tid, text=str(val).zfill(w))

        # Death date — "MAR 24, 2043"
        c.itemconfig(self._tid_date, text=self.death_date.strftime("%b %d, %Y").upper())

        self.after(1000, self._tick)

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
        self._edge = None

        x  = self.winfo_x()
        y  = self.winfo_y()
        w  = self.winfo_width()
        h  = self.winfo_height()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        # Snap to any screen edge within SNAP_THRESHOLD pixels
        if x < SNAP_THRESHOLD:             x = 0
        if y < SNAP_THRESHOLD:             y = 0
        if sw - (x + w) < SNAP_THRESHOLD:  x = sw - w
        if sh - (y + h) < SNAP_THRESHOLD:  y = sh - h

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
    # Use pythonw.exe so no console window appears on launch
    pythonw = os.path.join(os.path.dirname(os.sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = os.sys.executable   # fallback to python.exe if pythonw missing
    value = f'"{pythonw}" "{SCRIPT_PATH}"'
    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0, winreg.KEY_SET_VALUE,
    )
    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, value)
    winreg.CloseKey(key)
    print(f"[memento] Startup registered (Windows registry).\n  {value}")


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


def _install_startup_linux() -> None:
    autostart_dir = os.path.expanduser("~/.config/autostart")
    os.makedirs(autostart_dir, exist_ok=True)
    desktop_path = os.path.join(autostart_dir, f"{APP_NAME}.desktop")
    python = os.sys.executable
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f"Exec={python} {SCRIPT_PATH}\n"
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

if __name__ == "__main__":
    import sys
    if "--install" in sys.argv:
        _install_startup()
    elif "--uninstall" in sys.argv:
        _uninstall_startup()
    else:
        app = MementoMori()
        app.mainloop()
