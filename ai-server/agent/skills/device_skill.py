import httpx

from agent.skills.base import BaseSkill
from config import HEALTH_API_BASE


def _classify_hr(val) -> str:
    try:
        hr = int(val)
    except (TypeError, ValueError):
        return "未知"
    if hr < 60:
        return "偏低"
    if hr > 100:
        return "偏高"
    return "正常"


def _classify_spo2(val) -> str:
    try:
        spo2 = int(val)
    except (TypeError, ValueError):
        return "未知"
    if spo2 < 95:
        return "偏低"
    if spo2 > 100:
        return "异常"
    return "正常"


class DeviceStatusSkill(BaseSkill):
    name = "device_status"
    description = "查询用户当前绑定设备的心率、血氧、在线状态（来自福禄寿监测后端）"

    def run(self, query: str, context: dict) -> str:
        try:
            with httpx.Client(timeout=5.0) as client:
                res = client.get(f"{HEALTH_API_BASE}/api/data")
                res.raise_for_status()
                body = res.json()
                data = body.get("data", body)
                hr = data.get("heartRate", 0)
                spo2 = data.get("bloodOxygen", 0)
                online = bool(data.get("online"))
                status = data.get("status", "未知")
                name = data.get("deviceName", "Heart Test")
                device_id = data.get("deviceId") or "hearttest"

                lines = [
                    f"设备：{name}（{device_id}）",
                    f"连接状态：{'在线' if online else '离线'}",
                    f"平台状态：{status}",
                ]

                if not online:
                    lines.append(
                        "【筛选说明】设备离线或数据过期，以下数值为云端最后缓存，"
                        "不能当作实时测量，请勿用于紧急判断。"
                    )

                if hr or spo2:
                    lines.append(f"心率：{hr} BPM（{_classify_hr(hr)}，正常约 60-100）")
                    lines.append(f"血氧：{spo2}%（{_classify_spo2(spo2)}，正常约 95-100）")
                else:
                    lines.append("暂无心率/血氧有效数据。")

                return "\n".join(lines)
        except Exception as e:
            return f"暂时无法获取设备数据：{e}。请确认 Node 后端 {HEALTH_API_BASE} 已启动。"
