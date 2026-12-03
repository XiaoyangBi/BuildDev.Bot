"""BuildDev.Bot MCP 连接和工具目录。

[INPUT]: 依赖 .sandbox 的 SandboxSupervisor；依赖 .util 的 now；依赖标准库 asyncio、json、dataclasses、pathlib.Path、typing
[OUTPUT]: 导出 McpToolError、McpProcess、McpManager
[POS]: McpManager 通过 McpProcess 或 HttpMcpServer 管理工具目录和调用。stdio 走本地进程沙箱，远程 HTTPS 走公网目的地校验。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .mcp_http import HttpMcpServer
from .sandbox import SandboxSupervisor
from .util import now


class McpToolError(RuntimeError):
    def __init__(self, payload: str) -> None:
        super().__init__("MCP tool reported an error")
        self.payload = payload


@dataclass
class McpProcess:
    """维护一个 MCP 子进程、请求序号以及等待响应的调用。"""

    config: dict[str, Any]
    supervisor: SandboxSupervisor
    process: asyncio.subprocess.Process | None = None
    tools: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    sequence: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    profile_path: Path | None = None
    started_at: str | None = None
    restart_count: int = 0
    last_call_at: str | None = None
    reader_task: asyncio.Task[None] | None = None
    refresh_task: asyncio.Task[None] | None = None
    pending: dict[int, asyncio.Future[dict[str, Any]]] = field(default_factory=dict)

    async def start(self) -> None:
        # 启动 MCP 服务也走统一沙箱校验，避免插件绕过 Shell 的边界。
        if self.process and self.process.returncode is None:
            await self.close()
        self.error = None
        command = str(self.config["command"])
        args = [str(value) for value in self.config.get("args", [])]
        cwd = Path(self.config.get("cwd") or self.supervisor.workspace).expanduser().resolve()
        sandbox = self.config.get("sandbox") or {}
        filesystem = str(sandbox.get("filesystem", "workspace"))
        network = str(sandbox.get("network", "denied"))
        launch = self.supervisor.prepare_launch(
            command, args, cwd=cwd, env=self.config.get("env", {}),
            filesystem=filesystem, network=network,
            readable_roots=sandbox.get("readable_roots"),
            writable_roots=sandbox.get("writable_roots"),
            allowed_domains=sandbox.get("allowed_domains"),
        )
        self.profile_path = launch.profile_path
        try:
            self.process = await asyncio.create_subprocess_exec(
                *launch.command, cwd=launch.cwd, env=launch.env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            self.reader_task = asyncio.create_task(self._read_loop())
            self.started_at = now()
            await self.request(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "koreagent-next", "version": "0.1.0"},
                },
            )
            await self.notify("notifications/initialized", {})
            await self.refresh_tools()
        except Exception:
            await self.close()
            raise

    async def close(self) -> None:
        if self.refresh_task:
            self.refresh_task.cancel()
            self.refresh_task = None
        if self.reader_task:
            self.reader_task.cancel()
            self.reader_task = None
        for future in self.pending.values():
            if not future.done():
                future.set_exception(RuntimeError("MCP server closed"))
        self.pending.clear()
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 3)
            except TimeoutError:
                self.process.kill()
        if self.profile_path:
            self.profile_path.unlink(missing_ok=True)
            self.profile_path = None

    async def refresh_tools(self) -> None:
        result = await self.request("tools/list", {})
        self.tools = list(result.get("tools", []))

    async def notify(self, method: str, params: dict[str, Any]) -> None:
        await self._write({"jsonrpc": "2.0", "method": method, "params": params})

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self.process or not self.process.stdin or not self.process.stdout:
            raise RuntimeError("MCP process is not running")
        # Keep one request in flight per process; the reader loop matches its
        # response to the pending request ID.
        async with self.lock:
            self.sequence += 1
            request_id = self.sequence
            future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
            self.pending[request_id] = future
            try:
                await self._write({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
                response = await asyncio.wait_for(future, timeout=float(self.config.get("call_timeout_seconds", 60)))
                self.last_call_at = now()
                return response
            finally:
                self.pending.pop(request_id, None)

    async def _read_loop(self) -> None:
        assert self.process and self.process.stdout
        try:
            while True:
                line = await self.process.stdout.readline()
                if not line:
                    raise RuntimeError("MCP server exited")
                response = json.loads(line)
                if response.get("method") == "notifications/tools/list_changed":
                    # Refresh outside the reader loop so its own response can be read.
                    if not self.refresh_task or self.refresh_task.done():
                        self.refresh_task = asyncio.create_task(self.refresh_tools())
                    continue
                request_id = response.get("id")
                future = self.pending.get(request_id)
                if not future or future.done():
                    continue
                if "error" in response:
                    future.set_exception(RuntimeError(response["error"].get("message", "MCP error")))
                else:
                    future.set_result(response.get("result", {}))
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.error = str(exc)
            for future in self.pending.values():
                if not future.done():
                    future.set_exception(exc)

    async def restart(self) -> None:
        self.restart_count += 1
        await self.close()
        await self.start()

    async def _write(self, payload: dict[str, Any]) -> None:
        if not self.process or not self.process.stdin:
            raise RuntimeError("MCP process is not running")
        self.process.stdin.write((json.dumps(payload, separators=(",", ":")) + "\n").encode())
        await self.process.stdin.drain()


class McpManager:
    """管理多个 MCP 服务的生命周期和工具发现。"""

    def __init__(self, workspace: Path | None = None) -> None:
        self.servers: dict[str, McpProcess | HttpMcpServer] = {}
        self.supervisor = SandboxSupervisor((workspace or Path.cwd()).resolve())

    async def start(self, configs: list[dict[str, Any]]) -> None:
        for config in configs:
            if not config.get("enabled", True):
                continue
            await self.connect(config)

    async def disconnect(self, name):
        server = self.servers.pop(name, None)
        if server:
            await server.close()

    async def connect(self, config):
        await self.disconnect(config["name"])
        server = HttpMcpServer(config) if config.get("transport") == "streamable-http" else McpProcess(config, self.supervisor)
        self.servers[config["name"]] = server
        try:
            await asyncio.wait_for(server.start(), timeout=float(config.get("startup_timeout_seconds", 20)))
        except asyncio.CancelledError:
            await self.disconnect(config["name"])
            raise
        except Exception as exc:
            await server.close()
            server.error = str(exc) or type(exc).__name__
        return server

    async def close(self) -> None:
        await asyncio.gather(*(server.close() for server in self.servers.values()), return_exceptions=True)

    def _tools(self):
        for server_name, server in self.servers.items():
            if server.error:
                continue
            for tool in server.tools:
                qualified = f"mcp__{server_name}__{tool['name']}"
                alias = qualified
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", qualified):
                    # A digit cannot start a registered server name. This namespace is
                    # reserved for model-compatible aliases of dotted or long names.
                    digest = hashlib.sha256(qualified.encode()).hexdigest()[:20]
                    suffix = re.sub(r"[^A-Za-z0-9_-]", "_", tool["name"])[:36]
                    alias = f"mcp__1{digest}__{suffix}"
                yield alias, server, tool

    def _resolve_tool(self, name):
        if name.startswith("mcp__"):
            for alias, server, tool in self._tools():
                if alias == name:
                    return server, tool["name"]
        return None, None

    def tool_definitions(self) -> list[dict[str, Any]]:
        result = []
        for alias, server, tool in self._tools():
            description = tool.get("description") or f"MCP tool {tool['name']}"
            if alias.startswith("mcp__1"):
                description = f"{server.config['name']} / {tool['name']}. {description}"
            result.append({"type": "function", "function": {
                "name": alias, "description": description,
                "parameters": tool.get("inputSchema") or {"type": "object"},
            }})
        return result

    async def call(self, compound_name: str, arguments: dict[str, Any]) -> str:
        server, tool_name = self._resolve_tool(compound_name)
        if server is None:
            raise RuntimeError(f"MCP tool {compound_name!r} is unavailable")
        server_name = server.config["name"]
        try:
            result = await server.request("tools/call", {"name": tool_name, "arguments": arguments})
        except Exception as first_error:
            if self.servers.get(server_name) is server:
                try:
                    await server.restart()
                except Exception as restart_error:
                    server.error = str(restart_error) or type(restart_error).__name__
                finally:
                    if self.servers.get(server_name) is not server:
                        await server.close()
            raise RuntimeError(
                f"MCP call outcome is uncertain; call was not repeated: {first_error}"
            ) from first_error
        # Keep the MCP envelope: images, resources, structured data and tool-level
        # errors are meaningful and must not be flattened into an ambiguous string.
        return json.dumps(
            {
                "content": result.get("content", []),
                "structuredContent": result.get("structuredContent"),
                "isError": bool(result.get("isError", False)),
            }, ensure_ascii=False,
        )

    def uses_host_files(self, compound_name: str) -> bool:
        server, _ = self._resolve_tool(compound_name)
        return bool(server and (server.config.get("sandbox") or {}).get("filesystem") == "host")

    def permission(self, compound_name: str) -> str:
        server, _ = self._resolve_tool(compound_name)
        if not server:
            return "forbidden"
        configured = str(server.config.get("permission", "human_approval"))
        if configured == "forbidden":
            return "forbidden"
        sandbox = server.config.get("sandbox") or {}
        if sandbox.get("filesystem") == "host":
            return "human_approval"
        return configured
