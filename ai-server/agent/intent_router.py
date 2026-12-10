"""意图预筛选：仅拉取结构化数据（设备/记忆），养生问答交给 LLM+联网搜索"""

from agent.skills import registry

# 只预取「必须结构化」的数据；饮食/运动等交给千问联网检索，避免模板化回答
INTENT_RULES = [
    (["心率", "血氧", "设备", "监测", "数据", "hearttest", "结合"], "device_status"),
    (["记住", "我叫", "我有"], "save_memory"),
    (["回忆", "之前说过", "你还记得"], "recall_memory"),
]


def match_skills(message: str) -> list[str]:
    matched = []
    for keywords, skill_name in INTENT_RULES:
        if any(k in message for k in keywords):
            if skill_name not in matched:
                matched.append(skill_name)
    return matched


def prefetch(message: str, context: dict) -> list[tuple[str, str]]:
    results = []
    for skill_name in match_skills(message):
        skill = registry.get(skill_name)
        if skill:
            obs = skill.run(message, context)
            results.append((skill_name, obs))
    return results


def format_skill_only_answer(message: str, prefetch_results: list[tuple[str, str]]) -> str:
    _ = message, prefetch_results
    return (
        "您好，我是小花。当前**未配置通义千问 API Key**，无法调用大模型和联网搜索，"
        "因此不能给出精准、个性化的回答。\n\n"
        "请按以下步骤配置：\n"
        "1. 进入 `fulvshou/ai-server`\n"
        "2. 复制 `.env.example` 为 `.env`\n"
        "3. 填入 `DASHSCOPE_API_KEY=sk-你的密钥`（在 dashscope.console.aliyun.com 获取）\n"
        "4. 重启：`python main.py`\n\n"
        "配置完成后，我会**联网检索 + 结合您的心率血氧**生成准确回答。"
    )
