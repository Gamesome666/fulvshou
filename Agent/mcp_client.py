"""外部 MCP 客户端。

支持两种传输。HTTP 模式对接 streamable HTTP 或 SSE 端点，stdio 模式拉起本地 MCP 进程。
两者都未配置时进入降级状态，list_tools 返回空列表，服务主链路继续可用。
实现遵循 JSON-RPC 2.0，只用到 initialize、notifications/initialized、tools/list、tools/call。
"""

import json
import os
import queue
import shlex
import subprocess
import threading
import time
import urllib.request

import config

PROTOCOL_VERSION = "2024-11-05"


class MCPClient:
    def __init__(
        self,
        url: str | None = None,
        token: str | None = None,
        command: str | None = None,
        timeout_ms: int | None = None,
    ):
        self.url = (url if url is not None else config.MCP_SERVER_URL).strip()
        self.token = (token if token is not None else config.MCP_SERVER_TOKEN).strip()
        self.command = (command if command is not None else config.MCP_SERVER_COMMAND).strip()
        self.timeout = max(1.0, (timeout_ms or config.MCP_TIMEOUT_MS) / 1000.0)
        self.mode = "http" if self.url else ("stdio" if self.command else "none")
        self._id = 0
        self._session_id = ""
        self._initialized = False
        self._last_error = ""
        self._proc: subprocess.Popen | None = None
        self._queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._tools: list[dict] = []

        if self.mode == "none":
            self._last_error = "未配置 MCP_SERVER_URL 与 MCP_SERVER_COMMAND"
            return
        try:
            self._start_stdio_if_needed()
            self._initialize()
        except Exception as exc:  # 降级不抛给主链路
            self._last_error = f"{type(exc).__name__}: {exc}"[:200]
            self._initialized = False

    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def _start_stdio_if_needed(self) -> None:
        if self.mode != "stdio":
            return
        argv = shlex.split(self.command, posix=(os.name != "nt"))
        if not argv:
            raise ValueError("MCP_SERVER_COMMAND 解析后为空")
        self._proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self) -> None:
        if not self._proc or not self._proc.stdout:
            return
        for line in self._proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self._queue.put(json.loads(line))
            except json.JSONDecodeError:
                continue

    def _http_rpc(self, method: str, params: dict, notify: bool = False) -> dict:
        body: dict = {"jsonrpc": "2.0", "method": method, "params": params}
        request_id = None
        if not notify:
            request_id = self._next_id()
            body["id"] = request_id
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            session = response.headers.get("Mcp-Session-Id") or response.headers.get("mcp-session-id")
            if session:
                self._session_id = session
            content_type = response.headers.get("Content-Type", "")
            raw = response.read().decode("utf-8", errors="replace")
        if notify:
            return {}
        if "text/event-stream" in content_type:
            for line in raw.splitlines():
                if not line.startswith("data:"):
                    continue
                try:
                    parsed = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                if parsed.get("id") == request_id:
                    return parsed
            return {"error": {"code": -1, "message": "SSE 流中未找到匹配响应"}}
        return json.loads(raw)

    def _stdio_rpc(self, method: str, params: dict, notify: bool = False) -> dict:
        if not self._proc or not self._proc.stdin or self._proc.poll() is not None:
            raise RuntimeError("MCP stdio 进程已退出")
        body: dict = {"jsonrpc": "2.0", "method": method, "params": params}
        request_id = None
        if not notify:
            request_id = self._next_id()
            body["id"] = request_id
        with self._lock:
            self._proc.stdin.write(json.dumps(body, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            if notify:
                return {}
            deadline = time.monotonic() + self.timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("MCP stdio 响应超时")
                try:
                    parsed = self._queue.get(timeout=remaining)
                except queue.Empty as exc:
                    raise TimeoutError("MCP stdio 响应超时") from exc
                if parsed.get("id") == request_id:
                    return parsed
        return {}

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        params = params or {}
        if self.mode == "http":
            return self._http_rpc(method, params, notify)
        if self.mode == "stdio":
            return self._stdio_rpc(method, params, notify)
        raise RuntimeError(self._last_error or "MCP 未配置")

    def _initialize(self) -> None:
        params = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "fulvshou-agent", "version": "1.0.0"},
        }
        response = self._rpc("initialize", params)
        if "error" in response:
            raise RuntimeError(str(response["error"].get("message", "initialize 失败")))
        self._rpc("notifications/initialized", {}, notify=True)
        self._initialized = True

    def available(self) -> bool:
        return self.mode != "none" and self._initialized

    def list_tools(self) -> list[dict]:
        if not self.available():
            return []
        try:
            response = self._rpc("tools/list", {})
            tools = response.get("result", {}).get("tools", [])
            self._tools = [tool for tool in tools if isinstance(tool, dict) and tool.get("name")]
            return list(self._tools)
        except Exception as exc:
            self._last_error = f"tools/list 失败: {type(exc).__name__}"
            return []

    def call_tool(self, name: str, arguments: dict | None = None) -> dict:
        if not self.available():
            raise RuntimeError(self._last_error or "MCP 未连接")
        response = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in response:
            raise RuntimeError(str(response["error"].get("message", "tools/call 失败")))
        result = response.get("result", {})
        parts = []
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        text = "\n".join(parts).strip()
        if result.get("isError"):
            raise RuntimeError(text[:200] or "MCP 工具返回错误")
        return {"ok": True, "text": text[:1200], "raw": result}

    def describe(self) -> dict:
        return {
            "mode": self.mode,
            "available": self.available(),
            "tool_count": len(self._tools),
            "error": self._last_error,
        }

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        self._initialized = False
