import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, AsyncMock

from kore_next.application import Application, RpcFault
from kore_next.agent import ModelClient, ModelReply
from kore_next.config import Settings
from kore_next.forget import FILTER, PENDING, source_blocked
from kore_next.session_work import MAIN_SESSION


class ForgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.settings=Settings(data_dir=root/"data",workspace_dir=root/"work",user_skills_dir=root/"skills",api_key="")
        self.app=Application(self.settings)
        self.db=self.app.db
        await self.db.initialize()
        await self.app.session_work.ensure_main()
        self.memory=self.app.memory_service
        await self.memory.initialize()
        self.term="青杏-4817"
        self.args={"terms":[self.term]}

    async def seed(self):
        await self.app._add_message(MAIN_SESSION,{"role":"user","content":"保留这段独立对话"})
        run=await self.app._add_message(MAIN_SESSION,{"role":"user","content":"项目名 "+self.term+"；另一条要求照旧"},start_mode="normal")
        await self.app._add_message(MAIN_SESSION,{"role":"assistant","content":"这个果实代号需要跟进","run_id":run["id"]})
        self.memory.profile.append_fact("profile","Notes","别名 "+self.term,ref=run["id"])
        self.memory.profile.append_fact("preferences","UI","保留高对比度")
        related=await self.memory.create(title="果实计划",summary="由同一次运行提取",content="这是不同措辞的衍生记忆",source_type="run",source_ref=run["id"])
        await self.db.set_json("conversation_summary:"+MAIN_SESSION,{"summary":"旧版同义摘要"})
        await self.db.set_json("relationship/qa",{"name":self.term,"due":"2020-01-01"})
        await self.db.set_json("profile.source_reads",{"https://example.org/me":{"status":"read","summary":self.term}})
        await self.db.set_json("model_settings",{"model":"unchanged"})
        await self.app.checkpoints.save(run_id=run["id"],conversation_id=MAIN_SESSION,sequence=1,state={"model_messages":["敏感上下文的转述"]})
        return run["id"],related["id"]

    async def test_verified_forget_across_chat_files_search_discover_and_backup(self):
        run,mid=await self.seed()
        backup=self.db.path.with_name(self.db.path.stem+".backup-v10-test.db")
        with closing(sqlite3.connect(self.db.path)) as old,closing(sqlite3.connect(backup)) as copy:
            old.backup(copy)
        preview=await self.app.forget_preview(self.args)
        self.assertEqual(preview["counts"]["backups"],1)
        self.assertTrue((await self.app.conversation_search({"query":self.term}))["matches"])
        args={**self.args,"token":preview["token"]}
        receipt=await self.app.forget_confirm(args)
        self.assertTrue(receipt["verified"])
        self.assertEqual(await self.app.forget_confirm(args),receipt)
        self.assertEqual((await self.app.forget_preview(self.args))["counts"],{})
        self.assertFalse((await self.app.conversation_search({"query":self.term}))["matches"])
        history=(await self.app.conversation_get({"conversation_id":MAIN_SESSION}))["messages"]
        text=json.dumps(self.app._history_for_model(history),ensure_ascii=False)
        self.assertNotIn(self.term,text)
        self.assertNotIn("这个果实代号",text)
        self.assertIn("保留这段独立对话",text)
        self.assertIn("另一条要求照旧",text)
        self.assertIsNone(await self.app.checkpoints.get(run))
        self.assertFalse(self.memory.store.path(mid).exists())
        self.assertFalse(await self.db.get_json("conversation_summary:"+MAIN_SESSION,{}))
        self.assertEqual(await self.db.get_json("model_settings",{}),{"model":"unchanged"})
        self.assertNotIn(self.term,json.dumps(await self.app.news.listing(),ensure_ascii=False))
        self.assertNotIn(self.term,(self.memory.profile.directory/"profile.md").read_text(encoding="utf-8"))
        self.assertIn("保留高对比度",self.memory.profile.render_one_pager())
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memories WHERE id=?",(mid,)).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT count(*) FROM messages_fts WHERE messages_fts MATCH ?",('"'+self.term+'"',)).fetchone()[0],0)
        reopened=Application(self.settings)
        await reopened.memory_service.initialize()
        self.assertFalse(await reopened.db.fetchone("SELECT id FROM memories WHERE id=?",(mid,)))
        rules=await self.db.get_json(FILTER,{})
        self.assertNotIn(self.term,json.dumps(rules,ensure_ascii=False))
        self.assertTrue(source_blocked(rules,"再次读取 "+self.term))
        with patch("kore_next.application.read_profile_source",new=AsyncMock(return_value="主页复述 "+self.term)):
            status=await reopened._read_public_sources(["https://example.org/me"])
        self.assertEqual(status["sources"]["https://example.org/me"]["status"],"excluded")
        self.assertNotIn(self.term,reopened.memory_service.profile.render_one_pager())
        chat=(await reopened.conversation_create({}))["conversation"]["id"]
        reply=ModelReply("OK",None,[],{"input_tokens":1,"output_tokens":1,"total_tokens":2})
        with patch.object(ModelClient,"complete",return_value=reply) as model, patch.object(reopened,"_post_run",new=AsyncMock()):
            await reopened.conversation_send({"conversation_id":chat,"content":"现在有哪些项目？"})
        actual=json.dumps(model.await_args.args[0],ensure_ascii=False)
        for old in (self.term,"果实计划","旧版同义摘要"):
            self.assertNotIn(old,actual)
        self.assertIn("保留高对比度",actual)

    async def test_revision_core_vector_and_unrelated_file(self):
        mem=await self.memory.create(title="版本一",summary="旧项目",content="旧版本不同表述",core_key="alias")
        await self.db.execute("UPDATE memories SET status='active',data_json=json_set(data_json,'$.status','active') WHERE id=?",(mem["id"],))
        revision=await self.memory.create(title=self.term,summary="版本二",content=self.term,supersedes_id=mem["id"])
        await self.memory.update_core("alias","旧版本不同表述")
        await self.db.execute("INSERT INTO memory_vectors VALUES(?,?,?,?)",(mem["id"],"fixture","hash","[0.1]"))
        await self.db.execute("INSERT INTO memories_fts VALUES(?,?,?,?)",(mem["id"],"版本一","旧项目","旧版本不同表述"))
        source=self.settings.workspace_dir/"user-file.txt"
        source.write_text(self.term,encoding="utf-8")
        preview=await self.app.forget_preview(self.args)
        self.assertTrue((await self.app.forget_confirm({**self.args,"token":preview["token"]}))["verified"])
        for m in (mem,revision):
            self.assertFalse(self.memory.store.path(m["id"]).exists())
            self.assertIsNone(await self.db.fetchone("SELECT id FROM memories WHERE id=?",(m["id"],)))
        self.assertNotIn("alias",await self.memory.core_entries())
        self.assertFalse(await self.db.fetchall("SELECT * FROM memory_vectors"))
        self.assertEqual(source.read_text(encoding="utf-8"),self.term)

    async def test_no_delete_on_request_preview_changed_scope_or_invalid_token(self):
        await self.seed()
        steer=await self.app.run_steer({"run_id":"ignored","conversation_id":MAIN_SESSION,"request_id":"private","content":"请帮我忘掉这件事"})
        self.assertIn(self.term,steer["forget"]["target"])
        self.assertFalse(await self.db.fetchall("SELECT * FROM run_steers WHERE request_id='private'"))
        response=await self.app.conversation_send({"conversation_id":MAIN_SESSION,"content":"请忘掉 "+self.term})
        self.assertTrue(response["requires_confirmation"])
        preview=await self.app.forget_preview(self.args)
        self.assertTrue(preview["examples"])
        with self.assertRaises(RpcFault):
            await self.app.forget_confirm({**self.args,"token":"other"})
        await self.app._add_message(MAIN_SESSION,{"role":"user","content":"新增 "+self.term})
        with self.assertRaisesRegex(RpcFault,"变化"):
            await self.app.forget_confirm({**self.args,"token":preview["token"]})
        self.assertIn(self.term,self.memory.profile.render_one_pager())

    async def test_interrupted_markdown_cleanup_finishes_before_reconciliation(self):
        await self.seed()
        preview=await self.app.forget_preview(self.args)
        with patch.object(self.memory.profile,"_rebuild_one_pager",side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                await self.app.forget_confirm({**self.args,"token":preview["token"]})
        self.assertIsNotNone(await self.db.get_json(PENDING,None))
        reopened=Application(self.settings)
        reopened.forgetting.finish_files()
        await reopened.memory_service.initialize()
        self.assertIsNone(await reopened.db.get_json(PENDING,None))
        self.assertEqual((await reopened.forget_preview(self.args))["counts"],{})

    async def test_interrupted_backup_and_divergent_markdown(self):
        _, mid=await self.seed()
        file_only=await self.memory.create(title="旧称",summary="原来的名称",content="保存在数据库里的别名")
        self.memory.store.write({**file_only,"content":"新称 "+self.term})
        backup=self.db.path.with_name(self.db.path.stem+".backup-v10-recovery.db")
        with closing(sqlite3.connect(self.db.path)) as live, closing(sqlite3.connect(backup)) as snapshot:
            live.backup(snapshot)
        preview=await self.app.forget_preview(self.args)
        with patch.object(self.app.forgetting,"replay_backup",side_effect=OSError("simulated backup failure")):
            with self.assertRaises(OSError):
                await self.app.forget_confirm({**self.args,"token":preview["token"]})
        reopened=Application(self.settings)
        reopened.forgetting.finish_files()
        await reopened.memory_service.initialize()
        self.assertFalse(reopened.memory_service.store.path(file_only["id"]).exists())
        self.assertFalse(await reopened.db.fetchone("SELECT id FROM memories WHERE id=?",(file_only["id"],)))
        with closing(sqlite3.connect(backup)) as snapshot:
            self.assertFalse(snapshot.execute("SELECT id FROM memories WHERE id=?",(mid,)).fetchone())
            self.assertFalse(snapshot.execute("SELECT id FROM memories WHERE id=?",(file_only["id"],)).fetchone())
        self.assertEqual((await reopened.forget_preview(self.args))["counts"],{})
