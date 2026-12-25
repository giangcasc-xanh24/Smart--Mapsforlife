/* Trang Giải trí (/giai-tri). Chuyên mục đầu tiên là X24 Comedy: poster các tập phim, bấm là vào trình xem /films.
 * Thêm trò chơi hay chương trình khác: thêm chuyên mục vào .cats và một <section> trong web/giai-tri/index.html. */
(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); }, off = 0, STEP = 24;
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
  var get = function (q) { return fetch('/api/public/films?' + q).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); };
  var time = function (s) { return Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2); };
  var views = function (n) { return n >= 1000 ? (Math.floor(n / 100) / 10).toLocaleString('vi-VN') + ' nghìn' : n; };
  document.addEventListener('error', function (e) { if (e.target.tagName === 'IMG' && e.target.closest('.p,.big')) e.target.remove(); }, true);
  function poster(f, q, isNew) {
    var sub = f.series ? f.series + ' · Tập ' + f.ep : f.views ? views(f.views) + ' lượt xem' : 'X24 Comedy';
    return '<a class="p" href="/films?' + (q ? q + '&' : '') + 'v=' + f.id + '"><span class="im">' + PLAY + (f.poster ? '<img src="' + esc(f.poster) + '" alt="" loading="lazy">' : '') +
      (isNew ? '<span class="n">Mới</span>' : '') + (f.dur ? '<span class="d">' + time(f.dur) + '</span>' : '') + '</span><b>' + esc(f.title) + '</b><small>' + esc(sub) + '</small></a>';
  }
  function row(title, items, q, isNew) {
    return items.length ? '<section><div class="hs"><h2>' + esc(title) + '</h2>' + (q ? '<a href="/films?' + q + '">Xem liền mạch</a>' : '<a href="/films">Xem liền mạch</a>') + '</div><div class="po">' + items.map(function (f) { return poster(f, q, isNew); }).join('') + '</div></section>' : '';
  }
  function more() {
    var b = $('#mo'); b.disabled = true;
    get('limit=' + STEP + '&offset=' + off).then(function (j) {
      off += (j.items || []).length; $('#all').insertAdjacentHTML('beforeend', j.items.map(function (f) { return poster(f); }).join(''));
      b.hidden = !j.more; b.disabled = false; $('#allS').hidden = false;
    }).catch(function () { b.disabled = false; });
  }
  // Phim hay hôm nay: Mai chọn (server/mai_films.py), bấm là Mai mở ngay trong trình phát của mình
  function movies(g) {
    var t = window.X24Auth && X24Auth.token && X24Auth.token();
    fetch('/api/public/movies/today' + (g ? '?genre=' + g : ''), t ? { headers: { Authorization: 'Bearer ' + t } } : {}).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (j) {
      if (!j.items.length) return;
      $('#phim-hay').hidden = $('#phC').hidden = false;
      $('#phG').innerHTML = [{ id: '', name: j.mine ? 'Hợp với bạn' : 'Nhiều người xem' }].concat(j.genres).map(function (x) { return '<button data-g="' + x.id + '" aria-pressed="' + (x.id === (g || '')) + '">' + esc(x.name.charAt(0).toUpperCase() + x.name.slice(1)) + '</button>'; }).join('');
      $('#phL').innerHTML = j.items.map(function (f) {
        return '<a class="p" href="/guest/?q=' + encodeURIComponent('Mở phim ' + f.title) + '"><span class="im">' + PLAY + '<img src="https://i.ytimg.com/vi/' + esc(f.id) + '/mqdefault.jpg" alt="" loading="lazy"></span><b>' + esc(f.title) + '</b><small>' + esc([f.views, f.ch].filter(Boolean).join(' · ')) + '</small></a>';
      }).join('');
      $('#phL').scrollLeft = 0;
    }).catch(function () {});
  }
  $('#phG').onclick = function (e) { var b = e.target.closest('[data-g]'); if (b) movies(b.dataset.g); };
  movies('');
  $('#mo').onclick = more;
  get('limit=10').then(function (j) {
    var it = j.items || [], top = it[0];
    if (!top) { $('#no').hidden = false; $('#no').textContent = 'X24 Comedy sắp chiếu tập đầu tiên, bạn quay lại sau nhé.'; return; }
    var big = $('#big'); big.hidden = false; big.href = '/films?v=' + top.id;
    big.innerHTML = '<span class="bk"></span><div class="tx"><span class="br">X24 Comedy · Tập mới</span><h2>' + esc(top.title) + '</h2><p>' + esc(top.descr) + '</p><span class="btn pri">' + PLAY + 'Xem ngay</span></div>' + (top.poster ? '<img class="ps" src="' + esc(top.poster) + '" alt="">' : '');
    if (top.poster) big.querySelector('.bk').style.backgroundImage = 'url("' + String(top.poster).replace(/["\\\n]/g, '') + '")';
    var none = function () { return { items: [] }; };
    return Promise.all([get('limit=10&sort=top').catch(none), j.tam ? get('limit=10&show=tam&mix=1').catch(none) : none()].concat((j.series || []).slice(0, 6).map(function (s) {
      return get('limit=20&series=' + s.id).then(function (r) { r.s = s; return r; }).catch(none);
    }))).then(function (r) {
      $('#rows').innerHTML = row('Mới ra mắt', it.slice(1), '', true) + row('Xem nhiều nhất', (r[0].items || []).filter(function (f) { return f.views > 0; })) +
        row('Tám chuyện xã hội', r[1].items || [], 'show=tam') + r.slice(2).map(function (x) { return x.s ? row('Phim bộ: ' + x.s.title, x.items || [], 'series=' + x.s.id) : ''; }).join('');
      more();
    });
  }).catch(function () { $('#no').hidden = false; $('#no').textContent = 'Chưa tải được phim, bạn kiểm tra mạng rồi mở lại trang nhé.'; });
})();
