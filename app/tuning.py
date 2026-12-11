"""The reading settings a person can change without a deploy.

Everything else in `app/config.py` is set by whoever runs the server, in `.env`,
and takes a pull and a rebuild to move. That is right for an API key and wrong
for the two settings that trade accuracy against cost and time — those are a
business judgement, they are worth revisiting when a month's spend or a day's
blank columns suggest it, and the person making that call should not need a
terminal.

**Precedence: a value set here beats `.env`, which beats the code default.**
That inverts the rule written in CLAUDE.md for these two keys alone, so the
API reports `source` for each lever and the screen says where the live value
came from. A lever that silently lost to a `.env` line would be worse than no
lever at all.

Stored in `app_settings`, the same key/value table the notification settings
use, so this needs no migration.
"""
from __future__ import annotations

import logging
import threading
import time

from app.config import settings
from app.db import db

log = logging.getLogger("usage.tuning")

PREFIX = "tuning_"

# Re-read at most this often. Long enough that a batch of forty tickets is not
# forty round trips to Supabase, short enough that nobody wonders whether the
# save worked. A write clears it immediately, so the person who changed it
# never waits at all.
_TTL = 20.0
_lock = threading.Lock()
_cache: dict[str, tuple[str | None, float]] = {}


def _raw(key: str) -> str | None:
    """The stored override for `key`, or None. Never raises."""
    with _lock:
        hit = _cache.get(key)
        if hit and (time.monotonic() - hit[1]) < _TTL:
            return hit[0]
    try:
        value = db.get_app_setting(PREFIX + key)
    except Exception as e:      # pragma: no cover - a datastore blip
        # A tuning lookup must never be what stops a batch; fall back to the
        # configured value, which is what ran before this module existed.
        log.warning("could not read the %s setting (%s); using the server's", key, e)
        return None
    with _lock:
        _cache[key] = (value, time.monotonic())
    return value


def forget() -> None:
    with _lock:
        _cache.clear()


# ---------------------------------------------------------------------------
# The levers
# ---------------------------------------------------------------------------
def vision_max_edge() -> int:
    """Long edge, in pixels, of the picture the AI reader is sent."""
    raw = _raw("vision_max_edge")
    if raw:
        try:
            n = int(float(raw))
            if MIN_EDGE <= n <= MAX_EDGE:
                return n
            log.warning("stored vision_max_edge %s is out of range; ignoring", raw)
        except (TypeError, ValueError):
            log.warning("stored vision_max_edge %r is not a number; ignoring", raw)
    return int(settings.vision_max_edge)


def barcode_extra_scales() -> str:
    """Comma-separated extra scales the barcode pass pools, or "" for none."""
    raw = _raw("barcode_extra_scales")
    return raw if raw is not None else str(settings.barcode_extra_scales or "")


MIN_EDGE, MAX_EDGE = 1200, 3600
DEFAULT_SECOND_PASS = "0.6"


# ---------------------------------------------------------------------------
# What each choice costs, so the screen can say it rather than imply it
# ---------------------------------------------------------------------------
def small_print_px(edge: int) -> float:
    """Glyph height a REF line arrives at, for a letter-shaped ticket.

    A REF line on a Maxx label is about 2.2mm on an 11-inch page. Reliable OCR
    wants 12-20px; 1600 gave 12.6 and a real ticket came back with a character
    dropped from its REF.
    """
    return edge / 11.0 * 0.0866


def usd_per_1000(edge: int) -> float | None:
    """Input cost of the ticket image, per thousand tickets, on the live reader.

    Tokens scale with area (~750 px per token). None where the configured model
    has no published price — the same rule the spend panel follows, because a
    confident zero is worse than an honest gap.
    """
    from app.pipeline import vision

    cfg, _ = vision.vision_configuration()
    model = (cfg or {}).get("model") or ""
    price = vision.MODEL_PRICES.get(model)
    if not price:
        return None
    tokens = (edge * edge * 0.75) / 750.0
    return tokens / 1e6 * price[0] * 1000


def state() -> dict:
    """Every lever: live value, where it came from, and what it costs."""
    edge = vision_max_edge()
    scales = barcode_extra_scales()
    return {
        "vision_max_edge": {
            "value": edge,
            "source": "panel" if _raw("vision_max_edge") else "server",
            "server_value": int(settings.vision_max_edge),
            "min": MIN_EDGE, "max": MAX_EDGE, "step": 200,
            "small_print_px": round(small_print_px(edge), 1),
            "usd_per_1000": (None if usd_per_1000(edge) is None
                             else round(usd_per_1000(edge), 2)),
        },
        "second_barcode_pass": {
            "value": bool(scales.strip()),
            "source": "panel" if _raw("barcode_extra_scales") is not None else "server",
            "server_value": bool(str(settings.barcode_extra_scales or "").strip()),
            "seconds_per_ticket": 12,
        },
    }


def save(vision_edge: int | None = None,
         second_barcode_pass: bool | None = None) -> dict:
    """Store the levers. Returns the new state. Raises ValueError on a bad value."""
    if vision_edge is not None:
        n = int(vision_edge)
        if not MIN_EDGE <= n <= MAX_EDGE:
            raise ValueError(
                f"The picture size must be between {MIN_EDGE} and {MAX_EDGE} "
                f"pixels. Below that the small print on a label stops being "
                f"readable; above it the cost climbs with no measured gain."
            )
        db.set_app_setting(PREFIX + "vision_max_edge", str(n))
    if second_barcode_pass is not None:
        db.set_app_setting(PREFIX + "barcode_extra_scales",
                           DEFAULT_SECOND_PASS if second_barcode_pass else "")
    forget()
    return state()
