/*
 * api.js — thin fetch wrapper around the Usage backend.
 *
 * Every call returns a Promise that resolves to parsed data, or rejects
 * with an ApiError carrying a friendly message plus optional technical
 * detail (so the UI can show "Something went wrong" with a collapsible
 * detail area). All URLs are relative so the app works same-origin behind
 * a firewall with no external dependencies.
 */

export class ApiError extends Error {
  constructor(message, { status = 0, detail = "" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const FRIENDLY = "Something went wrong. Please try again.";

/**
 * Core request helper. Parses JSON when possible, builds an ApiError with
 * a human message and a technical detail string on failure.
 */
async function request(url, options = {}) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (networkErr) {
    // fetch only rejects on network-level failures (offline, DNS, CORS).
    throw new ApiError(
      "Can't reach the server. Check your connection and try again.",
      { detail: String(networkErr && networkErr.message ? networkErr.message : networkErr) }
    );
  }

  // Try to read the body once, as text, then attempt JSON.
  const raw = await res.text();
  let data = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw; // not JSON (e.g. a plain error string)
    }
  }

  if (!res.ok) {
    // Pull a server-provided message if there is one (FastAPI uses "detail").
    let serverMsg = "";
    if (data && typeof data === "object") {
      if (typeof data.detail === "string") serverMsg = data.detail;
      else if (typeof data.message === "string") serverMsg = data.message;
    } else if (typeof data === "string") {
      serverMsg = data;
    }
    throw new ApiError(FRIENDLY, {
      status: res.status,
      detail: serverMsg || `${res.status} ${res.statusText}`,
    });
  }

  return data;
}

/** Build a multipart FormData from a list of File objects under one field. */
function filesToForm(field, files) {
  const fd = new FormData();
  for (const f of files) fd.append(field, f, f.name);
  // The browser knows how big each file is; the server only ever knows what
  // arrived. Sending the sizes turns "this PDF is corrupt" into "285,247 bytes
  // were sent, 131,072 arrived" — which says the bytes were lost in transit
  // rather than that the file was bad, and five real tickets that opened
  // perfectly here were reported as corrupt for want of that.
  try {
    fd.append("manifest", JSON.stringify(
      Array.from(files).map((f) => ({ name: f.name, size: f.size }))));
  } catch (e) {
    // A manifest is a diagnostic. It must never be the reason an upload fails.
  }
  return fd;
}

