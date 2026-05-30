/**
 * 全局数据状态管理
 * 使用 Vue 3 的 reactive 实现响应式数据存储
 */
import { reactive, readonly } from 'vue';
import config from './config.js';

// ============ 响应式状态 ============
const state = reactive({
  // 最新设备数据
  deviceData: {
    heartRate: 72,
    temperature: 36.5,
    status: '正常',
    battery: 85,
    deviceName: '健康手环-01',
    online: true,
    timestamp: Date.now(),
  },

  // 历史数据
  history: [],

  // 设备列表
  devices: [
    { id: 1, name: '健康手环-01', battery: 85, online: true },
    { id: 2, name: '健康手环-02', battery: 62, online: false },
    { id: 3, name: '智能手表-01', battery: 91, online: true },
  ],

  // 用户信息
  user: {
    nickname: '用户',
    gender: '未设置',
    guardians: 1,
    devices: 3,
  },

  // 连接状态
  connected: false,

  // 当前选中的日期索引
  currentDateIndex: 3,
});

// ============ WebSocket 连接 ============
let ws = null;
let reconnectTimer = null;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 10;
const BASE_RECONNECT_DELAY = 5000;

function connectWebSocket() {
  if (config.USE_MOCK) {
    console.log('[Store] 使用前端模拟数据模式');
    state.connected = true;
    startMockData();
    return;
  }

  try {
    ws = uni.connectSocket({
      url: config.WS_URL,
      complete: () => {},
    });

    uni.onSocketOpen(() => {
      console.log('[Store] WebSocket 连接成功');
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
      state.connected = false;
      scheduleReconnect();
    });

    uni.onSocketError((err) => {
      console.error('[Store] WebSocket 错误:', err);
      state.connected = false;
    });
  } catch (e) {
    console.error('[Store] WebSocket 创建失败:', e);
    startMockData();
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    console.warn('[Store] 已达最大重连次数，停止重连');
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

// ============ 模拟数据 ============
let mockTimer = null;

function startMockData() {
  if (mockTimer) return;

  // 立即生成一次
  generateMockData();

  mockTimer = setInterval(() => {
    generateMockData();
  }, config.REFRESH_INTERVAL);
}

function generateMockData() {
  const statuses = ['正常', '运动中', '休息中', '正常'];
  const data = {
    heartRate: Math.floor(60 + Math.random() * 40),
    temperature: +(36.0 + Math.random() * 1.5).toFixed(1),
    status: statuses[Math.floor(Math.random() * 4)],
    battery: Math.floor(70 + Math.random() * 30),
    deviceName: '健康手环-01',
    online: true,
    timestamp: Date.now(),
  };
  updateDeviceData(data);
}

function stopMockData() {
  if (mockTimer) {
    clearInterval(mockTimer);
    mockTimer = null;
  }
}

// ============ 数据更新 ============
function updateDeviceData(data) {
  state.deviceData = {
    heartRate: data.heartRate ?? state.deviceData.heartRate,
    temperature: data.temperature ?? state.deviceData.temperature,
    status: data.status ?? state.deviceData.status,
    battery: data.battery ?? state.deviceData.battery,
    deviceName: data.deviceName ?? state.deviceData.deviceName,
    online: data.online ?? state.deviceData.online,
    timestamp: data.timestamp ?? Date.now(),
  };

  // 保存历史
  state.history.push({ ...state.deviceData });
  if (state.history.length > 50) {
    state.history.shift();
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
        console.error('[API] 请求失败:', url, err);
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
    console.log('[Store] 使用模拟数据');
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

// ============ 导出 ============
export function useStore() {
  return {
    state: readonly(state),
    connectWebSocket,
    disconnect() {
      stopMockData();
      clearReconnect();
      reconnectAttempts = MAX_RECONNECT_ATTEMPTS;
      state.connected = false;
      if (ws) {
        uni.closeSocket({});
      }
    },
    fetchLatestData,
    fetchDevices,
    fetchUser,
    updateDeviceData,
  };
}

export default {
  state: readonly(state),
  connectWebSocket,
};
