"""管理员认证与画像分析。

账号信息持久化到 Agent/data/admin.json。首次运行用 .env 的默认账号初始化。
密码用 salted SHA-256 存储，不存明文。登录发放内存令牌（重启失效）。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

import config

DATA_DIR = config.BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ADMIN_FILE = DATA_DIR / "admin.json"

DEFAULT_USER = os.getenv("ADMIN_USERNAME", "admin").strip() or "admin"
DEFAULT_PASS = os.getenv("ADMIN_PASSWORD", "admin123").strip() or "admin123"


def _hash(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


class AdminStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._tokens: dict[str, dict] = {}  # token -> {user, exp}
        self.accounts: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if ADMIN_FILE.exists():
            try:
                self.accounts = json.loads(ADMIN_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.accounts = {}
        if not self.accounts:
            self.create_user(DEFAULT_USER, DEFAULT_PASS, role="admin")

    def _persist(self) -> None:
        ADMIN_FILE.write_text(json.dumps(self.accounts, ensure_ascii=False, indent=2), encoding="utf-8")

    def create_user(self, username: str, password: str, role: str = "admin") -> dict:
        username = username.strip()
        if not username or not password:
            raise ValueError("用户名和密码不能为空")
        salt = secrets.token_hex(8)
        self.accounts[username] = {
            "username": username,
            "role": role,
            "salt": salt,
            "password_hash": _hash(password, salt),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._persist()
        return {"username": username, "role": role}

    def verify(self, username: str, password: str) -> bool:
        acc = self.accounts.get((username or "").strip())
        if not acc:
            return False
        return _hash(password, acc["salt"]) == acc["password_hash"]

    def login(self, username: str, password: str, ttl_seconds: int = 8 * 3600) -> str | None:
        if not self.verify(username, password):
            return None
        token = secrets.token_urlsafe(24)
        self._tokens[token] = {"user": username.strip(), "exp": time.time() + ttl_seconds}
        return token

    def check_token(self, token: str) -> str | None:
        rec = self._tokens.get(token)
        if not rec:
            return None
        if rec["exp"] < time.time():
            self._tokens.pop(token, None)
            return None
        return rec["user"]

    def logout(self, token: str) -> None:
        self._tokens.pop(token, None)

    def list_users(self) -> list[dict]:
        return [{"username": a["username"], "role": a["role"], "created_at": a.get("created_at", "")} for a in self.accounts.values()]