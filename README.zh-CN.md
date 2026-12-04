# BuildDev.Bot

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square)](backend/pyproject.toml) [![Code · MIT](https://img.shields.io/badge/code-MIT-39794D?style=flat-square)](LICENSE) [![Memory · noncommercial](https://img.shields.io/badge/memory-noncommercial-895731?style=flat-square)](LICENSES/MEMORY.md) [![Evaluation · sources](https://img.shields.io/badge/evals-sources-52667C?style=flat-square)](backend/evals/README.md)

[English](README.md) · **简体中文**

> 给开发者的本地优先个人 Agent。它能记住约定、自动处理任务，每一步都可追溯。

**目录** · [产品概览](#产品概览) · [工作区实览](#工作区实览) · [快速开始](#快速开始) · [目标提醒](#目标提醒) · [评测](#评测) · [许可证](#许可证)

## 产品概览

把失败的测试日志发到对话里，让 BuildDev.Bot 帮你找出第一个失败点。它在后台读文件、验证修复时，你可以继续聊。过几天再回来，项目简报会告诉你哪些任务有了结果，哪些决定还在等你。

| 试试这样说 | 接下来会发生什么 |
| --- | --- |
| “记住，这个仓库用 pnpm。” | 选择适用范围，核对并确认这条约定。以后在这个范围内聊天，助手可以沿用它，也可以带你找到当时的原话。 |
| “帮我盯着这个 GitHub Issue，出现阻塞时提醒我。” | 附上链接并批准关注。本机 Host 会定期检查标签，同一轮阻塞默认只提醒一次。阻塞解除后，旧建议会撤下。 |
| `/demo 做一个缺陷看板，可以按状态筛选。` | 批准写入和发布后，直接从对话卡片打开 Mini App。以后也可以从「应用」页打开后续版本。 |

## 工作区实览

**1. 把证据一起发过来。** 截图和测试日志可以放进同一条消息。发送前，输入框里能看到图片缩略图和附件名。

![输入框内同时显示一张图片和一份测试日志](docs/images/attachments.png)

**2. 顺着回答找到原文。** 这次失败来自时区差异。展开回答下方的工具结果，就能看到助手据此判断的日志。

![助手指出失败断言的时区差异，下方展开了它读取的日志](docs/images/workspace.png)

**3. 打开交付物，直接试用。** 图中的羽毛球记账本从对话卡片打开。你可以填一场球的记录、提出修改，或下载源码。

![Mini App 预览中的羽毛球记账本，上方展示场次汇总，下方可以录入新场次](docs/images/mini-app.png)

## 快速开始

Windows 桌面版需要 Python 3.11+、Node.js 20+ 和 npm。在仓库根目录运行以下命令。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

打开「设置」，选择模型并填写 API Key。体验浏览器版时，可在同一目录运行 `docker compose up --build -d`，再打开[本机工作区](http://127.0.0.1:8765)。聊天、记忆和运行记录保存在本机。使用远程模型或联网工具时，相应的上下文或参数会发送给所选服务。运行代码需要准备本机沙箱。[沙箱配置](docs/guide.md#本机后台代码执行)

## 目标提醒

在「工作台 → 数值目标与提醒」设置指标、目标值和静默时段。每条观测都带有来源和有效期。助手可以保持沉默、安排复查，或发出提醒。展开决策记录可以看到是什么唤醒了它、当时用了哪些依据和规则，以及打算何时再看。例如构建队列超限时，先等十分钟。其间队列恢复，助手就保持沉默；仍超限时，可以建议你指定的下一步、拟一份待确认计划，或按你预先给的授权创建本地待办。目标还可以关联已审核的全局记忆。约定被修订或归档后，助手会停止按旧约定介入。轮询和投递需要本机 Host 运行。

## 评测

评测说明列出了公开基准的选题范围、固定版本、离线记忆检查和复测命令。个人评测的输入由运行者在本机提供。[评测方法](backend/evals/README.md) · [结果与局限](backend/evals/REPORT.zh-CN.md) · [完整使用手册](docs/guide.md)

## 许可证

记忆系统以外的项目原创代码采用 [MIT 许可证](LICENSE)。记忆系统及其在共享文件中的实现**仅限非商业使用**。商业使用或商业分发记忆系统，须另行取得书面许可。第三方组件和评测数据沿用各自的条款。[记忆系统许可与范围](LICENSES/MEMORY.md) · [第三方声明](LICENSES/THIRD-PARTY.md)
