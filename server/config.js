/**
 * 服务器配置文件
 * ⚠️ 标记为 TODO 的项需要用户根据实际情况填写
 */
module.exports = {
  // 服务器端口
  port: 3000,

  // MQTT 配置
  mqtt: {
    // TODO: 填写你的 MQTT Broker 地址
    // 示例: 'mqtt://broker.emqx.io:1883'
    brokerUrl: 'mqtt://localhost:1883',

    // TODO: 填写 MQTT 用户名（如不需要认证可留空）
    username: '',

    // TODO: 填写 MQTT 密码
    password: '',

    // TODO: 填写硬件发布的话题（Topic）
    // 示例: 'device/health/data'
    topic: 'device/fulvshou/data',

    // 客户端 ID（自动生成，一般不用改）
    clientId: 'fulvshou_server_' + Math.random().toString(16).substring(2, 10),
  },

  // WebSocket 配置
  websocket: {
    path: '/ws',
  },

  // 模拟数据开关（开发阶段使用，接入真实硬件后设为 false）
  useMockData: true,

  // 模拟数据间隔（毫秒）
  mockInterval: 3000,
};
