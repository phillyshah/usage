/*
 * app.js — UI logic for Usage.
 *
 * Wires the four-step guided flow plus the secondary sections. Plain
 * vanilla JS, ES modules, no framework. All server calls go through api.js
 * and surface friendly errors via toasts and inline notices.
 */
import { api, ApiError } from "./api.js";

/* ------------------------------------------------------------------ utils */
const $ = (sel, root = document) => root.querySelector(sel);

function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.class) node.className = opts.class;
  if (opts.text != null) node.textContent = opts.text;
  if (opts.html != null) node.innerHTML = opts.html;
  if (opts.attrs) for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
  for (const c of [].concat(children)) if (c) node.append(c);
  return node;
}

function fmtBytes(n) {
  if (!n && n !== 0) return "";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0, v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(v < 10 && i > 0 ? 1 : 0)} ${units[i]}`;
}

function pluralize(n, one, many) { return `${n} ${n === 1 ? one : (many || one + "s")}`; }

/** Format a date (ISO date or timestamp) as US MM/DD/YYYY. Date-only strings are
 *  parsed literally to avoid a timezone off-by-one. Empty/invalid -> "" / as-is. */
function mdy(value) {
  if (value == null || value === "") return "";
  const s = String(value);
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);     // YYYY-MM-DD[...] -> MM/DD/YYYY
  if (m) return `${m[2]}/${m[3]}/${m[1]}`;
  const d = new Date(s);
  if (isNaN(d.getTime())) return s;
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${mm}/${dd}/${d.getFullYear()}`;
}

/* SVG icon snippets reused in notices/toasts. */
const ICONS = {
  check: `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="8 12 11 15 16 9"/></svg>`,
  warn: `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12" y2="17"/></svg>`,
  error: `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12" y2="16"/></svg>`,
  info: `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><line x1="12" y1="11" x2="12" y2="16"/><line x1="12" y1="8" x2="12" y2="8"/></svg>`,
};

/* --------------------------------------------------------------- toasts */
const toastRegion = $("#toast-region");

function toast(kind, title, text = "", { timeout = 6000 } = {}) {
  const icon = kind === "success" ? ICONS.check : kind === "error" ? ICONS.error : ICONS.info;
  const node = el("div", { class: `toast is-${kind}`, attrs: { role: "status" } });
  node.append(
    el("span", { class: "toast-icon", html: icon, attrs: { "aria-hidden": "true" } }),
    el("div", { class: "toast-body" }, [
      el("div", { class: "toast-title", text: title }),
      text ? el("div", { class: "toast-text", text }) : null,
    ]),
  );
  const close = el("button", { class: "toast-close", text: "×", attrs: { "aria-label": "Dismiss notification", type: "button" } });
  const remove = () => { node.remove(); };
  close.addEventListener("click", remove);
  node.append(close);
  toastRegion.append(node);
  if (timeout) setTimeout(remove, timeout);
}

/* ------------------------------------------------------------- notices */
/**
 * Render a friendly inline notice into a result container.
 * For errors we add a collapsible "Show technical detail" area.
 */
function renderNotice(container, kind, title, bodyNodes = [], detail = "") {
  container.hidden = false;
  container.replaceChildren();
  const icon = kind === "success" ? ICONS.check : kind === "warn" ? ICONS.warn
    : kind === "error" ? ICONS.error : ICONS.info;
  const body = el("div", { class: "notice-body" }, [
    el("div", { class: "notice-title", text: title }),
  ]);
  for (const n of [].concat(bodyNodes)) if (n) body.append(n);

  if (detail) {
    const pre = el("pre", { class: "detail-pre", text: detail });
    pre.hidden = true;
    const toggle = el("button", {
      class: "detail-toggle", text: "Show technical detail",
      attrs: { type: "button", "aria-expanded": "false" },
    });
    toggle.addEventListener("click", () => {
      const open = pre.hidden;
      pre.hidden = !open;
      toggle.textContent = open ? "Hide technical detail" : "Show technical detail";
      toggle.setAttribute("aria-expanded", String(open));
    });
    body.append(toggle, pre);
  }

  const notice = el("div", { class: `notice is-${kind}` }, [
    el("span", { class: "notice-icon", html: icon, attrs: { "aria-hidden": "true" } }),
    body,
  ]);
  container.append(notice);
}

function errorDetail(err) {
  if (err instanceof ApiError) return err.detail || `Status ${err.status}`;
  return String(err && err.message ? err.message : err);
}

/* --------------------------------------------------- file picker module */
/**
 * Wires a dropzone + hidden input + file list into a reusable picker.
 * Tracks selected File objects, renders removable rows (with thumbnails
 * for images), and toggles the submit/clear buttons. Returns helpers.
 */
function createPicker({ dropzone, input, listEl, submitBtn, clearBtn, multiple = true, accept = () => true }) {
  let files = [];

  function accepted(file) { return accept(file); }

  function setFiles(next) {
    files = multiple ? next : next.slice(0, 1);
    render();
  }

  function addFiles(fileLike) {
    const incoming = Array.from(fileLike).filter(accepted);
    if (incoming.length === 0) return;
    setFiles(multiple ? files.concat(incoming) : incoming);
  }

  function removeAt(i) { files.splice(i, 1); render(); }

  function clear() { files = []; render(); }

  function render() {
    listEl.replaceChildren();
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      const row = el("li", { class: "file-row" });

      if (f.type && f.type.startsWith("image/")) {
        const img = el("img", { class: "file-thumb", attrs: { alt: "", "aria-hidden": "true" } });
        const url = URL.createObjectURL(f);
        img.src = url;
        img.addEventListener("load", () => URL.revokeObjectURL(url), { once: true });
        row.append(img);
      }

      row.append(el("div", { class: "file-meta" }, [
        el("div", { class: "file-name", text: f.name }),
        el("div", { class: "file-size", text: fmtBytes(f.size) }),
      ]));

      const rm = el("button", {
        class: "file-remove", text: "×",
        attrs: { type: "button", "aria-label": `Remove ${f.name}` },
      });
      rm.addEventListener("click", () => removeAt(i));
      row.append(rm);
      listEl.append(row);
    }

    const has = files.length > 0;
    if (submitBtn) submitBtn.disabled = !has;
    if (clearBtn) clearBtn.hidden = !has;
  }

  // Click / keyboard on dropzone opens picker
  dropzone.addEventListener("click", (e) => {
    // The label's native behavior opens the input; avoid double-trigger.
    if (e.target === input) return;
  });
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); }
  });

  input.addEventListener("change", () => {
    addFiles(input.files);
    input.value = ""; // allow re-selecting the same file
  });

  // Drag & drop
  ["dragenter", "dragover"].forEach((evt) =>
    dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.add("is-dragover"); }));
  ["dragleave", "dragend", "drop"].forEach((evt) =>
    dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.remove("is-dragover"); }));
  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer && e.dataTransfer.files) addFiles(e.dataTransfer.files);
  });

  if (clearBtn) clearBtn.addEventListener("click", clear);

  return {
    get files() { return files.slice(); },
    clear,
    hasFiles: () => files.length > 0,
  };
}

/* Accept helpers */
const isImage = (f) => /image\/(jpeg|png)/.test(f.type) || /\.(jpe?g|png)$/i.test(f.name);
// Step 1 accepts photos AND PDFs (a multi-page PDF = one ticket per page).
const isTicketUpload = (f) => isImage(f) || /application\/pdf/.test(f.type) || /\.pdf$/i.test(f.name);
const isXlsx = (f) => /\.xlsx$/i.test(f.name) || f.type.includes("spreadsheetml");
const isSheet = (f) => isXlsx(f) || /\.csv$/i.test(f.name) || f.type.includes("csv");

/* ----------------------------------------------------------- app state */
// `batchIds` tracks every batch created this session so "Start over" can delete
// them server-side.
const state = { lastBatchId: null, batchIds: new Set() };

function rememberBatch(id) {
  if (id) { state.lastBatchId = id; state.batchIds.add(id); }
}

/* ===================================================================== *
 *  Top-level tabs — two independent pipelines
 * ===================================================================== */
/**
 * Accessible tablist: one panel visible at a time, roving tabindex, and
 * arrow-key navigation per the WAI-ARIA tabs pattern.
 */
(function initTabs() {
  const tablist = $('[role="tablist"]');
  if (!tablist) return;
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));

  function select(tab, focus = true) {
    for (const t of tabs) {
      const active = t === tab;
      t.setAttribute("aria-selected", String(active));
      t.tabIndex = active ? 0 : -1;
      const panel = document.getElementById(t.getAttribute("aria-controls"));
      if (panel) panel.hidden = !active;
    }
    if (focus) tab.focus();
  }

  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => select(tab, false));
    tab.addEventListener("keydown", (e) => {
      let next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = tabs[(i + 1) % tabs.length];
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (e.key === "Home") next = tabs[0];
      else if (e.key === "End") next = tabs[tabs.length - 1];
      if (next) { e.preventDefault(); select(next); }
    });
  });
})();

/* ===================================================================== *
 *  STEP 1 — Upload tickets
 * ===================================================================== */
const uploadResult = $("#upload-result");
const uploadPicker = createPicker({
  dropzone: $("#upload-dropzone"),
  input: $("#upload-input"),
  listEl: $("#upload-file-list"),
  submitBtn: $("#upload-submit"),
  clearBtn: $("#upload-clear"),
  multiple: true,
  accept: isTicketUpload,
});

// "Clear list" should also clear the Step-1 result notice (the picker's own
// clear only empties the staged files). The global [hidden] CSS fix makes the
// button hide correctly when the list is empty.
$("#upload-clear").addEventListener("click", () => {
  uploadResult.hidden = true;
  uploadResult.replaceChildren();
});

