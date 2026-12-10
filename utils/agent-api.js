/**
 * 小花 AI 助手接口层
 *
 * 服务地址来自 utils/config.js 的 AGENT_BASE_URL，对应 Agent/server.py。
 * 对话走 SSE 流式接口，服务按 CTO 决策链逐步推送 step 事件。
 * H5 用 fetch 读流，小程序与 App 用 uni.request 分块，其余环境回退到同步播放步骤。
 */

import config from './config.js';

const SESSION_KEY = 'xiaohua_agent_session_id';
const USER_KEY = 'xiaohua_agent_user_id';

function getSessionId() {
  let id = uni.getStorageSync(SESSION_KEY);
  if (!id) {
    id = 'sess_' + Date.now();
    uni.setStorageSync(SESSION_KEY, id);
  }
  return id;
}

function getUserId() {
  let id = uni.getStorageSync(USER_KEY);
  if (!id) {
    id = 'user_' + Date.now();
    uni.setStorageSync(USER_KEY, id);
  }
  return id;
}

function buildDeviceContext(deviceData) {
  if (!deviceData) return null;
  return {
    deviceName: deviceData.deviceName,
    deviceId: config.ONENET_DEVICE,
    heartRate: deviceData.heartRate,
    bloodOxygen: deviceData.bloodOxygen,
    temperature: deviceData.temperature,
    status: deviceData.status,
    online: deviceData.online,
    battery: deviceData.battery,
    timestamp: deviceData.timestamp,
  };
}

function request(url, options = {}) {
  const { method = 'GET', data = null } = options;
  const isPost = method === 'POST';
  return new Promise((resolve, reject) => {
    uni.request({
      url: config.AGENT_BASE_URL + url,
      method,
      timeout: 90000,
      header: isPost ? { 'Content-Type': 'application/json' } : {},
      data: isPost ? JSON.stringify(data) : data,
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
        } else {
          const detail = res.data && (res.data.detail || res.data.message);
          reject(new Error(detail || '小花服务请求失败'));
        }
      },
      fail: () => reject(new Error('无法连接小花服务，请启动 Agent/server.py 并确认 8001 端口')),
    });
  });
}

function basePayload(message, deviceData, extra = {}) {
  return {
    message: message || '',
    session_id: getSessionId(),
    user_id: getUserId(),
    device_context: buildDeviceContext(deviceData),
    intent: 'chat',
    ...extra,
  };
}

/** 同步对话，返回回答与完整步骤数组 */
export async function chat(message, deviceData = null, extra = {}) {
  const body = await request(config.AGENT_API.CHAT, { method: 'POST', data: basePayload(message, deviceData, extra) });
  return { answer: body.answer, steps: body.steps || [], sources: body.sources || [], mode: body.mode };
}

/* ---------------- SSE 解析 ---------------- */

function parseSSEBlock(block, handlers) {
  const lines = block.split('\n');
  let event = 'message';
  const dataLines = [];
  lines.forEach((raw) => {
    const line = raw.replace(/\r$/, '');
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
  });
  if (!dataLines.length) return;
  let payload;
  try {
    payload = JSON.parse(dataLines.join('\n'));
  } catch (e) {
    return;
  }
  if (event === 'step' && handlers.onStep) handlers.onStep(payload);
  else if (event === 'answer' && handlers.onAnswer) handlers.onAnswer(payload);
  else if (event === 'done' && handlers.onDone) handlers.onDone(payload);
}

function createSSEParser(handlers) {
  let buffer = '';
  return function feed(text) {
    buffer += text;
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() || '';
    blocks.forEach((block) => parseSSEBlock(block, handlers));
  };
}

function createUtf8Decoder() {
  let pending = [];
  return function decode(arrayBuffer) {
    const incoming = Array.from(new Uint8Array(arrayBuffer));
    const bytes = pending.concat(incoming);
    let i = 0;
    while (i < bytes.length) {
      const b = bytes[i];
      const need = b < 0x80 ? 1 : b >= 0xc0 && b < 0xe0 ? 2 : b >= 0xe0 && b < 0xf0 ? 3 : b >= 0xf0 ? 4 : 1;
      if (i + need > bytes.length) break;
      i += need;
    }
    pending = bytes.slice(i);
    const complete = bytes.slice(0, i);
    if (typeof TextDecoder !== 'undefined') {
      return new TextDecoder('utf-8').decode(new Uint8Array(complete));
    }
    let out = '';
    let p = 0;
    while (p < complete.length) {
      const b = complete[p];
      if (b < 0x80) { out += String.fromCharCode(b); p += 1; }
      else if (b >= 0xc0 && b < 0xe0) { out += String.fromCharCode(((b & 0x1f) << 6) | (complete[p + 1] & 0x3f)); p += 2; }
      else if (b >= 0xe0 && b < 0xf0) { out += String.fromCharCode(((b & 0x0f) << 12) | ((complete[p + 1] & 0x3f) << 6) | (complete[p + 2] & 0x3f)); p += 3; }
      else { out += String.fromCharCode(b); p += 1; }
    }
    return out;
  };
}

