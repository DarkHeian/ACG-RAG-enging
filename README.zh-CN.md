# acg-rag-engine

[English](README.md)

`acg-rag-engine` 是一个本地优先的 ACG / Galgame 证据检索引擎。它结合 Bangumi OpenAPI、萌娘百科 MediaWiki API、本地 SQLite 缓存、图片缓存和可选的小 LLM planner，为上层 LLM 提供更准确的二次元垂直领域查询结果。

项目目标是减少 LLM 在二次元垂直领域胡编乱造的情况。宿主应用可以把用户自然语言发送给引擎，收到结构化证据包，再由上层 LLM 基于证据生成最终回复。

> 当前仍是 alpha / local-first 项目。请不要在公网无鉴权暴露服务；生产环境至少应配置 `ACG_ENGINE_API_KEY`，并放在受控网络内。

## 功能

- 通过 `POST /query` 接收自然语言 ACG 查询。
- 可选小 LLM planner：把用户自然语言转换成严格校验的 JSON 查询计划。
- 查询 Bangumi 条目、角色、制作人员、评分、排名、发售日期等资料。
- 使用萌娘百科精确页作为 Galgame / 视觉小说和角色证据源。
- 将查询结果写入本地 SQLite 缓存。
- 将可信图片下载到 `./data/images/`，并通过 `/images/{asset_id}` 返回。
- 使用 FastAPI `/docs` 做本地接口调试。
- 可接入 bot、agent、CLI 或 Web app，不绑定某个具体宿主项目。

## 快速开始

创建并激活虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

安装依赖：

```bash
python -m pip install -e ".[dev]"
```

创建本地配置：

```powershell
Copy-Item .env.example .env
```

macOS / Linux：

```bash
cp .env.example .env
```

`.env.example` 是公开配置模板，用来说明有哪些变量。真实 `.env` 只保存在本地，并已被 Git 忽略。你也可以手动新建 `.env`，只要包含需要的变量即可。

编辑 `.env`，填入自己的 `BANGUMI_ACCESS_TOKEN`。

Bangumi Access Token 获取方式：

- 快速生成测试 token：`https://next.bgm.tv/demo/access-token`
- API 和 OAuth 说明：[Bangumi API](https://bangumi.github.io/api/) 和 [OAuth auth docs](https://github.com/bangumi/api/blob/master/docs-raw/How-to-Auth.md)

启动服务：

```bash
python -m uvicorn acg_rag_engine.main:app --reload
```

启动后访问：

- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/docs`

## 配置

真实 token 和 key 不要提交到仓库。

- `BANGUMI_ACCESS_TOKEN`：Bangumi Access Token，属于 secret。
- `BANGUMI_BASE_URL`：Bangumi OpenAPI 地址，默认 `https://api.bgm.tv/v0`。
- `MOEGIRL_API_URL`：萌娘百科公开 MediaWiki API 地址，不是 secret。
- `DATABASE_URL`：本地 SQLite 数据库地址，默认 `sqlite:///./data/acg_rag_engine.db`。
- `IMAGE_CACHE_DIR`：本地图片缓存目录，默认 `./data/images`。
- `MIMO_BASE_URL` / `MIMO_API_KEY`：可选 OpenAI-compatible planner provider。
- `DEEPSEEK_BASE_URL` / `DEEPSEEK_API_KEY`：可选备用 planner provider。
- `ACG_ENGINE_API_KEY`：非开发环境下的 HTTP API 鉴权 key。

配置 planner provider 后，引擎可以接收更宽泛的自然语言，并先转换成经过 schema 校验的 `QueryPlan` 再执行查询。未配置 planner 时，引擎仍然接收 `raw_query`，并安全降级为关键词查询。

极度建议使用支持联网搜索的 planner / resolver 配置。联网搜索会显著提高互联网黑话、简称、误译名和社区称呼的命中率。例如“利群与青岛”可以先被解析到《上伊那牡丹，醉姿如百合》，“星白”可以先被解析到《星空列车与白的旅行》，再交给萌娘百科或 Bangumi 做更准确的查询。

## 接入

这个项目不提供独立可视化 UI。它更适合作为其他应用的证据后端；本地开发调试直接使用 FastAPI `/docs` 即可。

- HTTP API：调用 `POST /query`。
- Python 嵌入式：直接使用 `EmbeddedEngineAdapter`，不启动端口。
- Bot / agent 宿主：把 HTTP 或 Python 接口包装成普通 lookup tool。

请求和响应格式见 [docs/integration.zh-CN.md](docs/integration.zh-CN.md)。

如果要接入上层 LLM，请看 [docs/llm-plugin.zh-CN.md](docs/llm-plugin.zh-CN.md)。里面已经写了一份可复制的 tool schema 初稿，适合 OpenAI-compatible agent、LangChain、Dify、自定义 bot 等宿主参考。LLM 不会自动读取 Markdown 文档；需要把 schema 复制或导入到你的宿主框架里，再由宿主把工具调用映射到 `POST /query`。

## 测试

```bash
python -m pytest -q
```

## 项目结构

- `acg_rag_engine/clients/`：Bangumi、萌娘百科等外部 HTTP 边界。
- `acg_rag_engine/planner/`：可选 OpenAI-compatible 小 LLM planner 和严格 plan schema。
- `acg_rag_engine/services/`：查询编排、缓存、图片选择和名称偏好。
- `acg_rag_engine/api/`：FastAPI route。
- `acg_rag_engine/integrations/`：Python 嵌入式适配。
- `acg_rag_engine/plugins/`：可选宿主适配示例。
- `tests/`：单元测试和接口测试。

## License

MIT License. See [LICENSE](LICENSE).
