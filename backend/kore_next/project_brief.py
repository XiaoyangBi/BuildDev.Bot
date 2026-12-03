"""Project return briefing. Read receipts belong to individual immutable deliveries."""
from .session_work import MAIN_SESSION


# A separate chat only enters the project when the hub delegates a goal to it.
_SCOPE = """
WITH project_chats AS (
    SELECT id, title FROM conversations WHERE id=:chat
    UNION ALL
    SELECT c.id, c.title FROM project_goals g JOIN conversations c ON c.id=g.session_id
    WHERE :chat=:hub AND g.parent_id=:hub
)
"""
_DECISIONS = _SCOPE + """
SELECT 'question' AS kind,q.id AS id,c.id AS session_id,c.title AS title,q.question AS evidence
FROM run_questions q JOIN project_chats c ON c.id=q.conversation_id WHERE q.status='pending'
UNION ALL
SELECT 'approval',a.id,c.id,c.title,coalesce(nullif(json_extract(a.data_json,'$.reason'),''),
                                           json_extract(a.data_json,'$.tool_name'))
FROM approvals a JOIN project_chats c ON c.id=json_extract(a.data_json,'$.conversation_id')
WHERE a.status='pending'
UNION ALL
SELECT 'plan',t.id,c.id,c.title,json_extract(t.data_json,'$.title')
FROM tasks t JOIN project_chats c ON c.id=json_extract(t.data_json,'$.owner_conversation_id')
WHERE json_extract(t.data_json,'$.status')='pending'
ORDER BY kind, title, id
"""
_DELIVERIES = _SCOPE + """, deliveries AS (
    SELECT 'artifact/' || a.id AS key,c.id AS session_id,c.title AS chat_title,
           json_extract(a.data_json,'$.title') AS title,
           substr(coalesce(json_extract(a.data_json,'$.description'),json_extract(a.data_json,'$.filename'),''),1,320) AS evidence,
           a.created_at AS delivered_at,r.id AS run_id,NULL AS message_id,
           a.id AS artifact_id,json_extract(a.data_json,'$.kind') AS artifact_kind,
           json_extract(a.data_json,'$.source_url') AS source_url,
           json_extract(a.data_json,'$.filename') AS filename,json_extract(a.data_json,'$.project_key') AS project_key
    FROM artifacts a JOIN runs r ON r.id=json_extract(a.data_json,'$.run_id')
    JOIN project_chats c ON c.id=r.conversation_id
    UNION ALL
    SELECT 'result/' || d.id,c.id,c.title,c.title,substr(m.content,1,320),m.created_at,
           NULL,m.id,NULL,NULL,NULL,NULL,NULL
    FROM session_deliveries d JOIN messages m ON m.id=d.message_id
    JOIN project_chats c ON c.id=json_extract(d.context_json,'$.data.session_id')
    WHERE d.session_id=:hub AND json_extract(d.context_json,'$.kind')='result'
)
"""


async def return_brief(work, chat=MAIN_SESSION, *, current_run=None):
    bindings = {"hub": MAIN_SESSION, "chat": chat}
    active = await work.brief(chat)
    rows = await work.db.fetchall(_DECISIONS, bindings)
    decisions = [dict(row) for row in rows]
    concrete = {(item["session_id"], item["evidence"].strip()) for item in decisions if item["kind"] == "question"}
    for item in active:
        question = item.get("open_question")
        if question and (item["session_id"], question["content"].strip()) not in concrete:
            decisions.append(dict(kind="goal_question", id=question["question_id"], title=item["title"],
                                  session_id=item["session_id"], evidence=question["content"]))
    rows = await work.db.fetchall(_DELIVERIES + """
        SELECT d.* FROM deliveries d WHERE NOT EXISTS
        (SELECT 1 FROM kv WHERE key='project-brief/read/' || d.key)
        ORDER BY d.delivered_at DESC,d.key""", bindings)
    brief = {"items": active, "decisions": decisions, "deliveries": [dict(row) for row in rows]}
    if chat != MAIN_SESSION:
        messages = await work.db.fetchall("""
            SELECT id AS message_id, run_id, role, substr(content,1,600) AS evidence, created_at
            FROM messages WHERE conversation_id=? AND role='assistant' AND length(trim(content))>0
            AND (run_id IS NULL OR run_id IS NOT ?) ORDER BY id DESC LIMIT 5""", (chat, current_run))
        brief["recent_updates"] = [dict(r) for r in messages]
        tasks = await work.db.fetchall("""
            SELECT id, json_extract(data_json,'$.title') AS title, json_extract(data_json,'$.status') AS status
            FROM tasks WHERE json_extract(data_json,'$.owner_conversation_id')=? ORDER BY rowid DESC LIMIT 10""", (chat,))
        brief["tasks"] = [dict(r) for r in tasks]
    return brief


async def mark_delivery_read(db, key):
    if not isinstance(key, str) or not 1 <= len(key) <= 256:
        raise ValueError("无效的交付记录")
    async with db.connect() as conn:
        await conn.execute("BEGIN IMMEDIATE")
        source = await (await conn.execute(_DELIVERIES + "SELECT 1 FROM deliveries WHERE key=:key",
                                           {"hub": MAIN_SESSION, "chat": MAIN_SESSION, "key": key})).fetchone()
        if not source:
            raise ValueError("这条交付记录已失效")
        await conn.execute("INSERT OR IGNORE INTO kv(key,value_json) VALUES(?, 'true')", ("project-brief/read/" + key,))
        await conn.commit()
    return {"key": key}
