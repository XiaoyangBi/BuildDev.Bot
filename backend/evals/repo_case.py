"""A small issue reproduced from the precedence rules of semver.org 2.0.0."""

INITIAL = """def newest(versions):
    return max(versions) if versions else None
"""
CALLER = """from versions import newest

def release_to_offer(installed, available):
    candidate = newest([installed, *available])
    return candidate if candidate != installed else None
"""
CASES = [
    ([], None), (["1.9.0","1.10.0"], "1.10.0"), (["2.0.0-rc.1","2.0.0"], "2.0.0"),
    (["1.0.0-beta.2","1.0.0-beta.11"],"1.0.0-beta.11"),
    (["1.0.0-2","1.0.0-rc"],"1.0.0-rc"), (["1.0.0-alpha","1.0.0-alpha.1"],"1.0.0-alpha.1"),
    (["1.0.0+old","1.0.0+new"],"1.0.0+old"),
]


async def repair_case(pool, chat):
    def collect(work):
        candidate = (work/"versions.py").read_text(encoding="utf-8")
        ok = 0
        for versions, expected in CASES:
            with pool.checkout(limits={"max_feed_duration_secs":2,"max_memory":32_000_000}) as session:
                try:
                    output = session.feed_run(candidate + "\nnewest(" + repr(versions) + ")")
                except Exception:
                    continue
                ok += output == expected
        return {"cases_passed":ok, "cases":len(CASES), "file_changed":candidate != INITIAL,
                "caller_preserved":(work/"updater.py").read_text(encoding="utf-8") == CALLER}
    _, meta = await chat(
        "我们应用的版本更新提示有 bug：已有 1.9.0 时，发布了 1.10.0 却收不到更新。"
        "请先查看工作区已有的 versions.py 和 updater.py，直接修复 versions.py。"
        "输入均为合法 SemVer 2.0.0 版本，按规范比较主次版本和预发布标识，忽略构建元数据。"
        "优先级相同保留首个原字符串，空列表仍返回 None。保留调用方接口，不加依赖，不用 shell。",
        fixture={"versions.py":INITIAL,"updater.py":CALLER}, writable="versions.py", collect=collect)
    passed = meta["cases_passed"] == len(CASES) and meta["file_changed"] and meta["caller_preserved"]
    return {**meta, "status":"pass" if passed else "fail"}
