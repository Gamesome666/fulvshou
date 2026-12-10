from agent.skills.base import BaseSkill


class SaveMemorySkill(BaseSkill):
    name = "save_memory"
    description = "将用户的重要信息（如姓名、病史、偏好）存入长期记忆"

    def run(self, query: str, context: dict) -> str:
        memory = context.get("memory")
        user_id = context.get("user_id", "default")
        if not memory or not query.strip():
            return "没有可保存的内容"
        memory.add_fact(user_id, query.strip(), category="user_profile")
        return f"已记住：{query.strip()}"


class RecallMemorySkill(BaseSkill):
    name = "recall_memory"
    description = "从长期记忆中检索用户过往信息"

    def run(self, query: str, context: dict) -> str:
        memory = context.get("memory")
        user_id = context.get("user_id", "default")
        if not memory:
            return "记忆服务不可用"
        facts = memory.search_facts(user_id, keyword=query.strip(), limit=5)
        if not facts:
            facts = memory.search_facts(user_id, limit=5)
        if not facts:
            return "暂无相关长期记忆"
        return "\n".join(f"- {f['fact']}" for f in facts)
