/* Báo có tin nhắn của người thân, bạn bè trên mọi trang người dùng (x24-tabbar.js nạp tệp này ở trang ngoài cùng, không chạy trong khung Mai):
 *   - trang đang mở: số đỏ trên nút Mai, thẻ báo ở đầu trang kèm tiếng, số trên tiêu đề trang và biểu tượng ứng dụng
 *   - không mở trang: thông báo đẩy của điện thoại, máy tính (sw.js + server/x24_push.py), chỉ khi người dùng bấm "Bật thông báo"
 * Máy chủ: /api/public/care/unread, /api/public/care/push (server/mai_care.py). Lời báo không kèm nội dung tin nhắn.
 */
(function () {
  'use strict';
  if (window.X24Notify || window.self !== window.top) return;
  var A = '/api/public/care', SEEN = 'x24_nt_seen', OFF = 'x24_nt_off';
  var get = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  var put = function (k, v) { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (e) {} };
  var token = function () { return window.X24Auth ? window.X24Auth.token() : get('x24_go_token') || get('x24_cms_token'); };
  var N = 0, TIMER = 0, OFFED = false, TITLE = '', UID = 0, SUBBED = false, BUSY = false, USED = Date.now();

  function call(path, body) {
    var h = { 'Content-Type': 'application/json' }, t = token(); if (t) h.Authorization = 'Bearer ' + t;
    return fetch(A + path, { method: body ? 'POST' : 'GET', headers: h, cache: 'no-store', body: body ? JSON.stringify(body) : undefined, keepalive: path === '/push/off' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.error || 'Có lỗi, thử lại nhé.'); return j; }); });
  }

  /* ---------- trang Mai: ở ngay trang này hoặc trong cửa sổ Mai đang mở ---------- */
  function mai() {
    if (window.MaiCare) return window.MaiCare;
    try { return document.querySelector('#x24mai iframe').contentWindow.MaiCare || null; } catch (e) { return null; }
  }
  /* gọi thoại, gọi video: màn hình gọi (x24-call.js) chỉ tải khi cần */
  var CALLJS = null;
  function caller() {
    return CALLJS || (CALLJS = new Promise(function (ok, no) {
      if (window.X24Call) return ok(window.X24Call);
      var s = document.createElement('script'); s.src = '/js/x24-call.js'; s.onload = function () { ok(window.X24Call); }; s.onerror = function () { CALLJS = null; s.remove(); no(new Error('Mạng yếu, chưa mở được cuộc gọi. Bạn thử lại nhé.')); }; document.head.appendChild(s);
    }));
  }
  function dial(uid, video, name) { hide(); return caller().then(function (c) { c.start(uid, video, name); }); }
  function ringing(id, o) { if (id && token()) caller().then(function (c) { c.ring(+id, o); }).catch(function () {}); }
  function open(d) {
    if (d.call) return ringing(d.call, { tell: true, answer: !!d.ans });
    var room = d.room || 0, m = window.MaiCare;
    hide();
    if (m) return m.go(room);
    if (window.x24OpenMai && window.matchMedia('(max-width:760px)').matches) return window.x24OpenMai(room || true);
    location.assign('/guest/?tab=kn' + (room ? '&room=' + room : ''));
  }

  /* ---------- số chưa đọc ---------- */
  function paint(n) {
    N = n;
    var ring = document.querySelector('#x24tab .mai .ring'), b = ring && ring.querySelector('.un');
    if (ring && n) { if (!b) { b = document.createElement('i'); b.className = 'un'; ring.appendChild(b); } b.textContent = n > 99 ? '99+' : n; }
    else if (b) b.remove();
    var btn = document.querySelector('#x24tab [data-x24mai]');
    if (btn) btn.setAttribute('aria-label', 'Hỏi Mai, trợ lý ảo Xanh24' + (n ? '. Có ' + n + ' tin chưa đọc từ người thân, bạn bè' : ''));
    var bare = document.title.replace(/^\(\d+\+?\) /, '');
    if (n || TITLE) document.title = (n ? '(' + (n > 99 ? '99+' : n) + ') ' : '') + bare;
    TITLE = n ? bare : '';
    try { if (navigator.setAppBadge) (n ? navigator.setAppBadge(n) : navigator.clearAppBadge()).catch(function () {}); } catch (e) {}
  }

  function tick() {
    clearTimeout(TIMER);
    if (OFFED) return;
    if (!token()) { if (N) paint(0); return plan(); }
    if (document.hidden || BUSY) return plan();
    BUSY = true;
    call('/unread').then(function (j) {
      if (!j.on) { OFFED = true; return; }
      if (!j.login) { if (N) paint(0); return; }
      UID = j.uid;
      if (j.call) ringing(j.call.id);
      var m = mai(), at = m && m.seeing ? m.seeing() : 0, seen = {}, fresh = null;
      try { seen = JSON.parse(get(SEEN) || '{}'); } catch (e) {}
      if (seen.uid !== UID) seen = { uid: UID };
      j.top.forEach(function (x) {
        if (x.v > (seen[x.key] || 0)) { seen[x.key] = x.v; if (!(x.room && x.room === at) && (!fresh || x.hot)) fresh = fresh && fresh.hot ? fresh : x; }
      });
      put(SEEN, JSON.stringify(seen));
      if (card && !fresh && !j.top.some(function (x) { return x.key === card.dataset.key; })) hide();  // đã đọc rồi
      if (j.n !== N || fresh) { paint(j.n); if (m && m.sync) m.sync(); }
      if (fresh) show(fresh);
    }).catch(function () {}).then(function () { BUSY = false; plan(); });
  }
  function plan() { clearTimeout(TIMER); if (!OFFED) TIMER = setTimeout(tick, Date.now() - USED < 180000 ? 10000 : 20000); }  // thông báo đẩy có thể tới trễ hoặc bị máy chặn: trang đang mở vẫn tự hỏi, kịp trong 45 giây đổ chuông

  /* ---------- thẻ báo ở đầu trang ---------- */
  var card = null, htimer = 0, AC = null;
  var css = '#x24nt{position:fixed;left:12px;right:12px;top:calc(env(safe-area-inset-top) + 10px);z-index:2147483000;margin:0 auto;max-width:440px;display:flex;align-items:center;gap:12px;box-sizing:border-box;padding:12px 8px 12px 14px;background:#fff;color:#111827;border:1px solid #dfe7e2;border-radius:16px;box-shadow:0 12px 34px rgba(11,32,58,.24);font:400 16px/1.4 "Be Vietnam Pro",system-ui,sans-serif;animation:x24nt .22s ease-out}' +
    '#x24nt.hot{border:2px solid #B42318;background:#FFF5F4}#x24nt button{all:unset;box-sizing:border-box;cursor:pointer;-webkit-tap-highlight-color:transparent}#x24nt button:focus-visible{outline:3px solid #008B3E;outline-offset:2px;border-radius:10px}' +
    '#x24nt .go{flex:1;min-width:0;display:flex;align-items:center;gap:12px;min-height:48px}#x24nt img{width:44px;height:44px;border-radius:12px;flex:none}#x24nt .go span{min-width:0}#x24nt b{display:block;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#x24nt small{display:block;font-size:15px;color:#475467}' +
    '#x24nt .x{width:44px;height:44px;display:grid;place-items:center;flex:none;color:#667085}#x24nt .x svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}' +
    '#x24tab .mai .ring .un{position:absolute;right:-8px;top:-4px;min-width:22px;height:22px;box-sizing:border-box;padding:0 6px;border-radius:999px;background:#D92D20;color:#fff;border:2px solid #fff;font:800 12px/18px "Be Vietnam Pro",system-ui,sans-serif;text-align:center;z-index:3}' +
    '@keyframes x24nt{from{transform:translateY(-24px);opacity:0}to{transform:none;opacity:1}}@media(prefers-reduced-motion:reduce){#x24nt{animation:none}}';
  function hide() { clearTimeout(htimer); if (card) { card.remove(); card = null; } }
  function show(d) {
    if (card && card.classList.contains('hot') && !d.hot) return;
    hide();
    card = document.createElement('div'); card.id = 'x24nt'; card.className = d.hot ? 'hot' : ''; card.dataset.key = d.key || ''; card.setAttribute('role', d.hot ? 'alert' : 'status');
    card.innerHTML = '<button type="button" class="go"><img src="/assets/icon-192.png" alt=""><span><b></b><small></small></span></button><button type="button" class="x" aria-label="Đóng"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>';
    card.querySelector('b').textContent = d.t; card.querySelector('small').textContent = d.b;
    card.querySelector('.go').onclick = function () { open(d); }; card.querySelector('.x').onclick = hide;
    document.body.appendChild(card);
    if (!d.hot) htimer = setTimeout(hide, 9000);
    ring(d.hot);
  }
  /* hai tiếng "ting" ngắn; trình duyệt chỉ cho kêu sau khi khách đã chạm vào trang */
  function wakeAudio() { try { AC = AC || new (window.AudioContext || window.webkitAudioContext)(); if (AC.state === 'suspended') AC.resume(); } catch (e) {} }
  function ring(hot) {
    try { if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) navigator.vibrate(hot ? [300, 120, 300] : [120, 60, 120]); } catch (e) {}
    if (!AC || AC.state !== 'running') return;
    [[880, 0], [1318, .16]].concat(hot ? [[880, .5], [1318, .66]] : []).forEach(function (n) {
      var o = AC.createOscillator(), g = AC.createGain(), t = AC.currentTime + n[1];
      o.type = 'sine'; o.frequency.value = n[0]; g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.22, t + .02); g.gain.exponentialRampToValueAtTime(.0001, t + .32);
      o.connect(g); g.connect(AC.destination); o.start(t); o.stop(t + .34);
    });
  }

  /* ---------- thông báo đẩy ---------- */
  var ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var can = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window && window.isSecureContext;
  /* trong app Android Xanh24 Go!: WebView không có thông báo đẩy, app tự nhận tin rồi báo lại (android/go/.../Push.kt). Bản app cũ chưa có thì mời cập nhật. */
  var INAPP = /Xanh24GoApp\//.test(navigator.userAgent), APP = INAPP && window.X24GoCan && window.X24GoCan.push && window.X24GoPort ? { perm: '', sub: null } : null, WAITS = [];
  if (INAPP) can = false;
  function native(m) { m.k = 'push'; window.X24GoPort.postMessage(JSON.stringify(m)); }
  function ask(m) {  /* app trả lời qua X24PushSay; hỏi quyền thì chờ người dùng bấm nên để lâu */
    return new Promise(function (ok, no) {
      var w = function (s) { clearTimeout(t); s.err ? no(new Error(s.err)) : ok(s); }, t = setTimeout(function () { WAITS = WAITS.filter(function (x) { return x !== w; }); no(new Error('Máy chưa trả lời. Bạn thử lại nhé.')); }, m.on ? 60000 : 4000);
      WAITS.push(w); native(m);
    });
  }
  if (APP) {
    window.X24PushSay = function (s) { var was = APP.perm; APP.perm = s.perm; APP.sub = s.sub; var l = WAITS; WAITS = []; l.forEach(function (w) { w(s); }); if (was && was !== s.perm) { if (s.perm === 'ok') resync(); window.dispatchEvent(new Event('x24notify')); } };
    window.X24PushGot = function (d) {
      if (d.test) { if (GOT) GOT(); return true; }
      if (OFFED || !token()) return false;
      if (d.call) ringing(d.call);
      var c = mai(), at = c && c.seeing ? c.seeing() : 0;
      if (d.room && d.room === at) c.wake();
      BUSY = false; tick(); return true;
    };
  }
  function appSub() {
    return call('/push').then(function (r) {
      if (!r.on) throw new Error('Thông báo đang tạm tắt.');
      return ask({ on: true, key: r.key });
    }).then(function (s) {
      if (s.perm !== 'ok' || !s.sub) throw new Error('Bạn chưa cho phép thông báo.');
      var b = { endpoint: s.sub.endpoint, keys: s.sub.keys };
      return call('/push', b).then(function () { SUBBED = true; put(OFF, ''); put(SYNC, mark(b) + Date.now()); return b; });
    });
  }
  /* app: bản app cũ, chưa nhận được thông báo · ios: iPhone chưa thêm vào Màn hình chính · no: trình duyệt không hỗ trợ · ask: chưa hỏi · denied: đã chặn · off: đang tắt · on: đang bật */
  function state() {
    if (APP) return APP.perm === 'denied' ? 'denied' : APP.perm === 'ok' && SUBBED ? 'on' : APP.perm === 'ok' ? 'off' : 'ask';
    if (INAPP) return 'app';
    if (!can) return ios ? 'ios' : 'no';
    if (Notification.permission === 'denied') return 'denied';
    if (Notification.permission !== 'granted') return 'ask';
    return SUBBED ? 'on' : 'off';
  }
  function reg() { return navigator.serviceWorker.register('/sw.js').then(function () { return navigator.serviceWorker.ready; }); }
  var bytes = function (s) { var b = atob(s.replace(/-/g, '+').replace(/_/g, '/')), a = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a; };
  function same(sub, key) {
    var k = sub.options && sub.options.applicationServerKey; if (!k) return true;
    k = new Uint8Array(k); return k.length === key.length && k.every(function (v, i) { return v === key[i]; });
  }
  function subscribe() {
    if (APP) return appSub();
    return Promise.all([reg(), call('/push')]).then(function (r) {
      if (!r[1].on) throw new Error('Thông báo đang tạm tắt.');
      var key = bytes(r[1].key), pm = r[0].pushManager;
      return pm.getSubscription().then(function (s) {
        if (s && !same(s, key)) return s.unsubscribe().then(function () { return null; });
        return s;
      }).then(function (s) { return s || pm.subscribe({ userVisibleOnly: true, applicationServerKey: key }); });
    }).then(function (s) { return call('/push', s.toJSON()).then(function () { SUBBED = true; put(OFF, ''); put(SYNC, mark(s) + Date.now()); return s; }); });
  }
  var SYNC = 'x24_nt_sync', mark = function (s) { return token().slice(-12) + '|' + s.endpoint.slice(-16) + '|'; };
  /* gọi thẳng trong lúc khách bấm nút: iPhone chỉ hỏi quyền khi đó */
  function enable() {
    if (APP) return appSub().then(function (s) { return call('/push/test', { endpoint: s.endpoint }).catch(function () {}).then(function () { return 'on'; }); });
    if (!can) return Promise.reject(new Error('Trình duyệt này chưa nhận được thông báo.'));
    return Promise.resolve(Notification.requestPermission()).then(function (p) {
      if (p !== 'granted') throw new Error(p === 'denied' ? 'Bạn đã chặn thông báo của Xanh24.' : 'Bạn chưa cho phép thông báo.');
      return subscribe();
    }).then(function (s) { return call('/push/test', { endpoint: s.endpoint }).catch(function () {}).then(function () { return 'on'; }); });
  }
  /* thử chuông: gửi một thông báo thật từ máy chủ, xem máy này có nhận được trong 12 giây không */
  var GOT = null;
  function test() {
    return subscribe().then(function (s) {
      return new Promise(function (ok, no) {
        var t = setTimeout(function () { GOT = null; ok(false); }, 12000);
        GOT = function () { clearTimeout(t); GOT = null; ok(true); };
        call('/push/test', { endpoint: s.endpoint, ring: true }).catch(function (e) { clearTimeout(t); GOT = null; no(e); });
      });
    });
  }
  function current() {
    if (APP) return Promise.resolve(APP.sub && { endpoint: APP.sub.endpoint, unsubscribe: function () { return ask({ on: false }); } });
    if (!can) return Promise.resolve(null);
    return navigator.serviceWorker.getRegistration('/').then(function (r) { return r ? r.pushManager.getSubscription() : null; }).catch(function () { return null; });
  }
  function disable(keep) {
    if (!keep) put(OFF, '1');
    return current().then(function (s) { SUBBED = false; if (!s) return; return Promise.all([call('/push/off', { endpoint: s.endpoint }).catch(function () {}), s.unsubscribe().catch(function () {})]); });
  }
  /* đăng xuất: máy này thôi nhận tin của tài khoản vừa rời; không để khách chờ quá 1 giây */
  function logout() { put(SEEN, ''); put(SYNC, ''); paint(0); hide(); return Promise.race([disable(true), new Promise(function (r) { setTimeout(r, 1000); })]); }
  /* đã cho phép từ trước: nối lại máy này với tài khoản đang đăng nhập (đổi tài khoản, trình duyệt đổi địa chỉ nhận tin) */
  var READY = Promise.resolve();
  function resync() {
    if (APP) {  /* đã cho app hiện thông báo: tự nối, không bắt bấm thêm */
      if (get(OFF) || !token()) return READY;
      return (READY = (APP.perm ? Promise.resolve(APP) : ask({})).then(function (s) {
        if (s.perm !== 'ok') return;
        var k = get(SYNC); if (s.sub && k.indexOf(mark(s.sub)) === 0 && Date.now() - k.slice(mark(s.sub).length) < 864e5) { SUBBED = true; return; }
        return appSub();
      }).catch(function () {}));
    }
    if (!can || Notification.permission !== 'granted' || get(OFF) || !token()) return READY;
    return (READY = current().then(function (s) {  /* cùng tài khoản, cùng máy: mỗi ngày báo máy chủ một lần là đủ */
      var k = get(SYNC); if (s && k.indexOf(mark(s)) === 0 && Date.now() - k.slice(mark(s).length) < 864e5) { SUBBED = true; return; }
      return subscribe();
    }).catch(function () {}));
  }

  if (can) navigator.serviceWorker.addEventListener('message', function (e) {
    var m = e.data || {};
    if (m.x24 === 'open') { if (e.ports[0]) e.ports[0].postMessage(1); return open(m.d || {}); }
    if (m.x24 === 'loud?') { if (e.ports[0]) e.ports[0].postMessage(!!(AC && AC.state === 'running') || !!(window.X24Call && window.X24Call.loud && window.X24Call.loud())); return; }
    if (m.x24 !== 'push') return;
    if ((m.d || {}).test) { if (GOT) GOT(); return; }
    var c = mai(), at = c && c.seeing ? c.seeing() : 0, d = m.d || {};
    if (d.call && !document.hidden) ringing(d.call);
    if (d.room && d.room === at) { c.wake(); clear(d.room); }
    BUSY = false; tick();
  });
  /* đọc rồi thì gỡ thông báo của cuộc trò chuyện đó khỏi khay */
  function clear(room) {
    if (APP) return native({ clear: +room || 0 });
    if (!can) return;
    navigator.serviceWorker.getRegistration('/').then(function (r) { return r ? r.getNotifications() : []; }).then(function (l) {
      l.forEach(function (n) { if (room ? n.data && n.data.room === room : !/^(room|call)-/.test(n.tag)) n.close(); });
    }).catch(function () {});
  }

  window.X24Notify = { app: !!APP, settings: function () { native({ settings: true }); }, state: state, enable: enable, test: test, disable: disable, logout: logout, clear: clear, resync: resync, call: dial, ready: function () { return READY; }, tick: function () { BUSY = false; tick(); } };
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  ['pointerdown', 'keydown'].forEach(function (k) { document.addEventListener(k, wakeAudio, { once: true, passive: true }); });
  document.addEventListener('pointerdown', function () { USED = Date.now(); }, { passive: true });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { USED = Date.now(); tick(); } });
  resync(); tick();
  var Q = new URLSearchParams(location.search);
  if (Q.get('call')) {  /* mở từ thông báo có cuộc gọi đến */
    ringing(Q.get('call'), { tell: true, answer: Q.get('ans') === '1' });
    Q.delete('call'); Q.delete('ans'); try { history.replaceState(history.state, '', location.pathname + (Q.toString() ? '?' + Q : '') + location.hash); } catch (e) {}
  }
  if (window.X24Auth) window.X24Auth.onChange(function () { BUSY = false; hide(); resync(); tick(); });
  window.dispatchEvent(new Event('x24notify'));
})();
