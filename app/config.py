"""Environment-backed settings (pydantic-settings).

All runtime configuration lives here. Secrets come from the environment / .env
and are never committed. See .env.example for the full list.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Which service reads the tickets ---
    # "anthropic" | "openrouter". OpenRouter is primary: the open-weight model
    # reads these tickets well at roughly a tenth of the cost, and a spend cap
    # on the other account is what stopped a day's work once already.
    vision_provider: str = "openrouter"

    # The stronger readers, used ONLY on tickets the previous one left with a
    # genuine gap — see VISION_ESCALATE_FIELDS. Cost therefore scales with the
    # failure rate rather than with volume: at ~10% of tickets this is cheaper
    # than reading everything with Claude AND more accurate than reading
    # everything with the open-weight model.
    #
    # A LADDER, tried in order, each rung only if the one before it left a cell
    # still empty. Sonnet first because it costs half what Opus does and the
    # gaps it cannot fill are the only ones worth Opus money.
    #
    # A rung may name a FAMILY — "sonnet", "opus", "haiku" — and the newest
    # model in it is looked up at run time (app/pipeline/modelnames.py). An
    # exact id such as "claude-opus-5-5" is honoured as a deliberate pin.
    # Empty or "none" turns escalation off.
    vision_escalate_models: str = "sonnet,opus"
    # The old single-reader setting. Still read, so a .env that pins it keeps
    # working; when set it becomes the whole ladder.
    vision_escalate_model: str = ""
    # Which empty cells are worth paying to re-read. A blank Lot or Expiry is
    # recoverable from the barcode and from the Expiry Log; these four are not
    # recoverable from anywhere, and they are what the invoice is built from.
    #
    # unit_price is in this list on the evidence of four weeks of production AND
    # against it: of 251 Opus re-reads, 250 still ended with an empty cell and
    # 229 were a missing price alone. Dropping it was tried (2.27.0) and
    # reversed — the answer taken instead was a cheaper first re-read, so a
    # price that IS on the ticket still gets a second look.
    vision_escalate_fields: str = "unit_price,surgeon,hospital,surgery_date"

    # --- OpenRouter (open-weight models) ---
    openrouter_api_key: str = ""
    # A DEFAULT, NOT A GUESS. OpenRouter's catalogue is namespaced
    # (vendor/model) and it moves — models are added, renamed and retired, and
    # which of them accept IMAGES varies. This one was chosen for this job:
    # open-weight, vision-capable, and strong enough at reasoning to do the
    # part that is actually hard here — matching prices to labels and
    # reconciling to the grand total, not character recognition.
    openrouter_model: str = "qwen/qwen3-vl-235b-a22b-instruct"
    # The backup OpenRouter walks to when the first cannot serve the request.
    # It MUST also accept images; the text-only fallback the dashboard uses
    # would fail every ticket here. Set to "none" to send no fallback.
    openrouter_fallback_model: str = "qwen/qwen3-vl-32b-instruct"

    # --- Anthropic (vision fallback) ---
    anthropic_api_key: str = ""
    # May be a family name ("sonnet", "opus", "haiku"), resolved to the newest
    # model in it at run time, or an exact id as a deliberate pin.
    # NOTE: the VPS .env sets ANTHROPIC_MODEL, and that pin wins over this
    # default — changing it here alone moves nothing.
    anthropic_model: str = "sonnet"

    # Extra scales the barcode pass decodes at, pooled with the first.
    #
    # Which codes a pass finds is decided by how the module grid lands on the
    # pixel grid, which is close to a coin toss. Measured on five real tickets:
    # one pass found 17 codes, one extra pass at 0.6x found 21, and a second
    # extra pass added nothing. It costs about 12s a ticket — set it to "" to
    # trade those codes back for the time.
    barcode_extra_scales: str = "0.6"

    # The long edge of the picture the AI reader is sent.
    #
    # Was a hard-coded 1600 on the reasoning that providers downsample anyway,
    # so a bigger upload "buys no accuracy". That was never measured, and the
    # arithmetic says otherwise: a letter page at 1600px puts a REF line at
    # about 12.6 pixels of glyph height, which is the bottom edge of what OCR
    # reads reliably — and a real ticket came back with MO-MSFC-52/MF read as
    # MO-MSC-52/MF, one character dropped.
    #
    #   1600 -> ~12.6px     2400 -> ~18.9px     2800 -> ~22px
    #
    # Tokens scale with pixels, so 2400 is ~2.25x the input cost of 1600 on
    # the ticket image. On the open-weight reader that is cents a month; the
    # History spend panel shows it either way. Lower it to trade back.
    vision_max_edge: int = 2400

    # How hard the Anthropic readers think. ONE PLACE, because the sweep in
    # scripts/effort_sweep.py has to be able to change it without editing the
    # request builder — a sweep that edits code is a sweep nobody re-runs.
    #
    # "high" is what shipped from 2.20.0 to 2.37.2, so leaving this alone
    # changes nothing. It is worth knowing that "high" is a deliberate RAISE:
    # the default on Opus 5.5/5.6 and Sonnet 5.6 is "medium". Effort scales
    # thinking, and thinking is billed as output — which is 40-75% of what an
    # escalated read costs, against an image input that is fixed at Anthropic's
    # 4,784-visual-token cap. So this is the only lever on escalation spend
    # that is worth anything, and the only one with a quality cost attached.
    #
    # DO NOT lower it on a hunch. Published curves say the cost of effort is
    # per-workload: on coding, Sonnet 5.5 at "medium" scored ~7 points below
    # "high"; on research, "low" to "high" moved a rubric score 54.5 -> 57.7
    # for 3x the money. Field extraction against a fixed JSON schema has not
    # been measured — ours is the only measurement that counts. Run the sweep.
    vision_effort: str = "high"

    # --- Supabase (Postgres + Storage) ---
    # Explicit, because the defaults are not ours to rely on and the storage
    # one bit: create_client() with no options leaves storage3 on its own
    # DEFAULT_TIMEOUT of 20s, and a hung upload retried four times is 84
    # seconds of somebody watching a spinner before the error arrives.
    supabase_timeout: int = 15
    # Storage gets its own, longer. A query moves kilobytes; an upload moves
    # megabytes, and giving both the same number was my mistake in 2.30.1 — it
    # can only ever cut off a slow-but-working upload. (It was not the cause of
    # the 2 Nov failures: a 290 KB upload timing out needs 20 KB/s to have
    # succeeded, so those were hanging, not slow.)
    supabase_storage_timeout: int = 30
    # HTTP/1.1 for Supabase, deliberately. storage3 builds its httpx client
    # with http2=True, and HTTP/2's default initial flow-control window is
    # 65,535 bytes: a POST body bigger than that stalls after the first 64 KB
    # waiting for a WINDOW_UPDATE, and the client waits until the read timeout.
    # A 293 KB upload failed at exactly 20.1s on a freshly restarted container
    # while postgrest queries — all well under 64 KB — succeeded throughout.
    #
    # Set SUPABASE_HTTP2=true to put it back; the A/B is one call either way.
    supabase_http2: bool = False
    # The wall clock a single storage write may spend, retries included. Below
    # one timeout would mean never retrying at all.
    storage_retry_seconds: float = 25.0
    supabase_url: str = ""
    supabase_service_key: str = ""

    # --- Behaviour knobs ---
    retention_days: int = 14
    sum_tolerance: float = 0.01
    # Minimum model confidence to write a value: one of high|medium|low.
    vision_conf_threshold: str = "medium"
    # A single line price at/above this is implausible for these tickets and is
    # flagged as a likely misread digit (e.g. "$650" read as 8650). Real line
    # prices run $50–$2,500, so 7500 leaves generous headroom.
    price_sanity_max: float = 7500

    # --- Patient initials ---
    # Whether the two initials are KEPT. It no longer decides whether they are
    # read: the ticket image is sent whole, patient sticker included, so the
    # model sees it either way. Off means assemble discards the two letters and
    # nothing about the patient reaches the database or the workbook.
    #
    # The ticket image is no longer masked before it is sent or stored, so a
    # HIPAA BAA on the Anthropic account is required for the extraction call
    # itself, not just for this flag.
    extract_patient_initials: bool = False

    # --- Outbound email (daily status notification) ---
    # Deliberately the same variable names as the Maxx dashboard, so one set of
    # relay credentials copies between projects without translation. "Not
    # configured" is a normal state the app ships in: email_configuration()
    # returns a *reason* rather than raising, and the Notifications card says it
    # in words instead of showing an error.
    email_provider: str = "smtp"          # smtp | resend | postmark
    email_from: str = ""                  # envelope sender the relay authenticates as
    email_api_key: str = ""               # resend / postmark only
    # The same authenticated Hostinger relay the dashboard sends through: it
    # signs SPF and DKIM and carries the provider's reputation, where a bare
    # address nobody has heard from would not. A host on its own still sends
    # nothing — EMAIL_FROM, SMTP_USER and SMTP_PASSWORD are all required too.
    smtp_host: str = "smtp.hostinger.com"
    smtp_port: int = 465                  # implicit TLS only — see app/email.py
    smtp_user: str = ""
    smtp_password: str = ""
    # 5pm in the team's own timezone, not UTC and not a fixed offset, so it
    # stays 5pm across the DST changeover.
    notify_timezone: str = "America/New_York"
    notify_hour: int = 17

    # --- Local / offline development ---
    # When true the app runs without Supabase or Anthropic: it uses an on-disk
    # store that mimics the Storage buckets and the deterministic-only pipeline.
    # Lets the UI and the fixtures run with no live credentials.
    offline_mode: bool = False
    local_data_dir: str = ".localdata"

    @property
    def has_supabase(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key) and not self.offline_mode

    @property
    def has_anthropic(self) -> bool:
        return bool(self.anthropic_api_key) and not self.offline_mode

    @property
    def has_vision(self) -> bool:
        """Is SOME reader configured? Provider-agnostic on purpose: every
        caller that used to ask has_anthropic really meant this."""
        if self.offline_mode:
            return False
        if (self.vision_provider or "").strip().lower() == "openrouter":
            return bool(self.openrouter_api_key)
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
