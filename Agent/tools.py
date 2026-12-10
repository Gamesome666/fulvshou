"""工具注册表。

RAG 检索、语音转写、方言归一化、图片识别、每日推荐、设备读数、外部 MCP 工具统一在此登记。
CTO 思维链只按名称调用，不直接依赖具体实现。
"""

import base64
import hashlib
import json
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import config
import llm
import rag

SEASON_BY_MONTH = {
    12: "冬", 1: "冬", 2: "冬",
    3: "春", 4: "春", 5: "春",
    6: "夏", 7: "夏", 8: "夏",
    9: "秋", 10: "秋", 11: "秋",
}


@dataclass
class ToolResult:
    ok: bool
    name: str
    source: str
    summary: str
    data: dict = field(default_factory=dict)
    elapsed_ms: int = 0

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "name": self.name,
            "source": self.source,
            "summary": self.summary,
            "data": self.data,
            "elapsed_ms": self.elapsed_ms,
        }


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, dict] = {}

    def register(self, name: str, description: str, fn, source: str = "local") -> None:
        self._tools[name] = {"name": name, "description": description, "fn": fn, "source": source}

    def describe(self) -> list[dict]:
        return [
            {"name": item["name"], "description": item["description"], "source": item["source"]}
            for item in self._tools.values()
        ]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def call(self, name: str, **kwargs) -> ToolResult:
        item = self._tools.get(name)
        if not item:
            return ToolResult(False, name, "registry", f"工具 {name} 未注册")
        started = time.perf_counter()
        try:
            payload = item["fn"](**kwargs)
            if not isinstance(payload, dict):
                payload = {"value": payload}
            ok = bool(payload.pop("ok", True))
            summary = str(payload.pop("summary", "")) or _shorten(payload)
            elapsed = int((time.perf_counter() - started) * 1000)
            return ToolResult(ok, name, item["source"], summary[:300], payload, elapsed)
        except Exception as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            return ToolResult(False, name, item["source"], f"{type(exc).__name__}: {exc}"[:300], {}, elapsed)


def _shorten(payload: dict) -> str:
    try:
        return json.dumps(payload, ensure_ascii=False)[:220]
    except (TypeError, ValueError):
        return str(payload)[:220]


