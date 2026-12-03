"""
[INPUT]: 依赖 .database 的 Database；依赖 .util 的 dumps、loads、now、uid；依赖标准库 datetime、math、re、zoneinfo
[OUTPUT]: 导出 ProactiveService，持久化目标、观测与提醒/沉默决策
[POS]: 独立于自动化调度器的只读主动判断层。它按确定性数值规则比较新鲜观测，只推送提醒，不执行外部动作。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .database import Database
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
    """Persist user goals and process each observation into one auditable decision."""

    def __init__(self, db: Database):
        self.db = db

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
            "notification_mode": "read_only_reminder",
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
        row = await self.db.fetchone("SELECT data_json FROM proactive_goals WHERE id=?", (goal_id,))
        if not row:
            raise KeyError("goal not found")
        item = loads(row["data_json"], {})
        item.update(status=status, updated_at=now())
        await self.db.execute(
            "UPDATE proactive_goals SET data_json=?,status=?,updated_at=? WHERE id=?",
            (dumps(item), status, item["updated_at"], goal_id),
        )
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
        row = await self.db.fetchone("SELECT data_json,status FROM proactive_goals WHERE id=?", (goal_id,))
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
        await self.db.execute(
            "INSERT INTO proactive_observations(id,goal_id,data_json,observed_at,valid_until) VALUES(?,?,?,?,?)",
            (item["id"], goal_id, dumps(item), stamp, valid_until),
        )
        return item

    async def evaluate_pending(self, *, at: datetime | None = None) -> list[dict]:
        """Evaluate unprocessed observations atomically; each observation gets one decision."""
        current = at or datetime.now(UTC)
        current = current.replace(tzinfo=UTC) if current.tzinfo is None else current.astimezone(UTC)
        stamp = current.isoformat().replace("+00:00", "Z")
        decisions: list[dict] = []
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            rows = await (await db.execute(
                "SELECT g.data_json AS goal_json,o.data_json AS observation_json "
                "FROM proactive_observations o JOIN proactive_goals g ON g.id=o.goal_id "
                "WHERE g.status='active' AND NOT EXISTS ("
                "SELECT 1 FROM proactive_decisions d WHERE d.goal_id=o.goal_id AND d.observation_id=o.id) "
                "ORDER BY o.observed_at,o.id"
            )).fetchall()
            for row in rows:
                goal = loads(row["goal_json"], {})
                if goal.get("watch"):
                    fresh=await (await db.execute("SELECT data_json FROM proactive_goals WHERE id=?",(goal["id"],))).fetchone()
                    goal=loads(fresh[0],{})
                observation = loads(row["observation_json"], {})
                decision = await self._decide(db, goal, observation, current, stamp)
                cursor = await db.execute(
                    "INSERT OR IGNORE INTO proactive_decisions"
                    "(id,goal_id,observation_id,action,reason,data_json,created_at) VALUES(?,?,?,?,?,?,?)",
                    (
                        decision["id"], goal["id"], observation["id"], decision["action"],
                        decision["reason"], dumps(decision), stamp,
                    ),
                )
                if cursor.rowcount:
                    decisions.append(decision)
            await db.commit()
        return decisions

    async def _decide(self, db, goal: dict, observation: dict, current: datetime, stamp: str) -> dict:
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
        if _parse_datetime(observation["valid_until"]) <= current:
            reason, message = "stale_observation", "观测已过有效期，不发送提醒。"
        elif not gap:
            reason = "target_met"
        elif reason == "invalid_notification_policy":
            message = "提醒策略无效，按静默处理。"
        elif goal.get("latched") and goal.get("watch",{}).get("condition")!="changed":
            reason, message = "already_notified", "同一轮条件已通知。"
        elif in_quiet:
            reason, message = "quiet_hours", "当前处于静默时段，未发送提醒。"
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
                reason, message = "daily_limit", "已达到本地日提醒上限，未发送提醒。"
            elif latest_row and current - _parse_datetime(latest_row["created_at"]) < timedelta(
                minutes=int(goal["cooldown_minutes"]),
            ):
                reason, message = "cooldown", "仍在提醒冷却期，未发送提醒。"
            else:
                action = "notify"
        if action=="notify" and goal.get("watch",{}).get("condition")=="changed":
            await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.acknowledged',json_extract(data_json,'$.fingerprint')) WHERE id=?",(goal["id"],))
        if goal.get("watch") and (action=="notify" or not gap):
            await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.latched',?) WHERE id=?",
                             (int(action=="notify"),goal["id"]))
        return {
            "id": uid(),
            "conversation_id":goal.get("conversation_id"),
            "goal_id": goal["id"],
            "goal_title": goal["title"],
            "observation_id": observation["id"],
            "action": action,
            "action_type": "reminder" if action == "notify" else "none",
            "requires_approval": False,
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
            "SELECT data_json FROM proactive_decisions ORDER BY created_at DESC LIMIT 50"
        )
        decisions = [loads(row["data_json"], {}) for row in decisions_rows]
        latest_decision: dict[str, dict] = {}
        for item in decisions:
            latest_decision.setdefault(item["goal_id"], item)
        for goal in goals:
            goal["latest_observation"] = latest.get(goal["id"])
            goal["latest_decision"] = latest_decision.get(goal["id"])
        return {"goals": goals, "decisions": decisions}
