# Architecture notes

本项目采用薄 API route、service 编排、client 外部访问的分层。

```text
FastAPI route -> service -> client -> Bangumi OpenAPI
                       -> schemas
```

未来的批评空间导入、本地 SQLite 缓存、alias 和 RAG 应从各自模块接入，不反向耦合 HTTP route 或聊天平台。

## 当前缓存行为

`SubjectService` 和 `CharacterService` 使用 cache-aside 策略：先查询 `storage/SQLiteStore`，未命中时才访问 Bangumi，并把标准化摘要写回本地 SQLite。搜索结果同样会写入条目缓存；搜索关键词本身暂不缓存。
