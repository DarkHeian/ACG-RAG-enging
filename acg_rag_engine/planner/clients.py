"""OpenAI-compatible, stateless planner clients for MiMo and DeepSeek."""

import json
from pathlib import Path
from typing import Any

import httpx

from acg_rag_engine.config import Settings, get_settings

from .schemas import QueryPlan


PROMPT_PATH = Path(__file__).with_name("query_planner_prompt.md")


class PlannerConfigurationError(RuntimeError):
    """Raised before any network call when a planner provider is not configured."""


class OpenAICompatiblePlannerClient:
    """A provider-neutral client that only converts text into a validated QueryPlan."""

    def __init__(
        self,
        *,
        base_url: str | None,
        api_key: str | None,
        model: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self._client = client

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    async def create_plan(self, user_text: str) -> QueryPlan:
        """Request JSON only. No chat history or retrieved document is supplied."""
        if not self.is_configured:
            raise PlannerConfigurationError(f"Planner provider for {self.model} is not configured.")

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(base_url=self.base_url, timeout=httpx.Timeout(15.0))
        try:
            response = await client.post(
                "/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": PROMPT_PATH.read_text(encoding="utf-8")},
                        {"role": "user", "content": user_text},
                    ],
                },
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            content = payload["choices"][0]["message"]["content"]
            return QueryPlan.model_validate(json.loads(content))
        finally:
            if owns_client:
                await client.aclose()


class MimoPlannerClient(OpenAICompatiblePlannerClient):
    """MiMo `mimo-v2.5` planner adapter; endpoint details stay in environment config."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        config = settings or get_settings()
        super().__init__(
            base_url=config.mimo_base_url,
            api_key=config.mimo_api_key,
            model=config.mimo_model,
            client=client,
        )


class DeepSeekPlannerClient(OpenAICompatiblePlannerClient):
    """DeepSeek `deepseek-v4-flash` fallback planner adapter."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        config = settings or get_settings()
        super().__init__(
            base_url=config.deepseek_base_url,
            api_key=config.deepseek_api_key,
            model=config.deepseek_model,
            client=client,
        )
