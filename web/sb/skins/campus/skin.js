"use strict";
// Kiosk trường học (campus) trên nền Xanh24 Go! SB. Máy chủ chèn tệp này vào trang /sb/kiosk/ khi hồ sơ có "skin": "campus".
// Trang chung (web/sb/kiosk.html) giữ phần khó: phiên, quảng cáo, mất mạng, bàn phím, giọng nói, khung chat. Ở đây chỉ thay
// các màn hình và chữ. SB_SKIN() chạy một lần, ngay trước khi trang tải dữ liệu, nên dùng được mọi hàm chung.
window.SB_SKIN = function () {
  // ---- chữ
  Object.assign(T.vi, {
    assistant: "Trợ lý Mai", assistantS: "Hỏi Mai bất cứ điều gì", callB: "Hỗ trợ", maiRole: "Trợ lý Xanh24 Go!", maiOn: "Sẵn sàng", maiHi: "Chào bạn, mình là Mai", maiS: "",
    hello: "Chào bạn, mình là Mai! Bạn muốn tìm chỗ ăn, xem có gì vui ở Hà Nội, hay cần Mai học cùng?", ask: "Nhập câu hỏi cho Mai…", sugT: "Bạn có thể hỏi",
    welcomeVoice: "Chào bạn, mình là Mai. Hôm nay bạn cần gì nào?", scanMai: "Quét để Mai đi cùng bạn trên điện thoại", scanMaiS: "Giữ nguyên cuộc trò chuyện, không cần cài ứng dụng",
    eventsS: "Đang và sắp diễn ra", find: "Tìm phòng", directory: "Tìm phòng", fmNear: "Rạp gần trường", ciS: "Quét mã để check-in trên điện thoại của bạn", evCheck: "Sự kiện tại trường · Check-in", srcB: "Tại trường", events: "Sự kiện và phim",
    cHi: "Chào bạn, cần gì cứ hỏi Mai", cHiS: "Ăn gì, đi đâu, xem gì, học sao cho nhẹ. Mai trả lời ngay tại đây, rồi theo bạn về điện thoại.", cAsk: "Hỏi Mai điều bạn cần…",
    cNear: "Ăn gì quanh trường", cNearS: "Quán ăn, cà phê đi bộ được", cNearN: "{n} quán trong {m} phút đi bộ", cEv: "Sự kiện Hà Nội", cFm: "Phim hôm nay", cFmS: "Giờ chiếu ở rạp gần trường", cFmN: "{n} phim còn suất hôm nay",
    cLearn: "Học cùng Mai", cLearnS: "Tiếng Anh, CV, email, ôn thi", cExp: "Khám phá Hà Nội", cExpS: "Foodtour, bảo tàng, bản đồ", cJoin: "Xanh24 Go! cho bạn", cJoinS: "Tạo tài khoản để Mai nhớ bạn",
    cPhone: "Mang Mai về điện thoại", cPhoneS: "Mở camera, quét mã là trò chuyện được ngay. Không cần cài ứng dụng.", cSchool: "Giới thiệu trường", cHelp: "Cần người hỗ trợ",
    cLearnL: "Chọn việc bạn cần, quét mã, Mai bắt đầu ngay trên điện thoại của bạn.", cLearnN: "Mai không xem được điểm, lịch học hay học phí. Những việc đó bạn hỏi nhà trường.", cStart: "Lấy mã để bắt đầu", cAskNow: "Hỏi Mai ngay",
    cExpL: "Rảnh một buổi thì đi đâu? Hỏi Mai ở đây hoặc mở trên điện thoại.", cQrS: "Mở camera điện thoại và quét mã. Trang xanh24.com mở ra, Mai làm tiếp cùng bạn.", cQrM: "Mở camera điện thoại và quét mã để mở xanh24.com.",
    cFood: "Quán ăn", cCafe: "Cà phê, trà sữa", cFun: "Đi chơi", cHealth: "Y tế", cWalk: "phút đi bộ", cNearA: "Nhờ Mai chọn giúp", cNearE: "Chưa tải được danh sách quán. Bạn hỏi Mai hoặc thử lại sau ít phút nhé.", cNearSrc: "Khoảng cách ước tính từ trường. Dữ liệu bản đồ xanh24.com, © OpenStreetMap.",
    cJoinT: "Tạo tài khoản Xanh24 Go!", cJoinP: "Quét mã và đăng ký trên điện thoại của bạn. Bạn không cần nhập thông tin cá nhân trên màn hình này.",
    cB1: "Mai nhớ bạn", cB1S: "Trò chuyện cũ, món thích, việc đang làm dở đều còn đó.", cB2: "Lưu sự kiện", cB2S: "Lưu lại, thêm vào lịch, chỉ đường tới nơi.", cB3: "Mua sắm có người so giúp", cB3S: "Mai tìm hàng và so sánh theo túi tiền của bạn.", cB4: "Túi Xu", cB4S: "Nhận Xu thưởng khi dùng Xanh24 Go!.",
    cFindL: "Chạm vào phòng để xem cách đi.", cRoomN: "Thông tin phòng có thể thay đổi, bạn xem thêm biển chỉ dẫn ở từng tầng.", cIdleP: "Ăn gì, đi đâu, học sao cho nhẹ. Chạm vào màn hình hoặc quét mã để hỏi.", cIdleQ: "Quét để trò chuyện với Mai", cIdleN: "Đói chưa? Quán gần trường đây",
    cIdleL: "Bài vở nhiều? Mai học cùng", cNews: "Tin của trường", cNewsK: {"su-kien": "Sự kiện của trường", "sinh-vien": "Hoạt động sinh viên", "thong-bao": "Thông báo của trường", tin: "Tin của trường"}, cNewsScan: "Quét mã để đọc cả bài", cNewsSrc: "Đăng trên {s}", cNewsPub: "Đăng ngày", cNewsUp: "Sắp diễn ra", cNewsNow: "Đang diễn ra", cNewsE: "Chưa có tin mới.", cNewsTo: "đến", cAdQr: "Quét để quảng cáo trên màn hình", cArtLoad: "Đang mở bài viết…", cArtE: "Chưa tải được cả bài. Bạn quét mã bên dưới để đọc trên điện thoại nhé.", cArtJ: "Đừng bỏ lỡ tin mới của trường", cArtJS: "Mở camera quét mã, đăng ký hoặc đăng nhập xanh24.com. Tin và sự kiện mới của trường có ngay trên điện thoại của bạn.", cArtP: "Đọc bài này trên điện thoại", cArtM: "Xem tin khác",
    cSup: "Bạn cần gặp người hỗ trợ?", cSupS: "Bạn tới quầy hoặc gọi số dưới đây.", cCont: "Liên hệ"
  });
  Object.assign(T.en, {
    assistant: "Ask Mai", assistantS: "Ask Mai anything", callB: "Help", maiRole: "Xanh24 Go! assistant", maiOn: "Ready", maiHi: "Hi, I'm Mai", maiS: "",
    hello: "Hi, I'm Mai! Looking for food, things to do in Hanoi, or a study buddy?", sugT: "You can ask", welcomeVoice: "Hi, I'm Mai. What do you need today?",
    scanMai: "Scan to take Mai with you", scanMaiS: "Your chat continues on your phone, no app needed", eventsS: "Now and coming up", find: "Find a room", directory: "Find a room", fmNear: "Cinemas near campus",
    ciS: "Scan to check in on your phone", evCheck: "Event on campus · Check in", srcB: "On campus", events: "Events and films", cHi: "Hi! Whatever you need, ask Mai", cHiS: "Food, fun, films, study help. Mai answers here, then comes along on your phone.", cAsk: "Ask Mai what you need…",
    cNear: "Food near campus", cNearS: "Places you can walk to", cNearN: "{n} places within {m} min walk", cEv: "Events in Hanoi", cFm: "Films today", cFmS: "Showtimes near campus", cFmN: "Still showing today: {n}",
    cLearn: "Study with Mai", cLearnS: "English, CVs, emails, revision", cExp: "Explore Hanoi", cExpS: "Food tours, museums, map", cJoin: "Xanh24 Go! for you", cJoinS: "Sign up so Mai remembers you",
    cPhone: "Take Mai with you", cPhoneS: "Open your camera and scan to start chatting. No app needed.", cSchool: "About the university", cHelp: "Talk to someone",
    cLearnL: "Pick a task, scan the code, and Mai starts on your phone.", cLearnN: "Mai cannot see grades, timetables or tuition. Please ask the university.", cStart: "Get the code", cAskNow: "Ask Mai now",
    cExpL: "Got a free afternoon? Ask Mai here or open it on your phone.", cQrS: "Scan with your phone camera. xanh24.com opens and Mai carries on with you.", cQrM: "Scan with your phone camera to open xanh24.com.",
    cFood: "Food", cCafe: "Coffee and tea", cFun: "Things to do", cHealth: "Health", cWalk: "min walk", cNearA: "Let Mai choose", cNearE: "The list could not be loaded. Ask Mai or try again shortly.", cNearSrc: "Distances estimated from campus. Map data xanh24.com, © OpenStreetMap.",
    cJoinT: "Create a Xanh24 Go! account", cJoinP: "Scan and sign up on your own phone. No personal details needed on this screen.",
    cB1: "Mai remembers you", cB1S: "Past chats, tastes and unfinished tasks stay with you.", cB2: "Save events", cB2S: "Save, add to calendar, get directions.", cB3: "Shopping, compared", cB3S: "Mai finds and compares items within your budget.", cB4: "Xu wallet", cB4S: "Earn reward Xu as you use Xanh24 Go!.",
    cFindL: "Tap a room for directions.", cRoomN: "Rooms may change; please also check the signs on each floor.", cIdleP: "Food, fun, study help. Touch the screen or scan to ask.", cIdleQ: "Scan to chat with Mai", cIdleN: "Hungry? These are close by",
    cIdleL: "Busy term? Study with Mai", cNews: "University news", cNewsK: {"su-kien": "University event", "sinh-vien": "Student life", "thong-bao": "University notice", tin: "University news"}, cNewsScan: "Scan to read the full story", cNewsSrc: "Published on {s}", cNewsPub: "Posted", cNewsUp: "Coming up", cNewsNow: "On now", cNewsE: "No news yet.", cNewsTo: "to", cAdQr: "Scan to advertise on this screen", cArtLoad: "Opening the story…", cArtE: "The full story could not be loaded. Scan the code below to read it on your phone.", cArtJ: "Never miss university news", cArtJS: "Scan with your camera and sign up or log in at xanh24.com. New stories and events are then on your phone.", cArtP: "Read this story on your phone", cArtM: "More news",
    cSup: "Need to talk to someone?", cSupS: "Visit the desk or call:", cCont: "Contact"
  });
  // ---- icon và màu
  Object.assign(ICP, {
    food: "M7 3v7a2.5 2.5 0 01-5 0V3M4.5 3v18M20 21V3c-3 1-4.5 4-4.5 8v3H20", cafe: "M4 9h13v5a5 5 0 01-5 5H9a5 5 0 01-5-5V9zM17 10h2a2.5 2.5 0 010 5h-2M8 3v3M12 3v3", film: "M3 5h18v14H3zM8 5v14M16 5v14M3 9.5h5M3 14.5h5M16 9.5h5M16 14.5h5",
    learn: "M3 8l9-4 9 4-9 4-9-4zM7 10v5c0 1.5 2.5 3 5 3s5-1.5 5-3v-5M21 8v6", compass: "M12 3a9 9 0 100 18 9 9 0 000-18zM15.5 8.5l-2 5-5 2 2-5 5-2z", news: "M4 5h13v14H6a2 2 0 01-2-2V5zM17 9h3v8a2 2 0 01-2 2h-1M7.5 8.5h6v4h-6zM7.5 15.5h6", gift: "M4 11h16v10H4zM3 7h18v4H3zM12 7v14M12 7c-1.5-4-6-4-6-1.5S9 7 12 7zM12 7c1.5-4 6-4 6-1.5S15 7 12 7z",
    talk: "M20 11a7 7 0 01-10 6.3L5 19l1.3-4A7 7 0 1120 11zM9.5 9.5h7M9.5 12.5h4", doc: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6", mail: "M3 6h18v12H3zM3 7l9 6 9-6", lines: "M4 6h16M4 11h16M4 16h9", slides: "M3 4h18v11H3zM12 15v3M8 21l4-3 4 3M8 11V9M12 11V7M16 11V8",
    map: "M9 4L3 6.5v13.5L9 17.5l6 2.5 6-2.5V4l-6 2.5L9 4zM9 4v13.5M15 6.5V20", bag: "M5 8h14l1 13H4L5 8zM9 8V6a3 3 0 016 0v2", heart: "M12 20s-8-5-8-11a4.5 4.5 0 018-2.5A4.5 4.5 0 0120 9c0 6-8 11-8 11z", school: "M3 21h18M5 21V10l7-5 7 5v11M10 21v-5h4v5M12 10.5h.01"
  });
  Object.assign(SVC, {
    near: ["#C8501A", "#FFEBE0"], events: ["#6D3FE0", "#EFE9FE"], films: ["#B8326F", "#FDE7F1"], learn: ["#0B7F78", "#DDF5F2"], explore: ["#2563C9", "#E4EEFE"], join: ["#8A6100", "#FDF1D3"], find: ["#0D4A5E", "#E1EFF3"], news: ["#0D4A5E", "#E1EFF3"], school: ["#0D4A5E", "#E1EFF3"]
  });
  Object.assign(CATC, {study: ["#2563C9", "#E4EEFE"], office: ["#0B7F78", "#DDF5F2"], student: ["#C8501A", "#FFEBE0"], services: ["#5B6B7C", "#EEF2F6"]});
  const bubI = (icon, svc) => { const c = SVC[svc] || ["#5B6B7C", "#EEF2F6"]; return `<span class="bub" style="color:${c[0]};background:${c[1]}">${ic(icon)}</span>`; };
  const C = () => (D && D.campus) || {}, L = (o, k) => (LANG === "en" && o[(k ? k + "_" : "") + "en"]) || o[(k ? k + "_" : "") + "vi"] || "";
  const link = k => { const x = (C().links || {})[k] || {}; return (LANG === "en" && x.qr_en) || x.qr; };
  const fill = (s, o) => s.replace(/\{(\w)\}/g, (_, k) => o[k]);
  const head = (icon, svc, title) => subHead("home", title).replace(/<span class="bub"[\s\S]*?<\/span>/, () => bubI(icon, svc));

  // ---- địa điểm quanh trường: máy chủ trả danh sách thật, lưu trên máy để xem được khi mất mạng
  const NKEY = "x24sb.near." + SLUG;
  let NEAR = [], nKind = "food", nTimer = null;
  try { NEAR = JSON.parse(localStorage.getItem(NKEY) || "[]"); } catch (e) {}
  function nearLoad() {
    clearTimeout(nTimer);
    fetch("/api/public/sb/" + SLUG + "/nearby").then(r => r.ok ? r.json() : Promise.reject(r.status)).then(j => {
      const had = NEAR.length; NEAR = j.items || [];
      try { localStorage.setItem(NKEY, JSON.stringify(NEAR)); } catch (e) {}
      if (!had && D) { if (!inSession) buildIdle(); else if (VIEW[0] === "near") render(); }
      nTimer = setTimeout(nearLoad, 3600e3);
    }).catch(() => { nTimer = setTimeout(nearLoad, 120e3); });
  }
  if (!MOBILE) nearLoad();
  const eats = () => NEAR.filter(p => p.kind === "food" || p.kind === "cafe");
  function nearText() {
    const e = eats(); if (!e.length) return t("cNearS");
    const m = [10, 15, 20, 30].find(x => e.filter(p => p.walk_min <= x).length >= 5) || 0, n = e.filter(p => p.walk_min <= m).length;
    return m ? fill(t("cNearN"), {n, m}) : t("cNearS");
  }

  const phone = () => `<div class="cphone">${qrSvg(link("mai"), vmin(17))}<div><b>${esc(t("cPhone"))}</b><p>${esc(t("cPhoneS"))}</p></div></div>`;

  // ---- trang chính
  home = function () {
    const f = D.features, m = D.mai || {}, ev = (D.events || [])[0], fm = filmsLive().length, nt = (D.notices || [])[0];
    const tile = (v, icon, svc, title, sub) => `<button class="ctile" data-go="${v}" style="--c:${SVC[svc][0]};--cb:${SVC[svc][1]}"><span class="ei">${ic(icon)}</span><span class="et"><b>${esc(title)}</b><span class="tx">${esc(sub)}</span></span></button>`;
    const evS = ev ? `${dd(ev.starts_at).d}/${dd(ev.starts_at).m} · ${ev.title}` : t("eventsS");
    const vid = m.video_loop || m.video_intro;
    return `<div class="chome">${nt ? `<button class="cnote" data-go="notices">${ic("bell")}<span>${esc(nt.title)}</span></button>` : ""}
      ${f.assistant ? `<section class="cmai"><div class="up"><div class="hi"><small>${esc(bName())}</small><h1>${esc(t("cHi"))}</h1><p>${esc(t("cHiS"))}</p></div>
        <button class="face" data-go="assistant" aria-label="${esc(t("assistant"))}"><span class="ov">${vid ? `<video id="maiH" muted loop playsinline preload="auto"${m.poster ? ` poster="${esc(m.poster)}"` : ""}></video>` : ""}</span></button></div>
        <button class="cask" data-go="assistant"><span>${esc(t("cAsk"))}</span><i>${ic("send")}${esc(t("send"))}</i></button>
        <div class="cpr">${(C().prompts || []).map(p => `<button data-cask="${esc(L(p))}">${esc(L(p))}</button>`).join("")}</div></section>` : ""}
      <div class="ctiles">${tile("near", "food", "near", t("cNear"), nearText())}${f.events ? tile("events", "events", "events", t("cEv"), evS) + tile("films", "film", "films", t("cFm"), fm ? fill(t("cFmN"), {n: fm}) : t("cFmS")) : ""}
        ${tile("learn", "learn", "learn", t("cLearn"), t("cLearnS"))}${tile("explore", "compass", "explore", t("cExp"), t("cExpS"))}${tile("join", "gift", "join", t("cJoin"), t("cJoinS"))}</div>
      ${phone()}
      <div class="cmore">${newsL().length ? `<button class="pill" data-go="news">${ic("news")}${esc(t("cNews"))}</button>` : ""}${f.wayfinding ? `<button class="pill" data-go="find">${ic("find")}${esc(t("find"))}</button>` : ""}<button class="pill" data-go="about">${ic("school")}${esc(t("cSchool"))}</button><button class="pill" data-call="1">${ic("phone")}${esc(t("cHelp"))}</button></div></div>`;
  };

  // ---- tin và sự kiện trường đã đăng trên trang web của trường (server/campus_news.py)
  const DAY = 86400, newsL = () => (C().news || []).filter(n => !n.event_at || (n.event_end || n.event_at) + DAY > Date.now() / 1000);
  const dm = ts => `${dd(ts).d}/${dd(ts).m}`;
  function newsWhen(n) { // ngày diễn ra (sự kiện sắp tới) hoặc ngày đăng
    if (n.event_at) return dm(n.event_at) + (n.event_end && vnDay(n.event_end) > vnDay(n.event_at) ? ` ${t("cNewsTo")} ${dm(n.event_end)}` : n.event_hm ? ` · ${dd(n.event_at).hm}` : "");
    return n.date ? t("cNewsPub") + " " + dm(n.date) : "";
  }
  const newsSoon = n => !n.event_at ? "" : t(vnDay(n.event_at) <= vnDay(Date.now() / 1000) ? "cNewsNow" : "cNewsUp");
  const newsK = n => (t("cNewsK") || {})[n.kind] || t("cNews");
  function newsHtml(n) {
    const w = newsWhen(n), so = newsSoon(n);
    return `<div class="cnews"><div class="ph${n.image ? "" : " none"}">${n.image ? `<div class="bl" style="background-image:url('${esc(n.image)}')"></div><img src="${esc(n.image)}" alt="">` : ic("school")}</div>
      <div class="bx"><div class="k">${ic("news")}<span>${esc(newsK(n))}</span>${so ? `<i>${esc(so)}</i>` : ""}</div><h2>${esc(n.title)}</h2>
        ${n.summary ? `<p>${esc(n.summary)}</p>` : ""}${w || n.place ? `<div class="w">${w ? `<b>${esc(w)}</b>` : ""}${n.place ? `<span>${ic("pin")}${esc(n.place)}</span>` : ""}</div>` : ""}
        ${n.qr ? `<div class="sc">${qrSvg(n.qr, vmin(15))}<div>${esc(t("cNewsScan"))}<span>${esc(fill1(t("cNewsSrc"), n.source))}</span></div></div>` : ""}</div></div>`;
  }
  const fill1 = (s, v) => s.replace("{s}", v || "");
  const news = () => head("news", "news", t("cNews")) + `<div class="cnl">${newsL().map(n => `<button class="nrow" data-nw="${esc(n.id)}"><span class="th"${n.image ? ` style="background-image:url('${esc(n.image)}')"` : ""}>${n.image ? "" : ic("school")}</span><span class="t"><span class="kk">${esc(newsSoon(n) || newsK(n))}${newsWhen(n) ? " · " + esc(newsWhen(n)) : ""}</span><b>${esc(n.title)}</b>${n.summary ? `<span class="mu" style="display:block">${esc(n.summary)}</span>` : ""}</span>${ic("chev")}</button>`).join("") || `<div class="empty">${esc(t("cNewsE"))}</div>`}</div>`;

  // Trang đọc một tin: ảnh, toàn bài, chân bài mời quét mã đăng ký hoặc đăng nhập xanh24.com
  const ART = {};
  function article(id) {
    const n = newsL().find(x => String(x.id) === String(id)); if (!n) return news();
    const a = ART[id];
    if (!a) {
      ART[id] = {wait: true};
      fetch("/api/public/sb/" + SLUG + "/news/" + encodeURIComponent(id)).then(r => r.ok ? r.json() : Promise.reject(r.status)).then(j => { ART[id] = {body: j.body || [], title: j.full_title}; })
        .catch(() => { ART[id] = {err: true}; setTimeout(() => { if ((ART[id] || {}).err) delete ART[id]; }, 20000); })
        .then(() => { if (VIEW[0] === "article" && String(VIEW[1]) === String(id)) { const m = $("#main"), y = m.scrollTop; render(); m.scrollTop = y; } });
    }
    const s = ART[id], w = newsWhen(n), tag = {p: "p", h: "h3", li: "li", cap: "small"};
    const body = (s.body || []).map(b => b.k === "img" ? `<img src="${esc(b.url)}" alt="">` : tag[b.k] ? `<${tag[b.k]}>${esc(b.t)}</${tag[b.k]}>` : "").join("").replace(/(?:<li>.*?<\/li>)+/g, x => `<ul>${x}</ul>`);
    const first = ((s.body || []).find(b => b.k === "p") || {}).t || "", dup = !!n.summary && first.startsWith(n.summary.replace(/…$/, "").trim()); // tóm tắt lấy từ đoạn đầu thì không in hai lần
    return `<div class="cart">` + subHead("news", t("cNews"), "news").replace(/<span class="bub"[\s\S]*?<\/span>/, () => bubI("news", "news"))
      + `<article>${n.image ? `<img class="hero" src="${esc(n.image)}" alt="">` : ""}<div class="kk">${esc(newsSoon(n) || newsK(n))}${w ? " · " + esc(w) : ""}${n.place ? " · " + esc(n.place) : ""}</div><h1>${esc(/…$/.test(n.title) && s.title || n.title)}</h1>
        ${n.summary && !dup ? `<p class="lead">${esc(n.summary)}</p>` : ""}${body || `<p class="st">${esc(t(s.wait ? "cArtLoad" : "cArtE"))}</p>`}<p class="src">${esc(fill1(t("cNewsSrc"), n.source))}</p></article>
      <div class="cinv">${qrSvg(link("theo-doi"), vmin(24))}<div><h2>${esc(t("cArtJ"))}</h2><p>${esc(t("cArtJS"))}</p></div></div>
      <div class="cinv s">${qrSvg(n.qr, vmin(13))}<div><b>${esc(t("cArtP"))}</b><p>${esc(fill1(t("cNewsSrc"), n.source))}</p></div><button class="btn" data-go="news">${esc(t("cArtM"))}</button></div></div>`;
  }
  window.SB_STAY = v => v[0] === "article" ? 150 : 0; // đọc bài lâu hơn các trang khác: 150 giây không chạm mới hỏi "bạn còn đó không"

  // ---- các trang con riêng của trường
  const note = (icon, txt) => `<div class="note c" style="margin-top:calc(var(--u)*2.4)">${ic(icon)}<span>${esc(txt)}</span></div>`;
  function near() {
    const kinds = [["food", "cFood", "food"], ["cafe", "cCafe", "cafe"], ["fun", "cFun", "compass"], ["health", "cHealth", "heart"]].filter(k => NEAR.some(p => p.kind === k[0]));
    if (kinds.length && !kinds.some(k => k[0] === nKind)) nKind = kinds[0][0];
    const list = NEAR.filter(p => p.kind === nKind); list.forEach(p => { OUTP[p.id] = p; });
    const icon = (kinds.find(k => k[0] === nKind) || [])[2] || "pin";
    return head("food", "near", t("cNear")) + (kinds.length ? `<div class="chips" style="margin-bottom:calc(var(--u)*1.4)">${kinds.map(k => `<button class="chip${k[0] === nKind ? " on" : ""}" data-nk="${k[0]}">${ic(k[2])}${esc(t(k[1]))}</button>`).join("")}</div>` : "")
      + (list.length ? `<div class="cnl">` + list.map(p => `<button class="nrow" data-outp="${esc(p.id)}">${bubI(icon, "near")}<span class="t"><b>${esc(p.name)}</b><span class="mu" style="display:block">${esc([p.address, p.hours].filter(Boolean).join(" · ") || p.tag || "")}</span></span><span class="wk"><b>${p.walk_min}</b>${esc(t("cWalk"))}</span></button>`).join("") + `</div>`
        : `<div class="empty">${esc(t("cNearE"))}</div>`)
      + `<div class="btns" style="position:sticky;bottom:0"><button class="btn p" data-cq="an-gi" data-cqt="${esc(t("cNearA"))}">${ic("assistant")}${esc(t("cNearA"))}</button></div><p class="mu" style="font-size:calc(var(--u)*1.6);text-align:center">${esc(t("cNearSrc"))}</p>`;
  }
  const card = (x, svc) => `<button class="cc" ${x.key ? `data-cq="${esc(x.key)}" data-cqt="${esc(L(x))}"` : `data-cask="${esc(L(x, "ask"))}"`}>${bubI(x.icon, svc)}<b>${esc(L(x))}</b><span class="tx">${esc(L(x, "s"))}</span><span class="do">${ic(x.key ? "qr" : "assistant")}${esc(t(x.key ? "cStart" : "cAskNow"))}</span></button>`;
  const learn = () => `<div class="cpage">` + head("learn", "learn", t("cLearn")) + `<p class="clead">${esc(t("cLearnL"))}</p><div class="cgrid fill">${(C().learn || []).map(x => card(x, "learn")).join("")}</div>` + note("info", t("cLearnN")) + `</div>`;
  const explore = () => `<div class="cpage">` + head("compass", "explore", t("cExp")) + `<p class="clead">${esc(t("cExpL"))}</p><div class="cgrid fill${(C().explore || []).length === 4 ? " q4" : ""}">${(C().explore || []).map(x => card(x, "explore")).join("")}</div>${phone()}</div>`;
  function join() {
    const b = [["assistant", "cB1", "learn"], ["events", "cB2", "events"], ["bag", "cB3", "explore"]].concat(C().xu ? [["gift", "cB4", "join"]] : []);
    return head("gift", "join", t("cJoin")) + `<div class="c2"><div class="cjoin">${qrSvg(link("tai-khoan"), vmin(46))}<div><div class="h1">${esc(t("cJoinT"))}</div><p>${esc(t("cJoinP"))}</p></div></div>
      <div class="card">${b.map(x => `<div class="cben">${bubI(x[0], x[2])}<div><b>${esc(t(x[1]))}</b><span class="mu">${esc(t(x[1] + "S"))}</span></div></div>`).join("")}</div></div>`;
  }
  const films = () => { const l = filmsLive(); return head("film", "films", t("cFm")) + (l.length ? l.map(fmRow).join("") : `<div class="empty">${esc(t("noFilms"))}</div>`); };
  T.vi.noFilms = "Hôm nay đã hết suất chiếu. Bạn hỏi Mai để xem lịch ngày mai nhé."; T.en.noFilms = "No more showings today.";
  events = () => head("events", "events", t("cEv")) + ((D.events || []).map(evRow).join("") || `<div class="empty">${esc(t("noEvents"))}</div>`);
  about = function () {
    const b = D.building;
    return head("school", "school", bName()) + `<div class="c2"><div><div class="card" style="font-size:calc(var(--u)*2.3);line-height:1.5;margin-bottom:calc(var(--u)*2)">${esc(b.intro || "")}</div>
      <div class="card">${(b.facts || []).map(f => `<div class="kv"><span class="mu" style="flex:none;width:7em">${esc(f.label)}</span><b>${esc(f.value)}</b></div>`).join("")}<div class="kv"><span class="mu" style="flex:none;width:7em">${esc(t("address"))}</span><b>${esc(b.address || "")}</b></div></div></div>
      <div><div class="card cct"><div class="h2">${esc(t("cCont"))}</div>${(C().contacts || []).map(x => `<div class="kv"><span class="mu" style="flex:none;width:7em">${esc(L(x))}</span><b>${esc(x.value)}</b></div>`).join("")}</div>
      <div class="csites">${(C().sites || []).map(s => `<div class="card">${qrSvg(s.qr, vmin(14))}<span>${esc(L(s))}</span></div>`).join("")}</div></div></div>
      <div class="mu" style="font-size:calc(var(--u)*1.6);text-align:center;margin-top:calc(var(--u)*3)">Xanh24 Go!${APPVER ? " · app " + esc(APPVER) : ""}</div>`;
  };
  // Tìm phòng: danh sách theo tầng + các bước đi. Không vẽ mặt bằng vì trường chưa gửi bản vẽ.
  find = directory = function (arg) {
    if (arg && arg.unit) { const u = units().find(x => x.name === arg.unit); if (u) FS = {fl: u.floors[u.floors.length - 1], unit: u.name, route: true, q: ""}; VIEW[1] = null; }
    const fl = floorsDesc();
    return head("find", "find", t("find")) + `<p class="clead">${esc(t("cFindL"))}</p><div class="${FS.unit ? "c2 cfd" : ""}"><div>` + fl.map(f => `<div class="cfl"><div class="fln"><small>${esc(t("floor"))}</small>${esc(f.id)}</div><div class="rooms">${(f.units || []).map(u => `<button class="ul${u.name === FS.unit ? " on" : ""}" data-pick="${esc(u.name)}" data-fl2="${esc(f.id)}"><i style="background:${catC(u.cat)[0]}"></i><span>${esc(u.name)}</span>${ic("chev")}</button>`).join("")}</div></div>`).join("") + `</div>`
      + (FS.unit ? `<div class="rt"><div class="card"><div class="h2">${esc(FS.unit)}</div><ol class="steps">${routeSteps().map(s => `<li><div>${s}</div></li>`).join("")}</ol></div><div id="rq" style="margin-top:calc(var(--u)*1.6)"></div></div>` : "")
      + `</div><p class="mu" style="font-size:calc(var(--u)*1.7);text-align:center">${esc(t("cRoomN"))}</p>`;
  };
  pickUnit = function (name, fl) { FS = {fl: fl || "", unit: name, route: true, q: ""}; render(); const r = $("#rq"); if (r && !document.body.classList.contains("land")) r.scrollIntoView({block: "end"}); };
  routeSteps = function () {
    const vi = LANG === "vi", here = (D.screen || {}).place || "Sảnh tầng 1", base = String((D.screen || {}).floor || "1"), s = [`${t("you")}: <b>${esc(here)}</b>`];
    if (FS.fl === base) s.push(vi ? `<b>${esc(FS.unit)}</b> ở ngay tầng này, bạn đi theo biển chỉ dẫn trong sảnh.` : `<b>${esc(FS.unit)}</b> is on this floor; follow the lobby signs.`);
    else { s.push(vi ? `Đi thang máy ở sảnh lên <b>tầng ${esc(FS.fl)}</b>.` : `Take the lobby lift to <b>floor ${esc(FS.fl)}</b>.`); s.push(vi ? `Ra khỏi thang, tìm biển <b>${esc(FS.unit)}</b>.` : `Leave the lift and look for <b>${esc(FS.unit)}</b>.`); }
    return s;
  };
  callDesk = function () {
    const r = D.building.reception || {};
    $("#modalB").className = "box";
    $("#modalB").innerHTML = `<div class="cbig"><div class="h1">${esc(t("cSup"))}</div><p>${esc(t("cSupS"))}</p><div style="font-size:calc(var(--u)*2.6);line-height:1.6"><b>${esc(r.name || "")}</b>${r.place ? `<br>${esc(r.place)}` : ""}${r.phone ? `<br><b style="font-size:calc(var(--u)*4)">${esc(r.phone)}</b>` : ""}</div>
      <button class="btn p" data-close="1" style="min-width:50%;margin-top:calc(var(--u)*2.4)">${esc(t("close"))}</button></div>`;
    $("#modal").classList.add("on");
  };
  // Check-in sự kiện của trường: chỉ quét mã trên điện thoại, không nhập họ tên, số điện thoại ở màn hình công cộng
  const checkin0 = checkin;
  checkin = function (id) { checkin0(id); const f = $("#ciF"); if (f) f.outerHTML = `<button class="btn p" data-close="1" style="min-width:50%">${esc(t("close"))}</button>`; };
  // Trang Mai: bọc lại để màn ngang xếp Mai bên trái, trò chuyện bên phải (màn dọc giữ nguyên)
  const asst0 = assistant;
  assistant = function () { const h = asst0(), i = h.indexOf('<div class="chat" id="chat">'); const k = h.indexOf('<div class="maihead">'); return i < 0 || k < 0 ? h : h.slice(0, k) + `<div class="cmp">${h.slice(k, i)}<div class="cmr">${h.slice(i)}</div></div>`; };
  window.SB_VIEWS = {near, learn, explore, join, films, news, article: id => article(id)};

  // ---- cửa sổ mã QR + chạm
  function bigQr(key, title) {
    const x = link(key); if (!x) return;
    $("#modalB").className = "box";
    $("#modalB").innerHTML = `<button class="x" data-close="1" aria-label="${esc(t("close"))}">${ic("close")}</button><div class="cbig"><div class="h1">${esc(title)}</div><p>${esc(t(key === "ban-do" ? "cQrM" : "cQrS"))}</p>${qrSvg(x, vmin(44))}<div><button class="btn" data-close="1" style="min-width:50%;margin-top:calc(var(--u)*2.4)">${esc(t("close"))}</button></div></div>`;
    $("#modal").classList.add("on");
  }
  document.addEventListener("click", e => {
    const g = e.target.closest("[data-cq],[data-nk],[data-cask],[data-nw]"); if (!g || $("#emg").classList.contains("on")) return;
    if (g.dataset.nk) { nKind = g.dataset.nk; render(); $("#main").scrollTop = 0; }
    else if (g.dataset.nw) go("article", g.dataset.nw);
    else if (g.dataset.cq) bigQr(g.dataset.cq, g.dataset.cqt || "");
    else { go("assistant"); askBot(g.dataset.cask); }
  });

  // ---- màn chờ: tin của trường xen với Mai, quán gần trường, học cùng Mai, sự kiện và phim ở Hà Nội
  houseSlides = function () {
    const c = C(), q = (k, a, b) => link(k) ? `<div class="sc">${qrSvg(link(k), vmin(22))}<div>${esc(a)}<span>${esc(b)}</span></div></div>` : "";
    const S = (html, k) => ({house: true, dur: 10, html: `<div class="cidle ${k || ""}">${html}</div>`});
    const own = [S(`${(D.mai || {}).poster ? `<div class="pic" style="background-image:url('${esc(D.mai.poster)}')"></div>` : MAI}<h2>${esc(t("maiHi"))}</h2><p class="p">${esc(t("cIdleP"))}</p>${q("mai", t("cIdleQ"), "xanh24.com")}`, "pc")];
    const e = eats().slice(0, 5);
    if (e.length >= 3) own.push(S(`<h2>${esc(t("cIdleN"))}</h2><ul>${e.map(p => `<li>${ic(p.kind)}<span class="n">${esc(p.name)}<small>${esc(p.address || p.tag || "")}</small></span><em>${p.walk_min} ${esc(t("cWalk"))}</em></li>`).join("")}</ul>${q("an-gi", t("cNearA"), "xanh24.com")}`, "ls"));
    if ((c.learn || []).length) own.push(S(`<h2>${esc(t("cIdleL"))}</h2><ul>${c.learn.slice(0, 5).map(x => `<li>${ic(x.icon)}<span class="n">${esc(L(x))}<small>${esc(L(x, "s"))}</small></span></li>`).join("")}</ul>${q("mai", t("cIdleQ"), "xanh24.com")}`, "ls"));
    const feed = feedSlides().slice(0, 9).map(x => ({house: true, dur: 12, html: x.ev ? evHtml(x.ev) : fmHtml(x.fm)})), out = [];
    (D.notices || []).slice(0, 2).forEach(n => out.push(S(`${ic("bell")}<h2>${esc(n.title)}</h2>${n.body ? `<p class="p">${esc(n.body)}</p>` : ""}`)));
    const rest = [], nw = newsL().map(n => ({house: true, dur: 12, html: newsHtml(n)}));
    for (let k = 0; k < Math.max(own.length, feed.length); k++) { rest.push(own[k % own.length]); if (feed[k]) rest.push(feed[k]); }
    // tin của trường xen giữa các slide khác, cứ một tin một slide; ít tin thì tin quay lại sớm hơn chứ không dồn liền nhau
    if (!nw.length) return out.concat(rest);
    rest.forEach((x, k) => out.push(nw[k % nw.length], x));
    for (let k = rest.length; k < nw.length; k++) out.push(nw[k]);
    return out;
  };
  const idle0 = buildIdle;
  window.SB_FEED_ADS = false; // sự kiện và phim đã nằm trong houseSlides
  buildIdle = function () {
    idle0();
    // xen kẽ quảng cáo với tin và tiện ích thay vì dồn quảng cáo một chỗ
    if (PAID.length) { const a = SL.filter(x => x.slot === "ad"), b = SL.filter(x => x.slot !== "ad"), promo = SL.promo; SL = []; while (a.length || b.length) { if (a.length) SL.push(a.shift()); if (b.length) SL.push(b.shift()); } SL.promo = promo; }
    if (D.partner_qr) $("#iQr").innerHTML = qrSvg(D.partner_qr, vmin(9)) + `<span>${esc(t("cAdQr"))}</span>`;
    else if (link("mai")) $("#iQr").innerHTML = qrSvg(link("mai"), vmin(9)) + `<span>${esc(t("cPhone"))}</span>`;
  };
};
