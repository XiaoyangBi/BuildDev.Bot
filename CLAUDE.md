# BuildDev.Bot - 面向开发者的本地优先个人 Agent

Python 3.11+ + FastAPI + Uvicorn + aiosqlite + Electron 33 + React 18 + TypeScript 5.6 + Vite 5 + TanStack Query 5

<directory>
backend/ - Python Host 服务，承载 Agent 主循环、记忆、主动提醒、Wiki、审批与沙箱 (2 子目录: kore_next, tests)
desktop/ - Electron 桌面端与前端工作台，含主进程与 React 视图层 (2 子目录: electron, src)
scripts/ - Windows 开发启动与 Docker 打包脚本
</directory>

<config>
Dockerfile - 多阶段镜像构建，打包前端静态资源与 Python 3.12 运行时
compose.yaml - 本机 Docker Compose 编排，仅映射 127.0.0.1:8765 与持久化命名卷
backend/pyproject.toml - Python 包元信息、依赖版本与 ruff/pytest 配置
backend/.env.example - 后端环境变量模板，供 start.ps1 冷启动复制
desktop/package.json - Electron/Vite/Vitest 脚本与前端依赖声明
.gitignore - 排除虚拟环境、node_modules、构建产物与本地数据库
</config>

## 应用设计与会话约定
制作 App 或 Demo 时先读 `backend/kore_next/ds-part1.md`、`ds-part2.md` 的目录，再读选中的 `DESIGN.md`。用户点名优先，否则按产品用途选一套。在项目 README 记录标识。改版沿用，不混搭其他规范。内置手记使用 `notion`。此约定不要求重绘宿主工作台。

普通副对话共享已审核记忆，不把聊天全文自动投递到主对话。目标子会话通过带来源的结果、问题和进展接续。定时任务沿用创建时绑定的源会话，不改投递目的地。

设计主动推送时，区分可浏览的发现卡、需要答复的会话消息与系统通知。候选必须能说明来源、为何现在值得关注、下一步是什么。状态失效应撤下候选；不为凑数推送。反馈不等于外部写操作授权。这是设计约束，不代表已有独立 Discover 信息流。

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
