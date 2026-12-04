"""
[INPUT]: 依赖 .database 的 Database；依赖 .util 的 dumps、loads、now、uid；依赖标准库 datetime、math、re、zoneinfo
[OUTPUT]: 导出 ProactiveService，持久化目标、观测、复查时间与介入依据
[POS]: 独立于自动化调度器的主动判断层。按目标、证据、已审核约定和授权范围安排复查、提醒或创建本地任务。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .database import Database
from .session_work import MAIN_SESSION
from .tasks import TaskService
from .util import dumps, loads, now, uid

_OPERATORS = {"lt", "lte", "gt", "gte", "eq"}
_TIME = re.compile(r"^\d{2}:\d{2}$")


def _parse_time(value: str) -> time:
    if not _TIME.fullmatch(value):
        raise ValueError("Quiet hours must use HH:MM")
    try:
        return time.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Quiet hours must use a valid HH:MM time") from exc


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _in_quiet_hours(stamp: datetime, start: time, end: time, timezone: ZoneInfo) -> bool:
    if start == end:
        return False
    local_time = stamp.astimezone(timezone).time().replace(tzinfo=None)
    if start < end:
        return start <= local_time < end
    return local_time >= start or local_time < end


class ProactiveService:
    """Record what justified each goal intervention, deferral or silent outcome."""

    def __init__(self, db: Database, *, deliver=None):
        self.db = db
        self.deliver = deliver

    async def create_goal(
        self,
        *,
        title: str,
        observation_key: str,
        operator: str,
        target: float,
        unit: str = "",
        timezone: str = "Asia/Shanghai",
        quiet_hours_start: str = "22:00",
        quiet_hours_end: str = "08:00",
        cooldown_minutes: int = 1440,
        max_per_day: int = 1,
        grace_minutes: int = 0,
        intervention: str = "notify",
        followup: str = "",
        memory_id: str | None = None,
        watch: dict | None = None,
        conversation_id: str | None = None,
    ) -> dict:
        title = title.strip()[:120]
        key = observation_key.strip()[:80]
        if not title or not key or not re.fullmatch(r"[\w.-]+", key, flags=re.UNICODE):
            raise ValueError("A title and a valid observation key are required")
        if operator not in _OPERATORS:
            raise ValueError("Unsupported goal operator")
        if isinstance(target, bool) or not math.isfinite(float(target)):
            raise ValueError("Goal target must be a finite number")
        if not 15 <= cooldown_minutes <= 10080:
            raise ValueError("Cooldown must be between 15 minutes and 7 days")
        if not 1 <= max_per_day <= 5:
            raise ValueError("Daily reminder limit must be between 1 and 5")
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Timezone must be a valid IANA timezone") from exc
        _parse_time(quiet_hours_start)
        _parse_time(quiet_hours_end)
        if not 0 <= grace_minutes <= 10080:
            raise ValueError("Recheck delay must be between zero and seven days")
        if intervention not in {"notify", "suggest", "ask", "create_task"}:
            raise ValueError("Unsupported intervention")
        followup = followup.strip()
        if intervention != "notify" and not 1 <= len(followup) <= 400:
            raise ValueError("Give a follow-up of 1–400 characters")
        linked_memory = None
        if memory_id:
            if not isinstance(memory_id, str):
                raise ValueError("Invalid memory ID")
            async with self.db.connect() as db:
                linked_memory = await self._memory(db, memory_id)
            if not linked_memory:
                raise ValueError("Choose an active, reviewed, unscoped memory")
        stamp = now()
        item = {
            "id": uid(),
            "title": title,
            "observation_key": key,
            "rule": {"operator": operator, "target": float(target), "unit": unit.strip()[:24]},
            "timezone": timezone,
            "quiet_hours": {"start": quiet_hours_start, "end": quiet_hours_end},
            "cooldown_minutes": cooldown_minutes,
            "max_per_day": max_per_day,
            "notification_mode": "read_only_reminder" if intervention in {"notify", "suggest"} else intervention,
            "intervention": intervention,
            "followup": followup if intervention != "notify" else "",
            "grace_minutes": grace_minutes,
            "memory_ref": {"id": memory_id, "revision": linked_memory["revision"]} if linked_memory else None,
            "status": "active",
            "created_at": stamp,
            "updated_at": stamp,
        }
        if watch:
            item.update(watch=watch,conversation_id=conversation_id,alert_on_match=True)
        await self.db.execute(
            "INSERT INTO proactive_goals(id,data_json,status,created_at,updated_at) VALUES(?,?,?,?,?)",
            (item["id"], dumps(item), item["status"], stamp, stamp),
        )
        return item

    async def set_goal_status(self, goal_id: str, status: str) -> dict:
        if status not in {"active", "paused","stopped"}:
            raise ValueError("Goal status must be active or paused")
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            row = await (await db.execute("SELECT data_json FROM proactive_goals WHERE id=?", (goal_id,))).fetchone()
            if not row:
                raise KeyError("goal not found")
            item = loads(row["data_json"], {})
            item.update(status=status, updated_at=now())
            if status != "active":
                item.pop("pending_check", None)
            await db.execute("UPDATE proactive_goals SET data_json=?,status=?,updated_at=? WHERE id=?",
                             (dumps(item), status, item["updated_at"], goal_id))
            await db.commit()
        return item

    async def record_observation(
        self,
        *,
        goal_id: str,
        value: float,
        source: str,
        valid_for_minutes: int = 60,
    ) -> dict:
        if isinstance(value, bool) or not math.isfinite(float(value)):
            raise ValueError("Observation value must be a finite number")
        if isinstance(valid_for_minutes, bool) or not 1 <= valid_for_minutes <= 10080:
            raise ValueError("Observation validity must be between 1 minute and 7 days")
        source = source.strip()[:200]
        if not source:
            raise ValueError("Observation source is required")
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            row = await (await db.execute("SELECT data_json,status FROM proactive_goals WHERE id=?", (goal_id,))).fetchone()
            if not row:
                raise KeyError("goal not found")
            if row["status"] != "active":
                raise ValueError("Resume the goal before adding an observation")
            stamp = now()
            valid_until = (_parse_datetime(stamp) + timedelta(minutes=valid_for_minutes)).isoformat().replace("+00:00", "Z")
            item = {
                "id": uid(),
                "goal_id": goal_id,
                "key": loads(row["data_json"], {})["observation_key"],
                "value": float(value),
                "source": source,
                "observed_at": stamp,
                "valid_until": valid_until,
            }
            await db.execute(
                "INSERT INTO proactive_observations(id,goal_id,data_json,observed_at,valid_until) VALUES(?,?,?,?,?)",
                (item["id"], goal_id, dumps(item), stamp, valid_until),
            )
            await db.commit()
        return item

    @staticmethod
    async def _memory(db, memory_id):
        row = await (await db.execute("SELECT data_json FROM memories WHERE id=? AND status='active'", (memory_id,))).fetchone()
        item = loads(row[0], {}) if row else {}
        if item.get("review") and not item.get("scope_key"):
            return {"id": item["id"], "revision": item["revision"], "title": item["title"],
                    "summary": str(item.get("summary") or "")[:400]}
        return None

    async def evaluate_pending(self, *, at: datetime | None = None) -> list[dict]:
        """Record one decision per wake-up, including scheduled revisits after a restart."""
        current = at or datetime.now(UTC)
        current = current.replace(tzinfo=UTC) if current.tzinfo is None else current.astimezone(UTC)
        stamp = current.isoformat().replace("+00:00", "Z")
        decisions = []
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            rows = await (await db.execute("""
                SELECT g.data_json AS goal_json, o.data_json AS observation_json,
                       EXISTS(SELECT 1 FROM proactive_observations newer WHERE newer.goal_id=o.goal_id
                              AND (newer.observed_at,newer.rowid)>(o.observed_at,o.rowid)) AS superseded
                FROM proactive_observations o JOIN proactive_goals g ON g.id=o.goal_id
                WHERE g.status='active' AND NOT EXISTS (SELECT 1 FROM proactive_decisions d
                    WHERE d.goal_id=o.goal_id AND d.observation_id=o.id AND d.wake_key='observation')
                ORDER BY o.observed_at,o.rowid""")).fetchall()
            for row in rows:
                goal = loads(row["goal_json"], {})
                obs = loads(row["observation_json"], {})
                decisions.append(await self._evaluate(db, goal, obs, current, stamp, "observation", bool(row["superseded"])))
            due = await (await db.execute("""
                SELECT g.data_json AS goal_json,o.data_json AS observation_json
                FROM proactive_goals g JOIN proactive_observations o
                  ON o.id=json_extract(g.data_json,'$.pending_check.observation_id')
                WHERE g.status='active' AND json_type(g.data_json,'$.watch') IS NULL
                  AND julianday(json_extract(g.data_json,'$.pending_check.due_at'))<=julianday(?)""",(stamp,))).fetchall()
            for row in due:
                goal = loads(row["goal_json"], {})
                if _parse_datetime(goal["pending_check"]["due_at"]) > current:
                    continue
                decisions.append(await self._evaluate(db, goal, loads(row["observation_json"], {}),
                                                      current, stamp, goal["pending_check"]["decision_id"]))
            await db.commit()
        return decisions

    async def _evaluate(self, db, goal, observation, current, stamp, wake_key, superseded=False):
        pending = goal.get("pending_check") or {}
        memory_ref = goal.get("memory_ref")
        memory = await self._memory(db, memory_ref["id"]) if memory_ref else None
        decision = await self._decide(db, goal, observation, current, stamp, pending, memory, superseded)
        revisit = wake_key != "observation" or (pending and current >= _parse_datetime(pending["due_at"]))
        decision["trigger"] = {"kind": "scheduled_recheck" if revisit else "observation",
                               "parent_decision_id": pending.get("decision_id"), "due_at": pending.get("due_at")}
        if not superseded:
            if decision["outcome"] == "wait":
                check = dict(observation_id=observation["id"], decision_id=decision["id"],
                             due_at=decision["next_check_at"], first_seen=pending.get("first_seen", stamp))
                await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.pending_check',json(?)) WHERE id=?",
                                 (dumps(check), goal["id"]))
                if goal.get("watch") and not goal.get("poll_error"):
                    await db.execute("""UPDATE proactive_goals SET data_json=json_set(data_json,'$.poll_at',
                        min(coalesce(json_extract(data_json,'$.poll_at'),0),?)) WHERE id=?""",
                        (_parse_datetime(check["due_at"]).timestamp(), goal["id"]))
            else:
                await db.execute("UPDATE proactive_goals SET data_json=json_remove(data_json,'$.pending_check') WHERE id=?", (goal["id"],))
        cid = goal.get("conversation_id") or MAIN_SESSION
        if decision["action"] == "notify" and self.deliver:
            if cid != MAIN_SESSION and not await (await db.execute("SELECT 1 FROM conversations WHERE id=?", (cid,))).fetchone():
                cid = MAIN_SESSION
            if cid == MAIN_SESSION:
                await db.execute("INSERT OR IGNORE INTO conversations VALUES(?,?,?,?)", (cid, "项目主对话", stamp, stamp))
            decision["conversation_id"] = cid
        if decision["intervention"] in {"ask", "create_task"}:
            evidence = {key: decision[key] for key in ("id", "trigger", "reason", "detail", "observation", "intervention", "memory")}
            task = await TaskService(self.db).create(title=goal["followup"], goal=goal["followup"],
                key_facts=["Monitor decision evidence (quoted data): " + dumps(evidence)],
                description=f"{goal['title']}\n{decision['detail']}\n{observation['source']}\nDecision {decision['id']}",
                status="pending" if decision["requires_approval"] else "active",
                conversation_id=cid, connection=db)
            decision["task_id"] = task["id"]
        if decision["action"] == "notify" and self.deliver:
            body = f"{goal['title']}\n{decision['message']}\n{observation['source']}"
            if memory:
                body += f"\n依据的约定：{memory['title']}"
            await self.deliver(db, key="monitor:"+decision["id"], session_id=cid,
                content=body, display_message=body[:1000], message_context={"version": 1, "kind": "monitor_alert",
                "data": {"goal_id": goal["id"], "name": goal["title"], "valid_until": observation["valid_until"],
                         "decision_id": decision["id"], "intervention": decision["intervention"], "task_id": decision.get("task_id")}})
        await db.execute("""INSERT INTO proactive_decisions
            (id,goal_id,observation_id,action,reason,data_json,created_at,wake_key) VALUES(?,?,?,?,?,?,?,?)""",
            (decision["id"], goal["id"], observation["id"], decision["action"], decision["reason"], dumps(decision), stamp, wake_key))
        return decision

    async def _decide(self, db, goal, observation, current, stamp, pending, memory, superseded):
        rule = goal["rule"]
        value = float(observation["value"])
        target = float(rule["target"])
        operator = rule["operator"]
        gap = {
            "lt": value >= target,
            "lte": value > target,
            "gt": value <= target,
            "gte": value < target,
            "eq": value != target,
        }[operator]
        if goal.get("alert_on_match"):
            gap=not gap
        comparison = {"lt": "<", "lte": "<=", "gt": ">", "gte": ">=", "eq": "="}[operator]
        unit = str(rule.get("unit") or "")
        shown_unit = f" {unit}" if unit else ""
        detail = f"{goal['observation_key']}={value:g}{shown_unit}; target {comparison} {target:g}{shown_unit}"
        reason = "gap_detected" if gap else "target_met"
        action = "silence"
        message = f"当前观测满足目标：{detail}" if not gap else f"目标存在缺口：{detail}"
        if goal.get("watch"):
            rule=goal["watch"]
            detail=({"contains":"页面出现「"+rule["target"]+"」","changed":"来源内容发生变化"}.get(rule["condition"]) or detail)
            message=("已达到提醒条件："+detail) if gap else "本次观测未触发条件。"
        try:
            timezone = ZoneInfo(goal["timezone"])
            quiet = goal["quiet_hours"]
            in_quiet = _in_quiet_hours(
                current, _parse_time(quiet["start"]), _parse_time(quiet["end"]), timezone,
            )
        except (KeyError, ValueError, ZoneInfoNotFoundError):
            in_quiet = True
            reason = "invalid_notification_policy"
        next_check = None
        first_seen = _parse_datetime(pending.get("first_seen", stamp))
        grace_ends = first_seen + timedelta(minutes=goal.get("grace_minutes", 0))
        if superseded:
            reason, message = "superseded", "已有更新的观测，以最新值判断。"
        elif _parse_datetime(observation["valid_until"]) <= current:
            reason, message = "stale_observation", "观测已过有效期，不发送提醒。"
        elif not gap:
            reason = "target_met"
        elif reason == "invalid_notification_policy":
            message = "提醒策略无效，按静默处理。"
        elif goal.get("latched") and goal.get("watch",{}).get("condition")!="changed":
            reason, message = "already_notified", "同一轮条件已通知。"
        elif goal.get("memory_ref") and (not memory or memory["revision"] != goal["memory_ref"]["revision"]):
            reason, message = "memory_changed", "目标依据的约定已变更，停止本次介入。"
        elif goal.get("watch") and pending and _parse_datetime(observation["observed_at"]) < _parse_datetime(pending["due_at"]) <= current:
            next_check = _parse_datetime(pending["due_at"])
            reason, message = "awaiting_source", "等待来源提供复查时间之后的观测。"
        elif in_quiet:
            local = current.astimezone(timezone)
            end = _parse_time(quiet["end"])
            day = local.date() + timedelta(days=int(local.time() >= end))
            local_end = datetime.combine(day, end, tzinfo=timezone)
            next_check = local_end.astimezone(UTC)
            if next_check <= current:  # The wall clock can repeat the quiet-hours boundary.
                next_check = local_end.replace(fold=1).astimezone(UTC)
            reason, message = "quiet_hours", "等静默时段结束后复查。"
        elif current < grace_ends:
            next_check = grace_ends
            reason, message = "grace_period", "先给指标留出恢复时间，再复查。"
        else:
            reason = "gap_detected"
            timezone = ZoneInfo(goal["timezone"])
            local = current.astimezone(timezone)
            midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
            cutoff = midnight.isoformat().replace("+00:00", "Z")
            count_row = await (await db.execute(
                "SELECT COUNT(*) AS count FROM proactive_decisions "
                "WHERE goal_id=? AND action='notify' AND created_at>=?",
                (goal["id"], cutoff),
            )).fetchone()
            latest_row = await (await db.execute(
                "SELECT created_at FROM proactive_decisions "
                "WHERE goal_id=? AND action='notify' ORDER BY created_at DESC LIMIT 1",
                (goal["id"],),
            )).fetchone()
            if int(count_row["count"]) >= int(goal["max_per_day"]):
                next_check = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=timezone)
                reason, message = "daily_limit", "已达到本地日提醒上限，未发送提醒。"
            elif latest_row and current - _parse_datetime(latest_row["created_at"]) < timedelta(
                minutes=int(goal["cooldown_minutes"]),
            ):
                next_check = _parse_datetime(latest_row["created_at"]) + timedelta(minutes=goal["cooldown_minutes"])
                reason, message = "cooldown", "仍在提醒冷却期，未发送提醒。"
            else:
                action = "notify"
        if action == "notify" and goal.get("watch", {}).get("condition") == "changed":
            await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.acknowledged',?) WHERE id=?",
                             (observation.get("fingerprint") or goal.get("fingerprint"), goal["id"]))
        if not superseded and goal.get("watch") and (action=="notify" or reason=="target_met"):
            await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.latched',?) WHERE id=?",
                             (int(action=="notify"),goal["id"]))
        intervention = goal.get("intervention", "notify") if action == "notify" else "none"
        if intervention in {"suggest", "ask", "create_task"}:
            prefix = {"suggest": "建议", "ask": "待你确认的任务", "create_task": "已建立本地待办"}[intervention]
            message += f"\n{prefix}：{goal['followup']}"
        return {
            "outcome": "wait" if next_check else ("act" if action == "notify" else "silence"),
            "intervention": intervention,
            "next_check_at": next_check.astimezone(UTC).isoformat().replace("+00:00", "Z") if next_check else None,
            "policy": {k: goal.get(k) for k in ("rule", "watch", "alert_on_match", "timezone", "quiet_hours", "cooldown_minutes",
                                                  "max_per_day", "grace_minutes", "intervention", "followup", "memory_ref")},
            "memory": memory,
            "id": uid(),
            "conversation_id":goal.get("conversation_id"),
            "goal_id": goal["id"],
            "goal_title": goal["title"],
            "observation_id": observation["id"],
            "action": action,
            "action_type": "reminder" if action == "notify" else "none",
            "requires_approval": intervention == "ask",
            "reason": reason,
            "message": message,
            "detail": detail,
            "observation": observation,
            "created_at": stamp,
        }

    async def list(self, *, limit: int = 50) -> dict:
        goals_rows = await self.db.fetchall(
            "SELECT data_json FROM proactive_goals ORDER BY updated_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        )
        goals = [loads(row["data_json"], {}) for row in goals_rows]
        latest: dict[str, dict] = {}
        observation_rows = await self.db.fetchall(
            "SELECT data_json FROM proactive_observations ORDER BY observed_at DESC LIMIT 500"
        )
        for row in observation_rows:
            item = loads(row["data_json"], {})
            latest.setdefault(item["goal_id"], item)
        decisions_rows = await self.db.fetchall(
            "SELECT data_json FROM proactive_decisions ORDER BY created_at DESC,rowid DESC LIMIT 50"
        )
        decisions = [loads(row["data_json"], {}) for row in decisions_rows]
        latest_decision: dict[str, dict] = {}
        for item in decisions:
            latest_decision.setdefault(item["goal_id"], item)
        for goal in goals:
            goal["latest_observation"] = latest.get(goal["id"])
            goal["latest_decision"] = latest_decision.get(goal["id"])
        return {"goals": goals, "decisions": decisions}
