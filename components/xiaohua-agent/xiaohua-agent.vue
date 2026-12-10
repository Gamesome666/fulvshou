<script setup>
import { ref, computed, reactive, nextTick, watch, onMounted, onUnmounted } from 'vue';
import { useStore } from '@/utils/store.js';
import agentApi from '@/utils/agent-api.js';

const store = useStore();

// 输入栏里的方言特征字。命中后同一条输入自动走方言识别链路，不需要切换界面。
const DIALECT_RE = /(唔|咗|啲|嘅|瞓|翳|脑壳|耙软|困未去|勿适意|冇得|头好赤|周身骨痛|心突突|脑瓜子|浑身没劲儿|吃不得|睡不戳|食无滋味|头壳疼|夜里向|饭吃勿落|睡目|食茶|脑壳晕|涯头昏|涯睡目)/;

const panelOpen = ref(false);
const inputText = ref('');
const messages = ref([
  {
    role: 'assistant',
    content: '您好，我是小花。哪里不舒服，直接点下面话筒说给我听就行，说话比打字方便。也可以打字，或者拍张照片让我看看。',
    steps: [],
    sources: [],
    expanded: false,
    pending: false,
  },
]);
const busy = ref(false);
const scrollTop = ref(0);
const serviceOnline = ref(false);
const modelReady = ref(false);
const mcpLabel = ref('未检测');

const dialectHint = ref('粤语');
const recording = ref(false);
const audioLevel = ref(0);     // 0~100 实时音量，驱动录音波形条
const audioSeconds = ref(0);   // 已录音秒数

/* ---------- 语音播报 TTS ---------- */
const ttsSupported = ref(false); // 当前环境是否支持语音播报
const ttsEnabled = ref(true);    // 自动播报开关（收到回答后自动读）
const speakingKey = ref('');     // 正在播报的消息 key，用于按钮高亮/停止
let ttsUtter = null;             // 当前 Utterance 实例
let ttsTimer = null;             // 兜底重置定时器
let greetedVoice = false;        // 是否已语音过开场引导
const voiceError = ref('');    // 录音过程中的错误说明
const micDiag = ref('');        // 麦克风环境诊断说明
const evalTargets = reactive({});  // 每条语音消息的校验状态：{ [key]: { ref, result, loading, error } }
const cameraOpen = ref(false);
const cameraFacing = ref('environment');
const cameraError = ref('');
const cameraLoading = ref(false);

const deviceData = computed(() => store.state.deviceData);
const deviceHint = computed(() => {
  const d = deviceData.value;
  if (!d || !d.heartRate) return '等待设备数据';
  return `心率 ${d.heartRate} · 血氧 ${d.bloodOxygen || '--'}% · ${d.online ? '在线' : '离线'}`;
});

/*
 * 录音相关状态。
 * H5 端的 uni.getRecorderManager 不可用（运行期报 method not supported 并返回 undefined），
 * 因此浏览器环境改用原生 MediaRecorder 采集麦克风，边录边显示电平，停止后转 Blob 上传；
 * 小程序与 App 仍走 uni 的录音管理器。
 */
let recorder = null;          // 小程序 / App 录音管理器
let mediaRecorder = null;     // H5 原生录音器
let mediaStream = null;       // H5 麦克风流
let audioContext = null;      // H5 音频上下文，用于电平检测
let audioAnalyser = null;
let audioChunks = [];
let audioLevelTimer = null;   // 电平轮询定时器
let recordTimer = null;       // 录音秒数计时器
let recordTimer2 = null;      // 最长录音保护
let recordStartAt = 0;
let activeTask = null;
let safetyTimer = null;
let requestSeq = 0;
let cameraStream = null;
let nativeVideo = null;
const videoContainer = ref(null);

function toast(title) {
  uni.showToast({ title, icon: 'none' });
}

function noop() {}

