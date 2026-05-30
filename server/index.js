const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const mqtt = require('mqtt');
const cors = require('cors');
const config = require('./config');

const app = express();
app.use(cors());
app.use(express.json());

// ============ 数据存储 ============
let latestData = {
  heartRate: 72,
  temperature: 36.5,
  status: '正常',
  battery: 85,
  deviceName: '健康手环-01',
  online: true,
  timestamp: Date.now(),
};

// 历史数据（最近 50 条）
const historyData = [];

// ============ MQTT 连接 ============
let mqttClient = null;

function connectMQTT() {
  if (config.useMockData) {
    console.log('[MQTT] 使用模拟数据模式，跳过 MQTT 连接');
    return;
  }

  console.log(`[MQTT] 正在连接: ${config.mqtt.brokerUrl}`);

  const options = {};
  if (config.mqtt.username) {
    options.username = config.mqtt.username;
    options.password = config.mqtt.password;
  }

  mqttClient = mqtt.connect(config.mqtt.brokerUrl, options);

  mqttClient.on('connect', () => {
    console.log('[MQTT] 连接成功');
    mqttClient.subscribe(config.mqtt.topic, (err) => {
      if (err) {
        console.error('[MQTT] 订阅失败:', err.message);
      } else {
        console.log(`[MQTT] 已订阅话题: ${config.mqtt.topic}`);
      }
    });
  });

  mqttClient.on('message', (topic, message) => {
    try {
      const data = JSON.parse(message.toString());
      console.log('[MQTT] 收到数据:', data);
      updateData(data);
    } catch (e) {
      console.error('[MQTT] 数据解析失败:', e.message);
    }
  });

  mqttClient.on('error', (err) => {
    console.error('[MQTT] 连接错误:', err.message);
  });

  mqttClient.on('close', () => {
    console.log('[MQTT] 连接已断开');
  });
}

// ============ 数据更新 ============
function updateData(data) {
  latestData = {
    heartRate: data.heartRate ?? latestData.heartRate,
    temperature: data.temperature ?? latestData.temperature,
    status: data.status ?? latestData.status,
    battery: data.battery ?? latestData.battery,
    deviceName: data.deviceName ?? latestData.deviceName,
    online: data.online ?? latestData.online,
    timestamp: Date.now(),
  };

  // 保存历史
  historyData.push({ ...latestData });
  if (historyData.length > 50) {
    historyData.shift();
  }

  // 通过 WebSocket 推送给前端
  broadcastData(latestData);
}

// ============ 模拟数据生成 ============
function startMockData() {
  if (!config.useMockData) return;

  console.log(`[MOCK] 模拟数据已启动，每 ${config.mockInterval}ms 推送一次`);

  setInterval(() => {
    const mockData = {
      heartRate: Math.floor(60 + Math.random() * 40),        // 60-100
      temperature: +(36.0 + Math.random() * 1.5).toFixed(1), // 36.0-37.5
      status: ['正常', '运动中', '休息中', '正常'][Math.floor(Math.random() * 4)],
      battery: Math.floor(70 + Math.random() * 30),          // 70-100
      deviceName: '健康手环-01',
      online: true,
    };
    updateData(mockData);
  }, config.mockInterval);
}

// ============ HTTP API ============
// 获取最新数据
app.get('/api/data', (req, res) => {
  res.json({ code: 0, data: latestData });
});

// 获取历史数据
app.get('/api/data/history', (req, res) => {
  res.json({ code: 0, data: historyData });
});

// 获取设备信息
app.get('/api/device', (req, res) => {
  res.json({
    code: 0,
    data: {
      name: latestData.deviceName,
      battery: latestData.battery,
      online: latestData.online,
      lastUpdate: latestData.timestamp,
    },
  });
});

// 获取设备列表
app.get('/api/devices', (req, res) => {
  res.json({
    code: 0,
    data: [
      { id: 1, name: '健康手环-01', battery: latestData.battery, online: latestData.online },
      { id: 2, name: '健康手环-02', battery: 62, online: false },
      { id: 3, name: '智能手表-01', battery: 91, online: true },
    ],
  });
});

// 获取用户信息
app.get('/api/user', (req, res) => {
  res.json({
    code: 0,
    data: {
      // TODO: 替换为真实用户信息
      nickname: '用户',
      gender: '未设置',
      guardians: 1,
      devices: 3,
      avatar: '',
    },
  });
});

// 手动推送数据（测试用）
app.post('/api/data', (req, res) => {
  updateData(req.body);
  res.json({ code: 0, message: '数据已更新' });
});

// ============ WebSocket ============
const server = http.createServer(app);
const wss = new WebSocket.Server({ server, path: config.websocket.path });

const clients = new Set();

wss.on('connection', (ws) => {
  console.log('[WS] 新客户端连接，当前连接数:', clients.size + 1);
  clients.add(ws);

  // 连接后立即推送最新数据
  ws.send(JSON.stringify({ type: 'data', payload: latestData }));

  ws.on('close', () => {
    clients.delete(ws);
    console.log('[WS] 客户端断开，当前连接数:', clients.size);
  });

  ws.on('error', (err) => {
    console.error('[WS] 错误:', err.message);
    clients.delete(ws);
  });
});

function broadcastData(data) {
  const message = JSON.stringify({ type: 'data', payload: data });
  clients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(message);
    }
  });
}

// ============ 启动服务器 ============
server.listen(config.port, () => {
  console.log('========================================');
  console.log(`  福禄寿健康监测后端已启动`);
  console.log(`  HTTP:      http://localhost:${config.port}`);
  console.log(`  WebSocket: ws://localhost:${config.port}${config.websocket.path}`);
  console.log(`  模拟数据:  ${config.useMockData ? '开启' : '关闭'}`);
  console.log('========================================');

  connectMQTT();
  startMockData();
});