$("#upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!uploadPicker.hasFiles()) return;
  const btn = $("#upload-submit");
  const files = uploadPicker.files;
  btn.disabled = true;
  const original = btn.textContent;
  btn.textContent = "Uploading…";
  try {
    const data = await api.uploadImages(files);
    renderUploadResult(data);
    toast("success", "Tickets received", `${pluralize(files.length, "photo")} uploaded.`);
    uploadPicker.clear();
    // Step 2 becomes available once tickets are in; the prior step-3 download
    // (if any) is now stale, so dim it until this batch is extracted again.
    if (data && Array.isArray(data.tickets) && data.tickets.some((t) => t.status !== "error")) {
      setStep2Ready(true);
      setDownloadReady(null);
    }
  } catch (err) {
    renderNotice(uploadResult, "error", "We couldn't upload your tickets",
      [el("p", { class: "notice-text", text: "Please check the files are photos (JPEG/PNG) or PDFs and try again." })],
      errorDetail(err));
    toast("error", "Upload failed", "Please try again.");
    btn.disabled = false;
  } finally {
    btn.textContent = original;
  }
});

function renderUploadResult(data) {
  const tickets = Array.isArray(data && data.tickets) ? data.tickets : [];
  if (data && data.batch_id) rememberBatch(data.batch_id);

  const manual = tickets.filter((t) => t.status === "manual_queue");
  const failed = tickets.filter((t) => t.status === "error");
  const ok = tickets.filter((t) => t.status !== "error");
  const body = [];
  body.push(el("p", { class: "notice-text",
    text: `${pluralize(ok.length, "ticket")} received and ready for step 2.` }));

  const list = el("ul", { class: "ticket-list" });
  for (const t of tickets) {
    const kind = t.status === "manual_queue" ? "manual"
      : t.status === "error" ? "error" : "review";
    const label = kind === "manual" ? "Needs a person"
      : kind === "error" ? "Couldn't upload" : "Ready to review";
    list.append(el("li", { class: "ticket-row" }, [
      el("span", { class: "ticket-id", text: t.ticket_id || t.filename || "Ticket" }),
      el("span", { class: `tag tag-${kind}`, text: label }),
    ]));
  }
  body.push(list);

  if (manual.length > 0) {
    body.push(el("p", { class: "notice-text", html:
      `<strong>${pluralize(manual.length, "ticket")}</strong> couldn't be cleared of patient information automatically, so ${manual.length === 1 ? "it has" : "they have"} been set aside for a person to handle. Nothing is lost — just let your team lead know.` }));
  }

  if (failed.length > 0) {
    // One line PER FILE, not one line for the batch. Five files could fail for
    // five different reasons and the card used to show only the first, which
    // is how "Failed to load document" came to stand for every kind of
    // problem at once.
    body.push(el("p", { class: "notice-text", html:
      `<strong>${pluralize(failed.length, "file")}</strong> couldn't be uploaded. The others were unaffected.` }));
    for (const t of failed) {
      body.push(el("p", { class: "notice-subtext", html:
        `<strong>${_esc(t.filename || "file")}</strong> — ${_esc(t.error || "no reason given")}` }));
    }
  }

  // Tickets that went through but will read badly. Not a failure, so not red:
  // they extract, they just do it at a resolution where barcodes drop out, and
  // saying nothing means the person never learns that re-scanning would fill
  // in the Lot and Expiry columns they are about to type by hand.
  const warned = tickets.filter((t) => t.warning);
  if (warned.length > 0) {
    body.push(el("p", { class: "notice-text", html:
      `<strong>${pluralize(warned.length, "ticket")}</strong> will read poorly and can be improved:` }));
    for (const t of warned) {
      body.push(el("p", { class: "notice-subtext", html:
        `<strong>${_esc(t.filename || "file")}</strong> — ${_esc(t.warning)}` }));
    }
  }

  const kind = failed.length && !ok.length ? "error"
    : failed.length || warned.length ? "warn" : ok.length ? "success" : "info";
  renderNotice(uploadResult, kind,
    ok.length ? "Tickets received" : failed.length ? "Upload had problems" : "No tickets were read",
    body);
}

/* ===================================================================== *
 *  Reading quality — two levers, with what each costs shown live
 *
 *  These used to be .env settings, so changing one meant a terminal, an edit
 *  and a redeploy. They are a business judgement — how much accuracy is worth
 *  how much money and how much waiting — so they belong to whoever makes that
 *  call, not to whoever has ssh.
 * ===================================================================== */
const readingForm = $("#reading-form");
const readingEdge = $("#reading-edge");
const readingSecond = $("#reading-second-pass");
const readingResult = $("#reading-result");
let _readingState = null;

/** Keep the numbers under the slider honest while it moves. */
function paintReadingEffects() {
  if (!readingEdge) return;
  const edge = Number(readingEdge.value);
  $("#reading-edge-value").textContent = edge + "px";
  // The same arithmetic the server uses, so the preview cannot disagree with
  // the saved result: a REF line is ~2.2mm on an 11in page, and tokens scale
  // with area.
  const px = (edge / 11.0) * 0.0866;
  const pxEl = $("#reading-edge-px");
  pxEl.textContent = "about " + px.toFixed(1) + " pixels tall";
  pxEl.style.color = px < 15 ? "var(--danger, #b42318)" : "";

  const costEl = $("#reading-edge-cost");
  const base = _readingState && _readingState.vision_max_edge;
  if (base && base.usd_per_1000 != null && base.value) {
    const scaled = base.usd_per_1000 * Math.pow(edge / base.value, 2);
    costEl.textContent = "about $" + scaled.toFixed(2) + " per 1,000 tickets";
  } else {
    costEl.textContent = "a cost the spend panel will show";
  }
}

function paintReadingState(state) {
  _readingState = state;
  readingEdge.value = state.vision_max_edge.value;
  readingEdge.min = state.vision_max_edge.min;
  readingEdge.max = state.vision_max_edge.max;
  readingSecond.checked = state.second_barcode_pass.value;
  paintReadingEffects();

  // Where the live value came from. A lever that silently lost to a server
  // setting would be worse than no lever at all, so this says which is winning.
  const fromPanel = [state.vision_max_edge, state.second_barcode_pass]
    .some(function (l) { return l.source === "panel"; });
  $("#reading-source").textContent = fromPanel
    ? "These are set here, and override the server's own settings."
    : "These are the server's settings. Saving here overrides them.";
}

async function loadReading() {
  if (!readingForm) return;
  try {
    paintReadingState(await api.readingSettings());
  } catch (err) {
    renderNotice(readingResult, "error", "Couldn't load the reading settings",
      [el("p", { class: "notice-text", text: "The app didn't respond." })],
      errorDetail(err));
  }
}

if (readingEdge) readingEdge.addEventListener("input", paintReadingEffects);

if (readingForm) {
  readingForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#reading-save").disabled = true;
    try {
      paintReadingState(await api.saveReadingSettings({
        vision_max_edge: Number(readingEdge.value),
        second_barcode_pass: readingSecond.checked,
      }));
      renderNotice(readingResult, "success", "Saved",
        [el("p", { class: "notice-text",
          text: "This applies to the next ticket read — no redeploy needed. Tickets already extracted are unchanged." })]);
    } catch (err) {
      renderNotice(readingResult, "error", "Couldn't save that",
        [el("p", { class: "notice-text", text: errorDetail(err) })]);
    } finally {
      $("#reading-save").disabled = false;
    }
  });

  $("#reading-reset").addEventListener("click", () => {
    readingEdge.value = 2400;
    readingSecond.checked = true;
    paintReadingEffects();
    readingForm.requestSubmit();
  });
}

/* ===================================================================== *
 *  STEP 2 — Extract data (run batch)
 * ===================================================================== */
const runBtn = $("#run-btn");
const runProgress = $("#run-progress");
const runResult = $("#run-result");
const visionCheckBtn = $("#vision-check-btn");
const visionCheckResult = $("#vision-check-result");

// One small live call to the AI reader. This exists because the app has twice
// been in the state where the web process was healthy and every extraction was
// being rejected — and the only way to find out was to run a whole batch and
// read the result.
visionCheckBtn.addEventListener("click", async () => {
  visionCheckBtn.disabled = true;
  visionCheckResult.hidden = true;
  try {
    const data = await api.visionHealth();
    if (data && data.ok) {
      const lines = [el("p", { class: "notice-text",
        text: data.detail || `Answering as ${data.model || "the configured model"}. Go ahead and extract.` })];
      // The second readers, named. Their model names are decided at run time
      // (a setting may say "sonnet" rather than a version), so this check is
      // the only place anyone can see which ones a batch would actually use.
      const rungs = (data.escalation || []).filter((r) => r.model);
      if (rungs.length) {
        const broken = rungs.filter((r) => !r.ok);
        lines.push(el("p", { class: "notice-text", text:
          broken.length
            ? `Second reader unavailable: ${broken.map((r) => r.model).join(", ")}. Tickets will still be read, but a cell the first reader misses won't get a second look.`
            : `Second readers ready, in order: ${rungs.map((r) => r.model).join(" → ")}. Only tickets with an empty cell are sent to them.`,
        }));
      }
      renderNotice(visionCheckResult, "success", "The AI reader is working", lines);
    } else {
      // The raw error goes in renderNotice's technical-detail block, which is
      // collapsible and copyable — it is the string that actually diagnoses it.
      renderNotice(visionCheckResult, "error", "The AI reader can't be reached",
        [el("p", { class: "notice-text",
          text: "Extraction would return nothing on every ticket. Show your team lead the technical detail below — it says exactly what's wrong." })],
        (data && data.error) || "unknown error");
    }
  } catch (err) {
    renderNotice(visionCheckResult, "error", "Couldn't run the check",
      [el("p", { class: "notice-text", text: "The app itself didn't respond." })],
      errorDetail(err));
  } finally {
    visionCheckBtn.disabled = false;
  }
});

/** Step 2 is actionable only once tickets have been uploaded this session. */
function setStep2Ready(ready) {
  runBtn.disabled = !ready;
}