def build_registry(kb: rag.KnowledgeBase, mcp) -> ToolRegistry:
    registry = ToolRegistry()

    def rag_query(collection: str, query: str, top_k: int | None = None):
        hits = kb.search(collection, query, top_k)
        return {
            "hits": hits,
            "count": len(hits),
            "summary": f"{collection} 命中 {len(hits)} 条，{rag.format_hits(hits)}",
        }

    registry.register("rag.dialect", "检索方言词库，返回方言词与普通话对照", lambda query, top_k=None: rag_query("dialect_lexicon", query, top_k), "rag")
    registry.register("rag.object", "检索物品养生知识库，返回物品关联说明", lambda query, top_k=None: rag_query("object_health", query, top_k), "rag")
    registry.register("rag.health", "检索每日养生知识库，返回带编号的养生条目", lambda query, top_k=None: rag_query("health_tips", query, top_k), "rag")
    registry.register("rag.health_qa", "检索老年人养生问答手册（170 条），返回带编号的问答条目", lambda query, top_k=None: rag_query("health_qa", query, top_k), "rag")

    def _dialect_docs():
        """合并所有以 dialect_ 开头的方言词库集合。"""
        merged = []
        for name in kb.names():
            if name.startswith("dialect"):
                merged.extend(kb.docs(name))
        return merged

    def normalize(raw_text: str, dialect_hint: str = "", top_k: int | None = None):
        """把方言原始文本换成普通话。

        先做字面命中，再对未命中的词条做模糊匹配。真实语音识别结果与词库字面
        常有出入，例如「唔够瞓」被识别成「唔够睡」，模糊匹配能把这类差异补回来。
        """
        raw = (raw_text or "").strip()
        docs = _dialect_docs()
        if dialect_hint:
            docs = sorted(docs, key=lambda d: 0 if d.get("region") == dialect_hint else 1)
        hits = []
        for _n in kb.names():
            if _n.startswith("dialect"):
                hits.extend(rag_query(_n, raw, top_k or 6)["hits"])
        matched = []
        seen_ids = set()
        mandarin = raw
        for doc in sorted(docs, key=lambda d: len(str(d.get("source", ""))), reverse=True):
            source = str(doc.get("source", ""))
            if source and source in mandarin:
                mandarin = mandarin.replace(source, str(doc.get("mandarin", source)))
                matched.append({"id": doc["id"], "source": source, "mandarin": doc.get("mandarin"), "region": doc.get("region"), "match": "exact"})
                seen_ids.add(doc["id"])

        # 模糊匹配：词库字面没出现，但与识别文本高度相似
        fuzzy = []
        if raw:
            for doc in docs:
                if doc["id"] in seen_ids:
                    continue
                source = str(doc.get("source", ""))
                if len(source) < 2:
                    continue
                matcher = SequenceMatcher(None, source, raw)
                longest = matcher.find_longest_match(0, len(source), 0, len(raw)).size
                # 词条被整句包含，或与整句达到足够相似度，都算命中候选
                if longest < 2 and matcher.ratio() < 0.45:
                    continue
                score = matcher.ratio()
                if score < 0.34:
                    continue
                fuzzy.append({"id": doc["id"], "source": source, "mandarin": doc.get("mandarin"), "region": doc.get("region"), "match": "fuzzy", "score": round(score, 3)})
        fuzzy.sort(key=lambda item: item["score"], reverse=True)
        fuzzy = fuzzy[:5]

        regions = [item["region"] for item in matched if item.get("region")]
        region = max(set(regions), key=regions.count) if regions else "未判定"
        if not region and fuzzy:
            region = fuzzy[0].get("region", "未判定")
        if not raw:
            confidence = 0.0
        elif not matched and not fuzzy:
            confidence = 0.3
        elif len(matched) >= 2:
            confidence = 0.95
        elif len(matched) == 1:
            confidence = 0.78
        else:
            confidence = round(min(0.75, 0.45 + 0.3 * len(fuzzy)), 3)
        return {
            "raw": raw,
            "mandarin": mandarin,
            "region": region,
            "confidence": confidence,
            "matched": matched,
            "fuzzy": fuzzy,
            "hit_ids": [hit["id"] for hit in hits],
            "unmapped": [] if (matched or fuzzy) else [raw],
            "summary": f"转写 {mandarin}，方言归属 {region}，置信度 {confidence}，字面命中 {len(matched)} 条，模糊命中 {len(fuzzy)} 条",
        }

    registry.register("dialect.normalize", "把方言原始文本转成普通话并给出置信度", normalize, "rag")

    def dialect_candidates(raw_text: str = "", dialect_hint: str = "", top_k: int = 5):
        """按相似度给出方言词库候选，供用户在识别不准时直接点选纠正。"""
        raw = (raw_text or "").strip()
        docs = _dialect_docs()
        if dialect_hint:
            docs = sorted(docs, key=lambda d: 0 if d.get("region") == dialect_hint else 1)
        scored = []
        for doc in docs:
            source = str(doc.get("source", ""))
            if not source:
                continue
            if raw and source in raw:
                score = 1.0
            else:
                matcher = SequenceMatcher(None, source, raw) if raw else None
                score = matcher.ratio() if matcher else 0.0
                if matcher and matcher.find_longest_match(0, len(source), 0, len(raw)).size >= 2:
                    score = max(score, 0.55)
            scored.append({
                "id": doc["id"],
                "source": source,
                "mandarin": doc.get("mandarin", ""),
                "region": doc.get("region", ""),
                "score": round(score, 3),
                "exact": bool(raw and source in raw),
            })
        scored.sort(key=lambda item: (item["exact"], item["score"]), reverse=True)
        limit = top_k or 5
        return {
            "candidates": scored[:limit],
            "count": len(scored[:limit]),
            "summary": f"给出 {len(scored[:limit])} 条候选，最高相似度 {scored[0]['score'] if scored else 0}",
        }

    registry.register("dialect.candidates", "给出与识别文本最接近的方言词条候选", dialect_candidates, "rag")

    def asr(audio_path: str = "", hint_text: str = "", dialect_hint: str = ""):
        """语音转写。优先云端 DashScope，其次本地 Vosk 离线模型，再次外部 MCP，最后用前端文本兜底。"""
        import asr_engine

        reason = []
        result = asr_engine.transcribe(audio_path, dialect_hint) if audio_path else {"text": "", "ok": False, "reason": "没有收到音频"}
        if result.get("ok"):
            return {
                "text": result["text"],
                "provider": result.get("provider", "none"),
                "confidence": result.get("confidence", 0),
                "duration": result.get("duration", 0),
                "dialect_hint": dialect_hint,
                "summary": result.get("summary", ""),
            }
        if result.get("reason"):
            reason.append(result["reason"])
        if getattr(mcp, "available", lambda: False)():
            for tool in mcp.list_tools():
                name = str(tool.get("name", "")).lower()
                if any(key in name for key in ("asr", "speech", "transcribe", "audio")):
                    try:
                        payload = mcp.call_tool(tool["name"], {"audio_path": audio_path, "dialect_hint": dialect_hint})
                        text = str(payload.get("text", "")).strip()
                        if text:
                            return {"text": text[:500], "provider": f"mcp:{tool['name']}", "confidence": 0.8, "dialect_hint": dialect_hint, "summary": "外部 MCP 语音工具返回识别文本"}
                    except Exception as exc:
                        reason.append(f"MCP 语音工具失败 {type(exc).__name__}")
        if hint_text.strip():
            return {"text": hint_text.strip(), "provider": "offline_hint", "confidence": 0.5, "dialect_hint": dialect_hint, "note": "离线文本输入，仅用于验收与无密钥环境", "summary": "采用前端传入文本作为识别结果"}
        return {"ok": False, "text": "", "provider": "none", "confidence": 0.0, "reason": "；".join(reason) or "没有可用的语音识别通道", "summary": "语音识别失败，未提供可用音频或文本"}

    registry.register("asr.transcribe", "把录音转成原始文本，支持云端 SDK、本地离线模型、外部 MCP 与离线文本四种来源", asr, "tool")

    def dialect_eval(reference: str = "", hypothesis: str = ""):
        """对比标准句与识别句，给出逐字对齐、准确率与错误率。"""
        import asr_engine

        result = asr_engine.evaluate(reference, hypothesis)
        result["summary"] = result["summary"]
        return result

    registry.register("dialect.eval", "把识别文本与标准答案逐字比对，给出准确率与错误明细", dialect_eval, "local")

    def vision(image_data_url: str = "", image_path: str = "", hint_text: str = "", mime: str = "image/jpeg"):
        data_url = image_data_url
        if not data_url and image_path and Path(image_path).exists():
            raw = Path(image_path).read_bytes()
            data_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        reason = []
        if data_url and config.has_usable_key():
            try:
                parsed = llm.recognize_image(data_url)
                if parsed["name"] == "restricted":
                    return {"ok": False, "name": "restricted", "category": "restricted", "confidence": 0.0, "restricted": True, "provider": "qwen-vl", "reason": "图像内容不在处理范围内", "summary": "图像含受限内容，服务不描述细节"}
                return {**parsed, "provider": "qwen-vl", "restricted": False, "summary": f"视觉模型识别为 {parsed['name']}，置信度 {parsed['confidence']}"}
            except Exception as exc:
                reason.append(f"视觉模型失败 {type(exc).__name__}")
        else:
            reason.append("无可用图片或模型密钥")
        if getattr(mcp, "available", lambda: False)():
            for tool in mcp.list_tools():
                name = str(tool.get("name", "")).lower()
                if any(key in name for key in ("vision", "image", "ocr", "识别")):
                    try:
                        payload = mcp.call_tool(tool["name"], {"image": data_url, "hint": hint_text})
                        text = payload.get("text", "").strip()
                        if text:
                            return {"ok": True, "name": text[:60], "category": "外部工具返回", "confidence": 0.7, "provider": f"mcp:{tool['name']}", "restricted": False, "visible_features": [], "summary": "外部 MCP 视觉工具返回识别结果"}
                    except Exception as exc:
                        reason.append(f"MCP 视觉工具失败 {type(exc).__name__}")
        if hint_text.strip():
            return {"ok": True, "name": hint_text.strip(), "category": "文本输入", "confidence": 0.5, "provider": "offline_hint", "restricted": False, "visible_features": [], "note": "离线物品名输入，仅用于验收与无密钥环境", "summary": "采用前端传入物品名作为识别结果"}
        return {"ok": False, "name": "", "category": "", "confidence": 0.0, "provider": "none", "restricted": False, "reason": "；".join(reason), "summary": "图片识别失败，未提供可用图片或物品名"}

    registry.register("vision.recognize", "识别图片中的物品，支持视觉模型、外部 MCP 与离线物品名", vision, "tool")

    def device_status(fallback: dict | None = None):
        fallback = fallback or {}
        try:
            request = urllib.request.Request(config.HEALTH_API_BASE + "/api/data", method="GET")
            with urllib.request.urlopen(request, timeout=3) as response:
                raw = json.loads(response.read().decode("utf-8"))
            payload = raw.get("data", raw) if isinstance(raw, dict) else {}
            return {"available": True, "source": "health-api", "heartRate": payload.get("heartRate"), "bloodOxygen": payload.get("bloodOxygen"), "temperature": payload.get("temperature"), "online": payload.get("online"), "summary": "健康数据服务返回最新读数"}
        except Exception:
            if fallback:
                return {"available": True, "source": "frontend-context", **{k: fallback.get(k) for k in ("heartRate", "bloodOxygen", "temperature", "online", "status")}, "summary": "健康数据服务不可达，采用前端传入的设备读数"}
            return {"available": False, "source": "none", "reason": "健康数据服务不可达且无前端读数", "summary": "设备读数不可用，回答不引用任何数值"}

    registry.register("device.status", "读取心率血氧等设备读数，失败时回退到前端上下文", device_status, "tool")

    def daily_tip(day: str = "", user_id: str = "default", recent_ids: list | None = None, topic: str = ""):
        today = day or date.today().isoformat()
        recent = set(recent_ids or [])
        season = SEASON_BY_MONTH.get(int(today[5:7]), "通用") if len(today) >= 7 else "通用"
        docs = kb.docs("health_tips")
        pool = [d for d in docs if season in d.get("tags", []) or "通用" in d.get("tags", [])]
        if not pool:
            pool = docs
        fresh = [d for d in pool if d["id"] not in recent]
        used_pool, fallback_reason = (fresh, "") if fresh else (pool, "近七条已全部出现，回退到候选首条")
        seed = hashlib.sha256(f"{today}|{user_id}|{len(used_pool)}".encode("utf-8")).hexdigest()
        index = int(seed[:8], 16) % max(1, len(used_pool))
        chosen = used_pool[index] if used_pool else {}
        return {
            "tip": chosen,
            "tip_id": chosen.get("id", ""),
            "season": season,
            "candidate_count": len(used_pool),
            "fallback_reason": fallback_reason,
            "topic_hint": topic,
            "summary": f"按日期与用户选取 {chosen.get('id', '无')}，季节标签 {season}，候选 {len(used_pool)} 条，主题词 {topic or '无'}",
        }

    registry.register("health.daily_tip", "按日期和用户确定性选取一条养生知识，排除近七条", daily_tip, "tool")

    if getattr(mcp, "available", lambda: False)():
        for tool in mcp.list_tools():
            tool_name = str(tool["name"])
            description = str(tool.get("description", "外部 MCP 工具"))[:200]

            def make_call(name=tool_name):
                def _call(**kwargs):
                    payload = mcp.call_tool(name, kwargs)
                    return {"text": payload.get("text", ""), "tool": name, "summary": f"外部 MCP 工具 {name} 返回结果"}
                return _call

            registry.register(f"mcp.{tool_name}", description, make_call(), "mcp")

    return registry


def image_to_data_url(path: str, mime: str = "image/jpeg") -> str:
    raw = Path(path).read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
