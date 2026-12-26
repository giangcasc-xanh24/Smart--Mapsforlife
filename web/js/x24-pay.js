/* Xanh24 Go! — thanh toán bằng mã QR ngay trên điện thoại (nạp Xu, đơn quảng cáo).
   X24Pay.payNow(p): bảng chọn app ngân hàng / ví → mở app; app hỗ trợ thì điền sẵn số tiền + nội dung (deeplink VietQR),
     app khác thì ảnh QR được lưu sẵn vào máy để chọn trong app.
   X24Pay.saveQr(p): tải ảnh QR về máy. iPhone: bảng chia sẻ → "Lưu hình ảnh" (Safari không cho lưu thẳng vào Ảnh).
   X24Pay.sendQr(p): gửi ảnh QR thẳng sang app khác qua bảng chia sẻ của máy. X24Pay.canSend: máy này làm được không.
   X24Pay.watch(ask, paid): hỏi tiền về chưa, 5 giây một lần và ngay khi khách quay lại từ app ngân hàng; trả hàm dừng.
   X24Pay.wait(kind, ref, code) / done(ref) / resume(): nhớ đơn đang chờ tiền ngoài trang. Máy hay tải lại trang lúc khách ở app ngân hàng,
     nên trang nào mở ra sau đó (x24-topbar.js gọi resume) cũng hỏi lại đơn và báo. done trả true đúng một lần cho mỗi đơn: nơi nhận true thì báo.
   X24Pay.paid(title, text): đóng mọi bảng đang mở, hiện bảng "đã nhận tiền" cho tới khi khách bấm Xong.
   p = {code, amount_vnd, transfer_content, qr:{m}, bank:{bank_name,account_no,holder}, dl:{ba,am,tn,bn}, xu_amount?, title?, file?} */
