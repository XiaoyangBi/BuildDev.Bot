import asyncio
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import AsyncMock, patch

from kore_next import container_shell
from kore_next.agent import ModelClient, ModelReply
from kore_next.application import Application, RpcFault
from kore_next.config import Settings
from kore_next.sandbox import SandboxError


class BackgroundChatTest(unittest.IsolatedAsyncioTestCase):
    async def test_receipt_precedes_work_and_survives_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            host = Application(Settings(data_dir=Path(root)/"db", workspace_dir=Path(root)/"work",
                                        user_skills_dir=Path(root)/"skills"))
            await host.db.initialize()
            cid = (await host.conversation_create({}))["conversation"]["id"]
            release = asyncio.Event()

            async def reply(*args, **kwargs):
                await release.wait()
                return ModelReply("检查完了。", None, [], {})

            with patch.object(ModelClient, "complete", reply), patch.object(host, "_post_run", new=AsyncMock()), \
                 patch.object(container_shell, "discover", new=AsyncMock(return_value=None)):
                params = dict(conversation_id=cid, content="有点头疼，帮我看看报错", background=True)
                accepted = await asyncio.wait_for(host.conversation_send(params), 3)
                rid = accepted["run"]["id"]
                try:
                    messages = (await host.conversation_get(dict(conversation_id=cid)))["messages"]
                    self.assertEqual(messages[0]["reaction"], "🫶")
                    self.assertIn("问题", messages[0]["receipt"])
                    self.assertNotIn(messages[0]["receipt"], str(host._history_for_model(messages)))
                    with self.assertRaises(RpcFault):
                        await host.conversation_send(params)
                finally:
                    release.set()
                    await host.running[rid]
                reopened = (await host.conversation_get(dict(conversation_id=cid)))["messages"]
                self.assertEqual([m["role"] for m in reopened], ["user","assistant"])
                self.assertEqual(reopened[-1]["content"], "检查完了。")


@unittest.skipUnless(os.getenv("BUILDDEV_CONTAINER_QA"), "requires a running local engine and the sandbox image")
class ContainerIntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_python_workspace_isolation_and_timeout(self):
        runtime = await container_shell.discover()
        self.assertIsNotNone(runtime)
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)/"workspace"
            workspace.mkdir()
            (Path(tmp)/"outside").write_text("private")
            (workspace/"check.py").write_text(
                "from pathlib import Path\nimport os\n"
                "assert os.getuid() != 0\n"
                "assert not Path('/outside').exists()\n"
                "assert not os.getenv('BUILDDEV_ISOLATION_TEST')\n"
                "assert os.listdir('/sys/class/net') == ['lo']\n"
                "assert not os.access('/etc', os.W_OK)\n"
                "Path('answer.txt').write_text(str(sum(range(7))))\nprint('finished')\n")
            with patch.dict(os.environ, BUILDDEV_ISOLATION_TEST="host-only"):
                result = await runtime.run(workspace, "python check.py", 30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "finished")
            self.assertEqual((workspace/"answer.txt").read_text(), "21")
            timeout_name = uuid4()
            with patch.object(container_shell, "uuid4", return_value=timeout_name), self.assertRaises(SandboxError):
                await runtime.run(workspace, "sleep 20", 2)
            self.assertFalse(subprocess.check_output([*runtime.cli, "ps", "-q", "--filter",
                                                       "name=builddev-shell-"+timeout_name.hex], text=True).strip())

    async def test_approved_python_continues_while_user_chats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root/"work"
            host = Application(Settings(data_dir=root/"data", workspace_dir=workspace, user_skills_dir=root/"skills"))
            await host.db.initialize()
            cid = (await host.conversation_create({}))["conversation"]["id"]
            (workspace/"check.py").write_text(
                "import time\nfrom pathlib import Path\nPath('started').touch()\n"
                "while not Path('finish').exists(): time.sleep(.1)\nprint('calculated', 6 * 7)")

            async def model(client, messages, *args, **kwargs):
                if messages[-1]["content"] == "进展如何？":
                    return ModelReply("命令还在运行。", None, [], {})
                return ModelReply(None, None, [dict(id="calc", name="shell", arguments={"command":"python check.py"})], {})

            with patch.object(ModelClient, "complete", model), patch.object(host, "_post_run", new=AsyncMock()):
                accepted = await host.conversation_send(dict(conversation_id=cid,content="跑一下计算",background=True))
                rid = accepted["run"]["id"]
                worker = host.running[rid]
                try:
                    async with asyncio.timeout(25):
                        while not (pending := (await host.approval_list({"status":"pending"}))["approvals"]):
                            await asyncio.sleep(.05)
                        self.assertFalse((workspace/"started").exists())
                        await host.methods()["approval.approve"]({"approval_id":pending[0]["id"], "scope":"once"})
                        while not (workspace/"started").exists():
                            await asyncio.sleep(.05)
                        await host.run_steer(dict(conversation_id=cid,run_id=rid,request_id="progress",content="进展如何？"))
                        await asyncio.shield(worker)
                    jobs = (await host.conversation_activity({"conversation_id":cid}))["jobs"]
                    self.assertEqual([j["status"] for j in jobs], ["running"])
                finally:
                    (workspace/"finish").touch()
                    await asyncio.gather(worker, *list(host.detached.values()), return_exceptions=True)
                job = (await host.conversation_activity({"conversation_id":cid}))["jobs"][0]
                self.assertEqual(job["status"], "completed")
                self.assertIn("calculated 42", job["output"])
