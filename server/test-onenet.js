/**
 * 快速验证 OneNET 连接（读取 onenet.txt 中的密钥）
 * 用法: node test-onenet.js
 */
const config = require('./config');
const { queryDeviceProperty, apiResponseToWeartRaw } = require('./onenet-client');
const { parseWeartData } = require('./weart-parser');

async function tryAuth(label, onenet) {
  console.log(`\n--- 尝试 ${label} ---`);
  try {
    const res = await queryDeviceProperty(onenet);
    console.log('API 响应:', JSON.stringify(res, null, 2));
    const raw = apiResponseToWeartRaw(res);
    if (raw) {
      const parsed = parseWeartData(raw);
      console.log('解析结果:', parsed);
    } else {
      console.log('暂无 heartrate/bloodoxygen 数据（设备可能未上报）');
    }
    return true;
  } catch (err) {
    console.error('失败:', err.message);
    return false;
  }
}

async function main() {
  const base = config.onenet;

  // 优先 api-key
  if (await tryAuth('api-key（设备密钥）', { ...base, authorization: '' })) return;

  // 再试 Authorization token
  await tryAuth('Authorization token', { ...base, apiKey: '' });
}

main();
