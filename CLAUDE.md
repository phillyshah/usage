# Usage project — Claude notes

**Read `docs/WORK_LOG.md` first** — current production state, decisions not worth
re-litigating, and open threads.

## VPS deploy
- **Host:** `root@srv1373951` / IP `72.62.174.193`
- **Repo path:** `/root/usage`
- **Deploy command:** `cd ~/usage && git pull origin main && make deploy`
- **Live URL:** https://usage.90ten.life
- **`.env` beats the code.** `/root/usage/.env` pins `ANTHROPIC_MODEL`, so
  changing the default in `app/config.py` moves nothing on the VPS. A model
  change is a two-step deploy: edit `.env`, then pull and build.
- **After any deploy that touches the vision call:** hit `/health/vision` (or
  the "Test AI connection" button) before running a batch. A green test suite
  says nothing about whether the API will accept the request — see the 2.20.0
  entry in `docs/WORK_LOG.md`.

## Memory (2.29.0 — read before touching PDF rendering)
- The VPS is **7.9 GB with no swap**. On 2026-11-02 the host OOM killer took
  uvicorn out five times in twenty minutes at ~5.3 GB each, and every request in
  flight came back as **"Bad Gateway"** — including uploads that had nothing to
  do with the cause. An OOM kill leaves no traceback, so "the logs look fine" is
  the signature, not a counter-argument. Check `dmesg -T | grep -i "out of
  memory"` and `docker inspect usage-labels-api-1 --format '{{.State.ExitCode}}
  {{.State.OOMKilled}} {{.RestartCount}}'`.
- **`pdf.DEFAULT_DPI` is not the thing that controls memory.** `scale = dpi/72`
  multiplies the page size the PDF *declares*, which scanner apps set as high as
  23x30 inches. `MAX_RENDER_PIXELS` (30 MP) is the real guard; it leaves a
  letter/A4/legal page at the full 400 DPI that 2.24.0 measured as necessary for
  barcode decode. **Don't "fix" a memory problem by lowering the DPI** — that
  silently costs barcodes and doesn't address a declared-size blowup anyway.
- Render pages with `pdf.iter_page_images()` (streaming) or `pdf.render_page()`
  (one page). `pdf_to_page_images()` holds the whole document and exists for the
  tests. `_RENDER_LOCK` keeps it to one render at a time because `/images`
  ingests four uploads in parallel.
- **The cap applies where an image is READ as well as written (2.29.1).**
  Capping only the write side left every already-stored oversized ticket
  killing the box on each batch run — a batch the kernel kills leaves its
  tickets pending, so the next run repeats it. `ingest_image` and
  `process_ticket` both pass `max_px=preprocess.MAX_IMAGE_PIXELS`.
- **`cap_pixels(decode_image(x))` is NOT the fix** — it allocates the full
  array first, and the allocation is the cost (measured: a 6% saving). Pass
  `max_px` to `decode_image` so libjpeg scales during decoding
  (`IMREAD_REDUCED_COLOR_N`): 2143 MB -> 608 MB for three 115 MP tickets.
- `docker-compose.yml` sets `mem_limit: 3g`, so the container dies instead of
  the box and it shows as `OOMKilled=true`. Measured headroom: a ten-page
  400 DPI PDF peaks ~390 MB; four at once ~994 MB.

## Supabase client (2.31.0)
- **HTTP/2 is OFF** (`SUPABASE_HTTP2`, default false). NOTE: this was shipped on
  a theory that a direct A/B then DISPROVED — HTTP/1.1 failed identically. It is
  kept because HTTP/1.1 is the simpler transport and 2.22.0's GOAWAY trouble was
  also HTTP/2, but do not cite it as the cause of anything.
- **The 2 Nov storage stall was never explained.** Five theories — payload size,
  path MTU, stale keep-alive, HTTP/2 flow control, slow-transfer-cut-off — all
  disproved by measurement. It cleared on its own; healthy rate is ~150 KB/s
  (`storage upload ok in 2.5s: ...363KB (148 KB/s)`). Assume it can recur.
- **First move if it does:** `docker logs usage-labels-api-1 2>&1 | grep "storage
  upload"` for the rate, then `docker exec usage-labels-api-1 python
  scripts/diagnose_storage.py`. Do NOT theorise first — that cost a day.
