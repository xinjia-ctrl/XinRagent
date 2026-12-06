# Python Agent 使用与对齐进度

## 最新验收（2026-12-06）

- 本地完整回归 202 passed、7 skipped；真实 PostgreSQL 独立验收库的 0001–0003 迁移成功，Agent HTTP 确认/恢复读取/防重复确认/追踪集成测试通过。集成测试的模型与工具为替身。
- 已增加 You.com 联网检索、LightRAG 图谱检索适配器、Skills 加载、运行追踪和用户会话统计。外部检索协议用 MockTransport 验证，未验证真实远端服务。
- Java IDEA 配置中的百炼账号真实聊天调用返回 HTTP 403；尚未获得提供方错误代码，不能判断具体原因。真实模型、Embedding、远端工具及浏览器 E2E 未完成。
- 百炼 text-embedding-v4 与 DeepSeek 已增加到候选配置；Embedding 必须显式选择已配置模型，禁止跨模型降级污染向量空间。已有索引切换模型时需要重建，不应仅修改配置。

配置项：`RAG_WEB_API_KEY`（You.com）、`RAG_GRAPH_URL`/`RAG_GRAPH_API_KEY`（LightRAG）、`AGENT_SKILLS_DIR`（默认相对后端目录的 skills）、`AI_DEEPSEEK_API_KEY`。不配置外部搜索服务时对应通道不发请求。
Skills 仅从受部署者管理的子目录 SKILL.md 加载，拒绝越界符号链接；使用 `skill_load` 工具按需读取。图谱 file_path 按 Java 的 collection_docId 编码识别归属，不能把 kb_hr 误匹配为 kb。
追踪接口 `/agent/v1/conversations/{id}/trace` 按用户隔离，保留最近 500 个事件及耗时；页面可查看。统计接口 `/agent/v1/dashboard` 只统计当前用户最近最多 100 个会话，不是全局管理仪表盘。

以下为前批实现说明，验证结果以本节为准。

## 启用

在 python-backend 中安装项目及开发依赖后执行 `python -m alembic upgrade head`，再启动后端。
本轮新增 0002（Agent 会话）和 0003（用户长期记忆）迁移；不要仅导入旧 schema_pg.sql 后直接运行 Agent。
前端登录后从知识问答页点击“切换到 Agent 助手”，或访问 `/agent`。
模型须支持 OpenAI 风格 tools/tool_calls；原有 RAG 问答保持独立。

## 本批完成

- Agent 页面：历史会话、任务输入、工具状态、同意/拒绝、停止、错误提示。
- 原生工具循环：知识检索及 MCP，默认 12 步、180 秒运行上限、单工具 30 秒。
- 确认：参数由后端保存，前端只发送会话 ID、确认 ID 和同意/拒绝。
- 远端 MCP 工具默认需要确认，不能靠冒用本地只读工具名称绕过确认。
- 用户长期记忆：页面中显式编辑、保存、清空；按用户隔离并跨会话注入。尚不自动提取用户记忆。
- 上下文压缩：达到字符预算 70% 后摘要较早完整轮次，保留最近两轮及工具调用/结果配对。原文归档仍可在历史会话查看。字符预算不是精确 token 预算。
- 异常恢复：用户显式结束失败、取消或已过期的运行；未知工具结果保留为未知，禁止自动重放。不是外部工具事务回滚。
- 混合检索：新增关键词通道，匹配中英文词及编号，和向量结果做 RRF。过滤已删除/禁用文档和分块；有知识库意图时限制范围。采用数据库包含匹配，不是 Elasticsearch/BM25，大库需要性能验证。

## 验证与未完成范围

后端回归、前端类型检查、Lint、生产构建通过；真实 PostgreSQL/模型/MCP/浏览器端到端仍未验收。SQLite 测试验证持久化语义，不替代 PostgreSQL 实际迁移验收。

尚未完全对齐 Java：自动长期记忆学习、全局 Agent 管理仪表盘与 OpenTelemetry 导出、多实例任务停止转发、精确 token 管理和复杂多模态入库。不要将本批描述为完整 Python 版 ragent。

现有向量/RAG 通道仍沿用项目的共享知识库语义；本批没有引入多租户知识库授权体系。
