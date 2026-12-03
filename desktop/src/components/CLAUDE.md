# desktop/src/components/
> L2 | 父级: ../CLAUDE.md

## 成员清单
ArtifactDownload.tsx: 区分直接下载与原生另存为。在工作台提示下载结果和文件名，下载按钮保留最近保存位置。
Dictation.tsx: 用 MediaRecorder 采音。仅向回环 Host 请求 dictation.transcribe，复用聊天连接，结果只追加到草稿。
ErrorBoundary.tsx: React 异常边界组件，按视图隔离渲染崩溃并提供原地重载
Primitives.tsx: 公共 UI 原语（Page、Empty、Busy、ErrorBox、StatusBadge、ToastTray）与格式化工具
CommandPalette.tsx: Ctrl/Cmd+K 快捷操作面板，内置键盘导航与焦点归还

PaneDivider.tsx: 会话侧栏、任务栏的指针与键盘调宽以及本机宽度偏好。
PreviewHost.tsx: 在交付卡片更新或换位时维持已打开的文件和 Mini App 预览窗口。
MiniApp.tsx: 在工作台内打开隔离的静态 Mini App 或内置应用，绑定项目存储和跟进动作。
TrackingRecords.tsx: 项目跟踪记录与带版本的意图回传，供目标面板和 Mini App 共用。

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
