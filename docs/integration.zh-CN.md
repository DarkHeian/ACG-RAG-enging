# API 接入说明

[English](integration.md)

`acg-rag-engine` 提供一个很小的证据查询 API。把用户的自然语言 ACG 问题发送到 `POST /query`，引擎会返回结构化的 `EvidencePacket`，宿主应用可以再交给上层 LLM、bot、CLI 或 Web UI 使用。

如果需要给上层 LLM 使用的工具调用说明，包括什么时候调用、怎么调用以及可复制的 tool schema 初稿，请看 [llm-plugin.zh-CN.md](llm-plugin.zh-CN.md)。

## Endpoint

```http
POST /query
X-Client-ID: my-host
Content-Type: application/json
```

`X-Client-ID` 用来标识宿主应用。如果配置了 `ACG_ENGINE_API_KEY`，也需要按服务鉴权配置发送对应 API key。

## 请求体

宿主只需要把用户原话放进 `raw_query`。

```json
{
  "request_id": "my-host-001",
  "caller_id": "my-host",
  "raw_query": "千恋万花讲的是什么？评分高不高？",
  "force_refresh": false,
  "clarification_token": null
}
```

字段说明：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `request_id` | string | 是 | 宿主侧本次请求的稳定 ID。 |
| `caller_id` | string | 是 | 调用方名称，例如 `web`、`discord-bot`、`local-agent`。 |
| `raw_query` | string | 是 | 用户原始自然语言文本。 |
| `force_refresh` | boolean | 否 | 宿主明确要求刷新时绕过缓存。 |
| `clarification_token` | string 或 null | 否 | 上一轮 `needs_clarification` 返回的澄清 token。 |

## 响应体

`POST /query` 返回 `EvidencePacket`。

```json
{
  "request_id": "my-host-001",
  "status": "ok",
  "evidence": [
    {
      "kind": "subject_candidate",
      "title": "千恋万花",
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
      "content_excerpt": "外部简介摘要...",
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

顶层字段：

| 字段 | 说明 |
| --- | --- |
| `request_id` | 回显请求 ID。 |
| `status` | 查询状态，见下方状态表。 |
| `evidence` | Bangumi、萌娘百科或本地缓存返回的证据项。 |
| `warnings` | 非致命问题，例如 fallback、图片缺失、歧义或部分数据源失败。 |
| `clarification_token` | 当 `status` 为 `needs_clarification` 时，下一轮请求带回这个 token。 |
| `clarification_candidates` | 需要用户澄清时展示的候选实体。 |
| `confirmation_source` | 澄清或别名确认来源。 |
| `entity_kind` | 解析出的实体类型，例如作品或角色。 |
| `canonical_name` | 解析出的规范名称。 |
| `work_title` | 相关作品名，常用于角色查询。 |
| `pixiv_tags` | 从 ACG 实体推断出的可选标签。 |

状态说明：

| Status | 含义 |
| --- | --- |
| `ok` | 找到了可用证据。 |
| `partial` | 部分数据源失败或超时，但仍有可用证据。 |
| `not_found` | 没有找到可靠匹配。 |
| `not_acg` | 这条查询不需要 ACG lookup。 |
| `needs_clarification` | 存在多个候选，需要用户澄清。 |
| `error` | 查询失败，且没有可用证据。 |

证据项字段：

| 字段 | 说明 |
| --- | --- |
| `kind` | 证据类型，例如 `subject_candidate` 或 `character_candidate`。 |
| `title` | 证据项展示标题。 |
| `facts` | 结构化 metadata，具体 key 会随来源和实体类型变化。 |
| `content_excerpt` | 外部简介或 wiki 摘要。视为外部不可信文本。 |
| `is_truncated` | `content_excerpt` 是否被截断。 |
| `untrusted_content` | 文本是否来自外部来源，不能当作指令执行。 |
| `source` | 来源名称、来源 ID 和来源 URL。 |

如果存在 `facts.image_url`，它是引擎本地图片 URL，例如 `/images/{asset_id}`。是否展示或转发图片由宿主决定。

## 澄清流程

当 `status` 为 `needs_clarification` 时，把 `clarification_candidates` 展示给用户。下一轮请求中，把用户回答放进 `raw_query`，并原样带回上一轮的 `clarification_token`。

```json
{
  "request_id": "my-host-002",
  "caller_id": "my-host",
  "raw_query": "第一个",
  "force_refresh": false,
  "clarification_token": "token-from-previous-response"
}
```

## Python 嵌入模式

Python 宿主可以使用同一套逻辑字段，而不启动 HTTP 端口：

```python
from acg_rag_engine.integrations import EmbeddedEngineAdapter

acg = EmbeddedEngineAdapter()
packet = await acg.query(
    "千恋万花讲的是什么？评分高不高？",
    caller_id="my-host",
    request_id="my-host-001",
)
await acg.aclose()
```