runBtn.addEventListener("click", async () => {
  if (runBtn.disabled) return;
  runBtn.disabled = true;
  runProgress.hidden = false;
  runResult.hidden = true;
  try {
    const data = await api.runBatch(state.lastBatchId || undefined);
    runProgress.hidden = true;
    if (data && data.batch_id) rememberBatch(data.batch_id);
    renderRunResult(data);
    setDownloadReady(data && data.batch_id);
    if (data && data.vision_failures > 0) {
      toast("error", "Some tickets couldn't be read", "Check the message above before you use the spreadsheet.");
    } else {
      toast("success", "Data extracted", "Your review spreadsheet is ready in step 3.");
    }
    loadBatches(); // refresh the history list
  } catch (err) {
    runProgress.hidden = true;
    const detail = errorDetail(err);
    // Branch on the status code, not on the text of an error message. Matching
    // on message text is exactly the class of mistake that produced this
    // release; the status is structured and ApiError already carries it.
    if (err && err.status === 503) {
      renderNotice(runResult, "error", "The AI reader can't be reached — nothing was processed",
        [el("p", { class: "notice-text",
          text: "Your tickets are untouched and still waiting, so nothing was half-done. This is a configuration problem rather than anything you did — show your team lead the technical detail below." })],
        detail);
      toast("error", "Nothing was processed", "The AI reader can't be reached.");
    } else {
      renderNotice(runResult, "error", "We couldn't process the batch",
        [el("p", { class: "notice-text", text: "Please wait a moment and try again. If it keeps happening, tell your team lead." })],
        detail);
      toast("error", "Processing failed", "Please try again.");
    }
  } finally {
    runBtn.disabled = false; // re-enable so a re-run is possible
  }
});

function renderRunResult(data) {
  const count = data && typeof data.ticket_count === "number" ? data.ticket_count : null;
  // A batch where the reader never ran still writes a spreadsheet — barcodes
  // decode locally — so it looks finished. It isn't: every handwritten field
  // on those tickets is missing, and saying "ready" about that is how a whole
  // batch of empty tickets once got sent to the accountant.
  const failed = data && typeof data.vision_failures === "number" ? data.vision_failures : 0;
  if (failed > 0) {
    renderNotice(runResult, "error",
      `${pluralize(failed, "ticket")} couldn't be read`,
      [el("p", { class: "notice-text",
        text: `The spreadsheet is there, but on ${failed === 1 ? "that ticket" : "those tickets"} nothing handwritten came back — no surgeon, hospital, date, prices or totals, only the barcode data. They're marked "EXTRACTION FAILED" in the Notes column. Run the batch again; if it keeps happening, tell your team lead.` })]);
    return;
  }
  const body = [el("p", { class: "notice-text",
    text: count != null
      ? `Done. ${pluralize(count, "ticket")} processed. Head to step 3 to download and review.`
      : "Done. Head to step 3 to download and review." })];
  renderNotice(runResult, "success", "Your spreadsheet is ready", body);
}

/* ===================================================================== *
 *  STEP 3 — Download review spreadsheet
 * ===================================================================== */
const downloadLink = $("#download-sheet");
const downloadEmpty = $("#download-empty");

/**
 * Step 3 download stays visibly dimmed (aria-disabled) until extraction has
 * produced a batch. Passing a batchId activates it; passing null re-dims it.
 */
function setDownloadReady(batchId) {
  const ready = Boolean(batchId);
  if (ready) {
    downloadLink.href = api.sheetUrl(batchId);
    downloadLink.removeAttribute("aria-disabled");
    downloadLink.tabIndex = 0;
  } else {
    downloadLink.href = "#";
    downloadLink.setAttribute("aria-disabled", "true");
    downloadLink.tabIndex = -1;
  }
  downloadEmpty.hidden = ready;
}

// Block clicks while the download is disabled (anchors aren't natively disabled).
downloadLink.addEventListener("click", (e) => {
  if (downloadLink.getAttribute("aria-disabled") === "true") e.preventDefault();
});

/* ===================================================================== *
 *  STEP 4 — Send back corrections
 * ===================================================================== */
const correctionsResult = $("#corrections-result");
const correctionsPicker = createPicker({
  dropzone: $("#corrections-dropzone"),
  input: $("#corrections-input"),
  listEl: $("#corrections-file-list"),
  submitBtn: $("#corrections-submit"),
  clearBtn: $("#corrections-clear"),
  multiple: true,
  accept: isXlsx,
});

$("#corrections-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!correctionsPicker.hasFiles()) return;
  const btn = $("#corrections-submit");
  const files = correctionsPicker.files;
  btn.disabled = true;
  const original = btn.textContent;
  btn.textContent = "Sending…";
  try {
    const data = await api.uploadCorrections(files);
    renderCorrectionsResult(data);
    toast("success", "Corrections received", "Thanks — the tool just got a little smarter.");
    correctionsPicker.clear();
    loadMetrics();
    loadLearning();
    loadSpend();
    loadAccuracy();
    loadUploads();
  } catch (err) {
    renderNotice(correctionsResult, "error", "We couldn't read your corrections",
      [el("p", { class: "notice-text", text: "Make sure you're uploading the saved spreadsheet (.xlsx) and try again." })],
      errorDetail(err));
    toast("error", "Upload failed", "Please try again.");
    btn.disabled = false;
  } finally {
    btn.textContent = original;
  }
});

function renderCorrectionsResult(data) {
  const processed = num(data, "processed");
  const matched = num(data, "tickets_matched");
  const unknown = num(data, "tickets_unknown");

  const grid = el("div", { class: "stat-grid" }, [
    stat(processed, "files processed"),
    stat(matched, "tickets matched"),
    stat(unknown, "unknown tickets"),
  ]);
  const body = [grid];

  // Prices learned from a step-5 round trip. Only shown when there are any,
  // so an ordinary corrections upload reads exactly as it always did.
  const p = data && data.prices;
  if (p && (p.corrected || p.confirmed || p.estimates_skipped)) {
    const parts = [];
    if (p.corrected) parts.push(`${pluralize(p.corrected, "price")} you corrected`);
    if (p.confirmed) parts.push(`${p.confirmed} confirmed from the price list`);
    body.push(el("p", { class: "notice-text", text:
      `Prices remembered: ${parts.join(", ")}. ` +
      (p.estimates_skipped
        ? `${pluralize(p.estimates_skipped, "estimate")} you didn't change ` +
          "were left out — an estimate isn't a fact until someone stands behind it."
        : "") }));
  }

  if (unknown > 0) {
    body.push(el("p", { class: "notice-text", html:
      `An <strong>unknown ticket</strong> just means a row in your spreadsheet didn't line up with a ticket the tool knows about — usually a typo in the ticket number or a row that was added by hand. It's safe to ignore, or double-check those rows.` }));
  }

  renderNotice(correctionsResult, unknown > 0 ? "warn" : "success",
    "Corrections received", body);
}

/* ===================================================================== *
 *  STEP 5 — Fill in missing prices
 * ===================================================================== */
const pricingResult = $("#pricing-result");
const pricingPicker = createPicker({
  dropzone: $("#pricing-dropzone"),
  input: $("#pricing-input"),
  listEl: $("#pricing-file-list"),
  submitBtn: $("#pricing-submit"),
  clearBtn: null,
  multiple: false,
  accept: isXlsx,
});

$("#pricing-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!pricingPicker.hasFiles()) return;
  const btn = $("#pricing-submit");
  btn.disabled = true;
  const original = btn.textContent;
  btn.textContent = "Filling in…";
  try {
    const data = await api.enrichPrices(pricingPicker.files[0]);
    renderPricingResult(data);
    toast("success", "Prices filled in", "Download the spreadsheet to see them.");
    pricingPicker.clear();
  } catch (err) {
    renderNotice(pricingResult, "error", "We couldn't fill in the prices",
      [el("p", { class: "notice-text", text:
        "Nothing was changed, and any spreadsheet from an earlier run is still available." })],
      errorDetail(err));
    toast("error", "Couldn't fill in prices", "Please check the file and try again.");
    btn.disabled = false;
  } finally {
    btn.textContent = original;
  }
});

/* The unresolved breakdown, in the operator's words rather than the code's. */
const PRICING_CAUSES = {
  no_hospital: "no hospital on the row",
  no_ref: "no part number on the row",
  hospital_not_in_price_list: "hospital isn't in the price list",
  hospital_ambiguous: "more than one hospital matched",
  component_not_in_price_list: "component isn't in the price list",
  no_supporting_evidence: "nothing to base a price on",
  zero_without_direct_evidence: "would have priced at zero",
};

function renderPricingResult(data) {
  const s = (data && data.summary) || {};
  const body = [el("div", { class: "stat-grid" }, [
    stat(num(s, "direct"), "from the price list"),
    stat(num(s, "estimates"), "estimated"),
    stat(num(s, "unresolved"), "still blank"),
  ])];

  if (num(s, "skipped_wasted") > 0) {
    body.push(el("p", { class: "notice-text", text:
      `${s.skipped_wasted} wasted component${s.skipped_wasted === 1 ? "" : "s"} were left alone — a wasted line's price is your call, not a lookup.` }));
  }

  const causes = (s && s.unresolved_causes) || {};
  const listed = Object.keys(causes)
    .map((k) => `${causes[k]} ${PRICING_CAUSES[k] || k}`)
    .join(" · ");
  if (listed) {
    body.push(el("p", { class: "notice-text", text: `Still blank because: ${listed}.` }));
  }

  if (Array.isArray(s.ambiguous_hospitals) && s.ambiguous_hospitals.length) {
    body.push(el("p", { class: "notice-text", text:
      `Couldn't tell which price-list hospital these are: ${s.ambiguous_hospitals.join(", ")}.` }));
  }

  if (data && data.download_url) {
    body.push(el("a", {
      class: "btn btn-primary",
      text: "Download the priced spreadsheet",
      // href/download MUST go through attrs — el() only reads class/text/html/
      // attrs, so passing them at the top level renders a button that looks
      // right and does nothing.
      attrs: { href: data.download_url, download: "" },
    }));
  }

  renderNotice(pricingResult, num(s, "unresolved") > 0 ? "warn" : "success",
    "Prices filled in", body);
}

