# First-line triage — for the controller

**You are the first line.** When someone says "the system is down", that sentence
on its own costs a day: it could be the AI reader, the server, their network,
their file, or nothing at all. Ten minutes with this guide turns it into one
specific sentence, and a specific sentence usually gets fixed the same day.

Everything here is done in a **browser**. You do not need a terminal, a
password, or anything installed. The app is at <https://usage.90ten.life>.

> **If you only have two minutes:** run [the 60-second check](#the-60-second-check),
> then send what [What to send Ashesh](#what-to-send-ashesh) asks for. Don't
> diagnose — just make the report specific.

---

## Before it reaches you

Your users can already answer some of this themselves. At the top of
<https://usage.90ten.life> there is a **How this works** panel, and inside it a
**Something not working?** section that opens out into seven common problems —
what each upload error actually means, why extracting takes a couple of
minutes, why red and amber cells are the tool working rather than breaking, and
that blank Lot and Expiry columns are usually a scanner setting.

**Point people at it.** Three of the seven end in something they can fix
themselves in a minute, and two of them are "this is normal". That is most of
what gets reported.

The last entry tells them what to send you when none of the others fit, which
is why their reports should already contain the four things in
[What to send Ashesh](#what-to-send-ashesh).

---

## The 60-second check

Do these in order. Stop at the first one that fails — that's your answer.

| # | Do this | If it's fine | If it's not |
|---|---|---|---|
| 1 | Open <https://usage.90ten.life> | The page loads with the four tabs | → [A. The site won't load](#a-the-site-wont-load) |
| 2 | **Process Tickets** tab → **Test AI connection** | Green: "The AI reader is working" | → [B. The AI reader is down](#b-the-ai-reader-is-down) |
| 3 | Upload one ticket you know is good | "Tickets received" | → [C. An upload failed](#c-an-upload-failed) |
| 4 | Press **Extract the data** | It finishes and a spreadsheet appears | → [D. Extraction failed or hung](#d-extraction-failed-or-hung) |
| 5 | Open the spreadsheet | Values are filled in | → [E. It ran, but the data is wrong](#e-it-ran-but-the-data-is-wrong) |

If all five pass, **the system is not down.** Go to
[F. It works for you but not for them](#f-it-works-for-you-but-not-for-them).

---

## A. The site won't load

Try <https://usage.90ten.life/health> — a nearly blank page showing `{"status":"ok"}`.

| What you see | What it means | What to do |
|---|---|---|
| `{"status":"ok"}` | The server is **up**. The problem is the other person's browser or network. | Go to [F](#f-it-works-for-you-but-not-for-them) |
| **Bad Gateway** / **502** | The server is running but the app inside it isn't answering. Usually it ran out of memory and restarted. | Wait 60 seconds and reload. If it comes back, **still tell Ashesh** — it will happen again. If not, it's an Ashesh job. |
| **This site can't be reached** / timeout | Nothing is answering at all. | Check a different site to rule out your own internet, then tell Ashesh. |
| A certificate or privacy warning | The security certificate has expired. | Ashesh job — say exactly that. |

**Important:** "Bad Gateway" during an upload is often **not about the upload**.
It usually means the app restarted while that request was in flight, and the
file is innocent. Note what was happening at the time and move on.

---

## B. The AI reader is down

**Process Tickets** tab → **Test AI connection**. This makes one tiny real call
to the AI service, so it tells you the truth rather than a guess.

| What it says | What it means | What to do |
|---|---|---|
| "The AI reader is working. Answering as *qwen/…*" | Working. Reading will run. | Not your problem — keep going |
| "Second readers ready, in order: *claude-sonnet-… → claude-opus-…*" | The backup readers are reachable too | Good |
| "Second reader unavailable: …" | The **main** reader is fine; only the backup is down. Tickets still read, but a cell the first reader misses won't get a second look. | Tell Ashesh, but don't stop work |
| "The AI reader can't be reached" | Nothing will extract. Every ticket would come back blank. | **Don't run a batch.** Open "Show technical detail" and send Ashesh that text verbatim |

### What the technical detail usually means

| If it contains | Plain meaning |
|---|---|
| `budget` or `credit` or `402` | The AI account has run out of money or hit a spending cap |
| `401` or `invalid_api_key` | The key is wrong or expired |
| `429` | Too many requests right now — usually fixes itself in minutes |
| `timeout` / `timed out` | The AI service isn't answering |
| `ANTHROPIC_API_KEY is not set` / `OPENROUTER_API_KEY is not set` | A setting is missing on the server |

Copy the whole line. The exact words are the diagnosis.

---

## C. An upload failed

Since v2.33 the upload card gives **one line per file**, each with its own
reason. Read each line — five files can fail five different ways.

| The message says | What actually happened | What to do |
|---|---|---|
| "only 512,536 of 1,025,073 bytes arrived — … lost on the way here" | The file was fine; the **connection dropped mid-upload** | Have them try again, ideally on a better connection. If it keeps happening to one person, it's their network |
| "the file arrived incomplete — … no end-of-file marker" | Same thing — cut off in transit | Retry the upload |
| "this is not a PDF — it is … starting with …" | Wrong file, or a renamed file | Ask them to open it on their own machine. If it won't open there, it's their file |
| "a PDF … that could not be opened — it ends correctly, so it is damaged" | The file genuinely is broken | Ask them to re-scan or re-export it |
| "The image could not be saved to storage — Supabase did not respond in time" | **Our storage** didn't answer. The file is fine | Retry once. If it keeps failing, Ashesh job — say "storage timeouts on upload" |
| "Could not process the request: …" plus a file name and size | Something else | Send Ashesh the whole line |

### The amber warning that isn't a failure

> *"This PDF holds a 1206 x 1551 pixel scan. Tickets read best from about 2000
> pixels on the long edge…"*

This is **not** a failure — the ticket processed. It's telling you the scan is
low resolution, so some barcodes may not decode and Lot or Expiry may come back
blank. **This one you can fix yourself:** ask whoever scans those tickets to
raise the scanner resolution (300–400 DPI). That fills in columns your team is
currently typing by hand.

---

## D. Extraction failed or hung

**First: is it actually hung, or just slow?** A ticket takes a while on purpose —
barcodes are scanned twice, and a ticket with blank cells is re-read by a second
and sometimes a third AI model. **Two minutes for a few tickets is normal.**

If you want to see where the time goes, use the **Debug** tab (below) — it shows
how long each step took.

| What you see | What it means | What to do |
|---|---|---|
| A red box saying the AI reader is unavailable | The batch **refused to start** rather than quietly producing blank tickets. This is working as designed | Go to [B](#b-the-ai-reader-is-down) |
| "N tickets couldn't be read" | It ran, but the AI returned nothing for some | Send Ashesh the number and the date |
| It spins for more than ~5 minutes on a handful of tickets | Possibly stuck | Reload the page and check **History** — if a batch appeared, it finished. If not, tell Ashesh |
| "Bad Gateway" partway through | The app restarted mid-run | → [A](#a-the-site-wont-load), and tell Ashesh — this one matters |

---

## E. It ran, but the data is wrong

This is usually **not** a fault — it's the system flagging its own uncertainty,
which is what it's for.

| Colour | Meaning | Who fixes it |
|---|---|---|
| No fill | Confident | — |
| **Amber** | A suggestion — check it, correct it if wrong | Your reviewer |
| **Red** | It couldn't read this at all | Your reviewer types it in |

Amber and red cells are **the product working**, not breaking. The thing to
watch is whether the *same* field is red on *every* ticket.

### The Debug tab — one ticket, in detail

**Debug** tab → upload a single ticket. You get every step, with timings and
what each step found. Use it when one ticket behaves oddly:

- **Barcode step found 0** on a ticket with clear labels → scan quality, or the
  labels are placed somewhere unusual.
- **Vision step says FAILED** → the AI reader; go to [B](#b-the-ai-reader-is-down).
- **A "Re-read by …" note** → a cell was blank so a stronger model had a go.
  Normal. If it also says "still empty", nothing could read it.
- **A step taking 60s+** → worth telling Ashesh, with the step name.

### Worth escalating to Ashesh as a pattern, not an incident

- A REF code consistently read slightly wrong (`MO-MSC-52/MF` for
  `MO-MSFC-52/MF`) — one character dropped
- "Grand total … != sum of lines …" on most tickets
- The same column red on every ticket in a batch

These are tuning problems, not outages. They're worth a message, not a panic.

---

## F. It works for you but not for them

If your 60-second check passed, the server is fine and the problem is on their
end. Ask them, in this order:

1. **What exactly did you see?** A screenshot beats a description every time.
2. **What were you doing — uploading, extracting, or downloading?**
3. **Does it still happen after a hard reload?** (Ctrl+Shift+R, or Cmd+Shift+R)
4. **Does it happen on a different device or network?** If it works on their
   phone and not their desk, it's their office network.
5. **Is it one file or all files?** One file is a file problem. All files is a
   system problem.

---

## The three pages that answer most questions

You can open these in a browser. They're plain text and safe to look at.

| Page | What it tells you |
|---|---|
| <https://usage.90ten.life/health> | Is the server alive at all? |
| <https://usage.90ten.life/health/vision> | Is the AI reader reachable? (same as the button) |
| <https://usage.90ten.life/version> | Which version is running — the first thing Ashesh will ask |

And inside the app:

| Where | What it tells you |
|---|---|
| **History** → "What the reading costs" | Whether spending is normal or has jumped |
| **History** → "What you keep having to fix" | Which fields your team corrects most — a tuning signal |
| **Reference Data** → "Reading quality" | The accuracy/cost settings. **Don't change these during an incident** — note what they say and move on |

---

## What to send Ashesh

Replace "the system is down" with this. It takes two minutes and usually saves a
day.

```
WHAT HAPPENED
  Who:            (name, and are they in the office or remote?)
  When:           (date and roughly what time)
  What they did:  (uploading / extracting / downloading the sheet)
  What they saw:  (exact message, or a screenshot)

MY CHECKS
  Site loads (usage.90ten.life):      yes / no
  /health says ok:                    yes / no
  Test AI connection:                 green / red  — if red, the technical detail:
  Version (/version):                 2.xx.x
  I uploaded a known-good ticket:     worked / failed — message:
  I ran extraction:                   worked / failed — message:

HOW WIDE
  One person or several:
  One file or all files:
  Works on another device/network:    yes / no / didn't try
```

**Attach the file** if a specific ticket failed. A real file is worth more than
any description — the last round of "corrupt PDFs" turned out to be five
perfectly good files, and sending them settled it in minutes.

**Don't send:** patient names, dates of birth, or MRNs. Ticket numbers,
file names, and screenshots of *error messages* are fine.

---

## Things that are normal and don't need escalating

- A batch taking a couple of minutes for a handful of tickets
- Amber and red cells on a sheet — that's the review step, not a fault
- "Re-read by claude-…" notes on a ticket
- A one-off "couldn't be uploaded" that works on a retry
- The amber scan-resolution warning (that's a scanner setting, and you can fix it)

## Things to escalate immediately

- **Bad Gateway** more than once in a day
- **Test AI connection** red — nothing will extract until it's fixed
- Storage timeouts on several uploads in a row
- Any batch that reports tickets it couldn't read
