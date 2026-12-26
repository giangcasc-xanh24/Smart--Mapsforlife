/* Luồng riêng (Web Worker) chạy AI ngay trên máy: rút dấu giọng và tìm khuôn mặt. Không gửi gì lên mạng.
 * Nhận {id, k: "voice", pcm: Float32Array 16 kHz} → {id, v: Float32Array(192)};  {id, k: "face", rgba, w, h} → {id, v: [{x, y, w, h, s, p: [[x, y] × 5]}]};  {id, k: "load", what}.
 * Phần giọng là bản chép của Fbank/Voice.embed trong android/mai/.../Voice.kt: sửa bên này thì sửa cả bên kia, dấu giọng hai nơi phải tính giống nhau. */
"use strict";
var DIR = "/vendor/x24-ai/", V = "?v=1", boot = null, SES = {};
importScripts(DIR + "ort.wasm.min.js" + V);

/** Tệp AI 11 MB: giữ hẳn trên máy (đổi V là tải bản mới), để câu nói đầu tiên sau khi mở app kịp so giọng. Tên kho không bắt đầu bằng "x24-" vì sw.js dọn các kho tên ấy. */
function get(n) {
  var url = DIR + n + V, open = self.caches ? caches.open("mai-giong-1").catch(function () { return null; }) : Promise.resolve(null);
  return open.then(function (c) {
    return (c ? c.match(url) : Promise.resolve(null)).catch(function () { return null; }).then(function (hit) {
      return hit || fetch(url).then(function (r) { if (!r.ok) throw new Error("tai " + r.status); if (c) c.put(url, r.clone()).catch(function () {}); return r; });
    });
  }).then(function (r) { return r.arrayBuffer(); });
}
function start() {
  if (!boot) boot = get("ort.wasm.gz.bin").then(function (b) { return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer(); }).then(function (w) {
    ort.env.wasm.numThreads = 1; ort.env.wasm.wasmBinary = w; ort.env.wasm.wasmPaths = {mjs: new URL(DIR + "ort-wasm-simd-threaded.mjs", self.location.origin).href};
  }).catch(function (e) { boot = null; throw e; });
  return boot;
}
function model(k) {
  if (!SES[k]) SES[k] = Promise.all([start()].concat((k === "voice" ? ["giong.0.bin", "giong.1.bin", "giong.2.bin"] : ["mat.bin"]).map(get))).then(function (r) {
    var p = r.slice(1), n = p.reduce(function (s, x) { return s + x.byteLength; }, 0), b = new Uint8Array(n), at = 0; p.forEach(function (x) { b.set(new Uint8Array(x), at); at += x.byteLength; });
    return ort.InferenceSession.create(b, {executionProviders: ["wasm"]});
  }).catch(function (e) { delete SES[k]; throw e; });
  return SES[k];
}

