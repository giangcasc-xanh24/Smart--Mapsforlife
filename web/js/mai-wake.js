/* Gọi "Mai ơi" ngay trên trang web, không phải bấm micro và Gửi (Giang 25/12/2026). Dùng ở /guest (cả khi nằm trong cửa sổ Mai) và trang chủ.
 *
 * Người dùng bật một lần. Từ đó, lúc trang đang mở trước mặt: chờ nghe "Mai ơi" → nghe câu hỏi → im lặng ~1,3 giây thì tự gửi → Mai đọc xong
 * lại nghe tiếp vài giây để hỏi thêm mà không phải gọi lại. Câu quá ngắn, dễ nghe nhầm thì Mai hỏi lại cho chắc rồi mới gửi.
 *  - Chờ "Mai ơi" chạy trên máy người dùng (vosk, /vendor/mai-nghe, tải một lần ~20 MB): tiếng trong phòng không gửi đi đâu.
 *  - Chỉ câu nói sau tiếng gọi mới gửi /api/public/mai/stt để đổi thành chữ (máy chủ không lưu đoạn tiếng).
 *  - Trang bị ẩn, khoá máy, đang gọi thoại: tắt micro ngay; quay lại thì nghe tiếp.
 *
 * Trong app Android Xanh24 Go! từ bản 0.4 (X24GoCan.ear): app chờ "Mai ơi" thay cho bộ nghe trên trang, nghe được cả khi app đã đóng hoặc tắt màn hình
 * (android/go/.../EarService.kt). Trang chỉ nghe câu hỏi: app gọi window.x24Wake() (x24-tabbar.js) → MaiWake.woke().
 *
 * MaiWake.attach({btn, onText(text), onState(s, note), say(text)→Promise}) gắn vào nút bật tắt [btn]. Quy tắc nhận tiếng gọi giống app (WakeMatch.kt).
 */
