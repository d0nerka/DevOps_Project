from functools import lru_cache
from typing import Any

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "DEV CRM"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    allowed_hosts: str = "*"
    cors_origins: str = "*"

    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    tg_bot_token: str | None = None
    tg_chat_id: str | None = None

    database_url: str = "sqlite:///./dev.db"
    test_database_url: str = "sqlite:///./test.db"

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug(cls, v: Any) -> bool:
        if isinstance(v, str):
            return v.lower() in ("true", "1", "yes", "dev", "development", "debug")
        return bool(v)

    @model_validator(mode="after")
    def sync_tg_fields(self) -> "Settings":
        token = self.telegram_bot_token or self.tg_bot_token
        chat = self.telegram_chat_id or self.tg_chat_id
        self.telegram_bot_token = token
        self.tg_bot_token = token
        self.telegram_chat_id = chat
        self.tg_chat_id = chat
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
