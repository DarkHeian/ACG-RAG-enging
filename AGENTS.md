# 项目协作说明

- 本项目当前阶段只搭框架，不追求完整实现。
- 不要把 API Token 写进代码、测试、文档或提交记录；仅从 `.env` 读取。
- 新功能优先放在 `service`、`client`、`importer` 层，不要写死在 API route 里。
- 保持核心逻辑与 QQbot、Discord 等平台解耦；平台适配器应是未来的外层接入。
- 所有复杂功能先写 TODO 和接口，不要一次性实现。
- 项目代码、虚拟环境、数据库与输出遵循 `D:\\Codex\\` 存储规则。
- 项目虚拟环境：`D:\\Codex\\venvs\\acg-rag-engine\\`。
