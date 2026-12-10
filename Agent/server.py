"""福禄寿 AI 助手服务入口（DeepAgent 版）。

启动方式：在 fulvshou/Agent 目录下执行 python server.py
前端 utils/config.js 的 AGENT_PORT 默认指向 8001，与此处一致。

在原有 HTTP 接口基础上：
- 对话/语音/识物/每日推荐改由 DeepAgent 编排（规划→工具→校验→反思→交付）
- 新增用户画像、长期记忆、违禁词边界、admin 管理接口
"""

import base64
import json
import os
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

# 部分 Python 运行时不把脚本目录加入 sys.path（isolated 模式），手动补上。
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import admin as admin_mod
import config
import asr_engine
from deepagent import DeepAgent
from mcp_client import MCPClient
from memory import MemoryManager
from moderation import Moderation
from prompt_loader import prompt_manifest
from rag import KnowledgeBase
from tools import build_registry

kb = KnowledgeBase()
mcp = MCPClient()
registry = build_registry(kb, mcp)
memory = MemoryManager()
moderation = Moderation()
admin_store = admin_mod.AdminStore()
agent = DeepAgent(kb, registry, mcp, memory, moderation, max_steps=config.DEEPAGENT_MAX_STEPS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    mcp.close()


app = FastAPI(title="福禄寿 AI 助手 DeepAgent", version="3.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


# ------------------------------------------------------------------ models
class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=2000)
    session_id: str = Field(default="default")
    user_id: str = Field(default="default")
    intent: str = Field(default="chat")
    device_context: dict[str, Any] | None = Field(default=None)
    hint_text: str = Field(default="")
    dialect_hint: str = Field(default="")
    recent_ids: list[str] = Field(default_factory=list)
    day: str = Field(default="")


class LoginRequest(BaseModel):
    username: str
    password: str


class WordsRequest(BaseModel):
    field: str  # input_block | output_block | sensitive_patterns
    words: list[str] = Field(default_factory=list)


class EnabledRequest(BaseModel):
    enabled: bool


class ReplyRequest(BaseModel):
    reply: str


class CreateAdminRequest(BaseModel):
    username: str
    password: str
    role: str = "analyst"


class RoleRequest(BaseModel):
    username: str
    role: str


# ------------------------------------------------------------------ helpers
def _collect(payload: dict) -> dict:
    final = None
    for event in agent.run(payload):
        if event["event"] == "answer":
            final = event["data"]
    if not final:
        raise HTTPException(status_code=500, detail="智能体未产生最终回答")
    return final


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _save_upload(file: UploadFile | None, suffix: str) -> str:
    if file is None:
        return ""
    content = file.file.read()
    if not content:
        return ""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        return tmp.name


def _cleanup(path: str) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def require_admin(authorization: str = Header(default="")) -> str:
    token = authorization.replace("Bearer ", "").strip()
    user = admin_store.check_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="管理员未登录或令牌失效")
    return user


def require_perm(perm: str):
    """生成一个依赖：校验登录且具备指定权限，否则 403。"""
    def _dep(authorization: str = Header(default="")) -> str:
        token = authorization.replace("Bearer ", "").strip()
        user = admin_store.check_token(token)
        if not user:
            raise HTTPException(status_code=401, detail="管理员未登录或令牌失效")
        if not admin_store.has_perm(user, perm):
            raise HTTPException(status_code=403, detail=f"无权限：{perm}")
        return user
    return _dep


# ------------------------------------------------------------------ health
@app.get("/api/health")
def health():
    return {
        "code": 0, "status": "ok", "name": "小花", "version": "3.0.0",
        "framework": "DeepAgent",
        "api_configured": config.has_usable_key(),
        "api_key_display": config.mask(config.DASHSCOPE_API_KEY),
        "offline_mode": not config.has_usable_key(),
        "mcp": mcp.describe(),
        "rag": {"collections": kb.names(), "counts": kb.stats(), "mode": config.RAG_MODE, "backend": kb.backend_info()},
        "vector": memory.vectors.stats(),
        "tools": registry.describe(),
        "prompts": prompt_manifest(),
        "moderation": {"enabled": moderation.policy.get("enabled", True),
                       "input_words": len(moderation.policy.get("input_block", [])),
                       "output_words": len(moderation.policy.get("output_block", []))},
        "asr": asr_engine.status(),
        "hint": "模型密钥可用，联网能力已开启" if config.has_usable_key() else "DASHSCOPE_API_KEY 仍是占位符，服务处于离线验收模式",
    }


