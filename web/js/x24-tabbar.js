/* Thanh tab chân trang dùng chung trên điện thoại (≤ 760px) cho mọi trang người dùng của xanh24.com:
 *   Khám phá (gồm Sự kiện) | Giải trí (X24 Comedy) | avatar Mai ở giữa, bấm mở cửa sổ trò chuyện | Quảng cáo | Tiện ích (công cụ, app tải về)
 * Trang cá nhân, Túi Xu, đăng xuất nằm ở nút tài khoản trên đầu trang (x24-topbar.js).
 * Nhúng bằng <script src="/js/x24-tabbar.js" defer></script>. Không chạy khi trang nằm trong khung (popup Mai).
 * Trang có phần tử cố định ở đáy dùng biến CSS --x24tab (chiều cao thanh, chưa gồm vùng an toàn) để đẩy lên.
 */
(function () {
  'use strict';
  if (window.__x24tab) return;
  window.__x24tab = true;
  var inFrame = false;
  try { inFrame = window.self !== window.top; } catch (e) { inFrame = true; }
  if (inFrame || /[?&]embed=1\b/.test(location.search)) return;

  // Báo có tin nhắn của người thân, bạn bè: số đỏ trên nút Mai, thẻ báo đầu trang, thông báo đẩy (js/x24-notify.js)
  var nt = document.createElement('script'); nt.src = '/js/x24-notify.js'; nt.async = true; document.head.appendChild(nt);
  // Mai nhắc sạc pin (js/x24-batt.js)
  var bt = document.createElement('script'); bt.src = '/js/x24-batt.js'; bt.async = true; document.head.appendChild(bt);

  var H = 62; // chiều cao thanh (px), chưa gồm env(safe-area-inset-bottom)
  var ls = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  var path = location.pathname;

  var IC = {
    compass: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/></svg>',
    ad: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 15l2.2-6h.6L12 15M7.8 13h3.4M14.5 9v6h1.6a3 3 0 0 0 0-6z"/></svg>',
    grid: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6.5" height="6.5" rx="1.8"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.8"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.8"/><path d="M16.75 13.8v6M13.75 16.8h6"/></svg>',
    film: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="m10 9 5 3-5 3z"/></svg>',
    x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>'
  };
  var tabs = [
    { k: 'kp', label: 'Khám phá', icon: IC.compass, href: '/kham-pha' },
    { k: 'gt', label: 'Giải trí', icon: IC.film, href: '/giai-tri' },
    { k: 'mai' },
    { k: 'qc', label: 'Quảng cáo', icon: IC.ad, href: '/partner' },
    { k: 'ti', label: 'Tiện ích', icon: IC.grid, href: '/tien-ich' }
  ];
  function current() {
    if (/^\/(kham-pha|events|ban-do|truong)(\/|$)/.test(path) || (path === '/' && /[?&]mode=web\b/.test(location.search))) return 'kp';
    if (/^\/(giai-tri|films|phim-ngan)(\/|$)/.test(path)) return 'gt';
    if (/^\/guest(\/|$)/.test(path)) return 'mai';
    if (/^\/(partner|go\/app)(\/|$)/.test(path)) return 'qc';
    if (/^\/(tien-ich|scan|games)(\/|$)/.test(path)) return 'ti';
    if (/^\/dashboard\/user/.test(path)) return /^#(profile|xu)/.test(location.hash) ? '' : 'kp';
    return '';
  }

  var css = '' +
    ':root{--x24tab:0px}' +
    '#x24tab,#x24mai{display:none}' +
    // cửa sổ Mai nằm ngoài mức 760px: xoay ngang điện thoại là rộng hơn mức đó, nhạc và phim đang mở vẫn phải hiện
    '#x24mai{position:fixed;inset:0;z-index:2000;background:rgba(11,32,58,.55);align-items:flex-end;justify-content:center}' +
    '#x24mai.open{display:flex}' +
    '#x24mai .sheet{position:relative;width:100%;height:calc(100% - 46px - env(safe-area-inset-top));background:#f7f9fb;border-radius:20px 20px 0 0;overflow:hidden;box-shadow:0 -12px 40px rgba(0,0,0,.25);animation:x24up .22s ease-out}' +
    '#x24mai iframe{border:0;width:100%;height:100%;display:block;background:#f7f9fb}' +
    '#x24mai .close{all:unset;position:absolute;top:calc(env(safe-area-inset-top) + 5px);right:12px;z-index:2;width:36px;height:36px;border-radius:12px;background:#fff;display:grid;place-items:center;box-shadow:0 2px 10px rgba(0,0,0,.12);cursor:pointer;color:#172b46}' +
    '#x24mai .close svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}' +
    /* đang nghe nhạc mà đóng Mai: trình phát thu vào khung nhỏ ở góc, hình vẫn hiện nên nhạc không ngắt */
    '#x24mai.mini{inset:auto;right:10px;bottom:calc(' + (H + 34) + 'px + env(safe-area-inset-bottom));width:220px;height:260px;z-index:89;background:none}#x24mai.mini .sheet{height:100%;border-radius:16px;animation:none;background:#000}#x24mai.mini .close{display:none}' +
    '#x24mai.full .sheet,#x24mai.pip .sheet{height:100%;border-radius:0;animation:none}#x24mai.full .close,#x24mai.pip .close{display:none}#x24mai.full{z-index:2147483000}#x24mai.pip{inset:0;width:auto;height:auto;z-index:2147483000}' +
    '@media(max-width:760px){' +
    ':root{--x24tab:' + H + 'px;--x24tabb:calc(' + H + 'px + env(safe-area-inset-bottom))}' +
    'body{padding-bottom:calc(' + H + 'px + env(safe-area-inset-bottom))!important}' +
    '#x24tab{display:grid;grid-template-columns:repeat(5,1fr);align-items:end;position:fixed;left:0;right:0;bottom:0;z-index:90;height:calc(' + H + 'px + env(safe-area-inset-bottom));padding:0 4px env(safe-area-inset-bottom);background:rgba(255,255,255,.97);border-top:1px solid #e4eaf1;box-shadow:0 -6px 20px rgba(17,51,91,.06);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);font:600 11px/1.2 "Be Vietnam Pro",system-ui,-apple-system,sans-serif}' +
    '#x24tab a,#x24tab button{all:unset;box-sizing:border-box;cursor:pointer;height:' + H + 'px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:#697c91;text-align:center;-webkit-tap-highlight-color:transparent}' +
    '#x24tab a span{white-space:nowrap}' +
    '#x24tab svg{width:23px;height:23px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}' +
    '#x24tab .on{color:#008B3E}#x24tab .on svg{stroke-width:2.2}' +
    '#x24tab .mai{position:relative;justify-content:flex-end;padding-bottom:6px;color:#111827}' +
    '#x24tab .mai .ring{position:absolute;left:50%;top:-24px;transform:translateX(-50%);width:58px;height:58px;border-radius:50%;background:#111827;box-shadow:0 6px 16px rgba(15,30,46,.28)}' +
    '#x24tab .mai .ring::before{content:"";position:absolute;inset:-3px;border-radius:50%;background:conic-gradient(#16A34A,rgba(22,163,74,0) 28%,#FF5500 50%,rgba(255,85,0,0) 78%,#16A34A);animation:x24spin 2.4s linear infinite;z-index:0}' +
    '#x24tab .mai .ring::after{content:"";position:absolute;inset:1px;border-radius:50%;background:#111827;z-index:0}' +
    '#x24tab .mai video,#x24tab .mai img{position:absolute;inset:3px;width:calc(100% - 6px);height:calc(100% - 6px);border-radius:50%;object-fit:cover;z-index:1}' +
    '#x24tab .mai .dot{position:absolute;right:2px;bottom:3px;width:12px;height:12px;border-radius:50%;background:#16A34A;border:2px solid #fff;z-index:2}' +
    '#x24tab .mai b{font-weight:800}#x24tab .mai.on{color:#008B3E}' +
    '@keyframes x24spin{to{transform:rotate(360deg)}}' +
    '@media(prefers-reduced-motion:reduce){#x24tab .mai .ring::before{animation:none}}' +
    '@keyframes x24up{from{transform:translateY(40px);opacity:.4}to{transform:none;opacity:1}}' +
    '}';

  function build() {
    if (document.getElementById('x24tab')) return;
    var st = document.createElement('style'); st.id = 'x24tab-css'; st.textContent = css;
    document.head.appendChild(st);
    document.documentElement.classList.add('has-x24tab');
    var cur = current();
    var nav = document.createElement('nav');
    nav.id = 'x24tab'; nav.setAttribute('aria-label', 'Điều hướng chính');
    nav.innerHTML = tabs.map(function (t) {
      if (t.k === 'mai') {
        return '<button type="button" class="mai' + (cur === 'mai' ? ' on' : '') + '" data-x24mai aria-label="Hỏi Mai, trợ lý ảo Xanh24">' +
          '<span class="ring"><video autoplay muted loop playsinline preload="metadata" poster="/sb/media/mai-fab.jpg" aria-hidden="true"><source src="/sb/media/mai-fab.mp4" type="video/mp4"></video><i class="dot"></i></span><b>Hỏi Mai</b></button>';
      }
      return '<a href="' + t.href + '" data-k="' + t.k + '"' + (cur === t.k ? ' class="on" aria-current="page"' : '') + '>' + t.icon + '<span>' + t.label + '</span></a>';
    }).join('');
    document.body.appendChild(nav);
    films();

    nav.querySelector('[data-x24mai]').addEventListener('click', function () {
      if (cur === 'mai') { window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }); return; }
      openMai();
    });
    // Trên /dashboard/user các tab dùng #hash: cập nhật trạng thái khi đổi hash
    window.addEventListener('hashchange', function () {
      var c = current();
      [].forEach.call(nav.querySelectorAll('a[data-k]'), function (a) {
        var on = a.dataset.k === c; a.classList.toggle('on', on);
        if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      });
    });
  }

  // Chưa có phim công khai (server/film_studio.py) thì ẩn mọi lối vào phim [data-films]; nhớ kết quả để lần sau hiện ngay, không giật
  function films() {
    var show = function (on) {
      [].forEach.call(document.querySelectorAll('[data-films]'), function (a) { a.hidden = !on; });
    };
    show(ls('x24_films') === '1');
    fetch('/api/public/films?limit=1').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j) return; var on = !!(j.items || []).length; show(on);
      try { localStorage.setItem('x24_films', on ? '1' : ''); } catch (e) {}
    }).catch(function () {});
  }

  var sheet = null;
  // want: true = mở mục Người thân & bạn bè, số = mở thẳng cuộc trò chuyện đó
  function openMai(want) {
    var room = typeof want === 'number' ? want : 0; want = want === true || room;
    var had = !!sheet;
    if (!sheet) {
      sheet = document.createElement('div');
      sheet.id = 'x24mai'; sheet.setAttribute('role', 'dialog'); sheet.setAttribute('aria-modal', 'true'); sheet.setAttribute('aria-label', 'Trò chuyện với Mai');
      sheet.innerHTML = '<button type="button" class="close" aria-label="Đóng">' + IC.x + '</button><div class="sheet"><iframe title="Trò chuyện với Mai" src="/guest/?embed=1' + (want ? '&tab=kn' + (room ? '&room=' + room : '') : '') + '" allow="microphone; autoplay; clipboard-write; web-share"></iframe></div>';
      document.body.appendChild(sheet);
      sheet.addEventListener('click', function (e) { if (e.target === sheet || e.target.closest('.close')) closeMai(); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeMai(); });
    }
    var small = sheet.classList.contains('mini'); sheet.classList.remove('mini'); sheet.classList.add('open'); ears(true);
    if (small) try { sheet.querySelector('iframe').contentWindow.MaiMusic.mini(false); } catch (e) {}
    if (had) try { var m = sheet.querySelector('iframe').contentWindow.MaiCare; if (m) { if (want) m.go(room); else m.wake(); } } catch (e) {}
    document.documentElement.style.overflow = 'hidden';
  }
  /** Gọi "Mai ơi" (mai-wake.js): chỉ một nơi được mở micro, cửa sổ Mai hoặc trang phía sau. */
  function ears(open) {
    try { if (window.MaiWake) window.MaiWake.pause('sheet', open); var w = sheet.querySelector('iframe').contentWindow; if (w.MaiWake) w.MaiWake.pause('sheet', !open); } catch (e) {}
  }
  function closeMai() {
    if (!sheet || sheet.classList.contains('mini')) return;
    var mu = null; try { mu = sheet.querySelector('iframe').contentWindow.MaiMusic; } catch (e) {}
    if (mu && mu.active()) { sheet.classList.add('mini'); mu.mini(true); } else sheet.classList.remove('open');
    ears(false);
    // Khung chỉ bị ẩn chứ không tắt: phải bảo Mai ngừng nói, ngừng nghe
    try { var w = sheet.querySelector('iframe').contentWindow; if (w.MaiSpeak) w.MaiSpeak.stop(); if (w.MaiVoice && w.MaiVoice.cancel) w.MaiVoice.cancel(); } catch (e) {}
    document.documentElement.style.overflow = '';
  }
  window.x24OpenMai = openMai;
  /** App Android vừa nghe "Mai ơi": mở ô chat và nghe câu hỏi ngay. Trả về false thì app thử lại (trang chưa tải xong). */
  window.x24Wake = function () {
    if (window.X24Call && window.X24Call.busy && window.X24Call.busy()) return true;
    var open = sheet && sheet.classList.contains('open');
    if (!open && window.MaiWake && window.MaiWake.woke()) return true;
    if (!open && current() === 'mai') return false;
    openMai();
    try { var w = sheet.querySelector('iframe').contentWindow; return !!(w.MaiWake && w.MaiWake.woke()); } catch (e) { return false; }
  };
  window.x24MaiGone = function () { if (sheet) { sheet.classList.remove('open', 'mini'); try { sheet.querySelector('iframe').contentWindow.MaiMusic.mini(false); } catch (e) {} } };
  /** Nút Quay lại của app Android (android/go): có cửa sổ đang mở thì đóng nó và trả true, app không lùi trang nữa. */
  window.x24Back = function () {
    if (window.x24MusBack && window.x24MusBack()) return true;
    if (sheet && sheet.classList.contains('open') && !sheet.classList.contains('mini')) { closeMai(); return true; }
    return !!(window.X24Top && X24Top.close && X24Top.close());
  };

  if (document.body) build(); else document.addEventListener('DOMContentLoaded', build);
})();
