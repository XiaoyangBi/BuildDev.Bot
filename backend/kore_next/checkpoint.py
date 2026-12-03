"""KoreAgent Next 检查点持久化层。

[INPUT]: 依赖 .database 的 Database；依赖 .util 的 dumps、loads、now
[OUTPUT]: 导出 CheckpointStore
[POS]: Run 状态快照的存储层。它在模型请求边界保存状态，供失败恢复与克隆。application.py 调用它。它不构造 Run，也不执行模型请求。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

from typing import Any

from .database import Database
from .util import dumps, loads, now


class CheckpointStore:
    """保存模型请求边界的状态，让失败或中断的 Run 可以从该处恢复。"""

    def __init__(self, db: Database):
        self.db = db

    async def save(
        self,
        *,
        run_id: str,
        conversation_id: str | None,
        sequence: int,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        stamp = now()
        await self.db.execute(
            "INSERT INTO checkpoints(run_id,conversation_id,sequence,data_json,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET "
            "sequence=excluded.sequence,data_json=excluded.data_json,updated_at=excluded.updated_at",
            (run_id, conversation_id, sequence, dumps(state), stamp, stamp),
        )
        return {"run_id": run_id, "conversation_id": conversation_id, "sequence": sequence, "state": state, "updated_at": stamp}

    async def get(self, run_id: str, *, connection=None) -> dict[str, Any] | None:
        sql = "SELECT * FROM checkpoints WHERE run_id=?"
        row = (await (await connection.execute(sql, (run_id,))).fetchone() if connection is not None
               else await self.db.fetchone(sql, (run_id,)))
        if not row:
            return None
        return {
            "run_id": row["run_id"],
            "conversation_id": row["conversation_id"],
            "sequence": row["sequence"],
            "state": loads(row["data_json"], {}),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    async def clone(self, source_run_id: str, target_run_id: str) -> dict[str, Any] | None:
        # 恢复会创建新的 Run，复制检查点而不覆盖旧 Run 的审计记录。
        checkpoint = await self.get(source_run_id)
        if checkpoint is None:
            return None
        state = dict(checkpoint["state"])
        state["recovered_from_run_id"] = source_run_id
        return await self.save(
            run_id=target_run_id,
            conversation_id=checkpoint["conversation_id"],
            sequence=checkpoint["sequence"],
            state=state,
        )
