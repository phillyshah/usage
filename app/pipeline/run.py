"""Orchestration: ingest one image and run a batch.

Ingest (`ingest_image`) is used by POST /images:
    bytes (in memory) -> preprocess -> detect template -> store -> pending_review

Batch processing (`run_batch`) is used by POST /batches/run and the scheduler:
    for each pending ticket -> load image -> decode barcodes
      -> resolve refs -> vision read -> score + persist -> write workbook

`run_batch` reports how many tickets came back with nothing read. That number
is the difference between a finished batch and a batch that only looks finished:
barcodes decode locally, so a total failure of the vision read still produces a
full-looking spreadsheet with every handwritten field blank.
"""
from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from app import memlog
from app.config import settings
from app.db import db
from app.pipeline import assemble, barcode, preprocess, vision
from app.pipeline import transient
from app.pipeline.template import detect_template, geometry_for
from app.storage import TICKET_IMAGES, get_object, put_object, split_ref

log = logging.getLogger("pipeline.run")


class StorageUnavailable(RuntimeError):
    """The image could not be written to object storage.

    Its own type so the routes can say what happened. A storage timeout used
    to surface as a bare "Internal Server Error", which tells whoever is
    waiting nothing about whether to retry, fix something, or call someone —
    the same reasoning as the 503 in 2.20.0.
    """

    # Raised only after the upload's OWN retry loop has given up, so an outer
    # loop must not start over. Without this the message — which ends
    # "(ReadTimeout)" — matched the text classifier and the whole ingest ran
    # four more times, three uploads apiece.
    retryable = False


class VisionUnavailable(RuntimeError):
    """The AI reader could not be reached, so the batch did not start.

    Deliberately raised rather than swallowed: every ticket in the batch would
    come back with nothing handwritten read, and the tickets stay
    pending_review so a re-run picks them up untouched.
    """


def _is_transient(exc: Exception) -> bool:
    """Retryable? Delegates to the shared rule so the vision call and this
    retry loop can never disagree about what counts as transient."""
    return transient.is_transient(exc)


def ingest_image(data: bytes, filename: str, batch_id: str,
                 notes: list[str] | None = None) -> dict:
    """Store one ticket image. Returns {ticket_id, status}.

    There used to be a patient-sticker mask here, and a gate that sent a ticket
    to the manual queue whenever the mask could not be proven to have landed.
    Both are gone: storage is HIPAA-compliant, so masking was not buying the
    protection it cost. What it cost was real — the band was positioned by fixed
    fractional coordinates, so on a differently-framed photo it clipped the
    Surgery Date and the Surgeon out of the header, and a ticket that failed the
    gate produced zero rows in the deliverable while still appearing complete.
    """
    # Capped before anything else touches it. What gets stored here is what
    # every later batch run decodes, three at a time — so an image that is too
    # big to work on is a problem that comes back on every run, not once.
    memlog.reset()
    memlog.mark("ingest.start", file=filename, bytes=len(data))
    img = preprocess.decode_image(data, max_px=preprocess.MAX_IMAGE_PIXELS)
    memlog.mark("ingest.decoded",
                px=f"{(img.shape[0] * img.shape[1]) / 1e6:.0f}MP" if img is not None else "none")
    template = detect_template(img, filename)

    # Encode before persisting anything, so a ticket never points at bytes we
    # could not write. A re-encode also normalises whatever the phone produced
    # into the one format the rest of the pipeline expects.
    stored_bytes = preprocess.encode_image(img, ".jpg") if img is not None else b""
    if not stored_bytes:
        ticket = db.create_ticket({
            "batch_id": batch_id,
            "source_image_path": None,
            "source_filename": filename or None,
            "entity": template if template != "Unknown" else None,
            "status": "manual_queue",
            "flags": ["Could not read this image — manual review required"],
        })
        log.info("ticket %s routed to manual_queue (undecodable, %s)",
                 ticket["ticket_id"], filename)
        return {"ticket_id": ticket["ticket_id"], "status": "manual_queue"}

    # The image goes up BEFORE the ticket row exists, under its own id.
    #
    # It used to be the other way round, and a storage timeout then left a
    # half-made ticket behind — one per attempt, because the caller retries
    # this whole function. Nothing derives the image path from the ticket id;
    # everything reads source_image_path. So the upload is the thing that can
    # fail, it fails on its own, and a failure leaves no row at all.
    #
    # Its own bounded retry, because the caller's budget covers the whole
    # ingest and this is the part that actually hangs.
    image_name = f"{uuid.uuid4()}.jpg"
    try:
        ref = transient.retry(put_object, TICKET_IMAGES, image_name,
                              stored_bytes, "image/jpeg",
                              attempts=3, label=f"store {filename or image_name}",
                              max_seconds=settings.storage_retry_seconds)
    except Exception as e:
        log.error("could not store the image for %s: %s", filename, e)
        raise StorageUnavailable(
            "The image could not be saved to storage — Supabase did not "
            f"respond in time. Nothing was lost; try again. ({type(e).__name__})"
        ) from e

    ticket = db.create_ticket({
        "batch_id": batch_id,
        "entity": template,
        "source_filename": filename or None,
        "source_image_path": ref,
        "status": "pending_review",
        # Quality notes travel with the ticket, not just with the upload card.
        # The card is gone by the time somebody is filling in a blank Lot
        # column and wondering why; the Notes column is in front of them then.
        "flags": list(notes or []),
    })
    memlog.mark("ingest.stored", ticket=ticket["ticket_id"])
    return {"ticket_id": ticket["ticket_id"], "status": "pending_review"}


