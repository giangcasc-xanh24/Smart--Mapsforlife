/* Trung tâm điều hành toà nhà: một trang cho ba vai trò (Ban quản lý, lễ tân, doanh nghiệp thuê). API: server/console.py */
"use strict";
const $ = (s, e) => (e || document).querySelector(s), $$ = (s, e) => [...(e || document).querySelectorAll(s)];
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const BASE = location.hostname.startsWith("console.") ? "" : "/console";
const KEY = "x24_console";
let TOKEN = null, ME = null, TIMER = null, SEQ = 0;
try { TOKEN = localStorage.getItem(KEY) || sessionStorage.getItem(KEY); } catch (e) {}

const IC = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M18 15c2 .8 3.2 2.5 3.5 5"/>',
  useradd: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5M19 8v6M16 11h6"/>',
  box: '<path d="m12 3 8.5 4.5v9L12 21l-8.5-4.5v-9zM3.5 7.5 12 12l8.5-4.5M12 12v9M7.7 5.3l8.5 4.5"/>',
  book: '<path d="M5 21V4a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v17M16 9h3a1 1 0 0 1 1 1v11M3 21h18M8.5 7h4M8.5 11h4M8.5 15h4"/>',
  ad: '<path d="M3 10v4a1 1 0 0 0 1 1h3l9 4V5L7 9H4a1 1 0 0 0-1 1zM7 15l1.5 5h2.5l-1.2-4M19.5 9.5a4 4 0 0 1 0 5"/>',
  kiosk: '<rect x="6" y="2" width="12" height="15" rx="2"/><path d="M12 17v4M8 21h8M10 14h4"/>',
  bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4"/>',
  mai: '<path d="m2 9 10-5 10 5-10 5zM6 11.5V16c1.5 1.7 3.5 2.5 6 2.5s4.5-.8 6-2.5v-4.5M22 9v6"/>',
  plan: '<path d="m12 3 8.5 4.5v9L12 21l-8.5-4.5v-9z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  chart: '<path d="M4 20V11M10 20V4M16 20v-7M21 20H3"/>',
  shield: '<path d="M12 3 4.5 6v5.5c0 4.5 3 8 7.5 9.5 4.5-1.5 7.5-5 7.5-9.5V6z"/><path d="M9 12l2.2 2.2L15 10"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
  desk: '<circle cx="12" cy="7" r="3.5"/><path d="M5 17c.5-3.5 3.5-5 7-5s6.5 1.5 7 5M3 17h18v4H3z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', ok: '<path d="M5 12.5 10 17l9-10"/>', no: '<path d="M6 6l12 12M18 6 6 18"/>',
  dl: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>', phone: '<path d="M6 3h3l2 5-2.5 1.5a12 12 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3C10.5 21 3 13.5 3 6a3 3 0 0 1 3-3z"/>',
  note: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 2.5h6v3H9zM9 13l2.2 2.2L15.5 11"/>', wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M6 12.7a9 9 0 0 1 12 0M9.2 16.3a4.3 4.3 0 0 1 5.6 0M12 20h.01"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>', qa: '<path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.6A8 8 0 1 1 21 12z"/><path d="M10 10a2 2 0 1 1 2.5 2c-.4.2-.5.5-.5 1M12 15.5h.01"/>',
  scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M7 12h10"/>', eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  gate: '<path d="M5 21V6M3 21h4M5 9l16-4M5 12l16-4M21 5v3"/>', print: '<path d="M7 9V3h10v6M7 18H4v-8h16v8h-3M7 14h10v7H7z"/>', brief: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V4h6v3M3 12h18"/>',
};
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${IC[n]}</svg>`;
const LOGO = '<a class="logo" href="/" aria-label="Về trang chủ Xanh24 Go!"><span>Xanh<em>24</em></span><i>GO!</i></a>', HOME = '<a class="home" href="/"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>Trang chủ</a>';

/* ---------- thời gian, số ---------- */
const TZ = {timeZone: "Asia/Ho_Chi_Minh"};
const hm = t => t ? new Date(t * 1000).toLocaleTimeString("vi-VN", {hour: "2-digit", minute: "2-digit", ...TZ}) : "";
const dm = t => t ? new Date(t * 1000).toLocaleDateString("vi-VN", {day: "2-digit", month: "2-digit", ...TZ}).replace("-", "/") : "";
const iso = (off = 0) => new Date(Date.now() + off * 864e5).toLocaleDateString("en-CA", TZ);
const at = t => !t ? "–" : (new Date(t * 1000).toLocaleDateString("en-CA", TZ) === iso() ? hm(t) : hm(t) + " " + dm(t));
const today = () => { const s = new Date().toLocaleDateString("vi-VN", {weekday: "long", day: "2-digit", month: "2-digit", year: "numeric", ...TZ}); return s[0].toUpperCase() + s.slice(1); };
const n = v => Number(v || 0).toLocaleString("vi-VN");
const ago = s => { s = Math.max(0, Math.round(s / 60)); return s < 1 ? "vừa xong" : s < 60 ? s + " phút" : s < 1440 ? Math.floor(s / 60) + " giờ " + (s % 60 ? s % 60 + " phút" : "") : Math.floor(s / 1440) + " ngày"; };
const now = () => Math.floor(Date.now() / 1000);

/* ---------- gọi máy chủ ---------- */
async function api(path, body, method) {
  const h = {}; if (TOKEN) h.Authorization = "Bearer " + TOKEN;
  let b = null; try { b = localStorage.getItem(KEY + "_b"); } catch (e) {}
  if (b) h["X-Building"] = b;
  if (body !== undefined) h["Content-Type"] = "application/json";
  let r;
  try { r = await fetch("/api/console/" + path, {method: method || (body !== undefined ? "POST" : "GET"), headers: h, body: body !== undefined ? JSON.stringify(body) : undefined}); }
  catch (e) { throw new Error("Mất kết nối mạng. Kiểm tra mạng rồi thử lại."); }
  if (path.endsWith(".pdf") || path.includes(".pdf?")) { if (r.ok) return r.blob(); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && ME) { signout(); }
  if (!r.ok) { const e = new Error(j.error || "Lỗi " + r.status); e.code = j.code; e.status = r.status; throw e; }
  return j;
}
function toast(m, bad) { const d = document.createElement("div"); d.textContent = m; if (bad) d.className = "e"; $("#toast").append(d); setTimeout(() => d.remove(), bad ? 6000 : 3500); }
const fail = e => toast(e.message, true);
function signout() { TOKEN = ME = null; if (COM.rd) COM.rd.cancel().catch(() => {}); try { localStorage.removeItem(KEY); sessionStorage.removeItem(KEY); } catch (e) {} clearInterval(TIMER); closeDlg(); login(); }

/* ---------- hộp thoại ---------- */
function dlg(html, onsubmit) {
  const d = $("#dlg"); d.innerHTML = html; if (!d.open) d.showModal();
  $$("[data-x]", d).forEach(b => b.onclick = closeDlg);
  const f = $("form", d);
  if (f && onsubmit) f.onsubmit = async ev => {
    ev.preventDefault(); const b = $("[type=submit]", f), er = $(".err", f); if (b.disabled) return; b.disabled = true; if (er) er.textContent = "";
    try { await onsubmit(Object.fromEntries(new FormData(f)), f); } catch (e) { if (er) er.textContent = e.message; else fail(e); } finally { b.disabled = false; }
  };
}
function closeDlg() { const d = $("#dlg"); if (d.open) d.close(); d.innerHTML = ""; }
const acts = (ok, cls = "g") => `<div class="err"></div><div class="ac"><button type="button" class="btn" data-x>Đóng</button><button type="submit" class="btn ${cls}">${ok}</button></div>`;
function ask(title, text, ok, fn, reason) {
  dlg(`<form><h2>${esc(title)}</h2><p class="mu">${esc(text)}</p>${reason ? `<label class="f">${esc(reason)}<textarea name="reason" maxlength="300"></textarea></label>` : ""}${acts(ok, "n")}</form>`, async d => { await fn(d); closeDlg(); reload(); });
}
const unitOpts = async () => { if (!ME.units) ME.units = (await api("directory")).items; return ME.units.slice().sort((a, b) => a.name.localeCompare(b.name, "vi")); };
const unitSel = (us, name = "unit", label = "Doanh nghiệp") => `<label class="f">${label}<select name="${name}" required><option value="">Chọn trong danh bạ</option>${us.map(u => `<option value="${esc(u.name)}">${esc(u.name)} · tầng ${esc(u.floor)}</option>`).join("")}</select></label>`;
const purSel = () => `<label class="f">Mục đích<select name="purpose">${Object.entries(ME.purposes).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>`;
const guestF = () => `<label class="f">Họ tên khách<input name="name" required minlength="2" maxlength="120" autocomplete="off"></label>
  <div class="two"><label class="f">Điện thoại<input name="phone" type="tel" inputmode="tel" autocomplete="off"></label><label class="f">Số người<input name="people" type="number" min="1" max="50" value="1"></label></div>`;

/* ---------- mã QR, thẻ giấy ---------- */
function qrSvg(rows, cls = "qr") {
  if (!rows) return ""; const s = rows.length; let p = "";
  rows.forEach((r, y) => [...r].forEach((c, x) => { if (+c) p += `M${x + 4} ${y + 4}h1v1h-1z`; }));
  return `<svg class="${cls}" viewBox="0 0 ${s + 8} ${s + 8}" shape-rendering="crispEdges" role="img" aria-label="Mã QR ra vào"><rect width="100%" height="100%" fill="#fff"/><path d="${p}" fill="#000"/></svg>`;
}
function passDlg(j, title) {
  const v = j.visit;
  dlg(`<div class="p" style="text-align:center"><h2>${esc(title)}</h2><p class="mu">${esc(v.name)} · ${esc(v.unit)}, tầng ${esc(v.floor)}</p>${v.status === "pending" ? '<p class="note" style="margin-top:14px">Đang chờ doanh nghiệp duyệt. Duyệt xong mã mới dùng được.</p>' : ""}
    ${qrSvg(j.qr)}<p><b style="font-size:24px">${esc(v.code)}</b><br><span class="mu">Dùng đến ${at(v.expires_at)}</span></p>
    <div class="ac" style="justify-content:center"><button class="btn" data-x>Đóng</button><button class="btn" id="cp">Chép link gửi khách</button>${v.status !== "pending" ? `<button class="btn g" id="pr">${ic("print")}In thẻ giấy</button>` : ""}</div></div>`);
  $("#cp").onclick = () => navigator.clipboard.writeText(j.pass_url).then(() => toast("Đã chép link mã QR")).catch(() => prompt("Link mã QR", j.pass_url));
  if ($("#pr")) $("#pr").onclick = () => badge(v.id);
}
async function badge(id) {
  try {
    const j = await api(`visits/${id}/badge`), v = j.visit, f = document.createElement("iframe");
    f.style.cssText = "position:fixed;width:0;height:0;border:0"; document.body.append(f);
    f.contentDocument.write(`<meta charset="utf-8"><title>Thẻ khách ${esc(v.code)}</title><style>@page{size:80mm 120mm;margin:5mm}body{font-family:"Be Vietnam Pro",Arial,sans-serif;text-align:center;margin:0}h1{font-size:19pt;margin:2mm 0 1mm;line-height:1.2}p{margin:1mm 0;font-size:11pt}svg{width:52mm}small{font-size:9pt}</style>
      <p><b>KHÁCH · ${esc(j.building)}</b></p><h1>${esc(v.name)}</h1><p>${esc(v.unit)}</p><p><b>Tầng ${esc(v.floor)}</b></p>${qrSvg(j.qr)}<p><b>${esc(v.code)}</b></p><small>Dùng đến ${hm(v.expires_at)} ${dm(v.expires_at)} · Quét khi vào và khi ra</small>`);
    f.contentDocument.close(); setTimeout(() => { f.contentWindow.focus(); f.contentWindow.print(); setTimeout(() => f.remove(), 60000); }, 250);
  } catch (e) { fail(e); }
}

/* ---------- máy quét QR cắm USB ----------
   Máy quét gõ nội dung mã như bàn phím rồi nhấn Enter. Trang nhận ra vì các phím cách nhau vài mili giây, người gõ không nhanh vậy.
   Không cần bấm vào ô nào trước. Chữ số đọc theo phím vật lý (e.code) để bộ gõ tiếng Việt không làm sai mã. */
const SC = {buf: "", t0: 0, last: 0, el: null, val: "", tm: 0, busy: false, mode: "auto", alt: "", test: null};
try { SC.mode = localStorage.getItem(KEY + "_scan") || "auto"; } catch (e) {}
const PASS_END = /\d+-\d{10}-\d{16}$/;
document.addEventListener("keydown", e => {
  if (!ME || ME.role === "tenant" || e.ctrlKey || e.metaKey) return;
  if (e.altKey) { const d = /^Numpad(\d)$/.exec(e.code || ""); if (d) SC.alt += d[1]; return; }  // máy quét gõ kiểu Alt + số
  const t = performance.now();
  if (e.key === "Enter" || e.key === "Tab") {
    if (SC.test && SC.buf) e.preventDefault();
    if (t - SC.last < 400 && (PASS_END.test(SC.buf) || (SC.buf.length >= 6 && (SC.last - SC.t0) / SC.buf.length < 45) || (SC.test && SC.buf))) { e.preventDefault(); e.stopPropagation(); fire(); }
    SC.buf = ""; return;
  }
  let c = "";
  const m = /^(?:Digit|Numpad)(\d)$/.exec(e.code || "");
  if (m && !e.shiftKey) c = m[1]; else if (e.code === "Minus" && !e.shiftKey) c = "-"; else if (e.code === "Slash" && !e.shiftKey) c = "/"; else if (e.key.length === 1) c = e.key;
  if (c) push(c, t);
}, true);
document.addEventListener("keyup", e => {
  if (e.key !== "Alt" || !SC.alt) return;
  const n = +SC.alt; SC.alt = ""; if (ME && ME.role !== "tenant" && n > 31 && n < 127) push(String.fromCharCode(n), performance.now());
}, true);
function push(c, t) {
  if (t - SC.last > 250) { SC.buf = ""; SC.t0 = t; SC.el = document.activeElement; SC.val = SC.el && "value" in SC.el ? SC.el.value : null; }
  SC.buf += c; SC.last = t; if (SC.test) SC.test(SC.buf, false);
  clearTimeout(SC.tm); SC.tm = setTimeout(() => { if (PASS_END.test(SC.buf) || (SC.test && SC.buf)) fire(); }, 280);  // máy quét không gửi Enter
}
function fire() {
  clearTimeout(SC.tm); const s = SC.buf; SC.buf = "";
  if (SC.el && SC.val != null) SC.el.value = SC.val;  // trả ô đang nhập về như trước khi quét
  got(s);
}
const got = s => SC.test ? SC.test(s, true) : scan(s);

/* Máy quét kiểu cổng COM (USB nối tiếp): Chrome / Edge trên máy tính đọc thẳng qua Web Serial, không cần cài phần mềm.
   Người dùng cho phép một lần, các lần mở trang sau tự nối lại. */
const COM = {port: null, rd: null, err: ""};
async function comOpen(port, baud = 9600) {
  if (COM.port) return;
  COM.port = port; COM.err = ""; let next = 0, rd = null, ready = false, buf = "", tm = 0;
  const end = () => {
    clearTimeout(tm); const raw = buf.replace(/[\r\n\t\0\x02\x03]/g, ""), s = raw.replace(/[^\x20-\x7e]/g, "").trim(); buf = "";
    if (raw && s.length < raw.length * .7) { next = baud === 9600 ? 115200 : 9600; rd.cancel().catch(() => {}); return; }  // chữ rác: sai tốc độ, thử tốc độ kia
    if (s.length >= 4 && ME && ME.role !== "tenant") got(s);
  };
  try {
    await port.open({baudRate: baud}); ready = true;
    try { await port.setSignals({dataTerminalReady: true, requestToSend: true}); } catch (e) {}
    barState(); const td = new TextDecoder("latin1"); rd = COM.rd = port.readable.getReader();
    for (;;) { const {value, done} = await rd.read(); if (done) break; buf += td.decode(value); clearTimeout(tm); if (/[\r\n]/.test(buf)) end(); else tm = setTimeout(end, 120); }
  } catch (e) { COM.err = ready ? "Mất kết nối với máy quét. Rút ra cắm lại rồi nối lại." : "Cổng đang được trang hoặc phần mềm khác dùng. Đóng chúng rồi nối lại."; }
  clearTimeout(tm);
  try { if (rd) rd.releaseLock(); } catch (e) {}
  try { await port.close(); } catch (e) {}
  COM.port = COM.rd = null;
  if (next) { toast("Đã đổi tốc độ đọc, bạn quét lại nhé"); return comOpen(port, next); }
  barState();
}
async function comAuto() { if (!("serial" in navigator) || COM.port) return; try { const [p] = await navigator.serial.getPorts(); if (p) comOpen(p); } catch (e) {} }
if ("serial" in navigator) navigator.serial.addEventListener("connect", () => { if (ME && ME.role !== "tenant") setTimeout(comAuto, 600); });
function barState() {
  const on = !!COM.port, away = !on && !document.hasFocus();
  $$("[data-sb]").forEach(b => { b.textContent = on ? "Đã nối máy quét (cổng COM)" : away ? "Bấm vào trang này để nhận máy quét" : "Sẵn sàng nhận máy quét"; b.style.color = away ? "#B4231A" : ""; });
  const x = $("#cst"); if (x) x.textContent = on ? "Đã nối cổng COM. Bạn quét thử một mã." : COM.err;
}
window.addEventListener("focus", barState); window.addEventListener("blur", barState);
function scanTest() {
  const can = "serial" in navigator;
  dlg(`<div class="p"><h2>Kiểm tra máy quét</h2><p class="mu">Quét một mã bất kỳ. Ở màn hình này hệ thống chỉ đọc thử, không ghi khách vào hay ra.</p>
    <div class="sec" id="tv" style="font-size:16px;word-break:break-all;letter-spacing:0">Chưa nhận được gì</div><p id="tn" style="margin-top:10px"></p>
    <p style="margin:18px 0 4px;font-weight:700">Máy kêu bíp mà ở trên không hiện gì?</p>
    <p class="mu">${can ? "Máy quét có thể đang ở chế độ cổng COM. Bấm “Nối cổng COM”, chọn dòng có chữ USB hoặc COM rồi bấm Kết nối." : "Trình duyệt này không đọc được máy quét kiểu cổng COM. Mở trang bằng Chrome hoặc Edge trên máy tính."} Hoặc quét mã “USB Keyboard” trong tờ hướng dẫn của máy để đổi sang chế độ bàn phím.</p>
    <p id="cst" style="margin-top:8px;font-weight:600"></p><div class="ac">${can ? '<button class="btn" id="cn">Nối cổng COM</button>' : ""}<button class="btn g" data-x>Xong</button></div></div>`);
  if (document.activeElement) document.activeElement.blur();
  barState();
  SC.test = (s, done) => {
    const v = $("#tv"); if (!v) return; v.textContent = s.slice(0, 200); if (!done) return;
    beep(true); $("#tn").innerHTML = /\d+-\d{10}-\d{16}/.test(s) ? "<b>Máy quét hoạt động tốt.</b> Đây là mã khách. Bấm Xong rồi quét lại để ghi." : `<b>Đã nhận ${s.length} ký tự.</b> Máy quét có tín hiệu, nhưng đây không phải mã khách của Xanh24.`;
  };
  $("#dlg").addEventListener("close", () => { SC.test = null; }, {once: true});
  if (can) $("#cn").onclick = async () => {
    try { const p = await navigator.serial.requestPort(); if (COM.port) toast("Máy quét đã được nối"); else comOpen(p); }
    catch (e) { const x = $("#cst"); if (x) x.textContent = "Chưa chọn cổng nào. Nếu bảng trống, máy quét không ở chế độ cổng COM."; }
  };
}
function beep(ok) {
  try { const A = beep.c || (beep.c = new (window.AudioContext || window.webkitAudioContext)()); (ok ? [[880, 0], [1320, .11]] : [[260, 0], [200, .2]]).forEach(([f, d]) => {
    const o = A.createOscillator(), v = A.createGain(); o.frequency.value = f; o.type = ok ? "sine" : "square"; v.gain.value = .12; o.connect(v).connect(A.destination); o.start(A.currentTime + d); o.stop(A.currentTime + d + (ok ? .1 : .18)); }); } catch (e) {}
}
async function scan(text) {
  if (SC.busy) return; SC.busy = true;
  let r; try { r = await api("scan", {qr: text, mode: SC.mode}); } catch (e) { r = {ok: false, reason: e.message}; } finally { SC.busy = false; }
  const v = r.visit, k = r.ok ? r.action : "no", el = $("#scan");
  beep(r.ok);
  el.innerHTML = `<div class="x k-${k}"><h2>${ic(r.ok ? "ok" : "no")}${k === "in" ? "ĐÃ GHI VÀO" : k === "out" ? "ĐÃ GHI RA" : "KHÔNG HỢP LỆ"}</h2><div>${v ? `<b>${esc(v.name)}</b>${esc(v.unit)} · tầng ${esc(v.floor)}${v.people > 1 ? ` · ${v.people} người` : ""}<br>` : ""}
    <span class="mu">${r.ok ? (r.again ? "Mã này vừa được ghi, không tính hai lần" : (k === "in" ? "Giờ vào " + hm(v.in_at) : `Giờ ra ${hm(v.out_at)} · ở lại ${v.out_at - v.in_at < 60 ? "dưới 1 phút" : ago(v.out_at - v.in_at)}`)) : esc(r.reason)}</span></div></div>`;
  el.classList.add("on"); clearTimeout(scan.t); scan.t = setTimeout(() => el.classList.remove("on"), r.ok ? 3500 : 6000);
  reload();
}
$("#scan").onclick = () => $("#scan").classList.remove("on");
const scanBar = () => `<div class="scb">${ic("scan")}<div class="sp"><b data-sb>Sẵn sàng nhận máy quét</b><span class="mu">Cắm máy quét vào cổng USB rồi quét mã của khách, hoặc gõ mã K-1234.</span></div><button type="button" class="btn s" id="stt">Kiểm tra máy quét</button>
  <form id="mc" style="display:flex;gap:8px"><input class="in" name="q" style="width:130px;margin:0;min-height:40px" placeholder="K-1234" aria-label="Mã khách" autocomplete="off"><button class="btn s" style="min-height:40px">Ghi</button></form>
  <div class="tabs" role="group" aria-label="Chế độ quét">${[["auto", "Tự động"], ["in", "Chỉ vào"], ["out", "Chỉ ra"]].map(([k, l]) => `<button data-sm="${k}" class="${SC.mode === k ? "on" : ""}">${l}</button>`).join("")}</div></div>`;
function bindScan() {
  $$("[data-sm]").forEach(b => b.onclick = () => { SC.mode = b.dataset.sm; try { localStorage.setItem(KEY + "_scan", SC.mode); } catch (e) {} $$("[data-sm]").forEach(x => x.classList.toggle("on", x === b)); });
  barState(); if ($("#stt")) $("#stt").onclick = scanTest;
  const f = $("#mc"); if (f) f.onsubmit = e => { e.preventDefault(); const q = f.q.value.trim(); if (q) { f.reset(); scan(q); } };
}

/* ---------- đăng nhập ---------- */
function login() {
  let role = "bql", otp = false, sent = false, id = "";
  const R = [["bql", "Quản trị toà nhà", "Ban quản lý, hành chính", "book"], ["letan", "Lễ tân / Bảo vệ", "Đón khách, kiểm soát", "desk"], ["tenant", "Doanh nghiệp thuê", "Mời và duyệt khách", "brief"]];
  const want = new URLSearchParams(location.search).get("vai-tro"); if (R.some(r => r[0] === want)) role = want;
  document.title = "Đăng nhập · Trung tâm điều hành Xanh24 Go!";
  const draw = () => {
    $("#app").innerHTML = `<div class="lg"><div class="pic"><div class="top">${LOGO}${HOME}</div><h1>Trung tâm điều hành<br>toà nhà</h1><p>Quản lý trạm, khách, giao hàng và quảng cáo trong toà nhà của bạn.</p>
      <ul><li>${ic("kiosk")}Theo dõi trạm tại sảnh theo thời gian thực</li><li>${ic("note")}Duyệt khách, giao hàng và quảng cáo</li><li>${ic("mai")}Huấn luyện trợ lý ảo Mai</li></ul></div>
    <div class="frm"><form id="lf"><h2>Đăng nhập</h2><p class="mu">Dành cho Ban quản lý, lễ tân và doanh nghiệp trong toà nhà.</p>
      <div style="font-weight:600;font-size:14px;margin-top:20px">Bạn là</div><div class="roles">${R.map(r => `<button type="button" data-r="${r[0]}" aria-pressed="${r[0] === role}">${ic(r[3])}${r[1]}<small>${r[2]}</small></button>`).join("")}</div>
      <label class="f">Email hoặc số điện thoại<input name="login" required autocomplete="username" value="${esc(id)}" ${sent ? "readonly" : ""}></label>
      ${otp ? (sent ? '<label class="f">Mã 6 số trong email<input name="code" required inputmode="numeric" maxlength="6" autocomplete="one-time-code"></label>' : "")
      : `<div class="pw"><label class="f">Mật khẩu<input name="password" type="password" required autocomplete="current-password"></label><button type="button" id="ey" aria-label="Hiện mật khẩu">${ic("eye")}</button></div>`}
      <div class="row"><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="remember" style="width:18px;height:18px"> Ghi nhớ đăng nhập</label>${otp ? "" : '<button type="button" class="lk" id="fg">Quên mật khẩu?</button>'}</div>
      <div class="err" id="le"></div><button class="btn g" type="submit">${otp && !sent ? "Gửi mã vào email" : "Đăng nhập"}</button>
      <div class="or">hoặc</div><button type="button" class="btn" id="ot">${otp ? "Đăng nhập bằng mật khẩu" : "Đăng nhập bằng mã OTP qua email"}</button>
      <p class="mu" style="text-align:center;margin-top:18px;font-size:14px">Chưa có tài khoản toà nhà? ${role === "bql" ? "Liên hệ Xanh24 để kích hoạt." : "Hỏi Ban quản lý toà nhà để được cấp."}</p></form></div></div>`;
    const f = $("#lf");
    $$("[data-r]").forEach(b => b.onclick = () => { role = b.dataset.r; id = f.login.value; draw(); });
    if ($("#ey")) $("#ey").onclick = () => { f.password.type = f.password.type === "password" ? "text" : "password"; };
    $("#ot").onclick = () => { id = f.login.value; otp = !otp; sent = false; draw(); };
    if ($("#fg")) $("#fg").onclick = () => { id = f.login.value; otp = true; draw(); toast("Nhận mã qua email để vào, rồi đặt mật khẩu mới"); };
    f.onsubmit = async ev => {
      ev.preventDefault(); const d = Object.fromEntries(new FormData(f)), b = $("[type=submit]", f), keep = !!d.remember; b.disabled = true; $("#le").textContent = "";
      try {
        if (otp && !sent) { const j = await api("otp", {login: d.login}); id = d.login; sent = true; draw(); toast(j.message); return; }
        const j = await api(otp ? "otp/login" : "login", {login: d.login, password: d.password, code: d.code, remember: keep});
        TOKEN = j.token; try { (keep ? localStorage : sessionStorage).setItem(KEY, TOKEN); } catch (e) {}
        await start(true);
      } catch (e) { const el = $("#le"); if (el) el.textContent = e.message; } finally { b.disabled = false; }
    };
  };
  draw();
}

/* ---------- khung trang + điều hướng ---------- */
const NAV = [["", "Tổng quan", "grid"], ["checkin", "Khách ra vào", "users"], ["delivery", "Giao hàng", "box"], ["directory", "Danh bạ toà nhà", "book"], ["ads", "Quảng cáo", "ad"], ["kiosks", "Trạm kiosk", "kiosk"], ["notice", "Thông báo", "bell"],
  ["mai", "Huấn luyện Mai", "mai"], ["plans", "Gói tính năng", "plan"], ["reports", "Báo cáo", "chart"], ["users", "Phân quyền", "shield"], ["settings", "Cài đặt", "gear"], ["front-desk", "Màn lễ tân", "desk"]];
const LETAN = ["front-desk", "checkin", "delivery", "directory"];
const path = () => location.pathname.replace(/\/+$/, "").slice(BASE.length).replace(/^\//, "");
const href = p => (BASE + "/" + p) || "/";
function go(p) { history.pushState(null, "", href(p)); route(); }
document.addEventListener("click", e => { const a = e.target.closest("a[data-go]"); if (a && !e.ctrlKey && !e.metaKey) { e.preventDefault(); go(a.dataset.go); } });
window.addEventListener("popstate", () => ME && route());
let PAGE = null;
function reload() { if (PAGE && PAGE.load) PAGE.load().catch(e => e.status !== 401 && fail(e)); }
function poll(ms) { clearInterval(TIMER); TIMER = setInterval(() => { if (!document.hidden && !$("#dlg").open && PAGE && PAGE.load) PAGE.load().catch(() => {}); }, ms); }
document.addEventListener("visibilitychange", () => { if (!document.hidden && ME && TIMER) reload(); });

const usrBtn = () => `<button class="usr" id="ub"><span class="av">${esc(ME.name.trim().split(" ").pop()[0] || "?")}</span><span>${esc(ME.name)}<small>${esc(ME.role_label)}</small></span></button>`;
function userMenu() {
  dlg(`<div class="p"><h2>${esc(ME.name)}</h2><p class="mu">${esc(ME.role_label)} · ${esc(ME.building.name)}</p><div class="ac" style="justify-content:flex-start">${ME.admin ? "" : '<button class="btn" id="cpw">Đổi mật khẩu</button>'}<button class="btn r" id="so">Đăng xuất</button><button class="btn" data-x>Đóng</button></div></div>`);
  $("#so").onclick = signout; if ($("#cpw")) $("#cpw").onclick = () => pwDlg();
}
function pwDlg(first) {
  dlg(`<form><h2>${first ? "Đặt mật khẩu của bạn" : "Đổi mật khẩu"}</h2><p class="mu">Tối thiểu 8 ký tự, có chữ hoa, chữ thường và chữ số.</p>${ME.otp ? "" : `<label class="f">${first ? "Mật khẩu tạm được cấp" : "Mật khẩu hiện tại"}<input type="password" name="old" required autocomplete="current-password"></label>`}
    <label class="f">Mật khẩu mới<input type="password" name="new" required minlength="8" autocomplete="new-password"></label>${acts("Lưu mật khẩu")}</form>`, async d => {
    const j = await api("password", d); TOKEN = j.token; try { (localStorage.getItem(KEY) ? localStorage : sessionStorage).setItem(KEY, TOKEN); } catch (e) {} ME.must_change = false; closeDlg(); toast("Đã đổi mật khẩu"); });
}
function searchBox(ph) { return `<div class="srch">${ic("search")}<input id="gs" type="search" placeholder="${ph}" aria-label="Tìm kiếm" autocomplete="off"><div class="res" id="gr"></div></div>`; }
function bindSearch() {
  const i = $("#gs"), o = $("#gr"); let t, k = 0; if (!i) return;
  i.oninput = () => { clearTimeout(t); const q = i.value.trim(); if (q.length < 2) { o.innerHTML = ""; return; } t = setTimeout(async () => {
    const my = ++k; let r; try { r = await api("search?q=" + encodeURIComponent(q)); } catch (e) { return; } if (my !== k) return;
    o.innerHTML = r.units.map((u, x) => `<button data-u="${x}">${esc(u.name)}<small>Doanh nghiệp · tầng ${esc(u.floor)}${u.phone ? " · " + esc(u.phone) : ""}</small></button>`).join("")
      + r.visits.map((v, x) => `<button data-v="${x}">${esc(v.name)} <span class="tag">${esc(v.code)}</span><small>${esc(v.status_text)} · ${esc(v.unit)} · ${dm(v.valid_from)}</small></button>`).join("")
      + r.notices.map(x => `<button data-n>${esc(x.title)}<small>Thông báo</small></button>`).join("") || '<div class="emp">Không tìm thấy</div>';
    const done = () => { o.innerHTML = ""; i.value = ""; };
    $$("[data-u]", o).forEach(b => b.onclick = () => { const u = r.units[+b.dataset.u]; done(); unitDlg(u); }); $$("[data-v]", o).forEach(b => b.onclick = () => { const v = r.visits[+b.dataset.v]; done(); visitDlg(v); });
    $$("[data-n]", o).forEach(b => b.onclick = () => { done(); go("notice"); }); }, 250); };
  i.onblur = () => setTimeout(() => { if (!o.contains(document.activeElement)) o.innerHTML = ""; }, 200);
}
function frame(cur) {
  const b = ME.building;
  if (ME.role === "bql" && cur !== "front-desk") {
    $("#app").innerHTML = `<div class="sh"><aside class="sd" id="sd">${LOGO}<small>Quản trị toà nhà</small>${HOME}<nav>${NAV.map(([p, l, i]) => `<a href="${href(p)}" data-go="${p}" data-p="${p}" class="${p === cur ? "on" : ""}">${ic(i)}${l}<b hidden></b></a>`).join("")}</nav><div style="height:16px"></div>
      <a class="mai" href="${href("mai")}" data-go="mai"><img src="/assets/home/mai-face.jpg" alt=""><span><b>Trợ lý ảo Mai</b><small>Dạy Mai trả lời khách</small></span></a></aside>
      <div style="min-width:0"><div class="tp"><button class="mn" id="mn" aria-label="Mở menu">${ic("menu")}</button><div class="bd"><span class="ic">${ic("book")}</span>${ME.buildings ? `<select id="bs" aria-label="Chọn toà nhà">${ME.buildings.map(x => `<option value="${esc(x.slug)}" ${x.slug === b.slug ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>` : `<span>${esc(b.name)}<small>${esc(b.address)}</small></span>`}</div>
      ${searchBox("Tìm doanh nghiệp, khách, thông báo")}<span class="sp"></span>${usrBtn()}</div><main id="pg"></main></div></div>`;
    $("#mn").onclick = e => { e.stopPropagation(); $("#sd").classList.add("on"); }; document.body.onclick = e => { const s = $("#sd"); if (s && s.classList.contains("on") && (!s.contains(e.target) || e.target.closest("a"))) s.classList.remove("on"); };
    if ($("#bs")) $("#bs").onchange = e => { localStorage.setItem(KEY + "_b", e.target.value); start(); };
  } else {
    const nav = ME.role === "letan" ? LETAN : ME.role === "bql" ? ["front-desk", ""] : [];
    $("#app").innerHTML = `<div class="fd"><header class="fdh"><div>${LOGO}</div>${HOME}<div class="pl">${ME.role === "tenant" ? esc(ME.unit) : "Lễ tân"}<small>${esc(b.name)}${ME.role === "tenant" && ME.floor ? " · tầng " + esc(ME.floor) : ""}</small></div>${ME.role === "tenant" ? '<span class="sp"></span>' : searchBox("Tìm doanh nghiệp, khách, số nội bộ") + '<span class="sp"></span>'}
      <div class="ck num"><span id="ck"></span><small>${today()}</small></div>${usrBtn()}</header><main>${nav.length ? `<div class="tabs" style="margin-bottom:16px">${nav.map(p => { const x = NAV.find(y => y[0] === p); return `<a class="btn ${p === cur ? "n" : ""}" href="${href(p)}" data-go="${p}">${ic(x[2])}${p === "front-desk" ? "Quầy lễ tân" : x[1]}</a>`; }).join("")}</div>` : ""}<div id="pg"></div></main></div>`;
    const tick = () => { const c = $("#ck"); if (c) c.textContent = hm(now()); }; tick(); clearInterval(frame.t); frame.t = setInterval(tick, 5000);
  }
  $("#ub").onclick = userMenu; bindSearch();
}
function badgeNav(m) { Object.entries(m).forEach(([p, v]) => { const b = $(`[data-p="${p}"] b`); if (b) { b.hidden = !v; b.textContent = v; } }); }

async function route() {
  let p = path(); clearInterval(TIMER); TIMER = null; PAGE = null;
  if (p === "login") { p = ""; history.replaceState(null, "", href("")); }
  if (p === "live") p = "checkin/live";
  if (ME.role === "tenant" && p !== "tenant/visitors") { p = "tenant/visitors"; history.replaceState(null, "", href(p)); }
  if (ME.role === "letan" && !LETAN.includes(p) && p !== "checkin/live") { p = "front-desk"; history.replaceState(null, "", href(p)); }
  if (ME.role === "bql" && p === "tenant/visitors") p = "checkin";
  const base = p.split("/")[0] === "checkin" ? "checkin" : p, my = ++SEQ;
  frame(base); window.scrollTo(0, 0);
  const nm = p === "tenant/visitors" ? "Khách của doanh nghiệp" : (NAV.find(x => x[0] === base) || [, "Tổng quan"])[1];
  document.title = nm + " · Xanh24 Go!";
  const el = $("#pg"); el.innerHTML = '<div class="emp">Đang tải…</div>';
  try { await PAGES[base === "" ? "home" : base](el, p); }
  catch (e) { if (my === SEQ && ME) el.innerHTML = `<div class="hd"><h1>${esc(nm)}</h1></div><div class="note">${esc(e.message)}</div>`; }
}
const head = (t, s, btns = "") => `<div class="hd"><div><h1>${t}</h1><p>${s}</p></div><span class="sp"></span>${btns}</div>`;
const listOr = (a, f, e) => a.length ? a.map(f).join("") : `<div class="emp">${e}</div>`;
const mount = async (load, ms) => { const seq = SEQ; PAGE = {load: async () => { if (seq === SEQ) await load(); }}; await load(); if (ms && seq === SEQ) poll(ms); };
/* Cập nhật tại chỗ, bỏ qua kết quả về muộn của trang trước. */
const guard = seq => seq === SEQ;

/* ---------- biểu đồ cột đôi theo giờ ---------- */
const C1 = "#15924A", C2 = "#3B82F6";
function hours(el, a, b) {
  const has = i => a[i] || b[i]; let lo = 7, hi = 18; for (let i = 0; i < 24; i++) if (has(i)) { lo = Math.min(lo, i); hi = Math.max(hi, i); }
  const W = Math.max(320, Math.min(760, el.clientWidth || 760)), H = 230, L = 34, B = 26, T = 18, m = Math.max(4, ...a, ...b), st = Math.ceil(m / 4), top = st * 4, k = hi - lo + 1, step = (W - L) / k, y = v => T + (H - T - B) * (1 - v / top), bw = Math.min(18, step * .34), pk = a.indexOf(Math.max(...a));
  const bar = (x, v, c) => v ? `<path d="M${x} ${H - B}V${y(v) + 4}q0-4 4-4h${bw - 8}q4 0 4 4V${H - B}z" fill="${c}"/>` : "";
  let s = ""; for (let i = 0; i <= 4; i++) s += `<line x1="${L}" x2="${W}" y1="${y(st * i)}" y2="${y(st * i)}" stroke="#E1E7F0"/><text x="${L - 8}" y="${y(st * i) + 4}" text-anchor="end">${st * i}</text>`;
  for (let i = lo; i <= hi; i++) { const x = L + (i - lo) * step, c = x + step / 2; s += bar(c - bw - 1, a[i], C1) + bar(c + 1, b[i], C2) + `<text x="${c}" y="${H - 7}" text-anchor="middle">${W < 500 && (i - lo) % 2 ? "" : i + "h"}</text>` + (i === pk && a[i] ? `<text class="v" x="${c - bw / 2 - 1}" y="${y(a[i]) - 5}" text-anchor="middle">${a[i]}</text>` : "") + `<rect class="hit" data-h="${i}" x="${x}" y="${T}" width="${step}" height="${H - T - B}" fill="transparent"/>`; }
  el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Khách đến theo giờ, hôm nay so với hôm qua">${s}</svg><div class="tip"></div></div><details style="margin-top:8px"><summary class="mu" style="cursor:pointer;font-size:14px">Xem dạng bảng</summary><div class="tw"><table><tr><th>Giờ</th>${Array.from({length: k}, (_, i) => `<th>${lo + i}h</th>`).join("")}</tr>
    <tr><td>Hôm nay</td>${a.slice(lo, hi + 1).map(v => `<td>${v}</td>`).join("")}</tr><tr><td>Hôm qua</td>${b.slice(lo, hi + 1).map(v => `<td>${v}</td>`).join("")}</tr></table></div></details>`;
  const tip = $(".tip", el), sv = $("svg", el);
  $$(".hit", el).forEach(r => { r.onmousemove = () => { const i = +r.dataset.h, q = sv.clientWidth / W; tip.style.display = "block"; tip.style.left = Math.max(70, Math.min(sv.clientWidth - 70, (L + (i - lo + .5) * step) * q)) + "px"; tip.style.top = Math.max(44, y(Math.max(a[i], b[i])) * q - 6) + "px"; tip.innerHTML = `<b>${i}h–${i + 1}h</b><br>Hôm nay ${a[i]} · Hôm qua ${b[i]}`; }; r.onmouseleave = () => tip.style.display = "none"; });
}

/* ---------- việc cần xử lý ---------- */
const TK = {call: ["phone", "r", "Khẩn"], visit: ["users", "g", "Chờ duyệt"], late: ["box", "o", "Ưu tiên xử lý"], delivery: ["box", "o", ""], kiosk: ["wifi", "r", "Cần kiểm tra"], long: ["clock", "o", "Kiểm tra"], ads: ["ad", "v", "Cho ý kiến"], mai: ["qa", "c", "Duyệt câu trả lời"]};
const TGO = {visit: "checkin", late: "delivery", kiosk: "kiosks", long: "checkin/live", ads: "ads", mai: "mai", call: "front-desk"};
async function act(url, msg, body = {}) { try { const j = await api(url, body); toast(msg); reload(); return j; } catch (e) { fail(e); reload(); } }

/* ---------- lượt khách ---------- */
const ST = {pending: "o", issued: "b", inside: "g", out: "", expired: "", rejected: "r", revoked: "r"};
const stTag = v => `<span class="tag ${v.auto_closed ? "o" : ST[v.status]}">${esc(v.auto_closed ? "Chưa checkout" : v.status_text)}</span>`;
function visitBtns(v, desk) {
  const b = (a, l, c = "") => `<button class="btn s ${c}" data-va="${a}" data-id="${v.id}">${l}</button>`;
  if (v.status === "pending") return b("approve", "Duyệt", "g") + b("reject", "Từ chối", "r");
  if (v.status === "issued") return (desk ? b("in", "Ghi vào", "g") : "") + b("qr", "Mã QR");
  if (v.status === "inside") return desk ? b("out", "Ghi ra", "n") : "";
  return "";
}
function bindVisits(root, items) {
  $$("[data-va]", root).forEach(b => b.onclick = e => { e.stopPropagation(); visitDo(items.find(v => v.id === +b.dataset.id), b.dataset.va); });
  $$("[data-vd]", root).forEach(b => b.onclick = () => visitDlg(items.find(v => v.id === +b.dataset.vd)));
}
async function visitDo(v, a) {
  if (a === "qr") { try { passDlg(await api(`visits/${v.id}/badge`), "Mã QR ra vào"); } catch (e) { fail(e); } return; }
  if (a === "reject") return ask("Từ chối khách", `${v.name} sẽ thấy lý do trên điện thoại và không vào được.`, "Từ chối", d => api(`visits/${v.id}/reject`, d), "Lý do");
  if (a === "revoke") return ask("Thu hồi mã", `Mã của ${v.name} hết hiệu lực ngay.`, "Thu hồi", d => api(`visits/${v.id}/revoke`, d));
  await act(`visits/${v.id}/${a}`, {approve: "Đã duyệt, khách có mã QR", in: "Đã ghi vào", out: "Đã ghi ra", extend: "Đã gia hạn tới hết ngày mai"}[a]);
}
function visitDlg(v) {
  const desk = ME.role !== "tenant", row = (k, x) => x ? `<tr><td class="mu" style="padding-left:0;width:130px">${k}</td><td>${x}</td></tr>` : "";
  dlg(`<div class="p"><h2>${esc(v.name)}</h2><p>${stTag(v)} <span class="tag">${esc(v.code)}</span></p><table style="margin-top:12px">${row("Đến gặp", `${esc(v.unit)}, tầng ${esc(v.floor)}`)}${row("Mục đích", esc(v.purpose))}${row("Số người", v.people)}${row("Điện thoại", v.phone && `<span id="ph">${esc(v.phone)}</span> <button class="lk" id="rv">Xem số</button>`)}${row("Ghi chú", esc(v.note))}${row("Đăng ký", `${at(v.created_at)} · ${esc(v.source)}`)}
    ${row("Vào", v.in_at && `${at(v.in_at)} · ${esc(v.in_gate)}`)}${row("Ra", v.out_at && `${at(v.out_at)}${v.auto_closed ? " · hệ thống tự đóng" : " · " + esc(v.out_gate)}`)}${row("Dùng đến", ["issued", "pending", "inside"].includes(v.status) && at(v.expires_at))}${row("Người duyệt", esc(v.decided_by))}${row("Lý do", esc(v.reason))}</table>
    <div class="ac">${["issued", "inside"].includes(v.status) && desk ? '<button class="btn" data-a="extend">Gia hạn 1 ngày</button>' : ""}${["issued", "pending"].includes(v.status) ? '<button class="btn r" data-a="revoke">Thu hồi mã</button>' : ""}${v.status === "issued" ? '<button class="btn" data-a="qr">Mã QR</button>' : ""}${desk && v.status === "issued" ? '<button class="btn g" data-a="in">Ghi vào</button>' : ""}${desk && v.status === "inside" ? '<button class="btn n" data-a="out">Ghi ra</button>' : ""}<button class="btn" data-x>Đóng</button></div></div>`);
  if ($("#rv")) $("#rv").onclick = async () => { try { $("#ph").textContent = (await api(`visits/${v.id}/reveal`, {})).phone; $("#rv").remove(); toast("Lượt xem số điện thoại đã ghi vào nhật ký"); } catch (e) { fail(e); } };
  $$("[data-a]", $("#dlg")).forEach(b => b.onclick = () => { closeDlg(); visitDo(v, b.dataset.a); });
}
async function newVisit() {
  let us; try { us = await unitOpts(); } catch (e) { return fail(e); }
  dlg(`<form><h2>Khách đến</h2><p class="mu">Đăng ký nhanh tại quầy, in thẻ hoặc gửi mã QR cho khách.</p>${guestF()}${unitSel(us, "unit", "Đến gặp")}${purSel()}<label class="f">Ghi chú<input name="note" maxlength="200"></label><label class="chk"><input type="checkbox" name="enter" ${ME.config.approval ? "" : "checked"}> Cho vào ngay (ghi giờ vào)</label>${acts("Đăng ký khách")}</form>`,
    async d => { const j = await api("visits", {...d, enter: !!d.enter}); passDlg(j, "Đã đăng ký khách"); reload(); });
}
function visitTable(items, desk) {
  return items.length ? `<div class="tw"><table><thead><tr><th>Khách</th><th>${ME.role === "tenant" ? "Mục đích" : "Đến gặp"}</th><th>Vào</th><th>Ra</th><th>Trạng thái</th><th></th></tr></thead><tbody>${items.map(v => `<tr><td><button class="lk" style="padding:0;text-align:left;white-space:normal" data-vd="${v.id}">${esc(v.name)}</button><small>${esc(v.code)}${v.phone ? " · " + esc(v.phone) : ""}${v.people > 1 ? ` · ${v.people} người` : ""}</small></td><td>${ME.role === "tenant" ? esc(v.purpose) : `${esc(v.unit)}<small>Tầng ${esc(v.floor)} · ${esc(v.purpose)}</small>`}</td>
    <td class="num">${v.in_at ? at(v.in_at) : v.valid_from > now() ? "Hẹn " + dm(v.valid_from) : "–"}</td><td class="num">${v.auto_closed ? "–" : at(v.out_at)}</td><td>${stTag(v)}</td><td><div class="a">${visitBtns(v, desk)}</div></td></tr>`).join("")}</tbody></table></div>` : '<div class="emp">Chưa có khách nào ở mục này</div>';
}

/* ---------- giao hàng ---------- */
async function newDelivery() {
  let us; try { us = await unitOpts(); } catch (e) { return fail(e); }
  dlg(`<form><h2>Nhận hàng tại quầy</h2>${unitSel(us, "receiver", "Giao cho")}<div class="two"><label class="f">Người giao / hãng<input name="shipper_name" maxlength="60"></label><label class="f">Mã đơn<input name="order_code" maxlength="40"></label></div><label class="f">Ghi chú (kệ để hàng, loại hàng)<input name="note" maxlength="120"></label>${acts("Lưu", "o")}</form>`,
    async d => { const j = await api("deliveries", d); closeDlg(); toast(`Đã nhận hàng, mã ${j.code}`); reload(); });
}
async function notifyUnit(id, unit) {
  try { const j = await api(`deliveries/${id}/notify`, {}); if (j.sent) toast(`Đã gửi email cho ${unit}`); else { const u = (await unitOpts()).find(x => x.name === unit); if (u) unitDlg(u, "Doanh nghiệp chưa có email trong hệ thống. Bạn gọi giúp:"); else toast("Doanh nghiệp chưa có email trong hệ thống", true); } } catch (e) { fail(e); }
}
function unitDlg(u, msg) {
  dlg(`<div class="p"><h2>${esc(u.name)}</h2><p class="mu">Tầng ${esc(u.floor)}${u.contact ? " · " + esc(u.contact) : ""}${u.hours ? "<br>" + esc(u.hours) : ""}</p>${msg ? `<p style="margin-top:12px">${esc(msg)}</p>` : ""}${u.phone ? `<div class="sec">${esc(u.phone)}</div>` : '<p class="note" style="margin-top:14px">Chưa có số điện thoại. Tạo tài khoản cho doanh nghiệp ở mục Phân quyền là có số liên hệ.</p>'}<div class="ac"><button class="btn" data-x>Đóng</button>${u.phone ? `<a class="btn g" href="tel:${esc(u.phone.replace(/[^\d+]/g, ""))}">${ic("phone")}Gọi</a>` : ""}</div></div>`);
}
async function callDlg() {
  let us; try { us = await unitOpts(); } catch (e) { return fail(e); }
  dlg(`<div class="p"><h2>Gọi doanh nghiệp</h2><input class="in" id="cq" placeholder="Gõ tên doanh nghiệp" autocomplete="off"><div id="cl" style="margin:12px -24px 0;max-height:46vh;overflow:auto"></div><div class="ac"><button class="btn" data-x>Đóng</button></div></div>`);
  const nz = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase(), draw = () => { const k = nz($("#cq").value); $("#cl").innerHTML = listOr(us.filter(u => nz(u.name).includes(k)), u => `<button class="li" data-c="${us.indexOf(u)}"><span class="m"><b>${esc(u.name)}</b><small>Tầng ${esc(u.floor)}</small></span><span class="mu">${esc(u.phone) || "chưa có số"}</span></button>`, "Không tìm thấy"); $$("[data-c]").forEach(b => b.onclick = () => unitDlg(us[+b.dataset.c])); };
  $("#cq").oninput = draw; draw();
}
function handoverDlg() {
  dlg(`<form><h2>Bàn giao ca</h2><p class="mu">Ca sau thấy ngay trên màn hình lễ tân.</p><label class="f">Nội dung<textarea name="body" required maxlength="1500" placeholder="VD: Còn 2 kiện hàng ở kệ A1. Khách hẹn 9:00 gặp VIMC Lines."></textarea></label>${acts("Lưu bàn giao", "n")}<div id="ho"></div></form>`, async d => { await api("handover", d); closeDlg(); toast("Đã lưu bàn giao ca"); reload(); });
  api("handover").then(j => { const h = $("#ho"); if (h && j.items.length) h.innerHTML = `<h3 style="margin:18px 0 8px;font-size:16px">Trước đó</h3>` + j.items.slice(0, 5).map(x => `<div class="quote" style="margin-bottom:8px">${esc(x.body)}<br><small class="mu">${esc(x.author)} · ${esc(x.shift)} ${at(x.at)}</small></div>`).join(""); }).catch(() => {});
}
async function pdf(from, to, btn) {
  if (btn) btn.disabled = true;
  try { const b = await api(`report.pdf?from=${from}&to=${to}`), a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = `bao-cao-${ME.building.slug}-${from}${to !== from ? "_" + to : ""}.pdf`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); toast("Đã tải báo cáo PDF"); } catch (e) { fail(e); } finally { if (btn) btn.disabled = false; }
}
function noticeDlg() {
  dlg(`<form><h2>Đăng thông báo</h2><p class="mu">Hiện trên mọi trạm kiosk của toà nhà.</p><label class="f">Tiêu đề<input name="title" required maxlength="140" placeholder="VD: Bảo trì thang máy số 2"></label><label class="f">Nội dung<textarea name="body" maxlength="800"></textarea></label>
    <div class="two"><label class="f">Bắt đầu (để trống: ngay)<input type="datetime-local" name="start_at"></label><label class="f">Kết thúc<input type="datetime-local" name="end_at" required></label></div><label class="chk"><input type="checkbox" name="level" value="warning"> Đánh dấu cần lưu ý</label>${acts("Đăng", "o")}</form>`,
    async d => { const ts = v => v ? v + ":00+07:00" : null; await api("notices", {...d, start_at: ts(d.start_at), end_at: ts(d.end_at)}); closeDlg(); toast("Đã đăng thông báo"); if (path() === "notice" || path() === "") reload(); else go("notice"); });
}
const KS = {online: ["g", "Đang hoạt động"], offline: ["r", "Mất kết nối"], off: ["", "Tắt theo lịch"], new: ["o", "Chưa ghép nối"]};
const kTag = k => `<span class="tag ${KS[k.status][0]}">${KS[k.status][1]}</span>`;
const mailNote = (j, email) => ({sent: `Đã gửi tên đăng nhập, mật khẩu tạm và vai trò tới ${email}. Nếu chưa thấy thư, kiểm tra mục Thư rác.`, no_email: "Tài khoản chưa có email nên chưa gửi thư. Mật khẩu tạm chỉ hiện một lần, bạn gửi riêng cho người dùng.", off: "Máy chủ chưa cấu hình gửi email. Mật khẩu tạm chỉ hiện một lần, bạn gửi riêng cho người dùng."})[j.mail] || `Chưa gửi được thư tới ${email}. Mật khẩu tạm chỉ hiện một lần, bạn gửi riêng cho người dùng.`;
const secret = (title, text, v) => { dlg(`<div class="p"><h2>${esc(title)}</h2><p class="mu">${esc(text)}</p><div class="sec">${esc(v)}</div><div class="ac"><button class="btn" id="cp">Chép</button><button class="btn g" data-x>Xong</button></div></div>`); $("#cp").onclick = () => navigator.clipboard.writeText(v).then(() => toast("Đã chép")).catch(() => {}); };

/* ================================================================ các trang */
const PAGES = {
  async home(el) {
    const seq = SEQ; let first = true;
    await mount(async () => {
      const d = await api("overview"); if (!guard(seq)) return;
      const k = d.kiosks, on = k.filter(x => x.status === "online" || x.status === "off").length, v = d.visitors, diff = v.yesterday_same ? Math.round((v.today - v.yesterday_same) * 100 / v.yesterday_same) : null, a = d.ads, rv = a.revenue;
      badgeNav({checkin: v.pending, delivery: d.deliveries.open, ads: a.counts.pending, mai: 0, kiosks: k.filter(x => x.status === "offline").length});
      const open = $("details", el) && $("details", el).open;
      el.innerHTML = head("Tổng quan điều hành", `${today()} · ${esc(ME.building.name)}`, `<button class="btn" id="px">${ic("dl")}Xuất báo cáo PDF</button><button class="btn o" id="nn">${ic("bell")}Đăng thông báo</button><a class="btn g" href="${href("ads")}" data-go="ads">${ic("ok")}Xem quảng cáo</a>`)
        + (ME.on.sb ? "" : '<div class="note">Thông báo, giao hàng và bật / tắt tính năng chưa chạy: máy chủ cần thêm XANH24_SB=1.</div>')
        + `<div class="k4"><a class="k" href="${href("checkin/live")}" data-go="checkin/live"><span class="ic g">${ic("users")}</span><span><span class="t">Khách trong toà nhà</span><b class="num">${n(v.inside)}</b><small>${v.pending ? v.pending + " khách chờ duyệt" : "Không có khách chờ duyệt"}</small></span></a>
        <a class="k" href="${href("checkin")}" data-go="checkin"><span class="ic">${ic("gate")}</span><span><span class="t">Khách hôm nay</span><b class="num">${n(v.today)}</b><small>${diff == null ? "Hôm qua cùng giờ chưa có khách" : `${diff > 0 ? "+" : ""}${diff}% so với hôm qua cùng giờ`}</small></span></a>
        <a class="k" href="${href("delivery")}" data-go="delivery"><span class="ic o">${ic("box")}</span><span><span class="t">Giao hàng chờ nhận</span><b class="num">${n(d.deliveries.open)}</b><small>${d.deliveries.late ? d.deliveries.late + " đơn quá 30 phút" : "Không có đơn quá 30 phút"}</small></span></a>
        <a class="k" href="${href("kiosks")}" data-go="kiosks"><span class="ic ${on === k.length ? "g" : "r"}">${ic("kiosk")}</span><span><span class="t">Trạm có kết nối</span><b class="num">${on}/${k.length}</b><small>${on === k.length ? "Tất cả bình thường" : k.length - on + " trạm cần kiểm tra"}</small></span></a></div>
        <div class="cols"><div><section class="card"><div class="h"><h2>Việc cần xử lý</h2>${d.tasks.length ? `<span class="tag o">${d.tasks.length}</span>` : ""}</div><div>${listOr(d.tasks.slice(0, 7), t => { const x = TK[t.kind]; return `<a class="li" href="${href(TGO[t.kind])}" data-go="${TGO[t.kind]}"><span class="ic ${x[1]}">${ic(x[0])}</span><span class="m"><b>${esc(t.title)}</b><small>${esc(t.sub)}${t.at ? " · " + ago(d.server_time - t.at) : ""}</small></span><span class="tag ${x[1]}">${x[2]}</span></a>`; }, "Không có việc nào đang chờ")}</div></section>
        <section class="card"><div class="h"><h2>Khách đến theo giờ</h2><span class="sp"></span><span class="lgd"><span><i style="background:${C1}"></i>Hôm nay</span><span><i style="background:${C2}"></i>Hôm qua</span></span></div><div class="b" id="hc"></div></section></div>
        <div><section class="card"><div class="h"><h2>Khách trực tiếp</h2><span class="sp"></span><a class="lk" href="${href("checkin/live")}" data-go="checkin/live">Xem tất cả</a></div>${feed(d.events.slice(0, 5))}</section>
        <section class="card"><div class="h"><h2>Tình trạng trạm</h2></div>${listOr(k, x => `<div class="li"><span class="m"><b>${esc(x.name)}</b><small>${esc(x.place)}${x.status === "offline" ? " · lần cuối " + at(x.last_seen) : ""}</small></span>${kTag(x)}</div>`, "Chưa khai báo trạm")}</section>
        <section class="card"><div class="h"><h2>Quảng cáo tháng này</h2></div><div class="b">${!a.available ? '<p class="mu">Tạm thời không đọc được dữ liệu quảng cáo.</p>' : ""}${rv ? `<p class="mu">Doanh số trên màn của toà nhà</p><p style="font-size:26px;font-weight:800" class="num">${n(rv.month)} đ</p><p class="mu">Tháng trước ${n(rv.prev)} đ${rv.expected ? ` · đang chờ duyệt ${n(rv.expected)} đ` : ""}</p>` : ""}<p style="margin-top:8px"><b>${n(a.counts.live)}</b> đang chạy · <b>${n(a.counts.pending)}</b> chờ ý kiến · <b>${n(a.counts.scheduled)}</b> đã lên lịch</p>${a.plays != null ? `<p class="mu">${n(a.plays)} lượt phát từ đầu tháng</p>` : ""}</div></section>
        <section class="card"><div class="h"><h2>Thông báo đang phát</h2><span class="sp"></span><a class="lk" href="${href("notice")}" data-go="notice">Quản lý</a></div>${listOr(d.notices, x => `<div class="li"><span class="m"><b>${esc(x.title)}</b><small>${x.end_at ? "Đến " + at(x.end_at) : "Không hẹn giờ kết thúc"}</small></span><span class="tag ${x.live ? "b" : ""}">${x.live ? "Đang phát" : "Hẹn giờ"}</span></div>`, "Chưa có thông báo nào")}</section></div></div>`;
      hours($("#hc"), v.hours, v.hours_prev); if (open) $("details", el).open = true;
      $("#px").onclick = e => pdf(iso(), iso(), e.currentTarget); $("#nn").onclick = noticeDlg; first = false;
    }, 8000);
  },

  async checkin(el, p) {
    const desk = ME.role !== "tenant", seq = SEQ; let scope = p === "checkin/live" ? "inside" : "today", q = "", f = iso(-6), t = iso(), items = [];
    const T = [["today", "Hôm nay"], ["inside", "Đang trong toà nhà"], ["pending", "Chờ duyệt"], ["upcoming", "Sắp tới"], ["history", "Lịch sử"]];
    el.innerHTML = head("Khách ra vào", "Quét mã, ghi vào, ghi ra và xem lại lịch sử", `<button class="btn g" id="nv">${ic("useradd")}Khách đến</button>`) + scanBar()
      + `<div class="cols"><section class="card"><div class="h" style="flex-wrap:wrap"><div class="tabs" id="tb"></div><span class="sp"></span><input class="in" id="vq" style="width:220px;margin:0;min-height:40px" placeholder="Tên, mã, doanh nghiệp" aria-label="Lọc danh sách"></div><div class="h" id="rg" hidden><label>Từ <input class="in" style="display:inline-block;width:auto;margin:0;min-height:40px" type="date" id="df"></label><label>đến <input class="in" style="display:inline-block;width:auto;margin:0;min-height:40px" type="date" id="dt"></label>${ME.role === "bql" ? `<button class="btn s" id="px">${ic("dl")}Xuất PDF</button>` : ""}</div><div id="ls"></div></section>
        <section class="card"><div class="h"><h2>Trực tiếp</h2></div><div id="fe"></div></section></div>`;
    const tabs = () => { $("#tb").innerHTML = T.map(([k, l]) => `<button data-s="${k}" class="${k === scope ? "on" : ""}">${l}</button>`).join(""); $("#rg").hidden = scope !== "history"; $$("[data-s]").forEach(b => b.onclick = () => { scope = b.dataset.s; tabs(); reload(); }); };
    tabs(); bindScan(); $("#nv").onclick = newVisit; $("#df").value = f; $("#dt").value = t;
    let w; $("#vq").oninput = e => { q = e.target.value; clearTimeout(w); w = setTimeout(reload, 250); };
    $("#df").onchange = $("#dt").onchange = () => { f = $("#df").value || f; t = $("#dt").value || t; reload(); };
    if ($("#px")) $("#px").onclick = e => pdf(f, t, e.currentTarget);
    await mount(async () => {
      const [a, b] = await Promise.all([api(`visits?scope=${scope}&q=${encodeURIComponent(q)}&from=${f}&to=${t}`), api("live")]); if (!guard(seq)) return;
      items = a.items; $("#ls").innerHTML = visitTable(items, desk); bindVisits($("#ls"), items); $("#fe").innerHTML = feed(b.events);
    }, 3000);
  },

  async "front-desk"(el) {
    const seq = SEQ;
    el.innerHTML = `<div class="big"><button class="g" id="b1">${ic("useradd")}<span>Khách đến<small>Đăng ký khách vào toà nhà</small></span></button><button class="o" id="b2">${ic("box")}<span>Giao hàng<small>Nhận hàng tại quầy</small></span></button><button class="b" id="b3">${ic("phone")}<span>Gọi doanh nghiệp<small>Tra số liên hệ nhanh</small></span></button><button class="n" id="b4">${ic("note")}<span>Bàn giao ca<small>Ghi chú cho ca sau</small></span></button></div>${scanBar()}
      <div class="cols"><section class="card"><div class="h"><h2>Việc đang chờ xử lý</h2><span id="tc"></span><span class="sp"></span><small class="mu" id="up"></small></div><div id="tk"></div></section><div><section class="card"><div class="h"><h2>Khách trực tiếp</h2><span class="sp"></span><span class="tag g" id="ins"></span></div><div id="fe"></div></section><section class="card"><div class="h"><h2>Bàn giao ca trước</h2></div><div class="b" id="ho"></div></section></div></div>`;
    $("#b1").onclick = newVisit; $("#b2").onclick = () => ME.on.sb ? newDelivery() : toast("Giao hàng chưa bật trên máy chủ (XANH24_SB=1)", true); $("#b3").onclick = callDlg; $("#b4").onclick = handoverDlg; bindScan();
    let calls = null;
    await mount(async () => {
      const d = await api("live?desk=1"); if (!guard(seq)) return;
      const T = d.tasks, ids = T.filter(t => t.kind === "call").map(t => t.id); if (calls && ids.some(i => !calls.includes(i))) beep(false); calls = ids;
      $("#tc").innerHTML = T.length ? `<span class="tag r">${T.length} việc</span>` : ""; $("#up").textContent = "Cập nhật " + hm(d.server_time); $("#ins").textContent = d.counts.inside + " khách trong toà nhà";
      $("#tk").innerHTML = listOr(T, t => { const x = TK[t.kind], w = d.server_time - (t.at || d.server_time);
        const b = t.kind === "call" ? `<button class="btn g" data-cd="${t.id}">${ic("ok")}Tôi tới hỗ trợ</button>` : t.kind === "visit" ? `<button class="btn g" data-va="approve" data-id="${t.id}">${ic("ok")}Duyệt</button><button class="btn r" data-va="reject" data-id="${t.id}">Từ chối</button>` : t.kind === "delivery" ? `<button class="btn ol" data-dn="${t.id}" data-u="${esc(t.unit)}">Báo doanh nghiệp</button><button class="btn g" data-dr="${t.id}">Đã nhận</button>` : t.kind === "long" ? `<a class="btn" href="${href("checkin/live")}" data-go="checkin/live">Xem danh sách</a>` : "";
        return `<div class="li"><span class="ic ${x[1]}">${ic(x[0])}</span><span class="m"><b>${esc(t.title)}</b><small>${esc(t.sub)}</small><span class="tag ${t.p === 0 ? "r" : t.p === 1 ? "o" : ""}" style="margin-top:6px">${t.kind === "call" ? "Khẩn · " : ""}${t.kind === "call" ? "gọi " + (w < 60 ? "vừa xong" : ago(w) + " trước") : "Chờ " + (w < 60 ? "dưới 1 phút" : ago(w))}</span></span><span class="a">${b}</span></div>`; }, "Không có việc nào đang chờ. Bạn nghỉ tay một chút nhé.");
      $$("[data-cd]").forEach(b => b.onclick = () => act(`calls/${b.dataset.cd}/done`, "Đã nhận hỗ trợ khách")); $$("[data-dn]").forEach(b => b.onclick = () => notifyUnit(b.dataset.dn, b.dataset.u)); $$("[data-dr]").forEach(b => b.onclick = () => act(`deliveries/${b.dataset.dr}/received`, "Đã giao hàng cho doanh nghiệp"));
      bindVisits($("#tk"), T.filter(t => t.kind === "visit").map(t => ({id: t.id, name: t.title.replace(/^Khách /, "").split(" chờ duyệt")[0]})));
      $("#fe").innerHTML = feed(d.events.slice(0, 7)); const h = d.handover[0]; $("#ho").innerHTML = h ? `<div class="quote">${esc(h.body)}</div><p class="mu" style="margin-top:8px">${esc(h.author)} · ${esc(h.shift)} ${at(h.at)}</p>` : '<p class="mu">Chưa có ghi chú bàn giao.</p>';
    }, 3000);
  },

  async "tenant/visitors"(el) {
    const seq = SEQ; let items = [];
    el.innerHTML = head("Khách của doanh nghiệp", "Mời khách trước, duyệt khách đang chờ ở sảnh", `<a class="btn" href="/partner/?building=${esc(ME.building.slug)}&src=console">${ic("ad")}Đặt quảng cáo</a><button class="btn g" id="iv">${ic("useradd")}Mời khách</button>`) + '<section class="card"><div class="h"><h2>Chờ bạn duyệt</h2></div><div id="pn"></div></section><section class="card"><div class="h"><h2>Hôm nay</h2></div><div id="ls"></div></section><section class="card"><div class="h"><h2>Sắp tới</h2></div><div id="nx"></div></section>';
    $("#iv").onclick = () => dlg(`<form><h2>Mời khách</h2><p class="mu">Khách nhận link có mã QR, tới toà nhà quét là vào.</p>${guestF()}<label class="f">Ngày hẹn<input type="date" name="day" value="${iso()}" min="${iso()}" max="${iso(60)}" required></label>${purSel()}<label class="f">Ghi chú<input name="note" maxlength="200" placeholder="VD: phòng họp 902"></label>${acts("Tạo lời mời")}</form>`, async d => { passDlg(await api("visits", d), "Đã tạo lời mời"); reload(); });
    await mount(async () => {
      const [a, b] = await Promise.all([api("visits?scope=today"), api("visits?scope=upcoming")]); if (!guard(seq)) return; items = [...a.items, ...b.items];
      $("#pn").innerHTML = listOr(a.items.filter(v => v.status === "pending"), v => `<div class="li"><span class="ic g">${ic("users")}</span><span class="m"><b>${esc(v.name)}</b><small>${esc(v.purpose)} · ${v.people} người · đăng ký ${at(v.created_at)}${v.note ? " · " + esc(v.note) : ""}</small></span><span class="a">${visitBtns(v)}</span></div>`, "Không có khách nào chờ duyệt");
      $("#ls").innerHTML = visitTable(a.items.filter(v => v.status !== "pending")); $("#nx").innerHTML = visitTable(b.items); bindVisits(el, items);
    }, 5000);
  },

  async delivery(el) {
    const seq = SEQ;
    el.innerHTML = head("Giao hàng", "Hàng gửi tại sảnh trong 3 ngày gần nhất", `<button class="btn o" id="nd">${ic("box")}Nhận hàng</button>`) + '<section class="card"><div id="ls"></div></section>'; $("#nd").onclick = newDelivery;
    await mount(async () => {
      const d = await api("deliveries"); if (!guard(seq)) return;
      $("#ls").innerHTML = d.items.length ? `<div class="tw"><table><thead><tr><th>Đơn</th><th>Giao cho</th><th>Nhận lúc</th><th>Trạng thái</th><th></th></tr></thead><tbody>${d.items.map(v => `<tr><td><b>${esc(v.code)}</b><small>${esc(v.shipper_name)}${v.order_code ? " · " + esc(v.order_code) : ""}</small></td><td>${esc(v.receiver)}<small>${v.receiver_floor ? "Tầng " + esc(v.receiver_floor) + " · " : ""}${esc(v.note)}</small></td><td class="num">${at(v.created_at)}</td><td><span class="tag ${v.open ? (v.wait >= 1800 ? "r" : "o") : "g"}">${v.open ? "Chờ " + ago(v.wait) : esc(v.status_text)}</span></td><td><div class="a">${v.open ? `<button class="btn s ol" data-dn="${v.id}" data-u="${esc(v.receiver)}">Báo</button><button class="btn s g" data-dr="${v.id}">Đã nhận</button><button class="btn s" data-dc="${v.id}">Đóng đơn</button>` : ""}</div></td></tr>`).join("")}</tbody></table></div>` : '<div class="emp">Chưa có đơn nào</div>';
      $$("[data-dn]").forEach(b => b.onclick = () => notifyUnit(b.dataset.dn, b.dataset.u)); $$("[data-dr]").forEach(b => b.onclick = () => act(`deliveries/${b.dataset.dr}/received`, "Đã ghi nhận")); $$("[data-dc]").forEach(b => b.onclick = () => ask("Đóng đơn", "Đơn được đóng mà không ghi là đã nhận.", "Đóng đơn", () => api(`deliveries/${b.dataset.dc}/closed`, {})));
    }, 8000);
  },

  async directory(el) {
    const us = await unitOpts();
    el.innerHTML = head("Danh bạ toà nhà", `${us.length} doanh nghiệp. Cần sửa danh bạ, bạn báo Xanh24.`) + `<section class="card"><div class="h"><input class="in" id="dq" style="margin:0;max-width:360px" placeholder="Lọc theo tên hoặc tầng" aria-label="Lọc danh bạ"></div><div id="ls"></div></section>`;
    const nz = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase(), draw = () => { const k = nz($("#dq").value); $("#ls").innerHTML = listOr(us.filter(u => nz(u.name + " tang " + u.floor).includes(k)), u => `<button class="li" data-c="${us.indexOf(u)}"><span class="m"><b>${esc(u.name)}</b><small>Tầng ${esc(u.floor)}${u.cat ? " · " + esc(u.cat) : ""}</small></span><span class="mu">${esc(u.phone)}</span>${u.account ? '<span class="tag g">Có tài khoản</span>' : ""}</button>`, "Không tìm thấy"); $$("[data-c]").forEach(b => b.onclick = () => unitDlg(us[+b.dataset.c])); };
    $("#dq").oninput = draw; draw();
  },

  async ads(el) {
    const seq = SEQ;
    await mount(async () => {
      const d = await api("ads"); if (!guard(seq)) return; const P = d.items.filter(x => x.status === "in_review"), L = d.items.filter(x => x.status !== "in_review"), S = {scheduled: ["b", "Đã lên lịch"], live: ["g", "Đang phát"], ended: ["", "Đã xong"]};
      el.innerHTML = head("Quảng cáo", "Nội dung phát trên màn hình trong toà nhà") + (d.available ? "" : '<div class="note">Tạm thời không đọc được danh sách chiến dịch của đối tác.</div>') + (d.revenue ? `<div class="k4"><div class="k"><span><span class="t">Doanh số tháng này</span><b class="num">${n(d.revenue.month)} đ</b><small>Phần của màn trong toà nhà</small></span></div><div class="k"><span><span class="t">Tháng trước</span><b class="num">${n(d.revenue.prev)} đ</b></span></div><div class="k"><span><span class="t">Đang chờ duyệt</span><b class="num">${n(d.revenue.expected)} đ</b></span></div><div class="k"><span><span class="t">Lượt phát tháng này</span><b class="num">${d.plays == null ? "–" : n(d.plays)}</b></span></div></div>` : "")
        + `<div class="note b">Bạn cho ý kiến, Xanh24 duyệt cuối cùng và báo lại khách. Đề nghị không phát cần ghi lý do.</div><section class="card"><div class="h"><h2>Chờ duyệt</h2><span class="tag o">${P.length}</span></div>${listOr(P, x => `<div class="li">${x.image ? `<img src="${esc(x.image)}" alt="" style="width:76px;height:96px;object-fit:cover;border-radius:10px">` : `<span class="ic v">${ic("ad")}</span>`}<span class="m"><b>${esc(x.name)}</b><small>${esc(x.company)}${x.text ? " · " + esc(x.text) : ""}</small><small>${esc(x.screens.join(", "))} · ${esc(x.starts_on)} đến ${esc(x.ends_on)} · ${x.dur_sec} giây${x.expected != null ? " · " + n(x.expected) + " đ" : ""}</small>${x.opinion ? `<span class="tag ${x.opinion.decision === "ok" ? "g" : "r"}">${x.opinion.decision === "ok" ? "Đã đồng ý" : "Đề nghị không phát"} · ${esc(x.opinion.author)}</span>` : ""}</span><span class="a"><button class="btn g s" data-ok="${x.id}">Đồng ý</button><button class="btn r s" data-no="${x.id}">Không phát</button></span></div>`, "Không có quảng cáo nào chờ duyệt")}</section>
        <section class="card"><div class="h"><h2>Đang chạy và đã lên lịch</h2></div>${listOr([...L.map(x => ({t: x.name, s: `${x.company ? x.company + " · " : ""}${x.screens.join(", ")} · đến ${x.ends_on}`, g: S[x.status]})), ...d.house.map(x => ({t: x.title, s: `Xanh24 đăng · ${x.screens.join(", ")}`, g: S.live}))], x => `<div class="li"><span class="m"><b>${esc(x.t)}</b><small>${esc(x.s)}</small></span><span class="tag ${x.g[0]}">${x.g[1]}</span></div>`, "Chưa có quảng cáo nào")}</section>`;
      $$("[data-ok]").forEach(b => b.onclick = () => act("ads/" + b.dataset.ok, "Đã gửi ý kiến đồng ý", {decision: "ok"})); $$("[data-no]").forEach(b => b.onclick = () => ask("Đề nghị không phát", "Xanh24 sẽ xem lý do và quyết định, khách được hoàn tiền nếu bị từ chối.", "Gửi", r => api("ads/" + b.dataset.no, {decision: "no", note: r.reason}), "Lý do"));
    });
  },

  async kiosks(el) {
    const seq = SEQ;
    await mount(async () => { const d = await api("kiosks"); if (!guard(seq)) return; el.innerHTML = head("Trạm kiosk", "Tình trạng kết nối, tự cập nhật") + `<section class="card">${listOr(d.items, k => `<div class="li"><span class="ic ${KS[k.status][0]}">${ic("kiosk")}</span><span class="m"><b>${esc(k.name)}</b><small>${esc(k.code)}${k.place ? " · " + esc(k.place) : ""}${k.last_seen ? " · tín hiệu cuối " + at(k.last_seen) : ""}</small></span>${kTag(k)}<a class="btn s" target="_blank" rel="noopener" href="/sb/kiosk/?b=${esc(ME.building.slug)}">Xem giao diện</a></div>`, "Chưa khai báo trạm nào")}</section><div class="note b">Trạm mất kết nối: kiểm tra ổ điện và mạng tại sảnh trước. Vẫn chưa lên thì liên hệ kỹ thuật Xanh24.</div>`; }, 15000);
  },

  async notice(el) {
    const seq = SEQ;
    await mount(async () => { const d = await api("notices"); if (!guard(seq)) return; el.innerHTML = head("Thông báo", "Hiện trên mọi trạm kiosk của toà nhà", `<button class="btn o" id="nn">${ic("bell")}Đăng thông báo</button>`) + `<section class="card">${listOr(d.items, x => `<div class="li"><span class="ic ${x.level === "warning" ? "o" : ""}">${ic("bell")}</span><span class="m"><b>${esc(x.title)}</b><small>${esc(x.body)}</small><small>${x.start_at ? "Từ " + at(x.start_at) + " " : ""}${x.end_at ? "đến " + at(x.end_at) : ""} · ${esc(x.created_by)}</small></span><span class="tag ${x.live ? "b" : ""}">${x.live ? "Đang phát" : "Hẹn giờ"}</span><button class="btn s r" data-e="${x.id}">Gỡ</button></div>`, "Chưa có thông báo nào đang phát")}</section>`; $("#nn").onclick = noticeDlg; $$("[data-e]").forEach(b => b.onclick = () => ask("Gỡ thông báo", "Thông báo biến mất khỏi các trạm.", "Gỡ", () => api("notices/" + b.dataset.e, undefined, "DELETE"))); });
  },

  async mai(el) {
    const seq = SEQ;
    await mount(async () => { const d = await api("mai"); if (!guard(seq)) return;
      el.innerHTML = head("Huấn luyện Mai", `Câu trả lời bạn duyệt chỉ dùng tại ${esc(ME.building.name)}`) + `<section class="card"><div class="h"><h2>Khách đã hỏi, Mai chưa có câu trả lời đã duyệt</h2><span class="tag c">${d.items.length}</span></div>${listOr(d.items, x => `<div class="li"><span class="ic c">${ic("qa")}</span><span class="m"><b>${esc(x.question)}</b><small>Hỏi ${x.hits} lần · gần nhất ${at(x.last_at)}</small></span><span class="a"><button class="btn s g" data-t="${x.id}">Trả lời</button><button class="btn s" data-i="${x.id}">Bỏ qua</button></span></div>`, "Mai trả lời được hết các câu khách đã hỏi")}</section><section class="card"><div class="h"><h2>Mai đã học</h2></div>${listOr(d.learned.filter(x => x.active), x => `<div class="li"><span class="m"><b>${esc(x.questions[0] || "")}</b><small>${esc(x.answer)}</small></span></div>`, "Chưa có câu trả lời nào do toà nhà duyệt")}</section>`;
      $$("[data-t]").forEach(b => b.onclick = () => { const x = d.items.find(y => y.id === +b.dataset.t); dlg(`<form><h2>Dạy Mai trả lời</h2><p><b>${esc(x.question)}</b></p><label class="f">Câu trả lời<textarea name="answer" required maxlength="800" style="min-height:140px!important">${esc(x.draft)}</textarea></label>${x.draft ? '<p class="mu" style="margin-top:8px">AI soạn nháp, bạn kiểm tra lại cho đúng trước khi duyệt.</p>' : ""}${acts("Duyệt")}</form>`, async r => { await api("mai/" + x.id, r); closeDlg(); toast("Mai đã học câu này"); reload(); }); });
      $$("[data-i]").forEach(b => b.onclick = () => act("mai/" + b.dataset.i, "Đã bỏ qua", {dismiss: true})); });
  },

  async plans(el) {
    const seq = SEQ;
    await mount(async () => { const d = await api("features"); if (!guard(seq)) return; const G = [...new Set(d.items.map(x => x.group))];
      el.innerHTML = head("Gói tính năng", `Gói hiện tại: ${esc(d.plan)}`) + (d.writable ? "" : '<div class="note">Chưa bật / tắt được: máy chủ cần thêm XANH24_SB=1.</div>') + G.map(gr => `<section class="card"><div class="h"><h2>${esc(gr)}</h2></div>${d.items.filter(x => x.group === gr).map(x => `<div class="li ${x.entitled ? "" : "lock"}"><span class="m"><b>${esc(x.name)}</b><small>${esc(x.entitled ? x.why : "Chưa mở trong gói của toà nhà")}</small></span>${x.core ? '<span class="tag g">Luôn bật</span>' : !x.entitled ? '<span class="tag v">Nâng cấp</span>' : `<button class="sw" role="switch" aria-checked="${x.s1_enabled}" aria-label="${esc(x.name)}" data-k="${x.key}" ${d.writable && !x.locked_on ? "" : "disabled"}></button>`}</div>`).join("")}</section>`).join("") + '<div class="note b">Muốn mở tính năng có nhãn Nâng cấp, bạn liên hệ Xanh24.</div>';
      $$("[data-k]").forEach(b => b.onclick = () => act("features", "Đã lưu, trạm tự cập nhật", {key: b.dataset.k, on: b.getAttribute("aria-checked") !== "true"})); });
  },

  async reports(el) {
    const seq = SEQ; let f = iso(-6), t = iso();
    const Q = [["Hôm nay", 0, 0], ["7 ngày", -6, 0], ["30 ngày", -29, 0]];
    el.innerHTML = head("Báo cáo", "Số liệu lấy trực tiếp từ hệ thống", `<button class="btn n" id="px">${ic("dl")}Xuất báo cáo PDF</button>`) + `<div class="tabs" style="margin-bottom:16px;align-items:center">${Q.map((x, i) => `<button data-q="${i}" class="${i === 1 ? "on" : ""}">${x[0]}</button>`).join("")}<input class="in" type="date" id="df" style="width:auto;margin:0;min-height:40px" aria-label="Từ ngày"><span>đến</span><input class="in" type="date" id="dt" style="width:auto;margin:0;min-height:40px" aria-label="Đến ngày"></div><div id="rp"></div>`;
    const sync = () => { $("#df").value = f; $("#dt").value = t; }; sync();
    $$("[data-q]").forEach(b => b.onclick = () => { const x = Q[+b.dataset.q]; f = iso(x[1]); t = iso(x[2]); sync(); $$("[data-q]").forEach(y => y.classList.toggle("on", y === b)); reload(); });
    $("#df").onchange = $("#dt").onchange = () => { f = $("#df").value || f; t = $("#dt").value || t; $$("[data-q]").forEach(y => y.classList.remove("on")); reload(); }; $("#px").onclick = e => pdf(f, t, e.currentTarget);
    await mount(async () => { const d = await api(`report?from=${f}&to=${t}`); if (!guard(seq)) return; const k = (l, v, s = "") => `<div class="k"><span><span class="t">${l}</span><b class="num">${v}</b><small>${s}</small></span></div>`, mx = Math.max(1, ...d.top.map(x => x[1]));
      $("#rp").innerHTML = `<div class="k4">${k("Lượt khách", n(d.visits), n(d.people) + " người")}${k("Ở lại trung bình", d.avg_stay_min == null ? "–" : d.avg_stay_min + " phút")}${k("Lượt giao hàng", n(d.deliveries), d.deliveries_open + " chưa nhận")}${k("Chưa quét ra", n(d.auto_closed), "hệ thống tự đóng")}</div>${d.tips.length ? `<section class="card"><div class="h"><h2>Khuyến nghị</h2></div>${d.tips.map(x => `<div class="li"><span class="ic c">${ic("ok")}</span><span class="m">${esc(x)}</span></div>`).join("")}</section>` : ""}
        <section class="card"><div class="h"><h2>Doanh nghiệp có nhiều khách nhất</h2></div>${listOr(d.top, x => `<div class="li"><span class="m"><b>${esc(x[0])}</b><span style="display:block;height:8px;border-radius:4px;background:${C1};width:${Math.max(2, x[1] * 100 / mx)}%;margin-top:6px"></span></span><b class="num">${x[1]}</b></div>`, "Chưa có khách trong kỳ này")}</section>`; });
  },

  async users(el) {
    const seq = SEQ, us = await unitOpts();
    await mount(async () => { const [d, l] = await Promise.all([api("users"), api("log")]); if (!guard(seq)) return;
      el.innerHTML = head("Phân quyền", "Mỗi người một tài khoản, khoá được ngay khi nghỉ việc", `<button class="btn g" id="nu">${ic("useradd")}Thêm tài khoản</button>`) + `<section class="card">${listOr(d.items, u => `<div class="li ${u.active ? "" : "lock"}"><span class="m"><b>${esc(u.name)}</b><small>${esc([u.email, u.phone].filter(Boolean).join(" · "))}</small><small>${u.last_login ? "Đăng nhập gần nhất " + at(u.last_login) : "Chưa đăng nhập"}</small></span><span class="tag ${u.role === "bql" ? "b" : u.role === "letan" ? "g" : "v"}">${esc(u.role_label)}${u.unit ? " · " + esc(u.unit) : ""}</span>${u.me ? '<span class="tag">Bạn</span>' : `<span class="a"><button class="btn s" data-ur="${u.id}">${u.last_login ? "Đặt lại mật khẩu" : "Gửi lại email"}</button><button class="btn s ${u.active ? "r" : ""}" data-ul="${u.id}" data-to="${u.active ? "lock" : "unlock"}">${u.active ? "Khoá" : "Mở khoá"}</button></span>`}</div>`, "Chưa có tài khoản nào. Thêm Ban quản lý đầu tiên.")}</section><section class="card"><div class="h"><h2>Nhật ký</h2></div>${feed(l.items.slice(0, 40))}</section>`;
      $("#nu").onclick = () => { dlg(`<form><h2>Thêm tài khoản</h2><label class="f">Vai trò<select name="role" id="rl">${Object.entries(d.roles).map(([k, v]) => `<option value="${k}" ${k === "letan" ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label><div id="ux" hidden>${unitSel(us).replace("required", "")}</div><label class="f">Họ tên<input name="name" required maxlength="80"></label><div class="two"><label class="f">Email<input name="email" type="email"></label><label class="f">Điện thoại<input name="phone" type="tel"></label></div><p class="mu">Tên đăng nhập, mật khẩu tạm và vai trò được gửi tới email này.</p>${acts("Tạo tài khoản")}</form>`, async r => { const j = await api("users", r); ME.units = null; reload(); secret("Đã tạo tài khoản", mailNote(j, r.email), j.password); }); const s = $("#rl"), x = () => $("#ux").hidden = s.value !== "tenant"; s.onchange = x; x(); };
      $$("[data-ur]").forEach(b => b.onclick = () => { const u = d.items.find(x => x.id === +b.dataset.ur); dlg(`<form><h2>${u.last_login ? "Đặt lại mật khẩu" : "Gửi lại email đăng nhập"}</h2><p class="mu">Hệ thống tạo mật khẩu tạm mới và gửi cùng tên đăng nhập, vai trò tới email của ${esc(u.name)}. Mật khẩu cũ hết hiệu lực ngay.</p><label class="f">Email<input name="email" type="email" value="${esc(u.email)}"></label>${acts("Tạo và gửi", "n")}</form>`, async r => { const j = await api("users/" + u.id, {action: "reset", email: r.email}); reload(); secret("Mật khẩu tạm mới", mailNote(j, j.email), j.password); }); }); $$("[data-ul]").forEach(b => b.onclick = () => act("users/" + b.dataset.ul, "Đã lưu", {action: b.dataset.to})); });
  },

  async settings(el) {
    const seq = SEQ;
    await mount(async () => { const [d, g] = await Promise.all([api("config"), api("gates")]); if (!guard(seq)) return; const c = d.config; ME.config = c;
      const sw = (k, t, s) => `<div class="li"><span class="m"><b>${t}</b><small>${s}</small></span><button class="sw" role="switch" aria-checked="${!!c[k]}" aria-label="${t}" data-c="${k}"></button></div>`;
      el.innerHTML = head("Cài đặt", esc(ME.building.name)) + `<section class="card"><div class="h"><h2>Khách ra vào</h2></div>${sw("approval", "Doanh nghiệp duyệt khách trước khi cấp mã", "Tắt: khách đăng ký là có mã ngay. Bật: doanh nghiệp hoặc lễ tân phải duyệt.")}<div class="li"><span class="m"><b>Cảnh báo khách ở quá lâu</b><small>Hiện trong việc cần xử lý</small></span><select class="in" id="ls" style="width:auto;margin:0">${[2, 3, 4, 6, 8, 10].map(h => `<option value="${h}" ${h === c.long_stay_h ? "selected" : ""}>Sau ${h} giờ</option>`).join("")}</select></div>${ME.admin ? sw("show_revenue", "Ban quản lý xem được doanh số quảng cáo", "Chỉ quản trị Xanh24 thấy và đổi được mục này.") : ""}</section>
        <section class="card"><div class="h"><h2>Máy quét QR cắm USB</h2></div><div class="b"><p>Dùng máy quét loại giả lập bàn phím hoặc cổng COM. Cắm vào máy tính đang mở trang này rồi quét mã của khách, hệ thống ghi vào hoặc ra và hiện kết quả ngay.</p><button class="btn" id="ts" style="margin-top:12px">Kiểm tra máy quét</button></div></section>
        <section class="card"><div class="h"><h2>Barrier</h2><span class="tag ${g.barrier.on ? "g" : "v"}">${g.barrier.on ? "Đang bật" : "Nâng cấp"}</span><span class="sp"></span>${g.barrier.on ? '<button class="btn s g" id="ng">Thêm cổng</button>' : ""}</div>${g.barrier.on ? listOr(g.items, x => `<div class="li"><span class="ic">${ic("gate")}</span><span class="m"><b>${esc(x.name)}</b><small>${{in: "Chiều vào", out: "Chiều ra", both: "Hai chiều"}[x.direction]} · ${x.last_seen ? "quét gần nhất " + at(x.last_seen) : "chưa kết nối"}</small></span><button class="btn s r" data-gd="${x.id}">Gỡ</button></div>`, "Chưa có cổng nào") : `<div class="b mu">${esc(g.barrier.why)}. Khách vẫn ra vào bằng máy quét tại quầy.</div>`}</section>`;
      const put = async b => { try { await api("config", b, "PUT"); toast("Đã lưu"); reload(); } catch (e) { fail(e); } }; $$("[data-c]").forEach(b => b.onclick = () => put({[b.dataset.c]: b.getAttribute("aria-checked") !== "true"})); $("#ls").onchange = e => put({long_stay_h: +e.target.value});
      $("#ts").onclick = scanTest;
      if ($("#ng")) $("#ng").onclick = () => dlg(`<form><h2>Thêm cổng barrier</h2><label class="f">Tên cổng<input name="name" required maxlength="60" placeholder="VD: Cổng sảnh chính"></label><label class="f">Chiều<select name="direction"><option value="in">Chiều vào</option><option value="out">Chiều ra</option><option value="both">Hai chiều</option></select></label>${acts("Thêm")}</form>`, async r => { const j = await api("gates", r); reload(); secret("Khoá của cổng", "Nhập khoá này vào bộ điều khiển barrier. Chỉ hiện một lần.", j.key); });
      $$("[data-gd]").forEach(b => b.onclick = () => ask("Gỡ cổng", "Bộ điều khiển dùng khoá này sẽ không mở được nữa.", "Gỡ", () => api("gates/" + b.dataset.gd, undefined, "DELETE"))); });
  },
};
const FE = {"visit.in": ["g", "VÀO"], "visit.out": ["b", "RA"], "visit.new": ["o", "Đăng ký"], "visit.approved": ["g", "Duyệt"], "visit.rejected": ["r", "Từ chối"], "visit.revoked": ["r", "Thu hồi"], "scan.fail": ["r", "Quét lỗi"], call: ["r", "Gọi"], delivery: ["o", "Hàng"], "visit.auto_out": ["o", "Tự đóng"]};
function feed(ev) { return listOr(ev, e => { const x = FE[e.type] || ["", ""]; return `<div class="li" style="padding-top:11px;padding-bottom:11px"><span class="mu num" style="font-size:14px;min-width:44px">${at(e.at)}</span><span class="m" style="font-size:15px">${esc(e.title)}</span>${x[1] ? `<span class="tag ${x[0]}">${x[1]}</span>` : ""}</div>`; }, "Chưa có hoạt động nào"); }

async function start(fresh) {
  if (!TOKEN) return login();
  try { ME = await api("me"); } catch (e) { if (e.status === 401) return signout(); if (e.code === "off" || e.status >= 500 || !e.status) { $("#app").innerHTML = `<div style="max-width:520px;margin:18vh auto;padding:20px;text-align:center">${LOGO.replace('class="logo"', 'class="logo" style="color:var(--nv)"')}<div class="note" style="margin-top:20px">${esc(e.message)}</div><button class="btn" onclick="location.reload()">Thử lại</button></div>`; return; } TOKEN = null; login(); throw e; }
  if (fresh && ME.role === "letan") history.replaceState(null, "", href("front-desk"));
  if (ME && ME.role !== "tenant") comAuto();
  await route();
  if (ME && (ME.must_change || (fresh && ME.otp))) pwDlg(true);
}
start();
