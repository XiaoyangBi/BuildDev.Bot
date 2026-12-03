"""KoreAgent Next 通用工具集。

[INPUT]: 不依赖项目内模块；依赖标准库 json、datetime、typing、uuid
[OUTPUT]: 导出 now、uid、dumps、loads
[POS]: 通用工具集。now 取 UTC 时间，uid 生成十六进制标识，dumps 与 loads 做紧凑 JSON 序列化。全宿主共享它。它不含业务规则。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def uid() -> str:
    return uuid4().hex


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads(value: str | None, default: Any = None) -> Any:
    return json.loads(value) if value else default
