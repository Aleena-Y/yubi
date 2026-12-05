"""Configuration management and structured logging."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_bool(name: str, default: str = "true") -> bool:
    return os.getenv(name, default).lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables.

    Every field uses a ``default_factory`` so the environment is read when a
    ``Settings`` instance is created (not at import time), which keeps tests
    and containers isolated.
    """

    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg2://yubi:yubi_secret@localhost:5432/yubi_bond_engine",
        )
    )
    use_sqlite_fallback: bool = field(default_factory=lambda: _env_bool("USE_SQLITE_FALLBACK"))
    sqlite_path: Path = field(
        default_factory=lambda: Path(os.getenv("SQLITE_PATH", "data/processed/bond_engine.db"))
    )
    raw_data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("RAW_DATA_DIR", "data/raw"))
    )
    processed_data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("PROCESSED_DATA_DIR", "data/processed"))
    )
    synthetic_data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("SYNTHETIC_DATA_DIR", "data/synthetic"))
    )
    reference_data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("REFERENCE_DATA_DIR", "data/reference"))
    )
    max_batch_size: int = field(default_factory=lambda: int(os.getenv("MAX_BATCH_SIZE", "10000")))
    api_host: str = field(default_factory=lambda: os.getenv("API_HOST", "0.0.0.0"))
    api_port: int = field(default_factory=lambda: int(os.getenv("API_PORT", "8000")))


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