function num(obj, key) { return obj && typeof obj[key] === "number" ? obj[key] : 0; }
function stat(n, label) {
  return el("div", { class: "stat" }, [
    el("div", { class: "stat-num", text: String(n) }),
    el("div", { class: "stat-label", text: label }),
  ]);
}

/* ===================================================================== *
 *  REFERENCE DATA — four independent lookup-sheet upload tiles
 * ===================================================================== */
function fmtWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return mdy(iso);
  return mdy(iso) + " at " +
    d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

/**
 * Paint a tile's freshness line: "Updated <date> · N rows" when a sheet has
 * been uploaded, or a friendly "Not uploaded yet" state when it never has.
 * `extra` (optional) appends e.g. parts/lots counts for the Expiry Log.
 */
function renderFreshness(node, rows, updatedAt, extra = "") {
  if (!node) return;
  node.classList.remove("is-empty");
  const n = Number(rows || 0);
  if (!updatedAt && n === 0) {
    node.classList.add("is-empty");
    node.replaceChildren(el("span", { text: "Not uploaded yet" }));
    return;
  }
  const children = [
    el("span", { class: "ref-status-when", text: `Updated ${fmtWhen(updatedAt)}` }),
    el("span", { class: "ref-status-counts", text:
      `· ${n.toLocaleString()} ${n === 1 ? "row" : "rows"}${extra}` }),
  ];
  node.replaceChildren(...children);
}

/**
 * Wire one reference-data tile: picker + submit handler. `upload` is the api
 * call (returns the server payload); `onSuccess(data)` builds the success
 * notice body. Refreshes all freshness lines after a successful upload.
 */
function wireRefTile({ prefix, accept, label, upload, onSuccess }) {
  const resultEl = $(`#${prefix}-result`);
  const picker = createPicker({
    dropzone: $(`#${prefix}-dropzone`),
    input: $(`#${prefix}-input`),
    listEl: $(`#${prefix}-file-list`),
    submitBtn: $(`#${prefix}-submit`),
    clearBtn: null,
    multiple: false,
    accept,
  });

  $(`#${prefix}-form`).addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!picker.hasFiles()) return;
    const btn = $(`#${prefix}-submit`);
    const file = picker.files[0];
    btn.disabled = true;
    const original = btn.textContent;
    btn.textContent = "Updating…";
    try {
      const data = await upload(file);
      renderNotice(resultEl, "success", `${label} updated`, onSuccess(data));
      toast("success", `${label} updated`, "Takes effect immediately for new batches.");
      picker.clear();
      loadReferenceStatus(); // refresh every tile's freshness line
    } catch (err) {
      renderNotice(resultEl, "error", `We couldn't update ${label}`,
        [el("p", { class: "notice-text", text: "Please check the file and try again." })],
        errorDetail(err));
      toast("error", "Update failed", "Please try again.");
      btn.disabled = false;
    } finally {
      btn.textContent = original;
    }
  });
}

/* GTIN / Part Info / Surgeon — routed through the masters endpoint. */
wireRefTile({
  prefix: "gtin", accept: isSheet, label: "GTIN codes",
  upload: (f) => api.uploadMaster("gtin", f),
  onSuccess: (d) => [el("div", { class: "stat-grid stat-grid-1" }, [stat(num(d, "gtin_rows"), "rows")])],
});
wireRefTile({
  prefix: "part", accept: isSheet, label: "Part info",
  upload: (f) => api.uploadMaster("part_info", f),
  onSuccess: (d) => [el("div", { class: "stat-grid stat-grid-1" }, [stat(num(d, "part_rows"), "rows")])],
});
wireRefTile({
  prefix: "surgeon", accept: isSheet, label: "Surgeon info",
  upload: (f) => api.uploadMaster("surgeon", f),
  onSuccess: (d) => [el("div", { class: "stat-grid stat-grid-1" }, [stat(num(d, "surgeon_rows"), "rows")])],
});

/* Expiry Log — its own endpoint, .xlsx only, with parts/lots stats. */
wireRefTile({
  prefix: "reference", accept: isXlsx, label: "Expiry Log",
  upload: (f) => api.uploadReferenceLog(f),
  onSuccess: (d) => [el("div", { class: "stat-grid" }, [
    stat(num(d, "row_count"), "rows"),
    stat(num(d, "unique_parts"), "unique parts"),
    stat(num(d, "unique_lots"), "unique lots"),
  ])],
});

/* Hospital price list — full-replaces every tab; feeds step 5. */
wireRefTile({
  prefix: "pricelist", accept: isXlsx, label: "Hospital price list",
  upload: (f) => api.uploadPriceList(f),
  onSuccess: (d) => [el("div", { class: "stat-grid" }, [
    stat(num(d, "tabs"), "tabs"),
    stat(num(d, "hospitals"), "hospital columns"),
    stat(num(d, "prices"), "prices"),
  ])],
});

/* ===================================================================== *
 *  Daily status email
 * ===================================================================== */
const notifyForm = $("#notify-form");
const notifyRecipients = $("#notify-recipients");
const notifyEnabled = $("#notify-enabled");
const notifyConfig = $("#notify-config");
const notifyResult = $("#notify-result");
const notifySchedule = $("#notify-schedule");

function renderNotifyConfig(d) {
  notifyConfig.replaceChildren();
  if (!d) return;
  if (d.schedule) notifySchedule.textContent = d.schedule;

  // Whether mail can be sent at all, in the server's own words. "Not set up
  // yet" is a normal state, not an error, so it reads as a note rather than a
  // failure — but the toggle is useless until it's resolved, so say which
  // value is missing.
  notifyConfig.classList.toggle("is-empty", !d.email_configured);
  if (!d.email_configured) {
    notifyConfig.append(el("span", { text:
      `Not connected to email yet — ${d.reason || "no mail server is configured."}` }));
    notifyEnabled.disabled = true;
    $("#notify-test").disabled = true;
  } else {
    notifyEnabled.disabled = false;
    $("#notify-test").disabled = false;
    const last = d.last_send;
    notifyConfig.append(el("span", { text: last
      ? `Last send ${fmtWhen(last.at)} — ${last.sent ? "delivered" : "failed"}: ${last.detail || ""}`
      : "Connected to email. Nothing sent yet." }));
  }
}

async function loadNotifications() {
  try {
    const d = await api.notifications();
    notifyRecipients.value = (d.recipients || []).join("\n");
    notifyEnabled.checked = !!d.enabled;
    renderNotifyConfig(d);
  } catch {
    // Leave the form usable; the Save button will surface any real problem.
  }
}

notifyForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("#notify-save");
  btn.disabled = true;
  const original = btn.textContent;
  btn.textContent = "Saving…";
  try {
    const d = await api.saveNotifications({
      recipients: notifyRecipients.value,
      enabled: notifyEnabled.checked,
    });
    renderNotifyConfig(d);
    const who = (d.recipients || []).length;
    renderNotice(notifyResult, "success", "Saved",
      [el("p", { class: "notice-text", text: d.enabled
        ? `${who} ${who === 1 ? "person" : "people"} will get the status email every weekday at ${d.schedule}.`
        : "The daily status email is turned off." })]);
  } catch (err) {
    renderNotice(notifyResult, "error", "We couldn't save that", [], errorDetail(err));
    // The checkbox may have been refused server-side; re-read the real state.
    loadNotifications();
  } finally {
    btn.disabled = false;
    btn.textContent = original;
  }
});

$("#notify-test").addEventListener("click", async () => {
  const btn = $("#notify-test");
  btn.disabled = true;
  const original = btn.textContent;
  btn.textContent = "Sending…";
  try {
    const d = await api.testNotification();
    renderNotice(notifyResult, "success", "Test sent",
      [el("p", { class: "notice-text", text:
        `${d.detail || "Sent."} Subject: "${d.subject}"` })]);
    loadNotifications();
  } catch (err) {
    renderNotice(notifyResult, "error", "The test email didn't send",
      [el("p", { class: "notice-text", text:
        "The mail server refused it. The exact reason is below." })],
      errorDetail(err));
  } finally {
    btn.disabled = false;
    btn.textContent = original;
  }
});

/**
 * Restore the last successful run's download link on load.
 *
 * Without this the link exists only in the result box of the run that produced
 * it, so a page reload — or coming back tomorrow — leaves a finished workbook
 * sitting in storage with no way to reach it.
 */
async function loadLastPricingRun() {
  try {
    const d = await api.pricingLatest();
    if (!d || !d.run_id) return;
    const s = d.summary || {};
    renderNotice(pricingResult, "info", "Your last run", [
      el("p", { class: "notice-text", text:
        `${fmtWhen(d.created_at)} — ${num(s, "direct")} filled from the price list, ` +
        `${num(s, "estimates")} estimated, ${num(s, "unresolved")} left blank.` }),
      el("a", {
        class: "btn btn-secondary",
        text: "Download it again",
        attrs: { href: d.download_url, download: "" },
      }),
    ]);
  } catch {
    // No previous run, or the call failed — the card is still fully usable.
  }
}
loadLastPricingRun();

/* Freshness elements, one per tile. */
const gtinStatus = $("#gtin-status");
const partStatus = $("#part-status");
const surgeonStatus = $("#surgeon-status");
const referenceStatus = $("#reference-status");
const priceListStatus = $("#pricelist-status");

/**
 * Read the /reference/status payload (new shape) and populate every tile's
 * freshness line. Handles never-uploaded sheets (rows 0 / updated_at null).
 */
