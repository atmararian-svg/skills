// Virtual-time capture of the site: node cap.cjs plan.json outdir
// plan: {w,h,dpr,fps,shootEvery, steps:[{wait:s}|{click:sel}|{key:'d'}|{scroll:px,over:s}|{to:y,over:s}|{mark:name}]}
const { chromium } = require('playwright');
const fs = require('fs');
const plan = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = process.argv[3]; fs.mkdirSync(out, { recursive: true });
const fps = plan.fps || 30, dt = 1000 / fps; let every = plan.shootEvery ?? 1;

const VCLOCK = () => {
  let vt = 0; const base = 1766000000000;
  const rafs = new Map(); let rid = 0;
  const timers = new Map(); let tid = 0;
  const _pn = performance.now.bind(performance);
  performance.now = () => vt;
  Date.now = () => base + vt;
  const _D = Date;
  window.Date = class extends _D { constructor(...a) { if (a.length) super(...a); else super(base + vt); } static now() { return base + vt; } };
  window.requestAnimationFrame = (cb) => { rafs.set(++rid, cb); return rid; };
  window.cancelAnimationFrame = (id) => rafs.delete(id);
  window.setTimeout = (cb, ms = 0, ...a) => { timers.set(++tid, { at: vt + Math.max(0, ms), cb, a }); return tid; };
  window.setInterval = (cb, ms = 0, ...a) => { const id = ++tid; timers.set(id, { at: vt + Math.max(1, ms), cb, a, every: Math.max(1, ms) }); return id; };
  window.clearTimeout = window.clearInterval = (id) => timers.delete(id);
  window.__advance = (ms) => {
    const target = vt + ms;
    // timers due within this step, in order
    for (let guard = 0; guard < 1000; guard++) {
      let best = null, bid = null;
      for (const [id, t] of timers) if (t.at <= target && (!best || t.at < best.at)) { best = t; bid = id; }
      if (!best) break;
      vt = Math.max(vt, best.at);
      if (best.every) best.at += best.every; else timers.delete(bid);
      try { typeof best.cb === 'function' ? best.cb(...best.a) : eval(best.cb); } catch (e) { console.error(e); }
    }
    vt = target;
    for (const a of document.getAnimations()) { try { if (a.playState !== 'finished') { a.pause(); a.currentTime = (a.currentTime || 0) + ms; } } catch (e) {} }
    const q = [...rafs]; rafs.clear();
    for (const [, cb] of q) { try { cb(vt); } catch (e) { console.error(e); } }
    for (const v of document.querySelectorAll('video')) { try { v.pause(); v.currentTime = (v.currentTime || 0) + ms / 1000; } catch (e) {} }
    return vt;
  };
};

(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const ctx = await b.newContext({ viewport: { width: plan.w || 1440, height: plan.h || 900 }, deviceScaleFactor: plan.dpr || 1 });
  const p = await ctx.newPage();
  p.on('pageerror', (e) => console.error('[page]', e.message));
  await p.addInitScript(VCLOCK);
  await p.goto(plan.url || 'https://drunkfurt.arianatmar.com/', { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
  await p.mouse.move((plan.w || 1440) / 2, (plan.h || 900) / 2);
  let frame = 0, shot = 0; const marks = [];
  const t0 = Date.now();
  const tick = async (wheel = 0) => {
    if (wheel) await p.mouse.wheel(0, wheel);
    await p.evaluate((ms) => window.__advance(ms), dt);
    if (every > 0 && frame % every === 0) {
      await p.screenshot({ path: `${out}/f${String(shot).padStart(5, '0')}.jpg`, type: 'jpeg', quality: plan.q || 92 });
      shot++;
    }
    frame++;
    if (frame % 30 === 0) process.stdout.write(`\rframe ${frame} (${((Date.now() - t0) / frame).toFixed(0)} ms/frame) y=${await p.evaluate(() => Math.round(scrollY))}   `);
  };
  for (const s of plan.steps) {
    if (s.mark) { marks.push({ name: s.mark, frame, shot, t: frame / fps }); continue; }
    if (s.click) { const el = await p.$(s.click); if (el) { const bb = await el.boundingBox(); if (bb) { await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 4 }); await p.mouse.down(); await p.mouse.up(); } else await el.evaluate(e => e.click()); console.log('\nclicked', s.click, !!bb); } else console.log('\nno', s.click); continue; }
    if (s.move) { await p.mouse.move(s.move[0], s.move[1], { steps: 3 }); continue; }
    if (s.key) { await p.keyboard.press(s.key); continue; }
    if (s.keys) { const n = Math.round(s.for * fps), k = Math.max(1, Math.round(s.every * fps)); for (let i = 0; i < n; i++) { if (i % k === 0) { await p.keyboard.down(s.keys); } if (i % k === 2) { await p.keyboard.up(s.keys); } await tick(); } await p.keyboard.up(s.keys); continue; }
    if (s.every != null && s.setEvery) { continue; }
    if (s.shootEvery) { every = s.shootEvery; continue; }
    if (s.wait) { for (let i = 0; i < Math.round(s.wait * fps); i++) await tick(); continue; }
    if (s.scroll != null || s.to != null) {
      const n = Math.max(1, Math.round(s.over * fps));
      const dist = s.scroll != null ? s.scroll : s.to - (await p.evaluate(() => scrollY));
      // ease-in-out wheel distribution
      let sent = 0;
      for (let i = 1; i <= n; i++) {
        const k = i / n, e = s.linear ? k : k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        const want = Math.round(dist * e); await tick(want - sent); sent = want;
      }
    }
  }
  fs.writeFileSync(`${out}/marks.json`, JSON.stringify({ fps: fps / every, marks, frames: shot }, null, 1));
  console.log(`\ndone: ${shot} shots, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  await b.close();
})();