(function () {
  "use strict";
  var W = window, D = document, N = navigator, KEY = "x24_mai_wake", RATE = 16000, DIR = "/vendor/mai-nghe/", STORE = "mai-nghe-1";
  var FILES = {js: ["nghe.0.js.txt", "nghe.1.js.txt"], vi: ["vi.0.bin", "vi.1.bin", "vi.2.bin", "vi.3.bin", "vi.4.bin"]}, TOTAL = 22.4e6;
  var CALLS = ["mai ơi", "mà ơi", "mày ơi", "máy ơi", "mài ơi", "may ơi"];
  var DECOYS = ["ai ơi", "mẹ ơi", "bà ơi", "ông ơi", "con ơi", "em ơi", "anh ơi", "trời ơi", "bố ơi", "cháu ơi", "chị ơi", "bạn ơi", "ơi", "ngày mai", "sáng mai", "hoa mai", "mai", "mai anh ấy",
    "mai tôi về", "mai mốt", "may quá", "thời sự", "tại sao", "hai ơi", "hôm nay", "mới", "có", "không", "là", "của", "này"];
  var LEAD = ["này", "nay", "ngày", "mẹ", "ơi", "ờ", "à"], STEADY = 3;
  var o = null, on = false, st = "off", note = "", worker = null, loading = null, mic = null, gen = 0, rid = "", hold = {}, sayId = 0;

  var top_ = W; try { if (W.top.location.origin === location.origin) top_ = W.top; } catch (e) {}
  var NAT = !!(top_.X24GoCan && top_.X24GoCan.ear && top_.X24GoPort), natWake = null, wokeAt = 0, natBusy = false;
  function nat(m) { m.k = "ear"; try { top_.X24GoPort.postMessage(JSON.stringify(m)); } catch (e) {} }
  function talking() { return st === "hear" || st === "open" || st === "busy"; }

  function ls(v) { try { if (v === undefined) return localStorage.getItem(KEY) === "1"; if (v) localStorage.setItem(KEY, "1"); else localStorage.removeItem(KEY); } catch (e) {} return false; }
  function can() { return NAT || !!(W.WebAssembly && W.Worker && N.mediaDevices && N.mediaDevices.getUserMedia && (W.AudioContext || W.webkitAudioContext)) && !(W.X24Go); }
  function server() { return fetch("/api/public/mai/stt", {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : {}; }).then(function (j) { return !!j.server; }).catch(function () { return false; }); }

  function called(t) {
    var w = String(t || "").toLowerCase().replace(/\[unk\]/g, " ").split(/\s+/).filter(Boolean); if (w.length < 2) return false;
    var two = function (a) { return a.join(" "); };
    return CALLS.indexOf(two(w.slice(0, 2))) >= 0 || (w.length === 3 && LEAD.indexOf(w[0]) >= 0 && CALLS.indexOf(two(w.slice(1))) >= 0) || two(w.slice(-2)) === CALLS[0];
  }
/** Nghe lại rồi mới tin (giống WakeMatch.sure trong app): "mai" và "ơi" liền nhau, "ơi" rõ và dài như người nói. Tiếng động cũng hay ra chữ "mà ơi" thoáng qua. */
  function sure(r) {
    var has = function (x, a, b) { return x >= a && x <= b; };
    for (var i = 0; r && i < r.length - 1; i++) { var a = r[i], b = r[i + 1]; if (CALLS.indexOf(a.word + " " + b.word) >= 0 && a.conf >= 0.35 && b.conf >= 0.85 && has(a.end - a.start, 0.15, 0.75) && has(b.end - b.start, 0.15, 1) && b.start - a.end <= 0.1) return true; }
    return false;
  }
  /** Bỏ tiếng gọi ở đầu câu đã đổi thành chữ. Máy chủ có thể nghe thành "Mây ơi", "Ma ơi"… */
  function strip(t) { return String(t || "").replace(/\s+/g, " ").trim().replace(/^((này|ê|à|ờ|ơ|dạ|alo|a lô)[\s,.!]+)?(((m[aàáảãạăâ][iyuỳýỷỹỵ]?|mầy)[\s,]+)(ơi|ới|ời|ôi|oi)[\s,.!?…]*)+/i, "").trim(); }
  /** Câu nên hỏi lại trước khi gửi: chỉ một hai tiếng, trừ các lệnh quen. */
  function doubt(t) { var w = t.replace(/[.,!?…]/g, "").trim().split(/\s+/); return w.length < 3 && !/^(dừng|dừng lại|tắt nhạc|tắt|tiếp|kể tiếp|nghe tiếp|to lên|nhỏ lại|nhỏ đi|bài khác|chuyển bài|xin chào|chào mai|mấy giờ|mấy giờ rồi|thời tiết|tin tức|cứu tôi|cứu với|đau quá)$/i.test(w.join(" ")); }
  var YES = /^(dạ |vâng |ừ |ờ )*(đúng|phải|vâng|ừ|ừm|ờ|dạ|có|chuẩn|đúng rồi|phải rồi|ok|okay|gửi đi|được)( rồi| vậy| đấy| ạ| nhé| mai| em| con| cháu)*$/i, NO = /^(không|không phải|sai|sai rồi|nhầm|nhầm rồi|chưa đúng)( đâu| rồi| ạ| phải)*$/i;
  var BYE = /^(thôi|thôi nhé|không|không có gì|hết rồi|đủ rồi|cảm ơn|cám ơn|tạm biệt|chào mai|vậy thôi|thế thôi)( nhé| mai| em| con| cháu| rồi| ạ| nhiều| cảm ơn| bạn)*$/i;
  function bare(t) { return t.replace(/[.,!?…]/g, " ").replace(/\s+/g, " ").trim(); }

  function set(s, n) { st = s; note = n || ""; paint(); if (o && o.onState) o.onState(s, note); }
  function paint() {
    var b = o && o.btn; if (!b) return;
    b.dataset.st = on ? st : "off"; b.setAttribute("aria-pressed", on ? "true" : "false");
    b.innerHTML = "<i></i><span></span>";
    b.lastChild.textContent = !on ? "Bật gọi “Mai ơi”" : st === "load" ? "Đang tải bộ nghe " + (note || "0%") : st === "hear" ? "Mai đang nghe, bạn nói đi" : st === "busy" ? "Mai đang chép lại…" : st === "tap" ? "Chạm để Mai nghe tiếp" : st === "rest" ? (hold.ans || hold.say || hold.ask ? "Mai đang trả lời, chạm để hỏi tiếp" : "Mai đang nghỉ") : "Gọi “Mai ơi” rồi hỏi";
    b.title = on ? (st === "rest" ? "Chạm để ngắt lời Mai và hỏi" : "Chạm để tắt") : "Hỏi Mai bằng giọng, không phải bấm nút";
  }

  // ---------------------------------------------------------------- bộ nghe
  function part(name, tick) {
    var url = DIR + name, open = W.caches ? caches.open(STORE).catch(function () { return null; }) : Promise.resolve(null);
    return open.then(function (c) {
      return (c ? c.match(url) : Promise.resolve(null)).then(function (hit) {
        if (hit) return hit.blob().then(function (b) { tick(b.size); return b; });
        return fetch(url).then(function (r) {
          if (!r.ok) throw new Error("tai " + r.status);
          return r.blob();
        }).then(function (b) { tick(b.size); if (c) return c.put(url, new Response(b)).then(function () { return b; }, function () { return b; }); return b; });
      });
    });
  }
  function load() {
    if (worker) return Promise.resolve(worker);
    if (loading) return loading;
    var got = 0, tick = function (n) { got += n; if (st === "load") set("load", Math.min(99, Math.round(got / TOTAL * 100)) + "%"); };
    var all = function (l) { return Promise.all(l.map(function (f) { return part(f, tick); })); };
    loading = Promise.all([all(FILES.js), all(FILES.vi)]).then(function (r) {
      var js = URL.createObjectURL(new Blob(r[0], {type: "text/javascript"})), vi = URL.createObjectURL(new Blob(r[1], {type: "application/gzip"}));
      return new Promise(function (ok, bad) {
        var w = new Worker(js), t = setTimeout(function () { w.terminate(); bad(new Error("lau")); }, 60000);
        w.onerror = function (e) { clearTimeout(t); bad(new Error(e.message || "worker")); };
        w.onmessage = function (e) {
          var m = e.data || {};
          if (m.event === "load" && m.result) { clearTimeout(t); URL.revokeObjectURL(js); URL.revokeObjectURL(vi); worker = w; w.onerror = function () { worker = null; }; ok(w); }
          else if (m.event === "error") { clearTimeout(t); w.terminate(); bad(new Error(m.error)); }
        };
        w.postMessage({action: "load", modelUrl: vi});
      });
    }).finally(function () { loading = null; });
    return loading;
  }

  // ---------------------------------------------------------------- micro: tiếng 16 kHz, mỗi lần 0,1 giây
  function openMic(fn) {
    var AC = W.AudioContext || W.webkitAudioContext, dead = false, ac = null, sm = null, pend = [], size = 0, pos = 0;
    var close = function () { dead = true; if (sm) sm.getTracks().forEach(function (t) { t.stop(); }); if (ac) try { ac.close(); } catch (e) {} };
    var feed = function (x) {
      if (dead) return;
      var k = ac.sampleRate / RATE, y;
      if (k === 1) y = x; else { // máy không cho 16 kHz: lấy trung bình từng cụm mẫu
        var l = []; while (pos + k <= x.length) { var a = Math.floor(Math.max(0, pos)), b = Math.max(a + 1, Math.floor(pos + k)), s = 0; for (var i = a; i < b; i++) s += x[i]; l.push(s / (b - a)); pos += k; }
        pos -= x.length; y = Float32Array.from(l);
      }
      pend.push(y); size += y.length;
      if (size >= RATE / 10) { var z = new Float32Array(size), p = 0; pend.forEach(function (q) { z.set(q, p); p += q.length; }); pend = []; size = 0; fn(z); }
    };
    return N.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}}).then(function (s) {
      sm = s; var src;
      try { ac = new AC({sampleRate: RATE}); src = ac.createMediaStreamSource(s); } catch (e) { if (ac) try { ac.close(); } catch (x) {} ac = new AC(); src = ac.createMediaStreamSource(s); }
      s.getAudioTracks()[0].onended = function () { if (!dead && mic) { shut(); set("tap"); } };
      var out = ac.createGain(); out.gain.value = 0; out.connect(ac.destination);
      var old = function () { var n = ac.createScriptProcessor(2048, 1, 1); n.onaudioprocess = function (e) { feed(new Float32Array(e.inputBuffer.getChannelData(0))); }; src.connect(n); n.connect(out); };
      var ready = !ac.audioWorklet ? Promise.resolve(old()) : function () {
        var u = URL.createObjectURL(new Blob(["registerProcessor('x24-mic',class extends AudioWorkletProcessor{process(i){const c=i[0][0];if(c)this.port.postMessage(c.slice());return true}})"], {type: "text/javascript"}));
        return ac.audioWorklet.addModule(u).then(function () { var n = new AudioWorkletNode(ac, "x24-mic"); n.port.onmessage = function (e) { feed(e.data); }; src.connect(n); n.connect(out); }).catch(old);
      }();
      return ready.then(function () { return ac.state === "running" ? 0 : Promise.race([ac.resume(), new Promise(function (k) { setTimeout(k, 800); })]); }).then(function () {
        if (ac.state !== "running") { close(); throw new Error("tap"); } // trình duyệt đòi một lần chạm trước khi mở tiếng
        return {close: close, ac: ac};
      });
    }).catch(function (e) { close(); throw e; });
  }
  function shut() { gen++; natWake = null; if (mic) { mic.close(); mic = null; } if (worker && rid) worker.postMessage({action: "remove", recognizerId: rid}); rid = ""; }
  function blocked() { return D.hidden || Object.keys(hold).some(function (k) { return hold[k]; }) || (W.X24Call && X24Call.busy()); }

  function beep(up) {
    try { var a = mic.ac, g = a.createGain(), b = a.createOscillator(), t = a.currentTime; b.type = "sine"; b.frequency.setValueAtTime(up ? 660 : 520, t); b.frequency.setValueAtTime(up ? 880 : 390, t + .09);
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.16, t + .02); g.gain.linearRampToValueAtTime(0, t + .2); b.connect(g); g.connect(a.destination); b.start(t); b.stop(t + .22); } catch (e) {}
  }

  // ---------------------------------------------------------------- một phiên: chờ gọi → nghe → chữ
  /** want: "wait" chờ "Mai ơi"; "hear" nghe luôn (hỏi thêm, trả lời câu hỏi lại). Trả về chữ đã nghe qua then(text). */
  function session(want, ms) {
    shut(); st = "open"; var g = gen, id = "m" + g, ring = [], rec = null, floor = 0.008, run = 0, chk = 0, words = [], left = 0;
    return new Promise(function (ok, bad) {
      var live = function () { return g === gen; };
      var hear = function (back) { rec = {buf: back, t0: Date.now(), loud: 0, last: 0, wait: ms || 7000}; set("hear"); };
      var end = function (send) { // hết câu
        var b = rec.buf, n = b.reduce(function (s, x) { return s + x.length; }, 0), x = new Float32Array(n), p = 0; b.forEach(function (q) { x.set(q, p); p += q.length; });
        rec = null; shut(); g = gen; if (!send) return ok("");
        set("busy"); text(x).then(function (t) { if (live()) ok(t); }, function (e) { if (live()) bad(e); });
      };
      var wake = function () { if (rec) return; beep(true); hear(ring.slice(-16)); rec.woke = true; }; // giữ 1,6 giây vừa rồi: nói liền "Mai ơi, trời có mưa không" không mất chữ đầu
      var make = function (k) { worker.postMessage({action: "create", recognizerId: k, sampleRate: RATE, grammar: JSON.stringify(CALLS.concat(DECOYS, "[unk]"))}); };
      var again = function () { // nghi là gọi: nghe lại trọn 2,5 giây vừa rồi bằng một bộ nhận mới, có độ chắc và độ dài từng tiếng
        if (left) return;
        var b = ring.slice(-25), n = RATE / 5, k = id + "v" + (++chk); b.forEach(function (q) { n += q.length; });
        var x = new Float32Array(n), p = RATE / 5; b.forEach(function (q) { for (var i = 0; i < q.length; i++) x[p++] = q[i] * 32768; });
        words = []; left = 2; make(k); worker.postMessage({action: "set", recognizerId: k, key: "words", value: true});
        worker.postMessage({action: "audioChunk", data: x, recognizerId: k, sampleRate: RATE}, [x.buffer]); worker.postMessage({action: "retrieveFinalResult", recognizerId: k}); worker.postMessage({action: "remove", recognizerId: k});
      };
      var onVosk = function (e) {
        var m = e.data || {}; if (!live() || rec) return;
        if (left && m.recognizerId === id + "v" + chk) {
          if (m.event === "error") left = 1; else if (m.event !== "result" && m.event !== "partialresult") return;
          words = words.concat(m.result && m.result.result || []);
          if (--left) return;
          if (sure(words)) wake(); return;
        }
        if (m.recognizerId !== id || !m.result) return;
        if (m.event === "partialresult") { run = called(m.result.partial) ? run + 1 : 0; if (run === STEADY || run === STEADY + 3 || run === STEADY + 7) again(); }
        else if (m.event === "result") { run = 0; if (called(m.result.text)) again(); }
      };
      var frame = function (x) {
        if (!live()) return;
        var s = 0; for (var i = 0; i < x.length; i++) s += x[i] * x[i]; var v = Math.sqrt(s / x.length), now = Date.now(), loud = v > Math.max(0.012, floor * 3);
        floor = v < floor ? floor * .7 + v * .3 : floor * .995 + Math.min(v, .03) * .005;
        if (o.btn) o.btn.style.setProperty("--lv", Math.min(1, v * 8).toFixed(2));
        if (!rec) { ring.push(x); if (ring.length > 30) ring.shift(); if (worker && want === "wait") { var y = x.map(function (q) { return q * 32768; }); worker.postMessage({action: "audioChunk", data: y, recognizerId: id, sampleRate: RATE}, [y.buffer]); } return; }
        rec.buf.push(x);
        if (loud && now - rec.t0 > (rec.woke ? 250 : 0)) { rec.loud++; rec.last = now; }
        if (rec.loud >= 2 && now - rec.last > 1300) return end(true);
        if (now - rec.t0 > 18000) return end(rec.loud >= 2);
        if (rec.loud < 2 && now - rec.t0 > rec.wait) end(false);
      };
      if (NAT && want === "wait") { // app chờ tiếng gọi, trang chưa mở micro
        set("wait");
        natWake = function () { natWake = null; st = "open"; openMic(frame).then(function (m) { if (!live()) return m.close(); mic = m; beep(true); hear([]); rec.woke = true; }).catch(function (e) { if (live()) bad(e); }); };
        return;
      }
      openMic(frame).then(function (m) {
        if (!live()) return m.close();
        mic = m;
        if (want === "hear") return hear([]);
        worker.onmessage = onVosk;
        rid = id; make(id);
        set("wait");
      }).catch(function (e) { if (live()) bad(e); });
    });
  }
  function wav(x) {
    var b = new ArrayBuffer(44 + x.length * 2), d = new DataView(b), w = function (p, s) { for (var i = 0; i < s.length; i++) d.setUint8(p + i, s.charCodeAt(i)); };
    w(0, "RIFF"); d.setUint32(4, 36 + x.length * 2, true); w(8, "WAVEfmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, RATE, true); d.setUint32(28, RATE * 2, true);
    d.setUint16(32, 2, true); d.setUint16(34, 16, true); w(36, "data"); d.setUint32(40, x.length * 2, true);
    for (var i = 0; i < x.length; i++) d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x[i])) * 32767, true);
    return new Blob([b], {type: "audio/wav"});
  }
  function text(x) {
    if (W.X24Voice) X24Voice.hear(x);
    var fd = new FormData(); fd.append("audio", wav(x), "q.wav"); fd.append("lang", "vi"); fd.append("sec", (x.length / RATE).toFixed(1));
    return fetch("/api/public/mai/stt", {method: "POST", body: fd}).then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (j) { if (!j.ok) throw new Error("stt:" + (j.error || "")); return strip(j.text); });
  }
  function say(t) { // Mai hỏi lại: chữ luôn hiện, tiếng chỉ khi người dùng đang bật loa
    var id = ++sayId, g = gen; if (o.onState) o.onState("ask", t);
    return Promise.resolve(o.say ? o.say(t) : 0).then(function () { return new Promise(function (k) { setTimeout(k, o.say ? 150 : 1200); }); }).then(function () { if (id !== sayId || g !== gen) throw new Error("bo"); });
  }

  // ---------------------------------------------------------------- vòng trò chuyện
  function fail(e) {
    var m = String(e && e.message || ""), nm = e && e.name;
    if (m === "bo") return;
    if (m === "tap") return set("tap");
    if (nm === "NotAllowedError" || nm === "SecurityError") { off(); if (o.onState) o.onState("off", "Bạn cho phép dùng micro trong trình duyệt rồi bật lại nhé"); return; }
    if (nm === "NotReadableError" || nm === "AbortError") return set("tap", "Micro đang bận ở ứng dụng khác");
    if (nm === "NotFoundError") { off(); if (o.onState) o.onState("off", "Máy này chưa có micro"); return; }
    var n = m.indexOf("stt:") === 0 ? m.slice(4) || "Mai chưa nghe rõ, bạn gọi lại nhé" : "";
    if (n) return wait(n);
    off(); if (o.onState) o.onState("off", "Chưa bật được phần nghe “Mai ơi” trên máy này. Bạn bấm micro để hỏi nhé");
  }
  function wait(n) {
    if (!on || (NAT && Date.now() - wokeAt < 2500 && talking())) return;
    if (blocked()) { shut(); return set("rest", n); }
    var p = session("wait"); if (n && o.onState) o.onState("wait", n);
    p.then(function (t) { return take(t, true); }).catch(fail);
  }
  function take(t, again) {
    if (!on) return;
    if (!t) { if (!again) return wait(); return say("Mai đây, bạn cần gì ạ?").then(function () { return session("hear", 7000); }).then(function (x) { return take(x, false); }); }
    var b = bare(t); if (BYE.test(b)) return wait("Vâng, cần gì bạn gọi Mai ơi nhé");
    if (!doubt(t)) return send(t);
    return say("Bạn hỏi “" + b + "”, đúng không ạ?").then(function () { return session("hear", 6000); }).then(function (x) {
      var y = bare(x); if (!x || YES.test(y)) return x ? send(t) : wait("Bạn gọi Mai ơi rồi nói lại câu hỏi nhé");
      if (NO.test(y)) return say("Bạn nói lại giúp Mai nhé").then(function () { return session("hear", 7000); }).then(function (z) { return z ? send(z) : wait(); });
      return send(y.toLowerCase().indexOf(b.toLowerCase()) >= 0 ? x : /^(không|không phải)[ ,]/i.test(x) ? x.replace(/^(không phải|không)[\s,.]*/i, "") : b + " " + x); // nói thêm cho rõ: ghép vào câu trước
    });
  }
  function send(t) { shut(); hold.ans = true; ansAt = Date.now(); set("rest"); o.onText(t); }

  function start() {
    on = true; ls(true); set("load", "");
    if (NAT) { nat({on: true}); return Promise.resolve(); } // app trả lời qua ear()
    return load().then(function () { if (on) wait(); }).catch(function (e) { fail(e); });
  }
  /** App báo: new chưa chọn, on, off, load NN, mic chưa có quyền, err chưa tải được. */
  function ear(s) {
    if (!NAT || !o) return;
    if (s.indexOf("load") === 0) { on = true; return set("load", s.slice(5) + "%"); }
    if (s === "on") { var was = on && st !== "load"; on = true; ls(true); return was ? undefined : wait(); }
    if (s === "new") { if (ls()) start(); return; } // đã bật ở bản app trước
    var had = on; on = false; ls(false); if (had) { hold.ans = false; sayId++; shut(); } set("off");
    if (o.onState && s === "mic") o.onState("off", "Bạn cho phép Xanh24 Go! dùng micro trong Cài đặt của máy rồi bật lại nhé");
    if (o.onState && s === "err") o.onState("off", "Chưa tải được phần nghe “Mai ơi”, bạn kiểm tra mạng rồi bật lại nhé");
  }
  function off() { if (NAT) nat({on: false}); on = false; hold.ans = false; ls(false); sayId++; shut(); set("off"); }
  function consent() {
    var d = D.createElement("div"); d.className = "x24wk"; d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); d.setAttribute("aria-labelledby", "x24wkT");
    d.innerHTML = '<div><h3 id="x24wkT">Hỏi Mai không cần bấm nút</h3><p>Bạn nói “Mai ơi, trời hôm nay thế nào?”, nói xong Mai tự gửi và trả lời. Muốn hỏi thêm thì nói tiếp luôn.</p><ul>' + (NAT ? '<li>Gọi được cả khi app đã đóng hoặc màn hình đã tắt. Micro mở suốt để chờ, máy tốn pin hơn một chút. Tắt lúc nào cũng được, ngay trên thông báo “Mai đang chờ gọi”.</li>' : '<li>Micro mở trong lúc bạn đang xem trang này, tắt khi bạn chuyển trang hay khoá máy.</li>') + '<li>Tiếng gọi “Mai ơi” được nhận ra ngay trên máy bạn, không gửi đi đâu.</li><li>Câu hỏi sau tiếng gọi được gửi để đổi thành chữ, Xanh24 không lưu đoạn tiếng.</li><li>Lần đầu tải khoảng 20 MB, nên dùng Wi-Fi.</li></ul><button type="button" class="y">Bật</button><button type="button" class="n">Để sau</button></div>';
    var close = function () { d.remove(); D.removeEventListener("keydown", esc); }, esc = function (e) { if (e.key === "Escape") close(); };
    d.onclick = function (e) { if (e.target === d || e.target.className === "n") close(); else if (e.target.className === "y") { close(); if (W.MaiSpeak) MaiSpeak.prime(); start(); } };
    D.addEventListener("keydown", esc); D.body.appendChild(d); d.querySelector(".y").focus();
  }
  function style() {
    if (D.getElementById("x24wkS")) return; var s = D.createElement("style"); s.id = "x24wkS";
    s.textContent = ".wkb{--lv:0;display:inline-flex;align-items:center;gap:8px;border:1px solid #CDEBD6;background:#fff;color:#00692F;border-radius:999px;padding:7px 14px 7px 11px;font:600 .88rem/1.2 inherit;font-family:inherit;cursor:pointer;max-width:100%}.wkb[hidden]{display:none}.wkb i{width:10px;height:10px;border-radius:50%;background:#A9B5AE;flex:none}" +
      ".wkb[data-st=wait]{background:#F1F9F3}.wkb[data-st=wait] i{background:#16A34A;box-shadow:0 0 0 calc(2px + var(--lv)*3px) rgba(22,163,74,.22)}.wkb[data-st=hear]{background:#C93338;border-color:#C93338;color:#fff}.wkb[data-st=hear] i{background:#fff;box-shadow:0 0 0 calc(2px + var(--lv)*3px) rgba(255,255,255,.35)}.wkb[data-st=tap]{border-color:#B45309;color:#8A3F06}.wkb[data-st=tap] i{background:#B45309}" +
      ".wkr{display:flex;justify-content:center;padding:8px 0 0}.x24wk{position:fixed;inset:0;z-index:120;background:rgba(17,24,39,.5);display:flex;align-items:center;justify-content:center;padding:16px}.x24wk>div{background:#fff;color:#111827;border-radius:20px;max-width:430px;max-height:92vh;overflow-y:auto;padding:22px;font-size:.98rem;line-height:1.5}.x24wk h3{margin:0 0 8px;font-size:1.2rem}.x24wk p{margin:0 0 8px}.x24wk ul{margin:0 0 14px;padding-left:20px}.x24wk li{margin:.3em 0}" +
      ".x24wk button{width:100%;min-height:48px;border-radius:999px;border:1px solid #D6DED9;background:#fff;font:700 1rem inherit;font-family:inherit;margin-top:8px;cursor:pointer}.x24wk .y{background:#008B3E;border-color:#008B3E;color:#fff}";
    D.head.appendChild(s);
  }

  /** Chạm lúc Mai đang nói: im ngay và nghe câu mới. Đang chờ máy chủ trả lời thì để nguyên. */
  function cut() {
    if (hold.ask) return;
    wokeAt = Date.now(); hold.ans = hold.say = false; if (W.MaiSpeak) { MaiSpeak.stop(); MaiSpeak.prime(); }
    sayId++; session("hear", 7000).then(function (t) { return take(t, false); }).catch(fail);
  }

  /** App vừa nghe "Mai ơi": nghe câu hỏi ngay. Trả về false khi trang chưa sẵn sàng (app thử lại). */
  function woke() {
    if (!NAT || !o) return false;
    if (st === "hear" || st === "open") return true;
    if (hold.ask) return true; // đang trả lời câu trước
    on = true; wokeAt = 0; hold = {}; sayId++; if (W.MaiSpeak) MaiSpeak.stop();
    session("wait").then(function (t) { return take(t, true); }).catch(fail);
    natWake(); wokeAt = Date.now();
    return true;
  }

  /** Trang Mai vẽ lại ô chat sau mỗi câu: gọi lại attach với nút mới, phiên nghe vẫn giữ nguyên. */
  function attach(x) {
    if (!x.btn) return; style(); var first = !o; o = x; x.btn.type = "button"; x.btn.classList.add("wkb");
    if (!can()) { x.btn.hidden = true; return; }
    x.btn.onclick = function () { if (!on) return ls() || (NAT && top_.X24GoCan.ear > 1) ? start() : consent(); /* app từ 0.6 tự bật, người đã tắt bấm lại là bật luôn */ if (st === "tap") { if (W.MaiSpeak) MaiSpeak.prime(); return worker || NAT ? wait() : start(); } if (st === "rest") return cut(); off(); if (o.onState) o.onState("off", "Đã tắt nghe “Mai ơi”"); };
    paint();
    if (!first) return;
    x.btn.hidden = true;
    server().then(function (ok) { avail = ok; if (o.btn) o.btn.hidden = !ok; if (!ok) return; if (NAT) nat({}); else if (ls()) start(); });
  }
  var avail = false, ansAt = 0, idleAt = 0;
  D.addEventListener("visibilitychange", function () { if (!on || st === "load" || st === "tap") return; if (D.hidden) { sayId++; shut(); set("rest"); } else if (!hold.ans && !(NAT && talking())) wait(); });
  if (NAT) setInterval(function () { var b = on && !D.hidden && !!(hold.say || hold.ask || hold.ans || st === "busy"); if (b !== natBusy) { natBusy = b; nat({busy: b}); } }, 300);
  setInterval(function () {
    // Mai đã trả lời xong mà không ai báo (câu đọc bị ngắt, lỗi mạng): đừng đứng mãi ở "Mai đang trả lời"
    if (!hold.ans || hold.say || hold.ask) idleAt = Date.now();
    if (hold.ans && (Date.now() - idleAt > 5000 || Date.now() - ansAt > 150000)) hold.ans = false; if (on && mic && W.X24Call && X24Call.busy()) { shut(); set("rest"); } else if (on && st === "rest" && !mic && !blocked()) wait(); }, 1500);

  W.MaiWake = {ear: ear, woke: woke,
    /** Nghe đúng một câu, không chờ gọi (màn hỏi Mai lúc máy khoá, web/mai-nghe). */
    once: function (x, ms) { if (!o) o = x; return session("hear", ms || 7000); },
    attach: function (x) { attach(x); if (o && o.btn && can() && avail) o.btn.hidden = false; }, on: function () { return on; },
    /** Bấm nút micro lúc đang bật: nghe luôn, khỏi gọi. */
    listen: function () { sayId++; session("hear", 7000).then(function (t) { return take(t, false); }).catch(fail); },
    /** Mai trả lời xong (đã đọc xong): nghe tiếp vài giây để hỏi thêm; quiet: đang mở nhạc thì chỉ chờ tiếng gọi. */
    done: function (quiet) { hold.ans = false; if (!on || (NAT && Date.now() - wokeAt < 2500 && talking())) return; if (quiet || blocked()) return wait(); session("hear", 6000).then(function (t) { return take(t, false); }).catch(fail); },
    /** Tạm nghỉ (Mai đang đọc, micro đang dùng việc khác). */
    pause: function (why, v) { if (!!hold[why] === !!v) return; hold[why] = !!v; if (NAT && why === "sheet" && v) hold.ans = false; if (!on || st === "load" || st === "tap") return; if (v) { sayId++; shut(); set("rest"); } else if (!blocked() && !(NAT && talking())) wait(); },
    release: function () { on = false; sayId++; shut(); if (o) o.btn.hidden = true; avail = false; }, _t: {called: called, sure: sure, strip: strip, doubt: doubt, YES: YES, NO: NO, BYE: BYE}};
})();
