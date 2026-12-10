"""文本向量化服务。

双通道设计：
1. 有 DashScope Key 时，调用云端 text-embedding-v3 得到真正语义向量；
2. 没 Key（或云端失败）时，退回本地特征哈希向量，保证永远可运行、离线可用。

对外只暴露 embed_texts / embed_one / describe，调用方无需关心用哪条通道。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import config

try:
    import vector_store  # 本地哈希向量作为兜底
except Exception:  # pragma: no cover
    vector_store = None


_CLOUD_OK = None  # 惰性探测结果：True 云端可用 / False 不可用 / None 未探测
_LAST_ERROR = ""


def _local_embed(text: str) -> list[float]:
    if vector_store is not None:
        return vector_store.embed(text)
    # 极端兜底：全零向量
    return [0.0] * config.EMBEDDING_DIM


def _cloud_embed_batch(texts: list[str]) -> list[list[float]] | None:
    """调用 DashScope 兼容模式 embeddings 接口，失败返回 None。"""
    global _LAST_ERROR
    payload = json.dumps(
        {"model": config.EMBEDDING_MODEL, "input": texts, "encoding_format": "float"},
        ensure_ascii=False,
    ).encode("utf-8")
    url = f"{config.LLM_BASE_URL}/embeddings"
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.DASHSCOPE_API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT_S + 10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        _LAST_ERROR = f"嵌入接口状态码 {exc.code}"
        return None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _LAST_ERROR = f"嵌入接口不可达 {type(exc).__name__}"
        return None
    except json.JSONDecodeError:
        _LAST_ERROR = "嵌入接口响应非 JSON"
        return None
    rows = data.get("data") or []
    if len(rows) != len(texts):
        _LAST_ERROR = "嵌入接口返回条数不匹配"
        return None
    # 兼容 OpenAI 风格：按 index 排序
    try:
        rows = sorted(rows, key=lambda r: r.get("index", 0))
        return [list(map(float, r["embedding"])) for r in rows]
    except (KeyError, TypeError, ValueError):
        _LAST_ERROR = "嵌入接口返回结构异常"
        return None


def _normalize(vec: list[float]) -> list[float]:
    import math

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cloud_available() -> bool:
    """判定云端嵌入是否可用。仅依据是否配置了可用 Key，真正失败会在调用时回退。"""
    return config.has_usable_key()


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量向量化。云端可用则用云端并归一化；否则本地哈希。"""
    if not texts:
        return []
    if cloud_available():
        vecs = _cloud_embed_batch(texts)
        if vecs is not None:
            return [_normalize(v) for v in vecs]
        # 云端失败，落到本地
    return [_normalize(_local_embed(t)) for t in texts]


def embed_one(text: str) -> list[float]:
    vecs = embed_texts([text])
    return vecs[0] if vecs else []


def active_backend() -> str:
    return "dashscope-" + config.EMBEDDING_MODEL if cloud_available() else "local-hash"


def describe() -> dict:
    return {
        "backend": active_backend(),
        "cloud": cloud_available(),
        "model": config.EMBEDDING_MODEL,
        "dim_cloud": config.EMBEDDING_DIM,
        "last_error": _LAST_ERROR,
    }