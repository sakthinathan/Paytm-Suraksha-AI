from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Paytm Suraksha AI — Data Nova"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./suraksha.db"
    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_pool_timeout_seconds: float = 30.0
    database_pool_recycle_seconds: int = 1800
    database_connect_timeout_seconds: int = 5
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    admin_user_ids: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    invoice_storage_provider: str = "local"
    invoice_local_storage_dir: str = "./private-invoices"
    invoice_storage_bucket: str = "invoices-demo"
    invoice_max_file_size_bytes: int = 10 * 1024 * 1024
    invoice_max_pdf_pages: int = 10
    invoice_retention_days_unconfirmed: int = 90
    invoice_retention_days_confirmed: int = 365
    invoice_retention_days_deleted_tombstone: int = 365
    ai_mode: str = "auto"
    invoice_extraction_provider: str = "mock"
    invoice_extraction_primary_provider: str = ""
    invoice_extraction_fallback_provider: str = "gemini"
    invoice_extraction_fallback_enabled: bool = False
    invoice_extraction_model: str = ""
    gemini_api_key: str = ""
    gemini_invoice_extraction_model: str = "gemini-3.8-flash"
    invoice_extraction_timeout_seconds: float = 60.0
    invoice_extraction_retries: int = 2
    api_rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 12
    rate_limit_window_seconds: int = 60
    metrics_enabled: bool = False
    metrics_bearer_token: str = ""
    openai_api_key: str = ""
    dev_auth_enabled: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def restrict_development_auth(self) -> "Settings":
        environment = self.app_env.lower()
        if environment not in {"development", "test", "staging", "production"}:
            raise ValueError("APP_ENV must be development, test, staging or production")
        if self.log_level.upper() not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            raise ValueError("LOG_LEVEL must be a supported Python log level")
        if self.invoice_storage_provider not in {"local", "supabase"}:
            raise ValueError("INVOICE_STORAGE_PROVIDER must be local or supabase")
        if not 1 <= self.invoice_max_file_size_bytes <= 100 * 1024 * 1024:
            raise ValueError("INVOICE_MAX_FILE_SIZE_BYTES must be between 1 byte and 100 MB")
        if not 1 <= self.invoice_max_pdf_pages <= 100:
            raise ValueError("INVOICE_MAX_PDF_PAGES must be between 1 and 100")
        if (
            not 0 < self.invoice_extraction_timeout_seconds <= 300
            or not 0 <= self.invoice_extraction_retries <= 5
        ):
            raise ValueError(
                "Invoice extraction timeout must be at most 300 seconds and retries at most 5"
            )
        if (
            self.database_pool_size < 1
            or self.database_max_overflow < 0
            or self.database_pool_timeout_seconds <= 0
            or self.database_pool_recycle_seconds < 1
            or self.database_connect_timeout_seconds < 1
        ):
            raise ValueError("Database pool sizes and timeouts must be positive and bounded")
        if self.api_rate_limit_per_minute < 1 or self.auth_rate_limit_per_minute < 1:
            raise ValueError("Rate limits must be positive")
        if self.rate_limit_window_seconds < 1:
            raise ValueError("RATE_LIMIT_WINDOW_SECONDS must be positive")
        if self.metrics_enabled and len(self.metrics_bearer_token) < 32:
            raise ValueError(
                "METRICS_BEARER_TOKEN must be at least 32 characters when metrics are enabled"
            )
        if self.dev_auth_enabled and self.app_env.lower() != "development":
            raise ValueError("DEV_AUTH_ENABLED is permitted only when APP_ENV=development")
        if environment in {"staging", "production"}:
            supabase = urlsplit(self.supabase_url)
            if (
                supabase.scheme != "https"
                or not supabase.hostname
                or supabase.username
                or supabase.password
            ):
                raise ValueError(f"A HTTPS SUPABASE_URL is required in {environment}")
            if not self.sqlalchemy_database_url.startswith("postgresql+"):
                raise ValueError(f"A PostgreSQL DATABASE_URL is required in {environment}")
            if not self.cors_origin_list or any(
                not _is_https_origin(origin) for origin in self.cors_origin_list
            ):
                raise ValueError(f"{environment.capitalize()} CORS_ORIGINS must contain explicit HTTPS origins")
        if self.invoice_storage_provider == "local" and self.app_env.lower() not in {
            "development",
            "test",
        }:
            raise ValueError("Local invoice storage is permitted only in development or tests")
        if self.invoice_storage_provider == "supabase" and (
            urlsplit(self.supabase_url).scheme != "https"
            or not urlsplit(self.supabase_url).hostname
            or not self.supabase_service_role_key
        ):
            raise ValueError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for Supabase Storage"
            )
        if self.ai_mode.lower() not in {"auto", "real", "simulated"}:
            raise ValueError("AI_MODE must be auto, real or simulated")
        if self.ai_mode.lower() == "simulated" and environment == "production":
            raise ValueError("SIMULATED AI_MODE is not permitted in production")
        if self.invoice_extraction_provider not in {"mock", "openai", "gemini"}:
            raise ValueError("INVOICE_EXTRACTION_PROVIDER must be mock, openai or gemini")
        primary = self.resolved_primary_extraction_provider
        if primary not in {"mock", "openai", "gemini"}:
            raise ValueError("INVOICE_EXTRACTION_PRIMARY_PROVIDER must be mock, openai or gemini")
        fallback = self.resolved_fallback_extraction_provider
        if fallback not in {"", "none", "gemini"}:
            raise ValueError("INVOICE_EXTRACTION_FALLBACK_PROVIDER must be gemini or none")
        if primary == "openai" and (not self.openai_api_key or not self.invoice_extraction_model):
            raise ValueError(
                "OPENAI_API_KEY and INVOICE_EXTRACTION_MODEL are required for OpenAI extraction"
            )
        if primary == "gemini" and (
            not self.gemini_api_key or not self.gemini_invoice_extraction_model.strip()
        ):
            raise ValueError(
                "GEMINI_API_KEY and GEMINI_INVOICE_EXTRACTION_MODEL are required for Gemini extraction"
            )
        if (
            self.invoice_extraction_fallback_enabled
            and fallback == "gemini"
            and not self.gemini_invoice_extraction_model.strip()
        ):
            raise ValueError(
                "GEMINI_INVOICE_EXTRACTION_MODEL is required when Gemini fallback is enabled"
            )
        return self

    @property
    def resolved_primary_extraction_provider(self) -> str:
        return (self.invoice_extraction_primary_provider or self.invoice_extraction_provider).strip().lower()

    @property
    def resolved_fallback_extraction_provider(self) -> str:
        return self.invoice_extraction_fallback_provider.strip().lower()

    @property
    def resolved_ai_mode(self) -> str:
        mode = self.ai_mode.lower()
        if mode in {"real", "simulated"}:
            return mode
        if self.resolved_primary_extraction_provider in {"openai", "gemini"} or self.app_env.lower() in {
            "staging",
            "production",
        }:
            return "real"
        return "simulated"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def admin_user_id_set(self) -> set[str]:
        return {uid.strip().lower() for uid in self.admin_user_ids.split(",") if uid.strip()}

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url


def _is_https_origin(origin: str) -> bool:
    parsed = urlsplit(origin)
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and parsed.path == ""
        and not parsed.query
        and not parsed.fragment
        and "*" not in origin
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
