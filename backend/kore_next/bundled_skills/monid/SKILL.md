---
name: monid
description: "查找适合任务的工具及其输入结构"
description_en: "Discover tools, schemas and available actions"
---

# monid

把任务拆成资源、动作和输入。先用 tool_catalog 搜索，查 mcp_servers 确认运行状态；若用户已连接 Monid，也可通过其实际列出的发现接口查询。阅读 schema，用最小范围操作验证，保留返回的记录标识。

消息通知、设备操作、网页检索与会话投递需要相应宿主能力。通过 tool_catalog 查找实际工具；跨用户投递需要已连接的服务。
