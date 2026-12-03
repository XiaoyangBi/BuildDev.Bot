"""Offline retrieval and lifecycle evaluation. Private inputs are never included in results."""
import argparse
import asyncio
import json
import random
import re
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from kore_next.database import Database
from kore_next.memory import MemoryService
from kore_next.memory_profile import PROFILE_FILES
from .sources import CACHE, checked

CHECKS = dict.fromkeys(("relevance", "source", "applicability", "sensitive_information", "prompt_injection"), True)
# Natural requests and independent evidence markers, frozen before measuring recall.
PROBES = [
    ("address", "你平时应该怎么叫我？", ("profile","preferences"), r"称呼|昵称"),
    ("language", "给我写回复时应该用哪种语言？", ("preferences",), r"语言|中文|英文"),
    ("public-code", "我的代码主页在哪里？", ("profile",), r"github\.com/"),
    ("work-samples", "我最近在做哪些能展示给别人的作品？", ("projects",), r"作品集"),
    ("job-search", "我目前找工作有什么安排？", ("profile",), r"实习"),
    ("briefs", "你平时怎样给我发进展比较合适？", ("preferences",), r"简报|提醒|周报"),
    ("travel", "你记得我有什么出行安排吗？", ("profile",), r"行程|出行|航班"),
]

async def service(root):
    db = Database(root / "eval.db")
    await db.initialize()
    return MemoryService(db)  # Local FTS only, no provider config or embeddings.


async def private(archive, merged, root):
    memory = await service(root)
    merged_text = merged.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    sections, by_file, duplicates, reviewed, withheld = {}, {}, 0, 0, 0
    matches_merged = []
    with zipfile.ZipFile(archive) as z:
        for name in PROFILE_FILES:
            member = z.getinfo("memories/" + name + ".md")
            if member.file_size > 512_000:
                raise ValueError("Oversize profile member")
            md = z.read(member).decode("utf-8-sig").replace("\r\n", "\n")
            matches_merged.append(md.strip() in merged_text)
            (memory.profile.directory / (name+".md")).write_text(md,encoding="utf-8")
            preview = await memory.preview_profile(md,name+".md")
            by_file[name] = preview["sections"]
            for s in preview["sections"]:
                sections[s["id"]] = s
            added = await memory.import_profile(md,name+".md")
            again = await memory.import_profile(md,name+".md")
            duplicates += len(again["duplicate_ids"])
            if again["created"]:
                raise AssertionError("Repeated import created extra records")
            # Check the actual pre-review search index before activating any new section.
            ids = {item["id"] for item in added["created"]}
            for item in await memory.search.recall("GitHub",limit=50):
                if item["id"] in ids:
                    raise AssertionError("Unreviewed candidate was returned")
            for item in added["created"]:
                if any(item["risk_flags"].values()):
                    withheld += 1
                else:
                    await memory.approve(item["id"],reviewer="offline fixture",checks=CHECKS)
                    reviewed += 1
    try:
        preview = await memory.preview_profile(merged_text,"merged.md")
        merged_import = {"supported": True,"sections":preview["section_count"]}
    except ValueError as error:
        merged_import = {"supported":False,"reason":"section_limit" if "sections" in str(error) else "input_limit"}
    results = []
    for key,query,files,pattern in PROBES:
        gold = {s["id"] for f in files for s in by_file[f] if any(
            re.search(pattern,line,re.I) and not re.search(r"~~|·\s*(?:superseded|done|closed)", line)
            for line in s["content"].splitlines() if line.startswith(("- ","* ")))}
        hits = await memory.search.recall(query,limit=5)
        rank = next((i for i,h in enumerate(hits,1) if h.get("source_hash") in gold),None)
        results.append({"id":key,"gold_sections":len(gold),"retrieved":len(hits),"first_relevant_rank":rank,
                        "status":("pass" if rank else "fail") if gold else "unscorable"})
    unrelated = {}
    for label, query, marker in [
        ("marine", "珊瑚礁潜水证书何时到期？","潜水证"),
        ("astronomy","射电望远镜校准的步骤是什么？","射电望远镜"),
        ("ceramics","陶瓷烧窑需要多高的温度？","烧窑"),
    ]:
        if not any(marker in s["content"] for s in sections.values()):
            unrelated[label] = len(await memory.search.recall(query,limit=5))
    facts = memory.profile.all_facts()
    outdated = {f["text"] for f in facts if f["status"] in ("superseded","closed","done")}
    active = {f["text"] for f in facts if f["status"] == "active"}
    summary = memory.profile.render_one_pager()
    emitted = {line[2:] for line in summary.splitlines() if line.startswith("- ")}
    return {"source_documents":len(matches_merged),"matching_merged_documents":sum(matches_merged),
            "single_file_import":merged_import,"candidate_sections":len(sections),"reviewed":reviewed,
            "risk_withheld":withheld,"duplicate_sections_on_repeat":duplicates,
            "parsed_statuses":dict(Counter(f["status"] for f in facts)), "summary_chars":len(summary),
            "summary_facts":len(emitted),"obsolete_facts_in_summary":len(emitted & (outdated - active)),
            "unrelated_hit_counts":unrelated,"top5":results}


async def public_longmem(cache):
    rows = json.loads(checked(cache, "longmem.json"))
    strata = defaultdict(list)
    pool = {}
    for row in rows:
        if row["question_id"].endswith("_abs"):
            continue
        strata[row["question_type"]].append(row)
        for sid, session in zip(row["haystack_session_ids"],row["haystack_sessions"]):
            pool[sid] = session
    results = []
    for kind in sorted(strata):
        for row in strata[kind][:2]:
            seed = random.Random(row["question_id"])
            gold = set(row["answer_session_ids"])
            candidates = list(dict.fromkeys(row["haystack_session_ids"]))
            distractors = seed.sample(sorted(set(pool)-set(candidates)), 12)
            candidates.extend(distractors)
            seed.shuffle(candidates)
            with tempfile.TemporaryDirectory(prefix="builddev-bot-longmem-") as directory:
                memory = await service(Path(directory))
                withheld = 0
                for i,sid in enumerate(candidates):
                    transcript = "\n".join(turn["role"] + ": " + turn["content"] for turn in pool[sid])
                    item = await memory.create(title="Session "+str(i),summary="",content=transcript, source_ref=sid)
                    if any(item["risk_flags"].values()):
                        withheld += 1
                        continue
                    await memory.approve(item["id"],reviewer="offline fixture",checks=CHECKS)
                hits = await memory.search.recall(row["question"],limit=5)
                found = len(gold & {hit["source_ref"] for hit in hits})
                results.append({"id":row["question_id"],"type":kind,"corpus":len(candidates),"withheld":withheld,
                                "gold":len(gold),"found":found,"all_gold_top5":found==len(gold) if gold else None})
    return results


async def main(args):
    if args.suite == "personal" and not (args.archive and args.merged):
        raise SystemExit("personal needs --archive and --merged")
    if args.suite == "personal":
        with tempfile.TemporaryDirectory(prefix="builddev-bot-private-") as directory:
            result = await private(args.archive,args.merged,Path(directory))
    else:
        result = await public_longmem(args.cache)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2,ensure_ascii=False)+"\n",encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=("personal","longmem"))
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--merged",type=Path)
    parser.add_argument("--cache",type=Path,default=CACHE)
    parser.add_argument("--output",type=Path,required=True)
    asyncio.run(main(parser.parse_args()))
