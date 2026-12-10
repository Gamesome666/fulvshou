from agent.skills.base import BaseSkill

ELDERLY_TIPS = {
    "饮食": [
        "少盐少油，每日蔬菜不少于500克，适量优质蛋白（鱼、蛋、豆制品）。",
        "早餐要吃饱，晚餐宜清淡，避免睡前2小时大量进食。",
        "糖尿病患者需控制精制碳水，优选粗粮和杂豆。",
    ],
    "运动": [
        "建议每天温和活动30分钟，如散步、太极、八段锦，避免空腹剧烈运动。",
        "运动前热身5-10分钟，感到胸闷气短应立即停止并休息。",
        "关节不好者可做坐位操、水中 walking 等低冲击运动。",
    ],
    "睡眠": [
        "固定作息，午休20-30分钟为宜，避免过长影响夜间睡眠。",
        "睡前减少看手机，保持卧室安静、适度通风。",
        "长期失眠应咨询医生，勿自行大量服用安眠药。",
    ],
    "慢病": [
        "高血压、糖尿病等慢病需遵医嘱规律用药，不可擅自停药。",
        "每日监测血压/血糖并记录，复诊时带给医生参考。",
        "出现头晕、胸闷、视物模糊等应及时就医。",
    ],
    "心理": [
        "多与家人朋友交流，培养书法、园艺等兴趣爱好缓解孤独。",
        "适度晒太阳有助于情绪稳定和骨骼健康。",
        "持续情绪低落超过两周建议寻求专业心理帮助。",
    ],
}


class HealthKnowledgeSkill(BaseSkill):
    name = "health_knowledge"
    description = "查询老年人日常养生、饮食、运动、睡眠、慢病管理等知识"

    def run(self, query: str, context: dict) -> str:
        hits = []
        for category, tips in ELDERLY_TIPS.items():
            if category in query:
                hits.extend([f"【{category}】{t}" for t in tips[:3]])
                break

        if not hits:
            for category, tips in ELDERLY_TIPS.items():
                if any(k in query for k in ["饮食", "吃", "营养"]) and category == "饮食":
                    hits.extend([f"【{category}】{t}" for t in tips])
                    break
                if any(k in query for k in ["运动", "锻炼", "散步"]) and category == "运动":
                    hits.extend([f"【{category}】{t}" for t in tips])
                    break
                if any(k in query for k in ["睡眠", "失眠"]) and category == "睡眠":
                    hits.extend([f"【{category}】{t}" for t in tips])
                    break

        if not hits:
            for category, tips in ELDERLY_TIPS.items():
                hits.append(f"【{category}】{tips[0]}")

        return "【养生知识库筛选结果】\n" + "\n".join(hits[:5])
