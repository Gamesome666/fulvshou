"""通义千问联网检索（供 ReAct Skill 调用）"""

from agent.qwen_client import QwenClient

SEARCH_SYSTEM = """你是信息检索助手。请结合联网搜索，提取与用户问题**直接相关**的要点。
- 只输出 3～6 条与问题直接相关的要点
- 优先权威健康科普来源
- 不要编造；找不到则说明未找到可靠资料
- 简体中文"""


def retrieve_web_context(query: str, llm: QwenClient | None = None) -> str:
    client = llm or QwenClient()
    messages = [
        {"role": "system", "content": SEARCH_SYSTEM},
        {"role": "user", "content": f"用户问题：{query}\n\n请检索并整理直接相关的要点。"},
    ]
    return client.chat(messages, temperature=0.2, enable_search=True, forced_search=True)
