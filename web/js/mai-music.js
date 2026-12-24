/* Mai mở nhạc trong ô chat (server/mai_music.py) và thẻ tin thời sự (server/mai_news.py).
 *
 * Khung phát nằm ngoài khung trò chuyện (#mus) để hỏi tiếp Mai mà nhạc không bị ngắt. Luật YouTube: trình phát chính thức, khung ≥ 200×200,
 * không che, không phát khi khuất → rời trang / khoá máy / đóng cửa sổ Mai thì tạm dừng, đang nghe thì giữ màn hình sáng.
 * Mai nói hoặc đang nghe micro thì nhạc tạm dừng, xong lại chạy tiếp. Hết giờ hẹn: nhỏ dần rồi nghỉ.
 */
(function () {
  "use strict";
  var W = window, D = document, P = null, S = null, api = null, tick = null, lock = null, speakId = 0, busy = {say: 0, mic: false}, unsure = null, making = false;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
  var ls = function (k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; };
  var $ = function (s) { return D.querySelector(s); };
  // iPhone / iPad không cho trang web chỉnh âm lượng: gán xong đọc lại vẫn là 1
  var canVol = (function () { try { var a = D.createElement("audio"); a.volume = 0.5; return Math.abs(a.volume - 0.5) < 0.01; } catch (e) { return true; } })();
  var IC = {play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12.5-7.5z"/></svg>', pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4.5h4.4v15H6zM13.6 4.5H18v15h-4.4z"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4.5v15l10-7.5zM16 4.5h3.2v15H16z"/></svg>'};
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
  var st = D.createElement("style"); st.textContent = css; D.head.appendChild(st);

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
        '<div class="rw"><button class="go" data-mu="toggle"></button><button data-mu="next" aria-label="Bài khác">' + IC.next + '</button></div>' +
        (canVol ? '<div class="rw"><button class="vb" data-mu="down" aria-label="Nhỏ tiếng">−</button><span class="vo" aria-live="polite"></span><button class="vb" data-mu="up" aria-label="To tiếng">+</button></div>' : '<div class="nt2" style="font-size:.88rem;line-height:1.3">To nhỏ: bấm nút ở cạnh máy</div>') +
        '<div class="rw"><button data-mu="timer" class="tm"></button></div><div class="rw"><button class="of" data-mu="stop">Tắt nhạc</button></div></div></section>' +
        '<div class="nt" role="status" aria-live="polite" style="font-size:.95rem;padding:0 4px 8px"></div>';
      h.onclick = function (ev) { var b = ev.target.closest("[data-mu]"); if (b) { ev.preventDefault(); run({cmd: b.dataset.mu}, true); } };
    }
    paint();
  }
  function paint() {
    if (!S || !$("#mus .mus")) return;
    var g = $('#mus [data-mu="toggle"]'), on = S.want && !S.over; g.innerHTML = on ? IC.pause : IC.play; g.setAttribute("aria-label", on ? "Tạm dừng" : "Nghe tiếp");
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
    S = {items: m.items, i: i || 0, name: m.name || "", url: m.url || "", mins: m.mins || 30, left: (m.mins || 30) * 60, vol: v, want: true, ready: keep, bad: 0, run: S ? S.run : 0};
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
          onError: function () { if (!S) return; if (++S.bad >= S.items.length) { S.want = false; paint(); return note("Mấy bài này chưa mở được. Thử nói tên bài khác giúp Mai nhé."); } open(S.i + 1); }}});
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
  function stop() { awake(false); clearTimeout(unsure); try { if (P && P.destroy) P.destroy(); } catch (e) {} P = null; S = null; if (tick) { clearInterval(tick); tick = null; } dock(); D.querySelectorAll(".mcd .r.on").forEach(function (b) { b.classList.remove("on"); }); }
  function more(min) { S.left = min * 60; S.mins = min; if (S.over) { S.over = false; S.want = true; S.note = ""; volume(S.vol, true); sync(); } }
  function run(c, tap) {
    if (!S) return;
    var k = c.cmd;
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

  var SRC = {};
  W.MaiMusic = {
    chips: ["Mở nhạc bolero xưa cho tôi nghe", "Đọc tin thời sự hôm nay cho tôi nghe"],  // cùng câu với SUGGEST ở máy chủ
    playing: function () { return !!S; },
    mic: function (on) { if (busy.mic !== !!on) { busy.mic = !!on; sync(); } },
    /** Vừa nhận câu trả lời của Mai: mở bài mới hoặc làm theo lệnh. Chờ một nhịp để Mai kịp cất tiếng trước. */
    asked: function (j) { if (!j.music) return; if (j.music.cmd) run(j.music); else start(j.music, 0, 350); },
    click: function (v) { var a = v.split("|"), m = SRC[a[0]]; if (!m) return; if (W.MaiSpeak) W.MaiSpeak.stop(); if (S && S.items === m.items) { S.want = true; if (S.over) more(15); return open(+a[1]); } start(m, +a[1]); },
    card: function (m, key) {
      var x = m.music; if (!x || x.cmd) return "";
      SRC[key] = x;
      return '<div class="mcd">' + (x.items || []).map(function (v, i) {
        return '<button class="r' + (S && S.items[S.i].id === v.id ? " on" : "") + '" data-music="' + esc(key) + "|" + i + '" data-vid="' + esc(v.id) + '"><img src="https://i.ytimg.com/vi/' + encodeURIComponent(v.id) + '/mqdefault.jpg" alt="" loading="lazy"><span><b>' + esc(v.t) + "</b><small>" + esc(v.ch) + " · " + mmss(v.s) + "</small></span></button>";
      }).join("") + (/^https:\/\/www\.youtube\.com\//.test(x.url || "") ? '<a class="yt" href="' + esc(x.url) + '" target="_blank" rel="noopener">Tìm thêm trên YouTube</a>' : "") + "</div>";
    },
    news: function (m) {
      return '<div class="mcd">' + (m.news || []).filter(function (n) { return /^https:\/\/(www\.)?(nhandan|vietnamplus)\.vn\//.test(n.u || ""); }).map(function (n) {
        return '<a href="' + esc(n.u) + '" target="_blank" rel="noopener"><span><b>' + esc(n.t) + "</b><small>" + esc(n.s) + (n.at ? " · " + new Date(n.at * 1000).toLocaleString("vi-VN", {hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit"}) : "") + " · Đọc bài gốc</small></span></a>";
      }).join("") + "</div>";
    }
  };
})();