/* ---------- 语音播报：把 AI 回答念出来 ---------- */
/** 清洗文本，去掉标记/链接/多余符号，让朗读更自然 */
function cleanForSpeech(text) {
  return String(text || '')
    .replace(/https?:\/\/[^\s]+/g, '')
    .replace(/[*#_>`~]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

/** 检测播报能力：H5 用 speechSynthesis，小程序改用 TTS 插件或降级提示 */
function detectTts() {
  // #ifdef H5
  ttsSupported.value = typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
  // #endif
  // #ifndef H5
  ttsSupported.value = false;
  // #endif
}

/** 选一个中文语音，优先 zh-CN 女声 */
function pickVoice() {
  // #ifdef H5
  if (!('speechSynthesis' in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  const zh = voices.filter(v => /zh|chinese|mandarin|中文|普通话/i.test(v.lang + ' ' + v.name));
  const prefer = zh.find(v => /zh[-_]?CN|xiaoxiao|huihui|yaoyao|female|女/i.test(v.lang + ' ' + v.name));
  return prefer || zh[0] || null;
  // #endif
  // #ifndef H5
  return null;
  // #endif
}

/** 停止当前播报 */
function stopSpeak() {
  // #ifdef H5
  try { if ('speechSynthesis' in window) window.speechSynthesis.cancel(); } catch (e) {}
  // #endif
  if (ttsTimer) { clearTimeout(ttsTimer); ttsTimer = null; }
  speakingKey.value = '';
  ttsUtter = null;
}

/** 播报一段文字。key 用于标记当前哪条在播 */
function speak(text, key) {
  const pure = cleanForSpeech(text);
  if (!pure) return;
  if (!ttsSupported.value) {
    toast('当前环境不支持语音播报');
    return;
  }
  // 同一条再点一次 = 停止
  if (key && speakingKey.value === key) {
    stopSpeak();
    return;
  }
  stopSpeak();
  // #ifdef H5
  try {
    const u = new SpeechSynthesisUtterance(pure);
    u.lang = 'zh-CN';
    u.rate = 0.88; // 放慢语速，老人听得更清楚
    u.pitch = 1.0;
    u.volume = 1.0;
    const v = pickVoice();
    if (v) u.voice = v;
    // 用 onstart 点亮按钮，onend/onerror 复位；避免无语音引擎时按钮假亮
    let started = false;
    u.onstart = () => { started = true; speakingKey.value = key || 'auto'; };
    u.onend = () => { if (speakingKey.value === (key || 'auto')) speakingKey.value = ''; };
    u.onerror = () => { if (speakingKey.value === (key || 'auto')) speakingKey.value = ''; };
    ttsUtter = u;
    window.speechSynthesis.speak(u);
    // 极短延时后若没进入 onstart，说明当前浏览器无可用语音引擎（常见于无头/静音环境）
    setTimeout(() => {
      if (!started && speakingKey.value !== (key || 'auto')) {
        // 不点亮按钮，给出可感知提示（避免用户以为卡住）
        toast('当前环境无可用语音引擎');
      }
    }, 400);
    // 兜底：部分浏览器 onend 不触发，按文本长度估算最长时长后强制复位
    const estMs = Math.min(1500 + pure.length * 240, 120000);
    ttsTimer = setTimeout(() => {
      if (speakingKey.value === (key || 'auto')) {
        try { window.speechSynthesis.cancel(); } catch (e) {}
        speakingKey.value = '';
      }
      ttsTimer = null;
    }, estMs);
  } catch (e) {
    toast('语音播报失败');
    speakingKey.value = '';
  }
  // #endif
  // #ifndef H5
  // 小程序/App：无原生 speechSynthesis，提示用户
  toast('当前端暂不支持语音播报');
  // #endif
}

/** 点气泡上的播报按钮 */
function toggleSpeak(msg) {
  const key = msg.uid || ('idx-' + messages.value.indexOf(msg));
  const speakingThis = speakingKey.value === key && !!speakingKey.value;
  // 已在读这条：允许停下（即使总开关已关）
  if (speakingThis) { stopSpeak(); return; }
  // 总开关关着：不读，并提示如何开启
  if (!ttsEnabled.value) {
    toast('语音播报已关闭，点右上角「语音」开关可开启');
    return;
  }
  speak(msg.content, key);
}

/** 切换语音总开关：关时立即停下当前播报 */
function setTtsEnabled(on) {
  ttsEnabled.value = !!on;
  if (!on) {
    stopSpeak();
    toast('已关闭语音播报');
  } else {
    toast('已开启语音播报');
  }
}

function scrollToBottom() {
  nextTick(() => {
    // H5：scroll-view 渲染为 div，直接按真实内容高度定位到底部。
    // 受控的 scrollTop 累加会被内容高度增长和动画钳制，导致停在顶部，这里改为读真实高度。
    // #ifdef H5
    // uni-app 的 scroll-view 在 H5 下是 uni-scroll-view 包裹层，真正滚动的是内层 .uni-scroll-view
    const candidates = document.querySelectorAll('.msg-list .uni-scroll-view, .msg-list .uni-scroll-view-content');
    let el = null;
    candidates.forEach((node) => {
      if (node.scrollHeight > node.clientHeight && getComputedStyle(node).overflowY === 'auto') el = node;
    });
    if (el) {
      const toBottom = () => { el.scrollTop = el.scrollHeight - el.clientHeight; };
      toBottom();
      requestAnimationFrame(toBottom);
      setTimeout(toBottom, 120);
      return;
    }
    // #endif
    // 小程序/App：用足够大的受控值，由 scroll-view 自行钳制到底
    scrollTop.value += 50000;
  });
}

/* ---------- 对话流：每条消息自带推理过程 ---------- */
let messageSeq = 0;

function pushUser(content, extra = {}) {
  const msg = reactive({ role: 'user', content, steps: [], uid: 'm' + (messageSeq += 1), ...extra });
  messages.value.push(msg);
  scrollToBottom();
  return msg;
}

function beginTurn() {
  if (activeTask && activeTask.abort) activeTask.abort();
  activeTask = null;
  messages.value.forEach((msg) => {
    if (msg.pending && !msg.content) msg.content = '上一条请求已取消';
  });
  requestSeq += 1;
  busy.value = true;
  if (safetyTimer) clearTimeout(safetyTimer);
  safetyTimer = setTimeout(() => endTurn(), 95000);
  const pending = reactive({
    role: 'assistant',
    content: '',
    steps: [],
    sources: [],
    mode: '',
    pending: true,
    expanded: true,
  });
  messages.value.push(pending);
  scrollToBottom();
  return { seq: requestSeq, pending };
}

function isCurrent(seq) {
  return seq === requestSeq;
}

function appendStep(seq, pending, step) {
  if (!isCurrent(seq) || !step) return;
  pending.steps.push(step);
  scrollToBottom();
  // 思考区内部跟随最新步骤滚动，保证逐步推理过程持续可见
  nextTick(() => {
    // #ifdef H5
    const lists = document.querySelectorAll('.trace-list');
    if (lists.length) {
      const el = lists[lists.length - 1];
      el.scrollTop = el.scrollHeight - el.clientHeight;
    }
    // #endif
  });
}

function endTurn() {
  busy.value = false;
  if (safetyTimer) { clearTimeout(safetyTimer); safetyTimer = null; }
  messages.value.forEach((msg) => { if (msg.pending) msg.pending = false; });
}

function complete(seq, pending, answer, extra = {}) {
  if (!isCurrent(seq)) return;
  pending.content = answer || '本次没有生成回答';
  Object.assign(pending, extra);
  endTurn();
  scrollToBottom();
  // 自动播报：开了开关且非空回答时，念出结论
  if (ttsEnabled.value && pending.content && pending.content !== '本次没有生成回答') {
    speak(pending.content, pending.uid || ('idx-' + messages.value.indexOf(pending)));
  }
}

function fail(seq, pending, prefix, err, opts) {
  if (!isCurrent(seq)) return;
  const soft = opts && opts.soft;
  pending.content = soft ? prefix : `${prefix}${err && err.message ? err.message : '请稍后重试'}`;
  pending.failed = true;
  pending.soft = !!soft;
  endTurn();
  scrollToBottom();
}

let savedBodyOverflow = '';

// 面板打开时锁住页面滚动，避免滚轮和触摸穿透到底层页面。
function lockPageScroll(locked) {
  if (typeof document === 'undefined') return;
  const html = document.documentElement;
  const body = document.body;
  if (locked) {
    if (body.style.overflow !== 'hidden') savedBodyOverflow = body.style.overflow;
    body.style.overflow = 'hidden';
    html.style.overflow = 'hidden';
  } else {
    body.style.overflow = savedBodyOverflow;
    html.style.overflow = '';
  }
}

watch(panelOpen, (open) => lockPageScroll(open));

function togglePanel() {
  panelOpen.value = !panelOpen.value;
  if (panelOpen.value) {
    // 老年友好：第一次打开面板时语音引导“说话比打字方便”
    nextTick(() => {
      scrollToBottom();
      if (!greetedVoice) {
        greetedVoice = true;
        if (ttsEnabled.value) speak('小花在呢，哪里不舒服，直接点下面的话筒说给我听就行。', 'greet');
      }
    });
  }
}

/* ---------- 统一文字输入：自动判定方言 ---------- */
async function sendText() {
  const text = inputText.value.trim();
  if (!text || busy.value) return;
  inputText.value = '';
  const isDialect = DIALECT_RE.test(text);
  const userMsg = pushUser(text, { kind: isDialect ? 'dialect' : 'text' });
  const { seq, pending } = beginTurn();

  if (isDialect) {
    try {
      const res = await agentApi.chatWithVoice('', deviceData.value, text, dialectHint.value);
      if (!isCurrent(seq)) return;
      userMsg.dialect = {
        raw: res.text,
        mandarin: res.mandarin,
        region: res.dialect,
        confidence: res.confidence,
        provider: res.asr_provider,
      };
      activeTask = agentApi.playSteps(res.steps || [], (step) => appendStep(seq, pending, step));
      await activeTask.wait();
      complete(seq, pending, res.answer, { sources: res.sources || [], mode: res.mode });
    } catch (err) {
      fail(seq, pending, '方言识别未完成。', err);
    }
    return;
  }

  activeTask = agentApi.chatStream(text, deviceData.value, {
    onStep: (step) => appendStep(seq, pending, step),
    onAnswer: (data) => complete(seq, pending, data.answer, { sources: data.sources || [], mode: data.mode }),
    onDone: () => { if (isCurrent(seq)) endTurn(); },
    onError: (err) => fail(seq, pending, '小花服务暂不可用。', err),
  });
}

/* ---------- 语音输入：录音结束自动进入对话流 ---------- */

/** 选一个浏览器支持的音频容器格式，优先 webm/opus */
function pickMimeType() {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/mpeg'];
  for (let i = 0; i < candidates.length; i += 1) {
    try {
      if (MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
    } catch (e) { /* 某些浏览器会抛异常，继续尝试下一个 */ }
  }
  return '';
}

function toggleRecord() {
  if (busy.value) return;
  if (recording.value) stopRecord();
  else startRecord();
}

/** 麦克风权限预检：区分从未授权、已拒绝、已允许 */
async function inspectMicPermission() {
  const parts = [];
  parts.push('访问地址 ' + (typeof window !== 'undefined' ? window.location.origin : '未知'));
  parts.push('安全上下文 ' + (typeof window !== 'undefined' && window.isSecureContext ? '是' : '否'));
  parts.push('麦克风接口 ' + (typeof navigator !== 'undefined' && navigator.mediaDevices && navigator.mediaDevices.getUserMedia ? '可用' : '不可用'));
  let permission = '未知';
  try {
    if (navigator.permissions && navigator.permissions.query) {
      const status = await navigator.permissions.query({ name: 'microphone' });
      permission = status.state === 'granted' ? '已允许' : status.state === 'denied' ? '已拒绝' : '待授权';
    }
  } catch (e) {
    permission = '浏览器不支持查询';
  }
  parts.push('权限状态 ' + permission);
  return { parts, permission };
}

/** 点「重新授权」时先清理旧错误，重新触发录音 */
function retryMic() {
  voiceError.value = '';
  micDiag.value = '';
  startRecord();
}

/** 打开麦克风权限引导 */
async function showMicHelp() {
  const info = await inspectMicPermission();
  micDiag.value = info.parts.join(' · ') + '。'
    + (info.permission === '已拒绝'
      ? '浏览器已永久拒绝麦克风。请点击地址栏左侧的锁形/站点图标 → 麦克风 → 改为「允许」，然后点下面的「重新授权」。'
      : '点击「重新授权」后，浏览器会弹出麦克风授权框，请选择「允许」。');
}

/** H5：原生麦克风采集，带电平检测 */
async function startRecord() {
  if (recording.value) return;
  voiceError.value = '';
  audioLevel.value = 0;
  audioSeconds.value = 0;

  // #ifdef H5
  if (typeof navigator === 'undefined' || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    voiceError.value = '当前浏览器不支持麦克风采集。请用电脑版 Chrome、Edge，或手机浏览器打开。';
    toast('浏览器不支持麦克风采集');
    return;
  }
  if (typeof window !== 'undefined' && window.isSecureContext === false) {
    voiceError.value = '当前页面不是安全上下文，浏览器禁止访问麦克风。请改用 http://localhost:8080 访问本页面。';
    micDiag.value = '访问地址 ' + (typeof window !== 'undefined' ? window.location.href : '未知') + '。浏览器只允许 localhost 或 https 页面使用麦克风。';
    toast('当前访问方式禁止使用麦克风');
    return;
  }
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
    });
  } catch (err) {
    const name = err && err.name;
    if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
      voiceError.value = '麦克风权限被拒绝。请在浏览器地址栏允许麦克风访问后重试。';
      const info = await inspectMicPermission();
      micDiag.value = info.permission === '已拒绝'
        ? '浏览器已永久拒绝麦克风。请点击地址栏左侧图标 → 麦克风 → 改为「允许」，再点「重新授权」。'
        : '点「重新授权」后会再次弹出授权框，请选择「允许」。';
    } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
      voiceError.value = '没有检测到麦克风设备。请确认电脑已连接麦克风且未被其他程序占用。';
      micDiag.value = '浏览器未找到音频输入设备。可在系统声音设置里确认麦克风已启用。';
    } else {
      voiceError.value = '麦克风打开失败：' + ((err && err.message) || '未知错误');
      micDiag.value = '错误类型 ' + (name || '未知') + '。可点「权限诊断」查看当前环境。';
    }
    toast('麦克风不可用');
    return;
  }

  // 电平检测：给用户看到「真的在录」的反馈
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    audioContext = new AudioCtx();
    const source = audioContext.createMediaStreamSource(mediaStream);
    audioAnalyser = audioContext.createAnalyser();
    audioAnalyser.fftSize = 512;
    source.connect(audioAnalyser);
    const data = new Uint8Array(audioAnalyser.fftSize);
    audioLevelTimer = setInterval(() => {
      if (!audioAnalyser) return;
      audioAnalyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i += 1) {
        const value = (data[i] - 128) / 128;
        sum += value * value;
      }
      const rms = Math.sqrt(sum / data.length);
      audioLevel.value = Math.min(100, Math.round(rms * 400));
    }, 100);
  } catch (e) {
    audioAnalyser = null;
  }

  const mimeType = pickMimeType();
  try {
    mediaRecorder = mimeType ? new MediaRecorder(mediaStream, { mimeType }) : new MediaRecorder(mediaStream);
  } catch (e) {
    voiceError.value = '当前浏览器无法启动录音器：' + ((e && e.message) || '未知错误');
    cleanupH5Record();
    toast('录音器启动失败');
    return;
  }
  audioChunks = [];
  mediaRecorder.ondataavailable = (event) => {
    if (event.data && event.data.size > 0) audioChunks.push(event.data);
  };
  mediaRecorder.onstop = () => {
    const blob = new Blob(audioChunks, { type: mediaRecorder && mediaRecorder.mimeType ? mediaRecorder.mimeType : 'audio/webm' });
    cleanupH5Record();
    if (!blob.size) {
      voiceError.value = '没有录到声音，请检查麦克风后重试。';
      toast('没有录到声音');
      return;
    }
    submitVoice(URL.createObjectURL(blob), 'audio/webm');
  };
  mediaRecorder.onerror = (event) => {
    const detail = (event && event.error && event.error.message) || '未知错误';
    voiceError.value = '录音出错：' + detail;
    cleanupH5Record();
    toast('录音出错');
  };
  mediaRecorder.start(100);
  // #endif

  recording.value = true;
  recordStartAt = Date.now();
  recordTimer = setInterval(() => {
    audioSeconds.value = Math.round((Date.now() - recordStartAt) / 1000);
  }, 200);
  // 最长 60 秒自动停止，避免误操作一直占用麦克风
  recordTimer2 = setTimeout(() => { if (recording.value) stopRecord(); }, 60000);
}

