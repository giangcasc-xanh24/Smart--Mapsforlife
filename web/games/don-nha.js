/* Nhà Nhỏ Ngăn Nắp: kéo đồ giữa các ngăn kệ, đủ 3 món giống nhau trong một ngăn thì ngăn đó gọn gàng và biến mất.
 * Mỗi ngăn có 3 chỗ phía trước, hàng phía sau hiện mờ và chỉ bước lên khi hàng trước đã trống. Đề nào cũng được máy giải thử trước khi giao. */
(function () {
  'use strict';
  var T = ['i/gau', 'i/bong', 'i/qua_do', 'i/xe', 'i/sach', 'i/cay', 'i/coc', 'i/vit', 'i/dong_ho', 'i/khoi', 'i/thong', 'i/may_anh', 'i/hoa', 'i/den_long', 'i/banh_chung', 'i/non_la'];
  var LV = [
    { r: 2, types: 4, tri: 5, free: 5, time: 75 }, { r: 3, types: 6, tri: 9, free: 5, time: 110 }, { r: 3, types: 8, tri: 11, free: 4, time: 125 },
    { r: 4, types: 10, tri: 15, free: 4, time: 160 }, { r: 4, types: 12, tri: 18, free: 3, time: 190 }];
  for (var i = 6; i <= 30; i++) LV.push({ r: i % 5 === 1 ? 3 : i % 3 ? 4 : 5, types: Math.min(16, 9 + Math.floor(i / 3)), tri: (i % 5 === 1 ? 12 : i % 3 ? 17 : 21) + Math.floor(i / 10), free: i % 4 ? 4 : 3, time: (i % 5 === 1 ? 118 : i % 3 ? 170 : 215) - Math.floor(i / 6) * 4 });

  // ---- luật, tách riêng để máy giải thử dùng chung. s: mảng ngăn, mỗi ngăn là mảng lớp, lớp = [a, b, c]
  var clone = function (s) { return s.map(function (l) { return l.map(function (x) { return x.slice(); }); }); };
  var EMPTY = [null, null, null], front = function (g) { return g[0] || EMPTY; }, full3 = function (f) { return f[0] != null && f[0] === f[1] && f[1] === f[2]; }, none = function (f) { return f[0] == null && f[1] == null && f[2] == null; };
  function settle(g) { var n = 0; for (;;) { if (g.length && full3(g[0])) { g.shift(); n++; } else if (g.length > 1 && none(g[0])) g.shift(); else break; } if (!g.length) g.push([null, null, null]); return n; }
  function put(s, a, i, b, j) { var v = s[a][0][i]; s[a][0][i] = null; s[b][0][j] = v; return settle(s[b]) + settle(s[a]); }
  function solve(s0, rnd, tries, cap) {
    for (var t = 0; t < tries; t++) {
      var s = clone(s0), path = [], left = s.reduce(function (n, g) { return n + g.reduce(function (m, l) { return m + l.filter(function (x) { return x != null; }).length; }, 0); }, 0);
      while (left > 0 && path.length < cap) {
        var best = null, bs = -1e9;
        for (var a = 0; a < s.length; a++) for (var i = 0; i < 3; i++) { var v = front(s[a])[i]; if (v == null) continue; var own = front(s[a]).filter(function (x) { return x === v; }).length, cnt = front(s[a]).filter(function (x) { return x != null; }).length;
          for (var b = 0; b < s.length; b++) { if (b === a) continue; var f = front(s[b]), j = f.indexOf(null); if (j < 0) continue; var same = f.filter(function (x) { return x === v; }).length, oth = f.filter(function (x) { return x != null && x !== v; }).length;
            var sc = same === 2 ? 100 : same * 14 - oth * 9 - own * 11 + (cnt === 1 && s[a].length > 1 ? 22 : 0) + (cnt === 2 && s[a].length > 1 ? 5 : 0) + rnd() * 16; if (path.length && path[path.length - 1][2] === a && path[path.length - 1][0] === b) sc -= 40;
            if (sc > bs) { bs = sc; best = [a, i, b, j]; } } }
        if (!best) break; left -= 3 * put(s, best[0], best[1], best[2], best[3]); path.push(best);
      }
      if (left <= 0) return path;
    }
    return null;
  }
  function make(L, G) {
    for (var t = 0; t < 60; t++) {
      var types = G.shuffle(T.map(function (_, i) { return i; })).slice(0, L.types), items = [], sh = L.r * 2, s = []; for (var i = 0; i < L.tri; i++) for (var j = 0; j < 3; j++) items.push(types[i % L.types]);
      items = G.shuffle(items); for (i = 0; i < sh; i++) s.push([[null, null, null]]); var slots = []; for (i = 0; i < sh; i++) for (j = 0; j < 3; j++) slots.push([i, j]); slots = G.shuffle(slots).slice(0, sh * 3 - L.free);
      slots.forEach(function (p) { if (items.length) s[p[0]][0][p[1]] = items.pop(); }); var q = 0; while (items.length) { var g = s[q++ % sh]; var l = [null, null, null]; for (j = 0; j < 3 && items.length; j++) if (G.rnd() < .82) l[j] = items.pop(); if (!none(l)) g.push(l); }
      if (s.some(function (g) { return g.some(full3) || (none(g[0]) && g.length > 1); })) continue; if (solve(s, G.rnd, 8, L.tri * 7)) return s;
    }
    return s;
  }

  X24Kit.start({
    id: 'don-nha', name: 'Nhà Nhỏ Ngăn Nắp', title: 't/don_nha', scene: 'phong', sprites: T.concat(['s/ke']), levels: LV,
    how: 'Kéo đồ sang ngăn khác. Đủ 3 món giống nhau là dọn xong một chồng.',
    boosters: [{ id: 'bua', name: 'Gom bộ ba', icon: 'i/bua', desc: 'Dọn ngay một bộ ba bất kỳ' }, { id: 'tron', name: 'Đảo chỗ', icon: 'i/tron', desc: 'Xáo lại mọi món đang có' }, { id: 'gio', name: 'Thêm 30 giây', icon: 'i/dong_cat', desc: 'Cộng 30 giây' }],
    cont: { id: 'tiep', name: 'Thêm 40 giây', icon: 'i/dong_ho', desc: 'Sắp gọn rồi! Thêm 40 giây để dọn nốt nhé.' },
    play: function (G, L, n) {
      var s = make(L, G), left = L.tri, time = L.time, drag = null, combo = 0, ct = 0, pos = {}, sol = null, tipT = 0;
      var SW = 344, SH = 178, x0 = 12, area = function () { var h = L.r * (SH + 10); return G.top + Math.max(6, (G.bot - G.top - h) / 2 - (G.H > 1400 ? 10 : 0)); };
      var shelf = function (g) { return { x: x0 + (g % 2) * (SW + 8), y: area() + Math.floor(g / 2) * (SH + 10) }; }, slot = function (g, i) { var p = shelf(g); return { x: p.x + 66 + i * 106, y: p.y + SH - 24 }; };
      var S = function (g, i) { return pos[g + '-' + i] || (pos[g + '-' + i] = { dx: 0, dy: 0, s: 1 }); };
      function near(x, y, free) { var b = null, bd = 1e9; for (var g = 0; g < s.length; g++) for (var i = 0; i < 3; i++) { if ((front(s[g])[i] == null) !== free) continue; var p = slot(g, i), d = Math.hypot(p.x - x, (p.y - 52 - y) * .9); if (d < bd) { bd = d; b = [g, i]; } } return bd < (free ? 112 : 74) ? b : null; }
      function cleared(g, k) { left -= k; combo = ct > 0 ? combo + 1 : 1; ct = 4; var p = slot(g, 1); G.burst(p.x, p.y - 50, ['#FFC928', '#FF7FA8', '#6CC7FF'], 20); G.snd('pop', combo); G.say(p.x, p.y - 80, combo > 1 ? 'Liền ' + combo + '!' : 'Gọn!', { size: 40 + Math.min(combo, 6) * 6, col: combo > 2 ? '#FFD23F' : '#fff' }); if (combo > 1) time += 1;
        for (var i = 0; i < 3; i++) { var q = S(g, i); q.s = .4; q.dy = -10; G.tween(q, { s: 1, dy: 0 }, .32, 'back'); } if (left <= 0) G.win(time > L.time * .4 ? 3 : time > L.time * .18 ? 2 : 1); }
      function go(a, i, b, j) { var f = slot(a, i), t = slot(b, j), before = s[b].length, k; var had = front(s[b]).slice(); had[j] = front(s[a])[i]; var fin = full3(had); k = put(s, a, i, b, j); G.snd('drop'); if (!fin) { var q = S(b, j); if (G.bot_) { q.dx = f.x - t.x; q.dy = f.y - t.y; G.tween(q, { dx: 0, dy: 0 }, .1); } else { q.s = .8; G.tween(q, { s: 1 }, .2, 'back'); } } if (k) cleared(fin ? b : a, k); sol = null; }
      function takeSet(t) { var got = 0; for (var g = 0; g < s.length && got < 3; g++) for (var l = 0; l < s[g].length && got < 3; l++) for (var i = 0; i < 3 && got < 3; i++) if (s[g][l][i] === t) { s[g][l][i] = null; got++; var p = slot(g, i); G.burst(p.x, p.y - 50, '#FFC928', 10); } s.forEach(function (g) { settle(g); }); left--; }
      return {
        update: function (dt) { ct -= dt; tipT += dt; if (!drag || !G.bot_) time -= dt; if (time <= 0) { time = 0; G.lose('Hết giờ mất rồi!'); } G.hud([{ ic: 'i/dong_ho', v: Math.floor(time / 60) + ':' + ('0' + Math.floor(time % 60)).slice(-2), warn: time < 15 }, { ic: 'i/qua_do', v: 'Còn ' + left }]); },
        draw: function (c) {
          G.scene(); c.fillStyle = 'rgba(43,58,130,.34)'; c.fillRect(0, 0, 720, G.H);
          for (var g = 0; g < s.length; g++) { var p = shelf(g); G.img('s/ke', p.x + SW / 2, p.y + SH / 2, SW); var bk = s[g][1]; for (var i = 0; i < 3; i++) if (bk && bk[i] != null) { var q = slot(g, i); G.img(T[bk[i]], q.x + 6, q.y - 13, 84, { base: true, dark: true }); } }
          for (g = 0; g < s.length; g++) for (i = 0; i < 3; i++) { var v = front(s[g])[i]; if (v == null || (drag && drag.g === g && drag.i === i)) continue; q = slot(g, i); var o = S(g, i), w = 100 * o.s; G.shadow(q.x + o.dx, q.y + 1 + o.dy, 84 * o.s, .2); G.img(T[v], q.x + o.dx, q.y + o.dy + 3, w, { base: true }); }
          if (drag) { var t = near(drag.x, drag.y - 36, true); if (t) { q = slot(t[0], t[1]); c.strokeStyle = '#FFD23F'; c.lineWidth = 6; c.setLineDash([12, 9]); c.beginPath(); c.roundRect(q.x - 50, q.y - 112, 100, 116, 18); c.stroke(); c.setLineDash([]); } G.img(T[front(s[drag.g])[drag.i]], drag.x, drag.y - 36, 124, { rot: Math.sin(G.t * 9) * .05 }); }
          else if (n === 1 && left === L.tri && tipT > .6) { if (!sol) sol = solve(s, G.rng(5), 10, 60); var m = sol && sol[0]; if (m) { var a = slot(m[0], m[1]), b = slot(m[2], m[3]), u = (G.t % 1.7) / 1.7, e = u < .7 ? 1 - Math.pow(1 - u / .7, 2) : 1; c.globalAlpha = u > .85 ? .3 : 1; hand(c, a.x + (b.x - a.x) * e, a.y - 46 + (b.y - a.y) * e); c.globalAlpha = 1; } }
        },
        down: function (x, y) { var t = near(x, y, false); if (t) { drag = { g: t[0], i: t[1], x: x, y: y }; G.snd('pick'); } }, move: function (x, y) { if (drag) { drag.x = x; drag.y = y; } },
        up: function () { if (!drag) return; var t = near(drag.x, drag.y - 36, true), d = drag; drag = null; if (t && !(t[0] === d.g)) go(d.g, d.i, t[0], t[1]); else if (t) { var v = s[d.g][0][d.i]; s[d.g][0][d.i] = null; s[d.g][0][t[1]] = v; G.snd('drop'); } },
        can: function () { return left > 0; },
        use: function (id) {
          if (id === 'gio') { time += 30; G.say(360, G.top + 40, '+30 giây', { col: '#FFD23F', size: 56 }); }
          if (id === 'bua') { var c = {}; s.forEach(function (g) { g.forEach(function (l, d) { l.forEach(function (v) { if (v != null) c[v] = (c[v] || 0) + (d ? 1 : 3); }); }); }); takeSet(+Object.keys(c).sort(function (a, b) { return c[b] - c[a]; })[0]); G.snd('pop', 5); G.shake(8); if (left <= 0) G.win(2); }
          if (id === 'tron') { var all = [], k = 0; s.forEach(function (g) { g.forEach(function (l) { l.forEach(function (v) { if (v != null) all.push(v); }); }); }); for (var t = 0; t < 50; t++) { var a = G.shuffle(all), z = clone(s); k = 0; z.forEach(function (g) { g.forEach(function (l) { for (var i = 0; i < 3; i++) if (l[i] != null) l[i] = a[k++]; }); }); if (!z.some(function (g) { return g.some(full3); }) && solve(z, G.rnd, 6, L.tri * 7)) { s = z; break; } } sol = null; for (var g = 0; g < s.length; g++) for (var i = 0; i < 3; i++) { var q = S(g, i); q.s = .2; G.tween(q, { s: 1 }, .35, 'back', null, Math.random() * .15); } G.snd('pop', 3); }
          sol = null; return true;
        },
        cont: function () { time += 40; },
        bot: function () { if (G.busy()) return; if (!sol || !sol.length) sol = solve(s, Math.random, 40, 200); if (!sol) { this.use('tron'); return; } var m = sol.shift(), rest = sol; go(m[0], m[1], m[2], m[3]); sol = rest; }
      };
    }
  });
  function hand(c, x, y) { c.save(); c.translate(x, y); c.rotate(-.3); c.fillStyle = '#fff'; c.strokeStyle = '#4A1590'; c.lineWidth = 5; c.beginPath(); c.roundRect(-11, 0, 22, 56, 11); c.fill(); c.stroke(); c.beginPath(); c.roundRect(-24, 38, 56, 48, 20); c.fill(); c.stroke(); c.fillRect(-8, 30, 16, 24); c.restore(); }
})();
