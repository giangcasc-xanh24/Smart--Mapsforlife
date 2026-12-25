/* Mai đọc câu trả lời — dùng chung cho xanh24.com/guest và kiosk toà nhà (/sb/kiosk).
 *
 * MaiSpeak.say(text, lang, {onStart, onEnd}) đọc một câu; MaiSpeak.stop() dừng; MaiSpeak.prime() gọi ngay trong lúc
 * khách bấm/chạm (Safari iPhone chỉ cho phát tiếng sau một thao tác của người dùng).
 * Câu trả lời được cắt theo câu: đọc ngay đoạn đầu trong lúc thu các đoạn sau; chuyển app / khoá máy thì im ngay.
 * Chọn giọng theo thứ tự hay nhất trước:
 *  1. server — giọng nữ miền Bắc trên máy chủ (/api/public/mai/tts: Microsoft HoaiMy / Google Chirp HD / FPT.AI banmai), có lưu đệm.
 *  2. native — app kiosk Android (X24Go.speak, giọng Google TTS của máy).
 *  3. browser — giọng có sẵn của trình duyệt (speechSynthesis), ưu tiên giọng nữ Việt: HoaiMy (Edge), Linh (iPhone/Mac),
 *     Google Tiếng Việt (Chrome). Miễn phí nhưng mỗi máy một giọng. Máy không có giọng tiếng Việt (VD Chrome trên Windows)
 *     thì KHÔNG đọc, để tránh giọng nam tiếng Anh đọc sai.
 */
