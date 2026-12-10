# 福禄寿 · 千问养生 Agent 服务（Python）

独立 Python 后端，与 Node.js 健康监测服务分离。

## 启动

```bash
cd ai-server
copy .env.example .env
# 编辑 .env，填入 DASHSCOPE_API_KEY（通义千问）

pip install -r requirements.txt
python main.py
```

## API Key

在 [DashScope 控制台](https://dashscope.console.aliyun.com/) 获取 API Key，写入 `.env`：

```
DASHSCOPE_API_KEY=sk-xxxxxxxx
```

## 架构

- ReAct Agent + 通义千问
- SQLite 长期记忆
- Skills: health_knowledge, device_status, save_memory, recall_memory, weather_advice
