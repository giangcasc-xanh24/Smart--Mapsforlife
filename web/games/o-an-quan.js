/* Ô Ăn Quan: luật dân gian, đấu với năm người chơi ở ghế đá công viên.
 * Ô 0–4 của người chơi (trái sang phải), 5 = quan phải, 6–10 của đối thủ (phải sang trái), 11 = quan trái. Quan tính 10 điểm. */
(function () {
  'use strict';
  var O = {"o":[[150.2,953.7],[255.1,953.7],[360.0,953.7],[464.9,953.7],[569.8,953.7],[661.4,877.4],[557.8,805.5],[458.9,805.5],[360.0,805.5],[261.1,805.5],[162.2,805.5],[58.6,877.4]],"goc":[[77.7,1043.8],[642.3,1043.8],[609.2,730.5],[110.8,730.5]]}, FOE = [['sinh_vien', 'Bạn Tí', 0, .75], ['chi_ke', 'Chị Hoa', 1, .4], ['ba_cu', 'Bà Năm', 1, .12], ['ong_cu', 'Cụ Bảy', 2, .1], ['kien_tuong', 'Kiện tướng Tư', 3, .06]];
  var LV = FOE.map(function (f) { return { c: f[0], name: f[1], deep: f[2], slip: f[3] }; }); 
  // the: thế cờ bày sẵn, hai bên cân nhau nhưng quân không đều; hon: phải thắng cách biệt; sau: đối thủ đi trước
  for (var i = 6; i <= 300; i++) {
    var f = FOE[i % 5], L0 = { c: f[0], name: f[1] + ' (tái đấu)', deep: i > 30 ? 3 : Math.min(4, 2 + Math.floor(i / 9)), slip: Math.max(.05, .16 - i * .003) };
    if (i > 10 && i % 3 === 0) { L0.the = i; L0.deep = Math.min(L0.deep, 2); L0.note = 'thế cờ lạ, quân mỗi ô một khác, tìm nước mở đầu cho khéo!'; }
    if (i > 15 && i % 4 === 1) { L0.hon = Math.min(6, 2 + Math.floor(i / 25)); L0.note = 'phải thắng hơn ít nhất ' + L0.hon + ' điểm!'; }
    if (i > 25 && i % 7 === 4 && !L0.the) { L0.sau = 1; L0.note = 'đối thủ đi trước, thủ cho chắc rồi mới ăn!'; }
    LV.push(L0);
  }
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
    id: 'o-an-quan', music: 'que', name: 'Ô Ăn Quan Ghế Đá', title: 't/o_an_quan', scene: 'ghe_da', cover: 'ghe_da_bia', levels: LV,
    sprites: ['i/soi_do', 'i/soi_xanh', 'i/soi_vang', 'i/soi_la', 'i/soi_trang', 'i/soi_quan'].concat([].concat.apply([], FOE.map(function (f) { return ['c/' + f[0], 'c/' + f[0] + '_vui', 'c/' + f[0] + '_buon']; }))),
    how: 'Chọn một ô ở hàng dưới rồi chọn hướng rải quân. Ăn được nhiều điểm hơn đối thủ là thắng.',
    steps: [{ ic: 'i/soi_do', t: 'Chọn một ô ở hàng dưới, rải mỗi ô kế tiếp một viên' }, { ic: 'i/soi_vang', t: 'Rải hết mà gặp một ô trống thì ăn cả ô ngay sau ô trống đó' }, { ic: 'i/soi_quan', t: 'Viên lớn ở hai đầu là quan, ăn được là 10 điểm' }],
    shop: [{ id: 'so_tay', name: 'Sổ tay cao thủ', icon: 'i/sach', desc: 'Luôn hiện trước số điểm ăn được mỗi hướng' }, { id: 'nghi_lai', name: 'Quyền nghĩ lại', icon: 'i/tron', desc: 'Mỗi ván được đi lại một nước, không tốn Xu' }],
    boosters: [{ id: 'goi', name: 'Mách nước', icon: 'i/bong_den', desc: 'Chỉ nước đi tốt nhất lúc này' }, { id: 'lui', name: 'Đi lại', icon: 'i/tron', desc: 'Quay lại trước nước vừa đi của bạn' }],
    play: function (G, L, n) {
      function mot() { var s = S0(); if (L.the) { for (var t0 = 0; t0 < 5; t0++) s.a[t0] = 1; for (t0 = 0; t0 < 20; t0++) { var k0 = G.int(0, 4); if (s.a[k0] < 10) s.a[k0]++; else t0--; } for (t0 = 0; t0 < 5; t0++) s.a[t0 + 6] = s.a[t0]; } return s; }
      /** Ván bày sẵn có thể nghiêng hẳn về một bên: chơi thử nhanh tới hết, nếu mình thua đậm thì bày lại, tối đa vài lần. */
      function hop_ly(s0) { var s = cp(s0), w = 0, guard = 0; while (!over(s) && guard++ < 60) { var m = best(s, w, 1, G.rnd); if (!m) break; run(s, w, m[0], m[1]); last(s); w = 1 - w; } return s.s[0] - s.s[1] >= 0; }
      var s = mot(), tr = 0; while (L.the && !hop_ly(s) && tr++ < 14) s = mot();
      var v = cp(s), turn = 0, sel = -1, ev = null, et = 0, mood = '', mt = 0, tip = null, back = null, hot = {}, lines = { hi: ['Mời bạn đi trước!', 'Đánh cờ cho vui nhé!', 'Ván này căng đây!'], good: ['Ha ha, ăn được rồi!', 'Xin nhé!'], bad: ['Ôi, mất quân rồi!', 'Bạn cao tay đấy!'] }, bub = lines.hi[n % 3], bt = 3, held = 0, dv = 1, free = G.own('nghi_lai') ? 1 : 0, why = null, wt = 0, trail = -1, pv = {}, see = n < 3 || G.own('so_tay');
      var pt = function (i) { var p = O.o[i]; return { x: p[0], y: p[1] + G.oy }; }, spd = function () { return G.bot_ ? .02 : n < 3 ? .3 : .2; };
      function gain(i, d) { var k = i + '|' + d; if (pv.s !== s || pv.k0 !== s.a.join() + s.q.join()) pv = { s: s, k0: s.a.join() + s.q.join() }; if (pv[k] == null) { var t = cp(s); run(t, 0, i, d); pv[k] = t.s[0] - s.s[0]; } return pv[k]; }
      function undo() { if (!back) return false; s = back; v = cp(s); back = null; sel = -1; pv = {}; G.toast('Đã quay lại trước nước vừa rồi'); return true; }
      function go(w, i, d) { sel = -1; trail = -1; why = null; tip = null; if (w === 0) back = cp(s); var e = []; run(s, w, i, d, e); ev = e; et = 0; dv = w; held = 0; }
      function after() {
        last(s); v = cp(s); if (over(s)) { G.wait(G.bot_ ? .1 : 1.1, function () { var d = s.s[0] - s.s[1]; if (d > 0 && d >= (L.hon || 0)) { mood = '_buon'; G.win(d > 20 ? 3 : d > 8 ? 2 : 1); } else { mood = '_vui'; G.lose(d > 0 ? 'Mới hơn ' + d + ' điểm, cần hơn ' + L.hon : d ? L.name + ' thắng ' + s.s[1] + ' – ' + s.s[0] : 'Hoà rồi, đấu lại nhé!'); } }); turn = -1; return; }
        turn = 1 - turn; if (feed(s, turn)) { v = cp(s); G.toast((turn ? L.name : 'Bạn') + ' hết quân, rải thêm 5 quân từ điểm của mình'); }
        if (turn === 1) G.wait(G.bot_ ? .05 : .9, function () { var m = Math.random() < L.slip ? G.pickOf(moves(s, 1)) : best(s, 1, L.deep, Math.random); go(1, m[0], m[1]); });
      }
      if (L.sau) { turn = 1; G.wait(G.bot_ ? .1 : 1.2, function () { turn = 0; after(); }); }
      function stepEv() {
        var e = ev.shift(); if (!e) { ev = null; trail = -1; after(); return; } var p = pt(e[1]); hot[e[1]] = .3; trail = e[1];
        if (e[0] === 'lay') { v.a[e[1]] = 0; held = e[2]; G.snd('pick'); } if (e[0] === 'rai') { v.a[e[1]]++; held--; G.snd('drop'); }
        if (e[0] === 'an') { var q = qi(e[1]); if (q >= 0) v.q[q] = 0; v.a[e[1]] = 0; v.s[dv] += e[2]; if (n < 3) { why = (dv ? L.name : 'Bạn') + ' rải hết quân, gặp ô trống nên ăn ô liền sau: ' + e[2] + ' điểm'; wt = 3.4; } G.burst(p.x, p.y, ['#FFC928', '#FF7FA8', '#6CC7FF'], 12 + e[2]); G.say(p.x, p.y - 40, '+' + e[2], { size: 52 + Math.min(40, e[2] * 2), col: dv ? '#FFB3A0' : '#FFD23F' }); G.snd('pop', Math.min(9, e[2])); if (e[2] > 9) G.shake(10); mood = dv ? '_vui' : '_buon'; mt = 2.2; bub = G.pickOf(dv ? lines.good : lines.bad); bt = 2.2; et = G.bot_ ? 0 : n < 3 ? -.9 : -.35; }
      }
      var st = ['do', 'xanh', 'vang', 'la', 'trang']; function heap(c, i) {
        var p = pt(i), k = v.a[i], R = G.rng(i * 31 + 7), q = qi(i), big = i > 5 && i < 11 ? .88 : 1, w = 46 * big; if (q >= 0 && v.q[q]) { G.shadow(p.x, p.y + 6, 80, .3); G.img('i/soi_quan', p.x, p.y - 32, 94); } var m = Math.min(k, 14);
        for (var j = 0; j < m; j++) { var ring = j < 1 ? 0 : j < 7 ? 1 : 2, a = j * 2.39 + R() * .5, r = ring * 19 + R() * 4, y = (q >= 0 ? 34 : i < 5 ? -10 : 8) + Math.sin(a) * r * (q >= 0 ? 1 : 1.15), x = Math.cos(a) * r * (q >= 0 ? .62 : .92); G.shadow(p.x + x + 2, p.y + y + w * .42, w * .8, .22); G.img('i/soi_' + st[(j + i) % 5], p.x + x, p.y + y - (j > 6 ? 9 : 0), w); }
        var ny = q >= 0 ? p.y - 106 : i < 5 ? p.y + 50 : p.y - 46, tot = k + (q >= 0 ? v.q[q] * 10 : 0); c.fillStyle = hot[i] > 0 ? '#FF6A00' : 'rgba(45,27,94,.86)'; c.beginPath(); c.roundRect(p.x - 25, ny - 19, 50, 38, 19); c.fill(); G.text(String(tot), p.x, ny + 2, 30, '#fff');
      }
      function cell(c, i, col) {   // vệt sáng bo tròn, ôm theo lòng ô khoét trên bàn gỗ
        var up = i > 5, p = pt(i), hh = up ? 57 : 63, w = (O.goc[up ? 2 : 1][0] - O.goc[up ? 3 : 0][0]) / 5.2 * .43, sl = (p.x - 360) * .034, a = [[p.x - w - sl * .8, p.y - hh], [p.x + w - sl * .8, p.y - hh], [p.x + w * 1.04 + sl, p.y + hh], [p.x - w * 1.04 + sl, p.y + hh]];
        c.fillStyle = col; c.beginPath(); c.moveTo((a[0][0] + a[1][0]) / 2, a[0][1]); [1, 2, 3, 0].forEach(function (k) { var b = a[(k + 1) % 4]; c.arcTo(a[k][0], a[k][1], b[0], b[1], 25); }); c.closePath(); c.fill();
      }
      function btn(i) { var p = pt(i), x = Math.max(110, Math.min(446, p.x - 82)); return [{ x: x, y: p.y + 176, d: -1 }, { x: x + 164, y: p.y + 176, d: 1 }]; }
      return {
        update: function (dt) { for (var k in hot) hot[k] -= dt; mt -= dt; bt -= dt; wt -= dt; if (mt <= 0 && turn >= 0) mood = ''; if (ev) { et += dt; if (et >= spd()) { et = 0; stepEv(); } } G.hud([{ ic: 'c/van_phong', v: 'Bạn ' + v.s[0] }, { ic: 'c/' + L.c, v: v.s[1] + ' ' + L.name.split(' ').slice(0, 2).join(' ') }]); },
        draw: function (c) {
          var b = pt(7), ty = O.goc[0][1] + G.oy, wob = Math.sin(G.t * 2) * 3; G.scene(); c.save(); c.beginPath(); c.rect(0, 0, 720, O.goc[2][1] + G.oy - 88); c.clip(); G.img('c/' + L.c + mood, 360, O.goc[2][1] + G.oy + 22 + wob, 330, { base: true }); c.restore();
          if (bt > 0) { var by = O.goc[2][1] + G.oy - 350; c.font = '700 30px "Baloo 2",sans-serif'; var w = c.measureText(bub).width + 50; G.panel(Math.min(700 - w, 470), by, w, 62, '#fff', 28); G.text(bub, Math.min(700 - w, 470) + w / 2, by + 33, 30, '#4A1590'); }
          own(0).forEach(function (i) { if (turn === 0 && !ev && v.a[i]) { var p = pt(i), on = i === sel; cell(c, i, on ? 'rgba(255,194,26,.8)' : 'rgba(255,214,84,' + (.5 + .2 * Math.sin(G.t * 4)) + ')'); } }); if (trail >= 0 && qi(trail) < 0) cell(c, trail, 'rgba(255,140,40,.55)'); for (var i = 11; i >= 0; i--) heap(c, i);
          if (free && back && turn === 0 && !ev && sel < 0) { G.panel(250, ty + 116, 220, 66, '#7B3FE4', 30); G.text('Đi lại nước này', 360, ty + 151, 28, '#fff'); }
          var msg = wt > 0 && why ? why : held > 0 && ev ? (dv ? L.name : 'Bạn') + ' đang rải, còn ' + held + ' viên' : turn === 0 && !ev ? sel < 0 && n > 2 ? L.hon ? 'Tới lượt bạn, cần hơn ' + L.hon + ' điểm' : 'Tới lượt bạn, chọn một ô sáng' : '' : turn === 1 && !ev ? L.name + ' đang nghĩ…' : ''; if (msg) { c.font = '700 30px "Baloo 2",sans-serif'; var mw = Math.min(690, c.measureText(msg).width + 54), fs = mw > 689 ? 25 : 30; c.fillStyle = 'rgba(58,30,120,.88)'; c.beginPath(); c.roundRect(360 - mw / 2, ty + 34, mw, 58, 29); c.fill(); G.text(msg, 360, ty + 65, fs, wt > 0 && why ? '#FFD23F' : '#fff'); }
          if (sel >= 0) btn(sel).forEach(function (q) { var h = tip && tip[0] === sel && tip[1] === q.d, s = h ? 1 + Math.sin(G.t * 7) * .07 : 1; c.save(); c.translate(q.x, q.y); c.scale(s, s); G.panel(-62, -50, 124, 100, h ? '#FFC21A' : '#1D9A4B', 32); c.fillStyle = '#fff'; c.beginPath(); c.moveTo(q.d * 34, 0); c.lineTo(q.d * -4, -30); c.lineTo(q.d * -4, -12); c.lineTo(q.d * -34, -12); c.lineTo(q.d * -34, 12); c.lineTo(q.d * -4, 12); c.lineTo(q.d * -4, 30); c.fill(); c.restore(); if (see) { var gn = gain(sel, q.d); G.text(gn ? 'Ăn ' + gn + ' điểm' : 'Chưa ăn', q.x, q.y + 78, 30, gn ? '#FFD23F' : '#fff', '#4A1590'); } });
        },
        down: function (x, y) { if (turn !== 0 || ev) return; if (sel >= 0) { var b = btn(sel).filter(function (q) { return Math.abs(x - q.x) < 72 && Math.abs(y - q.y) < 66; })[0]; if (b) return go(0, sel, b.d); } else if (free && back && Math.abs(x - 360) < 112 && Math.abs(y - (O.goc[0][1] + G.oy + 149)) < 36) { free = 0; undo(); return; } var k = -1; own(0).forEach(function (i) { var p = pt(i); if (Math.abs(x - p.x) < 52 && Math.abs(y - p.y) < 86 && v.a[i]) k = i; }); if (k >= 0) { G.snd('tap'); sel = k; } else sel = -1; },
        can: function (id) { return turn === 0 && !ev && (id === 'goi' || !!back); },
        use: function (id) { if (turn !== 0 || ev) return false; if (id === 'goi') { tip = best(s, 0, 3, Math.random); sel = tip[0]; } if (id === 'lui') return undo(); return true; },
        guide: function () {
          if (turn !== 0 || ev || G.busy()) return null; var g = pv.g && pv.k0 === s.a.join() + s.q.join() ? pv.g : null; if (!g) { var m = best(s, 0, 1, function () { return 0; }); gain(m[0], m[1]); g = pv.g = m; }
          var w = gain(g[0], g[1]); if (sel < 0) { var p = pt(g[0]); return { x: p.x, y: p.y + 6, text: w ? 'Bấm ô này, rải xong ăn ' + w + ' điểm' : 'Bấm ô này để lấy quân lên rải' }; }
          if (sel !== g[0]) return { text: 'Chọn hướng rải: trái hay phải. Số dưới nút là điểm bạn sẽ ăn' }; var q = btn(sel)[g[1] > 0 ? 1 : 0]; return { x: q.x, y: q.y, text: w ? 'Rải hướng này. Hết quân mà gặp ô trống là ăn ô liền sau!' : 'Rải hướng này, mỗi ô một viên' };
        },
        bot: function () { if (turn === 0 && !ev && !G.busy()) { var m = best(s, 0, 4, Math.random); go(0, m[0], m[1]); } }
      };
    }
  });
})();
