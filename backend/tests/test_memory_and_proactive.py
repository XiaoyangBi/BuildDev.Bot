"""
[INPUT]: 使用 backend 的 Database、MemoryService、MemorySearch、ProactiveService
[OUTPUT]: 验证记忆召回审计、profile.md 导入与主动提醒边界
[POS]: 后端记忆和主动能力的隔离测试；所有持久化数据仅写入 pytest 临时目录
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from functools import wraps
from typing import Any

import pytest

from kore_next.database import Database
from kore_next.memory import MemoryService
from kore_next.memory_search import MemorySearch
from kore_next.proactive import ProactiveService


class StubSearch:
    def __init__(self, report: dict[str, Any] | None = None, error: Exception | None = None):
        self.report = report or {}
        self.error = error

    async def recall_report(self, _query: str) -> dict[str, Any]:
        if self.error:
            raise self.error
        return self.report


def async_test(function):
    @wraps(function)
    def run(*args, **kwargs):
        asyncio.run(function(*args, **kwargs))

    return run


@pytest.fixture
def database(tmp_path) -> Database:
    db = Database(tmp_path / "test.db")
    asyncio.run(db.initialize())
    return db


@async_test
async def test_unspaced_chinese_queries_keep_the_subject_and_review_scope(database: Database) -> None:
    service = MemoryService(database)
    checks = dict.fromkeys(("relevance", "source", "applicability", "sensitive_information", "prompt_injection"), True)
    visible = await service.create(title="设备",summary="租来的相机月底到期",content="借用设备是一台相机。")
    await service.approve(visible["id"],reviewer="test",checks=checks)
    hidden = await service.create(title="镜头型号",summary="相机镜头",content="另一个项目",scope_key="chat:other")
    await service.approve(hidden["id"],reviewer="test",checks=checks)
    result = await service.search.recall("可以查一下我的相机吗？",limit=5)
    assert [item["id"] for item in result] == [visible["id"]]
    assert not await service.search.recall("我的图书借阅卡何时到期？",limit=5)


def test_legacy_profile_metadata_and_large_section_preview(database: Database) -> None:
    service = MemoryService(database)
    path = service.profile.directory / "preferences.md"
    path.write_text("## 测试\n- 先展示摘要[2026-11-10 · user · active · source#1]\n"
                    "- 标记待核实[2026-11-10 · user · unknown · source#2]\n",encoding="utf-8")
    facts = service.profile.read("preferences")["sections"][0]["facts"]
    assert [(f["status"],f["ref"]) for f in facts] == [("active","source#1"),("unparsed","")]
    merged = "\n".join(f"## Chapter {i}\nIndependent fact {i}" for i in range(64))
    assert len(service._profile_sections(merged,"export.md")) == 64


def _match(memory_id: str, title: str, summary: str) -> dict[str, Any]:
    return {
        "memory": {
            "id": memory_id,
            "title": title,
            "summary": summary,
            "updated_at": datetime.now(UTC).isoformat(),
            "source_ref": "profile.md#preferences",
            "source_type": "profile_import",
        },
        "score": 0.02,
        "matched_by": ["fts"],
    }


@async_test
async def test_recall_report_counts_rank_and_budget_exclusions(database: Database) -> None:
    entries = [
        _match("a" * 32, "Long preference", "A" * 180),
        _match("b" * 32, "Short fact", "Short"),
        _match("c" * 32, "Another fact", "Also short"),
    ]
    service = MemoryService(database)
    service.search = StubSearch({
        "matches": entries,
        "matched_count": 3,
        "reviewed_active_count": 4,
        "unmatched_count": 1,
        "fts_match_count": 3,
        "vector_match_count": 0,
    })

    report = await service.recall_report("query", limit=1, max_chars=80)

    assert len(report["selected"]) == 1
    assert report["selected"][0]["memory_id"] == "b" * 32
    assert report["selected"][0]["source_ref"] == "profile.md#preferences"
    assert report["selected"][0]["freshness"] == "fresh"
    assert report["excluded_by_budget_count"] == 1
    assert report["excluded_by_rank_count"] == 1
    assert report["context"].startswith(f"- {'b' * 32}:")


@async_test
async def test_recall_report_returns_stable_shape_for_empty_and_failed_search(database: Database) -> None:
    service = MemoryService(database)
    empty_search = MemorySearch(database)
    service.search = empty_search

    empty = await service.recall_report("")

    assert empty["context"] == ""
    assert empty["selected"] == []
    assert empty["fts_match_count"] == 0
    assert empty["vector_match_count"] == 0

    service.search = StubSearch(error=RuntimeError("search unavailable"))
    failed = await service.recall_report("query")
    assert failed["retrieval_error"] == "memory_search_failed"
    assert failed["fts_match_count"] == 0
    assert failed["vector_match_count"] == 0
    assert failed["selected"] == []


@async_test
async def test_profile_import_creates_review_candidate_and_skips_duplicates(database: Database) -> None:
    service = MemoryService(database)
    profile = "# Preferences\nI prefer concise technical answers.\n\n# Work\nI build desktop software."

    preview = await service.preview_profile(profile, "profile.md")
    imported = await service.import_profile(profile, "profile.md")
    repeated = await service.import_profile(profile, "profile.md")

    assert preview["section_count"] == 2
    assert len(imported["created"]) == 2
    assert all(item["status"] == "candidate" for item in imported["created"])
    assert all(item["source_type"] == "profile_import" for item in imported["created"])
    assert repeated["created"] == []
    assert len(repeated["duplicate_ids"]) == 2


@async_test
async def test_proactive_quiet_hours_and_observation_deduplication(database: Database) -> None:
    service = ProactiveService(database)
    goal = await service.create_goal(
        title="Daily progress",
        observation_key="daily_progress",
        operator="gte",
        target=1,
        quiet_hours_start="00:00",
        quiet_hours_end="23:59",
    )
    observed_at = datetime.now(UTC)
    observation = await service.record_observation(
        goal_id=goal["id"], value=0, source="manual", valid_for_minutes=60,
    )
    evaluation_time = observed_at + timedelta(minutes=1)

    decisions = await service.evaluate_pending(at=evaluation_time)
    repeated = await service.evaluate_pending(at=evaluation_time)

    assert len(decisions) == 1
    assert decisions[0]["action"] == "silence"
    assert decisions[0]["reason"] == "quiet_hours"
    assert decisions[0]["observation"]["id"] == observation["id"]
    assert repeated == []


@async_test
async def test_proactive_expired_observation_never_notifies(database: Database) -> None:
    service = ProactiveService(database)
    goal = await service.create_goal(
        title="Fresh data only",
        observation_key="fresh_metric",
        operator="gte",
        target=10,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
    )
    observed_at = datetime.now(UTC)
    await service.record_observation(
        goal_id=goal["id"], value=1, source="manual", valid_for_minutes=1,
    )

    decision = (await service.evaluate_pending(at=observed_at + timedelta(minutes=2)))[0]

    assert decision["action"] == "silence"
    assert decision["reason"] == "stale_observation"


@pytest.mark.parametrize(
    ("operator", "value", "is_gap"),
    [
        ("lt", 11, True),
        ("lt", 9, False),
        ("lte", 11, True),
        ("lte", 10, False),
        ("gt", 9, True),
        ("gt", 11, False),
        ("gte", 9, True),
        ("gte", 10, False),
        ("eq", 9, True),
        ("eq", 10, False),
    ],
)
@async_test
async def test_proactive_gap_operators(operator: str, value: float, is_gap: bool, database: Database) -> None:
    service = ProactiveService(database)
    goal = await service.create_goal(
        title="Operator semantics",
        observation_key="operator_metric",
        operator=operator,
        target=10,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
    )
    observed_at = datetime.now(UTC)
    await service.record_observation(goal_id=goal["id"], value=value, source="manual")

    decision = (await service.evaluate_pending(at=observed_at + timedelta(minutes=1)))[0]

    assert decision["reason"] == ("gap_detected" if is_gap else "target_met")


@async_test
async def test_proactive_cooldown_and_daily_limit_are_persisted(database: Database) -> None:
    service = ProactiveService(database)
    observed_at = datetime.now(UTC)
    goal = await service.create_goal(
        title="Cooldown",
        observation_key="cooldown_metric",
        operator="gte",
        target=10,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
        cooldown_minutes=30,
        max_per_day=5,
    )
    await service.record_observation(goal_id=goal["id"], value=1, source="manual")
    first = (await service.evaluate_pending(at=observed_at + timedelta(minutes=1)))[0]
    await service.record_observation(goal_id=goal["id"], value=1, source="manual")
    second = (await service.evaluate_pending(at=observed_at + timedelta(minutes=10)))[0]

    assert first["action"] == "notify"
    assert second["action"] == "silence"
    assert second["reason"] == "cooldown"

    limited = await service.create_goal(
        title="Daily cap",
        observation_key="daily_cap_metric",
        operator="gte",
        target=10,
        quiet_hours_start="00:00",
        quiet_hours_end="00:00",
        cooldown_minutes=15,
        max_per_day=1,
    )
    await service.record_observation(goal_id=limited["id"], value=1, source="manual")
    first_limited = (await service.evaluate_pending(at=observed_at + timedelta(minutes=1)))[0]
    await service.record_observation(goal_id=limited["id"], value=1, source="manual")
    second_limited = (await service.evaluate_pending(at=observed_at + timedelta(minutes=2)))[0]

    assert first_limited["action"] == "notify"
    assert second_limited["action"] == "silence"
    assert second_limited["reason"] == "daily_limit"

def metric_options(**kwargs):
    return dict(title="Build queue", observation_key="queue", operator="lte", target=5,
                timezone="UTC", quiet_hours_start="00:00", quiet_hours_end="00:00",
                grace_minutes=10, **kwargs)


@pytest.mark.parametrize("mode", ["notify", "suggest", "ask", "create_task"])
@async_test
async def test_due_check_delivers_once_after_restart(database, mode):
    from kore_next.session_work import SessionWork
    from kore_next.util import loads

    sessions = SessionWork(database, database.path.parent)
    service = ProactiveService(database, deliver=sessions.deliver)
    goal = await service.create_goal(**metric_options(intervention=mode, followup="Inspect the oldest build"))
    obs = await service.record_observation(goal_id=goal["id"], value=9, source="build-queue")
    t = datetime.now(UTC)
    first, = await service.evaluate_pending(at=t)
    assert first["outcome"] == "wait"
    assert first["next_check_at"] == (t + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    service = ProactiveService(database, deliver=sessions.deliver)
    assert not await service.evaluate_pending(at=t + timedelta(minutes=9))
    results = await asyncio.gather(*(service.evaluate_pending(at=t + timedelta(minutes=10)) for _ in range(2)))
    decision, = [d for result in results for d in result]
    assert decision["trigger"]["parent_decision_id"] == first["id"]
    assert decision["outcome"] == "act" and decision["intervention"] == mode
    assert decision["observation"] == obs and decision["policy"]["rule"] == goal["rule"]
    delivered, = await database.fetchall("SELECT context_json FROM session_deliveries")
    assert loads(delivered[0], {})["data"]["decision_id"] == decision["id"]
    tasks = await database.fetchall("SELECT data_json FROM tasks")
    if mode in {"ask", "create_task"}:
        task, = [loads(row[0], {}) for row in tasks]
        assert task["id"] == decision["task_id"]
        assert decision["id"] in task["key_facts"][0] and obs["source"] in task["key_facts"][0]
        assert task["status"] == ("pending" if mode == "ask" else "active")
    else:
        assert not tasks


@pytest.mark.parametrize("change", ["recovery", "expiry", "pause", "memory"])
@async_test
async def test_deferred_goal_revalidates_evidence_and_authority(database, change):
    memories = MemoryService(database)
    fact = await memories.create(title="Watch my builds", summary="During the migration", content="I own this queue.")
    checks = dict.fromkeys(("relevance", "source", "applicability", "sensitive_information", "prompt_injection"), True)
    await memories.approve(fact["id"], reviewer="test", checks=checks)
    service = ProactiveService(database)
    goal = await service.create_goal(**metric_options(intervention="create_task", followup="Investigate", memory_id=fact["id"]))
    await service.record_observation(goal_id=goal["id"], value=9, source="queue", valid_for_minutes=1 if change=="expiry" else 60)
    t = datetime.now(UTC)
    original, = await service.evaluate_pending(at=t)
    assert original["memory"]["title"] == fact["title"]
    if change == "recovery":
        await service.record_observation(goal_id=goal["id"], value=3, source="queue")
    if change == "pause":
        await service.set_goal_status(goal["id"], "paused")
        await service.set_goal_status(goal["id"], "active")
    if change == "memory":
        await memories.archive(fact["id"])
    decisions = await service.evaluate_pending(at=t + timedelta(minutes=11))
    if change == "pause":
        assert not decisions
    else:
        assert [d["reason"] for d in decisions] == [{"recovery":"target_met","expiry":"stale_observation","memory":"memory_changed"}[change]]
    assert not (await service.list())["goals"][0].get("pending_check")
    assert not await database.fetchall("SELECT id FROM tasks")


@async_test
async def test_watch_rechecks_with_new_source_evidence(database, monkeypatch):
    from kore_next import proactive

    service = ProactiveService(database)
    rule = dict(condition="above", target="5", url="https://example.org/status", field="depth")
    options = metric_options(watch=rule)
    options["operator"] = "gt"
    goal = await service.create_goal(**options)
    t = datetime.now(UTC)
    def clock(offset):
        instant = t + timedelta(minutes=offset)
        monkeypatch.setattr(proactive, "now", lambda: instant.isoformat().replace("+00:00","Z"))
        return instant

    clock(0)
    await service.record_observation(goal_id=goal["id"], value=9, source=rule["url"])
    first, = await service.evaluate_pending(at=t)
    assert not await service.evaluate_pending(at=clock(10))
    await service.record_observation(goal_id=goal["id"], value=8, source=rule["url"])
    decision, = await service.evaluate_pending(at=clock(11))
    assert decision["outcome"] == "act" and decision["observation"]["value"] == 8
    assert decision["trigger"]["parent_decision_id"] == first["id"]

@async_test
async def test_v12_decisions_survive_recheck_migration(database):
    import sqlite3
    from contextlib import closing

    service = ProactiveService(database)
    options = metric_options()
    options["grace_minutes"] = 0
    goal = await service.create_goal(**options)
    await service.record_observation(goal_id=goal["id"], value=9, source="builds")
    original, = await service.evaluate_pending()
    with closing(sqlite3.connect(database.path)) as connection:
        connection.executescript("""
            CREATE TABLE v12(id TEXT PRIMARY KEY, goal_id TEXT NOT NULL, observation_id TEXT NOT NULL,
                action TEXT NOT NULL, reason TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL,
                UNIQUE(goal_id,observation_id), FOREIGN KEY(goal_id) REFERENCES proactive_goals(id) ON DELETE CASCADE,
                FOREIGN KEY(observation_id) REFERENCES proactive_observations(id) ON DELETE CASCADE);
            INSERT INTO v12 SELECT id,goal_id,observation_id,action,reason,data_json,created_at FROM proactive_decisions;
            DROP TABLE proactive_decisions;
            ALTER TABLE v12 RENAME TO proactive_decisions;
            PRAGMA user_version=12;
        """)
    await database.initialize()
    await database.initialize()
    assert not await service.evaluate_pending()
    assert (await service.list())["decisions"] == [original]
    assert (await database.fetchone("SELECT wake_key FROM proactive_decisions"))[0] == "observation"

@async_test
async def test_quiet_hours_recheck_during_repeated_hour(database, monkeypatch):
    from kore_next import proactive

    t = datetime(2026, 11, 1, 6, 15, tzinfo=UTC)  # Second 01:15 in New York.
    monkeypatch.setattr(proactive, "now", lambda: t.isoformat())
    service = ProactiveService(database)
    goal = await service.create_goal(title="Queue", observation_key="depth", operator="lte", target=1,
        timezone="America/New_York", quiet_hours_start="00:00", quiet_hours_end="01:30")
    await service.record_observation(goal_id=goal["id"], value=5, source="queue")
    decision, = await service.evaluate_pending(at=t)
    assert decision["next_check_at"] == "2026-11-01T06:30:00Z"
    assert not await service.evaluate_pending(at=t)
