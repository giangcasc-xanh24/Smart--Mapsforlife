/* Gỡ Rối Phố Cổ: bãi xe nằm hai bên đường tàu. Bấm vào xe để xe chạy thẳng ra khỏi bãi, bị chặn thì húc nhẹ và mất một tim.
 * Từ ván 3 tàu hoả chạy ngang bãi theo giờ: chuông reo là phải chờ, xe nào muốn băng đường ray phải canh lúc tàu chưa tới.
 * Đề được xếp ngược (xe ra sau cùng đặt trước) nên lúc nào cũng có đường ra. */
(function () {
  'use strict';
  var C2 = ['oto_do', 'oto_xanh', 'taxi', 'oto_tim', 'oto_la', 'xe_may', 'xe_ga', 'xich_lo'], C3 = ['bus', 'bus_xanh', 'tai'], D = [[1, 0], [0, 1], [-1, 0], [0, -1]], PX = 97.3, PY = 90.2, RAIL = .5, SP = ['v/tau_dau_0', 'v/tau_dau_2', 'v/tau_toa_0', 'v/tau_toa_2'];
  C2.concat(C3).forEach(function (n) { for (var d = 0; d < 4; d++) SP.push('v/' + n + '_' + d); });
  var LV = [{ n: 6 }, { n: 9 }, { n: 12, time: 75, train: 13 }, { n: 15, time: 80, train: 12 }, { n: 17, time: 85, train: 11 }]; 
  // từ ván 6 tới 300: mỗi mươi ván thêm một luật bắt phải nghĩ trước nước sau. khoa: số xe bị khoá bánh; gap: xe cứu thương phải ra trong hạn; mot: chỉ một tim
  for (var i = 6; i <= 300; i++) {
    var L0 = { n: Math.min(21, 12 + i % 5 * 2 + Math.floor(i / 10)), time: 80 + (i % 5) * 5 - Math.min(5, Math.floor(i / 6)) * 3 - Math.min(9, Math.floor(i / 30)), train: Math.max(8, 12 - Math.floor(i / 8)) };
    if (i > 10 && i % 3 === 0) { L0.khoa = Math.min(4, 1 + Math.floor(i / 30)); L0.note = 'xe bị khoá bánh, cho xe giữ chìa cùng màu ra trước!'; }
    if (i > 15 && i % 4 === 2) { L0.gap = Math.max(10, 18 - Math.floor(i / 25)); L0.note = L0.khoa ? 'vừa có xe khoá, vừa có xe cứu thương!' : 'xe cứu thương đang vội, mở đường trước khi hết giờ!'; }
    if (i > 20 && i % 7 === 0) { L0.mot = 1; L0.note = 'chỉ có một tim, nhìn kỹ rồi hãy bấm!'; }
    LV.push(L0);
  }
  var MAU = ['#E5383B', '#1FA2FF', '#8B3FE8', '#12A150'];
  var W = 6, HH = 8;
  function cells(v) { var a = []; for (var k = 0; k < v.len; k++) a.push([v.x + (v.d % 2 ? 0 : k), v.y + (v.d % 2 ? k : 0)]); return a; }
  function ahead(v) { var a = [], d = D[v.d], c = cells(v), h = v.d === 0 || v.d === 1 ? c[c.length - 1] : c[0], x = h[0] + d[0], y = h[1] + d[1]; while (x >= 0 && y >= 0 && x < W && y < HH) { a.push([x, y]); x += d[0]; y += d[1]; } return a; }
  function grid(vs) { var g = {}; vs.forEach(function (v) { if (!v.out) cells(v).forEach(function (c) { g[c[0] + ',' + c[1]] = v; }); }); return g; }
  function blocker(v, vs) { var g = grid(vs), a = ahead(v); for (var i = 0; i < a.length; i++) { var b = g[a[i][0] + ',' + a[i][1]]; if (b && b !== v) return { v: b, k: i }; } return null; }
  function make(L, G) {
    var best = null;
    for (var t = 0; t < 40; t++) {
      var vs = [], miss = 0;
      while (vs.length < L.n && miss < 240) {
        var len = G.rnd() < .26 ? 3 : 2, d = G.int(0, 3), v = { len: len, d: d, x: G.int(0, W - (d % 2 ? 1 : len)), y: G.int(0, HH - (d % 2 ? len : 1)) }, g = grid(vs); if (d % 2 && v.y < 4 && v.y + len > 4) v.y = G.rnd() < .5 ? 4 - len : 4;
        if (cells(v).some(function (c) { return g[c[0] + ',' + c[1]]; }) || ahead(v).some(function (c) { return g[c[0] + ',' + c[1]]; })) { miss++; continue; }
        var own = {}; cells(v).forEach(function (c) { own[c[0] + ',' + c[1]] = 1; }); var bl = vs.filter(function (u) { return ahead(u).some(function (c) { return own[c[0] + ',' + c[1]]; }); }).length; if (!bl && vs.length > 2 && G.rnd() < .72 && miss < 160) { miss++; continue; }
        v.art = (len === 3 ? G.pickOf(C3) : G.pickOf(C2)); vs.push(v); miss = 0;
      }
      if (!best || vs.length > best.length) best = vs; if (best.length >= L.n) break;
    }
    return best;
  }
  X24Kit.start({
    id: 'go-ket', music: 'pho', name: 'Gỡ Rối Phố Cổ', title: 't/go_ket', scene: 'pho', cover: 'pho_bia', sprites: SP.concat(['i/tim', 'i/xe', 'i/dong_ho']), levels: LV,
    how: 'Bấm xe có đường trống phía trước để xe chạy ra. Bấm nhầm là mất tim.',
    steps: [{ ic: 'i/xe', t: 'Bấm vào xe, xe chạy thẳng theo mũi tên trên nóc' }, { ic: 'i/tim', t: 'Xe bị chặn phía trước mà bấm là mất một tim' }, { ic: 'i/chuong', t: 'Chuông reo là tàu sắp tới, xe băng đường ray phải chờ' }],
    shop: [{ id: 'bo_dam', name: 'Bộ đàm gỡ xe', icon: 'i/tim', desc: 'Mỗi ván có thêm 1 tim' }, { id: 'dong_ho_ga', name: 'Đồng hồ nhà ga', icon: 'i/dong_ho', desc: 'Ván tính giờ được thêm 20 giây' }, { id: 'ghi_tau', name: 'Cần gạt ghi', icon: 'i/chuong', desc: 'Tàu chạy thưa hơn một nửa' }],
    boosters: [{ id: 'cau', name: 'Cẩu xe', icon: 'i/set', desc: 'Cẩu một xe đang bị chặn đi luôn' }, { id: 'goi', name: 'Chỉ xe', icon: 'i/bong_den', desc: 'Chỉ ra những xe chạy được' }, { id: 'tim', name: 'Thêm tim', icon: 'i/tim', desc: 'Cộng một tim' }],
    cont: { id: 'tiep', name: 'Thêm 2 tim', icon: 'i/tim', desc: 'Sắp thông đường rồi! Lấy thêm 2 tim và 30 giây để gỡ nốt nhé.' },
    play: function (G, L, n) {
      var vs = make(L, G), hearts = (L.mot ? 1 : 3) + (G.own('bo_dam') ? 1 : 0), time = L.time ? L.time + (G.own('dong_ho_ga') ? 20 : 0) : 0, gapT = (L.train || 0) * (G.own('ghi_tau') ? 1.6 : 1), tr = { t: gapT * .75, dir: 0, x: null }, combo = 0, ct = 0, bell = 0, wrong = 0, crane = false, hint = 0, all = vs.length;
      // xe xếp sau ra trước, nên xe giữ chìa luôn lấy từ nhóm xếp sau xe bị khoá: đề nào cũng gỡ được
      for (var ki = 0, bu = G.shuffle(vs.map(function (_, i) { return i; }).slice(0, Math.floor(all * .55))); ki < (L.khoa || 0) && bu.length; ki++) { var a0 = bu.pop(), c0 = vs.filter(function (u, i) { return i > a0 && !u.chia && !u.khoa; }); if (!c0.length) continue; var kv = G.pickOf(c0); vs[a0].khoa = kv; kv.chia = MAU[ki]; vs[a0].mk = MAU[ki]; }
      var gap = null, gt = 0; if (L.gap) { var gi = Math.floor(all * (.35 + G.rnd() * .3)); gap = vs[gi]; gt = L.gap + (all - gi) * 1.6; gap.art = 'taxi'; if (gap.len > 2) { gap = vs.filter(function (v) { return v.len === 2; })[0]; gt = L.gap + all * 1.6; } if (gap) { gap.art = 'taxi'; gap.gap = 1; } }
      var kin = function (v) { return v.khoa && !v.khoa.out; };
      vs.forEach(function (v) { v.ox = v.oy = 0; v.s = 0; G.tween(v, { s: 1 }, .35, 'back', null, Math.random() * .3); });
      var px = function (x) { return 360 + (x - 3) * PX; }, py = function (y, up) { return G.H / 2 - (y - 4 + (up ? RAIL : -RAIL)) * PY; };
      var ctr = function (v) { return { x: px(v.x + (v.d % 2 ? .5 : v.len / 2)) + v.ox, y: py(v.y + (v.d % 2 ? v.len / 2 : .5), v.y > 3) + v.oy }; };
      var leftN = function () { return vs.filter(function (v) { return !v.out; }).length; };
      var cross = function (v) { return v.d === 1 && v.y < 4 || v.d === 3 && v.y > 3; }, danger = function () { return L.train && (tr.x != null || tr.t < .9); };
      function leave(v) {
        if (cross(v) && danger()) { v.bump = 1; G.snd('horn'); G.event('cho'); var w = ctr(v); G.say(w.x, w.y - 40, 'Chờ tàu qua đã!', { size: 40, col: '#FFD23F' }); G.tween(v, { oy: -D[v.d][1] * 12 }, .1, 'out', function () { G.tween(v, { oy: 0 }, .2, 'back', function () { v.bump = 0; }); }); return; }
        combo = ct > 0 ? combo + 1 : 1; ct = 2.2; if (combo > 2) { var w2 = ctr(v); G.say(w2.x, w2.y - 50, 'Thông ' + combo + ' xe liền!', { size: 36 + Math.min(combo, 8) * 3, col: '#FFD23F' }); if (L.time) time += 1; }
        var q0 = ctr(v); G.burst(q0.x - D[v.d][0] * 60, q0.y + D[v.d][1] * 60, ['#fff', '#D8DEE8'], 7); v.out = true; G.snd('go'); var d = D[v.d], p = ctr(v), done = function () { v.gone = true; };
        if (!d[0]) { var ry = G.H / 2 - d[1] * 5.32 * PY, dist = Math.abs(ry - p.y) / PY; G.tween(v, { oy: v.oy + ry - p.y }, .14 + dist * .055, 'in', function () { v.d = p.x > 360 ? 0 : 2; G.tween(v, { ox: v.ox + (v.d ? -1 : 1) * 620 }, .55, 'in', done); }); }
        else G.tween(v, { ox: v.ox + d[0] * 760 }, .75, 'in', done);
        if (!leftN()) G.wait(.7, function () { G.win(wrong === 0 ? 3 : wrong < 3 ? 2 : 1); });
      }
      function tap(v) {
        if (v.out || v.bump) return; if (crane) { crane = false; v.out = true; G.snd('pop', 6); G.tween(v, { oy: v.oy - 900, s: 1.25 }, .7, 'in', function () { v.gone = true; }); if (!leftN()) G.wait(.6, function () { G.win(2); }); return; }
        if (kin(v)) { v.bump = 1; G.snd('tick'); G.event('khoa'); var kq = ctr(v), kc = ctr(v.khoa); G.say(kq.x, kq.y - 40, 'Đang khoá!', { size: 38, col: '#FFD23F' }); G.burst(kc.x, kc.y, v.mk, 10); G.tween(v, { ox: 7 }, .05, 'out', function () { G.tween(v, { ox: 0 }, .16, 'back', function () { v.bump = 0; }); }); G.tween(v.khoa, { s: 1.12 }, .14, 'out', function () { G.tween(v.khoa, { s: 1 }, .2); }); return; }
        var b = blocker(v, vs); if (!b) return leave(v); var d = D[v.d], m = b.k + .22 + (cross(v) && (b.v.y > 3) !== (v.y > 3) ? 2 * RAIL : 0); combo = 0; v.bump = 1; G.snd('bump'); G.event('nham');
        G.tween(v, { ox: d[0] * m * PX, oy: -d[1] * m * PY }, .1 + b.k * .04, 'in', function () { G.shake(9); G.snd('horn'); var q = ctr(b.v); G.say(q.x, q.y - 40, 'Bíp bíp!', { size: 38, col: '#FFD23F' }); G.tween(b.v, { ox: d[0] * 9, oy: -d[1] * 9 }, .06, 'out', function () { G.tween(b.v, { ox: 0, oy: 0 }, .16); }); G.tween(v, { ox: 0, oy: 0 }, .25, 'out', function () { v.bump = 0; }); wrong++; if (--hearts <= 0) { hearts = 0; G.lose('Kẹt cứng rồi!'); } });
      }
      return {
        update: function (dt) { hint -= dt; ct -= dt; if (gap && !gap.out) { gt -= dt; if (gt <= 0) { gt = L.gap; var gq = ctr(gap); G.say(gq.x, gq.y - 50, 'Trễ mất rồi!', { size: 44, col: '#FF7FA8' }); G.snd('wrong'); G.shake(8); if (--hearts <= 0) { hearts = 0; G.lose('Xe cứu thương kẹt lâu quá!'); } } }
          if (L.train) { if (tr.x == null) { var o = tr.t; tr.t -= dt; if (tr.t < 3.2) { bell -= dt; if (bell <= 0) { bell = .5; G.snd('bell'); } if (o >= 3.2) G.say(360, G.H / 2 - 74, 'Tàu sắp tới!', { size: 50, col: '#FFD23F' }); } if (tr.t <= 0) { tr.x = tr.dir ? 1100 : -380; G.snd('train'); } }
            else { tr.x += (tr.dir ? -1 : 1) * 1150 * dt; G.shake(3); if (tr.dir ? tr.x < -1500 : tr.x > 2220) { tr.x = null; tr.t = gapT; tr.dir = 1 - tr.dir; } } }
          if (L.time) { time -= dt; if (time <= 0) { time = 0; G.lose('Hết giờ mất rồi!'); } } var h = [{ ic: 'i/tim', v: hearts, warn: hearts < 2 }, { ic: 'i/xe', v: leftN() + '/' + all }]; if (L.time) h.push({ ic: 'i/dong_ho', v: Math.ceil(time) + 's', warn: time < 12 }); if (gap && !gap.out) h.push({ ic: 'i/chuong', v: Math.ceil(gt) + 's', warn: gt < 6 }); G.hud(h); },
        draw: function (c) {
          G.scene('pho', 'nang', function (z) {   // nắng chiều xiên và viền tối nhẹ cho bãi xe có chiều sâu
            var q = z.createLinearGradient(0, G.H * .15, 720, G.H * .85); q.addColorStop(0, 'rgba(255,214,140,.26)'); q.addColorStop(.5, 'rgba(255,214,140,.04)'); q.addColorStop(1, 'rgba(40,40,110,.16)'); z.fillStyle = q; z.fillRect(0, 0, 720, G.H);
            [[-1, 0], [1, 0]].forEach(function (k) { var y0 = G.H / 2 + (k[0] < 0 ? -4 - RAIL : RAIL) * PY, h = 4 * PY; q = z.createLinearGradient(0, y0, 0, y0 + 26); q.addColorStop(0, 'rgba(40,36,60,.22)'); q.addColorStop(1, 'rgba(40,36,60,0)'); z.fillStyle = q; z.fillRect(360 - 3 * PX, y0, 6 * PX, 26); q = z.createLinearGradient(360 - 3 * PX, 0, 360 - 3 * PX + 22, 0); q.addColorStop(0, 'rgba(40,36,60,.18)'); q.addColorStop(1, 'rgba(40,36,60,0)'); z.fillStyle = q; z.fillRect(360 - 3 * PX, y0, 22, h); });
          }); if (L.train && (tr.x != null || tr.t < 3.2)) { var bl = Math.floor(G.t * 6) % 2; c.fillStyle = 'rgba(229,56,59,' + (bl ? .34 : .16) + ')'; c.fillRect(0, G.H / 2 - 34, 720, 68); [[24, -94], [694, 42]].forEach(function (q, k) { c.fillStyle = (bl + k) % 2 ? 'rgba(255,60,50,.55)' : 'rgba(255,210,60,.35)'; c.beginPath(); c.arc(q[0], G.H / 2 + q[1], 34, 0, 7); c.fill(); }); }
          vs.filter(function (v) { return !v.gone; }).sort(function (a, b) { return ctr(a).y - ctr(b).y; }).forEach(function (v) {
            var p = ctr(v), w = v.len * 93, on = (hint > 0 && !v.out && !kin(v) && !blocker(v, vs)), y = on ? -Math.abs(Math.sin(G.t * 6)) * 12 : 0;
            var th = /^xe_/.test(v.art) ? 17 : v.art === 'xich_lo' ? 30 : 37, ln = v.len * 41 - (th < 37 ? 14 : 4);   // bóng đổ ôm theo dáng xe
            if (v.gap && !v.out) { c.strokeStyle = Math.floor(G.t * 5) % 2 ? '#FF3B3B' : '#2F8BFF'; c.lineWidth = 6; c.beginPath(); c.roundRect(p.x - (v.d % 2 ? 44 : ln + 6), p.y - (v.d % 2 ? ln + 6 : 44), v.d % 2 ? 88 : ln * 2 + 12, v.d % 2 ? ln * 2 + 12 : 88, 24); c.stroke(); }
            c.fillStyle = 'rgba(28,30,44,.2)'; c.beginPath(); if (v.d % 2) c.roundRect(p.x - th + 12, p.y - ln + 15, th * 2, ln * 2, 22); else c.roundRect(p.x - ln * 1.05 + 9, p.y - th * .5 + 11, ln * 2.1, th * 1.45, 22); c.fill();
            c.fillStyle = 'rgba(28,30,44,.24)'; c.beginPath(); if (v.d % 2) c.roundRect(p.x - th + 7, p.y - ln + 9, th * 2, ln * 2, 18); else c.roundRect(p.x - ln * 1.08 + 5, p.y - th * .55 + 6, ln * 2.16, th * 1.5, 18); c.fill();
            if (on) { c.strokeStyle = '#FFD23F'; c.lineWidth = 7; c.stroke(); } G.img('v/' + v.art + '_' + v.d, p.x, p.y + y, G.size('v/' + v.art + '_' + v.d).width / 448 * 312 * v.s); if (kin(v)) khoa(G, p.x, p.y - 6 + y, v.mk, 0); else { arrow(c, p.x, p.y - 12 + y, v.d, v.s, crane); if (v.chia && !v.out) khoa(G, p.x + (v.d % 2 ? 30 : 46), p.y - (v.d % 2 ? 52 : 34) + y, v.chia, 1); }
          });
          if (tr.x != null) for (var k = 4; k >= 0; k--) { var tx = tr.x + (tr.dir ? 1 : -1) * k * 262; if (tx > -200 && tx < 920) { c.fillStyle = 'rgba(40,36,70,.25)'; c.fillRect(tx - 124, G.H / 2 - 20, 252, 62); G.img('v/' + (k ? 'tau_toa' : 'tau_dau') + (tr.dir ? '_2' : '_0'), tx, G.H / 2 - 4 + Math.sin(G.t * 30 + k) * 1.2, 264); } }
          if (crane) G.text('Bấm vào xe muốn cẩu', 360, G.bot - 24, 40, '#FFD23F', '#4A1590');
        },
        down: function (x, y) { var b = null, bd = 1e9; vs.forEach(function (v) { if (v.out) return; var hw = (v.d % 2 ? 1 : v.len) * PX / 2, hh = (v.d % 2 ? v.len : 1) * PY / 2, p = ctr(v), dx = Math.max(0, Math.abs(x - p.x) - hw), dy = Math.max(0, Math.abs(y - p.y + 4) - hh), d = Math.hypot(dx, dy); if (d < bd) { bd = d; b = v; } }); if (b && bd < 22) tap(b); },
        use: function (id) { if (id === 'tim') { hearts++; G.say(150, G.top + 40, '+1 tim', { col: '#FF7FA8', size: 54 }); } if (id === 'goi') hint = 5; if (id === 'cau') { crane = true; } return true; },
        guide: function () { if (crane) return null; var f = vs.filter(function (v) { return !v.out && !v.bump && !kin(v) && !blocker(v, vs) && !(cross(v) && danger()); })[0]; if (!f) return null; var p = ctr(f); return { x: p.x + 6, y: p.y + 4, text: all === leftN() ? 'Trước mũi xe này không vướng gì. Bấm vào xe để xe chạy ra!' : n === 1 ? 'Đường mở rồi, tới lượt xe này!' : 'Nhìn mũi tên trên nóc, chọn xe có đường trống' }; },
        cont: function () { hearts = 2; if (L.time) time += 30; },
        bot: function () { if (G.busy()) return; var f = vs.filter(function (v) { return !v.out && !v.bump && !kin(v) && !blocker(v, vs) && !(cross(v) && danger()); }).sort(function (a, b) { return (b.gap || 0) - (a.gap || 0); })[0]; if (f) tap(f); }
      };
    }
  });
  /** Ổ khoá trên xe bị khoá bánh, chìa cùng màu trên xe phải ra trước. */
  function khoa(G, x, y, col, key) {
    G.cached('kh' + col + key, x - 32, y - 32, 64, 64, function (z) {
      z.shadowColor = 'rgba(20,16,50,.45)'; z.shadowBlur = 6; z.shadowOffsetY = 3; z.fillStyle = '#fff'; z.beginPath(); z.arc(32, 32, key ? 21 : 26, 0, 7); z.fill(); z.shadowColor = 'transparent'; z.fillStyle = col; z.beginPath(); z.arc(32, 32, key ? 17 : 22, 0, 7); z.fill(); z.strokeStyle = z.fillStyle = '#fff'; z.lineCap = z.lineJoin = 'round';
      if (key) { z.lineWidth = 4; z.beginPath(); z.arc(26, 32, 5.5, 0, 7); z.moveTo(32, 32); z.lineTo(43, 32); z.moveTo(39, 32); z.lineTo(39, 37); z.stroke(); } else { z.lineWidth = 4; z.beginPath(); z.arc(32, 27, 6.5, Math.PI, 0); z.lineTo(38.5, 32); z.moveTo(25.5, 27); z.lineTo(25.5, 32); z.stroke(); z.beginPath(); z.roundRect(21, 30, 22, 16, 4); z.fill(); z.fillStyle = col; z.beginPath(); z.arc(32, 38, 2.8, 0, 7); z.fill(); }
    });
  }
  function arrow(c, x, y, d, s, k) {   // mũi tên như vạch sơn chỉ hướng
    c.save(); c.translate(x, y); c.rotate([0, -Math.PI / 2, Math.PI, Math.PI / 2][d]); c.scale(s, s); c.lineJoin = c.lineCap = 'round'; c.beginPath(); c.moveTo(-15, 0); c.lineTo(13, 0); c.moveTo(2, -11); c.lineTo(14, 0); c.lineTo(2, 11);
    c.strokeStyle = 'rgba(24,30,58,.85)'; c.lineWidth = 13; c.stroke(); c.strokeStyle = k ? '#FFD23F' : '#fff'; c.lineWidth = 6.5; c.stroke(); c.restore();
  }
})();
