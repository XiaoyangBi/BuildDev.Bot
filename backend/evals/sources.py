"""Versioned public inputs. Download data only, never import benchmark code."""
import argparse
import hashlib
import tempfile
import urllib.request
from pathlib import Path

CACHE = Path(tempfile.gettempdir()) / "builddev-bot-public-benchmarks"
BFCL = "https://raw.githubusercontent.com/ShishirPatil/gorilla/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data/"
RETAIL = "https://raw.githubusercontent.com/sierra-research/tau-bench/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/retail/"
URLS = {
    "humaneval.gz": "https://raw.githubusercontent.com/openai/human-eval/b9453e8f1865df0a0057a1383767caa400acfbcf/data/HumanEval.jsonl.gz",
    "bfcl.jsonl": BFCL + "BFCL_v4_simple_python.json",
    "bfcl-answers.jsonl": BFCL + "possible_answer/BFCL_v4_simple_python.json",
    "irrelevance.jsonl": BFCL + "BFCL_v4_live_irrelevance.json",
    "longmem.json": "https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_oracle.json",
    "retail-tasks.py": RETAIL + "tasks_test.py",
    "products.json": RETAIL + "data/products.json",
    "orders.json": RETAIL + "data/orders.json",
}

def fetch(cache: Path):
    cache.mkdir(parents=True, exist_ok=True)
    for name, url in URLS.items():
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != DIGESTS[name]:
            raise ValueError(f"Checksum mismatch for {name}")
        (cache / name).write_bytes(data)
        print(name, digest)

DIGESTS = {
    "humaneval.gz": "b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef",
    "bfcl.jsonl": "82dd63ba502eb2520c6b5d1d9a5c4b590e03ff261565175561f6228a367d1991",
    "bfcl-answers.jsonl": "90cd5bc653690ee8e459b5b3f3fc9458606f7f3fcbf795bb51b7dc581f8c86dc",
    "irrelevance.jsonl": "6559fda2beaceb609a2cd2e504c65b4a56cb448e1ef88fddfd199e163d163349",
    "longmem.json": "821a2034d219ab45846873dd14c14f12cfe7776e73527a483f9dac095d38620c",
    "retail-tasks.py": "6f09468923c6cfb6162e94fe659264d6aee70816c18d51278fb4a581db7765a4",
    "products.json": "a9eabcc1a9742c5f5288c2779acce52b9308423383ed24706bbaf0889f762a0f",
    "orders.json": "2598a12586d28f2d6bd16bc86f4c800029b6af18e0abb5c475ef5c869c11ced1",
}

def checked(cache: Path, name: str) -> bytes:
    data = (cache / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"Checksum mismatch for {name}. Run python -m evals.sources")
    return data

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=CACHE)
    fetch(parser.parse_args().cache)
