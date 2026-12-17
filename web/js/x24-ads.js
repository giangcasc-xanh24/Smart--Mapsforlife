/* Vùng quảng cáo trên web Xanh24 Go! ("Nền tảng Xanh24 Go!", màn ảo mã WEB trong đội màn hình).
 *
 * Quảng cáo của Xanh24 Go! là quảng cáo DỌC (9:16, giống màn kiosk), nên mọi vùng đều dùng thẻ dọc, không cắt ảnh:
 *   - "rail"  : máy tính màn rộng: hai cột quảng cáo dọc cố định ở khoảng trống hai bên nội dung trang
 *               (trang gọi x24Ads.rails('.view') hoặc đặt <body data-x24ad-rails=".view">). Tự ẩn khi hai bên hẹp.
 *   - "strip" : (mặc định) dải thẻ dọc cuộn ngang, dùng trên điện thoại và khi không đủ chỗ đặt cột.
 *               Thêm lớp "rh" để dải tự ẩn khi đã có cột hai bên (tránh lặp quảng cáo).
 *   - "mini"  : dải thẻ dọc nhỏ (trang chat Mai trên điện thoại), thu gọn được.
 *   - "card"  : một thẻ dọc xoay vòng (cột phụ của trang Sự kiện).
 *   - "float" : một thẻ dọc nổi ở góc bản đồ, thu gọn thành nút "Quảng cáo".
 * Bấm vào thẻ → xem quảng cáo cỡ lớn (đủ khổ dọc), có nút tới địa điểm / trang quảng cáo nếu có.
 *
 * Đặt chỗ: <div data-x24ad="events" data-x24ad-style="strip"></div> hoặc x24Ads.zone(tên, kiểu, lớp) cho trang vẽ lại.
 * Nội dung lấy từ /api/public/web/ads. Không có nội dung → vùng ẩn hẳn.
 * Lượt hiển thị chiến dịch đối tác (thấy ≥ 1 giây, ≥ 50% diện tích) gửi /api/public/go/proof như lượt phát ở màn hình.
 */