function canUseFetchStream() {
  return typeof window !== 'undefined'
    && typeof window.fetch === 'function'
    && typeof ReadableStream !== 'undefined';
}

function emptyTask() {
  return { abort() {} };
}

/** H5：fetch 读 ReadableStream */
function fetchStream(body, handlers) {
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  let stopped = false;
  const feed = createSSEParser(handlers);
  const url = config.AGENT_BASE_URL + config.AGENT_API.STREAM;
  const options = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
  if (controller) options.signal = controller.signal;
  window.fetch(url, options).then(async (response) => {
    if (!response.ok) throw new Error('流式接口返回状态码 ' + response.status);
    if (!response.body || !response.body.getReader) {
      const text = await response.text();
      feed(text);
      if (handlers.onDone) handlers.onDone({ code: 0 });
      return;
    }
    const reader = response.body.getReader();
    const decoder = createUtf8Decoder();
    while (!stopped) {
      const result = await reader.read();
      if (result.done) break;
      feed(decoder(result.value));
    }
    if (!stopped && handlers.onDone) handlers.onDone({ code: 0 });
  }).catch((err) => {
    if (!stopped && handlers.onError) handlers.onError(err);
  });
  return {
    abort() {
      stopped = true;
      if (controller) controller.abort();
    },
  };
}

/** 小程序与 App：uni.request 分块接收 */
function chunkedStream(body, handlers) {
  let stopped = false;
  let cancelled = false;
  const feed = createSSEParser(handlers);
  const decoder = createUtf8Decoder();
  const task = uni.request({
    url: config.AGENT_BASE_URL + config.AGENT_API.STREAM,
    method: 'POST',
    timeout: 90000,
    header: { 'Content-Type': 'application/json' },
    data: JSON.stringify(body),
    enableChunked: true,
    success: (res) => {
      if (cancelled || stopped) return;
      if (res && res.data && typeof res.data === 'string') feed(res.data);
      if (handlers.onDone) handlers.onDone({ code: 0 });
    },
    fail: () => {
      if (!cancelled && !stopped && handlers.onError) handlers.onError(new Error('流式连接失败'));
    },
  });
  if (task && typeof task.onChunkReceived === 'function') {
    task.onChunkReceived((res) => {
      if (cancelled || stopped || !res || !res.data) return;
      feed(decoder(res.data));
    });
    return {
      abort() {
        stopped = true;
        if (task.abort) task.abort();
      },
    };
  }
  cancelled = true;
  if (task && task.abort) task.abort();
  return fallbackStream(body, handlers);
}

/** 兜底：同步取回步骤后逐条播放，界面仍逐步显示思考过程 */
function fallbackStream(body, handlers) {
  let stopped = false;
  const timers = [];
  let delay = 0;
  const step = (fn) => {
    if (stopped) return;
    timers.push(setTimeout(() => { if (!stopped) fn(); }, delay));
    delay += 220;
  };
  request(config.AGENT_API.CHAT, { method: 'POST', data: body }).then((res) => {
    (res.steps || []).forEach((item) => step(() => { if (handlers.onStep) handlers.onStep(item); }));
    step(() => {
      if (handlers.onAnswer) {
        handlers.onAnswer({ answer: res.answer, steps: res.steps || [], sources: res.sources || [], mode: res.mode });
      }
    });
    step(() => { if (handlers.onDone) handlers.onDone({ code: 0 }); });
  }).catch((err) => {
    if (!stopped && handlers.onError) handlers.onError(err);
  });
  return {
    abort() {
      stopped = true;
      timers.forEach((timer) => clearTimeout(timer));
    },
  };
}

/**
 * 流式对话。handlers 支持 onStep / onAnswer / onDone / onError。
 * 返回对象带 abort 方法，切换会话或关闭面板时调用。
 */