(function () {
  "use strict";
  /* lớp CSS x24pq: x24p đã là bảng tài khoản của js/x24-topbar.js, trùng tên thì vỡ hình */
  const UA = navigator.userAgent || "";
  const IOS = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1);
  const ANDROID = /Android/.test(UA);
  const MOBILE = IOS || ANDROID;
  const LAST = "x24_bank_app";
  const nX = n => Number(n || 0).toLocaleString("vi-VN");
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let appsCache = null;
  const saved = {};  // mã đơn đã có ảnh QR trong máy
  /* App Android Xanh24 Go! (WebView): kênh của app nằm ở trang ngoài cùng; ô chat Mai là khung bên trong */
  const GO = (() => { try { const t = window.top; return t.X24GoPort ? { port: t.X24GoPort, can: t.X24GoCan || {} } : null; } catch (e) { return null; } })();
  const goSend = m => GO.port.postMessage(JSON.stringify(m));
  const WV = ANDROID && /; wv\)|FBAN|FBAV|Zalo/i.test(UA);  // trình duyệt nhúng (Facebook, Zalo…): không tự tải tệp được
  const titleOf = p => p.title || "Nạp Xu Go!";
  const nameOf = p => `${p.file || "xanh24-nap-xu"}-${p.code || "qr"}.png`;

  function css() {
    if (document.getElementById("x24pay-css")) return;
    const s = document.createElement("style"); s.id = "x24pay-css";
    s.textContent = `.x24pq-bg{position:fixed;inset:0;z-index:2147483400;background:rgba(13,34,64,.55);display:flex;align-items:flex-end;justify-content:center}
.x24pq{background:#fff;color:#0d2240;width:100%;max-width:520px;max-height:86vh;border-radius:18px 18px 0 0;display:flex;flex-direction:column;font:15px/1.4 system-ui,-apple-system,sans-serif;box-shadow:0 -8px 30px rgba(0,0,0,.25)}
@media(min-width:600px){.x24pq-bg{align-items:center}.x24pq{border-radius:18px}}
.x24pq h3{margin:0;font-size:17px}.x24pq-hd{padding:14px 16px 8px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.x24pq-x{border:0;background:#eef2f7;border-radius:50%;width:32px;height:32px;font-size:18px;line-height:1;cursor:pointer;color:#0d2240}
.x24pq-sum{margin:0 16px 8px;padding:10px 12px;background:#f2f7ff;border-radius:12px;font-size:14px}.x24pq-sum b{color:#C2410C}
.x24pq .x24pq-q{box-sizing:border-box;background:#fff;color:#0d2240;margin:0 16px 8px;padding:10px 12px;border:1px solid #d7deea;border-radius:10px;font-size:16px;width:calc(100% - 32px)}
.x24pq-list{overflow:auto;padding:4px 10px 10px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.x24pq-app{border:1px solid #e3e8f0;background:#fff;border-radius:12px;padding:10px 4px;display:flex;flex-direction:column;align-items:center;gap:6px;cursor:pointer;color:#0d2240;font-size:12.5px;text-align:center;min-width:0}
.x24pq-app img,.x24pq-ic{width:42px;height:42px;border-radius:10px;object-fit:contain;background:#f4f6fa}
.x24pq-ic{display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;color:#1d4ed8}
.x24pq-app span{overflow-wrap:anywhere}.x24pq-app em{font-style:normal;font-size:11px;font-weight:700;color:#15803d;background:#dcfce7;border-radius:99px;padding:1px 7px}.x24pq-app.last{border-color:#16a34a;box-shadow:0 0 0 2px rgba(22,163,74,.18)}
.x24pq-ft{padding:10px 16px 16px;border-top:1px solid #eef2f7;font-size:13px;color:#51607a;display:flex;flex-direction:column;gap:8px}
.x24pq-ft button{border:1px solid #d7deea;background:#fff;border-radius:10px;padding:10px;font-size:14px;cursor:pointer;color:#0d2240}
.x24pq-ft button.p{background:#15803d;border-color:#15803d;color:#fff;font-weight:700}
.x24pq-ft a{color:#15803d;font-weight:700;text-align:center;padding:8px}
.x24pq-who{overflow:auto;padding:0 16px 16px}.x24pq-who p{color:#51607a}.x24pq-who>a{display:block;background:#15803d;color:#fff;border-radius:10px;padding:12px;text-align:center;font-weight:700;text-decoration:none}
.x24pq-who button{display:flex;align-items:center;gap:10px;width:100%;min-height:52px;border:0;border-top:1px solid #eef2f7;background:none;text-align:left;font:inherit;color:inherit;cursor:pointer}.x24pq-who span{flex:1;min-width:0}.x24pq-who small{display:block;color:#51607a}.x24pq-who em{font-style:normal;font-weight:700;color:#15803d}.x24pq-who button:disabled em{color:#51607a}
.x24pq-ok{padding:26px 20px 16px;text-align:center}.x24pq-ok i{display:flex;align-items:center;justify-content:center;width:64px;height:64px;margin:0 auto 12px;border-radius:50%;background:#15803d;color:#fff;font:700 34px/1 system-ui,sans-serif}.x24pq-ok h3{font-size:20px}.x24pq-ok p{margin:6px 0 0;color:#51607a}
.x24pq-img{display:block;max-width:100%;max-height:62vh;margin:0 auto 8px;border-radius:10px;-webkit-touch-callout:default}
.x24pq-toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483600;background:#0d2240;color:#fff;padding:10px 14px;border-radius:10px;font:14px system-ui,sans-serif;max-width:90vw;text-align:center}`;
    document.head.appendChild(s);
  }
  function toast(t) { const d = document.createElement("div"); d.className = "x24pq-toast"; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 4000); }
  function sheet(html) {
    css(); close();
    const bg = document.createElement("div"); bg.className = "x24pq-bg"; bg.id = "x24pq";
    bg.innerHTML = `<div class="x24pq" role="dialog" aria-modal="true">${html}</div>`;
    bg.addEventListener("click", e => { if (e.target === bg || e.target.closest(".x24pq-x")) close(); });
    document.body.appendChild(bg); return bg;
  }
  function close() { const o = document.getElementById("x24pq"); if (o) o.remove(); }

  /* Khách trả tiền ở app khác nên lúc tiền về trang này thường đang ẩn, bảng chọn app vẫn mở: phải hỏi lại ngay khi trang hiện ra
     và báo bằng bảng nằm trên cùng. ask() → Promise: có giá trị là xong (đã trả, đã huỷ), không thì chờ tiếp. Tối đa 15 phút trang mở. */
  function watch(ask, paid) {
    let on = true, busy = false, n = 0;
    const evs = [[document, "visibilitychange"], [window, "focus"], [window, "pageshow"]];
    const stop = () => { on = false; clearInterval(t); evs.forEach(([o, e]) => o.removeEventListener(e, look)); };
    const look = () => {
      if (!on || busy || document.hidden) return;
      busy = true;
      Promise.resolve().then(ask).then(r => { if (on && r) { stop(); paid(r); } }).catch(() => { /* mạng chập chờn: lần sau hỏi lại */ }).finally(() => { busy = false; });
    };
    const t = setInterval(() => { if (document.hidden) return; if (++n > 180) return stop(); look(); }, 5000);
    evs.forEach(([o, e]) => o.addEventListener(e, look));
    return stop;
  }
  const WAIT = "x24_pay_wait", DAY = 864e5;
  function waiting() { try { return JSON.parse(localStorage.getItem(WAIT) || "null"); } catch (e) { return null; } }
  function wait(kind, ref, code) { try { localStorage.setItem(WAIT, JSON.stringify({ kind, ref: String(ref), code: code || "", at: Date.now() })); } catch (e) { /* bỏ qua */ } }
  function done(ref) {
    const w = waiting(); if (!w || w.ref !== String(ref)) return false;
    try { localStorage.removeItem(WAIT); } catch (e) { /* bỏ qua */ }
    return true;
  }
  const xuText = n => `Đã cộng ${nX(n)} Xu Go! vào Túi Xu của bạn.`;
  let resumed = false;
  function resume() {
    if (resumed) return; resumed = true;
    /* "Quay về" trong app ngân hàng có khi mở trang ở trình duyệt khác: mã đơn đi theo địa chỉ quay về (link) */
    const u = new URL(location.href), m = /^(xu|ad)\.(\w{1,20})$/.exec(u.searchParams.get("x24_pay") || "");
    if (u.searchParams.has("x24_pay")) { u.searchParams.delete("x24_pay"); history.replaceState(history.state, "", u); }
    if (m && (waiting() || {}).ref !== m[2]) wait(m[1], m[2]);
    const w = waiting(), t = window.X24Auth ? window.X24Auth.token() : ""; if (!w || !t) return;
    const age = Date.now() - w.at; if (!(age < DAY)) return done(w.ref);
    const ask = () => fetch(w.kind === "ad" ? `/api/go/campaigns/${encodeURIComponent(w.ref)}` : `/api/xu/topup/${encodeURIComponent(w.ref)}?st=1`, { cache: "no-store", headers: { Authorization: "Bearer " + t } }).then(r => {
      if (r.status === 401 || r.status === 403 || r.status === 404) return { off: 1 };  // đơn của tài khoản khác
      if (!r.ok) throw new Error(r.status);
      return r.json().then(j => {
        if (w.kind !== "ad") return j.status !== "PENDING" && { off: j.status !== "PAID", title: "Thanh toán thành công", text: xuText(j.xu_amount) };
        const c = j.campaign, s = c.order_status;
        return s !== "pending_payment" && { off: s === "cancelled" || s === "refunded", title: "Đã nhận tiền", text: `Xanh24 đã nhận tiền đơn quảng cáo ${c.order ? c.order.code : ""}. Xem lịch phát trong Chiến dịch của tôi.` };
      });
    });
    const tell = r => { if (!done(w.ref) || r.off) return; paid(r.title, r.text); window.dispatchEvent(new CustomEvent("x24paid", { detail: { kind: w.kind, ref: w.ref } })); };
    if (age < 18e5) watch(ask, tell); else ask().then(r => { if (r) tell(r); }).catch(() => { /* lần mở trang sau hỏi lại */ });
  }
  function paid(title, text) {
    const bg = sheet(`<div class="x24pq-ok" role="status"><i aria-hidden="true">✓</i><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ""}</div><div class="x24pq-ft"><button type="button" class="p">Xong</button></div>`);
    const b = bg.querySelector(".p"); b.addEventListener("click", close); b.focus({ preventScroll: true });
  }

  /* Ảnh QR: vẽ lại mã (viền trắng đủ để app ngân hàng đọc) + số tiền, nội dung, tài khoản nhận */
  function canvasFor(p) {
    const m = p.qr.m, n = m.length, q = 4, W = 720, cell = Math.floor((W - 80) / (n + 2 * q)), size = cell * (n + 2 * q), x0 = (W - size) / 2;
    const lines = [`${nX(p.amount_vnd)}đ${p.xu_amount ? ` → ${nX(p.xu_amount)} Xu Go!` : ""}`, `Nội dung: ${p.transfer_content || p.code}`]
      .concat(p.bank ? [`${p.bank.bank_name} · ${p.bank.account_no}`, p.bank.holder || ""] : []).filter(Boolean);
    const cv = document.createElement("canvas"); cv.width = W; cv.height = 110 + size + 30 + lines.length * 44 + 40;
    const g = cv.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, cv.width, cv.height);
    g.fillStyle = "#0d2240"; g.font = "700 40px system-ui, sans-serif"; g.textAlign = "center"; g.fillText(titleOf(p) + " · Xanh24", W / 2, 70, W - 40);
    m.forEach((row, y) => { for (let x = 0; x < n; x++) if (row[x] === "1") g.fillRect(x0 + (x + q) * cell, 100 + (y + q) * cell, cell, cell); });
    g.font = "600 30px system-ui, sans-serif"; lines.forEach((t, i) => { g.fillStyle = i === 1 ? "#C2410C" : "#0d2240"; g.fillText(t, W / 2, 100 + size + 50 + i * 44, W - 40); });
    return cv;
  }
  function fileFrom(url, name) {  // dataURL → File, làm đồng bộ để giữ "lượt chạm" của khách (iOS đòi khi mở bảng chia sẻ)
    const b = atob(url.split(",")[1]), u = new Uint8Array(b.length);
    for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return new File([u], name, { type: "image/png" });
  }
  function showImage(url, name) {
    sheet(`<div class="x24pq-hd"><h3>Lưu ảnh QR</h3><button class="x24pq-x" aria-label="Đóng">×</button></div>
      <div style="padding:0 16px 8px;overflow:auto"><img class="x24pq-img" src="${url}" alt="Mã QR thanh toán">
      <p style="margin:0;font-size:14px">${IOS ? "Nhấn giữ vào ảnh → chọn <b>“Lưu vào Ảnh”</b>." : MOBILE ? "Nhấn giữ vào ảnh → chọn <b>Tải xuống / Lưu hình ảnh</b>." : ""}
      Sau đó mở app ngân hàng → <b>Quét QR</b> → chọn ảnh này trong thư viện.</p></div>
      <div class="x24pq-ft"><a href="${url}" download="${esc(name)}" style="text-align:center;color:#1d4ed8">Tải file ảnh</a></div>`);
  }
  function download(url, name) {
    const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  }
  function shareable(url, name) {
    try { const f = fileFrom(url, name); return navigator.canShare && navigator.canShare({ files: [f] }) ? f : null; } catch (e) { return null; }
  }
  /* Lưu mà không hỏi gì thêm. true: đã giao cho máy lưu; false: máy này không cho lưu thẳng (iPhone, trình duyệt nhúng) */
  function saveQuiet(p) {
    const name = nameOf(p), url = canvasFor(p).toDataURL("image/png");
    if (window.X24App) window.X24App.save(name, url);
    else if (GO) goSend({ k: "save", name, data: url });
    else if (ANDROID && !WV) download(url, name);
    else return false;
    saved[p.code] = 1; return true;
  }
  function saveQr(p) {
    if (!p || !p.qr || !p.qr.m) return;
    const name = nameOf(p), url = canvasFor(p).toDataURL("image/png");
    if (window.X24App) return window.X24App.save(name, url).then(ok => { if (ok) { saved[p.code] = 1; toast("Đã lưu ảnh QR vào Thư viện ảnh."); } else showImage(url, name); });
    if (GO) return saveQuiet(p);  // app tự báo "Đã lưu vào Thư viện ảnh"
    if (IOS) {
      const f = shareable(url, name);
      if (!f) return showImage(url, name);
      return navigator.share({ files: [f] })
        .then(() => { saved[p.code] = 1; toast("Nếu đã chọn “Lưu hình ảnh”, ảnh QR nằm trong app Ảnh."); })
        .catch(e => { if (!e || e.name !== "AbortError") showImage(url, name); });
    }
    if (WV) return showImage(url, name);
    download(url, name); saved[p.code] = 1;
    toast("Đã tải ảnh QR. Mở app ngân hàng → Quét QR → chọn ảnh này.");
  }
  /* Bảng chia sẻ của máy: trên iPhone trùng với nút Lưu ảnh nên không cần nút riêng */
  const canSend = !window.X24App && !IOS && (GO ? !!GO.can.img : ANDROID && !!navigator.canShare);
  function sendQr(p) {
    if (!p || !p.qr || !p.qr.m) return;
    const name = nameOf(p), url = canvasFor(p).toDataURL("image/png");
    if (GO) return goSend({ k: "shareimg", name, data: url });
    const f = shareable(url, name);
    if (!f) return saveQr(p);
    navigator.share({ files: [f] }).catch(e => { if (!e || e.name !== "AbortError") showImage(url, name); });
  }

  /* Nhờ người thân trả hộ: gửi đơn vào cuộc trò chuyện (server/pay_ask.py). p.ask = {kind: "ad" | "xu", ref} */
  const CARE = "/api/public/care/pay";
  function care(path, body) {
    const t = window.X24Auth ? window.X24Auth.token() : "";
    return fetch(CARE + path, { method: body ? "POST" : "GET", cache: "no-store", headers: { "Content-Type": "application/json", Authorization: "Bearer " + t }, body: body ? JSON.stringify(body) : undefined })
      .then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) throw new Error(j.error || "Có lỗi, bạn thử lại nhé."); return j; }));
  }
  function askFamily(p) {
    if (!p || !p.ask) return;
    const bg = sheet(`<div class="x24pq-hd"><h3>Nhờ ai trả hộ?</h3><button class="x24pq-x" aria-label="Đóng">×</button></div>
      <div class="x24pq-sum"><b>${nX(p.amount_vnd)}đ</b> · Đơn ${esc(p.code)}<br><small>Người nhận mở tin nhắn là có mã QR. Tiền vào thẳng tài khoản Xanh24.</small></div>
      <div class="x24pq-who"><p>Đang tải…</p></div>`);
    const box = bg.querySelector(".x24pq-who");
    care("/to").then(j => {
      const row = (k, x, sub) => `<button type="button" data-k="${k}" data-v="${x[k]}"><span><b>${esc(x.name)}</b>${sub ? `<small>${sub}</small>` : ""}</span><em>Gửi</em></button>`;
      box.innerHTML = j.friends.map(x => row("uid", x)).join("") + j.groups.map(x => row("room", x, "Nhóm")).join("")
        || `<p>Bạn chưa kết bạn với ai trên Xanh24. Kết bạn xong là gửi được mã này trong tin nhắn.</p><a href="/guest/?tab=kn" target="_top">Kết bạn, mời người thân</a>`;
    }).catch(e => { box.innerHTML = `<p>${esc(e.message)}</p>`; });
    box.addEventListener("click", ev => {
      const b = ev.target.closest("button[data-k]"); if (!b || b.disabled) return;
      const em = b.querySelector("em"); b.disabled = true; em.textContent = "Đang gửi…";
      care("", { kind: p.ask.kind, ref: p.ask.ref, [b.dataset.k]: +b.dataset.v })
        .then(j => { em.textContent = "Đã gửi"; if (!bg.querySelector(".x24pq-ft")) bg.firstElementChild.insertAdjacentHTML("beforeend", `<div class="x24pq-ft"><span>${p.ask.kind === "xu" ? "Người thân trả xong, Xu tự cộng vào Túi Xu của bạn." : "Người thân trả xong, trang này tự cập nhật."}</span><a href="/guest/?tab=kn&room=${+j.room}" target="_top">Mở cuộc trò chuyện</a></div>`); })
        .catch(e => { b.disabled = false; em.textContent = "Gửi"; toast(e.message); });
    });
  }

  function copy(t) {
    try { if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(t).catch(() => {}); } catch (e) { /* bỏ qua */ }
    try { const x = document.createElement("textarea"); x.value = t; x.style.cssText = "position:fixed;opacity:0"; document.body.appendChild(x); x.select(); document.execCommand("copy"); x.remove(); } catch (e) { /* bỏ qua */ }
    return Promise.resolve();
  }
  function loadApps() {
    if (appsCache) return Promise.resolve(appsCache);
    return fetch(`/api/public/bank-apps?os=${ANDROID ? "android" : "ios"}`).then(r => r.json())
      .then(j => (appsCache = { apps: j.apps || [], base: j.base || "https://dl.vietqr.io/pay" }));
  }
  function openApp(base, app, p) {
    const url = app.url || link(base, app.id, p);
    if (window.X24App) return window.X24App.link(url);
    const a = document.createElement("a"); a.href = url; a.target = "_top"; a.rel = "noopener";
    document.body.appendChild(a); a.click(); a.remove();
  }
  /* iPhone: Safari không cho lưu ảnh tự động, nên app không tự điền thì đi hai bước rõ ràng */
  function twoSteps(base, app, p) {
    const bg = sheet(`<div class="x24pq-hd"><h3>${esc(app.name)}: chọn ảnh QR trong app</h3><button class="x24pq-x" aria-label="Đóng">×</button></div>
      <div class="x24pq-sum">App này không nhận sẵn số tiền. Lưu ảnh QR trước, rồi trong app chọn <b>Quét QR</b> → biểu tượng <b>thư viện ảnh</b> → ảnh mới nhất.</div>
      <div class="x24pq-ft"><button type="button" data-1>1. Lưu ảnh QR</button><button type="button" class="p" data-2>2. Mở ${esc(app.name)}</button></div>`);
    bg.querySelector("[data-1]").addEventListener("click", () => saveQr(p));
    bg.querySelector("[data-2]").addEventListener("click", () => openApp(base, app, p));
  }
  function link(base, id, p) {
    const u = new URLSearchParams({ app: id });
    if (p.dl) Object.keys(p.dl).forEach(k => { if (p.dl[k]) u.set(k, p.dl[k]); });
    let back = location.href; try { back = window.top.location.href; } catch (e) { /* khác nguồn */ }
    const w = waiting();
    if (w && w.code === p.code) { try { const b = new URL(back); b.searchParams.set("x24_pay", w.kind + "." + w.ref); if (b.href.length <= 300) back = b.href; } catch (e) { /* bỏ qua */ } }
    u.set("url", back.slice(0, 300));
    return base + "?" + u.toString();
  }
  function payNow(p) {
    if (!p) return;
    const content = p.transfer_content || p.code || "";
    if (!MOBILE) {
      return toast("Trên máy tính: dùng app ngân hàng trên điện thoại quét mã QR, hoặc mở trang này trên điện thoại rồi bấm Thanh toán ngay.");
    }
    const last = (() => { try { return localStorage.getItem(LAST) || ""; } catch (e) { return ""; } })();
    const bg = sheet(`<div class="x24pq-hd"><h3>Chọn app ngân hàng / ví</h3><button class="x24pq-x" aria-label="Đóng">×</button></div>
      <div class="x24pq-sum">Chuyển <b>${nX(p.amount_vnd)}đ</b> · Nội dung <b>${esc(content)}</b>${p.bank && p.bank.bank_name ? `<br><small>Tới ${esc(p.bank.bank_name)} · ${esc(p.bank.account_no || "")}${p.bank.holder ? " · " + esc(p.bank.holder) : ""}</small>` : ""}</div>
      <input class="x24pq-q" type="search" placeholder="Tìm app (VD: BIDV, MB, Vietcombank…)" aria-label="Tìm app ngân hàng">
      <div class="x24pq-list"><p style="grid-column:1/-1;text-align:center;color:#51607a">Đang tải danh sách app…</p></div>
      <div class="x24pq-ft"><span>Bấm vào app bạn có trên máy. App ghi <b>Tự điền</b> mở sẵn số tiền và nội dung. App khác: chọn <b>Quét QR</b> → thư viện ảnh → ảnh QR mới nhất.</span>
      ${canSend ? '<button type="button" data-x24pq-send>📤 Gửi ảnh QR sang app khác</button>' : ""}
      <button type="button" data-x24pq-save>⬇️ Tải ảnh QR về máy</button></div>`);
    if (canSend) bg.querySelector("[data-x24pq-send]").addEventListener("click", () => sendQr(p));
    bg.querySelector("[data-x24pq-save]").addEventListener("click", () => saveQr(p));
    const list = bg.querySelector(".x24pq-list"), qi = bg.querySelector(".x24pq-q");
    let all = [], base = "";
    const auto = a => a.auto && !!p.dl;
    const draw = () => {
      const k = qi.value.trim().toLowerCase();
      const rows = all.filter(a => !k || (a.name + " " + a.bank + " " + a.id).toLowerCase().includes(k));
      list.innerHTML = rows.map(a => `<button type="button" class="x24pq-app${a.id === last ? " last" : ""}" data-app="${esc(a.id)}">${a.logo ? `<img src="${esc(a.logo)}" alt="" loading="lazy">` : `<i class="x24pq-ic">${esc(a.url ? a.name.slice(0, 4) : a.id.slice(0, 4).toUpperCase())}</i>`}<span>${esc(a.name)}</span>${auto(a) ? "<em>Tự điền</em>" : ""}</button>`).join("")
        || `<p style="grid-column:1/-1;text-align:center;color:#51607a">Không thấy app này. Bạn lưu ảnh QR rồi quét trong app nhé.</p>`;
    };
    qi.addEventListener("input", draw);
    list.addEventListener("click", e => {
      const b = e.target.closest("[data-app]"); if (!b) return;
      const id = b.dataset.app; try { localStorage.setItem(LAST, id); } catch (er) { /* bỏ qua */ }
      const app = all.find(x => x.id === id); if (!app) return;
      copy(content);
      if (auto(app)) { toast(`Đang mở ${app.name} với số tiền và nội dung điền sẵn…`); return openApp(base, app, p); }
      if (!saved[p.code] && !saveQuiet(p)) return twoSteps(base, app, p);
      toast(`Ảnh QR đã có trong máy. Trong ${app.name}: Quét QR → thư viện ảnh → ảnh mới nhất.`);
      setTimeout(() => openApp(base, app, p), 700);  // để máy kịp lưu ảnh trước khi chuyển app
    });
    loadApps().then(r => {
      base = r.base; all = r.apps.slice();
      const i = all.findIndex(a => a.id === last); if (i > 0) all.unshift(all.splice(i, 1)[0]);
      draw();
    }).catch(() => { list.innerHTML = `<p style="grid-column:1/-1;text-align:center;color:#b91c1c">Chưa tải được danh sách app. Bạn lưu ảnh QR rồi quét trong app ngân hàng nhé.</p>`; });
  }
  window.X24Pay = { payNow, saveQr, sendQr, canSend, askFamily, watch, wait, done, resume, paid, xuText, close, mobile: MOBILE, ios: IOS };
})();
