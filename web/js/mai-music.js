/* Mai mở nhạc trong ô chat (server/mai_music.py) và thẻ tin thời sự (server/mai_news.py).
 *
 * Khung phát nằm ngoài khung trò chuyện (#mus) để hỏi tiếp Mai mà nhạc không bị ngắt. Luật YouTube: trình phát chính thức, khung ≥ 200×200,
 * không che, không phát khi khuất → khoá máy thì tạm dừng. Để nhạc không ngắt mà hình vẫn hiện: đóng cửa sổ Mai thì trình phát thu vào khung nhỏ
 * ở góc trang (mini); app Android thì sang ứng dụng khác vẫn chạy trong khung nổi của máy (x24Pip, android/go và android/mai).
 * Toàn màn hình (full) phóng cả khối trình phát, nút nằm cạnh chứ không đè lên hình.
 * Mai nói hoặc đang nghe micro thì nhạc tạm dừng, xong lại chạy tiếp. Hết giờ hẹn: nhỏ dần rồi nghỉ.
 */
(function () {
  "use strict";
  var W = window, D = document, P = null, S = null, api = null, tick = null, lock = null, speakId = 0, busy = {say: 0, mic: false}, unsure = null, making = false, LAST = null, FULL = false, DIM = false;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
  var ls = function (k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; };
  var $ = function (s) { return D.querySelector(s); };
  // iPhone / iPad không cho trang web chỉnh âm lượng: gán xong đọc lại vẫn là 1
  var canVol = (function () { try { var a = D.createElement("audio"); a.volume = 0.5; return Math.abs(a.volume - 0.5) < 0.01; } catch (e) { return true; } })();
  var IC = {play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12.5-7.5z"/></svg>', pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4.5h4.4v15H6zM13.6 4.5H18v15h-4.4z"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4.5v15l10-7.5zM16 4.5h3.2v15H16z"/></svg>',
    full: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h6v2.4H6.4V10H4zM14 4h6v6h-2.4V6.4H14zM4 14h2.4v3.6H10V20H4zM17.6 14H20v6h-6v-2.4h3.6z"/></svg>', small: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4h2.4v6.4H4V8h4zM13.6 4H16v4h4v2.4h-6.4zM4 13.6h6.4V20H8v-4H4zM13.6 13.6H20V16h-4v4h-2.4z"/></svg>'};
  var css = ".mus{display:flex;gap:10px;background:#fff;border:1px solid #E3EAE5;border-radius:16px;padding:8px;margin:0 0 8px;flex:none}" +
    ".mus .pl{flex:0 0 200px;width:200px;height:200px;background:#000;border-radius:10px;overflow:hidden}.mus .pl iframe{display:block;width:100%;height:100%;border:0}" +
    "@media(min-width:700px){.mus .pl{flex-basis:356px;width:356px}}" +
    ".mus .ct{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px;justify-content:space-between}.mus .rw{display:flex;gap:6px;align-items:center}" +
    ".mus button{font:inherit;font-weight:700;min-height:44px;border-radius:12px;border:1.5px solid #CFE0D6;background:#F3FAF5;color:#0B5D30;cursor:pointer;padding:0 6px;flex:1;min-width:0;line-height:1.15}" +
    ".mus button.go{background:#008B3E;border-color:#008B3E;color:#fff}.mus button svg{width:24px;height:24px;fill:currentColor;display:block;margin:auto}.mus .vo{flex:0 0 42px;text-align:center;font-weight:700;font-size:.92rem}" +
    ".mus .vb{font-size:1.5rem}.mus .of{background:#fff;color:#8A1F11;border-color:#E9C9C3}.mus .nt{font-size:.88rem;line-height:1.3;color:#374151}.mus .nt:empty{display:none}.mus small a{color:#5B6470}" +
    ".mcd{background:#fff;border:1px solid #E3EAE5;border-radius:16px;overflow:hidden;max-width:92%;width:100%;flex:none}.mcd a,.mcd button.r{display:flex;gap:10px;align-items:center;width:100%;text-align:left;font:inherit;color:#111827;background:none;border:0;border-top:1px solid #EEF2EF;padding:9px 11px;min-height:60px;cursor:pointer;text-decoration:none}" +
    ".mcd>:first-child{border-top:0}.mcd .r img{width:84px;height:47px;object-fit:cover;border-radius:8px;flex:none;background:#E5E7EB}.mcd .r span,.mcd a span{flex:1;min-width:0}.mcd b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:600;line-height:1.3}" +
    ".mcd small{color:#5B6470;display:block;margin-top:2px}.mcd .r.on{background:#EAF7EF}.mcd a.yt{justify-content:center;color:#0B5D30;font-weight:700;min-height:48px}";
  // toàn màn hình, khung nhỏ, khung nổi của máy: cùng một trình phát, chỉ đổi khung nên nhạc không ngắt
  css += "body.mfull #mus,body.mmini #mus,body.mpip #mus{position:fixed;inset:0;z-index:2147483000;background:#000;margin:0;display:flex;flex-direction:column}body.mfull,body.mmini,body.mpip{overflow:hidden}" +
    "body.mfull .mus,body.mmini .mus,body.mpip .mus{flex:1;min-height:0;flex-direction:column;background:#000;border:0;border-radius:0;padding:0;margin:0;gap:0}body.mfull .mus .pl,body.mmini .mus .pl,body.mpip .mus .pl{flex:1 1 0;width:100%;height:auto;min-height:0;border-radius:0}" +
    "body.mfull .mus .ct{flex:none;flex-direction:row;padding:8px max(10px,env(safe-area-inset-right)) calc(8px + env(safe-area-inset-bottom)) max(10px,env(safe-area-inset-left));gap:8px}body.mfull .mus .rw{flex:1}body.mfull .mus .vo{color:#fff}body.mfull .mus .tm,body.mfull #mus>.nt,body.mfull .mus .nt2{display:none}body.mfull .mus .rw:has(.tm){display:none}" +
    "body.mpip .mus .ct,body.mpip #mus>.nt,body.mmini #mus>.nt{display:none}.mus [data-mu=big]{display:none}body.mmini .mus [data-mu=big]{display:block}body.mmini .mus .ct{flex:none;flex-direction:row;gap:6px;padding:6px}body.mmini .mus .rw{flex:1}body.mmini .mus .rw:has(.vb),body.mmini .mus .rw:has(.tm),body.mmini .mus .nt2,body.mmini .mus [data-mu=next],body.mmini .mus [data-mu=full]{display:none}body.mmini .mus .rw:has(.of){flex:0 0 44px}body.mmini .mus .of{font-size:0}body.mmini .mus .of:after{content:'✕';font-size:1.1rem}" +
    "body.mdim:after{content:'';position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.72);pointer-events:none}body.mdim #mus{position:relative;z-index:2001}body.mdim.mfull #mus{position:fixed;z-index:2147483000}";
  var st = D.createElement("style"); st.textContent = css; D.head.appendChild(st);

  // ---------------------------------------------------------------- phần máy: app Xanh24 Go! (X24GoPort ở trang ngoài cùng), app Cho ông bà (X24Host do mai.js đặt)
  var T = W; try { if (W.top.location.origin === location.origin) T = W.top; } catch (e) {}
  var GO = !!(T.X24GoCan && T.X24GoPort);
  function host(o) { try { if (GO) T.X24GoPort.postMessage(JSON.stringify(o)); else if (W.X24Host) W.X24Host(o); } catch (e) {} }
  var app = function () { return GO || !!W.X24Host; };
  var SHEET = T !== W && T.document.getElementById("x24mai");
  var told = "";
  /** Báo app: đang phát (giữ màn sáng, rời app thì thu vào khung nổi) hay không. */
  function tell() { var on = !!(S && S.want && !S.over); if (String(on) !== told) { told = String(on); host({k: "music", on: on}); } }
  function full(on, tap) {
    if (FULL === !!on) return; FULL = !!on;
    D.body.classList.toggle("mfull", FULL); if (SHEET) SHEET.classList.toggle("full", FULL);
    if (app()) host({k: "full", on: FULL});
    else try { // trình duyệt chỉ cho ẩn thanh địa chỉ khi vừa chạm; gọi bằng lời thì khối phát vẫn chiếm trọn trang
      var d = T.document;
      if (FULL && d.documentElement.requestFullscreen) d.documentElement.requestFullscreen().then(function () { if (T.screen.orientation && T.screen.orientation.lock) return T.screen.orientation.lock("landscape"); }).catch(function () {});
      if (!FULL && d.fullscreenElement) d.exitFullscreen().catch(function () {});
    } catch (e) {}
    paint();
  }
  T.document.addEventListener("fullscreenchange", function () { if (!T.document.fullscreenElement && FULL && !app()) full(false); });
  D.addEventListener("keydown", function (e) { if (e.key === "Escape" && FULL) full(false); });
  /** App gọi khi vào / ra khung nổi của máy. */
  T.x24Pip = function (on) { D.body.classList.toggle("mpip", !!on && !!S); if (SHEET) SHEET.classList.toggle("pip", !!on && !!S); };
  /** Nút Quay lại: đang toàn màn hình thì thu nhỏ trước. */
  T.x24MusBack = function () { if (!FULL) return false; full(false); return true; };
  function bright(c) {
    if (app()) return host({k: "bright", to: c.to, v: c.v || 0});
    DIM = !(c.to === "lit" || c.to === "auto" || (c.to === "level" && c.v > 60)); D.body.classList.toggle("mdim", DIM);
  }

  function canLock() { return GO ? !!T.X24GoCan.lock : !!(W.X24Host && W.X24CanLock); }
  /** Tắt màn hình (khoá máy): đợi Mai nói xong câu trả lời rồi mới tắt, nhạc dừng hẳn để lúc mở máy không tự kêu. Chưa có quyền thì app hỏi ngay. */
  var LK = 0;
  function lockPhone() {
    if (!canLock()) return;
    clearTimeout(LK);
    if (!T.X24LockOk) { LK = setTimeout(function () { host({k: "lock"}); }, 600); return; }
    var t0 = Date.now(), n0 = speakId, go = function () {
      var t = Date.now() - t0, spoke = speakId !== n0;
      if (t < 15000 && (busy.say || (!spoke && W.MaiSpeak && t < 3000))) { LK = setTimeout(go, 250); return; }
      LK = setTimeout(function () { if (S) { S.want = false; sync(); paint(); } host({k: "lock"}); }, 500);
    };
    go();
  }

  function load() {
    if (W.YT && W.YT.Player) return Promise.resolve();
    if (!api) api = new Promise(function (ok, no) {
      var old = W.onYouTubeIframeAPIReady; W.onYouTubeIframeAPIReady = function () { if (old) old(); ok(); };
      var s = D.createElement("script"); s.src = "https://www.youtube.com/iframe_api"; s.onerror = function () { api = null; no(new Error("mạng")); }; D.head.appendChild(s);
      setTimeout(function () { if (!(W.YT && W.YT.Player)) { api = null; no(new Error("chậm")); } }, 15000);
    });
    return api;
  }
  var mmss = function (s) { var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = Math.floor(s % 60); return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
  var today = function (add) { var k = new Date().toLocaleDateString("sv"), v = {}; try { v = JSON.parse(ls("x24_mus_day") || "{}") || {}; } catch (e) {} if (v.d !== k) v = {d: k, s: 0}; if (add) { v.s += add; ls("x24_mus_day", JSON.stringify(v)); } return v.s; };
  var isPlaying = function () { try { return !!(P && P.getPlayerState && P.getPlayerState() === 1); } catch (e) { return false; } };
  /** Khung phát đang khuất: đã rời trang, hoặc đã đóng cửa sổ "Hỏi Mai" (khung /guest nhúng bị ẩn). */
  function hidden() { if (D.hidden) return true; try { return !!(W.frameElement && !W.frameElement.getClientRects().length); } catch (e) { return false; } }
  var held = function () { return !!(busy.say || busy.mic) || hidden(); };

  function note(t) { if (S) { S.note = t || ""; var n = $("#mus .nt"); if (n) n.textContent = S.note; } }
  function dock() {
    var h = $("#mus"); if (!h) return;
    if (!S) { h.hidden = true; h.innerHTML = ""; return; }
    if (!$("#mus .mus")) {
      h.hidden = false;
      h.innerHTML = '<section class="mus" aria-label="Nghe nhạc cùng Mai"><div class="pl"><div id="musP"></div></div><div class="ct">' +
        '<div class="rw"><button class="go" data-mu="toggle"></button><button data-mu="big" aria-label="Mở lại cửa sổ Mai">' + IC.full + '</button><button data-mu="next" aria-label="Bài khác">' + IC.next + '</button><button data-mu="full"></button></div>' +
        (canVol ? '<div class="rw"><button class="vb" data-mu="down" aria-label="Nhỏ tiếng">−</button><span class="vo" aria-live="polite"></span><button class="vb" data-mu="up" aria-label="To tiếng">+</button></div>' : '<div class="nt2" style="font-size:.88rem;line-height:1.3">To nhỏ: bấm nút ở cạnh máy</div>') +
        '<div class="rw"><button data-mu="timer" class="tm"></button></div><div class="rw"><button class="of" data-mu="stop" aria-label="Tắt"></button></div></div></section>' +
        '<div class="nt" role="status" aria-live="polite" style="font-size:.95rem;padding:0 4px 8px"></div>';
      h.onclick = function (ev) { var b = ev.target.closest("[data-mu]"); if (b) { ev.preventDefault(); run({cmd: b.dataset.mu}, true); } };
    }
    paint();
  }
  function paint() {
    if (!S || !$("#mus .mus")) return;
    var g = $('#mus [data-mu="toggle"]'), on = S.want && !S.over; g.innerHTML = on ? IC.pause : IC.play; g.setAttribute("aria-label", on ? "Tạm dừng" : "Nghe tiếp");
    var fb = $('#mus [data-mu="full"]'); fb.innerHTML = FULL ? IC.small : IC.full; fb.setAttribute("aria-label", FULL ? "Thu nhỏ" : "Toàn màn hình");
    if (!D.body.classList.contains("mmini")) $("#mus .of").textContent = S.film ? "Tắt phim" : "Tắt nhạc";
    var v = $("#mus .vo"); if (v) v.textContent = S.vol + "%";
    $("#mus .tm").textContent = S.over ? "Nghe thêm 15 phút" : "⏰ Còn " + Math.max(1, Math.ceil(S.left / 60)) + " phút";
    $("#mus .tm").setAttribute("aria-label", S.over ? "Nghe thêm 15 phút" : "Còn " + Math.max(1, Math.ceil(S.left / 60)) + " phút thì tự nghỉ. Bấm để đổi giờ");
    var n = $("#mus>.nt"); if (n) n.textContent = S.note || "";
    D.querySelectorAll(".mcd .r").forEach(function (b) { b.classList.toggle("on", b.dataset.vid === S.items[S.i].id); });
  }
  function volume(v, soft) { if (!P || !P.setVolume || !canVol) return; try { P.unMute(); P.setVolume(Math.round(v)); } catch (e) {} if (!soft) paint(); }
  function awake(on) {
    if (on && !lock && navigator.wakeLock) { lock = "…"; navigator.wakeLock.request("screen").then(function (l) { if (!S || !S.want) return l.release(); lock = l; l.addEventListener("release", function () { lock = null; }); }).catch(function () { lock = null; }); }
    if (!on && lock && lock.release) { lock.release().catch(function () {}); lock = null; }
  }
  /** Cho trình phát theo đúng ý muốn hiện tại: chạy khi khách muốn nghe và không vướng Mai nói / micro / khuất màn. */
  function sync() {
    tell();
    if (!S || !S.ready) return;
    clearTimeout(unsure);
    try { if (S.want && !S.over && !held()) {
      P.playVideo(); awake(true);
      unsure = setTimeout(function () { if (S && S.want && !held() && !isPlaying() && P.getPlayerState() !== 3) note("Chạm vào nút ▶ trong khung hình để bắt đầu nghe."); }, 2600);
    } else { P.pauseVideo(); awake(false); } } catch (e) {}
  }
  function open(i) {
    S.i = (i + S.items.length) % S.items.length; S.note = "";
    if (S.ready) { try { if (held() || !S.want) P.cueVideoById(S.items[S.i].id); else P.loadVideoById(S.items[S.i].id); } catch (e) {} volume(S.vol); sync(); }
    paint();
  }
  function start(m, i, wait) {
    if (!m || !m.items || !m.items.length) return;
    var v = parseInt(ls("x24_mus_vol"), 10) || m.vol || 50; if (m.vol < 50) v = Math.min(v, m.vol);
    var keep = S && S.ready;
    LAST = null;
    S = {film: !!m.film, items: m.items, i: i || 0, name: m.name || "", url: m.url || "", mins: m.mins || 30, left: (m.mins || 30) * 60, vol: v, want: true, ready: keep, bad: 0, run: S ? S.run : 0};
    dock();
    if (!tick) tick = setInterval(second, 1000);
    if (keep) return setTimeout(function () { if (S) open(S.i); }, wait || 0);
    if (making || $("#musP").tagName === "IFRAME") return;
    making = true;
    load().then(function () {
      making = false;
      if (!S || !$("#musP") || $("#musP").tagName === "IFRAME") return;
      P = new W.YT.Player("musP", {width: "100%", height: "100%", videoId: S.items[S.i].id, playerVars: {playsinline: 1, rel: 0, hl: "vi", cc_load_policy: 0, origin: location.origin},
        events: {onReady: function () { if (!S) return; S.ready = true; volume(S.vol); if (P.getVideoData && (P.getVideoData() || {}).video_id !== S.items[S.i].id) open(S.i); else sync(); },
          onStateChange: function (e) {
            if (!S) return;
            if (e.data === 1) { clearTimeout(unsure); S.bad = 0; if (S.over) { S.over = false; S.left = 900; } if (held()) return sync(); S.want = true; volume(S.vol, true); awake(true); if (/^Chạm/.test(S.note || "")) S.note = ""; paint(); }
            if (e.data === 2 && !held() && S.want) { S.want = false; awake(false); paint(); }   // khách bấm dừng ngay trong khung YouTube
            if (e.data === 0) open(S.i + 1);
          },
          onError: function () { if (!S) return; if (++S.bad >= S.items.length) { S.want = false; paint(); return note("Mấy bài này chưa mở được. Thử nói tên khác giúp Mai nhé."); } open(S.i + 1); }}});
    }).catch(function () { making = false; note("Mạng chậm nên chưa mở được YouTube. Kiểm tra mạng rồi chọn lại bài nhé."); });
  }
  function second() {
    if (!S) return;
    if (held() && isPlaying()) return sync();
    if (!isPlaying()) return;
    S.left--; S.run = (S.run || 0) + 1; if (S.run % 15 === 0) today(15);
    if (S.left <= 20 && S.left > 0) volume(S.vol * S.left / 20, true);
    if (S.left <= 0) {
      S.over = true; S.want = false; sync(); volume(S.vol, true);
      var t = Math.max(1, Math.round(today() / 60));
      S.note = "Hết giờ nghe rồi ạ. Hôm nay đã nghe " + t + " phút." + (S.run >= 3600 ? " Để tai nghỉ khoảng 10 phút rồi hãy nghe tiếp." : ""); if (S.run >= 3600) S.run = 0;
    }
    if (S.left % 10 === 0 || S.over) paint();
  }
  function stop() { full(false); if (S) LAST = {m: {items: S.items, name: S.name, url: S.url, mins: S.mins, vol: S.vol, film: S.film}, i: S.i}; awake(false); clearTimeout(unsure); try { if (P && P.destroy) P.destroy(); } catch (e) {} P = null; S = null; if (tick) { clearInterval(tick); tick = null; } tell(); if (DIM) bright({to: "auto"}); if (D.body.classList.contains("mmini") && T.x24MaiGone) T.x24MaiGone(); dock(); D.querySelectorAll(".mcd .r.on").forEach(function (b) { b.classList.remove("on"); }); }
  function more(min) { S.left = min * 60; S.mins = min; if (S.over) { S.over = false; S.want = true; S.note = ""; volume(S.vol, true); sync(); } }
  function run(c, tap) {
    var k = c.cmd;
    if (k === "bright") return bright(c);
    if (k === "lock") return lockPhone();
    if (k === "play" && !S && LAST) { var l = LAST; return start(l.m, l.i); } // vừa tắt, giờ muốn nghe tiếp: mở lại đúng bài
    if (!S) return;
    if (k === "big") return T.x24OpenMai && T.x24OpenMai();
    if (k === "full" || k === "small") return full(k === "full" ? (tap ? !FULL : true) : false, tap);
    if (k === "toggle") { if (S.over) more(15); else { S.want = !S.want; sync(); } }
    if (k === "play") { if (S.over) more(15); S.want = true; sync(); }
    if (k === "pause") { S.want = false; sync(); }
    if (k === "stop") return stop();
    if (k === "next" || k === "prev") { S.want = true; if (S.over) more(15); open(S.i + (k === "next" ? 1 : -1)); }
    if (k === "up" || k === "down" || k === "vol") {
      if (!canVol) return note("Máy này chỉ chỉnh được tiếng bằng nút ở cạnh máy.");
      S.vol = k === "vol" ? c.v : Math.max(10, Math.min(100, S.vol + (k === "up" ? 10 : -10))); ls("x24_mus_vol", S.vol); volume(S.vol);
      S.note = S.vol > 60 ? "Mức này hơi to, nghe lâu dễ hại tai." : "";
    }
    if (k === "timer") { if (tap && !S.over) { var o = [15, 30, 60], n = Math.ceil(S.left / 60); more(o.find(function (x) { return x > n; }) || 15); } else more(tap ? 15 : c.v || 30); }
    paint();
  }

  // Mai cất tiếng thì nhạc nhường, nói xong nhạc chạy tiếp
  if (W.MaiSpeak) {
    var say0 = W.MaiSpeak.say;
    W.MaiSpeak.say = function (text, lang, o) {
      var id = busy.say = ++speakId, end = o && o.onEnd, free = function () { if (busy.say === id) { busy.say = 0; sync(); } };
      if (S) sync();
      var p = say0(text, lang, Object.assign({}, o, {onEnd: function () { free(); if (end) end(); }}));
      p.then(function (ok) { if (!ok) free(); }, free);
      return p;
    };
  }
  D.addEventListener("visibilitychange", sync);
  W.addEventListener("pagehide", function () { try { if (P) P.pauseVideo(); } catch (e) {} });

  /** Đã đăng nhập và chạm mở phim: Mai nhớ thể loại để hôm sau gợi ý hợp hơn. */
  function seen(v) { var t = W.X24Auth && X24Auth.token && X24Auth.token(); if (!v || !t) return; fetch("/api/public/movies/opened", {method: "POST", headers: {"Content-Type": "application/json", Authorization: "Bearer " + t}, body: JSON.stringify({id: v.id})}).catch(function () {}); }

  /** Nhờ app Zing MP3 trên máy phát (tắt màn hình vẫn nghe): app Xanh24 mở thẳng đúng bài, trình duyệt thì ra trang tìm của Zing. */
  function canZing() { return GO ? !!T.X24GoCan.zing : !!(W.X24Host && W.X24Zing); }
  function zing(q) { if (S) { S.want = false; try { P && P.pauseVideo && P.pauseVideo(); } catch (e) {} tell(); paint(); } if (canZing()) { host({k: "zing", q: q || ""}); return true; } return false; }
  function zbtn(q) { return '<a class="yt" data-zing="' + esc(q || "") + '" href="https://zingmp3.vn/' + (q ? "tim-kiem/tat-ca?q=" + encodeURIComponent(q) : "") + '" target="_blank" rel="noopener">' + (q ? "Nghe khi tắt màn hình bằng Zing MP3" : "Mở Zing MP3") + "</a>"; }
  D.addEventListener("click", function (e) { var a = e.target.closest && e.target.closest("[data-zing]"); if (a && zing(a.getAttribute("data-zing"))) { e.preventDefault(); e.stopPropagation(); } }, true);

  var SRC = {};
  W.MaiMusic = {
    chips: ["Mở nhạc bolero xưa cho tôi nghe", "Đọc tin thời sự hôm nay cho tôi nghe"],  // cùng câu với SUGGEST ở máy chủ
    playing: function () { return !!S; },
    active: function () { return !!(S && S.want && !S.over); },
    mini: function (on) { if (on) full(false); D.body.classList.toggle("mmini", !!on && !!S); if (S) paint(); sync(); },
    /** Máy làm được gì với màn hình, gửi kèm câu hỏi: 1 = trình duyệt, 2 = app chỉ chỉnh được độ sáng, 3 = app tắt được màn hình, 4 = tắt được nhưng còn phải xin phép lần đầu. */
    scr: function () { return !app() ? 1 : !canLock() ? 2 : T.X24LockOk ? 3 : 4; },
    mic: function (on) { if (busy.mic !== !!on) { busy.mic = !!on; sync(); } },
    /** Vừa nhận câu trả lời của Mai: mở bài mới hoặc làm theo lệnh. Chờ một nhịp để Mai kịp cất tiếng trước. */
    asked: function (j) { clearTimeout(LK); if (!j.music) return; if (j.music.zing) { if (canZing()) setTimeout(function () { zing(j.music.q); }, W.MaiSpeak ? 3500 : 800); return; } if (j.music.cmd) run(j.music); else if (!j.music.wait) start(j.music, 0, 350); },
    click: function (v) { var a = v.split("|"), m = SRC[a[0]]; if (!m) return; if (W.MaiSpeak) W.MaiSpeak.stop(); if (m.film) seen(m.items[+a[1]]); if (S && S.items === m.items) { S.want = true; if (S.over) more(15); return open(+a[1]); } start(m, +a[1]); },
    card: function (m, key) {
      var x = m.music; if (!x || x.cmd) return "";
      if (x.zing) return '<div class="mcd">' + zbtn(x.q) + "</div>";
      SRC[key] = x;
      return '<div class="mcd">' + (x.items || []).map(function (v, i) {
        return '<button class="r' + (S && S.items[S.i].id === v.id ? " on" : "") + '" data-music="' + esc(key) + "|" + i + '" data-vid="' + esc(v.id) + '"><img src="https://i.ytimg.com/vi/' + encodeURIComponent(v.id) + '/mqdefault.jpg" alt="" loading="lazy"><span><b>' + esc(v.t) + "</b><small>" + esc(v.ch) + " · " + mmss(v.s) + "</small></span></button>";
      }).join("") + (/^https:\/\/www\.youtube\.com\//.test(x.url || "") ? '<a class="yt" href="' + esc(x.url) + '" target="_blank" rel="noopener">Tìm thêm trên YouTube</a>' : "") + (x.zq ? zbtn(x.zq) : "") + "</div>";
    },
    news: function (m) {
      return '<div class="mcd">' + (m.news || []).filter(function (n) { return /^https:\/\/(www\.)?(nhandan|vietnamplus)\.vn\//.test(n.u || ""); }).map(function (n) {
        return '<a href="' + esc(n.u) + '" target="_blank" rel="noopener"><span><b>' + esc(n.t) + "</b><small>" + esc(n.s) + (n.at ? " · " + new Date(n.at * 1000).toLocaleString("vi-VN", {hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit"}) : "") + " · Đọc bài gốc</small></span></a>";
      }).join("") + "</div>";
    }
  };
})();
