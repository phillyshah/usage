# Work Log

Running record of non-obvious decisions, current production state, and open
threads. Git history has the *what*; this file has the *why*, the things that
aren't reconstructable from a diff, and what's still unfinished.

The user-facing release notes live in `app/version.py` (`CHANGELOG`), which is
what the app's "What's New" panel reads. Root `CHANGELOG.md` is the formal
Keep-a-Changelog record and stopped being maintained after 2.0.0.

Last updated: 2026-12-31.

---

## Current state

| | |
|---|---|
| Version in `main` | **2.39.0**. (2.27.0 was merged and reversed the same day.) **Deployed on the VPS was still 2.26.1 as of 2 Nov** — 2.27.0-2.29.0 land on the next pull |
| Deployed | **2.19.0** — and every extraction under it was rejected; see the 2.20.0 entry |
| `EXTRACT_PATIENT_INITIALS` | **true** in the VPS `.env`. As of 2.19.0 this decides whether the two letters are KEPT, not whether they are read |
| Reader | `VISION_PROVIDER` — **`openrouter` from 2.25.0**. Second readers: **Sonnet then Opus from 2.28.0**, for tickets left with an empty Price/Surgeon/Hospital/Date |
| Model | Family names from 2.28.0: `sonnet` / `opus` resolve to the newest release at run time. **The VPS `.env` pins `ANTHROPIC_MODEL=claude-sonnet-5-5` and wins**, so it stays pinned until that line is changed to `sonnet` |
| Effort | `high` extraction (5.5 recalibrated the levels; `medium` was tuned against Sonnet 5). The separate initials call is gone (2.19.0) |
| Schema | current through `db/11`. **`db/12_price_learning.sql` is NOT applied yet** — needed by 2.16.0 |
| Tests | 581 passed, 2 skipped |
| Learning stores | 2,410 facts, intact through the 2.12.0 migration |

PRs this cycle, all merged: #33 (2.9.0), #34 (2.10.0), #35 (2.11.0),
#36 (2.11.1 + 2.12.0 — carried both), #37 (2.12.1), #38 (2.12.2).

---

## Open threads

**1. ~~The patient mask does not cover every layout.~~ CLOSED 2026-09-30 — the
mask was removed entirely.** Ashesh's decision, on the grounds that storage is
HIPAA-compliant so the mask was not buying the protection it cost.

It cost a lot. The band was placed by fixed fractional coordinates, so on a
differently-framed photo it clipped `Surgery Date` and `Surgeon` out of the
header — the whole of `_rule_edge` existed to compensate — and when it could not
place itself the ticket went to `manual_queue`, where it produced **zero rows**
in Usage, Line Items and Raw Extraction while still appearing on the Tickets
sheet. A ticket that vanishes from the deliverable is worse than one that needs
review.

Measured before removal, on the four ticket photographs from the 2026-09-30
batch: the sticker sits at y≈0.31–0.38 while `patient_mask` stopped at 0.26, so
the stored images kept patient name, DOB and CSN. The coverage check that was
supposed to catch exactly this could never fire — it re-read the rectangle it
had just painted black, so `surviving == 0` was a tautology. Worth remembering
as a class of bug: a check that verifies its own output verifies nothing.

Consequences now carried in CLAUDE.md rather than here: the Anthropic BAA covers
the main extraction call (full ticket image, not a crop), and `.gitignore` is the
only place the "don't let PHI escape" rule is still enforced by code — which is
why `*.pdf` was added to it.

**2. ~~`detect_template()` still guesses, and the redaction gate trusts the
guess.~~ CLOSED 2026-09-30.** There is no redaction gate. `detect_template` still
guesses `Maxx Orthopedics` with no filename evidence, but the only thing riding
on it now is `grid_region` for the barcode crop, where a wrong guess costs
accuracy rather than exposure. The two layouts share the same `grid_region`, so
in practice it costs nothing.

**3. ~~Already-stored Maxx Health images were never re-masked.~~ MOOT
2026-09-30.** Nothing is masked any more. `scripts/purge_redacted_images.py`
remains if old images should be cleared out; it dry-runs by default.

**4. The two price-list tabs have opposite shapes, and neither is dense.**
Measured against the real `Hospital_Price_List-2.xlsx` (2,459 rows after the
aggregate column is dropped) and the 479 hospitals in `reference/surgeon_info.csv`:

| | hospitals matched | of which green-eligible | grid density for those | expected result |
|---|---|---|---|---|
| **Summary Price List** (Maxx Orthopedics) | 123 of 479 | 55 exact | **9%** (median 6 of 73 items) | broad reach, mostly **rose** |
| **MH for MO** (Maxx Health) | 23 of 479 | 10 exact | **78%** (median 55 of 66) | narrow reach, mostly **green** when it hits |

An earlier note here said "~26% of hospitals, expect a lot of rose". That was
measured against the two tabs pooled and it flattens the difference: it is right
for Orthopedics and actively misleading for Health, where a matched hospital
almost always yields a real looked-up price.

The binding constraint on the Summary tab is **density, not matching**. Only 4 of
176 accounts carry ≥20 prices and 18 carry ≤3; the tab reads as a set of
negotiated exceptions per account rather than a price schedule. Matching cannot
fix an account with four prices in it — a fuller schedule out of SAP is the only
thing that would.

One caveat before anyone acts on the 9%: it is a property of the *list*, not of
real tickets. The list is concentrated — `UPUUX` is priced at 140 of 176
hospitals, `MTUUX` 96, `MLUCX` 88, `UFCR` 74, and **8 items carry 47% of all
priced cells**. If real tickets are dominated by those, the effective hit rate is
far better than 9%. That is answerable from prod (`learning_price`, 2,410 facts,
plus `line_items`) and is worth measuring before investing anywhere else.

`HOSPITAL_ALIASES` is the only lever that raises *green* rather than rose. It is
deliberately still a code dict; the run summary lists every unmatched and
ambiguous hospital, so the loop is to run it and feed back the names that
actually appear on tickets.

**5. Confidence baseline after the effort drop.
Extraction moved from effort `high` (the unset default) to `medium` in 2.12.1.
The regression signal is `pct_confident` in History → "Getting better over time",
which is a per-day series — so the pre-2026-09-20 days *are* the baseline and can
be read retroactively. If it sags over a week of real tickets, put `vision.py`
back to `high`; it's a one-line change.

**6. Verify `Inits` on a real Maxx Health ticket.** — *not yet done*
Before 2.12.2 this came back blank on every MH ticket (wrong region cropped).
2.12.2 is live, so it's unblocked: one Debug Console run against an MH ticket
confirms both halves at once — the right region masked in the stored image, and
the initials populated in column D.

---

## Decisions worth not re-litigating

### Measure it in production, or keep guessing (2.30.0)

Two OOM diagnoses in two days, both from reading code, both shipped as the
answer, and the failure came back after each. The fixes were real — the
measurements behind them hold — but neither was demonstrably Ashesh's failure,
because **nobody could see memory move on the box.** An OOM kill leaves no
traceback: the process stops, Docker restarts it, and the log tail you get
afterwards is a healthy process doing normal work.

`app/memlog.py` logs RSS and the per-thread delta at every heavy stage:
`ingest.decoded`, `process.image_loaded`, `process.barcodes_done`,
`process.vision_done`, `batch.tickets_done`, `batch.workbook_built`,
`pdf.page_rendered`. The last `mem ` line before a restart names the stage that
was running when the kernel fired.

**Deliberately always on, not behind a flag.** The failure arrives without
warning and kills the process outright, so there is no moment at which anyone
could turn tracing on first — by the time you want the data, the run that would
have produced it is over. One read of /proc/self/statm costs microseconds.

`/diag` also reports `rss_mb` / `peak_mb` against the 3 GB container limit.

### A rung is asked only for what is still red (2.39.0)

2.38.0 left this as the biggest remaining lever: every rung re-read the whole
ticket and returned the whole JSON even when one cell was red, because
`USER_INSTRUCTION` was static on all three. `narrowed_instruction()` now names
the still-empty fields, and `process_ticket` passes the gaps as they stand when
each rung's turn comes — not the set the ladder started with. A ticket where
the primary missed the surgeon and a price, and Sonnet reads the surgeon, asks
Opus about the price alone.

**OMIT, not null — that distinction is the entire saving, and I had it wrong
first.** The initial instruction asked for `null` in the unasked fields.
Measured on a realistic response, that is **90-92% of the full JSON**: the
`{"value": null, "confidence": "low"}` wrapper plus the key costs nearly what a
real answer costs. Omitting the keys outright instead:

| Ticket | Full response | One line field | One header field |
|---|---|---|---|
| 3 lines | ~357 tok | ~50 | — |
| 6 lines | ~577 tok | ~95 | ~36 |
| 10 lines | ~870 tok | ~155 | — |

Omission needs nothing downstream, which is why it is safe to ask for:
`merge_reads` already treats a missing key as "no opinion", because
`_first_non_null` runs over the union of both reads' keys and a `.get` miss
returns None.

**What is NOT measured is the thinking,** and that is the part that would
actually matter. These models bill thinking as output and it dwarfs the written
answer, so the hope is that a model asked for one cell deliberates over one
cell. That is a hypothesis. **The written JSON above is the only thing that has
been counted** — the real per-call saving needs `/metrics/spend` before and
after, or a run of `scripts/effort_sweep.py`, which reports output tokens per
read.

**A latent misalignment bug fell out of doing this, and it was the real find.**
`merge_reads` paired the two reads' line rows **by position**. If the second
reader ever returned five rows where the first read six — because it skipped a
line it could not see, or, after this change, because it answered only where
the asked-for field exists — then row 0 of the second read is row 3 of the
first, and the merge writes a price onto the wrong implant. **A price on the
wrong line is worse than no price: it reconciles against the grand total and
nobody looks again.** `_merge_lines` now pairs by the `index` the model
returns, falling back to position when the indices are missing, duplicated or
non-overlapping (and logging the non-overlapping case). `index` has been in the
prompt's Shape block since 2.17.0 and was read by nothing until now.

That bug was reachable before this release, not created by it. The narrowing
would have made it likely rather than possible.

**Tests.** `tests/test_narrowed_reads.py` is 19 cases, and the ones that matter
are the pairing ones — a short second read, omitted top-level keys, a line
carrying only an index, duplicate indices, non-overlapping indices, string
indices, and a line only the second read saw.
`test_the_gap_set_shrinks_between_rungs_so_opus_is_asked_for_less` is the
saving stated as a test. 618 passed, 2 skipped.

**Not done:** nothing here has been run against a real ticket. The merge
behaviour is covered by unit tests, but whether a narrowed instruction makes a
model read a price *better, worse or the same* is unmeasured, and that is the
risk worth naming — it is the one change in 2.38.0/2.39.0 that touches what the
model is asked to do rather than only what it costs.

### Where the tokens actually go, and the one lever on it (2.38.0)

Ashesh asked whether we use tokens efficiently, saying we keep hitting token
limits. **Those were spend caps, not token limits** — the OpenRouter $25
workspace budget and an Anthropic 403. Nothing here is near a context limit:
the largest request the app sends is ~6,400 input tokens against a 1M window.

**The profile, priced against the published rates fetched 2026-12-31.** Input
per Anthropic call is fixed and small: ~4,784 image tokens + ~1,624 system
prompt + 15 instruction. Per 1,000 reads, varying only the output length:

| Rung | 800 out | 1,500 out | 3,000 out |
|---|---|---|---|
| Sonnet 5.5/5.6 ($2/$10) | $17.76 | $24.76 | $39.76 |
| Opus 5.5/5.6 ($4/$20) | $35.52 | $49.52 | $79.52 |

Against **$1.19 per 1,000** for the primary qwen read. One escalation is
15-65x the primary, so **~90% of the bill is the ladder** and output tokens are
40-75% of each escalated call. 2.35.0 spent its effort on the image, which is
~10% of the bill and, as it turns out, capped anyway (below).

