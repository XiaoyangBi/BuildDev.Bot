# BuildDev.Bot

给开发者的本地优先个人 Agent。把测试日志发给它，一边聊，一边让它在后台查问题。过几天再回来，项目简报会告诉你有哪些结果可以看、哪些决定还在等你。

[快速开始](#快速开始) · [使用手册](docs/guide.md) · [评测方法与结果](backend/evals/README.md)

![BuildDev.Bot 工作区。助手从测试日志中找出时区差异，对话下方可展开它读取的日志原文。](docs/images/workspace.png)

## 快速开始

**Windows 桌面版**需要 Python 3.11+、Node.js 20+ 和 npm。克隆仓库后，在仓库根目录运行以下命令即可启动。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

打开「设置」配置模型和 API Key，再把一份测试日志拖入对话框。需要运行代码时，先准备好本机沙箱。[沙箱配置](docs/guide.md#本机后台代码执行)

<details>
<summary>用 Docker Compose 打开浏览器版</summary>

在仓库根目录运行 `docker compose up --build -d`，然后打开 [本机工作区](http://127.0.0.1:8765) 配置模型。数据保存在本机命名卷中。[部署说明](docs/guide.md#docker-本机部署)

</details>

## 试试这三句话

| 你可以说 | 接下来会发生什么 |
| --- | --- |
| 记住：这个仓库用 pnpm。 | 选择适用范围并确认。下次讨论这个仓库时，助手可以沿用这条约定。 |
| 帮我盯着这个 GitHub Issue，出现阻塞时提醒我。 | 带上 Issue 链接并批准关注。本机服务会定期检查阻塞标签，同一轮阻塞默认只提醒一次。阻塞解除后，旧建议会撤下。 |
| `/demo 做一个缺陷看板，可以添加缺陷、按状态筛选。` | 批准写入和发布后，在对话里就能打开看板、试用并提出修改，也可以从「应用」重新打开。 |

记忆、聊天和运行记录保存在本机。使用远程模型或联网工具时，相应的上下文或参数会发送给所选服务。想核对一次回答用了哪些记忆、读过哪些文件，可以打开该次运行的 Trace。
