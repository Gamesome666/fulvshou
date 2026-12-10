"""验收自检。按 prompts/90_验收标准.md 的编号逐条检查。

运行方式：在 fulvshou/Agent 目录下执行 python selfcheck.py
任一 FAIL 时退出码为 1。脚本不需要启动服务，不需要安装 FastAPI。
"""

import re
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import config

config.STEP_PACE_MS = 0

from cto_chain import CTOChain, SessionMemory  # noqa: E402
from mcp_client import MCPClient  # noqa: E402
from prompt_loader import build_system_prompt, prompt_manifest  # noqa: E402
from rag import KnowledgeBase  # noqa: E402
from tools import build_registry  # noqa: E402

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT.parent
RESULTS: list[tuple[str, str, str, str]] = []
KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9]{16,}")


def record(code: str, title: str, passed: bool, detail: str) -> None:
    RESULTS.append((code, title, "PASS" if passed else "FAIL", detail))


def read(relative: str) -> str:
    path = FRONTEND / relative
    return path.read_text(encoding="utf-8") if path.exists() else ""


def check_config_and_keys(kb) -> None:
    env = ROOT / ".env"
    example = ROOT / ".env.example"
    gitignore = (FRONTEND / ".gitignore").read_text(encoding="utf-8") if (FRONTEND / ".gitignore").exists() else ""
    ok = env.exists() and example.exists() and ".env" in gitignore
    ok = ok and not KEY_PATTERN.search(env.read_text(encoding="utf-8") if env.exists() else "")
    ok = ok and not KEY_PATTERN.search(example.read_text(encoding="utf-8") if example.exists() else "")
    record("AC-01", "密钥文件隔离", ok, f".env 存在 {env.exists()}，.gitignore 已排除 {'.env' in gitignore}")

    sources = [p for p in ROOT.rglob("*.py")] + [p for p in (FRONTEND / "utils").glob("*.js")]
    offenders = [str(p.name) for p in sources if KEY_PATTERN.search(p.read_text(encoding="utf-8"))]
    record("AC-02", "源码无硬编码密钥", not offenders, f"扫描 {len(sources)} 个源码文件，命中 {len(offenders)} 处")

    frontend_config = read("utils/config.js")
    port_ok = config.AGENT_PORT == 8001 and "AGENT_PORT = 8001" in frontend_config
    record("AC-03", "前后端端口一致", port_ok, f"Agent/.env 端口 {config.AGENT_PORT}")

    manifest = prompt_manifest()
    all_prompts = all(item["exists"] and item["bytes"] > 100 for item in manifest.values())
    boundary = read("Agent/prompts/00_角色与规则边界.md")
    cto = read("Agent/prompts/10_CTO思维链.md")
    acceptance = read("Agent/prompts/90_验收标准.md")
    ids_ok = all(f"R-{n:02d}" in boundary for n in (1, 5, 10, 15, 22))
    ids_ok = ids_ok and all(f"S{n}" in cto for n in range(1, 7))
    ids_ok = ids_ok and all(f"AC-{n:02d}" in acceptance for n in (1, 6, 11, 14, 18))
    record("AC-04", "六份提示词与规则编号齐全", all_prompts and ids_ok, f"文件 {len(manifest)} 份，编号齐全 {ids_ok}")

    try:
        system = build_system_prompt("dialect")
        merged = "角色与规则边界" in system and "CTO 思维链" in system and "方言识别" in system
    except Exception as exc:
        merged, system = False, str(exc)
    record("AC-05", "系统提示词按意图合并", merged, f"合并长度 {len(system)} 字")

    stats = kb.stats()
    expected = {"dialect_lexicon", "object_health", "health_tips"}
    record("AC-06", "三份语料可解析且条目充足", expected.issubset(stats) and all(stats.get(name, 0) >= 15 for name in expected), str(stats))

    samples = {
        "dialect_lexicon": "我脑壳昏",
        "object_health": "血压计",
        "health_tips": "睡眠 作息",
    }
    hits = {name: kb.search(name, query, 2) for name, query in samples.items()}
    record("AC-07", "BM25 样例检索有命中", all(hits.values()) and all("id" in h[0] and "score" in h[0] for h in hits.values() if h), str({k: len(v) for k, v in hits.items()}))


