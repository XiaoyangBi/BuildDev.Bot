"""KoreAgent Next 记忆向量检索层。

[INPUT]: 依赖 .database 的 Database；依赖 .util 的 loads；依赖 httpx 的 AsyncClient；依赖标准库 hashlib、json、math、re、typing
[OUTPUT]: 导出 EmbeddingAdapter、OpenAIEmbeddingAdapter、MemorySearch
[POS]: 记忆检索层。MemorySearch 合并 FTS 与向量排名，并报告命中路径和候选数量。memory.py 按上下文预算作最终选择。它不生成记忆内容。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from typing import Protocol

import httpx

from .database import Database
from .util import loads


class EmbeddingAdapter(Protocol):
    @property
    def model_name(self) -> str: ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class OpenAIEmbeddingAdapter:
    """Independent OpenAI-compatible embedding endpoint; chat model settings are not reused."""

    def __init__(self, *, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model

    async def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.base_url}/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model_name, "input": list(texts)},
            )
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda item: item["index"])
            if len(data) != len(texts):
                raise ValueError("Embedding response length mismatch")
            return [[float(value) for value in item["embedding"]] for item in data]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        result: list[list[float]] = []
        for start in range(0, len(texts), 16):
            result.extend(await self._embed(texts[start : start + 16]))
        return result

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([text]))[0]


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    norm_left = math.sqrt(sum(value * value for value in left))
    norm_right = math.sqrt(sum(value * value for value in right))
    if not norm_left or not norm_right:
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (norm_left * norm_right)


# The FTS trigram tokenizer treats a whole unspaced Chinese question as one phrase.
# Rank overlapping character pairs/triples only within reviewed, accessible records.
_CJK_WORDS = re.compile(r"[\u3400-\u9fff]{2,}")
_CJK_FILLERS = re.compile(r"什么|怎么|怎样|如何|哪些|哪个|是否|有没有|应该|可以|请问|记得|平时|需要|目前|最近|比较|合适|[的了吗呢你我]")


def cjk_terms(text: str) -> set[str]:
    words = _CJK_WORDS.findall(_CJK_FILLERS.sub(" ", text[:160]))
    return {word[n:n+size] for word in words for size in (2, 3) for n in range(len(word)-size+1)}


def cjk_matches(query: str, reviewed: list[dict], *, limit: int | None = 30) -> list[str]:
    grams = cjk_terms(query)
    if not grams or not reviewed:
        return []
    # For a named subject followed by a question about time, place or price,
    # matching just the predicate can surface an unrelated deadline or amount.
    subject = re.split(r"何时|什么时候|在哪[里儿]|价格是多少|值多少钱|要多久", query[:160], maxsplit=1)
    anchors = set()
    if len(subject) == 2:
        for word in _CJK_WORDS.findall(_CJK_FILLERS.sub(" ",subject[0])):
            if len(word) >= 3:
                anchors.update(word[i:i+2] for i in range(len(word)-1))
    hits = {}
    for item in reviewed:
        text = "\n".join(str(item.get(key) or "") for key in ("title","summary","content"))
        if anchors and not any(anchor in text for anchor in anchors):
            continue
        hits[item["id"]] = {g for g in grams if g in text}
    weights = {}
    for gram in grams:
        frequency = sum(gram in group for group in hits.values())
        weights[gram] = (len(gram)-1) * math.log1p((len(reviewed)-frequency+.5)/(frequency+.5))
    order = sorted(hits, key=lambda key: -sum(weights[g] for g in sorted(hits[key])))
    return [key for key in order if hits[key]][:limit]


class MemorySearch:
    def __init__(self, db: Database, embedding: EmbeddingAdapter | None = None):
        self.db = db
        self.embedding = embedding

    async def rebuild(self) -> None:
        """The FTS table is disposable; rebuild it from reviewed active records."""
        rows = await self.db.fetchall("SELECT data_json FROM memories WHERE status='active'")
        async with self.db.connect() as db:
            await db.execute("DELETE FROM memories_fts")
            for row in rows:
                memory = loads(row["data_json"], {})
                if memory.get("review"):
                    await db.execute(
                        "INSERT INTO memories_fts(id,title,summary,content) VALUES(?,?,?,?)",
                        (memory["id"], memory.get("title", ""), memory.get("summary", ""), memory.get("content", "")),
                    )
            await db.execute("DELETE FROM memory_vectors WHERE id NOT IN (SELECT id FROM memories WHERE status='active')")
            await db.commit()

    async def sync(self, memory: dict) -> None:
        async with self.db.connect() as db:
            await db.execute("DELETE FROM memories_fts WHERE id=?", (memory["id"],))
            if memory.get("status") == "active" and memory.get("review"):
                await db.execute(
                    "INSERT INTO memories_fts(id,title,summary,content) VALUES(?,?,?,?)",
                    (memory["id"], memory.get("title", ""), memory.get("summary", ""), memory.get("content", "")),
                )
            else:
                await db.execute("DELETE FROM memory_vectors WHERE id=?", (memory["id"],))
            await db.commit()

    async def recall_report(self, query: str, *, candidate_limit: int = 60, scope_keys: tuple[str, ...] = ()) -> dict:
        """Return ranked reviewed memories and the retrieval paths that found them."""
        query = query.strip()[:1600]
        if not query:
            rows = await self.db.fetchall("SELECT data_json FROM memories WHERE status='active'")
            reviewed = sum(1 for row in rows if loads(row["data_json"], {}).get("review"))
            return {
                "matches": [],
                "reviewed_active_count": reviewed,
                "matched_count": 0,
                "unmatched_count": reviewed,
                "fts_match_count": 0,
                "vector_match_count": 0,
            }
        # Quoted terms prevent FTS syntax in user text from becoming a MATCH expression.
        all_terms = re.findall(r"\w+", query.casefold())[:32]
        terms = [term for term in all_terms if len(term) >= 3][:24]
        short_terms = [term for term in all_terms if len(term) == 2][:8]
        fts_ids: list[str] = []
        if terms:
            match = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
            try:
                rows = await self.db.fetchall(
                    "SELECT id FROM memories_fts WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT 30",
                    (match,),
                )
                fts_ids = [row["id"] for row in rows]
            except Exception:
                # Old SQLite builds may lack trigram FTS; vector search can still work.
                pass
        for term in short_terms:
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            rows = await self.db.fetchall(
                "SELECT id FROM memories_fts WHERE title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\' "
                "OR content LIKE ? ESCAPE '\\' LIMIT 30",
                (f"%{escaped}%",) * 3,
            )
            fts_ids.extend(row["id"] for row in rows if row["id"] not in fts_ids)
        vector_ids: list[str] = []
        if self.embedding:
            try:
                await self._ensure_vectors()
                query_vector = await self.embedding.embed_query(query)
                rows = await self.db.fetchall("SELECT id,vector_json FROM memory_vectors WHERE model=?", (self.embedding.model_name,))
                ranked = sorted(
                    ((row["id"], _cosine(query_vector, json.loads(row["vector_json"]))) for row in rows),
                    key=lambda item: item[1], reverse=True,
                )
                vector_ids = [memory_id for memory_id, score in ranked[:30] if score >= 0.25]
            except (httpx.HTTPError, ValueError, KeyError, TypeError, OSError):
                # Embedding outages must not interrupt a Run.
                pass
        scores: dict[str, float] = {}
        sources: dict[str, set[str]] = {}
        for source, ids in (("fts", fts_ids), ("vector", vector_ids)):
            for rank, memory_id in enumerate(ids, 1):
                scores[memory_id] = scores.get(memory_id, 0.0) + 1.0 / (60 + rank)
                sources.setdefault(memory_id, set()).add(source)
        rows = await self.db.fetchall("SELECT data_json FROM memories WHERE status='active' ORDER BY updated_at DESC")
        reviewed = [
            item for row in rows if (item := loads(row["data_json"], {})).get("review")
            and (not item.get("scope_key") or item["scope_key"] in scope_keys)
        ]
        for rank, memory_id in enumerate(cjk_matches(query, reviewed), 1):
            scores[memory_id] = scores.get(memory_id, 0) + 1 / (60 + rank)
            sources.setdefault(memory_id, set()).add("cjk")
        # Explicitly confirmed project conventions also apply when the question uses different words.
        for item in reviewed:
            if item.get("scope_key") in scope_keys:
                scores[item["id"]] = scores.get(item["id"], 0) + 1 / 61
                sources.setdefault(item["id"], set()).add("project_scope")
        matched = [item for item in reviewed if item.get("id") in scores]
        ranked = sorted(matched, key=lambda item: -scores[item["id"]])
        return {
            "matches": [
                {
                    "memory": item,
                    "score": round(scores[item["id"]], 8),
                    "matched_by": sorted(sources[item["id"]]),
                }
                for item in ranked[: max(1, min(candidate_limit, 60))]
            ],
            "reviewed_active_count": len(reviewed),
            "matched_count": len(matched),
            "unmatched_count": max(0, len(reviewed) - len(matched)),
            "fts_match_count": len(set(fts_ids)),
            "vector_match_count": len(set(vector_ids)),
        }

    async def recall(self, query: str, *, limit: int = 5) -> list[dict]:
        report = await self.recall_report(query, candidate_limit=60)
        return [item["memory"] for item in report["matches"][: max(0, limit)]]

    async def _ensure_vectors(self) -> None:
        assert self.embedding is not None
        rows = await self.db.fetchall("SELECT data_json FROM memories WHERE status='active'")
        stored = {
            row["id"]: row for row in await self.db.fetchall("SELECT id,model,content_hash FROM memory_vectors")
        }
        pending = []
        for row in rows:
            memory = loads(row["data_json"], {})
            if not memory.get("review"):
                continue
            content = "\n".join(str(memory.get(key) or "") for key in ("title", "summary", "content"))[:12000]
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            indexed = stored.get(memory["id"])
            if not indexed or indexed["model"] != self.embedding.model_name or indexed["content_hash"] != digest:
                pending.append((memory["id"], content, digest))
        for start in range(0, len(pending), 16):
            batch = pending[start : start + 16]
            vectors = await self.embedding.embed_documents([item[1] for item in batch])
            if len(vectors) != len(batch):
                raise ValueError("Embedding response length mismatch")
            async with self.db.connect() as db:
                for (memory_id, _, digest), vector in zip(batch, vectors, strict=True):
                    await db.execute(
                        "INSERT INTO memory_vectors(id,model,content_hash,vector_json) VALUES(?,?,?,?) "
                        "ON CONFLICT(id) DO UPDATE SET model=excluded.model,content_hash=excluded.content_hash,vector_json=excluded.vector_json",
                        (memory_id, self.embedding.model_name, digest, json.dumps(vector)),
                    )
                await db.commit()
