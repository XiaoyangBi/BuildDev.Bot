"""Bounded public benchmarks. Secrets, private profiles and generated programs are never written to the report."""
import argparse
import ast
import asyncio
import base64
import gzip
import json
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic_monty import Monty, MontyError
from kore_next.application import Application, RpcFault
from kore_next.agent import ModelClient
from kore_next.config import Settings
from .sources import CACHE, DIGESTS, checked


def lines(cache, filename):
    data = checked(cache, filename)
    if filename.endswith(".gz"):
        data = gzip.decompress(data)
    return [json.loads(line) for line in data.splitlines() if line.strip()]


def json_schema(raw):
    if isinstance(raw, list):
        return [json_schema(v) for v in raw]
    if not isinstance(raw, dict):
        return raw
    result = {k: json_schema(v) for k, v in raw.items()}
    types = {"dict": "object", "float": "number", "tuple": "array", "list": "array", "bool": "boolean",
             "int": "integer", "str": "string", "any": None}
    if raw.get("type") in types:
        result["type"] = types[raw["type"]]
        if result["type"] is None:
            del result["type"]
    return result


def arguments_match(gold, supplied):
    if set(supplied) - set(gold):
        return False
    for key, variants in gold.items():
        if key not in supplied:
            if "" not in variants:
                return False
        elif not any(type(supplied[key]) is type(v) and supplied[key] == v or
                     type(supplied[key]) in (int, float) and type(v) in (int, float) and supplied[key] == v
                     for v in variants):
            return False
    return True


async def tool_case(settings, row, gold):
    tools, names = [], {}
    for item in row["function"]:
        api_name = item["name"].replace(".", "__")
        names[api_name] = item["name"]
        tools.append({"type": "function", "function": {**item, "name": api_name,
                                                       "parameters": json_schema(item["parameters"])}})
    reply = await ModelClient(settings).complete(
        [{"role": "system", "content": "Use the provided functions when appropriate. If no function fits or required information is missing, respond in text."},
         *row["question"][0]], base_tools=tools)
    calls = reply.tool_calls
    passed = not calls if gold is None else False
    if gold and len(calls) == 1:
        call = calls[0].get("function", calls[0])
        name = names.get(call["name"])
        args = call["arguments"]
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = None
        passed = isinstance(args, dict) and any(name in option and arguments_match(option[name], args) for option in gold)
    return {"status": "pass" if passed else "fail", "tool_calls": len(calls), "tokens": reply.usage.get("total_tokens")}


async def chat(prompt, files=(), *, fixture=None, collect=None, writable=None, seed_memory=None):
    with tempfile.TemporaryDirectory(prefix="builddev-bot-public-") as directory:
        root = Path(directory)
        app = Application(Settings(data_dir=root/"data", workspace_dir=root/"work", user_skills_dir=root/"skills",
                                   memory_embedding_model="", computer_enabled=False))
        if fixture:
            for path, content in fixture.items():
                (app.settings.workspace_dir / path).write_text(content, encoding="utf-8")
        await app.start()
        first, tools = None, []
        start = time.perf_counter()
        async def events(method, data):
            nonlocal first
            if method == "approval.required":
                path = data["arguments"].get("path", "")
                allowed = writable is not None and data["tool_name"] == "write_file" and Path(path) == Path(writable)
                resolve = app.approval_approve if allowed else app.approval_deny
                await resolve({"approval_id":data["id"],"scope":"once"})
                return
            if method != "agent.event":
                return
            if data.get("type") == "assistant_delta" and first is None:
                first = round(time.perf_counter() - start, 2)
            if data.get("type") == "tool_call" and isinstance(data.get("tool_call"), dict):
                tools.append(data["tool_call"].get("name"))
        app.broadcast = events
        try:
            seed_info = await seed_memory(app.memory_service) if seed_memory else {}
            cid = (await app.conversation_create({"title": "Public evaluation"}))["conversation"]["id"]
            data = [{"name": name, "data": base64.b64encode(json.dumps(value).encode()).decode()} for name,value in files]
            try:
                result = await asyncio.wait_for(app.conversation_send({"conversation_id": cid, "content": prompt, "files": data}), 110)
            except RpcFault as fault:
                rid = (fault.data or {}).get("run_id")
                if not rid:
                    raise
                trace = (await app.trace_get({"run_id":rid}))["trace"]
                return "", {**seed_info,"stop":trace["stop_reason"],"steps":trace["steps"],"tools":tools,
                            "first_text_s":first,"tokens":trace["total_tokens"],"run_status":trace["status"]}
            artifact = {} if collect is None else collect(app.settings.workspace_dir)
            return result["content"] or "", {**seed_info, **artifact, "first_text_s": first, "steps": result["result"]["steps"],
                    "tokens": result["result"]["usage"].get("total_tokens"), "stop": result["result"]["stop_reason"],
                    "tools": [name for name in tools if name]}
        finally:
            # Settle post-run persistence before closing the disposable Windows database.
            await asyncio.gather(*list(app.background_tasks), return_exceptions=True)
            for task in list(app.running.values()):
                if not task.done():
                    task.cancel()
            await asyncio.gather(*list(app.running.values()), return_exceptions=True)
            await app.close()


def grade(pool, row, candidate):
    # No external functions, filesystem mounts or networking are exposed to generated Python.
    with pool.checkout(limits={"max_feed_duration_secs": 2, "max_memory": 32_000_000,
                               "max_recursion_depth": 1000}) as session:
        try:
            session.feed_run(candidate + "\n" + row["test"] + "\ncheck(" + row["entry_point"] + ")")
        except MontyError as error:
            return False, type(error).__name__
    return True, None