- **It must be `SyncClientOptions`, not `ClientOptions`** — different classes,
  only the sync one has `storage`. Passing the wrong one raises, and a silent
  fallback leaves HTTP/2 ON. Assert the settings reach the client
  (`opts.httpx_client._transport._pool._http2`), never just that the setting
  exists; that is the check that would have caught a day of this.
- `requirements.txt` does not pin `supabase`. Transport defaults can therefore
  change under a rebuild without a commit.

## Supabase client (2.30.1)
- **One shared client across every worker thread.** A stuck connection is
  everyone's stuck connection — two unrelated endpoints timed out together on
  2 Nov. Same family as the GOAWAY contention 2.22.0 fixed.
- Timeouts are set explicitly (`SUPABASE_TIMEOUT`, default 15s). `create_client()`
  with no options leaves storage3 on its own `DEFAULT_TIMEOUT` of 20s and
  postgrest on a different one, so "how long can a call hang" had two answers,
  neither ours.
- **An attempt count does not bound what a person waits.** 4 attempts x 20s =
  84s before the error arrives. `transient.retry(..., max_seconds=)` is the
  wall-clock budget; use it on anything an interactive request waits for.
  `is_transient()` already matches `ReadTimeout` — a retry that fires correctly
  is what made that trace slow, not a retry that failed to fire.
- **Never nest retry loops (2.30.2).** `is_transient()` matches on TEXT as well
  as type, so an exception raised *after* its own retry loop gave up gets
  retried again by whatever loop is outside it — `StorageUnavailable` ends
  "(ReadTimeout)" and was re-run 4x3 times. An exception vetoes with
  `retryable = False`, checked first. Use it on anything that wraps a
  already-retried failure.
- Storage has its own timeout (`SUPABASE_STORAGE_TIMEOUT`, 30s) — an upload
  moves megabytes, a query kilobytes. Every upload is logged with size and
  elapsed, so a failure says hanging vs slow.
- **Write the object before the row.** `ingest_image` uploads under its own
  uuid and creates the ticket only once there are bytes to point at; the old
  order left one orphan row per retry attempt.

## Before diagnosing another memory or slowness problem — LOOK, don't infer
- `app/memlog.py` logs RSS + per-thread delta at every heavy stage (always on,
  `docker logs usage-labels-api-1 2>&1 | grep "^.*mem stage="`). **The last
  `mem ` line before a restart names the stage the kernel killed.** `/diag`
  reports `rss_mb` / `peak_mb` against the 3 GB limit.
- Two OOM fixes were shipped on inference from reading code, and the failure
  came back after each. Both fixes were real; neither was demonstrably the
  user's failure. Get the `mem ` lines from a failing run first.
- **Measured timings** (sideways HCA distributor form, 6.8 MP): whole-page
  barcode pass **12.4s**, grid-crop pass **12.2s**, and `_SHRINK_LADDER` adds
  ~12s per extra rung when a pass finds nothing — so barcodes alone can reach
  ~72s before any model is called. A gappy ticket then makes **three** vision
  calls (primary + Sonnet + Opus). 2+ minutes is explainable, not mysterious.
- The Debug Console shows per-step durations (`step.ms`). Use it instead of
  asking whether something is "normal".

## Reading-quality levers (2.36.0) — THE PANEL BEATS .env
- `VISION_MAX_EDGE` and `BARCODE_EXTRA_SCALES` are user-settable in the
  **Reading quality** panel (Reference tab), stored in `app_settings` under
  `tuning_*`. **For these two keys only, precedence is panel > .env > code** —
  the opposite of the rule above. A lever that lost to a config line would be a
  trap, so `tuning.state()` reports `source` and the screen says which is live.
- Read them through `app/tuning.py`, never `settings.*` directly, or a change
  made in the app will not take effect.
- Out-of-range or non-numeric stored values are logged and ignored; a datastore
  failure falls back to the configured value. A preference lookup must never
  stop a batch.
- Bounds are 1200-3600px. Below ~15px of glyph height REF codes lose
  characters; above 2400 nothing has been measured to improve.

