# Using the ticket tool

<https://usage.90ten.life>

This turns the day's implant usage tickets into a spreadsheet you check and
correct. It is deliberately **not** fully automatic: it reads what it can,
colours what it is unsure about, and asks you to look.

Corrections are not wasted effort. Every one you send back is remembered, so
the same ticket type needs less correcting next month than it does today.

---

## The five steps

The **Process Tickets** tab runs top to bottom.

### 1. Upload today's tickets

Drop in photos (JPEG/PNG) or PDFs. A multi-page PDF becomes **one ticket per
page**, which is what you want — each page is a different surgery.

You'll get a card listing each file.

- **"Tickets received"** — all good.
- **A line per file that failed**, each with its own reason. Read them; five
  files can fail for five different reasons.
- **An amber note on a file that worked** — it processed, but something about
  it will make it read worse. The commonest one is a low-resolution scan; see
  [Getting better results](#getting-better-results).

If a file says the bytes were **lost on the way here**, the file is fine and
the upload was interrupted — just try again.

### 2. Extract the data

Press **Extract the data**. This reads every pending ticket and builds the
spreadsheet.

**It takes a while, and that's on purpose.** Each ticket is scanned for
barcodes twice at different sizes, and any ticket left with a blank cell is
re-read by a second and sometimes a third AI model. A couple of minutes for a
handful of tickets is normal.

**Before a big run, press "Test AI connection".** It makes one tiny live call
and tells you in seconds whether reading will work. A batch started while the
AI reader is down would consume your tickets and hand back an empty sheet — so
the app now refuses to start one, but it's still better to know first.

### 3. Review the spreadsheet

Download it and go through the coloured cells.

| Colour | What it means | What to do |
|---|---|---|
| No fill | Read confidently from a barcode or confirmed against reference data | Nothing |
| **Amber** | A suggestion. Something was read, but it isn't certain | **Check it.** Correct if wrong |
| **Red** | Couldn't read this at all | **Type it in** |
| **Yellow** | Marked as wasted | Confirm that's right |

A cell is confident because **two sources agree**, not because a model felt
sure. Amber is not a failure — it's the tool being honest, and it's exactly
where your attention is worth most.

Watch the **Notes** column. It carries per-ticket warnings — including "this
scan is low resolution" and "a stronger reader had a second go at this one".

Also check the **grand total**. If the ticket's handwritten total doesn't match
the line items, the sheet says so. That usually means a price was misread or
missed.

### 4. Send back your corrections

Upload the corrected spreadsheet. This is the step that makes next month
easier — it harvests what you fixed into the tool's memory:

- REF → description and size
- Hospital → the price it actually pays
- Rep code → rep and territory
- Surgeon spellings → one canonical name

You can see what it has learned under **History → "What the tool has learned"**.

**Don't skip this step.** Without it the tool makes the same mistakes forever.

### 5. Fill in missing prices

For tickets still missing prices, this fills them from what has been learned
for that hospital. It only fills genuinely empty cells — it will never
overwrite a price somebody wrote on the ticket.

---

## The other tabs

### History

| Panel | What it's for |
|---|---|
| **Work done** | Past batches, grouped by month. Re-download any sheet |
| **What the reading costs** | AI spend over the last 14 days, per ticket and projected per month |
| **What you keep having to fix** | Which fields you correct most often — the best guide to what's worth improving |
| **What the tool has learned** | How many facts it's accumulated |

"What you keep having to fix" is the most useful screen here. If one column
dominates, say so — it's a fixable problem.

### Reference Data

Where you re-upload the Expiry Log and the product/surgeon masters when they
change, and set up the daily status email.

It also has **Reading quality** — two settings that trade accuracy against cost
and time. See [Getting better results](#getting-better-results).

### Debug

Upload a **single** ticket and watch every step: what the barcodes found, what
the AI read, how long each step took, and the final values with their colours.

Use it when one ticket behaves strangely. It's much faster than re-running a
whole batch to see what happened.

---

## Getting better results

The single biggest lever isn't in the app — **it's the scanner.**

A ticket scanned at 300–400 DPI reads its barcodes reliably. One scanned lower
doesn't, and the Lot and Expiry columns come back blank for your team to type
in by hand. When the app spots this it says so, naming the actual pixel size.
If you see that warning often, it's worth a conversation with whoever scans
them — it's a settings change at their end that saves typing at yours.

### Reading quality (Reference Data tab)

Two settings, both reversible, both showing what they cost as you change them:

**How large a picture the AI reader gets.** Bigger means small print on labels
arrives more legibly — below about 15 pixels of text height, REF codes start
losing characters. Bigger also costs more per ticket; the panel shows both
numbers as you move the slider.

**Scan each ticket for barcodes a second time.** Finds about a quarter more
barcodes — so fewer blank Lot and Expiry cells — and adds roughly 12 seconds
per ticket.

The defaults are the measured sweet spot. Change them if your tickets or your
priorities differ, and change them back if it doesn't help — nothing here is
permanent, and no deploy is needed.

---

## When something goes wrong

Tell your controller, and give them:

- **What you were doing** — uploading, extracting, or downloading
- **The exact message**, or a screenshot
- **Whether it was one file or all of them**

Your controller has a triage guide (`docs/CONTROLLER_TRIAGE.md`) that turns
that into something specific before it reaches Ashesh.

**Please don't send patient names, dates of birth or MRNs** in a message or a
screenshot. Ticket numbers and file names are fine.

---

## Two things worth knowing

**Ticket images are stored whole, patient sticker included.** The sticker is
not masked. Storage is HIPAA-compliant and the ticket image is sent to the AI
reader as-is — a deliberate decision, because masking was clipping the Surgery
Date and Surgeon out of the header on differently-framed photos and costing
more accuracy than it bought.

**The reading is done by an outside AI service.** Which one depends on
configuration; the current default has no BAA. Ashesh approved this knowingly to
cut cost. If that matters for a particular hospital's tickets, raise it with
him before uploading them.
