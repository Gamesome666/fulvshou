const puppeteer = require('puppeteer-core');
(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: 'new',
    args: ['--no-sandbox','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'],
  });
  for (const url of ['http://localhost:8080/', 'http://127.0.0.1:8080/']) {
    try {
      const page = await browser.newPage();
      await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 20000 });
      const ctx = await page.evaluate(() => ({
        origin: location.origin,
        isSecureContext: window.isSecureContext,
        hasMediaDevices: !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
        hasRecorderManager: typeof uni !== 'undefined' && typeof uni.getRecorderManager === 'function',
        hasMediaRecorder: typeof MediaRecorder !== 'undefined',
      }));
      console.log(JSON.stringify(ctx, null, 2));
      await page.close();
    } catch (e) { console.log(url, 'ERR', e.message); }
  }
  await browser.close();
})();
