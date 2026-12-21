const { chromium } = require('playwright'); const fs = require('fs');
(async () => { const b = await chromium.launch({ args: ['--allow-file-access-from-files'] }); const p = await b.newPage();
p.on('pageerror', e => console.log('ERR', e.message));
await p.goto('file://' + __dirname + '/tex.html'); await p.waitForFunction(() => window.out, null, { timeout: 60000 });
fs.writeFileSync('assets/tex-new.png', Buffer.from((await p.evaluate(() => window.out)).split(',')[1], 'base64')); await b.close(); })();
