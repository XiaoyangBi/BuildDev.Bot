"""Demo 交付版本。

[INPUT]: SQLite 交付记录、宿主管理的下载目录。
[OUTPUT]: 单项目最新版本；按旧 Run 工具回执迁移历史包。
[POS]: 只替换同会话、同项目的托管快照，不修改工作区源码。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
from pathlib import Path

from .util import dumps, loads


async def _replace(db, artifact, root):
    rows = await (await db.execute(
        """SELECT data_json FROM artifacts WHERE json_extract(data_json,'$.conversation_id')=?
           AND json_extract(data_json,'$.project_key')=? AND id<>?""",
        (artifact["conversation_id"], artifact["project_key"], artifact["id"]))).fetchall()
    old = [loads(r[0], {}) for r in rows]
    artifact["version"] = 1 + max((a["version"] for a in old), default=0)
    await db.execute("INSERT OR REPLACE INTO artifacts VALUES(?,?,?)",
                     (artifact["id"], dumps(artifact), artifact["created_at"]))
    await db.executemany("DELETE FROM artifacts WHERE id=?", [(a["id"],) for a in old])
    return [root / a["id"] / a["filename"] for a in old if len(a["id"]) == 32 and a["id"].isalnum()
            and a.get("filename") in {"record-app.zip","product-demo.zip"}]


def _clean(paths, root):
    for path in paths:
        if path.resolve() == root.resolve() / path.parent.name / path.name:
            path.unlink(missing_ok=True)


async def publish_latest(database, artifact, root):
    async with database.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        obsolete = await _replace(db, artifact, root)
        await db.commit()
    _clean(obsolete, root)


async def migrate_demos(database, root):
    async with database.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        rows = await (await db.execute("""SELECT data_json FROM artifacts WHERE
            json_extract(data_json,'$.filename')='product-demo.zip' AND
            json_extract(data_json,'$.project_key') IS NULL ORDER BY created_at,rowid""")).fetchall()
        obsolete = []
        for row in rows:
            a = loads(row[0], {})
            events = await (await db.execute("SELECT data_json FROM events WHERE run_id=? ORDER BY rowid",
                                            (a["run_id"],))).fetchall()
            calls = {}
            for record in events:
                event = loads(record[0], {})
                call = event.get("tool_call") or {}
                if call.get("name") == "demo_publish":
                    calls[call["id"]] = call["arguments"].get("directory")
                result = event.get("tool_result") or {}
                if result.get("tool_name") != "demo_publish" or not result.get("success"):
                    continue
                receipt = loads(result.get("output") or "{}", {})
                directory = calls.get(result.get("tool_call_id"))
                if directory and receipt.get("artifact", {}).get("id") == a["id"]:
                    a["project_key"] = Path(directory).as_posix()
                    obsolete.extend(await _replace(db, a, root))
                    break
        await db.commit()
    _clean(obsolete, root)
