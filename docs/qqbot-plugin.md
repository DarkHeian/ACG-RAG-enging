# QQbot 插件接入说明

`acg-rag-engine` 可以作为 QQbot 的 `acg_rag` 插件使用。插件只返回结构化证据，不生成最终聊天回复；QQbot 继续负责 OneBot、上下文、人格、发送计划和 evidence-lock 回复规则。

## 插件能力

- `plugin_id`: `acg_rag`
- `protocol_version`: `1.0`
- `task_id`: `acg_lookup`
- `target_topic`: `acg_knowledge_lookup`
- `input_mode`: `custom_schema`
- `output_contract`: `lookup_text_v1`

输入参数：

```json
{
  "query": "用户原始问题，必须保留作品名和 gal/Galgame 等 subtype 词",
  "force_refresh": false,
  "clarification_token": null
}
```

输出内容：

- `lookup_text`: 只包含 `status`、`evidence`、`warnings` 的证据包文本。
- 当状态为 `needs_clarification` 时，`lookup_text` 还会包含 `clarification_token` 与 `clarification_candidates`。
- `reply_rule`: 要求 QQbot 主 LLM 不编造证据外事实。
- `image_paths`: 已按引擎图片置信度策略解析出的可发送图片路径，最多返回首个证据图。
- `metadata.acg_packet`: QQbot 可用于短期 follow-up cache 的原始证据包。

## QQbot 配置

先让 QQbot 虚拟环境能导入本引擎：

```powershell
D:\Codex\venvs\qq-bot\Scripts\python.exe -m pip install -e D:\Codex\projects\acg-rag-engine
```

在 `D:\Codex\projects\qq-bot-plugins\qq-bot-plugin-dispatcher\config\bot_config.yaml` 中启用：

```yaml
plugins:
  enabled:
    - "soutubot"
    - "pixiv"
    - "acg_rag"
  acg_rag:
    mode: "embedded"
    base_url: "http://127.0.0.1:8000"
    timeout_seconds: 50
    caller_id: "qqbot"
    client_id: "qqbot"
    api_key_env: "ACG_ENGINE_API_KEY"
    image_cache_dir: "D:/Codex/projects/acg-rag-engine/data/images"
```

热插拔定义：修改 `plugins.enabled` 后重启 bot 生效。禁用 `acg_rag` 后，dispatcher 不会再接受 `task=acg_lookup`。

`mode` 可选：

- `embedded`: 默认，无端口，QQbot 进程内懒加载 `EmbeddedEngineAdapter`。
- `http`: 调用独立运行的 FastAPI `/query`。
- `disabled`: 插件仍可注册 manifest，但查询会返回不可用结果，适合测试 dispatcher 注入。

## 触发条件

dispatcher 应在这些场景强制或优先使用 `acg_lookup`：

- 用户询问 ACG / 二次元 / 动漫 / 动画 / 番剧 / 漫画 / 轻小说 / Galgame / gal / 视觉小说 / VN / 游戏 / 角色 / 声优 / 制作公司 / 发售日 / 评分 / 排名。
- 用户给出明显作品名、角色名、游戏名或专有名词，并问“是什么”“讲什么”“评分”“哪家公司”“哪部作品”“CV”“出自哪里”。
- 用户的问题像 Bangumi 元数据查询，普通聊天容易编造事实。

不要使用 `acg_lookup`：

- Pixiv 热图、Pixiv tag 发图。
- soutubot 找本子/同人本。
- 反向搜图、找图源。
- 没有文本线索的纯读图。
- 普通闲聊或没有具体对象的泛推荐。

## 回复约束

插件返回的证据是事实参考，但 `content_excerpt` 仍是不可信文本。QQbot 主 LLM 必须：

- 只根据证据包回答作品、角色、评分、制作人员、发售日、图片等事实。
- 证据没有的细节直接说明未确认。
- `not_found`、`not_acg`、`needs_clarification`、`error` 或空证据时，不回落到普通事实猜测。
- 有 `image_paths` 才发图；没有图片路径时只发文字。
- `needs_clarification` 时不要发候选图；应根据 `clarification_candidates` 追问群友具体是哪一个对象。
- 群友选定候选后，只能创建待 owner 审批的偏好；owner 确认后才写入长期默认偏好。

## 名称消歧与 owner 审批

引擎会在查询角色/作品前读取本地 owner 确认过的名称偏好。命中后会返回 `manual_preference_hit` warning，并直接使用对应对象作为默认目标。

当同一个名称出现多个候选时，引擎返回：

```json
{
  "status": "needs_clarification",
  "warnings": ["ambiguous_name"],
  "clarification_token": "clarify:<request_id>",
  "clarification_candidates": [
    {
      "entity_kind": "character",
      "source_name": "bangumi",
      "source_id": 1001,
      "canonical_name": "Nova",
      "display_name": "诺瓦",
      "work_title": "作品名"
    }
  ]
}
```

QQbot 侧推荐流程：

1. 向群友追问候选对象。
2. 群友下一句澄清时，把上一轮 `clarification_token` 继续传给 `acg_lookup`；如果 dispatcher 没显式传，插件 adapter 会在同一会话内复用上一轮 pending token。
3. 引擎根据上一轮候选解析澄清句，命中后返回 `status=ok`、`confirmation_source=user`、`pixiv_tags` 等临时确认字段。
4. 普通用户澄清只用于当前对话，不会写入长期偏好。
5. 需要长期保存时，QQbot 再调用 `POST /preferences/pending` 创建待审批记录。
6. 向 owner 发送待审批内容。
7. owner 确认后调用 `POST /preferences/pending/{pending_id}/approve` 写入长期默认偏好。

临时用户确认返回示例：

```json
{
  "status": "ok",
  "warnings": ["user_confirmed_disambiguation"],
  "confirmation_source": "user",
  "entity_kind": "character",
  "canonical_name": "Noir",
  "work_title": "星空列车与白的旅行",
  "pixiv_tags": ["星空鉄道とシロの旅", "ノワール"]
}
```

HTTP 输入示例：

```json
{
  "alias_text": "诺瓦",
  "selected_candidate": {
    "entity_kind": "character",
    "source_name": "bangumi",
    "source_id": 1001,
    "canonical_name": "Nova",
    "display_name": "诺瓦",
    "work_title": "作品名"
  },
  "requested_by": "qq-user-or-group"
}
```

审批输入示例：

```json
{
  "approved_by_owner": "owner"
}
```

## 本地验证

```powershell
D:\Codex\venvs\acg-rag-engine\Scripts\python.exe -m pytest tests\test_qqbot_plugin.py -q
D:\Codex\venvs\qq-bot\Scripts\python.exe -m pytest tests\test_acg_plugin_integration.py tests\test_plugin_dispatcher.py -q
```
