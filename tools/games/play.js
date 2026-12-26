/* Máy chơi thử game: mở game bằng Chromium, để bot() trong game tự chơi từng ván, ghi lỗi, tốc độ khung hình và chụp ảnh.
 * Dùng chung cho máy dựng (worker.js) và chạy tay: node tools/games/play.js <mã game> [số ván] [thư mục ảnh] */
'use strict';
const fs = require('fs'), http = require('http'), path = require('path');
const WEB = path.join(__dirname, '../../web'), VIEW = { width: 390, height: 844 };
const MIME = { '.js': 'text/javascript;charset=utf-8', '.webp': 'image/webp', '.woff2': 'font/woff2' };

/** Máy chủ nhỏ trên máy dựng: chỉ có khung, ảnh và mã game đang thử; trang game không gọi được ra ngoài. */
function serve(codes) {
  const CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'none'";
  const s = http.createServer((q, r) => {
    const u = new URL(q.url, 'http://x'), m = u.pathname.match(/^\/khung\/([a-z0-9-]+)$/), k = u.pathname.match(/^\/ma\/([a-z0-9-]+)\.js$/);
    r.setHeader('content-security-policy', CSP);
    if (m) { r.setHeader('content-type', 'text/html;charset=utf-8'); return r.end(`<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body><script src="/games/kit.js"></script><script src="/ma/${m[1]}.js"></script>`); }
    if (k && codes[k[1]] != null) { r.setHeader('content-type', MIME['.js']); return r.end(codes[k[1]]); }
    const f = path.normalize(path.join(WEB, u.pathname));
    if (!f.startsWith(path.join(WEB, 'games') + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) { r.statusCode = 404; return r.end(); }
    r.setHeader('content-type', MIME[path.extname(f)] || 'application/octet-stream'); fs.createReadStream(f).pipe(r);
  });
  return new Promise(ok => s.listen(0, '127.0.0.1', () => ok({ base: `http://127.0.0.1:${s.address().port}`, close: () => s.close() })));
}

async function open(browser, base, slug, qs) {
  const page = await browser.newPage({ viewport: VIEW, deviceScaleFactor: 2, hasTouch: true }), errs = [];
  page.on('pageerror', e => errs.push(String(e.message).slice(0, 300)));
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 300)); });
  await page.goto(`${base}/khung/${slug}${qs || ''}`);
  await page.waitForFunction(() => window.__x24 && window.__x24.ready, null, { timeout: 25000 });
  return { page, errs };
}

