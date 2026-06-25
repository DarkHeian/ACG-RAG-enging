# Architecture notes

本项目采用薄 API route、service 编排、client 外部访问的分层。

```text
FastAPI route -> service -> client -> Bangumi OpenAPI
                              -> Moegirl MediaWiki API
                       -> schemas
```

未来的批评空间导入、本地 SQLite 缓存、alias 和 RAG 应从各自模块接入，不反向耦合 HTTP route 或聊天平台。

## 当前缓存行为

`SubjectService` 和 `CharacterService` 使用 cache-aside 策略：先查询 `storage/SQLiteStore`，未命中时才访问 Bangumi，并把标准化摘要写回本地 SQLite。搜索结果同样会写入条目缓存；搜索关键词本身暂不缓存。

`MoeGirlService` 暂不写入 SQLite：它只把精确标题页或重定向页转换为现有摘要模型，并复用图片缓存。消歧义页、空正文页和搜索候选都不算命中，由 `QueryEngine` 继续触发兜底数据源。

## 查询源路由

`QueryEngine` 复用规划器的 `context_tags` 做轻量路由，不新增独立媒体类型字段：

- `Galgame` / `视觉小说`：萌娘百科精确页优先，未命中再查 Bangumi。
- `动画` / `番剧` / `动漫`：Bangumi 优先，空结果时萌娘百科精确页兜底。
- `角色`：萌娘百科精确页优先，未命中再查 Bangumi 角色搜索。
- 其他标签保留为上下文，不强行拒绝；默认继续走原有 Bangumi 查询路径。
