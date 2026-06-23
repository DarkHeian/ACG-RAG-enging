import asyncio

from acg_rag_engine.core import RequestDeduplicator


def test_same_request_id_runs_operation_once() -> None:
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        return "done"

    async def run() -> None:
        deduplicator = RequestDeduplicator()
        first, second = await asyncio.gather(
            deduplicator.run("same-id", operation), deduplicator.run("same-id", operation)
        )
        assert (first, second) == ("done", "done")
        assert calls == 1

    asyncio.run(run())
