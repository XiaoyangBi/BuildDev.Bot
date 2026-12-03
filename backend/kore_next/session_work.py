"""会话之间的任务回传与文档目标。

[INPUT]: Database 提供短事务；调用方传入已绑定的会话。
[OUTPUT]: 创建目标、记录修订；按来源消息键转交用户选中的内容。
[POS]: 目标独立于调度；两者共享投递协议。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import goal_tracking
from .util import dumps, loads, now, uid

MAIN_SESSION = "builddev-project-hub"

class SessionWork:
    def __init__(self, db, workspace: Path):
        self.db, self.workspace = db, workspace

    async def ensure_main(self):
        stamp = now()
        await self.db.execute("INSERT OR IGNORE INTO conversations VALUES(?,?,?,?)",
                              (MAIN_SESSION, "项目主对话", stamp, stamp))

    async def portfolio(self, chat=MAIN_SESSION):
        column = "parent_id" if chat == MAIN_SESSION else "session_id"
        rows = await self.db.fetchall(f"SELECT data_json FROM project_goals WHERE {column}=? ORDER BY rowid DESC LIMIT 40", (chat,))
        entries = []
        for row in rows:
            goal = loads(row[0], {})
            latest = next(iter(goal["history"][-1:]), {})
            entries.append({"project": goal["title"], "goal_id": goal["id"], "session_id": goal["session_id"],
                            "status": goal["status"], "latest": str(latest.get("content") or goal["instruction"])[:360]})
        return entries

    async def brief(self, chat=MAIN_SESSION):
        """每个活动目标只占一行；失败与待答问题优先于普通进展。"""
        column = "parent_id" if chat == MAIN_SESSION else "session_id"
        rows = await self.db.fetchall(f"""SELECT g.data_json,c.updated_at,r.id AS run_id,
            r.status AS run_status,r.error,(SELECT max(created_at) FROM messages WHERE conversation_id=g.session_id
            AND role='user') AS last_reply FROM project_goals g JOIN conversations c ON c.id=g.session_id
            LEFT JOIN runs r ON r.id=(SELECT id FROM runs WHERE conversation_id=g.session_id
                                      ORDER BY created_at DESC,rowid DESC LIMIT 1)
            WHERE g.{column}=? AND json_extract(g.data_json,'$.status')='active'
            ORDER BY c.updated_at DESC""",(chat,))
        items = []
        for row in rows:
            goal = loads(row["data_json"],{})
            history = goal["history"]
            question = next((h for h in reversed(history) if h["kind"]=="question"),None)
            kind, evidence = "progress", history[-1]["content"] if history else goal["instruction"]
            open_question = question if question and question["at"] > (row["last_reply"] or "") else None
            if row["run_status"] in {"failed","interrupted"}:
                kind,evidence = "blocked",row["error"] or row["run_status"]
            elif open_question:
                kind,evidence = "question",question["content"]
            elif row["run_status"] in {"pending","running"}:
                kind = "running"
            items.append(dict(kind=kind,title=goal["title"],evidence=evidence[:400],session_id=goal["session_id"],
                              run_id=row["run_id"],updated_at=row["updated_at"],open_question=open_question))
        priority = {"blocked":0,"question":1,"running":2,"progress":3}
        return sorted(items,key=lambda item:priority[item["kind"]])

    async def remind_stalled(self):
        rows = await self.db.fetchall("""SELECT g.data_json FROM project_goals g JOIN conversations c ON c.id=g.session_id
            WHERE g.parent_id=? AND json_extract(g.data_json,'$.status')='active'
            AND json_extract(g.data_json,'$.cadence_days') IS NULL
            AND julianday('now')-julianday(c.updated_at)>=1 AND NOT EXISTS
            (SELECT 1 FROM runs r WHERE r.conversation_id=c.id AND r.status IN ('pending','running'))
            AND NOT EXISTS (SELECT 1 FROM session_deliveries d WHERE d.id LIKE 'stalled:' || g.id || ':%'
                AND (json_extract(d.context_json,'$.data.feedback')='irrelevant' OR
                (d.id LIKE 'stalled:' || g.id || ':' || json_extract(g.data_json,'$.revision') || ':%'
                 OR d.id='stalled:' || g.id || ':' || json_extract(g.data_json,'$.revision'))
                AND (coalesce(json_extract(d.context_json,'$.data.feedback'),'')!='later'
                     OR json_extract(d.context_json,'$.data.until')>unixepoch())))
            AND NOT EXISTS (SELECT 1 FROM session_deliveries d JOIN messages m ON m.id=d.message_id
                WHERE d.session_id=? AND d.id LIKE 'stalled:%' AND julianday('now')-julianday(m.created_at)<1)
            ORDER BY c.updated_at LIMIT 1""", (MAIN_SESSION, MAIN_SESSION))
        for row in rows:
            g = loads(row[0], {})
            latest = g["history"][-1]["content"] if g["history"] else g["instruction"]
            text = f"项目「{g['title']}」超过一天没有新进展。上次记录：{latest[:240]}\n下一步：打开子对话，确认阻塞是否解除。"
            card = f"stalled:{g['id']}:{g['revision']}:{uid()}"
            await self.receive(dict(key=card, session_id=MAIN_SESSION,
                content=text, display_message=text, message_context={"version": 1, "kind": "project_reminder",
                "data": {"goal_id": g["id"], "session_id": g["session_id"],"card":card,"revision":g["revision"]}}))
        return bool(rows)

    async def reminder_feedback(self, card, action):
        if action not in ("accept","later","irrelevant"):
            raise ValueError("无效反馈")
        async with self.db.connect() as db:
            updated = await db.execute("""UPDATE session_deliveries SET context_json=json_set(context_json,
                '$.data.feedback',?,'$.data.until',?) WHERE id=? AND session_id=? AND
                json_extract(context_json,'$.kind')='project_reminder' AND json_extract(context_json,'$.data.feedback') IS NULL
                AND EXISTS (SELECT 1 FROM project_goals g WHERE g.id=json_extract(context_json,'$.data.goal_id')
                AND json_extract(g.data_json,'$.revision')=json_extract(context_json,'$.data.revision')
                AND json_extract(g.data_json,'$.status')='active')""",
                (action,time.time()+86400 if action=="later" else 0,card,MAIN_SESSION))
            if not updated.rowcount:
                raise ValueError("建议已更新或已反馈")
            await db.commit()
        return {"feedback":action}

    async def deliver(self, db, *, key, session_id, content, display_message, message_context):
        kind = message_context.get("kind")
        if (not session_id or len(session_id) > 128 or not key or kind not in
                {"side_chat", "weekly", "monitor_alert", "delivery", "goal_created", "question", "result", "note", "project_reminder", "project_run", "github_advice", "handoff"} or not content.strip()
                or len(content.encode()) > 32768 or len(display_message) > 1000):
            raise ValueError("invalid_delivery")
        prev = await (await db.execute("SELECT session_id FROM session_deliveries WHERE id=?", (key,))).fetchone()
        if prev and prev["session_id"] != session_id:
            raise ValueError("session_mismatch")
        if not prev:
            stamp = now()
            record = await db.execute(
                "INSERT INTO messages(conversation_id,role,content,tool_calls_json,created_at) VALUES(?,'assistant',?,'[]',?)",
                (session_id, content, stamp))
            await db.execute("INSERT INTO session_deliveries VALUES(?,?,?,?,?)",
                             (key, session_id, record.lastrowid, dumps(message_context), display_message))
            await db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (stamp, session_id))
        return {"ok": True, "sessionId": session_id, "delivery": "submitted"}

    async def handoff(self, source, message_id):
        if source == MAIN_SESSION or type(message_id) is not int:
            raise ValueError("请选择副对话中的消息")
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            row = await (await db.execute("""SELECT m.content,c.title FROM messages m
                JOIN conversations c ON c.id=m.conversation_id WHERE c.id=? AND m.id=?
                AND m.role IN ('user','assistant') AND m.content IS NOT NULL
                AND NOT EXISTS(SELECT 1 FROM session_deliveries d WHERE d.message_id=m.id)
                """, (source, message_id))).fetchone()
            if not row or not row["content"].strip():
                raise ValueError("原消息不存在或不可转交")
            text = row["content"].strip()
            excerpt = text[:2000] + ("…（节选）" if len(text)>2000 else "")
            content = f"来自「{row['title'][:120]}」的用户选摘，仅作项目背景：\n\n{excerpt}"
            receipt = await self.deliver(db, key=f"handoff:{source}:{message_id}", session_id=MAIN_SESSION,
                content=content, display_message=content if len(content)<=1000 else content[:999]+"…",
                message_context={"kind":"handoff","version":1,"data":{"session_id":source,"message_id":message_id}})
            await db.commit()
            return receipt

    async def receive(self, payload):
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            receipt = await self.deliver(db, **payload)
            await db.commit()
        return receipt

    def project(self, goal):
        # SQLite 保存修订；磁盘是可阅读的投影。拒绝经符号链接写出工作区。
        directory = self.workspace / "goals" / goal["id"]
        if directory.resolve() != self.workspace.resolve() / "goals" / goal["id"]:
            raise ValueError("invalid_goal_directory")
        directory.mkdir(parents=True, exist_ok=True)
        for name, text in (
            ("goal.md", f"# {goal['title']}\n\n{goal['instruction']}\n\nrevision: {goal['revision']}\n"),
            ("notes.md", "\n".join(item["content"] for item in goal["history"] if item["kind"] != "result")),
            ("executions.json", json.dumps([i for i in goal["history"] if i["kind"] == "result"], ensure_ascii=False)),
        ):
            temp = directory / (uid() + ".tmp")
            with temp.open("x", encoding="utf-8") as stream:
                stream.write(text)
            temp.replace(directory / name)

    async def goal(self, parent, args, create, *, template=None):
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            stamp = now()
            if create:
                if template:
                    existing=await (await db.execute("SELECT data_json FROM project_goals WHERE parent_id=? AND json_extract(data_json,'$.template')=? AND json_extract(data_json,'$.status')='active' LIMIT 1",(parent,template))).fetchone()
                    if existing:return loads(existing[0],{})
                title, text = str(args.get("title") or "").strip(), str(args.get("instruction") or "").strip()
                if not title or len(title) > 200 or not text or len(text) > 5000:
                    raise ValueError("invalid_goal")
                gid, cid = uid(), uid()
                goal = dict(id=gid, parent_id=parent, session_id=cid, title=title, instruction=text,
                            revision=1, status="active", history=[])
                if template:goal.update(template=template,created_at=stamp)
                await db.execute("INSERT INTO conversations VALUES(?,?,?,?)", (cid, title, stamp, stamp))
                await db.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'user',?,?)",
                                 (cid, text, stamp))
                await goal_tracking.configure(db, goal, args, stamp)
                await db.execute("INSERT INTO project_goals VALUES(?,?,?,?)", (gid, parent, cid, dumps(goal)))
                kind, content = "goal_created", f"已建立目标：{title}"
            else:
                gid = args["goal_id"]
                row = await (await db.execute(
                    "SELECT data_json FROM project_goals WHERE id=? AND ? IN (parent_id,session_id)", (gid, parent))).fetchone()
                if not row:
                    raise ValueError("unknown_goal")
                goal = loads(row[0], {})
                kind, content = args.get("kind"), str(args.get("content") or "").strip()
                if kind not in {"note", "question", "result"} or not content or goal["status"] != "active":
                    raise ValueError("invalid_goal_update")
                if template and args.get("record"):
                    saved=goal.get("records",{}).get(args["record"]["key"])
                    if saved:
                        if any(saved.get(k)!=args["record"].get(k) for k in ("title","status")):
                            raise ValueError("重复请求包含不同的记录")
                        return goal
                goal_tracking.update_board(goal, args)
                goal["revision"] += 1
                item = dict(kind=kind, content=content, at=stamp, revision=goal["revision"])
                if kind == "result":
                    await goal_tracking.cancel_schedule(db, goal)
                    goal.update(status="completed", completed_at=stamp)
                    item.update(completed_at=stamp)
                    if args.get("question_id"):
                        if not any(h.get("question_id") == args["question_id"] for h in goal["history"]):
                            raise ValueError("unknown_question")
                        item["question_id"] = args["question_id"]
                if kind == "question":
                    item.update(question_id=uid())
                goal["history"].append(item)
                await db.execute("UPDATE project_goals SET data_json=? WHERE id=?", (dumps(goal), gid))
            if kind != "note" or (goal["parent_id"] == MAIN_SESSION and not goal.get("cadence_days")):
                data = {"goal_id": gid, "session_id": goal["session_id"], "revision": goal["revision"]}
                if not create and item.get("question_id"):
                    data["question_id"] = item["question_id"]
                await self.deliver(db, key=f"{gid}:{goal['revision']}", session_id=goal["parent_id"],
                                   content=content, display_message=(f"{goal['title']}：{content}" if goal["parent_id"] == MAIN_SESSION else content)[:1000],
                                   message_context={"version": 1, "kind": kind, "data": data})
            self.project(goal)
            await db.commit()
        return goal
