"""Read one authorized public source per monitor, without a model call on unchanged polls."""
import hashlib
import html
import json
import math
import re
import time
from datetime import datetime,timedelta
from urllib.parse import urlsplit

import httpx

from .util import dumps,loads,now,uid


def config(args):
    url=str(args.get("url") or "").strip()
    parts=urlsplit(url)
    if len(url)>1000 or parts.scheme!="https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("需要公开 HTTPS 来源地址")
    kind=args.get("condition")
    if kind not in {"below","above","contains","changed"}:
        raise ValueError("监控条件无效")
    field=str(args.get("field") or "").strip()
    if len(field)>150 or (field and not re.fullmatch(r"[\w.-]+", field)):
        raise ValueError("请提供 JSON 字段路径")
    target=str(args.get("target","")).strip()
    if kind in {"below","above"} and (not field or not math.isfinite(float(target))):
        raise ValueError("数值监控需要 JSON 字段和阈值")
    if kind=="contains" and not 1<=len(target)<=200:
        raise ValueError("请输入要监控的文字")
    return dict(url=url,condition=kind,field=field,target=target)


def sample(rule,body,previous):
    if rule["field"]:
        value=json.loads(body)
        for part in rule["field"].split("."):
            value=value[int(part)] if isinstance(value,list) else value[part]
        if value is None or isinstance(value,(list,dict)):
            raise ValueError("字段没有可比较的值")
        value=str(value)
    else:
        clean=re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "",body,flags=re.S|re.I)
        value=" ".join(html.unescape(re.sub(r"<[^>]+>", " ",clean)).split())
    if not value: raise ValueError("来源没有可读内容")
    fingerprint=hashlib.sha256(value.encode()).hexdigest()
    if rule["condition"] in ("below","above"):
        number=float(value)
        if not math.isfinite(number): raise ValueError("无效数值")
    elif rule["condition"]=="contains":
        number=int(rule["target"].casefold() in value.casefold())
    else:
        number=int(bool(previous) and fingerprint!=previous)
    return number,fingerprint


async def poll(db, validate):
    row=await db.fetchone("""SELECT id,data_json FROM proactive_goals WHERE status='active'
        AND json_type(data_json,'$.watch')='object' AND coalesce(json_extract(data_json,'$.poll_at'),0)<=?
        ORDER BY coalesce(json_extract(data_json,'$.poll_at'),0) LIMIT 1""",(time.time(),))
    if not row:return
    goal=loads(row["data_json"],{})
    rule=goal["watch"]
    try:
        await validate(rule["url"])
        async with httpx.AsyncClient(timeout=12,follow_redirects=False,trust_env=False) as client:
            async with client.stream("GET",rule["url"]) as response:
                response.raise_for_status()
                raw=bytearray()
                async for chunk in response.aiter_bytes():
                    if len(raw)+len(chunk)>1024**2: raise ValueError("来源超过 1 MB")
                    raw.extend(chunk)
                value,fingerprint=sample(rule,raw.decode(response.encoding or "utf-8"),goal.get("acknowledged",goal.get("fingerprint")))
    except (httpx.HTTPError,OSError,KeyError,IndexError,ValueError,TypeError) as exc:
        await db.execute("UPDATE proactive_goals SET data_json=json_set(data_json,'$.poll_at',?,'$.poll_error',?) WHERE id=?",
                         (time.time()+600,str(exc)[:200],row["id"]))
        return
    stamp=now()
    until=(datetime.fromisoformat(stamp)+timedelta(minutes=12)).isoformat().replace("+00:00","Z")
    obs=dict(id=uid(),goal_id=row["id"],key=goal["observation_key"],value=value,source=rule["url"],observed_at=stamp,valid_until=until,fingerprint=fingerprint)
    async with db.connect() as conn:
        await conn.execute("BEGIN IMMEDIATE")
        updated=await conn.execute("""UPDATE proactive_goals SET data_json=json_set(data_json,'$.poll_at',?,'$.poll_error','', '$.fingerprint',?,'$.acknowledged',coalesce(json_extract(data_json,'$.acknowledged'),?))
            WHERE id=? AND status='active' AND coalesce(json_extract(data_json,'$.poll_at'),0)<=?""",(time.time()+300,fingerprint,fingerprint,row["id"],time.time()))
        if updated.rowcount:
            await conn.execute("INSERT INTO proactive_observations VALUES(?,?,?,?,?)",(obs["id"],row["id"],dumps(obs),stamp,until))
        await conn.commit()
