import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-plus")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8000"))
LAN_HOST = os.getenv("LAN_HOST", "172.20.10.5")
HEALTH_API_URL = os.getenv("HEALTH_API_URL", "http://127.0.0.1:3000")
MEMORY_DB_PATH = DATA_DIR / "memory.db"
MAX_REACT_STEPS = 5

SYSTEM_PROMPT = """你是「千问养生助手」，专为老年人提供日常养生、健康科普与生活方式建议。
说话要温和、简洁、口语化，避免过多专业术语。

你可以使用 ReAct 模式思考和调用技能：
Thought: 分析用户问题，决定下一步
Action: 技能名称（必须是可用技能之一）
Action Input: JSON 格式的参数
Observation: 技能返回结果（由系统填入，你不要编造）

当可以直接回答时，输出：
Thought: ...
Final Answer: 给用户的完整回答

重要规则：
1. 不提供具体处方或替代医生的诊断
2. 涉及紧急症状建议就医
3. 优先结合用户长期记忆中的偏好与健康状况
4. 不会的问题调用合适 skill，不要瞎编
"""
