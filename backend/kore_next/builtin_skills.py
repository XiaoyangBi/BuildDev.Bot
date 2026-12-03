"""Read the skills shipped with the host. User preferences live in the workspace database."""
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


@lru_cache(maxsize=1)
def builtin_catalog() -> tuple[dict[str, Any], ...]:
    root = Path(__file__).with_name("bundled_skills")
    catalog = []
    for document in sorted(root.glob("*/SKILL.md")):
        _, header, body = document.read_text(encoding="utf-8").split("---\n", 2)
        meta = yaml.safe_load(header)
        if meta["name"] != document.parent.name or not body.strip():
            raise ValueError(f"Invalid packaged skill: {document}")
        resources = [
            {"path": path.relative_to(document.parent).as_posix(), "size_bytes": path.stat().st_size}
            for path in sorted(document.parent.rglob("*")) if path.is_file()
        ]
        catalog.append({"name": meta["name"], "description": meta["description"], "description_en": meta["description_en"], "scope": "builtin",
                        "location": str(document), "resources": resources})
    return tuple(catalog)
