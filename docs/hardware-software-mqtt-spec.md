# 硬件-软件 MQTT 对接需求清单

**项目名称：** 福禄寿智能健康监测系统
**文档版本：** v1.0
**日期：** 2026-05-30
**对接人：** 软件端

---

## 一、MQTT 连接信息

请硬件端使用以下信息连接 MQTT Broker：

| 配置项 | 值 |
|--------|-----|
| Broker 地址 | `mqtt://dc0ca15c.ala.cn-shenzhen.emqxsl.cn:8883` |
| 端口 | `1883`（TCP） / `8883`（TLS） |
| 用户名 | `Jenson` |
| 密码 | `0615` |
| Client ID | 设备唯一 ID（见第三节） |

> ⚠️ 请确认：硬件的 MQTT 客户端是否支持 TLS？
> - 支持 → 使用 `8883` 端口，地址前缀 `mqtts://`
> - 不支持 → 使用 `1883` 端口，地址前缀 `mqtt://`

---

## 二、Topic 命名规范

| 用途 | Topic 格式 | 示例 |
|------|-----------|------|
| 设备上报数据 | `device/{设备ID}/data` | `device/FLS-BRACELET-001/data` |
| 设备状态上报 | `device/{设备ID}/status` | `device/FLS-BRACELET-001/status` |
| 服务器下发指令（预留） | `device/{设备ID}/cmd` | `device/FLS-BRACELET-001/cmd` |

> 请硬件同学确认 Topic 格式是否可行，或提供你们已定的 Topic。

---

## 三、设备唯一标识（Device ID）

| 要求 | 说明 |
|------|------|
| 格式 | 字符串 |
| 长度 | 建议 8–32 位 |
| 命名建议 | `FLS-设备类型-序号` |
| 示例 | `FLS-BRACELET-001`、`FLS-BRACELET-002` |
| 约束 | 每台设备唯一，烧录后不可更改 |

---

## 四、数据上报格式

### 4.1 心率数据

**Topic：** `device/{设备ID}/data`

