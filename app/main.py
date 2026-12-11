"""FastAPI app + routes.

Implements the API contract from DEVELOPER_HANDOFF §5 and serves the friendly
web UI (app/static) at the root. All routes are server-side; in production
Traefik terminates TLS in front.
"""
from __future__ import annotations

import json
import io
import logging
import traceback
from asyncio import gather, get_event_loop
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import db
from app.jobs import shutdown_scheduler, start_scheduler
from app.metrics import auto_resolve_by_week
from app.pipeline import transient
from app.pipeline.pdf import PdfUnreadable
from app.pipeline.run import (StorageUnavailable, ingest_image,
                              process_ticket, run_batch)
from app.storage import OUTPUT_SHEETS, get_object, split_ref
from app.supabase_key import WRONG_KEY_HELP, detect_key_role
from app.version import CHANGELOG, VERSION

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("main")

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm-start the product/surgeon masters from the repo-bundled CSVs if the
    # datastore has none yet. Operators re-upload fresh copies via /reference/masters.
    try:
        if not db.has_masters():
            from app.learning.ingest_reference import load_bundled_masters

            summary = load_bundled_masters()
            log.info("Seeded reference masters: %s", summary)
    except Exception as exc:  # pragma: no cover - never block startup on seeding
        log.warning("Reference masters seed skipped: %s", exc)

    # Surface schema drift (a migration in db/ that was never applied) at startup
    # so it is obvious in the logs instead of 500-ing the first live request.
    try:
        problems = db.schema_check()
        if problems:
            for p in problems:
                log.error("SCHEMA DRIFT: %s.%s missing — run %s in Supabase",
                          p["table"], p["column"], p["migration"])
    except Exception as exc:  # pragma: no cover - never block startup on the probe
        log.warning("Schema check skipped: %s", exc)

    # Seed the learning-integrity high-water marks once at startup so a baseline
    # exists right after a deploy (before the nightly snapshot job first runs).
    try:
        from app.metrics import bump_learning_watermarks

        bump_learning_watermarks()
    except Exception as exc:  # pragma: no cover - never block startup on the safeguard
        log.warning("Learning watermark seed skipped: %s", exc)

    # Start the scheduler only with a real datastore (skip in offline dev).
    if not db.offline:
        start_scheduler()
    else:
        log.info("OFFLINE_MODE: scheduler not started, using local JSON store")
    yield
    shutdown_scheduler()


_executor = ThreadPoolExecutor(max_workers=4)

app = FastAPI(title="Usage — Label Extraction", version=VERSION, lifespan=lifespan)


