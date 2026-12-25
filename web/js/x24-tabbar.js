/* Thanh tab chân trang dùng chung trên điện thoại (≤ 760px) cho mọi trang người dùng của xanh24.com:
 *   Khám phá | Sự kiện | Films (khi đã có phim) | (avatar Mai ở giữa, bấm mở cửa sổ trò chuyện) | Quảng cáo | Cá nhân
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

  var H = 62; // chiều cao thanh (px), chưa gồm env(safe-area-inset-bottom)
  var ls = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  var A = window.X24Auth, isIn = function () { return A ? !!A.token() : !!(ls('x24_cms_token') || ls('x24_go_token')); };
  var hrefs = function () { var on = isIn(); return { kp: on ? '/dashboard/user#discover' : '/?mode=web', cn: on ? '/dashboard/user#profile' : '/cms/login' }; }, H0 = hrefs();
  var path = location.pathname, hash = location.hash;

  var IC = {
    compass: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/></svg>',
    cal: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
    ad: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 15l2.2-6h.6L12 15M7.8 13h3.4M14.5 9v6h1.6a3 3 0 0 0 0-6z"/></svg>',
    user: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4.5 20.5c1.2-4 4-6 7.5-6s6.3 2 7.5 6"/></svg>',
    film: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="m10 9 5 3-5 3z"/></svg>',
    x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>'
  };
  var tabs = [
    { k: 'kp', label: 'Khám phá', icon: IC.compass, href: H0.kp },
    { k: 'sk', label: 'Sự kiện', icon: IC.cal, href: '/events/' },
    { k: 'film', label: 'Films', icon: IC.film, href: '/films' },
    { k: 'mai' },
    { k: 'qc', label: 'Quảng cáo', icon: IC.ad, href: '/partner' },
    { k: 'cn', label: 'Cá nhân', icon: IC.user, href: H0.cn }
  ];
  function current() {
    if (/^\/events(\/|$)/.test(path)) return 'sk';
    if (/^\/(films|phim-ngan)(\/|$)/.test(path)) return 'film';
    if (/^\/guest(\/|$)/.test(path)) return 'mai';
    if (/^\/(partner|go\/app)(\/|$)/.test(path)) return 'qc';
    if (/^\/(cms\/login|dashboard\/user)/.test(path) && (/^#profile/.test(location.hash) || /^\/cms\/login/.test(path))) return 'cn';
    if (/^\/dashboard\/user/.test(path) || path === '/') return 'kp';
    return '';
  }

  var css = '' +
    ':root{--x24tab:0px}' +
    '#x24tab,#x24mai{display:none}' +
    '@media(max-width:760px){' +
    ':root{--x24tab:' + H + 'px;--x24tabb:calc(' + H + 'px + env(safe-area-inset-bottom))}' +
    'body{padding-bottom:calc(' + H + 'px + env(safe-area-inset-bottom))!important}' +
    '#x24tab{display:grid;grid-template-columns:repeat(5,1fr);align-items:end;position:fixed;left:0;right:0;bottom:0;z-index:90;height:calc(' + H + 'px + env(safe-area-inset-bottom));padding:0 4px env(safe-area-inset-bottom);background:rgba(255,255,255,.97);border-top:1px solid #e4eaf1;box-shadow:0 -6px 20px rgba(17,51,91,.06);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);font:600 11px/1.2 "Be Vietnam Pro",system-ui,-apple-system,sans-serif}' +
    '#x24tab a,#x24tab button{all:unset;box-sizing:border-box;cursor:pointer;height:' + H + 'px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:#697c91;text-align:center;-webkit-tap-highlight-color:transparent}' +
    '#x24tab.films{grid-template-columns:2fr 2fr 2fr 2.4fr 3fr 3fr}#x24tab a[hidden]{display:none}' + // ba tab bên trái, hai tab bên phải: Mai vẫn đứng giữa
    '#x24tab a span{white-space:nowrap}@media(max-width:400px){#x24tab.films{padding-left:2px;padding-right:2px}#x24tab.films a{font-size:10px;letter-spacing:-.01em}}' +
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
    '#x24mai{position:fixed;inset:0;z-index:2000;background:rgba(11,32,58,.55);align-items:flex-end;justify-content:center}' +
    '#x24mai.open{display:flex}' +
    '#x24mai .sheet{position:relative;width:100%;height:calc(100% - 46px - env(safe-area-inset-top));background:#f7f9fb;border-radius:20px 20px 0 0;overflow:hidden;box-shadow:0 -12px 40px rgba(0,0,0,.25);animation:x24up .22s ease-out}' +
    '#x24mai iframe{border:0;width:100%;height:100%;display:block;background:#f7f9fb}' +
    '#x24mai .close{all:unset;position:absolute;top:calc(env(safe-area-inset-top) + 5px);right:12px;z-index:2;width:36px;height:36px;border-radius:12px;background:#fff;display:grid;place-items:center;box-shadow:0 2px 10px rgba(0,0,0,.12);cursor:pointer;color:#172b46}' +
    '#x24mai .close svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}' +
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
    films(nav);
    // vừa đăng nhập / đăng xuất trong cửa sổ Mai: tab Cá nhân, Khám phá trỏ đúng chỗ ngay
    if (A) A.onChange(function () { var h = hrefs(); ['kp', 'cn'].forEach(function (k) { nav.querySelector('[data-k=' + k + ']').href = h[k]; }); });

    nav.querySelector('[data-x24mai]').addEventListener('click', function () {
      if (cur === 'mai') { window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }); return; }
      openMai();
    });
    // Trên /dashboard/user các tab dùng #hash: cập nhật trạng thái khi đổi hash
    window.addEventListener('hashchange', function () {
      hash = location.hash; var c = current();
      [].forEach.call(nav.querySelectorAll('a[data-k]'), function (a) {
        var on = a.dataset.k === c; a.classList.toggle('on', on);
        if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      });
    });
  }

  // Mục Films chỉ hiện khi đã có phim công khai (server/film_studio.py); nhớ kết quả để lần sau hiện ngay, không giật
  function films(nav) {
    var show = function (on) {
      nav.classList.toggle('films', on); nav.querySelector('[data-k=film]').hidden = !on;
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
    sheet.classList.add('open'); ears(true);
    if (had) try { var m = sheet.querySelector('iframe').contentWindow.MaiCare; if (m) { if (want) m.go(room); else m.wake(); } } catch (e) {}
    document.documentElement.style.overflow = 'hidden';
  }
  /** Gọi "Mai ơi" (mai-wake.js): chỉ một nơi được mở micro, cửa sổ Mai hoặc trang phía sau. */
  function ears(open) {
    try { if (window.MaiWake) window.MaiWake.pause('sheet', open); var w = sheet.querySelector('iframe').contentWindow; if (w.MaiWake) w.MaiWake.pause('sheet', !open); } catch (e) {}
  }
  function closeMai() {
    if (!sheet) return;
    sheet.classList.remove('open'); ears(false);
    // Khung chỉ bị ẩn chứ không tắt: phải bảo Mai ngừng nói, ngừng nghe
    try { var w = sheet.querySelector('iframe').contentWindow; if (w.MaiSpeak) w.MaiSpeak.stop(); if (w.MaiVoice && w.MaiVoice.cancel) w.MaiVoice.cancel(); } catch (e) {}
    document.documentElement.style.overflow = '';
  }
  window.x24OpenMai = openMai;

  if (document.body) build(); else document.addEventListener('DOMContentLoaded', build);
})();
