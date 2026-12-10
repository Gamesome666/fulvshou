"""记忆系统：短期记忆 + 用户画像 + 长期记忆。

- 短期记忆：滑动窗口会话历史（内存，重启清空）。
- 用户画像：结构化字段（姓名/年龄/慢病/忌口/方言偏好/关注点），随交互增量更新。
- 长期记忆：把重要事实与画像快照写入向量数据库（Agent/data/vector/*.jsonl），
  通过语义检索在后续对话中召回。

画像与长期记忆落盘到 Agent/data，服务重启后保留。
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from datetime import date
from pathlib import Path

import config
from vector_store import VectorMemory

DATA_DIR = config.BASE_DIR / "data"
VECTOR_DIR = DATA_DIR / "vector"
PROFILE_DIR = DATA_DIR / "profiles"
for _d in (DATA_DIR, VECTOR_DIR, PROFILE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SHORT_TERM_LIMIT = 20
PROFILE_FIELDS = ("name", "age", "gender", "region", "dialect", "conditions", "allergies", "taboos", "interests", "notes")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class UserProfile:
    """单个用户的结构化画像，持久化为 JSON。"""

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.path = PROFILE_DIR / f"{user_id}.json"
        self.data: dict = {
            "user_id": user_id,
            "name": "",
            "age": None,
            "gender": "",
            "region": "",
            "dialect": "",
            "conditions": [],   # 慢病
            "allergies": [],    # 过敏源
            "taboos": [],       # 忌口/禁忌
            "interests": [],    # 关注话题
            "notes": "",
            "ask_count": 0,
            "top_topics": {},
            "created_at": _now(),
            "updated_at": _now(),
        }
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass

    def save(self) -> None:
        self.data["updated_at"] = _now()
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def observe(self, message: str, intent: str, entities: dict | None = None) -> None:
        """从单轮对话增量更新画像。"""
        self.data["ask_count"] = int(self.data.get("ask_count", 0)) + 1
        # 记录关注话题
        topic = intent if intent != "chat" else "general"
        top = self.data.setdefault("top_topics", {})
        top[topic] = int(top.get(topic, 0)) + 1
        # 从消息中抽取简单实体
        if entities:
            for key in ("age", "gender", "region", "dialect"):
                if entities.get(key) and not self.data.get(key):
                    self.data[key] = entities[key]
            for key in ("conditions", "allergies", "taboos", "interests"):
                val = entities.get(key)
                if val:
                    bucket = self.data.setdefault(key, [])
                    for v in (val if isinstance(val, list) else [val]):
                        v = str(v).strip()
                        if v and v not in bucket:
                            bucket.append(v)
        self.save()

    def summary_text(self) -> str:
        d = self.data
        parts = []
        if d.get("name"):
            parts.append(f"称呼{d['name']}")
        if d.get("age"):
            parts.append(f"{d['age']}岁")
        if d.get("gender"):
            parts.append(d["gender"])
        if d.get("region"):
            parts.append(f"地区{d['region']}")
        if d.get("dialect"):
            parts.append(f"常用方言{d['dialect']}")
        if d.get("conditions"):
            parts.append("慢病" + "、".join(d["conditions"]))
        if d.get("allergies"):
            parts.append("过敏" + "、".join(d["allergies"]))
        if d.get("taboos"):
            parts.append("忌口" + "、".join(d["taboos"]))
        if d.get("interests"):
            parts.append("关注" + "、".join(d["interests"]))
        return "；".join(parts) if parts else "暂无画像信息"


class MemoryManager:
    """统一记忆入口：短期会话 + 用户画像 + 长期向量记忆。"""

    def __init__(self):
        self._short: dict[str, deque] = {}
        self._profiles: dict[str, UserProfile] = {}
        self._lock = threading.Lock()
        self.vectors = VectorMemory(VECTOR_DIR)
        self.long_term = self.vectors.collection("long_term_memory")

    # ---------- 短期记忆 ----------
    def append_turn(self, session_id: str, role: str, text: str) -> None:
        with self._lock:
            dq = self._short.setdefault(session_id, deque(maxlen=SHORT_TERM_LIMIT))
            dq.append({"role": role, "text": (text or "")[:600], "ts": _now()})

    def short_block(self, session_id: str, limit: int = 6) -> str:
        turns = list(self._short.get(session_id, []))[-limit:]
        if not turns:
            return "无历史对话"
        return "\n".join(f"{t['role']}: {t['text']}" for t in turns)

    def short_turns(self, session_id: str) -> list[dict]:
        return list(self._short.get(session_id, []))

    # ---------- 用户画像 ----------
    def profile(self, user_id: str) -> UserProfile:
        if user_id not in self._profiles:
            self._profiles[user_id] = UserProfile(user_id)
        return self._profiles[user_id]

    # ---------- 长期记忆 ----------
    def remember(self, user_id: str, text: str, kind: str = "fact", extra: dict | None = None) -> dict:
        mem_id = f"{user_id}:{kind}:{int(time.time() * 1000)}"
        meta = {"user_id": user_id, "kind": kind, "ts": _now(), **(extra or {})}
        self.long_term.add(id=mem_id, text=text, meta=meta)
        return {"id": mem_id}

    def recall(self, user_id: str, query: str, top_k: int = 4) -> list[dict]:
        hits = self.long_term.search(query, top_k=top_k * 3, min_score=0.05)
        return [h for h in hits if h["meta"].get("user_id") == user_id][:top_k]

    def recall_block(self, user_id: str, query: str) -> str:
        hits = self.recall(user_id, query)
        if not hits:
            return "无相关长期记忆"
        return "\n".join(f"- {h['text']}" for h in hits)

    def forget(self, mem_id: str) -> bool:
        return self.long_term.delete(mem_id)

    def user_memories(self, user_id: str) -> list[dict]:
        return [it for it in self.long_term.all() if it["meta"].get("user_id") == user_id]

    # ---------- 画像快照沉淀 ----------
    def snapshot_profile(self, user_id: str) -> dict:
        """把当前画像写成一条长期记忆，便于跨会话召回。"""
        prof = self.profile(user_id)
        summary = prof.summary_text()
        return self.remember(user_id, f"用户画像快照：{summary}", kind="profile_snapshot")