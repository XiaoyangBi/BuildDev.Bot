"""Chat registration, approval and discovery against an isolated Streamable HTTP server."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from kore_next.agent import ModelClient, ModelReply, ToolExecutor
from kore_next.application import Application, RpcFault
from kore_next.config import Settings


class RemoteMcpTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.app = Application(Settings(data_dir=root/"data", workspace_dir=root/"work", user_skills_dir=root/"skills"))
        await self.app.db.initialize()
        self.cid = (await self.app.conversation_create({}))["conversation"]["id"]
        self.config = {"name": "atlas", "transport": "streamable-http", "url": "https://atlas.example/mcp",
                       "description": "Catalog search", "call_timeout_seconds": 120}
        self.methods = []
        self.refuse = False
        self.drop = False
        real_client = httpx.AsyncClient
        def client(**kwargs):
            return real_client(**kwargs, transport=httpx.MockTransport(self.handle))
        self.enterContext(patch("kore_next.mcp_http.httpx.AsyncClient", client))
        self.enterContext(patch("kore_next.mcp_http.validate_public_url", new=AsyncMock()))
        self.addAsyncCleanup(self.app.mcp_manager.close)

    def handle(self, request):
        self.assertEqual(str(request.url), self.config["url"])
        self.assertNotIn("authorization", request.headers)
        if request.method == "DELETE":
            self.methods.append("DELETE")
            return httpx.Response(204)
        message = json.loads(request.content)
        method = message["method"]
        self.methods.append(method)
        if self.refuse:
            return httpx.Response(401)
        if method == "initialize":
            return httpx.Response(200, headers={"Mcp-Session-Id": "test-session"},
                json={"jsonrpc": "2.0", "id": message["id"], "result": {"protocolVersion": "2025-06-18",
                     "capabilities": {"tools": {}}, "serverInfo": {"name": "atlas", "version": "1"}}})
        self.assertEqual(request.headers["mcp-session-id"], "test-session")
        self.assertEqual(request.headers["mcp-protocol-version"], "2025-06-18")
        if method == "notifications/initialized":
            return httpx.Response(202)
        if method == "tools/list":
            if not message["params"].get("cursor"):
                page = {"tools": [{"name": "lookup", "inputSchema": {"type": "object"}}], "nextCursor": "more"}
                frame = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": page})
                return httpx.Response(200, headers={"content-type":"text/event-stream"},
                                      content=(": ping\r\n\r\nevent: message\r\ndata: "+frame+"\r\n\r\n").encode())
            self.assertEqual(message["params"]["cursor"], "more")
            result = {"tools": [{"name":"recent", "inputSchema":{"type":"object"}}]}
        else:
            self.assertEqual(method, "tools/call")
            self.assertEqual(message["params"]["name"], "lookup")
            if self.drop:
                return httpx.Response(503)
            result = {"content": [], "structuredContent": {"found": 2}, "isError": False}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": message["id"], "result": result})

    async def test_chat_approval_registers_and_activates_discovered_tool_in_same_run(self):
        approval_event = asyncio.Event()
        calls = []
        async def event(method, data):
            if method == "approval.required":
                calls.append(data)
                approval_event.set()
        steps = [("tool_catalog", {"query":"mcp_connect"}), ("mcp_connect", self.config),
                 ("tool_catalog", {"query":"mcp__atlas__lookup"})]
        schemas = []
        async def model(client, messages, extra, base, **kwargs):
            schemas.append({t["function"]["name"] for t in [*base,*extra]})
            index = len(schemas)-1
            if index < len(steps):
                name, args = steps[index]
                return ModelReply(None, None, [{"id": str(index), "name": name, "arguments": args}], {})
            return ModelReply("Connected.", None, [], {})
        with patch.object(self.app, "broadcast", event), patch.object(ModelClient, "complete", model), patch.object(self.app, "_post_run", new=AsyncMock()):
            task = asyncio.create_task(self.app.conversation_send({"conversation_id":self.cid,
                "content":"请添加 atlas MCP，使用 "+self.config["url"]+"，调用超时 120 秒。"}))
            try:
                await asyncio.wait_for(approval_event.wait(), 10)
                self.assertEqual(self.methods, [])
                self.assertEqual(calls[0]["arguments"]["url"], self.config["url"])
                self.assertEqual(calls[0]["available_scopes"], ["once"])
                await self.app.approval_approve({"approval_id": calls[0]["id"], "scope":"once"})
                await asyncio.wait_for(task, 10)
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
        self.assertIn("mcp_connect", schemas[1])
        self.assertIn("mcp__atlas__lookup", schemas[-1])
        listed = (await self.app.extension_list({}))["mcp"]["servers"]
        self.assertEqual((listed[0]["state"], listed[0]["tool_names"]), ("running", ["lookup","recent"]))
        self.assertEqual(self.methods, ["initialize","notifications/initialized","tools/list","tools/list"])
        messages = (await self.app.conversation_get({"conversation_id":self.cid}))["messages"]
        receipt = next(json.loads(m["content"]) for m in messages if m.get("tool_call_id") == "1")
        self.assertTrue(receipt["connected"])
        self.assertEqual(receipt["call_timeout_seconds"], 120)

    async def test_reconnect_persistence_and_uncertain_call(self):
        self.refuse = True
        result = await self.app.mcp_add(self.config)
        self.assertEqual(result["server"]["state"], "failed")
        self.assertIn("401", result["server"]["error"])
        self.assertEqual(len((await self.app._mcp())["servers"]), 1)
        self.refuse = False
        await self.app.mcp_reconnect({"name": "atlas"})
        # Repeating the same registration preserves the live session.
        count = len(self.methods)
        await self.app._register_mcp(self.config, connect_now=True)
        self.assertEqual(len(self.methods), count)
        with self.assertRaises(RpcFault):
            await self.app._register_mcp({**self.config, "url": "https://other.example/mcp"}, connect_now=True)
        envelope = json.loads(await self.app.mcp_manager.call("mcp__atlas__lookup", {}))
        self.assertEqual(envelope["structuredContent"], {"found": 2})
        self.drop = True
        with self.assertRaisesRegex(RuntimeError,"was not repeated"):
            await self.app.mcp_manager.call("mcp__atlas__lookup", {})
        self.assertEqual(self.methods.count("tools/call"), 2)
        await self.app.mcp_set_enabled({"name":"atlas", "enabled":False})
        self.assertEqual(self.app.mcp_manager.tool_definitions(), [])
        await self.app.mcp_set_enabled({"name":"atlas", "enabled":True})
        self.assertEqual(len(self.app.mcp_manager.tool_definitions()), 2)
        await self.app.mcp_delete({"name":"atlas"})
        self.assertEqual((await self.app._mcp())["servers"], [])
        self.assertEqual(self.app.mcp_manager.tool_definitions(), [])

    async def test_model_alias_preserves_external_tool_name(self):
        await self.app.mcp_add(self.config)
        server = self.app.mcp_manager.servers["atlas"]
        original = "catalog." + "detailed_inventory_" * 5
        server.tools = [{"name": original, "inputSchema": {"type": "object"}}]
        definition, = self.app.mcp_manager.tool_definitions()
        alias = definition["function"]["name"]
        self.assertRegex(alias, r"^[A-Za-z0-9_-]{1,64}$")
        self.assertIn(original, definition["function"]["description"])
        self.assertEqual(self.app.mcp_manager.permission(alias), "human_approval")
        with patch.object(server, "request", new=AsyncMock(return_value={"content": []})) as request:
            await self.app.mcp_manager.call(alias, {"query":"demo"})
            request.assert_awaited_once_with("tools/call", {"name": original, "arguments": {"query":"demo"}})

    async def test_denial_plan_and_import(self):
        executor = ToolExecutor(self.app.settings, AsyncMock(return_value=False), AsyncMock(), AsyncMock(),
                                self.app.mcp_manager, self.app.computer, self.app)
        executor.activate_tools("mcp_connect", "normal")
        with self.assertRaisesRegex(PermissionError,"Denied"):
            await executor.execute("run","mcp_connect",self.config,"id")
        with self.assertRaisesRegex(PermissionError,"plan mode"):
            await executor.execute("run","mcp_connect",self.config,"id",mode="plan")
        self.assertEqual((await self.app._mcp())["servers"], [])
        self.assertEqual(self.methods, [])
        for invalid in ({"headers":{"Authorization":"test"}},{"auth":"oauth2"},{"url":"http://atlas.example/mcp"}):
            with self.subTest(invalid=invalid), self.assertRaises(RpcFault):
                await self.app.mcp_add({**self.config, **invalid})
        raw = json.dumps({"mcpServers":{"atlas":{"type":"http","url":self.config["url"],"timeout":120,"auth":"none"}}})
        params = {"input":raw}
        preview = await self.app.extension_import_preview(params)
        imported = await self.app.extension_import_apply({**params, "confirmed":True, "fingerprint":preview["plan"]["fingerprint"]})
        self.assertFalse(imported["restart_required"])
        self.assertEqual(imported["mcp_servers"][0]["tool_names"], ["lookup","recent"])
