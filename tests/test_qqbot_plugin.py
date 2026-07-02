from acg_rag_engine.plugins.qqbot import (
    ACGRagPluginClient,
    ACGRagQQBotPlugin,
    PluginContext,
    ToolCall,
    _sanitize_packet,
    format_packet_for_plugin,
)


def test_manifest_declares_acg_lookup_capability() -> None:
    plugin = ACGRagQQBotPlugin(client=object())

    manifest = plugin.manifest()
    capability = manifest.capabilities[0]

    assert manifest.plugin_id == "acg_rag"
    assert manifest.protocol_version == "1.0"
    assert capability.task_id == "acg_lookup"
    assert capability.target_topic == "acg_knowledge_lookup"
    assert capability.input_mode == "custom_schema"
    assert capability.output_contract == "lookup_text_v1"
    assert capability.input_schema["required"] == ["query"]
    assert "Galgame" in capability.prompt_rule
    assert "Pixiv" in capability.prompt_rule
    assert "soutubot" in capability.prompt_rule


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bool, str | None]] = []

    def query(
        self,
        raw_query: str,
        force_refresh: bool = False,
        clarification_token: str | None = None,
    ) -> dict:
        self.calls.append((raw_query, force_refresh, clarification_token))
        return {
            "status": "ok",
            "evidence": [{"title": "千恋万花"}],
            "warnings": [],
            "secret": "drop",
        }

    def resolve_evidence_images(self, packet: dict) -> list[str]:
        return ["D:/Codex/projects/acg-rag-engine/data/images/cover.jpg"]


def test_handle_tool_call_returns_sanitized_plugin_result() -> None:
    client = FakeClient()
    plugin = ACGRagQQBotPlugin(client=client)

    result = plugin.handle_tool_call(
        PluginContext(message_text="千恋万花评分"),
        ToolCall("acg_lookup", {"query": "千恋万花评分", "force_refresh": True}),
    )

    assert client.calls == [("千恋万花评分", True, None)]
    assert '"status":"ok"' in result.lookup_text
    assert "千恋万花" in result.lookup_text
    assert "secret" not in result.lookup_text
    assert result.image_paths == ("D:/Codex/projects/acg-rag-engine/data/images/cover.jpg",)
    assert "不要编造" in result.reply_rule


def test_handle_tool_call_preserves_clarification_fields_from_client() -> None:
    class ClarificationClient:
        def query(self, raw_query: str, force_refresh: bool = False, clarification_token=None):
            return {
                "status": "needs_clarification",
                "evidence": [],
                "warnings": ["ambiguous_name"],
                "clarification_token": "opaque-token",
                "clarification_candidates": [
                    {
                        "entity_kind": "character",
                        "source_name": "bangumi",
                        "source_id": 1001,
                        "canonical_name": "Nova",
                    }
                ],
                "secret": "drop",
            }

        def resolve_evidence_images(self, packet: dict) -> list[str]:
            return []

    plugin = ACGRagQQBotPlugin(client=ClarificationClient())

    result = plugin.handle_tool_call(
        PluginContext(message_text="查诺瓦"),
        ToolCall("acg_lookup", {"query": "查诺瓦"}),
    )

    assert '"clarification_token":"opaque-token"' in result.lookup_text
    assert '"clarification_candidates"' in result.lookup_text
    assert "secret" not in result.lookup_text


def test_sanitize_packet_preserves_clarification_contract() -> None:
    packet = _sanitize_packet(
        {
            "status": "needs_clarification",
            "evidence": [],
            "warnings": ["ambiguous_name"],
            "clarification_token": "opaque-token",
            "clarification_candidates": [{"entity_kind": "character"}],
            "secret": "drop",
        }
    )

    assert packet == {
        "status": "needs_clarification",
        "evidence": [],
        "warnings": ["ambiguous_name"],
        "clarification_token": "opaque-token",
        "clarification_candidates": [{"entity_kind": "character"}],
    }


def test_sanitize_packet_preserves_user_confirmation_contract() -> None:
    packet = _sanitize_packet(
        {
            "status": "ok",
            "evidence": [],
            "warnings": ["user_confirmed_disambiguation"],
            "confirmation_source": "user",
            "entity_kind": "character",
            "canonical_name": "Noir",
            "work_title": "星空列车与白的旅行",
            "pixiv_tags": ["星空鉄道とシロの旅", "ノワール"],
            "secret": "drop",
        }
    )

    assert packet == {
        "status": "ok",
        "evidence": [],
        "warnings": ["user_confirmed_disambiguation"],
        "confirmation_source": "user",
        "entity_kind": "character",
        "canonical_name": "Noir",
        "work_title": "星空列车与白的旅行",
        "pixiv_tags": ["星空鉄道とシロの旅", "ノワール"],
    }


