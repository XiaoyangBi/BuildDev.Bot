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

以下截图均取自运行中的本地工作区，使用演示数据。

**从失败的测试追到原文。** 截图和日志可以放进同一条消息。展开回答下方的来源，就能核对助手据以判断时区差异的两行时间戳。[查看附件输入框](docs/images/attachments.png)

![助手从测试日志中找出失败断言的时区差异](docs/images/workspace.png)

**查看一次模型调用读了什么。** 打开运行详情，可看到会话消息、工具结果、系统指令和工具定义分别占了多少输入。选择另一个步骤，可以比较上下文的变化。

![运行详情展示两次模型调用的上下文构成和 Token 估算](docs/images/run-context.png)

**打开交付物，直接试用。** 在 Mini App 预览里新增缺陷、切换状态、筛选看板。图中的示例使用与 `/demo` 交付相同的四文件包。

![可交互的缺陷看板，按待处理、进行中、已解决分栏，支持状态筛选](docs/images/demo-bug-board.png)

**看清助手记住了什么。** 个人档案按来源保留开发偏好和项目事实。新提出的约定会进入单独的审核页，确认后才能用于后续回答。

![个人档案中的示例开发偏好与当前项目](docs/images/memory-profile.png)

<details>
<summary>查看记忆审核清单</summary>

![一条待确认的测试约定，五项审核条件已核对一项](docs/images/memory-review.png)

</details>

**喝一口 Dirty，专注一刻钟。** 点一下咖啡桌宠就能开启 15 分钟计时。桌宠随桌面工作区打开和关闭。

![冰博克桌宠展开专注面板，显示「专注 15 分钟」按钮](docs/images/coffee-focus.png)

## 快速开始

Windows 桌面版需要 Python 3.11+、Node.js 20+ 和 npm。在仓库根目录运行以下命令。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

打开「设置」，选择模型并填写 API Key。体验浏览器版时，可在同一目录运行 `docker compose up --build -d`，再打开[本机工作区](http://127.0.0.1:8765)。聊天、记忆和运行记录保存在本机。使用远程模型或联网工具时，相应的上下文或参数会发送给所选服务。运行代码需要准备本机沙箱。[沙箱配置](docs/guide.md#本机后台代码执行)

## 目标提醒

在「工作台 → 数值目标与提醒」设置指标、目标值和静默时段。每条观测都带有来源和有效期。助手可以保持沉默、安排复查，或发出提醒。展开决策记录可以看到是什么唤醒了它、当时用了哪些依据和规则，以及打算何时再看。例如构建队列超限时，先等十分钟。其间队列恢复，助手就保持沉默；仍超限时，可以建议你指定的下一步、拟一份待确认计划，或按你预先给的授权创建本地待办。目标还可以关联已审核的全局记忆。约定被修订或归档后，助手会停止按旧约定介入。轮询和投递需要本机 Host 运行。

[跟着手册设置一个构建队列提醒](docs/guide.md#目标提醒)

![队列超限后安排复查，记录里可以核对依据和下次复查时间](docs/images/goal-recheck.png)

## 评测

评测说明列出了公开基准的选题范围、固定版本、离线记忆检查和复测命令。个人评测的输入由运行者在本机提供。[评测方法](backend/evals/README.md) · [结果与局限](backend/evals/REPORT.zh-CN.md) · [完整使用手册](docs/guide.md)

## 许可证

记忆系统以外的项目原创代码采用 [MIT 许可证](LICENSE)。记忆系统及其在共享文件中的实现**仅限非商业使用**。商业使用或商业分发记忆系统，须另行取得书面许可。第三方组件和评测数据沿用各自的条款。[记忆系统许可与范围](LICENSES/MEMORY.md) · [第三方声明](LICENSES/THIRD-PARTY.md)
