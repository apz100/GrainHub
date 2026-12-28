from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    # Allow empty in early scaffolding; runtime should provide DATABASE_URL.
    database_url: str = ""
    api_cors_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    api_enable_docs: bool = True
    allow_implicit_org: bool = True
    daily_source_file_path: str = ""
    daily_source_name: str = "daily_source_file"
    daily_source_id: str = ""
    daily_commodity_id: str = ""
    reprocess_source_file_path_override: str = ""
    file_ingestion_max_attempts: int = 2
    canonical_min_quality_score: float = 0.8
    user_visible_facet_min_market_count: int = 2
    invalid_commodity_labels: str = "mixed daily file"
    canonical_aggregator_sources: str = "agricharts"
    canonical_aggregator_gap_threshold: float = 0.15
    alert_email_enabled: bool = False
    alert_email_from: str | None = None
    alert_email_to: str | None = None
    alert_smtp_host: str | None = None
    alert_smtp_port: int = 587
    alert_smtp_username: str | None = None
    alert_smtp_password: str | None = None
    alert_smtp_use_tls: bool = True
    # Target-alert email via Resend (2026-12-22, part 1). No Resend
    # account/key exists yet (Adam's steps); empty = send path skips
    # with a clear log, never sends. Sender identity (ALERT_EMAIL_FROM)
    # is Adam's to confirm -- reports@grainbids.com was proposed for
    # the daily report; alerts may share it or use their own.
    resend_api_key: str = ""
    alert_unsubscribe_secret: str = ""
    alert_public_base_url: str = "https://grainbids.com"
    market_report_email_enabled: bool = False
    market_report_email_from: str | None = None
    market_report_region: str = "Eastern Ontario"
    market_report_public_url: str = "https://grainbids.com"
    market_report_unsubscribe_url: str | None = None
    # Daily email visuals are published as PNGs at
    # <base>/<YYYY-MM-DD>/<visual-slug>.png (same cards as social).
    # Empty = headline/link only, no <img> (never a broken image).
    daily_email_visual_base_url: str = ""
    # CASL footer postal address for the daily email. Adam to confirm;
    # empty = send fails closed, preview shows {{postal_address}}.
    daily_email_postal_address: str = ""
    # Research / USDA collectors. Keys live in env only, never in git.
    # Empty means the key-gated collector reports "key required" and
    # does not call the API.
    nass_api_key: str = ""
    fas_data_gov_api_key: str = ""
    # EIA API v2 key (free, Adam's step). Empty means the ethanol
    # collector reports "key required" and does not call the API.
    eia_api_key: str = ""
    research_user_agent: str = "GrainHub/1.0 (research collector; contact via grainhub)"
    research_http_timeout_seconds: int = 30
    # Billing (Stripe) — keys live in env/vault only, never in git.
    # Empty means billing is NOT configured: checkout/portal return
    # 503 and no Stripe call is ever made. No Stripe account exists
    # yet (Adam's step); these stay empty until he creates one.
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_grower_annual: str = ""
    stripe_price_grower_monthly: str = ""
    stripe_price_advisor_annual: str = ""
    stripe_price_advisor_monthly: str = ""
    stripe_price_elevator_annual: str = ""
    stripe_price_elevator_monthly: str = ""
    stripe_price_complete_annual: str = ""
    stripe_price_complete_monthly: str = ""
    stripe_price_alerts_addon_monthly: str = ""
    billing_success_url: str = "https://grainhub-web.vercel.app/account?checkout=success"
    billing_cancel_url: str = "https://grainhub-web.vercel.app/pricing?checkout=cancelled"
    # Supabase Auth — the JWT secret verifies GoTrue access tokens
    # presented as Authorization: Bearer. Empty means Bearer tokens
    # cannot be verified (401); X-Org-Id behaviour is unchanged.
    supabase_jwt_secret: str = ""
    # Self-hosted email+password auth (Dec 28, $0 path). Empty
    # falls back to supabase_jwt_secret for signing; set a
    # dedicated AUTH_JWT_SECRET on Render when convenient.
    auth_jwt_secret: str = ""
    # Static snapshot -> Cloudflare R2 (2026-12-23 egress fix).
    # Keys live in env/vault only, never in git. All four empty means
    # R2 is NOT configured: the publisher writes the snapshot to
    # snapshot_local_dir instead and reports itself unconfigured --
    # nothing is uploaded and last-good keeps serving.
    snapshot_r2_account_id: str = ""
    snapshot_r2_bucket: str = ""
    snapshot_r2_access_key_id: str = ""
    snapshot_r2_secret_access_key: str = ""
    snapshot_local_dir: str = "snapshot-output"

    @property
    def api_cors_origins_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.api_cors_origins.split(",") if origin.strip()]

    @property
    def invalid_commodity_labels_set(self) -> set[str]:
        return {token.strip().casefold() for token in self.invalid_commodity_labels.split(",") if token.strip()}

    @property
    def canonical_aggregator_sources_set(self) -> set[str]:
        return {token.strip().casefold() for token in self.canonical_aggregator_sources.split(",") if token.strip()}

    @model_validator(mode="after")
    def validate_runtime(self) -> "Settings":
        env = self.app_env.strip().lower()
        if env in {"production", "prod"}:
            if not self.database_url.strip():
                raise ValueError("DATABASE_URL is required when APP_ENV=production")
            if self.allow_implicit_org:
                raise ValueError("ALLOW_IMPLICIT_ORG must be false when APP_ENV=production")
            if not self.api_cors_origins_list:
                raise ValueError("API_CORS_ORIGINS must include at least one origin when APP_ENV=production")
        return self


settings = Settings()
