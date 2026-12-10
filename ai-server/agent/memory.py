import json
import os
import sqlite3
import threading
from datetime import datetime

from config import MEMORY_DB_PATH


class MemoryStore:
    """长期记忆：会话历史 + 用户事实摘要"""

    def __init__(self, db_path: str = MEMORY_DB_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock, self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT DEFAULT 'default',
                    summary TEXT DEFAULT '',
                    updated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS long_term_facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT DEFAULT 'default',
                    fact TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    created_at TEXT NOT NULL
                );
                """
            )

    def ensure_session(self, session_id: str, user_id: str = "default"):
        now = datetime.utcnow().isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO sessions (session_id, user_id, summary, updated_at)
                VALUES (?, ?, '', ?)
                """,
                (session_id, user_id, now),
            )

    def add_message(self, session_id: str, role: str, content: str):
        now = datetime.utcnow().isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, content, now),
            )
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                (now, session_id),
            )

    def get_recent_messages(self, session_id: str, limit: int = 12):
        with self._lock, self._conn() as conn:
            rows = conn.execute(
                """
                SELECT role, content FROM messages
                WHERE session_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return list(reversed([dict(r) for r in rows]))

    def add_fact(self, user_id: str, fact: str, category: str = "general"):
        now = datetime.utcnow().isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO long_term_facts (user_id, fact, category, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, fact, category, now),
            )

    def search_facts(self, user_id: str = "default", keyword: str = "", limit: int = 8):
        with self._lock, self._conn() as conn:
            if keyword:
                rows = conn.execute(
                    """
                    SELECT fact, category, created_at FROM long_term_facts
                    WHERE user_id = ? AND fact LIKE ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (user_id, f"%{keyword}%", limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT fact, category, created_at FROM long_term_facts
                    WHERE user_id = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (user_id, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def update_summary(self, session_id: str, summary: str):
        now = datetime.utcnow().isoformat()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE sessions SET summary = ?, updated_at = ? WHERE session_id = ?",
                (summary, now, session_id),
            )

    def get_context_block(self, session_id: str, user_id: str = "default") -> str:
        facts = self.search_facts(user_id, limit=6)
        recent = self.get_recent_messages(session_id, limit=6)
        parts = []
        if facts:
            parts.append("【长期记忆】")
            for f in facts:
                parts.append(f"- ({f['category']}) {f['fact']}")
        if recent:
            parts.append("【近期对话】")
            for m in recent:
                parts.append(f"{m['role']}: {m['content'][:200]}")
        return "\n".join(parts)
