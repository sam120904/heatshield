"""Environment-backed application configuration."""
from functools import lru_cache
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    # Supabase's Vercel integration supplies POSTGRES_URL; keep DATABASE_URL
    # as the preferred name for local and other-host deployments.
    database_url: str = Field(
        default="sqlite:///./heatshield.db",
        validation_alias=AliasChoices("DATABASE_URL", "POSTGRES_URL"),
    )
    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5500,http://localhost:5500"
    rate_limit: str = "60/minute"
    admin_api_token: str = ""
    public_base_url: str = "http://127.0.0.1:8000"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_from: str = ""
    smtp_username: str = ""
    smtp_password: str = ""
    telegram_bot_token: str = ""
    heatwave_thresholds_json: str = ""

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
