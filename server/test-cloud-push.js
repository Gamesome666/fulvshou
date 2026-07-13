/**
 * 云端推送数据联调脚本
 *
 * 用法:
 *   node test-cloud-push.js              # 从 OneNET 云端拉取最新数据
 *   node test-cloud-push.js --push       # 模拟 MQTT 上报格式推送到本地后端
 *   node test-cloud-push.js --push 72 98 # 指定心率/血氧
 *
 * 对应硬件 AT 指令第四步发送的 JSON 格式:
 * {"id":"123456","params":{"heartrate":{"value":70},"bloodoxygen":{"value":90}}}
 */
const http = require('http');
const config = require('./config');
const { queryDeviceProperty, apiResponseToWeartRaw } = require('./onenet-client');
const { parseWeartData } = require('./weart-parser');

const LOCAL_PORT = config.port || 3000;

function postLocal(path, body) {
  const data = JSON.stringify(body);
  return new Promise((resolve, reject) => {
    const req = http.request({
      hostname: 'localhost',
      port: LOCAL_PORT,
      path,
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(data),
      },
    }, (res) => {
      let raw = '';
      res.on('data', (chunk) => { raw += chunk; });
      res.on('end', () => {
        try {
          resolve({ status: res.statusCode, data: JSON.parse(raw) });
        } catch (e) {
          reject(new Error(raw));
        }
      });
    });
    req.on('error', reject);
    req.write(data);
    req.end();
  });
}

async function fetchFromCloud() {
  console.log('=== 从 OneNET 云端拉取 ===');
  console.log(`产品: ${config.onenet.productId}`);
  console.log(`设备: ${config.onenet.deviceName}`);
  console.log('');

  const response = await queryDeviceProperty(config.onenet);
  console.log('OneNET 原始响应:');
  console.log(JSON.stringify(response, null, 2));

  const raw = apiResponseToWeartRaw(response);
  if (!raw) {
    console.log('\n暂无 heartrate/bloodoxygen 数据');
    return;
  }

  const parsed = parseWeartData(raw);
  console.log('\n解析后（前端展示格式）:');
  console.log(JSON.stringify(parsed, null, 2));
}

async function pushToLocal(hr, spo2) {
  const payload = {
    id: '123456',
    params: {
      heartrate: { value: hr },
      bloodoxygen: { value: spo2 },
    },
  };

  console.log('=== 模拟云端 MQTT 推送 → 本地后端 ===');
  console.log('POST /api/weart/data');
  console.log(JSON.stringify(payload, null, 2));
  console.log('');

  const { status, data } = await postLocal('/api/weart/data', payload);
  console.log(`响应 HTTP ${status}:`);
  console.log(JSON.stringify(data, null, 2));
  console.log('\n前端 WebSocket 应已收到更新，请查看 http://localhost:8080 或 :8081');
}

async function main() {
  const args = process.argv.slice(2);

  if (args[0] === '--push') {
    const hr = Number(args[1]) || 72;
    const spo2 = Number(args[2]) || 98;
    await pushToLocal(hr, spo2);
    return;
  }

  await fetchFromCloud();
}

main().catch((err) => {
  console.error('联调失败:', err.message);
  process.exit(1);
});
