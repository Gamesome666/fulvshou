"""轻量向量数据库。

不依赖第三方向量库与外部 embedding 服务，使用本地特征哈希向量（hashing trick）
把中文单字/双字与拉丁词映射到固定维度，做余弦相似度检索。
数据以 JSONL 落盘，服务重启后自动加载，用于长期记忆（用户画像沉淀）与语义检索。
"""

from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from typing import Iterable

DIM = 512


def _hash_token(token: str) -> tuple[int, float]:
    # 稳定哈希（不用内置 hash，避免进程间随机化）
    h = 2166136261
    for ch in token:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    idx = h % DIM
    sign = 1.0 if (h >> 16) & 1 else -1.0
    return idx, sign


def _tokens(text: str) -> Iterable[str]:
    text = (text or "").lower()
    latin = []
    cur = []
    cjk = []
    for ch in text:
        if "a" <= ch <= "z" or ch.isdigit():
            cur.append(ch)
        else:
            if cur:
                latin.append("".join(cur))
                cur = []
            if "\u4e00" <= ch <= "\u9fff":
                cjk.append(ch)
    if cur:
        latin.append("".join(cur))
    yield from latin
    yield from cjk
    for i in range(len(cjk) - 1):
        yield cjk[i] + cjk[i + 1]


def embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    for token in _tokens(text):
        idx, sign = _hash_token(token)
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class VectorCollection:
    """一个命名向量集合，持久化到 <dir>/<name>.jsonl。"""

    def __init__(self, name: str, path: Path):
        self.name = name
        self.path = path
        self._items: list[dict] = []  # {id, text, meta, vector}
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "vector" not in item and "text" in item:
                item["vector"] = embed(item["text"])
            self._items.append(item)

    def _append_disk(self, item: dict) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")

    def add(self, id: str, text: str, meta: dict | None = None) -> dict:
        item = {"id": id, "text": text, "meta": meta or {}, "vector": embed(text)}
        with self._lock:
            # 同 id 覆盖
            self._items = [it for it in self._items if it.get("id") != id]
            self._items.append(item)
            self._rewrite_disk()
        return {"id": id}

    def upsert_many(self, records: list[dict]) -> int:
        with self._lock:
            ids = {r["id"] for r in records}
            self._items = [it for it in self._items if it.get("id") not in ids]
            for r in records:
                self._items.append(
                    {"id": r["id"], "text": r["text"], "meta": r.get("meta", {}), "vector": embed(r["text"])}
                )
            self._rewrite_disk()
        return len(records)

    def _rewrite_disk(self) -> None:
        tmp = self.path.with_suffix(".jsonl.tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            for it in self._items:
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
        tmp.replace(self.path)

    def search(self, query: str, top_k: int = 5, min_score: float = 0.0, filter_meta: dict | None = None) -> list[dict]:
        qv = embed(query)
        scored = []
        for it in self._items:
            if filter_meta and any(it.get("meta", {}).get(k) != v for k, v in filter_meta.items()):
                continue
            score = cosine(qv, it["vector"])
            if score > min_score:
                scored.append((score, it))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for score, it in scored[:top_k]:
            out.append({"id": it["id"], "text": it["text"], "meta": it.get("meta", {}), "score": round(score, 4)})
        return out

    def all(self) -> list[dict]:
        return [{"id": it["id"], "text": it["text"], "meta": it.get("meta", {})} for it in self._items]

    def count(self) -> int:
        return len(self._items)

    def delete(self, id: str) -> bool:
        with self._lock:
            before = len(self._items)
            self._items = [it for it in self._items if it.get("id") != id]
            self._rewrite_disk()
        return len(self._items) < before


class VectorMemory:
    """多个向量集合的容器，按名称路由。"""

    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self._collections: dict[str, VectorCollection] = {}

    def collection(self, name: str) -> VectorCollection:
        if name not in self._collections:
            self._collections[name] = VectorCollection(name, self.directory / f"{name}.jsonl")
        return self._collections[name]

    def names(self) -> list[str]:
        return sorted(self._collections)

    def stats(self) -> dict:
        return {name: col.count() for name, col in self._collections.items()}