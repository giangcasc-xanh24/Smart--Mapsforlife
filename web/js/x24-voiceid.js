/* Mai nhận ra giọng chủ tài khoản trên web và app Xanh24 Go! (Giang 26/12/2026). Cùng cách làm với app Cho ông bà (Voice.kt): dấu giọng chỉ nằm trên máy này,
 * so ngay trên máy; giọng khác hỏi thì Mai trả lời như với khách chưa đăng nhập. Nhận giọng không chắc như mật khẩu nên có mã bốn chữ số đi kèm.
 *   X24Voice.on()            tài khoản đang đăng nhập đã bật trên máy này chưa
 *   X24Voice.hear(pcm)       vừa nghe xong một câu (Float32Array 16 kHz); hearBlob(blob) nếu là tệp ghi âm
 *   X24Voice.take()          Promise: câu vừa nói có phải của chủ không (true / false); câu gõ chữ thì true
 *   X24Voice.miss            vì sao take() trả false: 1 nghe ra giọng khác, 2 chưa so được (câu quá ngắn, chưa tải xong phần nhận giọng)
 *   X24Voice.score           [giống bao nhiêu, cần bao nhiêu] của câu vừa so
 *   X24Voice.ask(tiêu đề)    hỏi mã số, Promise true / false
 * Ghi giọng ở /xac-thuc. */
