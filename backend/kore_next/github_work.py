"""单条 GitHub Issue 或 PR 的阻塞跟进。

[INPUT]: 授权的仓库编号、GitHub REST、用户对当前卡片的反馈。
[OUTPUT]: 带原始链接的建议、审批后的评论回执。
[POS]: 每段连续阻塞只投递一次。解除或停止关注使旧卡失效。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import os
import re
import time

import httpx

from .session_work import MAIN_SESSION
from .util import uid


class GithubWork:
    def __init__(self, db, sessions):
        self.db, self.sessions = db, sessions

    async def request(self, method, repo, number, body=None):
        token = os.getenv("BUILDDEV_GITHUB_TOKEN")
        if body and not token:
            raise ValueError("评论需要 BUILDDEV_GITHUB_TOKEN；请勿在对话中发送令牌")
        headers = {"Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        url = f"https://api.github.com/repos/{repo}/issues/{number}" + ("/comments" if body else "")
        async with httpx.AsyncClient(timeout=12, headers=headers) as client:
            response = await client.request(method, url, json={"body": body} if body else None)
            response.raise_for_status()
            return response.json()

    @staticmethod
    def target(args):
        repo = str(args.get("repo", "")).lower()
        number = args.get("number")
        if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9._-]+", repo) or repo.split("/")[1] in (".","..") or type(number) != int or number < 1:
            raise ValueError("需要 owner/repo 和正整数 Issue 或 PR 编号")
        return repo, number

    async def watch(self, args):
        repo, n = self.target(args)
        issue = await self.request("GET", repo, n)
        await self.db.execute("INSERT OR IGNORE INTO github_watch(id,repo,number) VALUES(?,?,?)", (uid(), repo, n))
        row = await self.db.fetchone("SELECT * FROM github_watch WHERE repo=? AND number=?", (repo,n))
        await self.observe(row, issue)
        return {"watch_id":row["id"],"source":f"https://github.com/{repo}/issues/{n}","state":issue["state"]}

    async def comment(self, args):
        repo, n = self.target(args)
        body = args.get("body")
        if not isinstance(body, str) or not 0 < len(body.strip()) <= 5000:
            raise ValueError("评论正文须为 1–5000 字符")
        reply = await self.request("POST",repo,n,body)
        return {"comment_url":reply["html_url"],"id":reply["id"]}

    @staticmethod
    async def retire(db, card):
        await db.execute("""UPDATE session_deliveries
            SET context_json=json_set(context_json,'$.data.expired',json('true')) WHERE id=?""", (card,))

    async def unwatch(self, repo, number):
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            row = await (await db.execute("SELECT card FROM github_watch WHERE repo=? AND number=?", (repo,number))).fetchone()
            if row:
                await self.retire(db,row["card"])
                await db.execute("DELETE FROM github_watch WHERE repo=? AND number=?", (repo,number))
            await db.commit()

    async def observe(self, row, issue):
        stamp = time.time()
        labels = [l["name"] for l in issue["labels"] if l["name"].casefold() in {"blocked","blocker","阻塞","status: blocked"}]
        rev = issue["updated_at"]
        async with self.db.connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cur = await (await db.execute("SELECT * FROM github_watch WHERE id=?", (row["id"],))).fetchone()
            if not cur:
                return False
            await db.execute("UPDATE github_watch SET next_poll=?,error='' WHERE id=?", (stamp+900,row["id"]))
            if not labels or issue["state"] != "open":
                if cur["card"]:
                    await self.retire(db,cur["card"])
                    await db.execute("""UPDATE github_watch SET card='',revision='',until=0,
                        feedback=CASE WHEN feedback='irrelevant' THEN feedback ELSE '' END WHERE id=?""",(row["id"],))
                await db.commit()
                return bool(cur["card"])
            show = cur["feedback"]!="irrelevant" and (not cur["card"] or cur["feedback"]=="later" and cur["until"]<=stamp)
            if show:
                if cur["card"]:
                    await self.retire(db,cur["card"])
                card = uid()
                url = f"https://github.com/{row['repo']}/issues/{row['number']}"
                text = f"项目跟进：{row['repo']} #{row['number']} 标记为 {labels[0]}。\n依据：{url}，更新时间 {rev}。\n建议：向负责人确认解除阻塞所需的决定和时间。"
                await self.sessions.deliver(db,key=card,session_id=MAIN_SESSION,content=text,display_message=text,
                    message_context={"kind":"github_advice","version":1,"data":{"card":card,"source":url}})
                await db.execute("UPDATE github_watch SET revision=?,card=?,feedback='',until=0 WHERE id=?", (rev,card,row["id"]))
            await db.commit()
            return bool(show)

    async def poll(self):
        row = await self.db.fetchone("SELECT * FROM github_watch WHERE next_poll<=? AND feedback!='irrelevant' ORDER BY next_poll LIMIT 1",(time.time(),))
        if not row:
            return False
        try:
            return await self.observe(row, await self.request("GET",row["repo"],row["number"]))
        except httpx.HTTPError as exc:
            await self.db.execute("UPDATE github_watch SET next_poll=?,error=? WHERE id=?",(time.time()+1800,str(exc)[:360],row["id"]))
            return False

    async def feedback(self, params):
        action, card = params.get("action"), params.get("card")
        if action not in ("accept","later","irrelevant") or not card:
            raise ValueError("无效反馈")
        async with self.db.connect() as db:
            update = await db.execute("UPDATE github_watch SET feedback=?,until=? WHERE card=? AND feedback=''",
                                      (action,time.time()+86400 if action=="later" else 0,card))
            if not update.rowcount:
                raise ValueError("建议已更新或已反馈")
            await db.execute("UPDATE session_deliveries SET context_json=json_set(context_json,'$.data.feedback',?) WHERE id=?", (action,card))
            await db.commit()
        return {"feedback":action}
