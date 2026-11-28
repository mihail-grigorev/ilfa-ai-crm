from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "ilfa_crm"
    POSTGRES_USER: str = "ilfa_admin"
    POSTGRES_PASSWORD: str = "ilfa_pg_secret"

    CLICKHOUSE_HOST: str = "clickhouse"
    CLICKHOUSE_PORT: int = 8123
    CLICKHOUSE_DB: str = "ilfa_dwh"
    CLICKHOUSE_USER: str = "ilfa_ch"
    CLICKHOUSE_PASSWORD: str = "ilfa_ch_secret"

    JWT_SECRET_KEY: str = "ilfa-ai-crm-demo-jwt-secret-key-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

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

    @property
    def ollama_url(self) -> str:
        return (self.OLLAMA_BASE_URL or self.OLLAMA_URL or "http://host.docker.internal:11434").rstrip("/")

    @property
    def postgres_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


settings = Settings()
