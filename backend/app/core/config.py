from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DukaPilot"
    app_version: str = "1.0.0"
    environment: str = "development"
    # Process isolation role: "api" (least-privilege NOBYPASSRLS only), "worker" (system jobs), or "migration"
    process_role: str = "api"
    secret_key: str = "dukapilot-local-dev-secret-key-change-in-production-32bytes"
    database_url: str = "sqlite:///./dukapilot.db"
    # Strictly for isolated worker processes (PROCESS_ROLE=worker); refused in production API processes
    system_database_url: str = ""
    redis_url: str = "redis://localhost:6379/0"
    access_token_minutes: int = 120
    session_hours: int = 24 * 7
    cookie_name: str = "dukapilot_session"
    csrf_cookie_name: str = "dukapilot_csrf"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    storage_dir: str = "./storage"
    seed_demo_on_startup: bool = True

    # External AI provider (optional — deterministic grounded advisor works without it)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"

    # Safaricom M-Pesa Daraja configuration
    mpesa_env: str = "sandbox"  # sandbox | production
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = "174379"
    mpesa_passkey: str = ""
    mpesa_initiator_name: str = ""
    mpesa_security_credential: str = ""
    mpesa_result_url: str = ""
    mpesa_timeout_url: str = ""
    mpesa_stk_callback_url: str = ""
    # Callback authentication controls:
    # 1) Direct Safaricom Daraja callbacks: shared secret path/bearer token + edge IP allowlist + ConversationID correlation
    # 2) Trusted gateway-signed callbacks: HMAC-SHA256 X-Mpesa-Signature + X-Mpesa-Timestamp replay window
    mpesa_callback_token: str = ""
    mpesa_allowed_callback_ips: str = ""
    mpesa_webhook_secret: str = "dukapilot-mpesa-webhook-dev-secret"
    mpesa_webhook_max_age_seconds: int = 300

    # Billing payment webhook signing secret
    billing_webhook_secret: str = "dukapilot-billing-webhook-dev-secret"

    # Outbound Email (SMTP) & Kenya SMS (Africa's Talking)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@dukapilot.co.ke"
    smtp_use_tls: bool = True
    sms_provider: str = "africastalking"  # africastalking | sandbox
    sms_api_key: str = ""
    africastalking_username: str = "sandbox"
    africastalking_sender_id: str = ""

    # Login throttling
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_mpesa_callback_ips(self) -> set[str]:
        return {ip.strip() for ip in self.mpesa_allowed_callback_ips.split(",") if ip.strip()}

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def daraja_base_url(self) -> str:
        if self.mpesa_env.lower() == "production":
            return "https://api.safaricom.co.ke"
        return "https://sandbox.safaricom.co.ke"

    @property
    def daraja_status_query_configured(self) -> bool:
        return bool(
            self.mpesa_consumer_key
            and self.mpesa_consumer_secret
            and self.mpesa_initiator_name
            and self.mpesa_security_credential
            and self.mpesa_result_url
        )

    @property
    def daraja_stk_configured(self) -> bool:
        return bool(
            self.mpesa_consumer_key
            and self.mpesa_consumer_secret
            and self.mpesa_passkey
            and self.mpesa_stk_callback_url
        )


_WEAK_DB_PASSWORDS = (
    "dukapilot_app_change_in_prod",
    "dukapilot_sys_change_in_prod",
    "change-owner-password",
    "change-app-password",
    "change-system-password",
    ":dukapilot@",
)


def validate_production_settings(cfg: Settings) -> None:
    if cfg.environment.lower() != "production":
        return
    from urllib.parse import urlparse

    errors = []
    role = (cfg.process_role or "api").strip().lower()
    if role not in ("api", "worker", "migration"):
        errors.append("PROCESS_ROLE must be one of: api, worker, migration.")

    if "change-in-production" in cfg.secret_key or len(cfg.secret_key) < 32:
        errors.append("SECRET_KEY must be a strong 32+ character secret in production.")
    if "dev-secret" in cfg.mpesa_webhook_secret or "replace-with" in cfg.mpesa_webhook_secret or len(cfg.mpesa_webhook_secret) < 24:
        errors.append("MPESA_WEBHOOK_SECRET must be a strong 24+ character secret in production.")
    if "dev-secret" in cfg.billing_webhook_secret or "replace-with" in cfg.billing_webhook_secret or len(cfg.billing_webhook_secret) < 24:
        errors.append("BILLING_WEBHOOK_SECRET must be a strong 24+ character secret in production.")
    if not cfg.cookie_secure:
        errors.append("COOKIE_SECURE must be true in production.")
    if cfg.seed_demo_on_startup:
        errors.append("SEED_DEMO_ON_STARTUP must be false in production.")

    # Enforce strict structural privilege isolation between API and Worker processes
    if role == "api" and cfg.system_database_url.strip():
        errors.append(
            "API process (PROCESS_ROLE=api) must NOT receive SYSTEM_DATABASE_URL; isolate privileged workers separately."
        )
    if role == "worker":
        if not cfg.system_database_url.strip():
            errors.append("Worker process (PROCESS_ROLE=worker) requires SYSTEM_DATABASE_URL in production.")
        elif cfg.system_database_url.strip() == cfg.database_url.strip():
            errors.append("Worker SYSTEM_DATABASE_URL must be distinct from tenant DATABASE_URL in production.")

    # Ensure PostgreSQL runtime DATABASE_URL does not connect as owner/system role or with default passwords
    if cfg.database_url.startswith("postgres"):
        parsed = urlparse(cfg.database_url)
        db_user = (parsed.username or "").lower()
        if role in ("api", "worker") and db_user in ("dukapilot", "dukapilot_system", "postgres"):
            errors.append(
                f"Runtime DATABASE_URL must use a dedicated NOBYPASSRLS role (e.g. dukapilot_app), not '{db_user}'."
            )
    for url_name, url_val in (("DATABASE_URL", cfg.database_url), ("SYSTEM_DATABASE_URL", cfg.system_database_url)):
        if url_val and any(weak in url_val for weak in _WEAK_DB_PASSWORDS):
            errors.append(f"{url_name} contains a development placeholder password; set a unique production password.")

    # Validate payment callback security when Safaricom Daraja credentials are active
    if cfg.daraja_status_query_configured:
        if not cfg.mpesa_result_url.startswith("https://"):
            errors.append("MPESA_RESULT_URL must use HTTPS in production.")
        if (
            not cfg.mpesa_callback_token
            or "replace-with" in cfg.mpesa_callback_token
            or len(cfg.mpesa_callback_token) < 24
        ):
            errors.append(
                "MPESA_CALLBACK_TOKEN must be a strong 24+ character secret when Daraja verification is enabled in production."
            )
    if cfg.daraja_stk_configured and not cfg.mpesa_stk_callback_url.startswith("https://"):
        errors.append("MPESA_STK_CALLBACK_URL must use HTTPS in production.")

    if errors:
        raise RuntimeError("Unsafe production configuration: " + " ".join(errors))


settings = Settings()
validate_production_settings(settings)