// ---------------------------------------------------------------- giọng
var BINS = 80, FR = 300, N = 512, LEN = 400, STEP = 160;
var mel = function (f) { return 1127 * Math.log(1 + f / 700); };
var WIN = Float64Array.from({length: LEN}, function (_, i) { return Math.pow(0.5 - 0.5 * Math.cos(2 * Math.PI * i / (LEN - 1)), 0.85); });
var BANK = (function () {
  var lo = mel(20), d = (mel(8000) - lo) / (BINS + 1);
  return Array.from({length: BINS}, function (_, b) { var l = lo + b * d, c = l + d, r = c + d; return Float64Array.from({length: N / 2}, function (_, i) { var m = mel(i * 16000 / N); return m <= l || m >= r ? 0 : m <= c ? (m - l) / d : (r - m) / d; }); });
})();
function fft(re, im) {
  for (var i = 1, j = 0; i < N; i++) { var bit = N >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) { var a = re[i]; re[i] = re[j]; re[j] = a; a = im[i]; im[i] = im[j]; im[j] = a; } }
  for (var len = 2; len <= N; len *= 2) { var h = len / 2; for (var k = 0; k < h; k++) { var c = Math.cos(-2 * Math.PI * k / len), s = Math.sin(-2 * Math.PI * k / len);
    for (var p = k; p < N; p += len) { var u = p + h, x = re[u] * c - im[u] * s, y = re[u] * s + im[u] * c; re[u] = re[p] - x; im[u] = im[p] - y; re[p] += x; im[p] += y; } } }
}
function features(x) {
  var n = x.length < LEN ? 0 : 1 + Math.floor((x.length - LEN) / STEP), out = [];
  for (var k = 0; k < n; k++) {
    var re = new Float64Array(N), im = new Float64Array(N), dc = 0, i;
    for (i = 0; i < LEN; i++) { re[i] = x[k * STEP + i]; dc += re[i]; } dc /= LEN;
    for (i = 0; i < LEN; i++) re[i] -= dc;
    for (i = LEN - 1; i > 0; i--) re[i] -= 0.97 * re[i - 1]; re[0] -= 0.97 * re[0];
    for (i = 0; i < LEN; i++) re[i] *= WIN[i];
    fft(re, im);
    out.push(Float32Array.from(BANK, function (w) { var s = 0; for (var i = 0; i < N / 2; i++) if (w[i]) s += w[i] * (re[i] * re[i] + im[i] * im[i]); return Math.log(Math.max(s, 1.1920929e-7)); }));
  }
  return out;
}
function windows(n) {
  if (n <= FR) return [Array.from({length: FR}, function (_, i) { return i % n; })];
  var k = Math.min(3, 1 + Math.floor((n - FR + 149) / 150));
  return Array.from({length: k}, function (_, j) { var a = Math.floor((n - FR) * j / (k - 1)); return Array.from({length: FR}, function (_, i) { return a + i; }); });
}
function unit(v) { var s = 0; v.forEach(function (x) { s += x * x; }); s = Math.max(Math.sqrt(s), 1e-9); return v.map(function (x) { return x / s; }); }
async function voice(pcm) {
  var ses = await model("voice"), f = features(pcm); if (!f.length) throw new Error("ngan");
  var sum = new Float32Array(192), ws = windows(f.length);
  for (var w of ws) {
    var m = new Float64Array(BINS), t = new Float32Array(FR * BINS), i, b;
    for (i of w) for (b = 0; b < BINS; b++) m[b] += f[i][b];
    for (i = 0; i < FR; i++) for (b = 0; b < BINS; b++) t[i * BINS + b] = f[w[i]][b] - m[b] / FR;
    var r = await ses.run({[ses.inputNames[0]]: new ort.Tensor("float32", t, [1, FR, BINS])});
    unit(r[ses.outputNames[0]].data).forEach(function (x, i) { sum[i] += x; });
  }
  return unit(sum);
}

// ---------------------------------------------------------------- khuôn mặt (YuNet, ảnh 640 × 640, BGR)
var S = 640;
async function face(rgba, w, h) {
  var ses = await model("face"), t = new Float32Array(3 * S * S), n = S * S, x, y;
  for (y = 0; y < Math.min(h, S); y++) for (x = 0; x < Math.min(w, S); x++) { var a = (y * w + x) * 4, o = y * S + x; t[o] = rgba[a + 2]; t[n + o] = rgba[a + 1]; t[2 * n + o] = rgba[a]; }
  var r = await ses.run({[ses.inputNames[0]]: new ort.Tensor("float32", t, [1, 3, S, S])}), got = [];
  [8, 16, 32].forEach(function (d) {
    var c = r["cls_" + d].data, ob = r["obj_" + d].data, bb = r["bbox_" + d].data, kp = r["kps_" + d].data, cols = S / d;
    for (var i = 0; i < c.length; i++) {
      var s = Math.sqrt(Math.min(1, Math.max(0, c[i])) * Math.min(1, Math.max(0, ob[i]))); if (s < 0.75) continue;
      var cx = i % cols, cy = Math.floor(i / cols), bw = Math.exp(bb[i * 4 + 2]) * d, bh = Math.exp(bb[i * 4 + 3]) * d, p = [];
      for (var k = 0; k < 5; k++) p.push([(kp[i * 10 + 2 * k] + cx) * d, (kp[i * 10 + 2 * k + 1] + cy) * d]);
      got.push({x: (cx + bb[i * 4]) * d - bw / 2, y: (cy + bb[i * 4 + 1]) * d - bh / 2, w: bw, h: bh, s: s, p: p});
    }
  });
  got.sort(function (a, b) { return b.s - a.s; });
  return got.filter(function (f, i) { return !got.slice(0, i).some(function (g) { var ix = Math.max(0, Math.min(f.x + f.w, g.x + g.w) - Math.max(f.x, g.x)), iy = Math.max(0, Math.min(f.y + f.h, g.y + g.h) - Math.max(f.y, g.y)), u = ix * iy; return u / (f.w * f.h + g.w * g.h - u) > 0.3; }); });
}

var line = Promise.resolve();
self.onmessage = function (e) {
  var m = e.data;
  line = line.then(function () { return m.k === "voice" ? voice(m.pcm) : m.k === "face" ? face(m.rgba, m.w, m.h) : model(m.what).then(function () { return true; }); })
    .then(function (v) { self.postMessage({id: m.id, v: v}); }, function (er) { self.postMessage({id: m.id, err: String(er && er.message || er)}); });
};
