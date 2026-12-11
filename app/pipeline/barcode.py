"""Barcode decode + GS1 parse. Deterministic, primary source for device fields.

Maxx device labels carry a GS1 DataMatrix (FDA UDI) and usually a linear barcode.
We decode with pylibdmtx (DataMatrix) and pyzbar (linear/QR), then parse the GS1
Application Identifiers with biip (don't hand-roll FNC1/GS handling).

Every heavy import is guarded so the module imports cleanly where the native libs
aren't installed; decoding then simply yields nothing and the vision fallback
covers the labels.
"""
from __future__ import annotations

try:
    from pylibdmtx import pylibdmtx

    _HAS_DMTX = True
except Exception:  # pragma: no cover
    pylibdmtx = None  # type: ignore
    _HAS_DMTX = False

try:
    from pyzbar import pyzbar

    _HAS_ZBAR = True
except Exception:  # pragma: no cover
    pyzbar = None  # type: ignore
    _HAS_ZBAR = False

try:
    from biip import ParseError
    from biip.gs1_messages import GS1Message

    _HAS_BIIP = True
except Exception:  # pragma: no cover
    GS1Message = None  # type: ignore
    ParseError = Exception  # type: ignore
    _HAS_BIIP = False


import calendar

from app.config import settings


def available() -> bool:
    return (_HAS_DMTX or _HAS_ZBAR) and _HAS_BIIP


def gtin_check_digit_ok(gtin14: str | None) -> bool:
    """Validate a GTIN-14 mod-10 check digit (FIELD_GUIDE §4)."""
    if not (gtin14 and gtin14.isdigit() and len(gtin14) == 14):
        return False
    body = [int(c) for c in gtin14[:13]]
    check = int(gtin14[13])
    s = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - s % 10) % 10 == check


def _yymmdd(s: str) -> str | None:
    """GS1 YYMMDD -> 'YYYY-MM-DD'. DD=00 means end of month (GS1 convention)."""
    if not (s and s.isdigit() and len(s) == 6):
        return None
    yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:6])
    if not 1 <= mm <= 12:
        return None
    year = 2000 + yy
    if dd == 0:
        dd = calendar.monthrange(year, mm)[1]
    if not 1 <= dd <= 31:
        return None
    return f"{year:04d}-{mm:02d}-{dd:02d}"


def _parse_maxx_gs1(raw: str) -> dict | None:
    """Parse a separator-free Maxx GS1 DataMatrix payload.

    The Maxx labels encode the UDI without FNC1/GS separators, so biip cannot
    delimit the variable-length AIs. The grammar is fixed, though:
        (01)<14> (10)<lot> [(11)<YYMMDD>] [(17)<YYMMDD>] (240)<ref>
    We anchor on the fixed-width pieces: a 14-digit GTIN at the front, the date
    AIs peeled from the right, the (240) REF as the trailing alphanumeric AI, and
    whatever remains between is the (10) lot.
    """
    s = (raw or "").strip()
    if not (s.startswith("01") and len(s) >= 16 and s[2:16].isdigit()):
        return None
    gtin = s[2:16]
    if not gtin_check_digit_ok(gtin):
        return None
    rest = s[16:]

    # (240) REF is the trailing AI; its value carries letters (e.g. MO-MSFC-56/MH).
    ref = None
    idx = rest.rfind("240")
    if idx != -1:
        cand = rest[idx + 3:]
        if cand and any(c.isalpha() for c in cand):
            ref, rest = cand, rest[:idx]

    # Peel the date AIs from the right: (17) expiry, then (11) mfg.
    expiry = mfg = None
    if len(rest) >= 8 and rest[-8:-6] == "17" and rest[-6:].isdigit():
        d = _yymmdd(rest[-6:])
        if d:
            expiry, rest = d, rest[:-8]
    if len(rest) >= 8 and rest[-8:-6] == "11" and rest[-6:].isdigit():
        d = _yymmdd(rest[-6:])
        if d:
            mfg, rest = d, rest[:-8]

    # Whatever is left must be the (10) lot AI. If it isn't a clean "10"-prefixed
    # remainder this payload isn't the separator-free Maxx grammar — bail and let
    # biip try (it handles properly FNC1-separated GS1 in any AI order).
    if not rest.startswith("10"):
        return None
    lot = rest[2:] or None

    fields = {
        "gtin": gtin,
        "lot": lot,
        "expiry": expiry,
        "mfg": mfg,
        "serial": None,
        "ref": ref,
        "raw": raw,
        "decoded": bool(gtin or lot),
    }
    return fields


# Decoder settings to fall back through when the first pass finds nothing.
_SHRINK_LADDER = (1, 2, 3)