# ------------------------------------------------------------------ agent
@app.post("/api/agent/chat")
def chat(req: ChatRequest):
    return {"code": 0, **_collect(req.model_dump())}


@app.post("/api/agent/chat/stream")
def chat_stream(req: ChatRequest):
    payload = req.model_dump()

    def generator():
        for event in agent.run(payload):
            yield _sse(event["event"], event["data"])
        yield _sse("done", {"code": 0})

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"})


@app.post("/api/agent/voice")
async def voice(
    file: UploadFile | None = File(default=None),
    session_id: str = Form(default="default"),
    user_id: str = Form(default="default"),
    device_context: str = Form(default=""),
    hint_text: str = Form(default=""),
    dialect_hint: str = Form(default=""),
    reference_text: str = Form(default=""),
):
    suffix = Path(file.filename or "voice.mp3").suffix if file else ".mp3"
    path = _save_upload(file, suffix or ".mp3")
    try:
        ctx = None
        if device_context:
            try:
                ctx = json.loads(device_context)
            except json.JSONDecodeError:
                ctx = None
        payload = {"intent": "dialect", "message": hint_text, "session_id": session_id, "user_id": user_id,
                   "device_context": ctx, "hint_text": hint_text, "dialect_hint": dialect_hint, "audio_path": path}
        result = _collect(payload)
        norm = result.get("detail", {}).get("dialect.normalize", {})
        asr_data = result.get("detail", {}).get("asr.transcribe", {})
        raw = norm.get("raw") or asr_data.get("text", "")
        evaluation = asr_engine.evaluate(reference_text.strip(), raw) if reference_text.strip() else None
        candidates = registry.call("dialect.candidates", raw_text=raw, dialect_hint=dialect_hint, top_k=5).data.get("candidates", [])
        return {"code": 0, "text": raw, "mandarin": norm.get("mandarin", ""), "dialect": norm.get("region", "未判定"),
                "confidence": norm.get("confidence", 0), "asr_provider": asr_data.get("provider", "none"),
                "asr_confidence": asr_data.get("confidence", 0), "duration": asr_data.get("duration", 0),
                "matched": norm.get("matched", []), "fuzzy": norm.get("fuzzy", []), "candidates": candidates,
                "evaluation": evaluation, "answer": result["answer"], "steps": result["steps"],
                "sources": result["sources"], "session_id": result["session_id"], "mode": result["mode"]}
    finally:
        _cleanup(path)


@app.post("/api/agent/dialect/eval")
async def dialect_eval(reference: str = Form(default=""), hypothesis: str = Form(default="")):
    if not reference.strip():
        raise HTTPException(status_code=400, detail="缺少标准答案文本")
    return {"code": 0, **asr_engine.evaluate(reference.strip(), hypothesis.strip())}


@app.post("/api/agent/vision")
async def vision(
    file: UploadFile | None = File(default=None),
    session_id: str = Form(default="default"),
    user_id: str = Form(default="default"),
    device_context: str = Form(default=""),
    hint_text: str = Form(default=""),
):
    path = _save_upload(file, ".jpg")
    try:
        image_data_url = ""
        if path:
            mime = (file.content_type if file and file.content_type else "image/jpeg")
            raw = base64.b64encode(Path(path).read_bytes()).decode("ascii")
            image_data_url = f"data:{mime};base64,{raw}"
        ctx = None
        if device_context:
            try:
                ctx = json.loads(device_context)
            except json.JSONDecodeError:
                ctx = None
        payload = {"intent": "vision", "message": hint_text, "session_id": session_id, "user_id": user_id,
                   "device_context": ctx, "hint_text": hint_text, "image_data_url": image_data_url}
        result = _collect(payload)
        vis = result.get("detail", {}).get("vision.recognize", {})
        return {"code": 0, "name": vis.get("name", ""), "category": vis.get("category", ""),
                "confidence": vis.get("confidence", 0), "provider": vis.get("provider", "none"),
                "restricted": bool(vis.get("restricted")), "answer": result["answer"], "steps": result["steps"],
                "sources": result["sources"], "session_id": result["session_id"], "mode": result["mode"]}
    finally:
        _cleanup(path)


