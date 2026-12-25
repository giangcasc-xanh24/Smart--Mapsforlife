/* Dẫn đường từng chỗ rẽ trên bản đồ Xanh24: theo vị trí thật, đọc trước mỗi chỗ rẽ, đi lạc thì tìm lại đường, tới nơi thì báo.
 * Phần tính toán (Track) không dính trình duyệt, kiểm tra ở tests/test_x24_nav.py. */
const R = 6371000, rad = Math.PI / 180;
export function dist(a, b) { // [lng, lat]
  const y = (b[1] - a[1]) * rad, x = (b[0] - a[0]) * rad * Math.cos((a[1] + b[1]) / 2 * rad);
  return Math.hypot(x, y) * R;
}
export function near(m) { return m < 995 ? `${Math.max(10, Math.round(m / 10) * 10)} mét` : `${(m / 1000).toFixed(1).replace('.0', '').replace('.', ',')} cây số`; }
const low = (s) => s.charAt(0).toLowerCase() + s.slice(1);

export class Track {
  constructor(route, mode) {
    this.foot = mode === 'foot'; this.line = route.geometry.coordinates; this.dur = route.duration;
    this.cum = [0]; for (let i = 1; i < this.line.length; i++) this.cum.push(this.cum[i - 1] + dist(this.line[i - 1], this.line[i]));
    this.total = this.cum[this.cum.length - 1] || 1;
    let from = 0;
    this.steps = (route.steps || []).filter(s => s.location).map(s => { const p = this.snap(s.location, from, Infinity); from = p.d; return { text: s.text, type: s.type, modifier: s.modifier || '', at: s.type === 'arrive' ? this.total : p.d }; });
    this.d = 0; this.lost = 0; this.said = new Set(); this.done = false;
  }
  /** Chiếu một điểm lên tuyến, chỉ xét đoạn từ mét thứ lo tới hi. */
  snap(p, lo, hi) {
    const k = Math.cos(p[1] * rad); let best = { off: Infinity, d: lo, brg: 0, pt: p };
    for (let i = 1; i < this.line.length; i++) {
      if (this.cum[i] < lo || this.cum[i - 1] > hi) continue;
      const a = this.line[i - 1], b = this.line[i], ax = (a[0] - p[0]) * k, ay = a[1] - p[1], dx = (b[0] - a[0]) * k, dy = b[1] - a[1], L = dx * dx + dy * dy;
      const t = L ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L)) : 0, off = Math.hypot(ax + t * dx, ay + t * dy) * rad * R, d = this.cum[i - 1] + t * (this.cum[i] - this.cum[i - 1]);
      if (d < lo - 1) continue;
      if (off < best.off - .5) best = { off, d, brg: (Math.atan2(dx, dy) / rad + 360) % 360, pt: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])] };
    }
    return best;
  }
  /** Có vị trí mới. Trả về {next, left, rest, time, say, lost, done, brg, pt}: lost = đã đi khỏi tuyến, cần tìm đường lại. */
  move(p, acc) {
    const wide = Math.max(40, Math.min(acc || 0, 100) * 1.3);
    let s = this.snap(p, Math.max(0, this.d - 40), this.d + 400); // tìm quanh chỗ vừa đi trước, để đường vòng gần nhau không nhảy lung tung
    if (s.off > wide) { const w = this.snap(p, 0, Infinity); if (w.off <= wide) s = w; }
    const off = s.off > wide; this.lost = off ? this.lost + 1 : 0;
    if (!off) this.d = s.d;
    const rest = Math.max(0, this.total - this.d), out = { rest, time: this.dur * rest / this.total, brg: s.brg, pt: off ? p : s.pt, off, lost: this.lost >= 4, say: '', done: false };
    const i = this.steps.findIndex(x => x.type !== 'depart' && x.at > this.d + 8), n = i < 0 ? this.steps[this.steps.length - 1] : this.steps[i];
    out.next = n || null; out.left = n ? Math.max(0, n.at - this.d) : rest;
    if (!off && !this.done && (rest < (this.foot ? 20 : 30) || dist(p, this.line[this.line.length - 1]) < 20)) { this.done = out.done = true; out.say = 'Tới nơi rồi ạ'; return out; }
    if (n && !off && !this.done && n.type !== 'arrive') {
      const [far, close] = this.foot ? [80, 20] : [300, 60], say = (k) => { if (this.said.has(i + k)) return false; this.said.add(i + k); return true; };
      if (out.left <= close) { if (say('c')) { this.said.add(i + 'f'); out.say = n.text; } }
      else if (out.left <= far) { if (say('f')) out.say = `Còn ${near(out.left)}, ${low(n.text)}`; }
      else if (say('g') && out.left > far * 1.6) out.say = `Đi thẳng ${near(out.left)}`;
    }
    return out;
  }
}
const TURN = { left: '↰', right: '↱', 'slight left': '↖', 'slight right': '↗', 'sharp left': '↲', 'sharp right': '↳', uturn: '↶', straight: '↑' };
const mins = (s) => { const m = Math.max(1, Math.round(s / 60)); return m < 60 ? `${m} phút` : `${Math.floor(m / 60)} giờ ${m % 60} phút`; };

