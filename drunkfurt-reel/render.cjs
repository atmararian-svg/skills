// node render.cjs clips.json out.mp4 [--still t1,t2] [--fps 30] [--from a --to b]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path');
const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf('--' + n); return i >= 0 ? argv[i + 1] : d; };
const cfg = JSON.parse(fs.readFileSync(argv[0], 'utf8'));
const out = argv[1];
fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
const fps = Number(opt('fps', 30));
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files', '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1350 } });
  p.on('pageerror', e => console.error('[page]', e.message));
  await p.addInitScript(c => { window.CFG = c; }, cfg);
  await p.goto('file://' + path.join(__dirname, opt('page', 'index3d.html')));
  await p.waitForFunction(() => window.__loaded, null, { timeout: 120000 });
  await p.evaluate(() => window.__ready);
  const D = await p.evaluate(() => window.__duration);
  console.log('duration', D.toFixed(2));
  if (opt('still')) {
    for (const t of opt('still').split(',').map(Number)) {
      await p.evaluate(t => window.__seek(t), t);
      await p.screenshot({ path: `${out}-${t}.jpg`, type: 'jpeg', quality: 90 });
    }
    return b.close();
  }
  const a = Number(opt('from', 0)), z = Number(opt('to', D));
  const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '15', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const N = Math.round((z - a) * fps);
  for (let f = 0; f < N; f++) {
    await p.evaluate(t => window.__seek(t), a + f / fps);
    const buf = await p.screenshot({ type: 'jpeg', quality: 94 });
    if (!ff.stdin.write(buf)) await new Promise(ok => ff.stdin.once('drain', ok));
    if (f % 60 === 0) process.stdout.write(`\r${f}/${N}`);
  }
  ff.stdin.end();
  await new Promise(ok => ff.on('close', ok));
  console.log('\nwrote', out);
  await b.close();
})();
