/* Bộ khung trò chơi Xanh24: mọi game trong mục Games (làm tay hay do AI viết) đều chạy trên khung này.
 * Game chạy trong khung cách ly (sandbox, không cookie, không gọi mạng). Mọi việc cần máy chủ (lưu tiến độ, trừ Xu, đếm giờ chơi)
 * đi qua trang chứa web/games/play.html bằng postMessage; game không bao giờ tự trừ Xu được.
 *
 * X24Kit.start({
 *   id, name, scene: 'phong', sprites: ['i/gau', …],
 *   how: 'một câu hướng dẫn', levels: [{…}, … ít nhất 5],
 *   boosters: [{id, name, icon, desc}],            // giá Xu nằm ở máy chủ, khung tự hiện
 *   cont: {id, name, icon, desc},                  // mời chơi tiếp khi thua; bỏ trống thì chỉ có Chơi lại
 *   play: (G, lv, n) => ({ update(dt), draw(c), down(x,y), move(x,y), up(x,y), use(id) → true/false, cont(), bot() })
 * })
 * Toạ độ vẽ: rộng 720, cao G.H (1280–1600). Ảnh nền 720×1600 luôn canh giữa, nên điểm (x, y) trên ảnh nền là (x, y + G.oy).
 * Vùng chơi an toàn: từ G.top tới G.bot. bot() được gọi đều đặn khi máy chơi thử, phải tự đi một nước hợp lệ.
 */
