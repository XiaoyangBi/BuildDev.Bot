"""Immediate chat receipts. The agent can refine its reaction from the full conversation."""
import re


def receipt(text: str, mode: str, *, files: bool = False, followup: bool = False) -> tuple[str, str]:
    zh = bool(re.search(r"[\u3400-\u9fff]", text))
    def say(chinese, english):
        return chinese if zh else english

    def matches(pattern):
        return re.search(pattern, text, re.I) is not None

    emoji = "👍"
    if matches(r"着急|急用|赶时间|赶紧|urgent|asap|deadline"):
        emoji = "⚡"
    elif matches(r"好累|心累|崩溃|头疼|郁闷|烦死|frustrat|exhaust|overwhelm"):
        emoji = "🫶"
    elif matches(r"太棒|好耶|成功了|搞定了|哈哈|🎉|excited|awesome|it worked"):
        emoji = "🙌"
    elif matches(r"奇怪|怎么|是不是|好奇|发现|看看|为什么|\b(why|how|curious)\b|[?？]"):
        emoji = "👀"
    if followup:
        return emoji, say("收到，我会把这条补充一起考虑。", "Got it. I’ll take that into account.")
    if mode == "plan":
        return emoji, say("好，我先理清步骤，整理成计划给你看。", "I’ll map out the steps for you to review.")
    if files:
        return emoji, say("收到，我先看看你发来的附件。", "I’ll take a look at the files you sent.")
    if matches(r"调研|研究|查一下|找找|开源|搜一下|\b(research|look up|compare)\b"):
        return emoji, say("好，我去找找相关资料。", "I’ll look into it and bring back what I find.")
    if matches(r"报错|出错|修复|修一下|坏了|跑不起来|\b(debug|fix|broken|fails?)\b"):
        return emoji, say("收到，我先看看哪里出了问题。", "I’ll look into what’s going wrong.")
    if matches(r"跑一下|跑一遍|运行|测试|\b(run|test)\b"):
        return emoji, say("好，我来检查运行结果。", "I’ll check how it runs.")
    if matches(r"实现|改成|做一个|帮我写|开发|\b(build|implement|create)\b"):
        return emoji, say("好，我来做。", "I’ll work on it.")
    if emoji == "🫶":
        return emoji, say("嗯，我在。", "I’m here.")
    return emoji, say("收到，我看看。", "Got it. I’ll take a look.")