**So effort is the lever, and it is now `VISION_EFFORT`.** `high` was
hardcoded from 2.20.0. It is a deliberate raise — `medium` is the default on
Opus 5.5/5.6 and Sonnet 5.6 — and effort scales thinking, which is billed as
output. The default is unchanged, so this release moves no bill by itself.

**It was NOT lowered, and that is the point.** Published curves differ by a
factor of several between workloads: on coding, Sonnet 5.5 at `medium` scored
~7 points below `high`; on research, `low` to `high` moved a rubric score
54.5 -> 57.7 for 3x the money. Reading fixed fields off a form into a fixed
JSON schema is measured nowhere. Two OOM fixes in this project shipped on
inference from reading code and the failure came back each time; lowering
effort on the same reasoning would cost accuracy on the invoice figures. So
`scripts/effort_sweep.py` exists instead: same real tickets, each level,
repeats, reporting cost against what each level actually read. **"The curve is
steep, keep high" is a successful run of it.**

The sweep refuses to spend without `--yes`, prints an estimate first, refuses
to write its output inside the repo (the files carry read prices, surgeon,
hospital, dates — `.gitignore` blocks ticket *images*, not that), and drops
patient initials unless asked. It grades level-vs-level agreement by default
because there are no golden answers for these tickets; `--golden` scores
properly against hand-checked values, and only that can show a level reading
*better*.

**Correction to 2.35.0: `VISION_MAX_EDGE=2400` does not reach the Anthropic
readers.** Anthropic sizes and bills images in 28x28 patches, capped at 4,784
visual tokens per page. A letter-aspect ticket hits that cap at ~2,180px on the
long edge (1685x2180 = 4,758 tokens; 1855x2400 = 5,762, over). The API
downscales to the cap before reading, so the rungs see ~2,180px — about 17.2px
of glyph height, not the 18.9 recorded in 2.35.0. Above ~2,180 the setting
costs nothing extra and gains nothing there. The long-edge limit is 2,576px but
the token cap binds first. **qwen has its own limits, so the primary read is
unaffected and the 1600 -> 2400 REF measurement stands for it** — which is the
read that measurement was taken on. No code change: the setting is right, the
note about it was wrong.

**Levers deliberately skipped, so nobody re-litigates them.** Prompt caching is
already correct *and already exhausted* — the prefix is ~1,624 tokens, so
read-vs-write is fractions of a cent, and the input is a unique image per
request, which can never cache; the usual #1 cost lever does not apply to this
workload. The Batch API is 50% off everything and genuinely fits a nightly run
nobody waits on, but the ladder is sequential and interleaved with assembly,
OpenRouter has no equivalent, and at ~100 tickets/day the ceiling is a few
dollars a month — revisit at 10x volume. A Haiku rung is 1/20th of Sonnet but
unlikely to read what qwen missed; both are small models. Lowering `max_tokens`
truncates mid-JSON, which is the 2.20.0 failure.

**Open threads.** (1) The escalation rate is still a guess — `/metrics/spend`
has the real split and would turn the "~90%" above into a measured number.
(2) Every rung re-reads the whole ticket and returns the whole JSON even when
one cell is red; `USER_INSTRUCTION` is static on every rung. Naming the still-
empty fields would cut output tokens, the dominant cost, without touching the
image. (3) Sonnet 5.6 and Opus 5.6 are the same price as the 5.5 models, so
moving up is free capability — but the VPS `.env` pin blocks it, and Opus 5.6
requires 30-day data retention, which is a PHI-posture decision.

### Triage where the problem appears (2.37.0)

The guides from 2.36.1 are documents, and a document is somewhere else. The
person who needs the triage is already looking at the screen where it went
wrong, so the first layer of it now lives in the "How this works" panel at the
top of the page, as nested `<details>` — seven things that commonly go wrong,
each opening to what it means and what to do.

Aimed at the USER, not the controller: the split is roughly "what can I do
about this myself" versus "what do I report". Three of the seven end in "you
can fix this yourself" (retry the upload, wait, raise the scanner resolution),
two say "this is normal, carry on" (coloured cells, a two-minute batch), and
the last is what to tell the controller when none of them fit.

Two entries earn their place more than the rest:

* **"The sheet is covered in red and amber"** — the commonest thing reported as
  a fault is the review step working. Saying so on the screen is cheaper than
  saying it once per person.
* **"Lot and Expiry keep coming back blank"** — names the scanner, at
  300-400 DPI, as something the reader can change at source. That is the
  largest accuracy lever anyone has, and it is not in the app.

Checked in a real browser rather than by reading the markup: all seven render,
nested `<details>` work inside the existing one, no console errors. The global
`ul, ol { list-style: none }` reset was eating the list markers inside them, so
those are restored locally.

### Guides for the two people who are not me (2.36.1)

`docs/USER_GUIDE.md` for the people running tickets, and
`docs/CONTROLLER_TRIAGE.md` for the controller, who is first line when someone
says "the system is down".

The triage guide is the one with leverage. The pattern this week was a generic
report arriving a day late, and most of the round trips were spent establishing
facts the app can already answer: is the server up, is the AI reader reachable,
did the file arrive whole, is the batch slow or stuck. The guide is browser-only
— no terminal, no password — and turns the report into one specific sentence:

* a 60-second check in a fixed order, stopping at the first failure
* a table per failure mode, mapping each message the app can now produce to
  what actually happened and who fixes it
* which things are **normal and need no escalation** (amber cells, a two-minute
  batch, a one-off retry), because escalating those is its own cost
* a copy-paste report template, with "attach the file" — the five "corrupt"
  PDFs were settled in minutes once the files arrived
* "don't send patient names, DOBs or MRNs; error screenshots are fine"

