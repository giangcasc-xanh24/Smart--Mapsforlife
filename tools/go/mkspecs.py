"""Sinh spec mẫu động cho 66 mẫu ảnh có sẵn (giữ nguyên id/key). Chạy: python3 mkspecs.py  -> specs.json
Cần: playwright + Chrome; render.js/fonts.css từ web/go. Kết quả deterministic (seed theo ảnh)."""
import json, os, subprocess, sys, time, shutil
from playwright.sync_api import sync_playwright
GEN_HTML = '''<!doctype html><meta charset=utf-8><link rel=stylesheet href="fonts.css"><script src="render.js"></script>
<script>window.gen=async function(jobs){await X24R.fontsReady();const out={},cache={};
for(const j of jobs){const k=j.pid;if(!cache[k]){const img=await X24R.loadImage(k+'.jpg');cache[k]=X24R.analyze(img)}
 const vs=X24R.variants(cache[k],j.copy,{tag:j.vt,n:6,src:'pid:'+j.pid,seed:+j.pid.slice(1)*3+1});out[j.id]=vs[j.idx%6]}
return out}</script>'''
H = os.environ.get('X24_FACTORY', '/tmp/g3/crm/factory'); WEB = os.environ.get('X24_WEB', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'web', 'go'))
W = '/tmp/mkspecs_w'; shutil.rmtree(W, ignore_errors=True); os.makedirs(W)
for f in ('render.js', 'fonts.css', 'fonts-poster.css'): shutil.copy(f'{WEB}/{f}', W)
for f in os.listdir(f'{H}/photos/clean'): shutil.copy(f'{H}/photos/clean/{f}', W)
open(f'{W}/g.html','w',encoding='utf-8').write(GEN_HTML)
d = json.load(open(f'{H}/templates.json', encoding='utf-8'))
VT = {'sang': 'morning', 'tinh': 'love', 'le': 'xmas'}
def copy_of(t):
    L = {l['k']: l['text'] for l in t['layers']}
    t1, t2, t3, sg = L.get('t1', ''), L.get('t2', ''), L.get('t3', ''), L.get('sig', '')
    if t3: title, sub = t1 + ('\n' + t2 if len(t2) <= 22 else ''), (t3 if len(t2) <= 22 else t2)
    elif len(t2) > 30: title, sub = t1, t2
    else: title, sub = (t1 + '\n' + t2).strip(), ''
    return {'title': title, 'sub': sub, 'sig': sg}
jobs, cnt = [], {}
for t in d['templates']:
    if t.get('kind') != 'photo': continue
    i = cnt.get(t['pid'], 0); cnt[t['pid']] = i + 1
    jobs.append({'id': t['id'], 'pid': t['pid'], 'idx': i, 'vt': VT.get(t['tag'], 'any'), 'copy': copy_of(t)})
srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8765', '-d', W], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox']); pg = b.new_page()
        pg.on('pageerror', lambda e: print('ERR', e)); pg.goto('http://localhost:8765/g.html')
        out = pg.evaluate('j=>gen(j)', jobs)
finally: srv.terminate()
for j in jobs:
    s = out[str(j['id'])]; s['text'] = j['copy']
json.dump({str(k): v for k, v in out.items()}, open(f'{H}/specs.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(out), 'specs')
