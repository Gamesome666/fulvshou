import re

import httpx

from config import DASHSCOPE_API_KEY, QWEN_MODEL

API_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"


class QwenClient:
    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.5,
        enable_search: bool = False,
        forced_search: bool = False,
    ) -> str:
        if not DASHSCOPE_API_KEY:
            raise RuntimeError(
                "未配置 DASHSCOPE_API_KEY，请在 ai-server/.env 中填写通义千问 API Key"
            )

        payload = {
            "model": QWEN_MODEL,
            "messages": messages,
            "temperature": temperature,
        }
        if enable_search:
            payload["enable_search"] = True
            payload["search_options"] = {
                "forced_search": forced_search,
                "enable_source": True,
                "enable_citation": False,
                "search_strategy": "pro",
            }

        headers = {
            "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=120.0) as client:
            res = client.post(API_URL, json=payload, headers=headers)
            if res.status_code != 200:
                err_body = res.text[:500]
                raise RuntimeError(f"千问 API 错误 HTTP {res.status_code}: {err_body}")
            data = res.json()
            if data.get("error"):
                raise RuntimeError(data["error"].get("message", str(data["error"])))
            return data["choices"][0]["message"]["content"]


def parse_react_step(text: str) -> dict:
    result = {"thought": "", "action": "", "action_input": "", "final_answer": ""}

    thought = re.search(r"Thought:\s*(.+?)(?=\n(?:Action:|Final Answer:)|$)", text, re.S)
    if thought:
        result["thought"] = thought.group(1).strip()

    final = re.search(r"Final Answer:\s*(.+)", text, re.S)
    if final:
        result["final_answer"] = final.group(1).strip()
        return result

    action = re.search(r"Action:\s*(.+)", text)
    action_input = re.search(r"Action Input:\s*(.+?)(?=\n|$)", text, re.S)
    if action:
        result["action"] = action.group(1).strip()
    if action_input:
        result["action_input"] = action_input.group(1).strip()

    return result