def test_plugin_reuses_pending_clarification_token_when_dispatcher_omits_it() -> None:
    class ClarificationMemoryClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str | None]] = []

        def query(self, raw_query: str, force_refresh: bool = False, clarification_token=None):
            self.calls.append((raw_query, clarification_token))
            if len(self.calls) == 1:
                return {
                    "status": "needs_clarification",
                    "evidence": [],
                    "warnings": ["ambiguous_name"],
                    "clarification_token": "opaque-token",
                    "clarification_candidates": [{"entity_kind": "character"}],
                }
            return {
                "status": "ok",
                "evidence": [],
                "warnings": ["user_confirmed_disambiguation"],
                "confirmation_source": "user",
                "entity_kind": "character",
                "canonical_name": "Noir",
                "work_title": "星空列车与白的旅行",
                "pixiv_tags": ["星空鉄道とシロの旅", "ノワール"],
            }

        def resolve_evidence_images(self, packet: dict) -> list[str]:
            return []

    client = ClarificationMemoryClient()
    plugin = ACGRagQQBotPlugin(client=client)

    plugin.handle_tool_call(PluginContext(message_text="来点诺瓦的图"), ToolCall("acg_lookup", {"query": "诺瓦"}))
    result = plugin.handle_tool_call(
        PluginContext(message_text="是星白里面的诺瓦"),
        ToolCall("acg_lookup", {"query": "星白 诺瓦"}),
    )

    assert client.calls == [("诺瓦", None), ("星白 诺瓦", "opaque-token")]
    assert '"pixiv_tags":["星空鉄道とシロの旅","ノワール"]' in result.lookup_text


def test_plugin_client_does_not_resolve_images_before_clarification() -> None:
    client = ACGRagPluginClient(config={"enabled": False})

    image_paths = client.resolve_evidence_images(
        {
            "status": "needs_clarification",
            "evidence": [
                {
                    "facts": {
                        "image_url": "/images/bangumi-character-1001",
                    }
                }
            ],
        }
    )

    assert image_paths == []


def test_handle_tool_call_uses_message_text_default_query() -> None:
    client = FakeClient()
    plugin = ACGRagQQBotPlugin(client=client)

    result = plugin.handle_tool_call(
        PluginContext(message_text="gal 千恋万花是什么"),
        ToolCall("acg_lookup", {}),
    )

    assert client.calls == [("gal 千恋万花是什么", False, None)]
    assert result.lookup_text.startswith("[ACG query engine evidence packet]")


def test_unknown_tool_call_is_ignored() -> None:
    plugin = ACGRagQQBotPlugin(client=FakeClient())

    assert plugin.handle_tool_call(PluginContext(message_text="千恋万花"), ToolCall("none", {})) is None


def test_unavailable_engine_result_forbids_guessing() -> None:
    class EmptyClient:
        def query(self, raw_query: str, force_refresh: bool = False, clarification_token=None):
            return None

        def resolve_evidence_images(self, packet: dict) -> list[str]:
            return []

    plugin = ACGRagQQBotPlugin(client=EmptyClient())

    result = plugin.handle_tool_call(
        PluginContext(message_text="千恋万花评分"),
        ToolCall("acg_lookup", {"query": "千恋万花评分"}),
    )

    assert "unavailable" in result.lookup_text
    assert "不要编造" in result.reply_rule


def test_format_packet_for_plugin_drops_unknown_fields() -> None:
    text = format_packet_for_plugin(
        {
            "status": "ok",
            "evidence": [{"title": "作品"}],
            "warnings": ["image_unavailable"],
            "clarification_candidates": [{"title": "候选"}],
            "secret": "drop",
        }
    )

    assert '"status":"ok"' in text
    assert '"evidence"' in text
    assert '"warnings"' in text
    assert "clarification_candidates" in text
    assert "secret" not in text


def test_format_packet_for_plugin_preserves_clarification_contract() -> None:
    text = format_packet_for_plugin(
        {
            "status": "needs_clarification",
            "evidence": [],
            "warnings": ["ambiguous_name"],
            "clarification_token": "opaque-token",
            "clarification_candidates": [
                {
                    "entity_kind": "character",
                    "source_name": "bangumi",
                    "source_id": 1001,
                    "canonical_name": "Nova",
                    "display_name": "诺瓦",
                    "work_title": "星之卡比",
                }
            ],
            "secret": "drop",
        }
    )

    assert '"status":"needs_clarification"' in text
    assert '"clarification_token":"opaque-token"' in text
    assert '"clarification_candidates"' in text
    assert "星之卡比" in text
    assert "secret" not in text
