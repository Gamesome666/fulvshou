"""CTO 六阶段结构化决策链。

服务把每个阶段作为独立事件逐步推给前端，前端按到达顺序追加显示。
对外只暴露 run 生成器，同步接口与 SSE 流式接口共用同一份步骤数据。
"""

import json
import time
from collections import defaultdict, deque
from datetime import date, datetime

import config
import llm
from prompt_loader import build_system_prompt

INTENT_LABEL = {
    "chat": "自由对话",
    "dialect": "方言识别",
    "vision": "拍照识物",
    "daily": "每日养生推荐",
}

SUCCESS_CRITERIA = {
    "chat": "回答正面回应用户问题，并附一条可核查依据",
    "dialect": "给出原始口述、普通话转写、方言归属与置信度",
    "vision": "给出物品名称、类别、置信度与知识库条目编号",
    "daily": "当天同一用户重复请求返回同一条编号",
}

PLANS = {
    "chat": ["device.status", "rag.health"],
    "dialect": ["asr.transcribe", "rag.dialect", "dialect.normalize", "rag.health"],
    "vision": ["vision.recognize", "rag.object", "rag.health"],
    "daily": ["device.status", "rag.health", "health.daily_tip"],
}

STAGE_NAMES = {
    "S1": "目标澄清",
    "S2": "约束盘点",
    "S3": "路径设计",
    "S4": "执行取证",
    "S5": "交叉校验",
    "S6": "结论交付",
}


class SessionMemory:
    """短期会话记忆。服务重启后清空，不写磁盘。"""

    def __init__(self):
        self._turns: dict[str, deque] = defaultdict(lambda: deque(maxlen=20))
        self._pushed: dict[str, list[dict]] = defaultdict(list)

    def append(self, session_id: str, role: str, text: str) -> None:
        self._turns[session_id].append({"role": role, "text": text[:500]})

    def block(self, session_id: str, limit: int = 6) -> str:
        turns = list(self._turns.get(session_id, []))[-limit:]
        if not turns:
            return "无历史对话"
        return "\n".join(f"{item['role']}: {item['text']}" for item in turns)

    def topic(self, session_id: str) -> str:
        user_turns = [t["text"] for t in self._turns.get(session_id, []) if t["role"] == "user"]
        return " ".join(user_turns[-3:])

    def recent_tips(self, user_id: str, day: str = "") -> list[str]:
        today = day or date.today().isoformat()
        ids = [record["id"] for record in self._pushed[user_id] if record["day"] != today]
        return ids[-7:]

    def push_tip(self, user_id: str, tip_id: str, day: str = "") -> None:
        if not tip_id:
            return
        today = day or date.today().isoformat()
        if any(record["day"] == today and record["id"] == tip_id for record in self._pushed[user_id]):
            return
        self._pushed[user_id].append({"day": today, "id": tip_id})
        self._pushed[user_id] = self._pushed[user_id][-14:]

    def pushed_records(self, user_id: str) -> list[dict]:
        return list(self._pushed[user_id])


