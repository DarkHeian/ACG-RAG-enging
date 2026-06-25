import asyncio
import sqlite3

from acg_rag_engine.services import CharacterService, SubjectService
from acg_rag_engine.schemas import ImageAsset, SourceMeta, SubjectSummary
from acg_rag_engine.storage import SQLiteStore


class FakeMoeGirlClient:
    async def get_lead_image(self, title: str) -> str | None:
        return None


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


def test_subject_search_can_skip_sqlite_cache_for_verification(tmp_path) -> None:
    async def run() -> None:
        class SearchClient(FakeBangumiClient):
            async def search_subjects(self, keyword: str, type: int | None = None, limit: int = 10) -> dict:
                return {
                    "data": [
                        {
                            "id": 613476,
                            "name": "手搖飲店模擬器",
                            "name_cn": "奶茶店模拟器",
                            "summary": "verification-only result",
                            "type": 4,
                            "rating": {},
                            "tags": [],
                        }
                    ],
                    "total": 1,
                }

        store = SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}")
        service = SubjectService(client=SearchClient(), store=store)

        result = await service.search_subjects("奶茶店模拟器", limit=3, save_results=False)

        assert result.items[0].id == 613476
        store.initialize()
        with sqlite3.connect(store.database_path) as connection:
            row = connection.execute("SELECT id FROM subjects WHERE id = ?", (613476,)).fetchone()
        assert row is None

    asyncio.run(run())


def test_character_service_uses_sqlite_cache(tmp_path) -> None:
    async def run() -> None:
        client = FakeBangumiClient()
        store = SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}")
        service = CharacterService(client=client, store=store, moegirl_client=FakeMoeGirlClient())  # type: ignore[arg-type]

        first = await service.get_character(2)
        second = await service.get_character(2)

        assert client.character_calls == 1
        assert second == first
        assert second.type == 1
        assert second.tags == ["main character"]

    asyncio.run(run())


def test_sqlite_persists_local_image_reference(tmp_path) -> None:
    store = SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}")
    store.save_subject(
        SubjectSummary(
            id=7,
            name="Test subject",
            source=SourceMeta(source_id=7),
            image=ImageAsset(
                asset_id="bangumi-subject-7",
                url="/images/bangumi-subject-7",
                source_url="https://images.example/subject.jpg",
            ),
        )
    )

    cached = store.get_subject(7)
    assert cached is not None
    assert cached.image is not None
    assert cached.image.url == "/images/bangumi-subject-7"


def test_character_service_uses_moegirl_when_bangumi_has_no_image(tmp_path) -> None:
    class FallbackMoeGirlClient:
        async def get_lead_image(self, title: str) -> str | None:
            assert title == "丛雨"
            return "https://images.example/moegirl.png"

    class FakeImageCache:
        async def ensure(self, asset_id: str, source_url: str) -> ImageAsset:
            return ImageAsset(asset_id=asset_id, url=f"/images/{asset_id}", source_url=source_url)

    async def run() -> None:
        client = FakeBangumiClient()
        service = CharacterService(
            client=client,
            store=SQLiteStore(f"sqlite:///{tmp_path / 'cache.db'}"),
            image_cache=FakeImageCache(),  # type: ignore[arg-type]
            moegirl_client=FallbackMoeGirlClient(),  # type: ignore[arg-type]
        )
        character = await service.get_character(2)

        assert character.image is not None
        assert character.image.asset_id == "moegirl-character-2"
        assert character.image.source_url == "https://images.example/moegirl.png"

    asyncio.run(run())
