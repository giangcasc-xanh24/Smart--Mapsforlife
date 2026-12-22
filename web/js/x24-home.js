/* Trang chủ Xanh24 Go! ("/" và "/home") — chỉ là giao diện, dùng lại API và trang có sẵn:
 *  - Ô chat dưới Hero: hỏi là mở ngay khung /guest (đủ tính năng Mai: giọng nói, thẻ, mua sắm, Túi Xu, mời đăng ký sau 3 câu).
 *  - "Hôm nay Mai chọn cho bạn": /api/public/x24-events/recommend
 *  - "Gặp Mai ở đâu?": /api/public/go/screens (gom theo toà nhà / công viên)
 *  - Khách đã đăng nhập: /api/cms/me + /api/xu/me → lời chào + số Xu
 *  - Nút "Tải app": cài ứng dụng web (PWA) Xanh24 Go! lên màn hình chính.
 */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var ls = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var TOKEN = ls('x24_go_token') || ls('x24_cms_token');
  function api(path) {
    var h = {}; if (TOKEN) h.Authorization = 'Bearer ' + TOKEN;
    return fetch(path, {headers: h}).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }

  /* ---------- Ô chat dưới Hero ---------- */
  var chat = $('#chat'), wrap = $('#askW'), input = $('#askI');
  function ask(q) {
    q = String(q || '').replace(/\s+/g, ' ').trim().slice(0, 3000);
    if (!q) { input.focus(); return; }
    // Đoạn dài không để hết trên địa chỉ (máy chủ giới hạn độ dài): gửi kèm qua sessionStorage, /guest ghép lại
    if (q.length > 300) try { sessionStorage.setItem('x24_long_q', q); } catch (e) {}
    var src = '/guest/?embed=1&q=' + encodeURIComponent(q.slice(0, 300));
    wrap.innerHTML = '<iframe title="Trò chuyện với Mai" allow="microphone; clipboard-write; web-share" src="' + esc(src) + '"></iframe>';
    chat.classList.add('on');
    $('#askFull').href = '/guest/';
    chat.scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  $('#askF').addEventListener('submit', function (e) { e.preventDefault(); ask(input.value); });
  $$('[data-q]').forEach(function (el) {
    el.addEventListener('click', function (e) {
      var q = el.getAttribute('data-q');
      if (el.id === 'giftGo') { var on = $('.opt.on'); q = 'Mình muốn mời Mai một ly ' + ((on && on.getAttribute('data-d')) || 'trà đá'); }
      e.preventDefault(); ask(q);
    });
  });
  $$('[data-focus]').forEach(function (el) {
    el.addEventListener('click', function (e) { e.preventDefault(); chat.scrollIntoView({behavior: 'smooth', block: 'center'}); setTimeout(function () { input.focus(); }, 350); });
  });
  /* Mic: trang /guest có sẵn hỏi bằng giọng nói → mở khung chat rồi bấm mic ở đó */
  $('#askM').addEventListener('click', function () {
    wrap.innerHTML = '<iframe title="Trò chuyện với Mai" allow="microphone; clipboard-write; web-share" src="/guest/?embed=1"></iframe>';
    chat.classList.add('on');
  });
  $$('.opt').forEach(function (b) { b.addEventListener('click', function () { $$('.opt').forEach(function (x) { x.classList.toggle('on', x === b); }); }); });

  /* ---------- Hero: bật/tắt tiếng video ----------
     Trình duyệt chỉ cho tự phát khi tắt tiếng. Ở app đã cài (PWA trên Windows/Android)
     Chrome cho phát có tiếng: thử phát lời chào của Mai một lượt có tiếng rồi lặp im lặng. */
  function sndUi(b, v) {
    b.classList.toggle('on', !v.muted);
    b.setAttribute('aria-label', v.muted ? 'Bật tiếng' : 'Tắt tiếng');
    b.title = v.muted ? 'Bật tiếng' : 'Tắt tiếng';
  }
  $$('.hero .snd').forEach(function (b) {
    var v = b.parentNode.querySelector('video'); if (!v) return;
    function toggle() {
      if (v.muted) { v.muted = false; v.loop = true; if (!b.dataset.used) v.currentTime = 0; v.play().catch(function () {}); }
      else v.muted = true;
      b.dataset.used = '1'; sndUi(b, v);
    }
    b.addEventListener('click', function (e) { e.stopPropagation(); toggle(); });
    v.addEventListener('click', function () { if (v.muted) toggle(); });
    v.addEventListener('ended', function () { v.muted = true; v.loop = true; v.play().catch(function () {}); sndUi(b, v); });
  });
  /* Rời trang / chuyển app: video hero tắt tiếng ngay (không để Mai nói khi khách đã sang app khác) */
  function heroHush() { if (document.visibilityState === 'visible') return; $$('.hero .vid').forEach(function (box) { var v = box.querySelector('video'), b = box.querySelector('.snd'); if (v && !v.muted) { v.muted = true; v.loop = true; if (b) sndUi(b, v); } }); }
  document.addEventListener('visibilitychange', heroHush);
  window.addEventListener('pagehide', function () { $$('.hero video').forEach(function (v) { v.muted = true; }); });
  var APP = window.matchMedia && (matchMedia('(display-mode: standalone)').matches || matchMedia('(display-mode: window-controls-overlay)').matches);
  if (APP) {
    $$('.hero .vid').forEach(function (box) {
      var v = box.querySelector('video'), b = box.querySelector('.snd');
      if (!v || !b || !box.offsetParent) return;
      v.loop = false; v.muted = false; v.currentTime = 0;
      v.play().then(function () { sndUi(b, v); }).catch(function () { v.muted = true; v.loop = true; v.play().catch(function () {}); sndUi(b, v); });
    });
  }

  /* ---------- Khách đã đăng nhập: chào tên + số Xu ---------- */
  if (TOKEN) {
    api('/api/cms/me').then(function (j) {
      var u = j.user || {}; if (!u.username) return;
      var nm = (u.full_name || u.username || '').trim().split(' ').slice(-1)[0];
      $('#hiN').textContent = 'Chào ' + nm + ', hôm nay Mai giúp gì nhé?';
      $('#hi').classList.add('on');
      $$('#hdIn,#hdUp').forEach(function (a) { a.classList.add('hide'); });
      $$('[data-up]').forEach(function (a) { a.href = '/dashboard/user#xu'; });
      return api('/api/xu/me').then(function (w) {
        var n = (w.xu_mua || 0) + (w.xu_thuong || 0) + (w.xu_qua || 0);
        $('#hiX span').textContent = n.toLocaleString('vi-VN');
      });
    }).catch(function () {});
  }

  /* ---------- Hôm nay Mai chọn cho bạn (sự kiện thật) ---------- */
  var EMO = {'Triển lãm': '🎨', 'Âm nhạc': '🎵', 'Sân khấu': '🎭', 'Phim': '🎬', 'Lễ hội': '🏮', 'Hội thảo': '🎤', 'Thể thao': '🏃', 'Ẩm thực': '🍜'};
  var GR = ['linear-gradient(135deg,#FF7A00,#FF5500)', 'linear-gradient(135deg,#111827,#008B3E)', 'linear-gradient(135deg,#008B3E,#16A34A)', 'linear-gradient(135deg,#5B5BD6,#00B8D4)'];
  var IC_T = '<svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>';
  var IC_P = '<svg class="i" viewBox="0 0 24 24"><path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>';
  function when(e) {
    var s = e.starts_at ? new Date(e.starts_at * 1000) : null, en = e.ends_at ? new Date(e.ends_at * 1000) : null, now = new Date();
    var d = function (x) { return x.toLocaleDateString('vi-VN', {day: '2-digit', month: '2-digit', year: 'numeric'}); };
    var t = function (x) { return x.toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'}); };
    if (s && en && en - s > 86400e3 * 1.5) return (s <= now ? 'Đang diễn ra' : 'Từ ' + d(s)) + ', đến ' + d(en);
    if (s) return t(s) + ' · ' + d(s);
    return '';
  }
  function maiLine(e) {
    var s = String(e.summary || '').split(/(?<=[.!?])\s+/)[0] || '';
    return s.length > 110 ? s.slice(0, 107).replace(/\s+\S*$/, '') + '…' : s;
  }
  api('/api/public/x24-events/recommend?limit=4').then(function (j) {
    var it = (j.items || []).slice(0, 4);
    if (!it.length) { $('#evS').classList.add('hide'); return; }
    $('#evL').innerHTML = it.map(function (e, i) {
      var price = e.is_free ? 'Miễn phí' : (e.price_text || '');
      return '<a class="ec" href="/events/' + encodeURIComponent(e.id) + '"><div class="top" style="background:' + GR[i % 4] + '">' +
        (e.image_url ? '<img class="ph" src="' + esc(e.image_url) + '" alt="" loading="lazy">' : '') +
        '<span class="hot">⭐ ' + (j.personal ? 'Hợp với bạn' : 'Được quan tâm') + '</span><span class="emo">' + (EMO[e.category] || '✨') + '</span><span class="cat">' + esc(e.category || 'Sự kiện') + '</span></div>' +
        '<div class="bd2"><h4>' + esc(e.title) + '</h4>' +
        (when(e) ? '<div class="m">' + IC_T + esc(when(e)) + '</div>' : '') +
        '<div class="m">' + IC_P + esc(e.place || e.address || e.area || '') + '</div>' +
        (price ? '<span class="pr">' + esc(price) + '</span>' : '') +
        (maiLine(e) ? '<div class="mai"><b>Mai nói:</b> ' + esc(maiLine(e)) + '</div>' : '') + '</div></a>';
    }).join('');
  }).catch(function () { $('#evS').classList.add('hide'); });

  /* ---------- Gặp Mai ở đâu? (điểm màn hình thật) ---------- */
  var IC_B = '<svg class="i" viewBox="0 0 24 24"><path d="M4 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16M16 9h2a2 2 0 0 1 2 2v10M8 7h4M8 11h4M8 15h4M3 21h18"/></svg>';
  var IC_K = '<svg class="i" viewBox="0 0 24 24"><path d="M12 21v-5M8 16h8l-4-12zM6 21h12"/></svg>';
  var IC_M = '<svg class="i" viewBox="0 0 24 24"><rect x="5" y="2" width="14" height="20" rx="3"/><path d="M11 18h2"/></svg>';
  function groups(items) {
    var g = {}, out = [];
    items.forEach(function (s) {
      if (s.web) return;
      var bld = !!s.building, key = bld ? 'b:' + s.building : 'p:' + String(s.name || '').split('—').pop().trim();
      if (!g[key]) { g[key] = {bld: bld, name: bld ? s.building_name : key.slice(2), address: s.address, places: [], n: 0, online: false, lat: s.lat, lng: s.lng}; out.push(g[key]); }
      var x = g[key]; x.n++; x.online = x.online || !!s.online;
      if (bld && s.place) x.places.push(s.place);
      if (!bld) { var a = String(s.address || '').replace(/^Khu vực\s*/i, '').replace(/\s*\(.*\)$/, ''); if (a && x.places.indexOf(a) < 0) x.places.push(a); }
    });
    out.sort(function (a, b) { return (b.online - a.online) || (b.bld - a.bld); });
    return out.slice(0, 3);
  }
  function say(x) {
    $('#sayT').textContent = 'Mai · ' + x.name;
    $('#sayP').textContent = x.bld
      ? '“Ở ' + x.name + ' có màn hình của Mai' + (x.places[0] ? ' tại ' + x.places[0].toLowerCase() : '') + ' nè. Bạn chạm vào màn hình, Mai chỉ đường lên đúng tầng, tìm đơn vị và gọi lễ tân giúp bạn.”'
      : '“' + x.name + ' có ' + x.n + ' màn hình của Mai, ở ' + x.places.slice(0, 3).join(', ').toLowerCase() + '. Bạn chạm vào màn hình gần nhất, Mai dẫn bạn đi ngay.”';
    $('#sayGo').href = x.lat && x.lng ? '/?mode=web&pt=' + x.lat + ',' + x.lng + '&locate=1' : '/ban-do';
  }
  api('/api/public/go/screens').then(function (j) {
    var gs = groups(j.items || []);
    var html = gs.map(function (x, i) {
      var badge = x.bld ? (x.online ? '<span class="bd">Đang hoạt động</span>' : '<span class="bd off">Sắp hoạt động</span>') : '<span class="bd off">' + x.n + ' điểm màn hình</span>';
      var tags = x.bld ? ['Danh bạ toà nhà', 'Chỉ đường theo tầng', 'Gửi đồ, gọi lễ tân'] : ['Bản đồ', 'Sự kiện', 'Ăn uống'];
      var sub = x.bld ? (x.address || '') + (x.places[0] ? '. Màn hình ở ' + x.places[0].toLowerCase() + '.' : '') : 'Khu ' + x.places.slice(0, 4).join(', ').toLowerCase() + '.';
      return '<div class="pi' + (i ? '' : ' on') + '" data-i="' + i + '" tabindex="0" role="button"><div class="ic ' + (x.bld ? 'g' : 'lg') + '">' + (x.bld ? IC_B : IC_K) + '</div><div><h4>' + esc(x.name) + ' ' + badge + '</h4><p>' + esc(sub) + '</p><div class="tg">' + tags.map(function (t) { return '<span>' + t + '</span>'; }).join('') + '</div></div></div>';
    }).join('') + '<div class="pi"><div class="ic lo">' + IC_M + '</div><div><h4>Trên điện thoại của bạn <span class="bd">Luôn sẵn sàng</span></h4><p>Web xanh24.com và ứng dụng Xanh24 Go!. Quét QR ở màn hình để hỏi tiếp trên máy mình.</p><div class="tg"><span>Hỏi bằng giọng nói</span><span>Túi Xu</span></div></div></div>';
    $('#plL').innerHTML = html;
    if (gs[0]) say(gs[0]);
    $$('#plL .pi[data-i]').forEach(function (el) {
      var pick = function () { $$('#plL .pi').forEach(function (x) { x.classList.toggle('on', x === el); }); say(gs[+el.getAttribute('data-i')]); };
      el.addEventListener('click', pick); el.addEventListener('keydown', function (e) { if (e.key === 'Enter') pick(); });
    });
  }).catch(function () { $('#plL').innerHTML = ''; });

  /* ---------- Tải app (cài ứng dụng web Xanh24 Go!) ---------- */
  var deferred = null;
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; });
  var root = document.documentElement;
  $$('[data-app]').forEach(function (b) { b.addEventListener('click', function () { root.classList.add('show-app'); }); });
  $$('[data-close]').forEach(function (b) { b.addEventListener('click', function () { root.classList.remove('show-app'); }); });
  $('.ov.ap').addEventListener('click', function (e) { if (e.target === this) root.classList.remove('show-app'); });
  $('#apI').addEventListener('click', function () {
    if (deferred) { deferred.prompt(); deferred.userChoice.finally(function () { deferred = null; root.classList.remove('show-app'); }); return; }
    var ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    this.textContent = ios ? 'Bấm nút Chia sẻ ⬆ rồi "Thêm vào MH chính"' : 'Mở menu ⋮ của trình duyệt, chọn "Cài đặt ứng dụng"';
  });
  if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('/sw.js').catch(function () {});
})();
