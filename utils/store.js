/**
 * 全局数据状态管理
 * 对接 server/config.js → OneNET/weart 硬件数据
 */
import { reactive, readonly } from 'vue';
import config from './config.js';

// ============ 响应式状态 ============
const state = reactive({
  deviceData: {
    heartRate: 0,
    bloodOxygen: 0,
    status: '等待数据',
    battery: 100,
    deviceName: config.DEVICE_NAME,
    online: false,
    timestamp: Date.now(),
  },

  history: [],

  devices: [
    { id: 1, name: config.DEVICE_NAME, battery: 100, online: false },
  ],

  user: {
    nickname: '用户',
    gender: '未设置',
    guardians: 1,
    devices: 1,
  },

  connected: false,

  currentDateIndex: 3,
});

// ============ WebSocket 连接 ============
let wsConnecting = false;
let handlersRegistered = false;
let reconnectTimer = null;
let reconnectAttempts = 0;
let httpPollTimer = null;
const MAX_RECONNECT_ATTEMPTS = 10;
const BASE_RECONNECT_DELAY = 5000;

function registerSocketHandlers() {
  if (handlersRegistered) return;
  handlersRegistered = true;

  uni.onSocketOpen(() => {
    console.log('[Store] WebSocket 连接成功');
    wsConnecting = false;
    state.connected = true;
    reconnectAttempts = 0;
    clearReconnect();
  });

  uni.onSocketMessage((res) => {
    try {
      const msg = JSON.parse(res.data);
      if (msg.type === 'data') {
        updateDeviceData(msg.payload);
      }
    } catch (e) {
      console.error('[Store] 数据解析失败:', e);
    }
  });

  uni.onSocketClose(() => {
    console.log('[Store] WebSocket 连接断开');
    wsConnecting = false;
    state.connected = false;
    scheduleReconnect();
  });

  uni.onSocketError((err) => {
    console.error('[Store] WebSocket 错误:', err);
    wsConnecting = false;
    state.connected = false;
  });
}

function connectWebSocket() {
  if (config.USE_MOCK) {
    console.log('[Store] 使用前端模拟数据模式');
    state.connected = true;
    startMockData();
    return;
  }

  if (state.connected || wsConnecting) return;

  registerSocketHandlers();
  wsConnecting = true;

  try {
    uni.connectSocket({
      url: config.WS_URL,
      complete: () => {},
    });
  } catch (e) {
    console.error('[Store] WebSocket 创建失败:', e);
    wsConnecting = false;
    startHttpPolling();
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    console.warn('[Store] 已达最大重连次数，改用 HTTP 轮询');
    startHttpPolling();
    return;
  }
  const delay = BASE_RECONNECT_DELAY * Math.pow(2, reconnectAttempts);
  reconnectAttempts++;
  console.log(`[Store] 将在 ${delay / 1000}s 后第 ${reconnectAttempts} 次重连`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectWebSocket();
  }, delay);
}

function clearReconnect() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function startHttpPolling() {
  if (httpPollTimer) return;
  console.log(`[Store] 启动 HTTP 轮询，间隔 ${config.REFRESH_INTERVAL}ms`);
  fetchLatestData();
  httpPollTimer = setInterval(fetchLatestData, config.REFRESH_INTERVAL);
}

function stopHttpPolling() {
  if (httpPollTimer) {
    clearInterval(httpPollTimer);
    httpPollTimer = null;
  }
}

// ============ 模拟数据 ============
let mockTimer = null;

function startMockData() {
  if (mockTimer) return;
  generateMockData();
  mockTimer = setInterval(generateMockData, config.REFRESH_INTERVAL);
}

function generateMockData() {
  const statuses = ['正常', '心率异常', '血氧偏低', '正常'];
  updateDeviceData({
    heartRate: Math.floor(65 + Math.random() * 30),
    bloodOxygen: Math.floor(95 + Math.random() * 5),
    status: statuses[Math.floor(Math.random() * 4)],
    battery: 100,
    deviceName: config.DEVICE_NAME,
    online: true,
    timestamp: Date.now(),
  });
}

function stopMockData() {
  if (mockTimer) {
    clearInterval(mockTimer);
    mockTimer = null;
  }
}

// ============ 数据更新 ============
function updateDeviceData(data) {
  const next = {
    heartRate: data.heartRate ?? state.deviceData.heartRate,
    bloodOxygen: data.bloodOxygen ?? state.deviceData.bloodOxygen,
    status: data.status ?? state.deviceData.status,
    battery: data.battery ?? state.deviceData.battery,
    deviceName: data.deviceName ?? state.deviceData.deviceName,
    online: data.online ?? state.deviceData.online,
    timestamp: data.timestamp ?? Date.now(),
  };

  const last = state.history[state.history.length - 1];
  const unchanged = last &&
    last.heartRate === next.heartRate &&
    last.bloodOxygen === next.bloodOxygen &&
    last.online === next.online &&
    last.status === next.status &&
    last.timestamp === next.timestamp;

  state.deviceData = next;

  if (state.devices.length > 0) {
    state.devices[0] = {
      ...state.devices[0],
      name: state.deviceData.deviceName,
      battery: state.deviceData.battery,
      online: state.deviceData.online,
    };
  }

  if (!unchanged) {
    state.history.push({ ...state.deviceData });
    if (state.history.length > 50) {
      state.history.shift();
    }
  }
}

// ============ API 请求 ============
async function fetchData(url) {
  return new Promise((resolve, reject) => {
    uni.request({
      url: config.BASE_URL + url,
      method: 'GET',
      success: (res) => {
        if (res.data && res.data.code === 0) {
          resolve(res.data.data);
        } else {
          reject(new Error(res.data?.msg || '请求失败'));
        }
      },
      fail: (err) => {
        console.error('[API] 请求失败:', config.BASE_URL + url, err);
        reject(err);
      },
    });
  });
}

async function fetchLatestData() {
  try {
    const data = await fetchData('/api/data');
    updateDeviceData(data);
  } catch (e) {
    console.log('[Store] 拉取最新数据失败，等待 WebSocket 推送');
  }
}

async function fetchHistory() {
  try {
    const data = await fetchData('/api/data/history');
    if (Array.isArray(data) && data.length > 0) {
      state.history = data;
    }
  } catch (e) {
    console.log('[Store] 拉取历史数据失败');
  }
}

async function fetchDevices() {
  try {
    state.devices = await fetchData('/api/devices');
  } catch (e) {
    console.log('[Store] 使用默认设备列表');
  }
}

async function fetchUser() {
  try {
    state.user = await fetchData('/api/user');
  } catch (e) {
    console.log('[Store] 使用默认用户信息');
  }
}

/** App 启动时统一初始化：WebSocket + HTTP 兜底 + 首次拉取 */
function initApp() {
  connectWebSocket();
  fetchLatestData();
  fetchHistory();
  fetchDevices();
  fetchUser();

  if (!config.USE_MOCK && !httpPollTimer) {
    httpPollTimer = setInterval(fetchLatestData, config.REFRESH_INTERVAL);
  }
}

// ============ 导出 ============
export function useStore() {
  return {
    state: readonly(state),
    initApp,
    connectWebSocket,
    disconnect() {
      stopMockData();
      stopHttpPolling();
      clearReconnect();
      reconnectAttempts = MAX_RECONNECT_ATTEMPTS;
      wsConnecting = false;
      state.connected = false;
      uni.closeSocket({});
    },
    fetchLatestData,
    fetchHistory,
    fetchDevices,
    fetchUser,
    updateDeviceData,
  };
}

export default {
  state: readonly(state),
  initApp,
  connectWebSocket,
};
