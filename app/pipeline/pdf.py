"""PDF intake: render each page of an uploaded PDF to an image.

Field operators upload usage tickets as PDFs as well as photos, and a multi-page
PDF carries one ticket per page (different surgeries). We rasterize each page to
a JPEG so it flows through the exact same per-image pipeline as a phone photo
(redact -> store -> decode -> vision).

pypdfium2 ships a self-contained wheel (bundled PDFium, no system/apt deps), so
the import is guarded like barcode.py/preprocess.py — if it's unavailable the
caller degrades gracefully (a PDF simply yields no pages and is reported as a
per-file error rather than crashing the upload).
"""
from __future__ import annotations

import io
import logging
import threading

from app import memlog

try:
    import pypdfium2 as pdfium

    _HAS_PDFIUM = True
except Exception:  # pragma: no cover - exercised only where the lib is absent
    pdfium = None  # type: ignore
    _HAS_PDFIUM = False

log = logging.getLogger("pipeline.pdf")

# Guard against a mistakenly-huge PDF turning into hundreds of tickets + vision
# calls. Real tickets are a handful of pages.
MAX_PAGES = 50

# 400 DPI, raised from 200 after measuring it. On a real ticket, 200 decoded
# three of four DataMatrix codes and 400 decoded all four: the fourth simply had
# too few pixels per module to be readable, and no amount of post-processing
# recovers detail that was never rendered.
#
# The cost of rendering large is now paid only where it helps. Barcodes get the
# full-resolution page; the vision model gets a copy capped by
# preprocess.for_vision, because every provider downsamples a big image anyway.
DEFAULT_DPI = 400


def available() -> bool:
    return _HAS_PDFIUM


def is_pdf(data: bytes) -> bool:
    """True if the bytes are a PDF (magic header). We key off content, not the
    upload's declared content-type, which renamed/dragged files get wrong."""
    return bool(data) and data[:5] == b"%PDF-"


def page_count(data: bytes) -> int:
    """How many pages, or 0 when these bytes are not a PDF at all.

    Routed through `_open` so an unreadable file raises `PdfUnreadable` with a
    reason here too, rather than PDFium's "Data format error" — the Debug
    Console reaches this before it reaches anything else.
    """
    if not (_HAS_PDFIUM and is_pdf(data)):
        return 0
    pdf, n = _open(data)
    try:
        return n
    finally:
        pdf.close()


# The ceiling on one rendered page, in pixels.
#
# `scale = dpi / 72` multiplies whatever page size the PDF DECLARES, and that is
# not a number this app controls — a scanner app can emit a page box of 23 x 30
# inches for an ordinary letter-size ticket. At 400 DPI that is 115 MP, a 462 MB
# bitmap, and ~1.2 GB peak to render ONE page. That is what put uvicorn at 5.3 GB
# and had the kernel kill it mid-upload on a 7.9 GB box with no swap.
#
# 30 MP leaves every normal page untouched, so 2.24.0's barcode win is intact:
#   letter 8.5x11 @ 400 DPI = 15 MP      A4 @ 400 DPI = 15.5 MP
#   legal  8.5x14 @ 400 DPI = 19 MP      A3 @ 400 DPI = 31 MP (clamped ~2%)
# Only a page whose declared size is already unreasonable is scaled back, and
# for those the alternative is not a sharper image — it is a dead server.
MAX_RENDER_PIXELS = 30_000_000

# Rendering is the memory-expensive part of this app, and concurrency multiplies
# it. /images ingests up to four uploads in parallel, so four big PDFs rendering
# at once was four times the peak — measured at 1.9 GB for a single ten-page
# file before this module held pages one at a time. One render at a time costs a
# little wall-clock on a multi-PDF upload and takes the multiplier away.
_RENDER_LOCK = threading.Lock()


# How many pixels a scanned ticket needs on its long edge before barcodes read
# reliably. A letter page at 300-400 DPI is 3300-4400, which is the shape of
# the measurement in 2.24.0: at 200 DPI three of four DataMatrix codes decoded,
# at 400 all four did.
#
# Set low deliberately. Of five real tickets, the two below this line read
# poorly on a single pass (1 and 3 codes) and the three above it read well —
# but pooled decoding (2.34.0) brought all five to 4-5 codes, so a scan under
# this is a suggestion worth making, not a problem worth alarming about.
MIN_SCAN_LONG_EDGE = 2000


def effective_dpi(page, dpi: float = DEFAULT_DPI) -> float:
    """The DPI this page will actually be rendered at, after the pixel cap."""
    return _scale_for(page, dpi, quiet=True) * 72.0


