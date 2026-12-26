/* Máy chơi thử game trên GitHub Actions: lấy game đang chờ ở xưởng game, để bot chơi hết các ván, gửi lại kết quả và ảnh chụp.
 * Cần X24_SERVER_URL, STUDIO_WORKER_KEY (cùng khoá với máy dựng phim). Mã game chỉ chạy trong trình duyệt, không có mạng ra ngoài. */
'use strict';
const fs = require('fs'), os = require('os'), path = require('path'), { serve, test, weak } = require('./play.js');
const BASE = (process.env.X24_SERVER_URL || 'https://www.xanh24.com').replace(/\/$/, ''), KEY = process.env.STUDIO_WORKER_KEY || '', END = Date.now() + 45 * 60000;

async function post(p, body) {
  const r = await fetch(`${BASE}/api/public/games-studio/worker/${p}`, { method: 'POST', headers: { authorization: `Bearer ${KEY}`, 'content-type': 'application/json' }, body: JSON.stringify(body || {}), signal: AbortSignal.timeout(60000) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`${p}: ${r.status} ${j.error || ''}`);
  return j;
}
async function upload(f) {
  const data = fs.readFileSync(f), t = await post('ticket', { filename: path.basename(f), size: data.length });
  const r = await fetch(t.upload_url, { method: 'PUT', headers: { 'content-type': t.content_type, 'x-upsert': 'false' }, body: data });
  if (!r.ok) throw new Error('tải ảnh ' + r.status);
  return t.url;
}

(async () => {
  const { chromium } = require('playwright'), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'x24g-'));
  let n = 0, ref = null;          // ref: tốc độ của game mẫu trên chính máy này, để máy GitHub nhanh hay chậm không làm lệch điểm mượt
  while (Date.now() < END) {
    const { job } = await post('next');
    if (!job) break;
    if (!/^[a-z0-9-]+$/.test(job.slug)) throw new Error('mã game lạ');
    const s = await serve({ [job.slug]: job.code }), b = await chromium.launch(), shots = {};
    let r;
    if (ref === null) try { const m = 'don-nha', s0 = await serve({ [m]: fs.readFileSync(path.join(__dirname, '../../web/games', m + '.js'), 'utf8') }); try { ref = ((await weak(b, s0.base, m, 5)) || {}).fps || 0; } finally { s0.close(); } console.log('Máy yếu giả lập, game mẫu:', ref, 'khung hình/giây'); } catch (e) { ref = 0; }
    try { r = await test(b, s.base, job.slug, job.levels, dir); } finally { await b.close().catch(() => {}); s.close(); }
    for (const k of Object.keys(r.shots)) try { shots[k] = await upload(r.shots[k]); } catch (e) { console.log('Ảnh', k, e.message); }
    const d = await post('done', { id: job.id, levels: r.levels, errors: r.errors, weak: r.weak && ref ? Object.assign({ ref }, r.weak) : null, info: r.info || {}, shots });
    console.log(`${job.title}: ${r.ok ? 'đạt' : 'chưa đạt'}, ${r.levels.filter(l => l.win).length}/${job.levels} ván → ${d.status}`); r.errors.forEach(e => console.log('   ', e)); n++;
  }
  console.log(`Đã chơi thử ${n} game`);
})().catch(e => { console.error(e.message); process.exit(1); });