/** 释放 H5 录音资源 */
function cleanupH5Record() {
  if (audioLevelTimer) { clearInterval(audioLevelTimer); audioLevelTimer = null; }
  if (audioContext) {
    try { audioContext.close(); } catch (e) { /* 忽略关闭异常 */ }
    audioContext = null;
  }
  audioAnalyser = null;
  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }
  mediaRecorder = null;
  audioChunks = [];
  audioLevel.value = 0;
}

function stopRecord() {
  if (!recording.value) return;
  recording.value = false;
  if (recordTimer) { clearInterval(recordTimer); recordTimer = null; }
  if (recordTimer2) { clearTimeout(recordTimer2); recordTimer2 = null; }
  audioSeconds.value = 0;

  // #ifdef H5
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop();
  } else {
    cleanupH5Record();
  }
  // #endif

  // #ifndef H5
  if (recorder) recorder.stop();
  // #endif
}

/* ---------- 准确率校验：拿识别结果与标准答案逐字比对 ---------- */
function evalKey(msg) {
  return msg.uid || `${msg.dialect ? msg.dialect.raw : ''}|${msg.dialect ? msg.dialect.mandarin || '' : ''}`;
}

async function runEval(msg) {
  const key = evalKey(msg);
  const state = evalTargets[key];
  if (!state || !state.ref.trim()) {
    toast('请先填写这句话的标准说法');
    return;
  }
  evalTargets[key] = { ...state, loading: true, result: null };
  try {
    const res = await agentApi.evalDialect(state.ref.trim(), msg.dialect.raw || '');
    evalTargets[key] = { ...state, loading: false, result: res };
  } catch (err) {
    evalTargets[key] = { ...state, loading: false, error: (err && err.message) || '校验失败' };
  }
}