async function loadReferenceStatus() {
  try {
    const s = await api.referenceStatus();
    const m = (s && s.masters) || {};
    const gtin = m.gtin || {};
    const part = m.part_info || {};
    const surgeon = m.surgeon || {};
    const log = (s && s.log) || s || {};

    renderFreshness(gtinStatus, gtin.rows, gtin.updated_at);
    renderFreshness(partStatus, part.rows, part.updated_at);
    renderFreshness(surgeonStatus, surgeon.rows, surgeon.updated_at);
    const prices = m.prices || {};
    renderFreshness(priceListStatus, prices.rows, prices.updated_at);

    const parts = Number(log.unique_parts || 0);
    const lots = Number(log.unique_lots || 0);
    const extra = (parts || lots)
      ? ` · ${parts.toLocaleString()} parts, ${lots.toLocaleString()} lots` : "";
    renderFreshness(referenceStatus, log.row_count, log.updated_at, extra);
    loadNotifications();
  } catch {
    // Leave whatever is shown; tiles stay usable even if status fails.
  }
}

/* ===================================================================== *
 *  What you keep having to fix — per-field correction breakdown
 * ===================================================================== */
/* --------------------------------------------------- what the reading costs */
const spendHeadline = $("#spend-headline");
const spendTable = $("#spend-table");

// Both providers have stopped a batch by hitting a spending limit, and both
// times the only warning was the failed run. The token counts were in every
// response all along; this is what keeps them.
async function loadSpend() {
  let d;
  try {
    d = await api.spendMetrics(14);
  } catch {
    return;                       // panel simply stays empty
  }
  if (!d || !d.tickets) {
    spendHeadline.replaceChildren(el("div", { class: "empty-state" }, [
      el("strong", { text: "Nothing to show yet" }),
      el("span", { text: "Once a batch has been read, this will show what it cost." }),
    ]));
    spendTable.replaceChildren();
    return;
  }

  const money = (v) => `$${Number(v || 0).toFixed(2)}`;
  spendHeadline.replaceChildren(el("div", { class: "stat-grid" }, [
    stat(money(d.total_usd), `spent in ${d.days} days`),
    stat(money(d.projected_month_usd), "a month at this rate"),
    stat(`$${Number(d.usd_per_ticket || 0).toFixed(3)}`, "per ticket"),
    stat(`${Math.round((d.escalation_rate || 0) * 100)}%`, "needed a second read"),
  ]));

  const head = el("tr", {}, [
    el("th", { text: "Model" }),
    el("th", { text: "Reads" }),
    el("th", { text: "Tokens in" }),
    el("th", { text: "Tokens out" }),
    el("th", { text: "Cost" }),
  ]);
  const rows = Object.entries(d.by_model || {}).map(([model, m]) =>
    el("tr", {}, [
      el("td", { text: model }),
      el("td", { text: String(m.reads) }),
      el("td", { text: Number(m.tokens_in).toLocaleString() }),
      el("td", { text: Number(m.tokens_out).toLocaleString() }),
      // A model we have no published price for contributes tokens and no
      // dollars. Saying "—" is honest; a 0 would understate the bill.
      el("td", { text: m.priced ? money(m.usd) : "—" }),
    ]));
  const kids = [el("table", { class: "batches" }, [
    el("thead", {}, [head]), el("tbody", {}, rows)])];
  if ((d.unpriced_models || []).length) {
    kids.push(el("p", { class: "step-help",
      text: `No published price on file for ${d.unpriced_models.join(", ")}, so `
          + `the total above leaves it out.` }));
  }
  spendTable.replaceChildren(...kids);
}

const accuracyHeadline = $("#accuracy-headline");
const accuracyTable = $("#accuracy-table");

/* Field names as the accountant would say them, not as the database spells. */
const FIELD_LABELS = {
  unit_price: "Price", line_total: "Line total", grand_total: "Grand total",
  ref: "Ref number", lot: "Lot number", expiry_date: "Expiry date",
  qty: "Quantity", description: "Description", size: "Size",
  surgery_date: "Surgery date", rep_code: "Rep code", rep: "Sales rep",
  surgeon: "Surgeon", hospital: "Hospital", entity: "Entity",
  po_number: "PO number", freight: "Freight",
};
const fieldLabel = (f) => FIELD_LABELS[f] || f;

async function loadAccuracy() {
  let d;
  try {
    d = await api.accuracyMetrics(14);
  } catch {
    return;                       // panel simply stays empty
  }
  if (!d || !d.total) {
    accuracyHeadline.replaceChildren(el("div", { class: "empty-state" }, [
      el("strong", { text: "Nothing to show yet" }),
      el("span", { text: "Once you send corrections back in step 4, this will " +
                         "show which fields they were for." }),
    ]));
    accuracyTable.replaceChildren();
    return;
  }

  const pct = Math.round((d.silent_rate || 0) * 100);
  accuracyHeadline.replaceChildren(el("div", { class: "stat-grid" }, [
    stat(d.total, `corrections in ${d.days} days`),
    stat(d.silent, "were wrong without warning"),
    stat(`${pct}%`, "of corrections had no flag"),
  ]));

  const head = el("tr", {}, [
    el("th", { text: "Field" }),
    el("th", { text: "Corrections" }),
    el("th", { text: "Was blank" }),
    el("th", { text: "Was flagged amber" }),
    el("th", { text: "Wrong without warning" }),
  ]);
  const body = [];
  for (const f of d.by_field || []) {
    body.push(el("tr", {}, [
      el("td", { class: "acc-field", text: fieldLabel(f.field) }),
      el("td", { text: String(f.total) }),
      el("td", { text: String(f.blank) }),
      el("td", { text: String(f.amber) }),
      el("td", { class: f.silent ? "acc-silent" : "acc-zero",
                 text: String(f.silent) }),
    ]));
    // One before/after per field, so a number becomes a diagnosis.
    const eg = (f.examples || [])[0];
    if (eg && (eg.was || eg.now)) {
      body.push(el("tr", {}, [
        el("td", { class: "acc-eg", attrs: { colspan: "5" }, html:
          `e.g. read <code>${escapeHtml(eg.was) || "(blank)"}</code> → ` +
          `corrected to <code>${escapeHtml(eg.now)}</code>` +
          (eg.flagged ? "" : " — and it was not flagged") }),
      ]));
    }
  }
  accuracyTable.replaceChildren(
    el("table", { class: "acc-table" }, [
      el("thead", {}, [head]), el("tbody", {}, body),
    ]));
}

function escapeHtml(v) {
  return String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

/* ===================================================================== *
 *  SECONDARY — Past batches
 * ===================================================================== */
const batchesList = $("#batches-list");

async function loadBatches() {
  batchesList.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  try {
    const batches = await api.listBatches();
    renderBatches(Array.isArray(batches) ? batches : []);
  } catch (err) {
    batchesList.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "Couldn't load past batches" }),
        el("span", { text: "Press Refresh to try again." }),
      ]));
  }
}

function renderBatches(batches) {
  if (batches.length === 0) {
    batchesList.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "No batches yet" }),
        el("span", { text: "Once you finish step 2, your spreadsheets will appear here." }),
      ]));
    return;
  }
  // newest first if run_date is comparable
  const sorted = batches.slice().sort((a, b) =>
    String(b.run_date || "").localeCompare(String(a.run_date || "")));
  renderMonthGroups(batchesList, sorted, (b) => b.run_date, (b) => {
    const row = el("div", { class: "batch-row" }, [
      el("div", { class: "batch-meta" }, [
        el("div", { class: "batch-date", text: friendlyDate(b.run_date) || "Batch" }),
        el("div", { class: "batch-sub", text:
          `${pluralize(num(b, "ticket_count"), "ticket")}${b.status ? " · " + humanStatus(b.status) : ""}` }),
      ]),
    ]);
    const link = el("a", {
      class: "btn btn-secondary btn-sm",
      text: "Download",
      attrs: { href: api.sheetUrl(b.batch_id), download: "" },
    });
    row.append(link);
    return row;
  });
}

function friendlyDate(raw) {
  return mdy(raw);
}
function humanStatus(s) {
  return String(s).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/* ------------------------------------------------- month-grouped lists */
/**
 * As History lists grow, a flat feed gets long to scroll. These group
 * already-sorted (newest-first) items into collapsible <details> sections
 * by month, one per History-tab list (batches, retraining uploads, daily
 * learning impact) — most recent month open by default, older months
 * collapsed until clicked.
 */

/** "2026-07-02" or a full ISO timestamp -> "2026-07" (or "unknown"). */
function _monthKey(dateStr) {
  const m = String(dateStr || "").match(/^(\d{4})-(\d{2})/);
  return m ? `${m[1]}-${m[2]}` : "unknown";
}

/** "2026-07" -> "July 2026". */
function _monthLabel(key) {
  if (key === "unknown") return "Undated";
  const [y, m] = key.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleString("en-US", { month: "long", year: "numeric" });
}

/**
 * Groups `items` (already sorted newest-first) by month and renders one
 * collapsible section per month into `container`. `dateOf(item)` returns
 * the item's date string; `buildRow(item)` returns the row element for one
 * item (the caller's existing per-item rendering, unchanged).
 */
function renderMonthGroups(container, items, dateOf, buildRow) {
  const groups = new Map();   // monthKey -> {label, nodes}
  for (const item of items) {
    const key = _monthKey(dateOf(item));
    if (!groups.has(key)) groups.set(key, { label: _monthLabel(key), nodes: [] });
    groups.get(key).nodes.push(buildRow(item));
  }

  const sections = [];
  let first = true;
  for (const { label, nodes } of groups.values()) {
    const details = document.createElement("details");
    details.className = "month-group";
    if (first) { details.open = true; first = false; }

    const summary = el("summary", { class: "month-summary" }, [
      el("span", { class: "month-summary-label", text: label }),
      el("span", { class: "month-summary-count", text: pluralize(nodes.length, "item") }),
      el("span", { class: "month-summary-chevron", attrs: { "aria-hidden": "true" }, text: "▸" }),
    ]);
    const body = el("div", { class: "batches month-group-body" }, nodes);
    details.append(summary, body);
    sections.push(details);
  }
  container.replaceChildren(...sections);
}

$("#batches-refresh").addEventListener("click", loadBatches);

/* ===================================================================== *
 *  SECONDARY — Auto-resolve metric
 * ===================================================================== */
const metricsChart = $("#metrics-chart");

async function loadMetrics() {
  metricsChart.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  try {
    const data = await api.autoResolveDaily(14);
    renderMetrics(Array.isArray(data) ? data : []);
  } catch (err) {
    metricsChart.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "Couldn't load this yet" }),
        el("span", { text: "It will show up once there's some history." }),
      ]));
  }
}

