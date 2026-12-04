from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "ilfa_crm"
    POSTGRES_USER: str = "ilfa_admin"
    POSTGRES_PASSWORD: str = Field(..., min_length=1)

    CLICKHOUSE_HOST: str = "clickhouse"
    CLICKHOUSE_PORT: int = 8123
    CLICKHOUSE_DB: str = "ilfa_dwh"
    CLICKHOUSE_USER: str = "ilfa_ch"
    CLICKHOUSE_PASSWORD: str = Field(..., min_length=1)

    JWT_SECRET_KEY: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    PII_HASH_SALT: str = Field(..., min_length=8)
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173"

    REGISTRATION_ADMIN_INVITE: str = ""

    SMTP_HOST: str = "mailpit"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "no-reply@ilfasystem.local"
    SMTP_USE_TLS: bool = False

    YANDEX_SMTP_HOST: str = ""
    YANDEX_SMTP_PORT: int = 0
    YANDEX_SMTP_USER: str = ""
    YANDEX_SMTP_PASSWORD: str = ""
    YANDEX_SMTP_FROM_NAME: str = ""

    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    OLLAMA_URL: str = ""
    OLLAMA_MODEL: str = "qwen2.5:7b"
    OLLAMA_TIMEOUT_SECONDS: float = 25.0

    FALLBACK_LLM_PROVIDER: str = "gemini"  # gemini | openai_compatible
    FALLBACK_API_KEY: str = ""
    FALLBACK_API_URL: str = ""
    FALLBACK_MODEL: str = "gemini-2.5-flash"

    LLM_MAX_CONCURRENCY: int = 3
    MAX_UPLOAD_MB: int = 150
    FINANCE_SHADOW_ENABLED: bool = False
    FINANCE_CLASSIFIER_PATH: str = ""
    FINANCE_CLASSIFIER_VERSION: str = "v1.2"
    # v1.2 is the authoritative source of financial_balance when enabled.
    FINANCE_CLASSIFIER_ENABLED: bool = False

    @property
    def ollama_url(self) -> str:
        return (self.OLLAMA_BASE_URL or self.OLLAMA_URL or "http://host.docker.internal:11434").rstrip("/")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def smtp_host(self) -> str:
        return (self.YANDEX_SMTP_HOST or self.SMTP_HOST).strip()

    @property
    def smtp_port(self) -> int:
        return self.YANDEX_SMTP_PORT if self.YANDEX_SMTP_PORT > 0 else self.SMTP_PORT

    @property
    def smtp_user(self) -> str:
        return (self.YANDEX_SMTP_USER or self.SMTP_USER).strip()

    @property
    def smtp_password(self) -> str:
        return self.YANDEX_SMTP_PASSWORD or self.SMTP_PASSWORD

    @property
    def smtp_from(self) -> str:
        return (self.YANDEX_SMTP_FROM_NAME or self.YANDEX_SMTP_USER or self.SMTP_FROM).strip()

    @property
    def smtp_use_tls(self) -> bool:
        if self.smtp_port == 465:
            return True
        return self.SMTP_USE_TLS

    @property
    def postgres_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


settings = Settings()
