"""Matched public HumanEval prompts with the same provider and no product context or tools."""
import argparse
import asyncio
import json
import time
from pathlib import Path
from pydantic_monty import Monty
from kore_next.agent import ModelClient
from kore_next.config import Settings
from .public import code_prompt, grade, lines, score_reply
from .sources import CACHE, DIGESTS


async def run(args):
    settings = Settings()
    cases = lines(args.cache, "humaneval.gz")
    report = {"model":settings.model, "provider":settings.provider, "dataset_sha256":DIGESTS["humaneval.gz"], "results":[]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Monty() as pool:
        for i in (0, 11, 25, 39, 53, 75, 111, 155):
            row = cases[i]
            start, first = time.perf_counter(), None
            async def visible(text):
                nonlocal first
                if text and first is None:
                    first = round(time.perf_counter() - start, 2)
            try:
                if not grade(pool,row,row["prompt"]+row["canonical_solution"])[0]:
                    raise RuntimeError("reference control failed")
                reply = await ModelClient(settings).complete([{"role":"user","content":code_prompt(row)}],
                    base_tools=[],on_text_delta=visible)
                passed, error = score_reply(pool,row,reply.content or "")
                data = {"status":"pass" if passed else "fail", "grader_exception":error,
                        "tokens":reply.usage.get("total_tokens"),"first_text_s":first}
            except Exception as error:
                data = {"status":"error","error_class":type(error).__name__}
            report["results"].append({"id":row["task_id"],"elapsed_s":round(time.perf_counter()-start,2),**data})
            args.output.write_text(json.dumps(report, indent=2)+"\n",encoding="utf-8")
            print(row["task_id"], data["status"],flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache",type=Path,default=CACHE)
    parser.add_argument("--output",type=Path,required=True)
    asyncio.run(run(parser.parse_args()))
