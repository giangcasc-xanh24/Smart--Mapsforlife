/* Mục "Người thân & bạn bè" trên trang Mai (/guest): Mai chăm sóc người thân, kết bạn bằng QR, trò chuyện riêng hoặc có Mai.
   Máy chủ: server/mai_care.py (chỉ chạy khi XANH24_CARE=1; chưa bật thì trang như cũ).
   Dùng chung $, esc, api, login, USER, TOKEN, CHAT, TAB, render, qrSvg, fzSet của web/guest/index.html. */
(function () {
  "use strict";
  const P = new URLSearchParams(location.search);
  let CS = (P.get("cs") || "").slice(0, 60), KN = (P.get("kn") || "").slice(0, 60), MAY = (P.get("may") || "").slice(0, 60), WANT = P.get("tab") === "kn", WR = +P.get("room") || 0, LH = P.get("lh") === "1";
  let S = null, ROOM = null, timer = 0, ntimer = 0;
  const A = "/api/public/care", post = (p, b, m) => api(A + p, {method: m || "POST", body: b || {}});
  const css = `.kn{padding:10px 0 24px;display:flex;flex-direction:column;gap:12px}.kn h3{margin:0;font-size:1.08rem}.kn .hd{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.kn .card p{margin:6px 0 0;line-height:1.5}.kn .card p.st{color:var(--tx)}.kn .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.kn .btn,.knm .btn{min-height:44px;justify-content:center;cursor:pointer}
.kn .li{display:flex;align-items:center;gap:10px;width:100%;text-align:left;background:#fff;border:0;border-top:1px solid var(--li);padding:12px 2px;font:inherit;color:inherit}.kn button.li{cursor:pointer}.kn .li:first-of-type{border-top:0}
.kn .li b{display:block}.kn .li small{color:var(--mu);display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.kn .li>span:first-child{flex:1;min-width:0}.kn .bd{background:var(--or);color:#fff;border-radius:999px;font-size:.78rem;font-weight:700;padding:2px 9px}
.kn .tag{font-size:.78rem;font-weight:600;border-radius:999px;padding:3px 10px;background:#EAF6EE;color:#00692F}.kn .tag.w{background:#FFF1E8;color:#B23B00}
.knn{border:1px solid var(--li);border-left:5px solid var(--cy);background:#fff;border-radius:14px;padding:12px 14px;margin-top:10px}.knn.e{border-color:#B42318;background:#FFF5F4}.knn.s{border-left-color:var(--or)}.knn p{margin:0;white-space:pre-line;line-height:1.5}.knn .row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.knn .btn{min-height:44px;cursor:pointer}.knn a.red{background:#B42318}
.ntr{line-height:1.5}.ntr:not(:empty){margin:6px 0 4px;padding:12px 14px;border-radius:14px;background:#F0FAF4}.ntr p{margin:0}.ntr ol{margin:8px 0 0;padding-left:22px}.ntr li{margin:6px 0}.ntc{border:1px solid #BFE3CC;background:#F0FAF4;border-radius:16px;padding:14px}.ntc p{margin:4px 0 0;line-height:1.5}.ntc .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.ntc .btn{min-height:44px;justify-content:center;cursor:pointer}.ntl{display:flex;align-items:center;gap:8px;color:var(--mu);font-size:.92rem;line-height:1.45}.ntl span{flex:1}.ntl button{border:0;background:none;color:var(--cy);font:inherit;font-weight:600;min-height:44px;padding:0 8px;cursor:pointer}#ntS:empty,.ntc .err:empty{display:none}
.kno{align-self:stretch;margin:2px 0 6px}.kno .btn{white-space:normal;text-align:center;min-height:44px;cursor:pointer}
.knm textarea{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid var(--li);border-radius:10px;font:inherit;font-size:16px;min-height:74px}.knm h3{margin:0 30px 4px 0}.knm .sub{color:var(--mu);font-size:.9rem;margin:0 0 8px;line-height:1.5}.knm .q{max-width:230px;margin:10px auto}.knm .q svg{width:100%;height:auto;display:block;stroke:none}.knm .q svg *{stroke:none}
.knm ul{margin:8px 0;padding-left:20px;line-height:1.55}.knm .ck{display:flex;gap:10px;align-items:center;color:var(--tx);font-size:1rem;padding:9px 0;min-height:26px}.knm .ck input{width:22px;height:22px;flex:none}.knm .ivl{margin:4px 0 6px}.knm .li{display:flex;align-items:center;gap:10px;border-top:1px solid var(--li);padding:9px 0}.knm .li>span{flex:1;min-width:0}.knm .li b,.knm .li small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.knm .li small{color:var(--mu)}.knm .li .btn{flex:none}.knm .w100{width:100%;margin-top:8px}.knm .lnk{word-break:break-all;font-size:.84rem;background:#F6F8F4;border-radius:10px;padding:9px 11px}
.knm.big .box{font-size:1.12rem;max-width:520px}.knm.big .btn{font-size:1.12rem;min-height:54px}.knm .cc{border:1px solid var(--li);border-radius:12px;padding:4px 10px 10px;margin-top:8px}
.rm{display:flex;flex-direction:column;flex:1;min-height:0}.rm .rmt{display:flex;align-items:center;gap:8px;padding:8px 0}.rm .rmt b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.rm .rmt small{display:block;font-weight:400;color:var(--mu);overflow:hidden;text-overflow:ellipsis}.rm .rmt button{border:0;background:none;color:var(--cy);font:inherit;font-weight:600;min-height:44px;padding:0 8px;cursor:pointer}
.rm .cl2 .btn svg,.kn .btn svg,.kno .btn svg,.knm .btn svg{fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}.rm .cl2 .btn svg,.kn .btn svg,.kno .btn svg,.knm .btn svg{width:20px;height:20px;flex:none}.kno.cl{display:flex;flex-wrap:wrap;gap:8px}.rm .cl2,.knm .cl2{display:grid;grid-template-columns:1fr 1fr;gap:8px}.knm .cl2{margin-top:10px}.rm .cl2{padding:2px 0 8px}.rm .cl2 .btn{min-height:46px;justify-content:center;cursor:pointer;background:var(--cy)}
.rm .lg{flex:1;min-height:120px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;padding:8px 0}.rm .m{max-width:82%;background:#fff;border:1px solid var(--li);border-radius:16px;padding:9px 13px;align-self:flex-start;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.45}.rm .m.me{align-self:flex-end;background:#E4F4EA;border-color:#CDE9D7}.rm .m.bot{background:#F0FAF4;border-color:#BFE3CC}.rm .m small{display:block;font-weight:700;color:var(--cy);font-size:.8rem}.rm .pc{display:flex;flex-direction:column;align-items:flex-start;gap:4px;min-width:210px;white-space:normal}.rm .pc strong{font-size:1.4rem;color:#00692F}.rm .pc .btn{margin-top:6px;min-height:44px;width:100%;justify-content:center;cursor:pointer}.rm .pc .tag{font-size:.78rem;font-weight:600;border-radius:999px;padding:3px 10px;background:#EAF6EE;color:#00692F;margin-top:4px}.rm .pc .tag.w{background:#FFF1E8;color:#B23B00}.rm .wr{display:block;margin-top:6px;color:#B23B00;font-size:.86rem;font-weight:600}
.rm .cm{border:1px solid #BFE3CC;background:#F0FAF4;color:#00692F;border-radius:999px;padding:0 14px;font:inherit;font-weight:600;min-height:44px;white-space:nowrap;cursor:pointer}`;
  /* trang này đang bị che: khách sang ứng dụng khác, khoá máy, hoặc đã đóng cửa sổ Mai (khung vẫn chạy ngầm). Khi đó không đọc tin hộ khách, để tin còn là "chưa đọc" */
  const away = () => { if (document.hidden) return true; try { const f = window.frameElement; return !!f && !f.getClientRects().length; } catch (e) { return false; } };
  const seeing = () => ROOM && TAB === "kn" && !away() ? ROOM.id : 0;
  const stl = document.createElement("style"); stl.textContent = css; document.head.appendChild(stl);
  const on = () => !!(S && S.on), tel = p => String(p || "").replace(/[^\d+]/g, "");
  const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;
  const at = t => new Date(t * 1000).toLocaleString("vi-VN", {hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit"});
  function modal(html, big) {
    $("#mod").innerHTML = `<div class="modal knm${big ? " big" : ""}"><div class="box" role="dialog" aria-modal="true"><button class="x" id="knX" aria-label="Đóng">${IC.x}</button>${html}<div class="err" id="knE" role="alert"></div></div></div>`;
    $("#knX").onclick = close; return $("#mod .box");
  }
  const close = () => { $("#mod").innerHTML = ""; };
  const fail = e => { const b = $("#knE"); if (b) { b.textContent = e.message || "Có lỗi, thử lại nhé."; b.scrollIntoView({block: "nearest"}); } else toast(e.message); };
  function toast(t) { modal(`<p style="margin:8px 30px 12px 0;line-height:1.5">${esc(t)}</p><button class="btn w100" id="knK">Đã hiểu</button>`); $("#knK").onclick = close; }
  /* hỏi lại trong trang, không dùng hộp thoại của trình duyệt */
  function sure(t, yes, fn) { modal(`<p style="margin:8px 30px 12px 0;line-height:1.5">${esc(t)}</p><button class="btn w100" id="knK">${esc(yes)}</button><button class="btn sec w100" id="knN">Thôi</button>`); $("#knN").onclick = close; $("#knK").onclick = () => fn().then(() => { close(); return load(); }).catch(fail); }

  /* ---------- trạng thái + tin báo ---------- */
  function load() {
    return api(A + "/state").then(j => { S = j;
      if (j.token) { const old = TOKEN; TOKEN = j.token; X24Auth.renew(old, TOKEN); }
      strip(); if (TAB === "kn" && !ROOM) render(); else tabs(); return j; }).catch(() => S);
  }
  function strip() {  /* tin báo + "Hôm nay bác khoẻ không" phía trên ô chat; khách chưa đăng nhập giữ lời mời đăng ký cũ */
    const el = $("#ndg"); if (!el || !USER || !on() || !S.login) return;
    if ((S.caring || []).length || (S.cared || []).length) { const c = document.querySelector(`.chips [data-s="${MaiCare.chip}"]`); if (c) c.remove(); }
    if (ROOM && TAB === "kn") return;
    const rank = {emergency: 0, silent: 1, tired: 2, msg: 3}, ns = (S.notes || []).slice().sort((a, b) => (rank[a.kind] ?? 9) - (rank[b.kind] ?? 9)), n = ns[0];
    let h = "";
    if (n) { const c = (S.caring || []).find(c => n.text.includes(c.name)), nums = /emergency|silent|tired/.test(n.kind) && c ? [[`Gọi ${c.name}`, c.phone]].concat((c.contacts || []).map(x => [`Gọi ${x.name}`, x.phone])).filter(x => x[1]).slice(0, 3) : [];
      h += `<div class="knn ${n.kind === "emergency" ? "e" : n.kind === "silent" ? "s" : ""}" role="status"><p>${n.kind === "msg" && !/qua Mai:/.test(n.text) && n.from ? `<b>${esc(n.from)} nhắn:</b> ` : ""}${esc(n.text)}</p><div class="row">${nums.map(x => `<a class="btn${n.kind === "emergency" ? " red" : ""}" href="tel:${esc(tel(x[1]))}">${esc(x[0])}</a>`).join("")}<button class="btn sec" data-ns="${n.id}">Đã xem${ns.length > 1 ? ` (còn ${ns.length - 1} tin)` : ""}</button></div></div>`; }
    else if ((S.cared || []).some(c => c.share) && !S.feel) { const p = S.cared[0].pron;
      h += `<div class="knn"><p>Hôm nay ${esc(p)} thấy trong người thế nào ạ?</p><div class="row"><button class="btn" data-fl="ok">${esc(cap(p))} khoẻ</button><button class="btn sec" data-fl="tired">Hơi mệt</button></div></div>`; }
    el.innerHTML = h;
    el.onclick = ev => { const b = ev.target.closest("[data-ns],[data-fl]"); if (!b) return; b.disabled = true;
      (b.dataset.ns ? post("/seen", {ids: [+b.dataset.ns]}) : post("/ping", {feel: b.dataset.fl}).then(() => { if (b.dataset.fl === "tired") post("/flush"); })).then(load).catch(() => { b.disabled = false; }); };
  }

  /* ---------- thông báo trên máy này (js/x24-notify.js ở trang ngoài cùng) ---------- */
  const NT = () => { try { return window.top.X24Notify || null; } catch (e) { return null; } };
  const LATER = "x24_nt_later";
  function nt() {
    const el = $("#ntS"); if (!el) return; const n = NT(), room = el.dataset.room; if (!n || !USER) { el.innerHTML = ""; return; }
    const st = n.state(), wait = Date.now() - (+ls(LATER) || 0) < 7 * 864e5, small = (t, k, b) => `<div class="ntl"><span>${t}</span>${b ? `<button type="button" data-nt="${k}">${b}</button>` : ""}</div>`;
    const how = {ios: "Trên iPhone: bấm nút Chia sẻ, chọn “Thêm vào MH chính”, rồi mở Xanh24 Go! từ biểu tượng đó và bật thông báo.",
      denied: "Thông báo của Xanh24 đang bị chặn. Vào cài đặt trang web trên trình duyệt (biểu tượng bên trái địa chỉ trang) hoặc cài đặt ứng dụng, mục Thông báo, chọn Cho phép.",
      app: "Bản app trên máy này chưa nhận được thông báo khi đóng app. Bạn cập nhật bản mới là có, không cần mở Chrome.",
      no: "Trình duyệt này chưa nhận được thông báo. Bạn mở xanh24.com bằng Chrome để dùng nhé."}[st === "denied" && n.app ? "off_" : st] || (st === "denied" ? "Thông báo của app Xanh24 Go! đang tắt trên máy này. Bạn mở cài đặt rồi bật lên nhé." : "");
    const fixB = st === "app" ? `<a class="btn" href="/tien-ich" target="_top">Cập nhật app</a>` : st === "denied" && n.app ? `<button type="button" class="btn" data-nt="set">Mở cài đặt</button>` : "";
    if (st === "on") el.innerHTML = room ? "" : small("Thông báo trên máy này đang bật.", "off", "Tắt") + (n.test ? `<div class="ntl"><span>Người thân gọi mà máy không reo?</span><button type="button" data-nt="ring">Thử chuông</button></div><div class="ntr" role="status"></div>` : "");
    else if (wait) el.innerHTML = room ? "" : small(how || "Thông báo trên máy này đang tắt.", st === "denied" && n.app ? "set" : "on", st === "denied" && n.app ? "Mở cài đặt" : how ? "" : "Bật");
    else el.innerHTML = `<div class="ntc"><b>${how ? "Để biết khi có tin nhắn mới" : "Bật thông báo để không lỡ tin nhắn"}</b><p>${how || "Có tin nhắn của người thân, bạn bè là máy báo ngay, cả khi bạn không mở Xanh24. Màn hình khoá không hiện nội dung tin."}</p><div class="row">${how ? fixB : `<button type="button" class="btn" data-nt="on">Bật thông báo</button>`}<button type="button" class="btn sec" data-nt="later">${how ? "Đã hiểu" : "Để sau"}</button></div><div class="err" role="alert"></div></div>`;
    el.onclick = ev => { const b = ev.target.closest("[data-nt]"); if (!b) return; ev.stopPropagation(); const k = b.dataset.nt;
      if (k === "set") return n.settings();
      if (k === "later") { ls(LATER, String(Date.now())); return nt(); }
      b.disabled = true;
      if (k === "ring") { const o = el.querySelector(".ntr"), fix = `<ol><li>Mở Cài đặt của điện thoại, mục Ứng dụng. ${n.app ? "Chọn <b>Xanh24 Go!</b>." : "Làm các bước sau cho cả <b>Chrome</b> và <b>Xanh24</b> (nếu có)."}</li><li><b>Thông báo</b>: bật, cho phép âm thanh và hiện nổi.</li><li><b>Pin</b>: chọn Không hạn chế. Tắt chế độ tiết kiệm pin.</li><li><b>Tự khởi chạy</b> (Xiaomi, Oppo, Vivo): bật.</li><li>Kiểm tra âm lượng thông báo, tắt Không làm phiền, rồi bấm Thử chuông lần nữa.</li></ol>`;
        o.textContent = "Đang gửi chuông thử tới máy này…";
        return n.test().then(g => { o.innerHTML = g ? `<p><b>Máy đã nhận được.</b> Bạn có thấy thông báo “Thử chuông Xanh24” và nghe tiếng không? Nếu không:</p>${fix}` : `<p><b>Máy chưa nhận được thông báo.</b> Thường do điện thoại đang chặn. Bạn làm giúp Mai:</p>${fix}`; }).catch(e => { o.textContent = e.message; }).then(() => { b.disabled = false; }); }
      (k === "on" ? n.enable() : n.disable()).then(() => { if (k === "off") ls(LATER, String(Date.now())); nt(); }).catch(e => { if (n.state() === "denied") { ls(LATER, null); return nt(); } b.disabled = false; const x = el.querySelector(".err"); if (x) x.textContent = e.message; else fail(e); }); };
  }
  const ntSlot = room => { const n = NT(); if (n) n.ready().then(nt); setTimeout(nt); return `<div id="ntS"${room ? ` data-room="1"` : ""}></div>`; };
  window.addEventListener("x24notify", () => { const n = NT(); if (n) n.ready().then(nt); });

  /* ---------- gọi thoại, gọi video (js/x24-call.js ở trang ngoài cùng, để đóng cửa sổ Mai vẫn nói chuyện tiếp) ---------- */
  const PH = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/></svg>`, VD = `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="12" height="12" rx="2"/><path d="m15 10 6-3v10l-6-3"/></svg>`;
  const able = () => !!(NT() && window.RTCPeerConnection && navigator.mediaDevices), canCall = () => !!(S && S.call) && able();
  const dial = (uid, video, name) => { const n = NT(); if (!n) return toast("Trình duyệt này chưa gọi được. Bạn mở xanh24.com bằng Chrome hoặc Safari nhé.");
    if (n.call) return n.call(uid, video, name).catch(fail);
    /* trang ngoài mở từ trước khi có tính năng gọi: tự nạp màn hình gọi vào đó, khách không phải tải lại */
    const w = window.top; if (w.X24Call) return w.X24Call.start(uid, video, name);
    const s = w.document.createElement("script"); s.src = "/js/x24-call.js"; s.onload = () => w.X24Call.start(uid, video, name); s.onerror = () => { s.remove(); fail(new Error("Mạng yếu, chưa mở được cuộc gọi. Bạn thử lại nhé.")); }; w.document.head.appendChild(s); };
  const callBtns = (uid, name, ok) => ok || canCall() ? `<button class="btn" data-cl="${uid}|0|${esc(name)}">${PH}Gọi thoại</button><button class="btn" data-cl="${uid}|1|${esc(name)}">${VD}Gọi video</button>` : "";
  const dialOf = b => { const [u, v, ...n] = b.dataset.cl.split("|"); dial(+u, v === "1", n.join("|")); };

  /* ---------- trang chính ---------- */
  function view() {
    if (ROOM) return roomView();
    if (!on() || !S.login) { $("#view").innerHTML = `<div class="kn"><p>Đang mở…</p></div>`; load(); return; }
    const badge = c => c.status === "invited" ? `<span class="tag w">Chờ đồng ý</span>` : !c.share ? `<span class="tag w">Đang tắt báo tin</span>` : c.sum && c.sum.late ? `<span class="tag w">Chưa thấy phản hồi</span>` : `<span class="tag">Mai đang bầu bạn</span>`;
    const you = c => c.status_text.replace(/anh\/chị/g, "bạn").replace(/Anh\/chị/g, "Bạn");
    const caring = S.caring.map(c => `<div class="card"><div class="hd"><h3>${esc(c.name)}${c.rel !== "người thân" ? ` <small style="font-weight:400;color:var(--mu)">(${esc(c.rel)})</small>` : ""}</h3>${badge(c)}</div><p class="st">${esc(you(c))}</p>
      ${c.contacts.length ? "" : `<p>Chưa có số liên lạc khẩn cấp. Thêm một người ở gần để Mai đưa vào tin báo.</p>`}
      <div class="row">${c.status === "invited" && c.made ? `<button class="btn" data-lk="${c.id}">Lấy mã QR</button>` : ""}${c.status === "active" ? callBtns(c.uid, c.name) : ""}${c.phone ? `<a class="btn${c.status === "active" && canCall() ? " sec" : ""}" href="tel:${esc(tel(c.phone))}">Gọi điện</a>` : ""}${c.status === "active" ? `<button class="btn sec" data-ms="${c.id}">Nhắn qua Mai</button>` : ""}<button class="btn sec" data-ed="${c.id}">Cài đặt</button></div>${c.devices && c.devices.length ? `<div style="margin-top:10px">${devs(c.devices)}</div>` : ""}</div>`).join("");
    const cared = S.cared.map(c => `<div class="card"><h3>${esc(c.name)} nhờ Mai bầu bạn với mình</h3><p>${c.share ? `Mai báo cho ${esc(c.name)} ý chính về sức khoẻ, tâm trạng, chuyện nguy cấp, và khi hơn ${c.silent_hours} giờ không thấy mình trả lời. Mai không kể nguyên văn.` : "Mình đang tắt phần báo tin. Mai không báo gì cả, kể cả khi có chuyện gấp."}</p>
      <div class="row">${callBtns(c.uid, c.name)}${c.phone ? `<a class="btn${canCall() ? " sec" : ""}" href="tel:${esc(tel(c.phone))}">${canCall() ? "Gọi điện" : `Gọi ${esc(c.name)}`}</a>` : ""}<button class="btn sec" data-sh="${c.id}|${c.share ? 0 : 1}">${c.share ? "Tắt báo tin" : "Bật lại báo tin"}</button><button class="btn sec" data-en="${c.id}">Dừng hẳn</button></div></div>`).join("");
    const asks = S.asks.map(a => `<div class="card"><h3>${esc(a.name)} muốn nhờ Mai chăm sóc bạn</h3><p>Bạn xem Mai sẽ báo những gì rồi quyết định nhé.</p><div class="row"><button class="btn" data-ca="${a.id}">Xem lời mời</button></div></div>`).join("");
    const rooms = S.rooms.map(r => `<button class="li" data-rm="${r.id}"><span><b>${esc(r.name)}${r.mai ? ` · có Mai` : ""}</b><small>${esc(r.last || "Chưa có tin nhắn")}</small></span>${r.unread ? `<span class="bd">${r.unread}</span>` : ""}</button>`).join("");
    const fr = S.friends.map(f => f.ask ? `<div class="li"><span><b>${esc(f.name)}</b><small>muốn kết bạn</small></span><button class="btn" data-fa="${f.uid}|accept">Đồng ý</button><button class="btn sec" data-fa="${f.uid}|remove">Bỏ qua</button></div>`
      : `<button class="li" data-fo="${f.uid}"><span><b>${esc(f.name)}</b></span><span style="color:var(--cy);font-weight:600">Mở</span></button>`).join("");
    $("#view").innerHTML = `<div class="kn">${ntSlot()}${asks}${cared}
      <div class="hd"><h3>Mai chăm sóc người thân</h3>${S.caring.length ? `<button class="btn sec" data-nw="1">Thêm người thân</button>` : ""}</div>
      ${caring || `<div class="card"><p style="margin:0">Mai bầu bạn, nhắc và để ý sức khoẻ cho bố mẹ, ông bà. Bạn hỏi Mai là biết hôm nay các cụ thế nào, và được báo khi có dấu hiệu nguy cấp hoặc lâu không thấy phản hồi.</p><div class="row"><button class="btn" data-nw="1">Nhờ Mai chăm sóc người thân</button></div></div>`}
      ${S.app ? `<div class="card"><h3>Máy riêng cho ông bà</h3><p>Cài app “Xanh24 Go! Cho ông bà” lên điện thoại, máy tính bảng Android hoặc đồng hồ Wear OS: không phải đăng nhập, gọi “Mai ơi” là nói chuyện được.</p>${devs(S.devices)}<div class="row"><button class="btn" data-gm="1">Gắn máy</button></div></div>` : ""}
      <div class="hd" style="margin-top:6px"><h3>Trò chuyện</h3>${S.friends.some(f => !f.ask) ? `<button class="btn sec" data-gr="1">Tạo nhóm</button>` : ""}</div>
      <div class="card" style="padding:4px 14px">${rooms || `<p style="margin:12px 0">Kết bạn xong, chạm vào tên để trò chuyện riêng hoặc trò chuyện có Mai.</p>`}</div>
      <div class="hd" style="margin-top:6px"><h3>Bạn bè</h3></div>
      <div class="card" style="padding:4px 14px 14px">${fr}<div class="row"><button class="btn" data-iv="1">Mời từ danh bạ</button><button class="btn sec" data-qr="1">Mã QR của tôi</button><button class="btn sec" data-ph="1">Thêm bằng số điện thoại</button></div></div></div>`;
    const by = id => S.caring.find(c => c.id === +id);
    $("#view .kn").onclick = ev => { const b = ev.target.closest("button"); if (!b) return; const d = b.dataset;
      if (d.gm) return claimForm(); if (d.dv) return sure("Gỡ máy này? Máy thoát khỏi tài khoản ngay, muốn dùng lại thì quét mã như lúc đầu.", "Gỡ máy", () => api(`${APP}/devices/${d.dv}`, {method: "DELETE"}));
      if (d.cl) return dialOf(b);
      if (d.nw) return setup(); if (d.ed) return setup(by(d.ed)); if (d.lk) return link(by(d.lk)); if (d.ms) return msgTo(by(d.ms));
      if (d.sh) { const [i, v] = d.sh.split("|"); return sure(+v ? "Bật lại để người thân nhận tin về mình?" : "Tắt rồi thì người thân không nhận tin gì nữa, kể cả khi có chuyện gấp hoặc lâu không thấy mình trả lời. Mình chắc chưa?", +v ? "Bật lại" : "Tắt báo tin", () => post(`/${i}/share`, {on: !!+v})); }
      if (d.en) return sure("Dừng hẳn việc Mai báo tin cho người này?", "Dừng hẳn", () => post("/" + d.en, {}, "DELETE"));
      if (d.ca) { const a = S.asks.find(x => x.id === +d.ca); return agree({by: a.name, pron: a.pron, silent_hours: a.silent_hours}, () => post(`/${a.id}/consent`, {agree: true}), () => post(`/${a.id}/consent`, {agree: false})); }
      if (d.rm) return room(+d.rm); if (d.fa) { const [u, act] = d.fa.split("|"); return post("/friends/" + u, {act}).then(load).catch(fail); }
      if (d.fo) return friend(S.friends.find(f => f.uid === +d.fo)); if (d.gr) return group(); if (d.iv) return invite(); if (d.qr) return myQr(); if (d.ph) return byPhone(); };
  }

  /* ---------- nhờ Mai chăm sóc: lập / sửa ---------- */
  function setup(c, f) {
    if (!USER) { login("Đăng ký hoặc đăng nhập để nhờ Mai chăm sóc người thân.", "up"); WANT = "setup"; return; }
    if (!S || !S.login) return load().then(() => S && S.login && setup(c, f));
    const n = !c, o = (list, v) => list.map(x => `<option${x === v ? " selected" : ""}>${esc(x)}</option>`).join(""), k = (c && c.contacts) || [];
    const ct = i => { const x = k[i] || {}; return `<div class="cc"><div class="two"><div><label>Tên</label><input name="cn${i}" maxlength="60" value="${esc(x.name || "")}" placeholder="${i ? "Hàng xóm, bác sĩ quen" : "Cô Hoa, em gái"}"></div><div><label>Điện thoại</label><input name="cp${i}" type="tel" inputmode="tel" maxlength="20" value="${esc(x.phone || "")}"></div></div><label>Email (không bắt buộc, để nhận tin khẩn)</label><input name="ce${i}" type="email" maxlength="120" value="${esc(x.email || "")}"></div>`; };
    const box = modal(`<h3>${n ? f ? `Nhờ Mai chăm sóc ${esc(f.name)}` : "Nhờ Mai chăm sóc người thân" : esc(c.name)}</h3><p class="sub">${n ? f ? "Người này cần bấm đồng ý thì Mai mới bắt đầu." : "Bạn lập giúp tài khoản, người thân quét mã trên máy của mình và bấm đồng ý là Mai bắt đầu." : "Thay đổi áp dụng ngay."}</p><form id="knF">
      ${n && !f ? `<label>Họ tên người thân</label><input name="name" required minlength="2" maxlength="80"><div class="two"><div><label>Năm sinh</label><input name="year" inputmode="numeric" pattern="[0-9]{4}" title="4 chữ số" placeholder="1950"></div><div><label>Giới tính</label><select name="gender"><option value="undisclosed">Chưa chọn</option><option value="female">Nữ</option><option value="male">Nam</option></select></div></div><label>Điện thoại của người thân (nếu có)</label><input name="phone" type="tel" inputmode="tel" maxlength="20">` : ""}
      <div class="two"><div><label>Người này là</label><select name="rel">${o(S.rels, c ? c.rel : "mẹ")}</select></div><div><label>Mai gọi là</label><select name="pron">${o(S.prons, c ? c.pron : "bác")}</select></div></div>
      <label>Báo cho tôi khi không thấy phản hồi quá</label><select name="silent_hours">${S.silent.map(h => `<option value="${h}"${h === (c ? c.silent_hours : 24) ? " selected" : ""}>${h} giờ</option>`).join("")}</select>
      <label>Kể thêm để Mai hiểu (sở thích, thói quen, điều cần để ý)</label><textarea name="note" maxlength="500" placeholder="Mẹ thích nghe cải lương, hay đau khớp gối, uống thuốc huyết áp buổi sáng">${esc(c ? c.note : "")}</textarea>
      <label style="margin-top:12px;color:var(--tx);font-weight:600">Số liên lạc khẩn cấp</label><p class="sub" style="margin:0">Người ở gần, qua xem được khi cần. Bạn hỏi ý họ trước nhé. Mai đưa số này vào tin báo; Mai không tự gọi điện hay nhắn SMS.</p>${ct(0)}${ct(1)}
      <button class="btn w100" id="knB">${n ? f ? "Gửi lời mời" : "Lập tài khoản, lấy mã QR" : "Lưu"}</button></form>${n ? "" : `${c.made ? `<button class="btn sec w100" id="knL">Đăng nhập trên máy khác</button>` : ""}<button class="btn sec w100" id="knD">Dừng nhờ Mai chăm sóc</button>`}`);
    if (!n) { if ($("#knL")) $("#knL").onclick = () => link(c); $("#knD").onclick = () => sure(`Dừng nhờ Mai chăm sóc ${c.name}? Tài khoản của người đó vẫn dùng được bình thường.`, "Dừng lại", () => post("/" + c.id, {}, "DELETE")); }
    box.querySelector("#knF").onsubmit = ev => { ev.preventDefault(); const d = Object.fromEntries(new FormData(ev.target)), b = $("#knB"); $("#knE").textContent = "";
      d.contacts = [0, 1].map(i => ({name: d["cn" + i], phone: d["cp" + i], email: d["ce" + i]})).filter(x => x.name || x.phone || x.email);
      if (f) d.uid = f.uid; b.disabled = true;
      (n ? post(f ? "/friend" : "", d) : post("/" + c.id, d, "PUT")).then(j => { TAB = "kn"; load(); if (n && !f) showLink(j, d.name); else if (n) toast(`Đã gửi lời mời. ${f.name} mở mục Người thân & bạn bè để đồng ý.`); else close(); })
        .catch(e => { b.disabled = false; fail(e); }); };
  }
  /* ---------- gắn máy chạy app "Xanh24 Go! Cho ông bà" (server/mai_app.py) ---------- */
  const APP = "/api/public/mai-app";
  function claimForm() { modal(`<h3>Gắn máy cho ông bà</h3><p class="sub">Mở app “Xanh24 Go! Cho ông bà” trên điện thoại, máy tính bảng hoặc đồng hồ của người thân, rồi nhập 6 số đang hiện trên máy. Chưa có app thì <a href="/tien-ich" target="_blank">tải ở mục Tiện ích</a>.</p><form id="knF"><label>Mã 6 số</label><input name="c" inputmode="numeric" autocomplete="off" required pattern="[0-9 ]{6,7}" maxlength="7" title="6 chữ số"><button class="btn w100">Tiếp tục</button></form>`);
    $("#knF").onsubmit = ev => { ev.preventDefault(); claim(ev.target.c.value.replace(/\s/g, "")); }; }
  function claim(code) {
    api(`${APP}/claim/${encodeURIComponent(code)}`).then(j => {
      modal(`<h3>Ai dùng máy này?</h3><p class="sub">${esc(j.device)}, mã trên máy là <b>${esc(j.code.slice(0, 3))} ${esc(j.code.slice(3))}</b>. Chỉ tiếp tục khi máy đang ở trước mặt bạn và hiện đúng số này, vì máy sẽ dùng được tài khoản bạn chọn.</p>
        ${j.people.map(p => `<button class="btn w100" data-w="${p.id}">${esc(p.name)}${p.rel !== "người thân" ? ` (${esc(p.rel)})` : ""}</button>`).join("")}
        ${j.people.length ? "" : `<p class="sub">Bạn chưa lập tài khoản cho người thân. Lập trước, rồi quét lại mã trên máy.</p><button class="btn w100" data-w="new">Lập tài khoản cho người thân</button>`}
        <button class="btn sec w100" data-w="0">Chính tôi (${esc(j.me)})</button>`).onclick = ev => { const b = ev.target.closest("[data-w]"); if (!b) return; if (b.dataset.w === "new") return setup(); b.disabled = true;
        api(`${APP}/claim/${encodeURIComponent(code)}`, {method: "POST", body: {care: +b.dataset.w}}).then(r => { load(); toast(r.wait ? `Xong. Trên máy đang hiện lời mời, bạn đưa ${r.name} đọc và bấm đồng ý là Mai bắt đầu.` : `Đã gắn máy cho ${r.name}. Máy tự vào Mai sau vài giây.`); }).catch(e => { b.disabled = false; fail(e); }); };
    }).catch(e => toast(e.message));
  }
  const devs = l => (l || []).map(d => `<div class="li"><span><b>${esc(d.name)}</b><small>Máy chạy app Mai · mở gần nhất ${at(d.seen)}</small></span><button class="btn sec" data-dv="${d.id}">Gỡ</button></div>`).join("");
  const link = c => post(`/${c.id}/link`).then(j => showLink(j, c.name)).catch(e => toast(e.message));
  function showLink(j, name) {
    modal(`<h3>Mở Mai trên máy của ${esc(name)}</h3><p class="sub">Dùng camera điện thoại hoặc máy tính bảng của ${esc(name)} quét mã này, hoặc gửi đường link qua Zalo. Mã dùng một lần, trong 7 ngày. Đừng gửi cho người khác vì ai mở trước sẽ vào được tài khoản này.</p>${j.qr ? `<div class="q">${qrSvg(j.qr)}</div>` : ""}<div class="lnk">${esc(j.url)}</div><button class="btn w100" id="knS">${navigator.share ? "Gửi link" : "Sao chép link"}</button>`);
    share(j.url, `Mai chờ trò chuyện cùng ${name}. Bấm vào đây để bắt đầu:`);
  }
  function share(url, text) { $("#knS").onclick = () => { if (navigator.share) return navigator.share({text, url}).catch(() => {});
    (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(() => { $("#knS").textContent = "Đã sao chép"; }).catch(() => fail(new Error("Bạn chạm giữ vào đường link để sao chép nhé."))); }; }
  function msgTo(c) {
    modal(`<h3>Nhắn ${esc(c.name)} qua Mai</h3><p class="sub">Lời nhắn hiện ngay khi ${esc(c.name)} mở Mai. Việc gấp thì bạn gọi điện nhé.</p><form id="knF"><textarea name="t" maxlength="500" required aria-label="Lời nhắn"></textarea><button class="btn w100">Gửi</button></form>`);
    $("#knF").onsubmit = ev => { ev.preventDefault(); post(`/${c.id}/say`, {text: ev.target.t.value}).then(() => toast("Mai đã để lời nhắn.")).catch(fail); };
  }

  /* ---------- người được chăm: đọc rõ rồi đồng ý ---------- */
  function agree(j, yes, no) {
    const p = j.pron || "bác", P2 = cap(p);
    modal(`<h3>${j.again ? `Mở lại Mai trên máy này` : `${esc(j.by)} nhờ Mai bầu bạn với ${esc(p)}`}</h3>
      <p style="line-height:1.55;margin:6px 0">Cháu là Mai, trợ lý ảo của Xanh24. ${j.again ? `Bấm nút dưới đây để vào tài khoản của ${esc(j.name)}.` : `Cháu trò chuyện, giúp việc nhỏ và để ý sức khoẻ cùng ${esc(p)}.`}</p>
      ${j.again ? "" : `<b>Cháu sẽ báo cho ${esc(j.by)}:</b><ul><li>${P2} có trò chuyện không, nghe vui hay mệt, có nhắc đau ốm gì</li><li>Khi có dấu hiệu nguy cấp (cả số liên lạc khẩn cấp cũng nhận tin)</li><li>Khi quá ${j.silent_hours} giờ không thấy ${esc(p)} trả lời</li></ul><p style="line-height:1.55;margin:6px 0">Cháu <b>không</b> kể nguyên văn. ${no ? "" : `${esc(j.by)} có thể giúp mở tài khoản này trên máy khác, khi đó xem được cả trò chuyện; mỗi lần có máy mới, cháu báo ${esc(p)} biết. `}${P2} tắt lúc nào cũng được trong mục Người thân &amp; bạn bè. Có chuyện gấp, ${esc(p)} gọi 115 trước.</p>`}
      <button class="btn w100" id="knY">${j.again ? "Vào trò chuyện với Mai" : `${P2} đồng ý`}</button><button class="btn sec w100" id="knN">${no ? "Không đồng ý" : "Để sau"}</button>`, true);
    $("#knY").onclick = () => { $("#knY").disabled = true; yes().then(r => { close(); return r; }).then(r => r && r.token ? enter(r.token) : load()).catch(e => { fail(e); if ($("#knY")) $("#knY").disabled = false; }); };
    $("#knN").onclick = () => no ? no().then(() => { close(); load(); }).catch(fail) : close();
  }
  function enter(t) {  /* máy của người thân vào tài khoản mới: bỏ cuộc trò chuyện cũ của khách trên máy */
    TOKEN = t; X24Auth.set(t, true); ls(LAST, null); CS = ""; CHAT = null; TAB = "chat"; fzSet(1.15, true); history.replaceState(null, "", "/guest/");
    return loadUser().then(() => { acct(); return open(""); }).then(load);
  }
  function fromLink() {
    if (CS) { const code = CS; api(`${A}/link/${encodeURIComponent(code)}`).then(j => {
        const go = () => agree(j, () => post("/link/" + encodeURIComponent(code), {agree: true}));
        if (!USER) return go();
        modal(`<h3>Máy này đang đăng nhập ${esc(USER.full_name || USER.username)}</h3><p class="sub">Mã này dành cho máy của ${esc(j.name)}. Nếu đây là máy của ${esc(j.name)} thì tiếp tục, tài khoản đang mở sẽ được đăng xuất. Nếu là máy của bạn, bạn mở mã trên máy kia nhé.</p><button class="btn w100" id="knK">Đây là máy của ${esc(j.name)}</button><button class="btn sec w100" id="knN">Không phải, đóng lại</button>`);
        $("#knN").onclick = () => { CS = ""; close(); }; $("#knK").onclick = go;
      }).catch(e => { CS = ""; toast(e.message); }); return; }
    if (LH) { if (!USER) return login("Đăng ký hoặc đăng nhập để nhắn tin cho Synera Group. Có tin trả lời là Xanh24 báo bạn ngay.", "in"); LH = false; history.replaceState(null, "", "/guest/?tab=kn"); TAB = "kn"; render();
      return post("/contact").then(j => room(j.id)).catch(e => toast(e.message)); }
    if (KN) { if (!USER) { const go = n => login((n ? n + " mời bạn kết bạn trên Xanh24 để nhắn tin, gọi thoại, gọi video miễn phí. " : "") + "Đăng ký hoặc đăng nhập để kết bạn.", "up"); return api(`${A}/friends/link/${encodeURIComponent(KN)}`).then(j => go(j.name)).catch(e => e.status === 410 ? (KN = "", toast(e.message)) : go()); } const code = KN; KN = "";
      api(`${A}/friends/link/${encodeURIComponent(code)}`).then(j => { if (j.me) return toast("Đây là mã của chính bạn. Đưa mã cho người bạn muốn kết nối quét nhé.");
        modal(`<h3>Kết bạn với ${esc(j.name)}?</h3><p class="sub">Hai người nhắn tin được cho nhau. Bạn bỏ kết bạn hoặc chặn lúc nào cũng được.</p><button class="btn w100" id="knK">Kết bạn</button><button class="btn sec w100" id="knN">Để sau</button>`);
        $("#knN").onclick = close; $("#knK").onclick = () => post("/friends/link/" + encodeURIComponent(code)).then(j => { close(); TAB = "kn"; ROOM = null; return load().then(() => j.wait && toast(`Đã gửi lời mời. ${j.name} đồng ý là hai người nhắn tin, gọi cho nhau được.`)); }).catch(fail); }).catch(e => toast(e.message)); return; }
    if (MAY) { if (!USER) return login("Đăng nhập để gắn máy của ông bà với Mai.", "in"); const code = MAY; MAY = ""; TAB = "kn"; render(); return claim(code); }
    if (WANT === "setup") { WANT = false; return setup(); }
    if (WANT) { WANT = false; const r = WR; WR = 0; if (r && USER) return room(r); TAB = "kn"; render(); }
  }

  /* ---------- kết bạn ---------- */
  function myQr() { post("/friends/qr").then(j => { modal(`<h3>Mã QR kết bạn của tôi</h3><p class="sub">Đưa mã cho người bạn muốn kết nối quét, hoặc gửi link. Mã dùng được trong 24 giờ.</p>${j.qr ? `<div class="q">${qrSvg(j.qr)}</div>` : ""}<div class="lnk">${esc(j.url)}</div><button class="btn w100" id="knS">${navigator.share ? "Gửi link" : "Sao chép link"}</button>`); share(j.url, "Kết bạn với mình trên Xanh24 Go! nhé:"); }).catch(e => toast(e.message)); }
  function byPhone() { modal(`<h3>Thêm bạn bằng số điện thoại</h3><form id="knF"><label>Số điện thoại</label><input name="phone" type="tel" inputmode="tel" required maxlength="20"><button class="btn w100">Gửi lời mời</button></form>`);
    $("#knF").onsubmit = ev => { ev.preventDefault(); post("/friends/ask", {phone: ev.target.phone.value}).then(j => { load(); toast(j.text); }).catch(fail); }; }
  /* ---------- mời từ danh bạ: khách tự chọn người, trang chỉ nhận đúng những người đã chọn ----------
     app Android đặt window.X24Contacts.pick() trả Promise [{name, tel: [số]}] thay cho trình chọn của Chrome (docs/MOI_TU_DANH_BA.md) */
  const book = () => { try { const w = window.top; if (w.X24Contacts) return () => Promise.resolve(w.X24Contacts.pick()); if (w.navigator.contacts && w.ContactsManager) return () => w.navigator.contacts.select(["name", "tel"], {multiple: true}); } catch (e) {} return null; };
  function invite() {
    if (!USER) { WANT = true; return login("Đăng nhập để mời người thân, bạn bè.", "in"); }
    const pick = book(); if (!pick) return inviteBy();
    pick().then(l => { const ppl = (l || []).map(p => ({name: [].concat(p.name || [])[0] || "", tel: [].concat(p.tel || []).filter(Boolean)})).filter(p => p.tel.length); if (ppl.length) return send(ppl); if ((l || []).length) toast("Người bạn chọn chưa có số điện thoại trong danh bạ."); })
      .catch(e => { if (e && e.name === "AbortError") return; inviteBy(); });
  }
  const text = (me, url) => `${me} mời bạn kết bạn trên Xanh24 để nhắn tin, gọi thoại, gọi video miễn phí: ${url}`;
  function send(all) {
    const ppl = all.slice(0, 30);
    return post("/friends/invite", {tels: ppl.map(p => p.tel)}).then(j => {
      const box = modal(`<h3>Gửi lời mời</h3><p class="sub">Ai đã có Xanh24 sẽ thấy lời mời kết bạn của bạn ngay trong ứng dụng. Ai chưa có, bạn chạm “Nhắn mời”: tin nhắn soạn sẵn mở ra, bạn bấm gửi (tính cước tin nhắn thường).${all.length > 30 ? " Mỗi lượt mời 30 người, bạn mời tiếp các người còn lại ở lượt sau nhé." : ""}</p>
        <div class="ivl">${j.people.map((r, i) => { const p = ppl[i], n = p.name || p.tel[0];
          return `<div class="li"><span><b>${esc(n)}</b><small>${r.friend ? "Đã là bạn trên Xanh24" : r.bad ? "Số điện thoại chưa đúng" : esc(p.tel[0])}</small></span>${r.url ? `<a class="btn" target="_top" href="sms:${esc(tel(p.tel[0]))}?&amp;body=${encodeURIComponent(text(j.name, r.url))}">Nhắn mời</a>` : ""}</div>`; }).join("")}</div>
        <button class="btn sec w100" id="ivO">Gửi link qua Zalo, Messenger</button>`);
      box.querySelector(".ivl").onclick = ev => { const a = ev.target.closest("a"); if (a) { a.classList.add("sec"); a.textContent = "Mời lại"; } };
      $("#ivO").onclick = () => inviteBy(true);
    }).catch(e => toast(e.message));
  }
  /* iPhone, máy tính chưa cho trang web mở danh bạ: gửi link chung, hoặc gõ số */
  function inviteBy(only) {
    post("/friends/invite").then(j => {
      modal(`<h3>Mời người thân, bạn bè</h3><p class="sub">${only ? "" : "Trình duyệt này chưa cho mở danh bạ. "}Gửi link này qua Zalo, Messenger hoặc tin nhắn. Người nhận mở link, đăng ký rồi bấm kết bạn; bạn đồng ý là xong. Link dùng trong 30 ngày.</p><div class="lnk">${esc(j.url)}</div><button class="btn w100" id="knS">${navigator.share ? "Gửi link mời" : "Sao chép link mời"}</button>
        ${only ? "" : `<form id="knF" style="margin-top:14px"><label for="ivT">Hoặc nhập số điện thoại, mỗi dòng một số</label><textarea id="ivT" name="t" inputmode="tel" required></textarea><button class="btn sec w100">Mời các số này</button></form>`}`);
      share(j.url, `${j.name} mời bạn kết bạn trên Xanh24 để nhắn tin, gọi thoại, gọi video miễn phí:`);
      if ($("#knF")) $("#knF").onsubmit = ev => { ev.preventDefault(); const l = ev.target.t.value.split(/[\n,;]+/).map(s => s.trim()).filter(Boolean); if (l.length) send(l.map(t => ({name: "", tel: [t]}))); };
    }).catch(e => toast(e.message));
  }
  function friend(f) {
    const cared = S.caring.some(c => c.name === f.name) || S.cared.some(c => c.name === f.name);
    modal(`<h3>${esc(f.name)}</h3>${canCall() ? `<div class="cl2">${callBtns(f.uid, f.name)}</div>` : ""}<button class="btn w100" data-k="r0">Trò chuyện riêng</button><p class="sub" style="margin:4px 0 0">Chỉ hai người. Mai không đọc.</p><button class="btn w100" data-k="r1">Trò chuyện có Mai</button><p class="sub" style="margin:4px 0 0">Gọi “Mai ơi” thì Mai trả lời cho cả hai.</p>
      ${cared ? "" : `<button class="btn sec w100" data-k="care">Nhờ Mai chăm sóc người này</button>`}<button class="btn sec w100" data-k="remove">Bỏ kết bạn</button><button class="btn sec w100" data-k="block">Chặn</button>`).onclick = ev => {
      const cl = ev.target.closest("[data-cl]"); if (cl) { close(); return dialOf(cl); }
      const k = (ev.target.closest("[data-k]") || {dataset: {}}).dataset.k; if (!k) return;
      if (k[0] === "r" && k.length === 2) return post("/rooms", {uids: [f.uid], mai: k === "r1"}).then(j => { close(); room(j.id); }).catch(fail);
      if (k === "care") return setup(null, f);
      sure(k === "block" ? `Chặn ${f.name}? Người này không nhắn hay mời kết bạn với bạn được nữa.` : `Bỏ kết bạn với ${f.name}?`, k === "block" ? "Chặn" : "Bỏ kết bạn", () => post("/friends/" + f.uid, {act: k})); };
  }
  function group() {
    modal(`<h3>Tạo nhóm trò chuyện</h3><form id="knF"><label>Tên nhóm (không bắt buộc)</label><input name="name" maxlength="60" placeholder="Gia đình mình">${S.friends.filter(f => !f.ask).map(f => `<label class="ck"><input type="checkbox" name="u" value="${f.uid}">${esc(f.name)}</label>`).join("")}<label class="ck" style="border-top:1px solid var(--li)"><input type="checkbox" name="mai" checked>Có Mai tham dự</label><button class="btn w100">Tạo nhóm</button></form>`);
    $("#knF").onsubmit = ev => { ev.preventDefault(); const d = new FormData(ev.target); post("/rooms", {uids: d.getAll("u").map(Number), mai: !!d.get("mai"), name: d.get("name")}).then(j => { close(); room(j.id); }).catch(fail); };
  }

  /* ---------- phòng trò chuyện ---------- */
  function room(id) { ROOM = {id, msgs: [], last: 0}; TAB = "kn"; $("#ndg").innerHTML = ""; const r = S && S.rooms.find(x => x.id === id); if (r) r.unread = 0; render(); pull(true); }
  function leaveRoom() { ROOM = null; clearTimeout(timer); load(); render(); }
  function pull(first) {
    clearTimeout(timer); const R = ROOM; if (!R) return Promise.resolve();
    if (!first && !seeing()) { timer = setTimeout(pull, 3000); return Promise.resolve(); }
    return api(`${A}/rooms/${R.id}?after=${R.last}`).then(j => { if (ROOM !== R) return; R.info = j;
      const fresh = j.msgs.filter(m => m.id > R.last); R.msgs = R.msgs.concat(fresh); if (fresh.length) R.last = fresh[fresh.length - 1].id; let ch = false; R.msgs.forEach(m => { const st = m.pay && (j.pays || {})[m.id]; if (st && st !== m.pay.status) { m.pay.status = st; ch = true; } }); if (first) roomView(); else if (fresh.length || ch) paint(); const n = NT(); if (n && fresh.length) { n.clear(R.id); if (first || fresh.some(m => !m.me)) n.tick(); } })
      .catch(e => { if (e.status === 404 && ROOM === R) { leaveRoom(); toast(e.message); } })
      .finally(() => { if (ROOM === R) { clearTimeout(timer); timer = setTimeout(pull, 5000); } });
  }
  function paint() {
    const lg = $("#rmL"); if (!lg) return; const stick = lg.scrollHeight - lg.scrollTop - lg.clientHeight < 80 || !lg.childElementCount;
    lg.innerHTML = ROOM.msgs.map(m => `<div class="m${m.me ? " me" : m.mai ? " bot" : ""}">${m.me ? "" : `<small>${esc(m.name)}</small>`}${m.pay ? payCard(m) : esc(m.text)}${m.warn && !m.pay ? `<span class="wr">Tin này nhắc tới tiền hoặc mã xác nhận. Gọi điện hỏi lại chính người đó trước khi làm theo, và đừng đọc mã OTP cho ai.</span>` : ""}${m.tel ? `<span style="display:block;margin-top:8px"><a class="btn" style="background:#B42318" href="tel:115">Gọi 115</a></span>` : ""}</div>`).join("") + (ROOM.wait ? `<div class="m bot"><small>Mai</small>Mai đang nghĩ…</div>` : "");
    if (stick) lg.scrollTop = lg.scrollHeight;
  }
  /* thẻ "Nhờ trả hộ" (server/pay_ask.py): mã QR lấy từ máy chủ lúc mở, nên luôn là tài khoản của Xanh24 */
  const vnd = n => Number(n || 0).toLocaleString("vi-VN") + "đ";
  const payCard = m => { const p = m.pay, st = p.status; return `<span class="pc"><b>${m.me ? "Bạn nhờ trả hộ" : "Nhờ bạn trả hộ"}</b><strong>${vnd(p.amount)}</strong><span>${p.kind === "xu" ? "Nạp Xu Go!" : "Thanh toán quảng cáo"} · ${esc(p.code)}</span>${st === "paid" ? `<span class="tag">Đã nhận tiền</span>` : st === "off" ? `<span class="tag w">Đơn đã huỷ</span>` : m.me ? `<span class="tag w">Đang chờ</span>` : `<button type="button" class="btn" data-py="${m.id}">Mở mã QR để trả</button>`}</span>`; };
  function payOpen(id) {
    const m = ROOM && ROOM.msgs.find(x => x.id === id); if (!m) return; let t = 0;
    const set = st => { if (m.pay.status !== st) { m.pay.status = st; paint(); } };
    const done = st => { set(st); if (st === "paid" && window.X24Pay) { close(); return window.X24Pay.paid("Đã nhận được tiền", "Xanh24 đã nhận tiền của đơn này. Cảm ơn bạn đã trả hộ!"); } toast(st === "paid" ? "Xanh24 đã nhận được tiền của đơn này. Cảm ơn bạn!" : "Đơn này đã huỷ, bạn không cần trả nữa."); };
    post("/pay/" + id).then(j => { if (j.status !== "pending") return done(j.status);
      const p = Object.assign({title: j.kind === "xu" ? "Nạp Xu Go!" : "Thanh toán quảng cáo", file: "xanh24-tra-ho"}, j), b = j.bank || {}, X = window.X24Pay;
      const box = modal(`<h3>Trả hộ ${esc(j.owner)}</h3><p class="sub">${esc(p.title)} · <b>${vnd(j.amount_vnd)}</b>. Tiền vào tài khoản của Xanh24. Chưa chắc ai nhắn thì gọi hỏi lại trước khi trả.</p>${j.qr ? `<div class="q">${qrSvg(j.qr.m)}</div>` : ""}
        ${b.account_no ? `<p class="sub">${esc(b.bank_name)} · <b>${esc(b.account_no)}</b><br>${esc(b.holder)}<br>Nội dung: <b>${esc(j.transfer_content || j.code)}</b></p>` : ""}
        ${j.qr && X ? `${X.mobile ? `<button class="btn w100" data-x="payNow">Mở app ngân hàng, ví</button>` : ""}${X.canSend ? `<button class="btn sec w100" data-x="sendQr">Gửi ảnh QR sang app khác</button>` : ""}<button class="btn sec w100" data-x="saveQr">Tải ảnh QR về máy</button>` : j.qr ? "" : `<p class="sub">Chưa lấy được mã QR. Bạn thử lại sau ít phút nhé.</p>`}<p class="sub" id="pyS" role="status" style="margin-top:10px">Đang chờ tiền về, trang tự cập nhật.</p>`);
      box.addEventListener("click", ev => { const k = ev.target.closest("[data-x]"); if (k) X[k.dataset.x](p); });
      let n = 0; t = setInterval(() => { if (!document.contains(box) || ++n > 180) return clearInterval(t); if (document.hidden) return;
        api(`${A}/pay/${id}`).then(r => { if (r.status !== "pending" && document.contains(box)) { clearInterval(t); done(r.status); } }).catch(() => {}); }, 5000);
    }).catch(e => toast(e.message));
  }
  function roomView() {
    const i = ROOM.info; if (!i) { $("#view").innerHTML = `<div class="kn"><p>Đang mở…</p></div>`; if (!timer) pull(true); return; }
    $("#view").innerHTML = `<div class="rm"><div class="rmt"><button id="rmB">Quay lại</button><b>${esc(i.name)}<small>${i.mai ? "Có Mai tham dự" : "Riêng tư, Mai không đọc"} · ${i.members.length} người</small></b><button id="rmO">Rời đi</button></div>${i.peer && able() ? `<div class="cl2">${callBtns(i.peer, i.name, true)}</div>` : ""}${ntSlot(1)}<div class="lg" id="rmL" aria-live="polite"></div>
      <form class="inp" id="rmF"><textarea id="rmI" rows="1" maxlength="2000" placeholder="Nhắn tin…" aria-label="Nhắn tin" enterkeyhint="send"></textarea>${i.mai ? `<button type="button" class="cm" id="rmM">Hỏi Mai</button>` : ""}<button class="send" aria-label="Gửi">${IC.send}</button></form><div class="err" id="rmE" role="alert" style="margin:4px 0 0"></div></div>`;
    paint(); $("#rmL").scrollTop = 1e9;
    $("#rmL").onclick = ev => { const b = ev.target.closest("[data-py]"); if (b) payOpen(+b.dataset.py); };
    document.querySelectorAll(".rm .cl2 .btn").forEach(b => { b.onclick = () => dialOf(b); });
    $("#rmB").onclick = leaveRoom; $("#rmO").onclick = () => { const id = ROOM.id; sure("Rời cuộc trò chuyện này?", "Rời đi", () => post(`/rooms/${id}/leave`).then(() => { ROOM = null; clearTimeout(timer); render(); })); };
    const inp = $("#rmI"), send = () => { const t = inp.value.trim(); if (!t) return; const R = ROOM; inp.value = ""; $("#rmE").textContent = "";
      post(`/rooms/${R.id}/msg`, {text: t}).then(j => { if (j.mai) { R.wait = true; post(`/rooms/${R.id}/mai`, {id: j.id}).catch(e => { if ($("#rmE")) $("#rmE").textContent = e.message; }).finally(() => { R.wait = false; if (ROOM === R) { paint(); pull(); } if (S.cared.length) post("/flush").catch(() => {}); }); } return pull(); }).then(() => { if (ROOM === R) paint(); })
        .catch(e => { inp.value = t; if ($("#rmE")) $("#rmE").textContent = e.message; }); };
    inp.addEventListener("keydown", ev => { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing && ev.keyCode !== 229) { ev.preventDefault(); send(); } });
    $("#rmF").onsubmit = ev => { ev.preventDefault(); send(); };
    if ($("#rmM")) $("#rmM").onclick = () => { if (!/mai ơi/i.test(inp.value)) inp.value = "Mai ơi, " + inp.value; inp.focus(); };
  }

  document.addEventListener("visibilitychange", () => { if (!document.hidden && ROOM) pull(); });
  window.MaiCare = {
    on, load, view, strip, inRoom: () => !!ROOM,
    unread: () => S && S.login ? (S.notes || []).length + (S.asks || []).length + (S.rooms || []).reduce((n, r) => n + r.unread, 0) + (S.friends || []).filter(f => f.ask).length : 0,
    sug: a => on() && !(S.caring || []).length && !(S.cared || []).length ? a : a.filter(x => !/^Nhờ Mai chăm sóc/.test(x)),
    chip: "Nhờ Mai chăm sóc bố mẹ, ông bà",
    /* thẻ dưới câu trả lời của Mai */
    card: (m, first) => m.care === "call" && m.call ? on() && canCall() ? `<div class="kno cl">${m.call.to.map(p => `<button class="btn" data-care="call|${p.uid}|${m.call.video ? 1 : 0}|${esc(p.name)}">${m.call.video ? VD : PH}${m.call.video ? "Gọi video" : "Gọi"} ${esc(p.name)}</button>`).join("")}</div>` : "" : !on() || !m.care || (m.care === "offer" && !first) ? "" : `<div class="kno"><button class="btn${m.care === "offer" ? " sec" : ""}" data-care="${esc(m.care)}">${{setup: "Bắt đầu nhờ Mai chăm sóc", offer: "Nhờ Mai bầu bạn, để ý giúp người thân", connect: "Mở mã QR và bạn bè", invite: "Mở danh bạ, chọn người mời", tab: "Xem mục Người thân"}[m.care] || "Mở"}</button></div>`,
    click: k => { if (k.startsWith("call|")) { const [, u, v, ...n] = k.split("|"); return dial(+u, v === "1", n.join("|")); } if (k === "invite") return invite(); if (k === "setup" || k === "offer") return setup(); if (!USER) { WANT = true; return login("Đăng nhập để kết nối với người thân, bạn bè.", "in"); } TAB = "kn"; ROOM = null; render(); load(); },
    asked: j => { if (j.call && j.call.to.length === 1 && on() && canCall()) { const p = j.call.to[0]; setTimeout(() => { if (!away()) dial(p.uid, j.call.video, p.name); }, 1800); }  /* chờ một nhịp để người gọi thấy và nghe Mai nói gọi cho ai */
      if (j.care_flush) post("/flush").catch(() => {}); if (S && S.login && (S.cared.length || j.kind === "care")) load(); },
    login: () => { const n = NT(); if (n) { n.resync().then(nt); n.tick(); } return load().then(fromLink); },
    /* js/x24-notify.js gọi: khách đang đọc cuộc trò chuyện nào, mở cuộc trò chuyện từ thông báo, có tin mới */
    seeing, wake: () => { if (ROOM) pull(); }, sync: () => { if (!seeing()) load(); },
    go: id => { if (!USER) { WANT = true; WR = id; return login("Đăng nhập để đọc tin nhắn.", "in"); } close(); if (id) return ROOM && ROOM.id === id && TAB === "kn" ? pull() : room(id); TAB = "kn"; ROOM = null; render(); load(); },
    bye: () => { const n = NT(); if (n) n.logout(); },
    out: () => { S = S && {on: S.on}; ROOM = null; clearTimeout(timer); $("#ndg").innerHTML = ""; },
    start: () => load().then(() => { if (!on()) return; render(); fromLink(); clearInterval(ntimer); ntimer = setInterval(() => { if (USER && !away() && !ROOM && !$("#mod").innerHTML && TAB === "chat") load(); }, 60000); }),
  };
})();
