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

__version__ = "1.1.0"

import tkinter as tk
from tkinter import font as tkfont
import hashlib
import json
import logging
import logging.handlers
import os
import sys
import random
import platform
import tempfile
import traceback
import uuid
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
RESIZE_BORDER  = 14       # px — edge band that grabs for resizing
RESIZE_CORNER  = 30       # px — corner square, larger because corners resize
                          #      two axes at once and are the usual target.
                          #      Both scale with display DPI; raise them if
                          #      the edges still feel fiddly.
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


# ══════════════════════════════════════════════════════════════════
#  LOGGING — a rotating file log in the data dir keeps the app diagnosable
#  even when it runs windowed (no console) or from the packaged exe.
# ══════════════════════════════════════════════════════════════════

LOG_FILE      = os.path.join(_data_dir(), "memento.log")
LOG_MAX_BYTES = 256 * 1024   # rotate at 256 KB
LOG_BACKUPS   = 2

log = logging.getLogger("memento")


def _setup_logging(verbose: bool = False) -> None:
    """Attach a rotating file handler (and a console handler when a console
    exists).  Safe to call more than once; never raises."""
    if log.handlers:
        return
    log.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s",
                            datefmt="%Y-%m-%d %H:%M:%S")
    try:
        fh = logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS,
            encoding="utf-8", delay=True,
        )
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except OSError:
        pass   # read-only data dir — carry on without a file log
    # Windowed builds have no stdout/stderr; only add a stream handler if real.
    if getattr(sys, "stderr", None) is not None:
        try:
            sh = logging.StreamHandler(sys.stderr)
            sh.setFormatter(fmt)
            log.addHandler(sh)
        except Exception:
            pass
    if not log.handlers:
        log.addHandler(logging.NullHandler())


def _install_excepthook() -> None:
    """Route otherwise-unhandled exceptions into the log instead of a
    silent death in a windowed build."""
    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            return
        log.critical("Unhandled exception:%s%s", os.linesep,
                     "".join(traceback.format_exception(exc_type, exc, tb)))
    sys.excepthook = hook


# ══════════════════════════════════════════════════════════════════
#  ATOMIC FILE IO — a crash mid-write must never leave a truncated file
# ══════════════════════════════════════════════════════════════════

def _atomic_write(path: str, text: str) -> bool:
    """Write `text` to `path` via a temp file + os.replace.  Returns success.

    The rename is atomic on both Windows and POSIX, so a reader either sees
    the whole old file or the whole new one — never a half-written one.
    """
    d = os.path.dirname(path) or "."
    fd = tmp = None
    try:
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".mm-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            fd = None            # now owned by the file object
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except Exception as e:
        log.warning("Atomic write failed for %s: %s", path, e)
        if fd is not None:
            try: os.close(fd)
            except OSError: pass
        if tmp and os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass
        return False


def _read_json(path: str):
    """Load JSON from `path`, or return None if it cannot be read/parsed."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:   # ValueError covers JSON + Unicode errors
        log.warning("Could not read %s: %s", path, e)
        return None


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

# Window frame.  A borderless window on Windows 11 gets a system-drawn edge
# whether we want one or not, so the app draws its own instead of fighting it:
# a deliberate grey rule that reads as part of the design.  Set FRAME_WIDTH to
# 0 for no frame.
FRAME_COLOR = "#3f3f3f"   # muted grey — window frame
FRAME_WIDTH = 2           # px at 96 DPI; scales with the display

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


# Resize cursors. Windows users expect the double-headed sizing arrows
# (size_we / size_ns / size_nw_se / size_ne_sw); the X11 "*_side" and
# "*_corner" names render as unfamiliar shapes there. The window interior
# uses the ordinary arrow — a borderless window that shows the move cursor
# everywhere looks broken on Windows.
if platform.system() == "Windows":
    RESIZE_CURSORS = {
        "n":  "size_ns",     "s":  "size_ns",
        "e":  "size_we",     "w":  "size_we",
        "nw": "size_nw_se",  "se": "size_nw_se",
        "ne": "size_ne_sw",  "sw": "size_ne_sw",
    }
else:
    RESIZE_CURSORS = {
        "n":  "top_side",             "s":  "bottom_side",
        "e":  "right_side",           "w":  "left_side",
        "ne": "top_right_corner",     "nw": "top_left_corner",
        "se": "bottom_right_corner",  "sw": "bottom_left_corner",
    }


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

def _default_config() -> dict:
    return {
        "window_x":       None,
        "window_y":       None,
        "window_w":       DEFAULT_WIDTH,
        "window_h":       DEFAULT_HEIGHT,
        "seed":           None,   # fate seed; share it to make devices agree
        "fate_nonce":     0,      # per-day "new fate" counter (local override)
        "fate_nonce_day": None,   # ISO-8601 date the nonce applies to
        "height_manual":  False,  # True once the user resizes height by hand
        "native_frame":   True,   # use the Windows resize frame / Aero Snap
    }


def _coerce_opt_int(value, lo=None, hi=None):
    """Return value as an int within [lo, hi], or None if unusable.
    Booleans are rejected — `True` is not a coordinate."""
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    if lo is not None and n < lo:
        return None
    if hi is not None and n > hi:
        return None
    return n


def _coerce_opt_date(value):
    """Return an ISO date string if `value` parses as one, else None."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


# Sane bounds — a config claiming a 90 000 px window is corrupt, not a preference
MAX_DIMENSION = 20000


def validate_config(raw) -> dict:
    """Merge `raw` onto the defaults, dropping anything malformed.

    Every field is coerced independently, so one bad value costs the user
    that value only — not the whole config.
    """
    cfg = _default_config()
    if not isinstance(raw, dict):
        if raw is not None:
            log.warning("Config root is %s, not an object — using defaults.",
                        type(raw).__name__)
        return cfg

    cfg["window_x"] = _coerce_opt_int(raw.get("window_x"), -MAX_DIMENSION, MAX_DIMENSION)
    cfg["window_y"] = _coerce_opt_int(raw.get("window_y"), -MAX_DIMENSION, MAX_DIMENSION)

    w = _coerce_opt_int(raw.get("window_w"), MIN_WIDTH,  MAX_DIMENSION)
    h = _coerce_opt_int(raw.get("window_h"), MIN_HEIGHT, MAX_DIMENSION)
    cfg["window_w"] = w if w is not None else DEFAULT_WIDTH
    cfg["window_h"] = h if h is not None else DEFAULT_HEIGHT

    seed = raw.get("seed")
    cfg["seed"] = seed.strip() if isinstance(seed, str) and seed.strip() else None

    cfg["fate_nonce_day"] = _coerce_opt_date(raw.get("fate_nonce_day"))
    nonce = _coerce_opt_int(raw.get("fate_nonce"), 0, 1_000_000)
    # A nonce without the day it applies to cannot be scoped — drop both.
    cfg["fate_nonce"] = nonce or 0
    if not cfg["fate_nonce_day"]:
        cfg["fate_nonce"] = 0

    cfg["height_manual"] = bool(raw.get("height_manual", False))
    cfg["native_frame"]  = bool(raw.get("native_frame", True))

    dropped = [k for k in ("window_x", "window_y", "window_w", "window_h",
                           "seed", "fate_nonce_day")
               if k in raw and raw[k] is not None and cfg[k] is None]
    if dropped:
        log.warning("Ignored malformed config values: %s", ", ".join(dropped))
    return cfg


def load_config() -> dict:
    """Load persistent configuration from JSON, falling back to defaults.

    A corrupt config file is backed up rather than silently overwritten, so
    a hand-edited file that broke can still be recovered by the user.
    """
    raw = _read_json(CONFIG_FILE)
    if raw is None and os.path.exists(CONFIG_FILE):
        bak = CONFIG_FILE + ".corrupt"
        try:
            os.replace(CONFIG_FILE, bak)
            log.warning("Unreadable config moved aside to %s", bak)
        except OSError:
            pass
    return validate_config(raw)


# The last state written to disk, so save_config can skip no-op writes.
_last_saved_cfg: dict = {}


def save_config(cfg: dict, force: bool = False) -> None:
    """Persist configuration to JSON, atomically, skipping unchanged writes."""
    global _last_saved_cfg
    if not force and cfg == _last_saved_cfg:
        return
    if _atomic_write(CONFIG_FILE, json.dumps(cfg, indent=2)):
        _last_saved_cfg = dict(cfg)


# ── Fate derivation ─────────────────────────────────────────────────
#
#  The day's death date is a pure function of (seed, day, nonce) rather
#  than a random draw stored in the config.  Two devices holding the same
#  seed therefore show the same fate on the same day with nothing to sync,
#  and any past or future day can be recomputed exactly.
#
#  The wire format of this derivation is a contract: changing the hash
#  input, the digest slices, or the branch order rewrites every fate that
#  has ever been shown.  fate_fixtures.json pins it, and --check verifies
#  it still reproduces.  Port it, do not reinvent it.
#
#     digest = sha256("<seed>|<YYYY-MM-DD>|<nonce>")
#     branch = digest[0:8]  as a big-endian UNSIGNED 64-bit integer
#     pick   = digest[8:16] as a big-endian UNSIGNED 64-bit integer
#
#  branch < PAST_THRESHOLD selects the "already dead" range, otherwise the
#  living range; pick indexes uniformly into whichever was chosen.
#
#  Both comparisons are integer-only on purpose. Deriving a float and
#  comparing against PAST_PROBABILITY would put IEEE-754 rounding into a
#  cross-language contract for no benefit.
#
#  PORTING: these are UNSIGNED values. Kotlin's Long and Swift's Int are
#  signed, so any digest slice with the top bit set — about half of all
#  draws — reads as negative, and `negative % n` is negative in both
#  languages, yielding a wrong date or an exception. Use ULong / UInt64,
#  or Long.toULong(). fate_fixtures.json pins the digest, branch and pick
#  for every case so a port can be diffed step by step rather than only
#  at the final date.

