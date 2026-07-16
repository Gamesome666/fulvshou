const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const mqtt = require('mqtt');
const cors = require('cors');
const config = require('./config');
const { parseWeartData, generateWeartMockRaw } = require('./weart-parser');
const { startPolling, setDeviceProperty } = require('./onenet-client');

const app = express();
app.use(cors());
app.use(express.json());

let latestData = {
  heartRate: 0,
  bloodOxygen: 0,
  status: '等待数据',
  battery: 100,
  deviceName: 'Heart Test',
  online: false,
  timestamp: Date.now(),
};

const historyData = [];
let onenetPollTimer = null;
let mqttClient = null;

function connectOneNET() {
  if (config.useMockData) return;

  onenetPollTimer = startPolling(
    config.onenet,
    (data) => {
      updateData(data);
    },
    (err) => {
      console.error('[OneNET] 轮询失败:', err.message);
    },
  );
}

function connectMQTT() {
  if (config.useMockData || !config.mqtt.enabled) {
    if (!config.useMockData && !config.mqtt.enabled) {
      console.log('[MQTT] 已禁用，使用 OneNET HTTP 轮询 + /api/weart/data 接收数据');
    }
    return;
  }

  console.log(`[MQTT] 正在连接: ${config.mqtt.brokerUrl}`);

  mqttClient = mqtt.connect(config.mqtt.brokerUrl, {
    clientId: config.mqtt.clientId,
    username: config.mqtt.username,
    password: config.mqtt.password,
    clean: true,
  });

  mqttClient.on('connect', () => {
    console.log('[MQTT] 连接成功');
    mqttClient.subscribe(config.mqtt.topic, (err) => {
      if (err) console.error('[MQTT] 订阅失败:', err.message);
      else console.log(`[MQTT] 已订阅: ${config.mqtt.topic}`);
    });
  });

  mqttClient.on('message', (topic, message) => {
    try {
      const raw = JSON.parse(message.toString());
      console.log('[MQTT] 收到原始数据:', raw);
      const data = parseWeartData(raw);
      if (data) updateData(data);
    } catch (e) {
      console.error('[MQTT] 数据解析失败:', e.message);
    }
  });

  mqttClient.on('error', (err) => {
    console.error('[MQTT] 连接错误:', err.message);
  });
}

function isDeviceOnline(data) {
  if (data.online === false) return false;
  if (data.online === true) return true;

  const reportTime = data.reportTime ?? data.timestamp;
  if (!reportTime) return false;

  const threshold = config.onenet.offlineThresholdMs ?? 30000;
  return Date.now() - reportTime < threshold;
}

function updateData(data) {
  const reportTime = data.reportTime ?? data.timestamp ?? Date.now();
  const online = isDeviceOnline({ ...data, reportTime });

  // 云端轮询可能返回旧缓存，不覆盖更新的数据（如 /api/weart/data 或刚上报的 MQTT）
  if (latestData.timestamp && reportTime < latestData.timestamp) {
    return;
  }

  const next = {
    heartRate: data.heartRate ?? latestData.heartRate,
    bloodOxygen: data.bloodOxygen ?? latestData.bloodOxygen,
    status: online ? (data.status ?? latestData.status) : '设备离线',
    battery: data.battery ?? latestData.battery,
    deviceName: data.deviceName ?? latestData.deviceName,
    online,
    timestamp: reportTime,
  };

  const unchanged =
    latestData.heartRate === next.heartRate &&
    latestData.bloodOxygen === next.bloodOxygen &&
    latestData.online === next.online &&
    latestData.status === next.status &&
    latestData.timestamp === next.timestamp;

  if (unchanged) return;

  latestData = next;
  historyData.push({ ...latestData });
  if (historyData.length > 50) historyData.shift();

  console.log(`[Data] ${online ? '设备在线，数据已更新' : '设备离线'}:`, latestData);
  broadcastData(latestData);
}

function startMockData() {
  if (!config.useMockData) return;

  console.log(`[MOCK] 模拟数据已启动，每 ${config.mockInterval}ms 推送一次`);

  setInterval(() => {
    const mockData = parseWeartData(generateWeartMockRaw());
    console.log('[MOCK] weart 模拟数据:', mockData);
    updateData(mockData);
  }, config.mockInterval);
}

app.get('/api/health', (req, res) => {
  res.json({
    code: 0,
    data: {
      status: 'ok',
      dataSource: config.dataSource,
      mock: config.useMockData,
      onenetConfigured: !!(config.onenet.apiKey || config.onenet.authorization),
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      deviceOnline: latestData.online,
      lastUpdate: latestData.timestamp,
    },
  });
});

