"""SQLite boundary reserved for a future local cache and knowledge store."""

from acg_rag_engine.config import get_settings


class SQLiteStore:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or get_settings().database_url

    def initialize(self) -> None:
        """TODO: create cache, alias, document, and retrieval tables."""
        raise NotImplementedError("SQLite storage is intentionally not implemented yet.")
