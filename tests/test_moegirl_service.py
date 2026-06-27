import asyncio

from acg_rag_engine.clients import MoeGirlPage
from acg_rag_engine.schemas import ImageAsset
from acg_rag_engine.services.moegirl_service import MoeGirlService


class FakeImageCache:
    async def ensure(self, asset_id: str, source_url: str) -> ImageAsset:
        return ImageAsset(asset_id=asset_id, url=f"/images/{asset_id}", source_url=source_url)


def test_moegirl_character_lookup_requires_work_name() -> None:
    class Client:
        async def get_page(self, title: str) -> MoeGirlPage | None:
            raise AssertionError("Moegirl character image lookup must not run without a work name")

        async def search_pages(self, keyword: str, limit: int = 5) -> list[str]:
            raise AssertionError("Moegirl character search must not run without a work name")

    async def run() -> None:
        service = MoeGirlService(client=Client(), image_cache=FakeImageCache())  # type: ignore[arg-type]
        result = await service.search_characters("Murasame")

        assert result.items == []

    asyncio.run(run())


def test_moegirl_character_exact_page_gets_verified_image_metadata() -> None:
    class Client:
        async def get_page(self, title: str) -> MoeGirlPage | None:
            if title != "Senren Banka/Murasame":
                return None
            return MoeGirlPage(
                page_id=42,
                title="Senren Banka/Murasame",
                extract="Murasame is a character from Senren Banka.",
                image_url="https://images.example/murasame.png",
            )

        async def search_pages(self, keyword: str, limit: int = 5) -> list[str]:
            return []

    async def run() -> None:
        service = MoeGirlService(client=Client(), image_cache=FakeImageCache())  # type: ignore[arg-type]
        result = await service.search_characters("Murasame", work_name="Senren Banka")

        assert len(result.items) == 1
        image = result.items[0].image
        assert image is not None
        assert image.url == "/images/moegirl-character-page-42"
        assert image.confidence == 0.86
        assert image.reason == "moegirl_character_verified_exact_page"

    asyncio.run(run())


def test_moegirl_character_search_result_must_contain_work_and_character() -> None:
    class Client:
        async def get_page(self, title: str) -> MoeGirlPage | None:
            if title == "Only Character":
                return MoeGirlPage(
                    page_id=1,
                    title="Only Character",
                    extract="Murasame appears here, but the work name is absent.",
                    image_url="https://images.example/wrong.png",
                )
            if title == "Verified Character":
                return MoeGirlPage(
                    page_id=2,
                    title="Verified Character",
                    extract="Murasame is a character from Senren Banka.",
                    image_url="https://images.example/right.png",
                )
            return None

        async def search_pages(self, keyword: str, limit: int = 5) -> list[str]:
            return ["Only Character", "Verified Character"]

    async def run() -> None:
        service = MoeGirlService(client=Client(), image_cache=FakeImageCache())  # type: ignore[arg-type]
        result = await service.search_characters("Murasame", work_name="Senren Banka")

        assert len(result.items) == 1
        assert result.items[0].id == 2
        assert result.items[0].image is not None
        assert result.items[0].image.confidence == 0.74
        assert result.items[0].image.reason == "moegirl_character_verified_search"

    asyncio.run(run())
