/* Trang chủ Xanh24 Go! ("/" và "/home") — chỉ là giao diện, dùng lại API và trang có sẵn:
 *  - Ô chat dưới Hero: hỏi là mở ngay khung /guest (đủ tính năng Mai: giọng nói, thẻ, mua sắm, Túi Xu, mời đăng ký sau 3 câu).
 *  - "Hôm nay Mai chọn cho bạn": /api/public/x24-events/recommend
 *  - "Gặp Mai ở đâu?": /api/public/go/screens (gom theo toà nhà / công viên)
 *  - Khách đã đăng nhập: /api/cms/me + /api/xu/me → nút tài khoản ở đầu trang, lời chào + số Xu
 *  - Nút "Tải app": cài ứng dụng web (PWA) Xanh24 Go! lên màn hình chính.
 */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var ls = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var TOKEN = X24Auth.token();
  /* Máy chủ vừa thức dậy / sóng yếu: tự hỏi lại 2 lần rồi mới coi là lỗi (trước đây lỗi một lượt là ẩn cả mục) */
  function api(path, tries) {
    var h = {}; if (TOKEN) h.Authorization = 'Bearer ' + TOKEN;
    var left = tries == null ? 2 : tries;
    return fetch(path, {headers: h}).then(function (r) {
      if (r.ok) return r.json();
      var e = new Error(r.status); e.status = r.status; throw e;
    }).catch(function (e) {
      if (left < 1 || (e.status && e.status < 500)) throw e;
      return new Promise(function (ok) { setTimeout(ok, left > 1 ? 1500 : 4000); }).then(function () { return api(path, left - 1); });
    });
  }

  /* ---------- Ô chat dưới Hero ---------- */
  var chat = $('#chat'), wrap = $('#askW'), input = $('#askI');
  function ask(q) {
    q = String(q || '').replace(/\s+/g, ' ').trim().slice(0, 3000);
    if (!q) { input.focus(); return; }
    // Đoạn dài không để hết trên địa chỉ (máy chủ giới hạn độ dài): gửi kèm qua sessionStorage, /guest ghép lại
    if (q.length > 300) try { sessionStorage.setItem('x24_long_q', q); } catch (e) {}
    var src = '/guest/?embed=1&q=' + encodeURIComponent(q.slice(0, 300));
    wrap.innerHTML = '<iframe title="Trò chuyện với Mai" allow="microphone; autoplay; clipboard-write; web-share" src="' + esc(src) + '"></iframe>';
    chat.classList.add('on');
    if (window.MaiWake) MaiWake.release(); // từ đây khung trò chuyện nghe "Mai ơi", trang chủ nhả micro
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
  /* Mic: nghe ngay tại ô hỏi, nói xong tự gửi (/js/mai-voice.js). Máy không nghe được thì nút tự ẩn. */
  if (window.MaiVoice) MaiVoice.attach({btn: $('#askM'), input: input, lang: 'vi', onText: ask, onState: function (s, note) { $('#askN').textContent = note || ''; }});
  else $('#askM').hidden = true;
  /* Gọi "Mai ơi" không cần bấm nút (/js/mai-wake.js) */
  if (window.MaiWake) MaiWake.attach({btn: $('#askV'), onText: function (t) { try { sessionStorage.setItem('x24_by_voice', '1'); } catch (e) {} ask(t); }, onState: function (s, note) { $('#askN').textContent = s === 'load' ? '' : note || ''; }});
  $('#askM').addEventListener('click', function (e) { if (window.MaiWake && MaiWake.on()) { e.stopImmediatePropagation(); e.preventDefault(); MaiWake.listen(); } }, true);
  document.addEventListener('visibilitychange', function () { if (document.hidden && window.MaiVoice) MaiVoice.cancel(); });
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
  var APP = document.documentElement.classList.contains('in-app');   // đặt sẵn ở đầu trang (web/home/index.html)
  if (APP) {
    $$('.hero .vid').forEach(function (box) {
      var v = box.querySelector('video'), b = box.querySelector('.snd');
      if (!v || !b || !box.offsetParent) return;
      v.loop = false; v.muted = false; v.currentTime = 0;
      v.play().then(function () { sndUi(b, v); }).catch(function () { v.muted = true; v.loop = true; v.play().catch(function () {}); sndUi(b, v); });
    });
  }

  /* ---------- Menu "Đăng nhập" theo vai trò + menu điện thoại ---------- */
  [['#hdIn .btn', '#lgmP', function (el, on) { el.hidden = !on; }], ['#hdMe .btn', '#meP', function (el, on) { el.hidden = !on; }], ['.menu-b', '.hd .nav', function (el, on) { el.classList.toggle('on', on); }]].forEach(function (m) {
    var b = $(m[0]), p = $(m[1]); if (!b || !p) return;
    var set = function (on) { m[2](p, on); b.setAttribute('aria-expanded', on); };
    b.addEventListener('click', function () { set(b.getAttribute('aria-expanded') !== 'true'); });
    document.addEventListener('click', function (e) { if (!b.contains(e.target) && !p.contains(e.target)) set(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && b.getAttribute('aria-expanded') === 'true') { set(false); b.focus(); } });
  });

  /* ---------- Khách đã đăng nhập: tên ở đầu trang, lời chào + số Xu ----------
     Chạy lại mỗi khi khách đăng nhập / đăng xuất, kể cả trong khung chat Mai hay thẻ khác (js/x24-auth.js). */
  var UPS = $$('[data-up]').map(function (a) { return [a, a.getAttribute('href')]; }), seq = 0;
  function account() {
    var my = ++seq, on = !!X24Auth.token(), html = document.documentElement;
    TOKEN = X24Auth.token();
    var paint = function (u) {
      html.classList.toggle('logged', on);
      var full = u ? (u.full_name || u.username || '').trim() : '', nm = full.split(/\s+/).slice(-1)[0];
      $('#meN').textContent = nm || 'Tài khoản'; $('#meF').textContent = full || 'Trang cá nhân';
      $('#hiN').textContent = 'Chào ' + (nm || 'bạn') + ', hôm nay Mai giúp gì nhé?';
      $('#hi').classList.toggle('on', !!u);
      UPS.forEach(function (x) { x[0].href = on ? '/dashboard/user#xu' : x[1]; });
    };
    $('#hiX').hidden = true; $('#meX').textContent = 'Số dư và lịch sử';
    paint(null);
    if (!on) return;
    X24Auth.me().then(function (r) {
      if (my !== seq) return;
      on = !!r; TOKEN = X24Auth.token(); paint(r && r.user);
      if (!r) return;
      return api('/api/xu/me').then(function (w) {
        if (my !== seq) return;
        var n = ((w.xu_mua || 0) + (w.xu_thuong || 0) + (w.xu_qua || 0)).toLocaleString('vi-VN');
        $('#hiX span').textContent = n; $('#hiX').hidden = false; $('#meX').textContent = 'Đang có ' + n + ' Xu';
      });
    }).catch(function () {});   // mạng lỗi: vẫn giữ nút Tài khoản, không hiện lại Đăng nhập
  }
  account();
  X24Auth.onChange(account);
  $('#meO').addEventListener('click', function () {
    var off = window.X24Notify ? window.X24Notify.logout() : Promise.resolve();   // gọi trước khi xoá phiên
    off.catch(function () {}).then(X24Auth.clear);
  });

  /* ---------- Films Xanh24 (server/film_studio.py): chưa có phim thì cả mục ẩn ---------- */
  api('/api/public/films?limit=10').then(function (j) {
    var it = (j.items || []).filter(function (f) { return f.poster; });
    if (!it.length) return;
    $('#shS').classList.remove('hide');
    $('#shL').innerHTML = it.map(function (f) {
      return '<a class="sho" href="/films?v=' + f.id + '"><img src="' + esc(f.poster) + '" alt="" loading="lazy"><span class="pl"><svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg></span>' +
        '<span class="tt">' + (f.series ? '<small>' + esc(f.series) + ' · Tập ' + f.ep + '</small>' : '') + esc(f.title) + '</span></a>';
    }).join('');
  }).catch(function () {});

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
  var root = document.documentElement, UA = navigator.userAgent;
  var IOS = /iphone|ipad|ipod/i.test(UA) || (/macintosh/i.test(UA) && navigator.maxTouchPoints > 1);
  var HERE = IOS ? 'ios' : /android/i.test(UA) ? 'android' : 'pc';
  var EDGE = /\bEdg\//.test(UA), CHROME = /\bChrome\//.test(UA) && !/\bOPR\//.test(UA);
  var deferred = window.__x24bip || null, installed = false, target = HERE;
  /* Nhớ "máy này đã cài" để lần sau nút Tải app ẩn ngay từ đầu. Chỉ quên khi trình duyệt lại mời cài (= đã gỡ app). */
  function setApp(on) {
    installed = on; root.classList.toggle('has-app', on);
    try { if (on) localStorage.setItem('x24_app', '1'); else localStorage.removeItem('x24_app'); } catch (e) {}
    $$('.store[data-app]').forEach(function (b) { b.classList.toggle('hide', on && b.getAttribute('data-app') === HERE); });
  }
  var OPEN_STEPS = EDGE ? [
    'Mở menu <b>Start</b> của Windows, gõ <b>Xanh24</b> rồi bấm vào biểu tượng Xanh24 Go!.',
    'Muốn có biểu tượng ngoài màn hình: trong menu Start, giữ chuột vào Xanh24 Go! rồi kéo ra màn hình.'
  ] : [
    'Bấm <b>"Mở trong ứng dụng"</b> ở bên phải thanh địa chỉ để mở Xanh24 Go! trong cửa sổ riêng.',
    'Muốn có biểu tượng ngoài màn hình: mở thẻ mới, gõ <b>chrome://apps</b>, bấm chuột phải vào Xanh24 Go!, chọn <b>"Tạo lối tắt"</b>.'
  ];
  function guide() {
    var here = target === HERE;
    if (here && installed) return {t: 'Máy này đã cài Xanh24 Go!', s: HERE === 'pc' ? OPEN_STEPS : ['Tìm biểu tượng <b>Xanh24 Go!</b> trên màn hình chính hoặc trong danh sách ứng dụng rồi bấm để mở.']};
    if (here && deferred) return {t: HERE === 'pc' ? 'Cài Xanh24 Go! lên máy tính' : 'Cài Xanh24 Go! lên điện thoại', go: true, s: [
      'Bấm <b>"Cài đặt ngay"</b> ở dưới.',
      'Trình duyệt hiện hộp hỏi, bấm <b>"Cài đặt"</b>. ' + (HERE === 'pc' ? 'Xanh24 Go! mở trong cửa sổ riêng như một phần mềm.' : 'Biểu tượng Xanh24 Go! hiện ở màn hình chính.')]};
    if (target === 'ios') return {t: 'Cài Xanh24 Go! lên iPhone', s: [
      here ? 'Mở trang này bằng <b>Safari</b>.' : 'Trên iPhone, mở <b>xanh24.com</b> bằng Safari.',
      'Bấm nút <b>Chia sẻ</b>, chọn <b>"Thêm vào MH chính"</b>.']};
    if (target === 'android') return {t: 'Cài Xanh24 Go! lên Android', s: [
      here ? 'Mở trang này bằng <b>Chrome</b>.' : 'Trên điện thoại Android, mở <b>xanh24.com</b> bằng Chrome.',
      'Bấm menu <b>⋮</b>, chọn <b>"Cài đặt ứng dụng"</b> hoặc <b>"Thêm vào màn hình chính"</b>.']};
    if (HERE !== 'pc' || !(EDGE || CHROME)) return {t: 'Cài Xanh24 Go! lên máy tính', s: [
      'Trên máy tính, mở <b>xanh24.com</b> bằng <b>Chrome</b> hoặc <b>Edge</b>.',
      'Bấm nút <b>"Tải app"</b> ở đầu trang rồi làm theo hướng dẫn.']};
    return {t: 'Cài Xanh24 Go! lên máy tính', s: [
      EDGE ? 'Bấm menu <b>⋯</b> ở góc trên bên phải Edge, chọn <b>"Ứng dụng"</b>, rồi chọn cài trang web này dưới dạng ứng dụng.'
           : 'Bấm menu <b>⋮</b> ở góc trên bên phải Chrome, chọn <b>"Truyền, lưu và chia sẻ"</b>, rồi <b>"Cài đặt trang dưới dạng ứng dụng"</b>.',
      EDGE ? 'Nếu không thấy mục cài đặt thì có thể máy đã cài rồi: mở menu <b>Start</b>, gõ <b>Xanh24</b> để mở.'
           : 'Nếu thanh địa chỉ có nút <b>"Mở trong ứng dụng"</b> thì máy đã cài rồi, bấm nút đó để mở. Muốn có biểu tượng ngoài màn hình: gõ <b>chrome://apps</b>, bấm chuột phải vào Xanh24 Go!, chọn <b>"Tạo lối tắt"</b>.']};
  }
  function paintApp() {
    var g = guide();
    $('#apT').textContent = g.t;
    $('#apS').innerHTML = g.s.map(function (x, i) { return '<div class="st"><span>' + (i + 1) + '</span><div>' + x + '</div></div>'; }).join('');
    $('#apI').classList.toggle('hide', !g.go);   // chỉ hiện nút khi bấm vào là cài được thật
    $('#apX').textContent = g.go ? 'Để sau' : 'Đã hiểu';
  }
  function closeApp() { root.classList.remove('show-app'); }
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; setApp(false); paintApp(); });
  window.addEventListener('appinstalled', function () { deferred = null; setApp(true); paintApp(); });
  if (APP) setApp(true);
  else if (deferred) setApp(false);
  else if (root.classList.contains('has-app')) setApp(true);
  // Đã cài thì trình duyệt không cho cài lại: hỏi trước để báo đúng (Chrome/Edge 140+ trên máy tính, Chrome Android)
  if (!APP && navigator.getInstalledRelatedApps) navigator.getInstalledRelatedApps().then(function (l) { if (l.length) { setApp(true); paintApp(); } }).catch(function () {});
  paintApp();
  $$('[data-app]').forEach(function (b) { b.addEventListener('click', function () { target = b.getAttribute('data-app') || HERE; paintApp(); root.classList.add('show-app'); }); });
  $$('[data-close]').forEach(function (b) { b.addEventListener('click', closeApp); });
  $('.ov.ap').addEventListener('click', function (e) { if (e.target === this) closeApp(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeApp(); });
  $('#apI').addEventListener('click', function () {
    var p = deferred; if (!p) return;
    deferred = null;   // mỗi lời mời cài chỉ dùng được một lần
    p.prompt();
    p.userChoice.then(function (c) { if (c.outcome === 'accepted') setApp(true); else closeApp(); paintApp(); }).catch(paintApp);
  });
  if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('/sw.js').catch(function () {});
})();