(function () {
  "use strict";
  var W = window, SS = W.speechSynthesis;
  var serverP = null, audio = null, cur = 0, onEndCur = null, voices = [];
  var SILENT = "data:audio/mpeg;base64,SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4Ljc2LjEwMAAAAAAAAAAAAAAA//tQxAADB8AhSmxhIIEVCSiJrDCQBTcu3UrAIwUdkRgQbFAZC1CQEwTJ9mjRvBA4UOLD8nKVOWfh+UlK3z/177OXrfOdKl7pyn3Xf//WreyTRUoAWgBgkOAGbZHBgG1OF6zM82DWbZaUmMBptgQhGjsyYqc9ae9XFz280948NMBWInljyzsNRFLPWdnZGWrddDsjK1unuSrVN9jJsK8KuQtQCtMBjCEtImISdNKJOopIpBFpNSMbIHCSRpRR5iakjTiyzLhchUUBwCgyKiweBv/7UsQbg8isVNoMPMjAAAA0gAAABEVFGmgqK////9bP/6XCykxBTUUzLjEwMKqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq";

  function server() {
    if (!serverP) serverP = fetch("/api/public/mai/tts", {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { return !!j.server; }).catch(function () { return false; });
    return serverP;
  }
  function native() { try { return W.X24Go && W.X24Go.native && W.X24Go.native() && W.X24Go.speak ? W.X24Go : null; } catch (e) { return null; } }
  function loadVoices() { try { voices = SS ? SS.getVoices() || [] : []; } catch (e) { voices = []; } }
  if (SS) { loadVoices(); try { SS.addEventListener("voiceschanged", loadVoices); } catch (e) { SS.onvoiceschanged = loadVoices; } }
  /** Giọng của trình duyệt đúng ngôn ngữ, ưu tiên giọng nữ. KHÔNG có giọng tiếng Việt thì trả null: thà im lặng còn hơn
   *  để trình duyệt lấy giọng mặc định (VD Chrome trên Windows → "Microsoft David", giọng nam tiếng Anh đọc sai tiếng Việt). */
  function pickVoice(lang) {
    if (!voices.length) loadVoices();
    var want = /^en/i.test(lang) ? "en" : "vi";
    var list = voices.filter(function (v) { return v.lang && v.lang.toLowerCase().replace("_", "-").indexOf(want) === 0; });
    var pref = want === "vi" ? [/hoaimy/i, /linh/i, /female|nữ/i, /google/i] : [/aria|ava|jenny|samantha|zira/i, /google us/i, /female/i];
    for (var i = 0; i < pref.length; i++) { for (var k = 0; k < list.length; k++) if (pref[i].test(list[k].name)) return list[k]; }
    if (want === "vi") { // giọng nam đã biết (Microsoft An, Nam Minh) để cuối cùng
      for (var j = 0; j < list.length; j++) if (!/\ban\b|namminh/i.test(list[j].name)) return list[j];
    }
    return list[0] || null;
  }
  /** Chrome nạp danh sách giọng chậm (getVoices() rỗng lúc đầu): chờ tối đa ~1,2 giây. */
  function voicesReady() {
    if (!SS) return Promise.resolve();
    loadVoices();
    if (voices.length) return Promise.resolve();
    return new Promise(function (res) {
      var n = 0, t = setInterval(function () { loadVoices(); if (voices.length || ++n > 12) { clearInterval(t); res(); } }, 100);
    });
  }
  /** Gọi trong lúc khách bấm: mở khoá phát âm thanh (Safari iPhone), dừng câu đang đọc dở. */
  function prime() {
    stop();
    if (!audio) { audio = new Audio(); audio.preload = "auto"; }
    try { audio.src = SILENT; var p = audio.play(); if (p && p.catch) p.catch(function () {}); } catch (e) {}
    if (SS && W.SpeechSynthesisUtterance) { try { var u = new SpeechSynthesisUtterance(" "); u.volume = 0; SS.speak(u); } catch (e) {} }
  }
  function stop() {
    cur++;
    if (audio) { try { audio.pause(); } catch (e) {} audio.onended = audio.onerror = null; }
    if (SS) try { SS.cancel(); } catch (e) {}
    var f = onEndCur; onEndCur = null; if (f) f();
  }
  function viaBrowser(text, lang, id, done, noVoice) {
    if (!SS || !W.SpeechSynthesisUtterance) { if (noVoice) noVoice(); return done(); }
    var v = pickVoice(lang);
    if (!v) { if (noVoice) noVoice(); return done(); }
    var u = new SpeechSynthesisUtterance(text);
    u.lang = v.lang || (/^en/i.test(lang) ? "en-US" : "vi-VN");
    u.voice = v;
    u.rate = 0.95; u.pitch = 1.05;
    u.onend = u.onerror = function () { if (id === cur) done(); };
    SS.cancel(); SS.speak(u);
  }
  /* Giá tiền / Xu đọc thành chữ (cùng công thức server/vi_number.py): "135.000₫" → "một trăm ba mươi lăm ngàn đồng",
     "2.000 Xu" → "hai ngàn Xu", "500k" → "năm trăm ngàn". Số không có dấu phân cách và không kèm đơn vị thì giữ nguyên. */
  var VD = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"], VS = ["", "ngàn", "triệu", "tỷ"];
  function three(n, full) {
    var h = Math.floor(n / 100), t = Math.floor(n / 10) % 10, u = n % 10, w = [];
    if (h || full) w.push(VD[h], "trăm");
    if (t === 0) { if (u && (h || full)) w.push("linh"); } else if (t === 1) w.push("mười"); else w.push(VD[t], "mươi");
    if (u) w.push(u === 1 && t >= 2 ? "mốt" : u === 5 && t >= 1 ? "lăm" : u === 4 && t >= 2 ? "tư" : VD[u]);
    return w;
  }
  function words(n) {
    if (!n) return "không";
    if (n >= 1e12) { var hi = Math.floor(n / 1e9), lo = n % 1e9; return words(hi) + " tỷ" + (lo ? " " + rest(lo) : ""); }
    var g = []; while (n) { g.push(n % 1000); n = Math.floor(n / 1000); }
    var out = [], started = false;
    for (var i = g.length - 1; i >= 0; i--) { if (!g[i]) continue; out = out.concat(three(g[i], started)); if (VS[i]) out.push(VS[i]); started = true; }
    return out.join(" ");
  }
  function rest(n) {
    var parts = [[Math.floor(n / 1e6) % 1000, "triệu"], [Math.floor(n / 1000) % 1000, "ngàn"], [n % 1000, ""]], out = [];
    parts.forEach(function (p) { if (p[0]) { out = out.concat(three(p[0], true)); if (p[1]) out.push(p[1]); } });
    return out.join(" ");
  }
  var SEP = "\\d{1,3}(?:\\.\\d{3})+|\\d{1,3}(?:,\\d{3})+(?![.,]\\d)";
  var MONEY = new RegExp("(?<![\\p{L}\\p{N}_.,])(" + SEP + "|\\d+(?:[.,]\\d+)?)(?:\\s*(₫|đồng|vnđ|vnd|đ|k|nghìn|ngàn|triệu|tr|tỷ|tỉ|xu)(?![\\p{L}\\p{N}_]))?(?![\\p{L}\\p{N}_]|[.,]\\d)", "giu");
  function unitWord(u) {
    u = (u || "").toLowerCase();
    return /^(₫|đ|đồng|vnđ|vnd)$/.test(u) ? "đồng" : /^(k|nghìn|ngàn)$/.test(u) ? "ngàn" : /^(tr|triệu)$/.test(u) ? "triệu" : /^(tỷ|tỉ)$/.test(u) ? "tỷ" : u === "xu" ? "Xu" : "";
  }
  function spokenMoney(text) {
    try {
      return String(text).replace(MONEY, function (all, raw, u) {
        var sep = new RegExp("^(?:" + SEP + ")$").test(raw), say;
        if (!u && !sep) return all;
        if (sep) say = words(parseInt(raw.replace(/[.,]/g, ""), 10));
        else if (/[.,]/.test(raw)) {
          var uw0 = unitWord(u); if (uw0 === "đồng" || uw0 === "Xu") return all;
          var ab = raw.split(/[.,]/), f = ab[1];
          say = words(parseInt(ab[0], 10)) + " phẩy " + (f.length > 2 || f[0] === "0" ? f.split("").map(function (c) { return VD[+c]; }).join(" ") : words(parseInt(f, 10)));
        } else { if (raw.length > 15) return all; say = words(parseInt(raw, 10)); }
        var uw = unitWord(u);
        return say + (uw ? " " + uw : "");
      });
    } catch (e) { return text; }
  }
  // "Xanh24 Go!": giọng tiếng Việt đọc "Go" thành "gô" → viết theo âm tiếng Anh /ɡoʊ/ ("Gâu"); "Xanh24" → "Xanh hai tư"
  function spokenBrand(t) { return String(t).replace(/\bXanh24\b/g, "Xanh hai tư").replace(/\bGo\b/g, "Gâu"); }
  function plain(text) {
    var d = document.createElement("div"); d.innerHTML = String(text || "");
    return (d.textContent || "").replace(/[*_`#>|]+/g, " ").replace(/([.!?…:;,]?)\s*\n\s*(?:[-•·]\s*)?/g, function (_, p) { return (p || ".") + " "; }).replace(/https?:\/\/\S+/g, " ").replace(/\s+/g, " ").trim();
  }
  /** Cắt câu trả lời thành từng đoạn ngắn theo câu: đoạn đầu ngắn nhất để Mai cất tiếng ngay, các đoạn sau dài hơn cho liền mạch.
   *  Trước đây gửi cả bài đi thu âm một lần: bài càng dài càng chờ lâu (có lần 16 giây) mới nghe tiếng. */
  function split(t) {
    var parts = String(t).match(/[^.!?…]+(?:[.!?…]+(?=\s|$)|[.!?…]+(?=\S)[^\s]*|$)\s*/g) || [String(t)], out = [], buf = "";
    var max = function () { return out.length ? 220 : 110; }, min = function () { return out.length ? 90 : 24; };
    var push = function () { if (buf.trim()) out.push(buf.trim()); buf = ""; };
    parts.forEach(function (s) {
      if (buf && buf.length + s.length > max()) push();
      while (s.length > max() + 40) { // câu quá dài: cắt ở dấu phẩy / khoảng trắng gần nhất
        var lim = max(), head = s.slice(0, lim), k = Math.max(head.lastIndexOf(", "), head.lastIndexOf("; "), head.lastIndexOf(": "));
        if (k < 24) k = head.lastIndexOf(" ");
        if (k < 1) k = lim - 1;
        buf += s.slice(0, k + 1); s = s.slice(k + 1); push();
      }
      buf += s;
      if (buf.length >= min() && !/(?:^|\s)\p{Lu}\p{L}?\.\s*$/u.test(buf)) push(); // "TP.", "Q.", "BS." chưa phải hết câu
    });
    push();
    return out;
  }
  var ttsDown = 0; // máy chủ đọc đang lỗi: dùng ngay giọng dự phòng, 3 phút sau mới thử lại
  function fetchPart(t, lang) {
    return fetch("/api/public/mai/tts", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text: t, lang: lang || "vi"})})
      .then(function (r) {
        if (!r.ok) { if (r.status >= 500 && !/^en/i.test(lang || "vi")) ttsDown = Date.now(); throw r.status; }
        return r.blob();
      });
  }
  /** Khách không còn nhìn thấy Mai: đã rời trang, hoặc đã đóng cửa sổ "Hỏi Mai" (khung /guest nhúng bị ẩn). */
  function hidden() {
    if (W.document && document.hidden) return true;
    try { return !!(W.frameElement && !W.frameElement.getClientRects().length); } catch (e) { return false; }
  }
  /** Chữ sẽ đọc (đã đổi số tiền, tên thương hiệu). Dùng chung cho say và prep để hai bên khớp nhau. */
  function script(text, lang) {
    var t = plain(text);
    if (!/^en/i.test(lang || "vi")) t = spokenBrand(spokenMoney(t));
    return t.slice(0, 2400);
  }
  var ready = [], KEEP = 8; // tiếng thu sẵn: [{k, p}], bỏ cái cũ nhất
  function partOf(t, lang) {
    var k = (lang || "vi") + "|" + t, hit = ready.filter(function (x) { return x.k === k; })[0];
    return hit ? hit.p : fetchPart(t, lang);
  }
  /** Thu sẵn đoạn đầu của câu sắp đọc, để lúc gọi say(text) là có tiếng ngay. */
  function prep(text, lang) {
    server().then(function (ok) {
      if (!ok || Date.now() - ttsDown < 180000) return;
      var t = split(script(text, lang))[0], k = (lang || "vi") + "|" + t;
      if (!t || ready.some(function (x) { return x.k === k; })) return;
      var e = {k: k, p: fetchPart(t, lang)};
      ready.push(e); if (ready.length > KEEP) ready.shift();
      e.p.catch(function () { ready = ready.filter(function (x) { return x !== e; }); });
    });
  }
  /** Đọc [text]. opts.onStart/onEnd: cập nhật nút loa; opts.onNoVoice: máy không có giọng đúng ngôn ngữ (không đọc).
   *  Trả về Promise (xong khi bắt đầu đọc; false khi không đọc được). */
  function say(text, lang, opts) {
    opts = opts || {};
    var t = script(text, lang);
    stop();
    if (!t || hidden()) return Promise.resolve(false); // khách đã rời trang / tắt màn hình: không đọc
    var id = cur, parts = split(t), got = [];
    var done = function () { if (onEndCur && id === cur) { var f = onEndCur; onEndCur = null; f(); } };
    onEndCur = opts.onEnd || function () {};
    if (opts.onStart) opts.onStart();
    var part = function (i) {
      if (i < parts.length && !got[i]) { got[i] = partOf(parts[i], lang); got[i].catch(function () {}); }
      return got[i];
    };
    // Phần còn lại (từ đoạn i) đọc bằng giọng có sẵn trên máy
    var fallback = function (i) {
      if (id !== cur) return false;
      var r = parts.slice(i).join(" "), n = native();
      if (n) { try { n.speak(r, /^en/i.test(lang) ? "en-US" : "vi-VN"); } catch (e) {} setTimeout(done, Math.min(30000, 900 + r.length * 75)); return true; }
      return voicesReady().then(function () {
        if (id !== cur) return false;
        var ok = true;
        viaBrowser(r, lang, id, done, function () { ok = false; if (opts.onNoVoice) opts.onNoVoice(); });
        return ok;
      });
    };
    var play = function (i) {
      return part(i).then(function (b) {
        if (id !== cur) return false;
        if (!audio) audio = new Audio(); // cùng một thẻ audio cho mọi đoạn: iPhone chỉ mở khoá thẻ đã phát lúc khách bấm
        var url = URL.createObjectURL(b), over = false;
        var next = function () {
          if (over) return; over = true; URL.revokeObjectURL(url);
          if (id !== cur) return;
          if (i + 1 >= parts.length) return done();
          play(i + 1).catch(function () { return fallback(i + 1); });
        };
        audio.onended = audio.onerror = next;
        audio.src = url;
        part(i + 1); // thu sẵn đoạn kế trong lúc đang đọc đoạn này
        return audio.play().then(function () { return true; }, function (e) {
          if (over) return true;
          over = true; URL.revokeObjectURL(url); throw e;
        });
      });
    };
    return server().then(function (ok) {
      if (id !== cur) return false;
      if (!ok || Date.now() - ttsDown < 180000) throw 0;
      return play(0);
    }).catch(function () { return fallback(0); });
  }
  /* Rời trang, chuyển app, khoá màn hình: Mai ngừng nói và ngừng nghe ngay; video đang có tiếng cũng dừng, quay lại thì chạy tiếp. */
  function leave() {
    stop();
    if (W.MaiVoice && W.MaiVoice.cancel) try { W.MaiVoice.cancel(); } catch (e) {}
    try { document.querySelectorAll("video").forEach(function (v) { if (!v.paused && !v.muted) { v.pause(); v.setAttribute("data-x24-held", "1"); } }); } catch (e) {}
  }
  function back() {
    try { document.querySelectorAll("video[data-x24-held]").forEach(function (v) { v.removeAttribute("data-x24-held"); var p = v.play(); if (p && p.catch) p.catch(function () {}); }); } catch (e) {}
  }
  if (W.document && W.document.addEventListener && W.addEventListener) {
    document.addEventListener("visibilitychange", function () { if (document.hidden) leave(); else back(); });
    W.addEventListener("pagehide", leave);
  }
  function available(lang) {
    return server().then(function (ok) {
      if (ok || native()) return true;
      if (!(SS && W.SpeechSynthesisUtterance)) return false;
      return voicesReady().then(function () { return !!pickVoice(lang || "vi"); });
    });
  }
  W.MaiSpeak = {spokenMoney: spokenMoney, split: split, say: say, prep: prep, stop: stop, prime: prime, available: available, server: server};
})();