function evalState(msg) {
  const key = evalKey(msg);
  return evalTargets[key] || { ref: '', result: null, loading: false };
}

/** 输入标准说法。uni 的 input 事件带 detail.value */
function onEvalInput(msg, event) {
  const key = evalKey(msg);
  const state = evalState(msg);
  const value = (event && event.detail && event.detail.value) || '';
  evalTargets[key] = { ...state, ref: value };
}

/** 点选候选词，把识别结果纠正成词库里的说法 */
function pickCandidate(msg, candidate) {
  if (!candidate) return;
  msg.dialect.raw = candidate.source;
  msg.dialect.mandarin = candidate.mandarin;
  msg.dialect.region = candidate.region;
  msg.dialect.confidence = candidate.exact ? 0.95 : Math.max(0.6, candidate.score);
  msg.content = candidate.source;
  toast(`已纠正为「${candidate.source}」`);
}

async function submitVoice(path, mimeType) {
  const hint = inputText.value.trim();
  inputText.value = '';
  const userMsg = pushUser('一段语音', { kind: 'voice' });
  const { seq, pending } = beginTurn();
  try {
    const res = await agentApi.chatWithVoice(path, deviceData.value, hint, dialectHint.value, mimeType);
    if (!isCurrent(seq)) return;
    const heard = (res.text || '').trim();
    // 识别为空：明确提示「未听清」，引导再说一次，而不是悄悄进回答
    if (!heard) {
      userMsg.content = '（没听清）';
      userMsg.mandarin = '';
      fail(seq, pending, '没听清您说的话，请靠近话筒再说一次，或直接打字告诉我。', null, { soft: true });
      if (ttsEnabled.value) speak('对不起，我没听清，麻烦您再说一次。', 'nomic-' + seq);
      return;
    }
    userMsg.content = heard;
    userMsg.dialect = {
      raw: res.text,
      mandarin: res.mandarin,
      region: res.dialect,
      confidence: res.confidence,
      provider: res.asr_provider,
      asrConfidence: res.asr_confidence,
      duration: res.duration,
      candidates: res.candidates || [],
    };
    activeTask = agentApi.playSteps(res.steps || [], (step) => appendStep(seq, pending, step));
    await activeTask.wait();
    complete(seq, pending, res.answer, { sources: res.sources || [], mode: res.mode });
  } catch (err) {
    fail(seq, pending, '语音识别未完成。', err);
  }
}

/* ---------- 拍照输入：实时摄像头预览后抓拍 ---------- */
function openCamera() {
  if (busy.value) return;
  // #ifndef H5
  uni.chooseImage({
    count: 1,
    sourceType: ['camera'],
    success: (res) => {
      const path = res.tempFilePaths && res.tempFilePaths[0];
      if (path) submitImage(path);
    },
    fail: () => {},
  });
  return;
  // #endif
  // #ifdef H5
  cameraError.value = '';
  cameraOpen.value = true;
  nextTick(() => startCamera(cameraFacing.value));
  // #endif
}

/** H5：用 getUserMedia 打开真实摄像头，页面内实时预览，电脑端与手机端通用 */
async function startCamera(facing) {
  cameraFacing.value = facing;
  cameraError.value = '';
  // 等待 video 元素因 cameraError 清空而重新挂载
  await nextTick();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    cameraError.value = '当前浏览器不支持摄像头，请改用电脑版 Chrome、Edge 或手机浏览器。';
    return;
  }
  stopCamera();
  cameraLoading.value = true;
  try {
    const constraints = {
      audio: false,
      video: facing === 'user'
        ? { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } }
        : { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
    };
    cameraStream = await navigator.mediaDevices.getUserMedia(constraints);
    await nextTick();
    // uni-app 的 view ref 是组件实例，取原生 DOM 需用 $el；H5 下直接用 querySelector 更稳
    const container = videoContainer.value
      ? (videoContainer.value.$el || videoContainer.value)
      : document.querySelector('.camera-preview');
    if (container && typeof container.insertBefore === 'function') {
      // 创建原生 video 元素，绕开 uni-app video 组件封装，直接播放摄像头流
      nativeVideo = document.createElement('video');
      nativeVideo.className = 'camera-video' + (facing === 'user' ? ' mirror' : '');
      nativeVideo.style.cssText = 'width:100%;height:100%;object-fit:cover;display:block;'
        + (facing === 'user' ? 'transform:scaleX(-1);' : '');
      nativeVideo.autoplay = true;
      nativeVideo.muted = true;
      nativeVideo.playsInline = true;
      nativeVideo.setAttribute('playsinline', 'true');
      nativeVideo.srcObject = cameraStream;
      container.insertBefore(nativeVideo, container.firstChild);
      try { await nativeVideo.play(); } catch (e) {}
    }
  } catch (err) {
    const name = err && err.name;
    if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
      cameraError.value = '摄像头权限被拒绝。请在浏览器地址栏允许摄像头访问后重试，或检查系统隐私设置。';
    } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
      cameraError.value = '没有检测到摄像头设备。电脑端请确认已连接摄像头；手机端请确认相机可用。';
    } else {
      cameraError.value = '摄像头打开失败：' + ((err && err.message) || '未知错误');
    }
  } finally {
    cameraLoading.value = false;
  }
}

function stopCamera() {
  if (cameraStream) {
    cameraStream.getTracks().forEach((track) => track.stop());
    cameraStream = null;
  }
  if (nativeVideo) {
    nativeVideo.srcObject = null;
    if (nativeVideo.parentNode) nativeVideo.parentNode.removeChild(nativeVideo);
    nativeVideo = null;
  }
}

function closeCamera() {
  stopCamera();
  cameraOpen.value = false;
}

function switchCamera() {
  startCamera(cameraFacing.value === 'user' ? 'environment' : 'user');
}