FATE_SPEC_VERSION = 2

# The past-branch cutoff, as an exact integer. Derived by rational
# arithmetic, never from the float: int(0.09 * 2**64) lands 61 short of the
# true value, and that is precisely the drift a port must not inherit.
# Every language computes (9 * 2**64) // 100 identically.
PAST_PROBABILITY_NUM = 9
PAST_PROBABILITY_DEN = 100
PAST_THRESHOLD = (PAST_PROBABILITY_NUM * (1 << 64)) // PAST_PROBABILITY_DEN
assert PAST_THRESHOLD == 1660206966633859645, "fate threshold drifted"


def _fate_digest(seed: str, day: date, nonce: int = 0) -> bytes:
    payload = f"{seed}|{day.isoformat()}|{int(nonce)}".encode("utf-8")
    return hashlib.sha256(payload).digest()


def fate_values(seed: str, day: date, nonce: int = 0) -> tuple:
    """(digest, branch, pick) — the intermediates a port needs to compare."""
    digest = _fate_digest(seed, day, nonce)
    return (digest,
            int.from_bytes(digest[0:8],  "big"),    # unsigned 64-bit
            int.from_bytes(digest[8:16], "big"))    # unsigned 64-bit


def derive_death_date(seed: str, day: date, nonce: int = 0) -> date:
    """The death date shown on `day` for `seed`.  Pure and reproducible."""
    _, branch, pick = fate_values(seed, day, nonce)

    if branch < PAST_THRESHOLD:
        # "already dead" branch — a date in the past
        past_end = min(day - timedelta(days=1), DEATH_DATE_END)
        if past_end < DEATH_DATE_START:
            return DEATH_DATE_START
        span = (past_end - DEATH_DATE_START).days
        return DEATH_DATE_START + timedelta(days=pick % (span + 1))

    # Living branch — a date in the future
    future_start = max(day + timedelta(days=1), DEATH_DATE_START)
    if future_start > DEATH_DATE_END:
        return DEATH_DATE_END
    span = (DEATH_DATE_END - future_start).days
    return future_start + timedelta(days=pick % (span + 1))


def new_seed() -> str:
    """A fresh random seed.  Copy this between devices to make them agree."""
    return uuid.uuid4().hex


def ensure_seed(cfg: dict) -> bool:
    """Give `cfg` a seed if it lacks one.  True if one was created."""
    if cfg.get("seed"):
        return False
    cfg["seed"] = new_seed()
    log.info("Generated a new fate seed: %s", cfg["seed"])
    return True


def death_date_for(cfg: dict, day: date | None = None) -> date:
    """Today's death date for this config.

    The nonce is normally 0, so the fate follows purely from the seed and
    the date.  "New fate" bumps it for that one day only, which is a local
    override: another device on the same seed still shows nonce 0.
    """
    day = day or date.today()
    nonce = 0
    if cfg.get("fate_nonce_day") == day.isoformat():
        nonce = cfg.get("fate_nonce", 0) or 0
    return derive_death_date(cfg.get("seed") or "", day, nonce)


