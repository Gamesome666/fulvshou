"""语音识别引擎。

识别链路按可用性逐级降级，任何一级失败都不影响后续级：

1. 本地 Vosk 模型（不需要密钥，模型放在 Agent/models 下，永远可用的兜底）
2. DashScope 云端 ASR（Agent/.env 填入真实密钥后启用，方言口音识别效果更好）
3. 外部 MCP 提供的语音工具
4. 前端传入的文本（离线验收用）

音频统一用 PyAV 解码为 16kHz 单声道 16bit PCM，再交给识别引擎。
"""

import io
import json
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import config

_VOSK_MODEL = None
_VOSK_LOAD_ERROR = ""
_LOCAL_AVAILABLE = False
_CLOUD_AVAILABLE = False


# ---------------------------------------------------------------- 音频解码


def _decode_to_pcm16(path: str, target_rate: int = 16000) -> bytes:
    """把任意容器格式解码成 16kHz 单声道 16bit PCM 字节流。"""
    import av

    chunks = []
    with av.open(path) as container:
        if not container.streams.audio:
            raise ValueError("文件里没有音频轨道")
        stream = container.streams.audio[0]
        stream.thread_type = "AUTO"
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=target_rate)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                data = out.to_ndarray()
                chunks.append(data.tobytes() if hasattr(data, "tobytes") else bytes(data))
    return b"".join(chunks)


def audio_duration_seconds(path: str) -> float:
    """读取音频时长，用于把识别置信度与语速、字数联系起来。"""
    try:
        import av

        with av.open(path) as container:
            if container.duration:
                return round(float(container.duration) / 1000000.0, 2)
            if container.streams.audio and container.streams.audio[0].duration:
                rate = container.streams.audio[0].rate or 1
                return round(float(container.streams.audio[0].duration * container.streams.audio[0].time_base) / rate, 2)
    except Exception:
        pass
    return 0.0


# ---------------------------------------------------------------- 本地 Vosk


def _model_dir() -> Path:
    configured = config.VOSK_MODEL_DIR.strip()
    if configured:
        path = Path(configured)
        if path.is_absolute():
            return path
        return config.BASE_DIR / path
    return config.BASE_DIR / "models" / "vosk-model-small-cn-0.22"


def _ascii_safe_dir(source: Path) -> Path:
    """把模型复制到纯 ASCII 路径后再加载。

    Vosk 在 Windows 上无法读取路径里含中文的模型目录，会直接报「不含模型文件」。
    项目路径包含中文时，这里把模型复制到临时缓存目录，只复制一次。
    """
    try:
        source.resolve().as_posix().encode("ascii")
        return source
    except UnicodeEncodeError:
        pass
    cache_root = Path(tempfile.gettempdir()) / "workbuddy_asr_models"
    target = cache_root / source.name
    # 校验缓存是否完整：关键模型文件必须存在，否则重新复制
    required = [target / "am" / "final.mdl", target / "graph" / "HCLr.fst", target / "conf" / "model.conf"]
    if target.exists() and all(p.exists() and p.stat().st_size > 0 for p in required):
        return target
    try:
        cache_root.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target, dirs_exist_ok=True)
    except OSError:
        return source
    return target


def _load_vosk():
    """懒加载 Vosk 模型，模型缺失时返回 None 并记录原因。"""
    global _VOSK_MODEL, _VOSK_LOAD_ERROR, _LOCAL_AVAILABLE
    if _VOSK_MODEL is not None:
        return _VOSK_MODEL
    if _VOSK_LOAD_ERROR:
        return None
    directory = _model_dir()
    if not directory.exists():
        _VOSK_LOAD_ERROR = f"离线语音模型缺失，目录 {directory} 不存在"
        return None
    try:
        from vosk import Model, SetLogLevel

        SetLogLevel(-1)
        _VOSK_MODEL = Model(str(_ascii_safe_dir(directory)))
        _LOCAL_AVAILABLE = True
    except Exception as exc:
        _VOSK_LOAD_ERROR = f"离线语音引擎加载失败 {type(exc).__name__}"
        _VOSK_MODEL = None
    return _VOSK_MODEL


def _clean_text(text: str) -> str:
    """清洗识别文本。

    Vosk 输出以空格分隔汉字，词库是连续汉字串，直接比对会全部落空。
    这里去掉汉字之间的空格，同时保留英文单词之间的空格。
    """
    if not text:
        return ""
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def _vosk_transcribe(pcm: bytes, grammar: list[str] | None = None) -> dict:
    """用 Vosk 识别 PCM，grammar 非空时按受限词表解码。"""
    from vosk import KaldiRecognizer

    model = _load_vosk()
    if model is None:
        return {"text": "", "provider": "vosk-local", "ok": False, "reason": _VOSK_LOAD_ERROR}
    recognizer = KaldiRecognizer(model, 16000)
    if grammar:
        recognizer.SetGrammar(json.dumps(grammar, ensure_ascii=False))
    recognizer.SetWords(True)
    chunk = 4000
    for offset in range(0, len(pcm), chunk):
        recognizer.AcceptWaveform(pcm[offset : offset + chunk])
    final = json.loads(recognizer.FinalResult())
    text = _clean_text(str(final.get("text", "")))
    words = final.get("result", []) or []
    return {
        "text": text,
        "provider": "vosk-local",
        "ok": bool(text),
        "words": [{"word": w.get("word", ""), "conf": round(float(w.get("conf", 0)), 3), "start": w.get("start"), "end": w.get("end")} for w in words],
        "avg_conf": round(sum(float(w.get("conf", 0)) for w in words) / len(words), 3) if words else 0.0,
    }