/** 抓拍：从 video 当前帧生成图片，交给识别链路 */
function capturePhoto() {
  const el = nativeVideo;
  if (!el || !cameraStream || el.readyState < 2) {
    cameraError.value = '摄像头尚未就绪，请稍候。';
    return;
  }
  try {
    const w = el.videoWidth || 1280;
    const h = el.videoHeight || 720;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (cameraFacing.value === 'user') {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(el, 0, 0, w, h);
    canvas.toBlob((blob) => {
      if (!blob) {
        cameraError.value = '拍照失败，无法生成图片。';
        return;
      }
      const path = URL.createObjectURL(blob);
      closeCamera();
      submitImage(path);
    }, 'image/jpeg', 0.9);
  } catch (err) {
    cameraError.value = '拍照失败：' + ((err && err.message) || '未知错误');
  }
}

/** 无摄像头时降级：允许用户从本机选择图片文件 */
function fallbackPickFile() {
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = 'image/*';
  input.style.position = 'fixed';
  input.style.left = '-9999px';
  input.onchange = () => {
    const file = input.files && input.files[0];
    if (file) {
      closeCamera();
      submitImage(URL.createObjectURL(file));
    }
    if (input.parentNode) input.parentNode.removeChild(input);
  };
  document.body.appendChild(input);
  input.click();
}

async function submitImage(path) {
  const hint = inputText.value.trim();
  inputText.value = '';
  const userMsg = pushUser(hint || '拍了一张照片', { kind: 'image', image: path });
  const { seq, pending } = beginTurn();
  try {
    const res = await agentApi.recognizeImage(path, deviceData.value, hint);
    if (!isCurrent(seq)) return;
    userMsg.vision = {
      name: res.name,
      category: res.category,
      confidence: res.confidence,
      provider: res.provider,
    };
    activeTask = agentApi.playSteps(res.steps || [], (step) => appendStep(seq, pending, step));
    await activeTask.wait();
    complete(seq, pending, res.answer, { sources: res.sources || [], mode: res.mode });
  } catch (err) {
    fail(seq, pending, '图片识别未完成。', err);
  }
}

/* ---------- 生命周期 ---------- */
onMounted(() => {
  detectTts();
  // 语音列表异步加载，加载后能拿到更合适的中文声音
  // #ifdef H5
  if ('speechSynthesis' in window) {
    try { window.speechSynthesis.onvoiceschanged = () => {}; } catch (e) {}
  }
  // #endif
  // #ifdef MP-WEIXIN || APP-PLUS
  try {
    recorder = uni.getRecorderManager();
    recorder.onStop((res) => {
      recording.value = false;
      if (res && res.tempFilePath) submitVoice(res.tempFilePath);
      else toast('没有录到声音，可在输入框写一句方言');
    });
    recorder.onError(() => {
      recording.value = false;
      toast('录音失败，可在输入框写一句方言');
    });
  } catch (e) {
    recorder = null;
  }
  // #endif

  agentApi.checkHealth().then((health) => {
    serviceOnline.value = health.status === 'ok';
    modelReady.value = !!health.api_configured;
    const mcp = health.mcp || {};
    mcpLabel.value = mcp.available ? `外部 MCP 已连接 ${mcp.tool_count || 0} 工具` : '外部 MCP 降级中';
    if (!health.api_configured) {
      const notice = reactive({
        role: 'assistant',
        content: '当前处于离线验收模式。Agent/.env 的模型密钥仍是占位符，回答来自本地知识库，填入密钥并重启服务后开启联网能力。',
        steps: [], sources: [], expanded: false, pending: false,
      });
      messages.value.push(notice);
    }
  }).catch(() => {
    serviceOnline.value = false;
    const notice = reactive({
      role: 'assistant',
      content: '小花服务未连接。请在 Agent 目录执行 python server.py，并确认前端配置的 Agent 地址可达。',
      steps: [], sources: [], expanded: false, pending: false,
    });
    messages.value.push(notice);
  });
});

onUnmounted(() => {
  lockPageScroll(false);
  stopSpeak();
  if (activeTask && activeTask.abort) activeTask.abort();
  if (recordTimer) clearTimeout(recordTimer);
  if (recordTimer2) clearTimeout(recordTimer2);
  if (safetyTimer) clearTimeout(safetyTimer);
  // #ifdef H5
  cleanupH5Record();
  stopCamera();
  // #endif
});
</script>

<template>
  <view class="ai-layer">
    <view class="fab" :class="{ active: panelOpen }" @click="togglePanel">
      <text class="fab-spark">✦</text>
      <text class="fab-text">AI</text>
      <text class="fab-sub">小花</text>
      <view class="fab-status" :class="{ online: serviceOnline }"></view>
    </view>

    <view
      v-if="panelOpen"
      class="mask"
      @click="panelOpen = false"
      @touchmove.stop.prevent="noop"
      @wheel.prevent="noop"
    ></view>

    <view v-if="panelOpen" class="panel" @touchmove.stop="noop" @wheel.stop="noop">
      <view class="panel-header">
        <view class="header-main">
          <text class="title">小花 · AI 助手</text>
          <text class="subtitle">{{ deviceHint }}</text>
        </view>
        <text class="close" @click="panelOpen = false">×</text>
      </view>

      <view class="status-bar">
        <text class="status-item" :class="{ ok: serviceOnline }">服务 {{ serviceOnline ? '在线' : '离线' }}</text>
        <text class="status-item" :class="{ ok: modelReady }">模型 {{ modelReady ? '已配置' : '离线' }}</text>
        <text class="status-item">{{ mcpLabel }}</text>
        <text
          v-if="ttsSupported"
          class="status-item tts-toggle"
          :class="{ ok: ttsEnabled }"
          @click="setTtsEnabled(!ttsEnabled)"
        >语音{{ ttsEnabled ? '开' : '关' }}</text>
      </view>

      <scroll-view class="msg-list" scroll-y :scroll-top="scrollTop">
        <view v-for="(msg, idx) in messages" :key="idx" class="msg-row" :class="msg.role">
          <view class="bubble" :class="{ typing: msg.pending && !msg.steps.length }">
            <image v-if="msg.image" class="msg-image" :src="msg.image" mode="aspectFit"></image>
            <text v-if="msg.kind === 'voice'" class="msg-kind">语音消息</text>
            <text v-if="msg.kind === 'dialect'" class="msg-kind">方言输入</text>
            <text v-if="msg.kind === 'daily'" class="msg-kind">每日推荐</text>

            <!-- 思考过程：先展示，逐条入场，默认展开 -->
            <view v-if="msg.role === 'assistant' && msg.steps.length" class="trace">
              <view class="trace-head">
                <text class="trace-title">小花正在帮您想办法</text>
                <text v-if="msg.pending" class="trace-thinking">正在查…</text>
                <text v-else class="trace-done">已想好</text>
              </view>
              <view class="trace-list">
                <view v-for="step in msg.steps" :key="step.index" class="step-row" :class="step.status">
                  <view class="step-top">
                    <text class="stage" :class="'stage-' + String(step.stage || 'S4').toLowerCase()">{{ step.stage || 'S4' }}</text>
                    <text class="step-name">{{ step.name }}</text>
                    <text class="step-time">{{ step.ts }}</text>
                  </view>
                  <text class="step-detail">{{ step.detail }}</text>
                  <text v-for="(line, i) in step.evidence" :key="i" class="step-evidence">· {{ line }}</text>
                </view>
              </view>
            </view>

            <!-- 结论：思考步骤全部完成后才显示 -->
            <text v-if="msg.content" class="msg-text conclusion">{{ msg.content }}</text>
            <text v-else-if="msg.pending" class="msg-text waiting">{{ msg.steps.length ? '小花正在推理，稍后给出结论…' : '小花正在整理依据…' }}</text>
            <view v-if="msg.role === 'assistant' && msg.content && !msg.pending && ttsSupported" class="tts-row">
              <text
                class="tts-btn"
                :class="{ speaking: speakingKey === (msg.uid || ('idx-' + messages.indexOf(msg))) }"
                @click="toggleSpeak(msg)"
              >{{ speakingKey === (msg.uid || ('idx-' + messages.indexOf(msg))) ? '⏹ 停止播报' : '🔊 播报回答' }}</text>
            </view>

            <view v-if="msg.dialect" class="inline-meta">
              <text class="meta-line">原句 {{ msg.dialect.raw }}</text>
              <text class="meta-line">普通话 {{ msg.dialect.mandarin }}</text>
              <text class="meta-line">{{ msg.dialect.region }} · 置信度 {{ msg.dialect.confidence }} · {{ msg.dialect.provider }}</text>
              <text v-if="msg.dialect.duration" class="meta-line">时长 {{ msg.dialect.duration }} 秒</text>
            </view>

            <!-- 候选词：识别不准时点一下就纠正 -->
            <view v-if="msg.dialect && msg.dialect.candidates && msg.dialect.candidates.length" class="cand-row">
              <text class="cand-label">候选说法</text>
              <text
                v-for="(c, ci) in msg.dialect.candidates"
                :key="ci"
                class="cand-chip"
                :class="{ exact: c.exact }"
                @click="pickCandidate(msg, c)"
              >{{ c.source }}<text class="cand-score">{{ Math.round(c.score * 100) }}%</text></text>
            </view>

            <!-- 准确率校验：填入标准说法，逐字比对给出得分 -->
            <view v-if="msg.kind === 'voice' || msg.kind === 'dialect'" class="eval-box">
              <text class="eval-title">准确率校验</text>
              <input
                class="eval-input"
                :value="evalState(msg).ref"
                placeholder="填写这句话的标准说法，例如：我今天全身酸痛"
                @input="onEvalInput(msg, $event)"
              />
              <view class="eval-actions">
                <text class="eval-btn" @click="runEval(msg)">{{ evalState(msg).loading ? '比对中…' : '比对准确率' }}</text>
              </view>
              <view v-if="evalState(msg).result" class="eval-result">
                <text class="eval-score" :class="evalState(msg).result.grade">{{ evalState(msg).result.accuracy_percent }}% · {{ evalState(msg).result.grade }}</text>
                <text class="eval-detail">标准 {{ evalState(msg).result.reference }}</text>
                <text class="eval-detail">识别 {{ evalState(msg).result.hypothesis || '（空）' }}</text>
                <view class="eval-diff">
                  <text
                    v-for="(op, oi) in evalState(msg).result.ops"
                    :key="oi"
                    class="diff-char"
                    :class="op.op"
                  >{{ op.op === 'insert' ? op.hyp : op.ref }}</text>
                </view>
                <text class="eval-detail">正确 {{ evalState(msg).result.counts.match }} · 替换 {{ evalState(msg).result.counts.substitute }} · 漏字 {{ evalState(msg).result.counts.delete }} · 多字 {{ evalState(msg).result.counts.insert }}</text>
              </view>
              <text v-if="evalState(msg).error" class="eval-error">{{ evalState(msg).error }}</text>
            </view>
            <view v-if="msg.vision" class="inline-meta">
              <text class="meta-line">识别 {{ msg.vision.name }} · {{ msg.vision.category }}</text>
              <text class="meta-line">置信度 {{ msg.vision.confidence }} · {{ msg.vision.provider }}</text>
            </view>

            <text v-if="msg.sources && msg.sources.length" class="sources">依据 {{ msg.sources.slice(0, 4).join('、') }}</text>
            <text v-if="msg.mode === 'offline'" class="mode-tag">离线模式</text>
          </view>
        </view>
      </scroll-view>

      <view class="composer">
        <!-- 录音状态条：让用户看得见「真的在录」 -->
        <view v-if="recording" class="record-bar">
          <view class="record-dot"></view>
          <text class="record-text">正在录音 {{ audioSeconds }} 秒</text>
          <view class="wave">
            <view class="wave-fill" :style="{ width: audioLevel + '%' }"></view>
          </view>
          <text class="record-stop" @click="stopRecord">停止</text>
        </view>
        <view v-if="voiceError" class="voice-error">
          <text class="voice-error-text">{{ voiceError }}</text>
          <view class="voice-error-actions">
            <text class="voice-link" @click="showMicHelp">权限诊断</text>
            <text class="voice-link strong" @click="retryMic">重新授权</text>
          </view>
        </view>
        <text v-if="micDiag" class="mic-diag">{{ micDiag }}</text>
        <view class="composer-main">
          <view class="icon-btn mic-btn" :class="{ recording }" @click="toggleRecord">
            <text class="mic-icon">{{ recording ? '⏹' : '🎤' }}</text>
            <text class="mic-label">{{ recording ? '松开结束' : '点我说话' }}</text>
          </view>
          <view class="icon-btn" @click="openCamera"><text>📷</text></view>
          <input
            v-model="inputText"
            class="text-input"
            placeholder="哪里不舒服，直接说或打字"
            confirm-type="send"
            :disabled="busy"
            @confirm="sendText"
          />
          <view class="send-btn" :class="{ dim: busy }" @click="sendText">{{ busy ? '…' : '发送' }}</view>
        </view>
      </view>

      <!-- 实时摄像头预览：电脑端与手机端通用 -->
      <view v-if="cameraOpen" class="camera-view" @touchmove.stop="noop" @wheel.stop="noop">
        <view class="camera-mask" @click="closeCamera"></view>
        <view class="camera-box">
          <view class="camera-box-head">
            <text class="camera-box-title">{{ cameraFacing === 'user' ? '前置摄像头' : '后置摄像头' }}</text>
            <text class="camera-box-close" @click="closeCamera">×</text>
          </view>
          <view class="camera-preview" ref="videoContainer">
            <view v-if="cameraLoading" class="camera-loading"><text>正在打开摄像头…</text></view>
            <view v-if="cameraError" class="camera-error">
              <text class="camera-error-text">{{ cameraError }}</text>
              <text class="camera-error-file" @click="fallbackPickFile">改从本机选择图片</text>
            </view>
          </view>
          <view class="camera-controls">
            <text class="camera-ctrl" @click="switchCamera">切换镜头</text>
            <view class="camera-shutter" :class="{ disabled: !!cameraError }" @click="capturePhoto">
              <view class="camera-shutter-inner"></view>
            </view>
            <text class="camera-ctrl" @click="fallbackPickFile">选图片</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.ai-layer {
  position: fixed;
  z-index: 99999;
  pointer-events: none;
}

.fab, .panel, .mask {
  pointer-events: auto;
}

.fab {
  position: fixed;
  right: 12px;
  bottom: 85px;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: linear-gradient(145deg, #38c6ac, #2a82e4);
  box-shadow: 0 5px 14px rgba(42, 130, 228, 0.38);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #fff;
  z-index: 100000;

  &.active {
    transform: scale(0.94);
  }
}

.fab-spark {
  font-size: 10px;
  line-height: 10px;
  opacity: 0.9;
}

.fab-text {
  font-size: 17px;
  font-weight: bold;
  line-height: 18px;
}

.fab-sub {
  font-size: 9px;
  line-height: 11px;
  opacity: 0.95;
}

.fab-status {
  position: absolute;
  bottom: 5px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.45);

  &.online {
    background: #86efac;
  }
}

.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.35);
  z-index: 99998;
}