(function () {
  "use strict";
  var W = window, D = document, KEY = "x24_voice", RATE = 16000, wk = null, seq = 0, wait = {}, pend = null, seen = 0, open = 0, takes = [], heard = 0, last = null;
  var acct = function () { try { var t = W.X24Auth && X24Auth.token(); return t ? String(JSON.parse(atob(t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub || "") : ""; } catch (e) { return ""; } };
  var box = function () { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } };
  var put = function (r) { var b = box(), a = acct(); if (!a) return false; if (r) b[a] = r; else delete b[a]; try { localStorage.setItem(KEY, JSON.stringify(b)); return true; } catch (e) { return false; } };
  var mine = function () { var a = acct(); return a ? box()[a] || null : null; };
  function can() { return !!(W.Worker && W.WebAssembly && W.DecompressionStream && W.crypto && crypto.subtle && navigator.mediaDevices && navigator.mediaDevices.getUserMedia); }

  /** Gọi luồng AI (web/js/x24-ai.js). */
  function ai(m, move) {
    if (!wk) { wk = new Worker("/js/x24-ai.js?v=1"); wk.onmessage = function (e) { var w = wait[e.data.id]; delete wait[e.data.id]; if (w) e.data.err ? w[1](new Error(e.data.err)) : w[0](e.data.v); };
      wk.onerror = function () { wk = null; Object.keys(wait).forEach(function (k) { wait[k][1](new Error("ai")); delete wait[k]; }); }; }
    return new Promise(function (ok, bad) { m.id = ++seq; wait[m.id] = [ok, bad]; wk.postMessage(m, move || []); });
  }
  var dot = function (a, b) { for (var s = 0, i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
  var mean = function (l) { var m = l[0].map(function (_, i) { return l.reduce(function (s, v) { return s + v[i]; }, 0); }), n = Math.sqrt(dot(m, m)) || 1; return m.map(function (x) { return x / n; }); };
  var level = function (sec) { return sec < 1 ? 0.47 : sec < 1.5 ? 0.5 : sec < 2.5 ? 0.52 : 0.54; }; // như Voice.threshold
  var EASE = 0.05; // riêng dấu giọng ghi lúc đầu: đo 19 người thật, đứng xa máy và ồn thì mức của Voice.threshold từ chối nhầm chủ 12%, bớt 0,05 còn 3% (người lạ lọt 0,2% → 0,8%)
  function trim(x) {
    var n = 800, e = [], k = 0, i, s; if (x.length < n) return new Float32Array(0);
    for (; k < Math.floor(x.length / n); k++) { for (s = 0, i = k * n; i < (k + 1) * n; i++) s += x[i] * x[i]; e.push(s); }
    var top = Math.max.apply(null, e) * 0.02, a = e.findIndex(function (v) { return v >= top; }), b = e.length - 1; while (b > a && e[b] < top) b--;
    return x.slice(a * n, (b + 1) * n);
  }
  function pcm(blob) {
    var AC = W.AudioContext || W.webkitAudioContext, c = new AC();
    return blob.arrayBuffer().then(function (b) { return c.decodeAudioData(b); }).then(function (a) {
      c.close(); var o = new OfflineAudioContext(1, Math.max(1, Math.ceil(a.duration * RATE)), RATE), s = o.createBufferSource(); s.buffer = a; s.connect(o.destination); s.start(); return o.startRendering();
    }).then(function (a) { return a.getChannelData(0); });
  }

  // ---------------------------------------------------------------- so giọng
  function who(x) {
    var r = mine(), t = trim(x), sec = t.length / RATE; if (!r || sec < 0.7) return Promise.resolve("short");
    return ai({k: "voice", pcm: t}).then(function (v) {
      var warm = Date.now() - seen < 180000 ? EASE : 0; /* vừa nhận ra chủ trong 3 phút: đang nói chuyện tiếp, bớt khắt khe */
      var s = warm + Math.max.apply(null, [dot(v, r.p) + EASE].concat((r.x || []).map(function (p) { return dot(v, p); }))), need = level(sec);
      last = {v: v, at: Date.now()}; api.score = [Math.round(s * 100), Math.round(need * 100)];
      return s >= need ? "me" : "other";
    });
  }
  /** Vừa nhập đúng mã số: câu bị nhận nhầm là giọng của chủ, nhớ thêm (tối đa 3 câu) để lần sau nhận ra ở micro, khoảng cách ấy. Giọng khác hẳn thì không học. */
  function learn(r) {
    if (last && Date.now() - last.at < 180000 && dot(last.v, r.p) >= 0.3) r.x = (r.x || []).concat([Array.from(last.v, function (x) { return +x.toFixed(5); })]).slice(-3);
    last = null; seen = Date.now();
  }
  function judge(p) {
    pend = p.then(function (w) { if (w === "me") { seen = Date.now(); return true; } if (w === "other") { seen = 0; api.miss = 1; return false; } api.miss = 2; return Date.now() - seen < 180000; }, function () { api.miss = 2; return Date.now() - seen < 180000; }); // câu quá ngắn, máy lỗi: giữ kết luận của câu trước
  }
  function take() {
    var p = pend; pend = null; if (!p || !mine() || Date.now() < open) return Promise.resolve(true);
    return Promise.race([p, new Promise(function (ok) { setTimeout(function () { api.miss = 2; ok(false); }, 9000); })]);
  }

  // ---------------------------------------------------------------- ghi giọng
  /** Thêm một câu đọc mẫu: "" dùng được, "short" nói ít quá, "differs" khác giọng các câu trước. */
  function add(x) {
    var t = trim(x), sec = t.length / RATE; if (sec < 1.5) return Promise.resolve("short");
    return ai({k: "voice", pcm: t}).then(function (v) { v = Array.from(v); if (takes.length && dot(v, mean(takes)) < 0.45) return "differs"; takes.push(v); heard += sec; return ""; });
  }
  var hex = function (b) { return Array.from(new Uint8Array(b), function (x) { return ("0" + x.toString(16)).slice(-2); }).join(""); };
  function hash(salt, code) {
    var e = new TextEncoder(); return crypto.subtle.importKey("raw", e.encode(code), "PBKDF2", false, ["deriveBits"]).then(function (k) { return crypto.subtle.deriveBits({name: "PBKDF2", salt: e.encode(salt), iterations: 200000, hash: "SHA-256"}, k, 256); }).then(hex);
  }
  function save(code) {
    if (takes.length < 5 || heard < 12 || !/^\d{4}$/.test(code)) return Promise.resolve(false);
    var salt = hex(crypto.getRandomValues(new Uint8Array(16))), p = mean(takes).map(function (x) { return +x.toFixed(5); });
    return hash(salt, code).then(function (h) { takes = []; heard = 0; seen = Date.now(); return put({p: p, salt: salt, code: h, bad: 0, until: 0, at: Date.now()}); });
  }
  /** 0 đúng, -1 sai, số dương: số giây phải chờ vì sai nhiều lần. */
  function check(code) {
    var r = mine(); if (!r) return Promise.resolve(0); if (r.until > Date.now()) return Promise.resolve(Math.ceil((r.until - Date.now()) / 1000));
    return hash(r.salt, code).then(function (h) {
      if (h === r.code) { r.bad = 0; learn(r); put(r); open = Date.now() + 600000; return 0; }
      r.bad++; var lock = r.bad % 5 ? 0 : 60000 * Math.pow(2, Math.min(r.bad / 5, 6)); r.until = lock ? Date.now() + lock : 0; put(r); return lock ? lock / 1000 : -1;
    });
  }
  function ask(title) {
    return new Promise(function (ok) {
      var d = D.createElement("dialog"); d.style.cssText = "border:0;border-radius:22px;padding:22px;width:min(340px,calc(100vw - 32px));box-sizing:border-box;font:500 16px/1.45 'Be Vietnam Pro',system-ui,sans-serif;color:#111827;box-shadow:0 22px 60px rgba(17,24,39,.3)";
      d.innerHTML = '<form method="dialog"><b style="font-size:18px" id="x24vt"></b><input inputmode="numeric" type="password" maxlength="4" autocomplete="off" aria-labelledby="x24vt" style="width:100%;box-sizing:border-box;height:56px;margin:14px 0 6px;border:1.5px solid #CBD5CE;border-radius:14px;text-align:center;font:700 26px/1 inherit;letter-spacing:.4em"><div role="status" style="min-height:24px;color:#B42318"></div>' +
        '<div style="display:flex;gap:10px;margin-top:8px"><button type="button" data-n style="flex:1;min-height:48px;border-radius:999px;border:1.5px solid #E3EAE5;background:#fff;font:700 16px/1 inherit;color:#111827">Để sau</button><button data-y style="flex:1;min-height:48px;border-radius:999px;border:0;background:#008B3E;color:#fff;font:700 16px/1 inherit">Xác nhận</button></div></form>';
      d.querySelector("b").textContent = title || "Nhập mã số bốn chữ số"; D.body.appendChild(d); d.showModal();
      var i = d.querySelector("input"), m = d.querySelector("[role=status]"), end = function (v) { d.close(); d.remove(); ok(v); }; i.focus();
      d.oncancel = function (e) { e.preventDefault(); end(false); }; d.querySelector("[data-n]").onclick = function () { end(false); };
      d.querySelector("form").onsubmit = function (e) { e.preventDefault(); check(i.value).then(function (r) { if (!r) return end(true); i.value = ""; m.textContent = r < 0 ? "Chưa đúng, bạn thử lại nhé." : "Sai nhiều lần, chờ " + r + " giây rồi thử lại."; }); };
    });
  }

  var api = W.X24Voice = {can: can, on: function () { return !!mine() && can(); }, ai: ai, who: who, take: take, ask: ask, check: check, add: add, save: save, pcm: pcm,
    begin: function () { takes = []; heard = 0; }, wipe: function () { put(null); seen = open = 0; }, count: function () { return takes.length; },
    hear: function (x) { if (mine()) judge(who(x)); }, hearBlob: function (b) { if (mine()) judge(pcm(b).then(who)); }, drop: function () { pend = null; },
    warm: function () { if (mine() && can()) ai({k: "load", what: "voice"}).catch(function () {}); }};
})();
