import json

from agent.intent_router import format_skill_only_answer, prefetch
from agent.memory import MemoryStore
from agent.qwen_client import QwenClient, parse_react_step
from agent.skills import SKILL_DESCRIPTIONS, registry
from config import DASHSCOPE_API_KEY, MAX_REACT_STEPS, QWEN_ENABLE_SEARCH

XIAOHUA_SYSTEM = """你是「小花」，福禄寿 App 里的老年人养生智能助手。

你必须：
1. **先理解用户问题的核心**，第一句话就正面回答，不要答非所问
2. **优先依据联网检索到的最新可靠信息**组织回答（权威健康科普、官方指南等）
3. App 设备数据（心率/血氧）只能使用用户提供的数值，禁止编造；设备离线要说明数据可能不是实时
4. 不要堆砌与用户问题无关的养生条目
5. 语气温和简洁，3～8 句或短分点；用药/急症须提醒咨询医生
6. 若联网与本地数据都不足以回答，诚实说明，不要瞎编"""

ANSWER_USER_TEMPLATE = """【App 实时设备数据（只能引用此处数值，禁止编造）】
{device_context}

【本地结构化参考（设备/记忆，与问题无关则忽略）】
{skill_data}

【长期记忆】
{memory_context}

【用户问题】
{message}

请结合联网搜索到的可靠信息，直接、准确回答上述问题。"""

REACT_SYSTEM = """你是小花的工具调度模块。可用工具：
{skills}
格式：Thought / Action / Action Input，或 Final Answer。"""


class ReactAgent:
    def __init__(self, memory: MemoryStore | None = None):
        self.llm = QwenClient()
        self.memory = memory or MemoryStore()

    def chat(
        self,
        message: str,
        session_id: str = "default",
        user_id: str = "default",
        device_context: dict | None = None,
    ) -> dict:
        self.memory.ensure_session(session_id, user_id)
        self.memory.add_message(session_id, "user", message)

        memory_block = self.memory.get_context_block(session_id, user_id)
        ctx = {
            "memory": self.memory,
            "user_id": user_id,
            "session_id": session_id,
            "device_context": device_context or {},
            "llm": self.llm,
        }

        steps = []
        skill_lines = []

        for skill_name, observation in prefetch(message, ctx):
            skill_lines.append(f"[{skill_name}]\n{observation}")
            steps.append({"type": "prefetch", "skill": skill_name, "observation": observation})

        skill_data = "\n\n".join(skill_lines) if skill_lines else "（无）"
        device_str = self._format_device_context(device_context)

        if not DASHSCOPE_API_KEY:
            answer = format_skill_only_answer(message, [])
            self.memory.add_message(session_id, "assistant", answer)
            steps.append({"type": "fallback", "reason": "missing_api_key"})
            return {"answer": answer, "steps": steps, "session_id": session_id}

        synth_error = None
        try:
            answer = self._generate_with_llm_search(
                message, memory_block, skill_data, device_str
            )
            self.memory.add_message(session_id, "assistant", answer)
            self._maybe_remember(message, answer)
            steps.append({
                "type": "llm_search",
                "mode": "qwen+forced_search",
                "search_enabled": QWEN_ENABLE_SEARCH,
            })
            return {"answer": answer, "steps": steps, "session_id": session_id}
        except Exception as e:
            synth_error = str(e)
            steps.append({"type": "llm_search_error", "error": synth_error})

        react_result = self._react_loop(
            message, memory_block, skill_data, device_str, ctx, steps
        )
        if react_result:
            return react_result

        answer = (
            f"小花暂时无法生成回答。请检查 DASHSCOPE_API_KEY 是否有效、账户是否有 qwen-plus 额度。"
            f"（{synth_error or '未知错误'}）"
        )
        self.memory.add_message(session_id, "assistant", answer)
        return {"answer": answer, "steps": steps, "session_id": session_id}

    def _format_device_context(self, device_context: dict | None) -> str:
        if not device_context:
            return "（前端未附带设备数据；若问心率血氧，请说明以 App 监测为准或稍后重试）"
        return json.dumps(device_context, ensure_ascii=False, indent=2)

    def _generate_with_llm_search(
        self,
        message: str,
        memory_context: str,
        skill_data: str,
        device_context: str,
    ) -> str:
        """主路径：通义千问 + 强制联网搜索，生成精准回答"""
        user_content = ANSWER_USER_TEMPLATE.format(
            device_context=device_context,
            skill_data=skill_data,
            memory_context=memory_context or "（无）",
            message=message,
        )
        messages = [
            {"role": "system", "content": XIAOHUA_SYSTEM},
            {"role": "user", "content": user_content},
        ]
        return self.llm.chat(
            messages,
            temperature=0.35,
            enable_search=QWEN_ENABLE_SEARCH,
            forced_search=True,
        )

    def _react_loop(
        self,
        message: str,
        context_block: str,
        skill_data: str,
        device_str: str,
        ctx: dict,
        steps: list,
    ) -> dict | None:
        session_id = ctx["session_id"]
        pad = skill_data

        for _ in range(MAX_REACT_STEPS):
            user_content = f"""【设备数据】
{device_str}

【上下文】
{context_block}

【用户问题】
{message}

【已执行步骤】
{pad or '（尚无）'}"""

            messages = [
                {"role": "system", "content": REACT_SYSTEM.format(skills=SKILL_DESCRIPTIONS)},
                {"role": "user", "content": user_content},
            ]

            try:
                llm_out = self.llm.chat(
                    messages, enable_search=True, forced_search=True, temperature=0.4
                )
            except Exception:
                return None

            parsed = parse_react_step(llm_out)
            steps.append(parsed)

            if parsed["final_answer"]:
                answer = parsed["final_answer"]
                self.memory.add_message(session_id, "assistant", answer)
                return {"answer": answer, "steps": steps, "session_id": session_id}

            action = parsed["action"].strip().lower()
            if action in ("finish", "none", ""):
                answer = parsed["thought"] or llm_out
                self.memory.add_message(session_id, "assistant", answer)
                return {"answer": answer, "steps": steps, "session_id": session_id}

            skill = registry.get(action)
            observation = (
                skill.run(parsed["action_input"] or message, ctx)
                if skill
                else f"未知工具，可用：{', '.join(registry.names())}"
            )
            pad += f"\nAction: {action}\nObservation: {observation}\n"

        return None

    def _maybe_remember(self, question: str, answer: str):
        if "记住" in question or "我叫" in question or "我有" in question:
            self.memory.add_fact("default", question[:100], "user_profile")
