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
