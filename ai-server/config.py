import os
from dotenv import load_dotenv

load_dotenv()

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-plus")
AI_SERVER_PORT = int(os.getenv("AI_SERVER_PORT", "8000"))
AI_SERVER_HOST = os.getenv("AI_SERVER_HOST", "0.0.0.0")
HEALTH_API_BASE = os.getenv("HEALTH_API_BASE", "http://192.168.20.136:3000")
QWEN_ENABLE_SEARCH = os.getenv("QWEN_ENABLE_SEARCH", "true").lower() in ("1", "true", "yes")
MAX_REACT_STEPS = int(os.getenv("MAX_REACT_STEPS", "6"))
MEMORY_DB_PATH = os.getenv("MEMORY_DB_PATH", os.path.join(os.path.dirname(__file__), "data", "memory.db"))
