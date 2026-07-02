"""A small SQLite cache boundary for normalized Bangumi summaries."""

from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Any

from acg_rag_engine.config import get_settings
from acg_rag_engine.schemas.bangumi import CharacterSummary, ImageAsset, SourceMeta, SubjectSummary
from acg_rag_engine.schemas.preference import NamePreference, PendingNamePreference


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class SQLiteStore:
    """Persist cacheable application models without exposing SQLite to services."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or get_settings().database_url
        self._initialized = False
        self._memory_connection: sqlite3.Connection | None = None

    @property
    def database_path(self) -> str:
        """Resolve the intentionally small subset of SQLite URLs used by this project."""
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            raise ValueError("Only sqlite:/// database URLs are supported at this stage.")
        raw_path = self.database_url.removeprefix(prefix)
        if raw_path == ":memory:":
            return raw_path
        path = Path(raw_path)
        return str(path if path.is_absolute() else PROJECT_ROOT / path)

    def _connect(self) -> sqlite3.Connection:
        path = self.database_path
        if path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(path, check_same_thread=False)
                self._memory_connection.row_factory = sqlite3.Row
            return self._memory_connection
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        """Create only the cache tables needed by the first local-data milestone."""
        if self._initialized:
            return
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    name_cn TEXT,
                    summary TEXT,
                    subject_type_json TEXT,
                    score REAL,
                    rank INTEGER,
                    tags_json TEXT NOT NULL,
                    image_json TEXT,
                    source_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS characters (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    name_cn TEXT,
                    summary TEXT,
                    character_type_json TEXT,
                    tags_json TEXT NOT NULL,
                    image_json TEXT,
                    source_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS name_preferences (
                    normalized_alias TEXT NOT NULL,
                    entity_kind TEXT NOT NULL,
                    alias_text TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    canonical_name TEXT NOT NULL,
                    display_name TEXT,
                    work_title TEXT,
                    approved_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (normalized_alias, entity_kind)
                );

                CREATE TABLE IF NOT EXISTS pending_name_preferences (
                    pending_id TEXT PRIMARY KEY,
                    alias_text TEXT NOT NULL,
                    normalized_alias TEXT NOT NULL,
                    entity_kind TEXT NOT NULL,
                    selected_candidate_json TEXT NOT NULL,
                    requested_by TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self._ensure_column(connection, "subjects", "image_json", "TEXT")
            self._ensure_column(connection, "characters", "image_json", "TEXT")
        self._initialized = True

    @staticmethod
    def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def get_subject(self, subject_id: int) -> SubjectSummary | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
        return self._subject_from_row(row) if row else None

    def save_subject(self, subject: SubjectSummary) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO subjects (id, name, name_cn, summary, subject_type_json, score, rank, tags_json, image_json, source_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    name_cn = excluded.name_cn,
                    summary = excluded.summary,
                    subject_type_json = excluded.subject_type_json,
                    score = excluded.score,
                    rank = excluded.rank,
                    tags_json = excluded.tags_json,
                    image_json = excluded.image_json,
                    source_json = excluded.source_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    subject.id,
                    subject.name,
                    subject.name_cn,
                    subject.summary,
                    json.dumps(subject.type),
                    subject.score,
                    subject.rank,
                    json.dumps(subject.tags, ensure_ascii=False),
                    json.dumps(subject.image.model_dump(), ensure_ascii=False) if subject.image else None,
                    json.dumps(subject.source.model_dump(), ensure_ascii=False),
                ),
            )

    def get_character(self, character_id: int) -> CharacterSummary | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM characters WHERE id = ?", (character_id,)).fetchone()
        return self._character_from_row(row) if row else None

    def save_character(self, character: CharacterSummary) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO characters (id, name, name_cn, summary, character_type_json, tags_json, image_json, source_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    name_cn = excluded.name_cn,
                    summary = excluded.summary,
                    character_type_json = excluded.character_type_json,
                    tags_json = excluded.tags_json,
                    image_json = excluded.image_json,
                    source_json = excluded.source_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    character.id,
                    character.name,
                    character.name_cn,
                    character.summary,
                    json.dumps(character.type),
                    json.dumps(character.tags, ensure_ascii=False),
                    json.dumps(character.image.model_dump(), ensure_ascii=False) if character.image else None,
                    json.dumps(character.source.model_dump(), ensure_ascii=False),
                ),
            )

    def get_name_preference(self, normalized_alias: str, entity_kind: str) -> NamePreference | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM name_preferences
                WHERE normalized_alias = ? AND entity_kind = ?
                """,
                (normalized_alias, entity_kind),
            ).fetchone()
        return self._name_preference_from_row(row) if row else None

    def save_name_preference(self, preference: NamePreference) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO name_preferences (
                    normalized_alias, entity_kind, alias_text, source_name, source_id,
                    canonical_name, display_name, work_title, approved_by, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(normalized_alias, entity_kind) DO UPDATE SET
                    alias_text = excluded.alias_text,
                    source_name = excluded.source_name,
                    source_id = excluded.source_id,
                    canonical_name = excluded.canonical_name,
                    display_name = excluded.display_name,
                    work_title = excluded.work_title,
                    approved_by = excluded.approved_by,
                    updated_at = excluded.updated_at
                """,
                (
                    preference.normalized_alias,
                    preference.entity_kind,
                    preference.alias_text,
                    preference.source_name,
                    preference.source_id,
                    preference.canonical_name,
                    preference.display_name,
                    preference.work_title,
                    preference.approved_by,
                    preference.created_at.isoformat(),
                    preference.updated_at.isoformat(),
                ),
            )

    def get_pending_name_preference(self, pending_id: str) -> PendingNamePreference | None:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM pending_name_preferences WHERE pending_id = ?",
                (pending_id,),
            ).fetchone()
        return self._pending_name_preference_from_row(row) if row else None

    def save_pending_name_preference(self, pending: PendingNamePreference) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO pending_name_preferences (
                    pending_id, alias_text, normalized_alias, entity_kind,
                    selected_candidate_json, requested_by, expires_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pending_id) DO UPDATE SET
                    alias_text = excluded.alias_text,
                    normalized_alias = excluded.normalized_alias,
                    entity_kind = excluded.entity_kind,
                    selected_candidate_json = excluded.selected_candidate_json,
                    requested_by = excluded.requested_by,
                    expires_at = excluded.expires_at
                """,
                (
                    pending.pending_id,
                    pending.alias_text,
                    pending.normalized_alias,
                    pending.entity_kind,
                    json.dumps(pending.selected_candidate, ensure_ascii=False),
                    pending.requested_by,
                    pending.expires_at.isoformat(),
                    pending.created_at.isoformat(),
                ),
            )

    @staticmethod
    def _subject_from_row(row: sqlite3.Row) -> SubjectSummary:
        return SubjectSummary(
            id=row["id"],
            name=row["name"],
            name_cn=row["name_cn"],
            summary=row["summary"],
            type=json.loads(row["subject_type_json"]),
            score=row["score"],
            rank=row["rank"],
            tags=json.loads(row["tags_json"]),
            image=ImageAsset.model_validate(json.loads(row["image_json"])) if row["image_json"] else None,
            source=SourceMeta.model_validate(json.loads(row["source_json"])),
        )

    @staticmethod
    def _character_from_row(row: sqlite3.Row) -> CharacterSummary:
        return CharacterSummary(
            id=row["id"],
            name=row["name"],
            name_cn=row["name_cn"],
            summary=row["summary"],
            type=json.loads(row["character_type_json"]),
            tags=json.loads(row["tags_json"]),
            image=ImageAsset.model_validate(json.loads(row["image_json"])) if row["image_json"] else None,
            source=SourceMeta.model_validate(json.loads(row["source_json"])),
        )

    @staticmethod
    def _name_preference_from_row(row: sqlite3.Row) -> NamePreference:
        return NamePreference(
            alias_text=row["alias_text"],
            normalized_alias=row["normalized_alias"],
            entity_kind=row["entity_kind"],
            source_name=row["source_name"],
            source_id=row["source_id"],
            canonical_name=row["canonical_name"],
            display_name=row["display_name"],
            work_title=row["work_title"],
            approved_by=row["approved_by"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    @staticmethod
    def _pending_name_preference_from_row(row: sqlite3.Row) -> PendingNamePreference:
        return PendingNamePreference(
            pending_id=row["pending_id"],
            alias_text=row["alias_text"],
            normalized_alias=row["normalized_alias"],
            entity_kind=row["entity_kind"],
            selected_candidate=json.loads(row["selected_candidate_json"]),
            requested_by=row["requested_by"],
            expires_at=datetime.fromisoformat(row["expires_at"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )
