"""Discover is a read model over durable decisions and deliveries. Reading never schedules work."""
from datetime import datetime,timedelta
import hashlib
import json
from .util import dumps,loads,now

LABELS = {
    "delivery": ("定时简报", "这是约定投递到该对话的报告。"),
    "github_advice": ("GitHub 动态", "你关注的 Issue 或 PR 出现了需要跟进的变化。"),
    "project_reminder": ("进度提醒", "这项目标已有一段时间没有新进展。"),
    "result": ("项目成果", "委托的项目已交回结果。"),
    "question": ("等待决定", "项目需要你的选择才能继续。"),
    "monitor_alert": ("监控提醒", "已授权的观测触发了提醒条件。"),
    "weekly": ("进展周报", "到了你和助手约定的复盘时间。"),
}


async def feed(db):
    cards = []
    rows = await db.fetchall("""SELECT d.*,m.created_at,m.content,c.title,g.data_json AS goal
        FROM session_deliveries d JOIN messages m ON m.id=d.message_id
        JOIN conversations c ON c.id=d.session_id LEFT JOIN project_goals g ON g.id=json_extract(d.context_json,'$.data.goal_id')
        WHERE json_extract(d.context_json,'$.kind') IN ('delivery','github_advice','project_reminder','result','question','monitor_alert','weekly')
        AND coalesce(json_extract(d.context_json,'$.data.expired'),0)=0
        AND coalesce(json_extract(d.context_json,'$.data.feedback'),'')=''
        AND (json_extract(d.context_json,'$.data.valid_until') IS NULL OR julianday(json_extract(d.context_json,'$.data.valid_until'))>julianday('now'))
        ORDER BY m.id DESC LIMIT 250""")
    for row in rows:
        ctx = loads(row["context_json"], {})
        kind, data = ctx["kind"], ctx.get("data", {})
        goal = loads(row["goal"], {})
        if kind == "project_reminder" and (goal.get("status") != "active" or data.get("revision") != goal.get("revision")):
            continue
        if kind=="monitor_alert":
            state=await db.fetchone("""SELECT g.status,(SELECT reason FROM proactive_decisions d WHERE d.goal_id=g.id
                ORDER BY d.created_at DESC,d.rowid DESC LIMIT 1) latest FROM proactive_goals g WHERE id=?""",(data.get("goal_id"),))
            if not state or state["status"]!="active" or state["latest"]=="target_met":
                continue
        if kind == "question":
            answered = await db.fetchone("SELECT 1 FROM messages WHERE conversation_id=? AND role='user' AND created_at>?",(data.get("session_id"),row["created_at"]))
            if goal.get("status") != "active" or answered:
                continue
        label, why = LABELS[kind]
        body = row["content"].strip()
        cards.append(dict(id="delivery/"+row["id"], kind=kind, label=label, title=data.get("name") or body.split("\n",1)[0][:140],
                          body=body, why=why, chat=row["session_id"], origin=row["title"], element="chat-message-"+str(row["message_id"]),
                          at=row["created_at"], priority=kind in {"question","monitor_alert"}, source=data.get("source")))
    pending = await db.fetchall("""SELECT 'question' kind,q.id,c.id chat,c.title origin,q.question body,r.created_at at
        FROM run_questions q JOIN conversations c ON c.id=q.conversation_id JOIN runs r ON r.id=q.run_id WHERE q.status='pending'
        UNION ALL SELECT 'approval',a.id,c.id,c.title,coalesce(json_extract(a.data_json,'$.reason'),'请审核这次操作'),a.created_at
        FROM approvals a JOIN conversations c ON c.id=json_extract(a.data_json,'$.conversation_id') WHERE a.status='pending'
        UNION ALL SELECT 'plan',t.id,c.id,c.title,json_extract(t.data_json,'$.title'),t.updated_at
        FROM tasks t JOIN conversations c ON c.id=json_extract(t.data_json,'$.owner_conversation_id')
        WHERE json_extract(t.data_json,'$.status')='pending'""")
    for row in pending:
        kind = row["kind"]
        cards.append(dict(id=kind+"/"+row["id"],kind=kind,label="等待决定",title=row["body"],body=row["body"],
            why="助手正在等你确认，打开原对话即可处理。", chat=row["chat"],origin=row["origin"],at=row["at"],
            element="plan-"+row["id"] if kind=="plan" else "composer", decision=row["id"] if kind!="plan" else None,priority=True))
    rows=await db.fetchall("""SELECT f.*,c.title AS origin FROM discover_updates f
        JOIN conversations c ON c.id=f.chat JOIN messages m ON m.id=f.message_id
        WHERE julianday(f.expires_at)>julianday('now')""")
    for row in rows:
        value=loads(row["payload"],{})
        cards.append(dict(id=row["revision"],kind="discovery",label="来源动态",origin=row["origin"],chat=row["chat"],
                          element="chat-message-"+str(row["message_id"]),priority=False,at=row["created_at"],**value))
    seen = {r["key"][len("discover/read/"):] for r in await db.fetchall("SELECT key FROM kv WHERE key LIKE 'discover/read/%'")}
    for c in cards:
        c["seen"] = c["id"] in seen
    cards.sort(key=lambda c:(not c["seen"], c["priority"], c["at"],c["id"]), reverse=True)
    return {"cards":cards}


async def record_update(db, job, run, content):
    text=content.strip()
    if not text or text=="[QUIET]":return
    try:
        value=json.loads(text)
    except ValueError:return
    if not isinstance(value,dict) or not all(isinstance(value.get(k),str) and value[k].strip() for k in ("title","why","summary","next_step","source")):
        return
    source=value["source"]
    if not source.startswith("https://"):return
    if job["routine"]=="external-watch" and source not in job["prompt"].splitlines():return
    if job["routine"]=="github-memory" and not source.startswith(("https://github.com/","https://api.github.com/")):return
    row=await db.fetchone("SELECT id FROM messages WHERE run_id=? AND role='assistant' AND length(content)>0 ORDER BY id DESC LIMIT 1",(run["id"],))
    if not row:return
    payload=dict(title=value["title"][:140],why=value["why"][:350],body=value["summary"][:2500]+"\n\n下一步："+value["next_step"][:600],source=source)
    revision="source/"+job["id"]+"/"+hashlib.sha256(dumps(payload).encode()).hexdigest()[:16]
    stamp=now()
    until=(datetime.fromisoformat(stamp)+timedelta(days=7)).isoformat()
    context={"version":1,"kind":"discovery_source","data":{"name":payload["title"],"source":source}}
    await db.execute("INSERT OR IGNORE INTO session_deliveries VALUES(?,?,?,?,?)",
                     ("source/"+run["id"],run["conversation_id"],row["id"],dumps(context),(payload["title"]+"\n"+payload["body"])[:1000]))
    await db.execute("""INSERT INTO discover_updates VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET
        revision=excluded.revision,chat=excluded.chat,message_id=excluded.message_id,payload=excluded.payload,
        created_at=excluded.created_at,expires_at=excluded.expires_at WHERE revision<>excluded.revision""",
        (job["id"],revision,run["conversation_id"],row["id"],dumps(payload),stamp,until))


async def opened(db, key):
    if not isinstance(key,str) or len(key)>250 or not any(c["id"]==key for c in (await feed(db))["cards"]):
        raise ValueError("卡片已经失效")
    await db.set_json("discover/read/"+key, now())
    return {"seen":True}
