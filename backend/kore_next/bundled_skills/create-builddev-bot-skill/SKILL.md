---
name: create-builddev-bot-skill
description: "编写、导入、评估和改进可复用 Skill"
description_en: "Author, import and evaluate a reusable skill"
---

# create-builddev-bot-skill

确定触发条件、输入、操作顺序、成功标准和失败处理。按 SKILL.md 格式填写 name、description、正文，将参考资料放在相邻目录。用真实例子评估触发与交付，修改后复测。在设置 → Skills 中使用本地目录或仓库预览导入，核对内容后安装。


## 配套资料

用 skill_resource_read 按相对路径查阅资料。使用模板或脚本时，用 skill_resource_copy 将原文件复制到工作区，保留文件间的相对路径。

- agents/analyzer.md
- agents/comparator.md
- agents/grader.md
- eval-viewer/generate_review.py
- eval-viewer/viewer.html
- references/evaluation.md
- references/schemas.md
- scripts/aggregate_benchmark.py
- scripts/generate_report.py
- scripts/quick_validate.py
