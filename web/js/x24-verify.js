/* Trang /xac-thuc: ghi giọng để Mai nhận ra chủ tài khoản (chỉ trên máy, web/js/x24-voiceid.js) và chụp chân dung gửi duyệt (server/x24_kyc.py). */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); }, V = X24Voice, A = X24Auth, vo = $("#vo"), fa = $("#fa"), RATE = 16000;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); };
  var sleep = function (ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); };
  var MIC = "Bạn cho phép dùng micro cho Xanh24 Go! rồi thử lại nhé.", CAM = "Bạn cho phép dùng camera cho Xanh24 Go! rồi thử lại nhé.";
  // ---------------------------------------------------------------- giọng nói
  var LINES = ["Mai ơi, hôm nay trời có mưa không, có cần mang ô không?", "Cuối tuần này mình muốn đi dạo quanh hồ, uống cà phê với bạn bè.", "Mai ơi, tìm giúp mình quán phở ngon ở gần đây nhé.", "Tối nay có sự kiện gì hay ở Hà Nội không Mai?", "Sáng nay mình dậy sớm, đi bộ ba mươi phút rồi mới đi làm.", "Mai ơi, mở mấy bài nhạc nhẹ nhàng cho mình nghe với."];
  function voice(note) {
    vo.hidden = false;
    if (!V.can()) { vo.innerHTML = "<h2>Xác nhận giọng nói</h2><p>Trình duyệt này chưa chạy được phần nhận giọng. Bạn cập nhật trình duyệt hoặc dùng app Xanh24 Go! trên Android nhé.</p>"; return; }
    var on = V.on();
    vo.innerHTML = '<h2>Xác nhận giọng nói <span class="tg ' + (on ? "ok" : "") + '">' + (on ? "Đang bật trên máy này" : "Chưa bật") + "</span></h2>" + (note ? "<p><b>" + esc(note) + "</b></p>" : "") +
      (on ? "<p>Khi hỏi bằng giọng nói, Mai chỉ nói chuyện riêng của bạn nếu nghe đúng giọng bạn. Giọng khác thì Mai trả lời như với khách. Giọng khàn thì bạn nhập mã số.</p><div class=\"bs\"><button class=\"btn sec\" id=\"vT\">Thử giọng</button><button class=\"btn sec\" id=\"vA\">Ghi lại</button><button class=\"btn sec\" id=\"vX\">Tắt và xoá dấu giọng</button></div><p class=\"st\" id=\"vS\" role=\"status\"></p>"
        : "<p>Đọc 6 câu ngắn, chừng một phút. Sau đó người khác cầm máy hỏi Mai bằng giọng nói thì Mai không kể chuyện riêng của bạn.</p><ul><li>Dấu giọng là dữ liệu sinh trắc. Nó chỉ nằm trong máy này, không gửi lên mạng.</li><li>Lần đầu tải khoảng 11 MB. Đổi máy, đổi trình duyệt thì ghi lại.</li><li>Nhận giọng có lúc nhầm, nhất là người nhà giọng giống nhau, và không chặn được người gõ chữ. Đừng coi như mật khẩu.</li></ul>" +
        '<label class="ag"><input type="checkbox" id="vC"><span>Tôi đồng ý cho Xanh24 Go! tạo dấu giọng của tôi và giữ trên máy này</span></label><div class="bs"><button class="btn pri" id="vG" disabled>Bắt đầu ghi giọng</button></div>');
    if (on) {
      $("#vT").onclick = function () { var s = $("#vS"); this.disabled = true; s.textContent = "Bạn nói một câu bất kỳ…"; record(s).then(function (x) { return V.who(x); }).then(function (w) { s.textContent = w === "me" ? "Đúng giọng bạn rồi (giống " + V.score[0] + ", cần từ " + V.score[1] + ")." : w === "other" ? "Mai nghe chưa giống giọng bạn (giống " + V.score[0] + ", cần từ " + V.score[1] + "). Thử lại ở chỗ yên, hoặc ghi lại." : "Câu hơi ngắn, bạn nói dài hơn nhé."; }, function (e) { s.textContent = why(e); }).then(function () { var b = $("#vT"); if (b) b.disabled = false; }); };
      $("#vA").onclick = function () { V.ask("Mã số để ghi lại giọng").then(function (y) { if (y) begin(); }); };
      $("#vX").onclick = function () { V.ask("Mã số để xoá dấu giọng").then(function (y) { if (y) { V.wipe(); voice("Đã xoá dấu giọng trên máy này."); } }); };
    } else { $("#vC").onchange = function () { $("#vG").disabled = !this.checked; }; $("#vG").onclick = begin; }
  }
  var why = function (e) { return e && /NotAllowed|Security/.test(e.name) ? MIC : e && e.name === "NotFoundError" ? "Máy này chưa có micro." : "Chưa ghi được, bạn kiểm tra mạng rồi thử lại nhé."; };
  /** Ghi một câu: tự dừng khi im 1,3 giây sau khi đã nói. Tiếng chỉ xử lý trên máy. */
  function record(s) {
    return navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}).then(function (st) {
      return new Promise(function (ok, bad) {
        var rec = new MediaRecorder(st), ch = [], ac = new (window.AudioContext || window.webkitAudioContext)(), an = ac.createAnalyser(), b, t0 = Date.now(), spoke = 0, last = 0;
        an.fftSize = 1024; ac.createMediaStreamSource(st).connect(an); b = new Uint8Array(an.fftSize); rec.ondataavailable = function (e) { ch.push(e.data); };
        rec.onstop = function () { clearInterval(tm); st.getTracks().forEach(function (t) { t.stop(); }); ac.close(); s.textContent = "Mai đang nghe lại…"; V.pcm(new Blob(ch, {type: rec.mimeType})).then(ok, bad); };
        var tm = setInterval(function () { an.getByteTimeDomainData(b); var q = 0; for (var i = 0; i < b.length; i++) { var v = (b[i] - 128) / 128; q += v * v; } if (Math.sqrt(q / b.length) > 0.03) { spoke++; last = Date.now(); }
          if ((spoke > 2 && Date.now() - last > 1300) || Date.now() - t0 > (spoke > 2 ? 14000 : 7000)) if (rec.state !== "inactive") rec.stop(); }, 100);
        rec.start();
      });
    });
  }
  function begin() { V.begin(); vo.innerHTML = "<h2>Đang chuẩn bị</h2><p>Mai đang tải phần nhận giọng, lần đầu có thể mất nửa phút.</p>"; V.ai({k: "load", what: "voice"}).then(function () { line(0); }, function () { voice("Chưa tải được phần nhận giọng, bạn kiểm tra mạng rồi thử lại nhé."); }); }
  function line(i, note) {
    if (i >= LINES.length) return code();
    vo.innerHTML = "<h2>Câu " + (i + 1) + " trên " + LINES.length + '</h2><p class="st" id="vS" role="status">' + esc(note || "Chỉ mình bạn đọc, giọng như ngày thường, ở chỗ yên.") + '</p><p class="ln">' + esc(LINES[i]) + '</p><div class="bs"><button class="btn pri" id="vR">Bắt đầu đọc</button><button class="btn sec" id="vN">Để sau</button></div>';
    $("#vN").onclick = function () { voice(); };
    $("#vR").onclick = function () { var s = $("#vS"), n = $("#vN"); this.disabled = n.disabled = true; this.textContent = "Đang nghe…"; record(s).then(V.add).then(function (r) { line(r ? i : i + 1, r === "short" ? "Mai nghe chưa đủ, bạn đọc cả câu, to hơn một chút nhé." : r === "differs" ? "Câu này nghe khác giọng các câu trước, bạn đọc lại ở chỗ yên nhé." : "Tốt rồi, câu tiếp theo nhé."); }, function (e) { line(i, why(e)); }); };
    if (i || note) $("#vR").focus();
  }
  function code() {
    vo.innerHTML = '<h2>Đặt mã số bốn chữ số</h2><p>Dùng khi giọng khàn, khi Mai nhận nhầm, và khi tắt hoặc ghi lại giọng.</p><form id="vF"><input class="ln" style="width:100%;border:0;text-align:center;letter-spacing:.4em" inputmode="numeric" type="password" maxlength="4" autocomplete="off" aria-label="Mã số bốn chữ số" id="vP"><p class="st" id="vS" role="status"></p><button class="btn pri">Lưu</button></form>'; $("#vP").focus();
    $("#vF").onsubmit = function (e) { e.preventDefault(); var c = $("#vP").value; if (!/^\d{4}$/.test(c) || /^(\d)\1{3}$/.test(c) || c === "1234") { $("#vS").textContent = "Cần đủ bốn chữ số, khó đoán hơn một chút nhé."; return; }
      V.save(c).then(function (y) { voice(y ? "Xong rồi, Mai đã nhớ giọng bạn." : "Mai chưa ghi đủ giọng, bạn đọc lại từ đầu nhé."); }); };
  }

  // ---------------------------------------------------------------- chân dung
  var call = function (m, b) { return fetch("/api/public/kyc", {method: m, cache: "no-store", headers: Object.assign({Authorization: "Bearer " + A.token()}, b ? {"Content-Type": "application/json"} : {}), body: b ? JSON.stringify(b) : undefined}).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.error || "Mạng đang chậm, bạn thử lại nhé."); return j; }); }); };
  var TAG = {none: ["", "Chưa xác thực"], wait: ["wa", "Đang chờ duyệt"], ok: ["ok", "Đã xác thực"], no: ["no", "Cần chụp lại"]};
  function portrait(j, note) {
    if (!j.on) { fa.hidden = true; return; }
    var t = TAG[j.status] || TAG.none; fa.hidden = false;
    fa.innerHTML = '<h2>Xác thực chân dung <span class="tg ' + t[0] + '">' + t[1] + "</span></h2>" + (note || j.reason ? "<p><b>" + esc(note || j.reason) + "</b></p>" : "") +
      (j.status === "wait" ? "<p>Ảnh đã gửi an toàn. Nhân viên Xanh24 sẽ xem và trả lời trên trang này.</p>" : j.status === "ok" ? "<p>Xanh24 đã duyệt ảnh chân dung của tài khoản này.</p>" :
        "<p>Chụp trực tiếp bằng camera trước, chừng 15 giây: nhìn thẳng, rồi quay đầu theo hướng dẫn.</p><ul><li>Xanh24 nhận 2 ảnh, mã hoá rồi mới lưu. Chỉ quản trị viên cấp cao nhất mở được, mỗi lần mở đều ghi nhật ký.</li><li>Ảnh dùng để biết tài khoản có người thật và ảnh khớp với hồ sơ. Không dùng cho quảng cáo, không chuyển cho bên khác.</li><li>Duyệt xong Xanh24 xoá ảnh quay đầu, giữ một ảnh chân dung tới khi bạn xoá. Không xác thực thì bạn vẫn dùng Xanh24 bình thường.</li></ul>" +
        '<label class="ag"><input type="checkbox" id="fC"><span>Tôi từ 16 tuổi trở lên và đồng ý cho Xanh24 xử lý ảnh chân dung của tôi như trên</span></label>') +
      '<div class="bs">' + (j.status === "wait" || j.status === "ok" ? '<button class="btn sec" id="fX">Xoá ảnh và kết quả</button>' : '<button class="btn pri" id="fG" disabled>Bắt đầu chụp</button>') + "</div>";
    if ($("#fX")) $("#fX").onclick = function () { var b = this; if (!b.dataset.y) { b.dataset.y = 1; b.textContent = "Bấm lần nữa để xoá"; return; } b.disabled = true; call("DELETE").then(function () { portrait({on: true, status: "none"}, "Đã xoá ảnh và kết quả."); }, function (e) { b.disabled = false; b.textContent = e.message; }); };
    else { $("#fC").onchange = function () { $("#fG").disabled = !this.checked; }; $("#fG").onclick = shoot; }
  }
  /** Đầu quay bao nhiêu: vị trí mũi so với giữa hai mắt, chia khoảng cách hai mắt. Dương là quay về bên trái của người chụp. */
  var yaw = function (f) { var a = f.p[0], b = f.p[1], n = f.p[2]; return (n[0] - (a[0] + b[0]) / 2) / Math.max(1, Math.hypot(b[0] - a[0], b[1] - a[1])); };
  function shoot() {
    var st = null, done = false, turn = crypto.getRandomValues(new Uint8Array(1))[0] & 1 ? "left" : "right";
    var d = document.createElement("div"); d.className = "cam"; d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); d.setAttribute("aria-label", "Chụp chân dung");
    d.innerHTML = '<h2 role="status" aria-live="assertive">Đang mở camera…</h2><div class="v"><video playsinline muted></video></div><div class="dt"><i></i><i></i><i></i></div><button class="btn">Để sau</button>'; document.body.appendChild(d);
    var h = d.querySelector("h2"), v = d.querySelector("video"), ring = d.querySelector(".v"), dots = d.querySelectorAll("i"), said = "";
    var say = function (t) { if (t !== said) { said = t; h.textContent = t; } }, lost = function () { if (document.hidden) end(); };
    var end = function () { if (done) return; done = true; if (st) st.getTracks().forEach(function (t) { t.stop(); }); d.remove(); document.removeEventListener("visibilitychange", lost); };
    document.addEventListener("visibilitychange", lost); d.querySelector("button").onclick = end; d.querySelector("button").focus();
    var small = document.createElement("canvas"); small.width = small.height = 640; var sx = small.getContext("2d", {willReadFrequently: true});
    var see = function () { var W = v.videoWidth, H = v.videoHeight, k = 640 / Math.max(W, H); sx.fillRect(0, 0, 640, 640); sx.drawImage(v, 0, 0, W * k, H * k); var im = sx.getImageData(0, 0, 640, 640);
      return V.ai({k: "face", rgba: im.data, w: 640, h: 640}, [im.data.buffer]).then(function (l) { return {l: l.filter(function (f) { return f.w > 40; }), W: W * k, H: H * k}; }); };
    var snap = function (f, k) { // cắt quanh khuôn mặt, tỉ lệ 3:4
      var s = 1 / k, w = Math.min(v.videoWidth, f.w * 2 * s), hh = Math.min(v.videoHeight, w * 4 / 3); w = hh * 3 / 4; var x = Math.max(0, Math.min(v.videoWidth - w, (f.x + f.w / 2) * s - w / 2)), y = Math.max(0, Math.min(v.videoHeight - hh, (f.y + f.h / 2) * s - hh / 2));
      var c = document.createElement("canvas"); c.width = 600; c.height = 800; c.getContext("2d").drawImage(v, x, y, w, hh, 0, 0, 600, 800); return c.toDataURL("image/jpeg", .88); };
    var LOOK = {left: "Từ từ quay đầu sang trái", right: "Từ từ quay đầu sang phải"};
    (async function () {
      st = await navigator.mediaDevices.getUserMedia({video: {facingMode: "user", width: {ideal: 1280}, height: {ideal: 960}}, audio: false}); if (done) { st.getTracks().forEach(function (t) { t.stop(); }); return; }
      v.srcObject = st; await v.play(); say("Đang chuẩn bị…"); await V.ai({k: "load", what: "face"});
      var step = 0, good = 0, miss = 0, y0 = 0, front = "", side = "", at = Date.now(), prev = null;
      while (!done) {
        var r = await see(), f = r.l[0], k = 640 / Math.max(v.videoWidth, v.videoHeight); if (done) return;
        if (Date.now() - at > 25000) { step = good = 0; front = side = ""; at = Date.now(); dots.forEach(function (x) { x.className = ""; }); say("Mình làm lại từ đầu nhé, nhìn thẳng vào máy"); await sleep(1500); continue; }
        var jump = prev && f && Math.hypot(f.x + f.w / 2 - prev.x - prev.w / 2, f.y + f.h / 2 - prev.y - prev.h / 2) > f.w * .9; prev = f || prev;
        if (r.l.length !== 1 || jump) { good = 0; ring.classList.remove("on"); if (++miss > 6 && step) { step = 0; front = side = ""; dots.forEach(function (x) { x.className = ""; }); } say(r.l.length > 1 ? "Chỉ mình bạn trong khung hình nhé" : "Đưa khuôn mặt vào khung"); await sleep(80); continue; } // mất mặt giữa chừng: làm lại, tránh thay người
        miss = 0; var y = yaw(f), big = f.w / r.W, mid = Math.abs((f.x + f.w / 2) / r.W - .5) < .2, ok;
        if (step === 1) { ok = (turn === "left" ? y - y0 : y0 - y) > .22; say(LOOK[turn]); }
        else { ok = Math.abs(y) < .13 && big > .24 && big < .72 && mid; say(big <= .24 ? "Lại gần hơn một chút" : big >= .72 ? "Lùi ra một chút" : !mid ? "Đưa khuôn mặt vào giữa khung" : step ? "Quay lại nhìn thẳng" : "Nhìn thẳng vào máy, giữ yên"); }
        ring.classList.toggle("on", ok); good = ok ? good + 1 : 0;
        if (good >= 2) { good = 0; if (step === 0) { front = snap(f, k); y0 = y; } if (step === 1) side = snap(f, k); dots[step].className = "on"; step++; at = Date.now(); if (navigator.vibrate) navigator.vibrate(40); if (step === 3) { end(); return review(front, side, turn); } }
        await sleep(60);
      }
    })().catch(function (e) { if (done) return; end(); portrait({on: true, status: "none"}, /NotAllowed|Security/.test(e.name) ? CAM : e.name === "NotFoundError" ? "Máy này chưa có camera." : "Chưa chụp được, bạn kiểm tra mạng rồi thử lại nhé."); });
  }
  function review(front, side, turn) {
    fa.innerHTML = '<h2>Xem lại rồi gửi</h2><p>Ảnh rõ mặt, đủ sáng thì duyệt nhanh hơn.</p><div class="pv"><img alt="Ảnh nhìn thẳng"><img alt="Ảnh quay đầu"></div><div class="bs"><button class="btn pri" id="fS">Gửi để duyệt</button><button class="btn sec" id="fR">Chụp lại</button><button class="btn sec" id="fN">Thôi</button></div><p class="st" id="fM" role="status"></p>';
    var im = fa.querySelectorAll("img"); im[0].src = front; im[1].src = side; $("#fS").focus(); $("#fR").onclick = shoot; $("#fN").onclick = function () { portrait({on: true, status: "none"}); };
    $("#fS").onclick = function () { var b = this; b.disabled = true; $("#fM").textContent = "Đang gửi…"; call("POST", {agree: true, front: front, side: side, turn: turn}).then(function () { portrait({on: true, status: "wait"}); }, function (e) { b.disabled = false; $("#fM").textContent = e.message; }); };
  }

  function show() {
    var on = !!A.token(); $("#lg").hidden = on; vo.hidden = fa.hidden = true; if (!on) return;
    voice(); call("GET").then(portrait, function () { fa.hidden = false; fa.innerHTML = "<h2>Xác thực chân dung</h2><p>Chưa tải được, bạn mở lại trang giúp nhé.</p>"; });
  }
  A.onChange(show); show();
})();