## Token and cost shape (2.38.0) — READ BEFORE ANY "make it cheaper" WORK
- **Escalation is ~90% of the bill, and OUTPUT TOKENS are most of each
  escalated call.** Measured against the published rates on 2026-12-31: the
  primary qwen read is ~$1.19 per 1,000 tickets; one Sonnet rung is
  $17.76-$39.76 per 1,000 and one Opus rung $35.52-$79.52, the range being the
  output length. So an escalation costs 15-65x the primary read, and the thing
  2.35.0 tuned (the image) is ~10% of the bill.
- **`VISION_EFFORT` (2.38.0) is the only lever on that worth anything.** Effort
  scales thinking, thinking is billed as output. `high` has shipped since
  2.20.0 and is a deliberate RAISE — the default on Opus 5.5/5.6 and Sonnet 5.6
  is `medium`. **Do not lower it on a hunch**: published curves differ by a
  factor of several between workloads (coding steep, research nearly flat), and
  field extraction into a fixed JSON schema is measured nowhere. Run
  `scripts/effort_sweep.py` on real tickets; "the curve is steep, keep high" is
  a successful result.
- **A rung is asked only for the cells still red (2.39.0), and it OMITS the
  rest rather than nulling them.** That distinction is the whole saving:
  null-filling measured at 90-92% of the full response, because
  `{"value": null, "confidence": "low"}` plus the key costs nearly what a real
  answer costs. Omitting takes a 6-line ticket's written JSON from ~577 tokens
  to ~95 (one line field) or ~36 (one header field). **The thinking reduction
  is a HYPOTHESIS, not a measurement** — only the written JSON has been
  counted. `narrowed_instruction()` builds it; `process_ticket` passes the
  gaps that are still red when each rung's turn comes, not the set the ladder
  started with.
- **`merge_reads` pairs lines by the model's `index`, not by position
  (2.39.0).** This is load-bearing for the above and fixes a latent bug: a
  second read returning five rows where the first read six put a price against
  the wrong implant, and a wrong price still reconciles against the grand
  total, so nobody looks again. Position is still the fallback when indices
  are missing, duplicated or non-overlapping. `index` had been in the prompt
  since 2.17.0 and read by nothing.
- **Prompt caching is already done and already exhausted.** The system prompt
  is static, carries `cache_control`, and the image follows it. But the prefix
  is only ~1,624 tokens, so read-vs-write is fractions of a cent, and the input
  is a unique image per request, which can never cache. The usual #1 cost lever
  does not apply to this workload. Nothing to do here.
- **Ruled out and why:** the Batch API (50% off, but the ladder is sequential
  and interleaved with assembly, OpenRouter has no equivalent, and at ~100
  tickets/day the ceiling is a few dollars a month — revisit at 10x volume); a
  Haiku rung (1/20th of Sonnet, but unlikely to read what qwen missed);
  lowering `max_tokens` (truncates mid-JSON — that is the 2.20.0 failure).
- **Sonnet 5.6 / Opus 5.6 are the same price as the 5.5 models** ($2/$10 and
  $4/$20, same 0.05x cache reads), so moving up is free capability. The VPS
  `.env` pin blocks it; `ANTHROPIC_MODEL=sonnet` picks it up. Opus 5.6 requires
  30-day data retention — that is a PHI-posture decision, not a silent switch.

## What the AI reader is sent (2.35.0, corrected in 2.38.0)
- **`VISION_MAX_EDGE` is 2400, and it is an ACCURACY setting, not a cost one.**
  At the old 1600, a letter page put REF small print at ~12.6px of glyph height
  — the bottom of reliable OCR, and the likely cause of `MO-MSFC-52/MF` being
  read as `MO-MSC-52/MF`. Cost: $0.53 -> $1.19 per thousand tickets. Do not
  lower it to save money without re-checking REF accuracy.
- **CORRECTION (2.38.0): 2400 does not reach the Anthropic readers, and the
  "~18.9px" in the 2.35.0 note was wrong for them.** Anthropic bills and sizes
  images in 28x28 patches and caps a page at **4,784 visual tokens**. A
  letter-aspect ticket hits that cap at about **2,180px** on its long edge
  (1685x2180 = 4,758 tokens; 1855x2400 = 5,762, over the cap), so the API
  downscales it to ~2180px before reading — about 17.2px of glyph height, not
  18.9. Setting it above ~2180 costs nothing extra (billing caps too) and gains
  nothing on the Sonnet/Opus rungs. The long-edge limit is 2,576px but the
  token cap binds first. qwen has its own limits, so the PRIMARY read is
  unaffected and the 1600 -> 2400 measurement stands for it.
