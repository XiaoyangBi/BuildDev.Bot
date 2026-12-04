# BuildDev.Bot 使用手册

[返回项目首页](../README.zh-CN.md)

文中的命令从仓库根目录开始执行。

## 功能

- 对话与多步工具执行，支持流式回答、推理片段、工具状态、普通模式和无副作用计划模式
- 每个模型步骤的上下文预算检查、长工具结果压缩、滚动摘要，以及核心记忆/任务/Skill 上下文注入
- Run 生命周期、检查点、中断、恢复、用量统计、证据存档与完整 Trace；可按需查看持久化的模型输入和工具声明
- 敏感工具操作审批，电脑操作提供独立置顶审批窗口
- 一次性、间隔与 Cron 自动化
- 文件与 URL 交付物发布、预览和下载
- 在消息输入框粘贴截图或复制的文件，可预览、移除，再随消息发送。每条最多 8 个附件，合计 8 MB。
- Electron 桌面版打开后，点一下冰博克桌宠「小博克」可以开始 15 分钟专注。杯子会显示倒计时，到点提醒休息，再点可以提前结束。拖动可以换位置，关闭主窗口时桌宠和计时一起结束。
- 等待追问答复时可以切换执行或计划模式。发送答复后，当前任务在选定模式下继续。对话两侧的分隔线可以拖动，也可以用方向键调整宽度。
- 已发布的静态 Mini App 可从对话、项目接续简报、应用库和发现页直接打开试用。源码 ZIP 可另行下载。跟踪项目的应用可查看项目记录，并把跟进操作交给助手。
- 长期记忆、核心记忆、运行后反思、容量维护、跨会话消息搜索，以及带步骤的持续任务
- Skill 安装、启停、删除、扩展预览导入和“重复成功任务 → 待审核 Skill 候选”学习闭环
- 在对话中提供 MCP 服务名称和远程 HTTPS 地址或本地 stdio 启动命令，批准后即可查看握手结果和工具列表。设置 → MCP 支持手动配置、启停和重连。远程 Streamable HTTP 当前支持免认证端点。本地服务沿用工作区约束和 macOS Seatbelt 策略。
- OpenAI、DeepSeek、Qwen 和 Anthropic 模型配置
- macOS 应用观察、截图、可访问性元素树、元素引用点击、输入、按键、滚动、应用/窗口聚焦
- Computer Run 独占租约、Session 校验与过期 Observation 拒绝机制

## 在聊天里交付产品 Demo

在执行模式输入 `/demo 做一个缺陷看板，能创建缺陷、筛选状态、标记已解决。` 批准工作区写入和发布后，从对话中的交付卡打开 Mini App，也可以单独下载 ZIP 并在浏览器打开 `index.html`。同会话、同项目目录重新发布时，交付卡显示最新版本和编号。

