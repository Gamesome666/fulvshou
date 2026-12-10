const puppeteer = require('puppeteer-core');
const path = require('path');
(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    headless: 'new',
    args: ['--no-sandbox','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream',
      `--use-file-for-fake-audio-capture=${path.resolve('tmp_test/fake_audio.wav')}`,
      '--autoplay-policy=no-user-gesture-required'],
  });
  const page = await browser.newPage();
  page.on('console', m => { const t=m.text(); if(!t.includes('API]')&&!t.includes('拉取')&&!t.includes('默认')) console.log('[c]', t); });
  page.on('pageerror', e => console.log('PAGEERROR:', e.message));
  page.on('requestfailed', r => console.log('REQFAIL:', r.url(), r.failure().errorText));
  await page.goto('http://localhost:8080/', { waitUntil: 'networkidle2', timeout: 30000 });
  await new Promise(r => setTimeout(r, 2500));
  await page.evaluate(() => document.querySelector('.fab').click());
  await new Promise(r => setTimeout(r, 700));
  await page.evaluate(() => { document.querySelectorAll('.composer .icon-btn')[1].click(); });
  await new Promise(r => setTimeout(r, 3000));
  await page.evaluate(() => { const s = document.querySelector('.record-stop'); if (s) s.click(); });
  await new Promise(r => setTimeout(r, 7000));

  const handles = await page.$$('.eval-box input');
  console.log('handles:', handles.length);
  await handles[0].click();
  await handles[0].type('我今日周身骨痛');
  await new Promise(r => setTimeout(r, 500));
  console.log('input value after type:', await page.evaluate(() => document.querySelector('.eval-box input').value));
  console.log('btn text:', await page.evaluate(() => document.querySelector('.eval-btn').textContent));
  await page.evaluate(() => { document.querySelector('.eval-btn').click(); });
  await new Promise(r => setTimeout(r, 3000));
  console.log('after click, eval-box html:', await page.evaluate(() => {
    const b = document.querySelector('.eval-box'); return b ? b.innerHTML.slice(0,600) : 'none';
  }));
  await browser.close();
})();
