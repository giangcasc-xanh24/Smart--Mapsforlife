#!/usr/bin/env python3
"""Xuất mẫu động Xanh24 Go! ra MP4 / WebP động / GIF (dùng cho màn hình ngoài trời, Zalo, tải về).
Dùng chính web/go/render.js trong Chrome không đầu → hình giống hệt trên web và ở trạm.

  python3 tools/go/render_video.py --spec specs.json --ids 187,193 --out out/ --photos factory/photos/clean
  python3 tools/go/render_video.py --api https://www.xanh24.com --ids 50001 --out out/        # mẫu do /go/studio tạo
Tuỳ chọn: --w 720 (rộng px, mặc định 720) --fps 30 --formats mp4,webp,gif --a Minh --b Lan
Cần: playwright (+ Chrome), ffmpeg. Không cần mạng khi dùng --spec + --photos."""
import argparse, base64, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
WEB = os.path.join(ROOT, 'web', 'go')
ap = argparse.ArgumentParser()
ap.add_argument('--spec', help='JSON: một spec, danh sách, hoặc {id: spec}')
ap.add_argument('--api', help='URL gốc (lấy mẫu từ /api/public/go/templates và ảnh từ /api/public/go/asset)')
ap.add_argument('--ids', default='', help='id mẫu, cách nhau dấu phẩy (trống = tất cả)')
ap.add_argument('--photos', default='', help='thư mục ảnh pNN.jpg cho nguồn pid:')
ap.add_argument('--out', default='out'); ap.add_argument('--w', type=int, default=720); ap.add_argument('--fps', type=int, default=30)
ap.add_argument('--formats', default='mp4,webp,gif'); ap.add_argument('--a', default='Minh'); ap.add_argument('--b', default='Lan')
ap.add_argument('--chrome', default=os.environ.get('CHROME', '/usr/bin/google-chrome'))
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)

def sub(x): return str(x or '').replace('{a}', A.a).replace('{b}', A.b)
specs = {}
if A.spec:
    d = json.load(open(A.spec, encoding='utf-8'))
    d = d if isinstance(d, dict) and 'src' not in d else ({'spec': d} if isinstance(d, dict) else {str(i): s for i, s in enumerate(d)})
    specs.update({str(k): v for k, v in d.items()})
if A.api:
    j = json.load(urllib.request.urlopen(A.api.rstrip('/') + '/api/public/go/templates'))
    specs.update({str(t['id']): t['spec'] for t in j['items']})
ids = [x for x in A.ids.split(',') if x] or list(specs)
W = tempfile.mkdtemp(prefix='x24v_'); shutil.copy(f'{WEB}/render.js', W); shutil.copy(f'{WEB}/fonts.css', W); shutil.copy(f'{WEB}/fonts-poster.css', W)
def local_src(s):
    m = re.match(r'^pid:(p\d+)$', s)
    if m:
        for ext in ('jpg', 'png', 'webp'):
            f = os.path.join(A.photos, f'{m.group(1)}.{ext}')
            if os.path.exists(f): n = f'{m.group(1)}.{ext}'; shutil.copy(f, os.path.join(W, n)); return n
        sys.exit(f'Không thấy ảnh {s} trong --photos')
    m = re.match(r'^asset:([0-9a-f-]{36})$', s)
    if m:
        if not A.api: sys.exit('Nguồn asset: cần --api')
        n = m.group(1) + '.img'; open(os.path.join(W, n), 'wb').write(urllib.request.urlopen(f'{A.api.rstrip("/")}/api/public/go/asset/{m.group(1)}').read()); return n
    return s
open(os.path.join(W, 'p.html'), 'w').write('<!doctype html><meta charset=utf-8><link rel=stylesheet href="fonts.css"><script src="render.js"></script><body style="margin:0"><canvas id=c></canvas>')
srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8766', '-d', W], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
fm = [f for f in A.formats.split(',') if f]
try:
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=A.chrome, args=['--no-sandbox']); pg = br.new_page(); pg.goto('http://localhost:8766/p.html')
        for tid in ids:
            sp = json.loads(json.dumps(specs[tid])); sp['src'] = local_src(sp['src'])
            ratio = [float(x) for x in sp.get('ratio', '9/16').split('/')]; Wd = A.w; Hd = int(round(Wd * ratio[1] / ratio[0] / 2) * 2); Wd -= Wd % 2
            tx = {k: sub(v) for k, v in (sp.get('text') or {}).items()}; dur = sp.get('dur', 10); n = int(dur * A.fps)
            fr = os.path.join(W, 'f_' + tid); os.makedirs(fr, exist_ok=True)
            pg.evaluate('([w,h])=>{const c=document.getElementById("c");c.width=w;c.height=h}', [Wd, Hd])
            for i in range(n):
                u = pg.evaluate('async ([sp,t,tx])=>{await X24R.frameTo(document.getElementById("c"),sp,t,tx);return document.getElementById("c").toDataURL("image/jpeg",.94)}', [sp, i / A.fps, tx])
                open(f'{fr}/{i:04d}.jpg', 'wb').write(base64.b64decode(u.split(',')[1]))
            src = f'{fr}/%04d.jpg'; base = os.path.join(A.out, f'mau-{tid}')
            if 'mp4' in fm: subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(A.fps), '-i', src, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', base + '.mp4'], check=True)
            if 'webp' in fm: subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(A.fps), '-i', src, '-vf', f'fps=15,scale={min(Wd, 360)}:-2', '-c:v', 'libwebp_anim', '-q:v', '60', '-loop', '0', base + '.webp'], check=True)
            if 'gif' in fm: subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(A.fps), '-i', src, '-vf', f'fps=12,scale={min(Wd, 320)}:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4', '-loop', '0', base + '.gif'], check=True)
            shutil.rmtree(fr); print('OK', tid, [f for f in fm])
finally: srv.terminate(); shutil.rmtree(W, ignore_errors=True)
