---
name: integrate-builddev-bot
description: "为应用连接模型、存储、身份或 MCP 服务"
description_en: "Integrate model, storage or MCP capabilities"
---

# integrate-builddev-bot

先确认应用需要的具体能力、现有连接和数据边界。查 tool_catalog 与 mcp_servers，使用已授权接口最小化读写。把配置留在服务端，区分未配置、无权限和服务不可用。用一次真实请求覆盖成功和失败状态，再连入界面。
