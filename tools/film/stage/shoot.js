// Quay từng khung hình của stage/page.html bằng trình duyệt ẩn: node shoot.js <thư mục tập> [giây giây …]
// Không có tham số giây → quay trọn tập thành part0..N.mp4 (nhiều trang song song); có → chỉ chụp các mốc đó ra t_<giây>.jpg
const {chromium} = require('playwright'), fs = require('fs'), path = require('path'), http = require('http'), os = require('os'), {spawn} = require('child_process');
(async () => {
  const dir = process.argv[2], secs = process.argv.slice(3), tl = JSON.parse(fs.readFileSync(dir + '/tl.json')), job = JSON.parse(fs.readFileSync(dir + '/job.json'));
  const TY = {html: 'text/html; charset=utf-8', jpg: 'image/jpeg', webp: 'image/webp', json: 'application/json', woff2: 'font/woff2'};
  const srv = http.createServer((q, s) => {
    const p = decodeURIComponent(q.url.split('?')[0]), root = p.startsWith('/mai/') ? process.env.MAI_DIR : p.startsWith('/kho/') ? process.env.LINH_DIR : p.startsWith('/tap/') ? dir : __dirname, f = path.join(root, /^\/(mai|tap|kho)\//.test(p) ? p.slice(4) : p);
    if (!f.startsWith(path.resolve(root))) { s.statusCode = 403; return s.end(); }
    fs.readFile(f, (e, b) => { if (e) { s.statusCode = 404; return s.end(); } s.setHeader('content-type', TY[f.split('.').pop()] || 'application/octet-stream'); s.end(b); });
  }).listen(0, '127.0.0.1');
  await new Promise(r => srv.once('listening', r));
  const b = await chromium.launch(), url = `http://127.0.0.1:${srv.address().port}/page.html`, errs = [];
  const mk = async () => { const p = await b.newPage(); p.on('pageerror', e => errs.push(e.message)); await p.goto(url); await p.evaluate(([a, j]) => init(a, j), [tl, job]); return p; };
  const buf = s => Buffer.from(s.slice(23), 'base64');
  try {
    if (secs.length) { const p = await mk(); for (const t of secs) fs.writeFileSync(`${dir}/t_${t}.jpg`, buf(await p.evaluate(f => shot(f), Math.round(t * 30)))); }
    else {
      const N = Math.round(tl.T * 30), K = Math.min(4, os.cpus().length);
      await Promise.all([...Array(K)].map(async (_, k) => {
        const p = await mk(), a = Math.floor(N * k / K), z = Math.floor(N * (k + 1) / K);
        const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', '30', '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', '-threads', '1', `${dir}/part${k}.mp4`], {stdio: ['pipe', 'inherit', 'inherit']});
        const done = new Promise((r, x) => ff.on('close', c => c ? x(new Error('ffmpeg ' + c)) : r()));
        for (let f = a; f < z; f++) if (!ff.stdin.write(buf(await p.evaluate(f => shot(f), f)))) await new Promise(r => ff.stdin.once('drain', r));
        ff.stdin.end(); await done;
      }));
    }
    if (errs.length) throw new Error(errs[0]);
  } finally { await b.close(); srv.close(); }
})().catch(e => { console.error(e); process.exit(1); });
