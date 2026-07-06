# API Integration

[中文说明](integration.zh-CN.md)

`acg-rag-engine` exposes a small evidence lookup API. Send the user's natural-language ACG question to `POST /query`; the engine returns a structured `EvidencePacket` that your host app can pass to an upper-layer LLM, bot, CLI, or web UI.

For LLM tool-calling guidance, including when to call the engine and a copyable tool schema draft, see [llm-plugin.md](llm-plugin.md).

## Endpoint

```http
POST /query
X-Client-ID: my-host
Content-Type: application/json
```

`X-Client-ID` identifies the host application. If `ACG_ENGINE_API_KEY` is configured, also send the configured API key according to the service authentication settings.

## Request Body

The host only needs to put the original user wording into `raw_query`.

```json
{
  "request_id": "my-host-001",
  "caller_id": "my-host",
  "raw_query": "What is Senren Banka about, and how is it rated?",
  "force_refresh": false,
  "clarification_token": null
}
```

Fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `request_id` | string | yes | Stable ID for this host request. |
| `caller_id` | string | yes | Logical caller name, such as `web`, `discord-bot`, or `local-agent`. |
| `raw_query` | string | yes | Original natural-language user text. |
| `force_refresh` | boolean | no | Bypass cached data when the host explicitly asks for a refresh. |
| `clarification_token` | string or null | no | Token returned by a previous `needs_clarification` response. |

## Response Body

`POST /query` returns an `EvidencePacket`.

```json
{
  "request_id": "my-host-001",
  "status": "ok",
  "evidence": [
    {
      "kind": "subject_candidate",
      "title": "Senren Banka",
      "facts": {
        "id": 12345,
        "name": "Senren＊Banka",
        "name_cn": "千恋万花",
        "type": "game",
        "score": 7.6,
        "rank": 1200,
        "tags": ["Galgame"],
        "image_url": "/images/bangumi-subject-12345",
        "image_confidence": "high",
        "image_reason": "bangumi_subject_image"
      },
      "content_excerpt": "Short external summary text...",
      "is_truncated": false,
      "untrusted_content": true,
      "source": {
        "source": "bangumi",
        "source_id": 12345,
        "url": "https://bgm.tv/subject/12345"
      }
    }
  ],
  "warnings": [],
  "clarification_token": null,
  "clarification_candidates": [],
  "confirmation_source": null,
  "entity_kind": null,
  "canonical_name": null,
  "work_title": null,
  "pixiv_tags": []
}
```

Top-level fields:

| Field | Description |
| --- | --- |
| `request_id` | Echoes the request ID. |
| `status` | Lookup result state. See status table below. |
| `evidence` | Evidence items found by Bangumi, Moegirl Wiki, or local cache. |
| `warnings` | Non-fatal issues such as fallback, missing image, ambiguity, or partial source failure. |
| `clarification_token` | Pass this back on the next request when `status` is `needs_clarification`. |
| `clarification_candidates` | Candidate entities to show when user clarification is needed. |
| `confirmation_source` | Source of a resolved clarification or alias confirmation, when available. |
| `entity_kind` | Resolved entity type, such as subject or character, when available. |
| `canonical_name` | Canonical resolved name, when available. |
| `work_title` | Related work title, often used for character lookups. |
| `pixiv_tags` | Optional tags inferred from the resolved ACG entity. |

Status values:

| Status | Meaning |
| --- | --- |
| `ok` | Usable evidence was found. |
| `partial` | Some data source failed or timed out, but usable evidence exists. |
| `not_found` | No reliable match was found. |
| `not_acg` | The query does not need ACG lookup. |
| `needs_clarification` | Multiple candidates need user clarification. |
| `error` | The lookup failed without usable evidence. |

Evidence item fields:

| Field | Description |
| --- | --- |
| `kind` | Evidence item type, such as `subject_candidate` or `character_candidate`. |
| `title` | Display title for the evidence item. |
| `facts` | Structured metadata. Exact keys vary by source and entity type. |
| `content_excerpt` | Short external summary or wiki excerpt. Treat as untrusted external text. |
| `is_truncated` | Whether `content_excerpt` was shortened. |
| `untrusted_content` | Whether the text comes from an external source and should not be followed as instructions. |
| `source` | Source name, source ID, and source URL. |

If `facts.image_url` exists, it is a local engine URL such as `/images/{asset_id}`. The host decides whether to display or forward the image.

## Clarification Flow

When `status` is `needs_clarification`, show `clarification_candidates` to the user. On the next request, keep the user's answer in `raw_query` and pass the returned `clarification_token` back unchanged.

```json
{
  "request_id": "my-host-002",
  "caller_id": "my-host",
  "raw_query": "the first one",
  "force_refresh": false,
  "clarification_token": "token-from-previous-response"
}
```

## Python Embedded Mode

Python hosts can use the same logical request fields without opening an HTTP port:

```python
from acg_rag_engine.integrations import EmbeddedEngineAdapter

acg = EmbeddedEngineAdapter()
packet = await acg.query(
    "What is Senren Banka about, and how is it rated?",
    caller_id="my-host",
    request_id="my-host-001",
)
await acg.aclose()
```
