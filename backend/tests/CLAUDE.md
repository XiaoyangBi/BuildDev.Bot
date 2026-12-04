# backend/tests/
> L2 | 父级: ../../CLAUDE.md

## 成员清单

test_forget.py: 用临时档案验证遗忘预览、跨层清理、备份中断恢复和新对话的实际模型输入。

test_remote_mcp.py: 验证对话接入审批、远程会话与分页工具发现、导入、重连和停用。
test_public_research.py: 验证 GitHub 部分成功、TikHub 固定路由和 JSON-LD 读取，不访问付费数据。
test_chat_browser.py: 临时 Host 与 Chrome 验证新建复用、选摘转交、来源删除、主对话保护与监控计划审批入口。BUILDDEV_BROWSER_QA 控制运行。
test_delivery_feedback.py: 验证设计规范只读分页、包内回执、账户隔离与版本保留数据；覆盖建议反馈与评论审批。
test_memory_and_proactive.py: 使用临时 SQLite 数据验证记忆召回审计、档案导入去重、主动提醒静默与频率上限
test_session_work.py: 临时 Host 验证调度、HTTP 回执、目标修订、Demo 下载与跨会话记忆。检查消息修改与撤回、内置 Skills 的发现、覆盖、停用与配套资源，以及迟到投递和升级后的持久化引用。可指定 BUILDDEV_TEST_CHROMIUM 点击固定样例。不调用远程模型。

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