function renderMetrics(points) {
  if (points.length === 0) {
    metricsChart.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "Nothing to show just yet" }),
        el("span", { text: "As you process batches and send corrections, you'll watch this number climb. Keep going!" }),
      ]));
    return;
  }
  const bars = el("div", { class: "metric-bars", attrs: { role: "img",
    "aria-label": "Daily share of labels read confidently" } });
  for (const p of points) {
    const pct = clampPct(p.pct_confident);
    const col = el("div", { class: "metric-col" });
    col.append(el("div", { class: "metric-val", text: `${Math.round(pct)}%` }));
    const wrap = el("div", { class: "metric-bar-wrap" });
    const bar = el("div", { class: "metric-bar" });
    bar.style.height = `${pct}%`;
    wrap.append(bar);
    col.append(wrap);
    col.append(el("div", { class: "metric-week", text: dayLabel(p.date) }));
    bars.append(col);
  }
  metricsChart.replaceChildren(bars);
}

function clampPct(v) {
  let n = Number(v);
  if (!isFinite(n)) n = 0;
  if (n <= 1) n *= 100; // accept either 0..1 or 0..100
  return Math.max(0, Math.min(100, n));
}
function dayLabel(isoDate) {
  // Compact MM/DD (month/day order) for the chart axis — full year would crowd it.
  const full = mdy(isoDate);
  return full ? full.slice(0, 5) : "";
}

/* ===================================================================== *
 *  LEARNING DETAIL MODAL
 * ===================================================================== */
const learnModal = $("#learn-modal");
const learnModalTitle = $("#learn-modal-title");
const learnModalBody = $("#learn-modal-body");
const learnModalClose = $("#learn-modal-close");

function closeLearnModal() { learnModal.hidden = true; }
learnModalClose.addEventListener("click", closeLearnModal);
learnModal.addEventListener("click", (e) => { if (e.target === learnModal) closeLearnModal(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !learnModal.hidden) closeLearnModal();
});

/** Config for each learning category: endpoint path, title, column definitions. */
const LEARN_KINDS = {
  prices: {
    title: "Learned prices",
    endpoint: "prices",
    cols: [
      { label: "Part #",   key: "part_no",    cls: "learn-key" },
      { label: "Hospital", key: "hospital",    cls: "" },
      { label: "Price",    key: "unit_price",  cls: "learn-price",
        fmt: (v) => v == null ? "—" : `$${Number(v).toFixed(2)}` },
      { label: "Last seen", key: "last_seen",  cls: "learn-date", fmt: mdy },
    ],
  },
  part_descriptions: {
    title: "Learned part descriptions",
    endpoint: "part-descriptions",
    cols: [
      { label: "Part #",      key: "part_no",     cls: "learn-key" },
      { label: "Description", key: "description", cls: "learn-desc" },
      { label: "Size",        key: "size",        cls: "" },
      { label: "Date learned", key: "updated_at", cls: "learn-date", fmt: mdy },
    ],
  },
  reps: {
    title: "Learned reps",
    endpoint: "reps",
    cols: [
      { label: "Rep code",    key: "rep_code", cls: "learn-key" },
      { label: "Rep name",    key: "rep_name", cls: "" },
      { label: "Date learned", key: "updated_at", cls: "learn-date", fmt: mdy },
    ],
  },
  gtin_links: {
    title: "Learned barcode→part links",
    endpoint: "gtin-links",
    cols: [
      { label: "GTIN",     key: "gtin",          cls: "learn-key" },
      { label: "Part #",   key: "part_no",       cls: "" },
      { label: "Seen",     key: "confirmations", cls: "learn-conf",
        fmt: (v) => v == null ? "—" : `${v}×` },
      { label: "Date linked", key: "updated_at", cls: "learn-date", fmt: mdy },
    ],
  },
  surgeon_links: {
    title: "Learned surgeon/hospital links",
    endpoint: "surgeon-links",
    cols: [
      { label: "Surgeon",   key: "surgeon_full_name", cls: "learn-key" },
      { label: "Dist code", key: "dist_code",         cls: "" },
      { label: "Hospital",  key: "hospital",          cls: "learn-desc" },
      { label: "Date learned", key: "updated_at",     cls: "learn-date", fmt: mdy },
    ],
  },
};

async function openLearningDetail(kind) {
  const cfg = LEARN_KINDS[kind];
  if (!cfg) return;
  learnModalTitle.textContent = cfg.title;
  learnModalBody.replaceChildren(el("p", { class: "muted-note", text: "Loading…", attrs: { style: "padding: 24px 20px;" } }));
  learnModal.hidden = false;
  learnModalClose.focus();

  let rows;
  try {
    rows = await api.learningDetail(cfg.endpoint);
  } catch {
    learnModalBody.replaceChildren(
      el("p", { class: "muted-note learn-empty", text: "Couldn't load details right now." }));
    return;
  }

  if (!Array.isArray(rows) || rows.length === 0) {
    learnModalBody.replaceChildren(
      el("p", { class: "muted-note learn-empty", text: "Nothing learned yet in this category." }));
    return;
  }

  const thead = el("thead");
  const hrow = el("tr");
  for (const col of cfg.cols) hrow.append(el("th", { text: col.label }));
  thead.append(hrow);

  const tbody = el("tbody");
  for (const row of rows) {
    const tr = el("tr");
    for (const col of cfg.cols) {
      const raw = row[col.key];
      const text = col.fmt ? col.fmt(raw) : (raw == null || raw === "" ? "—" : String(raw));
      tr.append(el("td", { class: col.cls || "", text }));
    }
    tbody.append(tr);
  }

  const table = el("table", { class: "learn-table", attrs: { role: "grid" } }, [thead, tbody]);
  learnModalBody.replaceChildren(table);
}

/* ===================================================================== *
 *  HISTORY — What the tool has learned + retraining activity
 * ===================================================================== */
const learningTotals = $("#learning-totals");
const learningDaily = $("#learning-daily");
const uploadsList = $("#uploads-list");

const learningHealth = $("#learning-health");

/**
 * Passive integrity banner at the top of "What the tool has learned": green when
 * the learning stores are intact and growing, amber when idle, red if a store
 * shrank below the most it has ever held (a data-loss signal). Hidden when there
 * is nothing learned yet (the totals card shows its own empty state).
 */
async function loadLearningHealth() {
  let h;
  try {
    h = await api.learningHealth();
  } catch {
    learningHealth.hidden = true;       // never let the safeguard itself nag
    learningHealth.replaceChildren();
    return;
  }
  const status = h && h.status;
  if (!status || status === "empty") {
    learningHealth.hidden = true;
    learningHealth.replaceChildren();
    return;
  }
  const total = num(h, "total");
  const when = h && h.last_learned ? mdy(h.last_learned) : "";
  if (status === "at_risk") {
    renderNotice(learningHealth, "error", "Heads up — some learned facts may have been lost",
      [el("p", { class: "notice-text", text:
        "The learning store looks smaller than it was before. Nothing you did causes this on its own — please tell your team lead so it can be checked." })]);
  } else if (status === "stale") {
    renderNotice(learningHealth, "warn", `Learning intact — ${total.toLocaleString()} facts retained`,
      [el("p", { class: "notice-text", text:
        "Everything learned so far is safe, but the tool hasn't picked up anything new in a while. Send back corrections to keep it growing." })]);
  } else { // ok
    renderNotice(learningHealth, "success", `All learning intact — ${total.toLocaleString()} facts retained and growing`,
      [el("p", { class: "notice-text", text:
        when ? `Nothing has been lost. Most recently learned ${when}.`
             : "Nothing has been lost." })]);
  }
}

/** Friendly summary of the facts learned on a given day, e.g. "learned 3 prices, 1 rep". */
function factsSummary(facts) {
  if (!facts) return "";
  const parts = [];
  if (num(facts, "prices")) parts.push(pluralize(num(facts, "prices"), "price"));
  if (num(facts, "part_descriptions")) parts.push(pluralize(num(facts, "part_descriptions"), "part description"));
  if (num(facts, "reps")) parts.push(pluralize(num(facts, "reps"), "rep"));
  if (num(facts, "gtin_links")) parts.push(pluralize(num(facts, "gtin_links"), "barcode link"));
  if (num(facts, "surgeon_links")) parts.push(pluralize(num(facts, "surgeon_links"), "surgeon link"));
  return parts.length ? `learned ${parts.join(", ")}` : "";
}

/** Clickable stat button that opens the learning detail modal for `kind`. */
function statBtn(n, label, kind) {
  const btn = el("button", {
    class: "stat-btn",
    attrs: { type: "button", "aria-label": `${label}: ${n}. Tap to see all.` },
  });
  btn.append(
    el("div", { class: "stat-num", text: String(n) }),
    el("div", { class: "stat-label", text: label }),
    el("span", { class: "stat-hint", text: "See all →" }),
  );
  btn.addEventListener("click", () => openLearningDetail(kind));
  return btn;
}