app.get('/api/data', (req, res) => {
  res.json({ code: 0, data: latestData });
});

app.get('/api/data/history', (req, res) => {
  res.json({ code: 0, data: historyData });
});

app.get('/api/device', (req, res) => {
  res.json({
    code: 0,
    data: {
      name: latestData.deviceName,
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      heartRate: latestData.heartRate,
      bloodOxygen: latestData.bloodOxygen,
      status: latestData.status,
      battery: latestData.battery,
      online: latestData.online,
      lastUpdate: latestData.timestamp,
    },
  });
});

app.get('/api/onenet/device', (req, res) => {
  res.json({
    code: 0,
    data: {
      productId: config.onenet.productId,
      deviceId: config.onenet.deviceName,
      mqttTopic: config.mqtt.topic,
      mqttReplyTopic: `$sys/${config.onenet.productId}/${config.onenet.deviceName}/thing/property/post/reply`,
      mqttSetTopic: `$sys/${config.onenet.productId}/${config.onenet.deviceName}/thing/property/set`,
      deviceName: latestData.deviceName,
      online: latestData.online,
      heartRate: latestData.heartRate,
      bloodOxygen: latestData.bloodOxygen,
      status: latestData.status,
      lastUpdate: latestData.timestamp,
    },
  });
});

app.get('/api/devices', (req, res) => {
  res.json({
    code: 0,
    data: [
      {
        id: 1,
        name: latestData.deviceName || config.onenet.deviceName,
        productId: config.onenet.productId,
        deviceId: config.onenet.deviceName,
        battery: latestData.battery,
        online: latestData.online,
      },
    ],
  });
});

app.get('/api/user', (req, res) => {
  res.json({
    code: 0,
    data: {
      nickname: '用户',
      gender: '未设置',
      guardians: 1,
      devices: 1,
      avatar: '',
    },
  });
});

app.post('/api/data', (req, res) => {
  updateData(parseWeartData(req.body) || req.body);
  res.json({ code: 0, message: '数据已更新' });
});

app.post('/api/weart/data', (req, res) => {
  const data = parseWeartData(req.body);
  if (!data) {
    return res.json({ code: 1, message: '数据格式错误，需要 OneNET 物模型格式' });
  }
  console.log('[Webhook] 收到 weart 数据:', data);
  updateData(data);
  res.json({ code: 0, message: 'weart 数据已更新', data });
});

app.post('/api/weart/led', async (req, res) => {
  const on = req.body.on === true || req.body.on === 'on' || req.body.LED === 'on';
  const value = on ? 'on' : 'off';

  if (!config.onenet.apiKey && !config.onenet.authorization) {
    return res.json({ code: 1, message: '未配置 OneNET authorization，无法下发 LED 控制' });
  }

  try {
    await setDeviceProperty(config.onenet, { LED: value });
    res.json({ code: 0, message: `LED 已设为 ${value}` });
  } catch (err) {
    console.error('[OneNET] LED 下发失败:', err.message);
    res.json({ code: 1, message: err.message });
  }
});

const server = http.createServer(app);
const wss = new WebSocket.Server({ server, path: config.websocket.path });
const clients = new Set();

wss.on('connection', (ws) => {
  console.log('[WS] 新客户端连接，当前连接数:', clients.size + 1);
  clients.add(ws);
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

server.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    console.error(`[ERROR] 端口 ${config.port} 已被占用，请先关闭占用进程或修改 config.port`);
  } else {
    console.error('[ERROR]', err.message);
  }
  process.exit(1);
});

server.listen(config.port, '0.0.0.0', () => {
  const lan = config.lanHost || '172.20.10.5';
  console.log('========================================');
  console.log('  福禄寿健康监测后端已启动');
  console.log(`  本机:      http://localhost:${config.port}`);
  console.log(`  局域网:    http://${lan}:${config.port}`);
  console.log(`  WebSocket: ws://${lan}:${config.port}${config.websocket.path}`);
  console.log(`  数据源:    ${config.dataSource} (hearttest / OneNET)`);
  console.log(`  模拟数据:  ${config.useMockData ? '开启' : '关闭'}`);
  if (!config.useMockData) {
    const hasKey = !!(config.onenet.apiKey || config.onenet.authorization);
    console.log(`  OneNET:    ${hasKey ? 'HTTP 轮询已启用' : '未配置 apiKey，请配置或使用 /api/weart/data'}`);
  }
  console.log('========================================');

  connectOneNET();
  connectMQTT();
  startMockData();
});

process.on('SIGINT', () => {
  if (onenetPollTimer) clearInterval(onenetPollTimer);
  if (mqttClient) mqttClient.end();
  process.exit(0);
});
