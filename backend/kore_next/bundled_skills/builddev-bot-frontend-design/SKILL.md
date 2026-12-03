---
name: builddev-bot-frontend-design
description: "设计应用界面、布局、动效与交互状态"
description_en: "Design interfaces, interaction states and motion"
---

# builddev-bot-frontend-design

先读现有样式和组件，调用 design_read 或按需读随附的设计参考。围绕核心操作建立层级，统一字体、间距、颜色、焦点和状态。核对窄屏、浅色和深色、键盘及减少动态效果偏好，通过真实任务路径检查可用性。


## 配套资料

用 skill_resource_read 按相对路径查阅资料。使用模板或脚本时，用 skill_resource_copy 将原文件复制到工作区，保留文件间的相对路径。

- references/motion-presets.md
- references/workflow.md
- ui-reference/scene-profiles/character-collectible.json
- ui-reference/scene-profiles/content-story.json
- ui-reference/scene-profiles/game-play.json
- ui-reference/scene-profiles/immersive-spatial.json
- ui-reference/scene-profiles/product-object.json
- ui-reference/scene-profiles/workflow-data.json

设计范例路径为 design-system/<品牌>/DESIGN.md；skill_read 会返回可选文件名。