async function loadLearning() {
  loadLearningHealth();   // integrity banner refreshes alongside the totals
  learningTotals.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  learningDaily.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  let data;
  try {
    data = await api.learningMetrics();
  } catch (err) {
    learningTotals.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "Couldn't load this yet" }),
        el("span", { text: "It will show up once there's some history." }),
      ]));
    learningDaily.replaceChildren();
    return;
  }

  const cum = (data && data.cumulative) || {};
  const total = num(cum, "prices") + num(cum, "part_descriptions") + num(cum, "reps")
    + num(cum, "gtin_links") + num(cum, "surgeon_links");
  if (total === 0) {
    learningTotals.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "The tool hasn't learned anything yet" }),
        el("span", { text: "Send back a corrected spreadsheet to start." }),
      ]));
  } else {
    learningTotals.replaceChildren(
      el("div", { class: "stat-grid stat-grid-4" }, [
        statBtn(num(cum, "prices"), "prices", "prices"),
        statBtn(num(cum, "part_descriptions"), "part descriptions", "part_descriptions"),
        statBtn(num(cum, "reps"), "reps", "reps"),
        statBtn(num(cum, "gtin_links"), "barcode→part links", "gtin_links"),
        statBtn(num(cum, "surgeon_links"), "surgeon/hospital links", "surgeon_links"),
      ]));
  }

  // 3b — per-day learning impact (skip all-zero days), grouped by month.
  const days = Array.isArray(data && data.daily) ? data.daily : [];
  const activeDays = days.filter((d) => {
    const facts = factsSummary(d.facts_learned);
    return !(num(d, "corrections_made") === 0 && num(d, "blanks_filled") === 0
      && num(d, "low_conf_fixed") === 0 && !facts);
  });
  if (activeDays.length === 0) {
    learningDaily.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "No learning activity yet" }),
        el("span", { text: "Once you send corrections, the daily impact shows here." }),
      ]));
  } else {
    renderMonthGroups(learningDaily, activeDays, (d) => d.date, (d) => {
      const corrections = num(d, "corrections_made");
      const blanks = num(d, "blanks_filled");
      const fixed = num(d, "low_conf_fixed");
      const facts = factsSummary(d.facts_learned);
      const sub = `${pluralize(corrections, "correction")} · ${blanks} blanks filled · ${fixed} guesses fixed`;
      const meta = el("div", { class: "batch-meta" }, [
        el("div", { class: "batch-date", text: friendlyDate(d.date) || "Day" }),
        el("div", { class: "batch-sub", text: sub }),
      ]);
      if (facts) meta.append(el("div", { class: "batch-sub", text: facts }));
      return el("div", { class: "batch-row" }, [meta]);
    });
  }
}

async function loadUploads() {
  uploadsList.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  let data;
  try {
    data = await api.correctionsUploads();
  } catch (err) {
    uploadsList.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "Couldn't load upload history" }),
        el("span", { text: "It will show up once there's some history." }),
      ]));
    return;
  }
  const uploads = Array.isArray(data) ? data : [];
  if (uploads.length === 0) {
    uploadsList.replaceChildren(
      el("div", { class: "empty-state" }, [
        el("strong", { text: "No corrections sent yet" }),
        el("span", { text: "Upload a corrected spreadsheet in step 4 to begin." }),
      ]));
    return;
  }
  renderMonthGroups(uploadsList, uploads, (u) => u.uploaded_at, (u) => {
    const sheets = num(u, "sheets_processed");
    const matched = num(u, "tickets_matched");
    const sub = `${pluralize(sheets, "file")} · ${pluralize(matched, "ticket")} matched` +
      (u.status ? " · " + humanStatus(u.status) : "");
    return el("div", { class: "batch-row" }, [
      el("div", { class: "batch-meta" }, [
        el("div", { class: "batch-date", text: friendlyDate(u.uploaded_at) || "Upload" }),
        el("div", { class: "batch-sub", text: sub }),
      ]),
    ]);
  });
}

/* ===================================================================== *
 *  Health check (header status)
 * ===================================================================== */
async function checkHealth() {
  const dot = $("#health-dot");
  const label = $("#health-label");
  try {
    const data = await api.health();
    const ok = data && data.status === "ok";
    dot.className = `health-dot ${ok ? "is-ok" : "is-down"}`;
    label.textContent = ok ? "Connected" : "Service issue";
  } catch {
    dot.className = "health-dot is-down";
    label.textContent = "Offline";
  }
}

/* ===================================================================== *
 *  What's New modal
 * ===================================================================== */
const whatsNewBtn   = $("#whats-new-btn");
const whatsNewModal = $("#whats-new-modal");
const whatsNewClose = $("#whats-new-close");
const changelogBody = $("#changelog-body");
const footerVersion = $("#footer-version");

let changelogLoaded = false;

function renderChangelog(changelog) {
  changelogBody.replaceChildren();
  for (const entry of changelog) {
    const section = el("div", { class: "cl-entry" });
    section.append(
      el("div", { class: "cl-header" }, [
        el("span", { class: "cl-version", text: `v${entry.version}` }),
        el("span", { class: "cl-date", text: mdy(entry.date) || entry.date }),
      ]),
      el("ul", { class: "cl-notes" },
        (entry.notes || []).map((n) => el("li", { text: n }))
      )
    );
    changelogBody.append(section);
  }
}

async function loadChangelog() {
  if (changelogLoaded) return;
  changelogBody.replaceChildren(el("p", { class: "muted-note", text: "Loading…" }));
  try {
    const data = await api.getVersion();
    if (data && data.changelog) renderChangelog(data.changelog);
    if (data && data.version) {
      whatsNewBtn.textContent = `What's New · v${data.version}`;
      if (footerVersion) footerVersion.textContent = `v${data.version}`;
    }
    changelogLoaded = true;
  } catch {
    changelogBody.replaceChildren(el("p", { class: "muted-note", text: "Couldn't load changelog." }));
  }
}

function openWhatsNew() {
  loadChangelog();
  whatsNewModal.hidden = false;
}
function closeWhatsNew() {
  whatsNewModal.hidden = true;
}

whatsNewBtn.addEventListener("click", openWhatsNew);
whatsNewClose.addEventListener("click", closeWhatsNew);

// Click the dimmed backdrop (but not the card) to dismiss.
whatsNewModal.addEventListener("click", (e) => {
  if (e.target === whatsNewModal) closeWhatsNew();
});

// ESC closes it.
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !whatsNewModal.hidden) closeWhatsNew();
});

/* ===================================================================== *
 *  Start over — wipe this session's work and return to step 1
 * ===================================================================== */
$("#start-over-btn").addEventListener("click", async () => {
  const ok = window.confirm(
    "Start over? This permanently deletes the tickets you uploaded and the " +
    "spreadsheet generated in this session, and returns you to step 1. " +
    "This cannot be undone."
  );
  if (!ok) return;

  const ids = Array.from(state.batchIds);
  // Delete server-side work (best-effort; UI resets regardless).
  await Promise.all(ids.map((id) => api.deleteBatch(id).catch(() => {})));

  // Reset the UI back to step 1.
  uploadPicker.clear();
  correctionsPicker.clear();
  pricingPicker.clear();
  for (const node of [uploadResult, runResult, correctionsResult, pricingResult]) {
    if (node) { node.hidden = true; node.replaceChildren(); }
  }
  runProgress.hidden = true;
  state.lastBatchId = null;
  state.batchIds.clear();
  setStep2Ready(false);
  setDownloadReady(null);
  loadBatches();   // Past batches list no longer includes the deleted ones
  toast("info", "Started over", "You're back at step 1.");
});

/* ===================================================================== *
 *  DEBUG CONSOLE
 * ===================================================================== */
const debugForm    = $("#debug-form");
const debugDropzone = $("#debug-dropzone");
const debugInput   = $("#debug-input");
const debugFileLabel = $("#debug-file-name");
const debugSubmit  = $("#debug-submit");
const debugResult  = $("#debug-result");

let _debugFile = null;

function _setDebugFile(file) {
  _debugFile = file || null;
  if (_debugFile) {
    debugFileLabel.textContent = `${_debugFile.name}  (${fmtBytes(_debugFile.size)})`;
    debugFileLabel.hidden = false;
  } else {
    debugFileLabel.textContent = "";
    debugFileLabel.hidden = true;
  }
  debugSubmit.disabled = !_debugFile;
}

// Click dropzone → open picker
debugDropzone.addEventListener("click", () => debugInput.click());
debugDropzone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); debugInput.click(); }
});

// Drag-and-drop
debugDropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  debugDropzone.classList.add("is-over");
});
debugDropzone.addEventListener("dragleave", () => debugDropzone.classList.remove("is-over"));
debugDropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  debugDropzone.classList.remove("is-over");
  const f = e.dataTransfer && e.dataTransfer.files[0];
  if (f) _setDebugFile(f);
});

debugInput.addEventListener("change", () => {
  const f = debugInput.files && debugInput.files[0];
  if (f) _setDebugFile(f);
  debugInput.value = "";
});

/** Icon SVG for a trace step status */
function _traceIcon(status) {
  if (status === "ok")   return ICONS.check;
  if (status === "warn") return ICONS.warn;
  if (status === "fail") return ICONS.error;
  // miss / skip
  return `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
    stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="12" r="9"/><line x1="8" y1="12" x2="16" y2="12"/>
  </svg>`;
}

/** Render a pretty-printed JSON value with max depth for readability */
function _fmtDetail(obj) {
  if (!obj || typeof obj !== "object") return String(obj ?? "");
  return JSON.stringify(obj, null, 2);
}

