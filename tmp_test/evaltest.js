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
  const errs = [];
  page.on('pageerror', e => errs.push('PAGEERROR: ' + e.message));
  await page.goto('http://localhost:8080/', { waitUntil: 'networkidle2', timeout: 30000 });
  await new Promise(r => setTimeout(r, 2500));
  await page.evaluate(() => document.querySelector('.fab').click());
  await new Promise(r => setTimeout(r, 700));
  await page.evaluate(() => { document.querySelectorAll('.composer .icon-btn')[1].click(); });
  await new Promise(r => setTimeout(r, 3000));
  await page.evaluate(() => { const s = document.querySelector('.record-stop'); if (s) s.click(); });
  await new Promise(r => setTimeout(r, 7000));

  // 找到 eval 区域里真正的原生 input
  const info = await page.evaluate(() => {
    const box = document.querySelector('.eval-box');
    if (!box) return 'no eval-box';
    const inputs = box.querySelectorAll('input');
    return { count: inputs.length, types: Array.from(inputs).map(i => i.type + '|' + i.className) };
  });
  console.log('eval input info:', JSON.stringify(info));

  const handles = await page.$$('.eval-box input');
  if (handles.length) {
    await handles[0].click();
    await handles[0].type('我今日周身骨痛');
    await new Promise(r => setTimeout(r, 400));
    await page.evaluate(() => { document.querySelector('.eval-btn').click(); });
    await new Promise(r => setTimeout(r, 2500));
    const out = await page.evaluate(() => ({
      score: (document.querySelector('.eval-score')||{}).textContent || '(none)',
      details: Array.from(document.querySelectorAll('.eval-detail')).map(d => d.textContent),
      diff: Array.from(document.querySelectorAll('.diff-char')).map(d => d.textContent + ':' + d.className.replace('diff-char ','')),
    }));
    console.log('score:', out.score);
    console.log('details:', JSON.stringify(out.details, null, 1));
    console.log('diff:', JSON.stringify(out.diff));
  }
  console.log('errors:', errs.join('\n') || 'none');
  await browser.close();
})();
