"""模型调用层。使用标准库 urllib 走 OpenAI 兼容接口，避免额外 HTTP 依赖。"""

import json
import re
import urllib.error
import urllib.request

import config


class LLMError(Exception):
    pass


def _post(payload: dict, timeout: int | None = None) -> dict:
    if not config.has_usable_key():
        raise LLMError("模型密钥未配置或仍是占位符")
    url = f"{config.LLM_BASE_URL}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.DASHSCOPE_API_KEY}",
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout or config.LLM_TIMEOUT_S) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise LLMError(f"模型接口返回状态码 {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"模型接口不可达: {type(exc).__name__}") from exc
    except json.JSONDecodeError as exc:
        raise LLMError("模型接口响应不是合法 JSON") from exc


def chat(system_prompt: str, user_content: str, temperature: float = 0.3) -> str:
    payload = {
        "model": config.QWEN_MODEL,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }
    body = _post(payload)
    try:
        return body["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("模型响应缺少 choices 内容") from exc


VISION_INSTRUCTION = """只做物品识别。返回严格 JSON，不要 Markdown 代码块，不要解释文字。
字段固定为 name、category、confidence、visible_features。
confidence 取 0 到 1 的小数。visible_features 是最多三项的中文字符串数组。
若图片含人像、处方、化验单、病历，name 填 restricted，category 填 restricted，confidence 填 0。"""


def recognize_image(image_data_url: str) -> dict:
    payload = {
        "model": config.QWEN_VL_MODEL,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": VISION_INSTRUCTION},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                    {"type": "text", "text": "识别这张图里的物品"},
                ],
            },
        ],
    }
    body = _post(payload, timeout=max(config.LLM_TIMEOUT_S, 30))
    try:
        raw = body["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("视觉模型响应缺少 choices 内容") from exc
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMError("视觉模型未返回合法 JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("视觉模型返回结构不是对象")
    return {
        "name": str(parsed.get("name", "unknown")),
        "category": str(parsed.get("category", "unknown")),
        "confidence": float(parsed.get("confidence", 0) or 0),
        "visible_features": [str(x) for x in (parsed.get("visible_features") or [])][:3],
    }