def _grid_crop(img, template: str):
    """Crop the label-grid region for a template; whole image if unknown geom."""
    if img is None:
        return None
    geom = geometry_for(template)
    if geom is None:
        return img
    h, w = img.shape[:2]
    x, y, gw, gh = geom.grid_region.to_pixels(w, h)
    return img[max(0, y): y + gh, max(0, x): x + gw]


def process_ticket(ticket: dict) -> dict:
    """Run extraction for a single pending ticket and persist the result."""
    ticket_id = ticket["ticket_id"]
    memlog.reset()
    memlog.mark("process.start", ticket=ticket_id)
    img = None
    image_bytes = b""
    ref = ticket.get("source_image_path")
    if ref:
        try:
            bucket, path = split_ref(ref)
            image_bytes = get_object(bucket, path)
            # Capped on the way IN as well as on the way out. Tickets stored
            # before 2.29.0 can be 115 MP, and three of those through the
            # barcode pass measured 2.1 GB — on a batch that retries them every
            # run, because a batch killed by the kernel leaves them pending.
            img = preprocess.decode_image(image_bytes,
                                          max_px=preprocess.MAX_IMAGE_PIXELS)
            memlog.mark("process.image_loaded", ticket=ticket_id,
                        stored=f"{len(image_bytes) / 1e6:.1f}MB",
                        px=f"{(img.shape[0] * img.shape[1]) / 1e6:.0f}MP"
                        if img is not None else "none")
        except Exception as e:  # pragma: no cover
            log.warning("could not load the image for %s: %s", ticket_id, e)

    template = ticket.get("entity") or "Maxx Orthopedics"

    # Deterministic first: decode device labels from the grid region. Junk
    # payloads (e.g. a patient wristband barcode) are filtered out before the
    # vision merge so they can't occupy a line slot or shift the pairing.
    # Two passes, pooled. The grid crop is tuned to the Maxx ticket and a
    # distributor's own form puts its stickers somewhere else entirely — but the
    # crop is not simply worse: cropping raises the effective resolution of what
    # the decoder sees, so on a big page it finds codes a whole-page pass misses,
    # and on a differently-laid-out form it misses codes the whole page finds.
    # Measured on real files, neither region dominates, so both run.
    labels = []
    if img is not None:
        grid = _grid_crop(img, template)
        labels = barcode.drop_junk_labels(barcode.merge_labels(
            barcode.decode_region(grid) if grid is not None else [],
            barcode.decode_region(img),
        ))

    # The vision read: header, prices, qty, totals. One call per ticket.
    #
    # A capped copy, not the stored bytes. Barcodes above got the image at full
    # resolution because they need every pixel; every vision provider
    # downsamples a large image server-side before looking at it, so sending
    # the full page buys no accuracy and costs upload time and tokens.
    memlog.mark("process.barcodes_done", ticket=ticket_id, labels=len(labels))
    vision_bytes = preprocess.for_vision(img) if img is not None else image_bytes
    memlog.mark("process.vision_image_ready", ticket=ticket_id,
                sending=f"{len(vision_bytes) / 1e6:.1f}MB")
    vresult = vision.extract_handwritten(vision_bytes)
    memlog.mark("process.vision_done", ticket=ticket_id)

    # If vision returned more priced lines than decoded labels, pad with empty
    # label dicts so vision-only lines still appear (barcode failed on those).
    vlines = vresult.get("lines", []) if vresult else []
    while len(labels) < len(vlines):
        labels.append({"gtin": None, "lot": None, "expiry": None, "mfg": None, "serial": None, "raw": None, "decoded": False, "ref": None})

    summary = assemble.assemble_and_persist(ticket, vresult, labels)

    # A second, stronger read — but only for tickets the first one left with a
    # real gap. Escalating everything would cost more than never having
    # switched provider; escalating nothing leaves the cheap model's misses in
    # the deliverable. Cost therefore tracks the failure rate, not the volume.
    #
    # Deliberately AFTER assembly, not before: the suggestion layer fills a
    # good number of blanks on its own (a learned price, the hospital from the
    # surgeon record, a figure the grand total determines). Escalating before
    # it ran would pay Claude to re-read tickets that were about to fix
    # themselves.
    gaps = _unresolved_fields(summary["ticket_id"])
    if gaps:
        ladder, why = vision.escalation_ladder()
        if not ladder:
            log.info("ticket %s has gaps in %s but escalation is unavailable: %s",
                     ticket_id, sorted(gaps), why)
        # The rungs in order, each one paid for ONLY if the one before it left a
        # cell still empty. Sonnet costs half what Opus does and reads most of
        # what the open-weight model missed; Opus is then asked about the
        # smallest set of cells anyone has reason to ask Opus about.
        read, notes = vresult, []
        for rung in ladder:
            if not gaps:
                break
            log.info("ticket %s: re-reading with %s because %s came back empty",
                     ticket_id, rung["model"], sorted(gaps))
            # Only the cells that are still red. The rung still sees the
            # whole page — it just stops writing out, and deliberating over,
            # the cells the reads before it already filled. Output is the
            # majority of what a rung costs.
            second = vision.extract_handwritten(vision_bytes, escalate=rung,
                                                fields=gaps)
            if second.get("error"):
                # The rung failed, not the ticket. Carry on down the ladder:
                # the next reader is a different model on a different request,
                # and the read standing so far is untouched.
                log.warning("second read by %s failed for %s: %s",
                            rung["model"], ticket_id, second["error"])
                notes.append(f"Re-read by {rung['model']} failed: {second['error']}")
                continue
            read = vision.merge_reads(read, second)
            summary = assemble.assemble_and_persist(ticket, read, labels)
            asked, gaps = gaps, _unresolved_fields(summary["ticket_id"])
            filled = asked - gaps
            notes.append(
                f"Re-read by {rung['model']} because "
                f"{', '.join(sorted(asked))} came back empty"
                + (f"; filled {', '.join(sorted(filled))}" if filled else "")
                + (f"; {', '.join(sorted(gaps))} still empty" if gaps
                   else " — it filled them in"))
            summary["escalated_to"] = rung["model"]
        if notes:
            db.update_ticket(ticket_id,
                             {"flags": (summary.get("flags") or []) + notes})
    return summary