这个流程借鉴 [Aider 的编辑、检查、修复循环](https://aider.chat/docs/usage/lint-test.html)，不依赖 Aider CLI。`demo_publish` 只打包指定目录中的 `index.html`、`style.css`、`app.js` 和 `README.md`。入口引用错误会返回给模型修复。有 Node 时检查 JavaScript 语法；没有 Node 时回执明确标记未检查。交互验收步骤写入 README；发布不等于浏览器测试通过。此路径针对无需构建的静态前端原型，不部署后端服务。

两种交付的检查结果都写入 ZIP 内的 `ACCEPTANCE.md`，同时进入发布工具回执。`/demo` 的交互步骤可在 Mini App 预览中手动验收。`/app` 先在临时目录从 ZIP 调用独立启动入口，使用 Host 现有依赖检查首页、匿名访问限制、注册登录及 SQLite 写入回读。通过后才启动或复用本机预览并发布。检查失败不替换上一版。此流程不验证全新环境安装、真实录音或识别质量。

## 开发者首次引导与公开数据

在执行模式输入「记住：这个仓库用 pnpm」，选择当前工作区或仅此会话，然后在原话下核对并启用。新会话会按范围召回已确认的约定。回答下方可查看本次提供给助手的记忆、定位原话或提交修订。记忆库的待审核页也能直接审核候选。

主对话的可选 GitHub 导入入口接受 GitHub 用户名和一个可选 HTTPS 主页。跳过不会发起抓取。确认后在对话中查看带来源的摘要，再决定哪些事实需要记住。GitHub 读取公开资料及最近更新的最多十个公开仓库。优先使用 Composio 托管 OAuth（配置 `COMPOSIO_API_KEY` 后，引导卡显示一键授权链接，token 由 Composio 保管，本应用不接触）；未配置 Composio 时回退匿名或 `BUILDDEV_GITHUB_TOKEN`。无需提供 GitHub 密码。

普通网页优先读取静态正文；遇到短页面时尝试读取公开 JSON-LD，不执行网页脚本。在普通模式请求「搜小红书上的开发工具」。首次查询在审批卡内填写 TikHub API Key，允许后继续原查询。密钥仅在当前 Host 进程保留，不必重启。已有 `TIKHUB_API_KEY` 则无需填写。每次外发仍需单独确认，服务商可能计费。

当前接线：小红书、抖音、快手、B 站、微博、X、TikTok、Instagram、Reddit、LinkedIn、Threads 具备搜索和后续读取入口，但各自的 `detail` 类型不同（例如 LinkedIn 搜职位、读个人主页）。知乎、西瓜视频、皮皮虾、Lemon8 支持搜索和特定详情。微信搜一搜支持搜索，公众号支持文章链接，视频号与今日头条支持凭内容 ID 读详情和评论。仅返回接口实际提供的字段和限量样本；未覆盖所有搜索类别、分页、字幕和指标。优酷、Facebook、Pinterest、Rumble 尚未接入。接口以 [TikHub 官方文档](https://api.tikhub.io/) 为准。

## 目标提醒

假设你希望构建队列维持在 5 个任务以内，并愿意给短暂拥堵留出 10 分钟。可以在「工作台 → 数值目标与提醒」用下面的例子试一次。

1. 选择「创建目标」，目标名称填「构建队列」，观测键填 `build_queue`，条件选「不超过」，目标值填 `5`。
2. 把「介入前等待」设为 `10` 分钟。「触发后」选择「发提醒」。想让助手多做一步，可以改选「建议下一步」「提交计划，等我确认」或「直接创建本地待办」，并写下具体跟进事项，例如「检查等待时间最长的构建」。待确认的计划可以在对应对话中批准启动。
3. 核对时区、静默时段、提醒冷却时间和每日上限，再保存目标。要在白天立即演练，可将静默开始和结束设为同一时刻。若目标依赖某条已审核的全局约定，也可以在创建时关联它；约定变更或归档后，后续判断会停止按旧约定介入。
4. 在目标卡上录入当前值 `12`、来源 `CI queue`、有效分钟 `30`，点「记录并评估」。在「最近决策 → 判断依据」可以看到触发时间、观测来源、有效期和下次复查时间。10 分钟内再录入 `3`，就能看到目标恢复，本轮等待结束。

![构建队列超限后的决策详情，显示读数、来源、有效期和十分钟后的复查时间](images/goal-recheck.png)

手动目标只使用你录入的读数及其有效期。若要定期获取新值，可在对话中提供公开 HTTPS 来源和可核对的条件，批准创建监控后由 Host 轮询。复查安排保存在本机，Host 重新启动后会处理到期的复查。过期的手动读数不会触发提醒。目标卡上的「暂停目标」可暂时停用并取消当前等待，「停止监控」用于结束该目标。

## 知识与任务约束

输入草稿按会话保存在本机。计划模式生成的待确认计划在重新打开会话时仍可操作。「确认并开始执行」在当前会话创建一次执行记录。

聊天侧栏和命令面板共用新建规则：最新普通会话无消息且无运行记录时，打开它并提示，不再创建空会话。普通会话可从列表或标题栏确认删除；项目主对话保留。删除聊天不等于清除长期记忆或运行审计。

副对话中点击「转到主对话」，只转交选中消息的前 2000 字符。重复转交不重复投递，不启动模型。删除来源会话会保留已转交的摘录，不再显示来源按钮。

主对话标题下可展开「项目接续简报」。它只读取主对话的活动子目标，先列最近一次运行失败的目标，再列等用户回复、正在运行和其余进展。每条可打开子会话；有运行记录时可直接查看 Trace。展开不消耗模型额度。

普通模式输入 `/app 做一本可以登录、录音和保存的语音手记`。批准后从交付卡打开本机预览，或下载独立 Python 源码包。同会话同项目复用 SQLite；版本更新不把账户、会话令牌、录音或手记打进包。首次端侧转写可能需要下载模型。预览仅绑定 Host 所在机器的回环地址，容器内 Host 请使用下载包在桌面启动。首个全栈模板是语音手记，不提供任意生成代码的宿主执行或公网部署。

项目跟进示例：「关注 `owner/repo` 的第 42 个 Issue，发现明确阻塞时提醒我」。批准后 Host 每 15 分钟读取该条 Issue 或 PR；仅 `blocked`、`blocker`、`status: blocked`、`阻塞` 标签触发建议。同一段连续阻塞只提醒一次，无关评论不重复投递，也不单独发送系统通知。选择明天提醒可在 24 小时后再次投递；不相关停止提醒。发现标签解除、条目关闭，或用户要求「停止关注 `owner/repo` #42」时，当前建议失效，历史消息保留。公开项目读取无需凭据。私库读取、评论回写使用 Host 环境变量 `BUILDDEV_GITHUB_TOKEN`，仅授予指定仓库所需权限，勿在对话中粘贴令牌。发表评论必须另行确认目标及正文。反馈采纳不会自动评论。

**项目主对话。** Host 启动时确保存在一个不可删除的置顶会话。在此要求拆分项目，批准 `goal_create` 后启动独立子 Run，最多三个同时执行。普通会话创建目标不会自动启动子 Run。子会话的笔记、问题、结果和运行回执写回主对话，可跳转查看来源。主 Agent 下次回答时同时读取项目状态与已确认记忆。回传本身不触发模型请求。停滞超过一天的活动项目可触发提醒。默认每个修订只提醒一次；明确选择明天提醒可再次投递。全部停滞提醒每天最多一条；不相关会静默该目标。仅在 Host 运行时检查。

**从一句话到定时回传。** 普通模式下，“每周五 17:00（上海时间）检查测试”会引导模型调用 `automation_create`，工具负责审批。Host 从当前 Run 绑定源会话。指令可直接提供，也可从工作区 `instruction_file` 读取，限制 5000 字符。界面根据所填时区预览一次性时间及 UTC 对照，遇到夏令时跳过或重复的时刻会要求重新选择。RPC 的一次性时间必须含偏移，Cron 必须五段，各类调度字段不能混用。

任务写入时，SQLite 在同一事务预建带 Run ID 的 `queued` 班次。领取时创建独立会话，并预排下一班；不复制原对话。默认离线后补跑一次，`misfire_policy=skip` 则跳过迟到超过 60 秒的班次。Host 须运行才能触发。自动化详情支持按班次状态筛选。

执行结束只请求一次本机 `POST /internal/session-prompt`。Host 使用进程内令牌认证，按 Run ID 去重。回执须匹配源会话，未知结果不自动重试。子进程可读 `BUILDDEV_BOT_AGENT_SESSION_ID`、`BUILDDEV_BOT_TASK_SOURCE_SESSION_ID`、`BUILDDEV_BOT_TASK_NAME` 和服务器地址；不继承投递令牌。

**目标不是闹钟。** `goal_create` 创建目标会话和 `workspace/goals/<id>/`。`goal_update` 写笔记、发问题或交付结果，每次递增 revision。目标事件与定时回传共用消息存储协议；同一 Host 内的目标写入与投递共享 SQLite 事务。

**记忆例行工作。** 在对话里要求夜间复盘或订阅指定公开页面，Agent 可调用 `memory_routine_create`。按指定时区，复盘在 02:00 读取源会话近 24 小时的用户发言；外部观察在 08:00 检查指定 URL。两者都需批准创建，默认不启用。复盘想法与隐含目标不会进入每轮注入的用户事实摘要。

- Agent 写入的长期记忆、运行后反思和重复成功任务提取的 Skill 均先生成候选。设置页提供来源、适用范围、敏感信息和提示词注入检查清单；人工确认前，候选不会进入模型上下文。升级前已有的未审核记忆会转为候选，原内容保留。
- 长期记忆保存在数据目录的 `memory/*.md`，启动时可从 Markdown 重建 SQLite 检索索引。每个 Run 根据当前请求、近期用户消息和活动任务召回最多 5 条已审核摘要，完整内容由 `memory_read` 按需读取。默认使用本地 FTS5；配置 `KORENEXT_MEMORY_EMBEDDING_MODEL`、`KORENEXT_MEMORY_EMBEDDING_BASE_URL` 和 `KORENEXT_MEMORY_EMBEDDING_API_KEY` 后，增加向量召回并用 RRF 合并排序。启用后，已审核记忆的标题、摘要和正文会发送给所配置的嵌入服务；含个人信息时应配置本地服务。向量服务失败时降级为 FTS5，不阻断 Run。旧版 SQLite 记忆首次启动会导出 Markdown。
- 核心记忆保存在数据目录的 `memory/CORE.md`，与普通记忆一同持久化；升级时会从旧数据库迁移。
- 项目 Wiki 记录带来源的项目事实和历史经验。文件来源必须位于 Agent 工作区且文件存在，Run 来源必须能找到对应记录。Wiki 只向模型展示已审核条目的索引，正文通过 `wiki_read` 按需读取。
- Wiki、记忆和 Skill 可以隔离；隔离后不再进入后续 Run 的上下文。Wiki 与记忆的修订会保留旧版并建立替代关系；Skill 安装会保存版本，可在设置页恢复为一个新版本。自动敏感信息与提示词注入检查只覆盖明显模式，仍需人工核查事实和上下文。
- Task Spec 记录目标、约束和验收条件。Run 开始时绑定一个 Spec 版本；Agent 的 `task_update` 不能改动这些字段，用户可在设置页创建新版本。已有 Run 保持原版本，后续 Run 绑定最新版本。

Host 暴露 `GET /health`、`WS /rpc`、截图读取和 artifact 下载接口。业务操作均通过 JSON-RPC 完成。

## 源码导读

代码中的关键决策点已加中文注释。建议按下面的顺序阅读：

1. `backend/kore_next/application.py`：Run 主循环、事件、审批、中断与恢复。
2. `backend/kore_next/agent.py` 和 `context.py`：模型调用、工具执行与上下文预算。
3. `backend/kore_next/database.py`、`checkpoint.py` 和 `runtime_policy.py`：持久化、检查点与运行边界。
4. `backend/kore_next/memory.py`、`wiki.py`、`tasks.py` 和 `skill_learning.py`：长期知识、任务规格与 Skill 候选审核。
5. `backend/kore_next/permissions.py`、`sandbox.py` 和 `computer.py`：敏感工具授权、子进程隔离与桌面控制。
6. `desktop/src/rpc.ts`、`liveState.ts`、`domain/status.ts`、`App.tsx` 与 `pages/`：桌面端通信、流式状态、统一状态域与分层页面入口。

## Docker 本机部署

需要 Docker Engine 和 Compose。在项目根目录执行：

```bash
docker compose up --build -d
```

启动后打开 <http://127.0.0.1:8765>，在设置页配置模型密钥。也可以在项目根目录创建 `.env`，写入 `KORENEXT_PROVIDER`、`KORENEXT_MODEL`、`KORENEXT_API_KEY` 和 `KORENEXT_BASE_URL`，再启动 Compose。查看状态和日志：

```bash
docker compose ps
docker compose logs -f koreagent
```

容器使用命名卷保存数据库、工作区和用户 Skill。`docker compose down` 不会删除这些卷。端口只映射到宿主机的 `127.0.0.1:8765`

## Windows 开发启动

需要 Python 3.11+、Node.js 20+ 和 npm。在 PowerShell 中执行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\start.ps1
```

也可以分别启动：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m kore_next.server

cd ..\desktop
npm install
npm run electron:dev
```

新安装在 `backend/.builddev-bot/` 保存 `builddev-bot.db`、记忆和交付物；个人技能目录为 `~/.builddev-bot/skills`。已有安装继续使用原目录和数据库，不移动历史数据。`KORENEXT_DATA_DIR` 等环境变量仍可覆盖路径。

「设置 → 外观与语言」支持跟随系统、浅色和深色。侧栏语言按钮可以在对话中切换中文和 English，保留正在编辑的消息。语言设置不翻译会话、工具参数或模型输出。

「运行 → 选择一次运行 → 导出 Trace」下载本地 JSON 快照，包含事件和用量，不受当前筛选条件影响。运行中导出的快照不含之后发生的事件。文件未脱敏，分享前请检查。

在「设置 → Host 运行态 → 单次运行预算」可调整主模型累计输入与输出上限。默认 100,000,000 Token。保存到本地数据库后，从下一次运行生效，80% 预警、90% 收尾；不改变上下文窗口、调用次数或步骤限制。旧 Run 的终止状态不会改变。

如果 `backend/.env` 不存在，启动脚本会从 `.env.example` 创建一个空白文件，不会覆盖已有配置。Qwen 可在应用“设置”页面直接配置，也可以填写：

```dotenv
KORENEXT_PROVIDER=qwen
KORENEXT_MODEL=qwen-plus
KORENEXT_API_KEY=sk-你的密钥
KORENEXT_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

已构建的桌面版可在 Host 启动后从 desktop 执行 npm run electron 打开。开发脚本 electron:dev 继续使用 Vite 热更新。

### 本机后台代码执行

Windows 或 Linux 上，启动本机 Podman（Windows 使用 Podman machine）或 Docker 的 Linux 引擎，准备一次运行镜像。

```powershell
podman pull docker.io/library/python:3.12-slim
```

使用 Docker 时将上述命令中的 `podman` 换成 `docker`。「设置 → Host 运行态」显示探测到的沙箱。默认优先探测 Podman，也可通过 `KORENEXT_SANDBOX_ENGINE=podman` 或 `docker` 指定。需要额外依赖时，预先构建可信本机镜像，再将 `KORENEXT_SANDBOX_IMAGE` 设为其镜像名。

桌面会话收到请求后先显示简短回应和表情。经审批的命令在一次性容器里运行，当前任务工作区挂载到 `/workspace`，临时目录随容器释放。命令默认断网，限时 120 秒，可在对话中中断。切换页面或断开窗口连接时，正在运行的 Host 继续执行并保存结果。

## 验证

```powershell
cd backend
.\.venv\Scripts\python -m compileall -q kore_next
# 如已安装 ruff，可执行：ruff check .

cd ..\desktop
npm test
npm run typecheck
npm run build
```

## 基准评测

评测入口为 `backend/kore_next/benchmark.py`。它从 Hugging Face 读取 SWE-bench Verified 的 `test` 或 FeatureBench v1.1 的 `fast` 分片，每题启动一次性 Docker 容器，调用 KoreAgent，收集补丁并写出预测 JSONL。评分仍交给两个基准的官方评测器。不要将 `KORENEXT_BENCHMARK_CONTAINER=true` 用于日常服务容器；该模式只为一次性题目容器开启 Shell 和文件写入。

主机需要 Docker、Python 3.11+ 和 `datasets`。先构建现有 Dockerfile，并设置模型配置：

```powershell
docker build -t koreagent:benchmark .
python -m pip install datasets
$env:KORENEXT_PROVIDER = "openai"
$env:KORENEXT_MODEL = "你的模型名"
$env:KORENEXT_API_KEY = "你的密钥"
$env:KORENEXT_BASE_URL = "https://api.openai.com/v1"
```

从仓库根目录先各跑一题，确认推理和评分环境：

```powershell
$env:PYTHONPATH = "backend"
python -m kore_next.benchmark swebench --instance-id sympy__sympy-20590 --output runs/swe-smoke.jsonl
python -m kore_next.benchmark featurebench --limit 1 --output runs/feature-smoke.jsonl
```

全部题目去掉 `--instance-id` 或 `--limit`。SWE-bench 的预测文件可交给 `swebench eval verified -p runs/swe-smoke.jsonl --run-id koreagent-smoke -j 1`；FeatureBench 的预测文件可交给 `fb eval -p runs/feature-smoke.jsonl --split fast --data-version v1.1`。
