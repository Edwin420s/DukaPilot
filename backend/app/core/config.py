from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DukaPilot"
    app_version: str = "1.0.0"
    environment: str = "development"
    secret_key: str = "dukapilot-local-dev-secret-key-change-in-production-32bytes"
    database_url: str = "sqlite:///./dukapilot.db"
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

    # External provider adapters (all optional — app operates fully without them)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"
    mpesa_env: str = "sandbox"
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = "174379"
    mpesa_passkey: str = ""
    mpesa_webhook_secret: str = "dukapilot-mpesa-webhook-dev-secret"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    sms_provider: str = "console"
    sms_api_key: str = ""

    # Login throttling
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
if (
    settings.environment == "production"
    and "change-in-production" in settings.secret_key
):
    raise RuntimeError("A strong SECRET_KEY is required in production.")
