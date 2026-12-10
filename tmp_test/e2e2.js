const puppeteer = require('puppeteer-core');
const path = require('path');
(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: 'new',
    args: [
      '--no-sandbox',
      '--use-fake-ui-for-media-stream',
      '--use-fake-device-for-media-stream',
      `--use-file-for-fake-audio-capture=${path.resolve('tmp_test/fake_audio.wav')}`,
      '--autoplay-policy=no-user-gesture-required',
    ],
  });
  const page = await browser.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push('PAGEERROR: ' + e.message));
  await page.goto('http://localhost:8080/', { waitUntil: 'networkidle2', timeout: 30000 });
  await new Promise(r => setTimeout(r, 2500));
  await page.evaluate(() => document.querySelector('.fab').click());
  await new Promise(r => setTimeout(r, 700));

  await page.evaluate(() => { document.querySelectorAll('.composer .icon-btn')[1].click(); });
  await new Promise(r => setTimeout(r, 3000));
  const rec = await page.evaluate(() => ({
    bar: !!document.querySelector('.record-bar'),
    wave: document.querySelector('.wave-fill') ? document.querySelector('.wave-fill').style.width : 'none',
  }));
  console.log('recording:', JSON.stringify(rec));

  await page.evaluate(() => { const s = document.querySelector('.record-stop'); if (s) s.click(); });
  await new Promise(r => setTimeout(r, 8000));

  const out = await page.evaluate(() => {
    const user = document.querySelector('.msg-row.user');
    const assistant = document.querySelector('.msg-row.assistant');
    return {
      userText: user ? user.innerText : '(none)',
      candChips: Array.from(document.querySelectorAll('.cand-chip')).map(c => c.innerText),
      assistantText: assistant ? assistant.innerText.slice(0, 220) : '(none)',
      steps: Array.from(document.querySelectorAll('.step-row')).map(s => s.innerText.replace(/\n/g,' ')).slice(0,8),
    };
  });
  console.log('--- USER BUBBLE ---'); console.log(out.userText);
  console.log('--- CANDIDATES ---'); console.log(JSON.stringify(out.candChips));
  console.log('--- STEPS ---'); console.log(JSON.stringify(out.steps, null, 1));
  console.log('--- ERRORS ---'); console.log(errs.join('\n') || 'none');
  await browser.close();
})();
