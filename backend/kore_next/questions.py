"""Persist blocking questions and return the owner's answer to the waiting tool call."""
import asyncio

from .steering import wait_for_change
from .util import uid


ASK_USER_TOOL = {
    "type": "function",
    "function": {
        "name": "ask_user",
        "description": "Pause this run ONLY when a user decision is required to continue. Ask one specific question explaining the dependency. Never use this to request permission, credentials, or routine progress confirmation. Answerable from the existing evidence? Continue working.",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]},
    },
}


class RunQuestions:
    def __init__(self, db):
        self.db = db
        self.waiters = {}

    async def pending(self, chat=None):
        sql = """SELECT q.id,q.run_id,q.conversation_id,q.question,r.mode FROM run_questions q
                 LEFT JOIN runs r ON r.id=q.run_id WHERE q.status='pending'"""
        rows = await self.db.fetchall(sql + (" AND q.conversation_id=?" if chat else "") + " ORDER BY q.rowid", (chat,) if chat else ())
        return [dict(row) for row in rows]

    async def ask(self, run, call, control, broadcast):
        question = call["arguments"].get("question")
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
            raise ValueError("A single question of at most 1200 characters is required")
        qid = uid()
        item = dict(id=qid, run_id=run["id"], conversation_id=run["conversation_id"], question=question.strip(), mode=run["mode"])
        conversation = await self.db.fetchone("SELECT title FROM conversations WHERE id=?", (run["conversation_id"],))
        item["chat_title"] = conversation["title"] if conversation else ""
        waiter = asyncio.get_running_loop().create_future()
        self.waiters[qid] = waiter
        try:
            await self.db.execute("INSERT INTO run_questions(id,run_id,conversation_id,call_id,question) VALUES(?,?,?,?,?)",
                                  (qid, run["id"], run["conversation_id"], call["id"], item["question"]))
            await broadcast("question.required", item)
            await wait_for_change(waiter, control.changed)
            if waiter.done():
                answer, mode = waiter.result()
            else:
                # A steer and a submitted answer can arrive on separate connections.
                await self.db.execute("UPDATE run_questions SET status='closed' WHERE id=? AND status='pending'", (qid,))
                row = await self.db.fetchone("SELECT status,answer,answer_mode FROM run_questions WHERE id=?", (qid,))
                if row["status"] != "answered":
                    return "The user redirected this run. Use their new instruction.", "skipped"
                answer, mode = row["answer"], row["answer_mode"]
            if mode:
                run["mode"] = mode
            return answer, "completed"
        finally:
            self.waiters.pop(qid, None)
            await self.db.execute("UPDATE run_questions SET status='closed' WHERE id=? AND status='pending'", (qid,))
            await broadcast("question.resolved", item)

    async def answer(self, qid, chat, answer, mode=None):
        if mode not in (None, "normal", "plan"):
            raise ValueError("无效的对话模式。")
        if not isinstance(answer, str) or not 1 <= len(answer.strip()) <= 16000:
            raise ValueError("请输入 1 至 16000 字的答复。")
        answer = answer.strip()
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            row = await (await db.execute("SELECT run_id,status,answer,answer_mode FROM run_questions WHERE id=? AND conversation_id=?", (qid, chat))).fetchone()
            waiter = self.waiters.get(qid)
            duplicate = row and row["status"] == "answered" and row["answer"] == answer and row["answer_mode"] == mode
            if not duplicate:
                if not row or row["status"] != "pending" or not waiter or waiter.done():
                    raise ValueError("这个问题已经处理或结束。")
                await db.execute("UPDATE run_questions SET status='answered',answer=?,answer_mode=? WHERE id=?", (answer, mode, qid))
                if mode:
                    await db.execute("UPDATE runs SET mode=? WHERE id=? AND conversation_id=?", (mode, row["run_id"], chat))
                await db.commit()
            # Wake the worker before releasing the connection. A repeated receipt
            # can also complete a wake if the first client disconnected mid-commit.
            if waiter and not waiter.done():
                waiter.set_result((answer, mode))
        return {"status": "answered"}
