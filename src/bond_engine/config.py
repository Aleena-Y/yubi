"""Configuration management and structured logging."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://yubi:yubi_secret@localhost:5432/yubi_bond_engine",
    )
    use_sqlite_fallback: bool = os.getenv("USE_SQLITE_FALLBACK", "true").lower() in {
        "1",
        "true",
        "yes",
    }
    sqlite_path: Path = Path(os.getenv("SQLITE_PATH", "data/processed/bond_engine.db"))
    raw_data_dir: Path = Path(os.getenv("RAW_DATA_DIR", "data/raw"))
    processed_data_dir: Path = Path(os.getenv("PROCESSED_DATA_DIR", "data/processed"))
    synthetic_data_dir: Path = Path(os.getenv("SYNTHETIC_DATA_DIR", "data/synthetic"))
    reference_data_dir: Path = Path(os.getenv("REFERENCE_DATA_DIR", "data/reference"))
    max_batch_size: int = int(os.getenv("MAX_BATCH_SIZE", "10000"))
    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))


def get_settings() -> Settings:
    return Settings()


def configure_logging(level: str | None = None) -> logging.Logger:
    settings = get_settings()
    log_level = getattr(logging, (level or settings.log_level).upper(), logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    return logging.getLogger("bond_engine")