(function () {
  'use strict';
  if (window.__x24ads) return;
  window.__x24ads = true;
  // Chỉ bỏ qua khi bị nhúng vào trang khác miền; cửa sổ Mai (khung cùng miền xanh24.com) vẫn hiện quảng cáo
  var foreign = false;
  try { foreign = window.self !== window.top && window.top.location.origin !== location.origin; } catch (e) { foreign = true; }

  var F = '"Be Vietnam Pro",system-ui,-apple-system,sans-serif';
  var CSS = '' +
    '.x24ad{position:relative;font:400 14px/1.4 ' + F + ';color:#111827;--cw:150px}' +
    '.x24ad[hidden]{display:none!important}' +
    /* thẻ dọc 9:16 */
    '.x24ad .pc{all:unset;box-sizing:border-box;position:relative;display:block;flex:none;width:var(--cw);aspect-ratio:9/16;border-radius:16px;overflow:hidden;background:#0B3D24;cursor:pointer;box-shadow:0 6px 18px rgba(17,24,39,.14);-webkit-tap-highlight-color:transparent}' +
    '.x24ad .pc:focus-visible{outline:3px solid #008B3E;outline-offset:2px}' +
    '.x24ad .pc img,.x24ad .pc video,.x24ad .pc iframe{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border:0;display:block}' +
    '.x24ad .pc iframe{pointer-events:none}' +
    '.x24ad .pc .cap{position:absolute;left:0;right:0;bottom:0;padding:26px 9px 8px;background:linear-gradient(transparent,rgba(5,12,22,.78));color:#fff;font-weight:700;font-size:12px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
    '.x24ad .pc .tg{position:absolute;top:7px;right:7px;font:700 9.5px/1 ' + F + ';letter-spacing:.03em;color:#fff;background:rgba(5,12,22,.45);border-radius:999px;padding:4px 7px}' +
    '.x24ad .gocard{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:14% 10%;gap:8px;background-size:cover;background-position:center}' +
    '.x24ad .gocard .em{font-size:calc(var(--cw) * .26);line-height:1}.x24ad .gocard b{font-size:calc(var(--cw) * .1 + 3px);line-height:1.22;text-shadow:0 1px 8px rgba(0,0,0,.35)}' +
    '.x24ad .gocard small{font-size:calc(var(--cw) * .06 + 4px);opacity:.9}' +
    /* đầu vùng: nhãn Tài trợ + link đặt quảng cáo */
    '.x24ad .hd{position:static;z-index:auto;background:none;border:0;-webkit-backdrop-filter:none;backdrop-filter:none;display:flex;align-items:center;justify-content:space-between;gap:8px;margin:0 0 8px;font-size:12px;color:#7a8799}' +
    '.x24ad .hd b{font-weight:700;letter-spacing:.04em;text-transform:uppercase;font-size:11px}' +
    '.x24ad .hd a{color:#008B3E;text-decoration:none;font-weight:700}' +
    '.x24ad .hd b:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:#FF5500;margin-right:6px;vertical-align:1px;animation:x24adL 1.6s ease-in-out infinite}' +
    '@keyframes x24adL{50%{opacity:.25}}' +
    '.x24ad .pc{transition:transform .2s}.x24ad .pc:hover{transform:translateY(-3px)}' +
    '.x24ad .hd .x{all:unset;cursor:pointer;color:#7a8799;font:700 15px/1 system-ui;padding:2px 4px;margin-left:6px}' +
    /* strip */
    '.x24ad .row{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;padding:2px 2px 8px;scrollbar-width:thin;-webkit-overflow-scrolling:touch}' +
    '.x24ad .row .pc{scroll-snap-align:start}' +
    '@media(max-width:760px){.x24ad{--cw:128px}.x24ad .hd .lg{display:none}}.x24ad .hd>*{white-space:nowrap}' +
    /* mini (Mai, điện thoại) */
    '.x24ad.mini{--cw:62px;margin:8px 0 0}.x24ad.mini .row{gap:8px;padding-bottom:4px}.x24ad.mini .pc{border-radius:10px;box-shadow:none}.x24ad.mini .cap,.x24ad.mini .tg{display:none}' +
    '.x24ad.mini .hd{margin-bottom:6px}.x24ad.mini.min .row{display:none}.x24ad .show{all:unset;display:none;cursor:pointer;color:#008B3E;font-weight:600;margin-left:6px}' +
    '.x24ad.mini.min .show{display:inline}.x24ad.min .x{display:none}' +
    /* card (một thẻ xoay vòng) */
    '.x24ad .one{display:flex;flex-direction:column;align-items:center;gap:8px}.x24ad.card .pc{width:100%;max-width:var(--cw)}.x24ad.card{--cw:260px}' +
    '.x24ad .dots{display:flex;gap:5px;justify-content:center}.x24ad .dots i{width:6px;height:6px;border-radius:50%;background:#d5dde7}.x24ad .dots i.on{background:#008B3E}' +
    /* rail (cột hai bên, máy tính) */
    '.x24ad.rail{position:fixed;z-index:15;width:var(--cw)}.x24ad.rail .hd{margin:0 0 6px;font-size:11px;white-space:nowrap}.x24ad.rail .hd b{font-size:10px}' +
    /* float (góc bản đồ) */
    '.x24ad.float{position:absolute;z-index:6;right:16px;bottom:36px;--cw:170px;background:rgba(255,255,255,.96);padding:8px;border-radius:18px;box-shadow:0 10px 30px rgba(17,24,39,.22)}' +
    '.x24ad.float{width:var(--cw);box-sizing:content-box}.x24ad.float .hd{margin:0 0 6px;font-size:10.5px;white-space:nowrap}.x24ad.float .hd b{font-size:10px}.x24ad.float .hd .x{margin-left:2px}.x24ad.float.min{padding:0;background:none;box-shadow:none}.x24ad.float.min .one,.x24ad.float.min .hd{display:none}' +
    '.x24ad .pill{all:unset;display:none;cursor:pointer;background:#fff;border:1px solid #e4eaf1;border-radius:999px;padding:8px 13px;font:600 12px/1 ' + F + ';color:#5b6b7f;box-shadow:0 4px 14px rgba(17,24,39,.16)}' +
    '.x24ad.float.min .pill{display:inline-block}' +
    /* tối (cổng đối tác) */
    '.x24ad-dark .hd{color:#9aa5b4}.x24ad-dark .hd a{color:#4ade80}.x24ad-dark .pc{box-shadow:none;border:1px solid #2a313c}' +
    /* xem lớn */
    '#x24adlb{position:fixed;inset:0;z-index:3000;background:rgba(6,14,26,.8);display:flex;align-items:center;justify-content:center;padding:16px;font:400 14px/1.4 ' + F + '}' +
    '#x24adlb .bx{display:flex;flex-direction:column;align-items:center;gap:12px;max-height:100%}' +
    '#x24adlb .x24ad{--cw:min(380px,calc((100vh - 150px) * 9 / 16),calc(100vw - 32px))}#x24adlb .pc{cursor:default}' +
    '#x24adlb .t{color:#fff;font-weight:700;font-size:15px;text-align:center;max-width:380px}' +
    '#x24adlb .ac{display:flex;gap:10px}#x24adlb a.go{background:#FF5500;color:#fff;text-decoration:none;font-weight:700;border-radius:12px;padding:10px 16px}' +
    '#x24adlb .cl{all:unset;cursor:pointer;background:#fff;color:#111827;font-weight:700;border-radius:12px;padding:10px 16px}' +
    'html.x24ad-rails .x24ad.rh{display:none!important}' +
    /* vùng đã có nhãn "Tài trợ" ở đầu → bỏ nhãn trên từng thẻ (tránh đè chữ của quảng cáo); chỉ giữ khi xem lớn */
    '.x24ad[data-x24ad] .pc .tg{display:none}';

  var data = null, loading = null;
  function load() {
    if (loading) return loading;
    loading = fetch('/api/public/web/ads', { credentials: 'omit' }).then(function (r) { return r.ok ? r.json() : { items: [] }; })
      .catch(function () { return { items: [] }; }).then(function (j) { data = j; return j; });
    return loading;
  }
  function css() {
    if (document.getElementById('x24ad-css')) return;
    var st = document.createElement('style'); st.id = 'x24ad-css'; st.textContent = CSS; document.head.appendChild(st);
  }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function safeUrl(u) { u = String(u || '').trim(); return /^(https?:\/\/|\/(?!\/))/i.test(u) ? u : ''; }
  function cta() { return (data && data.cta) || '/partner/?screen=WEB'; }

  // Lượt hiển thị chiến dịch đối tác → báo cáo (mỗi chiến dịch tối đa 1 lượt / trang / 30 giây)
  var sent = {};
  function proof(cid, ms) {
    var t = Date.now();
    if (sent[cid] && t - sent[cid] < 30000) return;
    sent[cid] = t;
    var ev = 'web-' + t.toString(36) + '-' + Math.random().toString(36).slice(2, 10);
    try {
      fetch('/api/public/go/proof', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'omit', keepalive: true,
        body: JSON.stringify({ cid: cid, event: ev, dev: 'WEB', ms: Math.round(ms) }) }).catch(function () {});
    } catch (e) { /* bỏ qua */ }
  }
  var seenIO = ('IntersectionObserver' in window) ? new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      var el = e.target, cid = +el.getAttribute('data-cid');
      if (!cid) return;
      if (e.isIntersecting && e.intersectionRatio >= 0.5) el.__t = setTimeout(function () { if (!document.hidden) proof(cid, 1000); }, 1000);
      else clearTimeout(el.__t);
    });
  }, { threshold: [0, 0.5] }) : null;
  function watch(el) { if (seenIO) [].forEach.call(el.querySelectorAll('.pc[data-cid]'), function (p) { seenIO.observe(p); }); }

  function title(it) { return it.title || (it.card && it.card.title) || 'Xanh24 Go!'; }
  function media(it, big) {
    var u = safeUrl(it.url);
    if (it.kind === 'go') {
      var c = it.card || {};
      var bg = c.img ? 'background-image:url(' + JSON.stringify(safeUrl(c.img)).slice(1, -1) + ')' : (c.bg ? 'background:' + c.bg : 'background:linear-gradient(160deg,#FF5500,#008B3E)');
      return '<div class="gocard" style="' + esc(bg) + ';color:' + esc(c.color || '#fff') + '">' + (c.img ? '' :
        (c.emoji ? '<span class="em">' + esc(c.emoji) + '</span>' : '') + '<b>' + esc(c.title) + '</b>' + (c.sub ? '<small>' + esc(c.sub) + '</small>' : '')) + '</div>';
    }
    if (it.kind === 'image' && u) return '<img src="' + esc(u) + '" alt="' + esc(title(it)) + '" loading="lazy" decoding="async">';
    if (it.kind === 'video' && u) return '<video src="' + esc(u) + '" muted loop playsinline autoplay preload="' + (big ? 'auto' : 'metadata') + '" aria-hidden="true"></video>';
    if (it.kind === 'html') return '<iframe title="' + esc(title(it)) + '" sandbox="" loading="lazy" tabindex="-1" srcdoc="' + esc(it.html) + '"></iframe>';
    if (it.kind === 'url' && u) return '<iframe title="' + esc(title(it)) + '" sandbox="allow-scripts allow-same-origin" loading="lazy" tabindex="-1" src="' + esc(u) + '"></iframe>';
    return '<div class="gocard" style="background:linear-gradient(160deg,#16A34A,#008B3E);color:#fff"><span class="em">📣</span></div>';
  }
  function hrefOf(it) {
    if (it.kind === 'go') return safeUrl(it.link) || safeUrl(it.url);
    if (it.link) return safeUrl(it.link);
    if (it.kind === 'url') return safeUrl(it.url);
    return '';
  }
  // Thẻ dọc. Tiêu đề phủ dưới đáy, trừ thẻ chiến dịch đối tác (chữ đã nằm trong thẻ) và quảng cáo HTML (chữ trong nội dung).
  function card(it, idx) {
    var cap = it.kind === 'go' || it.kind === 'html' ? '' : '<span class="cap">' + esc(title(it)) + '</span>';
    return '<button type="button" class="pc" data-i="' + idx + '"' + (it.cid ? ' data-cid="' + it.cid + '"' : '') + ' aria-label="Xem quảng cáo: ' + esc(title(it)) + '">' +
      media(it) + '<span class="tg">Tài trợ</span>' + cap + '</button>';
  }

  // Xem quảng cáo cỡ lớn (đủ khổ dọc)
  function open(it) {
    var old = document.getElementById('x24adlb');
    if (old) old.remove();
    var href = hrefOf(it), ext = /^https?:\/\//i.test(href) && href.indexOf(location.origin) !== 0;
    var lb = document.createElement('div');
    lb.id = 'x24adlb'; lb.setAttribute('role', 'dialog'); lb.setAttribute('aria-modal', 'true'); lb.setAttribute('aria-label', 'Quảng cáo: ' + title(it));
    lb.innerHTML = '<div class="bx"><div class="x24ad"><div class="pc">' + media(it, true) + '<span class="tg">Tài trợ</span></div></div>' +
      '<div class="t">' + esc(title(it)) + '</div><div class="ac">' +
      (href ? '<a class="go" href="' + esc(href) + '"' + (ext ? ' target="_blank" rel="noopener sponsored"' : '') + '>' + (String(it.link || '').indexOf('/?mode=web') === 0 ? 'Xem trên bản đồ' : 'Xem chi tiết') + ' →</a>' : '') +
      '<button type="button" class="cl">Đóng</button></div></div>';
    document.body.appendChild(lb);
    var key = function (e) { if (e.key === 'Escape') close(); };
    var close = function () { lb.remove(); document.removeEventListener('keydown', key); };
    lb.addEventListener('click', function (e) { if (e.target === lb || e.target.closest('.cl')) close(); });
    document.addEventListener('keydown', key);
    lb.querySelector('.cl').focus();
    if (it.kind === 'go' && it.cid) proof(it.cid, 1500);
  }

  function head(label, closable, noLink) {
    return '<div class="hd"><b>' + label + '</b><span>' + (noLink ? '' : '<a href="' + esc(cta()) + '">Quảng cáo tại đây ›</a>') +
      (closable ? '<button type="button" class="x" aria-label="Thu gọn quảng cáo" data-min>×</button><button type="button" class="show" data-max>Hiện</button>' : '') + '</span></div>';
  }

  function Zone(el, items) {
    var slot = el.getAttribute('data-x24ad'), mode = el.getAttribute('data-x24ad-style') || 'strip';
    if (['strip', 'mini', 'card', 'rail', 'float'].indexOf(mode) < 0) mode = 'strip';
    el.classList.add('x24ad', mode);
    if (el.getAttribute('data-x24ad-theme') === 'dark') el.classList.add('x24ad-dark');
    el.setAttribute('role', 'complementary');
    el.setAttribute('aria-label', 'Quảng cáo trên Xanh24 Go!');
    var key = 'x24ad_min_' + slot, closable = mode === 'mini' || mode === 'float';
    try { if (closable && sessionStorage.getItem(key) === '1') el.classList.add('min'); } catch (e) { /* bỏ qua */ }
    el.addEventListener('click', function (e) {
      if (e.target.closest('[data-min]')) { el.classList.add('min'); try { sessionStorage.setItem(key, '1'); } catch (er) { /* bỏ qua */ } return; }
      if (e.target.closest('[data-max],.pill')) { el.classList.remove('min'); try { sessionStorage.removeItem(key); } catch (er) { /* bỏ qua */ } return; }
      var b = e.target.closest('.pc[data-i]');
      if (b) open(items[+b.getAttribute('data-i')]);
    });
    if (mode === 'strip' || mode === 'mini') {
      el.innerHTML = head(mode === 'mini' ? 'Tài trợ' : 'Tài trợ<span class="lg"> · Đang phát trên Xanh24 Go!</span>', closable) + '<div class="row">' + items.map(card).join('') + '</div>';
      watch(el);
      el.hidden = false;
      if (mode === 'strip') autoRun(el, el.querySelector('.row'));
      return;
    }
    // một thẻ xoay vòng: card, rail, float
    var i = 0, timer = null, visible = false;
    var draw = function () {
      el.innerHTML = (mode === 'float' ? '<button type="button" class="pill">📣 Quảng cáo</button>' : '') + head('Tài trợ', mode === 'float', mode === 'float') +
        '<div class="one">' + card(items[i], i) + (items.length > 1 ? '<div class="dots">' + items.map(function (_, k) { return '<i' + (k === i ? ' class="on"' : '') + '></i>'; }).join('') + '</div>' : '') + '</div>';
      watch(el);
    };
    var tick = function () {
      clearTimeout(timer);
      if (!visible || document.hidden || items.length < 2) return;
      timer = setTimeout(function () { i = (i + 1) % items.length; draw(); tick(); }, Math.max(6, Math.min(items[i].duration_sec || 10, 30)) * 1000);
    };
    draw();
    var setVis = function (on) { visible = on; if (on) tick(); else clearTimeout(timer); };
    document.addEventListener('visibilitychange', function () { if (document.hidden) clearTimeout(timer); else if (visible) tick(); });
    if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { setVis(es[0].isIntersecting); }).observe(el);
    else setVis(true);
    el.hidden = false;
  }

  // Dải thẻ tự chạy: mỗi 4 giây trượt sang một thẻ, hết dải thì quay về đầu. Dừng khi khách rê chuột / chạm / dải khuất.
  function autoRun(el, row) {
    if (!row || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) return;
    var vis = false, hold = 0;
    var stop = function () { hold = Date.now() + 8000; };
    row.addEventListener('pointerenter', function () { hold = Infinity; });
    row.addEventListener('pointerleave', function () { hold = Date.now() + 1500; });
    row.addEventListener('touchstart', stop, { passive: true });
    row.addEventListener('wheel', stop, { passive: true });
    if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { vis = es[0].isIntersecting; }).observe(el); else vis = true;
    setInterval(function () {
      if (!vis || document.hidden || Date.now() < hold || row.scrollWidth <= row.clientWidth + 4) return;
      var c = row.querySelector('.pc'), step = c ? c.getBoundingClientRect().width + 10 : 160;
      if (row.scrollLeft + row.clientWidth >= row.scrollWidth - 4) row.scrollTo({ left: 0, behavior: 'smooth' });
      else row.scrollBy({ left: step, behavior: 'smooth' });
    }, 4000);
  }

  // Lệch thứ tự để các vùng trên cùng một trang không bắt đầu ở cùng một quảng cáo
  var nZone = 0;
  function rotate(all, k) {
    var items = all.slice();
    if (items.length > 1) { var off = k % items.length; items = items.slice(off).concat(items.slice(0, off)); }
    return items;
  }

  function mount(root) {
    var els = (root || document).querySelectorAll('[data-x24ad]:not([data-x24ad-on])');
    if (!els.length) return;
    [].forEach.call(els, function (el) { el.setAttribute('data-x24ad-on', '1'); el.hidden = true; });
    load().then(function (j) {
      var all = (j && j.items) || [];
      if (!all.length) return;
      css();
      [].forEach.call(els, function (el) {
        var items = rotate(all, nZone++);
        if (el.getAttribute('data-x24ad-max')) items = items.slice(0, +el.getAttribute('data-x24ad-max') || items.length);
        Zone(el, items);
      });
    });
  }

  // Vùng giữ nguyên qua các lần trang vẽ lại (trang SPA như /events, /dashboard/user):
  //   parent.insertBefore(x24Ads.zone('events-m', 'strip', 'rh'), ref)  → luôn trả về CÙNG một phần tử cho cùng tên
  var kept = {};
  function zone(slot, style, extra) {
    var el = kept[slot];
    if (!el) {
      el = document.createElement('div');
      el.setAttribute('data-x24ad', slot);
      if (style) el.setAttribute('data-x24ad-style', style);
      if (extra) el.className = extra;
      el.hidden = true;
      kept[slot] = el;
      setTimeout(function () { if (!foreign) mount(el.parentNode || document); }, 0);
    }
    return el;
  }

  // Cột quảng cáo dọc hai bên nội dung (máy tính màn rộng). contentSel: phần tử nội dung chính; top: chiều cao đầu trang cố định.
  var rails = null, placing = false;
  function setupRails(contentSel, top) {
    if (rails || foreign) return;
    rails = { sel: contentSel, top: top || 0, els: [] };
    load().then(function (j) {
      var all = (j && j.items) || [];
      if (!all.length) return;
      css();
      (all.length > 1 ? ['left', 'right'] : ['right']).forEach(function (side, k) {
        var el = document.createElement('aside');
        el.setAttribute('data-x24ad', 'rail-' + side);
        el.setAttribute('data-x24ad-style', 'rail');
        el.setAttribute('data-x24ad-on', '1');
        el.hidden = true;
        document.body.appendChild(el);
        Zone(el, rotate(all, k * Math.ceil(all.length / 2)));
        rails.els.push({ el: el, side: side });
      });
      place();
      setTimeout(place, 800);
      window.addEventListener('resize', place);
    });
  }
  // Màn 1280–1600px: hai bên quá hẹp → thu bớt bề ngang nội dung (không dưới 900px) để đủ chỗ cho cột 160px.
  var RAIL_MIN = 160, CONTENT_MIN = 900;
  function place() {
    if (!rails || placing) return;
    placing = true;
    requestAnimationFrame(function () {
      placing = false;
      var c = document.querySelector(rails.sel), vw = document.documentElement.clientWidth, vh = window.innerHeight;
      if (!c) { rails.els.forEach(function (x) { x.el.hidden = true; }); document.documentElement.classList.remove('x24ad-rails'); return; }
      var need = RAIL_MIN + 40;
      if (c.getAttribute('data-x24ad-squeezed')) { c.style.maxWidth = ''; c.removeAttribute('data-x24ad-squeezed'); }
      var r = c.getBoundingClientRect();
      var gapNow = Math.min(r.left, vw - r.right) , target = vw - 2 * need; // nội dung căn giữa: thu hai bên như nhau
      if (!document.body.hasAttribute('data-x24ad-nosqueeze') && gapNow < need && vw >= 1280 && target >= CONTENT_MIN && target < r.width) {
        c.style.maxWidth = Math.floor(target) + 'px';
        c.setAttribute('data-x24ad-squeezed', '1');
        r = c.getBoundingClientRect();
      }
      var top = rails.top + 20, on = false;
      rails.els.forEach(function (x) {
        var gap = x.side === 'left' ? r.left : vw - r.right;
        // rộng tối đa 240px, cao vừa màn hình (thẻ 9:16 + đầu cột + chấm ~60px)
        var w = Math.floor(Math.min(240, gap - 40, (vh - top - 70) * 9 / 16));
        var show = w >= RAIL_MIN - 20;
        x.el.hidden = !show;
        if (!show) return;
        on = true;
        x.el.style.setProperty('--cw', w + 'px');
        x.el.style.top = top + 'px';
        x.el.style.left = x.side === 'left' ? Math.round((gap - w) / 2) + 'px' : '';
        x.el.style.right = x.side === 'right' ? Math.round((gap - w) / 2) + 'px' : '';
      });
      if (!on && c.getAttribute('data-x24ad-squeezed')) { c.style.maxWidth = ''; c.removeAttribute('data-x24ad-squeezed'); }
      document.documentElement.classList.toggle('x24ad-rails', on);
    });
  }

  window.x24Ads = { mount: mount, zone: zone, rails: setupRails, place: place };
  try { window.dispatchEvent(new Event('x24ads-ready')); } catch (e) { /* bỏ qua */ }
  if (foreign) return;
  var start = function () {
    var b = document.body;
    if (b && b.getAttribute('data-x24ad-rails')) setupRails(b.getAttribute('data-x24ad-rails'), +b.getAttribute('data-x24ad-top') || 0);
    mount();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
