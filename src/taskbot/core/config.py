from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    telegram_bot_token: str = Field(alias="TELEGRAM_BOT_TOKEN")
    database_url: str = Field(alias="DATABASE_URL")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    default_timezone: str = Field(default="Europe/Zagreb", alias="DEFAULT_TIMEZONE")
    create_schema_on_start: bool = Field(default=True, alias="CREATE_SCHEMA_ON_START")
    occurrence_window_days: int = Field(default=14, alias="OCCURRENCE_WINDOW_DAYS")
    reminder_poll_seconds: int = Field(default=60, alias="REMINDER_POLL_SECONDS")
    webhook_url: str | None = Field(default=None, alias="WEBHOOK_URL")
    webhook_secret: str | None = Field(default=None, alias="WEBHOOK_SECRET")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