(function () {
  'use strict';
  var Q = new URLSearchParams(location.search), BOT = Q.get('bot') === '1', WEAK = Q.get('weak') === '1', FAST = BOT ? Math.max(1, +Q.get('fast') || 4) : 1;
  var A = window.X24_ART || '/games/art/', $ = function (s) { return document.querySelector(s); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var def, cv, c, imgs = {}, darks = {}, S = { save: {}, bal: null, prices: {}, max: 99, test: false, login: false }, cur = null, G = null, n = 1, over = false, paused = true, last = 0, seq = 0, wait = {}, rid = 0;
  window.__x24 = { errors: [], results: [], ready: false, work: [], gap: [], fb: 0 };     // work: ms xử lý mỗi khung, gap: ms giữa hai khung, fb: số phản hồi (chuyển động, hiệu ứng, tiếng)
  addEventListener('error', function (e) { window.__x24.errors.push(String(e.message)); });
  addEventListener('unhandledrejection', function (e) { window.__x24.errors.push(String(e.reason)); });

  // ------------------------------------------------ nói chuyện với trang chứa
  var up = window.parent !== window;
  function post(k, d) { if (up) parent.postMessage(Object.assign({ x24g: 1, k: k }, d || {}), '*'); }
  function ask(k, d) { return new Promise(function (ok) { var id = ++rid; wait[id] = ok; post(k, Object.assign({ rid: id }, d)); }); }
  addEventListener('message', function (e) {
    var m = e.data; if (!m || m.x24g !== 1 || e.source !== parent) return;
    if (m.k === 'init') { Object.assign(S, m.s); S.save = S.save || {}; if (S.save.mute != null) Snd.mute = !!S.save.mute; S.inited = 1; if (boot.ok) home(); bar(); }
    if (m.k === 'bal') { S.bal = m.bal; bar(); }
    if (m.k === 'r' && wait[m.rid]) { wait[m.rid](m); delete wait[m.rid]; }
    if (m.k === 'pause' && cur && !paused && !over) pause();
  });
  function save() { post('save', { data: S.save }); }

  // ------------------------------------------------ âm thanh tổng hợp, không cần tệp
  var Snd = { mute: false, ac: null };
  function ac() { if (!Snd.ac) { try { Snd.ac = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return null; } } if (Snd.ac.state === 'suspended') Snd.ac.resume(); return Snd.ac; }
  function tone(f, t, d, ty, v, f2) {
    var a = Snd.ac; if (!a) return; var o = a.createOscillator(), g = a.createGain(), s = a.currentTime + t; o.type = ty || 'sine'; o.frequency.setValueAtTime(f, s); if (f2) o.frequency.exponentialRampToValueAtTime(f2, s + d);
    g.gain.setValueAtTime(0.0001, s); g.gain.exponentialRampToValueAtTime(v || .16, s + .012); g.gain.exponentialRampToValueAtTime(.0001, s + d); o.connect(g); g.connect(a.destination); o.start(s); o.stop(s + d + .02);
  }
  var SFX = {
    tap: function () { tone(520, 0, .07, 'triangle', .1, 700); }, pick: function () { tone(380, 0, .08, 'sine', .14, 620); }, drop: function () { tone(300, 0, .09, 'sine', .16, 190); },
    pop: function (k) { var b = 520 * Math.pow(1.122, Math.min(k || 0, 9)); tone(b, 0, .12, 'sine', .2, b * 1.6); tone(b * 1.5, .06, .16, 'triangle', .1); },
    coin: function () { tone(988, 0, .08, 'square', .05); tone(1319, .07, .2, 'square', .05); }, bump: function () { tone(150, 0, .16, 'sawtooth', .12, 70); }, horn: function () { tone(415, 0, .14, 'square', .05); tone(523, 0, .14, 'square', .05); },
    go: function () { tone(220, 0, .3, 'triangle', .12, 520); }, jump: function () { tone(330, 0, .18, 'sine', .15, 760); }, tick: function () { tone(1100, 0, .04, 'square', .04); }, wrong: function () { tone(220, 0, .16, 'square', .06, 160); tone(180, .13, .2, 'square', .06, 120); },
    win: function () { [523, 659, 784, 1047, 1319].forEach(function (f, i) { tone(f, i * .1, .3, 'triangle', .16); }); }, lose: function () { [440, 392, 330, 262].forEach(function (f, i) { tone(f, i * .16, .3, 'triangle', .13); }); }
  };
  function snd(k, a) { if (Snd.mute || BOT || !SFX[k]) return; if (ac()) SFX[k](a); }
  // nhạc nền: ngũ cung ngẫu hứng, rất nhỏ
  var SC5 = [262, 294, 330, 392, 440, 523, 587, 659], beat = 0;
  setInterval(function () { if (Snd.mute || BOT || paused || over || !Snd.ac || document.hidden) return; beat++; if (beat % 4 === 1) tone(SC5[(beat >> 2) % 3 * 2] / 2, 0, .9, 'sine', .035); if (Math.random() < .6) tone(SC5[Math.floor(Math.random() * 8)], 0, .35, 'triangle', .018); }, 280);

  // ------------------------------------------------ ảnh
  function load(name) {
    if (imgs[name]) return imgs[name].p;
    var im = new Image(), o = imgs[name] = { im: im, ok: false };
    o.p = new Promise(function (ok) { im.onload = function () { o.ok = true; ok(); }; im.onerror = function () { window.__x24.errors.push('thiếu ảnh ' + name); ok(); }; }); im.src = A + name + '.webp'; return o.p;
  }
  function pic(name) { var o = imgs[name]; if (!o) { load(name); return null; } return o.ok ? o.im : null; }
  function dark(name) {
    if (darks[name]) return darks[name]; var im = pic(name); if (!im) return null; var k = document.createElement('canvas'); k.width = im.width; k.height = im.height; var x = k.getContext('2d');
    x.drawImage(im, 0, 0); x.globalCompositeOperation = 'source-atop'; x.fillStyle = 'rgba(48,66,120,.62)'; x.fillRect(0, 0, k.width, k.height); return (darks[name] = k);
  }

  /** Ảnh đã thu sẵn đúng cỡ điểm ảnh của máy: vẽ lại mỗi khung gần như miễn phí và nét hơn thu ảnh lúc vẽ. Chỉ giữ cỡ dùng từ lần thứ ba, để hình đang phóng to thu nhỏ không làm đầy bộ nhớ. */
  var fits = {}, nfit = 0, bg = {};
  function fitted(name, dk, w) {
    var px = Math.round(w * fit.d), key = name + (dk ? '*' : '|') + px, o = fits[key]; if (o && o.c) return o.c; if (px < 8 || px > 900) return null;
    if (!o) { if (nfit > 260) { fits = {}; nfit = 0; } o = fits[key] = { n: 0 }; nfit++; } if (++o.n < 3) return null;
    var im = dk ? dark(name) : pic(name), v = document.createElement('canvas'), x; if (!im || px > im.width * 1.6) return null; v.width = px; v.height = Math.max(1, Math.round(px * im.height / im.width)); x = v.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, v.width, v.height); return (o.c = v);
  }
  function backdrop(name) {
    if (bg.k === name && bg.w === cv.width && bg.h === cv.height) return bg.c; var im = pic('s/' + name); if (!im) return null; var v = bg.c || document.createElement('canvas'), x; v.width = cv.width; v.height = cv.height; x = v.getContext('2d', { alpha: false }); x.imageSmoothingQuality = 'high';
    x.drawImage(im, 0, (H - 1600) / 2 * fit.d, cv.width, 1600 * fit.d); bg = { k: name, w: cv.width, h: cv.height, c: v }; return v;
  }
  /** Máy yếu: ba giây liền dưới 42 khung hình mỗi giây thì hạ độ nét một nấc để giữ chuyển động mượt. */
  var qual = 2, qn = 0, qt = 0;
  function keepSmooth(gap) { if (BOT && !WEAK || gap > 250) { qn = qt = 0; return; } qn++; qt += gap; if (qt < (WEAK ? 900 : 3000)) return; if (1000 * qn / qt < 42 && qual > 1) { qual = Math.max(1, qual - .4); fits = {}; nfit = 0; fit(); } qn = qt = 0; }

  // ------------------------------------------------ hiệu ứng
  var fx = [], tw = [], shake = 0;
  var EASE = { out: function (t) { return 1 - Math.pow(1 - t, 3); }, io: function (t) { return t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }, back: function (t) { var s = 1.7; t -= 1; return t * t * ((s + 1) * t + s) + 1; }, lin: function (t) { return t; }, 'in': function (t) { return t * t; } };
  function burst(x, y, col, k) { window.__x24.fb++; if (BOT) return; for (var i = 0; i < (k || 14); i++) { var a = Math.random() * 6.28, v = 120 + Math.random() * 320; fx.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 120, r: 5 + Math.random() * 9, t: 0, d: .5 + Math.random() * .4, col: Array.isArray(col) ? col[i % col.length] : col || '#FFC928', star: i % 2 }); } }
  function say(x, y, s, o) { window.__x24.fb++; if (BOT) return; fx.push(Object.assign({ txt: s, x: x, y: y, vx: 0, vy: -70, t: 0, d: 1, size: 44, col: '#fff', out: '#4A1590' }, o || {})); }
  function star5(x, y, r) { c.beginPath(); for (var i = 0; i < 10; i++) { var a = i * Math.PI / 5 - Math.PI / 2, q = i % 2 ? r * .5 : r; c.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } c.closePath(); c.fill(); }
  function drawFx(dt) {
    for (var i = fx.length - 1; i >= 0; i--) {
      var p = fx[i]; p.t += dt; if (p.t > p.d) { fx.splice(i, 1); continue; } var k = p.t / p.d; p.x += p.vx * dt; p.y += p.vy * dt; c.globalAlpha = k > .6 ? (1 - k) / .4 : 1;
      if (p.txt) { var s = p.size * (k < .18 ? EASE.back(k / .18) : 1); label(p.txt, p.x, p.y, s, p.col, p.out); } else { p.vy += 900 * dt; c.fillStyle = p.col; if (p.star) star5(p.x, p.y, p.r * 1.3); else { c.beginPath(); c.arc(p.x, p.y, p.r * (1 - k * .5), 0, 7); c.fill(); } }
      c.globalAlpha = 1;
    }
  }
  function label(s, x, y, size, col, out, al) { c.font = '800 ' + Math.max(1, Math.round(size)) + 'px "Baloo 2",system-ui,sans-serif'; c.textAlign = al || 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'; if (out) { c.lineWidth = size * .2; c.strokeStyle = out; c.strokeText(s, x, y); } c.fillStyle = col || '#fff'; c.fillText(s, x, y); }
  function rr(x, y, w, h, r) { c.beginPath(); if (c.roundRect) c.roundRect(x, y, w, h, r); else { c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); } c.closePath(); }

  function rng(seed) { var a = seed >>> 0; return function () { a = (a + 0x6D2B79F5) | 0; var t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

  // ------------------------------------------------ một ván
  function makeG(k) {
    var r = rng(k * 7919 + (S.save.tries || 0) * 0 + 11), my = ++seq;
    return {
      W: 720, H: H, oy: (H - 1600) / 2, top: 128, bot: H - (def.boosters && def.boosters.length ? 176 : 30), t: 0, n: k, bot_: BOT, rnd: r, int: function (a, b) { return a + Math.floor(r() * (b - a + 1)); }, pickOf: function (a) { return a[Math.floor(r() * a.length)]; },
      shuffle: function (a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(r() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t; } return a; }, rng: rng,
      /** vẽ ảnh: tâm (x, y), rộng w (cao theo tỉ lệ); o: {rot, alpha, dark, flip, base: true = (x, y) là điểm giữa đáy} */
      img: function (name, x, y, w, o) { o = o || {}; var im = o.dark ? dark(name) : pic(name); if (!im) return; var h = w * im.height / im.width; if (!o.rot && !(o.sx || o.sy)) im = fitted(name, o.dark, w) || im; c.save(); c.translate(x, o.base ? y - h / 2 : y); if (o.rot) c.rotate(o.rot); if (o.flip) c.scale(-1, 1); if (o.sx || o.sy) c.scale(o.sx || 1, o.sy || 1); if (o.alpha != null) c.globalAlpha = o.alpha; c.drawImage(im, -w / 2, -h / 2, w, h); c.restore(); },
      frame: function (name, i, cols, rows, x, y, w, o) { o = o || {}; var im = pic(name); if (!im) return; var fw = im.width / cols, fh = im.height / rows, h = w * fh / fw; c.save(); c.translate(x, o.base ? y - h / 2 : y); if (o.rot) c.rotate(o.rot); if (o.alpha != null) c.globalAlpha = o.alpha; c.drawImage(im, (i % cols) * fw, Math.floor(i / cols) * fh, fw, fh, -w / 2, -h / 2, w, h); c.restore(); },
      scene: function (name) { var im = backdrop(name || def.scene); if (im) c.drawImage(im, 0, 0, 720, H); else { c.fillStyle = '#9CC4EE'; c.fillRect(0, 0, 720, H); } },
      shadow: function (x, y, w, a) { c.fillStyle = 'rgba(20,30,60,' + (a || .22) + ')'; c.beginPath(); c.ellipse(x, y, w / 2, w / 7, 0, 0, 7); c.fill(); },
      panel: function (x, y, w, h, col, r) { c.fillStyle = 'rgba(20,25,60,.18)'; rr(x, y + 6, w, h, r || 24); c.fill(); c.fillStyle = col || '#fff'; rr(x, y, w, h, r || 24); c.fill(); },
      text: label, burst: burst, say: say, snd: snd, shake: function (k) { shake = Math.max(shake, k || 10); },
      tween: function (o, to, d, ease, done, delay) { var from = {}; for (var k in to) from[k] = o[k]; window.__x24.fb++; tw.push({ o: o, from: from, to: to, t: -(delay || 0), d: d || .25, e: EASE[ease || 'out'], done: done, seq: my, kf: 0 }); },
      wait: function (d, f) { tw.push({ o: {}, from: {}, to: {}, t: 0, d: d, e: EASE.lin, done: f, seq: my }); }, busy: function () { return tw.length > 0; },
      hud: hud, win: function (st) { if (my === seq) end(true, st); }, lose: function (why) { if (my === seq) end(false, 0, why); }, toast: toast, event: function (k, d) { post('ev', { name: k, d: d }); }
    };
  }
  function hud(a) { var h = a.map(function (x) { return '<span class="pl' + (x.warn ? ' warn' : '') + '">' + (x.ic ? '<img src="' + A + x.ic + '.webp" alt="">' : '') + '<b>' + esc(x.v) + '</b></span>'; }).join(''); if (h !== hud.old) { hud.old = h; $('#kh').innerHTML = h; } }
  var tT; function toast(s) { var t = $('#kt'); t.textContent = s; t.className = 'on'; clearTimeout(tT); tT = setTimeout(function () { t.className = ''; }, 1900); }

  // ------------------------------------------------ màn hình
  var H = 1280, k = 1;
  function fit() {
    var w = innerWidth, h = innerHeight; H = Math.max(1280, Math.min(1600, Math.round(720 * h / w))); k = Math.min(w / 720, h / H); var d = Math.min(qual, devicePixelRatio || 1) * k;
    var b = $('#kb'); b.style.width = 720 * k + 'px'; b.style.height = H * k + 'px'; b.style.fontSize = 24 * k + 'px'; cv.width = Math.round(720 * d); cv.height = Math.round(H * d); c.setTransform(d, 0, 0, d, 0, 0); fit.d = d;
    if (G) { G.H = H; G.oy = (H - 1600) / 2; G.bot = H - (def.boosters && def.boosters.length ? 176 : 30); if (cur && cur.resize) cur.resize(); }
  }
  var CSS = '@font-face{font-family:"Baloo 2";src:url(' + A + 'baloo2.woff2) format("woff2");font-weight:500 800;font-display:swap}' +
    '*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}html,body{margin:0;height:100%;overflow:hidden;background:#2B2360;touch-action:none;user-select:none;-webkit-user-select:none;overscroll-behavior:none}' +
    'body{display:grid;place-items:center;font-family:"Baloo 2",system-ui,sans-serif}#kb{position:relative;overflow:hidden;background:#9CC4EE;color:#2D1B5E;line-height:1.15}#kb canvas{position:absolute;inset:0;width:100%;height:100%;display:block}' +
    '#kb button{font:inherit;color:inherit;border:0;background:none;padding:0;cursor:pointer;-webkit-appearance:none}#kb button:focus-visible{outline:.15em solid #fff;outline-offset:.1em}' +
    '.kr{width:2.9em;height:2.9em;border-radius:.95em;background:linear-gradient(#fff,#E4E9FF)!important;box-shadow:0 .22em 0 #B9C0EA,0 .4em .6em rgba(20,10,70,.25);display:grid;place-items:center;flex:none}.kr:active,.go:active,.bs:active{transform:translateY(.15em)}.kr svg{width:1.6em;height:1.6em;fill:none;stroke:#5B33B8;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}' +
    '#kn{position:absolute;left:0;right:0;top:0;padding:.7em .8em;display:flex;gap:.6em;align-items:center;z-index:3}#kh{flex:1;display:flex;gap:.45em;justify-content:center;flex-wrap:wrap}.pl{display:inline-flex;align-items:center;gap:.3em;height:2.35em;padding:0 .8em 0 .35em;border-radius:1.2em;background:rgba(45,27,94,.84);color:#fff;font-weight:800;font-size:1.12em;font-variant-numeric:tabular-nums;white-space:nowrap}.pl img{height:1.75em;width:1.75em;object-fit:contain}.pl.warn{background:#E5383B;animation:kp .5s infinite alternate}@keyframes kp{to{transform:scale(1.06)}}' +
    '#kx{position:absolute;left:0;right:0;bottom:0;padding:0 .8em .8em;display:flex;gap:.7em;justify-content:center;z-index:3}.bs{position:relative;width:5.4em;height:5.5em;border-radius:1.2em;background:linear-gradient(#FFFDF5,#FFE9B8)!important;box-shadow:0 .26em 0 #E0A93B,0 .5em .7em rgba(20,10,70,.28);display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:700}.bs img{height:2.9em;width:3.2em;object-fit:contain}.bs small{font-size:.8em;line-height:1.1;font-weight:700}.bs i{position:absolute;top:-.55em;right:-.4em;font-style:normal;font-size:.86em;font-weight:800;background:#1D9A4B;color:#fff;border-radius:1em;padding:.18em .6em;border:.14em solid #fff}.bs i.x{background:#FF5500}' +
    '.ov{position:absolute;inset:0;z-index:5;display:flex;flex-direction:column;align-items:center;justify-content:center;background:rgba(30,16,84,.62);animation:kf .18s}@keyframes kf{from{opacity:0}}.cd{position:relative;width:26em;max-width:92%;background:#FFFBF0;border-radius:2em;padding:1.7em 1.5em 1.5em;text-align:center;box-shadow:0 .45em 0 #D9C48F,0 1.2em 2.4em rgba(10,0,50,.45);animation:ku .32s cubic-bezier(.3,1.5,.5,1)}@keyframes ku{from{transform:translateY(2em) scale(.86)}}' +
    '.cd h2{margin:0 0 .25em;font-size:2em;font-weight:800;color:#5B22B5}.cd p{margin:.2em 0 .9em;font-size:1.12em;font-weight:600;color:#574A7C;line-height:1.3}.cd>img{height:6.6em;margin:-.4em auto .3em;display:block}' +
    '.go{display:flex!important;align-items:center;justify-content:center;gap:.45em;width:100%;min-height:2.6em;margin-top:.65em;border-radius:1.3em;font-weight:800!important;font-size:1.32em!important;color:#fff!important;background:linear-gradient(#3DD16F,#1D9A4B)!important;box-shadow:0 .2em 0 #0F6E33;text-shadow:0 .06em .1em rgba(0,60,20,.4)}.go.o{background:linear-gradient(#FFA53C,#FF6A00)!important;box-shadow:0 .2em 0 #BE4700}.go.w{background:linear-gradient(#fff,#E6E9FA)!important;color:#5B33B8!important;text-shadow:none;box-shadow:0 .2em 0 #B9C0EA}.go img{height:1.5em}' +
    '.st{display:flex;justify-content:center;gap:.4em;margin:.1em 0 .5em}.st svg{width:4em;height:4em;fill:#DDD3EE;stroke:#fff;stroke-width:1}.st svg.y{fill:#FFC21A;stroke:#F08C00;animation:ks .5s cubic-bezier(.3,1.7,.5,1) backwards}.st svg:nth-child(2){width:5em;height:5em;margin-top:-.7em}@keyframes ks{from{transform:scale(0) rotate(-60deg)}}' +
    '#km{position:absolute;inset:0;z-index:4;background:center/cover;display:flex;flex-direction:column;align-items:center}#km .tt{width:88%;margin-top:4.6em;filter:drop-shadow(0 .4em .5em rgba(20,0,60,.35));animation:kb 3.4s ease-in-out infinite}@keyframes kb{50%{transform:translateY(-.35em) rotate(-.6deg)}}#km .bt{margin-top:auto;width:100%;padding:4em 1.6em 1.6em;background:linear-gradient(rgba(43,20,110,0),rgba(43,20,110,.78) 40%)}#km .hw{color:#fff;text-align:center;font-weight:700;font-size:1.12em;line-height:1.3;margin:0 .4em .8em;text-shadow:0 .08em .25em #1D0B52}' +
    '.lv{display:flex;gap:.6em;justify-content:center;margin-bottom:.4em;flex-wrap:wrap}.lv button{position:relative;width:4.3em;height:4.9em;border-radius:1.1em;background:linear-gradient(#fff,#DCE4FF)!important;box-shadow:0 .22em 0 #A7B2E6;font-weight:800;color:#4A1590}.lv button b{font-size:1.75em}.lv button span{display:block;font-size:.84em;color:#F5A800;letter-spacing:.04em;height:1.1em;line-height:1}.lv button.now{background:linear-gradient(#FFD84D,#FFAE00)!important;box-shadow:0 .22em 0 #C67A00}.lv button:disabled{filter:grayscale(1);opacity:.62}' +
    '#kt{position:absolute;left:50%;top:7.2em;transform:translate(-50%,-1em);opacity:0;z-index:6;pointer-events:none;transition:.2s;background:#2D1B5E;color:#fff;font-weight:700;border-radius:1.2em;padding:.5em 1.1em;font-size:1.1em;max-width:88%;text-align:center;line-height:1.25}#kt.on{opacity:1;transform:translate(-50%,0)}' +
    '.ld{position:absolute;bottom:14%;left:0;right:0;text-align:center;color:#fff;font-weight:800;font-size:1.9em;text-shadow:0 .08em 0 #2D1B5E,0 0 .3em #2D1B5E}.age{position:absolute;right:.7em;bottom:.5em;font-size:.72em;font-weight:700;color:#fff;opacity:.9}[hidden]{display:none!important}@media(prefers-reduced-motion:reduce){#km .tt,.pl.warn{animation:none}}';
  var IC = { back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>', pause: '<svg viewBox="0 0 24 24"><path d="M9 6v12M15 6v12"/></svg>', on: '<svg viewBox="0 0 24 24"><path d="M4 10v4h3l5 4V6L7 10zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></svg>', off: '<svg viewBox="0 0 24 24"><path d="M4 10v4h3l5 4V6L7 10zM16 10l5 5M21 10l-5 5"/></svg>', star: '<svg viewBox="0 0 24 24"><path d="M12 2.6l2.9 6 6.5.9-4.7 4.6 1.1 6.5L12 17.5l-5.8 3.1 1.1-6.5L2.6 9.5l6.5-.9z"/></svg>' };
  function price(id) { return S.prices[id] == null ? null : S.prices[id]; }
  function free(id) { var f = S.save.free = S.save.free || {}; if (f[id] == null) f[id] = 1; return f[id]; }
  function tag(id) { return free(id) > 0 ? '<i>Tặng ' + free(id) + '</i>' : price(id) != null ? '<i class="x">' + price(id) + ' Xu</i>' : ''; }
  function bar() { if (!def || !cur) return; $('#kx').innerHTML = (def.boosters || []).map(function (b) { return '<button type="button" class="bs" data-b="' + b.id + '" aria-label="' + esc(b.name + ': ' + b.desc) + '"><img src="' + A + b.icon + '.webp" alt=""><small>' + esc(b.name) + '</small>' + tag(b.id) + '</button>'; }).join(''); }

  /** Dùng một món: còn lượt tặng thì dùng, hết thì nhờ trang chứa hỏi khách và trừ Xu. */
  function pay(it) {
    if (free(it.id) > 0) { return Promise.resolve({ ok: true, free: 1 }); }
    if (price(it.id) == null) { toast('Món này chưa bán'); return Promise.resolve({ ok: false }); }
    return ask('spend', { item: it.id, level: n });
  }
  function spent(it, r) { if (r.free) { S.save.free[it.id]--; save(); } if (r.bal != null) S.bal = r.bal; bar(); }
  function booster(id) {
    var b = def.boosters.filter(function (x) { return x.id === id; })[0]; if (!b || !cur || over || paused) return;
    if (cur.can && !cur.can(id)) { toast('Lúc này chưa cần dùng ' + b.name); return; }
    var was = seq; paused = true; pay(b).then(function (r) { paused = false; last = performance.now(); if (!r.ok || was !== seq) return; snd('coin'); if (cur.use(id) === false && r.free) { toast('Lúc này chưa dùng được ' + b.name); return; } spent(b, r); });
  }

  function ov(html) { var o = document.createElement('div'); o.className = 'ov'; o.innerHTML = '<div class="cd" role="dialog" aria-modal="true">' + html + '</div>'; $('#kb').appendChild(o); return o; }
  function shut() { [].forEach.call(document.querySelectorAll('.ov'), function (o) { o.remove(); }); }
  function pause() {
    paused = true; var o = ov('<h2>Tạm nghỉ</h2><p>' + esc(def.how) + '</p><button type="button" class="go" data-a="on">Chơi tiếp</button><button type="button" class="go w" data-a="re">Chơi lại ván này</button><button type="button" class="go w" data-a="home">Về màn chính</button>');
    o.onclick = function (e) { var a = e.target.closest('[data-a]'); if (!a) return; shut(); a = a.dataset.a; if (a === 'on') { paused = false; last = performance.now(); } else if (a === 're') play(n); else home(); };
  }
  function end(win, st, why) {
    if (over) return; over = true; window.__x24.results.push({ n: n, win: win, stars: st || 0, t: Math.round(G.t * 10) / 10, why: why || '' }); post('end', { level: n, win: win, stars: st || 0, sec: Math.round(G.t) });
    if (BOT) return; setTimeout(function () { win ? won(st) : lost(why); }, win ? 650 : 450);
  }
  function top() { return Math.min(def.levels.length, S.max); }
  function won(st) {
    snd('win'); st = Math.max(1, Math.min(3, st || 1)); var L = S.save.st = S.save.st || {}; L[n] = Math.max(L[n] || 0, st); S.save.lv = Math.max(S.save.lv || 1, Math.min(n + 1, top())); save(); for (var i = 0; i < 5; i++) burst(110 + i * 125, 300 + (i % 2) * 90, ['#FFC928', '#FF7FA8', '#3DD16F', '#6CC7FF'], 14);
    var more = n < top(), o = ov('<div class="st">' + [1, 2, 3].map(function (i) { return IC.star.replace('<svg', '<svg class="' + (i <= st ? 'y' : '') + '" style="animation-delay:' + i * .16 + 's"'); }).join('') + '</div><h2>' + ['', 'Qua ván!', 'Giỏi quá!', 'Tuyệt vời!'][st] + '</h2><p>' + (more ? 'Ván ' + (n + 1) + ' đang chờ bạn.' : S.test ? 'Bạn đã chơi hết các ván thử của game này.' : 'Bạn đã qua mọi ván. Ván mới sắp có!') + '</p>' +
      (more ? '<button type="button" class="go" data-a="next">Ván tiếp theo</button>' : '') + '<button type="button" class="go w" data-a="re">' + (st < 3 ? 'Chơi lại lấy 3 sao' : 'Chơi lại') + '</button><button type="button" class="go w" data-a="home">Màn chính</button>');
    o.onclick = act;
  }
  function act(e) { var a = e.target.closest('[data-a]'); if (!a) return; a = a.dataset.a; shut(); if (a === 'next') play(n + 1); else if (a === 're') play(n); else home(); }
  function lost(why) {
    snd('lose'); var k = def.cont && cur.cont && (cur.conts || 0) < 3 && (free(def.cont.id) > 0 || price(def.cont.id) != null) ? def.cont : null;
    var o = ov((k ? '<img src="' + A + k.icon + '.webp" alt="">' : '') + '<h2>' + esc(why || 'Chưa qua rồi') + '</h2><p>' + esc(k ? k.desc : 'Thử lại nhé, ván này trong tầm tay bạn.') + '</p>' +
      (k ? '<button type="button" class="go o" data-a="co">' + esc(k.name) + (free(k.id) > 0 ? ' · tặng bạn' : ' · ' + price(k.id) + ' Xu') + '</button>' : '') + '<button type="button" class="go' + (k ? ' w' : '') + '" data-a="re">Chơi lại miễn phí</button><button type="button" class="go w" data-a="home">Màn chính</button>');
    o.onclick = function (e) {
      var a = e.target.closest('[data-a]'); if (!a) return; if (a.dataset.a !== 'co') return act(e);
      a.disabled = true; pay(k).then(function (r) { a.disabled = false; if (!r.ok) return; spent(k, r); shut(); snd('coin'); over = false; paused = false; last = performance.now(); cur.conts = (cur.conts || 0) + 1; cur.cont(); });
    };
  }
  function play(k) {
    shut(); $('#km').hidden = true; $('#kn').hidden = $('#kx').hidden = false; n = Math.max(1, Math.min(top(), k)); tw = []; fx = []; shake = 0; hud.old = ''; $('#kh').innerHTML = ''; over = false; G = makeG(n); G.c = c; cur = def.play(G, def.levels[n - 1], n); cur.conts = 0; paused = false; last = performance.now(); bar(); post('begin', { level: n });
    if (n === 1 && !(S.save.st || {})[1] && !BOT) toast(def.how); else toast('Ván ' + n);
  }
  /** Mỗi ngày mở game đầu tiên được tặng một lượt dùng thử, xoay vòng các món. */
  function daily() {
    var a = def.boosters || [], d = new Date().toDateString(); if (!a.length || S.test || BOT || !S.inited || S.save.gd === d) return; var first = !S.save.gd; S.save.gd = d; S.save.gn = (S.save.gn || 0) + 1; if (first) return save();
    var b = a[S.save.gn % a.length]; free(b.id); S.save.free[b.id]++; save(); setTimeout(function () { toast('Quà hôm nay: thêm 1 lượt ' + b.name); }, 500);
  }
  function home() {
    daily(); shut(); cur = null; G = null; seq++; paused = true; $('#kn').hidden = $('#kx').hidden = true; var m = $('#km'), lv = Math.min(S.save.lv || 1, top()), st = S.save.st || {}, h = ''; m.hidden = false; m.style.backgroundImage = 'url(' + A + 's/' + (def.cover || def.scene) + '.webp)';
    var from = Math.max(1, Math.min(lv - 2, top() - 4)); for (var i = from; i < from + 5 && i <= top(); i++) h += '<button type="button" data-l="' + i + '"' + (i > lv && !S.test ? ' disabled' : '') + (i === lv ? ' class="now"' : '') + ' aria-label="Ván ' + i + '"><b>' + i + '</b><span>' + '★'.repeat(st[i] || 0) + '</span></button>';
    m.innerHTML = '<div style="position:absolute;left:.8em;right:.8em;top:.7em;display:flex;justify-content:space-between"><button type="button" class="kr" data-a="exit" aria-label="Thoát">' + IC.back + '</button><button type="button" class="kr" data-a="mute" aria-label="Âm thanh">' + (Snd.mute ? IC.off : IC.on) + '</button></div>' +
      (def.title ? '<img class="tt" src="' + A + def.title + '.webp" alt="' + esc(def.name) + '">' : '<div class="tt" style="text-align:center;color:#FFD23F;font-weight:800;font-size:3.1em;line-height:1;text-shadow:0 .06em 0 #4A1590,.05em 0 0 #4A1590,-.05em 0 0 #4A1590,0 -.05em 0 #4A1590,0 .14em .1em rgba(20,0,60,.6)">' + esc(def.name) + '</div>') +
      '<div class="bt"><p class="hw">' + esc(def.how) + '</p><div class="lv">' + h + '</div><button type="button" class="go" data-l="' + lv + '" style="font-size:1.75em!important">Chơi ván ' + lv + '</button><span class="age">Mọi lứa tuổi 00+</span></div>';
  }

  function step(dt) {
    for (var i = 0; i < tw.length; i++) { var w = tw[i]; if (w.dead) continue; w.t += dt; if (w.t < 0) continue; if (!w.kf) { w.kf = 1; for (var q in w.to) w.from[q] = w.o[q]; } var u = Math.min(1, w.t / w.d), e = w.e(u); for (var p in w.to) w.o[p] = w.from[p] + (w.to[p] - w.from[p]) * e; if (u >= 1) { w.dead = 1; if (w.done && w.seq === seq) w.done(); } }
    tw = tw.filter(function (w) { return !w.dead; }); if (!over) { G.t += dt; cur.update(dt); }
  }
  var botT = 0;
  function loop(t) {
    requestAnimationFrame(loop); if (!cur) return; var dt = Math.min(.05, (t - last) / 1000 || 0), gap = t - last, w0 = BOT ? performance.now() : 0; last = t; if (dt <= 0) return; if (!paused) keepSmooth(gap);
    if (!paused) for (var i = 0; i < FAST && cur; i++) { step(dt); if (BOT && !over && cur && cur.bot) { botT += dt; if (botT > .12) { botT = 0; cur.bot(); } } }
    c.setTransform(fit.d, 0, 0, fit.d, 0, 0); if (shake > .4) { c.translate((Math.random() - .5) * shake, (Math.random() - .5) * shake); shake *= .86; } c.save(); cur.draw(c); c.restore(); drawFx(dt); window.__x24.frames = (window.__x24.frames || 0) + 1;
    if (BOT && !over && window.__x24.frames > 8) { window.__x24.work.push(performance.now() - w0); window.__x24.gap.push(gap); }
  }
  function pt(e) { var r = cv.getBoundingClientRect(); return [(e.clientX - r.left) / k, (e.clientY - r.top) / k]; }

  function boot(d) {
    def = d; window.__x24.info = { name: d.name, how: d.how, levels: (d.levels || []).length, boosters: (d.boosters || []).map(function (b) { return { id: b.id }; }), cont: d.cont ? { id: d.cont.id } : null }; var st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    document.body.innerHTML = '<div id="kb"><canvas></canvas><div id="kn" hidden><button type="button" class="kr" data-p aria-label="Tạm nghỉ">' + IC.pause + '</button><div id="kh"></div><button type="button" class="kr" data-m aria-label="Âm thanh">' + IC.on + '</button></div><div id="kx" hidden></div><div id="km" style="background-image:url(' + A + 's/' + (d.cover || d.scene) + '.webp)"><div class="ld">Đang tải…</div></div><div id="kt" role="status"></div></div>';
    cv = $('canvas'); c = cv.getContext('2d'); fit(); addEventListener('resize', fit);
    cv.addEventListener('pointerdown', function (e) { ac(); if (cur && !paused && !over && cur.down) { cv.setPointerCapture(e.pointerId); var p = pt(e); cur.down(p[0], p[1]); } });
    cv.addEventListener('pointermove', function (e) { if (cur && !paused && !over && cur.move) { var p = pt(e); cur.move(p[0], p[1]); } });
    ['pointerup', 'pointercancel'].forEach(function (x) { cv.addEventListener(x, function (e) { if (cur && cur.up) { var p = pt(e); cur.up(p[0], p[1]); } }); });
    addEventListener('keydown', function (e) { if (cur && !paused && !over && cur.key) { if (/^Arrow|Space/.test(e.code)) e.preventDefault(); cur.key(e.code); } });
    $('#kb').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; ac();
      if (b.dataset.b) return booster(b.dataset.b); if (b.dataset.p != null) { snd('tap'); return pause(); }
      if (b.dataset.m != null || b.dataset.a === 'mute') { Snd.mute = !Snd.mute; S.save.mute = Snd.mute ? 1 : 0; save(); b.innerHTML = Snd.mute ? IC.off : IC.on; $('[data-m]').innerHTML = b.innerHTML; return; }
      if (b.dataset.a === 'exit') return post('exit'); if (b.dataset.l) { snd('tap'); play(+b.dataset.l); }
    });
    document.addEventListener('visibilitychange', function () { if (document.hidden && cur && !paused && !over) pause(); });
    var need = ['s/' + d.scene].concat(d.sprites || [], (d.boosters || []).map(function (b) { return b.icon; }), d.cont ? [d.cont.icon] : []), done = 0;
    need.forEach(function (x) { load(x).then(function () { done++; var l = $('.ld'); if (l) l.textContent = 'Đang tải ' + Math.round(100 * done / need.length) + '%'; }); });
    Promise.all(need.map(load)).then(function () {
      boot.ok = true; window.__x24.ready = true; requestAnimationFrame(loop); post('ready');
      if (BOT) { S.test = true; S.save.lv = d.levels.length; } if (!up || S.inited || BOT) home(); if (BOT) play(+Q.get('lv') || 1);
    });
  }
  window.X24Kit = { start: boot, play: play, home: home, state: S };
})();
