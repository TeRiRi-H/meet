from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "penggemian"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    domain: str = "localhost"
    app_secret_key: str = "dev-insecure-secret-key-change-in-production-32bytes"
    admin_token: str = "dev-admin-token-change-in-production"
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    default_cities: str = "beijing,shanghai"
    map_provider_mode: Literal["mock", "amap"] = "mock"
    amap_api_key: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = 12.0
    log_level: str = "INFO"
    allow_insecure_cookies: bool = True
    enable_cleanup_scheduler: bool = True

    @property
    def default_city_list(self) -> list[str]:
        return [item.strip().lower() for item in self.default_cities.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
