# acg-rag-engine

一个面向 ACG / Galgame 的本地知识检索引擎雏形。当前阶段仅提供 Bangumi OpenAPI 的轻量接入框架，以及最小可运行的 FastAPI 接口。

## 当前能力

- 通过 `.env` 安全读取 Bangumi Access Token。
- 查询条目、搜索条目、查询角色的基础服务分层。
- 使用 SQLite 缓存已查询/搜索到的条目和角色；同一 ID 的后续查询优先命中本地缓存。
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

## 调用方限流

查询接口会在引擎侧按 `X-Client-ID` 做内存滑动窗口限流，默认每分钟 30 次；QQbot 应使用稳定的调用方标识。未提供该 Header 的调用方共享 `anonymous` 配额。`/health` 不限流。

这是单进程保护措施。未来部署多个实例时，应替换为 Redis 等共享限流后端。
