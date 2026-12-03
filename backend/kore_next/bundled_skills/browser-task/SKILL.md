---
name: browser-task
description: "在网页中查找信息、填写表单并核实结果"
description_en: "Navigate a website and verify a browser task"
---

# browser-task

先明确目标页面和完成条件。用 tool_catalog 查找 browser_use，打开目标后根据页面实际可见的链接、字段和按钮推进。表单先填写并核对摘要；遇到登录或须本人确认的操作，把当前页面交给用户。提交后读取页面回执和时间，结果不明时先查询记录。

消息通知、设备操作、网页检索与会话投递需要相应宿主能力。通过 tool_catalog 查找实际工具；跨用户投递需要已连接的服务。