def _raw_payloads(crop) -> list[str]:
    """Return all decoded raw strings from an image region.

    DataMatrix decode time scales with pixel count, so full-resolution phone
    photos (~24 MP) need an internal ``shrink`` and a longer timeout or nothing
    decodes in time. Pick both from the image size; small synthetic crops stay
    at full resolution.
    """
    out: list[str] = []
    if crop is None:
        return out
    if _HAS_DMTX:
        shape = getattr(crop, "shape", None)
        px = (shape[0] * shape[1]) if shape else 0
        if px > 4_000_000:
            shrink, timeout = 2, 12000
        else:
            shrink, timeout = 1, 3000
        try:
            for r in pylibdmtx.decode(crop, timeout=timeout, shrink=shrink, max_count=40):
                out.append(r.data.decode("utf-8", "replace"))
        except Exception:
            pass
        # Nothing at the size-appropriate setting? Try the others before giving
        # up. `shrink` changes how many pixels the decoder sees per module, and
        # measuring a real distributor form showed codes on ONE page decoding at
        # different settings and at none in common — so a single pass is a coin
        # toss on an awkward scan. Only on a miss, because these passes are the
        # expensive ones and a page that already decoded does not need them.
        if not out:
            for alt in (s for s in _SHRINK_LADDER if s != shrink):
                try:
                    for r in pylibdmtx.decode(crop, timeout=timeout, shrink=alt,
                                              max_count=40):
                        out.append(r.data.decode("utf-8", "replace"))
                except Exception:
                    pass
                if out:
                    break
    if _HAS_ZBAR:
        try:
            for r in pyzbar.decode(crop):
                out.append(r.data.decode("utf-8", "replace"))
        except Exception:
            pass
    return out


def _parse_gs1(raw: str) -> dict:
    """Parse a GS1 element string into our device-field dict."""
    fields: dict = {
        "gtin": None,
        "lot": None,
        "expiry": None,
        "mfg": None,
        "serial": None,
        "ref": None,
        "raw": raw,
        "decoded": False,
    }
    if not raw:
        return fields

    # Maxx DataMatrix payloads carry no FNC1/GS separators, which makes biip's
    # variable-length parse a greedy guess. For those the structured parser is
    # authoritative; biip is only trusted when real separators are present.
    has_sep = "\x1d" in raw or "\x1e" in raw
    if not has_sep:
        alt = _parse_maxx_gs1(raw)
        if alt and alt["decoded"]:
            return alt

    if _HAS_BIIP:
        try:
            msg = GS1Message.parse(raw)
        except Exception:
            msg = None
        if msg is not None:
            for e in msg.element_strings:
                ai = e.ai.ai
                if ai == "01" and e.gtin is not None:
                    fields["gtin"] = e.gtin.value
                elif ai == "10":
                    fields["lot"] = e.value
                elif ai == "17" and e.date is not None:
                    fields["expiry"] = e.date.isoformat()
                elif ai == "11" and e.date is not None:
                    fields["mfg"] = e.date.isoformat()
                elif ai == "21":
                    fields["serial"] = e.value
                elif ai == "240":
                    fields["ref"] = e.value
            fields["decoded"] = any(
                fields[k] for k in ("gtin", "lot", "expiry", "mfg", "serial")
            )

    # Maxx labels encode the UDI without separators, so biip usually fails or
    # comes back without the (240) REF. Fall back to the structured parser and
    # fill anything still missing (it validates the GTIN check digit too).
    if not fields["decoded"] or fields["ref"] is None:
        alt = _parse_maxx_gs1(raw)
        if alt:
            for k in ("gtin", "lot", "expiry", "mfg", "serial", "ref"):
                if fields.get(k) is None and alt.get(k) is not None:
                    fields[k] = alt[k]
            fields["decoded"] = fields["decoded"] or alt["decoded"]
    return fields


def decode_labels(label_crops: list) -> list[dict]:
    """Per label: decode DataMatrix/linear, parse GS1 via biip.

    -> list of {gtin, lot, expiry, mfg, serial, raw, decoded}
    One entry per crop (decoded=False when nothing readable), so callers can
    line up crops with the label grid and send only the failures to vision.
    """
    results: list[dict] = []
    for crop in label_crops:
        payloads = _raw_payloads(crop)
        best = {
            "gtin": None,
            "lot": None,
            "expiry": None,
            "mfg": None,
            "serial": None,
            "ref": None,
            "raw": None,
            "decoded": False,
        }
        for raw in payloads:
            parsed = _parse_gs1(raw)
            # Prefer a GS1-parsed payload over a bare linear code.
            if parsed["decoded"]:
                best = parsed
                break
            if best["raw"] is None:
                best = parsed
        results.append(best)
    return results