def scan_resolution(page) -> tuple[int, int] | None:
    """The pixel size of the largest image embedded in this page, or None.

    This — not the page box, and not our render DPI — is the whole of what a
    scanned ticket actually contains. A page can declare 30 x 41 inches and
    hold a 2160 x 2908 scan; rendering it larger invents pixels.
    """
    best = None
    try:
        for obj in page.get_objects():
            if getattr(obj, "type", None) != 3:      # FPDF_PAGEOBJ_IMAGE
                continue
            try:
                m = obj.get_metadata()
                w, h = int(m.width), int(m.height)
            except Exception:
                continue
            if best is None or w * h > best[0] * best[1]:
                best = (w, h)
    except Exception:          # pragma: no cover - defensive
        return None
    return best


def quality_warnings(data: bytes, dpi: float = DEFAULT_DPI) -> list[str]:
    """Why this PDF may read poorly, in terms its sender can act on.

    **Rewritten in 2.34.0, because the 2.33.0 version was wrong.** That one
    warned on the declared PAGE SIZE and told people a 30 x 41 inch page had
    been read at 156 DPI instead of 400, implying lost detail. Measuring the
    files showed the opposite: that page holds a 2160 x 2908 scan, so 156 DPI
    over 30 inches already renders MORE pixels than the scan contains. Nothing
    was being lost and re-scanning at letter size would not have helped. An
    oversized page box costs memory, which the render cap handles; it does not
    cost accuracy.

    What does limit a ticket is the resolution of the scan inside it, which is
    the one thing the person holding the scanner can change.
    """
    if not (_HAS_PDFIUM and is_pdf(data)):
        return []
    try:
        pdf, n = _open(data)
    except Exception:
        return []          # an unreadable file is diagnosed elsewhere
    out: list[str] = []
    try:
        for i in range(n):
            page = pdf[i]
            try:
                got = scan_resolution(page)
            finally:
                page.close()
            if got is None:
                continue                   # a vector/text page has no "scan"
            long_edge = max(got)
            if long_edge >= MIN_SCAN_LONG_EDGE:
                continue
            where = f"Page {i + 1} of this PDF" if n > 1 else "This PDF"
            out.append(
                f"{where} holds a {got[0]} x {got[1]} pixel scan. Tickets read "
                f"best from about {MIN_SCAN_LONG_EDGE} pixels on the long edge "
                f"(a letter page scanned at 300-400 DPI), so some barcodes may "
                f"not decode and Lot or Expiry can come back blank. The ticket "
                f"has been processed either way — if these are often blank, "
                f"raising the scanner's resolution is what fixes it."
            )
    finally:
        pdf.close()
    return out


