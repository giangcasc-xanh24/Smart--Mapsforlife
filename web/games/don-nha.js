/* Nhà Nhỏ Ngăn Nắp: kéo đồ giữa các ngăn kệ, đủ 3 món giống nhau trong một ngăn thì ngăn đó gọn gàng và biến mất.
 * Mỗi ngăn có 3 chỗ phía trước, hàng phía sau hiện mờ và chỉ bước lên khi hàng trước đã trống. Đề nào cũng được máy giải thử trước khi giao. */
(function () {
  'use strict';
  var T = ['i/gau', 'i/bong', 'i/qua_do', 'i/xe', 'i/sach', 'i/cay', 'i/coc', 'i/vit', 'i/dong_ho', 'i/khoi', 'i/thong', 'i/may_anh', 'i/hoa', 'i/den_long', 'i/banh_chung', 'i/non_la'];
  var LV = [
    { r: 4, one: 1, types: 3, tri: 4, free: 4, time: 90 }, { r: 3, types: 6, tri: 9, free: 5, time: 110 }, { r: 3, types: 8, tri: 11, free: 4, time: 125 },
    { r: 4, types: 10, tri: 15, free: 4, time: 160 }, { r: 4, types: 12, tri: 18, free: 3, time: 190 }];
  // luot: đếm lượt kéo thay cho đồng hồ, phải tính trước; goi: vài món bọc giấy, nhấc lên mới biết là gì; toi: hàng sau tối đen
  for (var i = 6; i <= 300; i++) {
    var L0 = { r: i % 5 === 1 ? 3 : i % 3 ? 4 : 5, types: Math.min(16, 9 + Math.floor(i / 3)), tri: (i % 5 === 1 ? 12 : i % 3 ? 17 : 21) + Math.min(5, Math.floor(i / 10)), free: i % 4 ? 4 : 3, time: (i % 5 === 1 ? 118 : i % 3 ? 170 : 215) - Math.min(8, Math.floor(i / 6)) * 4 - Math.min(18, Math.floor(i / 15)) };
    if (i > 10 && i % 4 === 3) { L0.luot = Math.max(1.25, 1.6 - i * .002); L0.note = 'không tính giờ mà đếm lượt kéo, nghĩ kỹ rồi hãy kéo!'; }
    if (i > 15 && i % 3 === 1) { L0.goi = Math.min(8, 3 + Math.floor(i / 25)); L0.note = (L0.luot ? 'đếm lượt kéo, lại' : '') + ' có món bọc giấy, nhấc lên mới biết là gì!'; L0.note = L0.note.trim(); }
    if (i > 24 && i % 5 === 0) { L0.toi = 1; L0.note = 'đèn mờ, hàng sau không nhìn thấy, phải nhớ!'; }
    LV.push(L0);
  }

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
      var types = G.shuffle(T.map(function (_, i) { return i; })).slice(0, L.types), items = [], sh = L.r * (L.one ? 1 : 2), s = []; for (var i = 0; i < L.tri; i++) for (var j = 0; j < 3; j++) items.push(types[i % L.types]);
      items = G.shuffle(items); for (i = 0; i < sh; i++) s.push([[null, null, null]]); var slots = []; for (i = 0; i < sh; i++) for (j = 0; j < 3; j++) slots.push([i, j]); slots = G.shuffle(slots).slice(0, sh * 3 - L.free);
      slots.forEach(function (p) { if (items.length) s[p[0]][0][p[1]] = items.pop(); }); var q = 0; while (items.length) { var g = s[q++ % sh]; var l = [null, null, null]; for (j = 0; j < 3 && items.length; j++) if (G.rnd() < .82) l[j] = items.pop(); if (!none(l)) g.push(l); }
      if (s.some(function (g) { return g.some(full3) || (none(g[0]) && g.length > 1); })) continue; if (solve(s, G.rnd, 8, L.tri * 7)) return s;
    }
    return s;
  }

  X24Kit.start({
    id: 'don-nha', music: 'nha', name: 'Nhà Nhỏ Ngăn Nắp', title: 't/don_nha', scene: 'phong_choi', cover: 'phong', sprites: T.concat('i/qua_xanh'), levels: LV,
    how: 'Kéo đồ sang ngăn khác. Đủ 3 món giống nhau là dọn xong một chồng.',
    steps: [{ ic: 'i/gau', t: 'Giữ một món rồi kéo sang ngăn khác còn chỗ trống' }, { ic: 'i/bong', t: 'Đủ 3 món giống nhau trong một ngăn là dọn xong' }, { ic: 'i/qua_do', t: 'Món mờ ở hàng sau sẽ bước lên khi hàng trước trống' }],
    shop: [{ id: 'dong_ho', name: 'Đồng hồ cát lớn', icon: 'i/dong_cat', desc: 'Mỗi ván có thêm 20 giây' }, { id: 'den_ke', name: 'Đèn soi kệ', icon: 'i/bong_den', desc: 'Nhìn rõ màu những món ở hàng sau' }],
    boosters: [{ id: 'bua', name: 'Gom bộ ba', icon: 'i/bua', desc: 'Dọn ngay một bộ ba bất kỳ' }, { id: 'tron', name: 'Đảo chỗ', icon: 'i/tron', desc: 'Xáo lại mọi món đang có' }, { id: 'gio', name: 'Thêm 30 giây', icon: 'i/dong_cat', desc: 'Cộng 30 giây' }],
    cont: { id: 'tiep', name: 'Thêm 40 giây', icon: 'i/dong_ho', desc: 'Sắp gọn rồi! Thêm 40 giây để dọn nốt nhé.' },
    play: function (G, L, n) {
      var s = make(L, G), left = L.tri, time = L.time + (G.own('dong_ho') ? 20 : 0), lit = G.own('den_ke'), drag = null, combo = 0, ct = 0, pos = {}, sol = null, tipT = 0, goi = {}, turns = 0, most = 0;
      if (L.luot) { for (var z0 = 0; z0 < 6; z0++) { var p0 = solve(s, G.rnd, 12, L.tri * 7); if (p0 && (!sol || p0.length < sol.length)) sol = p0; } most = turns = Math.ceil((sol ? sol.length : L.tri * 4) * L.luot) + 3 + (G.own('dong_ho') ? 4 : 0); }
      if (L.goi) G.shuffle([].concat.apply([], s.map(function (g, a) { return [0, 1, 2].filter(function (i) { return front(g)[i] != null; }).map(function (i) { return a + '-' + i; }); }))).slice(0, L.goi).forEach(function (k) { goi[k] = 1; });
      var one = !!L.one, SW = one ? 560 : 342, GAP = one ? 18 : L.r > 4 ? 10 : 14, x0 = one ? 80 : 12, SH, fitH = function () { SH = Math.min(one ? 224 : 210, (G.bot - G.top - 14) / L.r - GAP); }, area = function () { return G.top + Math.max(8, (G.bot - G.top - L.r * (SH + GAP)) / 2); }, IW = one ? 132 : 102, ST = one ? 172 : 106; fitH();
      var shelf = function (g) { return one ? { x: x0, y: area() + g * (SH + GAP) } : { x: x0 + (g % 2) * (SW + 12), y: area() + Math.floor(g / 2) * (SH + GAP) }; }, slot = function (g, i) { var p = shelf(g); return { x: p.x + SW / 2 + (i - 1) * ST, y: p.y + SH - 30 }; };
      var wd = function (v) { return Math.min(IW, (SH - 58) / G.ratio(T[v])); };   // đồ cao thì thu lại cho vừa ngăn
      var S = function (g, i) { return pos[g + '-' + i] || (pos[g + '-' + i] = { dx: 0, dy: 0, s: 1 }); };
      function near(x, y, free) { var b = null, bd = 1e9; for (var g = 0; g < s.length; g++) for (var i = 0; i < 3; i++) { if ((front(s[g])[i] == null) !== free) continue; var p = slot(g, i), d = Math.hypot(p.x - x, (p.y - 52 - y) * .9); if (d < bd) { bd = d; b = [g, i]; } } return bd < (free ? ST * 1.05 : ST * .72) ? b : null; }
      function cleared(g, k) { left -= k; combo = ct > 0 ? combo + 1 : 1; ct = 4; var p = slot(g, 1); G.burst(p.x, p.y - 50, ['#FFC928', '#FF7FA8', '#6CC7FF'], 20); G.snd('pop', combo); G.say(p.x, p.y - 80, combo > 1 ? 'Liền ' + combo + '!' : 'Gọn!', { size: 40 + Math.min(combo, 6) * 6, col: combo > 2 ? '#FFD23F' : '#fff' }); if (combo > 1) time += 1; for (var gk = 0; gk < 3; gk++) delete goi[g + '-' + gk];
        for (var i = 0; i < 3; i++) { var q = S(g, i); q.s = .4; q.dy = -10; G.tween(q, { s: 1, dy: 0 }, .32, 'back'); } if (left <= 0) { var u = L.luot ? turns / most : time / L.time; G.win(u > (L.luot ? .2 : .4) ? 3 : u > (L.luot ? .08 : .18) ? 2 : 1); } }
      function go(a, i, b, j) { var f = slot(a, i), t = slot(b, j), before = s[b].length, k; var had = front(s[b]).slice(); had[j] = front(s[a])[i]; var fin = full3(had); k = put(s, a, i, b, j); G.snd('drop'); if (!fin) { var q = S(b, j); if (G.bot_) { q.dx = f.x - t.x; q.dy = f.y - t.y; G.tween(q, { dx: 0, dy: 0 }, .1); } else { q.s = .8; G.tween(q, { s: 1 }, .2, 'back'); } } delete goi[a + '-' + i]; if (L.luot) { turns--; G.event('keo'); } if (k) cleared(fin ? b : a, k); sol = null; if (L.luot && turns <= 0 && left > 0) { turns = 0; G.lose('Hết lượt kéo rồi!'); } }
      function takeSet(t) { var got = 0; for (var g = 0; g < s.length && got < 3; g++) for (var l = 0; l < s[g].length && got < 3; l++) for (var i = 0; i < 3 && got < 3; i++) if (s[g][l][i] === t) { s[g][l][i] = null; got++; var p = slot(g, i); G.burst(p.x, p.y - 50, '#FFC928', 10); } s.forEach(function (g) { settle(g); }); left--; }
      return {
        update: function (dt) { ct -= dt; tipT += dt; if (!L.luot && (!drag || !G.bot_)) time -= dt; if (time <= 0) { time = 0; G.lose('Hết giờ mất rồi!'); } G.hud([L.luot ? { ic: 'i/tay', v: turns + ' lượt', warn: turns < 6 } : { ic: 'i/dong_ho', v: Math.floor(time / 60) + ':' + ('0' + Math.floor(time % 60)).slice(-2), warn: time < 15 }, { ic: 'i/qua_do', v: 'Còn ' + left }]); },
        draw: function (c) {
          G.scene('phong_choi', L.r + '|' + SH, function (z) { for (var g = 0; g < s.length; g++) { var p = shelf(g); z.save(); z.translate(p.x, p.y); ke(z, SW, SH); z.restore(); } });
          for (var g = 0; g < s.length; g++) { var bk = s[g][1]; for (var i = 0; i < 3; i++) if (bk && bk[i] != null && !(L.toi && !lit)) { var q = slot(g, i); G.img(T[bk[i]], q.x + 5, q.y - 20, wd(bk[i]) * .86, lit ? { base: true, alpha: .72 } : { base: true, dark: true }); } }
          for (g = 0; g < s.length; g++) for (i = 0; i < 3; i++) { var v = front(s[g])[i]; if (v == null || (drag && drag.g === g && drag.i === i)) continue; q = slot(g, i); var o = S(g, i), w = wd(v) * o.s; G.shadow(q.x + o.dx, q.y + 1 + o.dy, w * .86, .26); if (goi[g + '-' + i]) { var gw = Math.min(IW * .92, SH - 62) * o.s; G.img('i/qua_xanh', q.x + o.dx, q.y + o.dy + 3, gw, { base: true }); G.text('?', q.x + o.dx, q.y + o.dy - gw * .36, 52, '#fff', '#0F6E33'); } else G.img(T[v], q.x + o.dx, q.y + o.dy + 3, w, { base: true }); }
          if (drag) { var t = near(drag.x, drag.y - 36, true); if (t) { q = slot(t[0], t[1]); c.strokeStyle = '#FFD23F'; c.lineWidth = 6; c.setLineDash([12, 9]); c.beginPath(); c.roundRect(q.x - ST / 2 + 4, q.y - IW - 14, ST - 8, IW + 20, 20); c.stroke(); c.setLineDash([]); } G.img(T[front(s[drag.g])[drag.i]], drag.x, drag.y - 36, IW * 1.22, { rot: Math.sin(G.t * 9) * .05 }); }
        },
        down: function (x, y) { var t = near(x, y, false); if (t) { drag = { g: t[0], i: t[1], x: x, y: y }; G.snd('pick'); if (goi[t[0] + '-' + t[1]]) { delete goi[t[0] + '-' + t[1]]; G.snd('coin'); G.burst(x, y - 40, ['#FFC928', '#FF7FA8'], 12); } } }, move: function (x, y) { if (drag) { drag.x = x; drag.y = y; } },
        up: function () { if (!drag) return; var t = near(drag.x, drag.y - 36, true), d = drag; drag = null; if (t && !(t[0] === d.g)) go(d.g, d.i, t[0], t[1]); else if (t) { var v = s[d.g][0][d.i]; s[d.g][0][d.i] = null; s[d.g][0][t[1]] = v; G.snd('drop'); } },
        resize: function () { fitH(); },
        guide: function () { if (drag) { var h = front(s[drag.g])[drag.i]; for (var g = 0; g < s.length; g++) { var f = front(s[g]); if (g !== drag.g && f.indexOf(null) >= 0 && f.indexOf(h) >= 0) return { text: 'Thả vào chỗ trống cạnh món giống nó!' }; } return { text: 'Thả vào một chỗ trống' }; }
          if (G.busy() || left <= 0) return null; if (!sol) sol = solve(s, G.rng(5), 10, 60); var m = sol && sol[0]; if (!m) return null; var a = slot(m[0], m[1]), b = slot(m[2], m[3]), v = front(s[m[0]])[m[1]], k = front(s[m[2]]).filter(function (x) { return x === v; }).length;
          return { x: a.x, y: a.y - IW * .45, x2: b.x, y2: b.y - IW * .45, text: k === 2 ? 'Kéo món thứ ba sang là đủ bộ!' : k ? 'Gom các món giống nhau về một ngăn' : 'Kéo món này sang chỗ trống' }; },
        can: function () { return left > 0; },
        use: function (id) {
          if (id === 'gio') { time += 30; turns += 5; G.say(360, G.top + 40, L.luot ? '+5 lượt' : '+30 giây', { col: '#FFD23F', size: 56 }); }
          if (id === 'bua') { var c = {}; s.forEach(function (g) { g.forEach(function (l, d) { l.forEach(function (v) { if (v != null) c[v] = (c[v] || 0) + (d ? 1 : 3); }); }); }); takeSet(+Object.keys(c).sort(function (a, b) { return c[b] - c[a]; })[0]); G.snd('pop', 5); G.shake(8); if (left <= 0) G.win(2); }
          if (id === 'tron') { var all = [], k = 0; s.forEach(function (g) { g.forEach(function (l) { l.forEach(function (v) { if (v != null) all.push(v); }); }); }); for (var t = 0; t < 50; t++) { var a = G.shuffle(all), z = clone(s); k = 0; z.forEach(function (g) { g.forEach(function (l) { for (var i = 0; i < 3; i++) if (l[i] != null) l[i] = a[k++]; }); }); if (!z.some(function (g) { return g.some(full3); }) && solve(z, G.rnd, 6, L.tri * 7)) { s = z; break; } } sol = null; for (var g = 0; g < s.length; g++) for (var i = 0; i < 3; i++) { var q = S(g, i); q.s = .2; G.tween(q, { s: 1 }, .35, 'back', null, Math.random() * .15); } G.snd('pop', 3); }
          sol = null; return true;
        },
        cont: function () { time += 40; turns += 8; },
        bot: function () { if (G.busy()) return; if (!sol || !sol.length) sol = solve(s, Math.random, 40, 200); if (!sol) { this.use('tron'); return; } var m = sol.shift(), rest = sol; go(m[0], m[1], m[2], m[3]); sol = rest; }
      };
    }
  });
  /** Ngăn kệ gỗ trắng kem, vẽ nét theo độ phân giải máy. */
  function ke(c, w, h) {
    var g = function (y0, y1, a, b) { var q = c.createLinearGradient(0, y0, 0, y1); q.addColorStop(0, a); q.addColorStop(1, b); return q; }, rr = function (x, y, ww, hh, r, f) { c.fillStyle = f; c.beginPath(); c.roundRect(x, y, ww, hh, r); c.fill(); };
    c.shadowColor = 'rgba(52,44,110,.38)'; c.shadowBlur = 16; c.shadowOffsetY = 8; rr(0, 0, w, h, 24, '#E8B77C'); c.shadowColor = 'transparent';
    rr(0, 0, w, h, 24, g(0, h, '#FFE0B0', '#DD9F5C')); rr(3, 3, w - 6, h - 8, 22, g(0, h, '#FFEFD2', '#F1BF82')); rr(13, 13, w - 26, h - 40, 14, '#B98BD6'); rr(13, 13, w - 26, h - 40, 14, g(13, h - 27, '#8E7BD0', '#C9BBF2'));
    c.save(); c.beginPath(); c.roundRect(13, 13, w - 26, h - 40, 14); c.clip(); c.fillStyle = g(13, 48, 'rgba(50,34,110,.45)', 'rgba(50,34,110,0)'); c.fillRect(13, 13, w - 26, 36); c.fillStyle = 'rgba(255,255,255,.1)'; for (var i = 0; i < 3; i++) { c.beginPath(); c.roundRect(w / 2 + (i - 1) * (w - 26) / 3 - (w - 26) / 6 + 6, 24, (w - 26) / 3 - 12, h, 14); c.fill(); } c.fillStyle = g(h - 62, h - 27, '#F7D3A0', '#FFE7C4'); c.beginPath(); c.moveTo(26, h - 56); c.lineTo(w - 26, h - 56); c.lineTo(w - 13, h - 26); c.lineTo(13, h - 26); c.fill(); c.restore();
    rr(5, h - 30, w - 10, 24, 12, g(h - 30, h - 6, '#FFF3DC', '#F0B774')); c.fillStyle = 'rgba(255,255,255,.75)'; c.beginPath(); c.roundRect(18, h - 27, w - 36, 5, 3); c.fill(); c.beginPath(); c.roundRect(22, 6, w - 44, 4, 2); c.fill();
  }
})();
