# electron/
> L2 | 父级: [项目地图](../../CLAUDE.md)

main.ts: 连接本机正式 Host 并迁移桌面偏好。按下载请求绑定回执，普通下载自动编号，另存为由系统确认目标。
downloadPath.ts: 独占创建目标文件。同名时编号，不覆盖已有文件。
preload.ts: 隔离渲染进程。交付物下载仅传 ID 和保存模式。
coffeePet.ts: 创建本地透明咖啡伴侣窗口，主工作台关闭时销毁。
coffeePreload.ts: 为桌宠提供移动和展开操作，限制在本地桌宠窗口。
pastedFiles.ts: 在显式粘贴时读取系统复制的文件或截图，保留多选文件名并检查附件大小。

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
