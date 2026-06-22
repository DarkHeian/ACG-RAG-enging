"""Future entry point for importing or synchronizing Bangumi data locally."""

from acg_rag_engine.clients import BangumiClient
from acg_rag_engine.schemas.bangumi import SubjectSummary
from acg_rag_engine.services.subject_service import SubjectService
from acg_rag_engine.storage import SQLiteStore


class BangumiImporter:
    def __init__(self, client: BangumiClient | None = None, store: SQLiteStore | None = None) -> None:
        self.client = client or BangumiClient()
        self.store = store or SQLiteStore()

    async def import_subject(self, subject_id: int) -> SubjectSummary:
        """Fetch one subject through the standard service and persist its normalized summary."""
        return await SubjectService(client=self.client, store=self.store).get_subject(subject_id)