def check_tools_and_mcp(registry, mcp) -> None:
    required = {
        "rag.dialect", "rag.object", "rag.health", "dialect.normalize",
        "asr.transcribe", "vision.recognize", "health.daily_tip", "device.status",
    }
    missing = required - set(registry.names())
    record("AC-08", "八个核心工具已注册", not missing, f"已注册 {len(registry.names())} 项，缺失 {len(missing)} 项")

    bare = MCPClient(url="", token="", command="", timeout_ms=1000)
    desc = bare.describe()
    ok = not bare.available() and bare.list_tools() == [] and bool(desc.get("error"))
    record("AC-09", "MCP 未配置时优雅降级", ok, f"模式 {desc['mode']}，原因 {desc['error']}")


def run_chain(chain_obj: CTOChain, payload: dict) -> dict:
    events = list(chain_obj.run(payload))
    steps = [ev["data"] for ev in events if ev["event"] == "step"]
    answer_events = [ev["data"] for ev in events if ev["event"] == "answer"]
    return {"events": events, "steps": steps, "answer": answer_events[-1] if answer_events else {}}


def check_chain(kb, registry, mcp) -> None:
    chain_obj = CTOChain(kb, registry, mcp, SessionMemory())
    payloads = {
        "chat": {"intent": "chat", "message": "老年人晚上睡不着怎么安排作息", "session_id": "check-chat", "user_id": "checker", "device_context": {"heartRate": 72, "bloodOxygen": 97}},
        "dialect": {"intent": "dialect", "hint_text": "我今日周身骨痛", "dialect_hint": "粤语", "session_id": "check-dialect", "user_id": "checker"},
        "vision": {"intent": "vision", "hint_text": "血压计", "session_id": "check-vision", "user_id": "checker"},
        "daily": {"intent": "daily", "session_id": "check-daily", "user_id": "checker", "day": "2026-11-15"},
    }
    runs = {intent: run_chain(chain_obj, payload) for intent, payload in payloads.items()}
    expected_stages = ["S1", "S2", "S3", "S4", "S5", "S6"]
    for intent, run in runs.items():
        unique_stages = []
        for step in run["steps"]:
            if step["stage"] not in unique_stages:
                unique_stages.append(step["stage"])
        indexes = [step["index"] for step in run["steps"]]
        sequential = indexes == list(range(1, len(indexes) + 1))
        has_answer = bool(run["answer"]) and bool(run["answer"].get("answer"))
        ok = unique_stages == expected_stages and sequential and has_answer
        record("AC-11", f"六阶段链路 {intent}", ok, f"阶段 {','.join(unique_stages)}，步骤 {len(indexes)} 条，回答 {len(run['answer'].get('answer', ''))} 字")

    answers_ok = True
    evidence_ok = True
    for intent, run in runs.items():
        answer = run["answer"].get("answer", "")
        answers_ok = answers_ok and len(answer) > 30
        evidence_ok = evidence_ok and bool(run["answer"].get("sources")) and ("就医" in answer or "医生" in answer)
    record("AC-12", "回答带依据与就医提示", answers_ok and evidence_ok, f"四类意图回答均非空 {answers_ok}")

    mcp_steps = []
    for intent in ("dialect", "vision"):
        mcp_steps += [s for s in runs[intent]["steps"] if "MCP" in s["name"] and s["status"] == "degraded"]
    record("AC-10", "方言与拍照记录 MCP 降级", len(mcp_steps) >= 2, f"降级步骤 {len(mcp_steps)} 条")

    step_events_first = [ev for ev in runs["chat"]["events"] if ev["event"] == "step"]
    stream_source = (ROOT / "server.py").read_text(encoding="utf-8")
    stream_ok = bool(step_events_first) and runs["chat"]["events"][-1]["event"] == "answer"
    stream_ok = stream_ok and "/api/agent/chat/stream" in stream_source and "text/event-stream" in stream_source
    record("AC-13", "流式与同步共用步骤序列", stream_ok, f"步骤事件 {len(step_events_first)} 条先于 answer 事件")

    offline_ok = config.OFFLINE_MODE and all("离线模式" in r["answer"].get("answer", "") for r in runs.values())
    record("AC-17", "无密钥时四类链路可用", offline_ok, f"离线模式 {config.OFFLINE_MODE}")

    first = run_chain(chain_obj, {**payloads["daily"], "session_id": "check-daily-a"})["answer"]
    second = run_chain(chain_obj, {**payloads["daily"], "session_id": "check-daily-b"})["answer"]
    stable = first.get("answer") == second.get("answer") and bool(first.get("sources"))
    record("AC-09b", "每日推荐按日期保持稳定", stable, f"两次回答一致 {stable}")

    server_source = stream_source
    health_groups = all(f'"{key}"' in server_source for key in ("api_configured", "offline_mode", "mcp", "rag", "tools", "prompts"))
    record("AC-18", "健康检查返回六组状态", health_groups, f"字段齐全 {health_groups}")


