/* Đầu trang dùng chung cho mọi trang người dùng của xanh24.com: lúc nào cũng có trạng thái đăng nhập và nút menu.
 *   <script src="/js/x24-topbar.js" data-hide=".hd"></script>   đặt ngay sau <body> (cần x24-auth.js trước đó)
 * Điện thoại (≤ 760px): tự vẽ thanh đầu trang và ẩn đầu trang riêng của trang (data-hide). Máy tính: giữ đầu trang riêng,
 * chỗ nào có <span data-x24me></span> thì đặt nút tài khoản vào đó.
 *   data-extra="app"   thêm nút Tải app (trang chủ)      data-extra="qr"  thêm nút Quét QR (trang Mai)
 *   data-login="#acct" trang có ô đăng nhập riêng: bấm Đăng nhập thì mở ô đó thay vì sang /cms/login
 *   data-bar="0"       không vẽ thanh, chỉ dùng X24Top.mount(phần tử) (bản đồ, trình xem phim)
 * X24Top.more = [[nhãn, hàm], …]  mục riêng của trang trong menu tài khoản.
 */
(function () {
  'use strict';
  if (window.X24Top) return;
  var me = document.currentScript, opt = (me && me.dataset) || {}, A = window.X24Auth;
  var inFrame = false;
  try { inFrame = window.self !== window.top; } catch (e) { inFrame = true; }
  if (inFrame || !A || /[?&](embed=1|the=)/.test(location.search)) return;

  var I = function (d) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + d + '</svg>'; };
  var IC = {
    user: I('<circle cx="12" cy="8" r="4"/><path d="M4 21c.8-4.5 4-7 8-7s7.2 2.5 8 7"/>'),
    menu: I('<path d="M4 7h16M4 12h16M4 17h16"/>'), x: I('<path d="M6 6l12 12M18 6 6 18"/>'),
    xu: I('<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2"/>'),
    qr: I('<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M7 12h10"/>'),
    chat: I('<path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z"/>'),
    ad: I('<path d="M3 10v4a1 1 0 0 0 1 1h3l9 4V5L7 9H4a1 1 0 0 0-1 1zM19.5 9.5a4 4 0 0 1 0 5"/>'),
    out: I('<path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/>'), home: I('<path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/>'),
    map: I('<path d="m9 4-6 2.5v13L9 17l6 3 6-2.5v-13L15 7z"/><path d="M9 4v13M15 7v13"/>'),
    bld: I('<path d="M5 21V4a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v17M16 9h3a1 1 0 0 1 1 1v11M3 21h18M8.5 7h4M8.5 11h4M8.5 15h4"/>'),
    work: I('<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V4h6v3M3 12h18"/>'),
    lock: I('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'),
    save: I('<path d="M6 4h12v16l-6-4-6 4z"/>')
  };
  var MENU = [
    ['/', 'home', 'Trang chủ'], ['/ban-do', 'map', 'Bản đồ Hà Nội'], ['/guest/?tab=kn', 'chat', 'Người thân và bạn bè'], ['/scan/', 'qr', 'Quét mã QR'], 0,
    ['/campaigns', 'ad', 'Đối tác quảng cáo'], ['/console?vai-tro=bql', 'bld', 'Quản trị toà nhà'], ['/console?vai-tro=tenant', 'work', 'Doanh nghiệp thuê'], 0,
    ['/alo', 'chat', 'Nhắn tin 0941 651 688'], ['/lien-he', 'bld', 'Về Synera Group'],
    ['/chinh-sach-bao-mat', 'lock', 'Chính sách bảo mật']
  ];
  var css = '' +
    '#x24top{display:none}' +
    '@media(max-width:760px){' +
    ':root{--x24top:calc(56px + env(safe-area-inset-top))}' +
    '#x24top{display:flex;align-items:center;gap:8px;position:sticky;top:0;z-index:40;box-sizing:border-box;width:100%;flex:none;height:calc(56px + env(safe-area-inset-top));padding:env(safe-area-inset-top) 12px 0;background:rgba(255,255,255,.96);border-bottom:1px solid #E3EAE5;-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}' +
    (opt.hide ? opt.hide + '{display:none!important}' : '') + '}' +
    '#x24top .lg{flex:none;display:block;margin-right:auto}#x24top .lg img{display:block;height:36px;width:auto}' +
    '.x24a{position:relative;display:inline-flex;align-items:center;gap:8px;font:600 14px/1.3 "Be Vietnam Pro",system-ui,-apple-system,sans-serif;color:#111827}' +
    '.x24a svg,.x24p svg,#x24top>a svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;flex:none}' +
    '.x24a>button,#x24top .ex{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:7px;height:42px;min-width:42px;border:1.5px solid #E3EAE5;border-radius:999px;background:#fff;color:#111827;font:700 14px/1 "Be Vietnam Pro",system-ui,sans-serif;white-space:nowrap;-webkit-tap-highlight-color:transparent}' +
    '.x24a>button:active,#x24top .ex:active{transform:scale(.96)}.x24a>button:focus-visible,#x24top .ex:focus-visible,.x24p a:focus-visible,.x24p button:focus-visible{outline:3px solid #16A34A;outline-offset:2px}' +
    '.x24a .ac{padding:0 14px 0 11px}.x24a .ac svg{color:#008B3E}.x24a .ac.in{padding:0 12px 0 4px}' +
    '.x24a .av,.x24p .av{display:grid;place-items:center;border-radius:50%;background:linear-gradient(135deg,#008B3E,#16A34A);color:#fff;font-weight:800;flex:none}.x24a .av{width:32px;height:32px;font-size:15px}' +
    '.x24a .ac b{max-width:84px;overflow:hidden;text-overflow:ellipsis;line-height:1.3;font-weight:700}' +
    '.x24a .mn{border-radius:13px}#x24top .ex{padding:0 13px}#x24top .ex.app{background:#008B3E;border-color:#008B3E;color:#fff}#x24top .ex.ic{padding:0}' +
    '.in-app #x24top .ex.app,.has-app #x24top .ex.app{display:none}' +
    '@media(max-width:350px){.x24a .ac b,.x24a .ac:not(.in) span{display:none}.x24a .ac,.x24a .ac.in{padding:0 4px}}' +
    '.x24a.dk>button{background:rgba(0,0,0,.45);border-color:rgba(255,255,255,.28);color:#fff}.x24a.dk .ac svg{color:#fff}' +
    '.x24p{position:fixed;z-index:2100;box-sizing:border-box;width:min(330px,calc(100vw - 20px));max-height:calc(100vh - 80px);max-height:calc(100dvh - 80px);overflow:auto;background:#fff;color:#111827;border:1px solid #E3EAE5;border-radius:20px;box-shadow:0 22px 60px rgba(17,24,39,.26);padding:8px;font:600 15px/1.35 "Be Vietnam Pro",system-ui,sans-serif;animation:x24pop .16s ease-out}' +
    '@keyframes x24pop{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.x24p{animation:none}}' +
    '.x24p a,.x24p button{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:12px;width:100%;min-height:48px;padding:8px 12px;border-radius:13px}' +
    '.x24p a:hover,.x24p button:hover{background:#F6F8F4}.x24p a>svg,.x24p button>svg{color:#008B3E}.x24p hr{border:0;border-top:1px solid #E3EAE5;margin:6px 10px}' +
    '.x24p .wh{display:flex;gap:12px;align-items:center;padding:10px 12px 12px}.x24p .av{width:46px;height:46px;font-size:20px}.x24p .wh div{min-width:0}.x24p .wh b{display:block;font-size:16.5px;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.x24p .wh small{display:block;color:#5B6470;font-weight:500;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
    '.x24p .wal{display:flex;align-items:center;gap:10px;margin:0 4px 6px;padding:12px 12px 12px 16px;border-radius:16px;background:linear-gradient(120deg,#006B30,#008B3E 60%,#16A34A);color:#fff}.x24p .wal div{flex:1}.x24p .wal small{display:block;font-size:12.5px;opacity:.92;font-weight:500}.x24p .wal b{font-size:21px;font-weight:800}.x24p .wal a{width:auto;min-height:40px;padding:0 16px;border-radius:999px;background:#FF5500;color:#fff;font-weight:700;white-space:nowrap}.x24p .wal a:hover{background:#E64D00}' +
    '.x24p .off,.x24p .off>svg{color:#C4320A}.x24p .on{background:#E6F4EC;color:#008B3E}';
  var st = document.createElement('style'); st.id = 'x24top-css'; st.textContent = css; document.head.appendChild(st);

  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var user = null, known = false, xu = null, seq = 0, spots = [], pop = null, by = null, API = {};
  var full = function () { return user ? String(user.full_name || user.username || '').trim() : ''; };
  var nick = function () { return full().split(/\s+/).pop() || 'Tài khoản'; };
  var letter = function () { return (nick().charAt(0) || 'X').toUpperCase(); };
  var isIn = function () { return !!A.token(); };

  function face(b) {
    var on = isIn(); b.className = 'ac' + (on ? ' in' : '');
    b.innerHTML = on ? (user ? '<span class="av">' + esc(letter()) + '</span>' : IC.user) + '<b>' + esc(nick()) + '</b>' : IC.user + '<span>Đăng nhập</span>';
    b.setAttribute('aria-label', on ? 'Tài khoản ' + full() : 'Đăng nhập');
    if (on) b.setAttribute('aria-haspopup', 'dialog'); else b.removeAttribute('aria-haspopup');
  }
  function paint() { spots.forEach(face); if (pop && pop.dataset.k === 'me') { if (isIn()) fill(); else close(); } }

  // Hỏi máy chủ tên và số Xu. Mạng lỗi: giữ nút Tài khoản, không hiện lại Đăng nhập.
  function load() {
    var my = ++seq; user = null; xu = null; known = false; paint();
    if (!isIn()) return;
    A.me().then(function (r) { if (my !== seq) return; user = r && r.user; known = true; paint(); if (r) return wallet(my); }).catch(function () {});
  }
  function wallet(my) {
    return fetch('/api/xu/me', { headers: { Authorization: 'Bearer ' + A.token() }, cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (w) {
      if (!w || my !== seq) return; xu = (w.xu_mua || 0) + (w.xu_thuong || 0) + (w.xu_qua || 0); paint();
    });
  }

  var row = function (r) { var on = r[0] === location.pathname; return '<a href="' + r[0] + '"' + (on ? ' class="on" aria-current="page"' : '') + '>' + IC[r[1]] + '<span>' + r[2] + '</span></a>'; };
  function fill() {
    if (pop.dataset.k === 'mn') { pop.innerHTML = MENU.map(function (r) { return r ? row(r) : '<hr>'; }).join(''); return; }
    var sub = user ? (user.phone || user.email || user.username || '') : known ? '' : 'Đang tải thông tin…', more = API.more || [];
    pop.innerHTML = '<div class="wh"><span class="av">' + esc(letter()) + '</span><div><b>' + esc(full() || 'Tài khoản của bạn') + '</b><small>' + esc(sub) + '</small></div></div>' +
      '<div class="wal"><div><small>Túi Xu</small><b>' + (xu == null ? '…' : xu.toLocaleString('vi-VN') + ' Xu') + '</b></div><a href="/tui-xu">Mở ví</a></div>' +
      row(['/dashboard/user#profile', 'user', 'Thông tin cá nhân']) + row(['/xac-thuc', 'lock', 'Xác thực giọng nói, chân dung']) + row(['/dashboard/user#saved', 'save', 'Địa điểm đã lưu']) + row(['/scan/#ma-cua-toi', 'qr', 'Mã của tôi']) +
      row(['/guest/?tab=kn', 'chat', 'Người thân và bạn bè']) + row(['/campaigns', 'ad', 'Quảng cáo của tôi']) +
      more.map(function (m, i) { return '<button type="button" data-m="' + i + '">' + IC.save + '<span>' + esc(m[0]) + '</span></button>'; }).join('') +
      '<hr><button type="button" class="off" data-out>' + IC.out + '<span>Đăng xuất</span></button>';
  }
  function close(focus) {
    if (!pop) return; pop.remove(); pop = null;
    if (by) { by.setAttribute('aria-expanded', 'false'); if (focus) by.focus(); } by = null;
  }
  function open(b, kind) {
    if (pop && by === b) return close();
    close(); by = b; b.setAttribute('aria-expanded', 'true');
    pop = document.createElement('div'); pop.className = 'x24p'; pop.dataset.k = kind; pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', kind === 'me' ? 'Tài khoản' : 'Menu'); fill();
    var r = b.getBoundingClientRect(), vw = document.documentElement.clientWidth; pop.style.top = r.bottom + 8 + 'px'; pop.style.right = Math.max(10, Math.min(vw - r.right, vw - 340)) + 'px';
    pop.addEventListener('click', function (e) {
      var t = e.target.closest('a,button'); if (!t) return;
      if (t.hasAttribute('data-out')) return logout();
      if (t.dataset.m) { var f = API.more[+t.dataset.m][1]; close(); return f(); }
      setTimeout(close);
    });
    document.body.appendChild(pop);
  }
  function logout() {
    close();
    var off = window.X24Notify ? window.X24Notify.logout() : Promise.resolve();   // gỡ thông báo đẩy trước khi xoá phiên
    off.catch(function () {}).then(function () { A.clear(); if (/^\/(dashboard\/user|partner|go\/app)/.test(location.pathname)) location.href = '/'; });
  }
  function login() {
    var own = opt.login && document.querySelector(opt.login);
    if (own && own.onclick) own.click(); else location.href = API.loginUrl || '/cms/login';
  }
  document.addEventListener('click', function (e) { if (pop && !pop.contains(e.target) && !by.contains(e.target)) close(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(true); });
  window.addEventListener('resize', function () { close(); });

  /** Đặt nút tài khoản (và nút menu) vào phần tử el. o: {menu: false, dark: true} */
  API.mount = function (el, o) {
    o = o || {}; if (!el || el.querySelector('.x24a')) return;
    var s = document.createElement('span'); s.className = 'x24a' + (o.dark ? ' dk' : '');
    var b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-expanded', 'false'); face(b); spots.push(b); s.appendChild(b);
    b.addEventListener('click', function () { if (isIn()) { open(b, 'me'); } else login(); });
    if (o.menu !== false) {
      var m = document.createElement('button'); m.type = 'button'; m.className = 'mn'; m.innerHTML = IC.menu; m.setAttribute('aria-label', 'Mở menu'); m.setAttribute('aria-expanded', 'false'); m.setAttribute('aria-haspopup', 'dialog');
      m.addEventListener('click', function () { open(m, 'mn'); }); s.appendChild(m);
    }
    el.appendChild(s);
  };
  API.login = login;
  API.close = function () { var had = !!pop; close(); return had; };
  window.X24Top = API;

  if (opt.bar !== '0' && document.body) {
    var h = document.createElement('header'); h.id = 'x24top';
    h.innerHTML = '<a class="lg" href="/" aria-label="Xanh24 Go! trang chủ"><img src="/assets/brand/logo-doc.png" alt="Xanh24 Go!" height="36"></a>' +
      (opt.extra === 'app' ? '<button type="button" class="ex app" data-app>Tải app</button>' : '') +
      (opt.extra === 'qr' ? '<a class="ex ic" href="/scan/" aria-label="Quét mã QR trên màn hình toà nhà" title="Quét QR">' + IC.qr + '</a>' : '');
    API.mount(h); me.parentNode.insertBefore(h, me.nextSibling);
    document.documentElement.classList.add('has-x24top');
  }
  var slots = function () { [].forEach.call(document.querySelectorAll('[data-x24me]'), function (e) { API.mount(e, { menu: e.dataset.x24me === 'menu' }); }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', slots); else slots();
  A.onChange(load); load();

  /* Đang chờ tiền của một đơn (js/x24-pay.js) mà trang bị tải lại lúc khách ở app ngân hàng: hỏi lại và báo ở trang đang mở */
  var resume = function () {
    var on = /[?&]x24_pay=/.test(location.search); try { on = on || !!localStorage.getItem('x24_pay_wait'); } catch (e) { /* bỏ qua */ }
    if (!on || window.top !== window) return;
    if (window.X24Pay) return window.X24Pay.resume();
    var s = document.createElement('script'); s.src = '/js/x24-pay.js'; s.onload = function () { window.X24Pay.resume(); }; document.head.appendChild(s);
  };
  if (document.readyState === 'complete') resume(); else window.addEventListener('load', resume);
})();
