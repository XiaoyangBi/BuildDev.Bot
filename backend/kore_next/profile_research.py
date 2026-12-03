"""Read public onboarding sources and extract attributed profile facts."""
import re
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from .network_policy import validate_public_url
from .public_research import github_public_profile
from .wiki import scan_knowledge

_ACCESS_GATE = re.compile(
    r"^(?:just a moment|checking your browser|verify (?:you are|you're) human|"
    r"(?:log|sign) in (?:to|or)|请先登录|登录(?:后|以)(?:查看|继续)|验证您是人类)", re.I)


def github_login(url):
    parsed = urlsplit(url)
    match = re.fullmatch(r"/([A-Za-z0-9-]{1,39})/?", parsed.path)
    return match[1] if match and parsed.hostname in {"github.com", "www.github.com"} else None


def excerpt(value, limit=300):
    text = " ".join(str(value or "").split())
    return text[:limit] if text and not any(scan_knowledge(text).values()) else ""


class PublicPage(HTMLParser):
    def __init__(self, login=None):
        super().__init__()
        self.login = login
        self.description = ""
        self.blocks = []
        self.repos = []
        self.repo_descriptions = {}
        self.repo_description = False
        self.collect = None
        self.words = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in {"script", "style", "noscript", "nav", "footer"}:
            self.ignored += 1
        if self.ignored:
            return
        if tag == "meta" and (data.get("name") or data.get("property")) in {"description", "og:description"}:
            self.description = self.description or excerpt(data.get("content"))
        if tag in {"h1", "h2", "h3", "p"}:
            self.collect, self.words = tag, []
            self.repo_description = self.login and tag == "p" and data.get("itemprop") == "description"
        if tag == "a" and self.login:
            path = data.get("href") or ""
            match = re.fullmatch("/" + re.escape(self.login) + r"/([\w.-]+)", path, flags=re.I)
            if match and match[1] not in self.repos:
                self.repos.append(match[1])

    def handle_data(self, data):
        if self.collect and not self.ignored:
            self.words.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "nav", "footer"}:
            self.ignored = max(0, self.ignored - 1)
        if self.collect == tag:
            text = excerpt(" ".join(self.words))
            if text:
                self.blocks.append((tag, text))
                if self.repo_description and self.repos:
                    self.repo_descriptions[self.repos[-1]] = text
            self.collect = None


async def public_page(url, login=None):
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent":"BuildDev.Bot"}) as client:
        for _ in range(6):
            await validate_public_url(url)
            async with client.stream("GET", url) as response:
                if response.is_redirect and response.headers.get("location"):
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                if re.match(r"^/(?:login|signin|accounts/login|i/flow/login|authwall)(?:/|$)", urlsplit(url).path, re.I):
                    raise ValueError("该主页要求登录，未取得公开资料")
                if "html" not in response.headers.get("content-type", ""):
                    raise ValueError("需要公开 HTML 主页")
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) >= 1_000_000:
                        break
                page = PublicPage(login)
                page.feed(raw.decode(response.encoding or "utf-8", errors="replace"))
                return page
    raise ValueError("主页重定向次数过多")


async def read_profile_source(url):
    login = github_login(url)
    if login:
        try:
            result = await github_public_profile(login)
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            result = {}
        person = result.get("profile", {}).get("data") or {}
        repos = result.get("repos", {}).get("data") or []
        originals = [repo for repo in repos if not repo.get("fork")]
        names = [excerpt(repo["name"], 90) for repo in originals if repo.get("name")]
        descriptions = {repo["name"]:excerpt(repo.get("description"), 120) for repo in originals if repo.get("name")}
        languages = Counter(repo["language"] for repo in originals if repo.get("language"))
        info = [excerpt(person.get("name"), 80), excerpt(person.get("bio"))]
        if not names:
            try:
                page = await public_page(f"https://github.com/{login}?tab=repositories", login)
                names = page.repos
                descriptions = page.repo_descriptions
            except (httpx.HTTPError, ValueError, OSError):
                if not any(info):
                    raise
        if names:
            info.append("公开仓库包括 " + "、".join(names[:5]))
            for name in names[:5]:
                if description := descriptions.get(name):
                    info.append(f"{name} 的仓库说明：{description[:120]}")
                    break
        if languages:
            info.append("所读仓库使用 " + "、".join(lang for lang, _ in languages.most_common(3)))
        pieces = [s for s in info if s]
        if pieces:
            return "GitHub 公开资料：" + "。".join(pieces)
    else:
        page = await public_page(url)
        parts = [page.description] if page.description and not _ACCESS_GATE.search(page.description) else []
        for tag, value in page.blocks:
            if tag == "p" and len(value) >= 25 and not _ACCESS_GATE.search(value) and not any(value in p or p in value for p in parts):
                parts.append(value)
                if len(parts) >= 2:
                    break
        if parts:
            return "公开主页自述：" + " ".join(parts)[:480]
    raise ValueError("未取得足以建档的公开内容")
