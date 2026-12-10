/**
 * 前端配置文件
 * 与 server/config.js 对应：端口 3000、OneNET 设备 hearttest
 *
 * 局域网联调（H5 / 微信小程序）：填电脑局域网 IP
 * 本机浏览器调试可改为 localhost
 */

// 电脑局域网 IP（ipconfig 查看 WLAN IPv4，换 WiFi 后需同步修改）
const SERVER_HOST = '172.16.144.177';
const SERVER_PORT = 3000;
// Agent 服务端口，需与 Agent/.env 的 AGENT_PORT 一致
const AGENT_PORT = 8001;

const BASE_URL = `http://${SERVER_HOST}:${SERVER_PORT}`;
const WS_URL = `ws://${SERVER_HOST}:${SERVER_PORT}/ws`;
// H5 下按浏览器当前访问的主机名连 Agent，换 WiFi 或改用 localhost 访问时不会失联。
// 小程序端没有 window，回退到 SERVER_HOST 供局域网联调使用。
const AGENT_HOST = typeof window !== 'undefined' && window.location && window.location.hostname
  ? window.location.hostname
  : SERVER_HOST;
const AGENT_BASE_URL = `http://${AGENT_HOST}:${AGENT_PORT}`;

const AGENT_NAME = '小花';

const REFRESH_INTERVAL = 5000;

// 前端模拟数据开关。开启时 store.js 自己生成心率血氧，不连 WebSocket。
const USE_MOCK = true;

// OneNET 设备信息（与 server/config.js onenet 一致）
const DEVICE_NAME = 'Heart Test';
const ONENET_PRODUCT = 'Uv9oz0ubQZ';
const ONENET_DEVICE = 'hearttest';

// 小程序/前端可调用的 API 路径（BASE_URL + 路径）
const API = {
  DATA: '/api/data',
  DATA_HISTORY: '/api/data/history',
  DEVICE: '/api/device',
  DEVICES: '/api/devices',
  ONENET_DEVICE: '/api/onenet/device',
  USER: '/api/user',
  HEALTH: '/api/health',
  WEART_DATA: '/api/weart/data',
  WEART_LED: '/api/weart/led',
};

// 小花 AI 助手接口（AGENT_BASE_URL + 路径）
const AGENT_API = {
  CHAT: '/api/agent/chat',
  STREAM: '/api/agent/chat/stream',
  VOICE: '/api/agent/voice',
  DIALECT_EVAL: '/api/agent/dialect/eval',
  DIALECT_BATCH: '/api/agent/dialect/batch',
  VISION: '/api/agent/vision',
  DAILY: '/api/agent/daily',
  MCP_TOOLS: '/api/agent/mcp/tools',
  KNOWLEDGE: '/api/agent/knowledge',
  MEMORY: '/api/agent/memory',
  HEALTH: '/api/health',
};

export default {
  BASE_URL,
  WS_URL,
  AGENT_BASE_URL,
  AGENT_NAME,
  USE_MOCK,
  REFRESH_INTERVAL,
  DEVICE_NAME,
  ONENET_PRODUCT,
  ONENET_DEVICE,
  API,
  AGENT_API,
};