function renderDebugTrace(data) {
  debugResult.hidden = false;
  debugResult.replaceChildren();

  // Meta bar
  const meta = el("div", { class: "debug-meta" });
  meta.append(
    el("span", { class: "debug-meta-file", text: `File: ${data.filename}` }),
    el("span", { class: "debug-meta-id", text: `Ticket: ${data.ticket_id}` }),
  );
  if (data.status !== "ok") {
    const msg = (data.result && data.result.error) || "Ticket could not be processed.";
    meta.append(el("span", { class: "debug-meta-status is-warn", text: msg }));
    debugResult.append(meta);
    return;
  }
  debugResult.append(meta);

  const result = data.result || {};
  if (result.lines) {
    debugResult.append(renderDebugReviewForm(data));
  }

  if (!data.steps || data.steps.length === 0) {
    debugResult.append(el("p", { class: "muted-note", text: "No trace steps returned." }));
    return;
  }

  const rawToggle = document.createElement("details");
  rawToggle.className = "debug-raw-toggle";
  const rawSummary = el("summary", { text: "Raw trace (all pipeline steps)" });
  rawToggle.append(rawSummary);

  const timeline = el("div", { class: "debug-timeline" });

  for (let idx = 0; idx < data.steps.length; idx++) {
    const step = data.steps[idx];
    const details = document.createElement("details");
    details.className = `debug-step is-${step.status}`;
    if (idx === 0) details.open = true;   // first step open by default

    const summary = document.createElement("summary");
    summary.className = "debug-step-head";
    summary.innerHTML = [
      `<span class="debug-step-icon" aria-hidden="true">${_traceIcon(step.status)}</span>`,
      `<span class="debug-step-label">${_esc(step.label)}</span>`,
      `<span class="debug-step-summary">${_esc(step.summary)}</span>`,
      // How long this step took. A trace that said what happened but never
      // how long any of it took could not answer "is two minutes normal?".
      step.ms == null ? "" :
        `<span class="debug-step-ms">${step.ms >= 1000 ? (step.ms / 1000).toFixed(1) + "s" : step.ms + "ms"}</span>`,
      `<span class="debug-step-chevron" aria-hidden="true">▸</span>`,
    ].join("");

    const body = el("div", { class: "debug-step-body" });
    const pre = el("pre", { class: "debug-detail", text: _fmtDetail(step.detail) });
    body.append(pre);

    details.append(summary, body);
    timeline.append(details);
  }

  rawToggle.append(timeline);
  debugResult.append(rawToggle);

  // Final summary: how many high/medium/low
  if (result.ticket_id && result.line_count != null) {
    const summary2 = el("div", { class: "debug-summary" });
    summary2.append(
      el("span", { class: "debug-summary-text",
        text: `${result.line_count} line(s) extracted. Ticket ID: ${result.ticket_id}.` }),
    );
    if (result.flags && result.flags.length > 0) {
      summary2.append(el("ul", { class: "debug-flags" },
        result.flags.map((f) => el("li", { text: f }))));
    }
    debugResult.append(summary2);
  }
}

/* ------------------------------------------------- review & correct form */

const _HEADER_FIELD_LABELS = [
  ["entity", "Entity"], ["surgery_date", "Surgery date"], ["rep", "Rep"],
  ["rep_code", "Rep code"], ["surgeon", "Surgeon"], ["hospital", "Hospital"],
  ["po_number", "PO number"], ["freight", "Freight"], ["grand_total", "Grand total"],
];
const _LINE_FIELD_LABELS = [
  ["ref", "REF"], ["description", "Description"], ["size", "Size"], ["lot", "Lot"],
  ["qty", "Qty"], ["mfg_date", "Mfg date"], ["expiry_date", "Expiry date"],
  ["unit_price", "Unit price"], ["line_total", "Line total"],
];

/** value -> the string an <input> should show */
function _inputVal(v) { return v == null ? "" : String(v); }

/** One labeled, editable field with a confidence dot. */
function _reviewField(scope, field, label, value, conf, lineId) {
  const v = _inputVal(value);
  const attrs = { "data-scope": scope, "data-field": field, "data-orig-value": v };
  if (lineId != null) attrs["data-line-id"] = lineId;
  return el("label", { class: "review-field" }, [
    el("span", { class: "review-field-label" }, [
      el("span", { class: `conf-dot is-${conf || "low"}`, attrs: { "aria-hidden": "true" } }),
      document.createTextNode(label),
    ]),
    el("input", {
      class: "review-field-input", attrs: { type: "text", value: v, ...attrs },
    }),
  ]);
}

/** Builds the editable "review & correct" panel from a /debug/trace response. */
function renderDebugReviewForm(data) {
  const result = data.result || {};
  const header = result.header || {};
  const lines = result.lines || [];
  const confidence = result.confidence || { header: {}, lines: {} };

  const section = el("section", { class: "debug-review", attrs: { "data-ticket-id": data.ticket_id } });

  const headerRow = el("div", { class: "debug-review-head" }, [
    el("h3", { text: "Review & correct" }),
    el("div", { class: "debug-review-actions" }, [
      el("button", { class: "btn btn-secondary", text: "Confirm all as correct",
        attrs: { type: "button", id: "debug-confirm-all" } }),
      el("button", { class: "btn btn-primary", text: "Save corrections",
        attrs: { type: "button", id: "debug-save-corrections", disabled: "" } }),
    ]),
  ]);
  section.append(headerRow);

  const headerFieldset = el("fieldset", { class: "debug-review-header" }, [
    el("legend", { text: "Ticket header" }),
    el("div", { class: "review-field-grid" },
      _HEADER_FIELD_LABELS.map(([field, label]) =>
        _reviewField("header", field, label, header[field], (confidence.header || {})[field]))),
  ]);
  section.append(headerFieldset);

  const linesWrap = el("div", { class: "debug-review-lines" });
  lines.forEach((line, i) => {
    const lineConf = (confidence.lines || {})[line.line_id] || {};
    const card = el("div", { class: "debug-line-card" }, [
      el("div", { class: "debug-line-card-head",
        text: `Line ${i + 1} — ${line.ref || "(no REF resolved)"}` }),
      el("div", { class: "review-field-grid" },
        _LINE_FIELD_LABELS.map(([field, label]) =>
          _reviewField("line", field, label, line[field], lineConf[field], line.line_id))),
    ]);
    if (line.wasted || (line.flags && line.flags.length)) {
      const badges = el("div", { class: "debug-line-badges" });
      if (line.wasted) badges.append(el("span", { class: "line-badge is-wasted", text: "WASTED" }));
      for (const f of line.flags || []) badges.append(el("span", { class: "line-badge", text: f }));
      card.append(badges);
    }
    linesWrap.append(card);
  });
  section.append(linesWrap);

  const resultBox = el("div", { class: "debug-review-result", attrs: { id: "debug-review-result", hidden: "" } });
  section.append(resultBox);

  // Dirty tracking: any edited input enables "Save corrections".
  const saveBtn = () => section.querySelector("#debug-save-corrections");
  section.addEventListener("input", (e) => {
    const input = e.target;
    if (!input.matches(".review-field-input")) return;
    input.classList.toggle("is-dirty", input.value !== input.dataset.origValue);
    const anyDirty = !!section.querySelector(".review-field-input.is-dirty");
    saveBtn().disabled = !anyDirty;
  });

  function _lockForm(message) {
    section.querySelectorAll(".review-field-input, button").forEach((n) => { n.disabled = true; });
    resultBox.hidden = false;
    resultBox.textContent = message;
  }

  function _learnedSummary(resp) {
    const l = resp.learned || {};
    const parts = [];
    if (l.price) parts.push(pluralize(l.price, "price"));
    if (l.part_desc) parts.push(pluralize(l.part_desc, "part description"));
    if (l.rep) parts.push(pluralize(l.rep, "rep"));
    if (l.gtin_xref) parts.push(pluralize(l.gtin_xref, "barcode link"));
    if (l.surgeon_map) parts.push(pluralize(l.surgeon_map, "surgeon link"));
    const learnedText = parts.length ? `Learned: ${parts.join(", ")}.` : "Nothing new to learn.";
    return `${learnedText} ${resp.audited_fields} field(s) audited. Ticket marked verified.`;
  }

  section.querySelector("#debug-confirm-all").addEventListener("click", async () => {
    const btn = section.querySelector("#debug-confirm-all");
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = "Saving…";
    try {
      const resp = await api.debugCorrect(data.ticket_id, { confirm_all: true });
      _lockForm(_learnedSummary(resp));
      toast("success", "Confirmed", "Ticket marked verified.");
    } catch (err) {
      btn.disabled = false;
      btn.textContent = orig;
      toast("error", "Couldn't save", errorDetail(err));
    }
  });

  section.querySelector("#debug-save-corrections").addEventListener("click", async () => {
    const btn = section.querySelector("#debug-save-corrections");
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = "Saving…";
    const body = { header: {}, lines: {} };
    section.querySelectorAll(".review-field-input.is-dirty").forEach((input) => {
      if (input.dataset.scope === "header") {
        body.header[input.dataset.field] = input.value;
      } else {
        const lid = input.dataset.lineId;
        body.lines[lid] = body.lines[lid] || {};
        body.lines[lid][input.dataset.field] = input.value;
      }
    });
    try {
      const resp = await api.debugCorrect(data.ticket_id, body);
      _lockForm(_learnedSummary(resp));
      toast("success", "Saved", "Corrections learned.");
    } catch (err) {
      btn.disabled = false;
      btn.textContent = orig;
      toast("error", "Couldn't save", errorDetail(err));
    }
  });

  return section;
}

/** Minimal HTML-escape for inline injection */
function _esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

debugForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!_debugFile) return;

  debugSubmit.disabled = true;
  const orig = debugSubmit.textContent;
  debugSubmit.textContent = "Running trace…";
  debugResult.hidden = true;
  debugResult.replaceChildren();

  try {
    const data = await api.debugTrace(_debugFile);
    renderDebugTrace(data);
    toast("success", "Trace complete", `${data.steps ? data.steps.length : 0} steps captured.`);
  } catch (err) {
    renderNotice(debugResult, "error", "Trace failed",
      [el("p", { class: "notice-text",
        text: "The trace could not complete. Check the file is a JPEG, PNG, or PDF of a Maxx ticket." })],
      errorDetail(err));
    debugResult.hidden = false;
    toast("error", "Trace failed");
  } finally {
    debugSubmit.disabled = false;
    debugSubmit.textContent = orig;
  }
});

/* ===================================================================== *
 *  Boot
 * ===================================================================== */
checkHealth();
loadBatches();
loadMetrics();
loadSpend();
loadAccuracy();
loadLearning();
loadUploads();
loadReading();
loadReferenceStatus();
loadChangelog(); // prefetch version + populate footer quietly