export function chatStream(message, deviceData = null, handlers = {}, extra = {}) {
  const body = basePayload(message, deviceData, extra);
  const pace = createStepPacer(handlers);
  let raw;
  if (canUseFetchStream()) raw = fetchStream(body, pace.handlers);
  else if (typeof uni !== 'undefined' && typeof uni.request === 'function') raw = chunkedStream(body, pace.handlers);
  else raw = fallbackStream(body, pace.handlers);
  pace.attach(raw);
  return pace.task;
}

/**
 * 步骤节奏控制器。服务端 SSE 连续推送步骤，这里把步骤排队按固定间隔逐条放出，
 * 并把结论延后到所有步骤播完之后再交给界面，呈现「先思考、后结论」的过程。
 * 底层流拿到的是 pace.handlers，业务 handlers 只在队列清空后才被真正调用。
 */
function createStepPacer(handlers) {
  const timers = [];
  let stopped = false;
  let raw = null;
  const queue = [];
  let pendingAnswer = null;
  let pumping = false;
  let sourceDone = false;
  const interval = 220;

  const flush = () => {
    if (pumping || stopped) return;
    pumping = true;
    const tick = () => {
      if (stopped) { pumping = false; return; }
      if (queue.length) {
        const step = queue.shift();
        if (handlers.onStep) handlers.onStep(step);
        timers.push(setTimeout(tick, interval));
        return;
      }
      pumping = false;
      if (pendingAnswer) {
        const answer = pendingAnswer;
        pendingAnswer = null;
        if (handlers.onAnswer) handlers.onAnswer(answer);
      }
      if (sourceDone && handlers.onDone) handlers.onDone({ code: 0 });
    };
    tick();
  };

  const paceHandlers = {
    onStep(step) { if (!stopped) { queue.push(step); flush(); } },
    onAnswer(data) { if (stopped) return; pendingAnswer = data; if (!pumping && !queue.length) flush(); },
    onDone(data) {
      if (stopped) return;
      sourceDone = true;
      if (!pumping && !queue.length && !pendingAnswer && handlers.onDone) handlers.onDone(data);
    },
    onError(err) { if (!stopped && handlers.onError) handlers.onError(err); },
  };

  const task = {
    abort() {
      stopped = true;
      timers.forEach((timer) => clearTimeout(timer));
      if (raw && raw.abort) raw.abort();
    },
    wait() {
      return new Promise((resolve) => {
        const check = () => {
          if (stopped || (sourceDone && !pumping && !queue.length && !pendingAnswer)) resolve();
          else timers.push(setTimeout(check, 60));
        };
        check();
      });
    },
  };

  return {
    handlers: paceHandlers,
    task,
    attach(stream) { raw = stream; },
  };
}

/** 播放同步接口返回的步骤，用于方言、拍照、每日推荐 */
export function playSteps(steps, onStep, interval = 220) {
  const timers = [];
  (steps || []).forEach((item, idx) => {
    timers.push(setTimeout(() => onStep(item), idx * interval));
  });
  return {
    wait: () => new Promise((resolve) => timers.push(setTimeout(resolve, (steps || []).length * interval))),
    abort: () => timers.forEach((timer) => clearTimeout(timer)),
  };
}

function formRequest(urlPath, params) {
  const body = Object.keys(params)
    .map((key) => encodeURIComponent(key) + '=' + encodeURIComponent(params[key] == null ? '' : params[key]))
    .join('&');
  return new Promise((resolve, reject) => {
    uni.request({
      url: config.AGENT_BASE_URL + urlPath,
      method: 'POST',
      timeout: 90000,
      header: { 'Content-Type': 'application/x-www-form-urlencoded' },
      data: body,
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(typeof res.data === 'string' ? JSON.parse(res.data) : res.data);
        } else {
          const detail = res.data && (res.data.detail || res.data.message);
          reject(new Error(detail || '请求处理失败'));
        }
      },
      fail: () => reject(new Error('请求失败，请确认 Agent 服务已启动')),
    });
  });
}

const AUDIO_EXT = {
  'audio/webm': 'voice.webm',
  'audio/mp4': 'voice.m4a',
  'audio/mpeg': 'voice.mp3',
  'audio/ogg': 'voice.ogg',
  'audio/wav': 'voice.wav',
  'audio/x-wav': 'voice.wav',
  'audio/flac': 'voice.flac',
};

