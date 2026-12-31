"""Single source of truth for the app version and changelog.

Increment VERSION on every meaningful release. Keep CHANGELOG in reverse
chronological order (newest first). The /version API and the UI "What's New"
panel both read from here.
"""

VERSION = "2.39.0"

CHANGELOG: list[dict] = [
    {
        "version": "2.39.0",
        "date": "2026-12-31",
        "notes": [
            "A second or third reader is now asked only about the cells the "
            "reader before it left empty, instead of re-reading and re-writing "
            "the whole ticket — the written answer for a six-line ticket drops "
            "from about 577 tokens to about 95",
            "Fixed a way a re-read could have put a price against the wrong "
            "implant: the two reads' lines are now paired by the line number "
            "on the ticket rather than by their position in the list",
        ],
    },
    {
        "version": "2.38.0",
        "date": "2026-12-31",
        "notes": [
            "How hard the AI readers think is now a setting (VISION_EFFORT) "
            "rather than fixed in the code, so it can be measured instead of "
            "argued about — it is the one setting that moves what the reading "
            "costs, because the second and third readers' thinking is most of "
            "their bill",
            "Added a sweep that reads the same real tickets at each setting "
            "and reports the cost against what each one actually read, so the "
            "trade is a number rather than a guess",
            "Nothing about the reading changed: the default is the same "
            "setting that has shipped since 2.20.0",
        ],
    },
    {
        "version": "2.37.2",
        "date": "2026-12-11",
        "notes": [
            "The written guides now name Ashesh rather than Andy",
        ],
    },
    {
        "version": "2.37.1",
        "date": "2026-12-11",
        "notes": [
            "The controller's triage guide now points at the in-app "
            "'Something not working?' section, so he can send people there "
            "instead of relaying problems they could have solved themselves",
        ],
    },
    {
        "version": "2.37.0",
        "date": "2026-12-11",
        "notes": [
            "'How this works' at the top of the page now has a 'Something not "
            "working?' section. Seven things that commonly go wrong, each one "
            "opening to say what it means and what to do \u2014 most of them you "
            "can sort out yourself in a minute",
            "It covers what each upload failure message actually means, why "
            "extracting takes a couple of minutes on purpose, why red and "
            "amber cells are the tool working rather than breaking, and that "
            "blank Lot and Expiry columns are usually a scanner setting",
            "The last one is what to tell your controller if none of the "
            "others fit \u2014 four things that save a day of back and forth",
        ],
    },
    {
        "version": "2.36.2",
        "date": "2026-12-11",
        "notes": [
            "Both guides are now also available as Word files, for handing to "
            "someone or printing",
        ],
    },
    {
        "version": "2.36.1",
        "date": "2026-12-11",
        "notes": [
            "Two new guides: one for using the tool day to day, and one for "
            "the controller to work out what is actually wrong when somebody "
            "says 'the system is down' \u2014 a 60-second check, what each error "
            "message really means, and a template for reporting it",
            "Corrected a false claim in two older documents. They said the "
            "patient sticker is masked before anything reads or stores the "
            "image. That stopped being true in 2.19.0 when the mask was "
            "removed, and a stale compliance claim is worse than none",
        ],
    },
    {
        "version": "2.36.0",
        "date": "2026-12-11",
        "notes": [
            "New 'Reading quality' panel in Reference. The two settings that "
            "trade accuracy against cost and time are now sliders and a "
            "checkbox, not server config \u2014 changing one takes effect on the "
            "next ticket, with no deploy",
            "How large a picture the AI reader gets: the panel shows how tall "
            "the small print on a label arrives and what the reading costs "
            "per thousand tickets, updating as you move it, so you can see "
            "what a change buys before saving it",
            "Whether each ticket is scanned for barcodes twice: finds about a "
            "quarter more barcodes and adds roughly 12 seconds a ticket",
            "Values that would make tickets unreadable are refused with a "
            "reason, and the panel says whether the live setting came from "
            "here or from the server",
        ],
    },
    {
        "version": "2.35.0",
        "date": "2026-12-10",
        "notes": [
            "The AI reader now gets a bigger, sharper picture of each ticket. "
            "It was being sent a 1600-pixel copy, which puts the small print "
            "on a label at about 12 pixels tall — right on the edge of what "
            "can be read, and the likely reason a REF came back as "
            "MO-MSC-52/MF when the label says MO-MSFC-52/MF. It now gets "
            "2400 pixels, which puts that text at about 19",
            "This costs about a dollar more per thousand tickets. It can be "
            "turned back down with one setting if that ever matters",
            "Where a PDF has stretched a small scan across a huge page, the "
            "app now sends the size the scan actually is rather than paying "
            "to send it blown up",
        ],
    },
    {
        "version": "2.34.0",
        "date": "2026-12-10",
        "notes": [
            "Barcodes now read about a quarter better. Each ticket is scanned "
            "for barcodes twice, at two sizes, and the results pooled — on "
            "five real tickets that went from 17 codes found to 21. Which "
            "codes a single pass finds turns out to be close to luck, and "
            "pooling is what stops that costing you Lot and Expiry",
            "It adds about 12 seconds a ticket. Worth it for the fuller "
            "columns; it can be turned off if the wait matters more",
            "Corrects yesterday's warning about oversized pages, which was "
            "wrong. It said a large page had been read at low resolution and "
            "told you to re-scan — but those files hold the same detail "
            "either way, and re-scanning would not have helped. The warning "
            "is now about the resolution of the scan itself, which is the "
            "thing a scanner setting can actually change",
        ],
    },
    {
        "version": "2.33.0",
        "date": "2026-12-10",
        "notes": [
            "A ticket scanned onto an oversized page now says so, and says "
            "what to do: 'This PDF is 30 x 41 inches — about 4x a letter "
            "page. It had to be read at 156 DPI instead of 400, and barcodes "
            "need about 300 DPI, so Lot and Expiry may come back blank. "
            "Re-scan at letter size and upload it again.' It still "
            "processes — it just reads worse, and you can now fix that",
            "The note stays on the ticket as well as on the upload card, so "
            "it is still there when somebody is filling in the blank column "
            "and wondering why",
            "The upload card now gives a reason PER FILE. It used to take the "
            "first failure's message and print it once for the whole batch, "
            "so five files failing for five reasons looked like five of the "
            "same — which is exactly what happened last week",
            "Other upload errors now name the file, its size and what the "
            "contents look like",
        ],
    },
    {
        "version": "2.32.1",
        "date": "2026-12-10",
        "notes": [
            "The five tickets reported as unreadable all open perfectly. The "
            "files were never the problem — the bytes were being lost between "
            "the browser and the server, and nothing on the server could tell "
            "the difference",
            "The browser now sends each file's size with it. If less arrives "
            "than was sent, the app says so in exactly those terms and tells "
            "you to retry the upload, rather than blaming a file that is fine",
            "A file known to be incomplete is no longer parsed at all — "
            "reading half a PDF can only produce a misleading answer",
        ],
    },
    {
        "version": "2.32.0",
        "date": "2026-12-10",
        "notes": [
            "When a PDF won't open, the app now says which kind of problem it "
            "is instead of 'Failed to load document (PDFium: Data format "
            "error)'. A file that was cut off mid-upload, a file that isn't "
            "really a PDF, and a damaged one all gave that same message, so "
            "there was no way to tell whose problem it was",
            "A file that arrived incomplete now says so, with its size, and "
            "says the upload is the thing to retry. A file that arrived whole "
            "but won't open says to re-scan it instead",
            "The PDF library and the Supabase library are now pinned to "
            "verified version ranges. Both were unpinned, so which version a "
            "rebuild installed depended on when it happened",
        ],
    },
    {
        "version": "2.31.1",
        "date": "2026-11-02",
        "notes": [
            "Saving images works again. Being straight about why: it is not "
            "clear that anything here fixed it. Five explanations were tried "
            "and measurement disproved all of them — the saves now run at "
            "about 150 KB/s, which is healthy, so whatever was stalling them "
            "appears to have been on Supabase's side and to have passed",
            "What did change for good: saves are logged with their speed, "
            "give up in seconds instead of a minute and a half, and say what "
            "went wrong in words. A diagnostic script is included for the "
            "next time",
        ],
    },
    {
        "version": "2.31.0",
        "date": "2026-11-02",
        "notes": [
            "Images should save again. The connection to Supabase was using "
            "HTTP/2, which only lets a sender send 64 KB before the far end "
            "has to say 'carry on' — and that reply was never coming, so "
            "every upload over 64 KB sat waiting until it gave up. Every "
            "ticket image is over 64 KB; every database query is under it, "
            "which is why reading worked while saving didn't",
            "The connection settings shipped yesterday never actually "
            "applied — the wrong options object was used, the error was "
            "logged as a harmless note, and the app quietly kept the "
            "library's own settings. That note now says what it costs",
        ],
    },
    {
        "version": "2.30.2",
        "date": "2026-11-02",
        "notes": [
            "A failed image save is no longer retried twice over. The save "
            "already retries on its own, and the step above it was starting "
            "the whole thing again — four times, three saves each, for one "
            "failure. That is most of the wait before the error appeared",
            "Saving an image now gets a longer time limit than a database "
            "query does; they were sharing one, which only ever cut short a "
            "save that was working",
            "Every save is logged with its size and how long it took, so a "
            "failure says whether the connection was slow or simply hanging",
        ],
    },
    {
        "version": "2.30.1",
        "date": "2026-11-02",
        "notes": [
            "Fixed the slow debug trace that ended in 'Internal Server "
            "Error'. The hold-up was saving the image to storage, before any "
            "reading started — it hung, was retried four times at twenty "
            "seconds each, and then gave up. About eighty seconds of waiting "
            "for an error that was never going to change",
            "A failed save now gives up sooner and says what happened and "
            "whether to try again, instead of 'Internal Server Error'",
            "A save that fails no longer leaves a half-made ticket behind — "
            "it was leaving one for every retry",
        ],
    },
    {
        "version": "2.30.0",
        "date": "2026-11-02",
        "notes": [
            "The app now logs what it weighs at each stage of a run. Twice "
            "this week the server ran out of memory and was killed with no "
            "trace of why — an out-of-memory kill leaves no error message, "
            "the process simply stops. The last line in the log now names the "
            "stage it was in",
            "The Debug Console shows how long each step took. A trace that "
            "ran for two minutes could say what it did and nothing about "
            "where the time went",
            "/diag reports current and peak memory against the container's "
            "limit",
        ],
    },
    {
        "version": "2.29.1",
        "date": "2026-11-02",
        "notes": [
            "Finishes the Bad Gateway fix. 2.29.0 stopped the app from "
            "CREATING oversized pages; the ones already saved were still "
            "there, and every extraction run picked them up again and ran the "
            "server out of memory — which is why uploading an ordinary photo "
            "still failed",
            "An oversized image is now opened at a smaller size rather than "
            "opened whole and then shrunk, which is where the memory actually "
            "went. Three of them together went from 2.1 GB to 0.6 GB",
            "No change to a normal ticket. A phone photo, a scan and a "
            "letter-size page are all well inside the limit, and the barcodes "
            "read exactly as before",
        ],
    },
    {
        "version": "2.29.0",
        "date": "2026-11-02",
        "notes": [
            "Fixed the 'Bad Gateway' on upload. The server was running out of "
            "memory and being killed, so whatever request was in flight came "
            "back as a gateway error — usually an upload that had nothing to "
            "do with the cause",
            "A PDF page is now rendered once, on its own, and at a sensible "
            "size. Some scanner apps declare a page of 23x30 inches for an "
            "ordinary letter-size ticket, and rendering that at full "
            "resolution took over a gigabyte for a single page. A normal page "
            "is unchanged, so barcodes read exactly as well as before",
            "Pages are also handled one at a time instead of all at once. A "
            "ten-page PDF used nearly 1.9 GB and now uses under 0.4 GB; four "
            "uploaded together used to be enough to take the server down",
            "The Debug Console no longer renders every page of a PDF just to "
            "look at page 1",
        ],
    },
    {
        "version": "2.28.0",
        "date": "2026-10-31",
        "notes": [
            "A ticket with an empty cell now goes to Sonnet first, and only "
            "on to Opus for whatever Sonnet also couldn't read. Sonnet costs "
            "half what Opus does, so the expensive reader is now the "
            "exception rather than the first thing tried — without giving up "
            "a second look at anything",
            "Reverses 2.27.0, which stopped re-reading a missing price "
            "altogether. A cheaper second reader was the better answer: a "
            "price that IS written on the ticket still gets another look",
            "The app now follows the newest Sonnet and Opus by itself. The "
            "model version is no longer written into the settings, so a new "
            "release is picked up without an edit — and 'Test AI connection' "
            "names the readers a batch would actually use",
        ],
    },
    {
        "version": "2.27.0",
        "date": "2026-10-31",
        "notes": [
            "Reversed the same day by 2.28.0, and listed here only so the "
            "record is straight: this stopped a missing price from being "
            "re-read at all. The cost was real but the fix was too blunt",
        ],
    },
    {
        "version": "2.26.1",
        "date": "2026-10-31",
        "notes": [
            "The cost panel now counts the cached part of the instructions "
            "on the second, more expensive read. Those tokens are billed "
            "separately and were being left out, so escalated tickets looked "
            "cheaper than they were",
        ],
    },
    {
        "version": "2.26.0",
        "date": "2026-10-19",
        "notes": [
            "New 'What the reading costs' panel in History: what the AI has "
            "cost over the last fortnight, what that works out to per month at "
            "the current rate, the cost per ticket, and how often a ticket "
            "needed the second, more expensive read",
            "The 5pm email now carries the month-to-date figure. Both "
            "providers have stopped a batch by hitting a spending limit, and "
            "both times the first anybody knew was the failed run — the "
            "numbers were there all along and nothing was keeping them",
            "Costs are estimates from published prices. A model we have no "
            "price on file for shows its usage and no dollar figure, rather "
            "than a total that quietly leaves it out",
        ],
    },
    {
        "version": "2.25.1",
        "date": "2026-10-19",
        "notes": [
            "A ticket is no longer re-read by the same model that just read "
            "it. If the main reader is already set to the strong model, a "
            "second read asks the same model the same question and bills you "
            "twice for the answer",
        ],
    },
    {
        "version": "2.25.0",
        "date": "2026-09-30",
        "notes": [
            "Tickets are now read twice when it's worth it. The cheaper model "
            "reads everything; any ticket left with an empty Price, Surgeon, "
            "Hospital or Date is re-read by Claude Opus, which is the best "
            "reader available",
            "That only happens where there's a real gap, so the cost follows "
            "how often the first reader struggles rather than how many tickets "
            "you upload — cheaper than reading everything with Claude, and "
            "more accurate than reading everything with the cheaper model",
            "The ticket says when it was re-read and which cells prompted it, "
            "and says so too when the second read couldn't fill them either",
        ],
    },
    {
        "version": "2.24.0",
        "date": "2026-09-30",
        "notes": [
            "Far better at finding the barcodes, especially on forms that "
            "aren't the Maxx ticket. A distributor's own form that produced "
            "nothing at all now reads three of its four stickers, and a normal "
            "Maxx ticket that was quietly losing one now reads all four",
            "PDFs are rendered at higher resolution before anything reads "
            "them. A barcode that was too small to decode can't be recovered "
            "afterwards, so it has to be rendered large in the first place",
            "The picture sent to the AI is scaled down separately. It reads "
            "the same either way, so there was no reason to be paying to "
            "upload a much bigger one",
        ],
    },
    {
        "version": "2.23.0",
        "date": "2026-09-30",
        "notes": [
            "The Debug Console now accepts PDFs. It never did — it handed the "
            "PDF straight to the image reader, which cannot open one, and then "
            "blamed the photo. A perfectly clear ticket was being reported as "
            "unreadable",
            "When a ticket does go to the manual queue, the console now says "
            "what actually went wrong instead of blaming a patient region that "
            "hasn't existed since 2.19.0",
            "'What you keep having to fix' now looks at the last 14 days "
            "rather than 90. The reader and the extraction changed a great "
            "deal this week, and a 90-day window averages today's tool "
            "together with a materially different one",
        ],
    },
    {
        "version": "2.22.0",
        "date": "2026-09-30",
        "notes": [
            "Photos no longer get dropped when several are uploaded at once. "
            "A momentary connection blip used to report them as 'couldn't be "
            "uploaded' and lose them; the upload now waits a moment and tries "
            "again, the way processing already did",
            "Surgery dates are corrected to the current year. A ticket reading "
            "2024 on a 2026 form is a slip of the pen, and it was flowing "
            "through to the Date, Month and Year columns. The corrected date "
            "is amber with a note saying what it was changed from, so nothing "
            "is rewritten behind your back",
            "A December surgery processed in January is left alone — it really "
            "is from last year",
        ],
    },
    {
        "version": "2.21.0",
        "date": "2026-09-30",
        "notes": [
            "You can now choose which AI service reads the tickets. Alongside "
            "Claude there is an open-weight option that costs roughly a tenth "
            "as much — useful when a spend limit is what stopped a batch",
            "Whichever one is selected, everything else behaves identically: "
            "the same instructions, the same checks, the same 'Test AI "
            "connection' button, and the same refusal to start a batch it "
            "cannot read",
            "The spreadsheet's debug trace now records which model actually "
            "answered, so a question about reading quality can be traced to "
            "the model that produced it",
        ],
    },
    {
        "version": "2.20.0",
        "date": "2026-09-30",
        "notes": [
            "Fixes the 'tickets couldn't be read' error. The 2.19.0 build sent "
            "the AI reader a setting it rejects, so every ticket failed. That "
            "was our mistake, introduced by the previous fix",
            "New 'Test AI connection' button next to Extract data. It makes one "
            "small call and tells you in a few seconds whether the reader is "
            "working — you no longer have to run a whole batch to find out",
            "If the reader can't be reached, extraction now stops before it "
            "starts instead of working through every ticket and handing back a "
            "spreadsheet with nothing but barcode data. Your tickets stay "
            "exactly where they were, so a re-run picks them up untouched",
            "Moved to the current version of the AI model — same cost, better "
            "at reading handwriting — and it now reads each ticket more "
            "carefully than before",
        ],
    },
    {
        "version": "2.19.0",
        "date": "2026-09-30",
        "notes": [
            "Fixed the reason a batch came back with more than half the "
            "spreadsheet red. The AI reader was returning nothing at all — on "
            "every ticket — and the app reported success anyway, because the "
            "barcodes still decoded and the sheet still looked full",
            "A ticket the reader couldn't read is now marked EXTRACTION "
            "FAILED in the Notes column, the run tells you how many there "
            "were instead of saying your spreadsheet is ready, and the 5pm "
            "email says so too. A failure that can hide is a failure that "
            "will happen again unnoticed",
            "Red now means one thing: there was nothing to suggest. If the "
            "tool has a value — a read it wasn't sure of, a price it learned "
            "from your corrections, the hospital written on the ticket, or a "
            "number your grand total works out exactly — you get it in amber "
            "with a note saying where it came from. Confirming beats retyping",
            "The Hospital column now shows the hospital written on the "
            "ticket. It used to come only from the surgeon lookup, so a "
            "ticket that plainly said ENLOE came back blank and red",
            "When every line but one has a price, the missing one is worked "
            "out from the grand total and offered in amber. Two or more "
            "blanks aren't guessed at — you're told how much is unaccounted "
            "for and roughly how it splits",
            "The patient mask is gone. It was clipping the Surgery Date and "
            "Surgeon off the top of tickets it wasn't framed for, and when it "
            "couldn't place itself it quietly dropped the whole ticket from "
            "the spreadsheet",
        ],
    },
    {
        "version": "2.18.0",
        "date": "2026-09-30",
        "notes": [
            "New 'What you keep having to fix' panel in History. Every "
            "correction you've sent back, grouped by which field it was, worst "
            "first — so you can see where the tool is actually costing you "
            "review time instead of guessing",
            "It separates three very different things: cells the tool left "
            "blank, guesses it flagged amber and got wrong, and — the one "
            "worth watching — cells it was confident about and still got "
            "wrong. Those last ones aren't coloured, so nobody is ever asked "
            "to check them",
            "The data has been recorded since the learning loop shipped; this "
            "is the first time anything has read it",
        ],
    },
    {
        "version": "2.17.0",
        "date": "2026-09-29",
        "notes": [
            "Handwritten lines are no longer dropped. Pins, screws and "
            "instruments written straight onto the form — rather than carrying "
            "a peel-off label — were being discarded entirely. On one real "
            "ticket that was three lines and $175 of a $6,665 total",
            "A handwritten '(x2) 25ea' against a '$50.00' price box is now read "
            "as two items at $25, not one at $50",
            "Part numbers the reference tables have never seen are kept, using "
            "the description written on the form. Disposables will always trail "
            "the implant master, and losing the line is worse than not knowing "
            "its catalogue entry",
            "The patient mask no longer covers the Surgery Date and Surgeon. It "
            "was cutting through both on some ticket layouts, which is why "
            "those fields kept coming back blank or half-read",
        ],
    },
    {
        "version": "2.16.0",
        "date": "2026-09-25",
        "notes": [
            "Step 5 now teaches the tool. Send a priced spreadsheet back "
            "through step 4 and the prices are remembered against the part and "
            "hospital, so next month those cells arrive already filled instead "
            "of blank — step 5 has less to do each time",
            "A price you typed or changed is remembered as your decision and "
            "nothing later overwrites it. A price taken straight from the "
            "hospital price list is remembered too, but only until the next "
            "price list is uploaded, so it can never outlive the list it came "
            "from",
            "An estimate you didn't touch is deliberately NOT remembered. "
            "Otherwise the tool would start treating its own guesses as "
            "evidence and feeding them into the next guess",
            "Step 4 now tells you how many prices it remembered, and how many "
            "estimates it left alone",
        ],
    },
    {
        "version": "2.15.1",
        "date": "2026-09-25",
        "notes": [
            "Fixed the step 5 download button doing nothing when clicked. The "
            "prices were being filled in correctly and the file was saved — "
            "the button just wasn't wired to it",
            "The last run's spreadsheet can now be downloaded again after a "
            "page reload, instead of being reachable only in the moment it "
            "finished",
        ],
    },
    {
        "version": "2.15.0",
        "date": "2026-09-25",
        "notes": [
            "Fixed step 5 failing on real spreadsheets. The Entity column is "
            "read off the ticket photo, so one batch from one company arrives "
            "spelled several ways ('Maxx Orthopedics', 'Maxx Orthopedics, "
            "Inc.', sometimes just 'MAXX'), and any spelling the tool didn't "
            "recognise stopped the whole file. It now identifies the "
            "distributor from the MH/MO filename first, which is reliable",
            "One unidentifiable ticket no longer abandons the rest of the "
            "file — that row is reported as unpriced and the others go through",
            "Prices are now found on any tab of the price list, not only the "
            "one belonging to the ticket's distributor. On the first real "
            "spreadsheet that recovered 27 prices that existed but were being "
            "ignored. A price from the ticket's own tab is still green; one "
            "borrowed from another tab is rose, so you can see it came from "
            "elsewhere",
            "Hospitals written 'Methodist Hospital HCA' now match price-list "
            "entries written 'Methodist Hospital (HCA)'. Before this, 21 rows "
            "in one file were being matched to a different Methodist hospital "
            "altogether",
        ],
    },
    {
        "version": "2.14.0",
        "date": "2026-09-25",
        "notes": [
            "New daily status email. Every weekday at 5pm the app emails a "
            "short summary of what was done that day — or says plainly that "
            "nothing was run. A day nobody uses the tool otherwise looks "
            "exactly like a day with no surgeries, and goes unnoticed until "
            "month end",
            "The subject line carries the answer, so it's readable from a "
            "phone notification without opening anything. Several missed days "
            "in a row are counted in the subject too",
            "Set who receives it under Reference data -> Daily status email. "
            "You can change the list yourself; it doesn't need a new build",
            "'Send a test now' puts a real message on the wire immediately, so "
            "setup problems surface during setup rather than at 5pm",
            "The email contains counts only — never a patient, surgeon or "
            "hospital name",
        ],
    },
    {
        "version": "2.13.0",
        "date": "2026-09-23",
        "notes": [
            "New step 5: upload the spreadsheet and the tool fills in the "
            "prices that were left blank because the ticket quoted one "
            "construct total instead of a price per component",
            "Prices that came straight out of the hospital price list are "
            "filled in neon green — nothing to check. Estimated prices are "
            "rose — worth a look before you rely on them. Anything still red "
            "had nothing to go on, and the summary tells you why",
            "New 'Hospital Price List' tile under Reference Data. Uploading it "
            "replaces every tab, and step 5 can't run until it's there",
            "Wasted (yellow) components are left alone on purpose — what a "
            "wasted component is worth is your call, not a lookup",
            "A Maxx Health ticket is only ever priced from the Maxx Health tab, "
            "and a Maxx Orthopedics ticket from the Orthopedics tab, even when "
            "one spreadsheet holds both",
        ],
    },
    {
        "version": "2.12.2",
        "date": "2026-09-20",
        "notes": [
            "Fixed a privacy bug on Maxx Health tickets: the MH.../MO... file "
            "naming wasn't recognised, so Health tickets were treated as "
            "Orthopedics ones. The two layouts are mirror images, so the patient "
            "sticker was left visible while a blank area was covered instead. "
            "Health tickets are now identified correctly and masked in the right "
            "place — re-upload any recent Health tickets to have them re-masked",
        ],
    },
    {
        "version": "2.12.1",
        "date": "2026-09-20",
        "notes": [
            "Tuned how hard the AI thinks on each read — less on the initials, "
            "moderately less on the main ticket read — to cut the per-ticket "
            "cost. Keep an eye on the amber/red rate in History; if it climbs, "
            "this is the knob to turn back",
        ],
    },
    {
        "version": "2.12.0",
        "date": "2026-09-18",
        "notes": [
            "The usage spreadsheet has a new 'Inits' column, right after "
            "Surgeon, holding the patient's initials",
            "Initials are read from the patient sticker at upload time and only "
            "the two letters are kept — the stored photo is still fully "
            "redacted and the patient's name is never saved. Off unless "
            "EXTRACT_PATIENT_INITIALS is switched on",
        ],
    },
    {
        "version": "2.11.1",
        "date": "2026-07-08",
        "notes": [
            "Behind the scenes: the AI reading instructions are now cached "
            "between tickets, cutting the cost of each extraction",
        ],
    },
    {
        "version": "2.11.0",
        "date": "2026-07-08",
        "notes": [
            "History tab lists (past batches, correction uploads, daily "
            "learning impact) are now grouped by month with the current "
            "month expanded and older months collapsed — click a month to "
            "see its activity, so long-running history stays easy to scan",
            "'Retraining activity' and 'Work done' now show your full "
            "history instead of only the last two weeks",
        ],
    },
    {
        "version": "2.10.0",
        "date": "2026-07-07",
        "notes": [
            "Debug Console: after running a trace, you can now correct any "
            "field right there — REF, description, price, surgeon, hospital, "
            "and more — or click 'Confirm all as correct' to accept everything "
            "at once. Either way it teaches the same learned prices, "
            "descriptions, and surgeon/hospital links as re-uploading a "
            "corrected spreadsheet, without leaving the page",
            "The raw pipeline trace (barcode decode, AI read, per-line "
            "resolution) is still there, now tucked under a 'Raw trace' toggle",
        ],
    },
    {
        "version": "2.9.0",
        "date": "2026-07-07",
        "notes": [
            "Prices now stick to the right implant: each handwritten price is "
            "matched to its label by LOT and REF instead of by position, fixing "
            "tickets where prices landed on the wrong line, a label was counted "
            "twice, or one went missing",
            "Patient wristband barcodes are ignored — they no longer create an "
            "empty row or shift every price down a line",
            "Your corrections now directly improve extraction: learned "
            "barcode→part links, part descriptions/sizes, and surgeon/hospital "
            "links fill in when the master lists miss, and a blank price is "
            "filled from the learned price for that same hospital (shown amber "
            "with a note so you can verify)",
            "New 'surgeon/hospital links' learning category in the History tab",
            "A suspiciously large price (e.g. a '$' misread as an '8') is now "
            "flagged for review",
        ],
    },
    {
        "version": "2.8.0",
        "date": "2026-07-06",
        "notes": [
            "Upgraded the reading model to Claude Sonnet 5: it works from a much "
            "sharper view of your photos (roughly 2.7x the detail), so handwritten "
            "prices, quantities, and small printed REF codes read more accurately — "
            "expect more white cells and fewer amber ones on the same tickets",
        ],
    },
    {
        "version": "2.7.4",
        "date": "2026-07-02",
        "notes": [
            "UNIKO billing labels are now picked up: when a UNIKO instrument kit "
            "sticker is pasted on the ticket, the tool reads its printed part number "
            "(e.g. UKI0201-L) and adds it as a line — description, part type, and "
            "category filled automatically — even though the UNIKO label has no barcode",
        ],
    },
    {
        "version": "2.7.3",
        "date": "2026-07-02",
        "notes": [
            "New Debug Console tab: upload any ticket and see every step the pipeline took — "
            "which barcodes decoded (GTIN, LOT, REF), what the AI read for each field, which "
            "product master rows matched, whether the price agreed with what the tool learned, "
            "and exactly why each cell ended up white, amber, or red. Use it to answer "
            "'why did this come out wrong?' without guessing.",
        ],
    },
    {
        "version": "2.7.2",
        "date": "2026-06-25",
        "notes": [
            "Added a learning-safety banner at the top of 'What the tool has "
            "learned': it confirms at a glance that everything the tool has "
            "learned is still intact, and turns red to alert you if the learned "
            "facts ever shrink below the most it has ever held",
        ],
    },
    {
        "version": "2.7.1",
        "date": "2026-06-24",
        "notes": [
            "The 'What the tool has learned' blocks in the History tab are now "
            "clickable — tap any category (prices, part descriptions, reps, "
            "barcode→part links) to see the full list of what was learned and when",
        ],
    },
    {
        "version": "2.7.0",
        "date": "2026-06-24",
        "notes": [
            "Quantities greater than 1 are now captured: when a hospital writes a "
            "count for an item (e.g. '4 pins'), the row records that quantity and "
            "the line total scales accordingly, instead of always showing 1",
            "Added UNIKO as a recognized partner: the two UNIKO PointCloud Knee "
            "Instrument kits (UKI0201-L / UKI0201-R) now auto-fill their "
            "description, part type and category — and they keep working even after "
            "a monthly parts-file update",
        ],
    },
    {
        "version": "2.6.1",
        "date": "2026-06-24",
        "notes": [
            "Dates now read as Month/Day/Year (MM/DD/YYYY) everywhere — the "
            "spreadsheet's Expiry / Mfg / Surgery dates and the dates shown in the "
            "app — instead of the Year-Month-Day format",
            "The app now always loads the latest version after a deploy (no more "
            "needing a hard refresh to see new features like the History tab)",
        ],
    },
    {
        "version": "2.6.0",
        "date": "2026-06-24",
        "notes": [
            "New 'History' tab: see the work done (past batches), what you uploaded "
            "for retraining, and — most importantly — the impact of that learning",
            "'What the tool has learned' shows the running totals the tool has "
            "picked up from your corrections: prices, part descriptions, rep codes, "
            "and barcode→part links",
            "Retraining activity shows, per day, how many fields you corrected "
            "(blanks filled, guesses fixed) and what the tool learned from them",
            "'Getting better over time' is now a daily view with real dates instead "
            "of week numbers, and lives in the History tab",
        ],
    },
    {
        "version": "2.5.1",
        "date": "2026-06-23",
        "notes": [
            "Fixed tickets occasionally coming back empty with a 'Processing "
            "error' when several were extracted at once (a transient connection "
            "drop). The tool now retries automatically, so every ticket in a "
            "batch — including each page of a multi-page PDF — comes through",
        ],
    },
    {
        "version": "2.5.0",
        "date": "2026-06-23",
        "notes": [
            "You can now upload PDF tickets, not just photos. A multi-page PDF is "
            "treated as one ticket per page, so a single PDF holding several "
            "surgeries is split into the right number of tickets automatically",
            "A handwritten 'I/O' is now recognized as wasted (same as 'W')",
            "Fixed the 'Clear list' button in step 1 — it now properly clears your "
            "staged files and the result message",
            "Added a 'Start over' button that wipes the current session — your "
            "uploaded tickets and generated spreadsheet — and returns you to step "
            "1, after a confirmation prompt",
            "The Usage sheet now ends at Expiry Date (column M), with the Notes "
            "review column alongside it; the unused columns after it were removed",
        ],
    },
    {
        "version": "2.4.0",
        "date": "2026-06-23",
        "notes": [
            "Uploading tickets is much faster: the slow image-cleanup step that "
            "ran on every upload was removed — it wasn't needed for privacy "
            "masking and was actually making barcodes harder to read",
            "Extracting a batch is much faster: tickets are now processed in "
            "parallel instead of one at a time, and each ticket's results are "
            "saved in a single write instead of dozens of separate ones",
        ],
    },
    {
        "version": "2.3.0",
        "date": "2026-06-23",
        "notes": [
            "Much better at the handwritten prices: a price written with a '$' or "
            "commas (like $1,900.00) is now read correctly instead of being "
            "dropped, and a crossed-out / 'no charge' price is read as 0",
            "When the line prices add up to the handwritten Grand Total, the tool "
            "now trusts them (shown white/confident); when they don't add up it "
            "flags the prices amber for a quick check",
            "Sharpened the instructions the reader uses for handwritten prices, "
            "the freight fee, and the grand total",
        ],
    },
    {
        "version": "2.2.4",
        "date": "2026-06-23",
        "notes": [
            "Buttons for steps that aren't ready yet now appear clearly greyed "
            "out (not just faintly dimmed), so it's obvious at a glance which "
            "step you can act on — 'Extract data' and 'Download' stay grey until "
            "their step is reached",
        ],
    },
    {
        "version": "2.2.3",
        "date": "2026-06-23",
        "notes": [
            "Re-running 'Extract data' on the same tickets now replaces the "
            "previous results instead of adding a duplicate set of rows — so "
            "quantities and totals can't be silently doubled by extracting twice",
        ],
    },
    {
        "version": "2.2.2",
        "date": "2026-06-23",
        "notes": [
            "The guided steps now light up in order: 'Extract data' stays dimmed "
            "until you've uploaded tickets, and 'Download review spreadsheet' stays "
            "dimmed until the data has been extracted — so it's always clear which "
            "step is next",
        ],
    },
    {
        "version": "2.2.1",
        "date": "2026-06-23",
        "notes": [
            "Fixed the main reason recent spreadsheets came out blank: the data "
            "was being extracted and saved correctly, but a database read limit "
            "was dropping it before it reached the spreadsheet once enough tickets "
            "had been processed — every value is now read back in full",
            "This also restores the colour confidence shading and the Raw "
            "Extraction tab for all tickets",
        ],
    },
    {
        "version": "2.2.0",
        "date": "2026-06-23",
        "notes": [
            "New 'Raw Extraction' tab in the review spreadsheet: for every line it "
            "shows exactly what was read — whether the barcode decoded, the raw "
            "barcode contents (GTIN, Lot, Mfg, Expiry, Ref), what the photo-reader "
            "saw, and the final resolved values side by side",
            "Lines where the barcode didn't decode are flagged in red, so it's "
            "obvious at a glance when a label needs a clearer photo",
        ],
    },
    {
        "version": "2.1.1",
        "date": "2026-06-23",
        "notes": [
            "Uploading tickets is now resilient: if one photo can't be processed, "
            "the rest still go through and the page tells you exactly which one "
            "failed and why — instead of the whole upload erroring out",
            "Photos in an upload are now processed in parallel, so a batch of "
            "tickets finishes noticeably faster",
            "Hardened the patient-privacy gate: a ticket image is only ever stored "
            "after its patient sticker is confirmed masked — there is no path that "
            "could store an unredacted photo",
        ],
    },
    {
        "version": "2.1.0",
        "date": "2026-06-23",
        "notes": [
            "The app is now split into two clearly separated workflows you switch "
            "between with tabs: 'Process Tickets' for the daily photo-to-spreadsheet "
            "flow, and 'Reference Data' for the lookup sheets — so the two no longer "
            "get in each other's way",
            "You can now update each reference lookup sheet directly from the page — "
            "GTIN Codes, Part Info (Part Type & Category), Surgeon Info, and the "
            "Expiry Log — each with its own upload tile and 'last updated' line",
            "Each reference sheet shows how fresh it is (when it was last updated and "
            "how many rows it has), and updates take effect immediately for new batches",
        ],
    },
    {
        "version": "2.0.0",
        "date": "2026-06-22",
        "notes": [
            "New accountant deliverable: a flat 26-column output (plus a Source "
            "Image Filename) — one row per device unit — matching the agreed "
            "output_columns.csv exactly",
            "Device identity now comes from the barcode GTIN: GTIN → SKU (Ref "
            "Number) → Description / Part Type / Category, looked up from the new "
            "product master (no more reading descriptions off the photo)",
            "Surgeon + distributor code now resolve the surgeon, hospital and "
            "region automatically, and flag when the code doesn't match the surgeon",
            "Reads the printed REF code (240) straight off the barcode, and reads "
            "barcodes reliably on full-size phone photos",
            "Wasted components (a handwritten 'W') are kept as a usage row, "
            "highlighted yellow with a WASTED note — and still count toward the total",
            "One row per implant unit so every lot stays traceable",
        ],
    },
    {
        "version": "1.3.0",
        "date": "2026-06-22",
        "notes": [
            "New 'Usage' output sheet with exactly the columns your accountants "
            "need: Reload Code, Surgeon, Distributor Code, Surgery Date/Month/Year, "
            "Hospital, Quantity, Price, Lot, Reference, Expiration",
            "Added a File column so each row traces back to the source photo "
            "(uses the uploaded file's name)",
            "The reference log card now shows when it was last updated",
            "Fixed the What's New window so it opens and closes reliably (X, Esc, "
            "or click outside)",
        ],
    },
    {
        "version": "1.2.0",
        "date": "2026-06-22",
        "notes": [
            "Device columns (REF, Description, Size, LOT, expiry) now fill in even "
            "when the barcode won't scan: the tool reads the printed REF/LOT and "
            "looks up the rest in the Expiry Log",
            "Descriptions and sizes come straight from your Expiry Log, matched by "
            "REF or LOT",
            "OCR-read references that match the log show amber (double-check) rather "
            "than blank",
        ],
    },
    {
        "version": "1.1.1",
        "date": "2026-06-21",
        "notes": [
            "Expiry Log upload now explains the real problem when Supabase rejects "
            "a write — a wrong service key is named and pointed to the fix, instead "
            "of a cryptic error",
            "Fixed the What's New window not closing when you press the X",
            "Added a self-check (visit /diag) that confirms the database key is set "
            "up correctly, without ever exposing the key",
        ],
    },
    {
        "version": "1.1.0",
        "date": "2026-06-21",
        "notes": [
            "Improved error messages: the UI now shows exactly what went wrong",
            "Added What's New panel to track updates going forward",
            "Expiry Log ingest moved off the request thread for large files",
        ],
    },
    {
        "version": "1.0.0",
        "date": "2026-06-18",
        "notes": [
            "Initial release: upload ticket photos and get a colour-coded spreadsheet",
            "Barcode auto-read (GS1 DataMatrix + linear codes)",
            "Claude AI vision fallback for handwritten fields",
            "White / amber / red confidence coloring",
            "Correction learning loop — the tool improves with every fixed sheet",
            "Expiry Log reference database (upload once, matched automatically)",
        ],
    },
]
