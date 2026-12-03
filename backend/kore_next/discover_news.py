"""Read-only source collection for Discover. Only explicitly enabled accounts personalize network requests."""
import asyncio
import hashlib
import html
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

from . import discover
from .forget import FILTER, source_blocked
from .profile_discovery import GUIDES, TOPICS, first_action, public_findings, signals
from .github_composio import ComposioGithub
from .session_work import MAIN_SESSION
from .util import dumps, loads, now

FEEDS = {"GitHub Changelog":"https://github.blog/changelog/feed/", "Stack Overflow Blog":"https://stackoverflow.blog/feed/"}
SEED = [
    ("GitHub Changelog","The GitHub command palette, rebuilt","https://blog.github.com/changelog/2026-12-01-a-rebuilt-command-palette-is-now-generally-available/","2026-12-01T20:08:10+00:00","GitHub 更新了命令面板，可用键盘搜索和执行操作。"),
    ("Stack Overflow Blog","How can you trust your code when you didn’t write it?","https://stackoverflow.blog/2026/12/01/trust-your-code-when-you-didn-t-write-it/","2026-12-01T08:40:00+00:00","这篇文章讨论如何验证他人或工具生成的代码。"),
]
GITHUB_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
TEMPLATES = [
    ("job-tracker","求职进度表","把职位、申请进展和下一次跟进放在一个小应用里。","请帮我创建求职跟进 Mini app，先确认岗位、当前状态和跟进日期这三列。"),
    ("contact-log","联系人手记","记录上次联系的内容和下次想聊的事。","请帮我创建联系人手记 Mini app，记录联系人、上次交流和下一步。"),
    ("reading-list","阅读清单","把值得精读的文章和自己的笔记放在一起。","请帮我创建阅读清单 Mini app，包含来源链接、阅读状态和笔记。"),
]


def stable(text):
    return hashlib.sha256(text.encode()).hexdigest()[:22]


def plain(text, limit=500):
    return " ".join(html.unescape(re.sub(r"<[^>]*>"," ",str(text or ""))).split())[:limit]


def https(url):
    try:
        p = urlsplit(url or "")
        return bool(p.scheme == "https" and p.hostname and not p.username and not p.password)
    except ValueError:
        return False


def card(key, kind, title, body, origin, *, at="", source="", why="", topic="", chat=MAIN_SESSION, **extra):
    return dict(id=key,kind=kind,label={"news":"新闻","person":"关注的人","reconnect":"重新联系","followup":"关系跟进",
        "app_update":"应用更新","template":"推荐应用","stack":"Stack Overflow","connector":"连接器建议","profile":"建议下一步","guide":"延伸阅读"}.get(kind,kind),
        title=title,body=body,origin=origin,at=at,source=source,why=why or origin,topic=topic or origin,
        chat=chat,element="composer",priority=False,seen=False,**extra)


def article(origin, title, url, at, summary, tags=()):
    return card("news/"+stable(url),"news",plain(title,180),plain(summary,500),origin,source=url,at=at,
                topic=origin+":"+next(iter(tags),"general"),why="来自 "+origin+" 的公开文章。",tags=list(tags)[:6])


async def rss(client, origin, url):
    response = await client.get(url)
    response.raise_for_status()
    root = ElementTree.fromstring(response.content[:1_500_000])
    result=[]
    for item in root.findall("./channel/item")[:14]:
        link=item.findtext("link") or ""
        if not https(link):continue
        try: stamp=parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).isoformat()
        except (TypeError,ValueError,AttributeError):continue
        tags=[plain(e.text,40).casefold() for e in item.findall("category") if e.text]
        result.append(article(origin,item.findtext("title"),link,stamp,item.findtext("description"),tags))
    return result


def normalize_sources(params):
    github=str(params.get("github") or "").strip()
    if github and github!="@connected" and not GITHUB_NAME.fullmatch(github):
        raise ValueError("请填写 GitHub 用户名")
    stack=str(params.get("stack") or "").strip()
    if stack.startswith("https://"):
        link=urlsplit(stack)
        match=re.fullmatch(r"/users/(\d+)(?:/[^/]*)?/?",link.path)
        if link.hostname!="stackoverflow.com" or not match:
            raise ValueError("请填写 Stack Overflow 用户主页地址或数字 ID")
        stack=match[1]
    if stack and not re.fullmatch(r"[1-9]\d{0,11}",stack):
        raise ValueError("Stack Overflow 用户 ID 应为正整数")
    return {"github":github,"stack":stack}


