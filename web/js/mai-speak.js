/* Mai đọc câu trả lời — dùng chung cho xanh24.com/guest và kiosk toà nhà (/sb/kiosk).
 *
 * MaiSpeak.say(text, lang, {onStart, onEnd}) đọc một câu; MaiSpeak.stop() dừng; MaiSpeak.prime() gọi ngay trong lúc
 * khách bấm/chạm (Safari iPhone chỉ cho phát tiếng sau một thao tác của người dùng).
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
  function plain(text) {
    var d = document.createElement("div"); d.innerHTML = String(text || "");
    return (d.textContent || "").replace(/https?:\/\/\S+/g, " ").replace(/\s+/g, " ").trim();
  }
  /** Đọc [text]. opts.onStart/onEnd: cập nhật nút loa; opts.onNoVoice: máy không có giọng đúng ngôn ngữ (không đọc).
   *  Trả về Promise (xong khi bắt đầu đọc; false khi không đọc được). */
  function say(text, lang, opts) {
    opts = opts || {};
    var t = plain(text).slice(0, 1200);
    stop();
    if (!t) return Promise.resolve(false);
    var id = cur;
    var done = function () { if (onEndCur && id === cur) { var f = onEndCur; onEndCur = null; f(); } };
    onEndCur = opts.onEnd || function () {};
    if (opts.onStart) opts.onStart();
    return server().then(function (ok) {
      if (id !== cur) return false;
      if (!ok) throw 0;
      return fetch("/api/public/mai/tts", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text: t, lang: lang || "vi"})})
        .then(function (r) { if (!r.ok) throw r.status; return r.blob(); })
        .then(function (b) {
          if (id !== cur) return false;
          if (!audio) audio = new Audio();
          var url = URL.createObjectURL(b);
          audio.onended = audio.onerror = function () { URL.revokeObjectURL(url); done(); };
          audio.src = url;
          return audio.play().then(function () { return true; });
        });
    }).catch(function () {
      if (id !== cur) return false;
      var n = native();
      if (n) { try { n.speak(t, /^en/i.test(lang) ? "en-US" : "vi-VN"); } catch (e) {} setTimeout(done, Math.min(30000, 900 + t.length * 75)); return true; }
      return voicesReady().then(function () {
        if (id !== cur) return false;
        var ok = true;
        viaBrowser(t, lang, id, done, function () { ok = false; if (opts.onNoVoice) opts.onNoVoice(); });
        return ok;
      });
    });
  }
  function available(lang) {
    return server().then(function (ok) {
      if (ok || native()) return true;
      if (!(SS && W.SpeechSynthesisUtterance)) return false;
      return voicesReady().then(function () { return !!pickVoice(lang || "vi"); });
    });
  }
  W.MaiSpeak = {say: say, stop: stop, prime: prime, available: available, server: server};
})();