.panel {
  position: fixed;
  right: 12px;
  bottom: 145px;
  width: 400px;
  max-width: calc(100vw - 24px);
  height: calc(100vh - 161px);
  max-height: 620px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 9px 27px rgba(0, 0, 0, 0.18);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  overscroll-behavior: contain;
  z-index: 99999;
}

.panel-header {
  display: flex;
  flex-shrink: 0;
  justify-content: space-between;
  align-items: flex-start;
  padding: 11px 13px 8px;
  background: linear-gradient(145deg, #30baa1, #2a82e4);
  color: #fff;

  .title {
    display: block;
    font-size: 15px;
    font-weight: bold;
  }

  .subtitle {
    display: block;
    margin-top: 3px;
    font-size: 10.5px;
    opacity: 0.92;
  }

  .close {
    font-size: 22px;
    line-height: 1;
    padding: 0 4px;
  }
}

.status-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding: 5px 10px;
  background: #f0f9f7;
  flex-shrink: 0;

  .status-item {
    font-size: 10px;
    color: #8a94a6;
    background: #fff;
    border-radius: 499.5px;
    padding: 2px 7px;
  }

  .status-item.ok {
    color: #1e8f7c;
  }

  .tts-toggle {
    cursor: pointer;
    border: 0.5px solid rgba(42, 130, 228, 0.3);
    color: #2a82e4;

    &.ok {
      background: #e6f6f2;
      color: #16a34a;
      border-color: rgba(22, 163, 74, 0.35);
    }
  }
}

