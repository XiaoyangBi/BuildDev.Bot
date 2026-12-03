"""可独立启动的应用包和本机预览。

[INPUT]: 会话项目键、标题、Host 数据目录与端侧听写。
[OUTPUT]: 经 bundle_probe 验收的源码 ZIP、检查回执与回环预览 URL。
[POS]: 仅启动内置应用，不执行工作区脚本；预览数据不进入 ZIP。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import asyncio
import hashlib
import io
import json
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import httpx
import uvicorn

from .record_app import create_app


class _Server(uvicorn.Server):
    def install_signal_handlers(self):
        pass

    def capture_signals(self):
        from contextlib import nullcontext
        return nullcontext()


class AppDelivery:
    def __init__(self, root, speech):
        self.root, self.speech = root, speech
        self.live = {}
        self.lock = asyncio.Lock()

    async def preview(self, cid, key, title, fields=()):
        digest = hashlib.sha256(f"{cid}:{key}".encode()).hexdigest()
        async with self.lock:
            existing = self.live.get(digest)
            config = (title,tuple(fields))
            if existing and not existing[1].done() and existing[3] == config:
                return existing[2]
            if existing:
                existing[0].should_exit = True
                await existing[1]
                del self.live[digest]
            if len(self.live) >= 8:
                oldest = self.live.pop(next(iter(self.live)))
                oldest[0].should_exit = True
                await oldest[1]
            self.root.mkdir(exist_ok=True, parents=True)
            app = create_app(self.root/(digest+".sqlite"), title, self.speech,fields)
            server = _Server(uvicorn.Config(app, log_level="error", access_log=False))
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                async with asyncio.timeout(8):
                    while not server.started:
                        if task.done():
                            await task
                            raise RuntimeError("预览未启动")
                        await asyncio.sleep(.02)
                    async with httpx.AsyncClient(trust_env=False) as client:
                        (await client.get(url)).raise_for_status()
                self.live[digest] = server, task, url, config
                return url
            except BaseException:
                server.should_exit = True
                await task
                sock.close()
                raise

    async def close(self):
        for server, *_ in self.live.values():
            server.should_exit = True
        await asyncio.gather(*(item[1] for item in self.live.values()))
        self.live.clear()

    @staticmethod
    def package(directory, title, fields=()):
        path = directory / "record-app.zip"
        snapshot = io.BytesIO()
        with ZipFile(snapshot, "w", ZIP_DEFLATED) as z:
            for name in ("record_app.py", "record_page.html", "dictation.py"):
                z.write(Path(__file__).with_name(name), name)
            z.writestr("app.json", json.dumps({"title": title,"fields":list(fields)}, ensure_ascii=False))
            z.writestr("requirements.txt", "fastapi>=0.110,<1\nuvicorn>=0.27,<1\nfaster-whisper>=1,<2\nnumpy>=1.24,<3\nav>=11\n")
            z.writestr("README.md", "设计系统：notion（本机字体回退，无远程字体请求）。\n\nPython 3.11+。创建虚拟环境，执行 pip install -r requirements.txt，再执行 python record_app.py。"
                       "打开 http://127.0.0.1:8820，创建账户、录音、编辑、保存、刷新。首次使用模型需联网下载。"
                       "SQLite 位于包旁；备份 records.sqlite。此包仅供本机使用，不含预览账户和数据。\n")
        with tempfile.TemporaryDirectory() as scratch:
            with ZipFile(snapshot) as bundle:
                bundle.extractall(scratch)
            try:
                result = subprocess.run(
                    [sys.executable, "-I", str(Path(__file__).with_name("bundle_probe.py").resolve()), scratch],
                    cwd=scratch, capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                )
            except subprocess.TimeoutExpired as exc:
                raise ValueError("下载包验收超时，未发布") from exc
            if result.returncode:
                raise ValueError("下载包验收失败，未发布：" + result.stderr[-1200:])
        checks = ["已验证：下载包启动入口和首页、匿名访问限制、注册登录、SQLite 保存与回读。",
                  "未验证：全新环境安装依赖、浏览器操作、麦克风与语音识别。"]
        with ZipFile(snapshot, "a", ZIP_DEFLATED) as bundle:
            bundle.writestr("ACCEPTANCE.md", "\n\n".join(checks) + "\n")
        with path.open("xb") as output:
            output.write(snapshot.getbuffer())
        return path, checks
