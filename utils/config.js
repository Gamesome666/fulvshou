/**
 * 前端配置文件
 * 与 server/config.js 对应：端口 3000、OneNET 设备 hearttest
 *
 * 局域网联调（H5 / 微信小程序）：填电脑局域网 IP
 * 本机浏览器调试可改为 localhost
 */

// 电脑局域网 IP（与 http://172.20.10.5:8082 同网段）
const SERVER_HOST = '172.20.10.5';
const SERVER_PORT = 3000;

const BASE_URL = `http://${SERVER_HOST}:${SERVER_PORT}`;
const WS_URL = `ws://${SERVER_HOST}:${SERVER_PORT}/ws`;

const USE_MOCK = false;

const REFRESH_INTERVAL = 5000;

// OneNET 设备信息（与 server/config.js onenet 一致）
const DEVICE_NAME = 'Heart Test';
const ONENET_PRODUCT = 'Uv9oz0ubQZ';
const ONENET_DEVICE = 'hearttest';

// 小程序/前端可调用的 API 路径（BASE_URL + 路径）
const API = {
  DATA: '/api/data',
  DATA_HISTORY: '/api/data/history',
  DEVICE: '/api/device',
  DEVICES: '/api/devices',
  ONENET_DEVICE: '/api/onenet/device',
  USER: '/api/user',
  HEALTH: '/api/health',
  WEART_DATA: '/api/weart/data',
  WEART_LED: '/api/weart/led',
};

export default {
  BASE_URL,
  WS_URL,
  USE_MOCK,
  REFRESH_INTERVAL,
  DEVICE_NAME,
  ONENET_PRODUCT,
  ONENET_DEVICE,
  API,
};