**It also corrects a false compliance claim.** `README.md` ("No patient data,
ever. The patient sticker is masked at ingest") and `PROJECT_OVERVIEW.md`
(principle 5, "This is a hard line, not a best-effort") have both been wrong
since 2.19.0, when the mask was removed. Anyone reading either to answer a
HIPAA question would have been misled. Both now state what is true, point at
`CLAUDE.md` as the live account, and note that the default reader has no BAA.
The README also still described the reader as Claude; it has been OpenRouter by
default since 2.21.0.

Both older design documents now carry a banner saying they describe the design
as first drawn and have drifted, and that the work log wins where they disagree.

### The two settings that are a business judgement became levers (2.36.0)

`VISION_MAX_EDGE` and `BARCODE_EXTRA_SCALES` are not like the rest of
`app/config.py`. An API key or a bucket name is set once by whoever runs the
server. These two are a standing judgement about **how much accuracy is worth
how much money and how much waiting**, they are worth revisiting when a
month's spend or a week of blank columns suggests it, and until now moving
either meant a terminal, an `.env` edit and a redeploy. That is the wrong gate
on that decision.

They are now a panel in Reference: a slider for the picture size and a
checkbox for the second barcode pass. Stored in `app_settings`, the same
key/value table the notification settings use, so **no migration**.

**Precedence is inverted for these two keys, deliberately.** CLAUDE.md's rule
is that `.env` beats the code; here the panel beats `.env`, which beats the
code, because a lever that silently lost to a config line would be worse than
no lever. The API reports `source` per lever and the screen says which is
winning ("These are set here, and override the server's own settings").

The panel shows what a choice costs *before* it is saved, using the same
arithmetic the server uses so the preview cannot disagree with the result:

* picture size -> glyph height of a REF line (1600 -> 12.6px, 2400 -> 18.9px),
  turning red below 15px, and dollars per thousand tickets scaled by area
* second pass -> "about a quarter more barcodes, roughly 12 seconds a ticket"

Guardrails, because these decide whether tickets are readable at all: the
bounds are 1200-3600 and a refusal explains itself ("Below that the small
print on a label stops being readable; above it the cost climbs with no
measured gain"). A stored value out of range, or one that is not a number, is
logged and ignored rather than obeyed. And a datastore failure falls back to
the configured value — a preference lookup must never be the thing that stops
a batch, which is the whole lesson of the storage week.

### The sizing that DID matter was the picture the model gets (2.35.0)

Ashesh asked again for automatic sizing. Five things were measured and ruled out
first, and then the sixth was the one that mattered.

**Ruled out, with numbers:**

| idea | result |
|---|---|
| render at the page's native resolution | **worse** — 5→4, 4→2, 3→2, 4→3 codes |
| pick a better render size | not a curve: 2400/3200/4000/4800 gave 1/1/3/1 on one file |
| crop away margins and rescale | content is already **75-100%** of the page |
| pool a contrast (CLAHE) variant | **+0 codes** |
| pool a sharpened variant | **+0 codes** |

After 2.34.0's pooling, all five real tickets sit at 4-5 codes and nothing
further moves them. Barcode-side sizing is finished; we appear to be finding
every code present.

**The one that mattered: `VISION_MAX_EDGE`.** It was a hard-coded 1600 on the
reasoning that "every provider downsamples a large image anyway, so uploading
more buys no accuracy". That was never measured, and the arithmetic does not
support it. A letter page at 1600px puts a REF line at about **12.6 pixels** of
glyph height — the bottom edge of reliable OCR — and every ticket arrives at
exactly that size, because the cap is on the long edge and tickets are all
roughly letter-shaped. It is the obvious candidate for the real misread Ashesh
hit: `MO-MSFC-52/MF` read as `MO-MSC-52/MF`, one character dropped.

    1600 -> ~12.6px      2400 -> ~18.9px      2800 -> ~22px

Default is now 2400, configurable (`VISION_MAX_EDGE`). Cost, since tokens scale
with area: **$0.53 -> $1.19 per thousand tickets** on the open-weight reader,
and $0.005 -> $0.012 per *escalated* ticket on Sonnet. The spend panel shows it.

`for_vision` also takes `native_edge`: where a PDF page box has stretched a
1551px scan across a 6211px render, sending 2400 of those pixels is paying for
1551px of information blown up. **Not yet wired for PDFs** — `process_ticket`
loads the stored image and no longer knows what the original scan was, and
carrying it needs either a migration or a change to what gets stored. The
parameter exists and is tested; the accuracy half of this release does not
depend on it.

**What is NOT claimed:** that 2400 fixes the REF misread. That needs a real
model call on a real ticket, which cannot be run from here. The arithmetic and
the observed error agree, the lever now exists, and the Debug Console A/Bs it
in two minutes.

### There is no right size to render at — pool instead (2.34.0)

Ashesh asked for a feature letting users resize PDFs to our requirements. The
measurements say the requirement does not exist, and that something better
does.

**First: rendering at the "correct" size is WORSE.** A 30 x 41 inch page box
holds a 2160 x 2908 scan — rendering it at its native 72 DPI, rather than the
capped 156, decodes *fewer* codes:

| file | at current scale | at native scale |
|---|---|---|
| MO19781-A | 5 | 4 |
| MO19791-A | 4 | 2 |
| MO19768-A | 3 | 2 |
| MH14678-A | 4 | 3 |

Upsampling adds no information and still helps, because interpolation smooths
the module edges the decoder is looking for.

**Second: there is no best size.** Sweeping the render size is not a curve:

```
                2400  3200  4000  4800  5600  6400
MO19791-A          1     1     3     1     3     1
MO19768-A          3     2     2     1     2     4
MH14660-A          1     3     3     1     1     3
```

Which codes a pass finds is decided by how the module grid lands on the pixel
grid, which is close to a coin toss. The best size for one file is the worst
for another, so no requirement anyone could impose on an upload would fix it.

**So pool, rather than choose.** Measured at the resolution the app really
renders at:

| | codes | time, 5 tickets |
|---|---|---|
| today, one pass | 17 | 63s |
| **+1 pass at 0.6x** | **21** | 127s |
| +2 extra passes | 21 | 191s |

One extra pass is the whole win; a second adds nothing. Rescaling the image
already in hand is as good as rendering again (measured identical), and
rendering was never the cost — the decode pass is, at ~12s a ticket.
`BARCODE_EXTRA_SCALES` (default `0.6`) trades those codes back for the time.

This is the same lesson as 2.24.0's two-region pooling, one level up: when a
pass is unreliable in a way you cannot predict, run another and take the union.

### The 2.33.0 oversized-page warning was wrong

It warned on the declared PAGE SIZE and told people a 30 x 41 inch page had
been read at 156 DPI instead of 400, implying lost detail. The opposite is
true: that page holds a 2160 x 2908 scan, so 156 DPI over 30 inches already
renders MORE pixels than the scan contains. Nothing was lost, re-scanning at
letter size would not have helped, and **that file decoded more barcodes than
any of the other four.** A shipped message was sending people to fix a file
that was fine.

An oversized page box costs memory, which `MAX_RENDER_PIXELS` handles. It does
not cost accuracy. What limits a ticket is the scan inside it —
`scan_resolution()` reads the embedded image's pixel size, and the warning now
names that and says a scanner setting is what changes it. Of the five real
files, the three with scans under 2000 px on the long edge are mentioned and
the two above are not.

### Why all five said the same thing (2.33.0)

Ashesh asked why every one of the five showed "couldn't upload" with the same
message. It is a reporting bug, and it means **we never knew they failed for
the same reason**:

```js
const detail = failed.find((t) => t.error)?.error;   // the FIRST one
`${pluralize(failed.length, "photo")} couldn't be uploaded — ${detail}`
```

The card took the first failing file's message and printed it once for the
whole batch. Five files could have failed five different ways and it would
read exactly as it did. So "5 photos couldn't be uploaded — PDFium: Data
format error" was **one file's reason, attributed to all five.**

Now one line per file, each with its own reason.

### An oversized page is not a failure, and must not be silent (2.33.0)

MO19781-A.pdf declares a 30 x 41 inch page. It extracts fine — the cap renders
it at 156 DPI instead of 400 — but 2.24.0 measured that 200 DPI loses
DataMatrix codes that 400 DPI reads. So Lot and Expiry quietly come back blank,
somebody types them in by hand, and nobody learns that re-scanning would have
filled them. The failure mode is silent degradation, which is worse than an
error because it never asks for attention.

`pdf.quality_warnings()` warns below `BARCODE_MIN_DPI` (300 — from the 2.24.0
measurement, not from taste), naming the size in inches, the DPI it had to drop
to, what that costs, and what to do. Measured against the real files: the 30x41
and the 17x22 warn; the three letter-size ones do not. Crying wolf on an
ordinary ticket would train people to ignore it.

The note goes on the **ticket** as well as the upload card, because the card is
gone by the time somebody is looking at the blank column.

### The five "corrupt" PDFs were not corrupt (2.32.1)

Ashesh sent the actual files. Every one of them is fine:

| file | bytes | `%PDF-` | `%%EOF` | opens |
|---|---|---|---|---|
| MO19781-A.pdf | 1,025,073 | yes | yes | yes |
| MO19791-A.pdf | 284,306 | yes | yes | yes |
| MO19768-A.pdf | 739,016 | yes | yes | yes |
| MH14660-A.pdf | 274,821 | yes | yes | yes |
| MH14678-A.pdf | 292,072 | yes | yes | yes |

All five open on pypdfium2 **4.30.0, 5.0.0 and 5.15.2**, and all five go
through `/images` end to end on current `main`, 2.6 MB in one request, peaking
at 750 MB. So neither the library version nor the pipeline is the fault, and
**2.32.0 did not fix this** — it only gave the failure a better name.

The bytes that reached the server were not the bytes that left the browser,
and nothing on the server could tell the difference. So the browser now sends
a manifest of each file's size with the upload, and `/images` compares it with
what it received:

    upload MO19781-A.pdf: SHORT — 1025073 bytes declared, 512536 received (50.0%)

and the person is told *"only 512,536 of 1,025,073 bytes arrived — 512,537
were lost on the way here. The file itself is fine; the upload is what failed,
so try it again."* A file known to be short is not parsed at all, because
reading half a PDF can only produce a misleading answer about a good file.

The manifest is optional throughout — curl, a stale cached page and most of
the tests post without one, and a malformed one is logged and ignored. A
diagnostic must never become a reason an upload fails.

**Still unknown: where the bytes go.** Candidates are the client network
(users are remote), Traefik, and the browser itself. The next failing upload
will say which side lost them, which is the thing nobody could see.

### What these files DID confirm: the 2.29.0 memory fix was right

The same five tickets settle the November outage, which until now rested on a
synthetic reproduction:

| file | declared page size | at 400 DPI |
|---|---|---|
| **MO19781-A.pdf** | **30.0 x 41.1 in** | **197 MP, a 789 MB bitmap** |
| MH14660-A.pdf | 16.8 x 21.5 in | 58 MP, 231 MB |
| MO19768-A.pdf | 8.5 x 11 in | 15 MP, 60 MB |

A 30 x 41 inch page for an ordinary ticket is exactly the scanner behaviour
`MAX_RENDER_PIXELS` was written against, and here it is in production traffic.
On the pre-2.29.0 code — every page held in a list, four uploads in parallel —
this batch alone is multiple gigabytes. The caps fire on the real files
(`rendering at 156 DPI instead of 400`, `decoded at 1/2`) and the whole batch
peaks at 750 MB.

### "Data format error" told nobody anything (2.32.0)

Five tickets failed to upload at once, two hospitals' prefixes, all with:

```
Could not process the request: Failed to load document (PDFium: Data format error)
```

That is PDFium's own wording and it is useless: the same string comes back for
a file cut off in transit, a file that was never a PDF, and a damaged one.
Three different faults — the network's, the sender's, ours — one message.

Measured which inputs produce it:

| input | PDFium |
|---|---|
| intact file | opens |
| truncated to 50% or 90% | **Data format error** |
| missing the last 20 bytes | opens |
| `%PDF-` header only | **Data format error** |
| leading whitespace before the header | opens |

So it is mostly truncation, and **the discriminator is the end of the file**:
every valid PDF closes with `%%EOF`. Bytes that start `%PDF-` and do not end
`%%EOF` were cut off. `pdf.diagnose()` now says which case it is, with the
size, and what to do — retry the upload, or re-scan the file. `/images`
reports it per file; `/debug/trace` returns 400 (the file is the problem, so
retrying the same bytes fails the same way) rather than a bare 500.

**What this is NOT, checked before changing anything.** The pipeline itself is
fine: a 1.9 MB two-page scanned PDF goes through `/images` end to end here,
both on pypdfium2 4.30.0 and on 5.15.2. Starlette's 1 MB `max_part_size` does
not truncate file parts — tested at 1.1, 4.5 and 11.2 MB, all received whole.
So the bytes really were short by the time they reached us, and the new
message is what tells us where next time.

**Both suspect libraries are now pinned.** `pypdfium2` was unpinned while
releasing often (5.11 through 5.15.2 within weeks), and `COPY requirements.txt`
is its own Docker layer — so the version deciding whether a customer's PDF
opens depended on when that layer last rebuilt. `supabase` was unpinned for the
same reason and had already cost a day through `ClientOptions` vs
`SyncClientOptions`. Both ends of each range are verified, not guessed: the PDF
suite passes on 4.30.0 and 5.15.2.

### Five theories, all wrong: the storage stall was transient (2.31.1)

The A/B that was supposed to confirm it disconfirmed it:

```
http2=True:  FAIL ReadTimeout in 25.0s
http2=False: FAIL ReadTimeout in 25.0s
```

HTTP/1.1 fails identically, so flow control is not the mechanism. That is the
fourth wrong theory about this one failure — payload size, path MTU, a stale
keep-alive pool, and HTTP/2 — every one of which fitted the evidence available
at the time. The entry below is kept because the reasoning is on the record,
but **its conclusion is false.**

2.31.0 did fix it in the app: a debug trace stored its image and extracted six
lines. 2.31.0 changed **two** things, and only one of them can be the reason:

1. HTTP/2 off — disconfirmed by the A/B above.
2. `SyncClientOptions` finally applying, which raised the storage timeout from
   storage3's 20s default to 30s.

The second is the better fit, and it reframes the whole failure. **Every
failure landed at exactly the timeout** — 20.1s, 20.0s, 20.0s, then 25.0s twice
in the A/B. A hang does not do that; a hang lands wherever the timeout happens
to be *because it never completes*. Landing exactly on 20 and then exactly on
25 is consistent with a transfer that was still going and got cut off.

**And that was wrong too.** The rate log from 2.30.2 answered it:

```
storage upload ok in 2.5s: ...363KB (148 KB/s)
storage upload ok in 1.9s: ...297KB (159 KB/s)
```

~150 KB/s is healthy. The same 293 KB that timed out five times at exactly
20.0s now completes in under two seconds. So it was not slowness being cut off
either — it was a real stall, and it **cleared on its own**.

Five theories, all disproved by measurement: payload size, path MTU, a stale
keep-alive pool, HTTP/2 flow control, and a slow transfer hitting the timeout.
The honest conclusion is that the stall was **transient and on the Supabase
side**, and nothing in this repo caused it or fixed it. It can come back.

What the week did leave behind, and what to use when it does:

* **Every upload logs its size, elapsed and rate** — which is what finally
  ended the guessing, and did it in one line.
* **The timeouts actually apply now** (they never did before 2.31.0). This
  still matters at 150 KB/s: a 2.2 MB stored photo takes ~15s, which was
  uncomfortably close to storage3's 20s default and is comfortable at 30s.
* **Bounded retries** (`max_seconds`) and no nested loops, so a stall costs
  seconds rather than ~100.
* **A named error** instead of "Internal Server Error".
* **`scripts/diagnose_storage.py`** — does Storage answer a small request,
  where is the size cliff, is a 293 KB POST slow to every host or only to
  Supabase. One run partitions it instead of one guess.

`scripts/diagnose_storage.py` partitions the remaining possibilities in one
run — does Storage answer a small request, where is the size cliff, and is a
293 KB POST slow to every host or only to Supabase.

**Not caused by the model work.** Ashesh asked, reasonably, since it coincided.
2.27/2.28 touched `config.py`, `modelnames.py`, `run.py`, `vision.py`,
`app.js`, `version.py` — never `db.py` or `storage.py`, which nothing touched
until 2.30.1. `requirements.txt` has not changed since 2.21.0, so the pip layer
stayed cached and no dependency drifted. And the box was running **2.26.1**
when the failures began, so the weekend code was not deployed yet.

### HTTP/2 flow control was eating every upload (2.31.0) — CONCLUSION DISPROVED, see above

Three probe uploads of 293 KB, on a freshly restarted container:

```
storage upload FAILED after 20.1s: redacted-images/probe-0.jpg 293KB (ReadTimeout)
storage upload FAILED after 20.0s: redacted-images/probe-1.jpg 293KB (ReadTimeout)
storage upload FAILED after 20.0s: redacted-images/probe-2.jpg 293KB (ReadTimeout)
```

**Exactly the timeout, every time** — that is what waiting looks like, as
opposed to failing. And reproducible on demand, which every earlier theory
was not.

`storage3` constructs its httpx client with **`http2=True`**. HTTP/2 opens a
stream with a 65,535-byte flow-control window: a POST body larger than that
stalls after the first 64 KB until the peer sends a WINDOW_UPDATE. That update
was not arriving, so httpx sat until the read timeout.

Every fact fits, including the ones that killed the earlier theories:

| | |
|---|---|
| 293 KB fails, 2.2 MB fails | anything over 64 KB; size beyond that is irrelevant |
| fails at exactly 20.0s | waiting, not erroring |
| fails on the FIRST call after a restart | not a stale pooled connection |
| postgrest queries succeed all day | they are under 64 KB |
| `curl` answered in 0.17s | rejected at auth — the body was never sent |
| MTU clean (1472 DF), RTT 1.6 ms | the network is healthy |

The app now supplies its own `httpx.Client` with `http2=False` and explicit
connect/read/write timeouts. `SUPABASE_HTTP2=true` puts it back, because the
A/B is one call either way and this should not need a code change to test.

**And the reason this took a day longer than it should have:** 2.30.1 passed
`ClientOptions` where `SyncClientOptions` was required. They are different
classes and only the sync one carries the `storage` field, so it raised,
`except Exception` swallowed it, and the handler logged

    could not set Supabase client timeouts (...); using the library defaults

which reads like a harmless note. It was not. It meant none of the transport
settings applied in production — and crucially, that the fallback left HTTP/2
**on**. The handler now says that out loud, and a test asserts the settings
reach the client rather than asserting the setting exists, which is the check
that would have caught it.

### Nested retry loops, and what the memory log actually showed (2.30.2)

The instrumentation from 2.30.0 earned its place on the first failing run:

```
mem stage=ingest.start   rss=177MB  file=mo19282-a_1024.jpg bytes=290301
mem stage=ingest.decoded rss=184MB  px=1MP
mem stage=ingest.start   rss=184MB  file=mo19282-a_1024.jpg bytes=290301
mem stage=ingest.decoded rss=189MB  px=1MP
... x4, and `ingest.stored` never appears
```

Three facts, none of them inferred:

1. **RSS peaks at 212 MB.** Not memory. Three OOM fixes went in and the box is
   nowhere near its 3 GB ceiling on this workload.
2. **The file is 290 KB and decodes to 1 MP.** A 290 KB upload failing needs
   20 KB/s to have succeeded, so the connection is **hanging, not slow** —
   payload size and the storage timeout are both ruled out as causes.
3. **`ingest.start` appears four times for one file.** That is a bug I shipped
   in 2.30.1.

**The nested retry.** 2.30.1 gave the upload its own retry loop and left the
caller's `transient.retry(ingest_image, ...)` in place. `StorageUnavailable`'s
message ends "(ReadTimeout)", `is_transient()` matches on TEXT as well as type,
so the outer loop classified an already-given-up failure as worth retrying and
re-ran the whole ingest four more times, three uploads apiece — twelve uploads
and ~100 seconds for one failure.

An exception can now veto with `retryable = False`, checked before anything
else. The general mechanism matters more than this instance: the text
classifier will do this to any layer that wraps a retried failure, and the next
person to add an inner retry loop needs a way to say "already tried" that does
not depend on wording.

**Storage got its own timeout** (30s) rather than sharing postgrest's 15s. An
upload moves megabytes, a query moves kilobytes. Sharing one number was my
mistake in 2.30.1 and could only ever cut off a working upload — it was not the
cause here, by fact 2 above.

**Every upload is now timed and sized in the log**, success or failure, so
"it timed out" becomes "290 KB did not complete in 30s" — which distinguishes a
hanging connection from a slow one, and those have different fixes.

**Still unexplained: why a 290 KB PUT to Supabase Storage hangs at all** while
postgrest queries on the same host succeed throughout. Leading candidates, in
order, none confirmed: a broken path MTU (small requests pass, a body that
needs to be fragmented stalls); IPv6 egress that resolves but does not carry;
Supabase Storage itself. A plain `curl` upload from the VPS separates our code
from the network and is the next step.

### The 2+ minute trace was the storage write, not the reading (2.30.1)

**Correcting the entry below, which was wrong.** I attributed a 2+ minute
debug trace to the barcode passes plus 2.28.0's three vision calls. The
traceback says otherwise, and it is upstream of all of it:

```
main.py:920 _run -> transient.py:67 retry -> run.py:83 ingest_image
  -> storage.py:76 put_object -> httpcore.ReadTimeout
```

`put_object` runs **before** any barcode or model work, so the two minutes and
the 500 were one event, not two. The barcode measurements below are real; they
are just not what Ashesh was waiting on.

What actually happened, and the arithmetic is the whole story:

* `create_client()` was called with **no options**, so storage3 kept its own
  `DEFAULT_TIMEOUT` of 20 seconds. "How long may one call hang" had two
  different answers (postgrest's and storage3's), neither of them ours.
* `transient.is_transient()` **does** match `ReadTimeout` — by type name and by
  the text "timed out". So the retry fired, as designed.
* And that is why it was slow: 4 attempts x 20s + backoff ~= **84 seconds**,
  then the last exception re-raised as a bare `Internal Server Error`.

The retry working correctly is what made it slow. An attempt count bounds the
load on the server; it does not bound what a person waits. So `retry()` gained
`max_seconds`, a wall-clock budget: the count protects the server, the budget
protects whoever is watching the spinner.

A second endpoint (`reference_status` -> `masters_freshness`) timed out against
Supabase at the same moment. The client is **one shared instance across every
worker thread**, so a stuck connection is everyone's stuck connection — the
same family as the GOAWAY contention 2.22.0 fixed, a different exception type.

Two other things came out of that traceback:

* **The ticket row was created before the upload**, so a hung upload left a
  half-made row behind — one per retry attempt, four per failed upload. The
  image is written first now, under its own uuid (nothing derives the path from
  the ticket id; everything reads `source_image_path`), and the row is created
  only once there are bytes for it to point at.
* **`/debug/trace` returned a bare 500.** Now `StorageUnavailable` -> 503 with a
  string `detail` that says what failed and whether to retry — the house
  pattern from 2.20.0, for exactly the same reason.

### Where two minutes goes on a distributor form (2.30.0)

**Superseded as an explanation — see the entry above.** The measurements stand
and the latency is real, but it was not what Ashesh was waiting on.

Ashesh asked whether a 2+ minute debug trace was normal. Measured on the real
sideways HCA form:

| | |
|---|---|
| whole-page barcode pass | **12.4s** |
| grid-crop barcode pass | **12.2s** |
| vision reads | up to **three** |

The barcode number is a floor, not a worst case: `_raw_payloads` falls through
`_SHRINK_LADDER` on a miss, each rung with a 12-second timeout, so a pass that
finds nothing costs ~36s and the two passes together can reach ~72s before any
model is called.

And the three vision reads are **2.28.0's doing**. The escalation ladder turned
one re-read into two, and this form is exactly the case that triggers both: its
Unit Price column is blank on the page, so the cell is red after the primary
read, red after Sonnet, and red after Opus. The 251-re-reads-250-still-empty
measurement said this would happen; what it did not say was that the latency
would double along with it.

Not changed unilaterally — Ashesh has decided the escalation policy twice and it
is his call. What changed is that the Debug Console now shows per-step
durations, so the question is answerable from the trace instead of from me.

### The cap belongs where an image is READ, too (2.29.1)

2.29.0 stopped the app RENDERING pages at 115 MP. The server kept dying,
because the oversized pages were **already stored**. A batch killed by the
kernel leaves its tickets pending; the next run picks the same ones up and dies
again. The loop had nothing to do with what was uploaded next — an upload
arriving mid-kill just inherited the 502, which is why an ordinary phone photo
still came back as "Bad Gateway".

Measured, on a stored 115 MP page:

| | peak |
|---|---|
| decode one | 744 MB |
| three at batch concurrency (`run_batch` uses 3 workers) | **2143 MB** |
| cap applied AFTER `decode_image` | 2018 MB — a 6% saving, i.e. nothing |
| decode at a reduced scale (`IMREAD_REDUCED_COLOR_N`) | **608 MB** |

The middle row is the point worth keeping. `cap_pixels(decode_image(data))`
looks like the fix and is not: the full array is allocated before anything is
saved, and the allocation IS the cost. libjpeg can scale during decoding, so
`decode_image(data, max_px=...)` probes at 1/8 (115 MP comes back as 1.8 MP),
picks the smallest reduction that fits, and the big array never exists.

Applied at **both** ends — `ingest_image` so nothing oversized is stored again,
and `process_ticket` so the ones already stored stop killing the box. A test
asserts both call sites, because either one alone leaves the failure in place.

`MAX_IMAGE_PIXELS` is 30 MP, the same number as `pdf.MAX_RENDER_PIXELS`, and it
is a survival limit rather than tidiness: a 24 MP camera, a 400 DPI letter page
and every phone photo pass through untouched. Checked against barcode quality
on a real 115 MP page — 5 codes at full size, 6 after the cap, because
different scales catch different codes, which is the same thing 2.24.0 found
when it pooled two passes.

### The render scale is capped on the PAGE, not on the DPI (2.29.0)

On 2 November the host OOM killer took uvicorn out **five times in twenty
minutes**, at ~5.3 GB RSS each time, on a 7.9 GB box with no swap. Every
request in flight got a 502 from Traefik, so what Ashesh saw was *"We couldn't
upload your tickets — Bad Gateway"* on a perfectly good photo. The upload was
not the cause; it was just what was in flight.

The cause is one line: `scale = dpi / 72`.

That multiplies whatever page size the PDF **declares**, and the declared size
is the file's, not ours. A scanner app will happily emit a page box of 23 x 30
inches for an ordinary letter-size ticket. At 400 DPI:

| | |
|---|---|
| letter 8.5 x 11 | 15 MP, 60 MB bitmap |
| a declared 23.6 x 30.6 | **115 MP, 462 MB bitmap, ~1.2 GB peak for ONE page** |

`pdf_to_page_images` then held every page until the document was done, and
`/images` ingests up to four uploads in parallel. Four such files is ~7.5 GB,
which is the number the kernel saw.

Three changes, each measured on a ten-page file with those page dimensions:

| | peak |
|---|---|
| before | 1874 MB |
| + closing the PDFium bitmap instead of leaving it to the GC | 1440 MB |
| + streaming pages (`iter_page_images`) instead of a list | 1283 MB |
| + `MAX_RENDER_PIXELS` = 30 MP | **386 MB** |
| four of them at once, with the render lock | **994 MB** |

**The DPI was not lowered**, and this is the part worth not re-litigating: the
cap is on the rendered pixel count, so a letter page still renders at the full
400 DPI that 2.24.0 measured as the difference between reading three of four
DataMatrix codes and reading all four. A test pins that directly. Only a page
whose declared size is already unreasonable is scaled back, and for those the
alternative to scaling back is not a sharper image — it is a dead server.

`docker-compose.yml` now sets `mem_limit: 3g`. With no limit it is the KERNEL
that picks a victim, and it picks the biggest process, which is always us —
taking Traefik's upstream with it and making the failure look random because
`restart: unless-stopped` brought it back before anyone looked. A container
limit turns it into `OOMKilled=true` on `docker inspect`: a diagnosis rather
than a mystery.

### A ladder, not one second reader — and the 2.27.0 reversal (2.28.0)

Four weeks of production on the single-Opus escalation: between 30 September
and 28 October the flags recorded **251** `Re-read by claude-opus-5-5` events,
**250 of which still ended "still empty"**, and **229 of which were a missing
`unit_price` and nothing else**. At ~$0.036 a re-read that is ~$9/month, and
Opus filled the gap exactly once.

**2.27.0 drew the wrong conclusion from that number** and dropped `unit_price`
from `VISION_ESCALATE_FIELDS` — no re-read at all when a price was the only
gap. It was merged and reversed the same day, on Ashesh's call, and the reversal
is the better reading of the same data:

* Most of those prices are not written on the ticket, so no reader can recover
  them. That part of the diagnosis was right.
* But *some* are, and removing the field gives those up permanently. The cost
  was never the re-read existing; it was the re-read being **Opus**.

So the second reader is now a **ladder**: Sonnet, then Opus only for what
Sonnet also could not read. Sonnet is $2/$10 against Opus's $4/$20 — half, on
both input and output — so the common case (a gap Sonnet can read, or a gap
nothing can read) costs half what it did, and Opus is paid only for the
smallest set of cells anyone has had a reason to pay Opus for. Expected around
**$4-5/month against $9, estimated**, with a second look kept on every field.

The all-or-nothing same-model guard from 2.25.1 is now per-rung: a Sonnet
primary drops the Sonnet rung and **keeps** the Opus one. Refusing the whole
escalation there was over-broad.

### Model names follow the family, not a version (2.28.0)

`claude-opus-5-5` reads like a floating name and is a pin. When the next Opus
ships, a setting that says `claude-opus-5-5` keeps calling the old one and
nothing in the app says so. **Anthropic publishes no `-latest` alias** — the
ids in their catalogue *are* the aliases — so the resolution has to be done
here: `app/pipeline/modelnames.py` takes `sonnet` / `opus` / `haiku` and asks
the Models API which model in that family is current.

Three constraints, each from something that has already gone wrong on this app:

* **It never fails a batch.** Any problem reaching the Models API falls back to
  a pinned id and logs why. Losing a day's work to a *name lookup* would be a
  new and stupid failure mode.
* **It requires `image_input`.** The newest model in a family need not accept a
  photograph, and picking a text-only one would fail every ticket — the newest
  thing in the family doing it.
* **It is cached for 24h.** Not per ticket; and a container up for a month
  still notices a new release.

An exact id in a setting is still honoured as a deliberate pin, which is also
how the OpenRouter ids (`vendor/model`) pass through untouched.

**OpenRouter is deliberately NOT resolved this way.** Its catalogue is a router
with no version ordering, and which models accept images varies — auto-picking
"the newest qwen" could quietly install a model that cannot see a ticket. That
one stays pinned.

Because a family name means the model can change without anyone editing a
setting, `check_connection()` now probes **each rung** as well as the primary,
and the "Test AI connection" card names them. A rung that fails does **not**
fail the preflight: escalation improves on the primary read, so a batch that
can still be read is not stopped. And the cost estimate now prices what the API
says it **served** (`resp.model`), not what was asked for — otherwise a
resolved model would be an unpriced one.

### The cost estimate prices cache tokens (2.26.1)

Anthropic's `input_tokens` excludes prompt-cache tokens, and the system prompt
is cached on every Anthropic call, so 2.26.0 under-counted every Opus
escalation read. Cache writes are priced at 1.25x input and reads at 0.1x
(0.05x on Opus 5.5). Wider caching was considered and not done: the only
stable prefix is the system prompt, already cached; the rest of each request
is the ticket photo, which is different every call and can't be cached. The
escalation read's cost is Opus output and thinking at `high` effort, not input.

### Measure where accuracy is lost before spending on improving it

Asked how to dramatically improve accuracy, the honest answer was that nobody
knew where it was failing. Every defect diagnosed over this stretch — dropped
handwritten lines, five spellings of one entity, a clipped surgery date,
hospitals matching the wrong facility — was plumbing, prompt or reference data.
**None of them would have been fixed by a better model or a higher effort
level**, which is where the instinct points.

`corrections_audit` had recorded every human fix since 2.9.0 and nothing read it
but a per-day count. `metrics.correction_accuracy` now groups it by field, and
the split is the point:

| split | the tool... | what it implies |
|---|---|---|
| `blank` (conf `low`) | declined to guess; cell was red | a coverage problem |
| `amber` (conf `medium`) | guessed, flagged it, was wrong | calibration works, accuracy doesn't |
| `silent` (conf `high`) | **was confident and wrong** | nothing was coloured; nobody was asked |

The third column is the one to act on and the one that never existed before. It
falls out of `diff._audit_one` for free: that function sets `was_blank` for
`low` and `was_low_conf` for `medium`, so `high` is the case carrying neither
flag. Read the panel after a couple of weeks of real tickets before choosing
between the two bigger options below.

### The two bigger accuracy options, not yet built

Recorded so the reasoning isn't lost, and because both are more invasive than
anything shipped so far:

**Crop per label cell instead of sending the whole page.** The barcode path
crops `grid_region` (`run.py:162`) and scored 5/5 on a real ticket; the vision
call gets the entire page and must read the header, find every label, read every
handwritten price AND match each price to the right label in one pass.
`app/pipeline/align.py` exists solely to repair the alignment it gets wrong.
Sending each label cell with its own price box makes the alignment problem stop
existing rather than be corrected afterwards. Cost is N calls per ticket against
one; the static prompt is already cached, so this needs measuring, not assuming.

**Use the grand total as a checksum that corrects, not just flags.**
`assemble.py:488` already reconciles lines + freight against the handwritten
total and downgrades prices to amber on a mismatch — but never asks *which* line
is wrong, even when the difference names it exactly (a $175 gap was precisely
three missing pin lines). Re-reading only the implicated cell is targeted at the
highest-value, least reliable field. Anything it changes must land amber, never
high: a reconciliation that "fixes" its way to a wrong answer that happens to
sum is worse than the mismatch.

### A ticket has two kinds of line, and only one of them has a label

The right-hand column carries peel-off implant labels with barcodes. The left
carries pins, screws and instruments **written onto the form's own Ref #/
Description/Price blanks**, with no label at all. All three layers of the
pipeline assumed only the first kind existed:

1. the prompt said "for each *device label*" and never mentioned the blanks;
2. `align_vision_lines` returns one entry **per label**, so with five barcodes
   and eight vision lines the three handwritten ones were discarded before
   assembly saw them — the aligner's own docstring describes padding for exactly
   this case, it just never happened;
3. their part numbers are not in `reference_part_info` and never will be
   reliably, because disposables trail the implant master.

The ticket's own arithmetic is the giveaway: implants summed to $6,490 against a
circled $6,665, and the missing $175 was three pin lines. Labels are now padded
to the vision line count, a handwritten line keeps the description written on the
form, and an unknown part number is no longer fatal.

**The quantity convention differs too.** `(x2) 25ea` against a `Price: $50.00`
box means two items at $25 — the box holds the LINE total, not the unit price.
Reading 50 as the unit price doubles the line and breaks the reconciliation.

### What a reviewed step-5 workbook is allowed to teach

Closing the loop pays off because `db.price_suggestion` is consulted at
*extraction* time (`assemble.py:281`): a learned price fills a blank for the
same hospital, amber so it is still eyeballed, and never overrides a price read
off the ticket. So a blank filled once need never be blank again.

The risk is the mirror image, and it is why this is not simply "harvest the
file". `harvest_ticket` learns every non-blank line price unconditionally, so
pointing it at a step-5 output would teach all the estimates as facts, which
`price_suggestion` would then serve back — the tool citing its own arithmetic.
Three rules keep that from happening:

| in the returned file | learned? | as |
|---|---|---|
| value **changed** by the reviewer | yes | `correction` — authoritative, never overwritten |
| unchanged and **green** | yes | `price_list` — dropped on the next price-list upload |
| unchanged and **rose** | **no** | an estimate nobody touched is still a guess |
| blanked out again | no | rejecting a value is not asserting one |

`learning_price.source` is what makes this expressible, and it defaults to
`correction` so every pre-existing row — all of which came from the step-4
path — is marked truthfully and stays out of any purge.

**The price-list rows are cleared when a new price list is uploaded.** The list
is full-replaced monthly but `learning_price` is never purged, so without that
a learned price-list value would outlive the update meant to supersede it. Only
`source='price_list'` rows go; human corrections are untouched. This was the one
objection to learning green values at all, and clearing is what answers it.

### The run id rides in the workbook's custom properties

Step 4 has to know which run a returned file came from, and there is nowhere in
the grid to put that without the "only blank Price cells changed" validator
objecting — rightly. `docProps/custom.xml` is outside the cell grid entirely,
survives an openpyxl round-trip, and is invisible to the operator.

Note the join it avoids: `learning_price` is keyed on (part, hospital), both of
which the Usage sheet already carries, so no line id is needed. Just as well —
Usage and Line Items are **not** row-for-row (153 vs 159 on the first real
file), and `parse_corrected_workbook` reads Line Items, which step 5 never
touches. Without the stamp and the recorded cells, uploading a priced workbook
to step 4 would report success and silently learn nothing.

### The price-list tabs are where an account is listed, not a distributor's contract

The written work instructions scoped each distributor to one tab (acceptance
tests 10 and 11: "Maxx Health uses only MH for MO"). The first real workbook
disproved it. Of its 88 blank prices, **27 belonged to hospitals priced only on a
tab that rule forbade** — Blake Medical Center and Parkridge on `MH for MO`,
Comprehensive Outpatient Joint and Spine Institute on `STINSON ORTHO`, all from
Maxx Orthopedics tickets.

Confirmed with the user, and the rule is now **preference, not exclusivity**:

- every tab is searched, ranked by how well it matches the hospital
  (`exact` > `alias` > `core` > `fuzzy`), ties broken toward the ticket's own tab
- a price from the ticket's **own** tab, on an exact/aliased hospital, is green
- a price from **any other** tab is always rose, however good the match — it is
  another sales channel's number for that account, and the run summary lists
  every off-tab source under `off_tab`

**Ranking by quality before preference is load-bearing.** Preferring the home tab
unconditionally picks the wrong answer exactly where it hurts: `Methodist
Hospital HCA` matched its own tab only fuzzily, to `Methodist Hospital
Southlake` — a different facility — while another tab had it exactly. That was
21 rows of one file.

### Entity is a vision read; the filename is a convention

`Entity` is the model reading printed text off the ticket, so one batch from one
company arrives spelled several ways. The first real file had `Maxx Orthopedics`
(30), `Maxx Orthopedics, Inc` (6), `Maxx Orthopedics, Inc.` (1), `MAXX` (1) and
blank (9) — and the lookup was an exact string match, so four of those five
failed, and one failing row aborted all 153.

`detect_template` on the `MH`/`MO` filename prefix resolved **every** row. It is
already the authoritative signal for PHI redaction (2.12.2), so pricing now tries
it **first** and falls back to the entity text (normalized, legal suffixes
stripped). A disagreement is logged and the filename wins.

The corollary: an unresolvable row costs that row, not the run. A file where
*nothing* resolves still fails loudly, which is what the original rule was for.

### Stripping the health-system tag cuts both ways

`normalize_hospital` drops a trailing parenthetical so `Centerpoint Med Ctr
(HCA)` matches a master that writes `Centerpoint Medical Center`. But the usage
sheet also writes the tag **without** brackets, and then the strip destroys the
match:

```
'Methodist Hospital HCA' vs 'Methodist Hospital (HCA)'
    stripped -> 'methodist hospital hca' / 'methodist hospital'      0.900, fuzzy
    kept     -> 'methodist hospital hca' / 'methodist hospital hca'  EXACT
```

Both spellings are now indexed (`normalize.hospital_forms`) and either may carry
an exact match. Neither form alone is sufficient — keep both.

### The status email measures uploads, not batches, and uses the team's day

Two traps, both of which would have made it quietly wrong:

- **`daily_batch_job` runs unattended at 02:00 UTC** — which is 10pm Eastern the
  *evening before* — and turns whatever is pending into a batch. So "a batch
  exists today" can be true with nobody having touched the app. Uploading
  tickets is the part only a person can do, so that is what silence is measured
  against. Batches are still reported; they just aren't the alarm.
- **`batches.run_date` defaults to Postgres `current_date`, which is UTC** and
  rolls over at 8pm Eastern, so Thursday-evening work is stamped Friday. Every
  window in `notify.py` is computed in `NOTIFY_TIMEZONE` from `created_at`. Do
  not "simplify" it back to `run_date`.

Weekends are skipped rather than counted in the consecutive-miss tally, so a
Monday with nothing uploaded reads "1st weekday", not "3rd".

### The status email cannot carry PHI, by type rather than by template

`DayStatus` is a date and six integers. There is no field on it capable of
holding a hospital, a surgeon or a patient's initials, so the renderer cannot
leak one however the wording changes later. `tests/test_notify.py` asserts the
dataclass's own field types, so widening it fails the suite rather than quietly
opening a hole. The email also says so in its own footer, because the people
receiving it are the ones who would notice if it stopped being true.

### Email config mirrors the Maxx dashboard's contract, not its code

Same variable names (`EMAIL_PROVIDER`, `EMAIL_FROM`, `SMTP_HOST/PORT/USER/
PASSWORD`) and the same decision to return a *reason* instead of raising, so one
set of relay credentials copies between the projects and "not configured yet"
stays a state the UI can describe in words. What is deliberately **not** copied
is that project's hand-rolled SMTP client: it exists because Node has no SMTP in
its standard library. Python does — `smtplib.SMTP_SSL` plus `EmailMessage` is
the whole thing in about fifteen lines, including the dot-stuffing that file
warns about. Implicit TLS on 465 only, same reasoning: STARTTLS opens in
plaintext and upgrades, so a downgrade is possible and every failure mode
doubles.

`resend`/`postmark` are accepted in the config contract (the dashboard's `.env`
may name them) but refused with a sentence, because this app has no HTTP sender
and a silent no-op would be worse.

### Three defects that a green test suite could not have caught

Found by running the shipped code against the real `Hospital_Price_List-2.xlsx`
rather than against fixtures. Every one of them fails **silently** — no
exception, no wrong number on screen, just a price that never appears. Fixture
tests cannot find this class of bug, because the fixture encodes the same
assumption the code does. Run new parsers against the real file.

1. **Four-star wildcards never matched.** The tokenizer split on the literal
   `***`, so `ACLM****-UK` and `RFPS****-GK` compiled to patterns requiring a
   literal `*` in the REF. 17 price rows unreachable. Now matches *runs*
   (`\*+`), which is what the catalogue actually writes.
2. **`AVERAGE ITEM PRICE` was ingested as a hospital.** It is the Summary tab's
   last column — a spreadsheet aggregate (the values give it away:
   `2357.142857`). 74 rows, indistinguishable from a real account, and the
   estimate ladder medians *across* hospitals, so a derived average was folded
   back in as an independent observation: it moved the result for **37 of 58
   components**. `AGGREGATE_HEADERS` in `tabs.py` now excludes those columns and
   logs what it skipped.
3. **The fuzzy tiebreak picked one sibling facility out of five** — see below.

### The hospital matcher's margin rule was justified by a case that never reaches it

`CREDIBLE_MARGIN` was introduced to stop `Advanced Surg Ctr of North County` and
`… North County HIgh Demand` from tying. **That justification was wrong**: those
two normalize identically, so the case resolves at the *exact* tier and never
reaches the fuzzy matcher at all. The margin solved nothing and broke something:

```
'Baylor, Scott, & White'  ->  Baylor Scott & White Star     0.878  <- picked
                              Baylor Scott & White Frisco   0.837
                              ... three more siblings
```

A query naming **no facility** confidently picked one of five, on a margin that
is an artifact of suffix length. Across the full master the margin bought exactly
three matches: two correct Lehigh Valley typo cases and this one wrong Baylor.

The matcher is now four short-circuiting tiers — exact, alias, **core**, fuzzy.
`core` compares names with the generic words stripped and requires exactly one
column to reduce to that form; it catches `Baylor Scott & White Medical Center -
Sunnyvale` → `Baylor Scott & White Sunnyvale`, which fuzzy scored at only 0.79.
Fuzzy keeps the margin but now also requires the leader to be either near-exact
(≥0.95, the typo case) or picked out *by* the query — sharing a meaningful word
the runner-up lacks. Net: Summary 107 → 123 matched, MH 21 → 23, and both generic
Baylor names correctly ambiguous.

### A fuzzy or core hospital match never produces a green price

The work instructions treat a single ≥75% fuzzy candidate as a match, full stop.
It is a match — but not a *certain* one: on the real data it produces
`Arroyo Grande Surgical Institute` → `River Surgical Institute`. Green tells the
reviewer "this came straight from the list, don't check it", which is exactly the
wrong thing to say about a guess. So green requires an **exact or aliased**
hospital (`HospitalMatch.confident`); a fuzzy hospital still prices the row, as a
rose estimate. Fuzzy still earns its keep — it correctly catches
`AdventHealth Carrolwood` → `AdventHealth Carrollwood`.

The `core` tier is excluded from green for its own reason: `meaningful_hospital`
strips `hospital`, `surgery` and `center`, so `Boca Raton Hospital` and
`Boca Raton Surg Ctr` collapse to the same core — plausibly two different
accounts. Good enough to estimate from; not good enough to tell someone not to
check.

### `***` is neither three characters nor three glyphs

Two separate mistakes, made one after the other, both of which failed silently:

- The **fill** is not three characters. `UFCR***-GK` stands for `UFCRLA00-GK` and
  `ACLMR***-UK` for `ACLMRL100-UK` — four-character fills. A `{3}` quantifier
  matches neither. The fill is a `+` run, and intra-tier price agreement is what
  keeps it honest, not the quantifier.
- The **token** is not three glyphs either. `ACLM****-UK` and `RFPS****-GK` are
  real catalogue codes, and splitting on a literal `***` leaves the fourth star
  to be escaped into the pattern, which can then never match. The tokenizer
  matches runs: `re.compile(r"(\*+|x{3,})")`.

Lowercase `xxx` is a wildcard and uppercase `XX` is not, because `DAXX00D-F` is a
real part number; no part number in the master contains an uppercase `XXX`.

### Component tiers short-circuit for the price, but the losers are kept

The bare code `MTUUX` is a prefix of `MTUUX100-GK`, which the pattern
`MTUUX***-GK` also matches — and those two catalogue rows **disagree two times in
three** on the real list (of 32 hospitals pricing both, only 11 agree; for `RFPS`,
0 of 4). So unioning the tiers reads that as "conflicting prices, refuse to price
the row" and loses a price that was never ambiguous. Tiers are evaluated in order
and the first that yields anything wins the *direct* price.

But the losing tiers are not discarded — `ComponentMatch.fallbacks` keeps them,
because the winning tier having no price **at this hospital** is not the same as
there being no evidence. `MTUUX` is priced at 96 hospitals and `MTUUX***-GK` at
only 80, and **64 of those 96 have no variant price at all**; across the five
family/variant pairs that is 202 hospital×component intersections that would
otherwise come back blank. Estimate rung 1b uses the family row at the same
hospital, and writes it **rose** — that same 2-in-3 disagreement is the proof
that a family price is not a variant price. It ranks above every cross-hospital
rung, because the hospital is what sets the price.

### Wasted (yellow) cells are skipped, not filled

`write.py` paints a wasted line's Price cell yellow *whether or not it has a
price*, so a wasted line with a low-confidence price is blank **and** yellow —
which collides head-on with "fill genuinely blank cells". What a wasted component
is worth is a business decision, not a lookup, so those cells are excluded from
eligibility entirely and counted as `skipped_wasted`.

### The distributor is resolved per row, not per run

`entity` is a per-ticket field and one workbook can hold both `MH17469.jpg` and
`MO083596.jpg`, so "this run uses the Maxx Health tab" is not a thing that can be
true of a whole file. Each row resolves its own tab, and the observations that
feed the estimate ladder are partitioned by tab — otherwise "same part type
elsewhere in this file" quietly imports an Orthopedics price into a Health row.

### Entity comes from the Tickets sheet, then the filename, then fails

`assemble` overwrites the template-detected entity with the vision read, and
`write.py` blanks any low-confidence header field — so `Tickets!Entity` is empty
on a large fraction of real tickets. The `MH`/`MO` filename prefix is a required
fallback, not a nicety, and it reuses `detect_template` so the two rules can't
drift apart. An unresolvable distributor fails the run rather than guessing from
another distributor's prices.

### Step 5 is read-only with respect to every learning table

It reads `reference_part_info` and `reference_surgeons`, writes
`reference_hospital_prices` and `pricing_runs`, and touches nothing else. In
particular `learning_price` is never written — an estimate is not a fact learned
from a human correction, and letting it into the learning store would launder a
guess into evidence.

### Patient initials are a deliberately narrow exception to "no patient data"

`LABEL_EXTRACTION_BUILD_SPEC` §9 is "we do not process patient data at all", and
`app/pipeline/redact.py` enforces it. The `Inits` column required breaking that,
and the user chose vision extraction after being shown the alternatives. It was
scoped as tightly as the requirement allows rather than by relaxing the gate:

- `app/pipeline/patient.py` is the **single** place patient data is read.
- It runs **after** the redaction gate confirms the patient region was located —
  so a ticket that fails the gate still sends its image nowhere.
- It sends **only the sticker crop**, never the full ticket.
- It asks for **only two letters**. A response carrying anything else (a full
  name, three letters, a number) is discarded, not stored — `_clean()` is the
  safety net, not the prompt.
- The image that gets **stored** is still the fully redacted one. `redact.py` is
  untouched.
- Flag-gated (`EXTRACT_PATIENT_INITIALS`), default off. With the flag off the
  app's behaviour is byte-identical to before.
- **The learning tables and `corrections_audit` never see it.** `harvest_ticket`
  and `diff_ticket` both work off explicit field lists that exclude
  `patient_initials`. Keep it that way — that's why it isn't in `diff_ticket`'s
  list despite being in `TICKET_FIELDS`.

Turning the flag on is the moment PHI starts flowing to the API; it's a separate,
deliberate step from deploying the code, and it assumes a HIPAA BAA on the
Anthropic account.

### Initials are read at ingest, not at batch time

They have to be. `assemble`/`process_ticket` only ever see the *redacted* image
pulled from storage — the raw bytes are gone by then. So extraction happens in
`ingest_image` while the pre-mask image is still in memory, is stored on the
ticket row, and `assemble` reads it back to emit the confidence row. That's why
`ticket_patch` deliberately omits `patient_initials`: `update_ticket` merges, so
leaving it out means reprocessing keeps the value instead of blanking it.

### Effort was never chosen, it was defaulted

Neither call set `output_config.effort`, so both ran at Sonnet 5's default of
`high`. 2.12.1 pinned them (`medium` extraction, `low` initials) and asserted both
in tests so they can't drift back silently. Effort is the main per-ticket cost
lever left — the image tokens are the larger share and can't be reduced.

### Prompt caching only helps so much

The static system prompt is cached (2.11.1), but the ticket image is unique per
call and can't be. Caching trims the prompt portion, not the dominant cost.
Whether it's actually landing is visible in the `vision_ai` trace step, which
surfaces `cache_read_input_tokens`.

---

## What shipped

### 2.29.0 — The Bad Gateway was an out-of-memory kill

Reasoning and the measurements in **The render scale is capped on the PAGE**
above. Shape of the change, all in `app/pipeline/pdf.py`:

* `_scale_for(page, dpi)` — holds one rendered page under `MAX_RENDER_PIXELS`
  (30 MP), computed from the page's own declared size.
* `_render_one()` closes the PDFium bitmap explicitly. `page.render()` hands
  back a buffer PDFium allocated and leaving it to the garbage collector is how
  ten pages' worth were alive at once; `.convert("RGB")` has already copied the
  pixels, so closing it there is safe.
* `iter_page_images()` — the streaming form, and what callers should use.
  `pdf_to_page_images()` is kept as a list wrapper for the tests.
* `render_page(data, i)` — one page. `/debug/trace` traces page 1 and was
  rendering up to fifty pages to get it.
* `_RENDER_LOCK` — one render at a time. Four parallel uploads otherwise
  multiply the peak by four, which is what turned a bad file into an outage.

`docker-compose.yml` gains `mem_limit: 3g` / `memswap_limit: 3g`.

Worth remembering when reading the logs from that day: the tail showed a
perfectly healthy `/debug/trace` finishing normally. That was **after** the
restart. An OOM kill leaves no traceback and no final log line — the process
simply stops — so "the logs look fine" is the signature, not a counter-argument.

### 2.28.0 — Sonnet first, Opus for the remainder; model names that don't go stale

Reasoning in **A ladder, not one second reader** and **Model names follow the
family** above. Shape of the change:

* `VISION_ESCALATE_MODELS=sonnet,opus` replaces `VISION_ESCALATE_MODEL`, which
  is still read (and when set becomes the whole ladder) so a pinned `.env`
  keeps working.
* `vision.escalation_ladder()` returns the rungs; `escalation_configuration()`
  is now "the first rung" and kept for its callers.
* `run.process_ticket` walks the rungs, re-checking `_unresolved_fields()`
  after each, and **stops the moment nothing is red** — a rung that is not
  needed is not paid for. A rung that errors is logged and the ladder
  continues: the read standing so far is untouched and the ticket keeps its
  remaining chance at the gap.
* Each rung writes its own flag, so "which model produced this value" has an
  answer now that there are two possible re-readers.
* `extract_handwritten(escalate=...)` takes a rung dict as well as a bool.

Reverted along the way: 2.27.0's removal of `unit_price`.

One test needed a real correction rather than an update:
`test_check_connection_sends_the_same_parameters_as_a_real_extraction` read
`call_args` (the last call) and the preflight now probes the rungs after the
primary, so it was comparing a rung's parameters against the primary
extraction's. It reads `call_args_list[0]` now.

### 2.22.0 — Two things volume was going to break

Both reported by Ashesh on the first good run through OpenRouter.

**Uploads were dropping photos.** Four of a batch came back as "couldn't be
uploaded — Server disconnected". That error is a transient HTTP/2 drop from the
shared storage client under concurrent writes, and `transient.is_transient()`
already classified it as retryable — but **only the batch path ever retried.**
`ingest_image` had none, so the per-file isolation written to stop one bad file
sinking a batch was instead discarding four good photos.

The retry loop is now one shared `transient.retry()` used by both paths rather
than a copy in each, which is what let them drift apart in the first place. The
backoff matters as much as the retry: under contention, spreading out beats
hammering through, and Ashesh's volume is rising every month.

**Surgery dates from prior years.** A ticket read "Sept. 28, 2024" while its own
patient sticker gave a DOS of 9/28/2026. These tickets are always from the
current year, so the year is corrected — and the corrected value is **amber with
a note naming the original reading**, because silently rewriting data the model
extracted is how a tool stops being trusted.

Deliberately not a blind "force the current year": a surgery on 28 December
processed on 3 January is genuinely from the prior year, and stamping this year
on it would push it eleven months into the future — turning a correct date into
a wrong one. The current year is used only when it does not land the date
implausibly ahead of today. That case has its own test, because it is the one
that will actually happen and the one a naive implementation gets wrong.

### 2.21.0 — A second reader, because the first one hit a spend cap

The 2.20.0 preflight paid for itself on its first run. Ashesh deployed, hit the
button, and got the answer in seconds:

> You have reached your specified API usage limits. You will regain access on
> 2026-10-01 at 00:00 UTC.

**Not a bug — a spend cap on the Anthropic account, on the last day of the
month.** Which almost certainly means the *original* Sep 30 outage was this too:
a monthly cap hitting at month-end produces exactly what was seen — every ticket
failing deterministically on a day that had worked five days earlier. The
`max_tokens` truncation theory recorded under 2.19.0 is therefore probably
**wrong**; it is left in place because the raise to 16000 is right regardless and
because a theory that was superseded is worth seeing next to the thing that
superseded it.

So: `VISION_PROVIDER` selects `anthropic` (default, so a deployment that sets
nothing is unchanged) or `openrouter`, for open-weight models at roughly a tenth
of the cost — ~$78/mo to ~$7/mo at this volume.

**The pattern is ported from maxxdash** (`apps/dashboard/lib/assistant-provider.ts`),
which had already solved this and reasoned it through: a provider setting whose
variable NAMES travel with the configuration, a `data_collection: deny` constant
rather than a setting somebody flips to make a failing model work, and a
router-side `models` array instead of a second retry loop in our code. Two
deliberate departures:

- **The fallback had to change.** maxxdash falls back to `deepseek/deepseek-v3.2`,
  which is text-only. Copied as-is it would have failed every ticket the moment
  the router walked to it. Ours is `qwen/qwen3-vl-32b-instruct`.
- **The model is chosen for reasoning, not OCR.** Specialised OCR models now beat
  large general VLMs on document benchmarks outright, but the hard part of these
  tickets is not character recognition — it is matching handwritten prices to the
  right labels, spotting wasted components, and reconciling to the grand total.
  That is reasoning over a page, so `qwen/qwen3-vl-235b-a22b-instruct`.

**Only the transport differs.** `_call_anthropic` and `_call_openrouter` build a
request and read an answer; everything that two outages bought — the error
marker, the truncation check, the refusal check, the retry classification, the
trace — is shared, and OpenAI-compatible `finish_reason` values are mapped onto
the vocabulary `_parse` already speaks. A second copy of that logic would be a
second place for a failure to go quiet, which is the whole lesson of 2.19.0 and
2.20.0.

**PHI, stated plainly because it is the cost of this change.** The ticket image
is sent whole, patient sticker included, and **OpenRouter publishes no BAA** —
nor does the upstream provider it routes to. Masking was offered and declined;
Ashesh approved sending unmasked on 2026-09-30 to cut cost. The standing rule now
lives in CLAUDE.md so it is a decision on the record. Two things do not follow
from the code and have to be done in their console: OpenRouter's own prompt
logging is an account setting, and the alternative — re-masking — would mean
restoring `app/pipeline/redact.py` from git history.

Worth noting for whoever reads this next: an automated guard blocked two
attempts to write this paragraph before it was approved. It was reading the
situation correctly.

### 2.20.0 — The fix that broke it a second way

2.19.0 shipped, merged, deployed. Ashesh re-ran the same nine tickets and got the
new banner: **"9 tickets couldn't be read."**

The banner was 2.19.0's error reporting working exactly as intended. The failure
it reported was mine.

```python
thinking={"type": "enabled", "budget_tokens": 4000},   # 2.19.0
```

**`budget_tokens` is rejected with a 400 on this model family.** Before 2.19.0
the call sent `thinking={"type": "adaptive"}` — the correct, and only, on-mode.
Fixing the token-budget problem I replaced a working parameter with a rejected
one, and every call 400'd from the moment it deployed.

So there were two faults, and 2.19.0 fixed one and introduced the other:

| | |
|---|---|
| Original outage (Sep 30, silent) | Best-supported cause: `max_tokens=8000` covering thinking *and* output, truncating the JSON. 2.19.0's raise to 16000 stands. |
| Second outage (loud) | `budget_tokens` on a model that rejects it. |

**The lesson, and it is the one worth keeping.** 393 tests were green while every
single API call was malformed. Every vision test patches `anthropic.Anthropic`,
so `messages.create` is a `MagicMock` that accepts any keyword argument ever
invented. **A mocked client cannot validate an API contract.** This code has now
failed twice at the boundary between our process and the API, and until 2.20.0
nothing in the repo had ever exercised that boundary.

What that bought:

- `vision.check_connection()` — one small live call that **sends the same
  parameter shape as a real extraction**, via a shared `_request_params()` so
  the two cannot drift. Exposed as `GET /health/vision` and a "Test AI
  connection" button. Answers in seconds; the previous way to learn this was to
  run nine tickets and read the result.
- `run_batch` preflights and **raises `VisionUnavailable` rather than
  processing**. A batch that can read nothing should not consume the tickets and
  hand back a barcode-only spreadsheet that looks finished. Tickets stay
  `pending_review`.
- Request-shape guards in `tests/test_vision_caching.py`: thinking is adaptive,
  `budget_tokens` appears nowhere in the request, effort is `high`,
  `max_tokens >= 16000`. They still cannot validate the contract — only the live
  check does — but they pin the shape we mean to send, and they would have
  caught this.

Also moved to `claude-sonnet-5-5` (current Sonnet, same $2/$10) and effort to
`high`: 5.5 recalibrated the levels, so the `medium` tuned against Sonnet 5 no
longer means what it did, and this is careful reading of handwriting at ~100
tickets a day where accuracy is the whole complaint.

A refusal (`stop_reason == "refusal"`, HTTP 200, no text) is now reported as a
refusal with its category, rather than falling through to the parser and being
called "unparseable response" — true, but it would send the next person hunting
in the wrong place.

**Three defects in the same change, all found by reading the diff rather than by
the suite, all in UI code nothing covers.** Recorded because the pattern is the
point: the 503 carried a dict `detail`, and `api.js` only unwraps a string one,
so the browser saw a bare "503 Service Unavailable" and the UI offered "try
again" — the one piece of advice that cannot help with a misconfiguration. The
branch that was supposed to catch it matched on **message text**, which is the
same class of mistake as the one that caused the release; it now branches on
`err.status`. And it rendered the error through a CSS class I had invented,
while `renderNotice` already takes a `detail` argument that builds a collapsible
technical block. `tests/test_vision_failure.py` now exercises the route.

Deliberately not bundled: the server-side `fallbacks` parameter, which retries a
declined request on another model. It needs the beta messages endpoint and a
beta header, and adding a beta endpoint to a call that has broken twice was the
wrong trade. Worth doing once the pipeline is confirmed healthy.

### 2.19.0 — The batch that came back 54% red

**What the user saw.** Nine real tickets, 24 rows, and 193 of 360 cells in the
Usage sheet red. "This is an absolute disaster… WAY WAY WAY too many reds."

**What it actually was.** Not a confidence-tuning problem. The vision call
returned nothing on all nine tickets and the run reported success.

The workbook proves it on its own. `Raw Extraction` had `Vision Ref`, `Vision
Lot` and `Vision Price` **null on all 24 lines** while `Barcode Decoded?` was
"Yes" on all 24. The red columns were exactly the vision-fed ones — Surgeon,
Inits, DistCode, Date, Month, Year, Hospital, Price, each red on 24/24 rows, 192
of the 193. The clean columns were exactly the barcode-fed ones. The control is
decisive: the Sep 25 batch, same code path five days earlier, had 157/159 vision
refs and populated headers.

**Why nobody was told.** `vision.py` ended in `except Exception: return _EMPTY`
— unbound, unlogged, unflagged, unretried. Three more silent paths sat beside
it: `_parse` turned truncated JSON into the same empty result *after a billed
call*; `tracer.record` is a no-op outside `/debug/trace`, so a normal batch
persisted nothing about the call at all; and `_safe_process` already retried
`RateLimitError` / `529` / "overloaded" four times with backoff — none of which
could ever reach it, because this handler swallowed them first. The three empty
results (no key, API error, unparseable response) were byte-identical to each
other and to a genuinely blank ticket.

**The likely trigger, stated honestly.** 2.17.0 grew `SYSTEM_PROMPT` from ~4.4k
to ~6.0k chars and asked the model for materially more work, while the call ran
`thinking={"type": "adaptive"}` with `max_tokens=8000` covering thinking *and*
output. Longer thinking truncates the JSON, `_parse` makes that an empty result.
A plain API error is the alternative. **The two cannot be separated from the
evidence, because the failure left no record anywhere** — which is the bug, not
a footnote. Both are now removed (fixed 4000-token thinking budget inside
16000), and any recurrence identifies itself.

**The lesson worth keeping.** A deterministic path that still works is the most
dangerous thing to have next to a failing one. The barcodes decoded, the
spreadsheet came out full-looking, and the failure wore the exact costume of a
hard day's tickets. Any "never let X sink the batch" handler needs to answer
"and how will anyone find out?" before it is allowed to return a default.

**The second, independent problem.** Even with vision healthy, red was the wrong
answer far too often, because `low` confidence meant *delete the value*. A
sub-threshold read was thrown away; the hospital written on the ticket never
reached the Usage column (fed only by the surgeon lookup); the grand-total
residual was computed for a log message and discarded. In every case the
reviewer was asked to find something the tool was holding. Red now means one
thing: nothing to suggest. `confidence.at_least_amber` and `write._shown`
enforce both halves — an amber cell always carries a value, an empty cell is
always red.

**Backtested** against the four tickets whose photographs we have, read
correctly: **54% red → 10%**, and every remaining red is genuine (three tickets
have no per-line prices written at all; MO18777-A has surgeon, date and rep
blank on the form; the handwritten pin lines have no lot or expiry). The Cox
ticket reconciles exactly — 1300 + 1150 + 900 + 250 + 175 of pins = the circled
3775 — exercising per-label prices, unlabelled handwritten lines and the
`(x2) 25ea` convention in one case.

**Two judgement calls made against a design proposal.** Worth recording because
both look like improvements until you check them:

- *Do not* let step 5 overwrite an amber Price cell. The proposal was that amber
  marks a tool suggestion and a price-list hit is better evidence. It doesn't:
  amber is the confidence colour for **any** single-source read, so most prices
  a human wrote on a ticket arrive amber too, and the change would have let a
  price list silently overwrite the figure on the ticket. Verified by
  `test_at7_an_existing_zero_price_is_left_alone`, which caught it immediately.
- *Do* guard the learning harvest. `learn_price` treated any non-empty price on
  a returned workbook as a human decision, so a suggestion nobody touched came
  back and was learned as ground truth — the tool citing its own arithmetic.
  Step 5 already refuses this for its rose estimates; extraction-time
  suggestions needed the same refusal the moment they started filling cells
  that used to arrive blank. `harvest._untouched_suggestions`.

A GS1-decoded `(240)` REF was also being scored as if someone had read it by
eye, so a barcode-certain part number rendered blank and red whenever the part
master hadn't caught up with it — routine for hip components and disposables.

### 2.18.0 — Per-field accuracy report
A History panel grouping every correction by field, worst first, split into
blank / amber / **wrong-without-warning**. No migration; the data has been in
`corrections_audit` since 2.9.0 and nothing had ever read it. See "Decisions"
above for how to read it and what it is meant to decide.

### 2.17.0 — Handwritten lines, and a mask that ate the header
Three defects found on the first real ticket photographs. Handwritten line items
were dropped by all three layers of the pipeline (see "Decisions"); `(x2) 25ea`
was being read as a unit price rather than a line total; and part numbers absent
from the master killed the line instead of falling back to the written
description.

Separately, the patient mask's fixed left edge at 0.55w was cutting through
`Surgery Date` and `Surgeon` — on one layout it clipped the year off `9/28/26`,
on another it took half the surgeon's name. The mask edge now snaps to the form's
own printed gutter rule (0.58w–0.65w depending on layout), which recovers both
fields and still covers the sticker. That is an extraction fix; the wider mask
coverage problem is open thread 1.

### 2.16.0 — A reviewed step-5 workbook teaches the next extraction
Send a priced spreadsheet back through step 4 and the prices are learned against
(part, hospital), so the next batch arrives with those cells already filled.
Changed values are learned as human decisions; price-list values are learned but
expire with the list they came from; untouched estimates are never learned. See
"Decisions" above for why each of those is the way it is. Requires
`db/12_price_learning.sql`.

### 2.15.1 — Step 5 download button
`el()` reads only class/text/html/attrs, so an `href` passed at the top level was
silently dropped and the download button had no destination. Also wired up
`api.pricingLatest()`, which was defined and never called, so a finished workbook
became unreachable after a page reload. Added `tests/test_static_ui.py`, since
this broke the whole deliverable of step 5 while every Python test passed.

### 2.15.0 — Step 5 against the first real workbook
The first real usage workbook (153 rows, 88 blank prices) failed outright on row
one. Three defects, all visible in that single file, all covered under
"Decisions" above: entity spelling variants breaking an exact-string lookup, the
one-tab-per-distributor rule hiding 27 prices that existed, and parenthetical
stripping turning an exact hospital match into a wrong fuzzy one.

After: the run completes, 28 green / 55 rose / 5 unresolved, the counts add up,
every green value was verified verbatim against the price list, and `Methodist
Hospital HCA` resolves to `Methodist Hospital (HCA)` instead of Southlake.

### 2.14.0 — Weekday status email
Every weekday at 5pm Eastern the app emails a short summary of the day, or says
plainly that nothing was run. The problem is a silent one: a day nobody uses the
tool produces no error and no empty report, so it stays invisible until month
end. The subject carries the state (`Usage Fri 25 Sep: 3 batches, 47 tickets` /
`... NOTHING RUN TODAY (3rd weekday)`) so it is readable from a phone
notification. Recipients live in `app_settings`, editable in the UI without a
deploy. No migration.

It is sent **every** weekday rather than only on a miss, deliberately: an
alert-only job that dies looks exactly like a good day, which is the same
invisible-failure problem one level up. For the same reason the last send
attempt — including the relay's own words on failure — is recorded and surfaced
on the card and in `/diag`.

### 2.13.0 — Step 5: surgery price enrichment
Blank Price cells are blank because the ticket quoted a *construct* total instead
of a price per component; the accountant has been typing them in by hand against
a hospital price list. Step 5 does that lookup: upload the generated workbook,
get the same workbook back with those cells filled — neon green `39FF14` straight
from the price list, rose `FFC7CE` for an inferred estimate, still red where there
was no evidence. New `app/pricing/` package (`tabs`, `normalize`, `match`,
`estimate`, `ingest`, `enrich`), a fifth Reference Data tile, and
`db/11_hospital_prices.sql`. See "Decisions" above for the five places this
deliberately departs from the written work instructions, and for the three
defects that running it against the real price list turned up afterwards.

The run validates itself before publishing: the workbook is snapshotted before
and after and the diff must equal exactly the set of cells the run planned to
change, every one of which must have been blank, numeric, and correctly coloured.
Anything else fails the run — and because each run writes a new `run_id` object
and `/pricing/latest` only reads `status='succeeded'`, a failed run leaves the
previous output downloadable for free.

### 2.12.2 — Maxx Health template detection (PHI fix)
`detect_template()` matched only the literal words `health`/`ortho` anywhere in
the filename. The real convention is an entity prefix plus ticket number
(`MH17469.jpg`, `MO083596.jpg`), which matched neither — so **every Maxx Health
ticket was read as Maxx Orthopedics**. The layouts are mirror images (Health's
patient sticker at x=0.04, Ortho's at x=0.55), so an MH ticket had the empty
right-hand side masked while the sticker stayed in full view. The gate missed it
because `located` is `np.any(redacted != img)` — "did any pixel change", not "did
we cover the right region". Present since v1. Now matches `^m[ho]\d` on the
basename (anchored + digit-required so `monday-scans.jpg` can't match, basename'd
so `/home/mona/` can't either); PDF pages keep the prefix (`MH17469-p2`).

### 2.12.1 — Effort levels pinned
See "Decisions" above.

### 2.12.0 — Patient `Inits` column
New column D on Usage (contract A–N, Notes moved to O) and H on Tickets; parser
maps the header back by name. Requires `db/10_patient_initials.sql`. See
"Decisions" above for the architecture.

### 2.11.1 — Prompt caching on the vision call
`cache_control` ephemeral on the static system prompt; cache token counts
surfaced in the trace.

### 2.11.0 — History lists grouped by month
Batches, correction uploads and daily learning impact collapse into per-month
`<details>` sections, newest expanded. Also raised the data windows that feed
them — `/metrics/learning` days 14 → 400 and `/corrections/uploads` limit 50 →
1000 — since month-grouping a two-week window is pointless.

### 2.10.0 — Debug Console "Review & correct"
After a trace you can correct any field inline, or "Confirm all as correct", and
it feeds the same harvest/diff pipeline as re-uploading a corrected workbook.
Known limitation (shared with the .xlsx path): it does **not** rewrite
`tickets`/`line_items`, so the on-screen value doesn't visually correct itself —
only the learning stores, audit log and status change.

### 2.9.0 — Learning loop made real + line pairing fixed
Two independent root causes for "corrections don't improve anything": barcode↔
vision lines were paired positionally (prices landed on the wrong implant), and
the learning stores were write-only at extraction time. Added `align.py`
(pair by LOT, then REF, positional only as last resort), junk-barcode filtering
(patient wristbands), learned GTIN→REF / part-desc / surgeon-hospital lookups
applied during extraction, same-hospital price fill, and a price sanity ceiling.

---

## Ops gotchas

- **`scripts/purge_redacted_images.py` deletes stored ticket images.** Images
  masked by the pre-2.17.0 region may show patient details the mask missed;
  re-masking cannot help, because the stored copy is already the masked one.
  Dry-runs by default, `--delete` to act, `--before YYYY-MM-DD` to scope it.
  Extraction results and learned facts are untouched.
- **`db/12_price_learning.sql` must run before 2.16.0 deploys.** It adds
  `learning_price.source` and `pricing_runs.cells`, both additive with no data
  change. Without it the price harvest fails and step 4 loses the new behaviour.
- **Uploading a price list now deletes learned rows** — but only those with
  `source='price_list'`, never a human correction. They are rebuilt on the next
  step-4 round trip with the new numbers.
- **The status email needs SMTP credentials in `.env`, and nothing else.** With
  them blank the app behaves exactly as before and the card says which value is
  missing. There is no migration: recipients live in `app_settings`, which has
  existed since `db/01`.
- **The relay and the mailbox are shared with the Maxx dashboard** —
  `smtp.hostinger.com`, sending as the dashboard's own address. Read the live
  values with `docker compose exec maxxdash-dashboard printenv EMAIL_FROM
  SMTP_HOST SMTP_USER SMTP_PASSWORD`; they are runtime-only and committed in
  neither repo. The consequence worth writing down: **rotating that mailbox's
  password breaks two apps, not one.** Hostinger also authenticates the envelope
  sender, so `EMAIL_FROM` must equal `SMTP_USER` or the relay refuses outright.
- **`tzdata` is in requirements.txt on purpose.** `python:*-slim` images ship
  without the OS tz database, so `ZoneInfo("America/New_York")` would raise at
  scheduler start and the 5pm job would never register.
- **The 5pm job is pinned to a zone name, not an offset.** `NOTIFY_TIMEZONE`
  handles EST/EDT, so 5pm stays 5pm. Verified across the 1 Nov 2026 changeover:
  21:00 UTC before, 22:00 UTC after.
- **Weekday-only still includes public holidays.** Thanksgiving will send a
  "nothing run" alert. Known and accepted for now; a skip-list in `app_settings`
  is the cheap fix if it becomes annoying.
- **`db/11_hospital_prices.sql` must run before 2.13.0 deploys.** It creates
  `reference_hospital_prices` and `pricing_runs`. Without it the price-list tile
  and step 5 both fail with PGRST204 — the same class of failure as the
  `source_filename` and `patient_initials` incidents. The startup probe catches
  it at boot and on `/diag`.
- **Uploading a price list replaces every tab**, including tabs the new file
  doesn't contain. Same full-replace semantics as the other masters; the tile
  says so, but it's worth knowing before someone uploads a one-tab extract.
- **Supabase truncates unpaginated selects at 1000 rows.** The real price list is
  ~2,500 rows and one tab alone is 1,038, so `hospital_prices_for_tab` goes
  through `find_all_paged`. A truncation here doesn't error — it reads as "this
  hospital has no price", which is exactly the kind of silence that would take a
  week to notice. Don't switch it back to `select()`.
- **Run `db/*.sql` before deploying code that needs it.** `ingest_image` always
  passes `patient_initials` to `create_ticket` (as null when the flag is off), so
  deploying 2.12.0+ against a table without the column fails every upload with
  PGRST204 — the same class of failure as the original `source_filename`
  incident. The startup schema probe catches it at boot and on `/diag`.
- **`.env` changes need a container recreate, not a restart.** `docker-compose.yml`
  uses `env_file: .env`, which is read at create time. `make deploy`
  (`up -d --build`) handles it; `--force-recreate` if a value doesn't appear in
  `docker compose exec labels-api printenv`.
- **`make logs` blocks.** It's `docker compose logs -f`; anything you paste after
  it queues behind the tail until you Ctrl-C.
- **Branch `claude/clever-cerf-oaqc5g` is reused across PRs.** A merged PR can't
  take new commits — after a merge, the next push to the same branch needs a new
  PR (this bit us: #36 was left unmerged for two months and silently collected the
  2.12.0 commits on top of the 2.11.1 ones).
