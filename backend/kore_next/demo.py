"""可直接在浏览器打开的静态产品 Demo 交付检查。

[INPUT]: 审批后的项目目录；读取四个约定的 UTF-8 源文件。
[OUTPUT]: 返回源码 ZIP 和检查清单；包内 ACCEPTANCE.md 保留同一清单。
[POS]: 工具执行器负责审批和发布。此模块不运行项目代码。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import os
import base64
import html
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile


FILES = ("index.html", "style.css", "app.js", "README.md")


def preview_document(archive: Path) -> str:
    """Read the published snapshot. No extraction or execution on the host."""
    try:
        with ZipFile(archive) as bundle:
            sources = {}
            for name in FILES[:3]:
                info = bundle.getinfo(name)
                if info.file_size > 512_000:
                    raise ValueError("应用预览文件过大")
                sources[name] = bundle.read(info).decode("utf-8-sig")
    except (KeyError, BadZipFile, UnicodeError) as exc:
        raise ValueError("应用包缺少可用的 HTML、CSS 或 JavaScript 入口") from exc
    entry = sources["index.html"]
    offsets = [0]+[i+1 for i,c in enumerate(entry) if c=="\n"]
    edits = []
    size = len(entry)

    class InlineResources(_Entry):
        def handle_starttag(self, tag, attrs):
            nonlocal size
            super().handle_starttag(tag, attrs)
            asset = {"link": ("href", "style.css", "text/css"), "script": ("src", "app.js", "text/javascript")}.get(tag)
            if not asset:
                return
            attr, name, mime = asset
            if dict(attrs).get(attr) not in (name, "./"+name):
                return
            size += (len(sources[name].encode())+2)//3*4
            if size>4*1024*1024:
                raise ValueError("应用入口重复引用了过多资源")
            uri = "data:"+mime+";base64,"+base64.b64encode(sources[name].encode()).decode()
            rendered = " ".join(k if v is None else k+'="'+html.escape(uri if k==attr else v,quote=True)+'"' for k,v in attrs)
            row, col = self.getpos()
            start = offsets[row-1]+col
            edits.append((start, start+len(self.get_starttag_text()), "<"+tag+" "+rendered+">"))

    parser = InlineResources()
    parser.feed(entry)
    parser.close()
    if not parser.script or not parser.style:
        raise ValueError("应用入口未引用配套的样式和脚本")
    for start, end, replacement in reversed(edits):
        entry = entry[:start]+replacement+entry[end:]
    return entry


class _Entry(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.script = False
        self.style = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        # ZIP 不包含其他资源。拒绝明显断链，避免生成打不开的演示。
        for attr in ("src", "href", "poster"):
            url = values.get(attr)
            if not url or url.startswith(("#", "data:")) or (tag == "a" and url.startswith(("https://", "http://", "mailto:"))):
                continue
            if url.removeprefix("./") not in FILES:
                raise ValueError(f"index.html references an unpackaged resource: {url[:150]}")
        if tag == "script" and values.get("src") in ("app.js", "./app.js"):
            if values.get("type", "") not in ("", "text/javascript", "application/javascript"):
                raise ValueError("Use a classic script; the demo must open via file://")
            self.script = True
        if tag == "link" and "stylesheet" in (values.get("rel") or "").lower().split():
            self.style |= values.get("href") in ("style.css", "./style.css")


def package_demo(project: Path, staging: Path) -> tuple[Path, list[str]]:
    sources = {}
    for name in FILES:
        path = project / name
        if path.resolve().parent != project or not path.is_file():
            raise ValueError(f"Missing or out-of-project demo file: {name}")
        with path.open("rb") as stream:
            data = stream.read(512_001)
        if not data.strip() or len(data) > 512_000:
            raise ValueError(f"{name} must contain 1 to 512000 bytes")
        sources[name] = data.decode("utf-8-sig")
    entry = _Entry()
    entry.feed(sources["index.html"])
    entry.close()
    if not (entry.script and entry.style):
        raise ValueError("index.html must reference ./style.css and ./app.js")
    checks = ["已验证：四个源码文件，以及 HTML 入口的脚本和样式引用。"]
    node = shutil.which("node")
    if node:
        # 只检查标准输入的语法。隔离工作目录，禁止继承 Node 预加载选项。
        result = subprocess.run(
            [node, "--check", "--input-type=commonjs", "-"], input=sources["app.js"],
            cwd=staging, env={k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR"}},
            capture_output=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if result.returncode:
            raise ValueError("app.js syntax check failed:\n" + result.stderr[:1500])
        checks.append("已验证：app.js 通过 Node.js 语法检查。")
    else:
        checks.append("未验证：未安装 Node.js，已跳过 JavaScript 语法检查。")
    checks.append("未验证：浏览器渲染和交互。可在对话中打开应用，或解压后打开 index.html，按 README.md 验收。")
    archive = staging / "product-demo.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as package:
        for name, text in sources.items():
            package.writestr(name, text)
        package.writestr("ACCEPTANCE.md", "\n\n".join(checks) + "\n")
    return archive, checks
