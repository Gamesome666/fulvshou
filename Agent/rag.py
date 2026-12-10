"""本地知识库 RAG 检索。

使用标准库实现 BM25，中文按单字与相邻双字切分，拉丁字母按词切分。
语料放在 Agent/knowledge/*.jsonl，每行至少含 id 与 text。
不依赖向量数据库与第三方检索包。
"""

import json
import math
import re
from collections import Counter
from pathlib import Path

import config

CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = [m.group() for m in LATIN.finditer(lowered)]
    chars = []
    for ch in lowered:
        if CJK.match(ch):
            chars.append(ch)
        elif ch.isdigit():
            tokens.append(ch)
    tokens.extend(chars)
    tokens.extend(chars[i] + chars[i + 1] for i in range(len(chars) - 1))
    return tokens


class Collection:
    def __init__(self, name: str, path: Path):
        self.name = name
        self.path = path
        self.docs: list[dict] = []
        self.doc_tokens: list[Counter] = []
        self.doc_len: list[int] = []
        self.df: Counter = Counter()
        self.avgdl = 0.0
        self._load()

    def _load(self) -> None:
        for number, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                doc = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{self.path.name} 第 {number} 行不是合法 JSON: {exc}") from exc
            if "id" not in doc or "text" not in doc:
                raise ValueError(f"{self.path.name} 第 {number} 行缺少 id 或 text 字段")
            doc.setdefault("tags", [])
            doc.setdefault("meta", {})
            searchable = " ".join(
                [doc["text"], " ".join(doc["tags"])]
                + [str(v) for v in doc["meta"].values()]
                + [str(v) for k, v in doc.items() if k in ("source", "name", "title", "region", "category")]
            )
            counter = Counter(tokenize(searchable))
            self.docs.append(doc)
            self.doc_tokens.append(counter)
            self.doc_len.append(sum(counter.values()))
            self.df.update(counter.keys())
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 1.0

    def _idf(self, token: str) -> float:
        n = len(self.docs)
        df = self.df.get(token, 0)
        return max(0.01, math.log(1.0 + (n - df + 0.5) / (df + 0.5)))

    def search(self, query: str, top_k: int | None = None) -> list[dict]:
        k = top_k or config.RAG_TOP_K
        q_tokens = Counter(tokenize(query))
        scores: list[tuple[float, int]] = []
        k1, b = 1.5, 0.75
        for idx, doc_counter in enumerate(self.doc_tokens):
            length = self.doc_len[idx] or 1
            score = 0.0
            for token, qtf in q_tokens.items():
                tf = doc_counter.get(token, 0)
                if not tf:
                    continue
                numerator = tf * (k1 + 1)
                denominator = tf + k1 * (1 - b + b * length / self.avgdl)
                score += self._idf(token) * numerator / denominator * min(qtf, 2)
            if score > 0:
                scores.append((score, idx))
        scores.sort(key=lambda item: item[0], reverse=True)
        hits = []
        for score, idx in scores[:k]:
            doc = self.docs[idx]
            hits.append(
                {
                    "id": doc["id"],
                    "score": round(score, 3),
                    "text": doc["text"],
                    "collection": self.name,
                    **{key: doc[key] for key in ("tags", "meta", "source", "mandarin", "region", "name", "category", "relation", "caution", "title", "content", "question", "answer", "section") if key in doc},
                }
            )
        return hits

    def all_docs(self) -> list[dict]:
        return list(self.docs)


class KnowledgeBase:
    def __init__(self, directory: Path | None = None):
        self.directory = directory or config.KNOWLEDGE_DIR
        self.collections: dict[str, Collection] = {}
        for path in sorted(self.directory.glob("*.jsonl")):
            self.collections[path.stem] = Collection(path.stem, path)

    def names(self) -> list[str]:
        return sorted(self.collections)

    def stats(self) -> dict:
        return {name: len(col.docs) for name, col in self.collections.items()}

    def search(self, collection: str, query: str, top_k: int | None = None) -> list[dict]:
        col = self.collections.get(collection)
        if not col:
            return []
        return col.search(query, top_k)

    def docs(self, collection: str) -> list[dict]:
        col = self.collections.get(collection)
        return col.all_docs() if col else []


def format_hits(hits: list[dict], limit: int = 3) -> str:
    if not hits:
        return "零命中"
    parts = [f"{hit['id']} 分值{hit['score']}" for hit in hits[:limit]]
    return "、".join(parts)
