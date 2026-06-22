"""Centralized runtime configuration loaded from a local .env file."""

from functools import lru_cache
from pathlib import Path
import os

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


class Settings:
    """Small dependency-free settings object; extend it as integrations grow."""

    bangumi_access_token: str | None
    bangumi_base_url: str
    database_url: str
    log_level: str

    def __init__(self) -> None:
        self.bangumi_access_token = os.getenv("BANGUMI_ACCESS_TOKEN") or None
        self.bangumi_base_url = os.getenv("BANGUMI_BASE_URL", "https://api.bgm.tv/v0").rstrip("/")
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./data/acg_rag_engine.db")
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()


@lru_cache
def get_settings() -> Settings:
    return Settings()
