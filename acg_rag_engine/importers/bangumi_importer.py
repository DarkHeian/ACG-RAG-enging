"""Future entry point for importing or synchronizing Bangumi data locally."""

from acg_rag_engine.clients import BangumiClient


class BangumiImporter:
    def __init__(self, client: BangumiClient | None = None) -> None:
        self.client = client or BangumiClient()

    async def import_subject(self, subject_id: int) -> None:
        """TODO: fetch a subject, normalize it, and persist it through storage."""
        raise NotImplementedError("Local Bangumi import is not implemented in the scaffold.")
