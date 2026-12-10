"""提示词装载。系统提示词由 Agent/prompts 下的 Markdown 文件拼装。"""

from pathlib import Path

import config

INTENT_PROMPT_KEYS = {
    "chat": "daily",
    "dialect": "dialect",
    "vision": "vision",
    "daily": "daily",
}


def load_prompt(key: str) -> str:
    filename = config.PROMPT_FILES.get(key)
    if not filename:
        raise ValueError(f"未知提示词标识: {key}")
    path: Path = config.PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"缺少提示词文件: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"提示词文件为空: {path}")
    return text


def build_system_prompt(intent: str = "chat") -> str:
    keys = ["boundary", "cto", INTENT_PROMPT_KEYS.get(intent, "daily")]
    blocks = [load_prompt(key) for key in keys]
    blocks.append("交付前自检按 90_验收标准.md 的 AC-11、AC-12 执行，回答需带依据与就医提示。")
    return "\n\n".join(blocks)


def prompt_manifest() -> dict:
    result = {}
    for key, filename in config.PROMPT_FILES.items():
        path: Path = config.PROMPTS_DIR / filename
        result[key] = {
            "file": filename,
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
        }
    return result
