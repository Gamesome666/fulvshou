/**
 * 前端配置文件
 * ⚠️ 标记为 TODO 的项需要用户根据实际情况填写
 */

// TODO: 填写后端服务器地址
// H5 开发时: 'http://localhost:3000'
// 打包部署时: 填写实际服务器地址
const BASE_URL = 'http://localhost:3000';

// TODO: 填写 WebSocket 地址
// H5 开发时: 'ws://localhost:3000/ws'
const WS_URL = 'ws://localhost:3000/ws';

// 是否使用模拟数据（后端未启动时使用前端模拟）
const USE_MOCK = true;

// 数据刷新间隔（毫秒）
const REFRESH_INTERVAL = 3000;

export default {
  BASE_URL,
  WS_URL,
  USE_MOCK,
  REFRESH_INTERVAL,
};
