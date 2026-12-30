from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore", env_ignore_empty=True)

    environment: Literal["local", "production"] = "local"
    public_url: str = "http://localhost:8000"
    database_url: str = "postgresql+asyncpg://leoex:leoex@localhost:5432/leoex"

    redis_url: str = "redis://localhost:6379/0"
    answer_cache_hours: float = 24

    session_secret: SecretStr = Field(min_length=32)
    extension_id: str = Field(pattern=r"^[a-p]{32}$")
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_discovery_url: str = "https://accounts.google.com/.well-known/openid-configuration"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    gemini_api_keys: SecretStr = SecretStr("")
    mistral_api_keys: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    mistral_model: str = "mistral-small-2603"
    gemini_base_url: str | None = None
    mistral_base_url: str | None = None
    first_token_timeout_s: float = 25
    idle_timeout_s: float = 30
    answer_timeout_s: float = 180

    owner_emails: str = ""
    owner_chat_token_limit: int = 1_000_000
    owner_max_answer_tokens: int = 4_000
    default_chat_token_limit: int = 200_000
    default_max_answer_tokens: int = 2_000
    prompt_token_cap: int = 90_000
    requests_per_minute: int = 20

    @field_validator("public_url")
    @classmethod
    def strip_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def production_needs_https(self) -> "Settings":
        if self.is_production and not self.public_url.startswith("https://"):
            raise ValueError("PUBLIC_URL must start with https:// in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def extension_origin(self) -> str:
        return f"chrome-extension://{self.extension_id}"

    @property
    def extension_redirect_url(self) -> str:
        return f"https://{self.extension_id}.chromiumapp.org/"

    @property
    def owners(self) -> set[str]:
        return {e.strip().lower() for e in self.owner_emails.split(",") if e.strip()}


def split_keys(value: SecretStr) -> list[str]:
    return [k.strip() for k in value.get_secret_value().split(",") if k.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
