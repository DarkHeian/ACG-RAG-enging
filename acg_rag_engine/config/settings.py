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
    moegirl_api_url: str
    database_url: str
    log_level: str
    mimo_base_url: str | None
    mimo_api_key: str | None
    mimo_model: str
    deepseek_base_url: str | None
    deepseek_api_key: str | None
    deepseek_model: str
    planner_max_retries: int
    mimo_web_max_keyword: int
    mimo_web_result_limit: int
    query_rate_limit_per_minute: int
    environment: str
    acg_engine_api_key: str | None
    acg_token_signing_secret: str | None
    debug_trace_enabled: bool
    debug_trace_path: str
    image_cache_dir: str
    image_cache_ttl_hours: int
    image_cleanup_interval_hours: int

    def __init__(self) -> None:
        self.bangumi_access_token = os.getenv("BANGUMI_ACCESS_TOKEN") or None
        self.bangumi_base_url = os.getenv("BANGUMI_BASE_URL", "https://api.bgm.tv/v0").rstrip("/")
        self.moegirl_api_url = os.getenv("MOEGIRL_API_URL", "https://zh.moegirl.org.cn/api.php")
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./data/acg_rag_engine.db")
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()
        self.mimo_base_url = (os.getenv("MIMO_BASE_URL") or "").rstrip("/") or None
        self.mimo_api_key = os.getenv("MIMO_API_KEY") or None
        self.mimo_model = os.getenv("MIMO_MODEL", "mimo-v2.5")
        self.deepseek_base_url = (os.getenv("DEEPSEEK_BASE_URL") or "").rstrip("/") or None
        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY") or None
        self.deepseek_model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
        self.planner_max_retries = max(0, int(os.getenv("PLANNER_MAX_RETRIES", "2")))
        self.mimo_web_max_keyword = max(1, int(os.getenv("MIMO_WEB_MAX_KEYWORD", "4")))
        self.mimo_web_result_limit = max(1, int(os.getenv("MIMO_WEB_RESULT_LIMIT", "3")))
        self.query_rate_limit_per_minute = max(1, int(os.getenv("QUERY_RATE_LIMIT_PER_MINUTE", "30")))
        self.environment = os.getenv("ENVIRONMENT", "development").lower()
        self.acg_engine_api_key = os.getenv("ACG_ENGINE_API_KEY") or None
        self.acg_token_signing_secret = os.getenv("ACG_TOKEN_SIGNING_SECRET") or None
        self.debug_trace_enabled = os.getenv("DEBUG_TRACE_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
        self.debug_trace_path = os.getenv("DEBUG_TRACE_PATH", r"D:\Codex\outputs\acg-rag-engine\debug_traces.jsonl")
        # Image cache locations are intentionally constrained to this project.
        self.image_cache_dir = os.getenv("IMAGE_CACHE_DIR", "./data/images")
        self.image_cache_ttl_hours = max(1, int(os.getenv("IMAGE_CACHE_TTL_HOURS", "24")))
        self.image_cleanup_interval_hours = max(1, int(os.getenv("IMAGE_CLEANUP_INTERVAL_HOURS", "24")))

    @property
    def engine_auth_required(self) -> bool:
        return self.environment not in {"development", "dev", "test"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
