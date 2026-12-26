/* Ô Ăn Quan: luật dân gian, đấu với năm người chơi ở ghế đá công viên.
 * Ô 0–4 của người chơi (trái sang phải), 5 = quan phải, 6–10 của đối thủ (phải sang trái), 11 = quan trái. Quan tính 10 điểm. */
(function () {
  'use strict';
  var O = {"o":[[130.6,955.7],[245.3,955.7],[360.0,955.7],[474.7,955.7],[589.4,955.7],[684.6,897.3],[571.5,843.4],[465.7,843.4],[360.0,843.4],[254.3,843.4],[148.5,843.4],[35.4,897.3]],"goc":[[60.3,1020.4],[659.7,1020.4],[614.2,792.8],[105.8,792.8]]}, FOE = [['sinh_vien', 'Bạn Tí', 0, .75], ['chi_ke', 'Chị Hoa', 1, .4], ['ba_cu', 'Bà Năm', 1, .12], ['ong_cu', 'Cụ Bảy', 2, .1], ['kien_tuong', 'Kiện tướng Tư', 3, .06]];
  var LV = FOE.map(function (f) { return { c: f[0], name: f[1], deep: f[2], slip: f[3] }; }); for (var i = 6; i <= 30; i++) { var f = FOE[i % 5]; LV.push({ c: f[0], name: f[1] + ' (tái đấu)', deep: Math.min(4, 2 + Math.floor(i / 9)), slip: Math.max(.02, .12 - i * .004) }); }
  var S0 = function () { var a = []; for (var i = 0; i < 12; i++) a.push(i % 6 === 5 ? 0 : 5); return { a: a, q: [1, 1], s: [0, 0] }; }, cp = function (s) { return { a: s.a.slice(), q: s.q.slice(), s: s.s.slice() }; };
  var qi = function (i) { return i === 5 ? 0 : i === 11 ? 1 : -1; }, has = function (s, i) { return s.a[i] > 0 || (qi(i) >= 0 && s.q[qi(i)] > 0); }, own = function (w) { return w ? [6, 7, 8, 9, 10] : [0, 1, 2, 3, 4]; };
  /** Đi một nước; ev nhận từng việc để diễn hình: ['lay', ô], ['rai', ô], ['an', ô, điểm] */
  function run(s, w, i, d, ev) {
    var h = s.a[i], p = i, N = function (x) { return (x + d + 12) % 12; }, guard = 0; s.a[i] = 0; ev && ev.push(['lay', i, h]);
    while (guard++ < 300) { while (h > 0) { p = N(p); s.a[p]++; h--; ev && ev.push(['rai', p]); } var x = N(p); if (has(s, x)) { if (qi(x) >= 0) return; h = s.a[x]; s.a[x] = 0; p = x; ev && ev.push(['lay', x, h]); continue; } break; }
    for (;;) { x = N(p); var y = N(x); if (has(s, x) || !has(s, y)) return; var g = s.a[y]; if (qi(y) >= 0) { g += s.q[qi(y)] * 10; s.q[qi(y)] = 0; } s.a[y] = 0; s.s[w] += g; ev && ev.push(['an', y, g]); p = y; }
  }
  var over = function (s) { return !s.q[0] && !s.q[1] && !s.a[5] && !s.a[11]; }, last = function (s) { if (over(s)) [0, 1].forEach(function (w) { own(w).forEach(function (i) { s.s[w] += s.a[i]; s.a[i] = 0; }); }); };
  function feed(s, w) { if (own(w).some(function (i) { return s.a[i]; })) return false; own(w).forEach(function (i) { s.a[i] = 1; }); s.s[w] -= 5; return true; }
  function moves(s, w) { var m = []; own(w).forEach(function (i) { if (s.a[i]) { m.push([i, 1]); m.push([i, -1]); } }); return m; }
  function best(s, w, deep, rnd) {
    var m = moves(s, w), b = null, bs = -1e9; m.forEach(function (k) { var t = cp(s); run(t, w, k[0], k[1]); last(t); var v = val(t, w, 1 - w, deep) + rnd() * .5; if (v > bs) { bs = v; b = k; } }); return b;
  }
  function val(s, me, w, deep) { if (over(s) || deep <= 0) return s.s[me] - s.s[1 - me]; var t0 = cp(s); feed(t0, w); var bs = w === me ? -1e9 : 1e9; moves(t0, w).forEach(function (k) { var t = cp(t0); run(t, w, k[0], k[1]); last(t); var v = val(t, me, 1 - w, deep - 1); bs = w === me ? Math.max(bs, v) : Math.min(bs, v); }); return bs; }

  X24Kit.start({
    id: 'o-an-quan', name: 'Ô Ăn Quan Ghế Đá', title: 't/o_an_quan', scene: 'ghe_da', cover: 'ghe_da_bia', levels: LV,
    sprites: ['i/soi_do', 'i/soi_xanh', 'i/soi_vang', 'i/soi_la', 'i/soi_trang', 'i/soi_quan'].concat([].concat.apply([], FOE.map(function (f) { return ['c/' + f[0], 'c/' + f[0] + '_vui', 'c/' + f[0] + '_buon']; }))),
    how: 'Chọn một ô ở hàng dưới rồi chọn hướng rải quân. Ăn được nhiều điểm hơn đối thủ là thắng.',
    boosters: [{ id: 'goi', name: 'Mách nước', icon: 'i/bong_den', desc: 'Chỉ nước đi tốt nhất lúc này' }, { id: 'lui', name: 'Đi lại', icon: 'i/tron', desc: 'Quay lại trước nước vừa đi của bạn' }],
    play: function (G, L, n) {
      var s = S0(), v = cp(s), turn = 0, sel = -1, ev = null, et = 0, mood = '', mt = 0, tip = null, back = null, hot = {}, lines = { hi: ['Mời bạn đi trước!', 'Đánh cờ cho vui nhé!', 'Ván này căng đây!'], good: ['Ha ha, ăn được rồi!', 'Xin nhé!'], bad: ['Ôi, mất quân rồi!', 'Bạn cao tay đấy!'] }, bub = lines.hi[n % 3], bt = 3, held = 0, dv = 1;
      var pt = function (i) { var p = O.o[i]; return { x: p[0], y: p[1] + G.oy }; }, spd = function () { return G.bot_ ? .02 : .19; };
      function go(w, i, d) { sel = -1; tip = null; if (w === 0) back = cp(s); var e = []; run(s, w, i, d, e); ev = e; et = 0; dv = w; held = 0; }
      function after() {
        last(s); v = cp(s); if (over(s)) { G.wait(G.bot_ ? .1 : 1.1, function () { var d = s.s[0] - s.s[1]; if (d > 0) { mood = '_buon'; G.win(d > 20 ? 3 : d > 8 ? 2 : 1); } else { mood = '_vui'; G.lose(d ? L.name + ' thắng ' + s.s[1] + ' – ' + s.s[0] : 'Hoà rồi, đấu lại nhé!'); } }); turn = -1; return; }
        turn = 1 - turn; if (feed(s, turn)) { v = cp(s); G.toast((turn ? L.name : 'Bạn') + ' hết quân, rải thêm 5 quân từ điểm của mình'); }
        if (turn === 1) G.wait(G.bot_ ? .05 : .9, function () { var m = Math.random() < L.slip ? G.pickOf(moves(s, 1)) : best(s, 1, L.deep, Math.random); go(1, m[0], m[1]); });
      }
      function stepEv() {
        var e = ev.shift(); if (!e) { ev = null; after(); return; } var p = pt(e[1]); hot[e[1]] = .3;
        if (e[0] === 'lay') { v.a[e[1]] = 0; held = e[2]; G.snd('pick'); } if (e[0] === 'rai') { v.a[e[1]]++; held--; G.snd('drop'); }
        if (e[0] === 'an') { var q = qi(e[1]); if (q >= 0) v.q[q] = 0; v.a[e[1]] = 0; v.s[dv] += e[2]; G.burst(p.x, p.y, ['#FFC928', '#FF7FA8', '#6CC7FF'], 12 + e[2]); G.say(p.x, p.y - 40, '+' + e[2], { size: 52 + Math.min(40, e[2] * 2), col: dv ? '#FFB3A0' : '#FFD23F' }); G.snd('pop', Math.min(9, e[2])); if (e[2] > 9) G.shake(10); mood = dv ? '_vui' : '_buon'; mt = 2.2; bub = G.pickOf(dv ? lines.good : lines.bad); bt = 2.2; et = G.bot_ ? 0 : -.35; }
      }
      var st = ['do', 'xanh', 'vang', 'la', 'trang']; function heap(c, i) {
        var p = pt(i), k = v.a[i], R = G.rng(i * 31 + 7), q = qi(i), big = i > 5 && i < 11 ? .88 : 1, w = 40 * big; if (q >= 0 && v.q[q]) G.img('i/soi_quan', p.x, p.y - 26, 74); var m = Math.min(k, 14);
        for (var j = 0; j < m; j++) { var ring = j < 1 ? 0 : j < 7 ? 1 : 2, a = j * 2.39 + R() * .5, r = ring * 17 + R() * 5, y = (q >= 0 ? 46 : 0) + Math.sin(a) * r * .86, x = Math.cos(a) * r; G.img('i/soi_' + st[(j + i) % 5], p.x + x, p.y + y - (j > 6 ? 9 : 0), w); }
        var ny = q >= 0 ? p.y - 92 : i < 5 ? p.y + 62 : p.y - 58, tot = k + (q >= 0 ? v.q[q] * 10 : 0); c.fillStyle = hot[i] > 0 ? '#FF6A00' : 'rgba(45,27,94,.86)'; c.beginPath(); c.roundRect(p.x - 25, ny - 19, 50, 38, 19); c.fill(); G.text(String(tot), p.x, ny + 2, 30, '#fff');
      }
      function btn(i) { var p = pt(i); return [{ x: Math.max(70, p.x - 74), y: p.y + 138, d: -1 }, { x: Math.min(650, Math.max(70, p.x - 74) + 148), y: p.y + 138, d: 1 }]; }
      return {
        update: function (dt) { for (var k in hot) hot[k] -= dt; mt -= dt; bt -= dt; if (mt <= 0 && turn >= 0) mood = ''; if (ev) { et += dt; if (et >= spd()) { et = 0; stepEv(); } } G.hud([{ ic: 'c/van_phong', v: 'Bạn ' + v.s[0] }, { ic: 'c/' + L.c, v: v.s[1] + ' ' + L.name.split(' ').slice(0, 2).join(' ') }]); },
        draw: function (c) {
          var b = pt(7), wob = Math.sin(G.t * 2) * 3; G.scene(); c.save(); c.beginPath(); c.rect(0, 0, 720, O.goc[2][1] + G.oy - 66); c.clip(); G.img('c/' + L.c + mood, 360, O.goc[2][1] + G.oy + 40 + wob, 330, { base: true }); c.restore();
          if (bt > 0) { var by = O.goc[2][1] + G.oy - 350; c.font = '700 30px "Baloo 2",sans-serif'; var w = c.measureText(bub).width + 50; G.panel(Math.min(700 - w, 470), by, w, 62, '#fff', 28); G.text(bub, Math.min(700 - w, 470) + w / 2, by + 33, 30, '#4A1590'); }
          own(0).forEach(function (i) { if (turn === 0 && !ev && v.a[i]) { var p = pt(i), on = i === sel; c.fillStyle = on ? 'rgba(255,194,26,.75)' : 'rgba(255,226,120,' + (.3 + .16 * Math.sin(G.t * 4)) + ')'; c.beginPath(); c.roundRect(p.x - 47, p.y - 46, 94, 92, 18); c.fill(); } }); for (var i = 11; i >= 0; i--) heap(c, i);
          if (held > 0 && ev) G.text('Đang cầm ' + held + ' quân', 360, O.goc[0][1] + G.oy + 130, 38, '#fff', '#4A1590'); else if (turn === 0 && !ev && sel < 0) G.text('Tới lượt bạn, chọn một ô sáng', 360, O.goc[0][1] + G.oy + 130, 38, '#fff', '#4A1590'); else if (turn === 1 && !ev) G.text(L.name + ' đang nghĩ…', 360, O.goc[0][1] + G.oy + 130, 38, '#fff', '#4A1590');
          if (sel >= 0) btn(sel).forEach(function (q) { var h = tip && tip[0] === sel && tip[1] === q.d, s = h ? 1 + Math.sin(G.t * 7) * .07 : 1; c.save(); c.translate(q.x, q.y); c.scale(s, s); G.panel(-62, -50, 124, 100, h ? '#FFC21A' : '#1D9A4B', 32); c.fillStyle = '#fff'; c.beginPath(); c.moveTo(q.d * 34, 0); c.lineTo(q.d * -4, -30); c.lineTo(q.d * -4, -12); c.lineTo(q.d * -34, -12); c.lineTo(q.d * -34, 12); c.lineTo(q.d * -4, 12); c.lineTo(q.d * -4, 30); c.fill(); c.restore(); });
        },
        down: function (x, y) { if (turn !== 0 || ev) return; if (sel >= 0) { var b = btn(sel).filter(function (q) { return Math.abs(x - q.x) < 72 && Math.abs(y - q.y) < 60; })[0]; if (b) return go(0, sel, b.d); } var k = -1; own(0).forEach(function (i) { var p = pt(i); if (Math.abs(x - p.x) < 50 && Math.abs(y - p.y) < 80 && v.a[i]) k = i; }); if (k >= 0) { G.snd('tap'); sel = k; } else sel = -1; },
        can: function (id) { return turn === 0 && !ev && (id === 'goi' || !!back); },
        use: function (id) { if (turn !== 0 || ev) return false; if (id === 'goi') { tip = best(s, 0, 3, Math.random); sel = tip[0]; } if (id === 'lui') { if (!back) return false; s = back; v = cp(s); back = null; sel = -1; G.toast('Đã quay lại trước nước vừa rồi'); } return true; },
        bot: function () { if (turn === 0 && !ev && !G.busy()) { var m = best(s, 0, 4, Math.random); go(0, m[0], m[1]); } }
      };
    }
  });
})();
