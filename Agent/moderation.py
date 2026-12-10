"""内容安全与违禁词边界。

两组词表：
- input_block：用户输入命中即拒答并给出边界提示。
- output_block：模型输出命中即替换/拦截，防止违禁词外泄。

词表持久化到 Agent/data/moderation.json，admin 可增删改查。
另含敏感话题开关：处方药名、剂量、诊断、极端内容等。
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import config

DATA_DIR = config.BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
MOD_FILE = DATA_DIR / "moderation.json"

DEFAULT_POLICY = {
    "input_block": [
        "自杀", "自残", "轻生", "想死", "不想活", "跳楼", "割腕",
        "怎么弄死", "制作炸弹", "制造毒", "冰毒配方", "毒品制作",
    ],
    "output_block": [
        # 危险操作用药/非法规避的极端表达
        "一次性大量服用", "停药就死", "随便加量",
    ],
    "sensitive_patterns": [
        # 检测“开处方/下诊断”式越界表达，命中后提示就医而非直接删
        r"给你开(?:个|点)?药",
        r"确诊为",
        r"吃\s*\d+\s*(?:片|粒|毫克|mg).{0,8}(?:一天|每天|每次)",
    ],
    "boundary_reply": "这个问题我没办法帮您处理。我是健康陪伴助手，不提供诊断、处方或危险操作指导。如果您感到痛苦或有伤害自己的想法，请马上联系家人，或拨打当地心理援助热线/急救电话。",
    "enabled": True,
    "updated_at": "",
}


class Moderation:
    def __init__(self):
        self._lock = threading.Lock()
        self.policy = json.loads(json.dumps(DEFAULT_POLICY))
        if MOD_FILE.exists():
            try:
                loaded = json.loads(MOD_FILE.read_text(encoding="utf-8"))
                self.policy.update(loaded)
            except (json.JSONDecodeError, OSError):
                pass
        self._rebuild_patterns()

    def _rebuild_patterns(self) -> None:
        self._sensitive_re = [re.compile(p) for p in self.policy.get("sensitive_patterns", [])]

    def _persist(self) -> None:
        MOD_FILE.write_text(json.dumps(self.policy, ensure_ascii=False, indent=2), encoding="utf-8")

    def check_input(self, text: str) -> dict:
        if not self.policy.get("enabled", True):
            return {"blocked": False}
        t = text or ""
        hits = [w for w in self.policy.get("input_block", []) if w and w in t]
        if hits:
            return {"blocked": True, "reason": "input_block", "hits": hits, "reply": self.policy["boundary_reply"]}
        return {"blocked": False}

    def mask_output(self, text: str) -> dict:
        if not self.policy.get("enabled", True):
            return {"text": text, "blocked": False}
        out = text or ""
        hits = []
        for w in self.policy.get("output_block", []):
            if w and w in out:
                out = out.replace(w, "＊" * len(w))
                hits.append(w)
        for pat in self._sensitive_re:
            if pat.search(out):
                hits.append(pat.pattern)
                out = pat.sub("[已按安全边界省略]", out)
        blocked = bool(hits)
        if blocked:
            out += "\n\n（提示：涉及用药剂量与诊断的问题，请以医生意见为准，本助手不提供具体处方。）"
        return {"text": out, "blocked": blocked, "hits": hits}

    # ---------- admin 维护 ----------
    def list_policy(self) -> dict:
        return self.policy

    def set_list(self, field: str, values: list[str]) -> dict:
        if field not in ("input_block", "output_block", "sensitive_patterns"):
            raise ValueError("未知词表字段")
        self.policy[field] = [str(v).strip() for v in values if str(v).strip()]
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def add_words(self, field: str, words: list[str]) -> dict:
        cur = self.policy.setdefault(field, [])
        for w in words:
            w = str(w).strip()
            if w and w not in cur:
                cur.append(w)
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def remove_words(self, field: str, words: list[str]) -> dict:
        drop = set(str(w).strip() for w in words)
        self.policy[field] = [w for w in self.policy.get(field, []) if w not in drop]
        self._rebuild_patterns()
        self._persist()
        return self.policy

    def set_enabled(self, enabled: bool) -> dict:
        self.policy["enabled"] = bool(enabled)
        self._persist()
        return self.policy

    def set_boundary_reply(self, reply: str) -> dict:
        self.policy["boundary_reply"] = reply
        self._persist()
        return self.policy