def _scale_for(page, dpi: float, quiet: bool = False) -> float:
    """The render scale for this page, held under MAX_RENDER_PIXELS.

    Capped on the page's own declared size rather than on the DPI, because the
    DPI is ours and the page size is the file's.
    """
    scale = dpi / 72.0
    try:
        w_pt, h_pt = page.get_size()
    except Exception:          # pragma: no cover - defensive
        return scale
    px = (w_pt * scale) * (h_pt * scale)
    if px > MAX_RENDER_PIXELS and px > 0:
        scale *= (MAX_RENDER_PIXELS / px) ** 0.5
        if not quiet:
            log.warning("page declares %.0fx%.0f pt (%.0fx%.0f in); rendering "
                        "at %.0f DPI instead of %.0f to stay under %d MP",
                        w_pt, h_pt, w_pt / 72, h_pt / 72, scale * 72, dpi,
                        MAX_RENDER_PIXELS // 1_000_000)
    return scale


def _render_one(page, scale: float) -> bytes:
    """One page -> JPEG bytes, releasing the native bitmap before returning.

    `page.render()` hands back a PdfBitmap wrapping a buffer PDFium allocated.
    Letting it fall out of scope leaves that buffer to the garbage collector,
    which is how ten pages' worth of them were alive at once. `.convert("RGB")`
    has already copied the pixels, so closing it here is safe.
    """
    bitmap = page.render(scale=scale)
    try:
        pil = bitmap.to_pil().convert("RGB")
    finally:
        try:
            bitmap.close()
        except Exception:      # pragma: no cover - older pypdfium2
            pass
    try:
        buf = io.BytesIO()
        pil.save(buf, format="JPEG", quality=95)
        return buf.getvalue()
    finally:
        pil.close()


class PdfUnreadable(ValueError):
    """PDFium would not open these bytes, said in words a person can act on.

    PDFium's own answer is "Data format error", which is true and useless: it
    means the same thing for a file that was cut off in transit as for one that
    was never a PDF. Five tickets failed with that string and nobody could tell
    from it whether the fault was the sender's, the network's or ours.
    """

    # Already explained; an outer retry loop must not start over. See
    # transient.is_transient().
    retryable = False


def diagnose(data: bytes) -> str:
    """Why these bytes are not a readable PDF.

    The useful discriminator is the END of the file. Every valid PDF closes
    with a `%%EOF` marker, so bytes that start with `%PDF-` and do not end with
    `%%EOF` were cut off somewhere — which is a different problem, with a
    different fix, from a file that is not a PDF at all.
    """
    if not data:
        return "the file is empty (0 bytes)"
    size = f"{len(data):,} bytes"
    if data[:5] != b"%PDF-":
        head = data[:8]
        return (f"this is not a PDF — it is {size} starting with {head!r}. "
                "Check the file opens on the device it came from.")
    # The marker is normally in the last few hundred bytes; allow for trailing
    # whitespace and the odd appended object.
    if b"%%EOF" not in data[-4096:]:
        return (f"the file arrived incomplete — {size}, with no end-of-file "
                "marker. It was cut off before it finished uploading, so the "
                "upload is the thing to retry, not the file.")
    return (f"the file is a PDF ({size}) that could not be opened — it ends "
            "correctly, so it is damaged rather than truncated. Try "
            "re-exporting or re-scanning it.")


def _open(data: bytes):
    """(document, page_count), with the page cap applied."""
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as e:
        # The size and the shape of the failure go to the log whatever the
        # person is told, because "which of my users, which file, how big" is
        # the question the next report raises.
        log.error("could not open a PDF: %s bytes, head=%r tail=%r (%s: %s)",
                  len(data or b""), (data or b"")[:8], (data or b"")[-16:],
                  type(e).__name__, e)
        raise PdfUnreadable(diagnose(data)) from e
    n = len(pdf)
    if n > MAX_PAGES:
        pdf.close()
        raise ValueError(
            f"PDF has {n} pages (max {MAX_PAGES}); split it into smaller files."
        )
    return pdf, n


def iter_page_images(data: bytes, dpi: int = DEFAULT_DPI):
    """Yield each page as JPEG bytes, one at a time.

    The streaming form, and the one callers should use. Holding every page of a
    multi-page PDF at 400 DPI is what put uvicorn at 5.3 GB and had the kernel
    kill it mid-upload: ten pages measured at 1.9 GB peak, and the cap is fifty.
    Yielding lets the caller store each page and drop it before the next one is
    rendered, so the peak is one page rather than all of them.

    Yields nothing if pypdfium2 is unavailable or the bytes don't parse. Raises
    ValueError if the PDF exceeds MAX_PAGES, so the caller can surface a clear
    per-file error instead of fanning out unboundedly.
    """
    if not (_HAS_PDFIUM and is_pdf(data)):
        return
    pdf, n = _open(data)
    try:
        for i in range(n):
            page = pdf[i]
            try:
                with _RENDER_LOCK:
                    jpeg = _render_one(page, _scale_for(page, dpi))
            finally:
                page.close()
            memlog.mark("pdf.page_rendered", page=f"{i + 1}/{n}",
                        jpeg=f"{len(jpeg) / 1e6:.1f}MB")
            yield jpeg
            del jpeg
    finally:
        pdf.close()


def render_page(data: bytes, index: int = 0, dpi: int = DEFAULT_DPI) -> bytes | None:
    """One page, rendered on its own.

    For callers that want a single page — the Debug Console traces page 1 and
    used to render the whole document to get it, paying for forty-nine pages it
    then discarded.
    """
    if not (_HAS_PDFIUM and is_pdf(data)):
        return None
    pdf, n = _open(data)
    try:
        if not 0 <= index < n:
            return None
        page = pdf[index]
        try:
            with _RENDER_LOCK:
                return _render_one(page, _scale_for(page, dpi))
        finally:
            page.close()
    finally:
        pdf.close()


def pdf_to_page_images(data: bytes, dpi: int = DEFAULT_DPI) -> list[bytes]:
    """Every page as JPEG bytes, in one list.

    Kept for callers that genuinely want them all at once. Prefer
    `iter_page_images` — this holds the whole document in memory, which is the
    thing that took the server down.
    """
    return list(iter_page_images(data, dpi))