def reroll_fate(cfg: dict, day: date | None = None) -> date:
    """Advance the day's nonce and return the resulting death date."""
    day = day or date.today()
    today_str = day.isoformat()
    if cfg.get("fate_nonce_day") == today_str:
        cfg["fate_nonce"] = (cfg.get("fate_nonce", 0) or 0) + 1
    else:
        cfg["fate_nonce_day"] = today_str
        cfg["fate_nonce"] = 1
    return death_date_for(cfg, day)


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
        with open(bundled, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        log.warning("Could not read bundled quotes file: %s", e)
        return
    if _atomic_write(QUOTES_FILE, text):
        log.info("Seeded quotes file: %s", QUOTES_FILE)


def quote_key(day: date) -> str:
    """The quotes.json key for a date — 'MM-DD'."""
    return day.strftime("%m-%d")


def _quote_keys_for(day: date) -> list:
    """Keys to try, in order.  Feb 29 falls back to Feb 28 so a leap day
    is never blank even if the quotes file only covers 365 days."""
    keys = [quote_key(day)]
    if keys[0] == "02-29":
        keys.append("02-28")
    return keys


def _entry_to_quote(entry):
    """Validate one quotes.json entry into (title, text, author, reflection),
    or None if it lacks the two fields that actually matter."""
    if not isinstance(entry, dict):
        return None

    def field(name: str) -> str:
        v = entry.get(name, "")
        return v.strip() if isinstance(v, str) else ""

    text, author = field("text"), field("author")
    if not text:
        return None
    return (field("title"), text, author, field("reflection"))


# Parsed quote files, keyed by path — reread only when the file changes on disk.
_quote_cache: dict = {}


def _load_quote_file(path: str):
    """Return the parsed quotes dict for `path`, using a mtime/size-keyed
    cache so the 470 KB file is not re-parsed on every layout."""
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        _quote_cache.pop(path, None)
        return None

    cached = _quote_cache.get(path)
    if cached and cached[0] == stamp:
        return cached[1]

    data = _read_json(path)
    if data is not None and not isinstance(data, dict):
        log.warning("%s is %s, not an object of dated entries.",
                    path, type(data).__name__)
        data = None
    _quote_cache[path] = (stamp, data)
    return data


def _read_quote_for(day: date, path: str):
    """Return (title, text, author, reflection) for `day` from a quotes
    file, or None if the file or that day's entry is unusable."""
    data = _load_quote_file(path)
    if not data:
        return None
    for key in _quote_keys_for(day):
        quote = _entry_to_quote(data.get(key))
        if quote:
            return quote
    return None


def daily_quote(day: date | None = None) -> tuple[str, str, str, str]:
    """
    Return (title, text, author, reflection) for `day` (default: today).

    Lookup order:
      1. The user's quotes.json in the data directory  — edit this freely
      2. The bundled quotes.json inside the exe        — pristine copy
      3. FALLBACK_QUOTE                                — last resort

    Each source is tried in full, so a user file that is broken or missing
    just today's entry still falls through to the curated copy.
    """
    day = day or date.today()
    _seed_quotes_file()

    sources = [QUOTES_FILE]
    bundled = _resource_path("quotes.json")
    if bundled != QUOTES_FILE:          # running from source: same file twice
        sources.append(bundled)

    for path in sources:
        quote = _read_quote_for(day, path)
        if quote:
            return quote

    log.warning("No usable quote for %s — showing the built-in fallback.",
                quote_key(day))
    return FALLBACK_QUOTE


def format_duration(td: timedelta) -> tuple[int, int, int, int]:
    """Break the absolute value of a timedelta into (days, hours, minutes, seconds)."""
    total = int(abs(td.total_seconds()))
    d =  total // 86400
    h = (total %  86400) // 3600
    m = (total %   3600) // 60
    s =  total %     60
    return d, h, m, s


def _open_in_default_app(path: str) -> None:
    """Open `path` with the desktop's default handler, on any platform."""
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(path)                      # noqa: S606 — Windows only
        else:
            import subprocess
            opener = "open" if system == "Darwin" else "xdg-open"
            subprocess.Popen([opener, path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log.warning("Could not open %s: %s", path, e)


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
#  NATIVE WINDOWS FRAME
#
#  A borderless window normally has to reimplement dragging, resizing,
#  cursors and snapping by hand — which never quite matches the platform.
#  Instead we tell Windows that the outer few pixels of our client area ARE
#  the resize frame (WM_NCHITTEST), and hand it the drag (WM_NCLBUTTONDOWN
#  + HTCAPTION).  Windows then runs its own move/resize loop, which brings
#  native cursors, Aero Snap and smooth OS-driven resizing for free.
# ═══════════════════════════════════════════════════════════════════

WM_GETMINMAXINFO = 0x0024
WM_NCCALCSIZE    = 0x0083
WM_NCHITTEST     = 0x0084
WM_NCLBUTTONDOWN = 0x00A1
WM_ENTERSIZEMOVE = 0x0231
WM_EXITSIZEMOVE  = 0x0232

HTCLIENT  = 1
HTCAPTION = 2
HT_EDGE_CODES = {
    "w": 10, "e": 11, "n": 12, "nw": 13,
    "ne": 14, "s": 15, "sw": 16, "se": 17,
}

# Desktop Window Manager attributes (Windows 11).  Adding WS_THICKFRAME makes
# Windows draw its frame border line around the window — it follows the user's
# accent colour and reads as a bright outline on a black widget.  These turn it
# off and keep the corners square.
GCLP_HBRBACKGROUND = -10       # class background brush
WM_ERASEBKGND      = 0x0014

DWMWA_SYSTEMBACKDROP_TYPE      = 38
DWMSBT_NONE                    = 1
DWMWA_NCRENDERING_POLICY       = 2
DWMNCRP_DISABLED               = 1
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR             = 34
DWMWA_COLOR_NONE               = 0xFFFFFFFE
DWMWCP_DONOTROUND              = 1

GWL_STYLE        = -16
GWLP_WNDPROC     = -4
WS_THICKFRAME    = 0x00040000
SWP_NOSIZE       = 0x0001
SWP_NOMOVE       = 0x0002
SWP_NOZORDER     = 0x0004
SWP_FRAMECHANGED = 0x0020


# ═══════════════════════════════════════════════════════════════════
#  APPLICATION
# ═══════════════════════════════════════════════════════════════════

class MementoMori(tk.Tk):

    def __init__(self):
        super().__init__()

        # Display scaling must be known before any geometry or layout maths.
        self._scale = self._display_scale()
        self._pad_x = self._px(PAD_X)
        self._pad_y = self._px(PAD_Y)

        self.cfg        = load_config()
        ensure_seed(self.cfg)
        self.death_date = death_date_for(self.cfg)
        save_config(self.cfg)

        self._pil_img_orig  = None    # original PIL image (kept for rescaling)
        self._bg_photo      = None    # current PhotoImage (held to prevent GC)
        self._layout_job    = None    # debounce handle for resize events
        self._fitting       = False   # re-entry guard for _fit_height
        self._laying_out    = False   # re-entry guard for _layout
        self._closing       = False   # set once shutdown has begun
        self._current_day   = date.today()   # for detecting a date rollover
        self._bg_failed     = False   # stop retrying a background image that errors
        # Provisional until the first layout measures the real text.
        self._min_w         = self._px(MIN_WIDTH)
        self._min_h         = self._px(MIN_HEIGHT)

        # Native (Windows) frame state
        self._native        = False   # True once the window proc is subclassed
        self._native_sizing = False   # inside a Windows move/resize loop
        self._native_settle = False   # window proc asks for a post-resize pass
        self._size_start_h  = 0
        self._thickframe_on = False   # sizing frame is only on during a gesture
        self._hwnd          = None
        self._old_wndproc   = None
        self._wndproc_ref   = None    # MUST outlive the window — see _init_native
        self._geom_save_job = None

        # Drag/resize state must exist before any event can reference it:
        # a <Configure> can fire the moment the canvas is packed.
        self._press_x = self._press_y = 0
        self._win_x   = self._win_y   = 0
        self._win_w   = self._win_h   = 0
        self._edge: str | None = None
        self._hover_edge = "unset"

        self._load_bg_image()
        self._setup_window()
        self._build_canvas()
        self._create_canvas_items()
        self._bind_drag_resize()
        self._build_menu()
        self._init_native_frame()
        self._schedule_midnight()
        self.protocol("WM_DELETE_WINDOW", self._shutdown)

        # Defer first layout and tick until the window is actually drawn
        self.after(60, self._layout)
        self.after(80, self._tick)

    # ── Failure containment ────────────────────────────────────────

    def report_callback_exception(self, exc_type, exc, tb) -> None:
        """Tk calls this for any exception raised inside a widget callback.
        The default prints to stderr — which does not exist in a windowed
        build — and the app limps on silently.  Log it instead."""
        log.error("Exception in Tk callback:%s%s", os.linesep,
                  "".join(traceback.format_exception(exc_type, exc, tb)))

    def _shutdown(self) -> None:
        """Save state once and tear the window down."""
        if self._closing:
            return
        self._closing = True
        self._restore_native_frame()
        try:
            self._store_geometry()
            save_config(self.cfg)
        except Exception:
            log.exception("Failed to save config during shutdown")
        log.info("Shutting down.")
        try:
            self.destroy()
        except tk.TclError:
            pass

    # ── Display scaling ────────────────────────────────────────────

    def _display_scale(self) -> float:
        """Pixels per logical unit, relative to the 96 DPI the fixed pixel
        constants in this file were written against.

        Tk sizes fonts in *points*, so on a 144 DPI display a 36 pt font is
        ~1.5x taller than it is at 96 DPI.  Padding and gaps expressed as raw
        pixels do not grow with it, so anything laid out with hardcoded
        offsets collides.  Everything vertical is scaled by this factor.
        """
        try:
            dpi = float(self.winfo_fpixels("1i"))
        except tk.TclError:
            return 1.0
        if not dpi or dpi <= 0:
            return 1.0
        return min(max(dpi / 96.0, 1.0), 4.0)

    def _px(self, n: float) -> int:
        """Scale a 96 DPI pixel constant to this display."""
        return int(round(n * self._scale))

    # ── Content-derived minimum size ───────────────────────────────

    def _measure_min_width(self) -> int:
        """The narrowest the window can be before something is clipped.

        Only elements that cannot wrap set the floor: the header, the
        countdown row, the date and the footer. The quote, title, author and
        reflection all wrap, so they trade width for height instead and never
        force the window wider.
        """
        f, c = self._fonts, self.canvas
        widest = 0

        for name, tid in (("header", self._tid_header),
                          ("date",   self._tid_date),
                          ("footer", self._tid_footer)):
            widest = max(widest, f[name].measure(c.itemcget(tid, "text")))

        # Countdown: four equal cells, each holding its number and unit.
        cell = 0
        for tid in self._tid_nums:
            cell = max(cell, f["num"].measure(c.itemcget(tid, "text")))
        cell = max(cell, f["unit"].measure("m"))
        widest = max(widest, (cell + self._px(10)) * 4)

        return widest + self._pad_x * 2

    def _refresh_size_limits(self, content_bottom: int) -> None:
        """Recompute the minimum window size for the text now on screen.

        Both bounds move with the content: the quote and reflection vary from
        178 to 2019 characters across the year, and a narrower window wraps
        them into more lines, so the minimum height is a function of the
        current width — not a constant.
        """
        self._min_w = max(self._px(MIN_WIDTH), self._measure_min_width())
        self._min_h = max(self._px(MIN_HEIGHT), content_bottom + self._footer_room())
        # Harmless when overrideredirect() is on, correct if it is ever off.
        try:
            self.minsize(self._min_w, self._min_h)
        except tk.TclError:
            pass

    def _footer_room(self) -> int:
        """Vertical space the footer needs below the content."""
        bbox = self.canvas.bbox(self._tid_footer)
        if not bbox:
            return self._px(30)
        return bbox[3] - bbox[1] + self._pad_y * 2

    # ── Background image ───────────────────────────────────────────

    def _load_bg_image(self) -> None:
        """
        Load BG_IMAGE_PATH with Pillow and pre-multiply the alpha channel
        so it renders at BG_IMAGE_ALPHA opacity over the dark canvas.
        Silently skipped if PIL is unavailable or the path is not set.
        """
        if not BG_IMAGE_PATH or not PIL_AVAILABLE:
            if not PIL_AVAILABLE:
                log.info("Pillow not installed — running without the background image.")
            return
        if not os.path.exists(BG_IMAGE_PATH):
            log.info("Background image not found: %s", BG_IMAGE_PATH)
            return
        try:
            img = Image.open(BG_IMAGE_PATH).convert("RGBA")
            *_, a = img.split()
            # Scale the alpha channel by BG_IMAGE_ALPHA to dim the image
            a = a.point(lambda v: int(v * BG_IMAGE_ALPHA))
            img.putalpha(a)
            self._pil_img_orig = img
        except Exception as e:
            log.warning("Could not load background image: %s", e)

    def _render_bg_image(self, canvas_w: int, canvas_h: int) -> None:
        """Scale the pre-loaded PIL image to fit the current canvas size and redraw."""
        if not self._pil_img_orig or self._bg_failed:
            return
        try:
            target_w = max(1, int(canvas_w * BG_IMAGE_SCALE))
            ratio    = target_w / self._pil_img_orig.width
            target_h = max(1, int(self._pil_img_orig.height * ratio))
            resized  = self._pil_img_orig.resize((target_w, target_h), Image.LANCZOS)
            self._bg_photo = ImageTk.PhotoImage(resized)
            self.canvas.itemconfig(self._tid_bg, image=self._bg_photo)
            self.canvas.coords(self._tid_bg, canvas_w // 2, canvas_h // 2)
            self.canvas.tag_lower(self._tid_bg)   # keep behind all text items
        except tk.TclError:
            raise                # window is going away — let Tk handle it
        except Exception as e:
            # Decorative only: never let a scaling failure block the layout,
            # and do not retry it on every resize event.
            self._bg_failed = True
            log.warning("Background image disabled after render error: %s", e)

    # ── Window setup ───────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.overrideredirect(True)
        self.lower()
        self.bind("<FocusIn>", lambda e: self.lower())
        self.configure(bg=BG_COLOR)
        self.title("Memento Mori")

        w = self.cfg["window_w"]
        h = self.cfg["window_h"]

        # First run on this display: scale the defaults up rather than opening
        # a 480 px window on a 4K screen.
        if self.cfg["window_x"] is None and w == DEFAULT_WIDTH:
            w = self._px(DEFAULT_WIDTH)
        if self.cfg["window_y"] is None and h == DEFAULT_HEIGHT:
            h = self._px(DEFAULT_HEIGHT)
        w = max(w, self._px(MIN_WIDTH))
        h = max(h, self._px(MIN_HEIGHT))

        # Validate the saved position against actual monitor geometry;
        # fall back to the top-right of the primary monitor if invalid.
        mons = _get_monitors(self)
        x, y = _validate_or_fallback(
            self.cfg["window_x"], self.cfg["window_y"], w, h, mons
        )

        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(self._px(MIN_WIDTH), self._px(MIN_HEIGHT))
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

        # Real Font objects, not (family, size) tuples: the layout needs to
        # measure their line heights rather than assume pixel offsets.
        self._fonts = {
            "header":     tkfont.Font(family=serif, size=15),
            "num":        tkfont.Font(family=serif, size=36),
            "unit":       tkfont.Font(family=serif, size=11),
            "date":       tkfont.Font(family=serif, size=13),
            "qtitle":     tkfont.Font(family=serif, size=10),
            "quote":      tkfont.Font(family=serif, size=12, slant="italic"),
            "author":     tkfont.Font(family=serif, size=11),
            "reflection": tkfont.Font(family=serif, size=11, slant="italic"),
            "footer":     tkfont.Font(family=serif, size=10),
        }

        # Background image placeholder (invisible until _render_bg_image is called)
        self._tid_bg = c.create_image(0, 0, anchor="center")

        # Window frame — drawn above the background image, below all text.
        self._tid_frame = c.create_rectangle(
            0, 0, 1, 1,
            outline=FRAME_COLOR,
            width=max(1, self._px(FRAME_WIDTH)),
            state="normal" if FRAME_WIDTH else "hidden",
        )

        # Header
        self._tid_header = c.create_text(
            0, 0,
            text=tracked("REMEMBER. YOU MUST DIE."),
            font=self._fonts["header"],
            fill=FG_PRIMARY,
            anchor="n",
        )

        # Countdown: four number items + four unit label items
        self._tid_nums  = []
        self._tid_units = []
        for unit in ("d", "h", "m", "s"):
            self._tid_nums.append(
                c.create_text(0, 0, text="0000", font=self._fonts["num"],
                              fill=FG_PRIMARY, anchor="n")
            )
            self._tid_units.append(
                c.create_text(0, 0, text=unit, font=self._fonts["unit"],
                              fill=FG_ACCENT, anchor="n")
            )

        # Death date
        self._tid_date = c.create_text(
            0, 0, text="", font=self._fonts["date"], fill=FG_PRIMARY, anchor="n"
        )

        # Divider — a horizontal line in accent colour
        self._tid_divider = c.create_line(0, 0, 1, 0, fill=FG_ACCENT)

        # Quote section
        q_title, q_text, q_author, q_reflection = daily_quote()

        # Daily title — tracked uppercase, shown above the quote when non-empty
        self._tid_qtitle = c.create_text(
            0, 0,
            text=tracked(q_title.upper()) if q_title else "",
            font=self._fonts["qtitle"],
            fill=FG_ACCENT,
            anchor="n",
            state="normal" if q_title else "hidden",
        )

        self._tid_quote = c.create_text(
            0, 0,
            text=q_text,
            font=self._fonts["quote"],
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Attribution
        self._tid_author = c.create_text(
            0, 0,
            text=f"— {q_author}",
            font=self._fonts["author"],
            fill=FG_MUTED,
            anchor="n",
        )

        # Separator between attribution and reflection (hidden when no reflection)
        self._tid_divider2 = c.create_line(0, 0, 1, 0, fill=FG_MUTED, state="hidden")

        # Daily reflection (hidden when empty)
        self._tid_reflection = c.create_text(
            0, 0,
            text=q_reflection,
            font=self._fonts["reflection"],
            fill=FG_QUOTE,
            anchor="n",
            justify="center",
            width=300,
        )

        # Footer — pinned to the bottom in _layout
        self._tid_footer = c.create_text(
            0, 0,
            text=tracked("MEMENTO MORI"),
            font=self._fonts["footer"],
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
        if self._closing or self._laying_out:
            return          # update_idletasks below can re-enter via <Configure>

        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 2 or H < 2:
            return  # called before the window is realised — skip

        self._laying_out = True
        try:
            self._layout_body(W, H)
        finally:
            self._laying_out = False

    def _layout_body(self, W: int, H: int) -> None:
        c  = self.canvas
        cx = W // 2   # horizontal centre
        f  = self._fonts

        def line_h(name: str) -> int:
            """Rendered height of one line in the named font."""
            return f[name].metrics("linespace")

        gap_xs = self._px(3)
        gap_sm = self._px(9)
        gap_md = self._px(12)
        pad_x  = self._pad_x

        # ── Background image ───────────────────────────────────────
        # Rescaling costs ~35 ms, far past a frame budget. During a resize
        # the stale image is left in place and redrawn once the drag ends.
        if not self._interacting:
            self._render_bg_image(W, H)

        # ── Frame ──────────────────────────────────────────────────
        # Inset by half the stroke so the whole line lands inside the window
        # rather than being clipped in half at the edge.
        if FRAME_WIDTH:
            half = max(1, self._px(FRAME_WIDTH)) / 2
            c.coords(self._tid_frame, half, half, W - half, H - half)
            c.tag_raise(self._tid_frame, self._tid_bg)

        # ── Vertical flow — each section advances `y` ──────────────
        # Advances come from measured font metrics, never fixed pixels:
        # Tk sizes fonts in points, so on a 144 DPI display the countdown
        # digits are 82 px tall, not the ~48 px a 96 DPI constant assumes.
        y = self._pad_y

        # Header
        c.coords(self._tid_header, cx, y)
        y += line_h("header") + gap_sm

        # Countdown row — distribute 4 cells evenly across the inner width
        inner_w = W - pad_x * 2
        cell_w  = inner_w / 4
        num_h   = line_h("num")
        for i in range(4):
            cell_cx = pad_x + cell_w * i + cell_w / 2
            c.coords(self._tid_nums[i],  cell_cx, y)
            c.coords(self._tid_units[i], cell_cx, y + num_h + gap_xs)
        y += num_h + gap_xs + line_h("unit") + gap_md

        # Death date
        c.coords(self._tid_date, cx, y)
        y += line_h("date") + gap_sm

        # Divider
        c.coords(self._tid_divider, pad_x, y, W - pad_x, y)
        y += self._px(16)

        # Daily title — shown above quote when non-empty
        quote_width = max(self._px(120), inner_w - self._px(16))
        qtitle = c.itemcget(self._tid_qtitle, "text").strip()
        if qtitle:
            c.itemconfig(self._tid_qtitle, state="normal", width=quote_width)
            c.coords(self._tid_qtitle, cx, y)
            y += line_h("qtitle") + gap_xs

        # Quote — responsive wrap width
        c.itemconfig(self._tid_quote, width=quote_width)
        c.coords(self._tid_quote, cx, y)
        # No update_idletasks() here: canvas text is laid out on demand, so
        # bbox() is already accurate. Forcing a full redraw twice per layout
        # cost ~48 ms and was what made resizing feel sluggish.
        bbox = c.bbox(self._tid_quote)
        y = (bbox[3] if bbox else y + line_h("quote") * 2) + gap_sm

        # Attribution
        c.itemconfig(self._tid_author, width=quote_width)
        c.coords(self._tid_author, cx, y)
        bbox = c.bbox(self._tid_author)
        y = (bbox[3] if bbox else y + line_h("author")) + gap_md

        # Reflection separator + text — only shown when non-empty
        reflection = c.itemcget(self._tid_reflection, "text").strip()
        if reflection:
            c.itemconfig(self._tid_divider2,   state="normal")
            c.itemconfig(self._tid_reflection, width=quote_width, state="normal")
            c.coords(self._tid_divider2,
                     pad_x + self._px(20), y, W - pad_x - self._px(20), y)
            y += self._px(14)
            c.coords(self._tid_reflection, cx, y)
            bbox = c.bbox(self._tid_reflection)
            y = (bbox[3] if bbox else y + line_h("reflection") * 2) + gap_sm
        else:
            c.itemconfig(self._tid_divider2,   state="hidden")
            c.itemconfig(self._tid_reflection, state="hidden")

        # Footer — anchored to the bottom of the canvas
        c.coords(self._tid_footer, cx, H - self._pad_y)

        # Minimum size tracks the text that is actually on screen.
        self._refresh_size_limits(y)

        # Auto-fit height only when content changes, not during a manual resize
        if not self._interacting:
            self.after(10, lambda: self._fit_to(y))

    def _on_configure(self, _) -> None:
        """
        Debounced handler for canvas resize events.
        Delays the layout call by 40 ms to avoid hammering PIL during a drag.
        """
        if self._layout_job:
            self.after_cancel(self._layout_job)
        # Layout is a few ms now, so a short debounce keeps a drag responsive
        # while still coalescing the burst of Configure events Tk emits.
        self._layout_job = self.after(16, self._layout)

    def _fit_to(self, content_bottom: int) -> None:
        """
        Resize the window height so content_bottom + footer room fits exactly.
        A re-entry guard prevents cascading resize loops.
        """
        if self._fitting:
            return
        current_h = self.winfo_height()
        current_w = self.winfo_width()

        needed_h = max(self._min_h, content_bottom + self._footer_room())
        # Width is only ever grown, never shrunk — the user's chosen width is
        # a preference, but going under the minimum clips the countdown row.
        needed_w = max(current_w, self._min_w)

        # If the user set the height manually, only grow to prevent clipping —
        # never shrink their chosen height. (Reset via right-click menu.)
        if self.cfg.get("height_manual") and needed_h <= current_h:
            needed_h = current_h

        if abs(needed_h - current_h) > 3 or needed_w > current_w:
            self._fitting = True
            self.geometry(f"{needed_w}x{needed_h}+{self.winfo_x()}+{self.winfo_y()}")
            self.canvas.coords(self._tid_footer, needed_w // 2, needed_h - self._pad_y)
            self.cfg["window_w"] = needed_w
            self.cfg["window_h"] = needed_h
            save_config(self.cfg)
            self.after(120, self._release_fit_guard)

    def _release_fit_guard(self) -> None:
        self._fitting = False

    # ── Clock & display update ─────────────────────────────────────

    def _tick(self) -> None:
        """Refresh the countdown display every second.

        The whole body is guarded: this is the app's heartbeat, and an
        exception here would otherwise stop the clock permanently, leaving
        a frozen window on screen with no indication anything went wrong.
        """
        if self._closing:
            return
        try:
            self._tick_body()
        except tk.TclError:
            return          # window destroyed mid-tick — stop quietly
        except Exception:
            log.exception("Error during tick — the clock will keep running")
        finally:
            if not self._closing:
                self._schedule_next_tick()

    def _schedule_next_tick(self) -> None:
        """Schedule the next tick on the next whole second, so the display
        never drifts away from the system clock."""
        try:
            delay = max(50, 1000 - datetime.now().microsecond // 1000)
            self.after(delay, self._tick)
        except tk.TclError:
            pass

    def _tick_body(self) -> None:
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

        # Catch a date rollover the timer missed — the machine may have been
        # asleep at midnight, or the system clock may have been changed.
        if now.date() != self._current_day:
            log.info("Date changed %s -> %s; refreshing.",
                     self._current_day, now.date())
            self._midnight_refresh(reschedule=False, force=True)

    def _schedule_midnight(self) -> None:
        """Arm a timer for the next local midnight.

        This is a convenience, not the source of truth — _tick also watches
        for the day changing, which covers sleep/resume and clock changes
        that a long-armed timer would sleep straight through.
        """
        if self._closing:
            return
        try:
            now      = datetime.now()
            midnight = datetime(now.year, now.month, now.day) + timedelta(days=1)
            # Clamp: a wild system clock must not produce a negative or
            # absurd delay that Tk would reject or fire instantly forever.
            secs     = min(max((midnight - now).total_seconds(), 1.0), 86400.0)
            self.after(int(secs * 1000) + 500, self._midnight_refresh)
        except tk.TclError:
            pass

    def _midnight_refresh(self, reschedule: bool = True, force: bool = False) -> None:
        """Draw a new fate and load the new day's quote.

        Idempotent for a given day: if the day has already been refreshed —
        which happens when _tick notices a rollover after the machine wakes
        up, and the timer armed for last midnight then fires late — this only
        re-arms the timer. Without that check the user would get a second
        fate moments after the first.
        """
        if self._closing:
            return
        try:
            today = date.today()
            if today == self._current_day and not force:
                return
            self._current_day = today
            self.death_date = death_date_for(self.cfg, today)
            save_config(self.cfg)
            self._apply_quote(daily_quote(self._current_day))
            self._layout()
            log.info("New day: fate %s, quote %s",
                     self.death_date, quote_key(self._current_day))
        except tk.TclError:
            return
        except Exception:
            log.exception("Daily refresh failed — retrying at the next rollover")
        finally:
            if reschedule and not self._closing:
                self._schedule_midnight()

    def _apply_quote(self, quote) -> None:
        """Push a (title, text, author, reflection) tuple onto the canvas."""
        q_title, q_text, q_author, q_reflection = quote
        c = self.canvas
        c.itemconfig(self._tid_qtitle,     text=tracked(q_title.upper()) if q_title else "",
                                           state="normal" if q_title else "hidden")
        c.itemconfig(self._tid_quote,      text=q_text)
        c.itemconfig(self._tid_author,     text=f"— {q_author}" if q_author else "")
        c.itemconfig(self._tid_reflection, text=q_reflection)

    # ── Context menu (right-click) ─────────────────────────────────

    def _build_menu(self) -> None:
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="New fate",         command=self._reroll_fate)
        self.menu.add_command(label="Open quotes file",  command=self._open_quotes)
        self.menu.add_command(label="Reload quotes",     command=self._reload_quotes)
        self.menu.add_command(label="Auto-fit height",   command=self._reset_height)
        self.menu.add_separator()
        self.menu.add_command(label="Open log file",     command=self._open_log)
        self.menu.add_separator()
        self.menu.add_command(label="Quit",              command=self._shutdown)
        self.bind_all("<Button-3>", self._show_menu)

    def _show_menu(self, event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _reroll_fate(self) -> None:
        """Draw a different fate for today.

        This is a local override: it advances today's nonce, so another
        device sharing the seed still shows the unrerolled fate.
        """
        self.death_date = reroll_fate(self.cfg, self._current_day)
        save_config(self.cfg)
        log.info("New fate drawn: %s", self.death_date)
        self._tick_body()          # repaint now instead of up to a second later

    def _open_quotes(self) -> None:
        """Open quotes.json in the system default editor."""
        _seed_quotes_file()
        if not os.path.exists(QUOTES_FILE):
            log.warning("No quotes file found at %s", QUOTES_FILE)
            return
        _open_in_default_app(QUOTES_FILE)

    def _open_log(self) -> None:
        """Open the log file — the first stop when something misbehaves."""
        if not os.path.exists(LOG_FILE):
            log.info("Log file not created yet: %s", LOG_FILE)
            return
        _open_in_default_app(LOG_FILE)

    def _reload_quotes(self) -> None:
        """Re-read quotes.json and redraw — lets the user edit the file and
        see the result without restarting the app."""
        _quote_cache.clear()
        self._apply_quote(daily_quote(self._current_day))
        self._layout()
        log.info("Quotes reloaded from disk.")

    def _reset_height(self) -> None:
        """Re-enable height auto-fit after a manual resize."""
        self.cfg["height_manual"] = False
        save_config(self.cfg)
        self._layout()

    # ── Native Windows frame ───────────────────────────────────────

    @property
    def _interacting(self) -> bool:
        """True while the user is actively moving or resizing the window."""
        return bool(self._edge) or self._native_sizing

    def _init_native_frame(self) -> bool:
        """Give the window a real Windows resize frame and subclass its
        window procedure.  Returns True if native handling is active.

        Everything here is best-effort: any failure leaves the pure-Tk
        drag/resize path in place, which still works on every platform.
        Disable with --no-native or "native_frame": false in the config.
        """
        if platform.system() != "Windows":
            return False
        if not self.cfg.get("native_frame", True) or "--no-native" in sys.argv:
            log.info("Native window frame disabled by configuration.")
            return False
        try:
            import ctypes
            from ctypes import wintypes

            LRESULT = ctypes.c_ssize_t
            u32 = ctypes.WinDLL("user32", use_last_error=True)

            self.update_idletasks()
            hwnd = self.winfo_id()
            parent = u32.GetParent(hwnd)
            if parent:
                hwnd = parent

            # WS_THICKFRAME is what makes Windows willing to move/resize us,
            # but it is also what makes DWM paint a system border around the
            # window whenever it is inactive — a bright box against a black
            # widget that no DWM attribute reliably removes. So the style is
            # applied only for the duration of a gesture (see _set_thickframe)
            # and dropped again the moment it ends.
            u32.GetWindowLongW.restype = ctypes.c_long

            class MINMAXINFO(ctypes.Structure):
                _fields_ = [("ptReserved",     wintypes.POINT),
                            ("ptMaxSize",      wintypes.POINT),
                            ("ptMaxPosition",  wintypes.POINT),
                            ("ptMinTrackSize", wintypes.POINT),
                            ("ptMaxTrackSize", wintypes.POINT)]

            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, ctypes.c_uint,
                                         wintypes.WPARAM, wintypes.LPARAM)

            ptr_api = ctypes.sizeof(ctypes.c_void_p) == 8
            set_long = u32.SetWindowLongPtrW if ptr_api else u32.SetWindowLongW
            set_long.restype  = LRESULT
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, LRESULT]
            u32.CallWindowProcW.restype  = LRESULT
            u32.CallWindowProcW.argtypes = [LRESULT, wintypes.HWND, ctypes.c_uint,
                                            wintypes.WPARAM, wintypes.LPARAM]
            u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

            # NOTE: this runs inside Windows' own modal move/resize loop, which
            # is entered from a Tk event callback. Tcl is NOT reentrant, so this
            # function must never touch a Tk API (no winfo_*, no after(), no
            # widget access) — doing so crashes the process with an access
            # violation rather than raising. It may only read and write plain
            # Python attributes; _poll_native() does the Tk-side work later.
            def wnd_proc(hwnd_, msg, wparam, lparam):
                # Once shutdown starts, touch no Python state: Windows can
                # still deliver messages while the interpreter is finalizing,
                # and that is an access violation, not an exception.
                if self._closing:
                    return u32.CallWindowProcW(self._old_wndproc, hwnd_, msg,
                                               wparam, lparam)
                try:
                    if msg == WM_NCCALCSIZE and wparam:
                        # WS_THICKFRAME normally reserves a border (20 px at
                        # 150% scaling) out of the client area, which would
                        # leave the canvas permanently smaller than the size
                        # we ask for. Returning 0 with the rect untouched makes
                        # the client area the whole window, keeping the frame's
                        # resize and snap behaviour but none of its inset.
                        return LRESULT(0).value
                    if msg == WM_GETMINMAXINFO:
                        # Enforce the content-derived minimum against Aero Snap,
                        # which would otherwise size us below the text and
                        # reintroduce clipping.
                        mmi = ctypes.cast(lparam, ctypes.POINTER(MINMAXINFO)).contents
                        mmi.ptMinTrackSize.x = int(self._min_w)
                        mmi.ptMinTrackSize.y = int(self._min_h)
                        return LRESULT(0).value
                    elif msg == WM_ENTERSIZEMOVE:
                        self._native_sizing = True
                    elif msg == WM_EXITSIZEMOVE:
                        self._native_sizing = False
                        self._native_settle = True
                except Exception:
                    log.exception("Error in window procedure")
                return u32.CallWindowProcW(self._old_wndproc, hwnd_, msg, wparam, lparam)

            # Both references must stay alive for the window's lifetime: if the
            # WNDPROC object is collected while Windows still holds the pointer,
            # the process dies with an access violation.
            self._wndproc_ref = WNDPROC(wnd_proc)
            # cast() needs a pointer type; c_void_p yields the raw address.
            proc_addr = ctypes.cast(self._wndproc_ref, ctypes.c_void_p).value
            self._old_wndproc = set_long(hwnd, GWLP_WNDPROC, proc_addr)
            self._u32     = u32
            self._hwnd    = hwnd
            self._set_long = set_long
            self._native  = True
            self._size_start_h = self.winfo_height()
            self._suppress_frame_border(hwnd)
            self._set_erase_brush(hwnd, set_long, LRESULT, ctypes, wintypes, u32)
            self.after(120, self._poll_native)
            # Last-ditch restore for exit paths that never reach _shutdown.
            import atexit
            atexit.register(self._restore_native_frame)
            log.info("Native Windows frame enabled (Aero Snap available).")
            return True
        except Exception as e:
            log.warning("Native window frame unavailable, using Tk fallback: %s", e)
            self._native = False
            return False

    def _set_erase_brush(self, hwnd, set_long, LRESULT, ctypes, wintypes, u32) -> None:
        """Repaint exposed area in the widget's background colour.

        When the window grows, Windows erases the newly exposed strip with the
        window class's background brush before Tk gets a chance to draw. Tk's
        class brush is white, so every resize flashes a white band along the
        growing edges. Swapping the brush for the widget's own black makes
        that erase invisible instead of glaring.
        """
        try:
            gdi = ctypes.WinDLL("gdi32")
            gdi.CreateSolidBrush.restype = ctypes.c_void_p   # plain int back
            # BG_COLOR is "#rrggbb"; COLORREF wants 0x00BBGGRR.
            r, g, b = (int(BG_COLOR[i:i + 2], 16) for i in (1, 3, 5))
            brush = gdi.CreateSolidBrush(wintypes.COLORREF(r | (g << 8) | (b << 16)))
            if not brush:
                return
            self._erase_brush = brush          # keep alive for the app's life

            ptr_api = ctypes.sizeof(ctypes.c_void_p) == 8
            set_class = u32.SetClassLongPtrW if ptr_api else u32.SetClassLongW
            set_class.restype  = LRESULT
            set_class.argtypes = [wintypes.HWND, ctypes.c_int, LRESULT]

            # The toplevel is erased on resize; the Tk child covering the
            # client area is erased on expose. Both need the dark brush.
            for h in (hwnd, self.winfo_id()):
                set_class(h, GCLP_HBRBACKGROUND, int(brush))
            log.debug("Erase brush set to %s for %s", BG_COLOR, (hwnd, self.winfo_id()))
        except Exception as e:
            log.debug("Could not set the erase brush: %s", e)

    def _suppress_frame_border(self, hwnd) -> None:
        """Remove the DWM frame border WS_THICKFRAME introduces.

        Windows 11 draws a 1 px accent-coloured line around a window with a
        sizing frame, which is glaringly visible around a black widget.
        Windows 10 has no such attribute and simply returns a failure HRESULT,
        which is harmless.
        """
        try:
            import ctypes
            dwm = ctypes.WinDLL("dwmapi")
            # NCRENDERING_POLICY suppresses the ~6 px white stripe DWM paints
            # inside a WS_THICKFRAME window's edges. Whatever system border
            # survives that is tinted to match the frame the app draws itself,
            # so the two read as one deliberate grey edge instead of fighting.
            r, g, b = (int(FRAME_COLOR[i:i + 2], 16) for i in (1, 3, 5))
            frame_ref = r | (g << 8) | (b << 16)      # COLORREF 0x00BBGGRR
            for attr, value in ((DWMWA_NCRENDERING_POLICY, DWMNCRP_DISABLED),
                                (DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_NONE),
                                (DWMWA_BORDER_COLOR, frame_ref),
                                (DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)):
                v = ctypes.c_uint(value)
                hr = dwm.DwmSetWindowAttribute(
                    ctypes.c_void_p(hwnd), ctypes.c_uint(attr),
                    ctypes.byref(v), ctypes.sizeof(v))
                log.debug("DwmSetWindowAttribute(%s) -> 0x%08X", attr, hr & 0xFFFFFFFF)
        except Exception as e:
            log.debug("Could not adjust DWM frame attributes: %s", e)

    def _set_thickframe(self, enabled: bool) -> None:
        """Add or drop WS_THICKFRAME.

        Windows will only run its move/resize loop for a window that has a
        sizing frame, but that same frame is what DWM decorates with a border
        while the window is inactive. Carrying it only during the gesture
        gives us native resizing and Aero Snap without a permanent outline.
        """
        if not self._native or enabled == self._thickframe_on:
            return
        try:
            import ctypes
            style = self._u32.GetWindowLongW(self._hwnd, GWL_STYLE) & 0xFFFFFFFF
            style = (style | WS_THICKFRAME) if enabled else (style & ~WS_THICKFRAME)
            self._u32.SetWindowLongW(self._hwnd, GWL_STYLE,
                                     ctypes.c_long(style & 0xFFFFFFFF).value)
            self._u32.SetWindowPos(self._hwnd, 0, 0, 0, 0, 0,
                                   SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER |
                                   SWP_FRAMECHANGED)
            self._thickframe_on = enabled
        except Exception as e:
            log.debug("Could not toggle the sizing frame: %s", e)

    def _native_resize(self, edge: str) -> bool:
        """Hand a resize on `edge` to Windows.

        Tk covers the whole client area with a WS_CHILD window, so the
        parent's WM_NCHITTEST is never asked about points inside it — the
        child answers HTCLIENT first. Hit detection therefore stays on the Tk
        side (_edge_at), and we start the OS resize explicitly here, exactly
        as _native_move does for a drag.
        """
        code = HT_EDGE_CODES.get(edge or "")
        if not self._native or not code:
            return False
        try:
            self._set_thickframe(True)      # Windows needs a sizing frame
            self._u32.ReleaseCapture()
            self._u32.PostMessageW(self._hwnd, WM_NCLBUTTONDOWN, code, 0)
            self._native_settle = True
            return True
        except Exception as e:
            log.warning("Native resize failed, falling back to Tk: %s", e)
            return False

    def _native_move(self) -> bool:
        """Hand a body drag to Windows so it moves the window natively,
        with Aero Snap.  Returns True if Windows took over.

        PostMessage, not SendMessage: posting lets this Tk callback return
        before Windows starts its modal move loop. SendMessage would run that
        loop *inside* the callback, re-entering Tcl from native code.
        """
        if not self._native:
            return False
        try:
            self._set_thickframe(True)      # also required for Aero Snap
            self._u32.ReleaseCapture()
            self._u32.PostMessageW(self._hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0)
            self._native_settle = True     # persist geometry once the move ends
            return True
        except Exception as e:
            log.warning("Native move failed, falling back to Tk drag: %s", e)
            return False

    def _poll_native(self) -> None:
        """Do the Tk-side work the window procedure could not do itself.

        The window proc runs inside Windows' modal loop and may not call Tk,
        so it only sets a flag; this poller — an ordinary Tk timer — reacts.
        """
        if self._closing:
            return
        try:
            if self._native_settle and not self._native_sizing:
                self._native_settle = False
                self._after_native_resize()
        except Exception:
            log.exception("Error settling after a native resize")
        finally:
            if not self._closing:
                try:
                    self.after(120, self._poll_native)
                except tk.TclError:
                    pass

    def _after_native_resize(self) -> None:
        """Settle up after Windows finishes a resize or snap."""
        if self._closing:
            return
        try:
            self._set_thickframe(False)    # no frame at rest, no system border
            h = self.winfo_height()
            if h != self._size_start_h:
                # The user chose this height (or Aero Snap did) — stop auto-fit
                # from squashing it back down.
                self.cfg["height_manual"] = True
            self._size_start_h = h
            self._layout()               # full layout: re-renders the background
            self._store_geometry()
            save_config(self.cfg)
        except tk.TclError:
            pass

    def _restore_native_frame(self) -> None:
        """Put the original window procedure back before the window dies."""
        if not self._native or not self._old_wndproc:
            return
        try:
            self._set_long(self._hwnd, GWLP_WNDPROC, self._old_wndproc)
        except Exception:
            pass
        finally:
            self._native = False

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

    def _edge_for_point(self, lx: int, ly: int, w: int, h: int) -> str | None:
        """Which resize edge, if any, the point (lx, ly) falls in.

        Corners get a much larger square than the edge bands: they act on both
        axes, they are what people reach for, and an 8 px corner is close to
        impossible to hit. Both zones scale with display DPI.
        """
        b = self._px(RESIZE_BORDER)
        c = self._px(RESIZE_CORNER)

        # Corner squares first — they overlap and take priority over the edges.
        left_c,  right_c = lx < c, lx >= w - c
        top_c,   bot_c   = ly < c, ly >= h - c
        if top_c and left_c:  return "nw"
        if top_c and right_c: return "ne"
        if bot_c and left_c:  return "sw"
        if bot_c and right_c: return "se"

        if lx < b:      return "w"
        if lx >= w - b: return "e"
        if ly < b:      return "n"
        if ly >= h - b: return "s"
        return None

    def _edge_at(self, rx: int, ry: int) -> str | None:
        """Edge under a screen point (used by the portable Tk path)."""
        return self._edge_for_point(
            rx - self.winfo_rootx(), ry - self.winfo_rooty(),
            self.winfo_width(), self.winfo_height(),
        )

    def _on_hover(self, event) -> None:
        if self._edge:
            return                      # mid-drag: keep the cursor we set
        edge = self._edge_at(event.x_root, event.y_root)
        if edge != self._hover_edge:
            self._hover_edge = edge
            # Plain arrow over the body, sizing arrows only on the edges.
            self.configure(cursor=RESIZE_CURSORS.get(edge, ""))

    def _on_press(self, event) -> None:
        self._press_x = event.x_root
        self._press_y = event.y_root
        self._win_x   = self.winfo_x()
        self._win_y   = self.winfo_y()
        self._win_w   = self.winfo_width()
        self._win_h   = self.winfo_height()
        self._edge    = self._edge_at(event.x_root, event.y_root)

        # Hand the operation to Windows: it runs its own modal loop, giving
        # native cursors, smooth resizing and Aero Snap.
        if self._native:
            edge = self._edge
            if (self._native_resize(edge) if edge else self._native_move()):
                self._edge = None      # Windows owns the gesture from here
                return
            # Native hand-off failed — fall through to the Tk path.

        if self._edge is None:
            # Moving the window: the four-way cursor is the native affordance
            # for a drag in progress, but only for its duration.
            self.configure(cursor="fleur")

    def _on_drag(self, event) -> None:
        dx   = event.x_root - self._press_x
        dy   = event.y_root - self._press_y
        edge = self._edge

        if edge is None:
            self.geometry(f"+{self._win_x + dx}+{self._win_y + dy}")
            return

        # overrideredirect() bypasses the window manager, so minsize() is only
        # a hint — the real clamp has to happen here, against the minimum the
        # last layout measured for today's text.
        min_w, min_h = self._min_w, self._min_h
        x, y, w, h = self._win_x, self._win_y, self._win_w, self._win_h
        if "e" in edge: w = max(min_w, w + dx)
        if "s" in edge: h = max(min_h, h + dy)
        if "w" in edge:
            nw = max(min_w, w - dx); x += w - nw; w = nw
        if "n" in edge:
            nh = max(min_h, h - dy); y += h - nh; h = nh
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _store_geometry(self) -> None:
        """Copy the live window geometry into cfg (does not save to disk)."""
        try:
            self.cfg["window_x"] = self.winfo_x()
            self.cfg["window_y"] = self.winfo_y()
            self.cfg["window_w"] = self.winfo_width()
            self.cfg["window_h"] = self.winfo_height()
        except tk.TclError:
            pass

    def _on_release(self, _) -> None:
        edge, self._edge = self._edge, None
        self._hover_edge = "unset"      # force _on_hover to reassert the cursor
        self.configure(cursor=RESIZE_CURSORS.get(edge, ""))

        if edge:
            # Redraw properly now that the cheap drag-time layout is over.
            self._layout()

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

        self._store_geometry()
        save_config(self.cfg)


# ═══════════════════════════════════════════════════════════════════
#  STARTUP REGISTRATION
# ═══════════════════════════════════════════════════════════════════

APP_NAME    = "MementoMori"
SCRIPT_PATH = os.path.abspath(__file__)
RUN_KEY     = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _launch_command() -> str:
    """The command line that starts this app, quoted for a registry value
    or a .desktop Exec= line."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    if platform.system() == "Windows":
        # pythonw.exe so no console window flashes on login
        pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pythonw):
            exe = pythonw
    return f'"{exe}" "{SCRIPT_PATH}"'


def _install_startup() -> bool:
    """Register the app to launch at login.  Returns success."""
    try:
        if platform.system() == "Windows":
            _install_startup_windows()
        else:
            _install_startup_linux()
        return True
    except Exception as e:
        log.error("Could not register startup entry: %s", e)
        return False


def _uninstall_startup() -> bool:
    """Remove the startup registration.  Returns success."""
    try:
        if platform.system() == "Windows":
            _uninstall_startup_windows()
        else:
            _uninstall_startup_linux()
        return True
    except Exception as e:
        log.error("Could not remove startup entry: %s", e)
        return False


def _install_startup_windows() -> None:
    import winreg
    value = _launch_command()
    # `with` guarantees the handle is closed even if SetValueEx raises.
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, value)
    _remove_startup_shortcut()   # avoid double-launch via old .lnk method
    log.info("Startup registered (Windows registry): %s", value)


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
            log.info("Removed legacy startup shortcut: %s", lnk)
    except OSError as e:
        log.debug("Could not remove legacy shortcut: %s", e)


def _uninstall_startup_windows() -> None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
        log.info("Startup entry removed (Windows registry).")
    except FileNotFoundError:
        log.info("No startup entry found to remove.")
    _remove_startup_shortcut()


def _startup_status() -> str:
    """Human-readable description of the current startup registration."""
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                winreg.KEY_QUERY_VALUE) as key:
                return winreg.QueryValueEx(key, APP_NAME)[0]
        except FileNotFoundError:
            return "not registered"
        except OSError as e:
            return f"unknown ({e})"
    path = os.path.expanduser(f"~/.config/autostart/{APP_NAME}.desktop")
    return path if os.path.exists(path) else "not registered"


def _install_startup_linux() -> None:
    autostart_dir = os.path.expanduser("~/.config/autostart")
    os.makedirs(autostart_dir, exist_ok=True)
    desktop_path = os.path.join(autostart_dir, f"{APP_NAME}.desktop")
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f"Exec={_launch_command()}\n"
        "Hidden=false\n"
        "NoDisplay=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    if not _atomic_write(desktop_path, content):
        raise OSError(f"could not write {desktop_path}")
    log.info("Startup registered: %s", desktop_path)


def _uninstall_startup_linux() -> None:
    desktop_path = os.path.expanduser(f"~/.config/autostart/{APP_NAME}.desktop")
    if os.path.exists(desktop_path):
        os.remove(desktop_path)
        log.info("Startup entry removed: %s", desktop_path)
    else:
        log.info("No startup entry found to remove.")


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
    The returned object must stay referenced for the app's lifetime.

    Every failure mode other than "another instance holds the lock" fails
    open: refusing to start is a worse outcome than briefly running twice.
    """
    if platform.system() == "Windows":
        return _acquire_mutex_windows()
    return _acquire_lockfile_posix()


def _acquire_mutex_windows():
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype  = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL,
                                          wintypes.LPCWSTR]
        handle = kernel32.CreateMutexW(None, False, "MementoMori_SingleInstance")
        err = ctypes.get_last_error()
        ERROR_ALREADY_EXISTS = 183
        if not handle:
            log.warning("Could not create single-instance mutex (error %s).", err)
            return object()                      # fail open
        if err == ERROR_ALREADY_EXISTS:
            return None
        return handle
    except Exception as e:
        log.warning("Single-instance check unavailable: %s", e)
        return object()                          # fail open


def _acquire_lockfile_posix():
    """flock() on a file in the data dir.

    Portable across Linux, macOS and BSD — unlike the Linux-only abstract
    unix socket this replaces, which made the app refuse to start on macOS.
    The OS drops the lock however the process exits, so a crash cannot leave
    a stale lock that blocks every future launch.
    """
    lock_path = os.path.join(_data_dir(), "memento.lock")
    try:
        import fcntl
        f = open(lock_path, "w")
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return None                          # held by another instance
        f.write(str(os.getpid()))
        f.flush()
        return f
    except Exception as e:
        log.warning("Single-instance check unavailable: %s", e)
        return object()                          # fail open


USAGE = """Memento Mori — a desktop reminder of mortality.

usage: memento_mori.py [option]

  (no option)   run the widget
  --install     register the app to launch at login
  --uninstall   remove the login registration
  --status      print paths, startup state and today's quote source
  --seed [VAL]  print the fate seed, or set it to VAL. Devices holding the
                same seed show the same fate, with nothing to sync.
  --check       validate quotes.json and config, then exit (no window)
  --no-native   skip the Windows resize frame, use the portable Tk path
  --verbose     log debug detail as well
  --version     print the version
  --help, -h    show this message
"""


def _print(msg: str = "") -> None:
    """Write to stdout when there is one — windowed builds have none."""
    if getattr(sys, "stdout", None) is not None:
        try:
            print(msg)
        except (OSError, ValueError):
            pass


def cmd_seed(value: str | None) -> int:
    """Print the fate seed, or set it.

    Two devices showing the same fate is purely a matter of holding the
    same seed, so this is the whole sync mechanism: read it here, set it
    there.
    """
    cfg = load_config()
    if value:
        cfg["seed"] = value.strip()
        cfg["fate_nonce"] = 0          # a reroll of the old seed means nothing now
        cfg["fate_nonce_day"] = None
        save_config(cfg, force=True)
        _print(f"Seed set to: {cfg['seed']}")
    elif ensure_seed(cfg):
        save_config(cfg, force=True)
        _print(f"Created a new seed: {cfg['seed']}")
    else:
        _print(cfg["seed"])

    today = date.today()
    _print(f"  today     {death_date_for(cfg, today)}")
    _print(f"  tomorrow  {death_date_for(cfg, today + timedelta(days=1))}")
    _print(f"  spec      v{FATE_SPEC_VERSION}")
    return 0


def cmd_status() -> int:
    """Report where everything lives and what the app would show today."""
    today = date.today()
    cfg   = load_config()
    _print(f"Memento Mori {__version__}")
    _print(f"  python      {platform.python_version()} on {platform.system()}")
    _print(f"  frozen      {bool(getattr(sys, 'frozen', False))}")
    _print(f"  data dir    {_data_dir()}")
    _print(f"  config      {CONFIG_FILE} ({'present' if os.path.exists(CONFIG_FILE) else 'missing'})")
    _print(f"  quotes      {QUOTES_FILE} ({'present' if os.path.exists(QUOTES_FILE) else 'missing'})")
    _print(f"  log         {LOG_FILE}")
    _print(f"  pillow      {'yes' if PIL_AVAILABLE else 'no'}")
    _print(f"  screeninfo  {'yes' if SCREENINFO_AVAILABLE else 'no'}")
    _print(f"  startup     {_startup_status()}")
    _print(f"  seed        {cfg.get('seed') or '(none yet — run --seed to create one)'}")
    _print(f"  fate spec   v{FATE_SPEC_VERSION}")
    if cfg.get("seed"):
        _print(f"  death date  {death_date_for(cfg, today)}   "
               f"(tomorrow: {death_date_for(cfg, today + timedelta(days=1))})")
    title, text, author, _ = daily_quote(today)
    _print(f"  quote {quote_key(today)}  {(title or text)[:56]}...  — {author}")
    return 0


def check_quotes(path: str) -> list:
    """Return a list of human-readable problems with a quotes file.

    Checks every calendar day, including Feb 29, so a gap is caught now
    rather than on the morning it would have shown a blank quote.
    """
    problems = []
    data = _read_json(path)
    if data is None:
        return [f"{path}: missing or unparseable"]
    if not isinstance(data, dict):
        return [f"{path}: root is {type(data).__name__}, expected an object"]

    # 2024 is a leap year, so this walks all 366 possible keys.
    day, end = date(2024, 1, 1), date(2024, 12, 31)
    missing, malformed = [], []
    while day <= end:
        key = quote_key(day)
        if key not in data:
            missing.append(key)
        elif _entry_to_quote(data[key]) is None:
            malformed.append(key)
        day += timedelta(days=1)

    if missing:
        problems.append(f"{len(missing)} day(s) with no entry: "
                        f"{', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}")
    if malformed:
        problems.append(f"{len(malformed)} entry/entries missing usable text: "
                        f"{', '.join(malformed[:8])}{' ...' if len(malformed) > 8 else ''}")

    valid_keys = {quote_key(date(2024, 1, 1) + timedelta(days=i)) for i in range(366)}
    unknown = [k for k in data if k not in valid_keys]
    if unknown:
        problems.append(f"{len(unknown)} key(s) that are not MM-DD dates: "
                        f"{', '.join(sorted(unknown)[:8])}")
    return problems


FIXTURES_FILE = "fate_fixtures.json"


def check_fate_fixtures() -> list:
    """Verify the fate derivation still reproduces its pinned fixtures.

    These are the contract any other implementation (a phone widget, say)
    must satisfy to show the same fate as this one. A mismatch here means
    the derivation changed and every device disagrees.
    """
    path = _resource_path(FIXTURES_FILE)
    data = _read_json(path)
    if data is None:
        return [f"{path}: missing or unparseable"]
    if not isinstance(data, dict) or "cases" not in data:
        return [f"{path}: expected an object with a 'cases' list"]

    version = data.get("spec_version")
    if version != FATE_SPEC_VERSION:
        return [f"fixtures are for spec version {version}, "
                f"this build implements {FATE_SPEC_VERSION}"]

    problems = []
    for i, case in enumerate(data["cases"]):
        try:
            day = date.fromisoformat(case["day"])
            nonce = case.get("nonce", 0)
            digest, branch, pick = fate_values(case["seed"], day, nonce)
            got = derive_death_date(case["seed"], day, nonce).isoformat()
        except Exception as e:
            problems.append(f"case {i}: {e}")
            continue

        label = f"case {i} (day={case['day']} nonce={nonce})"
        # Compare intermediates first: a port that diverges here is failing at
        # a known step (hashing, byte order, signedness) rather than mysteriously
        # producing the wrong date.
        for field, actual in (("digest_sha256", digest.hex()),
                              ("branch_uint64", str(branch)),
                              ("pick_uint64",   str(pick))):
            expected = case.get(field)
            if expected is not None and actual != expected:
                problems.append(f"{label}: {field} is {actual}, expected {expected}")
                break
        else:
            if got != case["death_date"]:
                problems.append(
                    f"{label}: got {got}, expected {case['death_date']}")

    if len(problems) > 6:
        problems = problems[:6] + [f"... and {len(problems) - 6} more"]
    return problems


def cmd_check() -> int:
    """Headless integrity check — safe to run in CI, where there is no display."""
    failures = 0

    for label, path in (("bundled", _resource_path("quotes.json")),
                        ("user", QUOTES_FILE)):
        if path == QUOTES_FILE and label == "bundled":
            continue
        if not os.path.exists(path):
            if label == "bundled":
                _print(f"FAIL  {label} quotes.json not found at {path}")
                failures += 1
            continue
        problems = check_quotes(path)
        if problems:
            failures += 1
            _print(f"FAIL  {label} quotes ({path}):")
            for prob in problems:
                _print(f"        {prob}")
        else:
            _print(f"ok    {label} quotes: all 366 days present and usable")

    # Config round-trips through validation without losing anything valid.
    cfg = load_config()
    if validate_config(cfg) != cfg:
        _print("FAIL  config does not round-trip through validation")
        failures += 1
    else:
        _print("ok    config valid")

    # Fate derivation: in range, deterministic, and still matching the
    # fixtures every other implementation is written against.
    probe = _default_config()
    probe["seed"] = "self-check-probe"     # fixed: no log noise, no randomness
    drawn = death_date_for(probe)
    if not (DEATH_DATE_START <= drawn <= DEATH_DATE_END):
        _print(f"FAIL  derived death date {drawn} is outside the configured range")
        failures += 1
    elif death_date_for(probe) != drawn:
        _print("FAIL  fate derivation is not deterministic")
        failures += 1
    else:
        _print(f"ok    fate derivation ({drawn})")

    problems = check_fate_fixtures()
    if problems:
        failures += 1
        _print("FAIL  fate fixtures:")
        for prob in problems:
            _print(f"        {prob}")
    else:
        _print("ok    fate fixtures reproduce exactly")

    # Atomic write actually works in the data directory.
    probe_path = os.path.join(_data_dir(), ".mm-writecheck")
    if _atomic_write(probe_path, "ok"):
        _print(f"ok    data dir writable ({_data_dir()})")
        try:
            os.remove(probe_path)
        except OSError:
            pass
    else:
        _print(f"FAIL  data dir not writable: {_data_dir()}")
        failures += 1

    _print()
    _print("All checks passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0


def _install_signal_handlers(app: "MementoMori") -> None:
    """Save state and exit cleanly on Ctrl-C or a SIGTERM from the session
    manager at logout, instead of dying mid-write."""
    import signal

    def handler(signum, _frame):
        log.info("Received signal %s — shutting down.", signum)
        try:
            app.after(0, app._shutdown)
        except tk.TclError:
            pass          # window already gone

    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, handler)
        except (ValueError, OSError):
            pass   # not the main thread, or unsupported on this platform

    # Tk does not run Python code while idle, so a signal arriving during
    # mainloop would sit unhandled until the next event. A cheap repeating
    # timer keeps the interpreter reachable.
    def pump():
        if not app._closing:
            app.after(400, pump)
    app.after(400, pump)


def main(argv: list | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _setup_logging(verbose="--verbose" in argv)

    if "--help" in argv or "-h" in argv:
        _print(USAGE)
        return 0
    if "--version" in argv:
        _print(f"Memento Mori {__version__}")
        return 0
    if "--install" in argv:
        return 0 if _install_startup() else 1
    if "--uninstall" in argv:
        return 0 if _uninstall_startup() else 1
    if "--seed" in argv:
        i = argv.index("--seed")
        value = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("-") else None
        return cmd_seed(value)
    if "--status" in argv:
        return cmd_status()
    if "--check" in argv:
        return cmd_check()

    unknown = [a for a in argv
               if a.startswith("-") and a not in ("--verbose", "--no-native")]
    if unknown:
        _print(f"Unknown option: {unknown[0]}")
        _print(USAGE)
        return 2

    lock = _acquire_single_instance()
    if lock is None:
        log.info("Another instance is already running — exiting.")
        return 0

    _install_excepthook()
    _enable_windows_dpi_awareness()

    try:
        app = MementoMori()
    except tk.TclError as e:
        # No display (headless session, broken X connection, RDP without a
        # desktop). Say so plainly instead of dumping a traceback.
        log.error("Could not open a window: %s", e)
        _print(f"Memento Mori could not open a window: {e}")
        return 1

    _install_signal_handlers(app)
    log.info("Started (version %s, pid %s).", __version__, os.getpid())
    try:
        app.mainloop()
    except KeyboardInterrupt:
        app._shutdown()
    finally:
        del lock          # release the single-instance lock
    return 0


if __name__ == "__main__":
    sys.exit(main())