export const api = {
  /** GET /health -> {status:"ok"} */
  health() {
    return request("/health", { method: "GET" });
  },

  /**
   * POST /images (multipart, field "files")
   * -> 202 {batch_id, tickets:[{ticket_id, status}]}
   */
  uploadImages(files) {
    return request("/images", {
      method: "POST",
      body: filesToForm("files", files),
    });
  },

  /**
   * POST /batches/run (json optional {batch_id})
   * -> 200 {batch_id, sheet_path, ticket_count, vision_failures}
   * This can take a while; caller should show indeterminate progress.
   */
  runBatch(batchId) {
    const body = batchId ? JSON.stringify({ batch_id: batchId }) : JSON.stringify({});
    return request("/batches/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });
  },

  /**
   * GET /health/vision -> 200 {ok, model, error}
   * One small live call to the AI reader. Answers in seconds, where the only
   * other way to learn the reader is misconfigured was to run a whole batch.
   */
  /** GET /settings/reading -> the reading-quality levers and what they cost. */
  readingSettings() {
    return request("/settings/reading", { method: "GET" });
  },

  /** PUT /settings/reading {vision_max_edge?, second_barcode_pass?} */
  saveReadingSettings(body) {
    return request("/settings/reading", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  visionHealth() {
    return request("/health/vision", { method: "GET" });
  },

  /** GET /batches -> [{batch_id, run_date, ticket_count, status}] */
  listBatches() {
    return request("/batches", { method: "GET" });
  },

  /** Relative URL for the review sheet download (used as an href / anchor). */
  sheetUrl(batchId) {
    return `/batches/${encodeURIComponent(batchId)}/sheet`;
  },

  /** DELETE /batches/{id} -> permanently remove a batch + its tickets/images. */
  deleteBatch(batchId) {
    return request(`/batches/${encodeURIComponent(batchId)}`, { method: "DELETE" });
  },

  /**
   * POST /corrections/upload (multipart, field "files")
   * -> 200 {processed, tickets_matched, tickets_unknown}
   */
  uploadCorrections(files) {
    return request("/corrections/upload", {
      method: "POST",
      body: filesToForm("files", files),
    });
  },

  /**
   * POST /reference/log (multipart, single file, field "file")
   * -> 200 {row_count, unique_parts, unique_lots}
   */
  uploadReferenceLog(file) {
    const fd = new FormData();
    fd.append("file", file, file.name);
    return request("/reference/log", { method: "POST", body: fd });
  },

  /**
   * POST /reference/masters (multipart): field "files" (the file) + form
   * field "kind" = "gtin" | "part_info" | "surgeon".
   * -> 200 {gtin_rows, part_rows, surgeon_rows} (routed one int, others null)
   */
  uploadMaster(kind, file) {
    const fd = new FormData();
    fd.append("files", file, file.name);
    fd.append("kind", kind);
    return request("/reference/masters", { method: "POST", body: fd });
  },

  /**
   * GET /metrics/auto-resolve-daily?days=N (ascending date)
   * -> [{date, pct_confident, fields, confident}]
   */
  autoResolveDaily(days = 14) {
    return request(`/metrics/auto-resolve-daily?days=${encodeURIComponent(days)}`, {
      method: "GET",
    });
  },

  /**
   * GET /metrics/accuracy?days=N
   * -> {total, silent, silent_rate, by_confidence, by_field:[...]}
   */
  /** GET /metrics/spend?days= -> what the reading cost, per day and per model. */
  spendMetrics(days = 14) {
    return request(`/metrics/spend?days=${encodeURIComponent(days)}`, { method: "GET" });
  },

  accuracyMetrics(days = 14) {
    return request(`/metrics/accuracy?days=${encodeURIComponent(days)}`, {
      method: "GET",
    });
  },

  /**
   * GET /metrics/learning?days=N
   * -> {cumulative:{prices, part_descriptions, reps, gtin_links, surgeon_links},
   *     daily:[{date, corrections_made, blanks_filled, low_conf_fixed,
   *             facts_learned:{prices, part_descriptions, reps, gtin_links, surgeon_links}}]}
   *     (daily newest-first)
   */
  learningMetrics(days = 400) {
    return request(`/metrics/learning?days=${encodeURIComponent(days)}`, {
      method: "GET",
    });
  },

  /**
   * GET /corrections/uploads?limit=N
   * -> [{uploaded_at, sheets_processed, tickets_matched, tickets_unknown, status}]
   */
  correctionsUploads(limit = 1000) {
    return request(`/corrections/uploads?limit=${encodeURIComponent(limit)}`, {
      method: "GET",
    });
  },

  /**
   * GET /metrics/learning/{kind} — full rows for one learning store.
   * kind: "prices" | "part-descriptions" | "reps" | "gtin-links"
   */
  learningDetail(kind) {
    return request(`/metrics/learning/${encodeURIComponent(kind)}`, { method: "GET" });
  },

  /**
   * GET /metrics/learning/health
   * -> {status:"ok"|"stale"|"at_risk"|"empty", total, last_learned, tables:[...]}
   */
  learningHealth() {
    return request("/metrics/learning/health", { method: "GET" });
  },

  /**
   * POST /debug/trace (multipart, single file, field "file")
   * -> {ticket_id, filename, status, steps:[{stage,label,status,summary,detail}], result}
   * Runs the full extraction pipeline on one ticket with step-by-step trace.
   */
  debugTrace(file) {
    const fd = new FormData();
    fd.append("file", file, file.name);
    return request("/debug/trace", { method: "POST", body: fd });
  },

  /**
   * POST /debug/trace/{ticket_id}/correct
   * body: {confirm_all?, header?: {field:value}, lines?: {line_id: {field:value}}}
   * -> {ticket_id, status:"verified", learned:{part_desc,rep,price,gtin_xref,surgeon_map}, audited_fields}
   */
  debugCorrect(ticketId, body) {
    return request(`/debug/trace/${encodeURIComponent(ticketId)}/correct`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  /** GET /version -> {version, changelog:[{version, date, notes:[]}]} */
  getVersion() {
    return request("/version", { method: "GET" });
  },

  /** GET /reference/status -> {loaded, updated_at, row_count, unique_parts, unique_lots} */
  referenceStatus() {
    return request("/reference/status", { method: "GET" });
  },

  /**
   * POST /reference/prices (multipart, single file, field "file")
   * -> 200 {tabs, prices, hospitals, per_tab}
   */
  uploadPriceList(file) {
    const fd = new FormData();
    fd.append("file", file, file.name);
    return request("/reference/prices", { method: "POST", body: fd });
  },

  /**
   * POST /pricing/enrich (multipart, single file, field "file")
   * -> 200 {run_id, status, summary, download_url}
   * The response carries a download_url rather than the file: this helper
   * reads every response as text and can't carry a binary body.
   */
  enrichPrices(file) {
    const fd = new FormData();
    fd.append("file", file, file.name);
    return request("/pricing/enrich", { method: "POST", body: fd });
  },

  /** GET /pricing/latest -> {} | {run_id, created_at, summary, download_url} */
  pricingLatest() {
    return request("/pricing/latest", { method: "GET" });
  },

  /** GET /notifications -> {enabled, recipients, email_configured, reason, ...} */
  notifications() {
    return request("/notifications", { method: "GET" });
  },

  /** PUT /notifications {enabled?, recipients?} -> the same shape back */
  saveNotifications(payload) {
    return request("/notifications", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  /** POST /notifications/test -> sends today's status immediately */
  testNotification() {
    return request("/notifications/test", { method: "POST" });
  },
};