def _unresolved_fields(ticket_id: str) -> set[str]:
    """Which cells worth paying for came back with nothing to suggest.

    Red, not amber: amber means the tool has a candidate and a human confirms
    it, which is already cheap. Red means nobody has anything, and that is the
    only state a second reader can improve on.
    """
    wanted = vision.escalate_fields()
    if not wanted:
        return set()
    cmap = assemble.confidence_map_for_ticket(ticket_id)
    out = {f for f, c in (cmap.get("header") or {}).items()
           if f in wanted and c == "low"}
    for per_line in (cmap.get("lines") or {}).values():
        out |= {f for f, c in (per_line or {}).items()
                if f in wanted and c == "low"}
    return out


def _safe_process(ticket: dict, attempts: int = 4) -> dict:
    """Process one ticket, retrying transient connection failures.

    The shared Supabase HTTP/2 client throws ConnectionTerminated (GOAWAY) when
    several tickets run at once; re-processing is idempotent (assemble clears the
    ticket's prior rows first), so a retry cleanly replaces any partial write.
    A non-transient error (or the final attempt) flags the ticket and returns.

    Returns the ticket summary so run_batch can report how the batch actually
    went — in particular how many tickets came back with nothing read.
    """
    try:
        return transient.retry(process_ticket, ticket, attempts=attempts,
                               label=str(ticket.get("ticket_id")))
    except Exception as e:  # pragma: no cover - network-timing dependent
        log.exception("failed to process ticket %s: %s", ticket.get("ticket_id"), e)
        db.update_ticket(ticket["ticket_id"], {"flags": [f"Processing error: {e}"]})
        return {"ticket_id": ticket.get("ticket_id"), "vision_error": str(e)}


