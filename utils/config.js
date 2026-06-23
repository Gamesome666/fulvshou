/**
 * 前端配置文件
 * 与 server/config.js 对应：端口 3000、OneNET 设备 max30102
 *
 * H5 开发：localhost
 * 真机调试：改为电脑局域网 IP，如 http://192.168.1.100:3000
 */

const SERVER_HOST = '172.20.10.1';
const SERVER_PORT = 3000;

const BASE_URL = `http://${SERVER_HOST}:${SERVER_PORT}`;
const WS_URL = `ws://${SERVER_HOST}:${SERVER_PORT}/ws`;

// 关闭前端 mock，从后端 WebSocket / HTTP 接收 OneNET/weart 真实数据
const USE_MOCK = false;

// 与 server/config.js onenet.pollInterval 保持一致
const REFRESH_INTERVAL = 5000;

// weart 设备信息（与 server/config.js onenet 一致）
const DEVICE_NAME = 'Weart MAX30102';
const ONENET_DEVICE = 'max30102';

export default {
  BASE_URL,
  WS_URL,
  USE_MOCK,
  REFRESH_INTERVAL,
  DEVICE_NAME,
  ONENET_DEVICE,
};