@app.get("/api/agent/daily")
def daily(user_id: str = "default", session_id: str = "default", day: str = "",
          heart_rate: float | None = None, blood_oxygen: float | None = None, online: bool | None = None):
    ctx: dict[str, Any] = {}
    if heart_rate is not None:
        ctx["heartRate"] = heart_rate
    if blood_oxygen is not None:
        ctx["bloodOxygen"] = blood_oxygen
    if online is not None:
        ctx["online"] = online
    payload = {"intent": "daily", "message": "今日养生推荐", "session_id": session_id, "user_id": user_id,
               "device_context": ctx or None, "day": day}
    result = _collect(payload)
    tip = result.get("detail", {}).get("health.daily_tip", {}).get("tip", {})
    return {"code": 0, "tip_id": tip.get("id", ""), "title": tip.get("title", ""), "content": tip.get("content", ""),
            "season": tip.get("meta", {}).get("season", "通用"), "answer": result["answer"], "steps": result["steps"],
            "sources": result["sources"], "mode": result["mode"]}


# ------------------------------------------------------------------ knowledge / memory
@app.get("/api/agent/knowledge")
def knowledge():
    return {"code": 0, "collections": kb.names(), "counts": kb.stats(), "dir": str(config.KNOWLEDGE_DIR)}


@app.get("/api/agent/knowledge/search")
def knowledge_search(q: str = "", collection: str = "", top_k: int = 5):
    if collection:
        return {"code": 0, "collection": collection, "hits": kb.search(collection, q, top_k)}
    return {"code": 0, "hits": {name: kb.search(name, q, top_k) for name in kb.names()}}


@app.get("/api/agent/mcp/tools")
def mcp_tools():
    return {"code": 0, **mcp.describe(), "tools": [t for t in registry.describe() if t["source"] == "mcp"]}


@app.get("/api/agent/memory/{user_id}")
def get_memory(user_id: str, session_id: str = "default", q: str = ""):
    return {"code": 0, "user_id": user_id, "session_id": session_id,
            "short_term": memory.short_turns(session_id), "profile": memory.profile(user_id).data,
            "long_term": memory.recall(user_id, q or user_id, top_k=6)}


# ------------------------------------------------------------------ admin auth
@app.post("/api/admin/login")
def admin_login(req: LoginRequest):
    token = admin_store.login(req.username, req.password)
    if not token:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return {"code": 0, "token": token, **_me_payload(req.username.strip())}


def _me_payload(username: str) -> dict:
    info = admin_store.me(username)
    if not info["permissions"]:
        # 普通用户不允许进后台
        raise HTTPException(status_code=403, detail="当前账号无后台权限")
    return info


@app.post("/api/admin/logout")
def admin_logout(authorization: str = Header(default="")):
    admin_store.logout(authorization.replace("Bearer ", "").strip())
    return {"code": 0}


@app.get("/api/admin/me")
def admin_me(user: str = Depends(require_admin)):
    return {"code": 0, **_me_payload(user)}


@app.get("/api/admin/roles")
def admin_roles(_: str = Depends(require_perm("user:manage"))):
    return {"code": 0, "roles": [
        {"role": r, "label": admin_mod.ROLE_LABEL.get(r, r), "permissions": sorted(admin_mod.ROLE_PERMS.get(r, set()))}
        for r in admin_mod.ROLE_PERMS
    ]}


@app.get("/api/admin/users")
def admin_users(_: str = Depends(require_perm("user:manage"))):
    return {"code": 0, "users": admin_store.list_users()}


@app.post("/api/admin/users")
def admin_create_user(req: CreateAdminRequest, _: str = Depends(require_perm("user:manage"))):
    try:
        created = admin_store.create_user(req.username, req.password, req.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, **created}