.msg-list {
  flex: 1 1 auto;
  min-height: 0;
  min-width: 0;
  width: 100%;
  box-sizing: border-box;
  padding: 9px 10px;
  background: #fbfdfd;
  overscroll-behavior-y: contain;
  overflow-x: hidden;
}

.msg-row {
  display: flex;
  min-width: 0;
  max-width: 100%;
  margin-bottom: 8px;

  &.user { justify-content: flex-end; }
}

.bubble {
  max-width: 90%;
  padding: 7px 9px;
  font-size: 12px;
  line-height: 1.5;
  word-break: break-all;
  border-radius: 9px;
  color: #334155;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);

  .user & {
    background: #30baa1;
    color: #fff;
    border-radius: 9px 9px 2px 9px;
  }

  &.typing { color: #94a3b8; }
}

.msg-text {
  display: block;
  font-size: 12px;
  line-height: 1.5;
}

.msg-kind {
  display: block;
  font-size: 9.5px;
  opacity: 0.8;
  margin-bottom: 3px;
}

.msg-image {
  display: block;
  width: 110px;
  height: 85px;
  border-radius: 6px;
  margin-bottom: 4px;
  background: rgba(255, 255, 255, 0.3);
}

.inline-meta {
  margin-top: 5px;
  padding: 5px 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.22);
}

.meta-line {
  display: block;
  font-size: 9.5px;
  line-height: 1.5;
}

/* 候选词行 */
.cand-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
  margin-top: 4px;
}

.cand-label {
  font-size: 9px;
  color: #64748b;
}

.cand-chip {
  font-size: 9.5px;
  line-height: 1.4;
  padding: 2px 6px;
  border-radius: 9px;
  background: rgba(42, 130, 228, 0.1);
  color: #2a82e4;
  border: 0.5px solid rgba(42, 130, 228, 0.25);

  &.exact {
    background: rgba(22, 163, 74, 0.12);
    color: #16a34a;
    border-color: rgba(22, 163, 74, 0.3);
  }
}

.cand-score {
  font-size: 8.5px;
  opacity: 0.75;
  margin-left: 2px;
}

/* 准确率校验面板 */
.eval-box {
  margin-top: 5px;
  padding: 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.28);
  border: 0.5px solid rgba(42, 130, 228, 0.18);
}

.eval-title {
  display: block;
  font-size: 9.5px;
  font-weight: bold;
  color: #334155;
  margin-bottom: 3px;
}

.eval-input {
  width: 100%;
  height: 26px;
  padding: 0 7px;
  background: #fff;
  border: 0.5px solid #dbe3ea;
  border-radius: 4px;
  font-size: 10.5px;
  box-sizing: border-box;
}

.eval-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}

.eval-btn {
  font-size: 9.5px;
  color: #fff;
  background: #2a82e4;
  padding: 3px 9px;
  border-radius: 10px;
}

.eval-result {
  margin-top: 4px;
  padding-top: 4px;
  border-top: 0.5px dashed #cbd5e1;
}

