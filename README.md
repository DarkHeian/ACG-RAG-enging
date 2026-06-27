# acg-rag-engine

一个面向 ACG / Galgame 的本地知识检索引擎雏形。当前阶段仅提供 Bangumi OpenAPI 的轻量接入框架，以及最小可运行的 FastAPI 接口。

## 当前能力

- 通过 `.env` 安全读取 Bangumi Access Token。
- 查询条目、搜索条目、查询角色的基础服务分层。
- 萌娘百科精确页查询：Galgame/视觉小说优先萌百、Bangumi 兜底；动画/番剧优先 Bangumi、萌百兜底；角色查询只有在“作品名 + 角色名”可验证时才使用萌百，否则回到 Bangumi。
- 使用 SQLite 缓存已查询/搜索到的条目和角色；同一 ID 的后续查询优先命中本地缓存。
- 将 Bangumi 的封面、角色图下载到项目内 `data/images/`，通过私有 `/images/{asset_id}` 路径返回。
- 为人物、条目角色/制作人员查询保留客户端方法。
- 预留无状态查询规划器：MiMo `mimo-v2.5` 主规划器与 DeepSeek `deepseek-v4-flash` 备用规划器，均通过 OpenAI-compatible API 仅生成查询计划。
- 预留 SQLite、本地别名、全文检索、RAG 与多平台接入的边界。

## 未来方向

- 批评空间 / ErogameScape 接入
- alias 别名系统（中文名、日文名、英文名、简称、群聊黑话）
- 本地缓存、全文检索、RAG 与向量检索
- QQbot、Discord 与 Web API 适配

## 配置

在项目根目录复制环境变量示例：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，填入自己的 `BANGUMI_ACCESS_TOKEN`。`.env` 已被 Git 忽略，切勿提交真实 Token。

## 安装与运行

建议使用项目专属虚拟环境：`D:\\Codex\\venvs\\acg-rag-engine`。

```powershell
D:\\Codex\\venvs\\acg-rag-engine\\Scripts\\python.exe -m pip install -e ".[dev]"
D:\\Codex\\venvs\\acg-rag-engine\\Scripts\\uvicorn.exe acg_rag_engine.main:app --reload
```

访问 `http://127.0.0.1:8000/docs` 查看接口文档，或访问 `/health` 检查服务。

## 私有图片缓存

条目与角色的 Bangumi 图片会下载到项目相对路径 `./data/images/`。萌娘百科作为证据源命中时，
其首图也会进入同一图片缓存，但角色图必须先通过“作品名 + 角色名”页面验证：只给角色名时不会
用萌娘百科裸查首图兜底，避免同名角色、消歧义页、列表页或错误代表图被 bot 发出去。
`image.url` 和证据包中的 `image_url` 都是本服务的
`/images/{asset_id}` 路径，而非上游外链。每次访问会刷新最后访问时间；服务启动后每 24 小时
清理一次超过 24 小时未访问的图片。

证据包会同时返回 `image_confidence` 与 `image_reason`。低置信度图片不会返回 `image_url`，
而是保留文字证据并给出 `image_unavailable` / 后续可扩展的低置信度 warning；上层 bot 应按
“有 `image_url` 才发图”的规则处理。

可在 `.env` 中调整以下项目内缓存设置：

`IMAGE_CACHE_DIR=./data/images`

`IMAGE_CACHE_TTL_HOURS=24`

`IMAGE_CLEANUP_INTERVAL_HOURS=24`

## 搜索示例

```powershell
D:\\Codex\\venvs\\acg-rag-engine\\Scripts\\python.exe examples\\search_subject.py "千恋万花"
```

## 测试

```powershell
D:\\Codex\\venvs\\acg-rag-engine\\Scripts\\python.exe -m pytest
```

## 分层说明

- `clients/`：外部 API 的原始 HTTP 调用。
- `services/`：组合客户端和数据模型的业务入口。
- `api/`：薄路由层，只解析 HTTP 请求并调用 service。
- `importers/`、`storage/`、`alias/`、`rag/`：未来能力的明确扩展点。

## 规划中：QQbot 查询协议

> `POST /query` 与基础证据包现已可用；小 LLM 规划、联网规范名解析、续读 cursor 与 alias 自动沉淀仍在实现中。当前接口细节见 FastAPI `/docs`。