function uploadBlob(urlPath, blobUrl, formData, fileName) {
  return fetch(blobUrl)
    .then((res) => res.blob())
    .then((blob) => {
      const form = new FormData();
      Object.keys(formData).forEach((key) => form.append(key, formData[key] == null ? '' : formData[key]));
      const isAudio = blob.type && blob.type.indexOf('audio') === 0;
      // 服务端按真实容器格式解码，扩展名必须与实际 MIME 一致
      const name = fileName || (isAudio ? (AUDIO_EXT[blob.type] || 'voice.webm') : 'capture.jpg');
      form.append('file', blob, name);
      return fetch(config.AGENT_BASE_URL + urlPath, { method: 'POST', body: form });
    })
    .then((res) => {
      if (!res.ok) throw new Error('上传处理失败');
      return res.json();
    });
}

function upload(path, urlPath, formData, fileName) {
  if (!path) return formRequest(urlPath, formData);
  // H5 下选图与录音返回 blob 地址，转成 FormData 上传才能带上文件内容。
  if (path.indexOf('blob:') === 0 && typeof fetch === 'function' && typeof FormData !== 'undefined') {
    return uploadBlob(urlPath, path, formData, fileName);
  }
  return new Promise((resolve, reject) => {
    uni.uploadFile({
      url: config.AGENT_BASE_URL + urlPath,
      filePath: path,
      name: 'file',
      formData,
      timeout: 90000,
      success: (res) => {
        try {
          const data = typeof res.data === 'string' ? JSON.parse(res.data) : res.data;
          if (data && data.code === 0) resolve(data);
          else reject(new Error((data && (data.detail || data.message)) || '上传处理失败'));
        } catch (e) {
          reject(new Error('响应解析失败'));
        }
      },
      fail: () => reject(new Error('上传失败，请确认 Agent 服务已启动')),
    });
  });
}

/** 方言识别。有录音走录音，无录音时用 hintText 文本做离线验收 */
export function chatWithVoice(filePath = '', deviceData = null, hintText = '', dialectHint = '', mimeType = '') {
  const fileName = mimeType ? (AUDIO_EXT[mimeType] || 'voice.webm') : '';
  return upload(filePath || '', config.AGENT_API.VOICE, {
    session_id: getSessionId(),
    user_id: getUserId(),
    device_context: buildDeviceContext(deviceData) ? JSON.stringify(buildDeviceContext(deviceData)) : '',
    hint_text: hintText || '',
    dialect_hint: dialectHint || '',
  }, fileName);
}

/** 准确率校验：拿识别结果和标准答案逐字比对 */
export function evalDialect(reference, hypothesis) {
  return formRequest(config.AGENT_API.DIALECT_EVAL, {
    reference: reference || '',
    hypothesis: hypothesis || '',
  });
}

/** 批量校验：一条录音对多句标准答案，逐句给准确率 */
export function evalDialectBatch(filePath, references, dialectHint = '') {
  return upload(filePath || '', config.AGENT_API.DIALECT_BATCH, {
    references: references || '',
    dialect_hint: dialectHint || '',
  });
}

/** 拍照识物。hintText 用于无密钥环境或识别失败时指定物品名 */
export function recognizeImage(filePath = '', deviceData = null, hintText = '') {
  return upload(filePath || '', config.AGENT_API.VISION, {
    session_id: getSessionId(),
    user_id: getUserId(),
    device_context: buildDeviceContext(deviceData) ? JSON.stringify(buildDeviceContext(deviceData)) : '',
    hint_text: hintText || '',
  });
}

/** 每日养生推荐 */
export function dailyTip(deviceData = null) {
  const d = buildDeviceContext(deviceData) || {};
  const query = [
    'user_id=' + encodeURIComponent(getUserId()),
    'session_id=' + encodeURIComponent(getSessionId()),
  ];
  if (d.heartRate) query.push('heart_rate=' + encodeURIComponent(d.heartRate));
  if (d.bloodOxygen) query.push('blood_oxygen=' + encodeURIComponent(d.bloodOxygen));
  if (typeof d.online === 'boolean') query.push('online=' + d.online);
  return request(config.AGENT_API.DAILY + '?' + query.join('&'));
}

export function checkHealth() {
  return request(config.AGENT_API.HEALTH);
}

export function mcpTools() {
  return request(config.AGENT_API.MCP_TOOLS);
}

export function knowledge() {
  return request(config.AGENT_API.KNOWLEDGE);
}

export default {
  chat,
  chatStream,
  playSteps,
  chatWithVoice,
  evalDialect,
  evalDialectBatch,
  recognizeImage,
  dailyTip,
  checkHealth,
  mcpTools,
  knowledge,
  getSessionId,
  getUserId,
};
