# acg-rag-engine

[中文说明](README.zh-CN.md)

`acg-rag-engine` is a local-first ACG / Galgame evidence engine. It combines Bangumi OpenAPI, Moegirl Wiki MediaWiki API, local SQLite caching, image caching, and an optional planner LLM to provide more accurate vertical-domain ACG lookup results for upper-layer LLMs.

The goal is to reduce hallucinations in ACG-focused conversations. A host app can send natural-language user text to the engine, receive a structured evidence packet, and let its own LLM generate the final answer from verified evidence.

> This project is still alpha / local-first. Do not expose it to the public internet without authentication. For production HTTP usage, configure `ACG_ENGINE_API_KEY` and place the service behind a controlled network boundary.

## Features

- Natural-language ACG lookup through `POST /query`.
- Optional small planner LLM that converts user text into a strict JSON query plan.
- Bangumi subject, character, staff, rating, ranking, release, and metadata lookup.
- Moegirl Wiki exact-page lookup for Galgame / visual novel and character evidence.
- Local SQLite cache for searched and fetched entities.
- Local image cache under `./data/images/`, exposed through `/images/{asset_id}`.
- FastAPI docs at `/docs` for local development and debugging.
- Host-neutral integration for bots, agents, CLIs, and web apps.

## Quick Start

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -e ".[dev]"
```

Create local configuration:

```powershell
Copy-Item .env.example .env
```

macOS / Linux:

```bash
cp .env.example .env
```

`.env.example` is a public template that documents available variables. The real `.env` stays local and is ignored by Git. You can also create `.env` manually as long as it contains the variables you need.

Edit `.env` and fill in `BANGUMI_ACCESS_TOKEN`.

Bangumi Access Token:

- Quick test token: `https://next.bgm.tv/demo/access-token`
- API and OAuth docs: [Bangumi API](https://bangumi.github.io/api/) and [OAuth auth docs](https://github.com/bangumi/api/blob/master/docs-raw/How-to-Auth.md)

Start the service:

```bash
python -m uvicorn acg_rag_engine.main:app --reload
```

Open:

- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/docs`

## Configuration

Do not commit real tokens or keys.

- `BANGUMI_ACCESS_TOKEN`: Bangumi Access Token. Secret.
- `BANGUMI_BASE_URL`: Bangumi OpenAPI endpoint. Default: `https://api.bgm.tv/v0`.
- `MOEGIRL_API_URL`: Public Moegirl Wiki MediaWiki API endpoint. Not a secret.
- `DATABASE_URL`: Local SQLite database URL. Default: `sqlite:///./data/acg_rag_engine.db`.
- `IMAGE_CACHE_DIR`: Local image cache directory. Default: `./data/images`.
- `MIMO_BASE_URL` / `MIMO_API_KEY`: Optional OpenAI-compatible planner provider.
- `DEEPSEEK_BASE_URL` / `DEEPSEEK_API_KEY`: Optional fallback planner provider.
- `ACG_ENGINE_API_KEY`: HTTP API key required outside development environments.

When a planner provider is configured, the engine can accept broad natural-language queries and convert them into a validated `QueryPlan` before executing lookups. Without a planner provider, the engine still accepts `raw_query` and falls back to safer keyword-based lookup.

Strongly recommend using a planner/resolver provider with web search enabled. Web search greatly improves lookup success for internet slang, abbreviations, and community nicknames. For example, "利群与青岛" can be resolved to "上伊那牡丹，醉姿如百合", and "星白" can be resolved to "星空列车与白的旅行", before the engine queries Moegirl Wiki or Bangumi with the canonical title.

## Integration

This project does not provide a standalone visual UI. It is intended to be used as an evidence backend for another application. FastAPI `/docs` is enough for local API inspection.

- HTTP API: call `POST /query`.
- Python embedded mode: call `EmbeddedEngineAdapter` directly without opening a port.
- Bot / agent host: wrap the HTTP or Python interface as a normal lookup tool.

See [docs/integration.md](docs/integration.md) for request and response formats.
For an upper-layer LLM tool guide, see [docs/llm-plugin.md](docs/llm-plugin.md). It includes a copyable tool schema draft for OpenAI-compatible agents, LangChain, Dify, custom bots, and similar hosts. LLMs will not auto-load Markdown docs; copy or import the schema into your host framework, then map the tool call to `POST /query`.

## Test

```bash
python -m pytest -q
```

## Project Layout

- `acg_rag_engine/clients/`: external HTTP boundaries such as Bangumi and Moegirl Wiki.
- `acg_rag_engine/planner/`: optional OpenAI-compatible planner LLM clients and strict plan schema.
- `acg_rag_engine/services/`: query orchestration, cache, image selection, and name preferences.
- `acg_rag_engine/api/`: FastAPI routes.
- `acg_rag_engine/integrations/`: embedded Python adapter.
- `acg_rag_engine/plugins/`: optional host-adapter examples.
- `tests/`: unit and API tests.

## License

MIT License. See [LICENSE](LICENSE).