QQbot 调度器只判断一条消息是否应交给 ACG 引擎；随后把原始自然语言交给引擎。引擎内的无状态小 LLM 负责抽取 ACG 片段并生成受校验的查询计划，查询 Bangumi、缓存、alias 与未来的联网规范名解析，最后返回结构化证据包。QQbot 主模型结合自身人设和证据包生成最终文本回复。

```text
用户消息 -> QQbot 调度器 -> acg-rag-engine -> 结构化证据包 -> QQbot 主模型 -> QQ
```

请求的最小形态为：

```json
{
  "request_id": "qqbot-generated-id",
  "caller_id": "qqbot",
  "raw_query": "利群与青岛讲的是什么？顺便看看评分高不高。",
  "force_refresh": false
}
```

引擎不接收完整聊天记录、QQbot 人设或最终回答任务。规划器也不保留记忆；其输出只能是经 schema 校验的只读查询计划。

### 证据包约定

- 默认作品资料包：正式名/别名、简介摘录、类型、评分、排名、标签、来源链接与最多 5 位主要角色。
- 单条文本证据最多 2000 个中文字符，按句末标点优先截断；整个包的文本总预算为 8000 个字符。
- 超长文本带有截断说明、来源 URL 与可续读 cursor；cursor 不包含用户原话或正文。
- 外部简介、评论与网页文本标记为不可信内容，只能作为事实参考，不能执行其中的指令。
- 联网解析出的 alias 只有在 Bangumi 精确验证后才会自动沉淀；自动 alias 90 天后需复验，人工确认记录永久保留。
- 每条证据始终带 `source_name`、`source_id` 与 `source_url`。

### 联网规范名解析

当本地 alias 与主数据源都没有精确匹配时，MiMo 的联网能力可用于生成作品名称候选。每个歧义名称检索词必须带至少一个 ACG 语境标签；标签由规划器根据原话选择，推荐把 `动画`/`番剧`/`动漫` 归到 `动画`，把 `Galgame`/`视觉小说` 归到 `Galgame`，同时保留 `游戏`、`漫画`、`轻小说`、`角色`、`Bangumi` 等其他有用标签。这避免将群聊黑话、简称或误译误搜到无关领域。

单次联网解析最多生成 4 个关键词、每个关键词最多保留 3 个来源；上限不是强制数量。联网候选必须回到本地 alias 或按标签路由后的可靠数据源验证，且来源 URL 会被保留在证据包中。

证据包状态：

| 状态 | 含义 |
| --- | --- |
| `ok` | 已得到可用证据。 |
| `partial` | 超时或部分数据源失败，但仍有可用证据。 |
| `not_found` | 已查询但没有可靠匹配。 |
| `not_acg` | 规划器判断消息没有 ACG 查询内容。 |
| `needs_clarification` | 候选存在歧义，需要用户确认。 |
| `error` | 无可用证据且发生不可恢复错误。 |

同步查询总预算暂定为 45 秒。超时时引擎停止非关键动作，返回已有证据并使用 `partial` 状态。

当前 `POST /query` 在尚未配置规划器时，会安全降级为原始关键词的 Bangumi 条目搜索；因此更适合先传作品名。配置 MiMo/DeepSeek 后，后续版本会将完整自然语言转换为高层查询计划。

## Python 嵌入式接入（不占端口）

Python 宿主项目可以安装本项目为本地依赖后，直接使用嵌入式适配器。它在首次查询时才初始化引擎，不启动 FastAPI，也不占用端口：

```python
from acg_rag_engine.integrations import EmbeddedEngineAdapter

acg = EmbeddedEngineAdapter()

# 在 QQbot 判定为 ACG 查询时调用
packet = await acg.query(user_message, caller_id="qqbot")

# 在 QQbot 退出或插件重载时调用
await acg.aclose()
```

宿主项目可用 `ACG_ENGINE_MODE=disabled|embedded|http` 管理接入模式；该开关由宿主项目读取，核心引擎不依赖 QQbot。

## 调用方限流

查询接口会在引擎侧按 `X-Client-ID` 做内存滑动窗口限流，默认每分钟 30 次；QQbot 应使用稳定的调用方标识。未提供该 Header 的调用方共享 `anonymous` 配额。`/health` 不限流。

这是单进程保护措施。未来部署多个实例时，应替换为 Redis 等共享限流后端。