@app.middleware("http")
async def _no_cache_static(request, call_next):
    """Tell the browser to revalidate the UI shell + assets on every load.
    Combined with Starlette's ETags this means a redeploy is picked up
    immediately (no stale cached index.html/app.js hiding new features)."""
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith(("/js/", "/css/")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


# ---------------------------------------------------------------------------
# Health + version
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/vision")
def health_vision():
    """Can we actually reach the model? One small live call.

    Separate from /health, which only says the web process is up — and a web
    process that is up while every extraction is rejected is exactly the state
    this app has been in twice.
    """
    from app.pipeline import vision

    return vision.check_connection()


@app.get("/version")
def version():
    return {"version": VERSION, "changelog": CHANGELOG}


@app.get("/diag")
def diag():
    """Non-secret diagnostics. Reports the datastore mode and the *role* of the
    configured Supabase key (never the key itself) so a misconfigured
    service_role key can be spotted without pasting any secret."""
    info: dict = {"datastore": "offline" if db.offline else "supabase"}
    # What this process weighs. The container has a 3 GB ceiling; a `peak_mb`
    # near it on a process that has been up a while is the thing to chase, and
    # it is the one number nobody could see during the 2 Nov outage.
    from app import memlog

    info["memory"] = {"rss_mb": round(memlog.rss_mb()),
                      "peak_mb": round(memlog.peak_mb()),
                      "limit_mb": 3072}
    if not db.offline:
        role = detect_key_role(settings.supabase_service_key) or "unknown"
        info["key_role"] = role
        info["key_ok"] = role == "service_role"
        problems = db.schema_check()
        info["schema_ok"] = not problems
        if problems:
            info["schema_problems"] = problems
    # Learning-store integrity at a glance (status + total facts retained).
    try:
        from app.metrics import learning_health

        h = learning_health()
        info["learning"] = {"status": h["status"], "total": h["total"]}
    except Exception as exc:  # pragma: no cover - diag must never 500
        info["learning"] = {"status": "unknown", "error": str(exc)}
    # The status notifier's own health. A monitor that fails quietly is the
    # exact failure it exists to catch, so its last attempt is reported here.
    try:
        from app.email import email_configuration
        from app.notify import ENABLED_KEY, last_send

        _, reason = email_configuration()
        last = last_send()
        info["notifications"] = {
            "enabled": (db.get_app_setting(ENABLED_KEY) or "").lower()
                       in ("1", "true", "yes"),
            "email_configured": reason is None,
            "reason": reason,
            "last_send": {"at": last.get("at"), "sent": last.get("sent"),
                          "detail": last.get("detail")} if last else None,
        }
    except Exception as exc:  # pragma: no cover
        info["notifications"] = {"status": "unknown", "error": str(exc)}
    return info


def _explain_db_error(exc: Exception) -> str:
    """Turn raw datastore errors into operator-actionable messages."""
    msg = str(exc)
    if "PGRST204" in msg or "PGRST205" in msg or "schema cache" in msg:
        return ("The database is missing a column or table the app expects. Run the "
                "pending migrations in db/ (e.g. db/08_add_source_filename.sql, "
                "db/09_reference_masters.sql) in the Supabase SQL editor, then retry.")
    if "42501" in msg or "row-level security" in msg:
        return f"Supabase rejected the write (row-level security). {WRONG_KEY_HELP}"
    return f"Could not process the request: {exc}"


def _file_context(filename: str, data: bytes) -> str:
    """What the file was, appended to an error that does not already say.

    "Could not process the request: <library noise>" is where a person stops
    reading. The name, the size and what the bytes actually start with are the
    three things that decide whether to retry, re-scan, or ask someone — and
    they cost nothing to include.
    """
    kinds = {b"%PDF-": "a PDF", b"\xff\xd8\xff": "a JPEG photo",
             b"\x89PNG": "a PNG image", b"PK\x03\x04": "a zip or Office file"}
    what = next((v for k, v in kinds.items() if data.startswith(k)),
                "an unrecognised format")
    return (f" (file: {filename or 'unnamed'}, {len(data):,} bytes, "
            f"looks like {what})")


def _explain_ingest_error(exc: Exception) -> str:
    """Expiry-Log-flavored wrapper around the shared DB error explainer."""
    msg = str(exc)
    if "PGRST204" in msg or "PGRST205" in msg or "schema cache" in msg or \
       "42501" in msg or "row-level security" in msg:
        return _explain_db_error(exc)
    return f"Could not process the Expiry Log: {exc}"


# ---------------------------------------------------------------------------
# Intake: upload ticket images (redacts, stores redacted, creates ticket rows)
# ---------------------------------------------------------------------------
def _declared_sizes(manifest: str) -> dict:
    """{filename: size} as the browser measured it, or {} if absent.

    Optional by design: curl, an older cached page and the tests all post
    without it, and a malformed one must never cost an upload.
    """
    if not manifest:
        return {}
    try:
        return {e["name"]: int(e["size"]) for e in json.loads(manifest)
                if e.get("name") and e.get("size") is not None}
    except Exception as e:
        log.warning("ignoring an unreadable upload manifest: %s", e)
        return {}


@app.post("/images", status_code=202)
async def upload_images(files: list[UploadFile] = File(...),
                        manifest: str = Form(default="")):
    batch = db.create_batch()
    declared = _declared_sizes(manifest)

    # Read every upload into memory first (UploadFile.read is async/sequential),
    # then ingest concurrently on the thread pool — cv2 and the Supabase client
    # release the GIL, so multi-file uploads finish in roughly wall-clock/parallel
    # time instead of summed sequentially.
    payloads: list[tuple[bytes, str, int | None]] = []
    for f in files:
        data = await f.read()
        name = f.filename or ""
        want = declared.get(name)
        # Logged either way. A short upload is the thing this exists to catch,
        # but "every file arrived whole" is the other half of the answer and is
        # worth just as much when something still goes wrong afterwards.
        if want is None:
            log.info("upload %s: %d bytes received (no declared size)", name, len(data))
        elif want != len(data):
            log.error("upload %s: SHORT — %d bytes declared, %d received (%.1f%%)",
                      name, want, len(data), 100.0 * len(data) / want if want else 0)
        else:
            log.info("upload %s: %d bytes, complete", name, len(data))
        payloads.append((data, name, want))

    def _ingest_one(data: bytes, filename: str, declared_size: int | None) -> list[dict]:
        # Isolate each upload: one bad file (decode/render/storage error) must not
        # fail the whole batch. A PDF expands to one ticket PER PAGE (multi-page
        # PDFs carry one surgery's ticket per page); an image is a single ticket.
        # Returns a list of per-ticket result dicts (flattened by the caller).
        #
        # Retried, because "isolate the failure" was doing the wrong thing with
        # a momentary one: several uploads share one HTTP/2 storage client, and
        # under contention it drops connections ("Server disconnected"). That is
        # not a bad file — it is worth trying again, and it took four photos off
        # a real upload before it was. Rising volume makes it more likely.
        from app.pipeline import pdf

        # Checked before anything tries to parse these bytes. A file that lost
        # bytes on the way here is not a damaged file, and telling somebody to
        # re-scan a perfectly good ticket sends them to fix the wrong thing.
        if declared_size is not None and len(data) != declared_size:
            short = declared_size - len(data)
            log.error("refusing to parse a short upload: %s", filename)
            return [{"ticket_id": None, "status": "error", "filename": filename,
                     "error": (f"only {len(data):,} of {declared_size:,} bytes "
                               f"arrived — {short:,} were lost on the way here. "
                               "The file itself is fine; the upload is what "
                               "failed, so try it again.")}]

        try:
            if pdf.is_pdf(data):
                # Streamed, one page at a time. Holding every page of a 400 DPI
                # render is what took the server down: each page is ingested and
                # dropped before the next is rendered.
                stem = (filename or "ticket").rsplit(".", 1)[0]
                # Computed once for the document; each page's note goes on its
                # own ticket, and all of them come back on the upload card.
                notes = pdf.quality_warnings(data)
                out = []
                for n, page_bytes in enumerate(pdf.iter_page_images(data), start=1):
                    page_name = f"{stem}-p{n}"
                    mine = [m for m in notes
                            if m.startswith(f"Page {n} ") or m.startswith("This PDF")]
                    r = transient.retry(ingest_image, page_bytes, page_name,
                                        batch["id"], mine, label=page_name)
                    out.append({"ticket_id": r["ticket_id"], "status": r["status"],
                                "filename": page_name,
                                **({"warning": mine[0]} if mine else {})})
                    del page_bytes
                if not out:
                    raise ValueError("Could not read this PDF (it may be empty or corrupt).")
                return out
            r = transient.retry(ingest_image, data, filename, batch["id"],
                                label=filename or "upload")
            return [{"ticket_id": r["ticket_id"], "status": r["status"], "filename": filename}]
        except pdf.PdfUnreadable as exc:
            # The file's own problem, named. The generic handler below calls
            # this a database error, and PDFium's "Data format error" tells
            # whoever sent the file nothing about what to do next.
            log.error("unreadable PDF %s: %s", filename, exc)
            return [{"ticket_id": None, "status": "error", "filename": filename,
                     "error": str(exc)}]
        except StorageUnavailable as exc:
            # Isolated per file and named for what it is. The generic handler
            # below would have called a storage timeout a database error.
            log.error("ingest failed for %s: %s", filename, exc)
            return [{"ticket_id": None, "status": "error", "filename": filename,
                     "error": str(exc)}]
        except Exception as exc:
            log.exception("ingest failed for %s (%d bytes)", filename, len(data))
            return [{"ticket_id": None, "status": "error", "filename": filename,
                     "error": _explain_db_error(exc) + _file_context(filename, data)}]

    loop = get_event_loop()
    grouped = await gather(*[
        loop.run_in_executor(_executor, _ingest_one, data, name, want)
        for data, name, want in payloads
    ])
    tickets = [t for group in grouped for t in group]  # flatten pages
    return {"batch_id": batch["id"], "tickets": tickets}


# ---------------------------------------------------------------------------
# Run a batch (process pending tickets -> colored workbook)
# ---------------------------------------------------------------------------
@app.post("/batches/run")
def batches_run(payload: dict | None = Body(default=None)):
    from app.pipeline.run import VisionUnavailable

    batch_id = (payload or {}).get("batch_id") if payload else None
    try:
        return run_batch(batch_id)
    except VisionUnavailable as e:
        # 503, and `detail` must be a STRING: api.js only unwraps a server
        # message when it is one, so a dict here reaches the browser as a bare
        # "503 Service Unavailable" and the UI falls back to "try again" — the
        # one piece of advice that cannot help with a misconfiguration.
        #
        # Nothing was processed and the tickets are untouched, so a re-run once
        # the configuration is fixed picks them up exactly as they were.
        return JSONResponse(
            {"detail": f"The AI reader could not be reached, so nothing was "
                       f"processed: {e}"},
            status_code=503,
        )


@app.get("/batches")
def list_batches():
    out = []
    for b in db.list_batches():
        out.append({
            "batch_id": b["id"],
            "run_date": b.get("run_date"),
            "ticket_count": b.get("ticket_count") or 0,
            "status": b.get("status"),
        })
    return out


@app.delete("/batches/{batch_id}")
def delete_batch(batch_id: str):
    """Permanently delete a batch and everything it produced: its tickets, their
    line items + field snapshots, the stored redacted images, and the output
    sheet. Backs the UI "Start over", which wipes the session's work."""
    from app.storage import delete_object, split_ref

    batch = db.get_batch(batch_id)
    if not batch:
        return JSONResponse({"error": "batch not found"}, status_code=404)

    tickets = db.tickets_for_batch(batch_id)
    images_removed = 0
    for t in tickets:
        ref = t.get("source_image_path")
        if ref:
            try:
                bucket, path = split_ref(ref)
                delete_object(bucket, path)
                images_removed += 1
            except Exception as exc:  # non-fatal: keep purging the rest
                log.warning("could not delete redacted image %s: %s", ref, exc)
        db.clear_ticket_extractions(t["ticket_id"])  # line_items + field_extractions

    db.delete_tickets_for_batch(batch_id)
    sheet = batch.get("output_sheet_path")
    if sheet:
        try:
            bucket, path = split_ref(sheet)
            delete_object(bucket, path)
        except Exception as exc:
            log.warning("could not delete output sheet %s: %s", sheet, exc)
    db.delete_batch(batch_id)
    return {"deleted_batch": batch_id, "tickets_deleted": len(tickets),
            "images_removed": images_removed}


@app.get("/batches/{batch_id}/sheet")
def get_batch_sheet(batch_id: str):
    batch = db.get_batch(batch_id)
    if not batch or not batch.get("output_sheet_path"):
        return JSONResponse({"error": "sheet not found"}, status_code=404)
    bucket, path = split_ref(batch["output_sheet_path"])
    data = get_object(bucket, path)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="review_{batch_id[:8]}.xlsx"'},
    )


