# Architecture notes

本项目采用薄 API route、service 编排、client 外部访问的分层。

```text
FastAPI route -> service -> client -> Bangumi OpenAPI
                       -> schemas
```

未来的批评空间导入、本地 SQLite 缓存、alias 和 RAG 应从各自模块接入，不反向耦合 HTTP route 或聊天平台。
