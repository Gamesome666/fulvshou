/**
 * 联调测试：验证后端 API + weart 数据解析
 * 用法: node test-integration.js
 */
const http = require('http');

const BASE = 'http://127.0.0.1:3000';

function request(method, path, body) {
  return new Promise((resolve, reject) => {
    const url = new URL(path, BASE);
    const opts = {
      hostname: url.hostname,
      port: url.port,
      path: url.pathname,
      method,
      headers: { 'Content-Type': 'application/json' },
    };
    const req = http.request(opts, (res) => {
      let raw = '';
      res.on('data', (c) => { raw += c; });
      res.on('end', () => resolve({ status: res.statusCode, body: JSON.parse(raw) }));
    });
    req.on('error', reject);
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

async function main() {
  console.log('1. GET /api/health');
  const health = await request('GET', '/api/health');
  console.log(JSON.stringify(health.body, null, 2));

  console.log('\n2. POST /api/weart/data (OneNET 物模型格式)');
  const weartPayload = {
    id: '123456',
    params: {
      heartrate: { value: 78 },
      bloodoxygen: { value: 97 },
    },
  };
  const post = await request('POST', '/api/weart/data', weartPayload);
  console.log(JSON.stringify(post.body, null, 2));

  console.log('\n3. GET /api/data');
  const data = await request('GET', '/api/data');
  console.log(JSON.stringify(data.body, null, 2));

  const hr = data.body?.data?.heartRate;
  const spo2 = data.body?.data?.bloodOxygen;
  if (hr === 78 && spo2 === 97) {
    console.log('\n✓ 联调测试通过');
  } else {
    console.error('\n✗ 数据不匹配，期望 heartRate=78 bloodOxygen=97');
    process.exit(1);
  }
}

main().catch((err) => {
  console.error('测试失败:', err.message);
  console.error('请先启动后端: cd fulvshou/server && npm start');
  process.exit(1);
});
