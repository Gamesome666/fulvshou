const puppeteer = require('puppeteer-core');
(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: 'new',
    args: ['--no-sandbox','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--autoplay-policy=no-user-gesture-required'],
  });
  const page = await browser.newPage();
  const logs = [];
  page.on('console', m => logs.push(m.text()));
  page.on('pageerror', e => logs.push('PAGEERROR: ' + e.message));
  await page.goto('http://localhost:8080/', { waitUntil: 'networkidle2', timeout: 30000 });
  await new Promise(r => setTimeout(r, 2500));

  // 打开 AI 面板
  const opened = await page.evaluate(() => {
    const fab = document.querySelector('.fab');
    if (!fab) return false;
    fab.click();
    return true;
  });
  await new Promise(r => setTimeout(r, 800));
  console.log('panel opened:', opened);
  console.log('has recorder btn:', await page.evaluate(() => !!document.querySelector('.composer .icon-btn')));

  // 点击麦克风按钮（第2个 icon-btn）
  const before = await page.evaluate(() => document.querySelectorAll('.composer .icon-btn').length);
  console.log('composer buttons:', before);
  await page.evaluate(() => { document.querySelectorAll('.composer .icon-btn')[1].click(); });
  await new Promise(r => setTimeout(r, 2500));

  const recState = await page.evaluate(() => ({
    recordBar: !!document.querySelector('.record-bar'),
    recordText: (document.querySelector('.record-text')||{}).textContent || '',
    waveWidth: (document.querySelector('.wave-fill')||{}).style ? document.querySelector('.wave-fill').style.width : '',
    voiceError: (document.querySelector('.voice-error')||{}).textContent || '',
  }));
  console.log('recording state:', JSON.stringify(recState));

  // 停止录音
  await page.evaluate(() => { const s = document.querySelector('.record-stop'); if (s) s.click(); });
  await new Promise(r => setTimeout(r, 6000));

  const msgs = await page.evaluate(() => Array.from(document.querySelectorAll('.msg-row.user')).map(m => m.innerText));
  console.log('--- user messages ---');
  console.log(JSON.stringify(msgs, null, 2));

  console.log('--- console logs ---');
  console.log(logs.slice(-12).join('\n'));
  await browser.close();
})();
