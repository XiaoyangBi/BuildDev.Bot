"""BuildDev.Bot FastAPI 服务层。

[INPUT]: 依赖 .application 的 Application、RpcFault；依赖 .config 的 Settings；依赖 .dictation 的 DictationUnavailable；依赖 . 的 __version__；依赖 uvicorn 与 fastapi；依赖 starlette 的 TrustedHostMiddleware；依赖标准库 argparse、asyncio、json、logging、re、contextlib、typing
[OUTPUT]: 导出 Hub、create_app、main
[POS]: HTTP 与 WebSocket 服务层。它装配 Application 生命周期、注册 RPC 路由与 /dictation/transcribe 端侧转写端点、维护前端连接并广播事件。cli.py 的 serve 模式与进程入口调用它。它不实现 RPC 方法，只转发请求。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

from pathlib import Path
import argparse
import asyncio
import json
import logging
import re
import secrets
from dataclasses import replace
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .application import Application, RpcFault
from .config import Settings
from .dictation import DictationUnavailable

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("koreagent_next.server")
HEX_ID = re.compile(r"^[0-9a-f]{32}$")
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}


class Hub:
    """维护前端 WebSocket 连接，并广播 Run 状态与事件。"""

    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def add(self, ws: WebSocket) -> None:
        async with self.lock:
            self.clients.add(ws)

    async def remove(self, ws: WebSocket) -> None:
        async with self.lock:
            self.clients.discard(ws)

    async def broadcast(self, method: str, params: dict[str, Any]) -> None:
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        dead: list[WebSocket] = []
        async with self.lock:
            clients = list(self.clients)
        for client in clients:
            try:
                await client.send_json(payload)
            except Exception:
                dead.append(client)
        for client in dead:
            await self.remove(client)


def create_app(application: Application | None = None) -> FastAPI:
    """装配本地 HTTP、WebSocket 入口及 Application 生命周期。"""
    application = application or Application()
    hub = Hub()
    application.broadcast = hub.broadcast

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await application.start()
        logger.info("BuildDev.Bot Host started")
        try:
            yield
        finally:
            await application.close()

    app = FastAPI(title="BuildDev.Bot Host", version=__version__, lifespan=lifespan)
    app.state.application, app.state.hub = application, hub
    if application.settings.web_dir:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "provider": application.settings.provider,
            "model": application.settings.model,
            "version": __version__,
        }

    def require_local(request: Request) -> None:
        if application.settings.web_dir:
            return  # Docker 端口仅绑定宿主机 loopback；容器内看到的是网关地址。
        host = request.client.host if request.client else ""
        if host not in LOOPBACK:
            raise HTTPException(403, "forbidden")

    @app.post("/internal/session-prompt")
    async def session_prompt(request: Request) -> dict[str, Any]:
        require_local(request)
        if not secrets.compare_digest(request.headers.get("authorization", ""), "Bearer " + application.delivery_token):
            raise HTTPException(403, "forbidden")
        payload = await request.json()
        receipt = await application.session_work.receive(payload)
        await application.broadcast("conversation.updated", {"conversation_id": receipt["sessionId"]})
        return receipt

    @app.post("/dictation/transcribe")
    async def dictation_transcribe(request: Request) -> dict[str, Any]:
        """端侧语音转写：接收音频字节，返回文本。仅本地可访问。"""
        require_local(request)
        form = await request.form()
        audio_field = form.get("audio")
        if audio_field is None or not hasattr(audio_field, "read"):
            raise HTTPException(400, "missing audio file")
        audio_bytes = await audio_field.read()
        if not audio_bytes:
            raise HTTPException(400, "empty audio")
        language = form.get("language")
        if isinstance(language, str) and language.strip():
            language = language.strip()
        else:
            language = None
        try:
            result = await application.dictation.transcribe(audio_bytes, language=language)
        except DictationUnavailable as exc:
            raise HTTPException(503, str(exc)) from None
        return result

    @app.get("/chat-files/{chat}/{key}")
    async def chat_file(chat: str, key: str, request: Request):
        require_local(request)
        path, name = await application.chat_file_path(chat, key)
        if not path:
            raise HTTPException(404, "not found")
        return FileResponse(path, filename=name, headers={"X-Content-Type-Options":"nosniff",
                            "Content-Security-Policy":"sandbox", "Cache-Control":"private, no-store"})

    @app.get("/artifacts/{artifact_id}/content")
    async def artifact_content(artifact_id: str, request: Request) -> Response:
        require_local(request)
        if not HEX_ID.fullmatch(artifact_id):
            raise HTTPException(404, "not found")
        path = await application.artifact_path(artifact_id)
        if not path:
            raise HTTPException(404, "not found")
        result = await application.artifact_get({"id": artifact_id})
        artifact = result["artifact"]
        return FileResponse(
            path,
            media_type=artifact.get("mime_type") or "application/octet-stream",
            filename=artifact.get("filename") or "artifact",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/computer/screenshots/{observation_id}.png")
    async def computer_screenshot(observation_id: str, request: Request) -> Response:
        require_local(request)
        if not HEX_ID.fullmatch(observation_id):
            raise HTTPException(404, "not found")
        root = (application.settings.data_dir / "screenshots").resolve()
        path = (root / f"{observation_id}.png").resolve()
        try:
            path.relative_to(root)
        except ValueError:
            raise HTTPException(404, "not found") from None
        if not path.is_file():
            raise HTTPException(404, "not found")
        return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})

    async def handle(ws: WebSocket, payload: Any) -> None:
        request_id: str | int | None = payload.get("id") if isinstance(payload, dict) else None
        if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
            await ws.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32600, "message": "Invalid Request"},
                }
            )
            return
        method, params = payload.get("method"), payload.get("params", {})
        if not isinstance(method, str) or not isinstance(params, dict):
            await ws.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32600, "message": "Invalid Request"},
                }
            )
            return
        fn = application.methods().get(method)
        if fn is None:
            if request_id is not None:
                await ws.send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )
            return
        try:
            application.rpc_inflight+=1
            try:
                if method.startswith("memory.forget_") and ws.headers.get("origin") not in (None,*application.settings.allowed_origins):
                    raise RpcFault(-32001,"请从本机工作区管理记忆。")
                if application.forgetting.repair_required:
                    application.forgetting.finish_files()
                result = await fn(params)
            finally:
                application.rpc_inflight-=1
            if request_id is not None:
                await ws.send_json({"jsonrpc": "2.0", "id": request_id, "result": result})
        except RpcFault as exc:
            if request_id is not None:
                error = {"code": exc.code, "message": exc.message}
                if exc.data is not None:
                    error["data"] = exc.data
                await ws.send_json({"jsonrpc": "2.0", "id": request_id, "error": error})
        except asyncio.CancelledError:
            if request_id is not None:
                await ws.send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32001, "message": "Request cancelled"},
                    }
                )
        except Exception:
            logger.exception("RPC method %s failed", method)
            if request_id is not None:
                await ws.send_json(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32603, "message": "Internal error"},
                    }
                )

    @app.websocket("/rpc")
    async def rpc(ws: WebSocket) -> None:
        origin = ws.headers.get("origin")
        local_client = not origin and not application.settings.web_dir and ws.client and ws.client.host in LOOPBACK
        if not local_client and origin not in application.settings.allowed_origins:
            await ws.close(code=1008)
            return
        await ws.accept()
        await hub.add(ws)
        tasks: set[asyncio.Task[Any]] = set()
        try:
            while True:
                text = await ws.receive_text()
                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    await ws.send_json(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        }
                    )
                    continue
                task = asyncio.create_task(handle(ws, payload))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
        except WebSocketDisconnect:
            pass
        finally:
            await hub.remove(ws)
            for task in tasks:
                task.cancel()

    web_dir = application.settings.web_dir
    if not web_dir and application.settings.host in {"127.0.0.1","localhost","::1"}:
        local_build=Path(__file__).resolve().parents[2] / "desktop" / "dist"
        if (local_build / "index.html").is_file():
            web_dir=local_build
    if web_dir:
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="BuildDev.Bot local host")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    defaults = Settings()
    settings = replace(defaults, port=args.port or defaults.port, host=args.host or defaults.host)
    uvicorn.run(
        create_app(Application(settings)),
        host=args.host or settings.host,
        port=args.port or settings.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
