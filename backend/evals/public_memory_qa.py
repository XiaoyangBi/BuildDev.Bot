"""Public-only end-to-end memory QA. Gold labels are kept out of chat and memory metadata."""
import json
import random
import re
from .memory import CHECKS
from .sources import checked


def numeric_cases(cache):
    rows = json.loads(checked(cache,"longmem.json"))
    sessions = {}
    for row in rows:
        for sid, date, turns in zip(row["haystack_session_ids"],row["haystack_dates"],row["haystack_sessions"]):
            sessions[sid] = (date,turns)
    for key in ("a3838d2b","0a995998","89941a93","18dcd5a5","c960da58"):
        row = next(r for r in rows if r["question_id"] == key)
        rng = random.Random(key)
        ids = list(dict.fromkeys(row["haystack_session_ids"]))
        ids += rng.sample(sorted(set(sessions)-set(ids)),12)
        rng.shuffle(ids)
        yield row, [sessions[i] for i in ids]


async def answer_case(chat,row,sessions):
    async def seed(memory):
        accepted = 0
        for i,(date,turns) in enumerate(sessions):
            content = "\n".join(t["role"] + ": " + t["content"] for t in turns)
            item = await memory.create(title="Conversation " + date, summary=content[:300], content=content,
                                       source_ref="public-session-"+str(i))
            if not any(item["risk_flags"].values()):
                await memory.approve(item["id"],reviewer="offline fixture",checks=CHECKS)
                accepted += 1
        return {"indexed_sessions":accepted, "corpus":len(sessions)}
    content, meta = await chat("As of "+row["question_date"]+", "+row["question"]+
        " Use my prior conversations. Answer with just the number, or UNKNOWN if you lack evidence. Do not ask a follow-up.",
        seed_memory=seed)
    text = content.strip().strip("*. \n")
    matches = re.fullmatch(r"\d+",text)
    return {**meta, "status":"pass" if matches and int(text)==int(row["answer"]) else "fail",
            "answer_kind":"number" if matches else "unknown" if "unknown" in text.casefold() else "other",
            "question_type":row["question_type"]}
