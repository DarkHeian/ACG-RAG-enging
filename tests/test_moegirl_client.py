import asyncio

import httpx

from acg_rag_engine.clients import MoeGirlClient


def test_moegirl_client_reads_page_lead_image() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api.php"
            assert request.url.params["titles"] == "白井黑子"
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "9769": {
                                "title": "白井黑子",
                                "original": {"source": "https://storage.example/kuroko.jpg"},
                            }
                        }
                    }
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        moegirl = MoeGirlClient(client=client)
        assert await moegirl.get_lead_image("白井黑子") == "https://storage.example/kuroko.jpg"
        await client.aclose()

    asyncio.run(run())
