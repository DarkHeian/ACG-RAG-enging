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


def test_moegirl_client_reads_exact_redirect_page() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api.php"
            assert request.url.params["titles"] == "千恋万花"
            assert request.url.params["redirects"] == "1"
            return httpx.Response(
                200,
                json={
                    "query": {
                        "redirects": [{"from": "千恋万花", "to": "千恋＊万花"}],
                        "pages": [
                            {
                                "pageid": 123,
                                "title": "千恋＊万花",
                                "fullurl": "https://zh.moegirl.org.cn/千恋＊万花",
                                "extract": "《千恋＊万花》是一个测试页面。",
                                "original": {"source": "https://storage.example/senren.jpg"},
                                "pageprops": {},
                            }
                        ],
                    }
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        moegirl = MoeGirlClient(client=client)
        page = await moegirl.get_page("千恋万花")
        assert page is not None
        assert page.page_id == 123
        assert page.title == "千恋＊万花"
        assert page.redirected_from == "千恋万花"
        assert page.extract == "《千恋＊万花》是一个测试页面。"
        assert page.image_url == "https://storage.example/senren.jpg"
        await client.aclose()

    asyncio.run(run())


def test_moegirl_client_searches_page_titles() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api.php"
            assert request.url.params["list"] == "search"
            assert request.url.params["srsearch"] == "Senren Banka Murasame"
            return httpx.Response(
                200,
                json={
                    "query": {
                        "search": [
                            {"title": "Only Character"},
                            {"title": "Verified Character"},
                        ]
                    }
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        moegirl = MoeGirlClient(client=client)
        assert await moegirl.search_pages("Senren Banka Murasame") == [
            "Only Character",
            "Verified Character",
        ]
        await client.aclose()

    asyncio.run(run())
