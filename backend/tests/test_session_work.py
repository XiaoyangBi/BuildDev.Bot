"""对话派生工作的隔离集成测试。

[INPUT]: 临时 SQLite 与本机 ASGI 应用；不连接模型。
[OUTPUT]: 验证预排期、会话隔离、Demo 交付、跨会话记忆与档案失效。
[POS]: 用真实服务方法验证系统边界，不读取用户数据库。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import asyncio
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

import httpx

from kore_next.application import Application, RpcFault
from kore_next.agent import ModelClient, ModelReply
from kore_next.config import Settings
from kore_next.runtime_policy import RuntimePolicyError


class SessionTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.app = Application(Settings(data_dir=root/"data", workspace_dir=root/"work", user_skills_dir=root/"skills"))
        await self.app.db.initialize()
        self.cid = (await self.app.conversation_create({}))["conversation"]["id"]
        self.run = await self.app._new_run(self.cid, "check weekly", "normal")
        self.params = dict(title="check", kind="once", run_at="2025-01-01T08:00:00+08:00", prompt="instruction")

    async def tool(self, name, **params):
        return await self.app.tool_call(name, params, run_id=self.run["id"], mode="normal")

    async def test_personal_chat_files_identity_and_reaction(self):
        from kore_next.session_work import MAIN_SESSION
        import base64
        await self.app.session_work.ensure_main()
        await self.app.chat_identity(dict(user="林",agent="小树"))
        reply=ModelReply("收到附件",None,[],{})
        with patch.object(ModelClient,"complete",return_value=reply),patch.object(self.app,"_post_run",new=AsyncMock()):
            await self.app.conversation_send(dict(conversation_id=self.cid,content="整理资料",files=[
                {"name":"笔记.md","data":base64.b64encode("作品集".encode()).decode()}]))
        messages=(await self.app.conversation_get({"conversation_id":self.cid}))["messages"]
        file=messages[0]["files"][0]
        self.assertEqual((await self.app.chat_preview(dict(conversation_id=self.cid,id=file["id"])))["text"],"作品集")
        self.assertIn(file["path"],self.app._history_for_model(messages)[0]["content"])
        with self.assertRaises(RpcFault):
            await self.app.chat_preview(dict(conversation_id=MAIN_SESSION,id=file["id"]))
        await self.tool("message_react",emoji="👍",message_id=messages[0]["id"])
        self.assertEqual((await self.app.conversation_get({"conversation_id":self.cid}))["messages"][0]["reaction"],"👍")
        self.assertEqual((await self.app.chat_identity({}))["agent"],"小树")
        one,two=await asyncio.gather(*(self.app.run_side_chat({"run_id":self.run["id"]}) for _ in range(2)))
        self.assertEqual(one,two)
        main=(await self.app.conversation_get({"conversation_id":MAIN_SESSION}))["messages"]
        self.assertEqual(main[-1]["message_context"]["data"]["session_id"],one["chat"])

    async def test_weekly_board_intent_delivery_and_stop(self):
        from kore_next import discover
        from kore_next.session_work import MAIN_SESSION
        await self.app.session_work.ensure_main()
        g=await self.app.session_work.goal(MAIN_SESSION,dict(title="找工作",instruction="每周筛选岗位",cadence_days=7,
            stages=[{"title":"整理作品集","due":"2026-12-07"}]),True)
        args=dict(goal_id=g["id"],kind="note",content="已有作品集",completed_stage=1,
                  record=dict(key="staff",title="工程师",status="待跟进",action="准备申请",instruction="起草申请材料"))
        await self.app.session_work.goal(g["session_id"],args,False)
        job=(await self.app.automation_get({"automation_id":g["id"]}))["automation"]
        self.assertEqual(job["schedule"]["interval_seconds"],7*86400)
        reply=ModelReply("本周进度报告",None,[],{})
        with patch.object(ModelClient,"complete",return_value=reply),patch.object(self.app,"_post_run",new=AsyncMock()):
            p=dict(goal_id=g["id"],record="staff",revision=2)
            first,second=await asyncio.gather(self.app.goal_intent(p),self.app.goal_intent(p))
            self.assertEqual(first,second)
            await asyncio.gather(*list(self.app.running.values()))
            past="2020-01-01T00:00:00Z"
            await self.app.db.execute("UPDATE automations SET next_run_at=?,data_json=json_set(data_json,'$.next_run_at',?) WHERE id=?",(past,past,g["id"]))
            review=await self.app._claim_automation_occurrence(g["id"])
            self.assertEqual(review["conversation_id"],g["session_id"])
            await self.app._execute_run(review)
        cards=(await discover.feed(self.app.db))["cards"]
        card=next(c for c in cards if c["kind"]=="weekly")
        self.assertEqual(card["chat"],g["session_id"])
        await discover.opened(self.app.db,card["id"])
        self.assertTrue(next(c for c in (await discover.feed(self.app.db))["cards"] if c["id"]==card["id"])["seen"])
        await self.app.goal_stop({"goal_id":g["id"]})
        self.assertIsNone(await self.app._claim_automation_occurrence(g["id"]))
        with self.assertRaises(RpcFault):await self.app.goal_intent(p)
        self.assertEqual((await self.app.goal_boards({"conversation_id":g["session_id"]}))["goals"][0]["status"],"stopped")

    async def test_source_condition_only_delivers_on_transition(self):
        from kore_next import discover,source_watch
        from kore_next.session_work import MAIN_SESSION
        await self.app.session_work.ensure_main()
        rule=source_watch.config({"url":"https://example.com/fares","field":"fare.price","condition":"below","target":"500"})
        value,_=source_watch.sample(rule,'{"fare":{"price":450}}',None)
        goal=await self.app.proactive_service.create_goal(title="机票",observation_key="fare",operator="lt",target=500,
            watch=rule,conversation_id=self.cid,quiet_hours_start="00:00",quiet_hours_end="00:00")
        alerts=[]
        for n in (550,value,value,600):
            await self.app.proactive_service.record_observation(goal_id=goal["id"],value=n,source=rule["url"])
            decisions=await self.app.proactive_service.evaluate_pending()
            alerts.extend(d["action"] for d in decisions)
            await self.app._announce_decisions(decisions)
        self.assertEqual(alerts,["silence","notify","silence","silence"])
        self.assertFalse(any(c["kind"]=="monitor_alert" for c in (await discover.feed(self.app.db))["cards"]))
        posts=(await self.app.conversation_get({"conversation_id":self.cid}))["messages"]
        self.assertEqual(sum((m["message_context"] or {}).get("kind")=="monitor_alert" for m in posts),1)
        await self.tool("watch_stop",goal_id=goal["id"])
        self.assertEqual((await self.tool("watch_list"))["goals"][0]["status"],"stopped")

    async def test_schedule_preview_respects_selected_zone_and_clock_changes(self):
        preview = self.app.automation_preview_once
        for zone, expected in (("UTC", "09:00"), ("Asia/Shanghai", "01:00")):
            instant = await preview(dict(timezone=zone, local_time="2099-01-15T09:00"))
            self.assertEqual(instant["run_at"], f"2099-01-15T{expected}:00+00:00")
            created = await self.app.automation_create(dict(self.params, timezone=zone, **instant))
            self.assertIn(expected, created["automation"]["next_run_at"])
        for local, reason in (("2026-03-08T02:30", "nonexistent"), ("2026-11-01T01:30", "ambiguous")):
            with self.assertRaisesRegex(RpcFault, reason):
                await preview(dict(timezone="America/New_York", local_time=local))

    async def test_decision_waits_and_resumes_same_run_exactly_once(self):
        requested = asyncio.Event()
        inputs = []
        async def event(method, data):
            if method == "question.required":
                requested.set()
        async def model(client, messages, *args, **kwargs):
            inputs.append(list(messages))
            if len(inputs) == 1:
                return ModelReply(None, None, [
                    dict(id="early-write",name="write_file",arguments={"path":"premature.txt","content":"UTC"}),
                    dict(id="time-zone",name="ask_user",arguments={"question":"UTC or Beijing?"})], {})
            return ModelReply("Using Beijing", None, [], {})
        with patch.object(self.app,"broadcast",event), patch.object(ModelClient,"complete",model), patch.object(self.app,"_post_run",new=AsyncMock()):
            send = asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid,content="fix date boundary")))
            await asyncio.wait_for(requested.wait(),5)
            q, = (await self.app.question_list({}))["questions"]
            args = dict(id=q["id"],conversation_id=self.cid,answer="Beijing")
            with self.assertRaises(RpcFault):
                await self.app.question_answer(dict(args,conversation_id="other"))
            self.assertEqual(len(inputs),1)
            started, release = asyncio.Event(), asyncio.Event()
            original = self.app.questions.answer
            async def delayed(*fields):
                started.set()
                await release.wait()
                return await original(*fields)
            with patch.object(self.app.questions,"answer",delayed):
                rpc = asyncio.create_task(self.app.question_answer(args))
                await asyncio.wait_for(started.wait(),5)
                rpc.cancel()
                await asyncio.gather(rpc,return_exceptions=True)
                release.set()
                await asyncio.wait_for(asyncio.shield(send),5)
            self.assertEqual(await self.app.question_answer(args), {"status":"answered"})
            with self.assertRaises(RpcFault):
                await self.app.question_answer(dict(args,answer="UTC"))
            result = await asyncio.wait_for(send,5)
        self.assertEqual(result["run"]["id"], q["run_id"])
        self.assertIn("Skipped",inputs[-1][-2]["content"])
        self.assertFalse((self.app.settings.workspace_dir/"premature.txt").exists())
        self.assertEqual(inputs[-1][-1]["tool_call_id"], "time-zone")
        self.assertEqual(inputs[-1][-1]["content"], "Beijing")
        self.assertEqual((await self.app.question_list({}))["questions"],[])
        history = await self.app.conversation_get(dict(conversation_id=self.cid))
        self.assertEqual([(x["question"], x["answer"]) for x in history["answers"]],[("UTC or Beijing?", "Beijing")])

    async def test_question_mode_changes_prompt_tools_and_saved_run(self):
        for before,after in [("normal","plan"),("plan","normal")]:
            requested = asyncio.Event()
            calls = []
            async def event(method, data):
                if method=="question.required": requested.set()
            async def model(client,messages,extra,base,**kwargs):
                calls.append((messages[0]["content"],{t["function"]["name"] for t in base}))
                if len(calls)==1:
                    return ModelReply(None,None,[dict(id="mode-choice",name="ask_user",arguments={"question":"Which folder?"})],{})
                return ModelReply("1. Review examples",None,[],{})
            with patch.object(self.app,"broadcast",event), patch.object(ModelClient,"complete",model), patch.object(self.app,"_post_run",new=AsyncMock()):
                work=asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid,content="Review next steps",mode=before)))
                await asyncio.wait_for(requested.wait(),8)
                q,=(await self.app.question_list({"conversation_id":self.cid}))["questions"]
                self.assertEqual(q["mode"],before)
                args=dict(id=q["id"],conversation_id=self.cid,answer="examples",mode=after)
                await self.app.question_answer(args)
                result=await asyncio.wait_for(work,8)
                await self.app.question_answer(args)
                with self.assertRaises(RpcFault):
                    await self.app.question_answer(dict(args,mode=before))
            self.assertEqual(result["run"]["mode"],after)
            self.assertEqual((await self.app.run_get({"run_id":q["run_id"]}))["run"]["mode"],after)
            self.assertEqual("PLAN MODE" in calls[-1][0],after=="plan")
            self.assertEqual("write_file" in calls[-1][1],after=="normal")
            self.assertEqual(bool(result["plan_task_id"]),after=="plan")

    async def test_stopping_a_decision_retracts_it_and_rejects_stale_reply(self):
        requested, resolved = asyncio.Event(), asyncio.Event()
        async def event(method, data):
            if method == "question.required": requested.set()
            if method == "question.resolved": resolved.set()
        reply = ModelReply(None,None,[dict(id="decision",name="ask_user",arguments={"question":"Which branch?"})],{})
        with patch.object(self.app,"broadcast",event), patch.object(ModelClient,"complete",return_value=reply):
            send = asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid,content="choose branch")))
            await asyncio.wait_for(requested.wait(),5)
            q, = (await self.app.question_list({}))["questions"]
            await self.app.run_interrupt(dict(run_id=q["run_id"]))
            await asyncio.gather(send,return_exceptions=True)
            self.assertTrue(resolved.is_set())
            with self.assertRaises(RpcFault):
                await self.app.question_answer(dict(id=q["id"],conversation_id=self.cid,answer="main"))
            self.assertFalse((await self.app.question_list({}))["questions"])

    async def test_steer_text_preserves_visible_prefix_and_request_order(self):
        streaming = asyncio.Event()
        inputs = []
        async def model(client, messages, *args, **sinks):
            inputs.append(list(messages))
            if len(inputs) == 1:
                await sinks["on_text_delta"]("visible prefix")
                await sinks["on_reasoning_delta"]("private fragment")
                streaming.set()
                await asyncio.Event().wait()
            return ModelReply("focused answer", None, [], {})
        with patch.object(ModelClient, "complete", model), patch.object(self.app, "_post_run", new=AsyncMock()):
            send = asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid, content="review both")))
            await asyncio.wait_for(streaming.wait(), 5)
            rid = next(iter(self.app.steering))
            request = dict(run_id=rid, conversation_id=self.cid, request_id="one", content="only the second")
            await self.app.run_steer(request)
            result = await asyncio.wait_for(send, 5)
            self.assertEqual(result["run"]["id"], rid)
            self.assertEqual((await self.app.run_steer(request))["status"], "applied")
            with self.assertRaises(RpcFault):
                await self.app.run_steer(dict(request, request_id="late"))
        history = (await self.app.conversation_get({"conversation_id": self.cid}))["messages"]
        self.assertEqual([m["content"] for m in history], ["review both", "visible prefix", "only the second", "focused answer"])
        self.assertNotIn("private fragment", str(inputs[-1]))
        self.assertEqual(inputs[-1][-1]["content"], "only the second")

    async def test_steer_leaves_partial_tool_arguments_intact_then_skips_dispatch(self):
        building, release = asyncio.Event(), asyncio.Event()
        count = 0
        async def model(client, messages, *args, **sinks):
            nonlocal count
            count += 1
            if count == 1:
                client.assembling_tool = True
                building.set()
                await release.wait()
                return ModelReply(None, None, [dict(id="old", name="write_file", arguments={})], {})
            return ModelReply("redirected", None, [], {})
        with patch.object(ModelClient, "complete", model), patch("kore_next.application.ToolExecutor.execute", new_callable=AsyncMock) as tool, patch.object(self.app, "_post_run", new=AsyncMock()):
            send = asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid, content="write")))
            await asyncio.wait_for(building.wait(), 5)
            request = dict(run_id=next(iter(self.app.steering)), conversation_id=self.cid, request_id="one", content="describe first")
            await self.app.run_steer(request)
            self.assertEqual(count, 1)
            release.set()
            self.assertEqual((await asyncio.wait_for(send, 5))["content"], "redirected")
            tool.assert_not_awaited()

    async def test_steer_detaches_tool_and_resolves_original_job_once(self):
        started, waiting, finish = asyncio.Event(), asyncio.Event(), asyncio.Event()
        calls, requests = [], []
        async def execute(executor, rid, name, args, call_id, **kwargs):
            calls.append(call_id)
            started.set()
            await finish.wait()
            return "failure 2: assertion mismatch"
        async def model(client, messages, *args, **kwargs):
            requests.append(list(messages))
            if len(requests) == 1:
                return ModelReply(None, None, [dict(id="read", name="read_file", arguments={"path":"log"}),
                                               dict(id="old-edit", name="write_file", arguments={})], {})
            if len(requests) == 2:
                self.assertEqual(messages[-1]["content"], "only failure two")
                jobs = (await self.app.conversation_activity({"conversation_id":self.cid}))["jobs"]
                self.assertEqual(jobs[0]["status"], "running")
                waiting.set()
                return ModelReply(None, None, [dict(id="wait", name="background_result", arguments={"job_id":jobs[0]["id"]})], {})
            self.assertIn("assertion mismatch", messages[-1]["content"])
            return ModelReply("second assertion failed", None, [], {})
        with patch.object(ModelClient, "complete", model), patch("kore_next.application.ToolExecutor.execute", execute), patch.object(self.app, "_post_run", new=AsyncMock()):
            send = asyncio.create_task(self.app.conversation_send(dict(conversation_id=self.cid, content="read test log")))
            await asyncio.wait_for(started.wait(), 5)
            await self.app.run_steer(dict(run_id=next(iter(self.app.steering)), conversation_id=self.cid, request_id="one", content="only failure two"))
            await asyncio.wait_for(waiting.wait(), 5)
            finish.set()
            self.assertEqual((await asyncio.wait_for(send, 5))["content"], "second assertion failed")
        self.assertEqual(calls, ["read"])
        jobs = (await self.app.conversation_activity({"conversation_id":self.cid}))["jobs"]
        self.assertEqual([job["status"] for job in jobs], ["completed"])

    async def test_message_edits_withdrawals_and_model_context(self):
        cid = (await self.app.conversation_create({}))["conversation"]["id"]
        await self.app._add_message(cid, {"role":"user","content":"original-lilac","files":[
            {"id":"fixture-file","path":"example.txt","name":"example.txt"}]})
        await self.app._add_message(cid, {"role":"assistant","content":"Earlier reply"})
        messages = (await self.app.conversation_get({"conversation_id":cid}))["messages"]
        target = {"conversation_id":cid, "message_id":messages[0]["id"], "revision":0}
        change = self.app.conversation_message_change
        with self.assertRaises(RpcFault):
            await change(dict(target,conversation_id=self.cid,action="withdraw"))
        with self.assertRaises(RpcFault):
            await change(dict(target,message_id=messages[1]["id"],action="edit",content="fake"))
        await self.app.db.set_json("conversation_summary:"+cid,{"summary":"original-lilac"})
        edit = dict(target,action="edit",content="updated-violet")
        self.assertEqual((await change(edit))["revision"],1)
        self.assertEqual(await change(edit),{"revision":1,"withdrawn":False})
        self.assertIsNone(await self.app.db.get_json("conversation_summary:"+cid,None))
        with self.assertRaises(RpcFault):
            await change(dict(target,action="withdraw"))
        self.assertFalse((await self.app.conversation_search({"query":"original-lilac"}))["matches"])
        self.assertEqual(len((await self.app.conversation_search({"query":"updated-violet"}))["matches"]),1)
        prompts = []
        async def model(client, messages, *args, **kwargs):
            prompts.append([m["content"] for m in messages if m["role"]=="user"])
            return ModelReply("Acknowledged",None,[],{})
        with patch.object(ModelClient,"complete",model),patch.object(self.app,"_post_run",new=AsyncMock()):
            await self.app.conversation_send(dict(conversation_id=cid,content="go on"))
            self.assertIn("updated-violet",prompts[-1][0])
            self.assertIn("example.txt",prompts[-1][0])
            self.assertEqual((await change(dict(target,revision=1,action="withdraw")))["revision"],2)
            await self.app.conversation_send(dict(conversation_id=cid,content="next turn"))
        self.assertEqual(prompts[-1], ["go on","next turn"])
        result = (await self.app.conversation_get({"conversation_id":cid}))["messages"]
        self.assertTrue(result[0]["withdrawn"])
        self.assertEqual(result[0]["content"],"")
        self.assertFalse(result[0].get("files"))
        self.assertEqual(result[1]["content"],"Earlier reply")
        self.assertFalse((await self.app.conversation_search({"query":"updated-violet"}))["matches"])

    async def test_withdraw_requires_confirmed_stop_and_invalidates_stale_recovery(self):
        cid = (await self.app.conversation_create({}))["conversation"]["id"]
        reached = asyncio.Event()
        async def wait_model(*args, **kwargs):
            reached.set()
            await asyncio.Event().wait()
        with patch.object(ModelClient,"complete", wait_model):
            task = asyncio.create_task(self.app.conversation_send({"conversation_id":cid,"content":"active fixture"}))
            try:
                await asyncio.wait_for(reached.wait(),8)
                msg, = (await self.app.conversation_get({"conversation_id":cid}))["messages"]
                change = dict(conversation_id=cid,message_id=msg["id"],revision=0,action="withdraw")
                with self.assertRaises(RpcFault) as busy:
                    await self.app.conversation_message_change(change)
                self.assertEqual(busy.exception.data["active_run_id"], msg["run_id"])
                await self.app.run_interrupt({"run_id":msg["run_id"]})
                await self.app.conversation_message_change(change)
                with self.assertRaisesRegex(RpcFault,"消息已更改"):
                    await self.app.run_recover({"run_id":msg["run_id"]})
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)

    async def test_confirmed_plan_starts_once_and_reuses_run(self):
        cid = (await self.app.conversation_create({}))["conversation"]["id"]
        task = await self.app.task_service.create(title="Review tests", goal="Review local tests", conversation_id=cid, status="pending")
        with patch.object(self.app, "_execute_run", new_callable=AsyncMock) as execute:
            starts = await asyncio.gather(*(self.app.task_plan_start({"task_id":task["id"]}) for _ in range(3)))
            self.assertEqual(len({r["run"]["id"] for r in starts}), 1)
            execute.assert_awaited_once()
        history = await self.app.conversation_get({"conversation_id":cid})
        self.assertEqual(len(history["messages"]), 1)
        self.assertEqual((await self.app.task_service.get(task["id"]))["status"], "active")

    async def test_convention_review_source_correction_and_workspace_recall(self):
        from uuid import uuid4
        args = dict(conversation_id=self.cid, text="Use pnpm", scope="workspace", request_id=uuid4().hex)
        entry = (await self.app.memory_convention(args))["memory"]
        self.assertEqual(entry["id"], (await self.app.memory_convention(args))["memory"]["id"])
        scope = (f"workspace:{self.app.settings.workspace_dir}",)
        recall = self.app.memory_service.recall_report
        self.assertFalse((await recall("install", scope_keys=scope))["selected"])
        checks = dict.fromkeys(("source","applicability","relevance","sensitive_information","prompt_injection"), True)
        await self.app.memory_approve({"memory_id":entry["id"], "checks":checks})
        other = (await self.app.conversation_create({}))["conversation"]["id"]
        reply = ModelReply("Use pnpm install.", None, [], {"input_tokens":4, "output_tokens":4, "total_tokens":8})
        with patch.object(ModelClient, "complete", return_value=reply) as model, patch.object(self.app, "_post_run", new=AsyncMock()):
            run = await self.app.conversation_send({"conversation_id":other, "content":"怎么装依赖？"})
        self.assertIn("Use pnpm", str(model.await_args.args[0]))
        detail = await self.app.conversation_get({"conversation_id":other,"with_memory":True})
        self.assertEqual(detail["recalls"][run["run"]["id"]][0]["source_ref"], entry["source_ref"])
        self.assertFalse((await recall("pnpm",scope_keys=("workspace:different",)))["selected"])
        updated = (await self.app.memory_convention(dict(args, request_id=uuid4().hex, revises=entry["id"], text="Use yarn")))["memory"]
        await self.app.memory_approve({"memory_id":updated["id"], "checks":checks})
        self.assertEqual([m["summary"] for m in (await recall("install", scope_keys=scope))["selected"]], ["Use yarn"])

    async def test_new_chat_reuses_only_latest_ordinary_empty_and_can_delete(self):
        from kore_next.session_work import MAIN_SESSION
        await self.app.session_work.ensure_main()
        requests=await asyncio.gather(*(self.app.conversation_create({"reuse_latest_empty":True}) for _ in range(5)))
        ids={r["conversation"]["id"] for r in requests}
        self.assertEqual(len(ids),1)
        self.assertEqual(sum(not r["reused"] for r in requests),1)
        cid=ids.pop()
        self.assertNotEqual(cid,MAIN_SESSION)
        await self.app._add_message(cid,{"role":"user","content":"Delete this searchable fixture"})
        next_chat=await self.app.conversation_create({"reuse_latest_empty":True})
        self.assertFalse(next_chat["reused"])
        await self.app.conversation_delete({"conversation_id":cid})
        self.assertFalse((await self.app.conversation_search({"query":"searchable fixture"}))["matches"])
        with self.assertRaises(RpcFault):
            await self.app.conversation_get({"conversation_id":cid})

    async def test_deleted_links_are_removed_from_storage_not_from_messages(self):
        from kore_next.session_work import MAIN_SESSION
        work = self.app.session_work
        await work.ensure_main()
        a, b = [await work.goal(MAIN_SESSION, {"title": t, "instruction": "build"}, True) for t in ("A", "B")]
        delivery = dict(key="late", session_id=MAIN_SESSION, content="done", display_message="done",
                        message_context={"kind": "result", "data": {"session_id": a["session_id"], "goal_id": a["id"]}})
        await self.app.conversation_delete({"conversation_id": a["session_id"]})
        await work.receive(delivery)
        db = self.app.db
        async def links():
            rows = await db.fetchall("SELECT context_json FROM session_deliveries WHERE session_id=? ORDER BY rowid", (MAIN_SESSION,))
            return [json.loads(row[0])["data"] for row in rows]
        first, untouched, late = await links()
        self.assertNotIn("session_id", first)
        self.assertEqual(untouched["session_id"], b["session_id"])
        self.assertEqual(late, {"goal_id": a["id"]})
        self.assertEqual(len((await self.app.conversation_get({"conversation_id": MAIN_SESSION}))["messages"]), 3)
        # 模拟从 v8 升级时遗留在磁盘上的失效引用。
        await db.execute("UPDATE session_deliveries SET context_json=json_set(context_json,'$.data.session_id','missing') WHERE id='late'")
        await db.execute("PRAGMA user_version=8")
        await db.initialize()
        self.assertEqual(await links(), [first, untouched, late])

    async def test_brief_prioritizes_failed_run_and_pending_question(self):
        from kore_next.session_work import MAIN_SESSION
        s=self.app.session_work
        await s.ensure_main()
        a,b=[await s.goal(MAIN_SESSION,{"title":title,"instruction":"check"},True) for title in ("Alpha","Beta")]
        await s.goal(a["session_id"],{"goal_id":a["id"],"kind":"question","content":"Which target?"},False)
        r=await self.app._new_run(b["session_id"],"check","normal")
        await self.app.db.execute("UPDATE runs SET status='failed',error='build failed' WHERE id=?",(r["id"],))
        items=(await self.app.project_brief({}))["items"]
        self.assertEqual([(i["kind"],i["evidence"]) for i in items],[("blocked","build failed"),("question","Which target?")])
        self.assertEqual(items[0]["run_id"],r["id"])
        await self.app._add_message(a["session_id"],{"role":"user","content":"Linux"})
        self.assertEqual((await s.brief())[1]["kind"],"progress")

    async def test_return_brief_keeps_exact_deliveries_and_only_project_decisions(self):
        from kore_next.session_work import MAIN_SESSION
        work = self.app.session_work
        await work.ensure_main()
        goal = await work.goal(MAIN_SESSION, {"title":"Release", "instruction":"Check release"}, True)
        chat = goal["session_id"]
        run = await self.app._new_run(chat, "build", "normal")
        await work.goal(chat, {"goal_id":goal["id"], "kind":"question", "content":"Which build?"}, False)
        db = self.app.db
        for cid,rid in ((chat,run["id"]),(self.cid,self.run["id"])):
            await db.execute("INSERT INTO run_questions(id,run_id,conversation_id,call_id,question) VALUES(?,?,?,?,?)",
                             (cid,rid,cid,"call","Which build?"))
            await self.app.task_service.create(title="Confirm build",goal="build",status="pending",conversation_id=cid)
            req = dict(id=cid, conversation_id=cid, tool_name="write_file", reason="Write changelog")
            await db.execute("INSERT INTO approvals VALUES(?,?,?,?)",(cid,json.dumps(req),"pending","today"))
        def publish(rid,title):
            return self.app.publish_url_artifact(url="https://example.com/report",title=title,description=None,run_id=rid)
        first = await publish(run["id"],"First report")
        outside = await publish(self.run["id"],"Private chat")
        await self.app._add_message(self.cid,{"role":"assistant","content":"Draft ready in this chat"})
        local = await self.tool("project_brief")
        self.assertEqual([x["title"] for x in local["deliveries"]],["Private chat"])
        self.assertEqual(local["recent_updates"][0]["evidence"],"Draft ready in this chat")
        self.assertTrue(all(d["session_id"] == self.cid for d in local["decisions"]))
        self.assertEqual(local["portfolio"],[])
        child = await self.app.tool_call("project_brief",{},run_id=run["id"],mode="normal")
        self.assertEqual([item["goal_id"] for item in child["portfolio"]],[goal["id"]])
        self.assertEqual([x["title"] for x in child["deliveries"]],["First report"])
        snapshot = await self.app.project_brief({})
        self.assertEqual(sorted(d["kind"] for d in snapshot["decisions"]),["approval","plan","question"])
        self.assertTrue(all(d["session_id"] == chat for d in snapshot["decisions"]))
        self.assertEqual([d["title"] for d in snapshot["deliveries"]],["First report"])
        await db.execute("UPDATE run_questions SET status='answered' WHERE conversation_id=?",(chat,))
        await self.app._add_message(chat,{"role":"user","content":"Build B"})
        await db.execute("UPDATE approvals SET status='approved' WHERE id=?",(chat,))
        await work.goal(chat, {"goal_id":goal["id"], "kind":"result", "content":"Build B passed"}, False)
        second = await publish(run["id"],"Second report")
        key = "artifact/"+first["id"]
        await asyncio.gather(*(self.app.project_brief_read({"key":key}) for _ in range(2)))
        await db.initialize()
        current = await self.app.project_brief({})
        self.assertEqual([d["kind"] for d in current["decisions"]],["plan"])
        self.assertEqual({d["key"] for d in current["deliveries"]},{"artifact/"+second["id"],"result/"+goal["id"]+":3"})
        result = next(d for d in current["deliveries"] if d["message_id"] is not None)
        self.assertEqual(result["evidence"],"Build B passed")
        self.assertTrue(result["message_id"])
        self.assertEqual(result["session_id"],chat)
        with self.assertRaises(RpcFault):
            await self.app.project_brief_read({"key":"artifact/"+outside["id"]})
        await self.app.conversation_delete({"conversation_id":chat})
        cleared = await self.app.project_brief({})
        self.assertEqual((cleared["decisions"],cleared["deliveries"]),([],[]))

    async def test_local_stdio_mcp_returns_data_and_requires_once_for_host_files(self):
        import sys
        manager = self.app.mcp_manager
        root = self.app.settings.workspace_dir
        root.mkdir(parents=True, exist_ok=True)
        script = root/"demo_mcp.py"
        script.write_text("""import sys,json
