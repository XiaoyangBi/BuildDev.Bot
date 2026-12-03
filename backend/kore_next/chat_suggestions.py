"""Short continuations for the current chat using recent turns and scoped, approved memory."""
import re

from .util import loads
from .wiki import scan_knowledge


def _terms(text):
    latin = re.findall(r"[a-z][a-z0-9_-]{2,}", text.casefold())
    pairs = (m.group(1) for m in re.finditer(r"(?=([\u4e00-\u9fff]{2}))", text))
    return set(latin).union(pairs) - {"the", "and", "for", "这个", "可以", "我们", "一个", "我的", "关于"}


async def suggestions(app,params):
    chat=str(params.get("conversation_id") or "")
    await app._require_conversation(chat)
    en=params.get("language")=="en"
    def tr(zh,english):return english if en else zh
    rows=await app.db.fetchall("""SELECT id,role,content FROM messages WHERE conversation_id=?
        AND role IN ('user','assistant') AND length(trim(content))>0 ORDER BY id DESC LIMIT 8""",(chat,))
    if not rows or rows[0]["role"]!="assistant":return {"items":[]}
    latest=rows[0]["content"]
    user=next((r["content"] for r in rows if r["role"]=="user"),"")
    history="\n".join(r["content"][:450] for r in reversed(rows))
    goal=await app.db.fetchone("SELECT id,data_json FROM project_goals WHERE session_id=?",(chat,))
    workspace=app.settings.workspace_dir/"goals"/goal["id"] if goal else app.settings.workspace_dir
    memories=await app.memory_service.recall_report(user or latest[:300],limit=3,
        scope_keys=("chat:"+chat,"workspace:"+str(workspace)))
    # Read only active preferences and scoped search results. Never quote personal facts in a button.
    confirmed=[f["text"] for s in app.memory_service.profile.read("preferences")["sections"] for f in s["facts"] if f["status"]=="active"]
    for m in memories["selected"]:
        confirmed.append(str(m.get("title",""))+" "+str(m.get("summary","")))
    prefs=" ".join(confirmed).casefold()
    user_turns = [r["content"] for r in rows if r["role"] == "user"]
    subject = next((m.group(1) for turn in user_turns
                    for m in re.finditer(r"[「《]([^」》\n]{2,32})[」》]", turn)), "")
    if re.search(r"sk-|@|password|token|口令", subject, re.I):
        subject = ""
    topic = tr(f"「{subject}」", f"“{subject}”") if subject else tr("刚才的讨论", "our discussion")
    focus = user + "\n" + latest[-1400:]

    def option(intent, label, prompt, source="conversation"):
        return {"intent": intent, "label": label, "prompt": prompt, "source": source}

    action = option("act", tr("拟定下一步", "Plan the next step"),
                    tr(f"根据{topic}，选一个现在可以开始的动作，写出第一步。", f"Choose one next action from {topic} and describe the first step."))
    check = option("check", tr("厘清关键假设", "Check an assumption"),
                   tr("哪一条结论最依赖尚未证实的假设？我该怎样核实它？", "Which conclusion relies most on an untested assumption? How can I check it?"))
    explore = option("explore", tr("看一个实例", "Show an example"),
                     tr(f"用一个具体例子演示{topic}会怎样落到实际使用中。", f"Walk me through a concrete example of how to apply {topic}."))
    files = await app.db.fetchone("""SELECT json_extract(f.data_json,'$.name') AS name FROM message_files f JOIN messages m ON m.id=f.message_id
        WHERE m.conversation_id=? AND m.id>=? ORDER BY m.id DESC LIMIT 1""", (chat, rows[-1]["id"]))
    if goal:
        data = loads(goal["data_json"], {})
        phase = next((s["title"] for s in data.get("stages", []) if not s.get("done")), data.get("title", ""))
        action = option("act", tr("推进当前阶段", "Advance this milestone"),
                        tr(f"为「{phase}」拟一份下一步清单，标出需要我决定的事项。", f"List the next steps for “{phase}” and flag decisions I need to make."))
    elif re.search(r"求职|职位|面试|application|interview", focus, re.I):
        action = option("act", tr("起草跟进消息", "Draft a follow-up"),
                        tr("根据刚才的岗位信息，写一条我可以修改的跟进消息。", "Draft a follow-up message I can edit for the role we discussed."))
    if files:
        check = option("check", tr("对照附件", "Check the attachment"),
                       tr(f"对照附件 {files['name']}，指出哪段原文支持刚才的结论。", f"Find the passage in {files['name']} that supports the last conclusion."))
    elif re.search(r"wiki|记忆|来源|source|news|article", focus, re.I):
        check = option("check", tr("查看依据", "Inspect the evidence"),
                       tr("列出支持上一条回答的原始记录和审核状态，标出仍需我确认的说法。", "List the original records supporting your last answer, their review status, and any claims I should verify."))
    elif re.search(r"bug|失败|报错|回归|error|debug", focus, re.I):
        check = option("check", tr("验证修复", "Verify the fix"),
                       tr("给我一个能复现刚才问题的用例，写清修复后应该看到什么。", "Give me a test case for the problem and the expected result after the fix."))
    if re.search(r"表格|对照表|spreadsheet|tabular|in tables", prefs) and not re.search(r"(?:不|避免|别).{0,6}表格|(?:avoid|no|not).{0,6}tables", prefs):
        explore = option("explore", tr("整理成对照表", "Compare in a table"),
                         tr(f"把{topic}整理成我习惯的对照表，列出选项和各自的取舍。", f"Compare the options and trade-offs from {topic} in my preferred table format."), "memory")
    elif re.search(r"简短|简洁|精简|要点|concise|brief|bullet", prefs):
        explore = option("explore", tr("提炼三点", "Condense to three points"),
                         tr("用我习惯的简短格式，把这次讨论浓缩成三个值得保留的要点。", "Use my preferred concise format to summarize three takeaways."), "memory")
    elif re.search(r"方案|比较|选择|取舍|option|alternative|compare", history, re.I):
        explore = option("explore", tr("换个方案", "Explore another option"),
                         tr(f"针对{topic}再给一个不同的方案，说明什么情况下它更合适。", f"Suggest an alternative for {topic} and explain when it would be preferable."))
    if re.search(r"请读取我提供的公开开发者主页|Read my public developer profiles", user, re.I):
        action = option("act", tr("开始这件事", "Start this action"), tr("按刚才推荐的那件事开始，先完成一个可以查看的结果。", "Start the recommended action and give me a result I can inspect."))
        explore = option("explore", tr("纠正我的资料", "Correct my profile"), tr("你对我的总结里，有一点我想纠正：", "I would like to correct one point in my profile: "))
    # Concrete offers in the latest reply take precedence over general topic keywords.
    offer = re.search(r"(?:比如|可以先|要不要我|我可以帮你)([^。？！?\n]{6,140})", latest[-900:])
    if offer:
        proposed = re.split(r"[，,]?(?:或者|或是|也可以)", offer.group(1))[0].strip(" ，,；;：:")
        if 5 <= len(proposed) <= 100 and not re.search(r"sk-|https?://|@|password|token", proposed, re.I):
            action = option("act", tr("做这张对照表","Build the comparison") if re.search(r"对照表|对比表",proposed)
                            else tr("试试刚才的提议","Try the proposed action"),
                            tr(f"请按刚才这个提议做一版给我看：{proposed}。", f"Make a first version of your proposal: {proposed}."))
    personal = explore if explore["source"] == "memory" else None
    for pattern, zh, english, lens_zh, lens_en in (
        (r"本地优先|local.first|byok", "从本地优先看", "Assess local-first fit", "本地优先和数据可迁移性", "local-first operation and data portability"),
        (r"无障碍|accessibility", "从无障碍角度看", "Check accessibility", "无障碍使用", "accessibility"),
        (r"可验证|可追溯|证据|verifiab|traceab", "按我的证据标准看", "Use my evidence criteria", "可验证的依据", "verifiable evidence"),
        (r"流式|streaming|低延迟", "看交互延迟", "Assess interaction latency", "交互反馈和等待时间", "interaction feedback and latency"),
    ):
        if re.search(pattern, prefs, re.I) and re.search(pattern, focus, re.I):
            personal = option("personal", tr(zh,english),
                tr(f"我看重{lens_zh}。用这个标准评估刚讨论的方案，指出最符合和最需要改的一处。", f"I care about {lens_en}. Evaluate the proposal against that preference and point out one strength and one change."), "memory")
            break

    if personal is None:
        terms = _terms(focus)
        relevant = [(len(terms & _terms(fact)), fact.strip()) for fact in confirmed
                    if 4 <= len(fact.strip()) <= 140 and not any(scan_knowledge(fact).values())
                    and not re.search(r"@|https?://|[\\/]|\d{6}", fact)]
        if relevant:
            score, fact = max(relevant, key=lambda candidate: candidate[0])
            if score >= 2:
                personal = option("personal", tr("按我的偏好取舍","Apply my preferences"),
                    tr(f"我之前确认过「{fact}」。结合这次讨论，哪种选择更适合我？说清代价和理由。",
                       f"Given my recorded preference “{fact}”, which option suits me and what trade-off would I be making?"), "memory")

    # Follow the current chat's open work, including a directly delegated goal in its parent chat.
    unfinished = await app.db.fetchone("""SELECT data_json FROM project_goals
        WHERE (session_id=? OR parent_id=?) AND json_extract(data_json,'$.status')='active'
        ORDER BY (session_id=?) DESC, rowid DESC LIMIT 1""",(chat,chat,chat))
    plan = None
    if unfinished:
        board = loads(unfinished["data_json"], {})
        phase = next((s["title"] for s in board.get("stages",[]) if not s.get("done")), None)
        if not board.get("stages"):
            phase = board["title"]
        if phase:
            name = board["title"]
            plan = option("plan", tr(f"接着做·{phase[:16]}",f"Resume · {phase[:24]}"),
                tr(f"回到未完成的「{name}」。先告诉我「{phase}」的实际进度和还缺什么，再列出这周的安排。",
                   f"Revisit the open goal “{name}”. Show the status and blockers for “{phase}”, then propose this week's plan."), "goal")
    if not plan:
        task_row = await app.db.fetchone("""SELECT data_json FROM tasks
            WHERE json_extract(data_json,'$.owner_conversation_id')=?
            AND json_extract(data_json,'$.status') IN ('active','blocked') ORDER BY updated_at DESC LIMIT 1""",(chat,))
        if task_row:
            task = loads(task_row["data_json"], {})
            step = next((s["title"] for s in task.get("steps",[]) if s.get("status") not in {"completed","skipped","cancelled","done"}),task["title"])
            plan = option("plan",tr(f"跟进·{step[:16]}",f"Follow up · {step[:24]}"),
                tr(f"我们之前的「{task['title']}」还没结束。请核对「{step}」的进展，告诉我接下来需要谁做什么。",
                   f"Check the outstanding task “{task['title']}”, specifically “{step}”. What still needs to happen, and who owns it?"), "goal")
    if goal and plan and action["label"] == tr("推进当前阶段","Advance this milestone"):
        action = option("act",tr("把答复变成样例","Turn this into a sample"),
                        tr(f"把{topic}的结论做成一个我能直接看的小样。",f"Make a small working example from {topic}."))
    # A table offered in the reply and a user's table preference still describe one deliverable.
    if personal and re.search(r"表格|对照表|table", personal["prompt"], re.I) and re.search(r"表格|对照表|table|comparison chart", action["prompt"], re.I):
        personal = None
        explore = option("explore", tr("换个视角","Consider another perspective"),
                         tr("从实际使用者的角度讲，上一条建议最可能在哪个场景失效？给我一个反例。",
                            "Give me a concrete situation where the proposed approach could fail for an end user."))
    if plan:
        choices = [action, personal or check, plan]
    else:
        choices = [action, check, personal or explore]
    return {"items": choices, "message_id": rows[0]["id"]}
