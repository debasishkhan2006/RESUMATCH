"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "RESUMATCH"
APP_DIR = Path(__file__).resolve().parent
PROMPTS_DIR = APP_DIR / "prompts"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=APP_DIR.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = APP_NAME
    app_env: str = "development"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    ocr_enabled: bool = True
    ocr_model: str = ""
    ocr_max_pages: int = 10
    ocr_max_images: int = 6
    ocr_min_chars: int = 150

    max_upload_mb: int = 5
    max_pdf_pages: int = 15
    max_text_chars: int = 30_000
    max_request_bytes: int = 11 * 1024 * 1024  # ~11 MB guard for multipart uploads

    allowed_origins: str = "http://localhost:5500,http://127.0.0.1:5500"
    allowed_origin_regex: str = ""

    rate_limit_per_minute: int = 5
    rate_limit_per_day_per_ip: int = 30
    daily_analysis_cap: int = 300

    llm_timeout_seconds: int = 45
    ocr_timeout_seconds: int = 60
    max_concurrent_analyses: int = 2

    # Deterministic generation settings for maximum output stability across repeated runs.
    llm_temperature: float = 0.0
    llm_top_k: int = 1
    llm_seed: int = 42

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def effective_ocr_model(self) -> str:
        return self.ocr_model.strip() or self.gemini_model.strip()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        # Never allow wildcard origin.
        return [o for o in origins if o != "*"]

    @property
    def cors_origin_regex(self) -> str | None:
        regex = self.allowed_origin_regex.strip()
        return regex or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
