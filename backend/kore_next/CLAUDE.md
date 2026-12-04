# backend/kore_next/
> L2 | 父级: ../../CLAUDE.md

## 成员清单
forget.py: 本机遗忘的范围预览、来源追踪、清理复核，以及数据库和 Markdown 间的中断恢复。
profile_research.py: 首次引导读取 GitHub 公开仓库和个人主页，提取可追溯的开发者档案事实。
profile_discovery.py: 从当前有效的公开资料推导首个行动与阅读主题，供对话和发现共用。
__init__.py: 声明 kore_next 包身份与版本，作为独立实现的 KoreAgent Next 宿主入口
questions.py: 将等待决定的问题保存在会话中，答复回到原工具调用。
steering.py: 协调模型流、工具执行和用户插话的异步交接。
agent.py: 模型与工具边界层。ToolExecutor 检查模式与审批，提供只读规范目录和 Demo 回执。
builtin_skills.py、bundled_skills/：索引随 Host 分发的 Skills。模型按需读取正文和资料，可将模板复制到工作区。
design_library.py: 按精确标识分页读取两卷规范。模型不接触宿主文件路径。
ds-part1.md: 设计系统原文上卷，收录 airbnb 至 nike。
ds-part2.md: 设计系统原文下卷，收录 nintendo-2001 至 zapier。
demo.py: 校验入口引用与可选脚本语法。源码包保留实际检查清单。
app_delivery.py: 验收可信模板 ZIP 后才开放预览。预览复用项目库，测试库不进入交付包。
bundle_probe.py: 在独立解释器调用下载包入口。以临时账户验证匿名拒绝、登录和记录回读。
record_app.py: 独立账户、用户隔离的 SQLite 手记及认证后的本机转写。支持 Markdown 导出。
record_page.html: notion 风格的手记界面。英文 UI、首访 onboarding、转写加载动画、录音转写只进入草稿，手动保存后刷新个人记录。
github_work.py: 按连续阻塞去重。解除阻塞或取消关注使当前卡失效。评论需要独立审批。
github_composio.py: Composio 托管的 GitHub OAuth 连接器。生成授权链接、检查连接状态、代理 GitHub REST API，凭证不经过本应用。
public_research.py: 优先走 Composio GitHub 连接，回退匿名或 BUILDDEV_GITHUB_TOKEN。TikHub 固定接口返回社媒结果。解析网页公开 JSON-LD，不执行脚本。
artifact_versions.py: 按会话和项目替换托管 ZIP。用工具回执识别历史版本。
application.py: Host 编排总入口。Application 装配记忆审计与主动提醒等子系统，向 server 暴露 RPC 路由方法
project_brief.py: 从项目主对话和直属任务汇总待决定事项与正式交付；按原始交付记录持久化已看状态。
session_work.py: 主会话汇集子目标修订。按来源消息键幂等转交摘录。简报按阻塞与待答优先，停滞提醒遵循频控。
server.py: FastAPI HTTP/WebSocket 服务层。装配 Application 生命周期、注册 RPC 路由、维护前端连接并广播事件
cli.py: 命令行入口。提供 chat 交互与 serve 服务两种模式
config.py: 从环境读取模型、路径与启动预算。新安装使用品牌路径，旧安装沿用原库。
dictation.py: 校验听写 RPC 音频，后台线程串行运行端侧推理。兼容原 HTTP 接口。
database.py: SQLite 异步访问层。v9 迁移清理旧跳转。删除会话和迟到投递均在写入时移除失效引用，保留通知正文。
context.py: 模型输入上下文预算层。TokenEstimator 快速估算，ContextManager 压缩输入并携带记忆召回报告进入 Trace
checkpoint.py: CheckpointStore 持久化 Run 在模型请求边界的快照，支持失败恢复与克隆
evidence.py: EvidenceStore 保存工具调用证据。以哈希校验原始输出，支持按 Run 与类型检索
run_insights.py: 按步骤汇总主模型用量。新 Run 按启动事件中的预算快照展示。
runtime_policy.py: RunBudget 与分级预算策略。按累计 token 与模型调用次数给出三级预算决策
permissions.py: PermissionRuleStore 按工具参数的 HMAC 签名匹配持久授权规则，不明文保存敏感参数
secrets.py: SecretStore 用 Keychain 或 DPAPI 安全保存凭据，支持从环境变量回退
sandbox.py: 校验子进程目录、环境与隔离策略。工具目录与 Host 使用同一工作区能力探测。
container_shell.py: 探测本机 Podman/Docker 镜像，在受限容器中执行已审批命令并收回超时或取消的容器。
chat_receipt.py: 根据用户文字和任务生成即时回应，表情挂在原消息气泡。
mcp.py: 管理 stdio 和远程 MCP 的连接、工具发现、权限与调用。
mcp_http.py: Streamable HTTP 握手、会话、分页工具目录与 JSON/SSE 响应。
network_policy.py: HTTP 工具和远程 MCP 共用的公网目的地址校验。
computer.py: ComputerClient 经本地辅助子进程执行桌面自动化，独占 Run 控制权并上报观察
computer_guard.py: ComputerStagnationGuard 检测桌面自动化的连续失败与画面停滞，触发运行时策略止损
memory.py: MemoryService 编排候选审核、版本修订、归档、召回审计与 profile.md 章节导入
memory_profile.py: 校验写入事实可回读。摘要按日期选取有效事实，轮流给三个主题分配字符。观察与假设不注入。
memory_store.py: MemoryMarkdownStore 以 Markdown 加 front matter 作记忆真相源，SQLite 为可重建投影
memory_search.py: EmbeddingAdapter 协议与 OpenAI 兼容实现，MemorySearch 合并 FTS/向量排名并报告命中来源
proactive.py: ProactiveService 持久化数值目标和带时效观测，按目标规则与约定快照决定静默、复查或介入，并原子保存决策与投递
wiki.py: 每步根据对话与执行轨迹检索已审核且当前有效的条目，并保留命中来源。 WikiService 与 scan_knowledge 以不可变版本保存项目知识。审核后进入检索，并扫描敏感信息与提示注入
tasks.py: TaskService 持久化任务目标、步骤与规格版本，支持跨轮次执行与恢复
skill_learning.py: SkillLearningService 从重复成功的工具轨迹提炼 Skill 候选，候选需人工审核
benchmark.py: SWE-bench Verified 与 FeatureBench fast 批量基准驱动器。加载数据集、构造 Docker 命令并分发 worker
benchmark_worker.py: 单条基准任务的容器内执行器。克隆仓库、准备工作区、调用 Application 执行并输出结果
util.py: 通用工具集。now 取 UTC 时间，uid 生成标识，dumps、loads 做紧凑 JSON 序列化

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