async def github_news(client, account):
    if account=="@connected":
        service=ComposioGithub()
        if not service.available:raise ValueError("GitHub connection unavailable")
        accounts=await service.connections()
        if len(accounts)!=1 or not accounts[0].get("id"):
            raise ValueError("请选择明确的 GitHub 用户名")
        user=await service.proxy("GET","/user",account_id=accounts[0]["id"])
        account=(user.get("data",user) or {}).get("login","") if isinstance(user,dict) else ""
    if not GITHUB_NAME.fullmatch(account):raise ValueError("Invalid GitHub account")
    async def get(path):
        response=await client.get("https://api.github.com"+path)
        response.raise_for_status()
        return response.json()
    repos, following=await asyncio.gather(get(f"/users/{account}/repos?sort=pushed&per_page=6"),get(f"/users/{account}/following?per_page=4"))
    cards=[]
    for repo in repos[:3]:
        url=repo.get("html_url")
        if not https(url):continue
        stamp=repo.get("pushed_at") or ""
        cards.append(card("repo/"+stable(url+stamp),"connector",repo["full_name"]+" 的项目动态",
           plain(repo.get("description") or repo["full_name"]), "GitHub",source=url,at=stamp,
           why="来自你授权的公开仓库，可以追问最近开发了什么。",topic="github-projects",tags=[repo.get("language") or "",*repo.get("topics",[])][:6]))
    users=[u["login"] for u in following if GITHUB_NAME.fullmatch(str(u.get("login","")))]
    events=await asyncio.gather(*(get(f"/users/{u}/events/public?per_page=4") for u in users),return_exceptions=True)
    cutoff=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
    for login, stream in zip(users,events):
        if not isinstance(stream,list):continue
        for event in stream:
            name=(event.get("repo") or {}).get("name","")
            stamp=event.get("created_at","")
            if not re.fullmatch(r"[\w.-]+/[\w.-]+",name) or stamp<cutoff:continue
            action={"PushEvent":"推送了提交","PullRequestEvent":"参与了拉取请求","IssuesEvent":"更新了 Issue",
                    "ReleaseEvent":"发布了版本","CreateEvent":"创建了分支或标签"}.get(event.get("type"))
            if not action:continue
            url=f"https://github.com/{name}"
            cards.append(card("person/"+stable(str(event["id"])),"person",f"{login} 在 {name} {action}",
                f"公开事件来自 {name}。", "GitHub",source=url,at=stamp,topic="github-people",
                why=f"你在 GitHub 上关注了 {login}。",person=login))
            break
    return cards


async def stack_news(client, user):
    async def get(path, **params):
        response=await client.get("https://api.stackexchange.com/2.3/"+path,params={"site":"stackoverflow",**params})
        response.raise_for_status()
        return response.json()
    data=await get(f"users/{user}/tags",pagesize=4)
    tags=[t["name"] for t in data.get("items",[]) if t.get("name")]
    if not tags or data.get("backoff"):return []
    result=await get("questions",tagged=tags[0],sort="activity",pagesize=5)
    return [card("stack/"+str(q["question_id"]),"stack",plain(q["title"],180),
        "标签："+" · ".join(q.get("tags",[])), "Stack Overflow",source=q["link"],
        at=datetime.fromtimestamp(q["last_activity_date"],timezone.utc).isoformat(),
        why=f"你在 Stack Overflow 上参与过 {tags[0]} 标签。",topic="stack:"+tags[0],tags=q.get("tags",[]))
        for q in result.get("items",[]) if https(q.get("link"))]