.eval-score {
  display: block;
  font-size: 11px;
  font-weight: bold;
  color: #b91c1c;

  &.优秀 { color: #16a34a; }
  &.良好 { color: #2a82e4; }
  &.合格 { color: #d97706; }
  &.待改进 { color: #b91c1c; }
}

.eval-detail {
  display: block;
  font-size: 9.5px;
  line-height: 1.5;
  color: #475569;
}

.eval-diff {
  display: flex;
  flex-wrap: wrap;
  gap: 1px;
  margin: 3px 0;
}

.diff-char {
  font-size: 10px;
  line-height: 1.4;
  padding: 0 2px;
  border-radius: 2px;

  &.match { color: #16a34a; background: rgba(22, 163, 74, 0.1); }
  &.substitute { color: #b91c1c; background: rgba(220, 38, 38, 0.12); text-decoration: line-through; }
  &.delete { color: #d97706; background: rgba(217, 119, 6, 0.12); }
  &.insert { color: #7c3aed; background: rgba(124, 58, 237, 0.12); }
}

.eval-error {
  display: block;
  margin-top: 3px;
  font-size: 9.5px;
  color: #b91c1c;
}

/* 录音状态条 */
.record-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px 0;
}

.record-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ef4444;
  animation: rec-pulse 1s infinite;
}

@keyframes rec-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.25; }
}

.record-text {
  font-size: 10px;
  color: #b91c1c;
  flex-shrink: 0;
}

.wave {
  flex: 1;
  height: 4px;
  background: #f1f5f9;
  border-radius: 2px;
  overflow: hidden;
}

.wave-fill {
  height: 100%;
  background: linear-gradient(90deg, #30baa1, #2a82e4);
  transition: width 0.1s linear;
}

.record-stop {
  font-size: 10px;
  color: #2a82e4;
  flex-shrink: 0;
}

.voice-error {
  display: block;
  padding: 4px 10px 0;
}

.voice-error-text {
  display: block;
  font-size: 9.5px;
  line-height: 1.5;
  color: #b91c1c;
}

.voice-error-actions {
  display: flex;
  gap: 10px;
  margin-top: 3px;
}

.voice-link {
  font-size: 9.5px;
  color: #2a82e4;
  text-decoration: underline;

  &.strong {
    color: #16a34a;
    font-weight: bold;
  }
}

.mic-diag {
  display: block;
  padding: 3px 10px 0;
  font-size: 9px;
  line-height: 1.5;
  color: #64748b;
}

.sources {
  display: block;
  margin-top: 4px;
  font-size: 9.5px;
  color: #2a82e4;
}

.mode-tag {
  display: block;
  margin-top: 3px;
  font-size: 9.5px;
  color: #f59e0b;
}

.trace {
  margin-top: 6px;
  border-top: 0.5px solid #eef2f5;
  padding-top: 5px;
}

.trace-head {
  display: flex;
  justify-content: space-between;
  align-items: center;

  .trace-title {
    font-size: 10px;
    color: #334155;
    font-weight: bold;
  }

  .trace-toggle {
    font-size: 9.5px;
    color: #2a82e4;
  }
}

.trace-list {
  margin-top: 4px;
  /* 思考过程区限制高度并内部滚动，避免把用户提问顶出可视区。
     步骤仍在区内逐条出现，最新步骤通过自动滚动保持可见。 */
  max-height: 108px;
  overflow-y: auto;
  overscroll-behavior-y: contain;
}

.step-row {
  border-left: 3px solid #cbd5e1;
  padding: 3px 0 5px 7px;
  margin-bottom: 4px;
  animation: step-in 0.32s ease both;

  &.done { border-left-color: #30baa1; }
  &.degraded { border-left-color: #f59e0b; }
  &.failed { border-left-color: #ef4444; }
}

@keyframes step-in {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.trace-thinking {
  font-size: 9.5px;
  color: #2a82e4;
}

.trace-done {
  font-size: 9.5px;
  color: #30baa1;
}

.msg-text.conclusion {
  display: block;
  margin-top: 6px;
  padding-top: 6px;
  border-top: 0.5px dashed #dbe4ec;
  animation: conclusion-in 0.35s ease both;
}

@keyframes conclusion-in {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}

.msg-text.waiting {
  color: #94a3b8;
}

/* 语音播报按钮 */
.tts-row {
  margin-top: 5px;
}

.tts-btn {
  display: inline-block;
  font-size: 10px;
  line-height: 1.5;
  padding: 3px 9px;
  border-radius: 10px;
  color: #2a82e4;
  background: rgba(42, 130, 228, 0.1);
  border: 0.5px solid rgba(42, 130, 228, 0.25);

  &.speaking {
    color: #b91c1c;
    background: rgba(220, 38, 38, 0.1);
    border-color: rgba(220, 38, 38, 0.3);
  }
}

.step-top {
  display: flex;
  align-items: center;
  gap: 5px;
}

.stage {
  font-size: 9.5px;
  color: #fff;
  background: #64748b;
  border-radius: 3px;
  padding: 1px 5px;
  flex-shrink: 0;
  letter-spacing: 0.2px;
}

.stage-s1 { background: #2a82e4; }
.stage-s2 { background: #6b7a99; }
.stage-s3 { background: #0ea5a4; }
.stage-s4 { background: #30baa1; }
.stage-s5 { background: #d97706; }
.stage-s6 { background: #7c3aed; }

.step-name {
  font-size: 10.5px;
  color: #1f2937;
  font-weight: bold;
  flex: 1;
}

.step-time {
  font-size: 9px;
  color: #94a3b8;
}

.step-detail {
  display: block;
  font-size: 10px;
  line-height: 1.45;
  color: #475569;
  margin-top: 2px;
}

.step-evidence {
  display: block;
  font-size: 9.5px;
  line-height: 1.4;
  color: #94a3b8;
}

.composer {
  border-top: 0.5px solid #eef2f5;
  background: #fff;
  flex-shrink: 0;
}

.composer-main {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px 3px;
}

.icon-btn {
  width: 31px;
  height: 31px;
  border-radius: 50%;
  background: #f1f5f9;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  flex-shrink: 0;

  &.recording {
    background: #fecaca;
    font-size: 10px;
    color: #b91c1c;
  }
}

.text-input {
  flex: 1;
  height: 32px;
  padding: 0 9px;
  background: #f3f4f6;
  border-radius: 16px;
  font-size: 11.5px;
}

.send-btn {
  padding: 0 11px;
  height: 32px;
  line-height: 32px;
  background: #30baa1;
  color: #fff;
  border-radius: 16px;
  font-size: 12.5px;
  flex-shrink: 0;

  &.dim { opacity: 0.55; }
}

/* 实时摄像头预览浮层 */
.camera-view {
  position: fixed;
  inset: 0;
  z-index: 100000;
  display: flex;
  align-items: center;
  justify-content: center;
}

.camera-mask {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.6);
}

.camera-box {
  position: relative;
  width: 360px;
  max-width: 92vw;
  background: #0f172a;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.35);
}

.camera-box-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 12px;
  background: #1e293b;
}

.camera-box-title {
  font-size: 12px;
  color: #e2e8f0;
}

.camera-box-close {
  font-size: 20px;
  color: #94a3b8;
  line-height: 1;
}

.camera-preview {
  position: relative;
  width: 100%;
  height: 420px;
  max-height: 56vh;
  background: #000;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.camera-video {
  width: 100%;
  height: 100%;
  object-fit: cover;

  &.mirror {
    transform: scaleX(-1);
  }
}

.camera-loading,
.camera-error {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 20px;
  background: #0f172a;
}

.camera-loading {
  font-size: 12px;
  color: #cbd5e1;
}

.camera-error-text {
  font-size: 12px;
  color: #fca5a5;
  line-height: 1.6;
  text-align: center;
}

.camera-error-file,
.camera-ctrl {
  font-size: 12px;
  color: #7dd3fc;
  padding: 6px 10px;
}

.camera-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: #1e293b;
}

.camera-shutter {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  border: 3px solid #fff;
  display: flex;
  align-items: center;
  justify-content: center;

  &.disabled {
    opacity: 0.4;
  }
}

.camera-shutter-inner {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background: #fff;
}

.camera-shutter:active .camera-shutter-inner {
  background: #94a3b8;
}

/* ================= 老年友好模式：放大字号、加大按钮、增强对比 ================= */
.panel .bubble { max-width: 94%; }
.panel .msg-text { font-size: 17px; line-height: 1.7; color: #1f2937; }
.panel .msg-text.conclusion { font-size: 17.5px; font-weight: 500; }
.panel .message .bubble,
.panel .bubble .msg-kind { font-size: 13px; }
.panel .msg-text.waiting { font-size: 15px; }

/* 思考区用小字号但不至于看不清，降低干扰 */
.panel .trace-title { font-size: 13.5px; }
.panel .trace-thinking, .panel .trace-done { font-size: 12.5px; }
.panel .stage { font-size: 12px; padding: 2px 7px; }
.panel .step-name { font-size: 13.5px; }
.panel .step-detail { font-size: 13px; line-height: 1.55; color: #374151; }
.panel .step-evidence { font-size: 12.5px; }
.panel .step-time { font-size: 12px; }

/* 输入栏：大输入框、大按钮 */
.panel .composer-main { padding: 10px 12px 8px; gap: 8px; }
.panel .text-input { height: 46px; font-size: 16px; border-radius: 23px; padding: 0 16px; }
.panel .send-btn { height: 46px; line-height: 46px; font-size: 17px; padding: 0 22px; border-radius: 23px; font-weight: bold; }
.panel .icon-btn { width: 44px; height: 44px; font-size: 20px; }

/* 播报按钮加大 */
.panel .tts-btn { font-size: 14px; padding: 6px 14px; border-radius: 16px; }

/* 标题栏 */
.panel .panel-header .title { font-size: 18px; }
.panel .panel-header .subtitle { font-size: 12.5px; }
.panel .panel-header .close { font-size: 28px; padding: 0 8px; }
.panel .status-bar .status-item { font-size: 12px; padding: 3px 9px; }

/* 悬浮球加大，好点 */
.fab { width: 62px; height: 62px; right: 14px; bottom: 92px; }
.fab-text { font-size: 20px; }
.fab-sub { font-size: 11px; }

/* 话筒主按钮：最大最醒目，带文字提示 */
.panel .mic-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 74px;
  height: 56px;
  border-radius: 16px;
  background: #2a82e4;
  color: #fff;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(42,130,228,0.35);
}
.panel .mic-btn.recording { background: #e2483d; box-shadow: 0 2px 10px rgba(226,72,61,0.5); }
.panel .mic-btn .mic-icon { font-size: 24px; line-height: 1; }
.panel .mic-btn .mic-label { font-size: 11.5px; line-height: 1.2; margin-top: 2px; color: #fff; font-weight: bold; }
.panel .composer-main .icon-btn:not(.mic-btn) { width: 48px; height: 56px; font-size: 22px; }
</style>