for line in sys.stdin:
    request=json.loads(line)
    if 'id' not in request:
        continue
    if request['method']=='tools/list':
        result={'tools':[{'name':'sample','description':'Return a fixture','inputSchema':{'type':'object'}}]}
    elif request['method']=='tools/call':
        result={'content':[{'type':'text','text':'fixture'}],'structuredContent':{'value':7},'isError':False}
    else:
        result={'capabilities':{'tools':{}}}
    print(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':result}),flush=True)
""",encoding="utf-8")
        await manager.start([{"name":"local","command":sys.executable,"args":[str(script)],"permission":"allowed",
                              "sandbox":{"filesystem":"host","network":"allowed"}}])
        self.addAsyncCleanup(manager.close)
        name = "mcp__local__sample"
        self.assertEqual(manager.tool_definitions()[0]["function"]["name"],name)
        params = {"tool_name":name}
        self.app.permission_rules.set_signing_key(b"test"*8)
        await self.app.permission_rules.add(tool_name=name,effect="allow",scope="global",scope_id="*",
                                            arguments=params,description="fixture")
        pending = asyncio.create_task(self.app._request_approval(self.run["id"],"call",params,"fixture"))
        for _ in range(100):
            if self.app.approval_waiters: break
            await asyncio.sleep(.02)
        aid = next(iter(self.app.approval_waiters))
        self.assertEqual((await self.app.approval_get({"approval_id":aid}))["approval"]["available_scopes"],["once"])
        with self.assertRaises(RpcFault):
            await self.app._resolve_approval(aid, True, scope="global")
        await self.app._resolve_approval(aid, True)
        self.assertTrue(await pending)
        data = json.loads(await manager.call(name,{}))
        self.assertEqual((data["content"][0]["text"],data["structuredContent"],data["isError"]),("fixture",{"value":7},False))

    async def test_builtin_skill_catalog_overrides_resources_and_preferences(self):
        params = {"name": "visualize", "scope": "builtin"}
        async def read(tool, **args):
            return await self.app.tool_call(tool, {**params, **args}, run_id=self.run["id"], mode="normal")
        catalog = (await self.app.extension_list({}))["skills"]
        self.assertEqual(len(catalog), 52)
        self.assertTrue(all(s["enabled"] and s["scope"] == "builtin" for s in catalog))
        prompt = self.app._skill_catalog(catalog)
        self.assertTrue(all(f"- {s['name']} (builtin)" in prompt for s in catalog))
        result = await read("skill_read")
        self.assertIn("assets/visualize.css", result["resources"])
        first = await read("skill_resource_read", path="assets/visualize.css")
        last = await read("skill_resource_read", path="assets/visualize.css", offset=first["next_offset"])
        doc = next(Path(s["location"]).parent for s in catalog if s["name"] == "visualize")
        self.assertEqual(first["content"] + last["content"], (doc/"assets/visualize.css").read_text("utf-8"))
        copy = dict(path="assets/visualize.css", destination="example/theme.css")
        await read("skill_resource_copy", **copy)
        await read("skill_resource_copy", **copy)
        target = self.app.settings.workspace_dir / copy["destination"]
        self.assertEqual(target.read_bytes(), (doc/copy["path"]).read_bytes())
        target.write_text("my edits", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different contents"):
            await read("skill_resource_copy", **copy)
        with self.assertRaises(PermissionError):
            await read("skill_resource_read", path="../genui/SKILL.md")
        with self.assertRaises(RpcFault):
            await self.app.skill_delete(params)
        await self.app.skill_set_enabled({**params, "enabled": False})
        restarted = Application(self.app.settings)
        self.assertNotIn("- visualize (", restarted._skill_catalog(await restarted._skills()))
        with self.assertRaisesRegex(ValueError, "disabled"):
            await read("skill_read")
        await self.app.skill_install({"name": "visualize", "scope": "project", "instructions": "Project visual guide."})
        await self.app.skill_set_enabled({**params, "enabled": True})
        selected = await self.app.tool_call("skill_read", {"name": "visualize"}, run_id=self.run["id"], mode="normal")
        self.assertIn("Project visual guide.", selected["content"])
        self.assertTrue(all(s["scope"] != "builtin" for s in await self.app.db.get_json("skills")))

    async def test_skill_preview_checks_resources_and_installs_reviewed_content(self):
        bundle = self.app.settings.workspace_dir / "release-check"
        bundle.mkdir(parents=True)
        (bundle/"SKILL.md").write_text("---\nname: release-check\n---\nReview the release notes.",encoding="utf-8")
        resource = bundle/"check.txt"
        resource.write_text("Original", encoding="utf-8")
        params = {"input":str(bundle), "skill_scope":"project"}
        plan = (await self.app.extension_import_preview(params))["plan"]
        self.assertEqual(plan["items"][0]["files"], 2)
        resource.write_text("Revised",encoding="utf-8")
        with self.assertRaisesRegex(RpcFault, "changed"):
            await self.app.extension_import_apply(dict(params,confirmed=True,fingerprint=plan["fingerprint"]))
        self.assertFalse([s for s in await self.app._skills() if s["scope"] != "builtin"])
        plan = (await self.app.extension_import_preview(params))["plan"]
        await self.app.extension_import_apply(dict(params,confirmed=True,fingerprint=plan["fingerprint"]))
        path = Path((await self.app._skills())[0]["location"])
        self.assertEqual((path.parent/"check.txt").read_text(encoding="utf-8"),"Revised")

    async def test_wiki_recall_uses_question_and_tool_results_and_audits_each_step(self):
        wiki = self.app.wiki_service
        checks = dict.fromkeys(("relevance","source","applicability","sensitive_information","prompt_injection"), True)

        async def entry(title, content, *, approve=True, store=wiki):
            item = await store.propose(title=title, summary=title, content=content, source_type="run",
                source_ref=self.run["id"], applicability="this workspace")
            if approve:
                await store.approve(item["id"], reviewer="tester", checks=checks)
            return item["id"]

        proposal = await self.tool("wiki_propose",title="人工复核",summary="待确认资料",content="等待复核的项目资料",
                                   source_type="run",applicability="this workspace")
        self.assertEqual(proposal["entry"]["source_ref"], self.run["id"])
        self.assertEqual(proposal["entry"]["status"],"candidate")
        first = await entry("结算流水", "对账需要保留账本快照。")
        second = await entry("Starling protocol", "Background material. " * 90 + "Starling WIRE-FORMAT-ONLY belongs in packet metadata.")
        await entry("Starling 未经核对", "UNAPPROVED-ONLY", approve=False)
        excluded = await entry("Starling retired", "QUARANTINED-ONLY")
        await wiki.quarantine(excluded, reason="obsolete")
        from kore_next.wiki import WikiService
        await entry("Starling elsewhere", "FOREIGN-ONLY", store=WikiService(self.app.db, wiki.workspace/"another"))
        (self.app.settings.workspace_dir/"result.txt").write_text("Starling",encoding="utf8")
        model_inputs = []
        async def model(client, messages, *args, **kwargs):
            model_inputs.append(messages[0]["content"])
            if len(model_inputs) == 1:
                return ModelReply(None,None,[dict(id="open",name="read_file",arguments={"path":"result.txt"})],{})
            return ModelReply("已读取结果",None,[],{})

        with patch.object(ModelClient,"complete",model),patch.object(self.app,"_post_run",new=AsyncMock()):
            await self.app.conversation_send({"conversation_id":self.cid,"content":"现在如何核对结算流水？"})
        self.assertEqual(len(model_inputs), 2)
        self.assertIn("对账需要保留账本快照", model_inputs[0])
        self.assertNotIn("WIRE-FORMAT-ONLY",model_inputs[0])
        self.assertIn("WIRE-FORMAT-ONLY",model_inputs[1])
        for text in model_inputs:
            for excluded_text in ("UNAPPROVED-ONLY","QUARANTINED-ONLY","FOREIGN-ONLY"):
                self.assertNotIn(excluded_text,text)
        audit, = (await self.app.memory_recall_list({}))["reports"]
        step1, step2 = audit["wiki_steps"]
        self.assertEqual((step1["step"],step2["step"]),(1,2))
        self.assertEqual([(e["id"],e["matched_by"]) for e in step1["selected"]],[(first,["current_question"])])
        trace_hit = next(e for e in step2["selected"] if e["id"]==second)
        self.assertEqual(trace_hit["matched_by"],["tool_trace"])
        self.assertEqual(trace_hit["source_ref"],self.run["id"])
        self.assertEqual(audit["report"]["selected"], [])
        chat = await self.app.conversation_get({"conversation_id":self.cid,"with_memory":True})
        self.assertEqual(chat["wiki_recalls"][audit["run_id"]]["selected"],step2["selected"])
        await self.app.memory_recall_feedback({"run_id":audit["run_id"],"helpful":True})
        await self.app._event(self.run,"context_prepared",step=1,context={"memory_recall":{"selected":[]}})
        old = next(r for r in (await self.app.memory_recall_list({}))["reports"] if r["run_id"]==self.run["id"])
        self.assertEqual(old["wiki_steps"], [])

    async def test_seven_sources_follow_the_actual_model_input(self):
        from kore_next.context import request_context_sources
        self.assertFalse(self.app.memory_service.should_reflect("你的基础系统指令是什么？已审核项目的wiki保存在哪？", "没有 Wiki。" * 100))
        await self.app.db.set_json("conversation_summary:"+self.cid, {"summary":"Earlier milestone"})
        def prepare(**values):
            return self.app.context_manager.prepare(conversation_id=self.cid,history=[],provider="openai",
                model="fixture",base_system="Base instructions",**values)
        full = await prepare(core_memory="Approved preference",memory_index="Item A",wiki_index="Reviewed entry",
                             task_context="Current stage",skill_catalog="test-skill")
        self.assertEqual(request_context_sources(full.messages), dict.fromkeys(
            ["system","core","long_term","wiki","tasks","skills","summary"], "included"))
        empty = await prepare(profile_context="Profile data")
        states = request_context_sources(empty.messages)
        self.assertEqual((states["core"],states["wiki"],states["summary"]),("empty","empty","included"))
        self.assertIn("Profile data", empty.messages[0]["content"])

    async def test_old_trace_distinguishes_core_memory_from_empty_retrieval(self):
        from kore_next.context import CORE_MEMORY_HEADER
        await self.app._event(self.run,"context_prepared",step=1,context={"memory_recall":{"selected":[]}})
        await self.app._event(self.run,"model_request",step=1,request={"messages":[
            {"role":"system","content":"Instructions.\n\n"+CORE_MEMORY_HEADER+"A stable preference."}]})
        await self.app._event(self.run,"context_prepared",step=2,context={"memory_recall":{"selected":[]}})
        trace = await self.app.trace_get({"run_id":self.run["id"]})
        first,request,second = trace["events"][-3:]
        self.assertTrue(first["context"]["core_memory_included"])
        self.assertEqual(first["context"]["context_sources"]["core"], "legacy_combined")
        self.assertEqual(first["context"]["context_sources"]["wiki"], "absent")
        self.assertNotIn("request",request)
        self.assertNotIn("core_memory_included",second["context"])

    async def test_model_test_surfaces_quota_without_provider_payload(self):
        request = httpx.Request("POST","https://api.openai.com/v1/chat/completions")
        response = httpx.Response(429,request=request,json={"error":{"type":"insufficient_quota","message":"private provider payload"}})
        async def fail(*args,**kwargs):
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise RuntimeError("provider error") from exc
        from unittest.mock import patch
        with patch.object(ModelClient,"complete",fail):
            result = await self.app.model_settings_test({"provider":"openai","base_url":"https://api.openai.com/v1","model":"example","api_key":"fixture"})
        self.assertFalse(result["success"])
        self.assertIn("额度",result["error"])
        self.assertNotIn("payload",str(result))

    async def test_onboarding_profile_retries_and_legacy_sources(self):
        from kore_next.onboarding_profile import submitted_links
        from kore_next.session_work import MAIN_SESSION
        await self.app.session_work.ensure_main()
        params = {"github":"https://github.com/octocat/", "website":"https://example.org/portfolio/"}
        with patch.object(self.app, "_schedule_public_read"):
            for _ in range(2):
                await self.app.register_public_profiles(params)
        msg = "请读取我提供的公开开发者主页：\nhttps://another.example/me\n根据公开仓库和作品总结我的项目与技术方向，附来源。"
        await self.app._add_message(MAIN_SESSION, {"role":"user","content":msg})
        await self.app._add_message(MAIN_SESSION, {"role":"assistant","content":msg.replace("another", "unrelated")})
        await self.app._restore_onboarding_links()
        await self.app._restore_onboarding_links()
        result = await self.app.memory_structured({})
        self.assertTrue(result["bootstrapped"])
        self.assertEqual(result["social_links"], ["https://github.com/octocat","https://example.org/portfolio/","https://another.example/me"])
        self.assertIn("https://another.example/me", result["one_pager"])
        self.assertEqual(submitted_links("请分析 https://github.com/example 的项目"), [])
        self.assertEqual(submitted_links("我的个人主页是 https://example.org，GitHub: https://github.com/octocat"), ["https://example.org","https://github.com/octocat"])
        with self.assertRaises(RpcFault):
            await self.app.register_public_profiles({"github":"some-other-user","website":"https://example.org/?access_token=sensitive"})
        self.assertEqual((await self.app.memory_structured({}))["social_links"], result["social_links"])

    async def test_onboarding_reads_sources_in_order_and_preserves_existing_profile(self):
        from kore_next.onboarding_profile import submitted_links
        github, site = "https://github.com/octocat", "https://example.org/me"
        profile = self.app.memory_service.profile
        profile.append_fact("profile", "About", "Existing curated fact")
        with patch.object(self.app, "_schedule_public_read"):
            await self.app.register_public_profiles({"github":"octocat", "website":site})
        with patch("kore_next.application.read_profile_source",
                   side_effect=["A public repository for testing", ValueError("unavailable"), "A personal project portfolio"]) as reader:
            first = await self.app.read_public_profiles({"links":[site, github]})
            self.assertEqual([call.args[0] for call in reader.await_args_list], [github, site])
            self.assertEqual(first["sources"][github]["status"], "read")
            self.assertEqual(first["sources"][site]["status"], "failed")
            await self.app.read_public_profiles({"links":[github, site]})
            await self.app.read_public_profiles({"links":[github, site]})
            self.assertEqual(reader.await_count, 3)
        for filename in ("profile.md", "one-pager.md"):
            content = (profile.directory / filename).read_text(encoding="utf-8")
            for value in (github, site, "Existing curated fact", "A personal project portfolio", "A public repository for testing"):
                self.assertIn(value, content)
        self.assertEqual(submitted_links(f"请读取我已登记的公开开发者主页：\n{github}\n{site}\n根据公开仓库和作品总结我的项目与技术方向，附来源。"), [github, site])

    async def test_first_profile_reply_receives_freshly_read_findings(self):
        from kore_next.session_work import MAIN_SESSION
        await self.app.session_work.ensure_main()
        github, site = "https://github.com/octocat", "https://example.org/me"
        prompt = (f"请读取我已登记的公开开发者主页：\n{github}\n{site}\n"
                  "根据公开仓库和作品总结我的项目与技术方向，附来源。")
        reply = ModelReply("ok", None, [], {"input_tokens":1, "output_tokens":1, "total_tokens":2})
        with patch("kore_next.application.read_profile_source", side_effect=["A chess engine repository", "I build board games"]) as reader, \
             patch.object(self.app, "_active_model_config", return_value={"api_key":"test-only"}), \
             patch.object(self.app, "_post_run", new=AsyncMock()), \
             patch.object(ModelClient, "complete", return_value=reply) as model:
            await self.app.register_public_profiles({"github":"octocat", "website":site})
            await self.app.conversation_send({"conversation_id":MAIN_SESSION, "content":prompt})
            self.assertEqual([call.args[0] for call in reader.await_args_list], [github, site])
            system = model.await_args.args[0][0]["content"]
            for value in (github, site, "A chess engine repository", "I build board games"):
                self.assertIn(value, system)

    async def test_login_landing_page_cannot_become_a_profile_fact(self):
        from kore_next.profile_research import PublicPage, read_profile_source
        page=PublicPage()
        page.feed('<meta name="description" content="Log in to see this profile."><p>Sign in to read more about this person.</p>')
        with patch("kore_next.profile_research.public_page", return_value=page):
            with self.assertRaisesRegex(ValueError,"未取得"):
                await read_profile_source("https://example.org/people/user")

    async def test_profile_receipt_does_not_require_workspace_shell(self):
        from kore_next.agent import ToolExecutor

        approve = AsyncMock(return_value=True)
        executor = ToolExecutor(self.app.settings, approve, self.app.publish_artifact, self.app.remember,
                                self.app.mcp_manager, self.app.computer, self.app)
        args = dict(file="projects", section="Scope", text="Synthetic integration fixture")
        with patch.object(executor.sandbox, "workspace_supported", return_value=False):
            names = {t["function"]["name"] for t in executor.tool_definitions("normal")[0]}
            self.assertNotIn("shell", names)
            self.assertNotIn("shell", executor.activate_tools("shell", "normal")["activated"])
            self.assertIn("profile_append_fact", names)
            response = await executor.execute(self.run["id"], "profile_append_fact", args, "fixture")
            self.assertIn("fact_id", response)
            self.assertIn(args["text"], self.app.memory_service.profile.render_one_pager())
            approve.assert_awaited_once()
            executor.services = None
            with self.assertRaisesRegex(ValueError, "No execution handler"):
                await executor.execute(self.run["id"], "profile_append_fact", args, "missing")

    async def test_budget_saved_for_next_run(self):
        from dataclasses import asdict
        from kore_next.run_insights import summarize_run_usage

        snapshot = await self.app._effective_budget()
        self.assertEqual(snapshot.config.hard_tokens, 100_000_000)
        for value in (None, True, 1.5, 9, "1000", 2**53):
            with self.assertRaises(RpcFault):
                await self.app.run_budget_update({"hard_tokens": value})
        await self.app.run_budget_update({"hard_tokens": 1000})
        reopened = Application(self.app.settings)
        budget = await reopened._effective_budget()
        for used, state in [(799, "normal"), (800, "warning"), (900, "finalizing"), (1000, "exceeded")]:
            self.assertEqual(budget.evaluate({"input_tokens": used}, 1).status, state)
        events = [{"type": "agent_started", "budget_config": asdict(snapshot.config)}]
        self.assertEqual(summarize_run_usage(events, budget)["budget"]["run_budget_hard_tokens"], 100_000_000)

    async def test_demo_repair_publish_and_download(self):
        from kore_next.server import create_app

        index = '<link rel="stylesheet" href="style.css"><button id="count">0</button><script src="app.js"></script>'
        files = {"index.html": index.replace("app.js", "missing.js"), "style.css": "button{color:green}",
                 "app.js": "const b=document.querySelector('#count'); b.onclick=()=>b.textContent=Number(b.textContent)+1;",
                 "README.md": "Open index.html and click the counter. Expect 1."}
        def write(name, content):
            return dict(id=name, name="write_file", arguments={"path": "counter/" + name, "content": content})
        publish = dict(id="bundle", name="demo_publish", arguments={"directory": "counter", "title": "Counter"})
        usage = {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30}
        replies = [ModelReply(None, None, [write(k, v) for k, v in files.items()], usage),
                   ModelReply(None, None, [publish], usage),
                   ModelReply(None, None, [dict(write("index.html", index), id="repair")], usage),
                   ModelReply(None, None, [dict(publish, id="retry")], usage), ModelReply("Ready", None, [], usage)]
        with patch.object(ModelClient, "complete", side_effect=replies) as model, \
             patch.object(self.app, "_request_approval", new=AsyncMock(return_value=True)), \
             patch.object(self.app, "_post_run", new=AsyncMock()):
            await self.app.conversation_send({"conversation_id": self.cid, "content": "/demo Build a counter"})
        messages = model.await_args_list[2].args[0]
        self.assertTrue(any("missing.js" in str(m.get("content")) for m in messages if m["role"] == "tool"))
        artifact, = (await self.app.artifact_list({"conversation_id": self.cid}))["artifacts"]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(self.app)), base_url="http://localhost") as http:
            response = await http.get(f"/artifacts/{artifact['id']}/content")
            response.raise_for_status()
        with ZipFile(io.BytesIO(response.content)) as archive:
            self.assertEqual(set(archive.namelist()), set(files) | {"ACCEPTANCE.md"})
            self.assertIn("未验证：浏览器", archive.read("ACCEPTANCE.md").decode())
            self.assertEqual(archive.read("index.html").decode(), index)
            self.assertEqual(archive.read("app.js").decode(), files["app.js"])
            # 仅测试固定的可信样例。发布器不在宿主浏览器执行模型生成的脚本。
            if browser := os.environ.get("BUILDDEV_TEST_CHROMIUM"):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    archive.extractall(root)
                    (root / "smoke.html").write_text(
                        index + "<script>document.querySelector('button').click()</script>", encoding="utf-8")
                    result = subprocess.run([browser, "--headless", "--disable-gpu", "--disable-extensions",
                                             f"--user-data-dir={root/'browser'}", "--dump-dom", (root/"smoke.html").as_uri()],
                                            capture_output=True, timeout=30)
                    self.assertIn(b'<button id="count">1</button>', result.stdout)

    async def test_demo_requires_receipt_and_respects_denial(self):
        usage = {"input_tokens": 2, "output_tokens": 2, "total_tokens": 4}
        premature = ModelReply("Delivered", None, [], usage)
        write = ModelReply(None, None, [dict(name="write_file", id="w", arguments=dict(path="no.txt", content="no"))], usage)
        for replies, reason in [([premature, premature], "demo_not_published"), ([write], "approval_denied")]:
            with patch.object(ModelClient, "complete", side_effect=replies), \
                 patch.object(self.app, "_request_approval", new=AsyncMock(return_value=False)), \
                 self.assertRaises(RpcFault) as failure:
                await self.app.conversation_send({"conversation_id": self.cid, "content": "/demo Build a counter"})
            run = (await self.app.run_get({"run_id": failure.exception.data["run_id"]}))["run"]
            self.assertEqual(run["stop_reason"], reason)
        self.assertFalse((self.app.settings.workspace_dir / "no.txt").exists())

    async def test_profile_alias_and_new_session_context(self):
        from kore_next.agent import builtin_tool_definitions

        names = {d["function"]["name"] for d in builtin_tool_definitions("plan")}
        self.assertIn("profile_read", names)
        self.assertFalse({"profile_append_fact", "demo_publish"} & names)
        for i in range(16):
            await self.tool("profile_append_fact", file="preferences.md", section="workflow", text=f"Historical fact {i}")
        await self.tool("profile_append_fact", file="preferences.md", section="workflow", text="Use pytest for releases")
        other = (await self.app.conversation_create({}))["conversation"]["id"]
        reply = ModelReply("ok", None, [], {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2})
        with patch.object(ModelClient, "complete", return_value=reply) as model, \
             patch.object(self.app, "_post_run", new=AsyncMock()):
            await self.app.conversation_send({"conversation_id": other, "content": "我的测试偏好？"})
        self.assertIn("Use pytest for releases", model.await_args.args[0][0]["content"])
        with self.assertRaises(ValueError):
            await self.tool("profile_append_fact", file="preferences", section="workflow", text="~~inactive~~")

    def test_brand_paths_preserve_existing_database(self):
        self.assertEqual(self.app.settings.database.name, "builddev-bot.db")
        old = self.app.settings.data_dir / "koreagent-next.db"
        old.touch()
        self.assertEqual(self.app.settings.database, old)

    async def test_prequeue_claim_and_http_receipt(self):
        from kore_next.server import create_app
        job = (await self.tool("automation_create", **self.params, conversation_id="spoofed"))["automation"]
        self.assertEqual(job["conversation_id"], self.cid)
        queued = (await self.app.automation_occurrences({"automation_id":job["id"],"status":"queued"}))["runs"]
        self.assertEqual(len(queued), 1)
        a, b = await asyncio.gather(*(self.app._claim_automation_occurrence(job["id"]) for _ in range(2)))
        self.assertTrue(bool(a) != bool(b))
        run = a or b
        self.assertEqual(run["id"], queued[0]["run_id"])
        self.assertNotEqual(run["conversation_id"], self.cid)
        messages = (await self.app.conversation_get({"conversation_id":run["conversation_id"]}))["messages"]
        self.assertEqual([m["content"] for m in messages], ["instruction"])
        transport = httpx.ASGITransport(app=create_app(self.app))
        client = httpx.AsyncClient
        with patch("kore_next.application.httpx.AsyncClient", lambda **kw: client(transport=transport)):
            await self.app._deliver_occurrence(run, "result")
            await self.app._deliver_occurrence(run, "result")
        messages = (await self.app.conversation_get({"conversation_id":self.cid}))["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["message_context"]["kind"], "delivery")
        for reply in (httpx.Response(500), httpx.Response(200, json={"ok":True,"sessionId":"wrong","delivery":"queued"})):
            sends = []
            transport = httpx.MockTransport(lambda req: sends.append(req) or reply)
            with patch("kore_next.application.httpx.AsyncClient", lambda **kw: client(transport=transport)):
                with self.assertRaisesRegex(RuntimePolicyError, "outcome_unknown"):
                    await self.app._deliver_occurrence(run, "result")
            self.assertEqual(len(sends), 1)

    async def test_validation_and_future_queue(self):
        for extra in (dict(run_at="2030-01-01"), dict(timezone="Beijing"), dict(cron_expr="* * * * *"),
                      dict(prompt="x"*5001), dict(kind="cron",run_at=None,cron_expr="* * * * * *")):
            with self.assertRaises(RpcFault):
                await self.tool("automation_create", **(self.params | extra))
        (self.app.settings.workspace_dir/"instruction.txt").write_text("long context", encoding="utf-8")
        job = (await self.tool("automation_create", title="check", kind="interval", interval_seconds=60,
                               instruction_file="instruction.txt"))["automation"]
        self.assertEqual(job["prompt"], "long context")
        self.assertIsNone(await self.app._claim_automation_occurrence(job["id"]))
        await self.app.automation_pause({"automation_id": job["id"]})
        rows = (await self.app.automation_occurrences({"automation_id":job["id"]}))["runs"]
        self.assertEqual(rows[0]["state"], "canceled")
        await self.app.automation_resume({"automation_id":job["id"]})
        self.assertEqual(len((await self.app.automation_occurrences({"automation_id":job["id"],"status":"queued"}))["runs"]),1)

    async def test_conversation_tool_to_recurring_job(self):
        usage = {"input_tokens":10, "output_tokens":5, "total_tokens":15}
        calls = [{"name":"automation_create", "id":"call1", "arguments":{
            "kind":"interval", "interval_seconds":86400, "prompt":"Check tests", "title":"daily check"}}]
        replies = [ModelReply(None,None,calls,usage), ModelReply("已排期。",None,[],usage)]
        with patch.object(ModelClient, "complete", side_effect=replies), \
             patch.object(self.app, "_request_approval", new=AsyncMock(return_value=True)) as approve, \
             patch.object(self.app, "_post_run", new=AsyncMock()):
            result = await self.app.conversation_send({"conversation_id":self.cid, "content":"每天检查测试"})
        approve.assert_awaited_once()
        self.assertEqual(result["content"], "已排期。")
        job, = (await self.app.automation_list({}))["automations"]
        self.assertEqual(job["conversation_id"],self.cid)
        records = (await self.app.conversation_get({"conversation_id":self.cid}))["messages"]
        self.assertEqual([m["role"] for m in records], ["user","assistant","tool","assistant"])
        self.assertEqual(records[-1]["run_id"],result["run"]["id"])

    async def test_goal_revision_and_parent_messages(self):
        goal = await self.tool("goal_create", title="research", instruction="compare results")
        for kind in ("question","note","result"):
            result = await self.tool("goal_update", goal_id=goal["id"], kind=kind, content=kind)
        self.assertEqual(result["revision"],4)
        self.assertEqual(result["status"],"completed")
        contexts = [m["message_context"] for m in (await self.app.conversation_get({"conversation_id":self.cid}))["messages"]]
        self.assertEqual([m["kind"] for m in contexts], ["goal_created","question","result"])
        self.assertTrue(contexts[1]["data"]["question_id"])
        self.assertTrue((self.app.settings.workspace_dir/"goals"/goal["id"]/"executions.json").is_file())

    async def test_main_workers_updates_and_reminder_quota(self):
        from kore_next.session_work import MAIN_SESSION

        work = self.app.session_work
        await work.ensure_main()
        await work.ensure_main()
        self.assertTrue((await self.app.conversation_list({}))["conversations"][0]["is_main"])
        with self.assertRaises(RpcFault):
            await self.app.conversation_delete({"conversation_id":MAIN_SESSION})
        parent = await self.app._new_run(MAIN_SESSION, "delegate", "normal")
        reply = ModelReply("Worker checkpoint", None, [], {"input_tokens":1,"output_tokens":1,"total_tokens":2})
        with patch.object(ModelClient, "complete", return_value=reply), patch.object(self.app,"_post_run",new=AsyncMock()):
            goals = [await self.app.tool_call("goal_create", dict(title=t, instruction="Review progress"),
                     run_id=parent["id"], mode="normal") for t in ("Client","Host")]
            await asyncio.gather(*list(self.app.running.values()))
        self.assertNotEqual(goals[0]["session_id"], goals[1]["session_id"])
        for g in goals:
            await self.app.db.execute("UPDATE conversations SET updated_at='2020-01-01' WHERE id=?", (g["session_id"],))
        self.assertTrue(await work.remind_stalled())
        self.assertFalse(await work.remind_stalled())
        events = [m["message_context"] for m in (await self.app.conversation_get({"conversation_id":MAIN_SESSION}))["messages"]]
        self.assertEqual(sum(e["kind"] == "project_run" for e in events), 2)
        self.assertEqual(events[-1]["kind"],"project_reminder")

    async def test_demo_revision_scoped_by_project(self):
        path = self.app.settings.workspace_dir / "product-demo.zip"
        path.write_bytes(b"first")
        async def publish(key):
            return await self.app.publish_artifact(path=path,title="Same title", description="",run_id=self.run["id"],project_key=key)
        a = await publish("client")
        b = await publish("server")
        path.write_bytes(b"second")
        c = await publish("client")
        current = (await self.app.artifact_list({"conversation_id":self.cid}))["artifacts"]
        self.assertEqual({x["id"] for x in current},{b["id"], c["id"]})
        self.assertEqual(c["version"],2)
        self.assertIsNone(await self.app.artifact_path(a["id"]))
        self.assertFalse((self.app.settings.data_dir / "artifacts" / a["id"] / path.name).exists())

    async def test_journals_and_revisions(self):
        profile = self.app.memory_service.profile
        fact = profile.append_fact("profile","Basics","First fact")
        self.assertTrue(profile.append_fact("profile","Basics","First   fact")["duplicate"])
        profile.supersede_fact("profile",fact["fact_id"],"corrected")
        self.assertNotIn("First fact",profile.render_one_pager())
        self.assertEqual(profile.all_facts()[0]["id"],fact["fact_id"])
        profile.append_fact("implicit-goals","Hypotheses","maybe release a library")
        self.assertNotIn("library",profile.render_one_pager())
        self.assertEqual(profile._parse_sections("# Profile\n- simple")[0]["facts"][0]["text"],"simple")
        job = (await self.tool("memory_routine_create", routine="dreams", timezone="Asia/Shanghai"))["automation"]
        self.assertEqual(job["schedule"]["cron_expr"], "0 2 * * *")
