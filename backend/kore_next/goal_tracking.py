"""Plans and weekly check-ins share the goal transaction and the existing durable scheduler."""
from datetime import datetime, timedelta
from .util import dumps, now


async def configure(db, goal, args, stamp):
    brief=args.get("handoff")
    if brief is not None:
        fields=("inputs","scope","exclusions","deliverable","acceptance")
        if not isinstance(brief,dict) or any(not isinstance(brief.get(k),str) or not 1<=len(brief[k].strip())<=1200 for k in fields):
            raise ValueError("交接单需要输入、工作范围、排除项、交付内容和验收方式")
        goal["handoff"]={k:brief[k].strip() for k in fields}
    stages = args.get("stages", [])
    if not isinstance(stages,list) or len(stages)>32:
        raise ValueError("最多 32 个阶段")
    goal["stages"] = []
    for stage in stages:
        title = str(stage.get("title") or "").strip()
        if not 1 <= len(title) <= 200:
            raise ValueError("需要阶段名称")
        due = datetime.strptime(stage["due"], "%Y-%m-%d").date().isoformat()
        goal["stages"].append({"title":title, "due":due, "done":False})
    days = args.get("cadence_days")
    if days is None:
        return
    if type(days) != int or not 1<=days<=90:
        raise ValueError("进展汇报周期为 1–90 天")
    next_at = (datetime.fromisoformat(stamp)+timedelta(days=days)).isoformat().replace("+00:00","Z")
    aid = goal["id"]
    goal.update(automation_id=aid, cadence_days=days)
    job = dict(id=aid, routine="goal-review", title=goal["title"]+" · 进展报告",
               prompt="到约定的复盘时间了。核对目标、各阶段和上次进展，完成本期能推进的一步，更新看板和证据，给我简短的计划对比、成果和需要我决定的事。",
               conversation_id=goal["session_id"], status="active", schedule={"kind":"interval","interval_seconds":days*86400,"timezone":"UTC"},
               misfire_policy="run_once", next_run_at=next_at, last_run_at=None,last_run_id=None,created_at=stamp,updated_at=stamp)
    await db.execute("INSERT INTO automations VALUES(?,?,?,?,?)",(aid,dumps(job),"active",next_at,stamp))


def update_board(goal, args):
    if "completed_stage" in args:
        n = args["completed_stage"]
        if type(n)!=int or not 1<=n<=len(goal.get("stages",[])):
            raise ValueError("阶段编号无效")
        goal["stages"][n-1]["done"]=True
    row=args.get("record")
    if row is None:
        return
    if not isinstance(row,dict):
        raise ValueError("看板记录无效")
    values={k:str(row.get(k) or "").strip() for k in ("key","title","status","action","instruction")}
    if not values["key"] or not values["title"] or max(map(len,values.values()))>500 or len(values["key"])>80:
        raise ValueError("看板记录需要稳定标识和标题")
    records=goal.setdefault("records",{})
    if values["key"] not in records and len(records)>=200:
        raise ValueError("看板已有 200 条记录")
    previous=records.get(values["key"],{})
    if previous.get("submitted") and values["instruction"]==previous.get("instruction"):
        values["submitted"]=previous["submitted"]
    records[values["key"]]=values


async def cancel_schedule(db, goal):
    if goal.get("automation_id"):
        await db.execute("""UPDATE automations SET status='cancelled',next_run_at=NULL,updated_at=?,
            data_json=json_set(data_json,'$.status','cancelled','$.next_run_at',NULL,'$.updated_at',?)
            WHERE id=?""",(now(),now(),goal["automation_id"]))
