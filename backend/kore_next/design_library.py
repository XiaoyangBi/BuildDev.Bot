"""应用生成使用的只读设计规范库。

[INPUT]: 同包两卷 ds-part*.md 的原文章节。
[OUTPUT]: design_read 返回目录或指定规范的分页片段。
[POS]: 工具层按需读取规范，不将整库注入对话。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _profiles():
    profiles = {}
    for volume in ("ds-part1.md", "ds-part2.md"):
        text = Path(__file__).with_name(volume).read_text("utf-8-sig")
        parts = re.split(r"(?m)^## ([\w.-]+)/DESIGN\.md[ \t]*$", text)
        profiles.update(zip(parts[1::2], parts[2::2]))
    return profiles


def design_read(profile="", offset=0):
    profiles = _profiles()
    if profile == "":
        return {"profiles": sorted(profiles)}
    if not isinstance(profile, str) or profile not in profiles:
        raise ValueError("未知设计系统，请先读取目录")
    text = profiles[profile]
    if type(offset) is not int or not 0 <= offset < len(text):
        raise ValueError("设计规范偏移量无效")
    end = offset + 6000
    return {"profile": profile, "text": text[offset:end], "next_offset": end if end < len(text) else None}
