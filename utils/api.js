/**
 * 小程序 / 前端 HTTP API
 * 后端地址：config.BASE_URL（局域网 http://172.20.10.5:3000）
 * OneNET 设备：Uv9oz0ubQZ / hearttest
 */
import config from './config.js';

function request(url, options = {}) {
  const { method = 'GET', data } = options;
  return new Promise((resolve, reject) => {
    uni.request({
      url: config.BASE_URL + url,
      method,
      data,
      success: (res) => {
        if (res.data && res.data.code === 0) {
          resolve(res.data.data);
        } else {
          reject(new Error(res.data?.msg || res.data?.message || '请求失败'));
        }
      },
      fail: (err) => {
        console.error('[API]', config.BASE_URL + url, err);
        reject(err);
      },
    });
  });
}

/** 最新心率/血氧（OneNET 云端 hearttest） */
export function getLatestData() {
  return request(config.API.DATA);
}

/** 历史数据 */
export function getHistory() {
  return request(config.API.DATA_HISTORY);
}

/** 当前设备详情 */
export function getDevice() {
  return request(config.API.DEVICE);
}

/** 设备列表 */
export function getDevices() {
  return request(config.API.DEVICES);
}

/** OneNET 设备信息（产品 ID、设备 ID） */
export function getOnenetDevice() {
  return request(config.API.ONENET_DEVICE);
}

/** 服务健康检查 */
export function getHealth() {
  return request(config.API.HEALTH);
}

/** 用户信息 */
export function getUser() {
  return request(config.API.USER);
}

/**
 * 模拟云端 MQTT 上报（OneNET 物模型格式）
 * {"id":"123456","params":{"heartrate":{"value":70},"bloodoxygen":{"value":90}}}
 */
export function postWeartData(heartrate, bloodoxygen) {
  return request(config.API.WEART_DATA, {
    method: 'POST',
    data: {
      id: '123456',
      params: {
        heartrate: { value: heartrate },
        bloodoxygen: { value: bloodoxygen },
      },
    },
  });
}

/** LED 开关（需 OneNET 物模型有 LED 属性） */
export function setLed(on) {
  return request(config.API.WEART_LED, {
    method: 'POST',
    data: { on },
  });
}

export default {
  getLatestData,
  getHistory,
  getDevice,
  getDevices,
  getOnenetDevice,
  getHealth,
  getUser,
  postWeartData,
  setLed,
};
