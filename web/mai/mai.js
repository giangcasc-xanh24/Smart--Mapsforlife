/* App "Mai cho ông bà" (trang trong app Android, android/mai). Gọi "Mai ơi" → Mai thưa → nghe → trả lời thành tiếng → nghe tiếp, không phải chạm.
 *
 * Phần máy (nghe "Mai ơi", đổi giọng nói thành chữ, gọi điện, khoá máy) nằm trong app, nói chuyện với trang qua X24MaiPort
 * (kênh tin nhắn chỉ mở cho xanh24.com). Kiến thức, trí nhớ, phần chăm sóc người thân: đúng các API của trang Mai trên web (/api/public/guest, /care).
 */
(function () {
  "use strict";
  var D = document, W = window, $ = function (s) { return D.querySelector(s); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
  var ls = function (k, v) { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {} return null; };
  var cap = function (s) { return s ? s[0].toUpperCase() + s.slice(1) : s; };
  var wait = function (ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); };

  // ---------------------------------------------------------------- kênh nói chuyện với app
  var port = W.X24MaiPort || null, sub = null, N = {};
  function send(o) { if (port) try { port.postMessage(JSON.stringify(o)); } catch (e) {} }
  if (port) port.onmessage = function (e) { var m; try { m = JSON.parse(e.data); } catch (x) { return; } native(m); };
  /* mai-speak.js hỏi cầu nối này khi máy chủ đọc bị lỗi hoặc mất mạng: đọc bằng giọng có sẵn của máy */
  if (port) W.X24Go = {native: function () { return true; }, speak: function (t, l) { send({k: "tts", text: t, lang: l}); }};

  // ---------------------------------------------------------------- trạng thái
  var KEY = "", TOKEN = "", ME = {name: "", pron: "", people: []}, CHAT = null, GEN = 0, CARE = null, ST = "load", LAST = Date.now(), told = {}, PEND = false;
  var P = function () { return ME.pron || "bạn"; }, I = function () { return ME.pron ? "cháu" : "Mai"; }, a = function (s) { return ME.pron ? s.replace(/ nhé$/, "") + " ạ" : s; };
  function st(s) { ST = s; D.body.dataset.st = s; if (s !== "idle") LAST = Date.now();
    var stop = s === "play" && W.MaiMusic && MaiMusic.playing();
    $("#goT").textContent = {listen: "Mai đang nghe… chạm khi nói xong", think: "Mai đang nghĩ…", speak: "Dừng"}[s] || "Nói với Mai"; $("#go").classList.toggle("stop", !!stop); $("#go").disabled = s === "think"; }
  function show(html, long) { var e = $("#say"); e.classList.toggle("long", !!long); e.innerHTML = html; $(".talk").scrollTop = 0; }
  function hello() {
    var h = new Date().getHours(), g = h < 11 ? "buổi sáng" : h < 14 ? "buổi trưa" : h < 18 ? "buổi chiều" : "buổi tối";
    $("#more").innerHTML = ""; D.body.classList.remove("ans");
    show((N.wakeOk === false ? "<b class=big>Chạm nút xanh để nói chuyện</b>" : "<b class=big>Gọi “Mai ơi” để nói chuyện</b>") + (ME.pron ? "Cháu chào " + esc(P()) + " " + g + " ạ" : "Mai chào bạn " + g));
  }

  function api(path, body, method) {
    var o = {method: method || (body ? "POST" : "GET"), headers: {}, cache: "no-store"};
    if (TOKEN) o.headers.Authorization = "Bearer " + TOKEN;
    if (body) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(body); }
    if (W.AbortSignal && AbortSignal.timeout) o.signal = AbortSignal.timeout(75000);
    return fetch(path, o).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
      if (!r.ok) { var e = new Error(j.error || "Máy chủ đang bận"); e.status = r.status; throw e; } return j; }); });
  }

  // ---------------------------------------------------------------- nói + nghe
  function speak(text) {
    return new Promise(function (ok) {
      var done = false, end = function () { if (!done) { done = true; clearTimeout(t); ok(); } };
      var t = setTimeout(end, 8000 + String(text).length * 110); // phòng khi loa không báo xong
      if (!W.MaiSpeak) return end();
      MaiSpeak.say(text, "vi", {onEnd: end, onNoVoice: end}).then(function (r) { if (r === false) end(); }, end);
    });
  }
  function listen() {
    return new Promise(function (ok) {
      var t = setTimeout(function () { fin({err: "timeout"}); }, 32000), fin = function (r) { clearTimeout(t); sub = null; ok(r); };
      sub = function (m) { if (m.t === "partial" && m.text) show('<span class="q">Mai đang nghe</span>' + esc(m.text)); else if (m.t === "final") fin({text: String(m.text || "").trim()}); else if (m.t === "err") fin({err: m.code || "fail"}); else if (m.t === "cancel") fin({err: "cancel"}); };
      send({k: "listen"});
    });
  }
  var mic = function (on) { if (W.MaiMusic) MaiMusic.mic(on); };
  var pick = function (l) { return l[Math.floor(Math.random() * l.length)]; };
  var BYE = /^(thôi( nhé| được rồi| không cần)?|không( có gì| cần nữa)?|cảm ơn( mai| cháu| con| em| nhé| nhiều)*|được rồi( cảm ơn.*)?|hết rồi|xong rồi|tạm biệt.*|chào (mai|cháu|con)|ngủ (đây|nhé)|mai nghỉ đi)( nhé| ạ| rồi)*$/;
  var norm = function (s) { return String(s).toLowerCase().normalize("NFC").replace(/[.,!?…;:]+/g, " ").replace(/\s+/g, " ").trim(); };

  /** Một cuộc nói chuyện. hi: câu Mai thưa khi được gọi; first: câu hỏi có sẵn (bấm nút Nghe nhạc, Nghe tin). */
  function talk(hi, first) {
    var g = ++GEN, live = function () { return g === GEN; };
    send({k: "wake", on: false}); send({k: "dim", on: false}); mic(true); if (W.MaiSpeak) MaiSpeak.stop();
    var miss = 0, turn = 0, text = first || "";
    (async function () {
      if (hi) { st("speak"); show("<b class=big>" + esc(hi) + "</b>"); await speak(hi); if (!live()) return; }
      for (;;) {
        if (!text) {
          st("listen"); if (!turn && !miss) show("<b class=big>" + esc(cap(P())) + " nói đi" + (ME.pron ? " ạ" : "") + "</b>");
          var r = await listen(); if (!live()) return;
          if (r.err === "cancel") break;
          if (r.err === "mic") { await answer(a("Máy chưa cho Mai dùng micro. Nhờ con cháu mở phần cài đặt, cho phép micro giúp " + I())); break; }
          text = r.text || "";
          if (!text) {
            if (turn || miss++) { if (!turn && live()) hello(); break; } // hỏi tiếp mà im lặng: Mai lặng lẽ nghỉ
            await answer(a(cap(I()) + " chưa nghe rõ, " + P() + " nói lại giúp " + I() + " nhé")); if (!live()) return; continue;
          }
        }
        var qn = norm(text).replace(/^mai ơi /, "");
        if (qn === "mai ơi") { text = ""; continue; }
        if (BYE.test(qn)) { await answer(a("Vâng, khi nào cần " + P() + " cứ gọi Mai ơi nhé")); break; }
        if (await local(qn)) { if (!live()) return; break; }
        st("think"); show('<span class="q">' + esc(cap(P())) + " vừa nói</span>" + esc(text));
        var j; try { j = await ask(text); } catch (e) { if (!live()) return; await answer(e.status ? e.message : a("Máy đang mất mạng nên " + I() + " chưa trả lời được. Nhờ con cháu xem lại Wi-Fi giúp " + I() + " nhé")); break; }
        if (!live()) return;
        $("#more").innerHTML = extra(j); if (W.MaiMusic) MaiMusic.asked(j); if (j.care_flush) api("/api/public/care/flush", {}).catch(function () {});
        await answer(j.text || a(cap(I()) + " nghe rồi")); if (!live()) return;
        if (j.shop_job) { st("think"); try { var s = await api("/api/public/guest/" + CHAT + "/shop", {job: j.shop_job, mid: j.mid}); if (!live()) return; $("#more").innerHTML = goods(s.shop); await answer((s.shop && s.shop.text) || s.text); } catch (e) { if (live()) await answer(e.message); } if (!live()) return; }
        if (j.call) { if (j.call.to.length === 1) return dial(j.call.to[0], j.call.video); if (j.call.to.length) calls(0, j.call.to); break; }
        if (j.music || (j.tel && j.tel.length)) break;
        text = ""; turn++; miss = 0;
      }
      if (live()) rest();
    })();
  }
  async function answer(t) { st("speak"); D.body.classList.add("ans"); show(esc(t), t.length > 160); await speak(t); }
  function rest() { if (CALL) return; mic(false); st(W.MaiMusic && MaiMusic.playing() ? "play" : "idle"); send({k: "wake", on: true}); notes(); }
  function halt() { GEN++; if (W.MaiSpeak) MaiSpeak.stop(); send({k: "stop", drop: true}); rest(); }

  /* Cuộc gọi với người nhà (web/js/x24-call.js): từ lúc đổ chuông tới khi tắt máy thì nhả micro, tắt nhạc, Mai im; xong lại chờ "Mai ơi" */
  var CALL = false, shutT = 0;
  function hold() {
    clearTimeout(shutT); if (CALL) return; CALL = true;
    GEN++; close(); if (W.MaiSpeak) MaiSpeak.stop(); send({k: "stop", drop: true}); send({k: "wake", on: false}); send({k: "dim", on: false}); send({k: "incall", on: true}); mic(true); st("busy");
  }
  function over() { // hết cuộc gọi. Không gọi được thì đọc lý do cho ông bà nghe; bảng "Gọi lại" tự đóng, khỏi che màn hình
    if (!CALL) return; CALL = false; send({k: "incall", on: false}); if (!TOKEN) return;
    var s = $("#x24call .st"), t = s ? s.textContent.replace(/[.\s]+$/, "") : "", g = ++GEN;
    if (s) shutT = setTimeout(hangBox, 20000);
    if (!t || /^Cuộc gọi đã kết thúc/.test(t)) return rest();
    st("speak"); speak(a(t)).then(function () { if (g === GEN) rest(); });
  }
  function hangBox() { clearTimeout(shutT); var b = !(W.X24Call && X24Call.busy()) && $("#x24call [data-k=x]"); if (b) b.click(); }
  setInterval(function () { if (CALL && !RINGING && !(W.X24Call && X24Call.busy())) over(); }, 400);
  function dial(p, video) { if (!W.X24Call) return hear({text: a("Mạng yếu, " + I() + " chưa nối máy được. " + cap(P()) + " thử lại nhé")}); hangBox(); hold(); X24Call.start(p.uid, !!video, p.name); }

  /* Có người gọi tới: hỏi máy chủ 8 giây một lần khi trang đang hiện (app lui ra sau thì phần máy hỏi thay, EarService) */
  var RINGING = false, asking = false;
  function ringing() {
    if (!TOKEN || !KEY || D.hidden || CALL || asking || !W.X24Call) return; asking = true;
    api("/api/public/mai-app/ring", {key: KEY}).then(function (j) {
      if (!j.call || CALL || sosOn) return;
      hangBox(); hold(); RINGING = true;
      return X24Call.ring(j.call.id).then(function () { RINGING = false; if (X24Call.busy()) speak(a(cap(P()) + " ơi, " + j.call.name + " đang gọi. Chạm nút xanh để nghe")); }, function () { RINGING = false; });
    }).catch(function () {}).then(function () { asking = false; });
  }
  setInterval(ringing, 8000);
  W.addEventListener("x24call", function (e) { if (e.detail && e.detail.on) hold(); });

  function chat() {
    if (CHAT) return Promise.resolve(CHAT);
    var old = ls("x24_mai_chat");
    return (old ? api("/api/public/guest/" + old).then(function (j) { if (!j.mine) throw 0; return old; }) : Promise.reject(0)).catch(function (e) {
      if (e && !e.status && e !== 0) throw e;
      return api("/api/public/guest/start", {}).then(function (j) { return j.token; });
    }).then(function (t) { CHAT = t; ls("x24_mai_chat", t); return t; });
  }
  function ask(text) {
    return chat().then(function (c) { return api("/api/public/guest/" + c + "/ask", {q: text.slice(0, 3000), mv: 1, mus: W.MaiMusic && MaiMusic.playing() ? 1 : 0}); })
      .catch(function (e) { if (e.status !== 403) throw e; CHAT = null; ls("x24_mai_chat", null); return chat().then(function (c) { return api("/api/public/guest/" + c + "/ask", {q: text.slice(0, 3000), mv: 1}); }); });
  }
  /** Việc máy tự làm, không hỏi máy chủ: gọi điện, chỉnh tiếng, hỏi giờ. */
  async function local(t) {
    var m = t.match(/^(?:hãy |giúp .{1,6} |nhờ mai )?(?:gọi|bấm máy|nối máy)(?: (?:điện thoại|điện|thoại|video|hình))*(?: (?:cho|tới|với))* (.+)$/);
    if (m && !/mai ơi|taxi|xe |đồ ăn|món/.test(t)) {
      var w = m[1].replace(/( (nhé|đi|giúp.*|ngay|với|hộ.*|bằng video|qua video|có hình|thấy mặt))+$/, ""), hit = ME.people.filter(function (p) { var n = norm(p.name), last = n.split(" ").pop(); return n === w || w.split(" ").pop() === last; })[0];
      if (hit || /^(con|cháu|người nhà|người thân|gia đình|các con|con trai|con gái|115|cấp cứu|xe cứu thương)( |$)/.test(w)) {
        var em = /115|cấp cứu|cứu thương/.test(w), net = ME.people.filter(function (p) { return p.uid; }), to = hit || (net.length === 1 && ME.people.length === 1 ? net[0] : null);
        if (!em && to && to.uid) { var g = GEN; await answer(a(cap(I()) + " nối máy cho " + to.name + " ngay đây")); if (g === GEN) dial(to, /video|hình|thấy mặt/.test(t)); return true; }
        calls(em ? null : hit);
        await answer(em ? a("Chạm nút đỏ để gọi 115 ngay") : hit ? a("Chạm nút xanh để gọi cho " + hit.name) : ME.people.length ? a(cap(P()) + " chạm vào tên người muốn gọi nhé") : a("Máy chưa có số người nhà. Nhờ con cháu thêm giúp nhé"));
        return true;
      }
    }
    if (/^(mai )?(nói|cho|vặn|tăng|mở)?( tiếng| âm lượng)? ?(to|lớn)( tiếng)?( lên| hơn)( .{0,12})?$/.test(t) || /^tăng (âm lượng|tiếng)/.test(t)) { if (!(W.MaiMusic && MaiMusic.playing())) { send({k: "vol", d: 1}); await answer(a(cap(I()) + " nói to hơn rồi")); return true; } }
    if (/^(mai )?(nói|cho|vặn|giảm)?( tiếng| âm lượng)? ?(nhỏ|bé)( tiếng)?( lại| xuống| hơn| đi)( .{0,12})?$/.test(t) || /^giảm (âm lượng|tiếng)/.test(t)) { if (!(W.MaiMusic && MaiMusic.playing())) { send({k: "vol", d: -1}); await answer(a(cap(I()) + " nói nhỏ lại rồi")); return true; } }
    if (/^(bây giờ |giờ )?(là )?(mấy giờ|hôm nay (là )?(thứ mấy|ngày (mấy|bao nhiêu)))( rồi| nhỉ| vậy| mai| thế)*$/.test(t)) {
      var d = new Date(); await answer(a("Bây giờ là " + d.getHours() + " giờ" + (d.getMinutes() ? " " + d.getMinutes() + " phút" : "") + ", " + d.toLocaleDateString("vi-VN", {weekday: "long"}) + " ngày " + d.getDate() + " tháng " + (d.getMonth() + 1))); return true;
    }
    return false;
  }
  function extra(j) {
    var h = "";
    if (j.tel && j.tel.length) h += '<div class="btns">' + j.tel.map(function (x) { return '<button class="red" data-call="' + esc(x.num) + '">' + esc(x.label) + "</button>"; }).join("") + "</div>";
    if (j.music && W.MaiMusic) h += MaiMusic.card(j, j.mid || "m").replace(/<a class="yt".*?<\/a>/, "");
    if (j.news) h += j.news.map(function (n) { return '<div class="it">' + esc(n.t) + "<small>" + esc(n.s) + "</small></div>"; }).join("");
    if (j.choices && j.choices.length) h += '<div class="btns">' + j.choices.slice(0, 4).map(function (c) { return '<button data-ask="' + esc(c.ask) + '">' + esc(c.label) + "</button>"; }).join("") + "</div>";
    return h;
  }
  function goods(s) { return ((s && s.items) || []).slice(0, 3).map(function (x) { return '<div class="it">' + esc(x.name) + "<small>" + esc([x.price_vnd ? "khoảng " + Number(x.price_vnd).toLocaleString("vi-VN") + " đồng" : "", x.shop].filter(Boolean).join(" · ")) + "</small></div>"; }).join(""); }

  // ---------------------------------------------------------------- lời nhắn của con cháu, hỏi thăm trong ngày
  function care() { return api("/api/public/care/state").then(function (j) { if (j.login === false) return pairAgain(); CARE = j; if (ST === "idle" || ST === "play") notes(); }).catch(function () {}); }
  function notes() {
    var e = $("#note"); if (!CARE || !CARE.on) { e.innerHTML = ""; return; }
    var hot = {emergency: 0, silent: 1, msg: 2}, l = (CARE.notes || []).slice().sort(function (x, y) { return (hot[x.kind] == null ? 9 : hot[x.kind]) - (hot[y.kind] == null ? 9 : hot[y.kind]); }), n = l[0], h = new Date().getHours();
    if (n) {
      e.innerHTML = '<div class="nt' + (n.kind === "emergency" ? " e" : "") + '"><p>' + (n.kind === "msg" && n.from ? "<b>" + esc(n.from) + " nhắn:</b> " : "") + esc(n.text) + '</p><div class="btns"><button data-hear="' + n.id + '">Nghe lại</button><button class="pri" data-seen="' + n.id + '">Đã xem' + (l.length > 1 ? " (còn " + (l.length - 1) + ")" : "") + "</button></div></div>";
      if (n.kind === "msg" && !told[n.id] && h >= 7 && h < 21 && ST === "idle") { told[n.id] = 1; hear(n); }
    } else if ((CARE.cared || []).some(function (c) { return c.share; }) && !CARE.feel && h >= 6 && h < 21) {
      e.innerHTML = '<div class="nt"><p>Hôm nay ' + esc(P()) + ' thấy trong người thế nào' + (ME.pron ? " ạ" : "") + '?</p><div class="btns"><button class="pri" data-feel="ok">Tôi khoẻ</button><button data-feel="tired">Hơi mệt</button></div></div>';
    } else e.innerHTML = "";
  }
  async function hear(n) {
    var g = ++GEN; send({k: "wake", on: false}); send({k: "dim", on: false}); mic(true); st("speak");
    await speak(n.kind === "msg" && n.from ? cap(P()) + " ơi, " + n.from + " nhắn" + (ME.pron ? " ạ" : "") + ". " + n.text : n.text);
    if (g === GEN) rest();
  }

  // ---------------------------------------------------------------- gọi người nhà, báo khẩn
  function modal(h) { $("#mod").innerHTML = '<div class="box" role="dialog" aria-modal="true">' + h + "</div>"; }
  function close() { clearInterval(sosT); sosOn = false; $("#mod").innerHTML = ""; }
  /* Gọi qua mạng (có uid) không cần SIM; số điện thoại thì cần SIM trong máy */
  function net(p, v) { return 'data-net="' + p.uid + '" data-name="' + esc(p.name) + '"' + (v ? ' data-v="1"' : ""); }
  function who(p) {
    var h = p.uid ? '<div class="btns"><button class="pri" ' + net(p, 1) + '>Gọi video</button><button class="pri" ' + net(p) + ">Gọi thoại</button></div>" : "";
    if (p.phone && N.canCall !== false) h += '<button data-call="' + esc(p.phone) + '">' + (p.uid ? "Gọi số điện thoại" : "Gọi " + esc(p.name)) + "</button>";
    return h && (p.uid ? '<div class="pp"><b>' + esc(p.name) + "</b>" + h + "</div>" : h);
  }
  function calls(one, some) {
    var l = some || (one ? [one] : ME.people), can = l.some(function (p) { return p.uid; });
    modal("<h2>" + (one ? "Gọi " + esc(one.name) : "Gọi ai" + (ME.pron ? " ạ" : "") + "?") + "</h2>" + (N.canCall === false && !can ? "<p>Máy này không có SIM nên không gọi điện được. " + esc(cap(P())) + " bảo “Mai ơi, nhắn con …” để " + I() + " nhắn giúp, hoặc bấm Báo khẩn.</p>" : "") +
      l.map(who).join("") + (l.length ? "" : "<p>Con cháu thêm số ở mục Người thân & bạn bè trên xanh24.com.</p>") +
      '<button class="red" data-call="115">Gọi 115</button><button data-x="1">Đóng</button>');
  }
  var sosT = 0, sosOn = false;
  function sos() {
    sosOn = true;
    if (GEN++ >= 0 && W.MaiSpeak) MaiSpeak.stop(); send({k: "stop", drop: true});
    var n = 5; clearInterval(sosT);
    modal('<h2>Báo cho người nhà sau</h2><div class="cd" id="cd">5</div><button id="sosX">Bấm nhầm, huỷ</button><button class="red" data-call="115">Gọi 115 ngay</button>');
    $("#sosX").onclick = function () { close(); rest(); };
    sosT = setInterval(function () { if (--n > 0) { var c = $("#cd"); if (c) c.textContent = n; return; } clearInterval(sosT); fire(0); }, 1000);
  }
  function fire(k) {
    sosOn = false; // con cháu gọi lại ngay sau khi nhận tin thì phải đổ chuông được
    modal("<h2>Đang báo cho người nhà…</h2>" + sosBtns());
    api("/api/public/mai-app/sos", {key: KEY}).then(function (j) {
      var who = (j.told || []).join(", "); if (j.people) ME.people = j.people;
      var t = who ? "Đã báo tin cho " + who + ". Gọi điện thêm cho chắc" + (ME.pron ? " ạ" : "") + "." : "Máy chưa có người nhà nhận tin. " + cap(P()) + " gọi 115 hoặc gọi hàng xóm ngay nhé.";
      modal("<h2>" + esc(t) + "</h2>" + sosBtns()); speak(t).then(function () { mic(false); });
    }).catch(function () {
      if (k < 20) setTimeout(function () { fire(k + 1); }, 4000);
      modal("<h2>Chưa gửi được tin vì mạng yếu. Gọi điện ngay nhé. Máy vẫn đang thử gửi lại.</h2>" + sosBtns());
    });
  }
  function sosBtns() { return '<button class="red" data-call="115">Gọi 115</button>' + ME.people.filter(function (p) { return N.canCall === false ? p.uid : p.phone; }).slice(0, 3).map(function (p) { return '<button class="pri" ' + (N.canCall === false ? net(p, 1) : 'data-call="' + esc(p.phone) + '"') + ">Gọi " + esc(p.name) + "</button>"; }).join("") + '<button data-x="1">Đóng</button>'; }

  // ---------------------------------------------------------------- cài đặt (dành cho con cháu)
  function gate() {
    var x = 12 + Math.floor(Math.random() * 27), y = 13 + Math.floor(Math.random() * 28);
    modal("<h2>Phần này dành cho người cài máy</h2><label>" + x + " + " + y + ' bằng mấy?<input type="tel" id="gA" maxlength="3" autocomplete="off"></label><button class="pri" id="gO">Mở cài đặt</button><button data-x="1">Đóng</button>');
    $("#gO").onclick = function () { if (+$("#gA").value === x + y) setup2(); else close(); };
  }
  function setup2() {
    modal("<h2>Cài đặt</h2><p>Máy của " + esc(ME.name || "…") + " · bản " + esc(N.v || "") + '</p><label>Tiếng của Mai<input type="range" id="vR" min="1" max="10" value="' + (N.vol || 7) + '"></label>' +
      '<label>Độ nhạy khi gọi “Mai ơi”<input type="range" id="sR" min="1" max="5" value="' + (N.sens || 3) + '"></label>' +
      '<button data-set="dedicated">' + (N.dedicated ? "Đang là máy riêng cho Mai. Đổi thành điện thoại thường" : "Biến thành máy riêng cho Mai") + '</button>' +
      '' + (N.dedicated && !N.owner ? '<button data-set="pin">' + (N.pin ? "Thôi khoá ứng dụng khác" : "Khoá các ứng dụng khác") + "</button>" : "") + '<button data-set="wifi">Wi-Fi</button><button data-set="mic">Quyền micro và gọi điện</button>' + (N.overlay === false ? '<button data-set="overlay">Cho Mai hiện lên khi đang dùng ứng dụng khác</button>' : "") +
      '<button data-set="update">Kiểm tra bản mới</button><button data-set="android">Cài đặt của máy</button><button data-set="unpair">Gỡ máy khỏi tài khoản này</button><button data-x="1">Đóng</button>');
    $("#vR").onchange = function () { N.vol = +this.value; send({k: "vol", v: N.vol}); speak("Tiếng của Mai như thế này"); };
    $("#sR").onchange = function () { N.sens = +this.value; send({k: "sens", v: N.sens}); };
  }
  function setting(k) {
    if (k === "dedicated") { N.dedicated = !N.dedicated; send({k: "dedicated", on: N.dedicated}); return close(); }
    if (k === "update") { modal("<h2>Đang tìm bản mới…</h2><button data-x=1>Đóng</button>"); return send({k: "update"}); }
    if (k === "unpair") { modal("<h2>Gỡ máy khỏi tài khoản của " + esc(ME.name) + '?</h2><p>Muốn dùng lại thì quét mã như lúc đầu.</p><button class="red" id="uY">Gỡ máy</button><button data-x="1">Thôi</button>');
      $("#uY").onclick = function () { api("/api/public/mai-app/devices/" + ME.id, null, "DELETE").catch(function () {}).then(function () { close(); pairAgain(); }); }; return; }
    if (k === "pin") close();
    send({k: "open", what: k});
  }

  // ---------------------------------------------------------------- gắn máy lần đầu
  var qrSvg = function (m) { var n = m.length, q = 4, d = ""; m.forEach(function (r, y) { for (var x = 0; x < n; x++) if (r[x] === "1") d += "M" + (x + q) + " " + (y + q) + "h1v1h-1z"; });
    return '<svg viewBox="0 0 ' + (n + 2 * q) + " " + (n + 2 * q) + '" shape-rendering="crispEdges" role="img" aria-label="Mã QR gắn máy"><rect width="100%" height="100%" fill="#fff"/><path d="' + d + '" fill="#0d2240"/></svg>'; };
  function full(h, one) { var e = $("#full"); if (!e) { e = D.createElement("section"); e.id = "full"; D.body.appendChild(e); } e.className = "pair" + (one ? " one" : ""); e.innerHTML = h; D.body.classList.add("setup"); }
  function unfull() { var e = $("#full"); if (e) e.remove(); D.body.classList.remove("setup"); }
  var saveKey = function (k) { KEY = k; send({k: "key", key: k}); if (!port) ls("x24_mai_key", k || null); };
  var pollT = 0;
  function pairAgain() { GEN++; W.X24_TOKEN = TOKEN = ""; CHAT = null; CARE = null; ls("x24_mai_chat", null); send({k: "wake", on: false}); if (W.MaiSpeak) MaiSpeak.stop(); saveKey(""); pair(); }
  function pair() {
    clearTimeout(pollT); full("<h1>Đang lấy mã…</h1>", true);
    api("/api/public/mai-app/pair", {kind: N.kind || (Math.min(screen.width, screen.height) >= 600 ? "tablet" : "phone"), model: N.model || "", v: N.v || ""}).then(function (j) {
      saveKey(j.key);
      full('<div class="qr">' + (j.qr ? qrSvg(j.qr) : "") + "</div><h1>Nhờ con cháu quét mã này</h1><p>Dùng camera điện thoại của con cháu, đăng nhập Xanh24 rồi chọn người dùng máy này. Chỉ làm một lần.</p><p>Hoặc mở xanh24.com, mục Người thân &amp; bạn bè, chọn Gắn máy và nhập:</p><div class=\"cd6\">" + j.code.slice(0, 3) + " " + j.code.slice(3) + "</div>");
      poll();
    }).catch(function (e) { full("<h1>" + (e.status === 404 ? "Tính năng này chưa mở" : "Chưa kết nối được") + "</h1><p>" + esc(e.status ? e.message : "Kiểm tra Wi-Fi rồi thử lại nhé.") + '</p><button class="pri" id="rt">Thử lại</button>' + (port ? '<button data-set="wifi">Mở Wi-Fi</button>' : ""), true); $("#rt").onclick = pair; });
  }
  function poll() { clearTimeout(pollT); pollT = setTimeout(function () { helloSrv().then(function (j) { if (j.status === "waiting") poll(); else enter(j); }).catch(poll); }, 3000); }
  function helloSrv() { return api("/api/public/mai-app/hello", {key: KEY, v: N.v || "", vc: 0}); }
  function agree(j) {
    var p = j.pron || "bác";
    full("<h1>" + esc(j.by) + " nhờ Mai bầu bạn với " + esc(p) + "</h1><p>Cháu là Mai, trợ lý ảo của Xanh24. Cháu trò chuyện, mở nhạc, đọc tin và để ý sức khoẻ cùng " + esc(p) + ".</p><p><b>Cháu sẽ báo cho " + esc(j.by) + ":</b></p><ul><li>" + esc(cap(p)) + " có trò chuyện không, nghe vui hay mệt, có nhắc đau ốm gì</li><li>Khi có dấu hiệu nguy cấp (cả số liên lạc khẩn cấp cũng nhận tin)</li><li>Khi quá " + j.silent_hours + " giờ không thấy " + esc(p) + " trả lời</li></ul><p>Cháu không kể nguyên văn. " + esc(j.by) + " có thể gắn thêm máy khác, mỗi lần như vậy cháu báo " + esc(p) + " biết. Micro của máy chờ nghe câu “Mai ơi”; trước câu đó không gửi gì đi đâu cả.</p><button class=\"pri\" id=\"yes\">" + esc(cap(p)) + ' đồng ý</button><button id="hr">Nghe Mai đọc</button><button id="no">Không đồng ý</button>', true);
    var go = function (v) { api("/api/public/mai-app/agree", {key: KEY, agree: v}).then(enter).catch(function () { agree(j); }); if (W.MaiSpeak) MaiSpeak.stop(); };
    $("#yes").onclick = function () { go(true); }; $("#no").onclick = function () { go(false); };
    $("#hr").onclick = function () { speak([].map.call(D.querySelectorAll("#full h1,#full p,#full li"), function (x) { return x.textContent; }).join(". ")); };
  }
  function enter(j) {
    clearTimeout(pollT);
    if (j.status === "waiting") return pair();
    if (j.status === "consent") return agree(j);
    if (j.status !== "active") return pairAgain();
    var first = ls("x24_mai_ready") !== String(j.id);
    W.X24_TOKEN = TOKEN = j.token; ME = {id: j.id, name: j.name, pron: j.pron, people: j.people || []};
    if (first && port) return how(j);
    ready();
  }
  function how(j) {
    full("<h1>Máy này dùng thế nào?</h1><p><b>Máy riêng cho Mai:</b> bật máy là thấy Mai, màn hình luôn mở, nên cắm sạc và đặt ở phòng khách hay đầu giường.</p><p><b>Điện thoại đang dùng:</b> máy dùng như cũ, mở Mai khi cần.</p><button class=\"pri\" id=\"h1\">Máy riêng cho Mai</button><button id=\"h0\">Điện thoại đang dùng</button>", true);
    var go = function (d) { ls("x24_mai_ready", String(j.id)); N.dedicated = d; send({k: "mic"}); setTimeout(function () { send({k: "dedicated", on: d}); }, 300); ready(true); };
    $("#h1").onclick = function () { go(true); }; $("#h0").onclick = function () { go(false); };
  }
  function ready(first) {
    unfull(); hello(); st("idle"); care();
    if (PEND) { PEND = false; native({t: "wake"}); return; }
    if (first) { hear({kind: "", text: a("Chào " + P() + ", " + I() + " là Mai. Muốn nói chuyện, " + P() + " cứ gọi: Mai ơi")}); } else rest();
  }
  function renew() { if (!KEY || !TOKEN) return; helloSrv().then(function (j) { if (j.status !== "active") return pairAgain(); W.X24_TOKEN = TOKEN = j.token; ME.people = j.people || []; ME.pron = j.pron; ME.name = j.name; }).catch(function () {}); }

  // ---------------------------------------------------------------- tin từ app
  function native(m) {
    if (m.t === "init") { var had = !!N.t; N = m; if (!had) begin(m.key || ""); return; }
    if (m.t === "wake") { if (CALL) return; hangBox(); if (!TOKEN) { PEND = true; return; } if ($("#mod").innerHTML) close(); LAST = Date.now(); return talk(pick(ME.pron ? ["Dạ, " + I() + " nghe đây ạ", "Dạ, Mai đây ạ", "Dạ, " + P() + " gọi " + I() + " ạ"] : ["Mai nghe đây", "Mai đây"])); }
    if (m.t === "info") { Object.assign(N, m); if (ST === "idle" && TOKEN) hello(); return; }
    if (m.t === "updated") { modal("<h2>" + esc(m.text) + "</h2><button data-x=1>Đóng</button>"); return; }
    if (sub) sub(m);
  }
  function begin(k) { KEY = k; if (!KEY) return pair(); full("<h1>Đang mở Mai…</h1>", true);
    helloSrv().then(enter).catch(function () { full("<h1>Đang chờ mạng…</h1><p>Có mạng là Mai tự vào.</p>" + (port ? '<button data-set="wifi">Mở Wi-Fi</button>' : ""), true); setTimeout(function () { begin(KEY); }, 8000); }); }

  // ---------------------------------------------------------------- chạm
  D.addEventListener("click", function (ev) {
    var b = ev.target.closest("button"); if (!b) return; var d = b.dataset; LAST = Date.now();
    if (d.x) { close(); if (ST !== "speak" && TOKEN) rest(); return; }
    if (d.set) return setting(d.set);
    if (d.net) return dial({uid: +d.net, name: d.name}, !!d.v);
    if (d.call) return send({k: "call", num: String(d.call).replace(/[^\d+]/g, "")});
    if (d.ask) return talk("", d.ask);
    if (d.music) return MaiMusic.click(d.music);
    if (d.seen) { b.disabled = true; return api("/api/public/care/seen", {ids: [+d.seen]}).then(care).catch(function () { b.disabled = false; }); }
    if (d.hear) { var n = (CARE.notes || []).filter(function (x) { return x.id === +d.hear; })[0]; return n && hear(n); }
    if (d.feel) { b.disabled = true; return api("/api/public/care/ping", {feel: d.feel}).then(function () { if (d.feel === "tired") api("/api/public/care/flush", {}).catch(function () {}); CARE.feel = d.feel;
      notes(); hear({text: d.feel === "ok" ? a("Nghe " + P() + " khoẻ là " + I() + " vui rồi") : a(cap(P()) + " nghỉ ngơi nhé, " + I() + " đã nhắn cho người nhà. Mệt nhiều thì gọi " + I() + " hoặc bấm Báo khẩn")}); }).catch(function () { b.disabled = false; }); }
  });
  $("#go").onclick = function () { if (ST === "listen") return send({k: "stop"}); if (ST === "speak") return halt(); talk(""); };
  $("#bN").onclick = function () { talk("", "Mở nhạc bolero xưa cho tôi nghe"); };
  $("#bT").onclick = function () { talk("", "Đọc tin thời sự hôm nay cho tôi nghe"); };
  $("#bC").onclick = function () { calls(); }; $("#bS").onclick = sos; $("#cog").onclick = gate;

  // ---------------------------------------------------------------- đồng hồ, ban đêm, giữ trang luôn mới
  function tick() {
    var d = new Date(), h = d.getHours(), n = h >= 22 || h < 5;
    $("#hh").textContent = h + ":" + String(d.getMinutes()).padStart(2, "0"); $("#dd").textContent = cap(d.toLocaleDateString("vi-VN", {weekday: "long", day: "numeric", month: "numeric"}));
    D.body.classList.toggle("night", n);
    if (ST === "play" && !(W.MaiMusic && MaiMusic.playing())) st("idle");
    if (ST === "idle" && Date.now() - LAST > 120000) { if (!$("#mod").innerHTML && (D.body.classList.contains("ans") || $("#say").dataset.h !== String(h))) { hello(); $("#say").dataset.h = h; } send({k: "dim", on: n}); }
  }
  setInterval(tick, 5000); tick();
  setInterval(function () { if (TOKEN && !D.hidden) care(); }, 60000);
  setInterval(renew, 6 * 3600e3);
  setInterval(function () { // bản mới của trang: chỉ tải lại lúc máy rảnh
    var mine = (D.querySelector('meta[name="x24-build"]') || {}).content; if (!mine || ST !== "idle" || Date.now() - LAST < 300000 || $("#mod").innerHTML) return;
    fetch("/api/public/version/guest", {cache: "no-store"}).then(function (r) { return r.json(); }).then(function (j) { if (j.build && j.build !== mine && ST === "idle" && ls("x24_mai_fresh") !== j.build) { ls("x24_mai_fresh", j.build); location.reload(); } }).catch(function () {});
  }, 15 * 60000);

  D.addEventListener("visibilitychange", function () { // rời app giữa chừng: thôi nói, thôi nghe; báo khẩn đang đếm thì vẫn chạy
    var v = $("#av"); if (D.hidden) { v.pause(); if (ST === "listen" || ST === "speak" || ST === "think") halt(); } else { v.play().catch(function () {}); if (TOKEN) care(); ringing(); } });

  function lib(src) { return new Promise(function (ok) { var s = D.createElement("script"); s.src = src; s.onload = s.onerror = ok; D.body.appendChild(s); }); }
  lib("/js/mai-speak.js").then(function () { return lib("/js/mai-music.js"); }).then(function () { return lib("/js/x24-call.js"); }).then(function () {
    if (port) return send({k: "init"});
    full("<h1>Mai cho ông bà</h1><p>Trang này chạy trong app cài trên máy Android của ông bà. Trên trình duyệt, mời bạn trò chuyện với Mai ở trang chính.</p><button class=\"pri\" id=\"web\">Trò chuyện với Mai</button>", true); $("#web").onclick = function () { location.href = "/guest/"; };
  });
})();
