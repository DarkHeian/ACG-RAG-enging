import asyncio

import httpx

from acg_rag_engine.clients.mimo_web_search import MimoWebSearchClient
from acg_rag_engine.config import Settings


def test_mimo_web_search_extracts_title_candidates_from_citations() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"canonical_name":"蜜雪冰城","candidates":["蜜雪冰城"]}',
                                "annotations": [
                                    {
                                        "type": "url_citation",
                                        "title": "【ライムライト・レモネードジャム | Limelight lemonade Jam】陽見恵凪",
                                        "url": "https://example.test/model",
                                    }
                                ],
                            }
                        }
                    ]
                },
            )

        settings = Settings()
        settings.mimo_base_url = "https://mimo.example"
        settings.mimo_api_key = "test-key"
        settings.mimo_model = "mimo-test"
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=settings.mimo_base_url)
        resolver = MimoWebSearchClient(settings=settings, client=client)

        resolution = await resolver.resolve_name("蜜雪冰城 指的是哪部Galgame？", original_name="蜜雪冰城")

        assert resolution.canonical_name == "ライムライト・レモネードジャム"
        assert "Limelight lemonade Jam" in resolution.candidates
        await client.aclose()

    asyncio.run(run())
