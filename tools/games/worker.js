/* Máy chơi thử game trên GitHub Actions: lấy game đang chờ ở xưởng game, để bot chơi hết các ván, gửi lại kết quả và ảnh chụp.
 * Cần X24_SERVER_URL, STUDIO_WORKER_KEY (cùng khoá với máy dựng phim). Mã game chỉ chạy trong trình duyệt, không có mạng ra ngoài. */
'use strict';
const fs = require('fs'), os = require('os'), path = require('path'), { execSync } = require('child_process'), { serve, test, weak } = require('./play.js');
const BASE = (process.env.X24_SERVER_URL || 'https://www.xanh24.com').replace(/\/$/, ''), KEY = process.env.STUDIO_WORKER_KEY || '', END = Date.now() + 290 * 60000, REST = 60000, IDLE = 75;   // IDLE: số phút đợi AI viết xong trước khi nghỉ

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
  let n = 0, idle = 0, ver = (await post('count')).ver, ref = null;          // ref: tốc độ của game mẫu trên chính máy này, để máy GitHub nhanh hay chậm không làm lệch điểm mượt
  while (Date.now() < END) {
    const now = await post('count').catch(() => ({ n: 0, busy: 1, ver }));
    if (now.ver !== ver) { ver = now.ver; ref = null; try { execSync('git fetch -q --depth 1 origin main && git reset -q --hard FETCH_HEAD', { cwd: path.join(__dirname, '../..'), stdio: 'inherit' }); } catch (e) { console.log('Web vừa lên bản mới mà không lấy được mã mới, để lượt sau'); break; } }
    const { job } = await post('next');
    if (!job) {      // GitHub chỉ gọi máy vài giờ một lần, nên còn game AI đang viết thì đợi luôn tại đây
      if (!now.busy || ++idle > IDLE) break;
      await new Promise(r => setTimeout(r, REST)); continue;
    }
    idle = 0;
    if (!/^[a-z0-9-]+$/.test(job.slug)) throw new Error('mã game lạ');
    const s = await serve({ [job.slug]: job.code }), b = await chromium.launch(), shots = {};
    let r;
    if (ref === null) try { const m = 'don-nha', s0 = await serve({ [m]: fs.readFileSync(path.join(__dirname, '../../web/games', m + '.js'), 'utf8') }); try { ref = ((await weak(b, s0.base, m, 5)) || {}).fps || 0; } finally { s0.close(); } console.log('Máy yếu giả lập, game mẫu:', ref, 'khung hình/giây'); } catch (e) { ref = 0; }
    try { r = await test(b, s.base, job.slug, job.levels, job.grow ? null : dir, job.grow ? job.from : 0); } finally { await b.close().catch(() => {}); s.close(); }
    for (const k of Object.keys(r.shots)) try { shots[k] = await upload(r.shots[k]); } catch (e) { console.log('Ảnh', k, e.message); }
    const d = await post('done', { id: job.id, grow: !!job.grow, from: job.from, to: job.levels, levels: r.levels, errors: r.errors, weak: r.weak && ref ? Object.assign({ ref }, r.weak) : null, info: r.info || {}, shots });
    console.log(`${job.title}${job.grow ? ' (mở thêm ván ' + job.from + '-' + job.levels + ')' : ''}: ${r.ok ? 'đạt' : 'chưa đạt'}, ${r.levels.filter(l => l.win).length}/${r.levels.length} ván → ${d.status}`); r.errors.forEach(e => console.log('   ', e)); n++;
  }
  console.log(`Đã chơi thử ${n} game`);
})().catch(e => { console.error(e.message); process.exit(1); });
