"""Derive first-session suggestions from active public evidence, without persisting inferred interests."""
import re
from urllib.parse import urlsplit


# Match technical terms across the languages used by profiles and feed publishers.
TOPICS = {
    "评测": r"评测|评估|\b(?:benchmark(?:s|ing)?|evals?|evaluation[s]?)\b",
    "Agent": r"智能体|\bagent(?:s|ic)?\b",
    "无障碍": r"无障碍|\b(?:accessibility|a11y)\b",
    "可视化": r"可视化|\bvisuali[sz]ation[s]?\b",
    "阅读": r"阅读|\breading\b",
    "游戏开发": r"游戏|\b(?:games?|gaming)\b",
    "Web 性能": r"网页性能|前端性能|\b(?:web performance|core web vitals|web-vitals)\b",
}
GUIDES = (
    ({"Agent","评测"}, "Anthropic", "Demystifying evals for AI agents", "https://www.anthropic.com/research/demystifying-evals-for-ai-agents",
     "从一个真实任务出发，设计能判断 Agent 是否完成目标的评测。"),
    ({"无障碍"}, "W3C WAI", "Easy Checks – A First Review of Web Accessibility", "https://www.w3.org/WAI/test-evaluate/preliminary/",
     "用键盘焦点、替代文本和表单标签等检查，初步核对网页的可访问性。"),
    ({"Web 性能"}, "web.dev", "Learn Performance", "https://web.dev/learn/performance",
     "理解关键渲染路径，定位页面加载中值得先优化的资源。"),
)
STOP = set(("a an the and but can for from has how its not our out new who you your are was "
            "this that with what when where which will would have into their they these those more most one some "
            "using use uses used make build built working based create start other work about public github "
            "source sources includes profile website portfolio project projects repository repositories "
            "personal githubusercontent published model models rules tool tools system systems results development").split())


def signals(text):
    topics = set()
    for label, pattern in TOPICS.items():
        text, count = re.subn(pattern, " ", text, flags=re.I)
        if count:
            topics.add(label)
    words = set(re.findall(r"(?<![a-z0-9])[a-z][a-z0-9+#.]{2,}(?![a-z0-9])", text.lower())) - STOP
    return words | topics


def public_findings(profile):
    known = set(profile.social_links())
    facts = [fact for section in profile.read("profile")["sections"] if section["title"] == "Public source notes"
             for fact in section["facts"] if fact["status"] == "active" and fact["ref"] in known
             and fact["source"] == "found at " + fact["ref"]]
    result = []
    for fact in facts:
        url, text = fact["ref"], fact["text"]
        parsed = urlsplit(url)
        # Both the API and HTML reader used this persisted format before recommendations existed.
        match = re.search(r"公开仓库包括 ([\w.-]+(?:、[\w.-]+)*)", text)
        repos = match[1].rstrip("。").split("、") if match and parsed.hostname == "github.com" else []
        described = re.search(r"。([\w.-]+) 的仓库说明：", text)
        repo = described[1] if described and described[1] in repos else next(
            (r for r in repos if r.lower() not in {"portfolio", parsed.path.strip("/").lower()}), repos[0] if repos else "")
        result.append(dict(source=url, summary=text, project=repo, date=fact["date"]))
    return sorted(result, key=lambda f: (bool(f["project"]), f["date"]), reverse=True)


def first_action(finding):
    project, url = finding["project"], finding["source"]
    if project:
        subject = f"「{project}」"
        if "评测" in signals(project):
            return (f"给{subject}补一个可复现的评测用例", f"Draft a reproducible evaluation for {project}",
                    f"请根据 {url.rstrip('/')}/{project} 的公开说明，挑一个值得验证的行为，起草一个含输入、预期结果和通过标准的用例。",
                    f"Using the public description at {url.rstrip('/')}/{project}, draft one evaluation with an input, expected outcome and pass criterion.")
        return (f"为{subject}写一个最小使用示例", f"Draft a minimal example for {project}",
                f"请读取 {url.rstrip('/')}/{project} 的公开说明，挑一个真实功能，给我一段能复现的最小使用示例，并标明待验证之处。",
                f"Read {url.rstrip('/')}/{project} and draft a minimal example for one documented feature. Flag anything that needs verification.")
    return ("把主页自述整理成一段可引用的介绍", "Draft a short introduction from your profile",
            f"基于 {url} 中我公开描述的经历，写一段两句的自我介绍，每句附原文依据供我核对。",
            f"Using my published information at {url}, draft a two-sentence introduction with a source for each sentence.")
