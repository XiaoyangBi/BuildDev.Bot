# BuildDev.Bot Memory System Noncommercial License 1.0

Copyright © 2026 XiaoyangBi.

Permission is granted, free of charge, to use, copy, study, modify and redistribute the covered material and adaptations solely for noncommercial purposes. Copies and substantial portions, including modified versions, must retain this copyright notice, these terms and the noncommercial restriction. Commercial use requires separate prior written permission from the copyright holder. Commercial use includes use in a business's internal operations, a paid or revenue-generating service or product, and services delivered to commercial clients.

The covered material is provided “as is”, without warranty of any kind. To the extent permitted by law the copyright holders shall have no liability arising from its use. No trademark rights are granted.

## Covered material

This license covers BuildDev.Bot’s original implementation of persistent personal memory and project knowledge, including import, review, provenance, retrieval, revision, forgetting and recall auditing. It applies to that implementation in the following locations:

- Backend modules in `backend/kore_next/`: `memory.py`, `memory_profile.py`, `memory_search.py`, `memory_store.py`, `forget.py` and `wiki.py`.
- Bundled memory skills in `backend/kore_next/bundled_skills/`: `import-memory/`, `persist-memory/` and `recall-memory/`.
- Desktop memory and knowledge views: `KnowledgeGovernance.tsx`, `ForgetDialog.tsx`, `WikiRecall.tsx`, `domain/recall.ts`, `ChatMemory.tsx`, `MemoryPage.tsx`, `MemoryProfileImport.tsx`, `MemoryRecallAudit.tsx` and `ProjectWiki.tsx` under `desktop/src/`.
- In shared files, the portions implementing these features, including memory and wiki storage schemas, RPC handlers, memory-specific tools, context injection, UI and assessment code. Unrelated chat, scheduling, sandbox and task code in those files falls under the root MIT grant.

This license governs the software. Users retain their rights in the content they store in it. Third-party components and datasets retain their own licenses. To request a commercial license, contact [the copyright holder](https://github.com/XiaoyangBi).

**中文摘要。** 允许出于非商业目的使用、学习、修改和再分发本项目原创的记忆系统；副本和衍生版本须保留版权声明、许可和非商业限制。企业内部使用、用于商业产品或服务，以及为商业客户提供服务，均须事先取得权利人的书面许可。上列英文条款为授权文本。