# ---------------------------------------------------------------------------
# Corrections re-upload (multi-file, matched by ticket_id)
# ---------------------------------------------------------------------------
@app.post("/corrections/upload")
async def corrections_upload(files: list[UploadFile] = File(...)):
    import io as _io

    from openpyxl import load_workbook

    from app.learning.diff import diff_ticket
    from app.learning.harvest import harvest_ticket
    from app.pricing.enrich import stamped_run_id
    from app.pricing.harvest import harvest_prices
    from app.sheets.read import parse_corrected_workbook
    from app.storage import CORRECTED_UPLOADS, put_object

    processed = 0
    matched = 0
    unknown = 0
    prices = {"corrected": 0, "confirmed": 0, "estimates_skipped": 0,
              "unchanged_kept": 0}
    for f in files:
        data = await f.read()
        path = put_object(CORRECTED_UPLOADS, f.filename or "corrected.xlsx", data,
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        try:
            parsed = parse_corrected_workbook(data)
        except Exception as e:
            log.warning("could not parse %s: %s", f.filename, e)
            db.log_corrected_upload({"file_path": path, "status": "error"})
            continue

        sheet_matched = 0
        sheet_unknown = 0
        for ticket_id, corrected in parsed["tickets"].items():
            ticket = db.get_ticket(ticket_id)
            if ticket is None:
                sheet_unknown += 1
                continue
            # A. Harvest facts (always works).
            harvest_ticket(corrected)
            # B. Diff for calibration (only if snapshot still present).
            diff_ticket(corrected)
            # C. Mark verified.
            db.update_ticket(ticket_id, {"status": "verified"})
            sheet_matched += 1

        # A step-5 workbook carries its run id in the custom document
        # properties. The normal harvest above reads prices from "Line Items",
        # which step 5 never touches, so without this the filled prices are
        # invisible here — the upload would report success and learn nothing.
        try:
            wb = load_workbook(_io.BytesIO(data), data_only=True)
            run_id = stamped_run_id(wb)
            run = db.get_pricing_run(run_id) if run_id else None
            if run:
                for k, v in harvest_prices(wb, run).items():
                    prices[k] = prices.get(k, 0) + v
        except Exception as exc:  # never fail an upload over the price harvest
            log.warning("pricing harvest skipped for %s: %s", f.filename, exc)

        processed += 1
        matched += sheet_matched
        unknown += sheet_unknown
        db.log_corrected_upload({
            "file_path": path,
            "sheets_processed": 1,
            "tickets_matched": sheet_matched,
            "tickets_unknown": sheet_unknown,
            "status": "processed",
        })

    # Corrections just grew the learning stores — raise the integrity baseline so
    # the new facts count as the expected floor going forward.
    try:
        from app.metrics import bump_learning_watermarks

        bump_learning_watermarks()
    except Exception as exc:  # never fail the upload over the safeguard
        log.warning("learning watermark bump skipped: %s", exc)

    return {"processed": processed, "tickets_matched": matched,
            "tickets_unknown": unknown, "prices": prices}


# ---------------------------------------------------------------------------
# Reference log full-replace
# ---------------------------------------------------------------------------
@app.post("/reference/log")
async def reference_log(file: UploadFile = File(...)):
    from app.learning.ingest_log import ingest_expiry_log
    from app.storage import REFERENCE_LOGS, put_object

    data = await file.read()
    fname = file.filename or "Expiry_Log.xlsx"

    # Store a copy for audit (non-fatal: log and continue on failure).
    try:
        put_object(REFERENCE_LOGS, fname, data,
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as exc:
        log.warning("Reference log storage upload failed (non-fatal): %s", exc)

    # Parse + full-replace reference tables. Run on a thread so we don't
    # block the asyncio event loop during the 60k-row Supabase insert.
    loop = get_event_loop()
    try:
        summary = await loop.run_in_executor(_executor, ingest_expiry_log, data)
    except Exception as exc:
        log.error("ingest_expiry_log failed: %s", traceback.format_exc())
        return JSONResponse({"detail": _explain_ingest_error(exc)}, status_code=500)
    return summary


@app.post("/reference/masters")
async def reference_masters(
    files: list[UploadFile] = File(...),
    kind: str | None = Form(default=None),
):
    """Full-replace the product/surgeon masters. Accepts Excel (.xlsx, the
    production format) or CSV.

    Routing: if an explicit ``kind`` (one of "gtin", "part_info", "surgeon") is
    given, ALL uploaded files go to that one master regardless of filename.
    Otherwise files are routed by filename substring: GTIN_Codes, part_info,
    surgeon_info (any subset accepted)."""
    from app.learning.ingest_reference import ingest_masters

    _KIND_TO_KWARG = {"gtin": "gtin", "part_info": "part_info", "surgeon": "surgeon_info"}

    kwargs: dict = {}
    if kind:
        kwarg = _KIND_TO_KWARG.get(kind)
        if kwarg is None:
            return JSONResponse(
                {"detail": f"Invalid kind '{kind}' (expect one of: "
                           f"{', '.join(_KIND_TO_KWARG)})."},
                status_code=400,
            )
        for f in files:
            kwargs[kwarg] = await f.read()
    else:
        for f in files:
            name = (f.filename or "").lower()
            data = await f.read()
            if "gtin" in name:
                kwargs["gtin"] = data
            elif "part" in name:
                kwargs["part_info"] = data
            elif "surgeon" in name:
                kwargs["surgeon_info"] = data
    if not kwargs:
        return JSONResponse(
            {"detail": "No recognized masters file (expect GTIN_Codes, part_info, "
                       "surgeon_info as .xlsx or .csv)."},
            status_code=400,
        )
    loop = get_event_loop()
    summary = await loop.run_in_executor(_executor, lambda: ingest_masters(**kwargs))
    return summary


@app.get("/reference/status")
def reference_status():
    """Per-sheet freshness for the UI banner: the Expiry Log plus each of the
    three reference masters (actual current table counts, not last-upload deltas)."""
    latest = db.latest_log_ingest()
    out: dict = {"loaded": bool(latest)}
    if latest:
        out.update({
            "updated_at": latest.get("ingested_at"),
            "row_count": latest.get("row_count"),
            "unique_parts": latest.get("unique_parts"),
            "unique_lots": latest.get("unique_lots"),
        })
    # New, explicit per-sheet objects (top-level fields above kept for compat).
    out["log"] = {
        "loaded": bool(latest),
        "updated_at": latest.get("ingested_at") if latest else None,
        "row_count": latest.get("row_count") if latest else None,
        "unique_parts": latest.get("unique_parts") if latest else None,
        "unique_lots": latest.get("unique_lots") if latest else None,
    }
    out["masters"] = db.masters_freshness()
    return out


# ---------------------------------------------------------------------------
# Weekday status email — "did anyone actually run this today?"
# ---------------------------------------------------------------------------
@app.get("/settings/reading")
def reading_settings():
    """The reading-quality levers, their live values and what each costs."""
    from app import tuning

    return tuning.state()


@app.put("/settings/reading")
def set_reading_settings(payload: dict = Body(default=None)):
    """Change a reading-quality lever. Takes effect on the next ticket read."""
    from app import tuning

    body = payload or {}
    try:
        return tuning.save(
            vision_edge=body.get("vision_max_edge"),
            second_barcode_pass=body.get("second_barcode_pass"),
        )
    except ValueError as e:
        # A string detail, the house pattern: api.js only unwraps a server
        # message when it is one.
        return JSONResponse({"detail": str(e)}, status_code=400)
    except Exception as e:
        log.exception("could not save the reading settings")
        return JSONResponse(
            {"detail": f"Could not save the setting: {e}"}, status_code=500)


@app.get("/notifications")
def notifications_get():
    """Current settings plus whether mail can be sent at all, in words."""
    from app.email import email_configuration, recipients
    from app.notify import (ENABLED_KEY, RECIPIENTS_KEY, collect_status,
                            last_send, render, schedule_label)

    _, reason = email_configuration()
    status = collect_status()
    subject, _, _ = render(status)
    return {
        "enabled": (db.get_app_setting(ENABLED_KEY) or "").lower()
                   in ("1", "true", "yes"),
        "recipients": recipients(db.get_app_setting(RECIPIENTS_KEY)),
        "email_configured": reason is None,
        "reason": reason,
        "schedule": schedule_label(),
        "last_send": last_send(),
        # What today's email would say if it went out now — so the setting can
        # be understood without waiting for 5pm.
        "preview_subject": subject,
    }


@app.put("/notifications")
def notifications_put(payload: dict = Body(...)):
    from app.email import recipients
    from app.notify import ENABLED_KEY, RECIPIENTS_KEY

    if "recipients" in payload:
        raw = payload["recipients"]
        if isinstance(raw, list):
            raw = ",".join(str(x) for x in raw)
        clean = recipients(raw)
        supplied = [x for x in str(raw).replace(";", ",").replace("\n", ",").split(",")
                    if x.strip()]
        if len(supplied) != len(clean):
            return JSONResponse(
                {"detail": "Some of those don't look like email addresses. "
                           "Use one address per line."}, status_code=400)
        db.set_app_setting(RECIPIENTS_KEY, ",".join(clean))

    if "enabled" in payload:
        on = bool(payload["enabled"])
        if on and not recipients(db.get_app_setting(RECIPIENTS_KEY)):
            return JSONResponse(
                {"detail": "Add at least one email address before turning the "
                           "daily status on."}, status_code=400)
        db.set_app_setting(ENABLED_KEY, "true" if on else "false")

    return notifications_get()


@app.post("/notifications/test")
def notifications_test():
    """Send today's status right now.

    Setup fails in ways only the relay knows about — a wrong password, an
    unauthorised sender. Finding that out at 5pm on a day nobody ran the app is
    too late, so this puts a real message on the wire on demand.
    """
    from app.notify import send_daily_status

    record = send_daily_status(force=True)
    if not record.get("sent"):
        return JSONResponse(
            {"detail": record.get("detail") or record.get("reason")
                       or "Could not send.", **record}, status_code=400)
    return record


# ---------------------------------------------------------------------------
# Step 5: hospital price list + usage-workbook price enrichment
# ---------------------------------------------------------------------------
@app.post("/reference/prices")
async def reference_prices(file: UploadFile = File(...)):
    """Full-replace the hospital price list (every tab at once), the reference
    master step 5 prices against."""
    from app.pricing.ingest import ingest_price_list
    from app.storage import REFERENCE_LOGS, put_object

    data = await file.read()
    fname = file.filename or "Hospital_Price_List.xlsx"
    try:
        put_object(REFERENCE_LOGS, fname, data,
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as exc:
        log.warning("price list storage upload failed (non-fatal): %s", exc)

    loop = get_event_loop()
    try:
        result = await loop.run_in_executor(_executor, ingest_price_list, data)
        # A new price list supersedes the old one, but learning_price is never
        # purged — so a price learned FROM the old list would outlive it and
        # keep being offered at extraction time. Drop those and only those;
        # every human correction is left untouched. They come back on the next
        # step-4 round trip, with the new numbers.
        try:
            dropped = db.clear_price_list_learning()
            if dropped:
                log.info("cleared %d price-list-sourced learned prices", dropped)
            result["learned_prices_cleared"] = dropped
        except Exception as exc:  # never fail the upload over the cleanup
            log.warning("could not clear price-list-sourced learning: %s", exc)
        return result
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    except Exception as exc:
        log.error("ingest_price_list failed: %s", traceback.format_exc())
        return JSONResponse({"detail": _explain_db_error(exc)}, status_code=500)


@app.post("/pricing/enrich")
async def pricing_enrich(file: UploadFile = File(...)):
    """Fill the blank Price cells of a generated usage workbook.

    Returns JSON with a download link rather than the file itself: the SPA's
    request() helper reads responses as text and cannot consume a binary body,
    and a run id gives the audit row something to point at either way.
    """
    import uuid

    from app.pricing.enrich import EnrichmentError, enrich_workbook
    from app.storage import OUTPUT_SHEETS, put_object

    data = await file.read()
    fname = file.filename or "usage.xlsx"
    run_id = uuid.uuid4().hex

    def _fail(detail: str, reason: str, status: int):
        try:
            db.create_pricing_run({"run_id": run_id, "source_filename": fname,
                                   "status": "failed", "failure_reason": reason})
        except Exception as exc:
            log.warning("could not record failed pricing run: %s", exc)
        last = db.latest_successful_pricing_run()
        return JSONResponse({
            "detail": detail, "run_id": run_id, "status": "failed",
            # A failed run publishes nothing, so the previous output is still
            # downloadable — say so instead of leaving the operator stranded.
            "last_good": ({"run_id": last["run_id"],
                           "download_url": f"/pricing/runs/{last['run_id']}/sheet"}
                          if last else None),
        }, status_code=status)

    loop = get_event_loop()
    try:
        out, summary, cells = await loop.run_in_executor(
            _executor, enrich_workbook, data, run_id)
    except EnrichmentError as exc:
        return _fail(str(exc), exc.reason, 400)
    except Exception as exc:
        log.error("enrich_workbook failed: %s", traceback.format_exc())
        return _fail(_explain_db_error(exc), "internal_error", 500)

    try:
        path = put_object(
            OUTPUT_SHEETS, f"priced/{run_id}.xlsx", out,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as exc:
        log.error("could not store enriched workbook: %s", traceback.format_exc())
        return _fail(f"The prices were filled but the file could not be saved: {exc}",
                     "storage_failure", 500)

    db.create_pricing_run({
        "run_id": run_id, "source_filename": fname, "output_path": path,
        "status": "succeeded", "tabs": ", ".join(summary["tabs"]),
        "eligible": summary["eligible"], "direct": summary["direct"],
        "estimates": summary["estimates"], "unresolved": summary["unresolved"],
        "skipped_wasted": summary["skipped_wasted"],
        "zero_estimates": summary["zero_estimates"],
        "summary": summary,
        # What was written, cell by cell. Step 4 diffs the returned workbook
        # against this to tell a reviewed price from an untouched one.
        "cells": cells,
    })
    return {"run_id": run_id, "status": "succeeded", "summary": summary,
            "download_url": f"/pricing/runs/{run_id}/sheet"}


@app.get("/pricing/runs/{run_id}/sheet")
def pricing_run_sheet(run_id: str):
    from app.storage import get_object

    run = db.get_pricing_run(run_id)
    if not run or not run.get("output_path"):
        return JSONResponse({"error": "sheet not found"}, status_code=404)
    bucket, path = split_ref(run["output_path"])
    data = get_object(bucket, path)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f'attachment; filename="priced_{run_id[:8]}.xlsx"'},
    )


@app.get("/pricing/latest")
def pricing_latest():
    """The last run that actually published, for the step-5 card on reload."""
    run = db.latest_successful_pricing_run()
    if not run:
        return {}
    return {"run_id": run["run_id"], "created_at": run.get("created_at"),
            "source_filename": run.get("source_filename"),
            "summary": run.get("summary"),
            "download_url": f"/pricing/runs/{run['run_id']}/sheet"}


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
@app.get("/metrics/auto-resolve")
def metrics_auto_resolve(weeks: int = 8):
    return auto_resolve_by_week(weeks)


@app.get("/metrics/auto-resolve-daily")
def metrics_auto_resolve_daily(days: int = 14):
    """Daily confidence trend with real dates (History tab chart)."""
    from app.metrics import auto_resolve_by_day

    return auto_resolve_by_day(days)


@app.get("/metrics/spend")
def metrics_spend(days: int = 14):
    """What the reading has cost, per day and per model.

    Exists because a spend cap arrived twice as a failed run — once on each
    provider — while the token counts sat in every API response unrecorded.
    """
    from app.metrics import vision_spend

    return vision_spend(days)


@app.get("/metrics/accuracy")
def metrics_accuracy(days: int = 14):
    """Which fields humans actually have to fix, worst first.

    14 days, deliberately short. This started at 90 on the reasoning that
    corrections are sparser than batches, so a fortnight of them says nothing —
    which was true while the extraction was stable. It stopped being true in
    the week the reader changed provider, the confidence policy was rewritten
    and three extraction defects were fixed: a 90-day window averages today's
    tool together with a materially different one and reports the blend as if
    it were the current state.

    A short window over the current build beats a long one over three of them.
    Widen it again once things have been quiet for a while — `?days=` overrides
    it without a deploy.
    """
    from app.metrics import correction_accuracy

    return correction_accuracy(days)


@app.get("/metrics/learning")
def metrics_learning(days: int = 400):
    """Learning impact: cumulative totals + per-day corrections/facts learned."""
    from app.metrics import learning_timeline

    return learning_timeline(days)


@app.get("/metrics/learning/prices")
def learning_prices_detail():
    """Full contents of the learned-prices store, newest first."""
    return [
        {"part_no": r.get("part_no"), "hospital": r.get("hospital"),
         "unit_price": r.get("unit_price"), "last_seen": r.get("last_seen")}
        for r in db.learning_prices()
    ]


@app.get("/metrics/learning/part-descriptions")
def learning_part_descriptions_detail():
    """Full contents of the learned-part-descriptions store, newest first."""
    return [
        {"part_no": r.get("part_no"), "description": r.get("description"),
         "size": r.get("size"), "updated_at": r.get("updated_at")}
        for r in db.learning_part_descs()
    ]


@app.get("/metrics/learning/reps")
def learning_reps_detail():
    """Full contents of the learned-rep-map store, newest first."""
    return [
        {"rep_code": r.get("rep_code"), "rep_name": r.get("rep_name"),
         "updated_at": r.get("updated_at")}
        for r in db.learning_reps()
    ]


@app.get("/metrics/learning/gtin-links")
def learning_gtin_links_detail():
    """Full contents of the learned GTIN→part crosswalk, newest first."""
    return [
        {"gtin": r.get("gtin"), "part_no": r.get("part_no"),
         "confirmations": r.get("confirmations"), "updated_at": r.get("updated_at")}
        for r in db.learning_gtin_xrefs()
    ]


@app.get("/metrics/learning/surgeon-links")
def learning_surgeon_links_detail():
    """Full contents of the learned surgeon/hospital map, newest first."""
    return [
        {"surgeon_key": r.get("surgeon_key"),
         "surgeon_full_name": r.get("surgeon_full_name"),
         "hospital": r.get("hospital"), "dist_code": r.get("dist_code"),
         "updated_at": r.get("updated_at")}
        for r in db.learning_surgeon_maps()
    ]


@app.get("/metrics/learning/health")
def learning_health_status():
    """Passive integrity check on the learning stores: are they intact and
    growing, idle, or has a store shrunk below its high-water mark (data loss)?"""
    from app.metrics import learning_health

    return learning_health()


@app.get("/corrections/uploads")
def corrections_uploads(limit: int = 1000):
    """List the retraining (corrected-sheet) uploads, newest first."""
    out = []
    for r in db.list_corrected_uploads(limit):
        out.append({
            "uploaded_at": r.get("uploaded_at"),
            "sheets_processed": r.get("sheets_processed") or 0,
            "tickets_matched": r.get("tickets_matched") or 0,
            "tickets_unknown": r.get("tickets_unknown") or 0,
            "status": r.get("status"),
        })
    return out


# ---------------------------------------------------------------------------
# Debug trace — single-ticket extraction with step-by-step visibility
# ---------------------------------------------------------------------------
@app.post("/debug/trace")
async def debug_trace(file: UploadFile = File(...)):
    """Upload one ticket image; run the full extraction pipeline with trace.

    Returns the ticket ID plus a step-by-step record of what each pipeline
    stage found: barcodes decoded, vision AI readings, part lookups, price
    validation, and per-field confidence scores. The ticket is processed and
    stored normally (it is real output, not a throwaway).
    """
    import contextvars

    from app.pipeline import tracer as _tracer

    data = await file.read()
    filename = file.filename or "debug-ticket"

    ctx = contextvars.copy_context()

    def _run():
        from app.pipeline import pdf

        # PDFs have to be rendered to pages before anything can decode them.
        # /images has always done this; THIS route never learned to, so it
        # handed raw PDF bytes to OpenCV, got nothing back, and binned a
        # perfectly good ticket as unreadable. The console is single-ticket by
        # design, so page 1 is traced and any others are named rather than
        # silently ignored.
        page_data, page_name, extra = data, filename, None
        if pdf.is_pdf(data):
            # Page 1 only. This rendered the whole document to use the first
            # page of it, paying for up to forty-nine pages it then threw away.
            total = pdf.page_count(data)
            first = pdf.render_page(data, 0)
            if not first:
                return {
                    "ticket_id": None, "filename": filename, "status": "error",
                    "steps": [],
                    "result": {"error": "Could not read this PDF — it may be "
                                        "empty or corrupt."},
                }
            stem = (filename or "ticket").rsplit(".", 1)[0]
            page_data, page_name = first, f"{stem}-p1"
            if total > 1:
                extra = (f"This PDF has {total} pages. The console traces "
                         f"one ticket, so this is page 1 — upload the file in "
                         f"step 1 to process every page.")

        batch = db.create_batch()
        ingest_result = transient.retry(ingest_image, page_data, page_name,
                                        batch["id"], label=page_name)
        ticket_id = ingest_result["ticket_id"]

        if ingest_result["status"] != "pending_review":
            # Say what actually went wrong. This used to blame a patient region
            # that has not existed since 2.19.0, which sent people hunting for
            # a photo-quality problem that was not there.
            stored = db.get_ticket(ticket_id) or {}
            why = "; ".join(str(f) for f in (stored.get("flags") or [])) \
                or "the image could not be read"
            return {
                "ticket_id": ticket_id,
                "filename": page_name,
                "status": ingest_result["status"],
                "steps": [],
                "result": {"error": f"This ticket went to the manual queue: {why}"},
            }

        ticket = db.get_ticket(ticket_id)
        steps = _tracer.start()
        try:
            result = process_ticket(ticket)
        finally:
            _tracer.stop()

        # Attach the authoritative post-persist values so the Debug Console can
        # render an editable review form without reconstructing them from the
        # per-line trace-step details (which lack line_id and header confidence).
        from app.pipeline.assemble import TICKET_FIELDS, confidence_map_for_ticket

        if extra:
            result.setdefault("notes", []).append(extra)
        final_ticket = db.get_ticket(ticket_id) or {}
        final_lines = db.lines_for_ticket(ticket_id)
        final_lines.sort(key=lambda r: r.get("created_at") or "")
        result["header"] = {f: final_ticket.get(f) for f in TICKET_FIELDS
                            if f != "sum_line_totals"}
        result["lines"] = [
            {k: row.get(k) for k in (
                "line_id", "ref", "gtin", "description", "size", "lot", "qty",
                "mfg_date", "expiry_date", "unit_price", "line_total",
                "part_type", "category", "wasted", "flags",
            )}
            for row in final_lines
        ]
        result["confidence"] = confidence_map_for_ticket(ticket_id)

        return {
            "ticket_id": ticket_id,
            # The PAGE name, not the uploaded file's — for a PDF the two differ,
            # and the console is showing one page's ticket.
            "filename": page_name,
            "status": "ok",
            "steps": steps,
            "result": result,
        }

    loop = get_event_loop()
    try:
        return await loop.run_in_executor(_executor, ctx.run, _run)
    except StorageUnavailable as e:
        # 503 with a STRING detail, the house pattern from 2.20.0: api.js only
        # unwraps a server message when it is one, and "Internal Server Error"
        # tells whoever is waiting nothing about whether to try again.
        log.error("debug trace could not store the image: %s", e)
        return JSONResponse({"detail": str(e)}, status_code=503)
    except PdfUnreadable as e:
        # 400, not 503: the file is the problem, and retrying the same bytes
        # will fail the same way. The reason says which kind of problem it is.
        log.error("debug trace got an unreadable PDF: %s", e)
        return JSONResponse({"detail": f"This PDF could not be read — {e}"},
                            status_code=400)


@app.post("/debug/trace/{ticket_id}/correct")
def debug_trace_correct(ticket_id: str, body: dict | None = Body(default=None)):
    """Save Debug Console corrections/confirmations for one ticket created by
    /debug/trace. Feeds the same learning stores + audit log as the .xlsx
    corrections-upload path and marks the ticket verified.

    body: {
      "confirm_all": bool,                     # true = harvest current values as-is
      "header": {field: value, ...},           # optional, ignored when confirm_all
      "lines": {line_id: {field: value, ...}}  # optional, ignored when confirm_all
    }
    """
    from app.learning.debug_correct import apply_debug_correction

    if db.get_ticket(ticket_id) is None:
        return JSONResponse({"error": "unknown ticket_id"}, status_code=404)

    body = body or {}
    confirm_all = bool(body.get("confirm_all"))
    header_edits = None if confirm_all else (body.get("header") or {})
    line_edits = None if confirm_all else (body.get("lines") or {})

    result = apply_debug_correction(ticket_id, header_edits, line_edits)

    try:
        from app.metrics import bump_learning_watermarks
        bump_learning_watermarks()
    except Exception as exc:
        log.warning("learning watermark bump skipped: %s", exc)

    return {
        "ticket_id": ticket_id,
        "status": "verified",
        "learned": result["learned"],
        "audited_fields": result["audited_fields"],
    }


# ---------------------------------------------------------------------------
# Static UI (mounted last so API routes win). html=True serves index.html at /.
# ---------------------------------------------------------------------------
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
