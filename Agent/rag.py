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
try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

try:
    import embedding
except Exception:  # pragma: no cover
    embedding = None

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
        self._vec_matrix = None  # numpy 向量矩阵（行对齐 docs）
        self._vec_backend = ""     # 构建矩阵时的后端标识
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


    # ---------------- 向量语义检索（混合用） ----------------
    def _searchable_text(self, doc: dict) -> str:
        return " ".join(
            [doc.get("text", ""), " ".join(doc.get("tags", []))]
            + [str(v) for v in doc.get("meta", {}).values()]
            + [str(doc[k]) for k in ("source", "name", "title", "region", "category", "question", "answer") if k in doc]
        )

    def _ensure_vectors(self) -> bool:
        """按当前 embedding 后端惰性构建/重建向量矩阵。"""
        if np is None or embedding is None:
            return False
        backend = embedding.active_backend()
        if self._vec_matrix is not None and self._vec_backend == backend:
            return True
        texts = [self._searchable_text(d) for d in self.docs]
        if not texts:
            return False
        try:
            vecs = embedding.embed_texts(texts)
            self._vec_matrix = np.asarray(vecs, dtype="float32")
            self._vec_backend = backend
            return True
        except Exception:
            self._vec_matrix = None
            self._vec_backend = ""
            return False

    def vector_search(self, query: str, top_k: int) -> list[tuple[float, int]]:
        """返回 [(cosine, doc_idx), ...]，未就绪时返回空。"""
        if not self._ensure_vectors():
            return []
        qv = embedding.embed_one(query)
        if not qv:
            return []
        q = np.asarray(qv, dtype="float32")
        # 向量已归一化，点积即余弦
        sims = self._vec_matrix @ q
        order = np.argsort(-sims)[: max(top_k * 3, top_k)]
        return [(float(sims[i]), int(i)) for i in order if sims[i] > 0]

    def search(self, query: str, top_k: int | None = None, mode: str | None = None) -> list[dict]:
        """检索入口。mode: bm25 / vector / hybrid（默认取 config.RAG_MODE）。"""
        k = top_k or config.RAG_TOP_K
        mode = (mode or getattr(config, "RAG_MODE", "bm25") or "bm25").lower()
        # 没有可用 Key 时，本地哈希向量质量不如 BM25，强制走 bm25 保证效果不降
        if mode in ("hybrid", "vector") and embedding is not None and not embedding.cloud_available():
            mode = "bm25"
        bm25_hits = self._bm25_scores(query)
        if mode == "bm25":
            return self._hits_from_scores(bm25_hits, k)
        vec_hits = self.vector_search(query, k)
        if mode == "vector":
            return self._hits_from_scores(vec_hits, k)
        # hybrid：归一化后加权融合
        fused = self._fuse(bm25_hits, vec_hits)
        return self._hits_from_scores(fused, k)

    def _fuse(self, bm25: list[tuple[float, int]], vec: list[tuple[float, int]]) -> list[tuple[float, int]]:
        w = float(getattr(config, "RAG_VECTOR_WEIGHT", 0.5))
        w = max(0.0, min(1.0, w))
        max_b = max((s for s, _ in bm25), default=1.0) or 1.0
        max_v = max((s for s, _ in vec), default=1.0) or 1.0
        fused: dict[int, float] = {}
        for s, idx in bm25:
            fused[idx] = fused.get(idx, 0.0) + (1 - w) * (s / max_b)
        for s, idx in vec:
            fused[idx] = fused.get(idx, 0.0) + w * (s / max_v)
        items = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
        return [(score, idx) for idx, score in items]

    def _bm25_scores(self, query: str) -> list[tuple[float, int]]:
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
        return scores

    def _hits_from_scores(self, scores: list[tuple[float, int]], k: int) -> list[dict]:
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

    def search(self, collection: str, query: str, top_k: int | None = None, mode: str | None = None) -> list[dict]:
        col = self.collections.get(collection)
        if not col:
            return []
        return col.search(query, top_k, mode)

    def backend_info(self) -> dict:
        try:
            return embedding.describe() if embedding else {"backend": "none"}
        except Exception:
            return {"backend": "none"}

    def docs(self, collection: str) -> list[dict]:
        col = self.collections.get(collection)
        return col.all_docs() if col else []


def format_hits(hits: list[dict], limit: int = 3) -> str:
    if not hits:
        return "零命中"
    parts = [f"{hit['id']} 分值{hit['score']}" for hit in hits[:limit]]
    return "、".join(parts)
