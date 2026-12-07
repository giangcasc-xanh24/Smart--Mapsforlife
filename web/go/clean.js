/* Xanh24 Go! — xoá chữ có sẵn trong ảnh gốc (chạy trong trình duyệt, không cần máy chủ).
 *
 * Quy trình cho từng khối chữ mà bước "đọc thiết kế" tìm được:
 *   1) mặt nạ nét chữ: điểm ảnh GẦN MÀU CHỮ và nằm sát một cạnh rõ (nét chữ có cạnh sắc; vùng nền mịn cùng màu thì không có) → nở nhẹ để ăn cả viền/bóng đổ;
 *   2) vá lại bằng nội suy đa tầng (push-pull) từ điểm ảnh xung quanh, rồi hoà viền mềm và thêm hạt mịn để không bị "bệt";
 *   3) trả về khung chữ khít (theo mặt nạ thật) để dàn chữ mới đúng chỗ.
 * Giới hạn: chữ nằm trên nền phẳng/chuyển sắc cho kết quả sạch; chữ đè lên ảnh chụp nhiều chi tiết chỉ vá được tương đối.
 */
(function (root) {
  "use strict";
  var clamp = function (x, a, b) { return Math.max(a, Math.min(b, x)); };
  var api = {};

  function hex2rgb(h) { var n = parseInt(String(h || "#ffffff").slice(1), 16); if (isNaN(n)) n = 0xffffff; return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  function rgb2hex(r, g, b) { return "#" + [r, g, b].map(function (v) { return clamp(Math.round(v), 0, 255).toString(16).padStart(2, "0"); }).join(""); }
  function px(b, W, H, grow) {
    var gx = grow ? Math.max(grow.min, grow.f * b[2] * W) : 0, gy = grow ? Math.max(grow.min, grow.f * b[3] * H) : 0;
    var x0 = clamp(Math.floor(b[0] * W - gx), 0, W - 1), y0 = clamp(Math.floor(b[1] * H - gy), 0, H - 1);
    var x1 = clamp(Math.ceil((b[0] + b[2]) * W + gx), x0 + 1, W), y1 = clamp(Math.ceil((b[1] + b[3]) * H + gy), y0 + 1, H);
    return [x0, y0, x1, y1];
  }

  /* màu chữ: 2 cụm màu trong khung, chữ = cụm ÍT điểm hơn (chữ chiếm ít diện tích hơn nền) */
  api.guessColor = function (id, W, H, box) {
    var r = px(box, W, H), d = id.data, pts = [];
    for (var y = r[1]; y < r[3]; y++) for (var x = r[0]; x < r[2]; x++) { var i = (y * W + x) * 4; pts.push(d[i], d[i + 1], d[i + 2]); }
    var n = pts.length / 3; if (n < 4) return "#ffffff";
    var lo = [255, 255, 255], hi = [0, 0, 0], L = function (a, o) { return a[o] * .3 + a[o + 1] * .59 + a[o + 2] * .11; };
    var mn = 1e9, mx = -1, ia = 0, ib = 0;
    for (var k = 0; k < n; k++) { var l = L(pts, k * 3); if (l < mn) { mn = l; ia = k; } if (l > mx) { mx = l; ib = k; } }
    var c1 = [pts[ia * 3], pts[ia * 3 + 1], pts[ia * 3 + 2]], c2 = [pts[ib * 3], pts[ib * 3 + 1], pts[ib * 3 + 2]];
    for (var it = 0; it < 6; it++) {
      var s1 = [0, 0, 0], s2 = [0, 0, 0], n1 = 0, n2 = 0;
      for (var j = 0; j < n; j++) {
        var p0 = pts[j * 3], p1 = pts[j * 3 + 1], p2 = pts[j * 3 + 2];
        var da = (p0 - c1[0]) * (p0 - c1[0]) + (p1 - c1[1]) * (p1 - c1[1]) + (p2 - c1[2]) * (p2 - c1[2]);
        var db = (p0 - c2[0]) * (p0 - c2[0]) + (p1 - c2[1]) * (p1 - c2[1]) + (p2 - c2[2]) * (p2 - c2[2]);
        if (da <= db) { s1[0] += p0; s1[1] += p1; s1[2] += p2; n1++; } else { s2[0] += p0; s2[1] += p1; s2[2] += p2; n2++; }
      }
      if (n1) c1 = [s1[0] / n1, s1[1] / n1, s1[2] / n1]; if (n2) c2 = [s2[0] / n2, s2[1] / n2, s2[2] / n2];
      if (it === 5) { var t = n1 < n2 ? c1 : c2; return rgb2hex(t[0], t[1], t[2]); }
    }
    return "#ffffff";
  };

  /* mặt nạ nét chữ cho 1 khối; ghi vào mask chung (1 = cần xoá). Trả về khung khít (tỉ lệ) hoặc null. */
  api.blockMask = function (id, W, H, b, mask) {
    var mode = b.erase === "area" ? "area" : "text", e = px(b.box, W, H, { f: .06, min: 6 }), x0 = e[0], y0 = e[1], w = e[2] - x0, h = e[3] - y0;
    var lineH = b.box[3] * H / Math.max(1, b.lines || 1), d = id.data, tight = [1e9, 1e9, -1, -1];
    function mark(x, y) { mask[y * W + x] = 1; if (x < tight[0]) tight[0] = x; if (y < tight[1]) tight[1] = y; if (x > tight[2]) tight[2] = x; if (y > tight[3]) tight[3] = y; }
    if (mode === "area") {
      var a = px(b.box, W, H, { f: .02, min: 3 }); for (var y = a[1]; y < a[3]; y++) for (var x = a[0]; x < a[2]; x++) mark(x, y);
      return [tight[0] / W, tight[1] / H, (tight[2] - tight[0] + 1) / W, (tight[3] - tight[1] + 1) / H];
    }
    var C = hex2rgb(b.color), L = new Float32Array(w * h), dist = new Float32Array(w * h), i, x2, y2;
    for (y2 = 0; y2 < h; y2++) for (x2 = 0; x2 < w; x2++) {
      i = ((y0 + y2) * W + x0 + x2) * 4; var r = d[i], g = d[i + 1], bb = d[i + 2];
      L[y2 * w + x2] = (r * .2126 + g * .7152 + bb * .0722) / 255;
      dist[y2 * w + x2] = Math.sqrt((r - C[0]) * (r - C[0]) + (g - C[1]) * (g - C[1]) + (bb - C[2]) * (bb - C[2]));
    }
    // ngưỡng Otsu trên khoảng cách tới màu chữ, kẹp trong [34,110]
    var hist = new Float32Array(256), tot = 0; for (i = 0; i < dist.length; i++) { hist[Math.min(255, dist[i] | 0)]++; tot++; }
    var sumAll = 0; for (i = 0; i < 256; i++) sumAll += i * hist[i];
    var wB = 0, sumB = 0, best = -1, T = 60;
    for (i = 0; i < 256; i++) { wB += hist[i]; if (!wB) continue; var wF = tot - wB; if (!wF) break; sumB += i * hist[i]; var mB = sumB / wB, mF = (sumAll - sumB) / wF, v = wB * wF * (mB - mF) * (mB - mF); if (v > best) { best = v; T = i; } }
    T = clamp(T, 34, 110);
    // cạnh: Sobel trên độ sáng
    var E = new Uint8Array(w * h), G = new Float32Array(w * h), gs = [];
    for (y2 = 1; y2 < h - 1; y2++) for (x2 = 1; x2 < w - 1; x2++) {
      var k0 = y2 * w + x2, gx = (L[k0 - w + 1] + 2 * L[k0 + 1] + L[k0 + w + 1]) - (L[k0 - w - 1] + 2 * L[k0 - 1] + L[k0 + w - 1]),
          gy = (L[k0 + w - 1] + 2 * L[k0 + w] + L[k0 + w + 1]) - (L[k0 - w - 1] + 2 * L[k0 - w] + L[k0 - w + 1]);
      G[k0] = Math.sqrt(gx * gx + gy * gy) / 4;
    }
    for (i = 0; i < G.length; i++) if (G[i] > .01) gs.push(G[i]);
    gs.sort(function (a, b) { return a - b; });
    // chỉ tính cạnh SẮC (nét chữ); cạnh mềm của ảnh chụp (viền cốc, chuyển sắc) nằm dưới ngưỡng
    var tau = clamp(gs.length ? gs[Math.floor(gs.length * .95)] * .12 : .05, .045, .1);
    for (i = 0; i < G.length; i++) E[i] = G[i] > tau ? 1 : 0;
    var s = Math.max(2, Math.round(lineH * .085)), near = boxDilate(E, w, h, s);
    // điểm chữ = gần màu chữ ∧ sát cạnh rõ ∧ nằm trong khung AI (nới nhẹ)
    var inner = px(b.box, W, H, { f: .035, min: 4 }), S = new Uint8Array(w * h), cnt = 0;
    for (y2 = 0; y2 < h; y2++) for (x2 = 0; x2 < w; x2++) {
      var gxp = x0 + x2, gyp = y0 + y2; if (gxp < inner[0] || gxp >= inner[2] || gyp < inner[1] || gyp >= inner[3]) continue;
      k0 = y2 * w + x2; if (dist[k0] < T && near[k0]) { S[k0] = 1; cnt++; }
    }
    if (!cnt) return null;
    // đóng lỗ nhỏ rồi nở để ăn cả viền răng cưa/bóng đổ
    S = boxDilate(boxErode(boxDilate(S, w, h, 1), w, h, 1), w, h, 0);
    S = boxDilate(S, w, h, clamp(Math.round(lineH * (b.shadow ? .12 : .055)), 2, 20));
    for (y2 = 0; y2 < h; y2++) for (x2 = 0; x2 < w; x2++) if (S[y2 * w + x2]) mark(x0 + x2, y0 + y2);
    if (tight[2] < 0) return null;
    return [tight[0] / W, tight[1] / H, (tight[2] - tight[0] + 1) / W, (tight[3] - tight[1] + 1) / H];
  };
  function boxDilate(A, w, h, r) {
    if (r <= 0) return A; var T = new Uint8Array(w * h), O = new Uint8Array(w * h), x, y, k, a;
    for (y = 0; y < h; y++) { var run = 0; for (x = 0; x < w; x++) { if (A[y * w + x]) run = r + 1; T[y * w + x] = run > 0 ? 1 : 0; run--; } run = 0; for (x = w - 1; x >= 0; x--) { if (A[y * w + x]) run = r + 1; if (run > 0) T[y * w + x] = 1; run--; } }
    for (x = 0; x < w; x++) { var r2 = 0; for (y = 0; y < h; y++) { if (T[y * w + x]) r2 = r + 1; O[y * w + x] = r2 > 0 ? 1 : 0; r2--; } r2 = 0; for (y = h - 1; y >= 0; y--) { if (T[y * w + x]) r2 = r + 1; if (r2 > 0) O[y * w + x] = 1; r2--; } }
    return O;
  }
  function boxErode(A, w, h, r) { var N = new Uint8Array(w * h); for (var i = 0; i < N.length; i++) N[i] = A[i] ? 0 : 1; var D = boxDilate(N, w, h, r), O = new Uint8Array(w * h); for (i = 0; i < O.length; i++) O[i] = D[i] ? 0 : 1; return O; }

  /* vá: nội suy đa tầng (push-pull) trên điểm ảnh đã biết, hoà viền mềm, thêm hạt mịn khớp độ nhiễu xung quanh */
  api.inpaint = function (id, W, H, mask, opt) {
    opt = opt || {}; var d = id.data, n = W * H, lv = [], k, i;
    var c0 = new Float32Array(n * 3), a0 = new Float32Array(n);
    for (i = 0; i < n; i++) if (!mask[i]) { a0[i] = 1; c0[i * 3] = d[i * 4]; c0[i * 3 + 1] = d[i * 4 + 1]; c0[i * 3 + 2] = d[i * 4 + 2]; }
    lv.push({ w: W, h: H, c: c0, a: a0 });
    while (lv[lv.length - 1].w > 2 && lv[lv.length - 1].h > 2) {
      var p = lv[lv.length - 1], w2 = Math.ceil(p.w / 2), h2 = Math.ceil(p.h / 2), c = new Float32Array(w2 * h2 * 3), a = new Float32Array(w2 * h2);
      for (var y = 0; y < p.h; y++) for (var x = 0; x < p.w; x++) {
        var s = y * p.w + x, t = ((y >> 1) * w2 + (x >> 1)), al = p.a[s]; if (!al) continue;
        c[t * 3] += p.c[s * 3] * al; c[t * 3 + 1] += p.c[s * 3 + 1] * al; c[t * 3 + 2] += p.c[s * 3 + 2] * al; a[t] += al;
      }
      for (i = 0; i < w2 * h2; i++) if (a[i] > 0) { c[i * 3] /= a[i]; c[i * 3 + 1] /= a[i]; c[i * 3 + 2] /= a[i]; a[i] = Math.min(1, a[i] / 4); }
      lv.push({ w: w2, h: h2, c: c, a: a });
    }
    for (k = lv.length - 2; k >= 0; k--) {
      var f = lv[k], co = lv[k + 1];
      for (var yy = 0; yy < f.h; yy++) for (var xx = 0; xx < f.w; xx++) {
        var si = yy * f.w + xx, al2 = f.a[si]; if (al2 >= 1) continue;
        var u = clamp((xx + .5) / 2 - .5, 0, co.w - 1), v = clamp((yy + .5) / 2 - .5, 0, co.h - 1), ux = Math.floor(u), vy = Math.floor(v), fx = u - ux, fy = v - vy, ux1 = Math.min(co.w - 1, ux + 1), vy1 = Math.min(co.h - 1, vy + 1);
        var q00 = vy * co.w + ux, q10 = vy * co.w + ux1, q01 = vy1 * co.w + ux, q11 = vy1 * co.w + ux1;
        var ws = [(1 - fx) * (1 - fy) * (co.a[q00] > 0 ? 1 : 0.001), fx * (1 - fy) * (co.a[q10] > 0 ? 1 : 0.001), (1 - fx) * fy * (co.a[q01] > 0 ? 1 : 0.001), fx * fy * (co.a[q11] > 0 ? 1 : 0.001)], qs = [q00, q10, q01, q11], sw = ws[0] + ws[1] + ws[2] + ws[3];
        for (var ch = 0; ch < 3; ch++) {
          var val = 0; for (var z = 0; z < 4; z++) val += co.c[qs[z] * 3 + ch] * ws[z]; val /= sw;
          f.c[si * 3 + ch] = f.c[si * 3 + ch] * al2 + val * (1 - al2);
        }
        f.a[si] = 1;
      }
    }
    var base = lv[0], soft = featherMask(mask, W, H, 1.5), seed = 12345, grain = clamp(opt.grain == null ? estimateNoise(d, W, H, mask) : opt.grain, 0, 4);
    function rnd() { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296 - .5; }
    for (i = 0; i < n; i++) {
      var m = soft[i]; if (m <= 0) continue;
      var nz = grain ? (rnd() + rnd()) * grain : 0;
      d[i * 4] = clamp(d[i * 4] * (1 - m) + (base.c[i * 3] + nz) * m, 0, 255);
      d[i * 4 + 1] = clamp(d[i * 4 + 1] * (1 - m) + (base.c[i * 3 + 1] + nz) * m, 0, 255);
      d[i * 4 + 2] = clamp(d[i * 4 + 2] * (1 - m) + (base.c[i * 3 + 2] + nz) * m, 0, 255);
    }
    return id;
  };
  function featherMask(mask, W, H, r) {
    var n = W * H, f = new Float32Array(n), i; for (i = 0; i < n; i++) f[i] = mask[i] ? 1 : 0;
    var rr = Math.max(1, Math.round(r)), t = new Float32Array(n), x, y, acc, k;
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) { acc = 0; for (k = -rr; k <= rr; k++) acc += f[y * W + clamp(x + k, 0, W - 1)]; t[y * W + x] = acc / (2 * rr + 1); }
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) { acc = 0; for (k = -rr; k <= rr; k++) acc += t[clamp(y + k, 0, H - 1) * W + x]; f[y * W + x] = acc / (2 * rr + 1); }
    for (i = 0; i < n; i++) f[i] = mask[i] ? 1 : Math.min(1, f[i] * 1.4);
    return f;
  }
  function estimateNoise(d, W, H, mask) { // độ lệch chuẩn cao tần của điểm ảnh đã biết → hạt khớp ảnh
    var s = 0, c = 0, step = Math.max(1, Math.floor(Math.sqrt(W * H / 6000)));
    for (var y = 1; y < H - 1; y += step) for (var x = 1; x < W - 1; x += step) {
      var i = y * W + x; if (mask[i] || mask[i - 1] || mask[i + 1] || mask[i - W] || mask[i + W]) continue;
      var l = d[i * 4 + 1], v = l - (d[(i - 1) * 4 + 1] + d[(i + 1) * 4 + 1] + d[(i - W) * 4 + 1] + d[(i + W) * 4 + 1]) / 4; s += v * v; c++;
    }
    return c ? Math.min(3, Math.sqrt(s / c) * .55) : 0;
  }

  /* xoá các khối chữ (erase !== false) khỏi ảnh. Trả về {canvas, tight:{id:[x,y,w,h]}, masked:phần trăm diện tích đã vá} */
  api.clean = function (img, blocks, opt) {
    opt = opt || {};
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height, k = Math.min(1, (opt.maxSide || 1920) / Math.max(iw, ih)), W = Math.round(iw * k), H = Math.round(ih * k);
    var cv = document.createElement("canvas"); cv.width = W; cv.height = H; var ctx = cv.getContext("2d", { willReadFrequently: true });
    ctx.imageSmoothingQuality = "high"; ctx.drawImage(img, 0, 0, W, H);
    var id = ctx.getImageData(0, 0, W, H), mask = new Uint8Array(W * H), tight = {}, any = false;
    var src = new Uint8ClampedArray(id.data);               // đo trên ảnh gốc, không phải ảnh đã vá dở
    var probe = { data: src };
    (blocks || []).forEach(function (b) {
      if (b.erase === false || !b.box) return;
      var tb = api.blockMask(probe, W, H, b, mask); if (tb) { tight[b.id] = tb; any = true; }
    });
    if (!any) return { canvas: cv, tight: tight, masked: 0 };
    var cnt = 0; for (var i = 0; i < mask.length; i++) cnt += mask[i];
    api.inpaint(id, W, H, mask, opt); ctx.putImageData(id, 0, 0);
    return { canvas: cv, tight: tight, masked: cnt / (W * H) };
  };
  api.toBlobUnder = function (cv, maxBytes) {
    return new Promise(function (res) {
      var q = .92, w = cv.width, h = cv.height, c = cv;
      (function go() {
        c.toBlob(function (bl) {
          if (bl.size > maxBytes && q > .5) { q -= .08; return go(); }
          if (bl.size > maxBytes) { var c2 = document.createElement("canvas"); c2.width = Math.round(w * .85); c2.height = Math.round(h * .85); c2.getContext("2d").drawImage(c, 0, 0, c2.width, c2.height); c = c2; w = c2.width; h = c2.height; q = .85; return go(); }
          res({ blob: bl, w: w, h: h });
        }, "image/webp", q);
      })();
    });
  };
  root.X24C = api;
})(typeof window !== "undefined" ? window : this);
