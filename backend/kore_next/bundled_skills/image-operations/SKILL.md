---
name: image-operations
description: "处理透明主体、裁切与精灵图集"
description_en: "Prepare image cutouts and sprite atlases"
---

# image-operations

检查输入尺寸、透明通道、主体边界与输出用途。按需使用随附图像处理脚本生成单图或图集；先查看脚本依赖与参数，保留原图。用深、浅背景复查边缘，逐帧检查排序和一致性，再发布结果。


## 配套资料

用 skill_resource_read 按相对路径查阅资料。使用模板或脚本时，用 skill_resource_copy 将原文件复制到工作区，保留文件间的相对路径。

- scripts/prepare_subject.py
- scripts/process_atlas.py
- scripts/process_template_atlas.py