class CTOChain:
    def __init__(self, kb, registry, mcp, memory: SessionMemory | None = None):
        self.kb = kb
        self.registry = registry
        self.mcp = mcp
        self.memory = memory or SessionMemory()

    def run(self, request: dict):
        intent = self._detect_intent(request)
        session_id = str(request.get("session_id") or "default")
        user_id = str(request.get("user_id") or "default")
        device_context = request.get("device_context") or {}
        message = str(request.get("message") or "").strip()
        steps: list[dict] = []
        observations: dict[str, dict] = {}
        sources: list[str] = []
        index = 0

        def emit(stage, name, detail, status="done", evidence=None, elapsed_ms=0):
            nonlocal index
            index += 1
            step = {
                "index": index,
                "stage": stage,
                "name": name,
                "detail": detail,
                "status": status,
                "evidence": [str(x)[:180] for x in (evidence or [])][:6],
                "elapsed_ms": elapsed_ms,
                "ts": datetime.now().strftime("%H:%M:%S"),
            }
            steps.append(step)
            if config.STEP_PACE_MS > 0:
                time.sleep(config.STEP_PACE_MS / 1000.0)
            return {"event": "step", "data": step}

        # S1 目标澄清
        yield emit(
            "S1",
            "目标澄清",
            f"服务把本次请求归类为{INTENT_LABEL[intent]}。用户要{self._goal(intent, message)}。本次回答的成功标准是{SUCCESS_CRITERIA[intent]}。",
            evidence=[f"intent={intent}", f"session_id={session_id}", f"message={message[:60] or '无文本输入'}"],
        )

        # S2 约束盘点
        mcp_state = self.mcp.describe()
        kb_total = sum(self.kb.stats().values())
        checks = [
            f"模型密钥{'已配置' if config.has_usable_key() else '未配置，服务进入离线模式'}",
            f"知识库集合 {len(self.kb.names())} 个，条目合计 {kb_total} 条",
            f"工具注册表 {len(self.registry.names())} 项",
            f"外部 MCP 模式 {mcp_state['mode']}，连接状态 {'可用' if mcp_state['available'] else '不可用'}",
            f"前端设备读数{'已传入' if device_context else '未传入'}",
            "合规限制已加载，服务不诊断、不开处方、遇急症转就医",
        ]
        if not mcp_state["available"] and mcp_state.get("error"):
            checks.append(f"MCP 降级原因 {mcp_state['error']}")
        degraded_s2 = not config.has_usable_key() or not mcp_state["available"]
        yield emit("S2", "约束盘点", "服务逐项核对模型、知识库、工具、外部服务与合规限制，记录可用项与缺口。", "degraded" if degraded_s2 else "done", checks)

        # S3 路径设计
        plan = list(PLANS[intent])
        plan_text = " → ".join(plan)
        yield emit(
            "S3",
            "路径设计",
            f"服务选定工具序列 {plan_text}。RAG 负责本地证据，工具负责录音、图像与设备读数，外部 MCP 缺席时服务用本地 RAG 补齐证据。",
            evidence=[f"工具序列 {plan_text}", f"检索集合 {', '.join(self.kb.names())}", "MCP 缺席替代路径 本地 RAG 与离线模板"],
        )

        # S4 执行取证
        for tool_name in plan:
            kwargs = self._tool_args(tool_name, intent, request, observations, device_context, session_id, user_id)
            result = self.registry.call(tool_name, **kwargs)
            observations[tool_name] = result.as_dict()
            status = "done" if result.ok else "degraded"
            evidence = [f"入参 {self._brief(kwargs)}", f"返回 {result.summary}", f"来源 {result.source}"]
            if not result.ok:
                evidence.append("该工具失败，服务继续下一项")
            yield emit("S4", f"调用 {tool_name}", f"服务调用 {tool_name}，用时 {result.elapsed_ms} 毫秒。{result.summary}。", status, evidence, result.elapsed_ms)
            for hit in result.data.get("hits", []):
                if hit.get("id") and hit["id"] not in sources:
                    sources.append(hit["id"])
            tip_id = result.data.get("tip_id")
            if tip_id and tip_id not in sources:
                sources.append(tip_id)

        mcp_step = self._try_mcp(intent, request, observations, emit)
        if mcp_step:
            yield mcp_step
            if mcp_step["data"]["status"] == "done":
                sources.append(mcp_step["data"].get("tool", "外部 MCP"))

        # S5 交叉校验
        hit_count = sum(len(obs.get("data", {}).get("hits", [])) for obs in observations.values())
        confidence = self._confidence(intent, observations)
        gaps = []
        if not config.has_usable_key():
            gaps.append("模型密钥未配置，回答只使用本地证据")
        if not mcp_state["available"]:
            gaps.append("外部 MCP 未连接，本次未取得外部证据")
        if hit_count == 0:
            gaps.append("知识库零命中，服务不补写细节")
        if confidence is not None and confidence < 0.6:
            gaps.append("识别置信度偏低，服务请用户重复或改用文字")
        device_obs = observations.get("device.status", {}).get("data", {})
        if not device_obs.get("available"):
            gaps.append("设备读数不可用，回答不引用数值")
        yield emit(
            "S5",
            "交叉校验",
            f"服务统计到知识库命中 {hit_count} 条，识别置信度 {confidence if confidence is not None else '不适用'}。证据缺口 {len(gaps)} 项，服务按缺口调整回答范围。",
            "degraded" if gaps else "done",
            [f"知识库命中 {hit_count} 条", f"置信度 {confidence if confidence is not None else '不适用'}"] + (gaps or ["无证据缺口"]),
        )

        # S6 结论交付
        user_block = self._user_block(intent, request, observations, device_context, session_id, gaps)
        mode = "online"
        try:
            system_prompt = build_system_prompt(intent)
            answer = llm.chat(system_prompt, user_block) if config.has_usable_key() else self._offline_answer(intent, observations, device_context, gaps)
            if not config.has_usable_key():
                mode = "offline"
        except Exception as exc:
            mode = "offline"
            gaps.append(f"模型调用失败 {type(exc).__name__}")
            answer = self._offline_answer(intent, observations, device_context, gaps)
            yield emit("S6", "模型降级", f"服务调用模型失败，改用离线模板组织回答。失败类型 {type(exc).__name__}。", "degraded", [f"失败类型 {type(exc).__name__}"])
        answer = self._finalize(answer, mode, intent)
        self.memory.append(session_id, "user", message or INTENT_LABEL[intent])
        self.memory.append(session_id, "assistant", answer)
        if intent == "daily":
            tip_id = observations.get("health.daily_tip", {}).get("data", {}).get("tip_id", "")
            self.memory.push_tip(user_id, tip_id, request.get("day", ""))
        yield emit("S6", "结论交付", f"服务生成回答，附依据 {len(sources)} 条与就医提示。模式 {mode}。", "done", [f"依据 {', '.join(sources[:4]) or '工具摘要'}", f"回答长度 {len(answer)} 字"])

        yield {
            "event": "answer",
            "data": {
                "answer": answer,
                "steps": steps,
                "sources": sources[:8],
                "intent": intent,
                "session_id": session_id,
                "mode": mode,
                "confidence": confidence,
                "detail": {name: obs.get("data", {}) for name, obs in observations.items()},
            },
        }

    @staticmethod
    def _brief(kwargs: dict) -> str:
        parts = []
        for key, value in kwargs.items():
            text = str(value)
            if len(text) > 60:
                text = text[:57] + "..."
            parts.append(f"{key}={text}")
        return ", ".join(parts)[:180] or "无入参"

    def _detect_intent(self, request: dict) -> str:
        intent = str(request.get("intent") or "").strip()
        if intent in INTENT_LABEL:
            return intent
        message = str(request.get("message") or "")
        if any(word in message for word in ("拍照", "图片", "这是什么", "识别一下")):
            return "vision"
        if any(word in message for word in ("方言", "口音", "讲一句")):
            return "dialect"
        if any(word in message for word in ("今日推荐", "每天推荐", "每日一条")):
            return "daily"
        return "chat"

    def _goal(self, intent: str, message: str) -> str:
        goals = {
            "chat": f"解答 {message[:40] or '养生相关提问'}",
            "dialect": "把口述方言转成可检索的普通话文本",
            "vision": "认出照片里的物品并给出养生关联",
            "daily": "拿到当天不重复的一条养生知识",
        }
        return goals[intent]

    def _tool_args(self, name, intent, request, observations, device_context, session_id, user_id):
        message = str(request.get("message") or "").strip()
        hint_text = str(request.get("hint_text") or "").strip()
        dialect_hint = str(request.get("dialect_hint") or "").strip()
        asr_data = observations.get("asr.transcribe", {}).get("data", {})
        norm_data = observations.get("dialect.normalize", {}).get("data", {})
        vision_data = observations.get("vision.recognize", {}).get("data", {})
        topic = self.memory.topic(session_id)
        if name == "device.status":
            return {"fallback": device_context}
        if name == "rag.health":
            query = norm_data.get("mandarin") or vision_data.get("name") or topic or message or "通用 养生 监测"
            return {"query": query}
        if name == "asr.transcribe":
            return {"audio_path": request.get("audio_path", ""), "hint_text": hint_text, "dialect_hint": dialect_hint}
        if name == "rag.dialect":
            return {"query": asr_data.get("text") or hint_text or message}
        if name == "dialect.normalize":
            return {"raw_text": asr_data.get("text") or hint_text or message, "dialect_hint": dialect_hint}
        if name == "vision.recognize":
            return {"image_data_url": request.get("image_data_url", ""), "image_path": request.get("image_path", ""), "hint_text": hint_text, "mime": request.get("mime", "image/jpeg")}
        if name == "rag.object":
            return {"query": vision_data.get("name") or hint_text or message}
        if name == "health.daily_tip":
            return {"day": request.get("day", ""), "user_id": user_id, "recent_ids": request.get("recent_ids") or self.memory.recent_tips(user_id, request.get("day", "")), "topic": topic}
        return {}

    def _try_mcp(self, intent, request, observations, emit):
        available_mcp = [name for name in self.registry.names() if name.startswith("mcp.")]
        must_attempt = intent in ("dialect", "vision")
        if not available_mcp:
            if not must_attempt:
                return None
            reason = self.mcp.describe().get("error") or "未配置外部 MCP 服务"
            return emit(
                "S4",
                "外部 MCP 辅助尝试",
                f"服务尝试调用外部 MCP 补充证据，连接不可用。本次改用本地 RAG 与离线模板完成{INTENT_LABEL[intent]}。原因 {reason}。",
                "degraded",
                [f"MCP 状态 {self.mcp.describe()['mode']}", reason, "替代路径 本地 RAG"],
            )
        priority = ("search", "knowledge", "vision", "ocr", "asr", "识别")
        picked = sorted(available_mcp, key=lambda n: next((i for i, key in enumerate(priority) if key in n.lower()), 99))[0]
        query = str(request.get("message") or request.get("hint_text") or INTENT_LABEL[intent])
        result = self.registry.call(picked, query=query, text=query, intent=intent)
        status = "done" if result.ok else "degraded"
        step_event = emit(
            "S4",
            f"外部 MCP 调用 {picked}",
            f"服务调用外部 MCP 工具 {picked}，用时 {result.elapsed_ms} 毫秒。{result.summary}。",
            status,
            [f"工具 {picked}", f"返回 {result.summary}", f"来源 {result.source}"],
            result.elapsed_ms,
        )
        if result.ok:
            step_event["data"]["tool"] = picked
        return step_event

    def _confidence(self, intent, observations):
        if intent == "dialect":
            return observations.get("dialect.normalize", {}).get("data", {}).get("confidence")
        if intent == "vision":
            return observations.get("vision.recognize", {}).get("data", {}).get("confidence")
        return None

    def _user_block(self, intent, request, observations, device_context, session_id, gaps):
        blocks = [f"意图 {INTENT_LABEL[intent]}", f"用户输入 {str(request.get('message') or request.get('hint_text') or '无')[:300]}"]
        for name, obs in observations.items():
            data = obs.get("data", {})
            brief = {k: v for k, v in data.items() if k not in ("hits", "tip")}
            hits = data.get("hits", [])
            if hits:
                brief["hits"] = [{"id": h["id"], "text": h.get("text", "")[:200]} for h in hits[:3]]
            if data.get("tip"):
                brief["tip"] = {k: data["tip"].get(k) for k in ("id", "title", "content", "tags")}
            blocks.append(f"工具 {name} 返回 {json.dumps(brief, ensure_ascii=False, default=str)[:800]}")
        blocks.append(f"前端设备读数 {json.dumps(device_context, ensure_ascii=False)[:300]}")
        blocks.append(f"会话上下文 {self.memory.block(session_id)}")
        blocks.append(f"证据缺口 {'、'.join(gaps) or '无'}")
        blocks.append("按 R-15 至 R-19 组织回答，给出条目编号与就医提示，不输出工具原始报错。")
        return "\n\n".join(blocks)

    def _offline_answer(self, intent, observations, device_context, gaps):
        def data(name):
            return observations.get(name, {}).get("data", {})

        health_hits = data("rag.health").get("hits", [])
        health_line = ""
        if health_hits:
            hit = health_hits[0]
            health_line = f"本地条目 {hit['id']} 记录的内容是 {hit.get('content') or hit.get('text')}。"
        device_line = ""
        if device_context.get("heartRate"):
            device_line = f"应用本次传入的心率是 {device_context.get('heartRate')}，血氧是 {device_context.get('bloodOxygen', '未提供')}。设备离线时读数可能不是实时值。"
        tail = "出现持续胸痛、呼吸困难、意识改变或血氧持续偏低，请立即联系家属并就医。"

        if intent == "dialect":
            norm = data("dialect.normalize")
            raw = norm.get("raw") or "未取得口述文本"
            mandarin = norm.get("mandarin") or raw
            ids = "、".join(item["id"] for item in norm.get("matched", [])) or "无"
            low = "置信度偏低，请重复一遍或改用文字输入。" if (norm.get("confidence") or 0) < 0.6 else ""
            return f"识别到的原始口述是 {raw}。普通话转写为 {mandarin}，方言归属 {norm.get('region', '未判定')}，置信度 {norm.get('confidence', 0)}。命中词条 {ids}。{health_line}{low}{device_line}{tail}"
        if intent == "vision":
            vis = data("vision.recognize")
            if vis.get("restricted"):
                return f"这张图片包含人像、处方或化验单一类内容，服务不处理该类图像，也不描述其中文字。{tail}"
            object_hits = data("rag.object").get("hits", [])
            if object_hits:
                hit = object_hits[0]
                return f"图片识别为 {vis.get('name', '未识别')}，类别 {vis.get('category', '未分类')}，置信度 {vis.get('confidence', 0)}。条目 {hit['id']} 记录的养生关联是 {hit.get('relation') or hit.get('text')}。注意事项是 {hit.get('caution') or '按说明书与医嘱使用'}。{health_line}{device_line}{tail}"
            return f"图片识别为 {vis.get('name', '未识别')}，置信度 {vis.get('confidence', 0)}。本地知识库未收录该物品，服务不补写成分、功效与禁忌。{tail}"
        if intent == "daily":
            tip = data("health.daily_tip").get("tip", {})
            if tip:
                return f"今日养生知识来自条目 {tip.get('id')}，标题是 {tip.get('title')}。{tip.get('content')} 季节标签 {tip.get('meta', {}).get('season', '通用')}，适用人群 {tip.get('meta', {}).get('group', '通用')}。{device_line}有基础疾病或正在服药的人，先咨询医生再调整饮食与运动。"
            return f"本地知识库暂无可推送条目。{tail}"
        return f"{health_line or '本地养生知识库本次没有命中条目，服务不补写细节。'}{device_line}{tail}"

    def _finalize(self, answer: str, mode: str, intent: str) -> str:
        text = (answer or "").strip()
        if not text:
            text = "本次没有取得可用证据，服务不生成推测性回答。出现持续胸痛、呼吸困难或血氧持续偏低，请立即联系家属并就医。"
        if "就医" not in text and "医生" not in text:
            text += " 有基础疾病或正在服药的人，请先咨询医生。"
        if mode == "offline" and "离线模式" not in text:
            text += " 本次回答处于离线模式，内容来自本地知识库与工具结果。"
        return text
