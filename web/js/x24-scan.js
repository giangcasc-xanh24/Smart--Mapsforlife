/* Máy quét QR / mã vạch cắm USB (hoặc Bluetooth) ở chế độ bàn phím: máy "gõ" nội dung mã rất nhanh rồi bấm Enter.
   Dùng chung cho kiosk (web/sb/kiosk.html) và trang thử /sb/quet-thu. Hướng dẫn: docs/MAY_QUET_QR.md
   - listen({on, enabled, slow}): nghe cả trang, không cần ô nhập. Phân biệt với người gõ bằng tốc độ phím.
   - classify(text): loại mã. Chỉ phân loại, không mở liên kết. */
(function () {
  "use strict";
  const MIN = 4, FAST = 60, SLOW = 140, GAP = 250; // ít nhất 4 ký tự; trung bình mỗi ký tự ≤ 60 ms; im 250 ms là hết mã
  const field = () => { const a = document.activeElement; return a && a.matches && a.matches("input,textarea") ? a : null; };

  function listen(o) {
    let buf = "", t0 = 0, last = 0, ime = false, timer = null, inp = null, snap = "";
    const max = o.slow ? SLOW : FAST, avg = () => buf.length > 1 ? (last - t0) / (buf.length - 1) : 1e9;
    const isScan = () => buf.length >= MIN && avg() <= max;
    const reset = () => { clearTimeout(timer); buf = ""; ime = false; inp = null; };
    function finish(end) {
      if (!isScan()) return reset();
      const r = {text: buf.trim(), end, ms: Math.round(last - t0), avg: Math.round(avg() * 10) / 10, ime: ime || /[^\x00-\x7f]/.test(buf) && /xanh24|ttps?:/i.test(buf)};
      // mã lọt vào ô đang nhập (ô hỏi Mai, ô tìm phòng): trả ô về như trước khi quét
      if (inp && inp.isConnected && inp.value !== snap) { inp.value = snap; inp.dispatchEvent(new Event("input", {bubbles: true})); }
      reset(); if (r.text) o.on(r);
    }
    document.addEventListener("keydown", e => {
      if (e.repeat || e.ctrlKey || e.metaKey || (o.enabled && !o.enabled())) return;
      const k = e.key, at = e.timeStamp;
      if (k === "Enter" || k === "Tab") {
        if (isScan()) { e.preventDefault(); e.stopPropagation(); finish(k); } // không để Enter bấm nhầm nút đang được chọn
        else reset();
        return;
      }
      if (k === "Backspace" && buf) { ime = true; buf = buf.slice(0, -1); return; } // bộ gõ tiếng Việt đang sửa chữ
      if (!k || k.length !== 1) return;
      if (buf && at - last > GAP) reset();
      if (!buf) { t0 = at; inp = field(); snap = inp ? inp.value : ""; }
      buf += k; last = at;
      if (inp ? isScan() : k === " ") e.preventDefault();
      clearTimeout(timer); timer = setTimeout(() => finish(""), GAP);
    }, true);
  }

  function classify(text) {
    const s = String(text || "").trim(), l = s.toLowerCase();
    let m;
    if (/x24-test-\d+$/i.test(s)) return {kind: "test"};
    if ((m = l.match(/(?:^|\D)(\d{1,10}\.\d{9,11}\.[0-9a-f]{20})\/?$/))) return {kind: "me", code: m[1]};
    if (/^ci-[0-9a-f]{4,6}$/i.test(s)) return {kind: "ci", code: s.toUpperCase()};
    if (/^\d{12}\|/.test(s)) return {kind: "cccd"};
    if (/^000201/.test(s)) return {kind: "pay"};
    if (/^wifi:/i.test(s)) return {kind: "wifi"};
    if (/(^|[^\d])\d{1,12}-\d{10}-\d{16}$/.test(s)) return {kind: "pass", code: s}; // mã ra vào của trung tâm điều hành (server/console.py PASS_RE)
    if (/^https?:\/\/(www\.)?xanh24\.com(\/|$)/i.test(s)) {
      m = l.match(/\/events\/(\d+)/);
      return m ? {kind: "event", id: m[1]} : {kind: "x24"};
    }
    if (/^https?:\/\//i.test(s)) return {kind: "url"};
    if (/^\d{8,14}$/.test(s)) return {kind: "barcode"};
    return {kind: "text"};
  }
  const NAME = {test: "Mã thử máy quét", me: "Mã của tôi (tài khoản Xanh24)", ci: "Mã check-in toà nhà", pass: "Mã ra vào toà nhà", cccd: "Mã trên CCCD", pay: "Mã thanh toán ngân hàng", wifi: "Mã Wi-Fi",
    event: "Sự kiện trên xanh24.com", x24: "Liên kết xanh24.com", url: "Liên kết ngoài", barcode: "Mã vạch sản phẩm", text: "Nội dung khác"};
  // Nội dung hiện khi thử: giấy tờ và mã tài khoản không hiện đủ
  const show = (text, kind) => kind === "cccd" ? "•••••••••••• (không hiện thông tin giấy tờ)" : kind === "me" ? text.replace(/[0-9a-f]{16}\/?$/i, "••••") : kind === "pass" ? text.replace(/\d{16}$/, "••••") : text.slice(0, 160);
  window.X24Scan = {listen, classify, NAME, show};
})();