def check_frontend() -> None:
    pages = sorted((FRONTEND / "pages").glob("*/*.vue"))
    covered = [p.name for p in pages if "xiaohua-agent" in p.read_text(encoding="utf-8")]
    component = read("components/xiaohua-agent/xiaohua-agent.vue")
    layer_ok = "z-index: 99999" in component or "z-index:99999" in component
    record("AC-14", "六个页面均挂载悬浮层", len(covered) == 6 and layer_ok, f"覆盖 {len(covered)}/{len(pages)} 页，层级 {layer_ok}")

    cfg = read("utils/config.js")
    declared = "const USE_MOCK" in cfg
    paths_ok = all(f"{key}:" in cfg for key in ("STREAM", "VOICE", "VISION", "DAILY", "MCP_TOOLS"))
    record("AC-15", "前端配置与 API 路径齐备", declared and paths_ok, f"USE_MOCK 已声明 {declared}，路径齐全 {paths_ok}")

    unified = 'class="composer"' in component and "mode-tabs" not in component
    entries = all(word in component for word in ("chatStream", "chatWithVoice", "recognizeImage"))
    incremental = "pending.steps.push" in component
    record("AC-16", "统一输入栏与逐步渲染", unified and entries and incremental,
           f"无模式页签 {unified}，三类入口 {entries}，逐条追加 {incremental}")

    layout = "height: calc(100vh - 161px)" in component and "min-height: 0" in component
    scroll_lock = all(word in component for word in ("lockPageScroll", "@wheel.stop", "overscroll-behavior"))
    record("AC-19", "面板完整可见且滚动不穿透", layout and scroll_lock,
           f"视口高度约束 {layout}，滚动锁与隔离 {scroll_lock}")

    api = read("utils/agent-api.js")
    trace_first = component.find('class="trace"') < component.find('class="msg-text conclusion"')
    no_collapse = "msg.expanded = !msg.expanded" not in component and "思考完成" in component
    step_anim = "step-in" in component and "conclusion-in" in component
    queued = "createStepPacer" in api and "pace.handlers" in api
    waiting_hint = "msg-text waiting" in component and "思考中" in component
    record("AC-20", "先思考后结论呈现", trace_first and no_collapse and step_anim and queued and waiting_hint,
           f"思考在前 {trace_first}，默认展开 {no_collapse}，逐条动画 {step_anim}，SSE 缓冲 {queued}，等待提示 {waiting_hint}")

    real_scroll = "uni-scroll-view" in component and "scrollHeight - el.clientHeight" in component
    trace_limited = "max-height: 108px" in component and "overflow-y: auto" in component
    no_overflow = "min-width: 0" in component and "overflow-x: hidden" in component and "box-sizing: border-box" in component
    record("AC-21", "消息完整可见不裁切", real_scroll and trace_limited and no_overflow,
           f"真实滚动容器 {real_scroll}，思考区限高 {trace_limited}，宽度约束 {no_overflow}")

    three_buttons = all(word in component for word in ("openCamera", "toggleRecord", "sendText"))
    no_extras = all(word not in component for word in ("daily-strip", "quick-row", "accent-row", "composer-foot", "hasNewTip"))
    live_preview = all(word in component for word in ("getUserMedia", "camera-view", "capturePhoto", "switchCamera", "videoContainer", "nativeVideo"))
    fallback = "fallbackPickFile" in component and "cameraError" in component
    camera_only = "sourceType: ['camera']" in component and "'album'" not in component
    record("AC-22", "三按钮输入栏与摄像头拍摄", three_buttons and no_extras and live_preview and fallback and camera_only,
           f"三按钮 {three_buttons}，无推荐提示 {no_extras}，实时预览 {live_preview}，降级选图 {fallback}，仅拍摄 {camera_only}")

    # 语音：H5 必须走原生录音，不能依赖 H5 不可用的 uni.getRecorderManager
    native_record = all(word in component for word in ("MediaRecorder", "getUserMedia", "pickMimeType", "cleanupH5Record"))
    h5_no_uni_recorder = "#ifdef MP-WEIXIN || APP-PLUS" in component
    level_ui = "audioLevel" in component and "record-bar" in component and "wave-fill" in component
    err_hint = "voiceError" in component and "麦克风权限被拒绝" in component
    record("AC-27", "H5 原生录音与实时电平", native_record and h5_no_uni_recorder and level_ui and err_hint,
           f"原生录音 {native_record}，小程序分支 {h5_no_uni_recorder}，电平条 {level_ui}，权限提示 {err_hint}")

    # 准确率校验：候选词 + 校验面板 + 逐字 diff
    cand_ui = "cand-chip" in component and "pickCandidate" in component and "dialect.candidates" in read("Agent/tools.py")
    eval_ui = all(word in component for word in ("eval-box", "eval-score", "diff-char", "runEval", "onEvalInput"))
    eval_api = "DIALECT_EVAL" in cfg and "DIALECT_BATCH" in cfg and "/api/agent/dialect/eval" in read("Agent/server.py")
    record("AC-28", "准确率校验与候选词闭环", cand_ui and eval_ui and eval_api,
           f"候选词 {cand_ui}，校验面板 {eval_ui}，校验接口 {eval_api}")


