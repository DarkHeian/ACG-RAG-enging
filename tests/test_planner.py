import asyncio
import json

import httpx
import pytest

from acg_rag_engine.planner.clients import OpenAICompatiblePlannerClient, PlannerConfigurationError


@pytest.mark.parametrize("tool", ["lookup_subject_dossier", "resolve_acg_name"])
def test_openai_compatible_planner_parses_only_allowed_actions(tool: str) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "test-planner"
        assert len(body["messages"]) == 2
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"is_acg_query": True, "actions": [{"tool": tool, "arguments": {}}]})}}]},
        )

    async def run() -> None:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://planner.example")
        planner = OpenAICompatiblePlannerClient(
            base_url="https://planner.example", api_key="test-key", model="test-planner", client=client
        )
        plan = await planner.create_plan("帮我查千恋万花", ["lookup_subject_dossier"])
        assert plan.actions[0].tool == tool
        await client.aclose()

    asyncio.run(run())


def test_unconfigured_planner_never_makes_a_request() -> None:
    planner = OpenAICompatiblePlannerClient(base_url=None, api_key=None, model="test")

    async def run() -> None:
        with pytest.raises(PlannerConfigurationError):
            await planner.create_plan("test", ["lookup_subject_dossier"])

    asyncio.run(run())
