"""Conversation attachments and bounded, inert previews for user files and published artifacts."""
import base64
import binascii
import re
import zipfile
from xml.etree import ElementTree
from pathlib import Path

from .util import uid

LIMIT = 8 * 1024 * 1024
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


def prepare(files, workspace):
    if not isinstance(files, list) or len(files) > 8:
        raise ValueError("每条消息最多 8 个附件")
    result, total = [], 0
    for entry in files:
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not 1 <= len(name) <= 200 or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
            raise ValueError("文件名无效")
        raw = entry.get("data")
        if not isinstance(raw, str) or len(raw) > (LIMIT - total + 2) // 3 * 4:
            raise ValueError("附件合计最多 8 MB")
        try:
            binary = base64.b64decode(raw, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("附件内容无效") from None
        total += len(binary)
        if total > LIMIT:
            raise ValueError("附件合计最多 8 MB")
        key = uid()
        suffix = Path(name).suffix.lower()
        relative = "attachments/" + key + (suffix if re.fullmatch(r"\.[a-z0-9]{1,12}", suffix) else ".bin")
        result.append((dict(id=key, name=name, path=relative, size=len(binary)), binary))
    root = workspace.resolve()
    written = []
    try:
        for item, binary in result:
            path = root / item["path"]
            if path.resolve() != path or not path.is_relative_to(root):
                raise ValueError("附件目录无效")
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as stream:
                written.append(path)
                stream.write(binary)
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return [item for item, _ in result]


def image_parts(files, workspace, config):
    parts=[]
    root=workspace.resolve()
    for f in files:
        mime=IMAGE_TYPES.get(Path(f["name"]).suffix.lower())
        path=root/f["path"]
        if not mime or path.resolve()!=path or not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>LIMIT:
            continue
        data=base64.b64encode(path.read_bytes()).decode("ascii")
        if config.get("provider")=="anthropic":
            parts.append({"type":"image","source":{"type":"base64","media_type":mime,"data":data}})
        elif config.get("api_style")=="responses":
            parts.append({"type":"input_image","image_url":f"data:{mime};base64,{data}"})
        else:
            parts.append({"type":"image_url","image_url":{"url":f"data:{mime};base64,{data}"}})
    return parts


def preview(path, name):
    size = path.stat().st_size
    ext = Path(name).suffix.lower()
    if ext in {".docx",".xlsx",".pptx"} and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names=archive.namelist()
            selected=({"docx":["word/document.xml"], "xlsx":["xl/sharedStrings.xml","xl/worksheets/sheet1.xml"],
                       "pptx":sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml",n))[:10]})[ext[1:]]
            blocks=[]
            for member in selected:
                if member not in names or archive.getinfo(member).file_size>2*1024*1024: continue
                payload=archive.read(member)
                if b"<!DOCTYPE" in payload.upper():continue
                try:
                    tree=ElementTree.fromstring(payload)
                    blocks.extend(n.text for n in tree.iter() if n.tag.rsplit("}",1)[-1] in {"t","v"} and n.text)
                except ElementTree.ParseError:continue
            if blocks:
                text="\n".join(blocks)
                return {"kind":"text","text":text[:65536],"truncated":len(text)>65536,"size":size}
    if ext == ".zip" and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return {"kind":"text", "text":"\n".join(archive.namelist()[:200]), "size":size}
    if ext in IMAGE_TYPES or ext == ".pdf":
        if ext in IMAGE_TYPES:
            return {"kind":"image","size":size}
        if size <= LIMIT:
            raw=path.read_bytes()
            if raw.startswith(b"%PDF-"):
                return {"kind":"pdf","mime":"application/pdf","data":base64.b64encode(raw).decode("ascii"),"size":size}
        return {"kind":"file","size":size}
    with path.open("rb") as stream:
        head = stream.read(65536)
    if b"\x00" not in head:
        try:
            return {"kind":"text","text":head.decode("utf-8-sig"),"truncated":size > len(head),"size":size}
        except UnicodeDecodeError:
            pass
    return {"kind":"file","size":size}