def code_prompt(row):
    return "Return the complete Python function in one Python code block. Work in your reply only.\n" + row["prompt"]


def score_reply(pool, row, content):
    block = re.search(r"\x60{3}(?:python|py)?\s*\n(.*?)\x60{3}", content, re.S|re.I)
    program = block.group(1) if block else content.strip()
    return grade(pool, row, program)


async def coding_case(pool, row):
    positive = row["prompt"] + row["canonical_solution"]
    if not grade(pool, row, positive)[0] or grade(pool, row, "def " + row["entry_point"] + "(*args): return None")[0]:
        return {"status":"grader_error", "reason":"reference controls failed"}
    content, meta = await chat(code_prompt(row))
    passed, error = score_reply(pool, row, content)
    return {**meta, "status": "pass" if passed else "fail", "grader_exception": error}


def retail_cases(cache):
    # The upstream task specification is data. Never execute the downloaded Python file.
    tasks = ast.parse(checked(cache, "retail-tasks.py")).body[1].value.elts
    orders = json.loads(checked(cache, "orders.json"))
    products = json.loads(checked(cache, "products.json"))
    for index, prompt in [(62, "附件里有我的订单和音箱目录。请核对我买的蓝牙音箱花了多少、标称能用几小时。用中文简短回答，不改订单。"),
                          (68, "请根据附件核对订单 #W6729841 的实付总额（美元），只回答金额。")]:
        fields = {kw.arg: kw.value for kw in tasks[index].keywords}
        actions = [{kw.arg: ast.literal_eval(kw.value) for kw in action.keywords} for action in fields["actions"].elts]
        relevant = [orders[a["kwargs"]["order_id"]] for a in actions if a["name"] == "get_order_details"]
        records = [("orders.json", relevant)]
        if index == 62:
            catalog = [products[a["kwargs"]["product_id"]] for a in actions if a["name"] == "get_product_details"]
            records.append(("catalog.json", catalog))
        yield index, prompt, records, ast.literal_eval(fields["outputs"])


async def retail_case(prompt, files, outputs):
    content, meta = await chat(prompt, files)
    def found(output):
        match = re.fullmatch(r"(\d+) hours", output)
        if match:
            return bool(re.search(r"(?<!\d)" + match[1] + r"\s*(?:个?小时|hours?|hrs?)", content, re.I))
        return bool(re.search(r"(?<![\d.])"+re.escape(output)+r"(?![\d.])", content.replace(",","")))
    passed = all(found(value) for value in outputs)
    return {**meta, "status": "pass" if passed else "fail", "expected_values": len(outputs)}


async def main(args):
    settings = Settings()
    if not settings.api_key:
        raise SystemExit("The public model benchmark needs the configured model provider.")
    tasks = []
    coding = lines(args.cache, "humaneval.gz")
    simple = lines(args.cache,"bfcl.jsonl")
    answers = {a["id"]:a["ground_truth"] for a in lines(args.cache,"bfcl-answers.jsonl")}
    negative = lines(args.cache,"irrelevance.jsonl")
    report = {"at":datetime.now(timezone.utc).isoformat(), "model":settings.model, "provider":settings.provider,
              "checksums":DIGESTS,"results":[]}
    if args.retry_errors and args.output.exists():
        previous = json.loads(args.output.read_text(encoding="utf-8"))
        if any(previous[key] != report[key] for key in ("model","provider","checksums")):
            raise ValueError("Existing run uses different inputs or model")
        report = previous
    args.output.parent.mkdir(parents=True, exist_ok=True)
    def save():
        tmp = args.output.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        tmp.replace(args.output)
    with Monty() as pool:
        for i in (0, 11, 25, 39, 53, 75, 111, 155):
            row = coding[i]
            tasks.append(("HumanEval",row["task_id"],coding_case,(pool,row)))
        for i in (0, 7, 85, 154, 257, 341):
            row = simple[i]
            tasks.append(("BFCL-simple",row["id"],tool_case,(settings,row,answers[row["id"]])))
        for i in (0,1,2,3):
            row = negative[i]
            tasks.append(("BFCL-irrelevance",row["id"],tool_case,(settings,row,None)))
        for i,prompt,files,outputs in retail_cases(args.cache):
            tasks.append(("tau-retail-adapted",str(i),retail_case,(prompt,files,outputs)))
        from .repo_case import repair_case
        tasks.append(("repo-repair","semver-updater",repair_case,(pool, chat)))
        from .public_memory_qa import numeric_cases, answer_case
        for row, sessions in numeric_cases(args.cache):
            tasks.append(("LongMemEval-answer",row["question_id"],answer_case,(chat,row,sessions)))
        for suite, key, run, params in tasks:
            existing = next((r for r in report["results"] if (r["suite"],r["id"]) == (suite,key)), None)
            if existing and existing["status"] not in ("error","grader_error"):
                continue
            start = time.perf_counter()
            try:
                data = await run(*params)
            except Exception as error:
                data = {"status":"error", "error_class":type(error).__name__}
            if existing:
                report["results"].remove(existing)
            report["results"].append({"suite":suite,"id":key,"elapsed_s":round(time.perf_counter()-start,2),**data})
            print(suite, key, data["status"], flush=True)
            save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry-errors",action="store_true",help="Keep scored attempts, rerun infrastructure errors")
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
