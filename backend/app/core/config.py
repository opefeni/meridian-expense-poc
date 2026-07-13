from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "1.4.0"
_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    app_name: str = "Meridian Expense POC"
    app_version: str = APP_VERSION
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./data/meridian.db"
    cors_origins: str = "http://localhost:5173"
    cors_allow_credentials: bool = False
    log_level: str = "INFO"
    upload_dir: str = "./data/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024
    receipt_retention_days: int = 30
    ocr_provider: str = "tesseract"
    ocr_timeout_seconds: int = 15
    ocr_max_attempts: int = 2
    netsuite_provider: str = "mock"
    netsuite_timeout_seconds: int = 5
    netsuite_max_attempts: int = 2

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
