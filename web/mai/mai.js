/* App "Xanh24 Go! Cho ông bà" (trang trong app Android, android/mai). Gọi "Mai ơi" → Mai thưa → nghe → trả lời thành tiếng → nghe tiếp, không phải chạm.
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
    $("#more").innerHTML = ""; D.body.classList.remove("ans", "way", "rich");
    show((N.wakeOk === false ? "<b class=big>Chạm nút xanh để nói chuyện</b>" : "<b class=big>Gọi “Mai ơi” để nói chuyện</b>") + (ME.pron ? "Cháu chào " + esc(P()) + " " + g + " ạ" : "Mai chào bạn " + g));
  }

  /** anon: hỏi như khách lạ, không kèm mã đăng nhập, nên máy chủ không có gì riêng của ông bà để lộ. */
  function api(path, body, method, anon, tok) {
    var o = {method: method || (body ? "POST" : "GET"), headers: {}, cache: "no-store"};
    if (tok || (TOKEN && !anon)) o.headers.Authorization = "Bearer " + (tok || TOKEN);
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
      sub = function (m) { if (m.t === "partial" && m.text) show('<span class="q">Mai đang nghe</span>' + esc(m.text)); else if (m.t === "final") fin({text: String(m.text || "").trim(), who: m.who || ""}); else if (m.t === "err") fin({err: m.code || "fail"}); else if (m.t === "cancel") fin({err: "cancel"}); };
      send({k: "listen"});
    });
  }
  /* Câu thưa ngắn khi Mai cần hơn 0,8 giây để nghĩ: người già biết Mai đã nghe. Trong lúc đó câu trả lời được thu tiếng sẵn nên nói tiếp ngay. */
  function waits() { return ME.pron ? ["Dạ, để " + I() + " xem ạ", "Dạ vâng, " + P() + " đợi " + I() + " một chút ạ"] : ["Để Mai xem nhé", "Bạn đợi Mai một chút nhé"]; }
  function filler(live) {
    var said = null, l = waits(), t = setTimeout(function () { if (live()) said = speak(l[TURN++ % l.length]); }, 800);
    return function () { clearTimeout(t); return said || Promise.resolve(); };
  }
  var TURN = 0;
  var mic = function (on) { if (W.MaiMusic) MaiMusic.mic(on); };
  var pick = function (l) { return l[Math.floor(Math.random() * l.length)]; };
  var BYE = /^(thôi( nhé| được rồi| không cần)?|không( có gì| cần nữa)?|cảm ơn( mai| cháu| con| em| nhé| nhiều)*|được rồi( cảm ơn.*)?|hết rồi|xong rồi|tạm biệt.*|chào (mai|cháu|con)|ngủ (đây|nhé)|mai nghỉ đi)( nhé| ạ| rồi)*$/;
  var norm = function (s) { return String(s).toLowerCase().normalize("NFC").replace(/[.,!?…;:]+/g, " ").replace(/\s+/g, " ").trim(); };

  /** Một cuộc nói chuyện. hi: câu Mai thưa khi được gọi; first: câu hỏi có sẵn (bấm nút Nghe nhạc, Nghe tin). */
  function talk(hi, first, safe) {
    var g = ++GEN, live = function () { return g === GEN; };
    send({k: "wake", on: false}); send({k: "dim", on: false}); mic(true); if (W.MaiSpeak) MaiSpeak.stop();
    if (W.MaiSpeak && MaiSpeak.prep) waits().forEach(function (s) { MaiSpeak.prep(s, "vi"); });
    var miss = 0, turn = 0, text = first || "", me = !locked() || !!safe || (!!first && fresh()), anon = null; // safe: nút Nghe nhạc, Nghe tin không lộ gì riêng nên khỏi so giọng
    (async function () {
      if (hi) { st("speak"); show("<b class=big>" + esc(hi) + "</b>"); await speak(hi); if (!live()) return; }
      for (;;) {
        if (!text) {
          st("listen"); if (!turn && !miss) show("<b class=big>" + esc(cap(P())) + " nói đi" + (ME.pron ? " ạ" : "") + "</b>");
          var r = await listen(); if (!live()) return;
          if (r.err === "cancel") break;
          if (r.err === "mic") { await answer(a("Máy chưa cho Mai dùng micro. Nhờ con cháu mở phần cài đặt, cho phép micro giúp " + I())); break; }
          text = r.text || "";
          if (!locked()) me = true; else if (r.who === "me") { me = true; SEEN = Date.now(); } else if (r.who === "other") { me = false; SEEN = 0; } else if (first) me = false; // câu quá ngắn: giữ kết luận của câu trước
          first = "";
          if (!text) {
            if (turn || miss++) { if (!turn && live()) hello(); break; } // hỏi tiếp mà im lặng: Mai lặng lẽ nghỉ
            await answer(a(cap(I()) + " chưa nghe rõ, " + P() + " nói lại giúp " + I() + " nhé")); if (!live()) return; continue;
          }
        }
        var qn = norm(text).replace(/^mai ơi /, "");
        if (qn === "mai ơi") { text = ""; continue; }
        if (BYE.test(qn)) { await answer(a("Vâng, khi nào cần " + P() + " cứ gọi Mai ơi nhé")); break; }
        if (N.voiceCan && /(xác nhận|nhận|đăng ký|đăng kí|ghi|xác thực|cài) (lại )?(diện )?(ra )?giọng/.test(qn)) { if (N.voice && locked()) { var okv = await askCode("Mã số để ghi lại giọng"); if (!live()) return; if (!okv) break; } return consent(); }
        if (await local(qn, me)) { if (!live()) return; break; }
        if (!me && PRIV.test(qn)) { await answer(stranger(true)); $("#more").innerHTML = codeBtn(); break; }
        if (me && locked() && SENS.test(qn)) { // việc quan trọng: đúng giọng rồi vẫn hỏi thêm mã số, vì giọng có thể bị phát lại từ máy ghi âm
          speak(a(cap(P()) + " bấm mã số bốn chữ số giúp " + I() + " nhé")); st("busy"); if (!await askCode("Việc này cần mã số")) { if (!live()) return; await answer(a("Vâng, " + I() + " để lại việc này")); break; }
          if (!live()) return; if (W.MaiSpeak) MaiSpeak.stop();
        }
        st("think"); show('<span class="q">' + esc(cap(P())) + " vừa nói</span>" + esc(text));
        var j, filled = filler(live); try { if (me) j = await ask(text); else { anon = anon || (await api("/api/public/guest/start", {}, 0, true)).token; j = await api("/api/public/guest/" + anon + "/ask", {q: text.slice(0, 3000), mv: 1, geo: here()}, 0, true); if (j.tel && j.tel.length) j = await ask(text); /* dấu hiệu nguy cấp: giọng ai cũng báo cho người nhà */ } } catch (e) { await filled(); if (!live()) return; await answer(e.status ? e.message : a("Máy đang mất mạng nên " + I() + " chưa trả lời được. Nhờ con cháu xem lại Wi-Fi giúp " + I() + " nhé")); break; }
        if (!live()) return;
        if (j.text && !spots(j).length && !j.need_geo && W.MaiSpeak && MaiSpeak.prep) MaiSpeak.prep(j.text, "vi");
        await filled(); if (!live()) return; // nói nốt câu thưa rồi mới trả lời, không cắt ngang
        if (j.need_geo || (spots(j).length && (j.go || WAY.test(qn)))) { if (await way(j, text, live) !== true || !live()) break; text = ""; turn++; miss = 0; continue; } // chỉ đường xong nghe tiếp: "đúng rồi, gọi xe đi"
        D.body.classList.remove("way", "rich"); if (!me) RICH.forEach(function (k) { j[k] = null; }), j.cards = j.links = null; $("#more").innerHTML = extra(j); if (rich(j)) openRich(); if (W.MaiMusic) MaiMusic.asked(j); if (j.care_flush) api("/api/public/care/flush", {}).catch(function () {});
        if (j.ride && j.ride.go) { SPOTS = [j.ride.to]; $("#more").innerHTML = '<div class="btns"><button class="pri" data-ride="0">Mở Grab</button></div>'; await answer(j.text); if (live()) grab(j.ride.to, j.ride.from); break; }
        if (!me) { $("#more").insertAdjacentHTML("beforeend", codeBtn()); if (!turn && !(j.tel && j.tel.length)) await answer(stranger()); if (!live()) return; }
        await answer(j.text || a(cap(I()) + " nghe rồi")); if (!live()) return;
        if (!me) j.shop_job = j.call = null;
        if (j.shop_job) { st("think"); try { var s = await api("/api/public/guest/" + CHAT + "/shop", {job: j.shop_job, mid: j.mid}); if (!live()) return; $("#more").innerHTML = frame({mid: j.mid}); openRich(); await answer((s.shop && s.shop.text) || s.text); } catch (e) { if (live()) await answer(e.message); } if (!live()) return; }
        if (j.call) { if (j.call.to.length === 1) return dial(j.call.to[0], j.call.video); if (j.call.to.length) calls(0, j.call.to); break; }
        if (j.music || (j.tel && j.tel.length)) break;
        text = ""; turn++; miss = 0;
      }
      if (live()) rest();
    })();
  }
  async function answer(t) { st("speak"); D.body.classList.add("ans"); show(esc(t), t.length > 160); await speak(t); }
  /* Máy sắp hết pin (EarService báo): nói một lần, thẻ nhắc còn đó tới khi cắm sạc. Đang nói chuyện thì nói xong mới nhắc. */
  var BAT = 0, BATSAY = false;
  function low() { BATSAY = false; notes(); hear({kind: "", text: a(cap(P()) + " ơi, máy sắp hết pin rồi, còn " + BAT + " phần trăm. " + cap(P()) + " cắm sạc giúp " + I() + " nhé")}); }
  function rest() { if (CALL) return; if (BATSAY) return low(); if (SH) SH.hidden = false; mic(false); st(W.MaiMusic && MaiMusic.playing() ? "play" : "idle"); send({k: "wake", on: true}); notes(); }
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
    if (POS && Date.now() - POS.at > 30000 && /(đây|này|đang đứng|hiện tại)( chính)? là(m)? nhà/i.test(text)) POS = null; // "đây là nhà tôi": phải là vị trí mới
    return chat().then(function (c) { return api("/api/public/guest/" + c + "/ask", {q: text.slice(0, 3000), mv: 1, mus: W.MaiMusic && MaiMusic.playing() ? 1 : 0, app: 1, scr: W.X24Host ? (W.MaiMusic ? MaiMusic.scr() : 2) : 0, geo: here()}); })
      .catch(function (e) { if (e.status !== 403) throw e; CHAT = null; ls("x24_mai_chat", null); return chat().then(function (c) { return api("/api/public/guest/" + c + "/ask", {q: text.slice(0, 3000), mv: 1, app: 1, scr: W.X24Host ? (W.MaiMusic ? MaiMusic.scr() : 2) : 0, geo: here()}); }); });
  }
  /** Việc máy tự làm, không hỏi máy chủ: gọi điện, chỉnh tiếng, hỏi giờ. */
  async function local(t, me) {
    if (me && /^(mai )?(đọc|xem|mở|nghe|có)( giúp .{1,6}| cho .{1,6}| lại)? ?(các |những )?(tin nhắn|lời nhắn|tin mới|ai nhắn)/.test(t)) {
      var nt = CARE && CARE.on && (CARE.notes || [])[0]; if (nt) { var gg = GEN; for (var ni = 0; ni < Math.min(3, CARE.notes.length); ni++) { if (gg !== GEN) return true; await answer(said(CARE.notes[ni])); } } else await answer(a("Chưa có tin nhắn nào mới")); return true;
    }
    var m = t.match(/^(?:hãy |giúp .{1,6} |nhờ mai )?(?:gọi|bấm máy|nối máy)(?: (?:điện thoại|điện|thoại|video|hình))*(?: (?:cho|tới|với))* (.+)$/);
    if (m && !/mai ơi|taxi|grab|xe |đồ ăn|món/.test(t)) {
      var w = m[1].replace(/( (nhé|đi|giúp.*|ngay|với|hộ.*|bằng video|qua video|có hình|thấy mặt))+$/, ""), hit = ME.people.filter(function (p) { var n = norm(p.name), last = n.split(" ").pop(); return n === w || w.split(" ").pop() === last; })[0];
      if (hit || /^(con|cháu|người nhà|người thân|gia đình|các con|con trai|con gái|115|cấp cứu|xe cứu thương)( |$)/.test(w)) {
        var em = /115|cấp cứu|cứu thương/.test(w), net = ME.people.filter(function (p) { return p.uid; }), to = hit || (net.length === 1 && ME.people.length === 1 ? net[0] : null);
        if (!em && !me) { await answer(stranger(true)); $("#more").innerHTML = codeBtn(); return true; }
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
  /* ---------- Phần dùng chung với web ----------
     Mọi thẻ Mai có trên web (ví Xu, menu nước, sản phẩm, đặt chỗ, thời tiết, quảng cáo…) hiện bằng đúng trang /guest trong một khung nhỏ dưới câu
     trả lời (?the=<mã câu>), còn bản đồ, Túi Xu, sự kiện… mở nguyên trang trong app. Nhờ vậy web thêm gì thì app có nấy, không viết lại lần hai.
     Trang con gọi về đây qua window.X24MaiApp (web/js/x24-app.js). */
  var RICH = ["drinks", "wallet", "home", "products", "shop", "travel", "stay", "weather", "go_ad", "tour"], JOBS = {};
  function rich(j) { return !!(j.mid && CHAT && (RICH.some(function (k) { return j[k]; }) || (j.cards || []).length || (j.links || []).some(function (l) { return /^\/(?!\/)/.test(l.url || ""); }))); }
  function frame(j) { // j.travel_job: trang con tự chạy tiếp phần tìm tour
    if (j.travel_job) JOBS[j.mid] = j.travel_job;
    return '<iframe id="fr" title="Thẻ của Mai" src="/guest/' + esc(CHAT) + "?embed=1&the=" + esc(j.mid) + '" allow="autoplay; clipboard-write"></iframe>';
  }
  function openRich() { D.body.classList.add("way", "rich"); LAST = Date.now() + 600000; }
  var SH = null, NAV = false;
  function sheet(url, title) {
    unsheet(); if (W.MaiSpeak && ST !== "speak") MaiSpeak.stop();
    SH = D.createElement("div"); SH.id = "shw"; SH.innerHTML = '<div class="hd"><button data-shx="1">‹ Về với Mai</button><b>' + esc(title || "") + '</b></div><iframe id="sh" title="' + esc(title || "Xanh24") + '" src="' + esc(url) + '" allow="autoplay; clipboard-write; camera; microphone; fullscreen"></iframe>';
    D.body.appendChild(SH); send({k: "sheet", on: true});
  }
  function unsheet() { NAV = false; if (!SH) return; SH.remove(); SH = null; send({k: "sheet", on: false}); send({k: "keep", on: false}); offAll(); }
  /** Trang có chuyện riêng (ví, trò chuyện cũ): máy đang nhận giọng chủ nhân thì hỏi mã số trước. */
  function mineSheet(url, title) { if (!locked()) return sheet(url, title); askCode("Mã số để mở " + title).then(function (r) { if (r) sheet(url, title); }); }
  function moreMenu() {
    modal('<h2>Tiện ích Xanh24</h2><button class="pri" data-ask="Chỉ đường về nhà">Chỉ đường về nhà</button><button data-ask="Nhập địa chỉ nhà">Địa chỉ nhà</button>' + [["/guest/", "Nhắn chữ với Mai"], ["/events/", "Sự kiện quanh đây"], ["/phim", "Phim hài X24"], ["/dashboard/user", "Trang cá nhân"]].map(function (x) { return '<button data-pg="' + x[0] + '">' + x[1] + "</button>"; }).join("") + '<button data-ask="Mời Mai cốc nước">Mời Mai cốc nước</button><button data-x="1">Đóng</button>');
  }
  /* Bản đồ đang mở mà máy chưa cho xem vị trí: hộp to ở giữa, đè lên bản đồ, một nút bấm là tới đúng chỗ bật */
  var GX = false;
  function geoBox(err) {
    if (!SH || (err !== "perm" && err !== "off")) return;
    var go = err === "off" || GX;
    modal("<h2>" + (err === "off" ? "Máy đang tắt vị trí" : "Cho phép xem vị trí") + "</h2><p>Bản đồ cần biết " + P() + " đang ở đâu để chỉ đường.</p><p>" + (err === "off" ? "Bấm nút dưới, gạt bật vị trí lên, rồi quay lại đây." : go ? "Bấm nút dưới, chọn Quyền, chọn Vị trí, chọn Cho phép, rồi quay lại đây." : "Bấm nút dưới, rồi chọn Cho phép.") + '</p><button class="pri" data-gx="' + (err === "off" ? "gps" : go ? "app" : "ask") + '">' + (err === "off" ? "Bật vị trí" : "Cho phép vị trí") + '</button><button data-gx="no">Để sau</button>');
  }
  /* Vị trí cho trang con: app mới theo dõi liên tục, app cũ thì hỏi lại từng lần */
  var WT = {}, wn = 0, polling = false;
  function push(m) { POS = {lat: +(+m.lat).toFixed(6), lng: +(+m.lng).toFixed(6), acc: m.acc, head: m.head, spd: m.spd, at: Date.now()}; Object.keys(WT).forEach(function (k) { try { WT[k].cb(POS); } catch (e) {} }); }
  function offAll() { WT = {}; if (N.trk) send({k: "track", on: false}); }
  function track() {
    if (N.trk && N.geoOk && N.gps) return send({k: "track", on: true});
    if (polling) return; polling = true; POS = null;
    where().then(function (m) {
      polling = false; var ks = Object.keys(WT); if (!ks.length) return;
      if (m.err) { ks.forEach(function (k) { if (WT[k].err) WT[k].err(m.err === "perm" ? 1 : 2); }); geoBox(m.err); } else push(m);
      if (m.err !== "perm" && m.err !== "off") setTimeout(function () { if (Object.keys(WT).length) track(); }, m.err ? 5000 : 2500);
    });
  }
  function link(u) {
    if (N.trk) return send({k: "link", url: u});
    if (/^https:\/\/(www|maps)\.google\.com\/maps/.test(u)) return send({k: "nav", url: u});
    modal('<h2>Cần bản app mới để mở ứng dụng khác</h2><button class="pri" data-set="update">Cập nhật</button><button data-x="1">Đóng</button>');
  }
  var GRAB = null;
  function grab(s, from) {
    (GRAB ? Promise.resolve(GRAB) : api("/api/public/bootstrap").then(function (b) { return GRAB = ((b.settings || {}).ride || {}).grab || {}; })).then(function (c) {
      var p = POS && Date.now() - POS.at < 180000 ? POS : null; // điểm đón: vị trí vừa lấy; cũ hơn thì để Grab tự lấy
      link(c.app_url && W.X24Ride ? X24Ride.link({app: c.app_url, one: c.onelink}, s, from || p) : c.web || "https://www.grab.com/vn/transport/");
    }).catch(function () { hear({text: a("Mạng yếu, " + cap(P()) + " thử lại nhé")}); });
  }
  W.X24MaiApp = {
    jobs: JOBS, link: link, ask: function (t) { if (SH) unsheet(); talk("", t); },
    open: function (u) { mineSheet(u, /xu$/.test(u) ? "Túi Xu" : /[?&](pt|poi|find|q)=/.test(u) ? "Bản đồ" : "Xanh24"); },
    say: function (t) { if (!String(t).trim() || CALL || (NAV && /^(listen|think|busy)$/.test(ST))) return; hear({text: String(t)}); if (!SH) LAST = Date.now() + 600000; },
    size: function (h) { var f = $("#fr"); if (f) f.style.height = Math.ceil(h) + "px"; },
    clip: function (src, poster) { var v = $("#av"), old = "/sb/media/mai-loop.mp4", back = function () { v.onended = v.onerror = null; v.loop = true; v.muted = true; v.src = old; v.play().catch(function () {}); };
      v.loop = false; v.muted = false; v.poster = poster; v.src = src; v.onended = v.onerror = back; v.play().catch(function () { v.muted = true; v.play().catch(back); }); },
    keep: function (on) { NAV = !!on; send({k: "keep", on: !!on}); },
    save: function (name, data) { if (!N.trk) return Promise.resolve(false); return new Promise(function (ok) { var t = setTimeout(function () { saved = null; ok(false); }, 8000); saved = function (r) { clearTimeout(t); saved = null; ok(r); }; send({k: "save", name: name, data: data}); }); },
    watch: function (cb, err) { var id = ++wn; WT[id] = {cb: cb, err: err}; if (here()) setTimeout(function () { if (WT[id] && POS) cb(POS); }); track(); return id; },
    unwatch: function (id) { delete WT[id]; if (!Object.keys(WT).length && N.trk) send({k: "track", on: false}); }
  };
  var saved = null;

  function extra(j) {
    var h = "";
    if (j.tel && j.tel.length) h += '<div class="btns">' + j.tel.map(function (x) { return '<button class="red" data-call="' + esc(x.num) + '">' + esc(x.label) + "</button>"; }).join("") + "</div>";
    if (j.music && W.MaiMusic) h += MaiMusic.card(j, j.mid || "m").replace(/<a class="yt" href="https:\/\/www\.youtube.*?<\/a>/, "");
    if (spots(j).length) h += cards(spots(j));
    if (j.news) h += j.news.map(function (n) { return '<div class="it">' + esc(n.t) + "<small>" + esc(n.s) + "</small></div>"; }).join("");
    if (j.choices && j.choices.length) h += '<div class="btns">' + j.choices.slice(0, 4).map(function (c) { return '<button data-ask="' + esc(c.ask) + '">' + esc(c.label) + "</button>"; }).join("") + "</div>";
    if (rich(j)) h += frame(j);
    return h;
  }

  // ---------------------------------------------------------------- chỉ đường, tìm quanh đây
  var UPD = null, POS = null, SPOTS = [], AGAIN = null, geoWait = null;
  var WAY = /chỉ .{0,12}đường|đường (đi )?(tới|đến|ra|vào|sang|về)|đi (tới|đến|ra|về|sang) .*(thế nào|như nào|ra sao|đường nào|kiểu gì)|(làm sao|cách|thế nào để) (đi )?(tới|đến)/;
  function here() { return POS && Date.now() - POS.at < 300000 ? [POS.lat, POS.lng] : undefined; }
  function spots(j) { return (j.spots || []).filter(function (s) { return s && s.name; }); }
  function far(d) { return d < 1000 ? Math.max(10, Math.round(d / 10) * 10) + " mét" : (d / 1000).toFixed(1).replace(".0", "").replace(".", ",") + " km"; }
  function cards(l) {
    SPOTS = l.slice(0, 4); D.body.classList.add("way"); // có thẻ địa điểm thì thu hình Mai lại, nhường chỗ
    return SPOTS.map(function (s, i) { return '<div class="it">' + esc(s.name) + "<small>" + esc([s.dist != null ? "cách " + far(s.dist) : "", s.address].filter(Boolean).join(" · ")) + "</small>" + (N.geoCan ? '<div class="btns"><button data-way="' + i + '">' + (s.lat == null && s.x24 && s.x24.indexOf("dir=") < 0 ? "Tìm trên bản đồ" : "Chỉ đường") + "</button></div>" : "") + "</div>"; }).join("");
  }
  /** Hỏi máy đang ở đâu. Lần đầu Android hiện hộp thoại xin quyền, nên không đặt hạn chờ ngắn. */
  function where() {
    if (here()) return Promise.resolve({lat: POS.lat, lng: POS.lng});
    return new Promise(function (ok) {
      var t = setTimeout(function () { geoWait = null; ok({err: "none"}); }, 60000);
      geoWait = function (m) { clearTimeout(t); geoWait = null; if (!m.err) POS = {lat: +m.lat.toFixed(5), lng: +m.lng.toFixed(5), at: Date.now()}; ok(m); };
      send({k: "geo"});
    });
  }
  /** Chưa biết máy ở đâu: nói rõ lý do, đưa nút mở đúng chỗ. Bật xong quay lại là Mai làm tiếp, khỏi hỏi lại. */
  async function noPlace(err, again) {
    AGAIN = {go: again, at: Date.now()}; D.body.classList.add("way");
    var b = err === "perm" ? '<button class="pri" data-geo="1">Cho phép vị trí</button>' : err === "off" ? '<button class="pri" data-geo="off">Bật vị trí</button>' : '<button class="pri" data-geo="1">Thử lại</button>';
    $("#more").insertAdjacentHTML("afterbegin", '<div class="btns" id="geoB">' + b + "</div>");
    LAST = Date.now() + 180000;
    await answer(a(err === "perm" ? cap(I()) + " chưa được phép xem vị trí nên chưa chỉ đường được. " + cap(P()) + " bấm nút Cho phép vị trí nhé"
      : err === "off" ? "Máy đang tắt vị trí nên " + I() + " chưa biết " + P() + " ở đâu. " + cap(P()) + " bấm nút Bật vị trí, gạt bật lên rồi quay lại đây nhé"
      : cap(I()) + " chưa bắt được vị trí. " + cap(P()) + " ra chỗ thoáng, gần cửa sổ rồi bấm Thử lại nhé"));
  }
  function geoGo(k) { // nút trong noPlace
    if (k === "off" && !N.gps) return setting("gps");
    if (!N.geoOk && N.geoAsked) return setting("app"); // Android đã thôi hỏi: mở trang quyền của app
    N.geoAsked = true; retry();
  }
  function retry() { var g = AGAIN; AGAIN = null; if (g && Date.now() - g.at < 600000) solo(g.go); }
  /** Chạy một việc do bấm nút (không phải câu nói): nhả micro trước, xong thì chờ "Mai ơi" lại. */
  function solo(f) {
    var g = ++GEN, live = function () { return g === GEN; };
    send({k: "wake", on: false}); send({k: "dim", on: false}); mic(true); if (W.MaiSpeak) MaiSpeak.stop(); st("busy");
    Promise.resolve(f(live)).catch(function (e) { if (live()) return answer(e && e.status ? e.message : a("Mạng yếu, " + cap(P()) + " thử lại nhé")); }).then(function () { if (live()) rest(); });
  }
  async function way(j, text, live) {
    var l = spots(j);
    $("#more").innerHTML = l.length ? cards(l) : "";
    if (!N.geoCan) return answer(a((l.length ? cap(I()) + " tìm thấy " + l[0].name + (l[0].address ? ", " + l[0].address : "") + ". " : "") + "App trên máy là bản cũ nên chưa chỉ đường được. Nhờ con cháu vào xanh24.com, mục Tiện ích, tải bản mới giúp"));
    if (!j.need_geo) return path(l[0], live);
    if (!N.geoOk) { await answer(a(cap(I()) + " cần biết " + P() + " đang ở đâu. " + cap(P()) + " bấm Cho phép nhé")); if (!live()) return; N.geoAsked = true; }
    st("busy"); var w = await where(); if (!live()) return;
    var redo = async function (live2) { // có vị trí rồi thì hỏi lại đúng câu cũ
      st("busy"); var w2 = await where(); if (!live2()) return; if (w2.err) return noPlace(w2.err, redo);
      st("think"); var r = await ask(text); if (!live2()) return; $("#more").innerHTML = extra(r); LAST = Date.now(); await answer(r.text || a(cap(I()) + " chưa tìm được chỗ nào"));
    };
    return w.err ? noPlace(w.err, redo) : redo(live);
  }
  function inMap(s) { return s.lat > 20.4 && s.lat < 21.5 && s.lng > 104.9 && s.lng < 106.4; } // vùng bản đồ Xanh24 (Hà Nội)
  function mapUrl(s) { return "/?mode=web&pt=" + s.lat + "," + s.lng + "&name=" + encodeURIComponent(s.name) + "&dir=" + (s.mode || "driving"); }
  async function path(s, live) {
    var i = SPOTS.indexOf(s), others = SPOTS.filter(function (x) { return x !== s; });
    if (s.lat == null) { // Mai gợi ý theo tên, không có toạ độ: bản đồ Xanh24 tự tìm theo tên
      sheet(s.x24 || "/?mode=web&locate=1&dir=driving&find=" + encodeURIComponent(s.name + (s.address ? ", " + s.address : "")), "Bản đồ"); return answer(a(cap(I()) + " mở bản đồ tới " + s.name + " rồi")); }
    if (!N.geoOk && !here()) { await answer(a(cap(I()) + " tìm thấy " + s.name + ". Để chỉ đường, " + P() + " bấm Cho phép vị trí nhé")); if (!live()) return; N.geoAsked = true; }
    st("busy"); show("<b class=big>Đang tìm đường…</b>"); var w = await where(); if (!live()) return;
    var nav = '<button class="pri" data-nav="' + i + '">Bắt đầu đi</button><button data-ride="' + i + '">Đúng rồi, gọi Grab</button>';
    if (w.err) { $("#more").innerHTML = cards(SPOTS); return noPlace(w.err, function (l2) { return path(s, l2); }); }
    var get = function (mode) { return api("/api/public/route?mode=" + mode + "&from=" + w.lng + "," + w.lat + "&to=" + s.lng + "," + s.lat); };
    var mode = s.dist > 1500 ? "driving" : "foot", r = await get(mode); if (!live()) return; // chim bay đã quá 1,5 km thì khỏi hỏi đường đi bộ
    if (mode === "foot" && r.distance > 1500) { mode = "driving"; r = await get(mode); if (!live()) return; }
    s.mode = mode;
    var real = r.source === "osrm", st2 = real ? (r.steps || []).filter(function (x) { return x.text; }) : [], min = Math.max(1, Math.round(r.duration / 60));
    var sum = (mode === "foot" ? "Đi bộ " : "Đi xe ") + (real ? "" : "ước chừng ") + far(r.distance) + ", khoảng " + (min < 90 ? min + " phút" : (min / 60).toFixed(1).replace(".", ",") + " tiếng");
    $("#more").innerHTML = '<div class="btns go2">' + nav + "</div>" + (s.approx ? '<p class="wn">Bản đồ chưa có đúng số ' + esc(s.approx) + ", đây là chỗ gần nhất</p>" : "") + (inMap(s) ? '<iframe id="mapf" title="Bản đồ đường đi" src="' + esc(mapUrl(s) + "&mini=1&from=" + w.lat + "," + w.lng) + '"></iframe>' : "") + (s.address ? '<p class="wn">' + esc(s.address) + "</p>" : "") +
      (st2.length ? '<ol class="wy">' + st2.slice(0, 40).map(function (x) { return "<li>" + esc(x.text) + (x.distance >= 10 ? "<small>" + esc(far(x.distance)) + "</small>" : "") + "</li>"; }).join("") + "</ol>" : "") +
      (others.length ? '<p class="wn">Không phải chỗ này?</p>' + SPOTS.map(function (x, k) { return x === s ? "" : '<div class="btns"><button data-way="' + k + '">' + esc(x.name) + "</button></div>"; }).join("") : "");
    var first = st2.filter(function (x) { return x.text !== "Đến nơi"; }).slice(0, 3).map(function (x) { return x.text + (x.distance >= 10 ? ", đi " + far(x.distance) : ""); }).join(". ");
    LAST = Date.now(); st("speak"); D.body.classList.add("ans"); show("<b class=big>" + esc(s.name) + "</b>" + esc(sum)); // lời đọc dài hơn chữ trên màn, để nút bản đồ luôn nhìn thấy
    await speak(a((s.approx ? "Bản đồ chưa có đúng số " + s.approx + ", " + I() + " dẫn tới gần đó. " : "") + "Tới " + s.name + ". " + sum + ". " + (first ? first + ". " : "") + cap(P()) + " bấm Bắt đầu đi để " + I() + " chỉ từng chỗ rẽ. Đúng đường chưa ạ? Muốn đi xe thì " + P() + " nói: Gọi xe, " + I() + " đưa sang Grab giúp"));
    if (live()) LAST = Date.now() + 600000; // để đường đi trên màn hình lâu hơn, ông bà còn xem lại
    return true;
  }

  // ---------------------------------------------------------------- lời nhắn của con cháu, hỏi thăm trong ngày
  function care() { return api("/api/public/care/state").then(function (j) { if (j.login === false) return pairAgain(); CARE = j; if (ST === "idle" || ST === "play") notes(); }).catch(function () {}); }
  /* Quyền còn thiếu để gọi "Mai ơi" ở đâu Mai cũng hiện lên: nhắc ngay trên màn chính, bấm Để sau thì ba hôm nữa nhắc lại */
  function need() {
    var off = function (k) { return Date.now() - (+ls("x24_mai_skip_" + k) || 0) < 3 * 86400e3; };
    return perm(off) || (port && N.voiceCan && !N.voice && !off("voice") ? ["voice", "Xác nhận giọng nói: để Mai nhận ra giọng " + P() + ", người lạ không hỏi được chuyện riêng", "Ghi giọng"] : null);
  }
  function perm(off) {
    if (!port || N.dedicated || N.wakeOk === false) return null;
    if (N.overlay === false && !off("overlay")) return ["overlay", "Bật thêm một quyền để gọi “Mai ơi” là Mai tự hiện ra, kể cả ở màn hình ngoài"];
    if (N.always && N.batt === false && !off("batt")) return ["batt", "Cho Mai chạy nền để tắt màn hình vẫn nghe được “Mai ơi”"];
    return null;
  }
  function notes() {
    var e = $("#note"); if (BAT) { e.innerHTML = '<div class="nt e"><p>Máy còn ' + BAT + "% pin. " + esc(cap(P())) + " cắm sạc giúp Mai nhé" + (ME.pron ? " ạ" : "") + "</p></div>"; return; }
    if (!CARE) { e.innerHTML = ""; return; }
    var hot = {emergency: 0, silent: 1, msg: 2}, l = (CARE.notes || []).slice().sort(function (x, y) { return (hot[x.kind] == null ? 9 : hot[x.kind]) - (hot[y.kind] == null ? 9 : hot[y.kind]); }), n = l[0], h = new Date().getHours();
    if (n && n.kind === "msg" && locked() && !fresh()) { // chưa nhận ra giọng chủ nhân: chỉ báo có tin, không hiện, không đọc nội dung
      e.innerHTML = '<div class="nt"><p>' + esc(cap(P())) + " có " + l.length + ' tin nhắn mới</p><div class="btns"><button class="pri" data-mine="1">Mở tin nhắn</button></div></div>';
      if (!told[n.id] && h >= 7 && h < 21 && ST === "idle") { l.forEach(function (x) { told[x.id] = 1; }); hear({kind: "", text: a(cap(P()) + " ơi, " + P() + " có tin nhắn mới. " + cap(P()) + " gọi Mai ơi, rồi nói: đọc tin nhắn")}); }
    } else if (n) {
      e.innerHTML = '<div class="nt' + (n.kind === "emergency" ? " e" : "") + '"><p>' + (n.kind === "msg" && n.from ? "<b>" + esc(n.from) + " nhắn:</b> " : "") + esc(n.text) + '</p><div class="btns"><button data-hear="' + n.id + '">Nghe lại</button><button class="pri" data-seen="' + n.id + '">Đã xem' + (l.length > 1 ? " (còn " + (l.length - 1) + ")" : "") + "</button></div></div>";
      if (n.kind === "msg" && !told[n.id] && h >= 7 && h < 21 && ST === "idle") { told[n.id] = 1; hear(n); }
    } else if (need()) {
      var q = need(); e.innerHTML = '<div class="nt"><p>' + q[1] + '</p><div class="btns"><button class="pri" data-set="' + q[0] + '">' + (q[2] || "Bật ngay") + '</button><button data-skip="' + q[0] + '">Để sau</button></div></div>';
    } else if ((CARE.cared || []).some(function (c) { return c.share; }) && !CARE.feel && h >= 6 && h < 21) {
      e.innerHTML = '<div class="nt"><p>Hôm nay ' + esc(P()) + ' thấy trong người thế nào' + (ME.pron ? " ạ" : "") + '?</p><div class="btns"><button class="pri" data-feel="ok">Tôi khoẻ</button><button data-feel="tired">Hơi mệt</button></div></div>';
    } else if (UPD && Date.now() - (+ls("x24_mai_later") || 0) > 20 * 3600e3) { // máy chưa tự cài ngầm được thì mời bấm
      e.innerHTML = '<div class="nt"><p>App Mai có bản mới</p><div class="btns"><button class="pri" data-set="update">Cập nhật</button><button data-later="1">Để sau</button></div></div>';
    } else e.innerHTML = "";
  }
  function said(n) { return n.kind === "msg" && n.from ? cap(P()) + " ơi, " + n.from + " nhắn" + (ME.pron ? " ạ" : "") + ". " + n.text : n.text; }
  async function hear(n) {
    var g = ++GEN; send({k: "wake", on: false}); send({k: "dim", on: false}); mic(true); st("speak");
    await speak(said(n));
    if (g === GEN) rest();
  }

  // ---------------------------------------------------------------- gọi người nhà, báo khẩn
  function modal(h) { $("#mod").innerHTML = '<div class="box" role="dialog" aria-modal="true">' + h + "</div>"; }
  function close() { clearInterval(sosT); sosOn = false; $("#mod").innerHTML = ""; if (codeOk) codeOk.off(); }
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
    if (locked()) return askCode("Mã số để vào cài đặt", true).then(function (ok) { if (ok) setup2(); });
    var x = 12 + Math.floor(Math.random() * 27), y = 13 + Math.floor(Math.random() * 28);
    modal("<h2>Phần này dành cho người cài máy</h2><label>" + x + " + " + y + ' bằng mấy?<input type="tel" id="gA" maxlength="3" autocomplete="off"></label><button class="pri" id="gO">Mở cài đặt</button><button data-x="1">Đóng</button>');
    $("#gO").onclick = function () { if (+$("#gA").value === x + y) setup2(); else close(); };
  }
  function setup2() {
    modal("<h2>Cài đặt</h2><p>Máy của " + esc(ME.name || "…") + " · bản " + esc(N.v || "") + "</p>" + (N.voiceCan ? '<button class="' + (N.voice ? "" : "pri") + '" data-set="voice">' + (N.voice ? "Xác nhận giọng nói: đang bật. Ghi lại giọng" : "Xác nhận giọng nói chủ nhân") + "</button>" + (N.voice ? '<button data-set="vwipe">Tắt xác nhận giọng, xoá dấu giọng</button>' : "") : "") + '<label>Tiếng của Mai<input type="range" id="vR" min="1" max="10" value="' + (N.vol || 7) + '"></label>' +
      '<label>Độ nhạy khi gọi “Mai ơi”<input type="range" id="sR" min="1" max="5" value="' + (N.sens || 3) + '"></label>' +
      '<button data-set="dedicated">' + (N.dedicated ? "Đang là máy riêng cho Mai. Đổi thành điện thoại thường" : "Biến thành máy riêng cho Mai") + '</button>' +
      '' + (N.dedicated && !N.owner ? '<button data-set="pin">' + (N.pin ? "Thôi khoá ứng dụng khác" : "Khoá các ứng dụng khác") + "</button>" : "") + '<button data-set="wifi">Wi-Fi</button><button data-set="mic">Quyền micro và gọi điện</button>' + (N.overlay === false ? '<button data-set="overlay">Cho Mai tự hiện lên khi gọi “Mai ơi”</button>' : "") +
      (N.always != null && !N.dedicated ? '<button data-set="always">' + (N.always ? "Đang nghe cả khi tắt màn hình. Đổi thành chỉ nghe khi màn hình sáng" : "Nghe “Mai ơi” cả khi tắt màn hình") + "</button>" : "") + (N.batt === false && !N.dedicated ? '<button data-set="batt">Cho Mai chạy nền, không bị máy cho ngủ</button>' : "") +
      '<button data-set="update">Kiểm tra bản mới</button><button data-set="android">Cài đặt của máy</button><button data-set="unpair">Gỡ máy khỏi tài khoản này</button><button data-x="1">Đóng</button>');
    $("#vR").onchange = function () { N.vol = +this.value; send({k: "vol", v: N.vol}); speak("Tiếng của Mai như thế này"); };
    $("#sR").onchange = function () { N.sens = +this.value; send({k: "sens", v: N.sens}); };
  }
  function setting(k) {
    if (k === "dedicated") { N.dedicated = !N.dedicated; send({k: "dedicated", on: N.dedicated}); return close(); }
    if (k === "overlay") return modal("<h2>Cho Mai tự hiện lên</h2><p>Màn hình tiếp theo là danh sách ứng dụng:</p><p>1. Tìm <b>" + (parseFloat(N.v) < 0.4 ? "Mai cho ông bà" : "Xanh24 Go! Cho ông bà") + "</b></p><p>2. Gạt công tắc sang bật</p><p>3. Bấm nút quay lại tới khi thấy Mai</p>" + '<button class="pri" data-over="1">Mở danh sách</button><button data-x="1">Để sau</button>');
    if (k === "always") { N.always = !N.always; send({k: "always", on: N.always}); return close(); }
    if (k === "update") { if (UPD) UPD.go = N.srcOk === false; modal("<h2>Đang tìm bản mới…</h2><button data-x=1>Đóng</button>"); return send({k: "update"}); }
    if (k === "unpair") { modal("<h2>Gỡ máy khỏi tài khoản của " + esc(ME.name) + '?</h2><p>Muốn dùng lại thì quét mã như lúc đầu.</p><button class="red" id="uY">Gỡ máy</button><button data-x="1">Thôi</button>');
      $("#uY").onclick = function () { api("/api/public/mai-app/devices/" + ME.id, null, "DELETE").catch(function () {}).then(function () { close(); pairAgain(); }); }; return; }
    if (k === "voice") { close(); return consent(); }
    if (k === "vwipe") return askCode("Mã số để xoá dấu giọng", true).then(function (ok) { if (ok) { send({k: "vwipe", code: ok}); N.voice = false; modal("<h2>Đã xoá dấu giọng khỏi máy. Từ giờ Mai trò chuyện với mọi người như nhau.</h2><button data-x=1>Đóng</button>"); } });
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
  function pairAgain() { GEN++; W.X24_TOKEN = TOKEN = ""; unsheet(); if (port && W.X24Auth) X24Auth.clear(); CHAT = null; CARE = null; ls("x24_mai_chat", null); send({k: "wake", on: false}); if (W.MaiSpeak) MaiSpeak.stop(); saveKey(""); pair(); }
  var PAIR = "";
  function pairCode() {
    return api("/api/public/mai-app/pair", {kind: N.kind || (Math.min(screen.width, screen.height) >= 600 ? "tablet" : "phone"), model: N.model || "", v: N.v || ""}).then(function (j) { saveKey(j.key); PAIR = j.code; return j; });
  }
  function pair() {
    clearTimeout(pollT); full("<h1>Đang lấy mã…</h1>", true);
    pairCode().then(function (j) {
      full('<h1>Gắn máy này với tài khoản Xanh24</h1><button class="pri" id="lgB">Đăng nhập trên máy này</button><p>Hoặc dùng điện thoại khác: quét mã QR, hoặc vào xanh24.com, mục Người thân &amp; bạn bè, chọn Gắn máy rồi nhập số</p><div class="cd6">' + j.code.slice(0, 3) + " " + j.code.slice(3) + '</div><div class="qr">' + (j.qr ? qrSvg(j.qr) : "") + "</div><p>Chỉ làm một lần. Đăng nhập trên trang web thôi thì app chưa vào được.</p>");
      $("#lgB").onclick = function () { signIn(); };
      poll();
    }).catch(function (e) { full("<h1>" + (e.status === 404 ? "Tính năng này chưa mở" : "Chưa kết nối được") + "</h1><p>" + esc(e.status ? e.message : "Kiểm tra Wi-Fi rồi thử lại nhé.") + '</p><button class="pri" id="rt">Thử lại</button>' + (port ? '<button data-set="wifi">Mở Wi-Fi</button>' : ""), true); $("#rt").onclick = pair; });
  }
  /* Chỉ có một điện thoại thì không tự quét mã của chính nó được: đăng nhập ngay ở đây.
     Mã đăng nhập chỉ dùng để gắn máy rồi bỏ, máy giữ mã riêng của máy như khi quét QR. */
  function signIn(up) {
    var tk = ""; clearTimeout(pollT);
    var f = function (label, name, more) { return "<label>" + label + '<input name="' + name + '" required ' + more + "></label>"; };
    full("<h1>" + (up ? "Tạo tài khoản Xanh24" : "Đăng nhập Xanh24") + '</h1><form id="lgF">' + f("Tên đăng nhập", "username", 'autocomplete="username" autocapitalize="none" maxlength="40"') +
      (up ? f("Số điện thoại", "phone", 'type="tel" autocomplete="tel"') + f("Email", "email", 'type="email" autocomplete="email"') : "") +
      f("Mật khẩu", "password", (up ? 'minlength="8" autocomplete="new-password" placeholder="Chữ hoa, chữ thường, số"' : 'autocomplete="current-password"') + ' type="password"') +
      '<p class="er" id="lgE" role="alert"></p><button class="pri" id="lgO">' + (up ? "Tạo tài khoản" : "Đăng nhập") + '</button></form><button id="lgU">' + (up ? "Đã có tài khoản" : "Chưa có tài khoản") + '</button><button id="lgX">Quay lại</button>' + (up ? "" : "<p>Quên mật khẩu thì vào xanh24.com để đặt lại.</p>"), true);
    $("#lgU").onclick = function () { signIn(!up); }; $("#lgX").onclick = pair;
    $("#lgF").onsubmit = function (ev) {
      ev.preventDefault(); var d = {}, o = $("#lgO"); [].forEach.call(ev.target.elements, function (x) { if (x.name) d[x.name] = x.value; }); d.username = d.username.trim().toLowerCase(); if (!up) d.section = "user";
      o.disabled = true; $("#lgE").textContent = "";
      (tk ? claimBy(tk) : api(up ? "/api/cms/register" : "/api/cms/login", d, "POST", true).then(function (j) { return claimBy(tk = j.token); }))
        .catch(function (e) { if ($("#lgE")) { o.disabled = false; $("#lgE").textContent = e.status ? e.message : "Mạng yếu, thử lại nhé."; } });
    };
  }
  function claimBy(tok) {
    var look = function () { return api("/api/public/mai-app/claim/" + PAIR, null, "GET", true, tok); };
    return look().catch(function (e) { if (e.status !== 410) throw e; return pairCode().then(look); }).then(function (j) { // gõ lâu quá 10 phút thì lấy mã mới
      var take = function (id) { return api("/api/public/mai-app/claim/" + PAIR, {care: id}, "POST", true, tok).then(helloSrv).then(enter); };
      if (!j.people.length) return take(0);
      full("<h1>Ai dùng máy này?</h1>" + j.people.map(function (p) { return '<button class="pri" data-w="' + p.id + '">' + esc(p.name) + "</button>"; }).join("") + '<button data-w="0">Chính tôi (' + esc(j.me) + ')</button><p class="er" id="lgE" role="alert"></p>', true);
      [].forEach.call(D.querySelectorAll("#full [data-w]"), function (b) { b.onclick = function () { b.disabled = true; take(+b.dataset.w).catch(function (e) { b.disabled = false; if (e.status === 410) return pair(); if ($("#lgE")) $("#lgE").textContent = e.status ? e.message : "Mạng yếu, thử lại nhé."; }); }; });
    });
  }
  function poll() { clearTimeout(pollT); pollT = setTimeout(function () { helloSrv().then(function (j) { if (j.status === "waiting") poll(); else enter(j); }).catch(poll); }, 3000); }
  function helloSrv() { return api("/api/public/mai-app/hello", {key: KEY, v: N.v || "", vc: +N.vc || (/^\d+\.\d+\.\d+\.\d+$/.test(N.v || "") ? 1000 + +N.v.split(".")[3] : 0)}); } // bản cũ không gửi vc: số cuối của tên bản là số lần dựng (go-kiosk.yml)
  function agree(j) {
    var p = j.pron || "bác";
    full("<h1>" + esc(j.by) + " nhờ Mai bầu bạn với " + esc(p) + "</h1><p>Cháu là Mai, trợ lý ảo của Xanh24. Cháu trò chuyện, mở nhạc, đọc tin và để ý sức khoẻ cùng " + esc(p) + ".</p><p><b>Cháu sẽ báo cho " + esc(j.by) + ":</b></p><ul><li>" + esc(cap(p)) + " có trò chuyện không, nghe vui hay mệt, có nhắc đau ốm gì</li><li>Khi có dấu hiệu nguy cấp (cả số liên lạc khẩn cấp cũng nhận tin)</li><li>Khi quá " + j.silent_hours + " giờ không thấy " + esc(p) + " trả lời</li></ul><p>Cháu không kể nguyên văn. " + esc(j.by) + " có thể gắn thêm máy khác, mỗi lần như vậy cháu báo " + esc(p) + " biết. Micro của máy chờ nghe câu “Mai ơi”; trước câu đó không gửi gì đi đâu cả.</p><button class=\"pri\" id=\"yes\">" + esc(cap(p)) + ' đồng ý</button><button id="hr">Nghe Mai đọc</button><button id="no">Không đồng ý</button>', true);
    var go = function (v) { api("/api/public/mai-app/agree", {key: KEY, agree: v}).then(enter).catch(function () { agree(j); }); if (W.MaiSpeak) MaiSpeak.stop(); };
    $("#yes").onclick = function () { go(true); }; $("#no").onclick = function () { go(false); };
    $("#hr").onclick = function () { speak([].map.call(D.querySelectorAll("#full h1,#full p,#full li"), function (x) { return x.textContent; }).join(". ")); };
  }
  /** Trang con (ví, bản đồ, chat) dùng chung phiên của máy; chỉ trong app, không đè phiên đang có của trình duyệt. */
  function sign(t) { W.X24_TOKEN = TOKEN = t; if (port && W.X24Auth) X24Auth.set(t, true); }
  function enter(j) {
    clearTimeout(pollT);
    if (j.status === "waiting") return pair();
    if (j.status === "consent") return agree(j);
    if (j.status !== "active") return pairAgain();
    var first = ls("x24_mai_ready") !== String(j.id);
    sign(j.token); ME = {id: j.id, name: j.name, pron: j.pron, people: j.people || []}; UPD = j.update || null;
    if (first && port) return how(j);
    ready();
  }
  function how(j) {
    full("<h1>Máy này dùng thế nào?</h1><p><b>Máy riêng cho Mai:</b> bật máy là thấy Mai, màn hình luôn mở, nên cắm sạc và đặt ở phòng khách hay đầu giường.</p><p><b>Điện thoại đang dùng:</b> máy dùng như cũ, gọi “Mai ơi” là Mai hiện ra.</p><button class=\"pri\" id=\"h1\">Máy riêng cho Mai</button><button id=\"h0\">Điện thoại đang dùng</button>", true);
    var go = function (d) { ls("x24_mai_ready", String(j.id)); N.dedicated = d; send({k: "mic"}); setTimeout(function () { send({k: "dedicated", on: d}); }, 300); if (N.voiceCan && !N.voice) consent(true); else ready(true); };
    $("#h1").onclick = function () { go(true); }; $("#h0").onclick = function () { go(false); };
  }
  // ---------------------------------------------------------------- nhận giọng chủ nhân (phần máy: Voice.kt)
  var SEEN = 0, OPEN = 0; // lần cuối nghe đúng giọng chủ nhân; mã số mở được tới lúc nào
  function locked() { return !!N.voice && Date.now() > OPEN; }
  function fresh() { return Date.now() - SEEN < 120000; }
  /* Người lạ hỏi việc riêng: không chuyển câu hỏi đi, không để Mai hứa suông */
  var PRIV = /(^| )(nhắn|nhắc)( tin| lời)? (cho|với|tới|con|cháu|bố|mẹ)|tin nhắn|lời nhắn|ai (nhắn|gọi)|mật khẩu|mã số|số (điện thoại|tài khoản)|địa chỉ|chuyển tiền|đặt mua|mua giúp|mua cho|thanh toán|(bệnh|thuốc|sức khoẻ|sức khỏe) (của|gì|đang)|hôm (nay|qua) .{0,20}(nói|kể|hỏi) gì|chủ (nhà|máy|nhân)/;
  /* Chủ nhân hỏi việc tiền bạc, hồ sơ sức khoẻ: hỏi thêm mã số. Than đau, hỏi cách chữa thì không, để khỏi chậm lúc cần */
  var SENS = /mật khẩu|số tài khoản|số dư|chuyển tiền|rút tiền|thanh toán|đặt mua|mua (giúp|cho|hộ)|(đọc|xem|kể|nhắc|cho).{0,16} (bệnh án|đơn thuốc|kết quả (khám|xét nghiệm)|hồ sơ)|(tôi|bà|ông|bác|cụ) (đang )?(bị|có|mắc) (những )?bệnh gì|(tôi|bà|ông|bác|cụ) đang uống (những )?thuốc gì/;
  function stranger(priv) { return priv ? a("Việc này " + I() + " chỉ làm khi nghe đúng giọng " + (ME.pron ? P() : "chủ nhân") + ". Nếu đúng là " + P() + " thì chạm nút nhập mã số nhé") : "Mai nghe giọng lạ nên chỉ nói chuyện chung thôi ạ."; }
  function codeBtn() { return '<div class="btns"><button data-code="1">Nhập mã số</button></div>'; }
  var codeOk = null;
  /** Bàn phím số. Đúng mã thì trả về mã và mở việc riêng 10 phút (keep: chỉ kiểm tra, không mở). */
  function askCode(title, keep) {
    return new Promise(function (ok) {
      var v = "", fin = function (r) { codeOk = null; close(); if (r && !keep) { OPEN = Date.now() + 600000; SEEN = Date.now(); } ok(r); };
      modal("<h2>" + esc(title) + '</h2><div class="cd6" id="cV" aria-live="polite"></div><p id="cM"></p><div class="keys">' + [1, 2, 3, 4, 5, 6, 7, 8, 9, "Xoá", 0, "Đóng"].map(function (n) { return '<button data-key="' + n + '">' + n + "</button>"; }).join("") + "</div><small>Quên mã: con cháu gỡ máy này trên xanh24.com, mục Người thân &amp; bạn bè, rồi gắn lại.</small>");
      var draw = function () { $("#cV").textContent = "●●●●".slice(0, v.length) + "○○○○".slice(v.length); }; draw();
      codeOk = {key: function (n) { if (n === "Đóng") return fin(""); if (n === "Xoá") v = v.slice(0, -1); else if (v.length < 4) v += n; draw(); if (v.length === 4) send({k: "code", code: v}); },
        res: function (r) { if (r === 0) return fin(v); v = ""; draw(); $("#cM").textContent = r < 0 ? "Mã chưa đúng, thử lại nhé" : "Sai nhiều lần. Đợi " + (r > 90 ? Math.ceil(r / 60) + " phút" : r + " giây") + " rồi thử lại"; }, off: function () { codeOk = null; ok(""); }};
    });
  }
  /** Giọng bị khàn, ốm: bấm mã số thay cho giọng. */
  function byCode() { return askCode("Mã số bốn chữ số").then(function (r) { if (r) { $("#more").innerHTML = ""; hear({text: a("Đúng rồi. " + cap(I()) + " nghe " + P() + " đây, " + P() + " gọi Mai ơi nhé")}); } else if (ST !== "speak") rest(); }); }
  /** Mở tin nhắn bằng nút: nói một câu để so giọng, không được thì mã số. */
  async function mine() {
    var g = ++GEN; send({k: "wake", on: false}); mic(true); st("speak"); var s = a(cap(P()) + " nói giúp " + I() + ": Mai ơi, đọc tin nhắn cho " + P()); show("<b class=big>" + esc(s) + "</b>"); await speak(s); if (g !== GEN) return;
    st("listen"); var r = await listen(); if (g !== GEN) return;
    if (r.who === "me") { SEEN = Date.now(); hello(); await local("đọc tin nhắn", true); if (g === GEN) rest(); return; }
    st("busy"); if (await askCode("Mai chưa nhận ra giọng. Nhập mã số") && g === GEN) { await local("đọc tin nhắn", true); } if (g === GEN) { hello(); rest(); }
  }

  var LINES = ["Mai ơi, hôm nay trời có mưa không, có cần mang ô không?", "Sáng nay tôi dậy sớm, pha ấm trà rồi ra sân ngồi hóng mát.", "Mai ơi, mở cho tôi nghe mấy bài hát ngày xưa nhé.", "Cuối tuần này các con cháu về ăn cơm, nhà đông vui lắm.", "Tôi thích đi bộ quanh hồ vào buổi chiều, khi trời đã dịu nắng.", "Mai ơi, đọc tin tức hôm nay cho tôi nghe với."];
  function consent(first) {
    GEN++; send({k: "wake", on: false}); if (W.MaiSpeak) MaiSpeak.stop();
    var done = function () { unfull(); if (first) ready(true); else { hello(); rest(); } };
    full("<h1>Cho Mai nhận ra giọng " + esc(P()) + "?</h1><p>" + esc(cap(P())) + " đọc 6 câu ngắn, chừng một phút. Sau đó người lạ gọi Mai thì Mai chỉ nói chuyện chung, không kể chuyện riêng, không đọc tin nhắn, không gọi điện hay mua hàng thay " + esc(P()) + ".</p><ul><li>Dấu giọng là dữ liệu sinh trắc. Nó chỉ nằm trong máy này, không gửi lên mạng.</li><li>Khi bật, câu hỏi được gửi qua máy chủ Xanh24 tới dịch vụ đổi giọng nói thành chữ. Xanh24 không lưu đoạn tiếng.</li><li>Xoá lúc nào cũng được, trong Cài đặt.</li><li>Giọng khàn hay ốm thì nhập mã số bốn chữ số. Báo khẩn và gọi 115 luôn dùng được, giọng ai cũng được.</li><li>Nhận giọng có lúc nhầm, nhất là người nhà giọng giống nhau.</li></ul>" +
      '<button class="pri" id="vY">' + esc(cap(P())) + ' đồng ý, ghi giọng</button><button id="vH">Nghe Mai đọc</button><button id="vN">Để sau</button>', true);
    $("#vY").onclick = function () { if (W.MaiSpeak) MaiSpeak.stop(); send({k: "vbegin"}); enrol(0, done); }; $("#vN").onclick = function () { if (W.MaiSpeak) MaiSpeak.stop(); done(); };
    $("#vH").onclick = function () { speak([].map.call(D.querySelectorAll("#full h1,#full p,#full li"), function (x) { return x.textContent; }).join(". ")); };
  }
  function enrol(i, done, note) {
    if (i >= LINES.length) return newCode(done);
    full("<h1>Câu " + (i + 1) + " trên " + LINES.length + "</h1><p>" + esc(note || "Chỉ mình " + P() + " đọc, giọng như ngày thường. Không đọc được chữ thì con cháu đọc trước, " + P() + " nói theo.") + '</p><p class="line">' + esc(LINES[i]) + '</p><button class="pri" id="vR">Bắt đầu đọc</button><button id="vN">Thôi, để sau</button>', true);
    $("#vN").onclick = function () { send({k: "stop", drop: true}); vtake = null; done(); };
    $("#vR").onclick = function () { var b = this; b.disabled = true; b.textContent = "Đang nghe…"; vtake = function (y) { vtake = null;
      if (y === "mic") return enrol(i, done, "Máy chưa cho Mai dùng micro. Bấm cho phép rồi thử lại nhé.");
      enrol(y ? i : i + 1, done, y === "differs" ? "Câu này nghe khác giọng các câu trước. Đọc lại ở chỗ yên, chỉ một người nói nhé." : y === "short" ? "Mai nghe chưa đủ. Đọc lại cả câu, to hơn một chút nhé." : y ? "Mai chưa ghi được. Thử lại nhé." : "Tốt rồi, câu tiếp theo nhé."); }; send({k: "vtake"}); };
  }
  var vtake = null, vsave = null;
  function newCode(done) {
    full("<h1>Đặt mã số bốn chữ số</h1><p>Dùng khi giọng khàn, khi hỏi việc tiền bạc, hồ sơ sức khoẻ, và để vào Cài đặt. Đừng chọn 1234 hay năm sinh.</p><label>Mã số<input type='tel' id='nC' maxlength='4' autocomplete='off'></label><p id='nM'></p><button class='pri' id='nO'>Lưu</button>", true);
    $("#nO").onclick = function () { var c = $("#nC").value; if (!/^[0-9]{4}$/.test(c) || /^(\d)\1{3}$/.test(c) || c === "1234") { $("#nM").textContent = "Cần đủ bốn chữ số, khó đoán hơn một chút nhé"; return; }
      vsave = function (ok) { vsave = null; if (!ok) { send({k: "vbegin"}); return enrol(0, done, "Mai chưa ghi đủ giọng. Mình đọc lại từ đầu nhé."); }
        SEEN = Date.now(); full("<h1>Xong rồi</h1><p>Mai đã nhớ giọng " + esc(P()) + '. Con cháu ghi lại mã số vào chỗ an toàn nhé.</p><button class="pri" id="vD">Bắt đầu dùng</button>', true); $("#vD").onclick = done; };
      send({k: "vsave", code: c}); };
  }

  function ready(first) {
    unfull(); hello(); st("idle"); care();
    if (PEND) { PEND = false; native({t: "wake"}); return; }
    if (first) { hear({kind: "", text: a("Chào " + P() + ", " + I() + " là Mai. Muốn nói chuyện, " + P() + " cứ gọi: Mai ơi")}); } else rest();
  }
  function renew() { if (!KEY || !TOKEN) return; helloSrv().then(function (j) { if (j.status !== "active") return pairAgain(); sign(j.token); UPD = j.update || null; ME.people = j.people || []; ME.pron = j.pron; ME.name = j.name; }).catch(function () {}); }

  // ---------------------------------------------------------------- tin từ app
  function native(m) {
    if (m.t === "init") { var had = !!N.t; N = m; if (m.pip) W.X24Host = send; W.X24Zing = !!m.zing; W.X24CanLock = !!m.lock; if (!had) begin(m.key || ""); return; }
    if (m.t === "wake") { if (CALL) return; hangBox(); if (SH) { if (NAV) SH.hidden = true; else unsheet(); } if (!TOKEN) { PEND = true; return; } if ($("#mod").innerHTML) close(); LAST = Date.now(); return talk(pick(ME.pron ? ["Dạ, " + I() + " nghe đây ạ", "Dạ, Mai đây ạ", "Dạ, " + P() + " gọi " + I() + " ạ"] : ["Mai nghe đây", "Mai đây"])); }
    if (m.t === "info") { var was = N.geoOk && N.gps, src = N.srcOk; Object.assign(N, m); if (N.geoOk && N.gps && !was && SH && Object.keys(WT).length) { if ($("#mod [data-gx]")) close(); track(); } if (N.geoOk && N.gps && !was && AGAIN && TOKEN && !CALL && (ST === "idle" || ST === "speak")) return retry(); if (N.srcOk && src === false && UPD && UPD.go) { UPD.go = false; return setting("update"); } if (ST === "idle" && TOKEN) { hello(); notes(); } return; }
    if (m.t === "pos") return push(m);
    if (m.t === "saved") { if (saved) saved(!!m.ok); return; }
    if (m.t === "batt") { BAT = m.level; BATSAY = !!(m.level && m.say); if (TOKEN && !CALL) { if (BATSAY && /^(idle|play)$/.test(ST)) low(); else notes(); } return; }
    if (m.t === "back") { if (W.x24MusBack && x24MusBack()) return; return unsheet(); }
    if (m.t === "geo") { if (geoWait) geoWait(m); return; }
    if (m.t === "nav") { modal("<h2>Máy chưa có ứng dụng bản đồ. Nhờ con cháu cài Google Maps giúp nhé.</h2><button data-x=1>Đóng</button>"); return; }
    if (m.t === "code") { if (codeOk) codeOk.res(m.r); return; }
    if (m.t === "vtake") { if (vtake) vtake(m.why || ""); return; }
    if (m.t === "vsave") { if (vsave) vsave(m.ok); return; }
    if (m.t === "updated") { modal("<h2>" + esc(m.text) + "</h2><button data-x=1>Đóng</button>"); return; }
    if (sub) sub(m);
  }
  function begin(k) { KEY = k; if (!KEY) return pair(); full("<h1>Đang mở Mai…</h1>", true);
    helloSrv().then(enter).catch(function () { full("<h1>Đang chờ mạng…</h1><p>Có mạng là Mai tự vào.</p>" + (port ? '<button data-set="wifi">Mở Wi-Fi</button>' : ""), true); setTimeout(function () { begin(KEY); }, 8000); }); }

  // ---------------------------------------------------------------- chạm
  D.addEventListener("click", function (ev) {
    var b = ev.target.closest("button"); if (!b) return; var d = b.dataset; LAST = Date.now();
    if (d.key) return codeOk && codeOk.key(d.key);
    if (d.code) return byCode();
    if (d.mine) return mine();
    if (d.x) { close(); if (ST !== "speak" && TOKEN) rest(); return; }
    if (d.set) return setting(d.set);
    if (d.way) { var sp = SPOTS[+d.way]; return sp && solo(function (l) { return path(sp, l); }); }
    if (d.nav) { var sn = SPOTS[+d.nav]; if (!sn) return;
      if (!inMap(sn)) return send({k: "nav", lat: sn.lat, lng: sn.lng, mode: sn.mode, url: sn.route || ""}); // ngoài vùng bản đồ Xanh24 (Hà Nội)
      return sheet(mapUrl(sn) + "&locate=1&go=1", "Đi tới " + sn.name); }
    if (d.ride) { var sr = SPOTS[+d.ride]; return sr && grab(sr); }
    if (d.gx) { close(); if (d.gx === "ask") { GX = true; return track(); } return d.gx === "no" ? undefined : setting(d.gx); }
    if (d.shx) return unsheet();
    if (d.pg) { close(); return d.pg === "/events/" || d.pg === "/phim" ? sheet(d.pg, b.textContent) : mineSheet(d.pg, b.textContent); }
    if (d.geo) return geoGo(d.geo);
    if (d.skip) { ls("x24_mai_skip_" + d.skip, String(Date.now())); return notes(); }
    if (d.over) { close(); return send({k: "open", what: "overlay"}); }
    if (d.later) { ls("x24_mai_later", String(Date.now())); return notes(); }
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
  $("#bN").onclick = function () { talk("", "Mở nhạc bolero xưa cho tôi nghe", true); };
  $("#bT").onclick = function () { talk("", "Đọc tin thời sự hôm nay cho tôi nghe", true); };
  $("#bX").onclick = function () { mineSheet("/dashboard/user#xu", "Túi Xu"); }; $("#bM").onclick = function () { sheet("/?mode=web", "Bản đồ"); }; $("#bK").onclick = moreMenu;
  $("#bC").onclick = function () { calls(); }; $("#bS").onclick = sos; $("#cog").onclick = gate;

  // ---------------------------------------------------------------- đồng hồ, ban đêm, giữ trang luôn mới
  function tick() {
    var d = new Date(), h = d.getHours(), n = h >= 22 || h < 5;
    $("#hh").textContent = h + ":" + String(d.getMinutes()).padStart(2, "0"); $("#dd").textContent = cap(d.toLocaleDateString("vi-VN", {weekday: "long", day: "numeric", month: "numeric"}));
    D.body.classList.toggle("night", n);
    if (ST === "play" && !(W.MaiMusic && MaiMusic.playing())) st("idle");
    if (SH) LAST = Date.now();
    if (ST === "idle" && Date.now() - LAST > 120000) { if (!$("#mod").innerHTML && (D.body.classList.contains("ans") || $("#say").dataset.h !== String(h))) { hello(); $("#say").dataset.h = h; } send({k: "dim", on: n}); }
  }
  setInterval(tick, 5000); tick();
  setInterval(function () { if (TOKEN && !D.hidden) care(); }, 60000);
  setInterval(renew, 6 * 3600e3);
  setInterval(function () { // bản mới của trang: chỉ tải lại lúc máy rảnh
    var mine = (D.querySelector('meta[name="x24-build"]') || {}).content; if (!mine || ST !== "idle" || SH || Date.now() - LAST < 300000 || $("#mod").innerHTML) return;
    fetch("/api/public/version/guest", {cache: "no-store"}).then(function (r) { return r.json(); }).then(function (j) { if (j.build && j.build !== mine && ST === "idle" && ls("x24_mai_fresh") !== j.build) { ls("x24_mai_fresh", j.build); location.reload(); } }).catch(function () {});
  }, 15 * 60000);

  D.addEventListener("visibilitychange", function () { // rời app giữa chừng: thôi nói, thôi nghe; báo khẩn đang đếm thì vẫn chạy
    var v = $("#av"); if (D.hidden) { v.pause(); if (ST === "listen" || ST === "speak" || ST === "think") halt(); } else { v.play().catch(function () {}); if (TOKEN) care(); ringing(); } });

  function lib(src) { return new Promise(function (ok) { var s = D.createElement("script"); s.src = src; s.onload = s.onerror = ok; D.body.appendChild(s); }); }
  lib("/js/mai-speak.js").then(function () { return lib("/js/mai-music.js"); }).then(function () { return lib("/js/x24-ride.js"); }).then(function () { return lib("/js/x24-call.js"); }).then(function () {
    if (port) return send({k: "init"});
    full("<h1>Xanh24 Go! Cho ông bà</h1><p>Trang này chạy trong app cài trên máy Android của ông bà. Trên trình duyệt, mời bạn trò chuyện với Mai ở trang chính.</p><button class=\"pri\" id=\"web\">Trò chuyện với Mai</button>", true); $("#web").onclick = function () { location.href = "/guest/"; };
  });
})();
