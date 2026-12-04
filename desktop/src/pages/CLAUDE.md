# desktop/src/pages/
> L2 | 父级: ../CLAUDE.md

## 成员清单
ChatMemory.tsx: 对话内核对约定、查看运行的召回快照、定位原话及提交修订。
ChatPage.tsx: 按会话保留草稿并展示进展，提供日志分析入口、按需任务栏、内联审批和交付预览。固定主对话置顶，副对话逐条转交。
chatProgress.ts: 格式化会话状态，并按工具调用与运行把文件读取记录关联到对应回复。
ProjectBrief.tsx: 主对话按待决定、离开后新交付及更早未读接续项目。逐条标为已看，保留原任务与活动目标入口。
DeveloperIntro.tsx: 主对话收集自愿提供的 GitHub 与公开主页；Composio 可用时展示一键 GitHub 授权链接。明确提交才发送调研请求。
SocialApproval.tsx: 聊天与审批中心共用单次社媒查询表单。密钥不进入聊天或查询缓存。
AutomationsPage.tsx: 展示调度和班次记录。折叠区单列数值目标提醒。
ApprovalsPage.tsx: 敏感操作审批队列，展示可读事实摘要并支持授权范围选择
ArtifactsPage.tsx: 文件与外链交付物网格，提供下载与外链打开
ComputerPage.tsx: Computer Runtime 平台状态、权限请求、独占租约与最新桌面观察
MemoryPage.tsx: 提供个人档案、长期记忆、项目 Wiki 与召回记录四个入口。长期记忆支持审核和修订。
ProjectWiki.tsx: 在记忆页查看、提议、修订和审核有来源的项目 Wiki 条目。
SkillCandidates.tsx: 在设置的 Skills 页审核与安装候选，查看已安装 Skill 的版本。
MemoryProfileImport.tsx: 解析 profile.md 章节、标记重复与风险，只创建待审核候选记忆
MemoryRecallAudit.tsx: 按运行呈现长期记忆命中与排除、每个模型步骤的 Wiki 召回及用户反馈。
ProactiveGoalsPanel.tsx: 管理持久数值目标、来源明确且有有效期的观测、复查计划与介入决策历史

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
