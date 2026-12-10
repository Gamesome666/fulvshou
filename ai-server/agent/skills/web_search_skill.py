from agent.skills.base import BaseSkill


class WebSearchSkill(BaseSkill):
    name = "web_search"
    description = "联网检索与用户问题相关的最新公开信息（通义千问 enable_search）"

    def run(self, query: str, context: dict) -> str:
        llm = context.get("llm")
        if not llm:
            return "（未配置大模型，无法联网检索）"
        try:
            from agent.web_search import retrieve_web_context

            return retrieve_web_context(query, llm)
        except Exception as e:
            return f"联网检索失败：{e}"
