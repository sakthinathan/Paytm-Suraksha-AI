from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Paytm Suraksha AI — Data Nova"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./suraksha.db"
    cors_origins: str = "http://localhost:5173"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    invoice_storage_provider: str = "local"
    invoice_local_storage_dir: str = "./private-invoices"
    invoice_storage_bucket: str = "invoices-demo"
    invoice_max_file_size_bytes: int = 10 * 1024 * 1024
    invoice_max_pdf_pages: int = 10
    invoice_extraction_provider: str = "mock"
    invoice_extraction_model: str = ""
    invoice_extraction_timeout_seconds: float = 60.0
    invoice_extraction_retries: int = 2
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
        if self.invoice_max_file_size_bytes < 1 or self.invoice_max_pdf_pages < 1:
            raise ValueError("Invoice size and page limits must be positive")
        if self.invoice_extraction_timeout_seconds <= 0 or self.invoice_extraction_retries < 0:
            raise ValueError("Invoice extraction timeout must be positive and retries nonnegative")
        if self.dev_auth_enabled and self.app_env.lower() != "development":
            raise ValueError("DEV_AUTH_ENABLED is permitted only when APP_ENV=development")
        if environment == "production":
            if not self.supabase_url.startswith("https://"):
                raise ValueError("A HTTPS SUPABASE_URL is required in production")
            if not self.sqlalchemy_database_url.startswith("postgresql+"):
                raise ValueError("A PostgreSQL DATABASE_URL is required in production")
            if not self.cors_origin_list or any(
                not origin.startswith("https://") or "*" in origin
                for origin in self.cors_origin_list
            ):
                raise ValueError("Production CORS_ORIGINS must contain explicit HTTPS origins")
        if self.invoice_storage_provider == "local" and self.app_env.lower() not in {
            "development",
            "test",
        }:
            raise ValueError("Local invoice storage is permitted only in development or tests")
        if self.invoice_storage_provider == "supabase" and (
            not self.supabase_url.startswith("https://") or not self.supabase_service_role_key
        ):
            raise ValueError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for Supabase Storage"
            )
        if self.invoice_extraction_provider not in {"mock", "openai"}:
            raise ValueError("INVOICE_EXTRACTION_PROVIDER must be mock or openai")
        if self.invoice_extraction_provider == "openai" and (
            not self.openai_api_key or not self.invoice_extraction_model
        ):
            raise ValueError(
                "OPENAI_API_KEY and INVOICE_EXTRACTION_MODEL are required for OpenAI extraction"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
