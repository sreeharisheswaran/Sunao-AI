"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_PLACEHOLDERS = {
    "",
    "CHANGE_ME",
    "CHANGE_ME_TO_A_LONG_RANDOM_SECRET_AT_LEAST_32_CHARS",
    "dev-secret-change-in-production",
}


class Settings(BaseSettings):
    """Typed runtime settings with strict production safety checks."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    APP_NAME: str = "Sunao"
    APP_VERSION: str = "2.0.0"
    APP_TIMEZONE: str = "Asia/Kolkata"
    LOG_LEVEL: str = "INFO"
    DEBUG: bool = False

    # Security
    SECRET_KEY: str = "CHANGE_ME_TO_A_LONG_RANDOM_SECRET_AT_LEAST_32_CHARS"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database
    DATABASE_URL: str = "postgresql+psycopg://fieldvoice:fieldvoice_dev@localhost:5432/fieldvoice"

    # Speech-to-Text Provider ("auto" prefers Deepgram when configured, else OpenAI)
    STT_PROVIDER: Literal["auto", "deepgram", "openai"] = "auto"
    DEEPGRAM_API_KEY: str = ""
    DEEPGRAM_BASE_URL: str = "https://api.deepgram.com/v1/listen"
    DEEPGRAM_MODEL: str = "nova-3"

    # OpenAI (supports both STT fallback and structured report/follow-up LLM)
    OPENAI_API_KEY: str = ""
    OPENAI_TRANSCRIPTION_MODEL: str = "gpt-4o-transcribe"
    OPENAI_REPORT_MODEL: str = "gpt-4o-2024-08-06"
    OPENAI_FOLLOWUP_MODEL: str = "gpt-4o-2024-08-06"
    OPENAI_REQUEST_TIMEOUT_SECONDS: int = 90

    # Optional OpenAI-compatible LLM (Gemini, Groq, OpenRouter, Ollama, etc.)
    LLM_PROVIDER: Literal["auto", "openai", "compatible"] = "auto"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = ""

    # Audio storage & limits
    AUDIO_STORAGE_DIR: str = "./data/audio"
    MAX_AUDIO_FILE_MB: int = 25
    MAX_AUDIO_DURATION_SECONDS: int = 900
    DEFAULT_AUDIO_RETENTION_DAYS: int = 90
    DEFAULT_TRANSCRIPT_RETENTION_DAYS: int = 365

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    AI_RATE_LIMIT_PER_MINUTE: int = 15

    # UI helper flag (never enable in production)
    ENABLE_DEMO_SEED_HINTS: bool = False

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        return value.strip()

    @property
    def is_deepgram_configured(self) -> bool:
        key = (self.DEEPGRAM_API_KEY or "").strip()
        return bool(key) and not key.startswith("YOUR_")

    @property
    def is_openai_configured(self) -> bool:
        key = (self.OPENAI_API_KEY or "").strip()
        return bool(key) and not key.startswith("YOUR_")

    @property
    def is_compatible_llm_configured(self) -> bool:
        base = (self.LLM_BASE_URL or "").strip()
        key = (self.LLM_API_KEY or "").strip()
        if not base:
            return False
        # Allow keyless local Ollama endpoints, require non-placeholder key for remote endpoints
        is_local = "localhost" in base or "127.0.0.1" in base
        return is_local or (bool(key) and not key.startswith("YOUR_"))

    @property
    def active_stt_provider(self) -> str | None:
        if self.STT_PROVIDER == "deepgram":
            return "deepgram" if self.is_deepgram_configured else None
        if self.STT_PROVIDER == "openai":
            return "openai" if self.is_openai_configured else None
        if self.is_deepgram_configured:
            return "deepgram"
        if self.is_openai_configured:
            return "openai"
        return None

    @property
    def active_llm_provider(self) -> str | None:
        if self.LLM_PROVIDER == "compatible":
            return "compatible" if self.is_compatible_llm_configured else None
        if self.LLM_PROVIDER == "openai":
            return "openai" if self.is_openai_configured else None
        if self.is_openai_configured:
            return "openai"
        if self.is_compatible_llm_configured:
            return "compatible"
        return None

    @property
    def active_stt_model(self) -> str:
        if self.active_stt_provider == "deepgram":
            return self.DEEPGRAM_MODEL
        return self.OPENAI_TRANSCRIPTION_MODEL

    @property
    def active_llm_model(self) -> str:
        if self.active_llm_provider == "compatible" and self.LLM_MODEL.strip():
            return self.LLM_MODEL.strip()
        return self.OPENAI_REPORT_MODEL

    @property
    def is_stt_configured(self) -> bool:
        return self.active_stt_provider is not None

    @property
    def is_llm_configured(self) -> bool:
        return self.active_llm_provider is not None

    @property
    def is_ai_configured(self) -> bool:
        return self.is_stt_configured and self.is_llm_configured

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_audio_bytes(self) -> int:
        return self.MAX_AUDIO_FILE_MB * 1024 * 1024

    @property
    def audio_storage_path(self) -> Path:
        return Path(self.AUDIO_STORAGE_DIR).resolve()

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.lower().startswith("sqlite")

    def assert_production_safety(self) -> None:
        if self.APP_ENV == "production":
            if self.SECRET_KEY in _INSECURE_PLACEHOLDERS or len(self.SECRET_KEY) < 32:
                raise RuntimeError(
                    "Production startup refused: SECRET_KEY must be set to a random value "
                    "of at least 32 characters."
                )
            if self.DEBUG:
                raise RuntimeError("Production startup refused: DEBUG must be false.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
