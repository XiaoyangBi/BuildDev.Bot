---
name: social-media-search
description: "检索公开或已授权的社交动态"
description_en: "Find relevant social posts and public updates"
---

# social-media-search

列出主题、时间范围和平台。优先使用 social_read 或已授权搜索连接器；公共页面可用 web_search。保留原帖地址、作者、日期和原文依据，合并转载，区分观点与事件，说明覆盖范围。

消息通知、设备操作、网页检索与会话投递需要相应宿主能力。通过 tool_catalog 查找实际工具；跨用户投递需要已连接的服务。

## 配套资料

用 skill_resource_read 按相对路径查阅资料。使用模板或脚本时，用 skill_resource_copy 将原文件复制到工作区，保留文件间的相对路径。

- references/workflow.md
