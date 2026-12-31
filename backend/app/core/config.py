from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DukaPilot"
    app_version: str = "1.0.0"
    environment: str = "development"
    secret_key: str = "dukapilot-local-dev-secret-key-change-in-production-32bytes"
    database_url: str = "sqlite:///./dukapilot.db"
    # Optional dedicated PostgreSQL role (BYPASSRLS, non-superuser) strictly for admin/worker/seed ops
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


def validate_production_settings(cfg: Settings) -> None:
    if cfg.environment.lower() != "production":
        return
    errors = []
    if "change-in-production" in cfg.secret_key or len(cfg.secret_key) < 32:
        errors.append("SECRET_KEY must be a strong 32+ character secret in production.")
    if "dev-secret" in cfg.mpesa_webhook_secret or len(cfg.mpesa_webhook_secret) < 24:
        errors.append("MPESA_WEBHOOK_SECRET must be a strong 24+ character secret in production.")
    if "dev-secret" in cfg.billing_webhook_secret or len(cfg.billing_webhook_secret) < 24:
        errors.append("BILLING_WEBHOOK_SECRET must be a strong 24+ character secret in production.")
    if not cfg.cookie_secure:
        errors.append("COOKIE_SECURE must be true in production.")
    if errors:
        raise RuntimeError("Unsafe production configuration: " + " ".join(errors))


settings = Settings()
validate_production_settings(settings)
