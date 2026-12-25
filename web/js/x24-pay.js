/* Xanh24 Go! — thanh toán đơn nạp Xu ngay trên điện thoại.
   X24Pay.payNow(p): bảng chọn app ngân hàng / ví có trên máy → mở app với số tiền + nội dung có sẵn (deeplink VietQR).
   X24Pay.saveQr(p): lưu ảnh QR. iPhone/Android: bảng chia sẻ của máy ("Lưu hình ảnh" → vào thư viện Ảnh);
   máy tính: tải file PNG. Không chia sẻ được thì hiện ảnh to để nhấn giữ → "Lưu vào Ảnh".
   p = đơn nạp từ /api/xu/topup: {code, amount_vnd, xu_amount, transfer_content, qr:{m}, bank:{...}, dl:{ba,am,tn,bn}} */
(function () {
  "use strict";
  const UA = navigator.userAgent || "";
  const IOS = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1);
  const ANDROID = /Android/.test(UA);
  const MOBILE = IOS || ANDROID;
  const LAST = "x24_bank_app";
  const nX = n => Number(n || 0).toLocaleString("vi-VN");
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let appsCache = null;

  function css() {
    if (document.getElementById("x24pay-css")) return;
    const s = document.createElement("style"); s.id = "x24pay-css";
    s.textContent = `.x24p-bg{position:fixed;inset:0;z-index:2147483000;background:rgba(13,34,64,.55);display:flex;align-items:flex-end;justify-content:center}
.x24p{background:#fff;color:#0d2240;width:100%;max-width:520px;max-height:86vh;border-radius:18px 18px 0 0;display:flex;flex-direction:column;font:15px/1.4 system-ui,-apple-system,sans-serif;box-shadow:0 -8px 30px rgba(0,0,0,.25)}
@media(min-width:600px){.x24p-bg{align-items:center}.x24p{border-radius:18px}}
.x24p h3{margin:0;font-size:17px}.x24p-hd{padding:14px 16px 8px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.x24p-x{border:0;background:#eef2f7;border-radius:50%;width:32px;height:32px;font-size:18px;line-height:1;cursor:pointer;color:#0d2240}
.x24p-sum{margin:0 16px 8px;padding:10px 12px;background:#f2f7ff;border-radius:12px;font-size:14px}.x24p-sum b{color:#C2410C}
.x24p-q{margin:0 16px 8px;padding:10px 12px;border:1px solid #d7deea;border-radius:10px;font-size:16px;width:auto}
.x24p-list{overflow:auto;padding:4px 10px 10px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.x24p-app{border:1px solid #e3e8f0;background:#fff;border-radius:12px;padding:10px 4px;display:flex;flex-direction:column;align-items:center;gap:6px;cursor:pointer;color:#0d2240;font-size:12.5px;text-align:center;min-width:0}
.x24p-app img,.x24p-ic{width:42px;height:42px;border-radius:10px;object-fit:contain;background:#f4f6fa}
.x24p-ic{display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;color:#1d4ed8}
.x24p-app span{overflow-wrap:anywhere}.x24p-app.last{border-color:#16a34a;box-shadow:0 0 0 2px rgba(22,163,74,.18)}
.x24p-ft{padding:10px 16px 16px;border-top:1px solid #eef2f7;font-size:13px;color:#51607a;display:flex;flex-direction:column;gap:8px}
.x24p-ft button{border:1px solid #d7deea;background:#fff;border-radius:10px;padding:10px;font-size:14px;cursor:pointer;color:#0d2240}
.x24p-img{display:block;max-width:100%;max-height:62vh;margin:0 auto 8px;border-radius:10px;-webkit-touch-callout:default}
.x24p-toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483600;background:#0d2240;color:#fff;padding:10px 14px;border-radius:10px;font:14px system-ui,sans-serif;max-width:90vw;text-align:center}`;
    document.head.appendChild(s);
  }
  function toast(t) { const d = document.createElement("div"); d.className = "x24p-toast"; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 4000); }
  function sheet(html) {
    css(); close();
    const bg = document.createElement("div"); bg.className = "x24p-bg"; bg.id = "x24p";
    bg.innerHTML = `<div class="x24p" role="dialog" aria-modal="true">${html}</div>`;
    bg.addEventListener("click", e => { if (e.target === bg || e.target.closest(".x24p-x")) close(); });
    document.body.appendChild(bg); return bg;
  }
  function close() { const o = document.getElementById("x24p"); if (o) o.remove(); }

  /* Ảnh QR: vẽ lại mã (viền trắng đủ để app ngân hàng đọc) + số tiền, nội dung, tài khoản nhận */
  function canvasFor(p) {
    const m = p.qr.m, n = m.length, q = 4, W = 720, cell = Math.floor((W - 80) / (n + 2 * q)), size = cell * (n + 2 * q), x0 = (W - size) / 2;
    const lines = [`${nX(p.amount_vnd)}đ → ${nX(p.xu_amount)} Xu Go!`, `Nội dung: ${p.transfer_content || p.code}`]
      .concat(p.bank ? [`${p.bank.bank_name} · ${p.bank.account_no}`, p.bank.holder || ""] : []).filter(Boolean);
    const cv = document.createElement("canvas"); cv.width = W; cv.height = 110 + size + 30 + lines.length * 44 + 40;
    const g = cv.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, cv.width, cv.height);
    g.fillStyle = "#0d2240"; g.font = "700 40px system-ui, sans-serif"; g.textAlign = "center"; g.fillText("Nạp Xu Go! · Xanh24", W / 2, 70);
    m.forEach((row, y) => { for (let x = 0; x < n; x++) if (row[x] === "1") g.fillRect(x0 + (x + q) * cell, 100 + (y + q) * cell, cell, cell); });
    g.font = "600 30px system-ui, sans-serif"; lines.forEach((t, i) => { g.fillStyle = i === 1 ? "#C2410C" : "#0d2240"; g.fillText(t, W / 2, 100 + size + 50 + i * 44); });
    return cv;
  }
  function fileFrom(url, name) {  // dataURL → File, làm đồng bộ để giữ "lượt chạm" của khách (iOS đòi khi mở bảng chia sẻ)
    const b = atob(url.split(",")[1]), u = new Uint8Array(b.length);
    for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return new File([u], name, { type: "image/png" });
  }
  function showImage(url, name) {
    sheet(`<div class="x24p-hd"><h3>Lưu ảnh QR</h3><button class="x24p-x" aria-label="Đóng">×</button></div>
      <div style="padding:0 16px 8px;overflow:auto"><img class="x24p-img" src="${url}" alt="Mã QR nạp Xu">
      <p style="margin:0;font-size:14px">${IOS ? "Nhấn giữ vào ảnh → chọn <b>“Lưu vào Ảnh”</b>." : MOBILE ? "Nhấn giữ vào ảnh → chọn <b>Tải xuống / Lưu hình ảnh</b>." : ""}
      Sau đó mở app ngân hàng → <b>Quét QR</b> → chọn ảnh này trong thư viện.</p></div>
      <div class="x24p-ft"><a href="${url}" download="${esc(name)}" style="text-align:center;color:#1d4ed8">Tải file ảnh</a></div>`);
  }
  function saveQr(p) {
    if (!p || !p.qr || !p.qr.m) return;
    const name = `xanh24-nap-xu-${p.code || "qr"}.png`, url = canvasFor(p).toDataURL("image/png");
    if (window.X24App) return window.X24App.save(name, url).then(ok => ok ? toast("Đã lưu ảnh QR vào Thư viện ảnh.") : showImage(url, name));
    if (MOBILE) {
      let f = null; try { f = fileFrom(url, name); } catch (e) { f = null; }
      if (f && navigator.canShare && navigator.canShare({ files: [f] })) {
        navigator.share({ files: [f], title: "Mã QR nạp Xu Go!" })
          .then(() => toast(IOS ? "Nếu đã chọn “Lưu hình ảnh”, ảnh QR nằm trong app Ảnh." : "Đã lưu / chia sẻ ảnh QR."))
          .catch(e => { if (!e || e.name !== "AbortError") showImage(url, name); });
        return;
      }
      return showImage(url, name);
    }
    const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    toast("Đã tải ảnh QR. Mở app ngân hàng → Quét QR → chọn ảnh này.");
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
  function link(base, id, p) {
    const u = new URLSearchParams({ app: id });
    if (p.dl) Object.keys(p.dl).forEach(k => { if (p.dl[k]) u.set(k, p.dl[k]); });
    let back = location.href; try { back = window.top.location.href; } catch (e) { /* khác nguồn */ }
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
    const bg = sheet(`<div class="x24p-hd"><h3>Chọn app ngân hàng / ví</h3><button class="x24p-x" aria-label="Đóng">×</button></div>
      <div class="x24p-sum">Chuyển <b>${nX(p.amount_vnd)}đ</b> · Nội dung <b>${esc(content)}</b>${p.bank && p.bank.bank_name ? `<br><small>Tới ${esc(p.bank.bank_name)} · ${esc(p.bank.account_no || "")}${p.bank.holder ? " · " + esc(p.bank.holder) : ""}</small>` : ""}</div>
      <input class="x24p-q" type="search" placeholder="Tìm app (VD: BIDV, MB, Vietcombank…)" aria-label="Tìm app ngân hàng">
      <div class="x24p-list"><p style="grid-column:1/-1;text-align:center;color:#51607a">Đang tải danh sách app…</p></div>
      <div class="x24p-ft"><span>Bấm vào app bạn có trên máy. App hỗ trợ sẽ mở sẵn số tiền và nội dung; app khác chỉ mở ra — khi đó <b>dán nội dung đã sao chép</b> hoặc quét ảnh QR.</span>
      <button type="button" data-x24p-save>⬇️ Lưu ảnh QR để quét trong app</button></div>`);
    bg.querySelector("[data-x24p-save]").addEventListener("click", () => saveQr(p));
    const list = bg.querySelector(".x24p-list"), qi = bg.querySelector(".x24p-q");
    let all = [], base = "";
    const draw = () => {
      const k = qi.value.trim().toLowerCase();
      const rows = all.filter(a => !k || (a.name + " " + a.bank + " " + a.id).toLowerCase().includes(k));
      list.innerHTML = rows.map(a => `<button type="button" class="x24p-app${a.id === last ? " last" : ""}" data-app="${esc(a.id)}">${a.logo ? `<img src="${esc(a.logo)}" alt="" loading="lazy">` : `<i class="x24p-ic">${esc(a.id.slice(0, 4).toUpperCase())}</i>`}<span>${esc(a.name)}</span></button>`).join("")
        || `<p style="grid-column:1/-1;text-align:center;color:#51607a">Không thấy app này. Bạn lưu ảnh QR rồi quét trong app nhé.</p>`;
    };
    qi.addEventListener("input", draw);
    list.addEventListener("click", e => {
      const b = e.target.closest("[data-app]"); if (!b) return;
      const id = b.dataset.app; try { localStorage.setItem(LAST, id); } catch (er) { /* bỏ qua */ }
      copy(content);
      toast(`Đã sao chép nội dung “${content}”. Đang mở app…`);
      if (window.X24App) return window.X24App.link(link(base, id, p));
      const a = document.createElement("a"); a.href = link(base, id, p); a.target = "_top"; a.rel = "noopener";
      document.body.appendChild(a); a.click(); a.remove();
    });
    loadApps().then(r => {
      base = r.base; all = r.apps.slice();
      const i = all.findIndex(a => a.id === last); if (i > 0) all.unshift(all.splice(i, 1)[0]);
      draw();
    }).catch(() => { list.innerHTML = `<p style="grid-column:1/-1;text-align:center;color:#b91c1c">Chưa tải được danh sách app. Bạn lưu ảnh QR rồi quét trong app ngân hàng nhé.</p>`; });
  }
  window.X24Pay = { payNow, saveQr, mobile: MOBILE, ios: IOS };
})();
