import os
import tempfile

from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agent.memory import MemoryStore
from agent.react_agent import ReactAgent
from config import AI_SERVER_HOST, AI_SERVER_PORT, DASHSCOPE_API_KEY

app = FastAPI(title="福禄寿 · 小花养生 Agent", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

memory = MemoryStore()
agent = ReactAgent(memory)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default")
    user_id: str = Field(default="default")
    device_context: Optional[dict[str, Any]] = Field(default=None)


class ChatResponse(BaseModel):
    code: int = 0
    answer: str
    session_id: str
    steps: list = []


@app.get("/api/health")
def health():
    return {
        "code": 0,
        "status": "ok",
        "name": "小花",
        "model": "qwen",
        "api_configured": bool(DASHSCOPE_API_KEY),
        "llm_mode": "qwen_forced_web_search" if DASHSCOPE_API_KEY else "disabled_need_DASHSCOPE_API_KEY",
        "enable_search": bool(DASHSCOPE_API_KEY),
        "hint": (
            "已启用：千问大模型 + 强制联网搜索"
            if DASHSCOPE_API_KEY
            else "请在 ai-server/.env 配置 DASHSCOPE_API_KEY 后重启"
        ),
        "skills": ["device_status", "web_search", "save_memory", "recall_memory", "health_knowledge"],
    }


@app.post("/api/agent/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    result = agent.chat(
        req.message,
        req.session_id,
        req.user_id,
        req.device_context,
    )
    return ChatResponse(
        answer=result["answer"],
        session_id=result["session_id"],
        steps=result.get("steps", []),
    )


@app.get("/api/agent/memory/{session_id}")
def get_memory(session_id: str):
    return {
        "code": 0,
        "session_id": session_id,
        "messages": memory.get_recent_messages(session_id, limit=20),
        "facts": memory.search_facts(limit=10),
    }


@app.delete("/api/agent/memory/{session_id}")
def clear_session(session_id: str):
    return {"code": 0, "message": f"会话 {session_id} 历史可在下次对话继续累积长期记忆"}


@app.post("/api/agent/voice")
async def voice_chat(
    file: UploadFile = File(...),
    session_id: str = Form(default="default"),
    user_id: str = Form(default="default"),
    device_context: str = Form(default=""),
):
    """语音识别：使用 DashScope 语音转文字后走 ReAct Agent"""
    if not DASHSCOPE_API_KEY:
        raise HTTPException(status_code=503, detail="未配置 DASHSCOPE_API_KEY")

    suffix = os.path.splitext(file.filename or "audio.mp3")[1] or ".mp3"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        text = transcribe_audio(tmp_path)
        if not text:
            raise HTTPException(status_code=400, detail="未能识别语音内容，请重试或使用文字输入")
        import json as json_lib

        ctx = None
        if device_context:
            try:
                ctx = json_lib.loads(device_context)
            except json_lib.JSONDecodeError:
                ctx = None
        result = agent.chat(text, session_id, user_id, ctx)
        return {
            "code": 0,
            "text": text,
            "answer": result["answer"],
            "session_id": result["session_id"],
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def transcribe_audio(file_path: str) -> str:
    try:
        import dashscope
        from dashscope.audio.asr import Recognition

        dashscope.api_key = DASHSCOPE_API_KEY
        recognition = Recognition(
            model="paraformer-v2",
            format="mp3",
            sample_rate=16000,
            callback=None,
        )
        result = recognition.call(file_path)
        if result.status_code == 200:
            sentences = result.output.get("sentence", []) if result.output else []
            if sentences:
                return "".join(s.get("text", "") for s in sentences)
            return result.output.get("text", "") if result.output else ""
        return ""
    except Exception:
        return ""


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=AI_SERVER_HOST, port=AI_SERVER_PORT, reload=True)
