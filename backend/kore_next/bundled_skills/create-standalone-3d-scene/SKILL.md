---
name: create-standalone-3d-scene
description: "制作可独立预览的交互式三维场景"
description_en: "Create a standalone interactive 3D experience"
---

# create-standalone-3d-scene

交付一个明确入口 HTML，固定兼容的 Three.js 导入版本。定义相机、光源、控件和重置视角，提供加载失败提示，核对资产相对路径。若需联网加载资源，标清依赖；通过 demo_publish 打开预览检验首帧和操作。


## 配套资料

用 skill_resource_read 按相对路径查阅资料。使用模板或脚本时，用 skill_resource_copy 将原文件复制到工作区，保留文件间的相对路径。

- references/game-feel.md
- references/render-contract.md
- references/workflow.md
