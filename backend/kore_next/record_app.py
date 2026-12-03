"""独立的本机记录应用。

[INPUT]: SQLite 路径、标题、受信任的页面及端侧转写服务。
[OUTPUT]: 返回独立 FastAPI；登录令牌只授予当前用户记录权限。
[POS]: Host 预览与下载包共用此入口，不加载模型生成的服务端代码。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware


class Login(BaseModel):
    user: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=10, max_length=128)


class Entry(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    fields: dict[str,str] = Field(default_factory=dict,max_length=8)


def app_fields(raw):
    if not isinstance(raw, list) or len(raw)>8 or any(not isinstance(v,str) or not 1<=len(v.strip())<=40 for v in raw):
        raise ValueError("附加字段最多 8 项，每个名称为 1–40 字符")
    names=[v.strip() for v in raw]
    if len(set(names))!=len(names):
        raise ValueError("字段名不能重复")
    return names


def create_app(path: Path, title: str, speech, fields=()):
    fields=app_fields(list(fields))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,salt BLOB, digest BLOB);
        CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY,owner TEXT,text TEXT);
        CREATE TABLE IF NOT EXISTS sessions(key TEXT PRIMARY KEY,owner TEXT,expires REAL);
        """)
        if not any(r[1]=="details" for r in db.execute("PRAGMA table_info(entries)")):
            db.execute("ALTER TABLE entries ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")
            db.commit()

    def owner(request):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        with closing(sqlite3.connect(path)) as db:
            row = db.execute("SELECT owner FROM sessions WHERE key=? AND expires>?",
                             (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
        if not row:
            raise HTTPException(401, "请先登录")
        return row[0]

    @app.get("/", response_class=HTMLResponse)
    def page():
        import html
        extra="".join(f'<label>{html.escape(k)}<input data-extra="{html.escape(k,quote=True)}" maxlength="500"></label>' for k in fields)
        return Path(__file__).with_name("record_page.html").read_text(encoding="utf-8").replace("{{FIELDS}}", extra).replace("{{TITLE}}", html.escape(title))

    @app.post("/account/{action}")
    def account(action: str, data: Login):
        with closing(sqlite3.connect(path)) as db:
            row = db.execute("SELECT salt,digest FROM users WHERE name=?", (data.user,)).fetchone()
            salt = row[0] if row else secrets.token_bytes(16)
            digest = hashlib.scrypt(data.password.encode(), salt=salt, n=16384, r=8, p=1)
            if action == "register":
                try:
                    db.execute("INSERT INTO users VALUES(?,?,?)", (data.user, salt, digest))
                except sqlite3.IntegrityError:
                    raise HTTPException(409, "用户名已存在")
            elif action != "login" or not row or not hmac.compare_digest(row[1], digest):
                raise HTTPException(401, "登录失败")
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), data.user, time.time()+86400))
            db.commit()
        return {"token": token}

    @app.get("/entries")
    def entries(request: Request):
        with closing(sqlite3.connect(path)) as db:
            return ["\n".join([text,*(f"{k}：{v}" for k,v in json.loads(details).items() if v)])
                    for text,details in db.execute("SELECT text,details FROM entries WHERE owner=? ORDER BY id DESC LIMIT 100",(owner(request),))]

    @app.get("/entries/export")
    def export_entries(request: Request):
        """导出当前用户的所有手记为 Markdown。"""
        with closing(sqlite3.connect(path)) as db:
            rows = db.execute(
                "SELECT text, details FROM entries WHERE owner=? ORDER BY id DESC",
                (owner(request),)).fetchall()
        lines = [f"# {title} Field Notes", ""]
        for i, (text, details) in enumerate(rows, 1):
            lines.append(f"## Note {i}")
            lines.append("")
            lines.append(text)
            extras = {k: v for k, v in json.loads(details).items() if v}
            if extras:
                lines.append("")
                for k, v in extras.items():
                    lines.append(f"- **{k}**: {v}")
            lines.append("")
        content = "\n".join(lines)
        return HTMLResponse(content, media_type="text/markdown",
                            headers={"Content-Disposition": 'attachment; filename="field-notes.md"'})

    @app.post("/entries")
    def save(data: Entry, request: Request):
        with closing(sqlite3.connect(path)) as db:
            if set(data.fields)-set(fields) or any(len(v)>500 for v in data.fields.values()):
                raise HTTPException(422,"无效字段")
            db.execute("INSERT INTO entries(owner,text,details) VALUES(?,?,?)", (owner(request), data.text,json.dumps(data.fields,ensure_ascii=False)))
            db.commit()
        return {"saved": True}

    @app.post("/speech")
    async def transcribe(request: Request):
        owner(request)
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415)
        audio = bytearray()
        async for chunk in request.stream():
            if len(audio) + len(chunk) > 3 * 1024**2:
                raise HTTPException(413, "录音过长")
            audio.extend(chunk)
        return await speech.transcribe(bytes(audio))

    return app


if __name__ == "__main__":
    import uvicorn
    from dictation import DictationService
    root = Path(__file__).resolve().parent
    config=json.loads((root/"app.json").read_text("utf-8"))
    uvicorn.run(create_app(root/"records.sqlite",config["title"],DictationService(),config.get("fields",[])),host="127.0.0.1",port=8820)