# ---------------------------------------------------------------- 云端 ASR


def _multipart(fields: dict, file_field: str, filename: str, content: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = f"----WorkBuddy{uuid.uuid4().hex}"
    buffer = io.BytesIO()
    for key, value in fields.items():
        buffer.write(f"--{boundary}\r\n".encode("utf-8"))
        buffer.write(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        buffer.write(f"{value}\r\n".encode("utf-8"))
    buffer.write(f"--{boundary}\r\n".encode("utf-8"))
    buffer.write(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode("utf-8")
    )
    buffer.write(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    buffer.write(content)
    buffer.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return buffer.getvalue(), f"multipart/form-data; boundary={boundary}"


def _probe_format(path: str) -> tuple[str, str]:
    """探测音频真实容器格式，返回 (扩展名, MIME)。前端上传的扩展名常与实际格式不符。"""
    try:
        import av

        with av.open(path) as container:
            if container.format and container.format.name:
                name = container.format.name
                mapping = {
                    "mp3": (".mp3", "audio/mpeg"),
                    "wav": (".wav", "audio/wav"),
                    "ogg": (".ogg", "audio/ogg"),
                    "flac": (".flac", "audio/flac"),
                    "webm": (".webm", "audio/webm"),
                    "matroska": (".webm", "audio/webm"),
                    "mov": (".m4a", "audio/mp4"),
                    "mp4": (".m4a", "audio/mp4"),
                    "aac": (".aac", "audio/aac"),
                    "amr": (".amr", "audio/amr"),
                }
                if name in mapping:
                    return mapping[name]
                return f".{name}", f"audio/{name}"
    except Exception:
        pass
    suffix = Path(path).suffix.lower() or ".wav"
    return suffix, "application/octet-stream"


def _cloud_transcribe(path: str, dialect_hint: str = "") -> dict:
    """调用 DashScope OpenAI 兼容的转写接口，密钥缺失或网络失败时返回失败。"""
    if not config.has_usable_key():
        return {"text": "", "provider": "dashscope-cloud", "ok": False, "reason": "模型密钥未配置"}
    try:
        content = Path(path).read_bytes()
    except OSError as exc:
        return {"text": "", "provider": "dashscope-cloud", "ok": False, "reason": f"读取音频失败 {type(exc).__name__}"}

    suffix, content_type = _probe_format(path)
    fields = {"model": config.ASR_MODEL, "language": "zh"}
    if dialect_hint:
        fields["dialect"] = dialect_hint
    body, boundary_type = _multipart(fields, "file", f"voice{suffix}", content, content_type)
    url = f"{config.LLM_BASE_URL}/audio/transcriptions"
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": boundary_type,
            "Authorization": f"Bearer {config.DASHSCOPE_API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.LLM_TIMEOUT_S + 30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {"text": "", "provider": "dashscope-cloud", "ok": False, "reason": f"云端语音接口返回状态码 {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"text": "", "provider": "dashscope-cloud", "ok": False, "reason": f"云端语音接口不可达 {type(exc).__name__}"}
    except json.JSONDecodeError:
        return {"text": "", "provider": "dashscope-cloud", "ok": False, "reason": "云端语音接口响应不是合法 JSON"}
    text = _clean_text(str(payload.get("text", "") or ""))
    return {"text": text, "provider": "dashscope-cloud", "ok": bool(text), "raw": payload}


# ---------------------------------------------------------------- 准确率评估


def align(reference: str, hypothesis: str) -> list[dict]:
    """逐字对齐参考句与识别句，返回带操作标记的字符序列。

    操作类型：match 相同、substitute 替换、delete 参考有识别无、insert 参考无识别有。
    """
    ref = list(reference or "")
    hyp = list(hypothesis or "")
    rows, cols = len(ref), len(hyp)
    # dp[i][j] 表示 ref[:i] 与 hyp[:j] 的最小编辑代价
    dp = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        dp[i][0] = i
    for j in range(cols + 1):
        dp[0][j] = j
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            dp[i][j] = min(
                dp[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1),
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
            )
    ops: list[dict] = []
    i, j = rows, cols
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            same = ref[i - 1] == hyp[j - 1]
            ops.append({"op": "match" if same else "substitute", "ref": ref[i - 1], "hyp": hyp[j - 1]})
            i -= 1
            j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append({"op": "delete", "ref": ref[i - 1], "hyp": ""})
            i -= 1
        else:
            ops.append({"op": "insert", "ref": "", "hyp": hyp[j - 1]})
            j -= 1
    ops.reverse()
    return ops


def evaluate(reference: str, hypothesis: str) -> dict:
    """计算识别准确率。准确率按字符匹配率，错误率按编辑距离除以参考句长度。"""
    ref = (reference or "").strip()
    hyp = (hypothesis or "").strip()
    ops = align(ref, hyp)
    counts = {"match": 0, "substitute": 0, "delete": 0, "insert": 0}
    for op in ops:
        counts[op["op"]] = counts.get(op["op"], 0) + 1
    total_ref = max(len(ref), 1)
    correct = counts["match"]
    errors = counts["substitute"] + counts["delete"] + counts["insert"]
    accuracy = round(correct / total_ref, 4)
    cer = round(errors / total_ref, 4)
    if accuracy >= 0.95:
        grade = "优秀"
    elif accuracy >= 0.8:
        grade = "良好"
    elif accuracy >= 0.6:
        grade = "合格"
    else:
        grade = "待改进"
    return {
        "reference": ref,
        "hypothesis": hyp,
        "accuracy": accuracy,
        "accuracy_percent": round(accuracy * 100, 1),
        "cer": cer,
        "grade": grade,
        "counts": counts,
        "ops": ops,
        "summary": f"逐字比对 {total_ref} 字，正确 {correct} 字，错误 {errors} 字，准确率 {round(accuracy * 100, 1)}%，等级 {grade}",
    }


# ---------------------------------------------------------------- 对外入口


def transcribe(path: str, dialect_hint: str = "", grammar: list[str] | None = None) -> dict:
    """按可用性逐级降级地识别音频，返回文本、来源与置信度。"""
    reasons: list[str] = []
    if not path or not Path(path).exists():
        return {"text": "", "provider": "none", "confidence": 0.0, "ok": False, "reason": "没有收到音频文件"}

    duration = audio_duration_seconds(path)
    pcm = b""
    try:
        pcm = _decode_to_pcm16(path)
    except Exception as exc:
        reasons.append(f"音频解码失败 {type(exc).__name__}")
    if pcm and len(pcm) < 3200:
        reasons.append("音频长度过短，可能没有采集到人声")

    local: dict = {"text": "", "provider": "vosk-local", "ok": False}
    if pcm:
        local = _vosk_transcribe(pcm, grammar)
        if not local.get("ok"):
            reasons.append(local.get("reason") or "本地识别没有输出文本")

    cloud: dict = {"text": "", "provider": "dashscope-cloud", "ok": False}
    if config.ASR_PROVIDER in ("auto", "dashscope"):
        cloud = _cloud_transcribe(path, dialect_hint)
        if not cloud.get("ok"):
            reasons.append(cloud.get("reason") or "云端识别没有输出文本")

    # 优先采用云端结果，密钥不可用或云端失败时用本地结果
    chosen = cloud if cloud.get("ok") else local
    text = str(chosen.get("text", "") or "").strip()
    provider = chosen.get("provider", "none")

    confidence = 0.0
    if text:
        confidence = round(float(chosen.get("avg_conf", 0)) or 0, 3)
        if provider == "dashscope-cloud":
            confidence = 0.9
        elif confidence <= 0:
            # 本地引擎不返回逐词置信度时，用字数与时长做合理性估计
            expected = max(1, int(duration * 3.2))
            confidence = 0.62 if abs(len(text) - expected) <= max(3, expected // 2) else 0.48
        if duration and len(text) <= 1:
            confidence = min(confidence, 0.25)

    return {
        "text": text,
        "provider": provider,
        "confidence": confidence,
        "ok": bool(text),
        "duration": duration,
        "local_text": local.get("text", ""),
        "local_confidence": round(float(local.get("avg_conf", 0)) or 0, 3),
        "cloud_text": cloud.get("text", ""),
        "words": local.get("words", []),
        "reason": "；".join(reasons),
        "summary": (
            f"来源 {provider}，识别 {len(text)} 字，时长 {duration} 秒，置信度 {confidence}"
            if text
            else f"未取得识别文本，原因 {'；'.join(reasons) or '音频不可用'}"
        ),
    }


def status() -> dict:
    """供健康检查展示当前语音能力状态。"""
    global _LOCAL_AVAILABLE, _CLOUD_AVAILABLE
    directory = _model_dir()
    model_ready = directory.exists()
    if model_ready:
        _load_vosk()
    _LOCAL_AVAILABLE = _VOSK_MODEL is not None
    _CLOUD_AVAILABLE = config.has_usable_key()
    return {
        "local_model": _LOCAL_AVAILABLE,
        "local_model_path": str(directory),
        "local_model_ready": model_ready,
        "local_error": "" if _LOCAL_AVAILABLE else _VOSK_LOAD_ERROR,
        "cloud": _CLOUD_AVAILABLE,
        "cloud_model": config.ASR_MODEL,
        "cloud_ready": _CLOUD_AVAILABLE and config.ASR_PROVIDER in ("auto", "dashscope"),
        "active": "dashscope-cloud" if _CLOUD_AVAILABLE else ("vosk-local" if _LOCAL_AVAILABLE else "none"),
    }