def run_batch(batch_id: str | None = None) -> dict:
    """Process all pending tickets (optionally just one batch) and write the sheet."""
    from app.sheets.write import write_review_workbook
    from app.storage import OUTPUT_SHEETS

    # Preflight. A batch that cannot read anything should not consume the
    # tickets and hand back a barcode-only spreadsheet that looks finished: one
    # small call answers in seconds, where nine tickets answered in minutes and
    # left every one of them marked processed. Skipped in OFFLINE_MODE, where
    # the deterministic path is the whole point.
    if settings.has_vision:
        probe = vision.check_connection()
        if not probe["ok"]:
            log.error("batch aborted — the AI reader is unreachable: %s", probe["error"])
            raise VisionUnavailable(probe["error"] or "the AI reader is unreachable")

    pending = db.pending_tickets(batch_id)
    if not pending and batch_id:
        # Re-run on an already-processed batch: include its tickets for the sheet.
        pending = []

    # Process tickets concurrently: each ticket's work is barcode decode (native,
    # releases the GIL), one vision API call (network), and bulk DB writes
    # (network) — all I/O-bound, so threads overlap the latency. Capped to keep
    # the vision API within sane concurrency.
    vision_failures = 0
    if pending:
        # Cap concurrency low: the work shares one Supabase HTTP/2 client, and too
        # many simultaneous tickets trigger GOAWAY/ConnectionTerminated. Retries
        # cover the residual; bulk writes keep each ticket cheap regardless.
        memlog.reset()
        memlog.mark("batch.start", tickets=len(pending))
        with ThreadPoolExecutor(max_workers=min(3, len(pending))) as ex:
            summaries = list(ex.map(_safe_process, pending))
        memlog.mark("batch.tickets_done", tickets=len(pending))
        vision_failures = sum(1 for r in summaries if (r or {}).get("vision_error"))
        if vision_failures:
            log.error("%d of %d tickets came back with nothing read",
                      vision_failures, len(pending))

    # Determine the batch to render.
    if batch_id is None:
        batch = db.create_batch()
        batch_id = batch["id"]
        # attach freshly-processed tickets that have no batch to this batch
        for t in pending:
            if not t.get("batch_id"):
                db.update_ticket(t["ticket_id"], {"batch_id": batch_id})

    tickets = db.tickets_for_batch(batch_id)
    # Build the workbook from persisted rows.
    workbook_bytes = write_review_workbook(batch_id)
    memlog.mark("batch.workbook_built",
                size=f"{len(workbook_bytes) / 1e6:.1f}MB", tickets=len(tickets))
    sheet_path = put_object(
        OUTPUT_SHEETS,
        f"{batch_id}.xlsx",
        workbook_bytes,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    db.update_batch(batch_id, {"output_sheet_path": sheet_path, "ticket_count": len(tickets)})
    return {"batch_id": batch_id, "sheet_path": sheet_path,
            "ticket_count": len(tickets), "vision_failures": vision_failures}
