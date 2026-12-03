"""公开开发者主页与社媒查询。

[INPUT]: 用户提供的账号或关键词、Host 环境凭据、经核对的官方接口。
[OUTPUT]: 带来源的公开资料、有限条数的社媒结果或明确的读取错误。
[POS]: 仅向固定服务发送凭据；不接收 Cookie，不运行网页脚本。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import os
import re
import json
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from .github_composio import ComposioGithub


# 每个条目固定请求路径和参数；模型不能指定请求主机或传入请求头。
ROUTES = {
    "xiaohongshu": ("app_v2/search_notes keyword", "app_v2/get_image_note_detail note_id", "app_v2/get_note_comments note_id"),
    "douyin": ("POST search/fetch_video_search_v3 query", "web/fetch_one_video_v2 aweme_id", "web/fetch_video_comments aweme_id"),
    "kuaishou": ("app/search_video_v2 keyword","app/fetch_one_video photo_id","web/fetch_one_video_comment photo_id"),
    "bilibili": ("web/fetch_general_search keyword","web/fetch_video_detail aid","web/fetch_video_comments bv_id"),
    "zhihu": ("web/fetch_article_search_v3 keyword","web/fetch_column_article_detail article_id",None),
    "weibo": ("web_v2/fetch_realtime_search query","web_v2/fetch_post_detail id","web_v2/fetch_post_comments id"),
    "wechat_search": ("POST v2/fetch_search keyword",None,None),
    "wechat_mp": (None,"POST v2/fetch_article_detail url",None),
    "wechat_channels": (None,"POST v2/fetch_video_detail object_id","POST v2/fetch_video_comments object_id"),
    "toutiao": (None,"app/get_article_info group_id","app/get_comments group_id"),
    "xigua": ("app/v2/search_video keyword","app/v2/fetch_one_video item_id",None),
    "pipixia": ("app/fetch_search keyword","app/fetch_post_detail cell_id",None),
    "twitter": ("web/fetch_search_timeline keyword","web/fetch_tweet_detail tweet_id","web/fetch_post_comments tweet_id"),
    "tiktok": ("web/fetch_general_search keyword","web/fetch_post_detail itemId","web/fetch_post_comment aweme_id"),
    "instagram": ("v1/fetch_search query","v3/get_user_profile username","v3/get_post_comments code"),
    "reddit": ("app/fetch_dynamic_search query","app/fetch_post_details post_id","app/fetch_post_comments post_id"),
    "linkedin": ("web_v2/search_jobs keywords","web_v2/get_user_profile url","web_v2/get_post_comments urn"),
    "threads": ("web/search_posts query","web/fetch_post_detail post_id","web/fetch_post_comments post_id"),
    "lemon8": ("app/fetch_search query","app/fetch_post_detail item_id",None),
}
ACTIONS = ("search","detail","comments")


class _LinkedData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.reading=False
        self.parts=[]

    def handle_starttag(self,tag,attrs):
        if tag=="script":
            self.reading=dict(attrs).get("type")=="application/ld+json"

    def handle_endtag(self,tag):
        if tag=="script":
            self.reading=False

    def handle_data(self,text):
        if self.reading:
            try:
                self.parts.append(json.loads(text))
            except (ValueError,RecursionError):
                pass


def structured_text(document):
    parser=_LinkedData()
    parser.feed(document)
    queue=parser.parts[:]
    found=[]
    while queue:
        node=queue.pop()
        if isinstance(node,list):
            queue.extend(node)
        elif isinstance(node,dict):
            queue.append(node.get("@graph"))
            for field in ("headline","name","description","articleBody","text"):
                value=node.get(field)
                if isinstance(value,str) and value.strip() and value not in found:
                    found.append(value)
    return "\n".join(found)


def _sample(value, depth=0):
    if depth>=10:
        return None
    if isinstance(value,dict):
        return {k:_sample(v,depth+1) for k,v in list(value.items())[:80] if k.lower() not in
                {"cookie","cookies","authorization","access_token","email","phone"}}
    if isinstance(value,list):
        return [_sample(v,depth+1) for v in value[:5]]
    return value[:1200] if isinstance(value,str) else value


async def social_read(platform, action, value, *, key=None):
    routes=ROUTES.get(platform,())
    route=routes[ACTIONS.index(action)] if routes and action in ACTIONS else None
    if not route:
        raise ValueError("该平台不支持此操作；不要将未支持的查询报告为空结果")
    if not isinstance(value,str) or not 0<len(value.strip())<=512:
        raise ValueError("需要 1–512 字符的关键词或公开内容标识")
    key=key or os.getenv("TIKHUB_API_KEY")
    if not key:
        raise ValueError("未配置 TIKHUB_API_KEY。请在 Host 环境配置，不要把密钥发到聊天。")
    path,param=route.removeprefix("POST ").split()
    args={param:value.strip()}
    if param=="url":
        link=urlsplit(value)
        allowed={"linkedin":{"linkedin.com","www.linkedin.com"},"wechat_mp":{"mp.weixin.qq.com"}}[platform]
        if link.scheme!="https" or link.netloc.lower() not in allowed:
            raise ValueError("需要该平台的公开 HTTPS 原文链接")
    if platform=="bilibili" and action=="search":
        args.update(order="totalrank",page=1,page_size=5)
    if platform=="toutiao" and action=="comments":
        args.update(offset=0)
    source=f"https://api.tikhub.io/api/v1/{platform}/{path}"
    async with httpx.AsyncClient(timeout=20,follow_redirects=False) as client:
        response=await client.request("POST" if route.startswith("POST ") else "GET",source,
            headers={"Authorization":f"Bearer {key}"},**({"json":args} if route.startswith("POST ") else {"params":args}))
    if response.status_code!=200:
        raise ValueError(f"TikHub HTTP {response.status_code}，本次未取得数据；检查权限、余额或限流。")
    body=response.json()
    if body.get("code") not in (None,200,"200") or body.get("data") is None:
        raise ValueError(f"TikHub 未返回数据，业务状态 {body.get('code')}")
    return {"source":source,"platform":platform,"operation":action,"sample":_sample(body["data"])}


async def github_public_profile(login):
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,39}", login):
        raise ValueError("无效 GitHub 用户名")

    # 优先走 Composio 托管 OAuth：无速率限制，凭证不经过本应用
    composio = ComposioGithub()
    if composio.available and await composio.first_account_id():
        result = {}
        for name, path in (
            ("profile", f"/users/{login}"),
            ("repos", f"/users/{login}/repos?sort=updated&per_page=10&type=owner"),
        ):
            try:
                data = await composio.proxy("GET", path)
                result[name] = {"source": f"composio:github{path}", "status": 200,
                                "data": (_profile_fields(data) if name == "profile" else _repos_fields(data))}
            except Exception as exc:
                result[name] = {"source": f"composio:github{path}", "error": str(exc)[:200]}
        return result

    # 回退：匿名或 BUILDDEV_GITHUB_TOKEN 直连 GitHub
    url = f"https://api.github.com/users/{login}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "BuildDev.Bot"}
    if token := os.getenv("BUILDDEV_GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=False) as client:
        result = {}
        for name, source in (("profile", url), ("repos", url + "/repos?sort=updated&per_page=10&type=owner")):
            r = await client.get(source)
            if r.status_code != 200:
                result[name] = {"source": source, "status": r.status_code,
                                "rate_limit_remaining": r.headers.get("x-ratelimit-remaining"),
                                "rate_limit_reset": r.headers.get("x-ratelimit-reset"), "unavailable": True}
                continue
            data = r.json()
            result[name] = {"source": source, "status": 200,
                            "data": (_profile_fields(data) if name == "profile" else _repos_fields(data))}
    return result


def _profile_fields(data):
    return {k: data.get(k) for k in ("login", "html_url", "name", "bio", "blog", "company",
                                     "public_repos", "followers", "following", "avatar_url")}


def _repos_fields(data):
    return [{k: repo.get(k) for k in ("name", "html_url", "description", "language",
                                       "topics", "updated_at", "stargazers_count", "fork")}
            for repo in data if isinstance(repo, dict) and repo.get("private") is False]