let speaker = null; // web/js/mai-speak.js, chỉ tải khi bắt đầu dẫn đường
function say(text) {
  if (window.X24App) return window.X24App.say(text);
  if (!speaker) speaker = window.MaiSpeak ? Promise.resolve() : new Promise((ok, no) => { const s = document.createElement('script'); s.src = '/js/mai-speak.js'; s.onload = ok; s.onerror = no; document.head.appendChild(s); });
  speaker.then(() => window.MaiSpeak.say(text, 'vi', {})).catch(() => { });
}
/** o: {map, route, mode, name, reroute(from) → route, draw(route), onExit()} */
export function startNav(o) {
  if (window.MaiSpeak) window.MaiSpeak.prime(); else if (!window.X24App) say(' ');
  const { map } = o; let tr = new Track(o.route, o.mode), busy = false, last = '', follow = true, wl = null, at = 0, quit = false, seen = 0;
  const box = document.createElement('div'); box.className = 'nav'; box.innerHTML = `<div class="nav-top"><span class="nav-ic" aria-hidden="true">↑</span><div><b id="nvD"></b><span id="nvT" role="status">Đang bắt vị trí…</span></div></div>
    <button class="nav-c" id="nvC" hidden>Về chỗ tôi</button>
    <div class="nav-bot"><div><b id="nvR"></b><small id="nvE"></small></div><button id="nvS">Nghe lại</button><button id="nvX" class="x">Dừng</button></div>`;
  document.body.appendChild(box); document.body.classList.add('navon');
  const $ = (id) => box.querySelector('#' + id);
  const el = document.createElement('div'); el.className = 'nav-me'; el.innerHTML = '<i></i>';
  const me = new maplibregl.Marker({ element: el }); let on = false;
  const awake = () => { try { navigator.wakeLock?.request('screen').then(w => { if (quit) w.release(); else wl = w; }, () => { }); } catch (e) { } };
  const vis = () => { if (!document.hidden) awake(); }; awake(); document.addEventListener('visibilitychange', vis);
  if (window.X24App) window.X24App.keep(true);
  const drag = () => { follow = false; $('nvC').hidden = false; }; map.on('dragstart', drag);
  const speak = (t) => { last = t; say(t); };
  $('nvC').onclick = () => { follow = true; $('nvC').hidden = true; seen = 0; };
  $('nvS').onclick = () => say(last || $('nvT').textContent);
  const stop = () => {
    if (quit) return; quit = true; navigator.geolocation.clearWatch(id); clearInterval(tick); map.off('dragstart', drag); document.removeEventListener('visibilitychange', vis);
    try { wl?.release(); } catch (e) { } if (window.X24App) window.X24App.keep(false); else window.MaiSpeak?.stop();
    me.remove(); box.remove(); document.body.classList.remove('navon'); map.easeTo({ padding: { top: 0, bottom: 0, left: 0, right: 0 }, duration: 0 }); o.onExit();
  };
  $('nvX').onclick = stop;
  const fix = (p) => {
    if (quit) return; at = Date.now(); const c = p.coords, pt = [c.longitude, c.latitude], s = tr.move(pt, c.accuracy);
    if (c.accuracy > 150 && !s.done) { $('nvT').textContent = 'Vị trí chưa chính xác, ra chỗ thoáng giúp Mai nhé'; if (!on) return; }
    me.setLngLat(s.pt); if (!on) { me.addTo(map); on = true; }
    el.firstChild.style.transform = `rotate(${c.heading != null && !isNaN(c.heading) && c.speed > 1.5 ? c.heading : s.brg}deg)`;
    if (follow) map.easeTo({ center: s.pt, zoom: seen++ ? map.getZoom() : o.mode === 'foot' ? 18 : 17, padding: { top: 130, bottom: 130, left: 0, right: 0 }, duration: 700 });
    if (s.done) { box.querySelector('.nav-ic').textContent = '⚑'; $('nvD').textContent = 'Tới nơi rồi'; $('nvT').textContent = o.name; $('nvR').textContent = ''; $('nvE').textContent = ''; $('nvX').textContent = 'Xong'; speak(`${s.say}. ${o.name}`); return; }
    if (tr.done) return;
    const n = s.next; box.querySelector('.nav-ic').textContent = n && n.type === 'arrive' ? '⚑' : TURN[n && n.modifier] || '↑';
    $('nvD').textContent = near(s.left); $('nvT').textContent = s.off ? 'Đang ngoài tuyến đường' : n ? (n.type === 'arrive' ? `Tới ${o.name}` : n.text) : `Tới ${o.name}`;
    $('nvR').textContent = `${mins(s.time)} · ${near(s.rest)}`; $('nvE').textContent = `Tới lúc ${new Date(Date.now() + s.time * 1000).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}`;
    if (s.say) speak(s.say);
    if (s.lost && !busy) {
      busy = true; speak('Mình đi khác đường rồi, để Mai tìm lại đường nhé');
      o.reroute({ lat: pt[1], lng: pt[0] }).then(r => { if (quit) return; if (r && r.source === 'osrm') { tr = new Track(r, o.mode); o.draw(r); } }).catch(() => { }).finally(() => { tr.lost = 0; setTimeout(() => { busy = false; }, 8000); });
    }
  };
  const id = navigator.geolocation.watchPosition(fix, (e) => { if (e.code === 1) $('nvT').textContent = 'Máy chưa cho phép xem vị trí nên chưa dẫn đường được'; }, { enableHighAccuracy: true, maximumAge: 1000, timeout: 30000 });
  const tick = setInterval(() => { if (at && Date.now() - at > 20000 && !tr.done) $('nvT').textContent = 'Đang mất tín hiệu vị trí…'; }, 5000);
  say(`Bắt đầu đi tới ${o.name}`);
  return stop;
}
