"""Application configuration using Pydantic BaseSettings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_project_root() -> Path:
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "InfraAudit AI"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    PROJECT_ROOT: Path = Field(default_factory=_default_project_root)
    DATABASE_PATH: Path | None = None

    # Local Ollama settings
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_CONTEXT_LENGTH: int = 4096
    OLLAMA_REQUEST_TIMEOUT: float = 60.0
    MAX_CONCURRENT_LLM_CALLS: int = 1

    # Upload & extraction limits
    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_PDF_PAGES: int = 2000
    ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
        {".pdf", ".xlsx", ".csv", ".png", ".jpg", ".jpeg", ".tiff"}
    )

    # Privacy / local-first enforcement
    DISABLE_EXTERNAL_TELEMETRY: bool = True

    @property
    def data_dir(self) -> Path:
        return self.PROJECT_ROOT / "data"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def cache_dir(self) -> Path:
        return self.PROJECT_ROOT / "cache"

    @property
    def outputs_dir(self) -> Path:
        return self.PROJECT_ROOT / "outputs"

    @property
    def logs_dir(self) -> Path:
        return self.PROJECT_ROOT / "logs"

    @property
    def resolved_database_path(self) -> Path:
        if self.DATABASE_PATH is not None:
            p = Path(self.DATABASE_PATH)
            return p if p.is_absolute() else self.PROJECT_ROOT / p
        return self.processed_dir / "infraaudit.db"

    @property
    def async_database_url(self) -> str:
        return f"sqlite+aiosqlite:///{self.resolved_database_path}"

    @property
    def sync_database_url(self) -> str:
        return f"sqlite:///{self.resolved_database_path}"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    def ensure_directories(self) -> None:
        for directory in (
            self.uploads_dir,
            self.processed_dir,
            self.cache_dir,
            self.outputs_dir,
            self.logs_dir,
            self.resolved_database_path.parent,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