@app.post("/api/admin/users/role")
def admin_set_role(req: RoleRequest, _: str = Depends(require_perm("user:manage"))):
    try:
        return {"code": 0, **admin_store.set_role(req.username, req.role)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/admin/users/{username}")
def admin_delete_user(username: str, _: str = Depends(require_perm("user:manage"))):
    try:
        ok = admin_store.delete_user(username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "deleted": ok}


# ------------------------------------------------------------------ admin: user profile analysis
@app.get("/api/admin/profiles")
def admin_profiles(_: str = Depends(require_perm("profile:read"))):
    profile_dir = memory.vectors.directory.parent / "profiles"
    out = []
    if profile_dir.exists():
        for f in sorted(profile_dir.glob("*.json")):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    return {"code": 0, "count": len(out), "profiles": out}


@app.get("/api/admin/profiles/{user_id}")
def admin_profile(user_id: str, _: str = Depends(require_perm("profile:read"))):
    prof = memory.profile(user_id)
    return {"code": 0, "profile": prof.data, "memories": memory.user_memories(user_id)}


@app.get("/api/admin/analytics")
def admin_analytics(_: str = Depends(require_perm("analytics:read"))):
    profile_dir = memory.vectors.directory.parent / "profiles"
    profiles = []
    if profile_dir.exists():
        for f in profile_dir.glob("*.json"):
            try:
                profiles.append(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    total_asks = sum(int(p.get("ask_count", 0)) for p in profiles)
    topic_counter: dict[str, int] = {}
    condition_counter: dict[str, int] = {}
    for p in profiles:
        for k, v in (p.get("top_topics") or {}).items():
            topic_counter[k] = topic_counter.get(k, 0) + int(v)
        for c in p.get("conditions", []):
            condition_counter[c] = condition_counter.get(c, 0) + 1
    age_bands = {"<60": 0, "60-69": 0, "70-79": 0, "80+": 0, "未知": 0}
    for p in profiles:
        age = p.get("age")
        if not isinstance(age, int):
            age_bands["未知"] += 1
        elif age < 60:
            age_bands["<60"] += 1
        elif age < 70:
            age_bands["60-69"] += 1
        elif age < 80:
            age_bands["70-79"] += 1
        else:
            age_bands["80+"] += 1
    return {"code": 0, "user_count": len(profiles), "total_asks": total_asks,
            "top_topics": dict(sorted(topic_counter.items(), key=lambda x: -x[1])),
            "conditions": dict(sorted(condition_counter.items(), key=lambda x: -x[1])),
            "age_bands": age_bands}


# ------------------------------------------------------------------ admin: moderation
@app.get("/api/admin/moderation")
def admin_get_moderation(_: str = Depends(require_perm("moderation:read"))):
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/words")
def admin_moderation_words(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    try:
        moderation.add_words(req.field, req.words)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/words/remove")
def admin_moderation_words_remove(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.remove_words(req.field, req.words)
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/set")
def admin_moderation_set(req: WordsRequest, _: str = Depends(require_perm("moderation:write"))):
    try:
        moderation.set_list(req.field, req.words)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/enabled")
def admin_moderation_enabled(req: EnabledRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.set_enabled(req.enabled)
    return {"code": 0, "policy": moderation.list_policy()}


@app.post("/api/admin/moderation/reply")
def admin_moderation_reply(req: ReplyRequest, _: str = Depends(require_perm("moderation:write"))):
    moderation.set_boundary_reply(req.reply)
    return {"code": 0, "policy": moderation.list_policy()}


if __name__ == "__main__":
    import uvicorn

    print(f"福禄寿 AI 助手 (DeepAgent) 启动: http://{config.AGENT_HOST}:{config.AGENT_PORT}")
    print(f"模型密钥: {config.mask(config.DASHSCOPE_API_KEY)} | 知识库: {kb.stats()} | 向量库: {memory.vectors.stats()}")
    uvicorn.run(app, host=config.AGENT_HOST, port=config.AGENT_PORT, log_level="info")