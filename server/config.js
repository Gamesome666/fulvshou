/**
 * 服务器配置文件
 * 已对接 weart 硬件（STM32 + MAX30102 + ESP8266 + OneNET）
 *
 * OneNET Master-APIkey 获取：
 *   控制台 → 产品管理 → Uv9oz0ubQZ → 产品详情 → Master-APIkey
 */
module.exports = {
  port: 3000,
  // 局域网 IP（ipconfig WLAN IPv4），供手机/小程序访问
  lanHost: '172.16.144.177',

  dataSource: 'weart',

  onenet: {
    productId: 'Uv9oz0ubQZ',
    deviceName: 'hearttest',

    deviceSecret: 'S1FxTkVJdEZNRWNzWUo0M0YzTXNMT3dDTkh6YVo2OEk=',

    authorization:
      'version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fhearttest&et=1848906885&method=md5&sign=8pVzDXpn8se9aevrYdLIxw%3D%3D',

    apiKey: '',

    pollInterval: 5000,
    offlineThresholdMs: 30000,
  },

  mqtt: {
    brokerUrl: 'mqtt://mqtts.heclouds.com:1883',
    productId: 'Uv9oz0ubQZ',
    deviceName: 'hearttest',
    topic: '$sys/Uv9oz0ubQZ/hearttest/thing/property/post',
    clientId: 'hearttest',
    username: 'Uv9oz0ubQZ',
    password:
      'version=2018-10-31&res=products%2FUv9oz0ubQZ%2Fdevices%2Fhearttest&et=1848906885&method=md5&sign=8pVzDXpn8se9aevrYdLIxw%3D%3D',
    enabled: false,
  },

  websocket: {
    path: '/ws',
  },

  useMockData: false,
  mockInterval: 5000,
};
