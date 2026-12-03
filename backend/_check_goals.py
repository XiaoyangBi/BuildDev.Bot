import sqlite3
db = r"d:\Coding_Project\KoreAgent\KoreAgent\backend\.koreagent-next\koreagent-next.db"
c = sqlite3.connect(db)
print("=== project_goals ===")
goals = c.execute("SELECT id, parent_id, session_id, json_extract(data_json,'$.title') as title, json_extract(data_json,'$.status') as status FROM project_goals").fetchall()
for g in goals:
    gid, parent, sid, title, status = g
    exists = c.execute("SELECT 1 FROM conversations WHERE id=?", (sid,)).fetchone()
    n_msgs = c.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (sid,)).fetchone()[0]
    print(f"  goal={gid[:8]} session={sid[:8]} title={title!r} status={status} conv_exists={bool(exists)} msgs={n_msgs}")
print(f"\ntotal goals: {len(goals)}")

print("\n=== main session deliveries with session_id in context ===")
rows = c.execute("""SELECT m.id, m.content, json_extract(d.context_json,'$.data.session_id') as sid, json_extract(d.context_json,'$.kind') as kind
    FROM messages m LEFT JOIN session_deliveries d ON d.message_id=m.id
    WHERE m.conversation_id='builddev-project-hub' AND json_extract(d.context_json,'$.data.session_id') IS NOT NULL
    ORDER BY m.rowid DESC LIMIT 10""").fetchall()
for r in rows:
    mid, content, sid, kind = r
    exists = c.execute("SELECT 1 FROM conversations WHERE id=?", (sid,)).fetchone() if sid else None
    print(f"  msg={mid} kind={kind} sid={sid[:12] if sid else None} conv_exists={bool(exists)} content={content[:60]!r}")
