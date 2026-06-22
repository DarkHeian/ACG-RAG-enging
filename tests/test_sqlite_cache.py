import asyncio

from acg_rag_engine.services import CharacterService, SubjectService
from acg_rag_engine.storage import SQLiteStore


class FakeBangumiClient:
    def __init__(self) -> None:
        self.subject_calls = 0
        self.character_calls = 0

    async def get_subject(self, subject_id: int) -> dict:
        self.subject_calls += 1
        return {
            "id": subject_id,
            "name": "Senren * Banka",
            "name_cn": "千恋＊万花",
            "summary": "A test subject",
            "type": 4,
            "rating": {"score": 8.7, "rank": 100},
            "tags": [{"name": "galgame"}],
        }

    async def get_character(self, character_id: int) -> dict:
        self.character_calls += 1
        return {
            "id": character_id,
            "name": "Murasame",
            "name_cn": "丛雨",
            "summary": "A test character",
            "type": 1,
            "tags": [{"name": "main character"}],
        }


def test_subject_service_uses_sqlite_cache(tmp_path) -> None:
    async def run() -> None:
        client = FakeBangumiClient()
        store = SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}")
        service = SubjectService(client=client, store=store)

        first = await service.get_subject(1)
        second = await service.get_subject(1)

        assert client.subject_calls == 1
        assert second == first
        assert second.type == 4
        assert second.tags == ["galgame"]

    asyncio.run(run())


def test_character_service_uses_sqlite_cache(tmp_path) -> None:
    async def run() -> None:
        client = FakeBangumiClient()
        store = SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}")
        service = CharacterService(client=client, store=store)

        first = await service.get_character(2)
        second = await service.get_character(2)

        assert client.character_calls == 1
        assert second == first
        assert second.type == 1
        assert second.tags == ["main character"]

    asyncio.run(run())
