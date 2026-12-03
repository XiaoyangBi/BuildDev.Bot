"""Register user-supplied public profile links independently of model availability."""
import re
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .discover_news import GITHUB_NAME, normalize_sources


def profile_urls(github="", website="", stack=""):
    github = github.strip()
    if github.startswith("https://"):
        address = urlsplit(github)
        if address.netloc.lower() not in {"github.com", "www.github.com"}:
            raise ValueError("请填写 GitHub 用户名或个人主页")
        github = address.path.removeprefix("/").removesuffix("/")
        if not github:
            raise ValueError("请填写具体的 GitHub 用户主页")
    accounts = normalize_sources({"github": github, "stack": stack})
    links = []
    if github:
        if not GITHUB_NAME.fullmatch(github):
            raise ValueError("请填写 GitHub 用户名或个人主页")
        links.append("https://github.com/" + github)
    site = website.strip()
    if site:
        address = urlsplit(site)
        if (address.scheme != "https" or not address.hostname or address.username is not None or
                address.password is not None or len(site) > 2000 or
                re.search(r"[\x00-\x20<>\\\[\]]", site) or
                any(re.search(r"token|secret|passw|api.?key|signature|^code$|^auth$", key, re.I)
                    for key, _ in parse_qsl(address.query + "&" + address.fragment))):
            raise ValueError("请填写不含登录凭据的 HTTPS 公开主页")
        links.append(urlunsplit(("https", address.netloc.lower(), address.path, address.query, address.fragment)))
    if accounts["stack"]:
        links.append("https://stackoverflow.com/users/" + accounts["stack"])
    return list(dict.fromkeys(links))


def store_links(profile, urls, ref, *, historical=False):
    def identity(value):
        return value.rstrip("/").casefold() if value.startswith("https://github.com/") else value
    known = {identity(url) for url in profile.social_links()}
    if historical:
        for section in profile.read("profile")["sections"]:
            for fact in section["facts"]:
                if fact["status"] != "active":
                    known.update(identity(u) for u in re.findall(r"https://\S+", fact["text"]))
    for url in urls:
        if identity(url) not in known:
            profile.append_fact("profile", "Public profiles", url, source="user", ref=ref)
            known.add(identity(url))


# Only dedicated onboarding URL lines carry ownership.
_FORM_PROMPTS = (
    ("请读取我提供的公开开发者主页：", "根据公开仓库和作品总结我的项目与技术方向，附来源。"),
    ("Read my public developer profiles:", "Summarize projects and technologies with sources."),
    ("请读取我已登记的公开开发者主页：", "根据公开仓库和作品总结我的项目与技术方向，附来源。"),
    ("Read the public profiles I added to my developer profile:", "Summarize projects and technologies with sources."),
)


def submitted_links(text, *, form_only=False):
    for header, closing in _FORM_PROMPTS:
        if text.startswith(header + "\n"):
            block, separator, _ = text[len(header)+1:].partition("\n" + closing)
            if separator:
                links = []
                for line in block.splitlines():
                    if line.startswith("https://"):
                        try:
                            links.extend(profile_urls(website=line))
                        except ValueError:
                            continue
                return links
    if form_only:
        return []
    # Only accept a complete first-person declaration; ordinary links in a task
    # may belong to someone else.
    text = re.sub(r"^(?:这是|这里是|Here (?:is|are) )", "", text.strip(), flags=re.I)
    if not re.match(r"^(?:我(?:的)?|my\s)", text, re.I):
        return []
    links = []
    for part in re.split(r"[\n，；,;]+", text.strip("。 \n")):
        match = re.fullmatch(
            r"\s*(?:我的?\s*|my\s+)?(GitHub(?:\s*(?:个人)?主页|\s+profile)?|个人主页|个人网站|作品集|主页|website|portfolio)"
            r"\s*(?:(?:是|is)\s*)?[:：]?\s*(https://[^\s]+)\s*", part, re.I)
        if not match:
            return []
        try:
            kind, url = match.groups()
            links.extend(profile_urls(github=url) if kind.lower().startswith("github") else profile_urls(website=url))
        except ValueError:
            return []
    return links
