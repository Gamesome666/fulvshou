const puppeteer = require('puppeteer-core');
(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: 'new',
    args: ['--no-sandbox','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--autoplay-policy=no-user-gesture-required'],
  });
  const page = await browser.newPage();
  page.on('console', m => console.log('[console]', m.text()));
  await page.goto('http://localhost:8080/', { waitUntil: 'domcontentloaded', timeout: 20000 });
  await new Promise(r => setTimeout(r, 2500));

  const res = await page.evaluate(async () => {
    const out = { steps: [] };
    // 1. 检查浏览器原生能力
    out.steps.push('MediaRecorder mime webm: ' + MediaRecorder.isTypeSupported('audio/webm'));
    out.steps.push('MediaRecorder mime mp3: ' + MediaRecorder.isTypeSupported('audio/mpeg'));
    out.steps.push('MediaRecorder mime mp4: ' + MediaRecorder.isTypeSupported('audio/mp4'));

    // 2. 测试 uni.getRecorderManager + mp3
    const r = uni.getRecorderManager();
    const done = new Promise((resolve) => {
      r.onStop((res) => resolve({ event: 'stop', tempFilePath: res.tempFilePath, size: res.size, duration: res.duration }));
      r.onError((err) => resolve({ event: 'error', errMsg: err.errMsg }));
      setTimeout(() => resolve({ event: 'timeout' }), 8000);
    });
    try { r.start({ format: 'mp3', sampleRate: 16000, numberOfChannels: 1 }); }
    catch (e) { out.steps.push('start threw: ' + e.message); }
    await new Promise(r => setTimeout(r, 1500));
    try { r.stop(); } catch (e) { out.steps.push('stop threw: ' + e.message); }
    out.mp3Result = await done;

    // 3. 检查 tempFilePath 是否可取到内容
    if (out.mp3Result && out.mp3Result.tempFilePath) {
      try {
        const blob = await (await fetch(out.mp3Result.tempFilePath)).blob();
        out.mp3Blob = { size: blob.size, type: blob.type };
      } catch (e) { out.mp3Blob = 'fetch failed: ' + e.message; }
    }
    return out;
  });
  console.log(JSON.stringify(res, null, 2));
  await browser.close();
})();
