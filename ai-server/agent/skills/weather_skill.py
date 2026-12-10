from agent.skills.base import BaseSkill

# 第三方 skill 示例：可替换为真实天气 API
CITY_WEATHER = {
    "北京": "晴，18-26℃，适宜户外散步，注意防晒补水。",
    "上海": "多云，20-28℃，湿度较大，老年人注意关节保暖。",
    "广州": "阵雨，24-30℃，路滑勿急行，随身带伞。",
    "default": "今日天气温和，适合室内拉伸与适度户外活动，外出注意增减衣物。",
}


class WeatherSkill(BaseSkill):
    name = "weather_advice"
    description = "根据城市提供天气与老年人出行/养生建议（第三方 skill 示例）"

    def run(self, query: str, context: dict) -> str:
        city = "default"
        for c in CITY_WEATHER:
            if c in query:
                city = c
                break
        tip = CITY_WEATHER.get(city, CITY_WEATHER["default"])
        return f"【{city if city != 'default' else '当地'}天气参考】{tip}"
