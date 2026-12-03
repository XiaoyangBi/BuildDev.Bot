"""KoreAgent Next 结构化记忆档案层（BuildDev.Bot 范式）。

[INPUT]: 从本地 Markdown 读取事实、日期、来源与状态。
[OUTPUT]: 导出 ProfileStore
[POS]: 结构化用户档案的真相源。管理 profile.md、preferences.md、projects.md 三个活体文档和自动编译的 one-pager.md。一行一事实，带 [日期·来源·状态·引用] 元数据，改旧不删旧（supersede）。memory.py 与 application.py 调用它。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from typing import Any

PROFILE_FILES = ("profile", "preferences", "projects")
JOURNALS = ("external-watch", "dreams", "implicit-goals")

_FACT_RE = re.compile(
    r"^(?P<prefix>[-*+]\s+)(?P<text>.*?)(?:\s*\[(?P<date>\d{4}-\d{2}-\d{2})\s*·\s*"
    r"(?P<source>[^·\]]+?)\s*·\s*(?P<status>active|superseded|done|closed)\b"
    r"(?P<change>[^·\]]*)(?:·\s*(?P<ref>[^\]]+))?\])?\s*$"
)


def _today() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")


def _fact_id(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()[:12]


class ProfileStore:
    """BuildDev.Bot 范式的结构化记忆档案。Markdown 是真相源。"""

    def __init__(self, db_path: Path, directory: Path | None = None) -> None:
        self.directory = directory or db_path.parent / "memory" / "profile"
        self.directory.mkdir(parents=True, exist_ok=True)

    # ---- 读写 ----

    def _path(self, name: str) -> Path:
        if name not in PROFILE_FILES + JOURNALS:
            raise ValueError(f"unknown profile file: {name}")
        return self.directory / f"{name}.md"

    def read(self, name: str) -> dict[str, Any]:
        """读取一个档案文件，返回 frontmatter + 分节 + 事实列表。"""
        path = self._path(name)
        if not path.exists():
            return self._empty(name)
        text = path.read_text(encoding="utf-8")
        if text.startswith("---\n") and "\n---\n" in text[4:]:
            end = text.index("\n---\n", 4)
            body = text[end + 5 :]
        else:
            body = text
        return {"name": name, "sections": self._parse_sections(body), "path": str(path)}

    def _empty(self, name: str) -> dict[str, Any]:
        return {"name": name, "sections": [], "path": str(self._path(name))}

    def _parse_sections(self, body: str) -> list[dict[str, Any]]:
        sections: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        for line in body.splitlines():
            heading = re.match(r"^#{2,3}\s+(.+?)\s*$", line)
            if heading:
                if current:
                    sections.append(current)
                current = {"title": heading.group(1).strip(), "facts": [], "raw": []}
            else:
                if current is None:
                    if not re.match(r"^[-*+]\s+", line.strip()):
                        continue
                    current = {"title": "Overview", "facts": [], "raw": []}
                current["raw"].append(line)
                fact = self._parse_fact(line)
                if fact:
                    current["facts"].append(fact)
        if current:
            sections.append(current)
        return sections

    def _parse_fact(self, line: str) -> dict[str, Any] | None:
        match = _FACT_RE.match(line.strip())
        if not match:
            return None
        text = match.group("text").strip()
        if not text:
            return None
        struck = text.startswith("~~")
        if struck:
            text = text.split("~~", 2)[1]
        return {
            "id": _fact_id(text),
            "text": text,
            "date": match.group("date"),
            "source": (match.group("source") or "").strip(),
            "status": "superseded" if struck else (match.group("status") or ("unparsed" if re.search(r"\[\d{4}-\d\d-\d\d", text) else "active")),
            "change": (match.group("change") or "").strip(),
            "ref": (match.group("ref") or "").strip(),
            "raw": line.strip(),
        }

    # ---- 写入 ----

    def append_fact(
        self,
        name: str,
        section: str,
        text: str,
        *,
        source: str = "user",
        source_type: str = "user",
        ref: str | None = None,
    ) -> dict[str, Any]:
        """向指定文件的指定节追加一条事实。节不存在则创建。"""
        if name not in PROFILE_FILES + JOURNALS:
            raise ValueError(f"unknown profile file: {name}")
        clean_text = " ".join(text.strip().splitlines())
        if any(not s.strip() or len(s.splitlines()) != 1 for s in (section, source, ref or "ref")):
            raise ValueError("invalid fact metadata")
        if not clean_text:
            raise ValueError("fact text is required")
        path = self._path(name)
        date = _today()
        fact_ref = ref or f"{name}:{_fact_id(clean_text)}"
        if source_type == "found" and not source.startswith("found at "):
            source_str = f"found at {source}"
        else:
            source_str = source
        fact_line = f"- {clean_text} [{date} · {source_str} · active · {fact_ref}]"
        parsed = self._parse_fact(fact_line)
        if not parsed or (parsed["text"], parsed["status"], parsed["ref"]) != (clean_text, "active", fact_ref):
            raise ValueError("Fact cannot round-trip as an active record; check text, source and reference")

        if path.exists():
            content = path.read_text(encoding="utf-8")
        else:
            content = self._default_frontmatter(name)

        sections = self._parse_sections(content.split("\n---\n", 1)[-1] if "\n---\n" in content else content)
        target = next((s for s in sections if s["title"] == section), None)
        if target is None:
            target = {"title": section, "facts": [], "raw": []}
            sections.append(target)

        normalized = " ".join(clean_text.split())
        similar = []
        for fact in target["facts"]:
            if fact["status"] != "active":
                continue
            existing = " ".join(fact["text"].split())
            if existing == normalized:
                return {"file": name, "section": section, "fact_id": fact["id"], "duplicate": True}
            if min(len(existing),len(normalized)) >= 8 and SequenceMatcher(None,existing,normalized).ratio() >= .88:
                similar.append(fact["id"])
        target["raw"].append(fact_line)
        rendered = self._render(name, sections, content)
        self._atomic_write(path, rendered)
        self._rebuild_one_pager()
        return {"file": name, "section": section, "fact_id": _fact_id(clean_text), "line": fact_line,
                "review_similar_ids": similar}

    def supersede_fact(self, name: str, fact_id: str, reason: str) -> dict[str, Any]:
        """将一条事实标记为 superseded，保留原文，追加原因。"""
        path = self._path(name)
        if not path.exists():
            raise ValueError("profile file not found")
        content = path.read_text(encoding="utf-8")
        lines = content.splitlines()
        changed = False
        for i, line in enumerate(lines):
            fact = self._parse_fact(line)
            if fact and fact["id"] == fact_id and fact["status"] == "active":
                text = fact["text"]
                date = fact["date"] or _today()
                source = fact["source"] or "user"
                ref = fact["ref"] or fact_id
                clean_reason = reason.strip().replace("\n", " ")
                lines[i] = f"- ~~{text}~~ [{date} · {source} · superseded {_today()} → {clean_reason} · {ref}]"
                changed = True
                break
        if not changed:
            raise ValueError("active fact not found")
        self._atomic_write(path, "\n".join(lines) + "\n")
        self._rebuild_one_pager()
        return {"file": name, "fact_id": fact_id, "superseded": True}

    def _render(self, name: str, sections: list[dict[str, Any]], original: str) -> str:
        frontmatter = self._extract_frontmatter(original) or self._default_frontmatter(name)
        body_parts: list[str] = []
        for section in sections:
            body_parts.append(f"## {section['title']}")
            for line in section["raw"]:
                if line.strip():
                    body_parts.append(line)
            body_parts.append("")
        body = "\n".join(body_parts).rstrip() + "\n"
        return f"{frontmatter}\n{body}"

    def _extract_frontmatter(self, content: str) -> str | None:
        if content.startswith("---\n") and "\n---\n" in content[4:]:
            end = content.index("\n---\n", 4)
            return content[: end + 5]
        return None

    def _default_frontmatter(self, name: str) -> str:
        descriptions = {
            "profile": "用户身份档案：基本信息、当前状态、目标、账号、行程",
            "preferences": "交互偏好：称呼、语言、关系节奏、决策风格",
            "projects": "作品与项目主线：在做什么、产出、里程碑",
        }
        topics = {"profile": "User Profile", "preferences": "User Preferences", "projects": "User Projects"}
        return (
            f"---\n"
            f"topic: {topics.get(name, name)}\n"
            f"description: {descriptions.get(name, '观察与复盘，不作为已确认事实注入')}\n"
            f"aliases: []\n"
            f"---\n"
        )

    def _atomic_write(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = content.encode("utf-8")
        if len(encoded) > 512_000:
            raise ValueError("profile file too large")
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            temporary.write_bytes(encoded)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    # ---- one-pager 编译 ----

    def render_one_pager(self, max_chars: int = 3000) -> str:
        """按日期优先，轮流为三个主题分配完整事实的字符预算。"""
        ranked = {}
        for name in PROFILE_FILES:
            data = self.read(name)
            facts = [f for section in data["sections"] for f in section["facts"] if f["status"] == "active"]
            ranked[name] = sorted(reversed(facts), key=lambda f: f["date"] or "", reverse=True)
        groups: dict[str, str] = {}
        remaining = max_chars
        for i in range(15):
            for name, facts in ranked.items():
                if i >= len(facts):
                    continue
                heading = f"## {name.title()}\n" if name not in groups else ""
                line = f"{heading}- {facts[i]['text']}"
                if facts[i]["source"].startswith("found at ") and facts[i]["ref"].startswith("https://"):
                    line += f"（来源：{facts[i]['ref']}）"
                cost = len(line) + (2 if heading and groups else 1 if not heading else 0)
                if cost <= remaining:
                    groups[name] = groups[name] + "\n" + line if name in groups else line
                    remaining -= cost
        return "\n\n".join(groups.values())

    def _rebuild_one_pager(self) -> None:
        content = self.render_one_pager()
        path = self.directory / "one-pager.md"
        frontmatter = (
            "---\n"
            "topic: One-Pager\n"
            "description: 每轮对话注入的一页纸摘要，由 profile/preferences/projects 编译\n"
            "aliases: []\n"
            "---\n"
        )
        self._atomic_write(path, frontmatter + "# One-pager\n\n" + content + "\n")

    # ---- 引导状态 ----

    def is_bootstrapped(self) -> bool:
        """profile.md 至少有一条活跃事实才算完成引导。"""
        data = self.read("profile")
        return any(fact["status"] == "active" for s in data["sections"] for fact in s["facts"])

    def social_links(self) -> list[str]:
        """提取 profile.md 中已记录的社交主页 URL。"""
        data = self.read("profile")
        urls: list[str] = []
        for section in data["sections"]:
            for fact in section["facts"]:
                if fact["status"] != "active":
                    continue
                for match in re.findall(r"https?://[^\s)》]+", fact["text"]):
                    urls.append(match.rstrip(".,，。"))
        return list(dict.fromkeys(urls))

    def all_facts(self) -> list[dict[str, Any]]:
        """返回所有文件的所有事实（供 UI 展示）。"""
        result = []
        for name in PROFILE_FILES + JOURNALS:
            data = self.read(name)
            for section in data["sections"]:
                for fact in section["facts"]:
                    fact["file"] = name
                    fact["section"] = section["title"]
                    result.append(fact)
        return result