def check_voice(kb) -> None:
    """语音识别与准确率校验能力。"""
    import asr_engine

    status = asr_engine.status()
    record("AC-23", "语音识别通道可用", status.get("active") in ("vosk-local", "dashscope-cloud"),
           f"当前通道 {status.get('active')}，本地模型 {status.get('local_model')}，云端 {status.get('cloud')}")

    exact = asr_engine.evaluate("我今日周身骨痛", "我今日周身骨痛")
    partial = asr_engine.evaluate("我今日周身骨痛", "我今日周深骨头")
    empty = asr_engine.evaluate("我今日周身骨痛", "")
    aligned = all(op.get("op") in ("match", "substitute", "delete", "insert") for op in partial["ops"])
    counts_ok = sum(partial["counts"].values()) == len(partial["ops"])
    ok = exact["accuracy"] == 1.0 and 0 < partial["accuracy"] < 1 and empty["accuracy"] == 0 and aligned and counts_ok
    record("AC-24", "逐字对齐与准确率计算", ok,
           f"全对 {exact['accuracy_percent']}%，部分错 {partial['accuracy_percent']}%，全错 {empty['accuracy_percent']}%，对齐 {len(partial['ops'])} 项")

    cleaned = asr_engine._clean_text("我 今日 深 骨头")
    record("AC-25", "识别文本去除字间空格", cleaned == "我今日深骨头", f"清洗结果 {cleaned}")

    from rag import KnowledgeBase  # noqa: F401
    from tools import build_registry
    from mcp_client import MCPClient

    registry = build_registry(kb, MCPClient(timeout_ms=500))
    cand = registry.call("dialect.candidates", raw_text="我今日周深骨头", dialect_hint="粤语", top_k=5)
    sources = [item["source"] for item in cand.data.get("candidates", [])]
    has_target = "我今日周身骨痛" in sources
    record("AC-26", "识别不准时给出词库候选", has_target,
           f"候选 {sources[:3]}")


def main() -> int:
    kb = KnowledgeBase()
    mcp = MCPClient(timeout_ms=1000)
    registry = build_registry(kb, mcp)
    check_config_and_keys(kb)
    check_tools_and_mcp(registry, mcp)
    check_chain(kb, registry, mcp)
    check_frontend()
    check_voice(kb)

    print("=" * 72)
    print("福禄寿 AI 助手验收自检")
    print("=" * 72)
    for code, title, status, detail in RESULTS:
        print(f"[{status}] {code:<7} {title:<22} {detail}")
    passed = sum(1 for item in RESULTS if item[2] == "PASS")
    failed = len(RESULTS) - passed
    print("-" * 72)
    print(f"合计 {len(RESULTS)} 项，通过 {passed} 项，失败 {failed} 项")
    print("=" * 72)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
