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

## AI 助手

应用内六个页面都叠了一个悬浮 AI 入口，点开后是「小花」助手面板。面板只有一条对话流，底部一条输入栏同时承载文字提问、语音识别和拍照上传，界面不设模式切换。

输入框里写普通话句子走对话链路，写方言句子会自动走方言识别链路。点麦克风说话，录音结束后识别结果作为一条消息进入对话。点相机拍照或从相册选图，图片与物品识别结果同样进入对话。输入栏上方的今日推荐条点击后把当天推荐发成一条消息。每条助手消息自带思考过程折叠区，服务按 CTO 六阶段决策链逐条推送目标澄清、约束盘点、路径设计、执行取证、交叉校验、结论交付，用户可展开任意一条回答查看依据。

后端代码与提示词治理层放在 `Agent/` 目录，端口 8001。

```
Agent/
├── .env                 密钥与运行参数，已排除入库
├── prompts/             规则边界、CTO 思维链、四条业务链路、验收标准
├── knowledge/           方言词库、物品养生库、每日养生知识，均为 JSONL
├── rag.py               BM25 检索
├── tools.py             工具注册表
├── mcp_client.py        外部 MCP 客户端
├── cto_chain.py         六阶段决策链
├── server.py            FastAPI 入口
├── selfcheck.py         验收自检
└── README.md            启动与配置说明
```

启动顺序：先在 `Agent/` 下执行 `python server.py`，再启动前端。`utils/config.js` 里的 `AGENT_PORT` 取 8001。H5 下 Agent 地址按浏览器当前访问的主机名自动拼接，换网络不用改配置，小程序端回退到 `SERVER_HOST`。密钥写在 `Agent/.env` 的 `DASHSCOPE_API_KEY`，源码里不出现密钥。密钥留空时服务进入离线验收模式，RAG、工具、思维链与四条业务链路仍可运行。

外部 MCP 在 `.env` 里配 `MCP_SERVER_URL` 或 `MCP_SERVER_COMMAND`。未配置时方言与拍照链路在 S4 阶段记录降级步骤，主链路改走本地知识库。详细规则边界、接口表和验收编号见 `Agent/README.md` 与 `Agent/prompts/90_验收标准.md`。

执行 `python Agent/selfcheck.py` 可逐条检查验收标准，脚本不依赖 FastAPI，也不需要启动服务。

`ai-server/` 是早期版本，端口 8000，只做 ReAct 对话与语音转写，保留作对照，前端已不再指向它。

## 技术栈

- **前端**: uni-app (Vue 3)
- **后端**: Node.js + Express
- **AI 服务**: Python + FastAPI + BM25 知识库 + 外部 MCP
- **通信**: MQTT + WebSocket + SSE
- **样式**: SCSS
