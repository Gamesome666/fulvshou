# 福禄寿 - 健康监测应用

实时监测心率、体温等健康数据的跨平台应用。

## 项目结构

```
fulvshou/
├── server/               # 后端服务
│   ├── config.js         # 后端配置（MQTT 地址等）
│   ├── index.js          # 后端主程序
│   └── package.json
├── pages/                # 前端页面
│   ├── index/            # 首页 - 设备状态概览
│   ├── data/             # 数据页 - 心率/体温详情
│   ├── detail/           # 详情页 - 单指标深度分析
│   ├── device/           # 设备页 - 多设备管理
│   ├── user/             # 用户页 - 用户信息
│   └── login/            # 登录页
├── utils/
│   ├── config.js         # 前端配置（服务器地址等）
│   ├── store.js          # 全局数据状态管理
│   └── tool.js           # 工具函数
├── components/           # 公共组件
├── common/               # 公共资源（图标、样式）
└── static/               # 静态资源
```

## 快速启动

### 1. 启动后端服务

```bash
cd server
npm install      # 首次运行需要安装依赖
npm start        # 启动后端（默认端口 3000）
```

后端启动后会自动进入**模拟数据模式**，每 3 秒生成一次假数据，方便前端调试。

### 2. 启动前端

使用 HBuilderX 打开项目，或使用 uni-app CLI：

```bash
# H5 模式
npm run dev:h5

# 微信小程序模式
npm run dev:mp-weixin
```

### 3. 访问应用

- 后端 API: http://localhost:3000/api/data
- WebSocket: ws://localhost:3000/ws
- 前端 H5: http://localhost:8080

---

## 数据流

```
硬件设备 → MQTT Broker → 后端订阅 → WebSocket → 前端展示
                ↑
        （当前使用模拟数据）
```

### 模拟数据模式

当前处于模拟数据模式，后端会自动生成假的心率、体温数据。适合前端开发和调试。

### 接入真实硬件

当需要接入真实硬件时，请按以下步骤操作：

#### 需要你提供的信息：

| 配置项 | 说明 | 示例 | 文件位置 |
|--------|------|------|----------|
| **MQTT Broker 地址** | 你的 MQTT 服务器地址 | `mqtt://broker.emqx.io:1883` | `server/config.js` → `mqtt.brokerUrl` |
| **MQTT 用户名** | MQTT 认证用户名（如不需要可留空） | `admin` | `server/config.js` → `mqtt.username` |
| **MQTT 密码** | MQTT 认证密码 | `password123` | `server/config.js` → `mqtt.password` |
| **MQTT Topic** | 硬件发布数据的话题 | `device/sensor/data` | `server/config.js` → `mqtt.topic` |
| **数据格式** | 硬件发送的 JSON 格式 | 见下方说明 | - |

#### 硬件数据格式要求

硬件通过 MQTT 发送的数据应为 JSON 格式，包含以下字段：

```json
{
  "heartRate": 72,
  "temperature": 36.5,
  "status": "正常",
  "battery": 85
}
```

#### 切换到真实数据

1. 修改 `server/config.js`：
   ```js
   useMockData: false,  // 关闭模拟数据
   mqtt: {
     brokerUrl: 'mqtt://你的MQTT地址:端口',
     username: '你的用户名',
     password: '你的密码',
     topic: '你的Topic',
   }
   ```

2. 修改 `utils/config.js`（如需要）：
   ```js
   const BASE_URL = 'http://你的服务器地址:3000';
   const WS_URL = 'ws://你的服务器地址:3000/ws';
   const USE_MOCK = false;  // 关闭前端模拟
   ```

3. 重启后端服务即可。

---

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/data` | GET | 获取最新设备数据 |
| `/api/data/history` | GET | 获取历史数据 |
| `/api/device` | GET | 获取设备信息 |
| `/api/devices` | GET | 获取设备列表 |
| `/api/user` | GET | 获取用户信息 |
| `/api/data` | POST | 手动推送数据（测试用） |

## 技术栈

- **前端**: uni-app (Vue 3)
- **后端**: Node.js + Express
- **通信**: MQTT + WebSocket
- **样式**: SCSS