```json
{
  "deviceId": "FLS-BRACELET-001",
  "type": "heartRate",
  "value": 75,
  "unit": "BPM",
  "timestamp": 1717034400000
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `deviceId` | string | ✅ | 设备唯一标识 |
| `type` | string | ✅ | 数据类型，固定填 `heartRate` |
| `value` | number | ✅ | 心率值（整数，单位 BPM） |
| `unit` | string | ✅ | 单位，固定填 `BPM` |
| `timestamp` | number | ✅ | 采集时间的 Unix 时间戳（毫秒） |

### 4.2 体温数据

**Topic：** `device/{设备ID}/data`

```json
{
  "deviceId": "FLS-BRACELET-001",
  "type": "temperature",
  "value": 36.5,
  "unit": "°C",
  "timestamp": 1717034400000
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `deviceId` | string | ✅ | 设备唯一标识 |
| `type` | string | ✅ | 数据类型，固定填 `temperature` |
| `value` | number | ✅ | 体温值（保留一位小数） |
| `unit` | string | ✅ | 单位，固定填 `°C` |
| `timestamp` | number | ✅ | 采集时间的 Unix 时间戳（毫秒） |

### 4.3 电量数据

**Topic：** `device/{设备ID}/data`

```json
{
  "deviceId": "FLS-BRACELET-001",
  "type": "battery",
  "value": 82,
  "unit": "%",
  "timestamp": 1717034400000
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `deviceId` | string | ✅ | 设备唯一标识 |
| `type` | string | ✅ | 数据类型，固定填 `battery` |
| `value` | number | ✅ | 电量百分比（0–100 整数） |
| `unit` | string | ✅ | 单位，固定填 `%` |
| `timestamp` | number | ✅ | 采集时间的 Unix 时间戳（毫秒） |

### 4.4 设备状态

**Topic：** `device/{设备ID}/status`

```json
{
  "deviceId": "FLS-BRACELET-001",
  "status": "online",
  "timestamp": 1717034400000
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `deviceId` | string | ✅ | 设备唯一标识 |
| `status` | string | ✅ | `online` 或 `offline` |
| `timestamp` | number | ✅ | 上报时间的 Unix 时间戳（毫秒） |

---

## 五、MQTT 连接参数

| 参数 | 值 | 说明 |
|------|-----|------|
| Keep Alive | `60` 秒 | 心跳间隔 |
| Clean Session | `true` | 每次连接建立新会话 |
| QoS | `1` | 至少送达一次 |
| Retain | `false` | 不保留最后一条消息 |

### 5.1 遗嘱消息（Last Will）

设备异常断开时，Broker 自动发布的消息：

| 配置项 | 值 |
|--------|-----|
| Will Topic | `device/{设备ID}/status` |
| Will Payload | `{"deviceId":"{设备ID}","status":"offline","timestamp":0}` |
| Will QoS | `1` |
| Will Retain | `false` |

> 遗嘱消息的作用：硬件突然断电 / 断网时，Broker 自动发布离线状态，软件端能立即感知设备离线。

---

## 六、数据发送频率

| 数据类型 | 建议频率 | 最快频率 | 说明 |
|---------|---------|---------|------|
| 心率 | 每 3 秒 1 次 | 每 1 秒 1 次 | 太快增加 Broker 负载 |
| 体温 | 每 10 秒 1 次 | 每 3 秒 1 次 | 体温变化慢 |
| 电量 | 每 60 秒 1 次 | 每 30 秒 1 次 | 电量变化很慢 |
| 设备状态 | 仅上线/离线时 | — | 不需要定时发送 |

---

## 七、硬件同学回复确认清单

请逐一回复以下问题：

- [ ] 1. MQTT 连接信息已收到，能否正常连接？　　是 / 否
- [ ] 2. 是否支持 TLS 加密连接？　　　　　　　　是（用 8883）/ 否（用 1883）
- [ ] 3. Topic 命名格式是否可行？　　　　　　　　是 / 否（请提供你们的格式）
- [ ] 4. 数据 JSON 格式是否可行？　　　　　　　　是 / 否（请提供你们的实际格式）
- [ ] 5. Device ID 格式是否可行？　　　　　　　　是 / 否（请提供你们的格式）
- [ ] 6. 数据发送频率是否满足要求？　　　　　　　是 / 否（请说明实际频率）
- [ ] 7. 是否支持遗嘱消息（LWT）？　　　　　　　是 / 否
- [ ] 8. 硬件芯片型号：`____________________`
- [ ] 9. MQTT 客户端库：`____________________`
- [ ] 10. 预计硬件上电测试时间：`______________`

---

## 八、联调步骤

| 步骤 | 负责人 | 具体操作 |
|------|--------|---------|
| 1 | 硬件同学 | 用 MQTT 客户端工具（如 [MQTTX](https://mqttx.app/)）手动连接 Broker，确认能连上 |
| 2 | 硬件同学 | 手动发布一条测试 JSON 到 `device/test/data`，确认 Broker 能收到 |
| 3 | 软件端 | 确认后端日志中显示收到数据 |
| 4 | 硬件同学 | 烧录到硬件，硬件上电，自动连接并发送数据 |
| 5 | 软件端 | 确认前端页面显示真实数据 |
| 6 | 双方 | 联调测试，对比硬件端和软件端数据是否一致 |

---

## 九、常见问题

### Q: 硬件发送的数据格式和上述不一致怎么办？

请硬件同学提供你们实际的 JSON 格式，软件端后端会做字段映射转换。

### Q: 硬件不支持 JSON 格式，只能发纯数字怎么办？

请告知你们的数据格式（如 `75,36.5,82`），软件端后端会做解析。

### Q: 多台设备如何区分？

每台设备使用不同的 Device ID，软件端通过 Device ID 区分数据来源。

### Q: 硬件 MQTT 连接经常断开怎么办？

检查以下参数：
- Keep Alive 是否设置为 `60` 秒
- 网络是否稳定
- Broker 连接数是否超限（免费版有限制）
