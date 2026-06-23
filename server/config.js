/**
 * 服务器配置文件
 * 已对接 weart 硬件（STM32 + MAX30102 + ESP8266 + OneNET）
 *
 * OneNET Master-APIkey 获取：
 *   控制台 → 产品管理 → Uv9oz0ubQZ → 产品详情 → Master-APIkey
 */
module.exports = {
  port: 3000,

  dataSource: 'weart',

  onenet: {
    productId: 'Uv9oz0ubQZ',
    deviceName: 'max30102',

    // 设备密钥（用于重新生成 token，见 onenet-auth.js）
    deviceSecret: 'c1NZbE1WU1hrMk5xN085SXc2YU5tYzV1NHVjVTNMVVc=',

    // 新版 OneNET API 必须使用 Authorization（onenet.txt 中的 token）
    authorization:
      'version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=QhD%2FD7ufF8Ee0ByxVzo%2BuQ%3D%3D',

    // 旧版 api-key 鉴权（新版 API 不支持，留空即可）
    apiKey: '',

    pollInterval: 5000,
  },

  mqtt: {
    brokerUrl: 'mqtt://mqtts.heclouds.com:1883',
    productId: 'Uv9oz0ubQZ',
    deviceName: 'max30102',
    topic: '$sys/Uv9oz0ubQZ/max30102/thing/property/post',
    clientId: 'fulvshou_server_' + Math.random().toString(16).substring(2, 10),
    username: 'Uv9oz0ubQZ',
    password: 'version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fmax30102&et=1848906885&method=md5&sign=QhD%2FD7ufF8Ee0ByxVzo%2BuQ%3D%3D',
    enabled: false,
  },

  websocket: {
    path: '/ws',
  },

  useMockData: false,
  mockInterval: 5000,
};
