# 福禄寿 MQTT 健康监测应用 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完善福禄寿健康监测应用，实现 MQTT 硬件数据接收、后端 WebSocket 推送、前端实时展示的完整链路。

**Architecture:**
- 后端：Node.js + Express 提供 HTTP API，MQTT 客户端订阅硬件数据，WebSocket 推送给前端
- 前端：uni-app (Vue 3) 通过 WebSocket 接收实时数据，响应式绑定到各页面
- 当前使用模拟数据模式，后续接入真实 MQTT Broker

**Tech Stack:**
- 前端：uni-app, Vue 3, SCSS
- 后端：Node.js, Express, MQTT.js, ws (WebSocket)
- 通信：MQTT + WebSocket

---

## 文件结构

```
fulvshou/
├── server/
│   ├── config.js           # 后端配置（MQTT 地址、端口等）
│   ├── index.js            # 后端主程序（Express + MQTT + WS）
│   └── package.json        # 后端依赖
├── utils/
│   ├── config.js           # 前端配置（服务器地址等）
│   ├── store.js            # 全局数据状态管理（WS 客户端 + 模拟数据）
│   └── tool.js             # 工具函数（已有）
├── pages/
│   ├── index/index.vue     # 首页 - 设备状态概览
│   ├── data/data.vue       # 数据页 - 心率/体温详情
│   ├── detail/detail.vue   # 详情页 - 单指标深度分析
│   ├── device/device.vue   # 设备页 - 多设备管理
│   ├── user/user.vue       # 用户页 - 用户信息
│   └── login/login.vue     # 登录页（已有）
├── components/             # 公共组件（已有）
├── App.vue                 # 应用入口
└── docs/superpowers/plans/ # 计划文档
```

---

### Task 1: 后端服务器搭建 (server/)

**Files:**
- Create: `server/config.js`
- Create: `server/index.js`
- Create: `server/package.json`

- [ ] **Step 1: 创建 server/config.js 配置文件**

```js
/**
 * 服务器配置文件
 * ⚠️ 标记为 TODO 的项需要用户根据实际情况填写
 */
module.exports = {
  port: 3000,
  mqtt: {
    brokerUrl: 'mqtt://localhost:1883',
    username: '',
    password: '',
    topic: 'device/fulvshou/data',
    clientId: 'fulvshou_server_' + Math.random().toString(16).substr(2, 8),
  },
  websocket: { path: '/ws' },
  useMockData: true,
  mockInterval: 3000,
};
```

- [ ] **Step 2: 创建 server/index.js 后端主程序**

创建包含以下功能的后端服务：
1. Express HTTP 服务器，提供 REST API
2. MQTT 客户端连接和数据订阅
3. WebSocket 服务器推送给前端
4. 模拟数据生成器（开发模式）
5. 数据存储和历史记录

API 端点：
- GET `/api/data` - 最新数据
- GET `/api/data/history` - 历史数据
- GET `/api/device` - 设备信息
- GET `/api/devices` - 设备列表
- GET `/api/user` - 用户信息
- POST `/api/data` - 推送测试数据

- [ ] **Step 3: 创建 server/package.json**

```json
{
  "name": "fulvshou-server",
  "version": "1.0.0",
  "description": "福禄寿健康监测后端服务",
  "main": "index.js",
  "scripts": {
    "start": "node index.js",
    "dev": "node index.js"
  },
  "dependencies": {
    "express": "^4.18.2",
    "mqtt": "^5.3.4",
    "ws": "^8.16.0",
    "cors": "^2.8.5"
  }
}
```

- [ ] **Step 4: 安装依赖并验证**

Run: `cd server && npm install`
Expected: 安装成功无报错

Run: `node -e "const c = require('./config'); console.log('OK', c.port)"`
Expected: 输出 `OK 3000`

---

### Task 2: 前端配置和数据服务 (utils/)

**Files:**
- Create: `utils/config.js`
- Create: `utils/store.js`

