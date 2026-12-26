/* Chạy Bộ Hồ Gươm: đường chạy ba làn. Vuốt trái, phải để đổi làn, vuốt lên để nhảy, vuốt xuống để cúi. Bao giờ cũng còn ít nhất một lối đi. */
(function () {
  'use strict';
  var LANE = 1.35, F = 1173, HZ = 755, CY = 3.1, PZ = 6.9, KIND = { noi: { w: .95, jump: 1 }, da: { w: 1.25, jump: 1 }, thung_rac: { w: 1.0 }, ghe_da: { w: 1.55, jump: 1 }, rao: { w: 1.7, slide: 1 }, xe: { w: 1.5 } };
  var LV = [{ dist: 220, v: 8, gap: 15, kinds: ['noi', 'da'], two: .1 }, { dist: 320, v: 9, gap: 14, kinds: ['noi', 'da', 'thung_rac'], two: .35 }, { dist: 420, v: 10, gap: 13.5, kinds: ['noi', 'ghe_da', 'thung_rac', 'rao'], two: .45 }, { dist: 520, v: 11, gap: 13, kinds: ['noi', 'ghe_da', 'thung_rac', 'rao', 'xe'], two: .6 }, { dist: 640, v: 12, gap: 13, kinds: ['noi', 'ghe_da', 'thung_rac', 'rao', 'xe', 'da'], two: .72 }];
  for (var i = 6; i <= 30; i++) LV.push({ dist: 560 + i * 25, v: Math.min(17, 11 + i * .2), gap: Math.min(16, 12.6 + i * .11), kinds: ['noi', 'ghe_da', 'thung_rac', 'rao', 'xe', 'da'], two: Math.min(.9, .6 + i * .01) });
  X24Kit.start({
    id: 'chay-bo', name: 'Chạy Bộ Hồ Gươm', title: 't/chay_bo', scene: 'ho_chay', cover: 'ho_bia', sprites: ['r/co', 'r/anh', 'i/noi', 'i/da', 'i/thung_rac', 'i/ghe_da', 'i/rao', 'i/xe', 'i/sao', 'i/nuoc', 'i/tim', 'i/cay_to', 'i/den_duong', 'i/giay', 'i/khien'], levels: LV,
    how: 'Vuốt trái, phải để đổi làn. Vuốt lên để nhảy, vuốt xuống để cúi. Nhặt sao dọc đường.',
    boosters: [{ id: 'khien', name: 'Lá chắn', icon: 'i/khien', desc: 'Đỡ một lần va chạm' }, { id: 'nam', name: 'Hút sao', icon: 'i/nam', desc: 'Hút mọi sao gần đó trong 12 giây' }, { id: 'nuoc', name: 'Uống nước', icon: 'i/nuoc', desc: 'Hồi một tim' }],
    cont: { id: 'tiep', name: 'Hồi 2 tim', icon: 'i/tim', desc: 'Đích gần lắm rồi! Lấy lại 2 tim và chạy tiếp từ đây nhé.' },
    play: function (G, L, n) {
      var z = 0, v = L.v * .6, lane = 0, x = 0, h = 0, vy = 0, sl = 0, hearts = 3, inv = 0, shield = 0, mag = 0, got = 0, total = 0, obs = [], side = [], down = null, who = n % 2 ? 'co' : 'anh', next = 24, fall = 0, dust = 0;
      var rows = []; while (next < L.dist - 8) {   // mỗi hàng: chọn làn an toàn, làn khác có thể bị chặn
        var safe = G.int(-1, 1), row = { z: next, l: {} }, two = G.rnd() < L.two; [-1, 0, 1].forEach(function (l) { if (l !== safe && (two || G.rnd() < .5)) row.l[l] = G.pickOf(L.kinds); }); if (n > 2 && G.rnd() < .3) row.l[safe] = G.pickOf(L.kinds.filter(function (k) { return KIND[k].jump || KIND[k].slide; })); rows.push(row);
        for (var l in row.l) obs.push({ z: next, l: +l, k: row.l[l] }); var a = row.l[safe] && KIND[row.l[safe]].jump; for (var j = 0; j < 5; j++) { obs.push({ z: next - 3 + j * 1.5, l: safe, k: 'sao', y: a ? Math.max(0, 1.5 - Math.abs(j - 2) * .6) : row.l[safe] ? -9 : .25 }); }
        if (G.rnd() < .14) obs.push({ z: next + L.gap / 2, l: G.int(-1, 1), k: 'nuoc', y: .1 }); next += L.gap * (.9 + G.rnd() * .35);
      }
      obs = obs.filter(function (o) { return o.y !== -9; }); total = obs.filter(function (o) { return o.k === 'sao'; }).length; for (i = 0; i < L.dist / 5 + 14; i++) side.push({ z: i * 5 + 2, s: i % 2 ? 1 : -1, k: i % 5 === 2 ? 'den_duong' : 'cay_to', x: i % 5 === 2 ? 3.7 : 4.9 + (i * 7 % 5) * .5 });
      var P = function (wx, wy, d) { var s = F / d; return { x: 360 + wx * s, y: HZ + G.oy + (CY - wy) * s, s: s }; };
      function mv(d) { if (lane + d < -1 || lane + d > 1) return; lane += d; G.snd('tap'); } function jump() { if (h <= 0 && fall <= 0) { vy = 8.6; sl = 0; G.snd('jump'); } } function duck() { if (h > 0) vy = -11; sl = .62; G.snd('drop'); }
      function hit(o) { o.dead = 1; if (shield) { shield = 0; G.say(360, 900 + G.oy, 'Đỡ được!', { col: '#6CC7FF' }); G.snd('pop', 4); return; } hearts--; inv = 1.5; v = L.v * .45; G.shake(16); G.snd('bump'); G.event('va'); G.burst(P(x, 1, PZ).x, P(0, 1, PZ).y, ['#fff', '#FFC928'], 14); if (hearts <= 0) { fall = 1; G.lose('Vấp ngã mất rồi!'); } }
      return {
        update: function (dt) {
          v += (L.v * (1 + z / L.dist * .14) - v) * dt * .9; z += v * dt; x += (lane * LANE - x) * Math.min(1, dt * 13); inv -= dt; mag -= dt; sl -= dt; if (h > 0 || vy > 0) { h += vy * dt; vy -= 23 * dt; if (h <= 0) { h = 0; vy = 0; } }
          for (var i = 0; i < obs.length; i++) {
            var o = obs[i], d = o.z - z; if (o.dead || d > .8 || d < -.7) { if (!(mag > 0 && !o.dead && o.k === 'sao' && d < 7 && d > -.5)) continue; }
            if (o.k === 'sao' || o.k === 'nuoc') { if (mag > 0 && o.k === 'sao' || Math.abs(x - o.l * LANE) < .75 && Math.abs((o.y || 0) - h) < 1.15) { o.dead = 1; var p = P(o.l * LANE, .8 + (o.y || 0), Math.max(3, PZ + d)); if (o.k === 'sao') { got++; G.snd('coin'); G.burst(p.x, p.y, '#FFD23F', 6); } else { hearts = Math.min(5, hearts + 1); G.say(p.x, p.y - 60, 'Mát quá! +1 tim'); G.snd('pop', 6); } } continue; }
            if (inv > 0 || Math.abs(d) > .55 || Math.abs(x - o.l * LANE) > .82) continue; var K = KIND[o.k]; if (K.jump && h > .62) continue; if (K.slide && sl > 0) continue; hit(o);
          }
          if (z >= L.dist) { z = L.dist; var q = got / Math.max(1, total); G.win(q > .7 ? 3 : q > .4 ? 2 : 1); }
          G.hud([{ ic: 'i/tim', v: Math.max(0, hearts), warn: hearts < 2 }, { ic: 'i/giay', v: Math.max(0, Math.ceil(L.dist - z)) + ' m' }, { ic: 'i/sao', v: got }]);
        },
        draw: function (c) {
          G.scene('ho_chay'); var y0 = P(0, 0, 60).y, oy = G.oy, i, a, b, d0; c.save(); c.beginPath(); c.rect(0, y0, 720, G.H - y0); c.clip();
          c.fillStyle = '#7CC466'; c.fillRect(0, y0, 720, G.H); for (d0 = 60; d0 > 2; d0 -= 2) { var w = Math.floor((z + d0) / 2), zz = w * 2 - z; if (zz < 1.6) break; a = P(0, 0, zz + 2).y; b = P(0, 0, Math.max(1.7, zz)).y; if (w % 2) { c.fillStyle = '#6FB95A'; c.fillRect(0, a, 720, b - a + 1); } }
          var quad = function (x1, x2, z1, z2, col) { var p = P(x1, 0, z1), q = P(x2, 0, z1), r = P(x2, 0, z2), s = P(x1, 0, z2); c.fillStyle = col; c.beginPath(); c.moveTo(p.x, p.y); c.lineTo(q.x, q.y); c.lineTo(r.x, r.y); c.lineTo(s.x, s.y); c.fill(); };
          quad(-2.75, 2.75, 60, 1.7, '#F6EFDF'); quad(-2.45, 2.45, 60, 1.7, '#E9D9BB'); for (d0 = Math.floor((z + 34) / 1.6); d0 * 1.6 - z > .2; d0--) { zz = d0 * 1.6 - z; for (i = -1; i < 2; i++) if ((d0 + i) % 2) quad(i * 1.63 - .8, i * 1.63 + .8, Math.max(1.75, zz + 1.52), Math.max(1.7, zz), '#DEC9A3'); }
          [-.82, .82].forEach(function (l) { for (var k = Math.floor((z + 34) / 3); k * 3 - z > .5; k--) { var e = k * 3 - z; quad(l - .035, l + .035, Math.max(1.8, e + 1.5), Math.max(1.75, e), 'rgba(255,255,255,.85)'); } }); c.restore();
          var fin = L.dist - z + PZ; var list = side.map(function (o) { return { o: o, d: o.z - z + 2, k: 0 }; }).concat(obs.map(function (o) { return { o: o, d: o.z - z + PZ, k: 1 }; }), [{ d: PZ, k: 2 }, { d: fin, k: 3 }]).filter(function (q) { return q.d > 1.9 && q.d < 48 && !(q.o && q.o.dead); }).sort(function (a, b) { return b.d - a.d; });
          list.forEach(function (q) {
            var o = q.o, p; if (q.d > 40 && q.k < 2) c.globalAlpha = (48 - q.d) / 8;
            if (q.k === 0) { p = P(o.s * o.x, 0, q.d); G.shadow(p.x, p.y, 1.6 * p.s, .16); G.img('i/' + o.k, p.x, p.y, (o.k === 'cay_to' ? 2.5 : .75) * p.s, { base: true }); }
            if (q.k === 1) { p = P(o.l * LANE, (o.y || 0), q.d); if (o.k === 'sao') G.img('i/sao', p.x, p.y - .42 * p.s, .62 * p.s * (.86 + .14 * Math.sin(G.t * 6 + o.z)), {}); else { G.shadow(p.x, p.y, (o.k === 'nuoc' ? .5 : KIND[o.k].w) * p.s, .25); G.img('i/' + o.k, p.x, p.y + .05 * p.s, (o.k === 'nuoc' ? .46 : KIND[o.k].w) * p.s, { base: true }); } }
            if (q.k === 3) { p = P(-2.6, 0, q.d); var r = P(2.6, 0, q.d), hh = 3.4 * p.s, t = .7 * p.s, cw = (r.x - p.x) / 12; c.fillStyle = '#E5383B'; c.fillRect(p.x - .1 * p.s, p.y - hh, .2 * p.s, hh); c.fillRect(r.x - .1 * p.s, p.y - hh, .2 * p.s, hh); for (var i = 0; i < 24; i++) { c.fillStyle = (i + (i > 11)) % 2 ? '#fff' : '#22262F'; c.fillRect(p.x + (i % 12) * cw, p.y - hh + (i > 11 ? t / 2 : 0), cw + 1, t / 2); } G.text('ĐÍCH', 360, p.y - hh - .35 * p.s, .7 * p.s, '#FFD23F', '#4A1590'); }
            if (q.k === 2) { p = P(x, 0, PZ); G.shadow(p.x, p.y, 150 - h * 40, .3); if (inv > 0 && Math.floor(G.t * 14) % 2) c.globalAlpha = .4; var f = sl > 0 && h <= 0 ? 9 : h > 0 ? 8 : Math.floor(z * 1.75) % 8; G.frame('r/' + who, f, 10, 1, p.x, p.y + 22 - h * p.s * .95, 272, { base: true, rot: fall > 0 ? 1.2 : (lane * LANE - x) * .1 }); if (shield) { c.globalAlpha = .34; c.fillStyle = '#6CC7FF'; c.beginPath(); c.ellipse(p.x, p.y - 150 - h * p.s, 130, 185, 0, 0, 7); c.fill(); } if (mag > 0) { c.globalAlpha = 1; G.img('i/nam', p.x + 105, p.y - 250 - h * p.s, 60); } }
            c.globalAlpha = 1;
          });
          var bw = 420; c.fillStyle = 'rgba(45,27,94,.55)'; c.beginPath(); c.roundRect(150, G.top + 4, bw, 16, 8); c.fill(); c.fillStyle = '#FFC21A'; c.beginPath(); c.roundRect(150, G.top + 4, Math.max(16, bw * z / L.dist), 16, 8); c.fill();
          if (n === 1 && z < 24) G.text(z < 12 ? '← Vuốt để đổi làn →' : 'Vuốt lên để nhảy ↑', 360, G.top + 120, 46, '#fff', '#4A1590');
        },
        down: function (px, py) { down = [px, py, 0]; }, move: function (px, py) { if (!down || down[2]) return; var dx = px - down[0], dy = py - down[1]; if (Math.max(Math.abs(dx), Math.abs(dy)) < 34) return; down[2] = 1; if (Math.abs(dx) > Math.abs(dy)) mv(dx > 0 ? 1 : -1); else dy < 0 ? jump() : duck(); },
        up: function (px) { if (down && !down[2]) { if (px < 250) mv(-1); else if (px > 470) mv(1); else jump(); } down = null; }, key: function (k) { if (k === 'ArrowLeft') mv(-1); if (k === 'ArrowRight') mv(1); if (k === 'ArrowUp' || k === 'Space') jump(); if (k === 'ArrowDown') duck(); },
        use: function (id) { if (id === 'khien') shield = 1; if (id === 'nam') mag = 12; if (id === 'nuoc') hearts++; G.snd('pop', 5); return true; }, can: function (id) { return !(id === 'khien' && shield); },
        cont: function () { hearts = 2; inv = 2.5; fall = 0; v = L.v * .6; },
        bot: function () { var r = rows.filter(function (r) { return r.z - z > -.6; })[0]; if (!r) return; var d = r.z - z, best = [0, 1, -1].map(function (k) { return k; }).filter(function (l) { return !r.l[l] || KIND[r.l[l]].jump || KIND[r.l[l]].slide; }).sort(function (a, b) { return (r.l[a] ? 5 : 0) + Math.abs(a - lane) - (r.l[b] ? 5 : 0) - Math.abs(b - lane); })[0]; if (best !== lane) return mv(best > lane ? 1 : -1); var k = r.l[lane]; if (k && d < v * .27 && d > 0) { if (KIND[k].jump) jump(); else if (sl <= 0) duck(); } }
      };
    }
  });
})();
