from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    default_ui_locale: str = "vi"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    api_allowed_hosts: str = "127.0.0.1,localhost,testserver"
    app_launch_token: str = ""

    database_url: str = (
        "postgresql+psycopg://cvt_user:change_me_local_only@127.0.0.1:5432/chinese_video_translator"
    )
    redis_url: str = "redis://127.0.0.1:6379/0"
    execution_backend: str = "celery_redis"
    celery_broker_url: str = "redis://127.0.0.1:6379/0"
    celery_result_backend: str = "redis://127.0.0.1:6379/1"

    data_root_dir: Path = Field(default_factory=lambda: Path("C:/CVTData"))
    allowed_import_roots: str = ""
    model_cache_dir: Path = Field(default_factory=lambda: Path("C:/CVTData/models"))
    offline_mode: bool = False
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    min_free_disk_mb: int = 4096

    gpu_concurrency_limit: int = 1
    asr_device: str = "auto"
    asr_model_default: str = "medium"
    asr_compute_type: str = "int8_float16"
    ocr_device: str = "auto"
    translation_provider_default: str = "gemini"

    # Backend-only keys (never returned to frontend)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.3-70b-versatile"

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    local_translation_base_url: str = ""
    local_translation_model: str = "qwen2.5:7b"

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [item.strip().lower() for item in self.api_allowed_hosts.split(",") if item.strip()]

    @property
    def allowed_import_roots_list(self) -> list[Path]:
        raw = [item.strip() for item in self.allowed_import_roots.split(";") if item.strip()]
        return [Path(p).resolve() for p in raw]


_RUNTIME_TOKEN: str | None = None


def resolve_launch_token(settings: Settings) -> str:
    """Return configured token or generate and persist a per-launch random token."""
    global _RUNTIME_TOKEN
    if settings.app_launch_token:
        return settings.app_launch_token
    if _RUNTIME_TOKEN is None:
        _RUNTIME_TOKEN = secrets.token_hex(32)
        runtime_dir = settings.data_root_dir / ".runtime"
        try:
            runtime_dir.mkdir(parents=True, exist_ok=True)
            (runtime_dir / "api_token").write_text(_RUNTIME_TOKEN, encoding="utf-8")
        except OSError:
            # In restricted test environments DATA_ROOT_DIR might not be writable.
            pass
    return _RUNTIME_TOKEN


def reset_runtime_token() -> None:
    global _RUNTIME_TOKEN
    _RUNTIME_TOKEN = None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
