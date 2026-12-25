/* Hỏi Mai bằng giọng nói trên xanh24.com/guest (web/app). Kiosk chưa dùng vì màn kiosk không có micro.
 *
 * MaiVoice.attach({btn, input, lang, onText, onState}) gắn chức năng cho nút micro [btn]:
 *  bấm → nghe → chữ hiện dần trong ô [input] → nói xong (im lặng ~1,5 giây) tự gửi qua onText(text).
 *  Bấm lần nữa khi đang nghe = dừng và gửi phần đã nghe.
 * Chọn cách nghe theo thứ tự rẻ nhất trước (không có cách nào dùng được thì nút bị ẩn):
 *  1. native  — dành sẵn cho app Android có cầu nối X24Go.sttAvailable/listen (chưa app nào có).
 *  2. browser — Web Speech API của trình duyệt (Chrome, Edge, Safari): miễn phí.
 *  3. record  — ghi âm ngắn rồi gửi /api/public/mai/stt (Whisper trên máy chủ, vài phần nghìn USD mỗi phút).
 */
(function () {
  "use strict";
  var W = window, N = navigator, UA = N.userAgent || "";
  var SR = W.SpeechRecognition || W.webkitSpeechRecognition;
  // WebView (app Zalo/Facebook, app kiosk) có SpeechRecognition nhưng không chạy được; Brave chặn dịch vụ của Google
  var IN_APP = /; wv\)|Xanh24GoKiosk|FBAN|FBAV|Instagram|Zalo|Line\//i.test(UA);
  var MAX_MS = 20000, SILENCE_MS = 1500;
  var serverP = null, broken = {};

  function bridge() { try { return W.X24Go && typeof W.X24Go.sttAvailable === "function" && W.X24Go.sttAvailable() ? W.X24Go : null; } catch (e) { return null; } }
  function canRecord() { return !!(N.mediaDevices && N.mediaDevices.getUserMedia && W.MediaRecorder); }
  function server() {
    if (!serverP) serverP = fetch("/api/public/mai/stt", {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { return !!j.server; }).catch(function () { return false; });
    return serverP;
  }
  /** Cách nghe dùng được trên máy này: "native" | "browser" | "record" | "" */
  function engine() {
    // App kiosk bản cũ (chưa có cầu nối nghe, WebView chưa cho micro): ẩn nút
    if (W.X24Go && typeof W.X24Go.sttAvailable !== "function") return Promise.resolve("");
    if (bridge() && !broken.native) return Promise.resolve("native");
    var id = W.X24Voice && X24Voice.on(); // đang nhận giọng chủ: phải tự ghi âm mới so được giọng
    if (SR && !IN_APP && !broken.browser && !(id && canRecord())) return Promise.resolve("browser");
    if (!canRecord()) return Promise.resolve("");
    return server().then(function (ok) { return ok ? "record" : id && SR && !IN_APP ? "browser" : ""; });
  }
  function locale(l) { return /^en/i.test(l || "") ? "en-US" : "vi-VN"; }

  // ---------------------------------------------------------------- phiên nghe
  var cur = null; // {stop(), cancel()}
  var idle = null; // trả nút micro đang nghe về trạng thái thường

  function viaBrowser(o, cb) {
    var r = new SR(), heard = "", done = false;
    r.lang = locale(o.lang()); r.interimResults = true; r.continuous = false; r.maxAlternatives = 1;
    r.onresult = function (e) {
      var s = ""; for (var i = 0; i < e.results.length; i++) s += e.results[i][0].transcript;
      heard = s; cb.partial(s);
    };
    r.onerror = function (e) {
      var er = e.error || "";
      if (er === "network" || er === "service-not-allowed" || er === "language-not-supported") broken.browser = true; // lần sau dùng cách khác
      if (er === "no-speech" || er === "aborted") return;
      done = true; cb.error(er === "not-allowed" ? "mic" : broken.browser ? "retry" : "fail");
    };
    r.onend = function () { if (!done) { done = true; cb.final(heard); } };
    r.start();
    return {stop: function () { try { r.stop(); } catch (e) {} }, cancel: function () { done = true; try { r.abort(); } catch (e) {} }};
  }

  function viaNative(o, cb) {
    var x = bridge(), done = false;
    W.x24Stt = function (type, text) {
      if (done) return;
      if (type === "partial") cb.partial(text || "");
      else if (type === "final") { done = true; cb.final(text || ""); }
      else if (type === "error") {
        done = true;
        if (text === "unavailable") broken.native = true;
        cb.error(text === "mic" ? "mic" : text === "nomatch" ? "none" : broken.native ? "retry" : "fail");
      }
    };
    x.listen(locale(o.lang()));
    return {stop: function () { try { x.stopListen(); } catch (e) {} }, cancel: function () { done = true; try { x.cancelListen(); } catch (e) {} }};
  }

  function viaRecord(o, cb) {
    var st = null, rec = null, chunks = [], t0 = Date.now(), done = false, ac = null, timer = null, spoke = false, quietAt = 0;
    var finish = function (send) {
      if (done) return; done = true; clearInterval(timer);
      try { if (rec && rec.state !== "inactive") { rec.onstop = send ? upload : null; rec.stop(); } } catch (e) {}
      if (st) st.getTracks().forEach(function (t) { t.stop(); });
      if (ac) try { ac.close(); } catch (e) {}
      if (!send) return;
      if (!rec) cb.final("");
    };
    var upload = function () {
      var type = (rec && rec.mimeType) || "audio/webm", blob = new Blob(chunks, {type: type});
      if (!spoke || blob.size < 800) return cb.final("");
      cb.busy(); if (W.X24Voice) X24Voice.hearBlob(blob);
      var fd = new FormData();
      fd.append("audio", blob, "q." + (/mp4|aac/.test(type) ? "mp4" : /ogg/.test(type) ? "ogg" : "webm"));
      fd.append("lang", /^en/i.test(o.lang()) ? "en" : "vi");
      fd.append("sec", ((Date.now() - t0) / 1000).toFixed(1));
      fetch("/api/public/mai/stt", {method: "POST", body: fd}).then(function (r) { return r.json().catch(function () { return {}; }); })
        .then(function (j) { if (j && j.ok) cb.final(j.text || ""); else cb.error("srv", j && j.error); })
        .catch(function () { cb.error("fail"); });
    };
    N.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}).then(function (s) {
      if (done) { s.getTracks().forEach(function (t) { t.stop(); }); return; }
      st = s;
      var mt = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].filter(function (m) { return W.MediaRecorder.isTypeSupported && W.MediaRecorder.isTypeSupported(m); })[0];
      rec = new W.MediaRecorder(s, mt ? {mimeType: mt, audioBitsPerSecond: 32000} : undefined);
      rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
      rec.start(250); t0 = Date.now();
      // Phát hiện nói xong: đo âm lượng, im lặng 1,5 giây sau khi đã có tiếng nói → dừng
      try {
        var AC = W.AudioContext || W.webkitAudioContext; ac = new AC();
        var an = ac.createAnalyser(); an.fftSize = 1024; ac.createMediaStreamSource(s).connect(an);
        var buf = new Uint8Array(an.fftSize);
        timer = setInterval(function () {
          an.getByteTimeDomainData(buf);
          var sum = 0; for (var i = 0; i < buf.length; i++) { var v = (buf[i] - 128) / 128; sum += v * v; }
          var lvl = Math.sqrt(sum / buf.length), now = Date.now();
          cb.level(lvl);
          if (lvl > 0.04) { spoke = true; quietAt = 0; } else if (spoke) { if (!quietAt) quietAt = now; else if (now - quietAt > SILENCE_MS) finish(true); }
          if (!spoke && now - t0 > 7000) finish(true); // 7 giây không nói gì
          if (now - t0 > MAX_MS) finish(true);
        }, 100);
      } catch (e) { spoke = true; timer = setInterval(function () { if (Date.now() - t0 > 8000) finish(true); }, 250); }
    }).catch(function (e) { done = true; cb.error(e && (e.name === "NotAllowedError" || e.name === "SecurityError") ? "mic" : "fail"); });
    return {stop: function () { spoke = true; finish(true); }, cancel: function () { finish(false); }};
  }

  // ---------------------------------------------------------------- nút micro
  var MSG = {
    vi: {listen: "Mai đang nghe… bạn nói đi", busy: "Mai đang nghe lại…", mic: "Bạn cho phép dùng micro để hỏi Mai bằng giọng nói nhé", none: "Mai chưa nghe thấy gì, bạn bấm micro và nói lại nhé",
         fail: "Mai chưa nghe rõ, bạn thử lại hoặc gõ câu hỏi nhé", retry: "Bạn bấm micro thêm lần nữa nhé", tip: "Hỏi Mai bằng giọng nói"},
    en: {listen: "Mai is listening… go ahead", busy: "Mai is working it out…", mic: "Please allow the microphone to ask Mai by voice", none: "Mai didn't hear anything, tap the mic and try again",
         fail: "Mai couldn't catch that, try again or type your question", retry: "Please tap the mic once more", tip: "Ask Mai by voice"}
  };

  function attach(o) {
    var btn = o.btn, input = o.input;
    if (!btn || !input) return;
    var lang = typeof o.lang === "function" ? o.lang : function () { return o.lang || "vi"; };
    var m = function (k) { return (MSG[/^en/i.test(lang()) ? "en" : "vi"])[k]; };
    var ph = input.getAttribute("placeholder") || "";
    btn.hidden = true;
    btn.setAttribute("type", "button");
    var state = function (s, note) {
      btn.dataset.st = s; btn.classList.toggle("on", s === "listen"); btn.classList.toggle("wait", s === "busy");
      btn.setAttribute("aria-pressed", s === "listen" ? "true" : "false");
      input.setAttribute("placeholder", s === "listen" ? m("listen") : s === "busy" ? m("busy") : ph);
      if (o.onState) o.onState(s, note || "");
    };
    engine().then(function (e) {
      if (!e) return;
      btn.hidden = false; btn.title = m("tip"); btn.setAttribute("aria-label", m("tip"));
    });
    btn.onclick = function (ev) {
      ev.preventDefault();
      if (cur) { cur.stop(); return; }
      engine().then(function (e) {
        if (!e) { btn.hidden = true; return; }
        var base = "";
        var end = function () { cur = null; };
        var cb = {
          partial: function (t) { input.value = (base + " " + t).trim(); },
          level: function (l) { btn.style.setProperty("--lv", Math.min(1, l * 8).toFixed(2)); },
          busy: function () { state("busy"); },
          final: function (t) {
            end(); state("idle");
            t = String(t || "").replace(/\s+/g, " ").trim();
            if (!t) { input.value = base; if (o.onState) o.onState("idle", m("none")); return; }
            input.value = ""; o.onText(t);
          },
          error: function (k, msg) { end(); input.value = base; state("idle", msg || m(k === "srv" ? "fail" : k)); }
        };
        base = "";
        input.value = "";
        state("listen"); idle = function () { state("idle"); };
        try { cur = e === "native" ? viaNative({lang: lang}, cb) : e === "browser" ? viaBrowser({lang: lang}, cb) : viaRecord({lang: lang}, cb); }
        catch (err) { end(); if (e === "browser") broken.browser = true; state("idle", m("retry")); }
      });
    };
    return {cancel: function () { if (cur) { cur.cancel(); cur = null; state("idle"); } }};
  }

  W.MaiVoice = {attach: attach, engine: engine, cancel: function () { if (cur) { cur.cancel(); cur = null; if (idle) idle(); } }};
})();
