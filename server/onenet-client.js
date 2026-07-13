/**
 * OneNET 平台 HTTP 客户端
 * 通过物模型 API 拉取 weart 设备（MAX30102）上报的心率/血氧
 *
 * 鉴权：在产品详情页复制 Master-APIkey，填入 config.onenet.apiKey
 * 获取路径：OneNET 控制台 → 产品管理 → 产品详情 → Master-APIkey
 */
const https = require('https');
const { parseWeartData } = require('./weart-parser');

const API_HOST = 'iot-api.heclouds.com';

function httpsRequest(options, body) {
  return new Promise((resolve, reject) => {
    const req = https.request(options, (res) => {
      let raw = '';
      res.on('data', (chunk) => { raw += chunk; });
      res.on('end', () => {
        try {
          resolve({ status: res.statusCode, data: JSON.parse(raw) });
        } catch (e) {
          reject(new Error(`OneNET 响应解析失败: ${raw.slice(0, 200)}`));
        }
      });
    });
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

function buildAuthHeaders(onenet) {
  const headers = { 'Content-Type': 'application/json' };
  // 新版 OneNET REST API 优先使用 Authorization
  if (onenet.authorization) {
    headers.Authorization = onenet.authorization;
  } else if (onenet.apiKey) {
    headers['api-key'] = onenet.apiKey;
  }
  return headers;
}

/**
 * 将 QueryDeviceProperty / query-device-property 响应转为 OneNET 物模型格式
 */
function apiResponseToWeartRaw(response) {
  const items = response?.data?.list ?? response?.data ?? [];
  if (!Array.isArray(items) || items.length === 0) return null;

  const params = {};
  let reportTime = 0;
  for (const item of items) {
    const id = item.identifier;
    if (!id) continue;
    const num = Number(item.value);
    params[id] = { value: Number.isNaN(num) ? item.value : num };
    const itemTime = Number(item.time);
    if (!Number.isNaN(itemTime) && itemTime > reportTime) {
      reportTime = itemTime;
    }
  }

  if (!params.heartrate && !params.bloodoxygen && !params.heartRate && !params.bloodOxygen) {
    return null;
  }

  return {
    id: String(Date.now()),
    params,
    reportTime: reportTime || undefined,
  };
}

/**
 * 查询设备最新物模型属性（新版 REST API）
 */
async function queryDeviceProperty(onenet) {
  const path = `/thingmodel/query-device-property?product_id=${encodeURIComponent(onenet.productId)}&device_name=${encodeURIComponent(onenet.deviceName)}`;

  const { status, data } = await httpsRequest({
    hostname: API_HOST,
    port: 443,
    path,
    method: 'GET',
    headers: buildAuthHeaders(onenet),
  });

  if (status !== 200) {
    throw new Error(`OneNET HTTP ${status}: ${data?.msg || JSON.stringify(data)}`);
  }
  if (data.code && data.code !== 0 && data.success !== true) {
    throw new Error(`OneNET API 错误 [${data.code}]: ${data.msg || data.code}`);
  }

  return data;
}

/**
 * 下发设备属性（如 LED 开关）
 */
async function setDeviceProperty(onenet, params) {
  const body = JSON.stringify({
    product_id: onenet.productId,
    device_name: onenet.deviceName,
    params,
  });

  const { status, data } = await httpsRequest({
    hostname: API_HOST,
    port: 443,
    path: '/thingmodel/set-device-property',
    method: 'POST',
    headers: {
      ...buildAuthHeaders(onenet),
      'Content-Length': Buffer.byteLength(body),
    },
  }, body);

  if (status !== 200) {
    throw new Error(`OneNET 下发失败 HTTP ${status}: ${data?.msg || JSON.stringify(data)}`);
  }
  return data;
}

/**
 * 启动定时轮询，回调 onData(标准化数据)
 */
function startPolling(onenet, onData, onError) {
  if (!onenet.apiKey && !onenet.authorization) {
    console.warn('[OneNET] 未配置鉴权，请在 server/config.js 填写 deviceSecret / authorization');
    console.warn('[OneNET] 也可在 OneNET 规则引擎中将设备上报转发到 POST /api/weart/data');
    return null;
  }

  const interval = onenet.pollInterval || 5000;
  console.log(`[OneNET] 开始轮询设备 ${onenet.deviceName}，间隔 ${interval}ms`);

  let polling = false;

  async function poll() {
    if (polling) return;
    polling = true;
    try {
      const response = await queryDeviceProperty(onenet);
      const raw = apiResponseToWeartRaw(response);
      if (raw) {
        const parsed = parseWeartData(raw);
        if (parsed) onData(parsed);
      }
    } catch (err) {
      onError?.(err);
    } finally {
      polling = false;
    }
  }

  poll();
  return setInterval(poll, interval);
}

module.exports = {
  queryDeviceProperty,
  setDeviceProperty,
  startPolling,
  apiResponseToWeartRaw,
};