def _extra_scales() -> list[float]:
    """The extra scales in force: the panel, else `.env`, else the default."""
    try:
        from app import tuning

        raw = tuning.barcode_extra_scales()
    except Exception:          # pragma: no cover - datastore blip, import cycle
        raw = getattr(settings, "barcode_extra_scales", "") or ""
    raw = raw or ""
    out = []
    for part in raw.split(","):
        try:
            f = float(part.strip())
        except ValueError:
            continue
        if 0.1 <= f <= 4.0 and abs(f - 1.0) > 0.01:
            out.append(f)
    return out


def _pooled_payloads(img) -> list[str]:
    """Decode the image, then decode it again at other scales and pool.

    Which codes a pass finds is close to a coin toss, and the toss is decided
    by how the module grid happens to land on the pixel grid. Measured on five
    real tickets: one pass found 17 codes, the same pass plus one at 0.6x found
    21. The sizes that win are not predictable per file — 2400px was best for
    one and worst for another — so there is no single "right" resolution to
    render at, which is why this pools instead of choosing.

    Rescaling the image we already have is as good as rendering again (measured
    identical), and rendering was never the expensive part: the cost is the
    decode pass, about 12s on a ticket-sized page.
    """
    seen = list(_raw_payloads(img))
    scales = _extra_scales()
    if not scales or img is None:
        return seen
    import cv2

    h, w = img.shape[:2]
    for f in scales:
        nw, nh = max(1, int(w * f)), max(1, int(h * f))
        resized = cv2.resize(img, (nw, nh),
                             interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
        for raw in _raw_payloads(resized):
            if raw not in seen:
                seen.append(raw)
        del resized
    return seen


def decode_region(grid_img) -> list[dict]:
    """Decode every barcode found anywhere in a grid region (no pre-segmentation).

    pyzbar/pylibdmtx return all symbols in the image, so each physical device
    label that carries a readable barcode yields one entry. Deduplicates on raw
    payload. Returns [] when nothing is readable.
    """
    payloads = _pooled_payloads(grid_img)
    seen: set[str] = set()
    results: list[dict] = []
    for raw in payloads:
        if raw in seen:
            continue
        seen.add(raw)
        results.append(_parse_gs1(raw))

    from app.pipeline import tracer
    decoded_count = sum(1 for r in results if r.get("decoded"))
    tracer.record(
        "barcode_decode",
        "GS1 / DataMatrix barcode decode",
        "ok" if decoded_count > 0 else ("warn" if results else "skip"),
        f"{len(results)} barcode(s) found, {decoded_count} decoded with GS1 data",
        {"barcodes": [
            {k: r.get(k) for k in ("raw", "decoded", "gtin", "lot", "expiry", "mfg", "ref")}
            for r in results
        ]},
    )
    return results


def merge_labels(*label_lists: list[dict]) -> list[dict]:
    """Union several decode passes, keeping the first sighting of each label.

    Two passes over one page disagree more than you would expect. Measured on
    real files: the ticket's fixed grid crop found three of four codes on a Maxx
    ticket while a whole-page pass found all four, and on a distributor's own
    form the crop found two that the whole page missed and vice versa. Neither
    region wins, so both run and the results are pooled.

    Identity is (GTIN, lot) — the same physical label decoded twice, once per
    pass, must not become two lines. Falls back to the raw payload for anything
    that carried no GS1 data.
    """
    out: list[dict] = []
    seen: set = set()
    for labels in label_lists:
        for lbl in labels or []:
            key = (lbl.get("gtin"), lbl.get("lot")) if lbl.get("gtin") or lbl.get("lot") \
                else ("raw", lbl.get("raw"))
            if key in seen:
                continue
            seen.add(key)
            out.append(lbl)
    return out


def drop_junk_labels(labels: list[dict]) -> list[dict]:
    """Drop non-product barcodes (e.g. a patient wristband's linear code).

    A payload that carries no GS1 device data (no GTIN/LOT/REF, decoded=False)
    contributes nothing to a line and — worse — occupies a slot in the label
    list, shifting the pairing with the vision-read lines. The raw payloads
    remain visible in the decode trace recorded by decode_region.
    """
    kept = [l for l in labels
            if l.get("decoded") or l.get("gtin") or l.get("ref") or l.get("lot")]
    dropped = [l.get("raw") for l in labels if l not in kept]
    if dropped:
        from app.pipeline import tracer
        tracer.record(
            "barcode_filter",
            "Non-product barcode filter",
            "warn",
            f"Dropped {len(dropped)} non-product barcode(s) (no GS1 device data)",
            {"dropped": dropped},
        )
    return kept


def decode_single(raw_payload: str) -> dict:
    """Parse one already-decoded raw GS1 string (used in tests/tooling)."""
    return _parse_gs1(raw_payload)