- `for_vision(..., native_edge=)` sizes to the real scan where a PDF stretched
  a small one across a big page box. **Not wired for PDFs yet** —
  `process_ticket` doesn't know the original scan size; it needs a migration or
  a change to what is stored. Token saving only, no accuracy effect.
- **Ruled out by measurement, do not retry:** rendering at native resolution
  (worse), picking a "better" render size (no curve exists), cropping margins
  (content is already 75-100% of the page), pooling contrast or sharpened
  variants (+0 codes each).

## Barcodes and scan quality (2.34.0)
- **One decode pass is a coin toss.** Sweeping render size is not a curve — the
  best size for one ticket is the worst for another. `BARCODE_EXTRA_SCALES`
  (default `0.6`) pools a second pass: 17 -> 21 codes on five real tickets, at
  ~12s each. Do NOT try to find "the right resolution"; it does not exist.
- **Rendering at a page's NATIVE resolution decodes fewer codes**, not more.
  Upsampling adds no information and still helps the decoder. Don't "optimise"
  it away.
- **An oversized page box does not cost accuracy** — only memory, which
  `MAX_RENDER_PIXELS` handles. 2.33.0 warned about it and was WRONG: a 30x41in
  page holding a 2160x2908 scan already renders more pixels than the scan has.
  What limits a ticket is `pdf.scan_resolution()` — the embedded image's pixel
  size (`MIN_SCAN_LONG_EDGE`, 2000), which a scanner setting can change.

## Uploads and PDFs (2.33.0)
- **Report per FILE, never per batch.** The upload card used to print the first
  failure's message for the whole batch (`failed.find(t => t.error)`), so five
  different failures read as one. If you add a bulk operation, give each item
  its own line.
- **`pdf.quality_warnings()`** warns when a page's declared size forces the
  render below `BARCODE_MIN_DPI` (300, from 2.24.0's measurement that 200 DPI
  lost a DataMatrix code 400 DPI read). Oversized pages are real production
  traffic (30x41 in). They are a WARNING, not an error — the ticket extracts,
  it just reads worse — and the note goes on the ticket, not only the card.

## Uploads and PDFs (2.32.1)
- **The browser sends a manifest of file sizes; `/images` compares it.** A short
  upload is reported as bytes lost in transit and is NOT parsed — parsing half a
  PDF only produces a misleading verdict about a good file. The manifest is
  optional everywhere (curl, cached pages, most tests).
- **Five real tickets reported as corrupt were all fine** — they open on
  pypdfium2 4.30.0 / 5.0.0 / 5.15.2 and pass through `/images` end to end. Before
  blaming a file, check the declared-vs-received line in the log.
- **Real tickets declare absurd page sizes.** MO19781-A.pdf is a 30 x 41 inch
  page: 197 MP and a 789 MB bitmap at 400 DPI. This is production traffic, not a
  hypothetical — do not weaken `MAX_RENDER_PIXELS`.

## PDFs (2.32.0)
- **"PDFium: Data format error" means truncated, nearly always.** Measured:
  truncation and a header-only file give it; a missing last 20 bytes, or
  leading whitespace, do not. `pdf.diagnose()` splits it into incomplete /
  not-a-PDF / damaged, keyed on the `%%EOF` marker, and says what to do.
  Raise `pdf.PdfUnreadable` (which is `retryable = False`), never PDFium's
  string, at a person.
- **`pypdfium2` and `supabase` are pinned to verified ranges.** Both were
  unpinned, and `COPY requirements.txt` is its own Docker layer, so the
  installed version depended on when that layer last rebuilt. Verify both ends
  before widening a range — the PDF suite is run on the floor and the ceiling.
- Starlette's 1 MB `max_part_size` does NOT truncate uploaded files (tested at
  1.1 / 4.5 / 11.2 MB). Don't go looking there again.

## Stack
- FastAPI + vanilla JS SPA
- Supabase (prod) / local JSON files (OFFLINE_MODE dev/test)
- Docker Compose + Traefik + Let's Encrypt
- Python 3.11 in `python:3.11-slim-bookworm`
- Container name: `usage-labels-api-1`, image: `usage-labels-api:latest`

