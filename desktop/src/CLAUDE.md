# desktop/src/
> L2 | 父级: ../../CLAUDE.md

## 成员清单
appearance.ts: 主窗口与审批窗共享界面语言和配色。系统模式实时监听配色变化。
appearance.test.ts: 用合成事件验证主题、语言持久化与 Trace 下载内容。
App.tsx: 顶层壳层，管理导航、主题切换、全局 RPC 订阅、命令面板与按页 ErrorBoundary
main.tsx: React 唯一挂载入口，按 `#approval` 分流主应用或审批窗，并用根级 ErrorBoundary 防止启动异常白屏
ApprovalWindow.tsx: 独立置顶审批窗口，仅处理桌面操作审批队列
ConfirmDialog.tsx: 全局高危操作确认弹窗，通过 Context 暴露开启态以禁用底层快捷键
RunExplorer.tsx: 运行可观测工作台，呈现用量、预算、跨步骤上下文时间线（含记忆召回）、数据流出审计、活动、交付物与原始 Trace
text.ts: 纯文本展示清洗工具，脱去任务标题中的行内 Markdown 标记
PreferencesView.tsx: 编辑单次运行预算与模型配置；展示 Host 状态、MCP 与 Skills 管理入口。
KnowledgeGovernance.tsx: 知识治理面板，承载 Wiki/记忆/Skill 五项核查、隔离、版本恢复与 Task Spec 修订
rpc.ts: 单条 WebSocket 承载 JSON-RPC 请求响应与服务端事件推送，内置断线重连
liveState.ts: 流式 Agent 事件归并器与桌面审批队列纯函数
eventInvalidation.ts: 将服务端事件类型映射为受影响的 TanStack Query 缓存键
apiConfig.ts: 从 RPC 地址推导 HTTP 基址、交付物下载与截图读取 URL
approvalPresentation.ts: 将工具审批参数翻译为可读标题、事实表与权限范围文案
runInsights.ts: 将事件投影为双语视图。下载保留所选 Run 的完整原始响应。
types.ts: 与 Host JSON-RPC 对齐的严格 TypeScript 契约接口
styles.css: 全局样式入口，按顺序级联 `styles/` 下五个样式表
runExplorer.css: RunExplorer 专属样式，复用 `styles/tokens.css` 变量
domain/: 状态联合类型与单一事实语义映射
components/: ErrorBoundary、基础 UI 原语与全局命令面板
pages/: 六个页面根组件与记忆导入、审计、主动目标面板
styles/: Design Tokens 与分层模块化样式表

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
