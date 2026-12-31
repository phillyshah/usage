#!/usr/bin/env python3
"""Sweep output_config.effort on real tickets and report cost against accuracy.

WHY THIS EXISTS. `effort: "high"` has been hardcoded on every Anthropic read
since 2.20.0. It is a deliberate raise — the default on Opus 5.5/5.6 and
Sonnet 5.6 is "medium" — and it is the only lever on escalation spend worth
anything, because effort scales thinking, thinking is billed as output, and
output is 40-75% of what an escalated read costs. (The image input cannot be
reduced: Anthropic caps a page at 4,784 visual tokens, which a letter-aspect
ticket reaches at about 2,180px on its long edge. VISION_MAX_EDGE above that
is inert.)

WHAT IT WILL NOT DO is tell you to lower it. Published effort curves differ by
workload by a factor of several, and reading fixed fields off a form into a
fixed JSON schema has not been measured anywhere. This script produces OUR
number. If the curve turns out to be steep, the answer is to leave "high"
alone, and that is a successful run.

HOW IT GRADES. There are no golden answers for these tickets, so by default it
reports, per field, whether a level AGREES with the reference level (--reference,
default "high") and how many of the fields that matter came back non-null. That
is enough to spot a level that reads less or reads differently; it is not enough
to prove a level reads BETTER. Supply --golden with hand-checked values and it
scores properly against those instead.

    python scripts/effort_sweep.py ~/tickets --levels low,medium,high \
        --repeats 3 --out ~/sweep --yes

SPEND. Every level x every ticket x every repeat is a real paid API call. The
script prints an estimate and refuses to call anything without --yes.

PHI. The output files carry extracted ticket FIELD VALUES — prices, surgeon,
hospital, dates. Patient initials are dropped from them unless you pass
--keep-initials. Write them somewhere outside the repo: .gitignore blocks
ticket images, not this. The ticket images themselves are only read.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
PDF_SUFFIXES = {".pdf"}

# What a sweep is allowed to conclude anything about. Lot and expiry are
# recoverable from the barcode, so a level that reads them worse costs nothing;
# these are the cells a second reader is actually paid for.
GRADED_HEADER = ("surgeon", "hospital", "surgery_date", "rep_code", "po_number")
GRADED_LINE = ("ref", "unit_price", "qty", "lot")


def _load_pages(path: Path, max_edge_note: list) -> list[bytes]:
    """One ticket file -> the image bytes the pipeline would send, per page."""
    from app.pipeline import pdf, preprocess

    if path.suffix.lower() in PDF_SUFFIXES:
        out = []
        for img in pdf.iter_page_images(path.read_bytes()):
            out.append(preprocess.for_vision(img))
        return out
    img = preprocess.decode_image(path.read_bytes(),
                                  max_px=preprocess.MAX_IMAGE_PIXELS)
    if img is None:
        return []
    max_edge_note.append(max(img.shape[0], img.shape[1]))
    return [preprocess.for_vision(img)]


def _flatten(result: dict, keep_initials: bool) -> dict:
    """The graded fields as {name: value}, so two reads can be compared."""
    flat = {}
    header = result.get("header") or {}
    for f in GRADED_HEADER:
        flat[f"header.{f}"] = (header.get(f) or {}).get("value")
    if keep_initials:
        flat["header.patient_initials"] = (
            (header.get("patient_initials") or {}).get("value"))
    for i, line in enumerate(result.get("lines") or []):
        for f in GRADED_LINE:
            flat[f"line{i}.{f}"] = (line.get(f) or {}).get("value")
    for f in ("freight", "grand_total"):
        flat[f] = (result.get(f) or {}).get("value")
    return flat


def _call(img: bytes, level: str, rung: dict | None) -> dict:
    """One paid read. Returns the result plus what it cost and took."""
    from app.pipeline import vision

    started = time.time()
    result = vision.extract_handwritten(
        img, escalate=rung if rung else False, effort=level)
    elapsed = round(time.time() - started, 1)
    usd = tokens_in = tokens_out = 0
    for call in result.get("usage") or []:
        usd += call.get("usd") or 0
        tokens_in += call.get("tokens_in") or 0
        tokens_out += call.get("tokens_out") or 0
    return {"result": result, "usd": round(usd, 6), "seconds": elapsed,
            "tokens_in": tokens_in, "tokens_out": tokens_out,
            "error": result.get("error")}


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Sweep effort on real tickets; report cost vs accuracy.")
    ap.add_argument("tickets", type=Path,
                    help="Directory of real ticket images/PDFs (read only).")
    ap.add_argument("--levels", default="low,medium,high",
                    help="Comma-separated effort levels, cheapest first.")
    ap.add_argument("--repeats", type=int, default=3,
                    help="Trials per level. One trial decides nothing.")
    ap.add_argument("--reference", default="high",
                    help="The level other levels are compared against.")
    ap.add_argument("--golden", type=Path,
                    help="Optional JSON of hand-checked values per ticket, "
                         "scored instead of level-vs-level agreement.")
    ap.add_argument("--out", type=Path, required=True,
                    help="Output directory. NOT inside the repo — the files "
                         "carry extracted ticket field values.")
    ap.add_argument("--rung", default="",
                    help="Escalation rung model to sweep (default: the first "
                         "rung of VISION_ESCALATE_MODELS).")
    ap.add_argument("--keep-initials", action="store_true",
                    help="Keep patient initials in the output files.")
    ap.add_argument("--yes", action="store_true",
                    help="Actually spend money. Without it, estimate only.")
    args = ap.parse_args()

    from app.pipeline import vision

    levels = [x.strip().lower() for x in args.levels.split(",") if x.strip()]
    bad = [x for x in levels if x not in vision.EFFORT_LEVELS]
    if bad:
        print(f"unknown effort level(s): {', '.join(bad)}; "
              f"expected from {', '.join(vision.EFFORT_LEVELS)}")
        return 2

    repo = Path(__file__).resolve().parent.parent
    if args.out.resolve() == repo or repo in args.out.resolve().parents:
        print(f"refusing to write inside the repo ({args.out}). These files "
              f"carry ticket field values; put them somewhere else.")
        return 2

    files = sorted(p for p in args.tickets.iterdir()
                   if p.suffix.lower() in IMAGE_SUFFIXES | PDF_SUFFIXES)
    if not files:
        print(f"no ticket images or PDFs in {args.tickets}")
        return 2

    # Which reader the sweep exercises. Effort only exists on Anthropic, so a
    # sweep of the OpenRouter primary would compare three identical requests.
    ladder, why = vision.escalation_ladder()
    if not ladder:
        print(f"no escalation rung available to sweep: {why}")
        return 2
    rung = next((r for r in ladder if r["model"] == args.rung), None) \
        if args.rung else ladder[0]
    if rung is None:
        print(f"no rung named {args.rung!r}; ladder is "
              f"{', '.join(r['model'] for r in ladder)}")
        return 2

    edges: list = []
    pages = {}
    for f in files:
        try:
            pages[f.name] = _load_pages(f, edges)
        except Exception as e:
            print(f"  ! could not read {f.name}: {e}")
    pages = {k: v for k, v in pages.items() if v}
    n_images = sum(len(v) for v in pages.values())
    n_calls = n_images * len(levels) * args.repeats

    print(f"Reader under test : {rung['model']} ({rung['provider']})")
    print(f"Tickets           : {len(pages)} files, {n_images} page images")
    print(f"Levels            : {', '.join(levels)}  x {args.repeats} repeats")
    print(f"Paid API calls    : {n_calls}")
    # Sized from the measured shape of one escalated read: ~4,784 image tokens
    # against Anthropic's cap, ~1,624 system prompt, and an output that is the
    # whole thing being measured. The range is the output varying with effort.
    print(f"Rough cost        : ${n_calls * 0.018:.2f} - ${n_calls * 0.08:.2f} "
          f"(Sonnet-to-Opus rates, light-to-heavy output)")
    if edges:
        over = [e for e in edges if e > 2180]
        if over:
            print(f"Note              : {len(over)} image(s) exceed ~2180px on "
                  f"the long edge; Anthropic downscales those to its "
                  f"4,784-visual-token cap before reading.")
    if not args.yes:
        print("\nEstimate only. Re-run with --yes to spend this.")
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    golden = json.loads(args.golden.read_text()) if args.golden else None

    rows = []
    for name, imgs in pages.items():
        for page, img in enumerate(imgs):
            for level in levels:
                for trial in range(args.repeats):
                    print(f"  {name} p{page} {level} #{trial + 1} ... ",
                          end="", flush=True)
                    try:
                        got = _call(img, level, rung)
                    except Exception as e:
                        print(f"FAILED ({e})")
                        rows.append({"ticket": name, "page": page,
                                     "level": level, "trial": trial,
                                     "failed": str(e)})
                        continue
                    flat = _flatten(got["result"], args.keep_initials)
                    filled = sum(1 for v in flat.values() if v not in (None, ""))
                    print(f"${got['usd']:.4f}  {got['tokens_out']}↓  "
                          f"{got['seconds']}s  {filled} fields"
                          + (f"  ERROR: {got['error']}" if got["error"] else ""))
                    rows.append({
                        "ticket": name, "page": page, "level": level,
                        "trial": trial, "usd": got["usd"],
                        "tokens_in": got["tokens_in"],
                        "tokens_out": got["tokens_out"],
                        "seconds": got["seconds"], "error": got["error"],
                        "filled": filled, "fields": flat,
                    })

    (args.out / "raw.json").write_text(json.dumps(rows, indent=2, default=str))
    _report(rows, levels, args.reference, golden, args.out)
    print(f"\nWrote {args.out / 'raw.json'} and {args.out / 'report.tsv'}.")
    print("Those files carry extracted ticket field values — keep them out of "
          "the repo and off anything shared.")
    return 0


def _report(rows, levels, reference, golden, out: Path):
    """The matrix, plus every field value laid side by side per ticket."""
    ok = [r for r in rows if not r.get("failed")]

    # Level-vs-level agreement, computed against the reference level's FIRST
    # trial for each ticket+page, so repeats measure the level's own variance.
    ref = {}
    for r in ok:
        if r["level"] == reference and r["trial"] == 0:
            ref[(r["ticket"], r["page"])] = r["fields"]

    print("\n" + "=" * 78)
    print(f"{'level':8} {'$/read':>9} {'out tok':>8} {'secs':>6} "
          f"{'filled':>7} {'agree%':>7} {'errors':>7}")
    print("-" * 78)
    summary = {}
    for level in levels:
        mine = [r for r in ok if r["level"] == level]
        if not mine:
            continue
        agree_num = agree_den = 0
        for r in mine:
            truth = (golden or {}).get(r["ticket"]) or ref.get(
                (r["ticket"], r["page"]))
            if not truth:
                continue
            for k, v in truth.items():
                if k not in r["fields"]:
                    continue
                agree_den += 1
                agree_num += int(str(r["fields"][k]) == str(v))
        pct = (100.0 * agree_num / agree_den) if agree_den else float("nan")
        summary[level] = {
            "usd": statistics.mean(x["usd"] for x in mine),
            "tokens_out": statistics.mean(x["tokens_out"] for x in mine),
            "seconds": statistics.mean(x["seconds"] for x in mine),
            "filled": statistics.mean(x["filled"] for x in mine),
            "agree_pct": pct, "errors": sum(1 for x in mine if x["error"]),
            "reads": len(mine),
        }
        s = summary[level]
        print(f"{level:8} {s['usd']:>9.4f} {s['tokens_out']:>8.0f} "
              f"{s['seconds']:>6.1f} {s['filled']:>7.1f} {pct:>7.1f} "
              f"{s['errors']:>7}")
    print("=" * 78)
    basis = "hand-checked golden values" if golden else f"the {reference} run"
    print(f"agree% is per-field agreement with {basis}. "
          f"{'It cannot show a level reading BETTER than the reference.' if not golden else ''}")
    if len(summary) > 1:
        cheap, dear = levels[0], levels[-1]
        if cheap in summary and dear in summary and summary[dear]["usd"]:
            ratio = summary[cheap]["usd"] / summary[dear]["usd"]
            print(f"{cheap} costs {ratio:.0%} of {dear} per read.")
    print("A gap of a field or two, or a cent or two, is noise. If the levels "
          "are within that of each other, run more repeats before deciding.")

    # Side by side, which is what actually gets read by a person.
    lines = ["ticket\tpage\tfield\t" + "\t".join(levels)]
    keys, seen = [], set()
    for r in ok:
        for k in r["fields"]:
            if (r["ticket"], r["page"], k) not in seen:
                seen.add((r["ticket"], r["page"], k))
                keys.append((r["ticket"], r["page"], k))
    for ticket, page, k in keys:
        cells = []
        for level in levels:
            vals = {str(r["fields"].get(k)) for r in ok
                    if r["level"] == level and r["ticket"] == ticket
                    and r["page"] == page and k in r["fields"]}
            cells.append(" | ".join(sorted(vals)) if vals else "")
        if len(set(cells)) > 1 or any(cells):
            lines.append(f"{ticket}\t{page}\t{k}\t" + "\t".join(cells))
    (out / "report.tsv").write_text("\n".join(lines) + "\n")

    json.dump(summary, (out / "summary.json").open("w"), indent=2)


if __name__ == "__main__":
    raise SystemExit(main())
