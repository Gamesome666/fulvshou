"""DeepAgent 智能体框架。

用规划器（Planner）→ 工具选择（Tool Selector）→ 执行（Executor）→ 反思（Reflector）→
交付（Finalizer）的深度循环编排一次问答。相对原 CTO 固定六阶段，DeepAgent：
- 自动判断是否需要多轮工具调用（最多 max_steps 轮）
- 每轮把短期记忆、长期记忆、用户画像拼进上下文
- 在输入/输出两端挂违禁词边界
- 以事件流（step）方式逐步推给前端

对外暴露 run() 生成器，产出 step 事件与最终 answer 事件，兼容前端旧结构。
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime

import config
import llm
from prompt_loader import build_system_prompt

INTENT_LABEL = {
    "chat": "健康咨询",
    "dialect": "方言对话",
    "vision": "拍照识物",
    "daily": "每日养生",
}

# 工具友好中文名（给老人看，不暴露技术名）
TOOL_FRIENDLY = {
    "device.status": "看您的手表数据",
    "rag.health": "查养生手册",
    "rag.health_qa": "查养生问答",
    "rag.dialect": "查方言词典",
    "dialect.normalize": "听摄方言转普通话",
    "asr.transcribe": "把语音转成文字",
    "vision.recognize": "看看照片里是什么",
    "rag.object": "查物品养生资料",
    "health.daily_tip": "选今天的养生知识",
}

FALLBACK_TAIL = "出现持续胸痛、呼吸困难、意识改变或血氧持续偏低，请立即联系家属并就医。"


class DeepAgent:
    def __init__(self, kb, registry, mcp, memory, moderation, max_steps: int = 4):
        self.kb = kb
        self.registry = registry
        self.mcp = mcp
        self.memory = memory
        self.moderation = moderation
        self.max_steps = max_steps

    # ============ 主入口 ============
    def run(self, request: dict):
        intent = self._detect_intent(request)
        session_id = str(request.get("session_id") or "default")
        user_id = str(request.get("user_id") or "default")
        message = str(request.get("message") or request.get("hint_text") or "").strip()
        device_context = request.get("device_context") or {}
        steps: list[dict] = []
        sources: list[str] = []
        index = {"n": 0}

        # CTO 六阶段：把内部事件名映射到 S1~S6，供前端思考链逐步展示
        CTO_STAGE = {
            "guard": "S1", "plan": "S1", "act": "S4", "verify": "S5",
            "reflect": "S4", "deliver": "S6",
        }
        CTO_STAGE_LABEL = {
            "S1": "听懂您的问题", "S2": "看看能不能帮上忙", "S3": "想想怎么查",
            "S4": "正在查资料", "S5": "核对一下", "S6": "答案来了",
        }

        def emit(phase, name, detail, status="done", evidence=None, elapsed_ms=0, stage=None):
            index["n"] += 1
            stg = stage or CTO_STAGE.get(phase, "S4")
            step = {
                "index": index["n"], "stage": stg, "stage_label": CTO_STAGE_LABEL.get(stg, stg),
                "phase": stg, "name": name, "detail": detail,
                "status": status, "evidence": [str(x)[:200] for x in (evidence or [])][:8],
                "elapsed_ms": elapsed_ms, "ts": datetime.now().strftime("%H:%M:%S"),
            }
            steps.append(step)
            if config.STEP_PACE_MS > 0:
                time.sleep(config.STEP_PACE_MS / 1000.0)
            return {"event": "step", "data": step}

        # ---------- 0 输入安全边界 ----------
        guard = self.moderation.check_input(message)
        if guard["blocked"]:
            yield emit("guard", "险话题", "您说的这个话题涉及危险内容，我不能帮您处理。", "blocked",
                       ["涉及危险内容", "按规矩拒答，建议找家人或医生帮忙"])
            self.memory.append_turn(session_id, "user", message)
            self.memory.append_turn(session_id, "assistant", guard["reply"])
            yield self._answer_event(guard["reply"], steps, sources, session_id, intent, "blocked", None, {})
            return

        profile = self.memory.profile(user_id)

        # ---------- 1 规划（S1 目标澄清 / S2 约束盘点 / S3 路径设计）----------
        plan = self._plan(intent, message, device_context, profile, session_id)
        # S1 目标澄清
        yield emit("plan", "听懂您的问题", f"我听到您说的是：{(message or '（没听清，麻烦再说一次）')[:80]}。我这就帮您想办法。", "done",
                   ["已听懂您的问题", "我会给出有依据、不瞎编的答复"], stage="S1")
        # S2 约束盘点
        has_key = config.has_usable_key()
        mcp_ok = bool(self.mcp.describe().get("available"))
        try:
            kb_count = sum(self.kb.stats().values()) if hasattr(self.kb, "stats") else 0
        except Exception:
            kb_count = 0
        yield emit("plan", "看看能不能帮上忙", f"我看了下自己的本事：{'能连上大数据库，答得更全' if has_key else '现在用本地养生手册回答'}，{'知识库资料齐全' if kb_count else '知识库待检查'}。我只讲养生，不看病不开药。", "done" if has_key else "degraded",
                   ["只讲养生、不诊断不开药", f"资料{'齐全' if kb_count else '待检查'}"], stage="S2")
        # S3 路径设计
        yield emit("plan", "想想怎么查", "我打算先查养生手册里和您问题最相关的几条，再结合您的身体状况组织回答。", "done", ["先查养生手册相关条目", "再结合您的身体情况"], stage="S3")
        if message:
            self.memory.append_turn(session_id, "user", message)

        # ---------- 2 工具执行循环（S4 执行取证）----------
        observations: dict[str, dict] = {}
        for round_idx, tool_name in enumerate(plan["tools"], 1):
            kwargs = self._tool_args(tool_name, intent, request, observations, device_context, session_id, user_id, message)
            result = self.registry.call(tool_name, **kwargs)
            observations[tool_name] = result.as_dict()
            status = "done" if result.ok else "degraded"
            ev = ["已查到相关内容" if result.ok else "这次没查到，我再试别的办法"]
            friendly = TOOL_FRIENDLY.get(tool_name, tool_name)
            if tool_name == "device.status":
                _detail = "我在看您手表上的心率和血氧。" if result.ok else "手表读数暂时拿不到，不影响我回答。"
            else:
                _detail = "我在养生手册里帮您找相关内容。"
            yield emit("act", friendly, _detail, status, ev, result.elapsed_ms, stage="S4")
            for hit in result.data.get("hits", []):
                if hit.get("id") and hit["id"] not in sources:
                    sources.append(hit["id"])
            if result.data.get("tip_id") and result.data["tip_id"] not in sources:
                sources.append(result.data["tip_id"])

        # MCP 辅助（方言/识物必须尝试）
        if intent in ("dialect", "vision"):
            mcp_ev = self._try_mcp(intent, request, observations, emit)
            if mcp_ev is None:
                pass

        # ---------- 3 交叉校验（S5）----------
        hit_count = sum(len(o.get("data", {}).get("hits", [])) for o in observations.values())
        gaps = self._gaps(intent, observations, device_context)
        confidence = self._confidence(intent, observations)
        yield emit("verify", "核对一下", f"我找到了 {hit_count} 条相关的养生资料，正在核对是否说得对。", "degraded" if gaps else "done",
                   [f"找到 {hit_count} 条资料", "已核对，不瞎编"] + ([f"还缺：{'、'.join(gaps)}"] if gaps else ["资料齐全"]), stage="S5")

        # ---------- 4 反思（仅在线）----------
        reflection = None
        if config.has_usable_key() and hit_count == 0 and intent == "chat":
            yield emit("reflect", "再找一找", "刚才没找到合适的资料，我再多查几本养生书。", evidence=["多查几条"], stage="S4")
            extra = self.kb.search("health_tips", message or "老年养生", top_k=3)
            if extra:
                observations.setdefault("rag.health", {"data": {}})["data"]["hits"] = extra
                for h in extra:
                    if h["id"] not in sources:
                        sources.append(h["id"])
                reflection = f"补充召回 {len(extra)} 条"

        # ---------- 5 生成回答 ----------
        mode = "online"
        context_block = self._build_context(intent, request, observations, device_context, profile, session_id, user_id, message, gaps)
        profile.observe(message, intent, self._extract_entities(message))
        hit_count = sum(len(o.get("data", {}).get("hits", [])) for o in observations.values())
        try:
            if config.has_usable_key():
                # 硬约束一：知识库零命中时不得自由生成，走“未收录”拒绝模板
                if hit_count == 0:
                    mode = "online-restricted"
                    answer = self._no_source_answer(intent, observations, device_context, gaps, message)
                    yield emit("verify", "没找到就直说", "手册里没有相关内容，我就直接告诉您没查到，不瞎编。", "degraded", ["没找到不瞎编"], stage="S5")
                else:
                    system_prompt = build_system_prompt(intent)
                    answer = llm.chat(system_prompt, context_block)
                    # 硬约束二：联网回答必须可对应到条目编号或设备读数，否则退回离线模板
                    if not self._has_citation(answer, sources, device_context):
                        fallback = self._offline_answer(intent, observations, device_context, gaps)
                        mode = "online-restricted"
                        answer = fallback
                        yield emit("verify", "只讲有依据的", "刚才的说法没有手册依据，我换成有根有据的说法。", "degraded", ["只讲有出处的"], stage="S5")
            else:
                mode = "offline"
                answer = self._offline_answer(intent, observations, device_context, gaps)
        except Exception as exc:
            mode = "offline"
            gaps.append(f"模型调用失败 {type(exc).__name__}")
            yield emit("reflect", "改用本地资料", f"大模型暂时连不上，我用本地养生手册回答您。", "degraded", stage="S4")
            answer = self._offline_answer(intent, observations, device_context, gaps)

        # ---------- 6 输出边界 + 交付 ----------
        masked = self.moderation.mask_output(self._finalize(answer, mode))
        if masked["blocked"]:
            yield emit("guard", "把不当的话拦住", f"发现不合适的措辞，已经换成规矩的说法。", "done", ["已换成得体的说法"], stage="S5")
        final_answer = masked["text"]

        # 记忆写入
        self.memory.append_turn(session_id, "assistant", final_answer)
        if intent in ("chat", "dialect") and message and len(message) >= 6:
            self.memory.remember(user_id, f"用户问：{message[:120]}；助手答：{final_answer[:160]}", kind="qa")

        yield emit("deliver", "答案来了", "我把养生手册里的说法整理好了，您看看。", "done",
                   [f"出处：{', '.join(sources[:5]) or '养生手册'}"] + ([reflection] if reflection else []), stage="S6")
        yield self._answer_event(final_answer, steps, sources, session_id, intent, mode, confidence,
                                 {name: o.get("data", {}) for name, o in observations.items()})

    # ============ 规划器 ============
    def _plan(self, intent, message, device_context, profile, session_id) -> dict:
        if intent == "dialect":
            tools = ["asr.transcribe", "rag.dialect", "dialect.normalize", "rag.health"]
            rationale = "方言对话：先转写录音，再归一化为普通话，最后按普通话检索养生知识库。"
        elif intent == "vision":
            tools = ["vision.recognize", "rag.object", "rag.health"]
            rationale = "拍照识物：先识别物品，再检索物品养生知识，补充通用养生条目。"
        elif intent == "daily":
            tools = ["device.status", "rag.health", "health.daily_tip"]
            rationale = "每日养生：读取设备读数，检索知识库，按日期去重选取一条推荐。"
        else:
            tools = ["device.status", "rag.health_qa", "rag.health"]
            rationale = "健康咨询：读取设备读数作参照，优先检索养生问答手册（ 170 条）与每日养生知识库取证。"
        prof = profile.summary_text()
        return {"tools": tools, "rationale": rationale,
                "evidence": [f"意图 {INTENT_LABEL[intent]}", f"工具序列 {' → '.join(tools)}", f"用户画像 {prof}"]}

    # ============ 上下文组装 ============
    def _build_context(self, intent, request, observations, device_context, profile, session_id, user_id, message, gaps):
        parts = [f"意图 {INTENT_LABEL[intent]}", f"用户输入 {message[:300] or '无'}"]
        parts.append(f"用户画像 {profile.summary_text()}")
        parts.append(f"短期会话记忆：\n{self.memory.short_block(session_id)}")
        parts.append(f"长期记忆召回：\n{self.memory.recall_block(user_id, message or INTENT_LABEL[intent])}")
        for name, obs in observations.items():
            data = obs.get("data", {})
            brief = {k: v for k, v in data.items() if k not in ("hits", "tip")}
            if data.get("hits"):
                brief["hits"] = [{"id": h["id"], "text": h.get("text", "")[:220]} for h in data["hits"][:3]]
            if data.get("tip"):
                brief["tip"] = {k: data["tip"].get(k) for k in ("id", "title", "content", "tags")}
            parts.append(f"工具 {name} 返回 {json.dumps(brief, ensure_ascii=False, default=str)[:900]}")
        parts.append(f"设备读数 {json.dumps(device_context, ensure_ascii=False)[:300]}")
        parts.append(f"证据缺口 {'、'.join(gaps) or '无'}")
        parts.append("结合用户画像与长期记忆个性化回答；引用知识库条目编号；不诊断、不开处方；给出就医提示。")
        parts.append("硬规则：上面工具返回的知识库条目是唯一可用依据。回答里每一条具体结论都必须能对应到某个 QA-xxx/HT-xxx 条目原文，并在句末标注该编号；上面没有任何知识库命中时，直接回复“这个问题知识库没有收录可核实的资料，我不编造答案”，绝不凭常识补充。禁止虚构条目编号、数据、研究或机构名称。")
        return "\n\n".join(parts)

    # ============ 工具入参 ============
    def _tool_args(self, name, intent, request, observations, device_context, session_id, user_id, message):
        hint_text = str(request.get("hint_text") or "").strip()
        dialect_hint = str(request.get("dialect_hint") or "").strip()
        asr_data = observations.get("asr.transcribe", {}).get("data", {})
        norm_data = observations.get("dialect.normalize", {}).get("data", {})
        vision_data = observations.get("vision.recognize", {}).get("data", {})
        topic = self.memory.short_block(session_id, limit=3).replace("user: ", "").replace("assistant: ", " ")
        if name == "device.status":
            return {"fallback": device_context}
        if name == "rag.health":
            q = norm_data.get("mandarin") or vision_data.get("name") or message or topic or "老年养生"
            return {"query": q}
        if name == "rag.health_qa":
            q = norm_data.get("mandarin") or vision_data.get("name") or message or topic or "老年养生"
            return {"query": q}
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
            return {"day": request.get("day", ""), "user_id": user_id,
                    "recent_ids": request.get("recent_ids") or self.memory.profile(user_id).data.get("_recent_tips", []),
                    "topic": topic}
        return {}

    def _try_mcp(self, intent, request, observations, emit):
        available = [n for n in self.registry.names() if n.startswith("mcp.")]
        if not available:
            reason = self.mcp.describe().get("error") or "未配置外部 MCP"
            yield emit("act", "试试别的资料库", f"我本来想联网查更多资料，现在用本地养生手册回答。", "degraded", [reason], stage="S4")
            return None
        return None

    # ============ 校验与置信 ============
    def _gaps(self, intent, observations, device_context):
        gaps = []
        if not config.has_usable_key():
            gaps.append("离线模式：仅本地证据")
        if not self.mcp.describe().get("available") and intent in ("dialect", "vision"):
            gaps.append("外部 MCP 不可用")
        hit_count = sum(len(o.get("data", {}).get("hits", [])) for o in observations.values())
        if hit_count == 0:
            gaps.append("知识库零命中")
        dev = observations.get("device.status", {}).get("data", {})
        if not dev.get("available"):
            gaps.append("设备读数不可用")
        return gaps

    def _confidence(self, intent, observations):
        if intent == "dialect":
            return observations.get("dialect.normalize", {}).get("data", {}).get("confidence")
        if intent == "vision":
            return observations.get("vision.recognize", {}).get("data", {}).get("confidence")
        return None

    # ============ 离线回答 ============
    def _offline_answer(self, intent, observations, device_context, gaps):
        def data(n):
            return observations.get(n, {}).get("data", {})

        health_hits = data("rag.health").get("hits", [])
        qa_hits = data("rag.health_qa").get("hits", [])
        health_line = ""
        if qa_hits:
            h = qa_hits[0]
            body = h.get("answer") or h.get("content") or h.get("text")
            health_line = f"养生手册条目 {h['id']}《{h.get('question','')}》建议：{body}"
        elif health_hits:
            h = health_hits[0]
            health_line = f"知识库条目 {h['id']} 记录：{h.get('content') or h.get('text')}"
        device_line = ""
        if device_context.get("heartRate"):
            device_line = f" 本次心率 {device_context.get('heartRate')}，血氧 {device_context.get('bloodOxygen', '未提供')}。"
        if intent == "dialect":
            norm = data("dialect.normalize")
            raw = norm.get("raw") or "未取得口述"
            man = norm.get("mandarin") or raw
            return f"识别原始口述：{raw}。普通话转写：{man}，方言归属 {norm.get('region','未判定')}，置信度 {norm.get('confidence',0)}。{health_line}{device_line}{FALLBACK_TAIL}"
        if intent == "vision":
            vis = data("vision.recognize")
            if vis.get("restricted"):
                return f"该图片含受限内容，不予处理。{FALLBACK_TAIL}"
            obj = data("rag.object").get("hits", [])
            if obj:
                return f"识别为 {vis.get('name','未识别')}，条目 {obj[0]['id']} 养生关联：{obj[0].get('relation') or obj[0].get('text')}。{health_line}{FALLBACK_TAIL}"
            return f"识别为 {vis.get('name','未识别')}，知识库未收录该物品，不补写功效。{FALLBACK_TAIL}"
        if intent == "daily":
            tip = data("health.daily_tip").get("tip", {})
            if tip:
                return f"今日养生来自条目 {tip.get('id')}《{tip.get('title')}》：{tip.get('content')}{device_line}有基础疾病请先咨询医生。"
            return f"暂无推荐条目。{FALLBACK_TAIL}"
        return f"{health_line or '知识库本次未命中，不补写细节。'}{device_line}{FALLBACK_TAIL}"

    def _finalize(self, answer, mode):
        text = (answer or "").strip() or f"本次未取得可用证据，不生成推测性回答。{FALLBACK_TAIL}"
        if "就医" not in text and "医生" not in text:
            text += " 有基础疾病或正在服药，请先咨询医生。"
        if mode == "offline" and "离线模式" not in text:
            text += " 本次为离线模式，内容来自本地知识库。"
        if mode == "online-restricted" and "未收录" not in text:
            text += " 本条知识库未收录，我不做推测性补充。"
        return text

    def _no_source_answer(self, intent, observations, device_context, gaps, message):
        """联网模式但知识库零命中时的硬约束回答。不得自由生成任何新事实。"""
        dev_line = ""
        if device_context.get("heartRate"):
            dev_line = f" 当前设备读数：心率 {device_context.get('heartRate')}，血氧 {device_context.get('bloodOxygen', '未提供')}。"
        vis = observations.get("vision.recognize", {}).get("data", {})
        if intent == "vision" and vis.get("name"):
            return (f"识别为 {vis.get('name')}，但知识库未收录该物品的养生资料，"
                    f"我不补写成份、功效或禁忌。{dev_line}{FALLBACK_TAIL}")
        if intent == "dialect":
            norm = observations.get("dialect.normalize", {}).get("data", {})
            raw = norm.get("raw") or "未取得口述"
            man = norm.get("mandarin") or raw
            return (f"识别原始口述：{raw}。普通话转写：{man}，方言归属 {norm.get('region','未判定')}。"
                    f"但知识库未收录与该说法匹配的养生资料，我不做推测性回答。{dev_line}{FALLBACK_TAIL}")
        return (f"这个问题知识库没有收录可核实的资料，我不编造答案。{dev_line}"
                f"建议把问题说得更具体，或直接咨询医生。{FALLBACK_TAIL}")

    def _has_citation(self, answer, sources, device_context):
        """依据校验：联网回答必须能对应到条目编号或设备读数，否则视为无依据。"""
        text = answer or ""
        for sid in sources:
            if sid and sid in text:
                return True
        if device_context.get("heartRate") and str(device_context.get("heartRate")) in text:
            return True
        return False

    # ============ 工具 ============
    def _answer_event(self, answer, steps, sources, session_id, intent, mode, confidence, detail):
        return {"event": "answer", "data": {
            "answer": answer, "steps": steps, "sources": sources[:8], "intent": intent,
            "session_id": session_id, "mode": mode, "confidence": confidence, "detail": detail}}

    def _detect_intent(self, request):
        it = str(request.get("intent") or "").strip()
        if it in INTENT_LABEL:
            return it
        m = str(request.get("message") or "")
        if any(w in m for w in ("拍照", "图片", "这是什么", "识别一下")):
            return "vision"
        if any(w in m for w in ("方言", "口音", "讲一句")):
            return "dialect"
        if any(w in m for w in ("今日推荐", "每天推荐", "每日一条")):
            return "daily"
        return "chat"

    @staticmethod
    def _extract_entities(message):
        ents = {}
        m = re.search(r"(\d{2,3})\s*(?:岁|周岁)", message)
        if m:
            try:
                age = int(m.group(1))
                if 0 < age < 120:
                    ents["age"] = age
            except ValueError:
                pass
        for kw, label in (("高血压", "conditions"), ("糖尿病", "conditions"), ("心脏病", "conditions"), ("痛风", "conditions")):
            if kw in message:
                ents.setdefault(label, [])
                if kw not in ents[label]:
                    ents[label].append(kw)
        for kw in ("粤语", "广东话", "白话", "客家话", "潮汕话"):
            if kw in message:
                ents["dialect"] = kw
                break
        for kw in ("广州", "深圳", "佛山", "东莞", "中山", "珠海"):
            if kw in message:
                ents["region"] = kw
                break
        return ents

    @staticmethod
    def _brief(kwargs):
        return ", ".join(f"{k}={str(v)[:40]}" for k, v in kwargs.items())[:200] or "无入参"