- [ ] **Step 1: 创建 utils/config.js 前端配置**

```js
const BASE_URL = 'http://localhost:3000';
const WS_URL = 'ws://localhost:3000/ws';
const USE_MOCK = true;
const REFRESH_INTERVAL = 3000;
export default { BASE_URL, WS_URL, USE_MOCK, REFRESH_INTERVAL };
```

- [ ] **Step 2: 创建 utils/store.js 全局状态管理**

创建包含以下功能的数据服务：
1. 响应式状态：deviceData, history, devices, user, connected
2. WebSocket 连接管理（连接/断线重连）
3. 模拟数据生成器（前端 fallback）
4. API 请求封装
5. 数据更新和历史记录

导出 `useStore()` 函数，返回状态和方法。

- [ ] **Step 3: 验证前端配置**

检查 import 语法正确，无语法错误。

---

### Task 3: 首页 index.vue 数据绑定

**Files:**
- Modify: `pages/index/index.vue`

- [ ] **Step 1: 完善首页 index.vue**

实现以下功能：
1. 导入 useStore，连接 WebSocket
2. 响应式显示心率、体温、状态、位置四项数据
3. 心率/体温异常值高亮（正常/偏高/偏低）
4. 设备在线状态显示
5. 心率和体温的数据卡片（含正常范围参考）
6. 设备信息卡片（名称、在线状态、最后更新时间）

数据每秒从 store 读取并更新到页面。

---

### Task 4: 数据页 data.vue 数据绑定

**Files:**
- Modify: `pages/data/data.vue`

- [ ] **Step 1: 完善数据页 data.vue**

实现以下功能：
1. 日期选择栏（7天，点击切换高亮）
2. 数据总览区（心率、体温、状态实时数值）
3. 心率趋势迷你图（最近8条数据柱状图）
4. 详细数据卡片（当前值 + 平均值）
5. 异常值颜色标注

---

### Task 5: 设备页 device.vue 数据绑定

**Files:**
- Modify: `pages/device/device.vue`

- [ ] **Step 1: 完善设备页 device.vue**

实现以下功能：
1. 多设备分段切换（设备一/设备二/更多设备）
2. 设备一详情：在线状态、心率/体温实时数据、电量条、紧急呼叫按钮
3. 设备二详情：离线状态显示
4. 更多设备列表：所有设备名称、在线状态、电量

---

### Task 6: 详情页 detail.vue 数据绑定

**Files:**
- Modify: `pages/detail/detail.vue`

- [ ] **Step 1: 完善详情页 detail.vue**

实现以下功能：
1. 大数字展示当前值和平均值
2. 切换心率/体温指标
3. 最近数据列表（含时间戳）
4. 趋势图（柱状图，最近10条数据）
5. 时间范围切换按钮（一天/一周/一月）
6. 正常范围参考显示

---

### Task 7: 用户页 user.vue 数据绑定

**Files:**
- Modify: `pages/user/user.vue`

- [ ] **Step 1: 完善用户页 user.vue**

实现以下功能：
1. 用户头像和昵称显示
2. 性别、守护人、设备数信息卡片
3. 绑定设备列表（名称 + 在线状态）
4. 添加设备/删除设备按钮

---

### Task 8: App.vue 入口初始化

**Files:**
- Modify: `App.vue`

- [ ] **Step 1: 更新 App.vue**

在 onLaunch 中初始化 WebSocket 连接，设置全局背景色。

---

### Task 9: 项目文档

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 更新 README.md**

包含：项目结构、快速启动、数据流图、配置说明、需要用户提供的信息列表、API 接口文档、技术栈说明。

---

## 验证清单

- [x] 后端启动正常：`cd server && npm start`，看到启动日志
- [x] 后端 API 可访问：`curl http://localhost:3000/api/data` 返回 JSON
- [x] 模拟数据正常生成：控制台每3秒输出一次数据
- [x] 前端页面无语法错误
- [x] 各页面数据正常显示和更新
- [x] README 文档完整
