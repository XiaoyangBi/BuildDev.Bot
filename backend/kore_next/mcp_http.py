"""Streamable HTTP transport for MCP tool servers, with JSON and SSE responses."""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from .network_policy import validate_public_url
from .util import now

MAX_RESPONSE = 8 * 1024 * 1024
SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2025-11-25")


def remote_endpoint(value: Any) -> str:
    url = str(value or "").strip()
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Streamable HTTP requires an HTTPS endpoint without embedded credentials or a fragment")
    return url


async def response_messages(response: httpx.Response):
    media_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in {"application/json", "text/event-stream"}:
        raise ValueError("The MCP endpoint returned neither JSON nor an event stream")
    buffer = bytearray()
    data = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > MAX_RESPONSE:
            raise ValueError("MCP response exceeds the size limit")
        buffer.extend(chunk)
        if media_type == "text/event-stream":
            while b"\n" in buffer:
                end = buffer.index(b"\n")
                line = bytes(buffer[:end]).rstrip(b"\r")
                del buffer[:end+1]
                if line.startswith(b"data:"):
                    data.append(line[5:].lstrip(b" "))
                elif not line and data:
                    yield json.loads(b"\n".join(data))
                    data.clear()
    if media_type == "application/json":
        yield json.loads(buffer)


@dataclass
class HttpMcpServer:
    config: dict[str, Any]
    tools: list[dict[str, Any]] = field(default_factory=list)
    started_at: str | None = None
    last_call_at: str | None = None
    restart_count: int = 0
    error: str | None = None
    sequence: int = 0
    version: str = ""
    session: str = ""
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def start(self):
        self.error = self.started_at = None
        self.tools = []
        self.version = self.session = ""
        init = await self.request("initialize", {
            "protocolVersion": SUPPORTED_VERSIONS[0], "capabilities": {},
            "clientInfo": {"name":"BuildDev.Bot", "version":"0.1"},
        })
        self.version = init.get("protocolVersion", "")
        if self.version not in SUPPORTED_VERSIONS:
            raise ValueError("MCP server returned an unsupported protocol version")
        await self._exchange("POST", {"jsonrpc":"2.0", "method":"notifications/initialized"})
        if isinstance(init.get("capabilities"), dict) and "tools" not in init["capabilities"]:
            self.started_at = now()
            return
        found = []
        cursors = set()
        cursor = None
        while True:
            page = await self.request("tools/list", {"cursor":cursor} if cursor else {})
            entries = page.get("tools")
            if not isinstance(entries, list) or any(not isinstance(t, dict) or not isinstance(t.get("name"),str) or not t["name"] for t in entries):
                raise ValueError("Invalid MCP tool list")
            found.extend(entries)
            cursor = page.get("nextCursor")
            if not cursor:
                break
            if not isinstance(cursor,str) or cursor in cursors or len(cursors) >= 100:
                raise ValueError("Invalid MCP tool pagination")
            cursors.add(cursor)
        self.tools = found
        self.started_at = now()

    async def _exchange(self, method, message=None):
        url = remote_endpoint(self.config["url"])
        headers = {"Accept":"application/json, text/event-stream", "User-Agent":"BuildDev.Bot/0.1"}
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        deadline = float(self.config["call_timeout_seconds"])
        async with asyncio.timeout(deadline), httpx.AsyncClient(timeout=deadline, follow_redirects=False) as client:
            await validate_public_url(url)
            async with client.stream(method, url, headers=headers, json=message) as res:
                if res.status_code in {401,403}:
                    raise PermissionError(f"MCP HTTP {res.status_code}: the endpoint requires authorization; check its authentication instructions")
                if not res.is_success:
                    raise ValueError(f"MCP endpoint returned HTTP {res.status_code}")
                if method == "DELETE" or "id" not in message:
                    return {}
                if message["method"] == "initialize":
                    self.session = res.headers.get("Mcp-Session-Id", "")
                    if any(not 33 <= ord(ch) <= 126 for ch in self.session):
                        raise ValueError("Invalid MCP session header")
                async for frame in response_messages(res):
                    if not isinstance(frame,dict) or frame.get("jsonrpc") != "2.0" or frame.get("id") != message["id"]:
                        continue
                    if "error" in frame:
                        raise ValueError(f"MCP request failed: {str(frame['error'].get('message','Unknown error'))[:300]}")
                    if isinstance(frame.get("result"),dict):
                        return frame["result"]
                raise ValueError("MCP stream ended before the matching response")

    async def request(self, method, params):
        async with self.lock:
            self.sequence += 1
            result = await self._exchange("POST", {"jsonrpc":"2.0", "id":self.sequence, "method":method, "params":params})
            self.last_call_at = now()
            return result

    async def close(self):
        if self.session:
            try:
                await asyncio.wait_for(self._exchange("DELETE"), timeout=3)
            except (OSError, TimeoutError, ValueError, httpx.HTTPError):
                pass
        self.session = ""
        self.tools = []

    async def restart(self):
        self.restart_count += 1
        await self.close()
        await asyncio.wait_for(self.start(), timeout=self.config.get("startup_timeout_seconds",20))