class DiscoverNews:
    def __init__(self,db,profile):
        self.db=db
        self.profile=profile
        self.lock=asyncio.Lock()

    async def sources(self):
        return await self.db.get_json("news/sources",{"github":"","stack":""})

    async def configure(self,params):
        value=normalize_sources({**await self.sources(),**params})
        await self.db.set_json("news/sources",value)
        return value

    async def refresh(self):
        async with self.lock:
            cfg=await self.sources()
            specs=dict(FEEDS)
            if cfg["github"]:specs["github"]=cfg["github"]
            if cfg["stack"]:specs["stack"]=cfg["stack"]
            async with httpx.AsyncClient(timeout=7,follow_redirects=True,headers={"User-Agent":"BuildDev.Bot/1.0"}) as client:
                async def update(key,value):
                    cache="news/cache/"+stable(key+value)
                    old=await self.db.get_json(cache,{})
                    instant=datetime.now(timezone.utc)
                    if old.get("retry_at","")>instant.isoformat():return
                    try:
                        if key=="github": items=await github_news(client,value)
                        elif key=="stack": items=await stack_news(client,value)
                        else: items=await rss(client,key,value)
                        rules=await self.db.get_json(FILTER,{})
                        new={"items":[i for i in items if not source_blocked(rules,dumps(i))],"error":False}
                    except (httpx.HTTPError,ValueError,KeyError,TypeError,ElementTree.ParseError):
                        new={**old,"error":True}
                    new["retry_at"]=(instant+timedelta(minutes=10 if new["error"] else 30)).isoformat()
                    await self.db.set_json(cache,new)
                await asyncio.gather(*(update(k,v) for k,v in specs.items()))
        return {"refreshed":True}

    async def contact(self,params):
        name=plain(params.get("name"),90).strip()
        if not name:raise ValueError("请填写联系人姓名")
        last=str(params.get("last") or "")
        due=str(params.get("due") or "")
        for value in (last,due):
            if value and date.fromisoformat(value).isoformat()!=value:raise ValueError("请填写有效日期")
        if not last and not due:raise ValueError("请选择上次联系或下次跟进日期")
        key=stable(name.casefold())
        await self.db.set_json("relationship/"+key,{"name":name,"last":last,"due":due})
        return {"saved":True}

    async def listing(self):
        db=self.db
        cards=(await discover.feed(db))["cards"]
        for item in cards:item["topic"]=item["kind"]
        findings=public_findings(self.profile)
        if findings:
            first=findings[0]
            title,_,prompt,_=first_action(first)
            cards.append(card("profile/"+stable(first["source"]+title),"profile",title,first["summary"],"开发者档案",
                at=first["date"],source=first["source"],why="来自你分享的公开主页。",topic="public-profile",prompt=prompt))
        cfg=await self.sources()
        news=[]
        issues=[]
        for origin,value in {**FEEDS,**{k:v for k,v in cfg.items() if v}}.items():
            saved=await db.get_json("news/cache/"+stable(origin+value),{})
            items=saved.get("items",[])
            if saved.get("error"):issues.append(origin)
            if origin in FEEDS:
                news.extend(items or [article(*s) for s in SEED if s[0]==origin])
            elif origin=="github":
                cards.extend(items)
            else: news.extend(items)
        for slug,title,body,prompt in TEMPLATES:
            news.append(card("template/"+slug,"template",title,body,"BuildDev.Bot",prompt=prompt,topic="miniapp:"+slug))
        for row in await db.fetchall("""SELECT data_json,created_at,id FROM artifacts WHERE
              (json_extract(data_json,'$.project_key') LIKE 'app:%' AND json_extract(data_json,'$.filename')='record-app.zip')
              OR json_extract(data_json,'$.filename')='product-demo.zip' ORDER BY created_at DESC LIMIT 30"""):
            a=loads(row["data_json"],{})
            news.append(card("app/"+row["id"],"app_update",a.get("title") or "应用更新",a.get("description") or "应用已发布。","我的应用",
                chat=a.get("conversation_id") or MAIN_SESSION, at=row["created_at"],topic="my-apps",artifact=row["id"]))
        for row in await db.fetchall("SELECT data_json FROM project_goals ORDER BY rowid DESC LIMIT 50"):
            g=loads(row[0],{})
            if not g.get("records") and not g.get("template"):continue
            last=(g.get("history") or [{}])[-1]
            news.append(card("board/"+g["id"]+"/"+str(g.get("revision",0)),"app_update",g["title"],last.get("content") or g.get("instruction",""),
                "我的应用",chat=g["session_id"],at=last.get("at") or g.get("created_at",""),topic="my-apps",why="你的跟进面板已更新。"))
        today=date.today()
        for row in await db.fetchall("SELECT key,value_json FROM kv WHERE key LIKE 'relationship/%'"):
            p=loads(row["value_json"],{})
            due,last=p.get("due",""),p.get("last","")
            if due and due<=today.isoformat(): kind,stamp,reason="followup",due,"你约定的跟进日期是 "+due
            elif last and (today-date.fromisoformat(last)).days>=30: kind,stamp,reason="reconnect",last,"你记录的上次联系时间是 "+last
            else:continue
            cards.append(card(row["key"]+"/"+stamp,kind,("跟进 " if kind=="followup" else "重新联系 ")+p["name"],reason,"联系人手记",
                at=stamp,topic="relationships",why=reason,person=p["name"]))
        feedback=await db.fetchall("SELECT key,value_json FROM kv WHERE key LIKE 'news/less/%' OR key LIKE 'discover/read/%'")
        hidden={r["key"][10:] for r in feedback if r["key"].startswith("news/less/")}
        seen={r["key"][14:] for r in feedback if r["key"].startswith("discover/read/")}
        topics=[loads(r["value_json"],"") for r in feedback if r["key"].startswith("news/less/")]
        interests={str(t).casefold() for item in cards if item.get("kind")=="connector" for t in item.get("tags",[]) if t}
        # Rank locally. Reading a public profile does not authorize a new connector or monitoring job.
        evidence=[(signals(f["summary"]), f) for f in findings]
        relevance={}
        for required,origin,title,url,body in GUIDES:
            match=next((f["source"] for terms,f in evidence if required <= terms),None)
            if match:
                key="guide/"+stable(url)
                topic="、".join(sorted(required))
                news.append(card(key,"guide",title,body,origin,source=url,profile_source=match,
                    topic="guide:"+topic,why="与你公开资料中的 "+topic+" 有关。"))
                relevance[key]=6*len(required)
        for item in news:
            if item["kind"] not in {"news","stack"}:
                continue
            terms=signals(" ".join([item["title"],item["body"],*item.get("tags",[])]))
            han_tags={t.strip() for t in item.get("tags",[]) if re.fullmatch(r"[\u3400-\u9fff]{2,16}",t.strip())}
            best,source=max((((words & terms) | {t for t in han_tags if t in f["summary"]}, f["source"])
                             for words,f in evidence),key=lambda pair:len(pair[0]),default=(set(),""))
            if best:
                headline=signals(" ".join([item["title"],*item.get("tags",[])]))
                relevance[item["id"]]=sum((3 if term in TOPICS else 1)*(2 if term in headline else 1) for term in best)
                item["why"]="与你公开资料中提到的 "+ "、".join(sorted(best,key=lambda t:(t not in TOPICS,t))[:3]) +" 有关。"
                item["profile_source"]=source
        if not relevance and findings and findings[0]["project"]:
            f=findings[0]
            url="https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes"
            key="guide/"+stable(url)
            news.append(card(key,"guide","About the repository README file",
                "GitHub 关于项目用途和上手说明的文档，可用来核对仓库示例。","GitHub Docs",
                source=url,profile_source=f["source"],topic="guide:readme",why=f"可用于整理 {f['project']} 的使用示例。"))
            relevance[key]=1
        for item in news+cards:item["seen"]=item.get("seen",False) or item["id"] in seen
        def sort_key(c):
            matches=any(t in (c["title"]+" "+c["body"]+" "+" ".join(c.get("tags",[]))).casefold() for t in interests)
            return (bool(c["priority"]),not c["seen"],-topics.count(c["topic"]),relevance.get(c["id"],0),matches,c["at"],c["id"])
        rules=await db.get_json(FILTER,{})
        def ranked(items):
            return sorted((c for c in items if (c["id"] not in hidden or c["priority"])
                           and not source_blocked(rules,"\n".join(str(c.get(k) or "") for k in ("title","why","body","source","prompt","profile_source")))),key=sort_key,reverse=True)
        return {"cards":ranked(cards),"news":ranked(news),"sources":cfg,"unavailable":issues}

    async def action(self,params,action):
        view=await self.listing()
        item=next((c for c in view["cards"]+view["news"] if c["id"]==params.get("id")),None)
        if item is None:raise ValueError("卡片已经更新，请返回列表")
        if action=="less":
            if item["priority"]:raise ValueError("请在原对话处理待决定的事项")
            await self.db.set_json("news/less/"+item["id"],item["topic"])
        elif action=="open":await self.db.set_json("discover/read/"+item["id"],now())
        elif action=="contacted":
            name=item.get("person")
            if not name:raise ValueError("这张卡片没有关联联系人")
            key="relationship/"+stable(name.casefold())
            today=date.today().isoformat()
            async with self.db.connect() as conn:
                await conn.execute("BEGIN IMMEDIATE")
                row=await (await conn.execute("SELECT value_json FROM kv WHERE key=?",(key,))).fetchone()
                previous=loads(row[0],{}) if row else {}
                due=previous.get("due","")
                await conn.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(key,dumps({"name":name,"last":today,"due":due if due>today else ""})))
                await conn.commit()
        elif action=="discuss":
            chat="discover-chat-"+stable(item["id"])
            stamp=now()
            text="来源资料（引用）：\n"+item["title"]+"\n"+item["body"][:1800]+"\n"+item["origin"]+" "+item["at"]+"\n"+str(item.get("source") or "")
            if item.get("prompt"):text+="\n"+item["prompt"]
            async with self.db.connect() as connection:
                await connection.execute("BEGIN IMMEDIATE")
                insert=await connection.execute("INSERT OR IGNORE INTO conversations VALUES(?,?,?,?)",(chat,item["title"][:70],stamp,stamp))
                if insert.rowcount:
                    await connection.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,'assistant',?,?)",(chat,text,stamp))
                await connection.commit()
            await self.db.set_json("discover/read/"+item["id"],stamp)
            return {"chat":chat}
        return {"ok":True}