/** Chơi thử `levels` ván. Trả về {ok, levels:[{n, win, stars, sec, fps, why}], errors, shots:{home, v1, v3, v5}} */
async function test(browser, base, slug, levels, shotDir, from) {
  const out = { ok: false, levels: [], errors: [], shots: {} }, add = a => a.forEach(e => { if (!out.errors.includes(e) && out.errors.length < 12) out.errors.push(e); });
  const shot = async (page, k) => { if (!shotDir) return; const f = path.join(shotDir, `${slug}-${k}.jpg`); await page.screenshot({ path: f, type: 'jpeg', quality: 82 }); out.shots[k] = f; };
  let page, errs;
  try { ({ page, errs } = await open(browser, base, slug)); await page.waitForTimeout(500); await shot(page, 'home'); add(errs); out.info = await page.evaluate(() => window.__x24.info || {}); await page.close(); }
  catch (e) { add([`không mở được game: ${String(e.message).split('\n')[0]}`]); if (errs) add(errs); if (page) await page.close().catch(() => {}); return out; }
  const snap = n => levels <= 5 ? n % 2 : n === 1 || n % 10 === 0;       // ảnh ván 1, 3, 5; bản đủ ván thì 1, 10, 20, 30
  /** Ảnh ván lấy ở đầu ván, đúng lúc người chơi nhìn thấy bàn chơi đầy đủ. Chụp lúc bot đang chơi nhanh thì hay trúng cuối ván, bàn đã trống, AI chấm oan. */
  const early = async n => {
    const { page, errs } = await open(browser, base, slug);
    try {
      await page.evaluate(n => { const st = {}; for (let i = 1; i < n; i++) st[i] = 3; postMessage({ x24g: 1, k: 'init', s: { save: { lv: n, st, hd: 1 }, bal: 0, prices: {}, max: 99 } }, '*'); }, n);
      await page.waitForTimeout(500); await page.click('#km .go:not(.tb)', { timeout: 4000 }); await page.waitForTimeout(2800); await shot(page, 'v' + n); add(errs); return 1;
    } catch (e) { return 0; } finally { await page.close().catch(() => {}); }
  };
  let bad = 0;
  for (let n = from || 1; n <= levels && bad < 4; n++) {      // hỏng 4 ván là đủ biết chưa đạt, khỏi thử nốt
    let r = null, mid = shotDir && snap(n) ? await early(n).catch(() => 0) : 0, tries = 0;
    do { r = null; tries++; try {        // đấu với máy có lúc thua: cho chơi lại tối đa 3 lần như người thật
      ({ page, errs } = await open(browser, base, slug, `?bot=1&lv=${n}&fast=3`));
      const f0 = await page.evaluate(() => window.__x24.frames || 0), t0 = Date.now();
      while (Date.now() - t0 < 100000) {
        await page.waitForTimeout(250);
        const s = await page.evaluate(() => ({ r: window.__x24.results[0] || null, f: window.__x24.frames || 0, e: window.__x24.errors.length }));
        if (!mid && Date.now() - t0 > 2200 && !s.r && snap(n)) { mid = 1; await shot(page, 'v' + n); }
        r = s.r && Object.assign({ fps: Math.round((s.f - f0) / ((Date.now() - t0) / 1000)) }, s.r);
        if (r || s.e > 5) break;
      }
      if (!mid && snap(n)) await shot(page, 'v' + n);
      add(errs); add(await page.evaluate(() => window.__x24.errors));
      if (r) Object.assign(r, await page.evaluate(() => { const p95 = a => a.length ? a.slice().sort((x, y) => x - y)[Math.floor(a.length * .95)] : 0, w = window.__x24; return { work: +p95(w.work).toFixed(1), jank: w.gap.length ? Math.round(100 * w.gap.filter(g => g > 50).length / w.gap.length) : 0, fb: w.fb }; }));
    } catch (e) { add([`ván ${n}: ${String(e.message).split('\n')[0]}`]); }
    if (page && r && !r.win && tries < 3) await page.close().catch(() => {}); } while (r && !r.win && tries < 3);
    out.levels.push(r ? { n, win: r.win, tries, stars: r.stars, sec: r.t, fps: r.fps, work: r.work, jank: r.jank, fb: r.fb, why: r.why } : { n, win: false, why: 'máy chơi 100 giây chưa xong ván' });
    if (!r || !r.win) bad++;
    if (page) await page.close().catch(() => {});
  }
  if (!from && !out.errors.length && bad < 4) try { out.weak = await weak(browser, base, slug, levels); } catch (e) { console.log('Đo máy yếu:', String(e.message).split('\n')[0]); }
  out.ok = !out.errors.length && out.levels.every(l => l.win);
  return out;
}

/** Đo độ mượt trên máy yếu giả lập (CPU chậm 6 lần) ở ván đông vật thể nhất, tốc độ chơi thật. */
async function weak(browser, base, slug, level) {
  const { page } = await open(browser, base, slug, `?bot=1&lv=${level}&fast=1&weak=1`), cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 6 });
  await page.waitForTimeout(3500);        // để khung game kịp tự chỉnh độ nét
  await page.evaluate(() => { window.__x24.work.length = window.__x24.gap.length = 0; });
  await page.waitForTimeout(5000);
  const r = await page.evaluate(() => { const w = window.__x24, s = a => a.slice().sort((x, y) => x - y), q = (a, p) => a.length ? s(a)[Math.floor((a.length - 1) * p)] : 0, t = w.gap.reduce((a, b) => a + b, 0);
    return { fps: t ? Math.round(1000 * w.gap.length / t) : 0, jank: w.gap.length ? Math.round(1000 * w.gap.filter(g => g > 34).length / w.gap.length) / 10 : 100, work: +q(w.work, .95).toFixed(1), n: w.gap.length }; });
  await page.close();
  return r.n >= 20 ? r : null;            // ván kết thúc quá sớm hoặc máy quá tải: bỏ phép đo
}

module.exports = { serve, test, open, weak };
if (require.main === module) (async () => {
  const [, , slug, n, dir] = process.argv, { chromium } = require('playwright');
  const s = await serve({ [slug]: fs.readFileSync(path.join(WEB, 'games', slug + '.js'), 'utf8') }), b = await chromium.launch();
  const r = await test(b, s.base, slug, +n || 5, dir); console.log(slug, r.ok ? 'ĐẠT' : 'CHƯA ĐẠT'); console.log('   máy yếu', JSON.stringify(r.weak)); r.levels.forEach(l => console.log('  ', JSON.stringify(l))); if (r.errors.length) console.log(r.errors);
  await b.close(); s.close(); process.exit(r.ok ? 0 : 1);
})();
