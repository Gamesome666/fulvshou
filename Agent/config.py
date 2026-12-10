"""福禄寿 AI 助手配置。

密钥只从 Agent/.env 读取。源码里不出现任何密钥字面量。
python-dotenv 未安装时回退到标准库解析，保证验收脚本可直接运行。
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
PROMPTS_DIR = BASE_DIR / "prompts"
KNOWLEDGE_DIR = BASE_DIR / "knowledge"


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=path, override=False)
        return
    except ImportError:
        pass
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(ENV_FILE)


def _str(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def _int(key: str, default: int) -> int:
    try:
        return int(_str(key, str(default)))
    except ValueError:
        return default


DASHSCOPE_API_KEY = _str("DASHSCOPE_API_KEY")
LLM_BASE_URL = _str("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").rstrip("/")
QWEN_MODEL = _str("QWEN_MODEL", "qwen-plus")
QWEN_VL_MODEL = _str("QWEN_VL_MODEL", "qwen-vl-max-latest")
ASR_MODEL = _str("ASR_MODEL", "paraformer-v2")
ASR_PROVIDER = _str("ASR_PROVIDER", "auto")
VOSK_MODEL_DIR = _str("VOSK_MODEL_DIR", "models/vosk-model-small-cn-0.22")
ASR_GRAMMAR_LIMIT = _int("ASR_GRAMMAR_LIMIT", 40)

AGENT_HOST = _str("AGENT_HOST", "0.0.0.0")
AGENT_PORT = _int("AGENT_PORT", 8001)
HEALTH_API_BASE = _str("HEALTH_API_BASE", "http://127.0.0.1:3000").rstrip("/")

MCP_SERVER_URL = _str("MCP_SERVER_URL")
MCP_SERVER_TOKEN = _str("MCP_SERVER_TOKEN")
MCP_SERVER_COMMAND = _str("MCP_SERVER_COMMAND")
MCP_TIMEOUT_MS = _int("MCP_TIMEOUT_MS", 8000)

RAG_TOP_K = _int("RAG_TOP_K", 3)
# RAG 检索模式：hybrid（BM25+向量混合） / bm25（纯关键词） / vector（纯语义）
RAG_MODE = _str("RAG_MODE", "hybrid").lower()
# 向量嵌入模型（DashScope）。没 Key 时自动退回本地哈希向量。
EMBEDDING_MODEL = _str("EMBEDDING_MODEL", "text-embedding-v3")
EMBEDDING_DIM = _int("EMBEDDING_DIM", 1024)
# 混合检索：向量得分与 BM25 得分的融合权重（0~1，越大越偏语义）
RAG_VECTOR_WEIGHT = float(_str("RAG_VECTOR_WEIGHT", "0.5"))
STEP_PACE_MS = _int("STEP_PACE_MS", 120)
LLM_TIMEOUT_S = _int("LLM_TIMEOUT_S", 30)

# DeepAgent 与记忆
DEEPAGENT_MAX_STEPS = _int("DEEPAGENT_MAX_STEPS", 4)
SHORT_TERM_LIMIT = _int("SHORT_TERM_LIMIT", 20)
# admin 默认账号（首次启动初始化，之后以 data/admin.json 为准）
ADMIN_USERNAME = _str("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = _str("ADMIN_PASSWORD", "admin123")

PROMPT_FILES = {
    "boundary": "00_角色与规则边界.md",
    "cto": "10_CTO思维链.md",
    "dialect": "20_方言识别.md",
    "vision": "30_拍照识物.md",
    "daily": "40_每日养生推荐.md",
    "acceptance": "90_验收标准.md",
}

PLACEHOLDER_KEY_MARKERS = ("please-replace", "your-key", "your-own-key", "xxxx", "example")


def is_placeholder_key(value: str = "") -> bool:
    key = (value or DASHSCOPE_API_KEY).strip()
    if not key:
        return True
    return any(marker in key.lower() for marker in PLACEHOLDER_KEY_MARKERS)


def has_usable_key() -> bool:
    return bool(DASHSCOPE_API_KEY) and not is_placeholder_key(DASHSCOPE_API_KEY)


def mask(value: str) -> str:
    if not value:
        return "未配置"
    return value[:3] + "***" + value[-2:]


OFFLINE_MODE = not has_usable_key()
