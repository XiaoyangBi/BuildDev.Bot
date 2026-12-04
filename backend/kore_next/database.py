"""KoreAgent Next SQLite 异步访问层。

[INPUT]: 依赖 aiosqlite；依赖标准库 json、sqlite3、contextlib、datetime、pathlib.Path、typing
[OUTPUT]: 导出模块常量 SCHEMA 与 Database
[POS]: SQLite 定义持久化契约。删除会话或投递迟到时，保留消息并移除失效跳转。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

DECISIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS proactive_decisions(
 id TEXT PRIMARY KEY, goal_id TEXT NOT NULL, observation_id TEXT NOT NULL,
 action TEXT NOT NULL, reason TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL,
 wake_key TEXT NOT NULL DEFAULT 'observation', UNIQUE(goal_id,observation_id,wake_key),
 FOREIGN KEY(goal_id) REFERENCES proactive_goals(id) ON DELETE CASCADE,
 FOREIGN KEY(observation_id) REFERENCES proactive_observations(id) ON DELETE CASCADE
);
"""

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
-- 会话消息保存原始记录；Run、事件和检查点分别承载执行状态与可追溯信息。
CREATE TABLE IF NOT EXISTS conversations(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages(
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL, role TEXT NOT NULL,
 content TEXT, name TEXT, tool_call_id TEXT, tool_calls_json TEXT, reasoning TEXT, created_at TEXT NOT NULL,
 FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS message_changes(
 message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL, withdrawn INTEGER NOT NULL, changed_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
 content, content='messages', content_rowid='id', tokenize='trigram'
);
CREATE TRIGGER IF NOT EXISTS messages_fts_insert AFTER INSERT ON messages BEGIN
 INSERT INTO messages_fts(rowid,content) VALUES(new.id,new.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_fts_delete AFTER DELETE ON messages BEGIN
 INSERT INTO messages_fts(messages_fts,rowid,content) VALUES('delete',old.id,old.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_fts_update AFTER UPDATE OF content ON messages BEGIN
 INSERT INTO messages_fts(messages_fts,rowid,content) VALUES('delete',old.id,old.content);
 INSERT INTO messages_fts(rowid,content) VALUES(new.id,new.content);
END;
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY, conversation_id TEXT, status TEXT NOT NULL, user_message TEXT NOT NULL,
 created_at TEXT NOT NULL, started_at TEXT, updated_at TEXT NOT NULL, completed_at TEXT,
 error TEXT, stop_reason TEXT, recovered_from_run_id TEXT, source TEXT, source_id TEXT,
 scheduled_for TEXT, triggered_at TEXT, mode TEXT NOT NULL DEFAULT 'normal'
);
CREATE TABLE IF NOT EXISTS message_files(
 id TEXT PRIMARY KEY, message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
 data_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS files_by_message ON message_files(message_id);
CREATE INDEX IF NOT EXISTS runs_by_chat_time ON runs(conversation_id,created_at DESC);
CREATE TABLE IF NOT EXISTS message_reactions(
 message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE, emoji TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS message_receipts(
 message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE, content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_questions(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 call_id TEXT NOT NULL, question TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', answer TEXT, answer_mode TEXT
);
CREATE INDEX IF NOT EXISTS questions_by_chat ON run_questions(conversation_id,status);
CREATE TABLE IF NOT EXISTS run_steers(
 run_id TEXT NOT NULL, request_id TEXT NOT NULL, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 content TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', PRIMARY KEY(run_id, request_id)
);
CREATE INDEX IF NOT EXISTS steer_by_chat ON run_steers(conversation_id,status);
CREATE TABLE IF NOT EXISTS background_calls(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 call_id TEXT NOT NULL, name TEXT NOT NULL, arguments TEXT NOT NULL, status TEXT NOT NULL, output TEXT NOT NULL DEFAULT '',
 UNIQUE(run_id,call_id)
);
CREATE INDEX IF NOT EXISTS background_by_chat ON background_calls(conversation_id);
CREATE TABLE IF NOT EXISTS events(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL, sequence INTEGER NOT NULL, type TEXT NOT NULL,
 event_time TEXT NOT NULL, data_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS context_events_by_run ON events(run_id,sequence) WHERE type='context_prepared';
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS automations(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, status TEXT NOT NULL, next_run_at TEXT, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS artifact_by_run_time ON artifacts(json_extract(data_json,'$.run_id'),created_at DESC);
CREATE INDEX IF NOT EXISTS pending_plans_by_chat ON tasks(json_extract(data_json,'$.owner_conversation_id'))
 WHERE json_extract(data_json,'$.status')='pending';
CREATE INDEX IF NOT EXISTS pending_approvals_by_time ON approvals(created_at) WHERE status='pending';
CREATE TABLE IF NOT EXISTS automation_occurrences(
 trigger_id TEXT PRIMARY KEY, automation_id TEXT NOT NULL, scheduled_for TEXT NOT NULL,
 run_id TEXT NOT NULL UNIQUE, state TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(automation_id, scheduled_for)
);
CREATE INDEX IF NOT EXISTS idx_automation_occurrences_automation ON automation_occurrences(automation_id, created_at);
CREATE TRIGGER IF NOT EXISTS automation_queue_create AFTER INSERT ON automations
 WHEN NEW.status='active' AND NEW.next_run_at IS NOT NULL BEGIN
 INSERT INTO automation_occurrences VALUES(lower(hex(randomblob(16))),NEW.id,NEW.next_run_at,lower(hex(randomblob(16))),'queued',NEW.updated_at);
END;
CREATE TRIGGER IF NOT EXISTS automation_queue_advance AFTER UPDATE OF next_run_at ON automations BEGIN
 UPDATE automation_occurrences SET state='canceled' WHERE automation_id=NEW.id AND state='queued'
 AND (NEW.status!='active' OR scheduled_for IS NOT NEW.next_run_at);
 INSERT INTO automation_occurrences SELECT lower(hex(randomblob(16))),NEW.id,NEW.next_run_at,lower(hex(randomblob(16))),'queued',NEW.updated_at
 WHERE NEW.status='active' AND NEW.next_run_at IS NOT NULL
 ON CONFLICT(automation_id,scheduled_for) DO UPDATE SET state='queued' WHERE state='canceled';
END;
INSERT OR IGNORE INTO automation_occurrences SELECT lower(hex(randomblob(16))),id,next_run_at,lower(hex(randomblob(16))),'queued',updated_at
 FROM automations WHERE status='active' AND next_run_at IS NOT NULL;
CREATE TABLE IF NOT EXISTS session_deliveries(
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL, message_id INTEGER UNIQUE REFERENCES messages(id) ON DELETE CASCADE,
 context_json TEXT NOT NULL, display TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS unlink_deleted_conversation AFTER DELETE ON conversations BEGIN
 UPDATE session_deliveries SET context_json=json_remove(context_json,'$.data.session_id')
 WHERE json_extract(context_json,'$.data.session_id')=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS unlink_late_delivery AFTER INSERT ON session_deliveries
 WHEN json_extract(NEW.context_json,'$.data.session_id') IS NOT NULL AND NOT EXISTS
 (SELECT 1 FROM conversations WHERE id=json_extract(NEW.context_json,'$.data.session_id')) BEGIN
 UPDATE session_deliveries SET context_json=json_remove(context_json,'$.data.session_id') WHERE id=NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS side_link_title AFTER UPDATE OF title ON conversations BEGIN
 UPDATE session_deliveries SET display=NEW.title WHERE id='side:' || NEW.id;
END;
CREATE TABLE IF NOT EXISTS project_goals(
 id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 session_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, status TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_recall_feedback(
 run_id TEXT PRIMARY KEY, helpful INTEGER NOT NULL CHECK(helpful IN (0,1)),
 note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
 id UNINDEXED, title, summary, content, tokenize='trigram'
);
CREATE TABLE IF NOT EXISTS memory_vectors(
 id TEXT PRIMARY KEY, model TEXT NOT NULL, content_hash TEXT NOT NULL, vector_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoints(
 run_id TEXT PRIMARY KEY, conversation_id TEXT, sequence INTEGER NOT NULL,
 data_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL, kind TEXT NOT NULL,
 data_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_run ON evidence(run_id, created_at);
CREATE TABLE IF NOT EXISTS permission_rules(
 id TEXT PRIMARY KEY, tool_name TEXT NOT NULL, effect TEXT NOT NULL,
 scope TEXT NOT NULL, scope_id TEXT NOT NULL, matcher_json TEXT NOT NULL,
 description TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS skill_candidates(
 id TEXT PRIMARY KEY, status TEXT NOT NULL, data_json TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS skill_versions(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, scope TEXT NOT NULL, version INTEGER NOT NULL,
 data_json TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(name,scope,version)
);
CREATE TABLE IF NOT EXISTS wiki_entries(
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL, status TEXT NOT NULL,
 data_json TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_project_status ON wiki_entries(project_id,status,updated_at);
CREATE TABLE IF NOT EXISTS proactive_goals(
 id TEXT PRIMARY KEY, data_json TEXT NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proactive_observations(
 id TEXT PRIMARY KEY, goal_id TEXT NOT NULL, data_json TEXT NOT NULL,
 observed_at TEXT NOT NULL, valid_until TEXT NOT NULL,
 FOREIGN KEY(goal_id) REFERENCES proactive_goals(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_proactive_observations_goal ON proactive_observations(goal_id,observed_at);
""" + DECISIONS_SCHEMA + """
CREATE INDEX IF NOT EXISTS idx_proactive_decisions_goal_created ON proactive_decisions(goal_id,created_at);
CREATE TABLE IF NOT EXISTS discover_updates(
 job_id TEXT PRIMARY KEY, revision TEXT NOT NULL, chat TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,payload TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS github_watch(
 id TEXT PRIMARY KEY,repo TEXT NOT NULL,number INTEGER NOT NULL,next_poll REAL NOT NULL DEFAULT 0,
 revision TEXT NOT NULL DEFAULT '',feedback TEXT NOT NULL DEFAULT '',until REAL NOT NULL DEFAULT 0,
 card TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '',UNIQUE(repo,number)
);
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
"""

SCHEMA_VERSION = 13


class Database:
    """集中封装 SQLite 初始化和短事务访问，避免业务层持有长连接。"""

    def __init__(self, path: Path):
        self.path = path

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self.path.is_file() and self.path.stat().st_size > 0
        with closing(sqlite3.connect(self.path)) as connection:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise RuntimeError(f"Database schema version {version} is newer than this app")
            if existing and version < SCHEMA_VERSION:
                # Snapshot before any schema or FTS rebuild touches existing data.
                stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
                backup = self.path.with_name(f"{self.path.stem}.backup-v{version}-{stamp}.db")
                with closing(sqlite3.connect(backup)) as destination:
                    connection.backup(destination)
        async with self.connect() as db:
            await db.executescript(SCHEMA)
            columns = await (await db.execute("PRAGMA table_info(proactive_decisions)")).fetchall()
            if "wake_key" not in {column["name"] for column in columns}:
                await db.execute("BEGIN IMMEDIATE")
                await db.execute("ALTER TABLE proactive_decisions RENAME TO previous_decisions")
                await db.execute(DECISIONS_SCHEMA)
                fields = "id,goal_id,observation_id,action,reason,data_json,created_at"
                await db.execute(f"INSERT INTO proactive_decisions({fields}) SELECT {fields} FROM previous_decisions")
                await db.execute("DROP TABLE previous_decisions")
                await db.execute("CREATE INDEX idx_proactive_decisions_goal_created ON proactive_decisions(goal_id,created_at)")
            if version < 9:
                await db.execute("""UPDATE session_deliveries SET context_json=json_remove(context_json,'$.data.session_id')
                    WHERE json_extract(context_json,'$.data.session_id') IS NOT NULL AND NOT EXISTS
                    (SELECT 1 FROM conversations WHERE id=json_extract(context_json,'$.data.session_id'))""")
            if version < 2:
                await db.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
            await db.execute(
                "INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES(?,?)",
                (SCHEMA_VERSION, datetime.now(UTC).isoformat()),
            )
            columns = await (await db.execute("PRAGMA table_info(messages)")).fetchall()
            if "run_id" not in {column["name"] for column in columns}:
                await db.execute("ALTER TABLE messages ADD COLUMN run_id TEXT")
            question_columns = await (await db.execute("PRAGMA table_info(run_questions)")).fetchall()
            if "answer_mode" not in {column["name"] for column in question_columns}:
                await db.execute("ALTER TABLE run_questions ADD COLUMN answer_mode TEXT")
            await db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            await db.commit()

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[aiosqlite.Connection]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA foreign_keys=ON")
            yield db

    async def fetchone(self, sql: str, args: tuple[Any, ...] = ()) -> aiosqlite.Row | None:
        async with self.connect() as db:
            cursor = await db.execute(sql, args)
            return await cursor.fetchone()

    async def fetchall(self, sql: str, args: tuple[Any, ...] = ()) -> list[aiosqlite.Row]:
        async with self.connect() as db:
            cursor = await db.execute(sql, args)
            return list(await cursor.fetchall())

    async def execute(self, sql: str, args: tuple[Any, ...] = ()) -> None:
        async with self.connect() as db:
            await db.execute(sql, args)
            await db.commit()

    async def set_json(self, key: str, value: Any) -> None:
        await self.execute(
            "INSERT INTO kv(key,value_json) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
            (key, json.dumps(value, ensure_ascii=False)),
        )

    async def get_json(self, key: str, default: Any = None) -> Any:
        row = await self.fetchone("SELECT value_json FROM kv WHERE key=?", (key,))
        return json.loads(row["value_json"]) if row else default
