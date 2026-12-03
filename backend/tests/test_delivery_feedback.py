"""本机应用与项目建议的用户边界。

[INPUT]: 临时 Host、真实 HTTP 预览和受控 GitHub 响应。
[OUTPUT]: 验证账户隔离、重开、版本、端侧录音入口及反馈状态机。
[POS]: 不用付费模型，不向真实仓库写评论。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import tempfile
import json
import asyncio
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

import httpx

from kore_next.agent import ToolExecutor
from kore_next.application import Application
from kore_next.config import Settings


class DeliveryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.host = Application(Settings(data_dir=root/"data",workspace_dir=root/"work",user_skills_dir=root/"skills"))
        self.addAsyncCleanup(self.host.apps.close)
        await self.host.db.initialize()
        await self.host.session_work.ensure_main()
        cid = (await self.host.conversation_create({}))["conversation"]["id"]
        self.run = await self.host._new_run(cid,"/app journal","normal")

    async def test_tikhub_key_guidance_resumes_original_query(self):
        h=self.host
        tool=ToolExecutor(h.settings,h._request_approval,h.publish_artifact,h.remember,h.mcp_manager,h.computer,h)
        tool.activate_tools("social_read","normal")
        args={"platform":"reddit","action":"search","value":"editor"}
        cards=asyncio.Queue()
        async def capture(method,params):
            if method=="approval.required":
                cards.put_nowait(dict(params))
        with patch.dict(os.environ,TIKHUB_API_KEY=""),patch.object(h,"broadcast",capture),patch("kore_next.agent.social_read",new_callable=AsyncMock,return_value={"sample":[]}) as fetch:
            for i in range(2):
                task=asyncio.create_task(tool.execute(self.run["id"],"social_read",args,str(i)))
                card=await asyncio.wait_for(cards.get(),3)
                self.assertEqual(card["needs_tikhub_key"],i==0)
                if not i:
                    await h.approval_approve({"approval_id":card["id"],"tikhub_key":"unit-test-secret"})
                    await task
                    fetch.assert_awaited_once_with("reddit","search","editor",key="unit-test-secret")
                    self.assertNotIn("unit-test-secret",str(await h.approval_get({"approval_id":card["id"]})))
                else:
                    await h.approval_deny({"approval_id":card["id"]})
                    with self.assertRaises(PermissionError):
                        await task
                    self.assertEqual(fetch.await_count,1)

    async def test_design_tool_reads_both_volumes_in_plan(self):
        h = self.host
        tool = ToolExecutor(h.settings, AsyncMock(), h.publish_artifact, h.remember, h.mcp_manager, h.computer, h)
        async def read(**args):
            return json.loads(await tool.execute(self.run["id"], "design_read", args, "design", mode="plan"))
        catalog = (await read())["profiles"]
        self.assertEqual(len(catalog), 74)
        for name in ("airbnb", "notion", "zapier"):
            page = await read(profile=name)
            self.assertIn("colors:", page["text"])
            self.assertTrue((await read(profile=name, offset=page["next_offset"]))["text"])
        with self.assertRaises(ValueError):
            await read(profile="../.env")

    async def test_independent_accounts_bundle_reopen_and_revision(self):
        async def publish(title):
            return await self.host.tool_call("app_publish", {"project":"diary","title":title,"fields":["天气"]},run_id=self.run["id"],mode="normal")
        first = await publish("日记")
        with patch("kore_next.app_delivery.subprocess.run", return_value=subprocess.CompletedProcess([],1,"","broken entry")), \
             self.assertRaisesRegex(ValueError, "broken entry"):
            await publish("错误版本")
        still_live = await self.host.app_preview({"artifact_id":first["artifact"]["id"]})
        self.assertEqual(still_live["url"], first["local_preview"])
        async with httpx.AsyncClient(base_url=first["local_preview"],trust_env=False) as c:
            self.assertEqual((await c.get("/entries")).status_code,401)
            for user in ("alpha","beta"):
                token = (await c.post("/account/register",json={"user":user,"password":"long password"})).json()["token"]
                c.headers["Authorization"]="Bearer "+token
                self.assertEqual((await c.get("/entries")).json(),[])
                if user=="alpha":
                    with patch.object(self.host.dictation,"transcribe",new=AsyncMock(return_value={"text":"draft"})):
                        text=(await c.post("/speech",headers={"content-type":"application/octet-stream"},content=b"audio")).json()["text"]
                    self.assertEqual((await c.get("/entries")).json(),[])
                    (await c.post("/entries",json={"text":text})).raise_for_status()
        await self.host.apps.close()
        second = await publish("更新的日记")
        self.assertEqual(second["artifact"]["version"],2)
        url=(await self.host.app_preview({"artifact_id":second["artifact"]["id"]}))["url"]
        async with httpx.AsyncClient(base_url=url,trust_env=False) as c:
            token=(await c.post("/account/login",json={"user":"alpha","password":"long password"})).json()["token"]
            self.assertEqual((await c.get("/entries",headers={"Authorization":"Bearer "+token})).json(),["draft"])
        package = self.host.settings.data_dir/"artifacts"/second["artifact"]["id"]/"record-app.zip"
        with ZipFile(package) as z:
            self.assertIn("record_page.html",z.namelist())
            self.assertEqual(z.read("ACCEPTANCE.md").decode().splitlines()[::2], second["checks"])
            self.assertFalse(any(".sqlite" in n for n in z.namelist()))

    async def test_feedback_changes_delivery_and_stale_actions_are_rejected(self):
        gh=self.host.github
        issue={"state":"open","labels":[{"name":"blocked"}],"updated_at":"v1"}
        with patch.object(gh,"request",new=AsyncMock(return_value=issue)):
            receipt=await gh.watch({"repo":"acme/test","number":3})
        async def row():
            return await self.host.db.fetchone("SELECT * FROM github_watch WHERE id=?",(receipt["watch_id"],))
        r=await row()
        self.assertFalse(await gh.observe(r,issue))
        await gh.feedback({"card":r["card"],"action":"later"})
        self.assertFalse(await gh.observe(r,dict(issue,updated_at="v2")))
        await self.host.db.execute("UPDATE github_watch SET until=0")
        self.assertTrue(await gh.observe(r,issue))
        with self.assertRaises(ValueError):
            await gh.feedback({"card":r["card"],"action":"accept"})
        await gh.feedback({"card":(await row())["card"],"action":"accept"})
        self.assertFalse(await gh.observe(r,issue))
        self.assertFalse(await gh.observe(r,dict(issue,updated_at="v2")))
        accepted=(await row())["card"]
        self.assertTrue(await gh.observe(r,dict(issue,labels=[])))
        self.assertFalse(await gh.observe(r,dict(issue,labels=[])))
        expired=await self.host.db.fetchone("SELECT context_json FROM session_deliveries WHERE id=?",(accepted,))
        self.assertTrue(json.loads(expired[0])["data"]["expired"])
        self.assertTrue(await gh.observe(r,dict(issue,updated_at="v3")))
        await gh.feedback({"card":(await row())["card"],"action":"irrelevant"})
        self.assertFalse(await gh.observe(r,dict(issue,updated_at="v3")))

    async def test_explicit_handoff_preserves_source_and_deduplicates(self):
        from kore_next.session_work import MAIN_SESSION
        from kore_next.application import RpcFault
        h=self.host
        cid=self.run["conversation_id"]
        for text in ("only this","keep private"):
            await h.db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'user',?,'now')",(cid,text))
        msg=(await h.db.fetchone("SELECT id FROM messages WHERE content='only this'"))[0]
        for _ in range(2):
            receipt=await h.methods()["conversation.handoff"]({"conversation_id":cid,"message_id":msg})
            self.assertEqual(receipt["sessionId"],MAIN_SESSION)
        result=await h.conversation_get({"conversation_id":MAIN_SESSION})
        shared,=result["messages"]
        self.assertEqual(shared["message_context"]["data"],{"session_id":cid,"message_id":msg})
        self.assertIn("only this",shared["content"])
        self.assertNotIn("keep private",shared["content"])
        with self.assertRaises(RpcFault):
            await h.conversation_handoff({"conversation_id":cid,"message_id":shared["id"]})

    async def test_denied_comment_never_calls_github(self):
        h=self.host
        tool=ToolExecutor(h.settings,AsyncMock(return_value=False),h.publish_artifact,h.remember,h.mcp_manager,h.computer,h)
        with patch.object(h.github,"request",new=AsyncMock()) as remote, self.assertRaises(PermissionError):
            await tool.execute(self.run["id"],"github_comment",{"repo":"acme/test","number":1,"body":"Reply"},"c")
        remote.assert_not_awaited()

    async def test_stalled_reminder_respects_feedback(self):
        from kore_next.session_work import MAIN_SESSION
        work=self.host.session_work
        g=await work.goal(MAIN_SESSION,{"title":"test","instruction":"follow up"},True)
        await self.host.db.execute("UPDATE conversations SET updated_at='2020-01-01' WHERE id=?",(g["session_id"],))
        self.assertTrue(await work.remind_stalled())
        card=(await self.host.db.fetchone("SELECT id FROM session_deliveries WHERE id LIKE 'stalled:%'"))[0]
        await self.host.project_feedback({"card":card,"action":"later"})
        self.assertFalse(await work.remind_stalled())
        await self.host.db.execute("UPDATE messages SET created_at='2020-01-01'")
        await self.host.db.execute("UPDATE session_deliveries SET context_json=json_set(context_json,'$.data.until',0) WHERE id=?",(card,))
        self.assertTrue(await work.remind_stalled())
        new=(await self.host.db.fetchone("SELECT id FROM session_deliveries WHERE id LIKE 'stalled:%' ORDER BY message_id DESC"))[0]
        await self.host.project_feedback({"card":new,"action":"irrelevant"})
        await work.goal(MAIN_SESSION,{"goal_id":g["id"],"kind":"note","content":"updated"},False)
        await self.host.db.execute("UPDATE messages SET created_at='2020-01-01'")
        self.assertFalse(await work.remind_stalled())
