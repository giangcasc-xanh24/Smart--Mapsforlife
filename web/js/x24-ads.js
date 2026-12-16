/* Vùng quảng cáo trên web Xanh24 Go! ("Nền tảng Xanh24 Go!", màn ảo mã WEB trong đội màn hình).
 *
 * Trang đặt chỗ bằng <div data-x24ad="events"></div> (tên vùng: map | events | guest | user | partner) rồi nhúng
 *   <script src="/js/x24-ads.js" defer></script>
 * Nội dung lấy từ /api/public/web/ads: quảng cáo admin đã duyệt đang phát + chiến dịch đối tác chọn nền tảng web.
 * Mỗi vùng tự xoay vòng theo thời lượng của từng nội dung, dừng khi khuất màn hình hoặc tab ẩn.
 * Vùng kiểu "float" (bản đồ) nổi ở góc, có nút đóng, luôn nằm TRÊN thanh tab chân trang (biến CSS --x24tab).
 * Không có nội dung → vùng ẩn hẳn (không để khung trống).
 * Lượt hiển thị chiến dịch đối tác (thấy ≥ 1 giây, ≥ 50% diện tích) gửi /api/public/go/proof như lượt phát ở màn hình.
 */
(function () {
  'use strict';
  if (window.__x24ads) return;
  window.__x24ads = true;
  // Chỉ bỏ qua khi bị nhúng vào trang khác miền; cửa sổ Mai (khung cùng miền xanh24.com) vẫn hiện quảng cáo
  var foreign = false;
  try { foreign = window.self !== window.top && window.top.location.origin !== location.origin; } catch (e) { foreign = true; }

  var CSS = '' +
    '.x24ad{--adr:16px;position:relative;font:400 14px/1.4 "Be Vietnam Pro",system-ui,-apple-system,sans-serif;color:#172b46}' +
    '.x24ad[hidden]{display:none!important}' +
    '.x24ad .adw{position:relative;display:flex;align-items:stretch;gap:0;background:#fff;border:1px solid #e4eaf1;border-radius:var(--adr);overflow:hidden;box-shadow:0 4px 18px rgba(17,51,91,.06);text-decoration:none;color:inherit;min-height:96px}' +
    '.x24ad .adm{flex:0 0 38%;max-width:240px;position:relative;background:#0f1e2e;overflow:hidden}' +
    '.x24ad .adm img,.x24ad .adm video,.x24ad .adm iframe{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border:0;display:block}' +
    '.x24ad .adm iframe{pointer-events:none}' +
    '.x24ad .adb{flex:1;min-width:0;padding:12px 14px 12px;display:flex;flex-direction:column;justify-content:center;gap:4px}' +
    '.x24ad .adt{font-weight:700;font-size:15px;line-height:1.3;padding-right:52px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
    '.x24ad .ads{color:#5b6b7f;font-size:13px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
    '.x24ad .adc{margin-top:4px;align-self:flex-start;font-weight:700;font-size:12.5px;color:#c2410c}' +
    '.x24ad .adl{position:absolute;top:8px;right:10px;z-index:3;font:600 10.5px/1 "Be Vietnam Pro",system-ui,sans-serif;letter-spacing:.02em;color:#7a8799;background:rgba(255,255,255,.92);border:1px solid #e4eaf1;border-radius:999px;padding:3px 7px}' +
    '.x24ad .adf{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;font-size:11.5px;color:#7a8799}' +
    '.x24ad .adf a{color:#2c70c9;text-decoration:none;font-weight:600}' +
    '.x24ad .add{display:flex;gap:5px}.x24ad .add i{width:6px;height:6px;border-radius:50%;background:#d5dde7}.x24ad .add i.on{background:#2c70c9}' +
    /* thẻ chiến dịch đối tác: nền theo mẫu, emoji, chữ lớn */
    '.x24ad .gocard{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:10px;gap:4px;background-size:cover;background-position:center}' +
    '.x24ad .gocard .em{font-size:30px;line-height:1}.x24ad .gocard b{font-size:13px;line-height:1.25;text-shadow:0 1px 6px rgba(0,0,0,.35);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}' +
    /* kiểu "wide": ảnh trên, chữ dưới (cột hẹp / thẻ dọc) */
    '.x24ad.wide .adt{padding-right:0}.x24ad.wide .adw{flex-direction:column}.x24ad.wide .adm{flex:none;max-width:none;aspect-ratio:16/9}' +
    /* kiểu "float" (bản đồ): thẻ nhỏ nổi góc dưới, không che thanh tab */
    '.x24ad.float{position:fixed;z-index:80;left:12px;bottom:calc(12px + var(--x24tabb, 0px));width:min(360px,calc(100vw - 24px));transition:transform .25s ease,opacity .25s ease}' +
    '.x24ad.float .adw{min-height:76px;box-shadow:0 8px 28px rgba(17,51,91,.18)}' +
    '.x24ad.float .adm{flex-basis:30%}' +
    '.x24ad.float .adt{font-size:14px}.x24ad.float .ads{-webkit-line-clamp:1}' +
    '.x24ad .adx{all:unset;position:absolute;top:-9px;left:-9px;z-index:4;width:24px;height:24px;border-radius:50%;background:#fff;border:1px solid #d5dde7;display:grid;place-items:center;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.12);color:#5b6b7f;font:700 14px/1 system-ui}' +
    '.x24ad.min .adw{display:none}.x24ad.min .adx{display:none}' +
    '.x24ad .adpill{all:unset;display:none;cursor:pointer;background:#fff;border:1px solid #e4eaf1;border-radius:999px;padding:7px 12px;font:600 12px/1 "Be Vietnam Pro",system-ui,sans-serif;color:#5b6b7f;box-shadow:0 4px 14px rgba(17,51,91,.14)}' +
    '.x24ad.min .adpill{display:inline-block}' +
    /* kiểu "slim" (trang chat Mai): dải mỏng một dòng, thu nhỏ được */
    '.x24ad.slim{margin:8px 0 2px}.x24ad.slim .adw{min-height:54px;border-radius:14px;box-shadow:none}.x24ad.slim .adm{flex:0 0 76px}' +
    '.x24ad.slim .adb{padding:8px 64px 8px 12px;flex-direction:row;align-items:center;justify-content:flex-start;gap:10px}.x24ad.slim .adt{font-size:13.5px;-webkit-line-clamp:1;flex:1}' +
    '.x24ad.slim .ads{display:none}.x24ad.slim .adc{margin:0;white-space:nowrap}.x24ad.slim .adl{top:50%;transform:translateY(-50%)}' +
    '.x24ad.slim .adx{top:-7px;left:auto;right:-7px;width:20px;height:20px;font-size:12px}' +
    '.x24ad.slim.min{display:flex;justify-content:flex-end;margin:4px 0 0}.x24ad.slim .adpill{padding:5px 10px;font-size:11px;box-shadow:none}' +
    '@media(max-width:520px){.x24ad.slim .adc{display:none}.x24ad.slim .adb{padding-right:58px}}' +
    '@media(max-width:760px){.x24ad.float{left:10px;right:10px;width:auto}.x24ad .adm{flex-basis:34%}}' +
    '@media(prefers-reduced-motion:reduce){.x24ad.float{transition:none}}' +
    '.x24ad-dark .adw{background:#151a21;border-color:#2a313c;color:#f3f5f8}.x24ad-dark .ads{color:#a4afbd}.x24ad-dark .adl{background:rgba(21,26,33,.9);border-color:#2a313c;color:#a4afbd}.x24ad-dark .adf{color:#8b96a5}';

  var data = null, loading = null;
  function load() {
    if (loading) return loading;
    loading = fetch('/api/public/web/ads', { credentials: 'omit' }).then(function (r) { return r.ok ? r.json() : { items: [] }; })
      .catch(function () { return { items: [] }; }).then(function (j) { data = j; return j; });
    return loading;
  }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function safeUrl(u) { u = String(u || '').trim(); return /^(https?:\/\/|\/(?!\/))/i.test(u) ? u : ''; }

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

  function media(it) {
    var u = safeUrl(it.url);
    if (it.kind === 'go') {
      var c = it.card || {};
      var bg = c.img ? 'background-image:url(' + JSON.stringify(safeUrl(c.img)).slice(1, -1) + ')' : (c.bg ? 'background:' + c.bg : 'background:linear-gradient(150deg,#ff6b2b,#12396b)');
      return '<div class="gocard" style="' + esc(bg) + ';color:' + esc(c.color || '#fff') + '">' + (c.img ? '' : (c.emoji ? '<span class="em">' + esc(c.emoji) + '</span>' : '') + '<b>' + esc(c.title) + '</b>') + '</div>';
    }
    if (it.kind === 'image' && u) return '<img src="' + esc(u) + '" alt="" loading="lazy" decoding="async">';
    if (it.kind === 'video' && u) return '<video src="' + esc(u) + '" muted loop playsinline preload="metadata" aria-hidden="true"></video>';
    if (it.kind === 'html') return '<iframe title="' + esc(it.title || 'Quảng cáo') + '" sandbox="" loading="lazy" tabindex="-1" srcdoc="' + esc(it.html) + '"></iframe>';
    if (it.kind === 'url' && u) return '<iframe title="' + esc(it.title || 'Quảng cáo') + '" sandbox="allow-scripts allow-same-origin" loading="lazy" tabindex="-1" src="' + esc(u) + '"></iframe>';
    return '<div class="gocard" style="background:linear-gradient(150deg,#00bfb0,#12396b);color:#fff"><span class="em">📣</span></div>';
  }
  function hrefOf(it) {
    if (it.kind === 'go') return safeUrl(it.link) || safeUrl(it.url);
    if (it.link) return safeUrl(it.link);
    if (it.kind === 'image' || it.kind === 'video') return '';
    if (it.kind === 'url') return safeUrl(it.url);
    return '';
  }
  function subOf(it) {
    if (it.kind === 'go') return (it.card && (it.card.sub || it.card.brand)) || '';
    return it.link ? 'Xem trên bản đồ Xanh24 Go!' : '';
  }

  function Zone(el, items, cta) {
    var self = this, slot = el.getAttribute('data-x24ad'), mode = el.getAttribute('data-x24ad-style') || '';
    var isFloat = mode === 'float', closable = isFloat || mode === 'slim';
    if (closable) {
      try { if (sessionStorage.getItem('x24ad_min_' + slot) === '1') el.classList.add('min'); } catch (e) { /* bỏ qua */ }
    }
    el.classList.add('x24ad');
    if (mode) el.classList.add(mode);
    if (el.getAttribute('data-x24ad-theme') === 'dark') el.classList.add('x24ad-dark');
    el.setAttribute('role', 'complementary');
    el.setAttribute('aria-label', 'Quảng cáo trên Xanh24 Go!');
    var i = 0, timer = null, visible = false, shownAt = 0;
    var showDots = items.length > 1 && !isFloat;
    function render() {
      var it = items[i], href = hrefOf(it), ext = /^https?:\/\//i.test(href) && href.indexOf(location.origin) !== 0;
      var tag = href ? 'a' : 'div';
      var sub = subOf(it);
      el.innerHTML = (closable ? '<button type="button" class="adx" aria-label="Thu nhỏ quảng cáo">×</button><button type="button" class="adpill">📣 Quảng cáo</button>' : '') +
        '<' + tag + ' class="adw"' + (href ? ' href="' + esc(href) + '"' + (ext ? ' target="_blank" rel="noopener sponsored"' : '') : '') + '>' +
        '<span class="adl">Tài trợ</span><div class="adm">' + media(it) + '</div>' +
        '<div class="adb"><div class="adt">' + esc(it.title || (it.card && it.card.title) || 'Xanh24 Go!') + '</div>' +
        (sub ? '<div class="ads">' + esc(sub) + '</div>' : '') +
        (href ? '<span class="adc">' + (it.kind === 'go' && !it.link ? 'Xem quảng cáo' : 'Xem chi tiết') + ' →</span>' : '') +
        '</div></' + tag + '>' +
        (closable ? '' : '<div class="adf"><span class="add">' + (showDots ? items.map(function (_, k) { return '<i' + (k === i ? ' class="on"' : '') + '></i>'; }).join('') : '') + '</span>' +
          '<a href="' + esc(cta) + '">Quảng cáo tại đây trên Xanh24 Go! ›</a></div>');
      var v = el.querySelector('video');
      if (v && visible) { try { v.play().catch(function () {}); } catch (e) { /* bỏ qua */ } }
      var x = el.querySelector('.adx');
      if (x) x.onclick = function (e) { e.preventDefault(); e.stopPropagation(); el.classList.add('min'); try { sessionStorage.setItem('x24ad_min_' + slot, '1'); } catch (er) { /* bỏ qua */ } };
      var p = el.querySelector('.adpill');
      if (p) p.onclick = function () { el.classList.remove('min'); try { sessionStorage.removeItem('x24ad_min_' + slot); } catch (er) { /* bỏ qua */ } };
      shownAt = Date.now();
    }
    function seen() {
      var it = items[i];
      if (it && it.kind === 'go' && it.cid && visible && !el.classList.contains('min') && !document.hidden) proof(it.cid, Date.now() - shownAt);
    }
    function tick() {
      clearTimeout(timer);
      if (!visible || document.hidden) return;
      var it = items[i];
      timer = setTimeout(function () {
        seen();
        if (items.length > 1) { i = (i + 1) % items.length; render(); }
        tick();
      }, Math.max(5, Math.min(it.duration_sec || 10, 30)) * 1000);
    }
    this.setVisible = function (on) {
      if (on === visible) return;
      visible = on;
      var v = el.querySelector('video');
      if (v) { try { if (on) v.play().catch(function () {}); else v.pause(); } catch (e) { /* bỏ qua */ } }
      if (on) { shownAt = Date.now(); setTimeout(function () { if (visible) seen(); }, 1200); tick(); } else clearTimeout(timer);
    };
    document.addEventListener('visibilitychange', function () { if (document.hidden) clearTimeout(timer); else if (visible) tick(); });
    render();
    el.hidden = false;
    if (isFloat) { self.setVisible(true); return; }
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) { es.forEach(function (e) { self.setVisible(e.isIntersecting && e.intersectionRatio >= 0.5); }); }, { threshold: [0, 0.5, 1] }).observe(el);
    } else self.setVisible(true);
  }

  var started = [];
  function mount(root) {
    var els = (root || document).querySelectorAll('[data-x24ad]:not([data-x24ad-on])');
    if (!els.length) return;
    [].forEach.call(els, function (el) { el.setAttribute('data-x24ad-on', '1'); el.hidden = true; });
    load().then(function (j) {
      var all = (j && j.items) || [];
      if (!all.length) return;
      if (!document.getElementById('x24ad-css')) {
        var st = document.createElement('style'); st.id = 'x24ad-css'; st.textContent = CSS; document.head.appendChild(st);
      }
      var cta = j.cta || '/partner/?screen=WEB';
      [].forEach.call(els, function (el, k) {
        // mỗi vùng bắt đầu ở nội dung khác nhau để cùng một trang không lặp đúng một quảng cáo
        var items = all.slice();
        if (items.length > 1) { var off = (k + Math.floor(Math.random() * items.length)) % items.length; items = items.slice(off).concat(items.slice(0, off)); }
        if (el.getAttribute('data-x24ad-max')) items = items.slice(0, +el.getAttribute('data-x24ad-max') || items.length);
        started.push(new Zone(el, items, cta));
      });
    });
  }
  // Vùng giữ nguyên qua các lần trang vẽ lại (trang SPA như /events, /dashboard/user):
  //   parent.insertBefore(x24Ads.zone('events-m', 'inline'), ref)  → luôn trả về CÙNG một phần tử cho cùng tên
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
  window.x24Ads = { mount: mount, zone: zone };
  try { window.dispatchEvent(new Event('x24ads-ready')); } catch (e) { /* bỏ qua */ }
  if (foreign) return;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { mount(); }); else mount();
})();
