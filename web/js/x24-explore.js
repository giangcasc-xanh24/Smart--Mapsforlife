/* Trang Khám phá (/kham-pha): sự kiện, địa điểm, ẩm thực, phim rạp trong một chỗ. Chỉ dùng API công khai, không cần đăng nhập.
 * Mục đang xem nằm ở #su-kien, #dia-diem, #am-thuc, #phim nên chia sẻ và nút Quay lại đều đúng chỗ. */
(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); }, $$ = function (s) { return [].slice.call(document.querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var fold = function (s) { return String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd'); };
  var CENTER = { lat: 21.0287, lng: 105.8524 }, at = CENTER, mine = false, word = '', D = {}, seq = 0;
  var SVG = function (d) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + d + '</svg>'; };
  var IC = {
    ev: SVG('<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>'), pl: SVG('<path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>'),
    cup: SVG('<path d="M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 9h1.5a2.5 2.5 0 0 1 0 5H17M8 2v3M12 2v3"/>'), eat: SVG('<path d="M7 3v7a2.5 2.5 0 0 1-5 0V3M4.5 12.5V21M17 3c-2 1.5-3 4-3 7 0 2 1 3 3 3zM17 13v8" transform="translate(2.5)"/>'),
    film: SVG('<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="m10 9 5 3-5 3z"/>'), go: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="m3 11 18-8-8 18-2-8z"/></svg>'
  };
  function get(u, left) {
    return fetch(u).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).catch(function (e) {
      if (left === 0) throw e;
      return new Promise(function (ok) { setTimeout(ok, 1500); }).then(function () { return get(u, 0); });
    });
  }
  function card(href, ic, img, day, title, sub, tag) {
    return '<a class="c" href="' + esc(href) + '"><span class="im">' + ic + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy">' : '') + (day ? '<span class="day">' + esc(day) + '</span>' : '') + '</span>' +
      '<span class="bx"><b>' + esc(title) + '</b>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + (tag ? '<span class="tg">' + esc(tag) + '</span>' : '') + '</span></a>';
  }
  // Ảnh hỏng thì bỏ thẻ ảnh, còn lại nền màu và biểu tượng
  document.addEventListener('error', function (e) { if (e.target.tagName === 'IMG' && e.target.closest('.c')) e.target.remove(); }, true);
  function day(e) {
    var now = Date.now() / 1000, d = new Date(e.starts_at * 1000);
    return e.starts_at <= now ? 'Đang diễn ra' : ('0' + d.getDate()).slice(-2) + '/' + ('0' + (d.getMonth() + 1)).slice(-2);
  }
  var hit = function (s) { return !word || fold(s).indexOf(word) >= 0; };
  var here = function () { return location.hash.slice(1); };
  var dist = function (p) { var x = (p.lng - at.lng) * Math.cos(at.lat * Math.PI / 180), y = p.lat - at.lat; return Math.sqrt(x * x + y * y) * 111.2; };
  var km = function (n) { return n < 1 ? Math.max(1, Math.round(n * 20)) * 50 + ' m' : n.toFixed(1).replace('.', ',') + ' km'; };

  function put(id, key, list, few, html, none) {
    var el = $(id), on = here(), all = on === key || !!word, sec = el.closest('section');
    if (!list) { el.innerHTML = '<p class="no">Đang tải…</p>'; return; }
    if (id !== '#fd') el.classList.toggle('sc', !all), el.classList.toggle('gr', all);
    el.innerHTML = (all ? list : list.slice(0, few)).map(html).join('') || '<p class="no">' + none + '</p>';
    sec.hidden = on ? on !== key : !list.length;
  }
  function draw() {
    var on = here();
    $$('#cats button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.k === on); });
    $$('.hs [data-k]').forEach(function (b) { b.hidden = on === b.dataset.k || !!word; });
    var ev = D.ev && D.ev.filter(function (e) { return hit(e.title + ' ' + e.place + ' ' + e.category + ' ' + e.area); });
    put('#ev', 'su-kien', ev, 8, function (e) { return card('/events/' + e.id, IC.ev, e.image_url, day(e), e.title, e.place || e.address, e.is_free ? 'Miễn phí' : e.price_text || e.category); }, 'Chưa có sự kiện nào hợp với từ bạn tìm.');
    var pl = D.pl && D.pl.filter(function (p) { return hit(p.name + ' ' + p.address + ' ' + p.tags); });
    put('#pl', 'dia-diem', pl, 10, function (p) { var i = (p.images || [])[0]; return card('/?mode=web&poi=' + p.id, IC.pl, i && (i.thumb || i.url), '', p.name, p.address, p.rating && p.rating.avg ? '★ ' + p.rating.avg : ''); }, 'Chưa có địa điểm nào hợp với từ bạn tìm.');
    put('#fd', 'am-thuc', D.fd, 6, function (p) {
      var kind = String(p.tags || '').split(',')[0] || 'quán ăn', cafe = /ca phe|tra |do uong/.test(fold(p.tags));
      return '<div class="f"><span class="ic">' + (cafe ? IC.cup : IC.eat) + '</span><a class="t" href="/?mode=web&poi=' + p.id + '"><b>' + esc(p.name) + '</b><small>' + km(dist(p)) + ' · ' + esc(kind + (p.address ? ' · ' + p.address : '')) + '</small></a><a class="go" href="/?mode=web&poi=' + p.id + '&dir=foot&locate=1" aria-label="Chỉ đường tới ' + esc(p.name) + '">' + IC.go + '</a></div>';
    }, 'Chưa thấy quán nào hợp. Bạn thử từ khác hoặc hỏi Mai nhé.');
    var ci = D.ci && D.ci.filter(function (f) { return hit(f.title + ' ' + f.genre); });
    put('#ci', 'phim', ci, 10, function (f) { return card('/events/phim', IC.film, f.poster, '', f.title, [f.genre, f.minutes ? f.minutes + ' phút' : ''].filter(Boolean).join(' · '), f.age); }, 'Chưa có lịch chiếu.');
    $('#fdT').textContent = word ? 'Quán ăn, cà phê' : mine ? 'Ăn uống gần bạn' : 'Ăn uống quanh Hồ Hoàn Kiếm';
    $('#loc').hidden = mine || !navigator.geolocation;
  }
  function food() {
    var my = ++seq;
    get('/api/public/pois?category=an-uong&limit=60&near=' + at.lat.toFixed(5) + ',' + at.lng.toFixed(5) + (word ? '&q=' + encodeURIComponent($('#q').value.trim()) : ''))
      .then(function (j) { if (my === seq) { D.fd = (j.items || []).filter(function (p) { return /[a-z]{2}/.test(fold(p.name)); }); draw(); } }).catch(function () { if (my === seq) { D.fd = []; draw(); } });
  }
  function load(k, u, pick) { get(u).then(function (j) { D[k] = pick(j); }).catch(function () { D[k] = []; }).then(draw); }

  function locate(ask) {
    navigator.geolocation.getCurrentPosition(function (p) {
      var c = { lat: p.coords.latitude, lng: p.coords.longitude };
      if (c.lat < 20.5 || c.lat > 21.5 || c.lng < 105.2 || c.lng > 106.1) { if (ask) $('#loc span').textContent = 'Bạn đang ở ngoài Hà Nội, Xanh24 mới có quán ăn trong Hà Nội.'; return; }
      at = c; mine = true; food();
    }, function () { if (ask) $('#loc span').textContent = 'Chưa lấy được vị trí. Bạn cho phép vị trí trong cài đặt của máy rồi thử lại nhé.'; }, { timeout: 12000, maximumAge: 300000 });
  }
  $('#loc button').onclick = function () { locate(true); };
  if (navigator.permissions && navigator.permissions.query) navigator.permissions.query({ name: 'geolocation' }).then(function (s) { if (s.state === 'granted') locate(false); }).catch(function () {});

  document.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-k]'); if (!b) return;
    if (b.dataset.k !== here()) history.pushState(null, '', b.dataset.k ? '#' + b.dataset.k : location.pathname);
    draw(); if (!b.closest('#cats')) window.scrollTo(0, 0);
  });
  window.addEventListener('popstate', draw); window.addEventListener('hashchange', draw);
  function search() { var w = fold($('#q').value.trim()); if (w === word) return; word = w; food(); draw(); }
  var t = 0; $('#q').addEventListener('input', function () { clearTimeout(t); t = setTimeout(search, 350); });
  $('#sea').addEventListener('submit', function (e) { e.preventDefault(); search(); $('#q').blur(); });

  draw(); food();
  load('ev', '/api/public/x24-events?limit=100', function (j) { return j.items || []; });
  load('ci', '/api/public/x24-cinema', function (j) { return j.enabled === false ? [] : j.items || []; });
  load('pl', '/api/public/pois?category=di-tich,du-lich,cong-vien,mua-sam', function (j) {
    var pic = function (p) { return (p.images || []).length ? 1 : 0; };
    return (j.items || []).sort(function (a, b) { return pic(b) - pic(a) || (b.featured || 0) - (a.featured || 0); });
  });
})();