## Critical standing rules
- **Never commit real ticket photos or scans** — .gitignore blocks *.jpeg, *.pdf,
  MH*.jpg, MO*.jpg, tests/fixtures/real/. This is now the *only* place the
  "don't let PHI escape" rule is enforced by code, so don't weaken it.
- **There is no patient mask.** Removed in 2.19.0 by Ashesh's decision: storage is
  HIPAA-compliant, and the mask was costing accuracy it wasn't buying back — it
  clipped Surgery Date and Surgeon out of the header on differently-framed
  photos, and its `located=False` path silently produced tickets with zero rows.
  The ticket image is sent and stored whole, patient sticker included.
- **The ticket image is sent unmasked, and one provider has no BAA.** The whole
  image — patient name, DOB, MRN, CSN — goes to whichever reader
  `VISION_PROVIDER` selects.
  - `anthropic`: the BAA is load-bearing and covers the main extraction call,
    not just a crop. Since 2.25.0 it is also the **escalation** reader, so a
    ticket with an unfilled cell goes to Claude even when the primary is
    OpenRouter. Since 2.28.0 that is a **ladder** — `VISION_ESCALATE_MODELS`,
    Sonnet then Opus, each rung only if the one before left a cell red — so an
    escalated ticket may be sent to Anthropic twice.
  - `openrouter`: **no BAA exists.** OpenRouter does not publish one, and it is
    a router, so the request is handed to an upstream provider as well. Ashesh
    was shown this and approved it on 2026-09-30 to cut cost (~$78/mo → ~$7/mo).
    Recorded so it reads as a decision somebody made rather than a default
    nobody saw. Two consequences: `OPENROUTER_PRIVACY` sends
    `data_collection: deny` on every request, and OpenRouter's **own** prompt
    logging is an account setting (Settings → Privacy) that no code here can
    touch — it has to be turned off in their console.
  - Re-masking is the standing alternative if that posture ever changes; the
    old geometry is in git history at `app/pipeline/redact.py` (removed 2.19.0).
- **Model names are family names, not versions (2.28.0).** `ANTHROPIC_MODEL`
  and the `VISION_ESCALATE_MODELS` rungs may say `sonnet` / `opus` / `haiku`,
  and `app/pipeline/modelnames.py` asks the Models API which model in that
  family is current (24h cache, `image_input` required, pinned fallback on any
  failure — a name lookup must never stop a batch). An exact id is still
  honoured as a deliberate pin, which is how the OpenRouter `vendor/model` ids
  pass through. **OpenRouter is deliberately not resolved this way:** no
  version ordering, and image support varies, so "the newest qwen" could be a
  model that cannot see a ticket.
  - The VPS `.env` currently pins `ANTHROPIC_MODEL=claude-sonnet-5-5`. That
    still wins over the code, so it stays on that exact model until the line is
    changed to `ANTHROPIC_MODEL=sonnet`.
- **`EXTRACT_PATIENT_INITIALS`** (currently **on** in prod) decides whether the
  patient's two initials are **kept**, not whether they are read — the model
  sees the sticker either way. Off means `assemble.py` discards them and nothing
  about the patient reaches the database or the workbook. `_clean_initials`
  rejects anything that isn't exactly two letters rather than truncating it.
- **Learning tables** (`learning_price`, `learning_part_desc`, `learning_rep_map`, `learning_gtin_xref`, `learning_surgeon_map`, `corrections_audit`, `corrected_uploads`) — flag explicitly before any work that could risk these

## Branch
Active dev branch: `claude/clever-cerf-oaqc5g`

## How Ashesh wants things reported
- **Always give the link. Don't wait to be asked.** Every time one of these comes
  up, the URL goes in the message:
  - a PR — the full `https://github.com/phillyshah/usage/pull/N`, repeated in
    later messages that refer to it, not just the one that created it
  - a SQL migration to run — link the file on GitHub (`.../blob/main/db/NN_*.sql`)
    and the raw URL, since it gets pasted into the Supabase SQL Editor
  - anything deployed or viewable — the live URL
- A reference like "PR #41" or "db/11" on its own is not enough. Assume he is on
  a phone or in another window and cannot look it up.
