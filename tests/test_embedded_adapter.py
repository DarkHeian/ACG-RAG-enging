import asyncio

from acg_rag_engine.integrations import EmbeddedEngineAdapter
from acg_rag_engine.schemas import EvidencePacket


class FakeEngine:
    def __init__(self) -> None:
        self.calls = 0
        self.closed = False

    async def execute(self, request):
        self.calls += 1
        return EvidencePacket(request_id=request.request_id, status="not_found")

    async def aclose(self) -> None:
        self.closed = True


def test_embedded_adapter_lazy_loads_and_closes() -> None:
    created: list[FakeEngine] = []

    def factory() -> FakeEngine:
        engine = FakeEngine()
        created.append(engine)
        return engine

    async def run() -> None:
        adapter = EmbeddedEngineAdapter(engine_factory=factory)  # type: ignore[arg-type]
        assert created == []
        packet = await adapter.query("千恋万花", caller_id="qqbot", request_id="embedded-1")
        assert packet.request_id == "embedded-1"
        assert len(created) == 1
        await adapter.aclose()
        assert created[0].closed is True

    asyncio.run(run())


def test_embedded_adapter_exposes_preference_approval_flow() -> None:
    class PreferenceEngine(FakeEngine):
        def __init__(self) -> None:
            super().__init__()
            self.preference_service = PreferenceService()

    class PreferenceService:
        def create_pending_preference(self, alias_text, selected_candidate, requested_by):
            self.pending_args = (alias_text, selected_candidate, requested_by)
            return Pending()

        def approve_pending_preference(self, pending_id, approved_by_owner):
            self.approve_args = (pending_id, approved_by_owner)
            return Preference()

    class Pending:
        def model_dump(self, **kwargs):
            return {"pending_id": "pending-1"}

    class Preference:
        def model_dump(self, **kwargs):
            return {"alias_text": "诺瓦"}

    async def run() -> None:
        adapter = EmbeddedEngineAdapter(engine_factory=PreferenceEngine)  # type: ignore[arg-type]

        pending = await adapter.create_pending_preference(
            "诺瓦",
            {"entity_kind": "character", "source_name": "bangumi", "source_id": 1001},
            requested_by="group-user",
        )
        preference = await adapter.approve_pending_preference("pending-1", approved_by_owner="owner")

        assert pending == {"pending_id": "pending-1"}
        assert preference == {"alias_text": "诺瓦"}

    asyncio.run(run())
