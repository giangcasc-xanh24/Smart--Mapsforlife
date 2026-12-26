// =====================================================================
// Xanh24 — Maps for Life · Dashboard quản trị (S0 / S1 / Co-worker)
// =====================================================================
import { icon } from '../../../utils/icons.js';
import { qrSVG } from '../../../utils/qr.js';
import { opsPage } from './ops.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { } }, del(k) { try { localStorage.removeItem(k); } catch { } } };
const fmtTime = (t) => t ? new Date(t * 1000).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' }) : '—';
const ago = (t) => { if (!t) return 'chưa kết nối'; const s = Date.now() / 1000 - t; if (s < 90) return 'vừa xong'; if (s < 3600) return Math.round(s / 60) + ' phút trước'; if (s < 86400) return Math.round(s / 3600) + ' giờ trước'; return Math.round(s / 86400) + ' ngày trước'; };

const A = { token: store.get('x24_admin_token'), user: null, meta: {}, cats: [], catMap: {}, wards: [], wardMap: {}, pending: 0 };
const can = (p) => p === 'mai' ? (A.user?.mai_perms || []).length > 0 : p === 'events' ? (A.user?.event_scopes || []).length > 0 : A.user?.permissions?.includes(p);

async function api(path, opt = {}) {
  const headers = { ...(opt.headers || {}) };
  if (A.token) headers.Authorization = 'Bearer ' + A.token;
  let body = opt.body;
  if (body && !(body instanceof FormData) && typeof body !== 'string') { body = JSON.stringify(body); headers['Content-Type'] = 'application/json'; }
  const r = await fetch(path, { ...opt, headers, body });
  if (r.status === 401 && !path.includes('/auth/login')) { logout(); throw new Error('Phiên đăng nhập hết hạn'); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || r.statusText);
  return d;
}
function toast(msg, kind = '') { const el = document.createElement('div'); el.className = 'toastm ' + kind; el.textContent = msg; $('#toasts').appendChild(el); setTimeout(() => el.remove(), 3800); }
const fail = (e) => toast(e.message || String(e), 'err');

// ---------------------------------------------------------------- modal
let modalClose = null;
function modal(html, { wide = false, onClose } = {}) {
  const c = $('#modalCard'); c.className = 'modal-card' + (wide ? ' wide' : ''); c.innerHTML = html; $('#modal').hidden = false;
  modalClose = onClose || null; hydrate(c); return c;
}
function closeModal() { $('#modal').hidden = true; $('#modalCard').innerHTML = ''; modalClose?.(); modalClose = null; }
$('#modal').addEventListener('click', (e) => { if (e.target.closest('[data-close]')) closeModal(); });
function confirmBox(title, text, { okText = 'Xác nhận', danger = false, input = null } = {}) {
  return new Promise((res) => {
    modal(`<div class="mh"><h3>${esc(title)}</h3></div><div class="mb"><p style="margin:0 0 12px">${text}</p>${input ? `<textarea class="in" id="cfIn" placeholder="${esc(input)}"></textarea>` : ''}</div>
      <div class="mf"><button class="btn sec" id="cfNo">Huỷ</button><button class="btn ${danger ? 'no' : 'pri'}" id="cfOk">${esc(okText)}</button></div>`);
    $('#cfNo').onclick = () => { closeModal(); res(null); };
    $('#cfOk').onclick = () => { const v = input ? $('#cfIn').value.trim() : true; closeModal(); res(v === '' ? '' : v); };
  });
}
function hydrate(root = document) { root.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon, +el.dataset.size || 20); }); }

// ---------------------------------------------------------------- auth screens
function logout() { A.token = null; A.user = null; store.del('x24_admin_token'); renderLogin(); }
function renderLogin(msg = '') {
  $('#root').innerHTML = `<div class="login">
    <div class="login-art"><img class="logo" src="/assets/logo.png" alt="Xanh24 Go!">
      <div><h1>Cổng quản trị dữ liệu bản đồ số địa phương</h1><p>Nhập liệu bằng Excel, phê duyệt nhiều cấp, quản lý màn hình tương tác, quảng cáo và kết nối VR360.</p>
      <ul><li>${icon('shield', 20)} Phân quyền Admin S0 · Admin S1 · Co-worker</li><li>${icon('upload', 20)} Nhập liệu hàng loạt kèm ảnh từ biểu mẫu Excel</li><li>${icon('device', 20)} Giám sát màn hình LCD tại các điểm công cộng</li></ul></div>
      <small style="opacity:.85">Bản quyền thuộc về Công ty TNHH Công nghệ và Truyền thông Xanh24</small></div>
    <div class="login-form"><form class="login-card" id="loginForm"><h2>Đăng nhập</h2><p class="sub">Dành cho cán bộ quản trị và cộng tác viên nhập liệu</p>
      ${msg ? `<div class="note warn" style="margin-bottom:14px">${esc(msg)}</div>` : ''}
      <div class="field"><label for="u">Tên đăng nhập</label><input class="in" id="u" autocomplete="username" required></div>
      <div class="field"><label for="p">Mật khẩu</label><input class="in" id="p" type="password" autocomplete="current-password" required></div>
      <button class="btn pri" style="width:100%;height:46px" id="loginBtn">Đăng nhập</button>
      <p class="login-foot">Xanh24 Go! · <a href="/">Mở bản đồ công khai</a></p></form></div></div>`;
  $('#loginForm').onsubmit = async (e) => {
    e.preventDefault(); $('#loginBtn').disabled = true;
    try { const d = await api('/api/auth/login', { method: 'POST', body: { username: $('#u').value, password: $('#p').value } }); A.token = d.token; store.set('x24_admin_token', d.token); A.user = d.user; await start(); }
    catch (err) { renderLogin(err.message); }
  };
}
function passwordModal(force = false) {
  modal(`<div class="mh"><h3>${force ? 'Đổi mật khẩu lần đầu' : 'Đổi mật khẩu'}</h3>${force ? '' : `<button class="btn sec icon" data-close>${icon('close', 18)}</button>`}</div>
   <div class="mb">${force ? '<div class="note warn" style="margin-bottom:14px">Vì lý do bảo mật, vui lòng đặt mật khẩu mới trước khi sử dụng.</div>' : ''}
   <div class="field"><label>Mật khẩu hiện tại</label><input class="in" type="password" id="op"></div>
   <div class="field"><label>Mật khẩu mới</label><input class="in" type="password" id="np"><span class="hint">Tối thiểu 8 ký tự, có chữ hoa, chữ thường và chữ số</span></div>
   <div class="field"><label>Nhập lại mật khẩu mới</label><input class="in" type="password" id="np2"></div></div>
   <div class="mf"><button class="btn pri" id="pwOk">Lưu mật khẩu</button></div>`);
  $('#pwOk').onclick = async () => {
    if ($('#np').value !== $('#np2').value) return toast('Mật khẩu nhập lại không khớp', 'err');
    try { await api('/api/auth/password', { method: 'POST', body: { old_password: $('#op').value, new_password: $('#np').value } }); closeModal(); toast('Đã đổi mật khẩu', 'ok'); A.user.must_change_password = 0; }
    catch (e) { fail(e); }
  };
}

// ---------------------------------------------------------------- shell
const NAV = [
  ['Tổng quan', [['dashboard', 'Bảng điều khiển', 'chart', 'stats.read'], ['ops', 'Kiểm soát công việc', 'layers', 'users.manage']]],
  ['Dữ liệu', [['pois', 'Địa điểm', 'pin', 'poi.read'], ['import', 'Nhập Excel', 'upload', 'import.run'], ['approvals', 'Phê duyệt', 'check', 'poi.read'], ['wards', 'Ranh giới phường', 'map', 'poi.read'], ['transit', 'Xe buýt & Metro', 'metro', 'poi.read'], ['reviews', 'Đánh giá & cập nhật tự động', 'star', 'poi.read']]],
  ['Vận hành', [['fleet', 'Đội màn hình', 'device', 'poi.read'], ['live', 'Xem trực tiếp', 'eye', 'stats.read'], ['devices', 'Màn hình kiosk', 'device', 'poi.read'], ['ads', 'Quảng cáo chờ', 'ad', 'poi.read'], ['plays', 'Lịch phát & Báo cáo', 'calendar', 'stats.read'], ['mai', 'Kho dữ liệu trợ lý', 'chat', 'mai'], ['maikpi', 'KPI & báo cáo Mai', 'chart', 'users.manage'], ['events', 'Sự kiện', 'calendar', 'events'], ['modules', 'Module mở rộng', 'puzzle', 'poi.read'], ['partner', 'Cổng đối tác', 'ad', 'users.manage']]],
  ['X24 Comedy', [['film', 'Xưởng phim AI', 'play', 'users.manage']]],
  ['Xanh24 Games', [['games', 'Xưởng game AI', 'puzzle', 'users.manage']]],
  ['Tài chính', [['xu', 'Quản lý tài chính', 'star', 'users.manage']]],
  ['Hệ thống', [['members', 'Người dùng đăng ký', 'user', 'members.read'], ['kyc', 'Xác thực chân dung', 'shield', 'users.manage'], ['users', 'Tài khoản nhân viên', 'shield', 'users.manage'], ['settings', 'Cấu hình', 'settings', 'settings.manage'], ['aicost', 'Chi phí AI', 'chart', 'users.manage'], ['integrations', 'API & Webhook', 'link', 'api.manage'], ['audit', 'Nhật ký', 'history', 'audit.read']]],
];
async function start() {
  try {
    if (!A.user) A.user = (await api('/api/auth/me')).user;
    const [cats, wards] = await Promise.all([api('/api/admin/categories'), api('/api/admin/wards')]);
    A.cats = cats.items; A.cats.forEach(c => A.catMap[c.id] = c); A.wards = wards.items; A.wards.forEach(w => A.wardMap[w.slug] = w);
  } catch (e) { return renderLogin(); }
  renderShell();
  window.onhashchange = route;
  route();
  if (A.user.must_change_password) passwordModal(true);
  refreshPending(); setInterval(refreshPending, 60000);
}
async function refreshPending() { try { const d = await api('/api/admin/revisions?status=pending'); A.pending = d.items.length; const b = $('#navBadge'); if (b) { b.textContent = A.pending; b.hidden = !A.pending; } } catch { } }
function renderShell() {
  const u = A.user;
  $('#root').innerHTML = `<div class="shell"><aside class="side"><a class="side-logo" href="#/dashboard"><img src="/assets/logo.png" alt="Xanh24"><span>Cổng<br>quản trị</span></a>
    <button class="navbtn" id="navBtn" aria-label="Mở menu" aria-expanded="false"><span></span><span></span><span></span></button>
    <nav class="nav">${NAV.map(([g, items]) => { const vis = items.filter(i => can(i[3])); return vis.length ? `<h6>${g}</h6>` + vis.map(([k, l, ic]) => `<a href="#/${k}" data-k="${k}">${icon(ic, 19)} ${l}${k === 'approvals' ? '<span class="badge" id="navBadge" hidden>0</span>' : ''}</a>`).join('') : ''; }).join('')}</nav>
    <div class="me"><span class="av">${esc((u.full_name || u.username)[0].toUpperCase())}</span><span><b>${esc(u.full_name || u.username)}</b><small>${esc(u.role_label)}</small></span>
      <button title="Đổi mật khẩu" id="pwBtn">${icon('shield', 18)}</button><button title="Đăng xuất" id="outBtn">${icon('logout', 18)}</button></div></aside>
    <section class="main"><header class="top"><h1 id="pgTitle"></h1><span class="crumb" id="pgCrumb"></span><span class="sp"></span><span id="pgActions" style="display:flex;gap:8px"></span><span class="rolepill ${u.role}">${u.role}</span><a class="btn sec sm" href="/?mode=web" target="_blank">${icon('map', 16)} Xem bản đồ</a></header>
    <div class="page" id="page"></div><div class="foot">Bản quyền thuộc về Công ty TNHH Công nghệ và Truyền thông Xanh24 · Xanh24 Go! v${esc(A.meta.version || '1.0')}</div></section></div>`;
  $('#outBtn').onclick = logout; $('#pwBtn').onclick = () => passwordModal(false);
  // Điện thoại: menu chính thu gọn thành nút ☰, chỉ mở khi bấm
  $('#navBtn').onclick = () => { const o = $('.shell').classList.toggle('navopen'); $('#navBtn').setAttribute('aria-expanded', o); };
}
function setHead(title, crumb = '', actions = '') { $('#pgTitle').textContent = title; $('#pgCrumb').textContent = crumb; $('#pgActions').innerHTML = actions; hydrate($('#pgActions')); document.title = title + ' · Quản trị Xanh24'; }
let mapsToClean = [];
function route() {
  mapsToClean.forEach(m => { try { m.remove(); } catch { } }); mapsToClean = [];
  const h = location.hash.replace(/^#\/?/, '') || (can('stats.read') ? 'dashboard' : 'pois');
  const [page, arg] = h.split('/');
  $$('.nav a').forEach(a => a.classList.toggle('on', a.dataset.k === page));
  const sh = $('.shell'); if (sh && sh.classList.contains('navopen')) { sh.classList.remove('navopen'); $('#navBtn')?.setAttribute('aria-expanded', 'false'); }
  if (page !== A.lastPage) { A.lastPage = page; window.scrollTo(0, 0); }
  const fn = PAGES[page] || PAGES.dashboard;
  $('#page').innerHTML = '<div class="empty">Đang tải…</div>';
  Promise.resolve(fn(arg)).catch(fail);
}

// ---------------------------------------------------------------- helpers
const catTag = (id) => { const c = A.catMap[id]; return c ? `<span class="tag" style="border-color:${c.color}33;color:${c.color};background:${c.color}12">${esc(c.name)}</span>` : '<span class="tag">—</span>'; };
const wardName = (s) => A.wardMap[s]?.name || '<span class="muted">Ngoài ranh giới</span>';
const statusTag = (s) => ({ published: '<span class="tag green">Công khai</span>', hidden: '<span class="tag amber">Đang ẩn</span>', archived: '<span class="tag red">Lưu trữ</span>', pending: '<span class="tag amber">Chờ duyệt</span>', draft: '<span class="tag">Nháp</span>', approved: '<span class="tag green">Đã duyệt</span>', rejected: '<span class="tag red">Từ chối</span>', cancelled: '<span class="tag">Đã huỷ</span>' }[s] || `<span class="tag">${esc(s)}</span>`);
const actionTag = (a) => ({ create: '<span class="tag blue">Thêm mới</span>', update: '<span class="tag violet">Chỉnh sửa</span>', delete: '<span class="tag red">Gỡ bỏ</span>' }[a] || a);
const opt = (v, l, sel) => `<option value="${esc(v)}"${String(v) === String(sel ?? '') ? ' selected' : ''}>${esc(l)}</option>`;
const wardOptions = (sel, empty = 'Tất cả phường') => opt('', empty, sel) + A.wards.map(w => opt(w.slug, w.name, sel)).join('');
const catOptions = (sel, empty = 'Tất cả danh mục') => opt('', empty, sel) + A.cats.map(c => opt(c.id, c.name, sel)).join('');
// Video hoặc tệp > 4 MB: tải thẳng lên kho lưu trữ (Vercel chặn yêu cầu > 4,5 MB, trước đây chỉ báo "Error")
const DIRECT_UPLOAD_MIN = 4 * 1024 * 1024;
async function upload(file, kind = 'image') {
  const isVideo = kind === 'video' || /^video\//.test(file.type || '');
  if (isVideo || file.size > DIRECT_UPLOAD_MIN) {
    const t = await api('/api/admin/upload/sign', { method: 'POST', body: { filename: file.name, size: file.size, kind } });
    const r = await fetch(t.upload_url, { method: 'PUT', headers: { 'Content-Type': file.type || t.content_type, 'x-upsert': 'false' }, body: file });
    if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error('Tải tệp lên kho thất bại: ' + (d.message || d.error || r.status)); }
    return { url: t.url };
  }
  const fd = new FormData(); fd.append('file', file); fd.append('kind', kind);
  return api('/api/admin/upload', { method: 'POST', body: fd });
}
function pickFiles(accept, multiple = true) { return new Promise(res => { const i = document.createElement('input'); i.type = 'file'; i.accept = accept; i.multiple = multiple; i.onchange = () => res([...i.files]); i.click(); }); }
function tileStyle() {
  return 'https://tiles.openfreemap.org/styles/liberty'; // bản đồ nền nguồn mở OpenFreeMap (không cần khoá)
}

let wardGeoCache = null;
async function wardGeo() { if (!wardGeoCache) wardGeoCache = await (await fetch('/api/public/wards.geojson')).json(); return wardGeoCache; }
async function mapPicker(el, lat, lng, onPick, { wards = true } = {}) {
  const center = lat && lng ? [lng, lat] : [105.8342, 21.0278];
  const m = new maplibregl.Map({ container: el, style: tileStyle(), center, zoom: lat ? 16 : 12, dragRotate: false, attributionControl: { compact: true } });
  mapsToClean.push(m);
  m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  const mk = new maplibregl.Marker({ color: '#17A673', draggable: true }).setLngLat(center);
  if (lat && lng) mk.addTo(m);
  mk.on('dragend', () => { const p = mk.getLngLat(); onPick(p.lat, p.lng); });
  m.on('click', (e) => { mk.setLngLat(e.lngLat).addTo(m); onPick(e.lngLat.lat, e.lngLat.lng); });
  if (wards) m.on('load', async () => { const g = await wardGeo(); m.addSource('w', { type: 'geojson', data: g }); m.addLayer({ id: 'wl', type: 'line', source: 'w', paint: { 'line-color': '#14346F', 'line-width': 1.2, 'line-dasharray': [3, 2], 'line-opacity': .6 } }); });
  return { map: m, set(la, ln) { mk.setLngLat([ln, la]).addTo(m); m.flyTo({ center: [ln, la], zoom: Math.max(m.getZoom(), 15) }); } };
}
function pointInPoly(lng, lat, geom) {
  const rings = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
  const inR = (r) => { let ins = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [xi, yi] = r[i], [xj, yj] = r[j]; if ((yi > lat) !== (yj > lat) && lng < (xj - xi) * (lat - yi) / (yj - yi) + xi) ins = !ins; } return ins; };
  return rings.some(p => inR(p[0]));
}

// ---------------------------------------------------------------- charts (SVG thuần, 1 trục, có tooltip)
function lineChart(el, days, series) {
  const W = 760, H = 250, pl = 40, pr = 16, pt = 12, pb = 28;
  const max = Math.max(4, ...days.flatMap(d => series.map(s => d[s.key] || 0)));
  const nice = Math.ceil(max / 4) * 4;
  const x = (i) => pl + i * (W - pl - pr) / Math.max(1, days.length - 1);
  const y = (v) => H - pb - v / nice * (H - pt - pb);
  let g = '';
  for (let k = 0; k <= 4; k++) { const v = nice * k / 4; g += `<line class="gridl" x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${pl - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`; }
  days.forEach((d, i) => { if (i % 5 === 0 || i === days.length - 1) g += `<text class="axis" x="${x(i)}" y="${H - 8}" text-anchor="middle">${d.day.slice(8)}/${d.day.slice(5, 7)}</text>`; });
  const lines = series.map(s => `<path d="${days.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d[s.key] || 0).toFixed(1)}`).join('')}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`).join('');
  const last = days.length - 1;
  const ends = series.map(s => `<circle cx="${x(last)}" cy="${y(days[last][s.key] || 0)}" r="4" fill="${s.color}" stroke="#fff" stroke-width="2"/>`).join('');
  el.innerHTML = `<div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.label)}</span>`).join('')}</div>
    <div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Biểu đồ lượt tương tác 30 ngày">${g}${lines}${ends}<line id="xh" y1="${pt}" y2="${H - pb}" stroke="#9AA8BF" stroke-dasharray="3 3" opacity="0"/><rect x="${pl}" y="${pt}" width="${W - pl - pr}" height="${H - pt - pb}" fill="transparent" id="hit"/></svg><div class="tip" hidden></div></div>`;
  const svg = el.querySelector('svg'), tip = el.querySelector('.tip'), xh = el.querySelector('#xh');
  el.querySelector('#hit').addEventListener('pointermove', (e) => {
    const r = svg.getBoundingClientRect(); const px = (e.clientX - r.left) / r.width * W;
    const i = Math.max(0, Math.min(days.length - 1, Math.round((px - pl) / ((W - pl - pr) / Math.max(1, days.length - 1)))));
    xh.setAttribute('x1', x(i)); xh.setAttribute('x2', x(i)); xh.setAttribute('opacity', 1);
    tip.hidden = false; tip.style.left = (x(i) / W * r.width) + 'px'; tip.style.top = '40px';
    tip.innerHTML = `<b>${days[i].day.split('-').reverse().join('/')}</b>` + series.map(s => `<div class="r"><span><i class="dotc" style="background:${s.color}"></i>${esc(s.label)}</span><strong>${days[i][s.key] || 0}</strong></div>`).join('');
  });
  el.querySelector('#hit').addEventListener('pointerleave', () => { tip.hidden = true; xh.setAttribute('opacity', 0); });
}
function hbars(items, { color = 'var(--series-1)', empty = 'Chưa có dữ liệu' } = {}) {
  if (!items.length || !items.some(i => i.n)) return `<div class="empty">${empty}</div>`;
  const max = Math.max(...items.map(i => i.n));
  return items.map(i => `<div class="hbar" title="${esc(i.name)}: ${i.n}"><span class="lbl">${esc(i.name)}</span><span class="trk"><span class="bar" style="display:block;width:${Math.max(0.5, i.n / max * 100)}%;background:${i.color || color}"></span></span><span class="v">${i.n}</span></div>`).join('');
}

// ---------------------------------------------------------------- pages
const PAGES = {};
PAGES.ops = (arg) => opsPage({ $, $$, esc, icon, api, toast, fail, ago, modal, closeModal, setHead }, arg);

PAGES.dashboard = async () => {
  if (!can('stats.read')) return PAGES.pois();
  setHead('Bảng điều khiển', 'Tổng quan 30 ngày gần nhất', `<a class="btn grad sm" href="#/import">${icon('upload', 16)} Nhập Excel</a>`);
  const d = await api('/api/admin/stats');
  const t = d.types || {};
  $('#page').innerHTML = `
    <div class="grid g4">
      <div class="card kpi"><span class="ki">${icon('pin')}</span><span><b>${d.pois}</b><small>Địa điểm công khai</small><div class="delta">${d.pois_hidden} đang ẩn · ${d.wards} phường/xã</div></span></div>
      <a class="card kpi" href="#/approvals" style="text-decoration:none;color:inherit"><span class="ki" style="background:#FFF5E6;color:#A8640F">${icon('inbox')}</span><span><b>${d.pending}</b><small>Yêu cầu chờ duyệt</small><div class="delta">${d.ads_pending} quảng cáo chờ duyệt</div></span></a>
      <a class="card kpi" href="#/devices" style="text-decoration:none;color:inherit"><span class="ki" style="background:#E9F8F1;color:var(--green)">${icon('device')}</span><span><b>${d.devices_online}/${d.devices}</b><small>Màn hình trực tuyến</small><div class="delta">Cập nhật mỗi phút</div></span></a>
      <div class="card kpi"><span class="ki" style="background:#EFE9FF;color:var(--violet)">${icon('vr')}</span><span><b>${d.vr}</b><small>Địa điểm có VR360</small><div class="delta">${t.vr_open || 0} lượt xem 360° / 30 ngày</div></span></div>
    </div>
    <div class="grid" style="grid-template-columns:minmax(0,2fr) minmax(0,1fr);margin-top:16px">
      <div class="card"><div class="card-h"><h3>Lượt tương tác trên màn hình & web</h3><span class="sp"></span><button class="btn sec sm" id="tblToggle">${icon('list', 16)} Xem bảng</button></div><div class="card-b" id="lc"></div><div class="card-b" id="lcTable" hidden></div></div>
      <div class="card"><div class="card-h"><h3>Tổng 30 ngày</h3></div><div class="card-b">
        ${[['session_start', 'Phiên sử dụng', 'touch'], ['search', 'Lượt tìm kiếm', 'search'], ['poi_view', 'Xem địa điểm', 'eye'], ['route_request', 'Yêu cầu chỉ đường', 'route'], ['ride_click', 'Gọi xe (Grab/Xanh SM)', 'taxi'], ['ad_impression', 'Lượt hiển thị quảng cáo', 'ad']].map(([k, l, ic]) => `<div class="hbar" style="grid-template-columns:24px 1fr auto"><span class="muted">${icon(ic, 18)}</span><span class="lbl">${l}</span><span class="v" style="color:var(--navy)">${t[k] || 0}</span></div>`).join('')}
      </div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><div class="card-h"><h3>Địa điểm được xem nhiều nhất</h3></div><div class="card-b">${hbars(d.top)}</div></div>
      <div class="card"><div class="card-h"><h3>Số địa điểm theo danh mục</h3></div><div class="card-b">${hbars(d.by_category.map(c => ({ ...c, color: 'var(--series-1)' })))}</div></div>
    </div>`;
  const series = [{ key: 'poi_view', label: 'Xem địa điểm', color: 'var(--series-1)' }, { key: 'route_request', label: 'Chỉ đường', color: 'var(--series-2)' }, { key: 'search', label: 'Tìm kiếm', color: 'var(--series-3)' }];
  const cs = getComputedStyle(document.documentElement); series.forEach(s => s.color = cs.getPropertyValue(s.color.slice(4, -1)).trim());
  lineChart($('#lc'), d.days, series);
  $('#lcTable').innerHTML = `<table class="tbl"><thead><tr><th>Ngày</th>${series.map(s => `<th>${s.label}</th>`).join('')}</tr></thead><tbody>${d.days.slice().reverse().map(r => `<tr><td>${r.day.split('-').reverse().join('/')}</td>${series.map(s => `<td>${r[s.key] || 0}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  $('#tblToggle').onclick = () => { $('#lcTable').hidden = !$('#lcTable').hidden; $('#lc').hidden = !$('#lcTable').hidden; };
};

// ---- POIs list
PAGES.pois = async (arg) => {
  if (arg) return PAGES.poiEdit(arg);
  setHead('Địa điểm', 'Dữ liệu địa phương hiển thị trên bản đồ', `${can('poi.propose') ? `<a class="btn pri sm" href="#/pois/new">${icon('plus', 16)} Thêm địa điểm</a>` : ''}`);
  const f = JSON.parse(sessionStorage.getItem('x24_pf') || '{}');
  $('#page').innerHTML = `<div class="toolbar">
      <input class="in search" id="fq" placeholder="Tìm theo tên, địa chỉ, mã…" value="${esc(f.q || '')}">
      <select class="in" id="fw">${wardOptions(f.ward)}</select><select class="in" id="fc">${catOptions(f.category)}</select>
      <select class="in" id="fs">${opt('', 'Đang hoạt động', f.status)}${opt('published', 'Công khai', f.status)}${opt('hidden', 'Đang ẩn', f.status)}${opt('archived', 'Lưu trữ', f.status)}</select>
      <label style="display:flex;gap:6px;align-items:center;font-weight:600"><input type="checkbox" id="fvr" ${f.vr ? 'checked' : ''}> Có VR360</label></div>
    <div class="card"><div id="plist"></div></div>`;
  let page = 1;
  const load = async () => {
    const q = { q: $('#fq').value, ward: $('#fw').value, category: $('#fc').value, status: $('#fs').value, vr: $('#fvr').checked ? '1' : '', page, size: 50 };
    sessionStorage.setItem('x24_pf', JSON.stringify(q));
    const d = await api('/api/admin/pois?' + new URLSearchParams(Object.entries(q).filter(([, v]) => v)).toString());
    $('#plist').innerHTML = d.items.length ? `<table class="tbl"><thead><tr><th></th><th>Địa điểm</th><th>Danh mục</th><th>Phường</th><th>Trạng thái</th><th>Cập nhật</th><th></th></tr></thead><tbody>
      ${d.items.map(p => `<tr><td>${p.images?.[0] ? `<img class="th" src="${esc(p.images[0].thumb || p.images[0].url)}" alt="">` : `<span class="th" style="display:grid;place-items:center;color:${A.catMap[p.category]?.color}">${icon(A.catMap[p.category]?.icon || 'pin', 22)}</span>`}</td>
        <td><div class="name">${esc(p.name)}</div><div class="sub">${esc(p.code || '')} · ${esc(p.address || '')}</div></td>
        <td>${catTag(p.category)} ${p.vr360 ? '<span class="tag violet">VR360</span>' : ''}</td><td>${wardName(p.ward_slug)}</td>
        <td>${statusTag(p.status)} ${p.pending ? `<span class="tag amber">${p.pending} chờ duyệt</span>` : ''}</td><td class="sub">${fmtTime(p.updated_at)}</td>
        <td style="text-align:right;white-space:nowrap"><a class="btn sec sm" href="#/pois/${p.id}">${icon('edit', 16)} Sửa</a>
        ${can('poi.publish') ? `<button class="btn sec sm icon" data-st="${p.id}" data-to="${p.status === 'published' ? 'hidden' : 'published'}" title="${p.status === 'published' ? 'Ẩn' : 'Công khai'}">${icon(p.status === 'published' ? 'eyeoff' : 'eye', 16)}</button>` : ''}
        <a class="btn sec sm icon" href="/?mode=web&poi=${p.id}" target="_blank" title="Xem trên bản đồ">${icon('map', 16)}</a></td></tr>`).join('')}</tbody></table>
      <div class="toolbar" style="padding:12px 16px;margin:0"><span class="muted">${d.total} địa điểm</span><span style="flex:1"></span>${page > 1 ? '<button class="btn sec sm" id="pv">‹ Trước</button>' : ''}${page * 50 < d.total ? '<button class="btn sec sm" id="nx">Sau ›</button>' : ''}</div>`
      : `<div class="empty">${icon('inbox', 36)}<p>Chưa có địa điểm phù hợp bộ lọc</p></div>`;
    $('#pv') && ($('#pv').onclick = () => { page--; load(); }); $('#nx') && ($('#nx').onclick = () => { page++; load(); });
    $$('[data-st]').forEach(b => b.onclick = async () => { try { await api(`/api/admin/pois/${b.dataset.st}/status`, { method: 'POST', body: { status: b.dataset.to } }); toast('Đã cập nhật trạng thái', 'ok'); load(); } catch (e) { fail(e); } });
  };
  let tmo; $('#fq').oninput = () => { clearTimeout(tmo); tmo = setTimeout(() => { page = 1; load(); }, 250); };
  ['#fw', '#fc', '#fs', '#fvr'].forEach(s => $(s).onchange = () => { page = 1; load(); });
  await load();
};

// ---- POI editor
PAGES.poiEdit = async (id) => {
  const isNew = id === 'new';
  let p = { name: '', category: A.cats[0]?.id, images: [], vr360: null, lat: null, lng: null, featured: 0 };
  let revs = [];
  if (!isNew) { p = await api(`/api/admin/pois/${id}`); revs = p.revisions || []; }
  const direct = can('poi.publish');
  setHead(isNew ? 'Thêm địa điểm' : p.name, isNew ? 'Tạo mới' : `${p.code} · ${direct ? 'Admin chỉnh sửa trực tiếp' : 'Thay đổi sẽ gửi Admin S1 phê duyệt'}`, `<a class="btn sec sm" href="#/pois">${icon('back', 16)} Danh sách</a>`);
  const v = p.vr360 || {};
  $('#page').innerHTML = `<div class="editor">
    <div class="grid">
      <div class="card"><div class="card-h"><h3>Thông tin chính</h3></div><div class="card-b">
        <div class="field"><label>Tên địa điểm *</label><input class="in" id="e_name" value="${esc(p.name)}"></div>
        <div class="row2"><div class="field"><label>Danh mục *</label><select class="in" id="e_category">${A.cats.map(c => opt(c.id, c.name, p.category)).join('')}</select></div>
          <div class="field"><label>Tên tiếng Anh</label><input class="in" id="e_name_en" value="${esc(p.name_en || '')}"></div></div>
        <div class="field"><label>Địa chỉ</label><input class="in" id="e_address" value="${esc(p.address || '')}"></div>
        <div class="row3"><div class="field"><label>Điện thoại</label><input class="in" id="e_phone" value="${esc(p.phone || '')}"></div>
          <div class="field"><label>Giờ mở cửa</label><input class="in" id="e_hours" value="${esc(p.hours || '')}" placeholder="08:00–17:00 (T2–T6)"></div>
          <div class="field"><label>Website</label><input class="in" id="e_website" value="${esc(p.website || '')}"></div></div>
        <div class="field"><label>Mô tả / nội dung</label><textarea class="in" id="e_description" rows="6">${esc(p.description || '')}</textarea></div>
        <div class="row2"><div class="field"><label>Từ khoá tìm kiếm</label><input class="in" id="e_tags" value="${esc(p.tags || '')}" placeholder="một cửa, hành chính"></div>
          <div class="field"><label>Hiển thị</label><label style="display:flex;gap:8px;align-items:center;height:42px;font-weight:600"><input type="checkbox" id="e_featured" ${p.featured ? 'checked' : ''}> Địa điểm nổi bật</label></div></div>
      </div></div>
      <div class="card"><div class="card-h"><h3>Hình ảnh</h3><span class="sp"></span><span class="muted">Ảnh đầu tiên là ảnh đại diện</span></div><div class="card-b"><div class="imgs" id="imgs"></div></div></div>
      <div class="card"><div class="card-h"><h3>${icon('vr', 20)} Cổng kết nối VR360</h3></div><div class="card-b">
        <div class="field"><label>Loại nội dung 360°</label><select class="in" id="vr_type">${opt('', 'Không có', v.type)}${opt('pano', 'Ảnh 360° (equirectangular 2:1)', v.type)}${opt('embed', 'Nhúng tour (Kuula, Matterport, 3DVista, Street View…)', v.type)}${opt('video', 'Video 360° (MP4)', v.type)}${opt('tour', 'Tour nhiều cảnh có điểm nóng (JSON)', v.type)}</select></div>
        <div id="vrBox"></div>
      </div></div>
    </div>
    <div class="grid">
      <div class="card"><div class="card-h"><h3>Vị trí trên bản đồ</h3></div><div class="card-b">
        <div class="minimap" id="mm"></div>
        <div class="row2" style="margin-top:12px"><div class="field"><label>Vĩ độ (lat)</label><input class="in" id="e_lat" value="${p.lat ?? ''}"></div><div class="field"><label>Kinh độ (lng)</label><input class="in" id="e_lng" value="${p.lng ?? ''}"></div></div>
        <div class="note info" id="wardInfo">Nhấn vào bản đồ hoặc kéo ghim để đặt vị trí. Có thể dán “21.0285, 105.8542” vào ô Vĩ độ.</div>
      </div></div>
      ${!isNew ? `<div class="card"><div class="card-h"><h3>Lịch sử thay đổi</h3></div><div>${revs.length ? revs.map(r => `<div class="revitem" style="cursor:default"><span>${actionTag(r.action)}</span><span style="flex:1"><b>${statusTag(r.status)} bởi ${esc(r.created_by_name || '—')}</b><small>${fmtTime(r.created_at)}${r.review_note ? ' · ' + esc(r.review_note) : ''}</small></span></div>`).join('') : '<div class="empty">Chưa có</div>'}</div></div>
        ${can('poi.propose') ? `<div class="card"><div class="card-b"><button class="btn no" id="delBtn">${icon('trash', 16)} ${direct ? 'Gỡ khỏi bản đồ (lưu trữ)' : 'Đề xuất gỡ bỏ'}</button>${can('poi.purge') ? ` <button class="btn no" id="purgeBtn">${icon('trash', 16)} Xoá vĩnh viễn</button>` : ''}</div></div>` : ''}` : ''}
    </div></div>
    <div class="savebar">${!direct ? '<span class="muted" style="margin-right:auto;align-self:center">Bạn là Co-worker: thay đổi sẽ được gửi Admin S1 duyệt trước khi công khai.</span>' : ''}
      <button class="btn sec" data-save="draft">Lưu nháp</button><button class="btn ${direct ? 'sec' : 'pri'}" data-save="submit">${icon('send', 16)} Gửi phê duyệt</button>${direct ? `<button class="btn pri" data-save="publish">${icon('check', 16)} Lưu & công khai</button>` : ''}</div>`;
  // images
  let images = [...(p.images || [])];
  const drawImgs = () => {
    $('#imgs').innerHTML = images.map((im, i) => `<div class="im"><img src="${esc(im.thumb || im.url)}" alt="">${i === 0 ? '<span class="tag green first">Đại diện</span>' : ''}<button class="x" data-rm="${i}">${icon('close', 14)}</button><span class="mv">${i > 0 ? `<button data-l="${i}">${icon('back', 14)}</button>` : ''}${i < images.length - 1 ? `<button data-r="${i}">${icon('chevron', 14)}</button>` : ''}</span></div>`).join('') + `<div class="drop" id="imgDrop">${icon('upload', 26)}<br>Tải ảnh lên<br><small>hoặc kéo thả</small></div>`;
    $$('[data-rm]').forEach(b => b.onclick = () => { images.splice(+b.dataset.rm, 1); drawImgs(); });
    $$('[data-l]').forEach(b => b.onclick = () => { const i = +b.dataset.l;[images[i - 1], images[i]] = [images[i], images[i - 1]]; drawImgs(); });
    $$('[data-r]').forEach(b => b.onclick = () => { const i = +b.dataset.r;[images[i + 1], images[i]] = [images[i], images[i + 1]]; drawImgs(); });
    const dz = $('#imgDrop');
    const doUp = async (files) => { for (const f of files) { try { dz.textContent = 'Đang tải…'; images.push(await upload(f)); } catch (e) { fail(e); } } drawImgs(); };
    dz.onclick = async () => doUp(await pickFiles('image/*'));
    dz.ondragover = (e) => { e.preventDefault(); dz.classList.add('over'); }; dz.ondragleave = () => dz.classList.remove('over');
    dz.ondrop = (e) => { e.preventDefault(); doUp([...e.dataTransfer.files].filter(f => f.type.startsWith('image/'))); };
  };
  drawImgs();
  // VR
  let vr = p.vr360 ? JSON.parse(JSON.stringify(p.vr360)) : null;
  const drawVR = () => {
    const tp = $('#vr_type').value; const box = $('#vrBox');
    if (!tp) { vr = null; box.innerHTML = '<p class="muted" style="margin:0">Chọn loại nội dung để kết nối tham quan 360° cho địa điểm này.</p>'; return; }
    vr = { ...(vr || {}), type: tp };
    if (tp === 'tour') box.innerHTML = `<div class="field"><label>Cấu hình cảnh (JSON)</label><textarea class="in" id="vr_json" rows="10" style="font-family:monospace;font-size:.8rem">${esc(JSON.stringify(vr.scenes || [{ id: 'canh-1', title: 'Cảnh 1', url: '', yaw: 0, hotspots: [{ yaw: 40, pitch: 0, scene: 'canh-2', title: 'Sang cảnh 2' }] }, { id: 'canh-2', title: 'Cảnh 2', url: '', hotspots: [] }], null, 2))}</textarea><span class="hint">Mỗi cảnh: id, title, url (ảnh 360), yaw (hướng nhìn ban đầu, độ); hotspots: yaw, pitch, scene (id cảnh đích) hoặc url.</span></div><button class="btn sec sm" id="vrUpTour">${icon('upload', 16)} Tải ảnh 360 & chép link</button> <span id="vrUpOut" class="muted"></span>`;
    else box.innerHTML = `<div class="field"><label>${tp === 'embed' ? 'Link nhúng (https://)' : 'Đường dẫn tệp'}</label><input class="in" id="vr_url" value="${esc(vr.url || '')}" placeholder="${tp === 'embed' ? 'https://kuula.co/share/…  ·  https://my.matterport.com/show/?m=…' : '/uploads/… hoặc https://…'}"></div>
      ${tp !== 'embed' ? `<button class="btn sec sm" id="vrUp">${icon('upload', 16)} Tải ${tp === 'video' ? 'video' : 'ảnh'} 360° lên</button>` : ''}
      <div class="field" style="margin-top:12px"><label>Hướng nhìn ban đầu (độ)</label><input class="in" id="vr_yaw" type="number" value="${vr.yaw || 0}" style="max-width:140px"></div>
      ${vr.url && tp === 'pano' ? `<img src="${esc(vr.thumb || vr.url)}" style="width:100%;border-radius:10px;margin-top:6px">` : ''}`;
    $('#vrUp') && ($('#vrUp').onclick = async () => { const [f] = await pickFiles(tp === 'video' ? 'video/*' : 'image/*', false); if (!f) return; try { toast('Đang tải lên…'); const r = await upload(f, tp === 'video' ? 'video' : 'pano'); vr.url = r.url; vr.thumb = r.thumb; if (r.w && Math.abs(r.w / r.h - 2) > 0.05) toast('Lưu ý: ảnh 360 chuẩn nên có tỉ lệ 2:1', 'err'); drawVR(); } catch (e) { fail(e); } });
    $('#vrUpTour') && ($('#vrUpTour').onclick = async () => { const [f] = await pickFiles('image/*', false); if (!f) return; const r = await upload(f, 'pano'); $('#vrUpOut').innerHTML = `<code>${esc(r.url)}</code>`; });
  };
  $('#vr_type').onchange = drawVR; drawVR();
  // map
  const setWardInfo = async () => {
    const la = parseFloat($('#e_lat').value), ln = parseFloat($('#e_lng').value); if (!la || !ln) return;
    const g = await wardGeo(); const f = g.features.find(f => pointInPoly(ln, la, f.geometry));
    $('#wardInfo').innerHTML = f ? `${icon('check', 16)} Thuộc <b>${esc(f.properties.name)}</b> (tự xác định theo ranh giới)` : 'Vị trí nằm ngoài các ranh giới phường đã số hoá.';
  };
  const pk = await mapPicker($('#mm'), p.lat, p.lng, (la, ln) => { $('#e_lat').value = la.toFixed(6); $('#e_lng').value = ln.toFixed(6); setWardInfo(); });
  setWardInfo();
  $('#e_lat').onchange = () => { const m = $('#e_lat').value.match(/(-?\d+\.\d+)\s*[, ]\s*(-?\d+\.\d+)/); if (m) { $('#e_lat').value = m[1]; $('#e_lng').value = m[2]; } const la = parseFloat($('#e_lat').value), ln = parseFloat($('#e_lng').value); if (la && ln) { pk.set(la, ln); setWardInfo(); } };
  $('#e_lng').onchange = $('#e_lat').onchange;
  // save
  const collect = () => {
    const d = {}; ['name', 'name_en', 'category', 'address', 'phone', 'hours', 'website', 'description', 'tags'].forEach(k => d[k] = $('#e_' + k).value);
    d.lat = parseFloat($('#e_lat').value); d.lng = parseFloat($('#e_lng').value); d.featured = $('#e_featured').checked ? 1 : 0; d.images = images;
    if (vr) {
      if (vr.type === 'tour') { try { vr.scenes = JSON.parse($('#vr_json').value); } catch { throw new Error('JSON cấu hình tour không hợp lệ'); } }
      else { vr.url = $('#vr_url').value.trim(); vr.yaw = +$('#vr_yaw').value || 0; if (!vr.url) throw new Error('Vui lòng nhập link/tệp VR360'); }
    }
    d.vr360 = vr; return d;
  };
  $$('[data-save]').forEach(b => b.onclick = async () => {
    try {
      const data = collect(); const mode = b.dataset.save;
      const r = isNew ? await api('/api/admin/pois', { method: 'POST', body: { data, mode } }) : await api(`/api/admin/pois/${id}`, { method: 'PUT', body: { data, mode } });
      if (r.unchanged) return toast('Không có thay đổi');
      toast(r.status === 'approved' ? 'Đã lưu và công khai' : r.status === 'pending' ? 'Đã gửi yêu cầu phê duyệt' : 'Đã lưu nháp', 'ok');
      refreshPending();
      location.hash = r.status === 'approved' && r.poi_id ? `#/pois/${r.poi_id}` : '#/approvals';
    } catch (e) { fail(e); }
  });
  $('#delBtn') && ($('#delBtn').onclick = async () => { const reason = await confirmBox('Gỡ địa điểm', `Gỡ “${esc(p.name)}” khỏi bản đồ công khai?`, { okText: 'Gỡ bỏ', danger: true, input: 'Lý do (không bắt buộc)' }); if (reason === null) return; try { const r = await api(`/api/admin/pois/${id}`, { method: 'DELETE', body: { reason } }); toast(r.status === 'approved' ? 'Đã gỡ khỏi bản đồ' : 'Đã gửi đề xuất gỡ bỏ', 'ok'); location.hash = '#/pois'; } catch (e) { fail(e); } });
  $('#purgeBtn') && ($('#purgeBtn').onclick = async () => { if (await confirmBox('Xoá vĩnh viễn', 'Thao tác không thể hoàn tác. Tiếp tục?', { okText: 'Xoá vĩnh viễn', danger: true }) === null) return; try { await api(`/api/admin/pois/${id}?purge=1`, { method: 'DELETE' }); toast('Đã xoá', 'ok'); location.hash = '#/pois'; } catch (e) { fail(e); } });
};

// ---- Import Excel
PAGES.import = async () => {
  setHead('Nhập dữ liệu từ Excel', 'Tải biểu mẫu → điền dữ liệu & chèn ảnh → tải lên → kiểm tra → gửi phê duyệt');
  const batches = await api('/api/admin/import/batches');
  $('#page').innerHTML = `<div class="grid g3">
      <div class="card"><div class="card-b"><div class="kpi" style="padding:0"><span class="ki">${icon('download')}</span><span><b style="font-size:1.05rem">1 · Tải biểu mẫu</b><small>Có sẵn danh sách danh mục, phường, hướng dẫn</small></span></div><a class="btn pri" style="margin-top:14px;width:100%" href="/api/admin/import/template">${icon('download', 18)} Tải biểu mẫu Excel</a></div></div>
      <div class="card"><div class="card-b"><div class="kpi" style="padding:0"><span class="ki">${icon('edit')}</span><span><b style="font-size:1.05rem">2 · Điền dữ liệu</b><small>Mỗi dòng 1 địa điểm. Ảnh: chèn thẳng vào ô, hoặc ghi tên tệp và nén .zip</small></span></div><p class="muted" style="margin:12px 0 0;font-size:.8rem">Hỗ trợ Excel 365 (Place in Cell), WPS (DISPIMG), ảnh nổi trong dòng, link ảnh. VR360: link tour hoặc tệp ảnh 360.</p></div></div>
      <div class="card"><div class="card-b"><div class="kpi" style="padding:0"><span class="ki">${icon('check')}</span><span><b style="font-size:1.05rem">3 · Tải lên & gửi duyệt</b><small>${can('poi.publish') ? 'Admin có thể công khai ngay' : 'Admin S1 sẽ phê duyệt trước khi công khai'}</small></span></div></div></div>
    </div>
    <div class="card" style="margin-top:16px"><div class="card-b">
      <div class="row2"><div><div class="drop bigdrop" id="xDrop">${icon('upload', 30)}<br><b>Chọn tệp Excel (.xlsx)</b><br><small>hoặc kéo thả vào đây</small></div><div class="muted" id="xName" style="margin-top:8px"></div></div>
        <div><div class="drop bigdrop" id="zDrop">${icon('upload', 30)}<br><b>Gói ảnh .zip (không bắt buộc)</b><br><small>chứa các tệp ảnh được ghi tên trong Excel</small></div><div class="muted" id="zName" style="margin-top:8px"></div></div></div>
      <div style="margin-top:14px;display:flex;gap:10px"><button class="btn grad" id="xGo" disabled>${icon('eye', 18)} Kiểm tra dữ liệu</button></div></div></div>
    <div id="xPrev"></div>
    <div class="card" style="margin-top:16px"><div class="card-h"><h3>Các lần nhập gần đây</h3></div>${batches.items.length ? `<table class="tbl"><thead><tr><th>Tệp</th><th>Thời gian</th><th>Dòng</th><th>Hợp lệ</th><th>Trạng thái</th></tr></thead><tbody>${batches.items.map(b => `<tr><td class="name">${esc(b.filename)}</td><td class="sub">${fmtTime(b.created_at)}</td><td>${b.total}</td><td>${b.valid}</td><td>${b.status === 'preview' ? '<span class="tag">Chưa gửi</span>' : `<a class="tag green" href="#/approvals" style="text-decoration:none">${esc(b.status.replace('committed:', 'Đã gửi · '))}</a>`}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">Chưa có</div>'}</div>`;
  let xf = null, zf = null;
  const bindDrop = (el, accept, set) => {
    el.onclick = async () => { const [f] = await pickFiles(accept, false); if (f) set(f); };
    el.ondragover = (e) => { e.preventDefault(); el.classList.add('over'); }; el.ondragleave = () => el.classList.remove('over');
    el.ondrop = (e) => { e.preventDefault(); el.classList.remove('over'); const f = e.dataTransfer.files[0]; if (f) set(f); };
  };
  bindDrop($('#xDrop'), '.xlsx,.xlsm', (f) => { xf = f; $('#xName').textContent = '✓ ' + f.name; $('#xGo').disabled = false; });
  bindDrop($('#zDrop'), '.zip', (f) => { zf = f; $('#zName').textContent = '✓ ' + f.name; });
  $('#xGo').onclick = async () => {
    const fd = new FormData(); fd.append('file', xf); if (zf) fd.append('zip', zf);
    $('#xGo').disabled = true; $('#xGo').textContent = 'Đang đọc tệp…';
    try { const r = await api('/api/admin/import/preview', { method: 'POST', body: fd }); showPreview(r); }
    catch (e) { fail(e); } finally { $('#xGo').disabled = false; $('#xGo').innerHTML = `${icon('eye', 18)} Kiểm tra dữ liệu`; }
  };
  function showPreview(r) {
    const bad = r.total - r.valid;
    $('#xPrev').innerHTML = `<div class="card" style="margin-top:16px"><div class="card-h"><h3>Kết quả kiểm tra: ${r.valid}/${r.total} dòng hợp lệ</h3><span class="sp"></span>${bad ? `<span class="tag red">${bad} dòng lỗi sẽ bị bỏ qua</span>` : '<span class="tag green">Tất cả hợp lệ</span>'}</div>
      <div style="max-height:560px;overflow:auto"><table class="tbl"><thead><tr><th>Dòng</th><th></th><th>Địa điểm</th><th>Danh mục</th><th>Phường</th><th>Toạ độ</th><th>Ảnh</th><th>VR360</th><th>Ghi chú</th></tr></thead><tbody>
      ${r.rows.map(x => { const d = x.data; return `<tr style="${x.errors.length ? 'background:#FFF8F8' : ''}"><td>${x.row}</td><td>${x.errors.length ? `<span class="tag red">Lỗi</span>` : x.action === 'update' ? '<span class="tag violet">Cập nhật</span>' : '<span class="tag blue">Mới</span>'}</td>
        <td><div class="name">${esc(d.name)}</div><div class="sub">${esc(d.address || '')}</div></td><td>${d.category ? catTag(d.category) : '—'}</td><td>${d.ward_slug ? esc(A.wardMap[d.ward_slug]?.short || d.ward_slug) : '—'}</td>
        <td class="sub">${d.lat != null ? `${(+d.lat).toFixed(5)}, ${(+d.lng).toFixed(5)}` : '—'}</td>
        <td><div style="display:flex;gap:4px">${(d.images || []).slice(0, 4).map(i => `<img class="th" style="width:40px;height:40px" src="${esc(i.thumb)}">`).join('')}${d.images?.length > 4 ? `<span class="tag">+${d.images.length - 4}</span>` : ''}</div></td>
        <td>${d.vr360 ? `<span class="tag violet">${esc(d.vr360.type)}</span>` : ''}</td>
        <td style="font-size:.78rem">${x.errors.map(e => `<div style="color:#B03030">✕ ${esc(e)}</div>`).join('')}${x.warnings.map(e => `<div style="color:#A8640F">! ${esc(e)}</div>`).join('')}</td></tr>`; }).join('')}</tbody></table></div>
      <div class="mf" style="position:static">${r.valid ? `<button class="btn sec" data-commit="draft">Lưu thành bản nháp</button><button class="btn ${can('poi.publish') ? 'sec' : 'pri'}" data-commit="submit">${icon('send', 16)} Gửi phê duyệt ${r.valid} địa điểm</button>${can('poi.publish') ? `<button class="btn pri" data-commit="publish">${icon('check', 16)} Công khai ngay</button>` : ''}` : '<span class="muted">Không có dòng hợp lệ để nhập</span>'}</div></div>`;
    $$('[data-commit]').forEach(b => b.onclick = async () => {
      try { const res = await api(`/api/admin/import/${r.batch_id}/commit`, { method: 'POST', body: { mode: b.dataset.commit } }); toast(`Đã xử lý ${res.done} địa điểm`, 'ok'); refreshPending(); location.hash = b.dataset.commit === 'publish' ? '#/pois' : '#/approvals'; }
      catch (e) { fail(e); }
    });
    $('#xPrev').scrollIntoView({ behavior: 'smooth' });
  }
};

// ---- Approvals
PAGES.approvals = async () => {
  const approver = can('poi.approve');
  setHead('Phê duyệt', approver ? 'Duyệt yêu cầu thay đổi dữ liệu từ Co-worker' : 'Theo dõi yêu cầu bạn đã gửi');
  const tab = sessionStorage.getItem('x24_apt') || 'pending';
  $('#page').innerHTML = `<div class="tabs" id="aptabs">${[['pending', 'Chờ duyệt'], ['draft', 'Bản nháp'], ['rejected', 'Bị từ chối'], ['approved', 'Đã duyệt']].map(([k, l]) => `<button data-t="${k}" class="${k === tab ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div class="split"><div class="card" style="overflow:hidden"><div class="card-h">${approver ? '<label style="display:flex;gap:8px;align-items:center;font-weight:700"><input type="checkbox" id="selAll"> Chọn tất cả</label>' : '<h3>Danh sách</h3>'}<span class="sp"></span><span id="bulkBox"></span></div><div id="rlist" style="max-height:calc(100vh - 260px);overflow:auto"></div></div>
    <div class="card" id="rdet"><div class="empty">${icon('inbox', 36)}<p>Chọn một yêu cầu để xem chi tiết</p></div></div></div>`;
  $$('#aptabs button').forEach(b => b.onclick = () => { sessionStorage.setItem('x24_apt', b.dataset.t); PAGES.approvals(); });
  const d = await api('/api/admin/revisions?status=' + tab);
  const items = d.items;
  $('#rlist').innerHTML = items.length ? items.map(r => `<div class="revitem" data-id="${r.id}">${approver && tab === 'pending' ? `<input type="checkbox" class="rsel" value="${r.id}" onclick="event.stopPropagation()">` : ''}<span style="flex:1;min-width:0"><b>${esc(r.data?.name || r.poi_name || '(không tên)')}</b><small>${actionTag(r.action)} · ${esc(r.submitted_by_name || r.created_by_name || '')} · ${fmtTime(r.submitted_at || r.created_at)}${r.batch_id ? ' · Excel' : ''}</small></span>${statusTag(r.status)}</div>`).join('') : `<div class="empty">Không có yêu cầu</div>`;
  if (approver && tab === 'pending' && items.length) {
    $('#bulkBox').innerHTML = `<button class="btn ok sm" id="bOk">${icon('check', 16)} Duyệt đã chọn</button> <button class="btn no sm" id="bNo">Từ chối</button>`;
    $('#selAll').onchange = (e) => $$('.rsel').forEach(c => c.checked = e.target.checked);
    const bulk = async (action) => {
      const ids = $$('.rsel').filter(c => c.checked).map(c => +c.value); if (!ids.length) return toast('Chưa chọn yêu cầu nào', 'err');
      let note = ''; if (action === 'reject') { note = await confirmBox('Từ chối hàng loạt', `Từ chối ${ids.length} yêu cầu?`, { okText: 'Từ chối', danger: true, input: 'Lý do từ chối (bắt buộc)' }); if (!note) return; }
      try { const r = await api('/api/admin/revisions/bulk', { method: 'POST', body: { ids, action, note } }); toast(`Đã xử lý ${r.ok} yêu cầu`, 'ok'); refreshPending(); PAGES.approvals(); } catch (e) { fail(e); }
    };
    $('#bOk').onclick = () => bulk('approve'); $('#bNo').onclick = () => bulk('reject');
  }
  $$('.revitem').forEach(el => el.onclick = () => { $$('.revitem').forEach(x => x.classList.toggle('on', x === el)); showRev(+el.dataset.id); });
  async function showRev(id) {
    const r = await api(`/api/admin/revisions/${id}`); const cur = r.current || {}; const data = r.data || {};
    const LABEL = { name: 'Tên', name_en: 'Tên tiếng Anh', category: 'Danh mục', ward_slug: 'Phường', address: 'Địa chỉ', phone: 'Điện thoại', website: 'Website', hours: 'Giờ mở cửa', description: 'Mô tả', lat: 'Vĩ độ', lng: 'Kinh độ', images: 'Hình ảnh', vr360: 'VR360', tags: 'Từ khoá', featured: 'Nổi bật', reason: 'Lý do gỡ' };
    const show = (k, v) => { if (v == null || v === '') return '<span class="muted">—</span>'; if (k === 'images') return `<div style="display:flex;gap:4px;flex-wrap:wrap">${v.map(i => `<img src="${esc(i.thumb || i.url)}" style="width:54px;height:54px;object-fit:cover;border-radius:8px">`).join('')}</div>`; if (k === 'vr360') return `${esc(v.type)} · ${esc(v.url || (v.scenes || []).length + ' cảnh')}`; if (k === 'category') return esc(A.catMap[v]?.name || v); if (k === 'ward_slug') return esc(A.wardMap[v]?.name || v); if (k === 'featured') return v ? 'Có' : 'Không'; return esc(String(v)); };
    const keys = Object.keys(data);
    $('#rdet').innerHTML = `<div class="card-h"><h3>${esc(data.name || cur.name || '')}</h3>${actionTag(r.action)} ${statusTag(r.status)}</div><div class="card-b">
      <p class="muted" style="margin-top:0">Gửi bởi <b>${esc(r.submitted_by_name || r.created_by_name || '')}</b> lúc ${fmtTime(r.submitted_at || r.created_at)}${r.reviewed_by_name ? ` · Xử lý bởi <b>${esc(r.reviewed_by_name)}</b> ${fmtTime(r.reviewed_at)}` : ''}</p>
      ${r.review_note ? `<div class="note ${r.status === 'rejected' ? 'warn' : ''}" style="margin-bottom:12px">Ghi chú duyệt: ${esc(r.review_note)}</div>` : ''}
      <div class="diff"><div class="dr hd"><div>Trường</div><div>${r.action === 'create' ? '' : 'Hiện tại'}</div><div>${r.action === 'delete' ? '' : 'Đề xuất'}</div></div>
      ${keys.map(k => `<div class="dr"><div class="k">${LABEL[k] || k}</div><div class="${r.action === 'update' ? 'old' : ''}">${r.action === 'create' ? '' : show(k, cur[k])}</div><div class="${r.action !== 'delete' ? 'new' : ''}">${show(k, data[k])}</div></div>`).join('')}</div>
      ${data.lat ? `<div class="minimap" id="rmap" style="height:220px;margin-top:14px"></div>` : ''}
    </div>
    <div class="mf" style="position:static">
      ${r.status === 'pending' && approver ? `<button class="btn no" id="rNo">${icon('x', 16)} Từ chối</button><button class="btn ok" id="rOk">${icon('check', 16)} Duyệt & công khai</button>` : ''}
      ${['draft', 'rejected'].includes(r.status) ? `<button class="btn sec" id="rCancel">Huỷ yêu cầu</button><button class="btn pri" id="rSubmit">${icon('send', 16)} Gửi phê duyệt</button>` : ''}
      ${r.status === 'pending' && !approver ? `<button class="btn sec" id="rCancel">Rút yêu cầu</button>` : ''}
    </div>`;
    if (data.lat) { const m = new maplibregl.Map({ container: 'rmap', style: tileStyle(), center: [data.lng, data.lat], zoom: 16, attributionControl: false }); mapsToClean.push(m); new maplibregl.Marker({ color: '#17A673' }).setLngLat([data.lng, data.lat]).addTo(m); if (cur.lat && r.action === 'update' && (cur.lat !== data.lat || cur.lng !== data.lng)) new maplibregl.Marker({ color: '#D64545' }).setLngLat([cur.lng, cur.lat]).addTo(m); }
    const act = async (a, note = '') => { try { await api(`/api/admin/revisions/${id}/${a}`, { method: 'POST', body: { note } }); toast('Đã cập nhật', 'ok'); refreshPending(); PAGES.approvals(); } catch (e) { fail(e); } };
    $('#rOk') && ($('#rOk').onclick = () => act('approve'));
    $('#rNo') && ($('#rNo').onclick = async () => { const n = await confirmBox('Từ chối yêu cầu', 'Người gửi sẽ thấy lý do để chỉnh sửa và gửi lại.', { okText: 'Từ chối', danger: true, input: 'Lý do từ chối (bắt buộc)' }); if (n) act('reject', n); else if (n === '') toast('Cần nhập lý do', 'err'); });
    $('#rSubmit') && ($('#rSubmit').onclick = () => act('submit'));
    $('#rCancel') && ($('#rCancel').onclick = () => act('cancel'));
  }
};

// ---- Ads
// ---- Đội màn hình (Xanh24 Go! Kiosk): ghép nối, loại LCD/LED, PIN, kênh cập nhật, thu hồi, bản phát hành
// Khung hình màn LED: bộ điều khiển LED chỉ lấy một vùng của tín hiệu HDMI → app chỉ vẽ quảng cáo trong vùng đó
const ledDisplayForm = (v) => {
  const d = v.display || {}; const scr = String((v.metrics && v.metrics.screen) || '').split('x');
  const bw = d.base_w || +scr[0] || 1920, bh = d.base_h || +scr[1] || 1080;
  const n = (id, val, ph) => `<input class="in" id="${id}" type="number" min="0" value="${val == null ? '' : val}" placeholder="${ph}">`;
  return `<div class="field" id="fd_box"><label>Khung hình LED</label>
    <p class="sub" style="margin:0 0 8px">Box đang xuất ${esc((v.metrics && v.metrics.screen) || 'chưa rõ')}. Nếu card LED chỉ lấy một phần hình (vd. 384×192 ở góc trên trái), nhập vùng đó để quảng cáo vừa khít màn LED. Để trống vùng = dùng toàn màn hình.</p>
    <div class="row2"><div class="field"><label>Tín hiệu HDMI rộng × cao (px)</label><div style="display:flex;gap:6px">${n('fd_bw', bw, '1920')}${n('fd_bh', bh, '1080')}</div></div>
    <div class="field"><label>Vùng LED: X, Y (px, tính từ góc trên trái)</label><div style="display:flex;gap:6px">${n('fd_x', d.w ? d.x : '', '0')}${n('fd_y', d.w ? d.y : '', '0')}</div></div></div>
    <div class="row2"><div class="field"><label>Vùng LED: rộng × cao (px)</label><div style="display:flex;gap:6px">${n('fd_w', d.w, 'toàn màn')}${n('fd_h', d.h, 'toàn màn')}</div></div>
    <div class="field"><label>Cách co giãn nội dung</label><select class="in" id="fd_fit"><option value="contain" ${d.fit !== 'cover' && d.fit !== 'stretch' ? 'selected' : ''}>Vừa khít (giữ tỉ lệ, có viền đen)</option><option value="cover" ${d.fit === 'cover' ? 'selected' : ''}>Lấp đầy (giữ tỉ lệ, cắt bớt mép)</option><option value="stretch" ${d.fit === 'stretch' ? 'selected' : ''}>Kéo giãn (méo hình, phủ kín)</option></select></div></div>
    <div class="row2"><div class="field"><label>Xoay nội dung</label><select class="in" id="fd_rot">${[0, 90, 180, 270].map(r => `<option value="${r}" ${(d.rotate || 0) === r ? 'selected' : ''}>${r}°</option>`).join('')}</select></div>
    <div class="field"><label>&nbsp;</label><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="fd_qr" ${d.qr !== false ? 'checked' : ''}> Hiện QR "Đặt quảng cáo" ở góc</label>
    <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="fd_test" ${d.test ? 'checked' : ''}> Hiện khung căn chỉnh (lưới + kích thước) thay cho quảng cáo</label></div></div>
    <button class="btn sec sm" id="fd_full" type="button">Dùng toàn màn hình</button></div>`;
};
// Hẹn giờ bật/tắt màn (server/device_power.py): mỗi dòng là một khung BẬT trong các ngày đã chọn, ngoài khung là màn ngủ.
// Đồng bộ hai chiều: admin sửa ở đây → màn nhận trong ≤ 1 phút; kỹ thuật viên sửa trong Menu kỹ thuật trên máy → hiện lại ở đây.
const PW_DAYS = [[1, 'T2'], [2, 'T3'], [3, 'T4'], [4, 'T5'], [5, 'T6'], [6, 'T7'], [7, 'CN']];
const pwRow = (r = { days: [1, 2, 3, 4, 5, 6, 7], on: '07:00', off: '22:00' }) => `<div class="pwr" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:8px 0;border-top:1px solid #eef2f6">
  <span style="display:flex;gap:4px;flex-wrap:wrap">${PW_DAYS.map(([n, l]) => `<label style="display:inline-flex;align-items:center;gap:3px;font-weight:600;font-size:.85rem;padding:4px 8px;border:1px solid #d9e2ec;border-radius:99px"><input type="checkbox" data-pwd="${n}" ${r.days.includes(n) ? 'checked' : ''}>${l}</label>`).join('')}</span>
  <span>Bật <input class="in" type="time" data-pwon value="${esc(r.on)}" style="width:auto;display:inline-block"></span>
  <span>Tắt <input class="in" type="time" data-pwoff value="${esc(r.off)}" style="width:auto;display:inline-block"></span>
  <button type="button" class="btn sec sm" data-pwdel title="Xoá khung giờ">${icon('close', 14)}</button></div>`;
const powerForm = (v) => {
  const p = v.power || {}, rep = (v.metrics || {}).power, rules = (p.rules && p.rules.length) ? p.rules : [undefined];
  const synced = rep && p.rev && rep.rev === p.rev, devOld = v.paired && !rep;
  const st = !v.paired ? '' : devOld ? '<span style="color:#b42318">Ứng dụng trên màn chưa hỗ trợ hẹn giờ — cập nhật app (SB 0.2.8 / Kiosk 0.5.0 trở lên)</span>'
    : `${rep.state === 'off' ? '🌙 Màn đang <b>ngủ</b> theo lịch' : '☀️ Màn đang <b>bật</b>'}${rep.next ? ` · lần đổi tới: ${esc(rep.next)}` : ''}${rep.method ? ` · cách tắt: ${esc({ lock: 'tắt màn (Device Owner)', overlay: 'màn đen + giảm sáng (chưa Device Owner)' }[rep.method] || rep.method)}` : ''}
${rep.state !== 'off' && rep.screen === 'off' ? '<br>⚠️ <b>Màn hình thật đang tối</b> dù đang trong giờ bật: app đang thử đánh thức lại mỗi phút. Nếu vẫn tối, bấm nút nguồn trên điều khiển hoặc rút điện cắm lại.' : ''}${rep.lock_bad ? '<br>ℹ️ Máy này không tự bật lại được sau khi tắt màn, nên ngoài giờ bật màn chỉ phủ đen (đèn nền vẫn sáng).' : ''}
      <br>${!p.rev ? 'Chưa đặt lịch' : synced ? '✅ Màn đã nhận lịch này' : '⏳ Đang chờ màn nhận lịch mới (≤ 1 phút khi màn trực tuyến)'}${p.by === 'device' ? ' · lịch được sửa trên máy (Menu kỹ thuật)' : ''}${rep.hw ? ` · bo mạch: ${esc(rep.hw)}` : ''}`;
  return `<div class="field" id="pw_box" style="border:1px solid #e3e8ef;border-radius:14px;padding:12px 14px;margin-top:6px">
    <label style="display:flex;gap:8px;align-items:center;font-weight:700"><input type="checkbox" id="pw_on" ${p.on ? 'checked' : ''}> Hẹn giờ bật/tắt màn hình (giờ Việt Nam)</label>
    <div class="sub" style="margin:4px 0 6px">Mỗi dòng là một khung <b>bật</b>; ngoài các khung, màn ngủ (tắt màn, ngừng phát quảng cáo, không tính lượt phát). Giờ tắt nhỏ hơn giờ bật = bật qua đêm.</div>
    <div id="pw_rules">${rules.map(r => pwRow(r)).join('')}</div>
    <button type="button" class="btn sec sm" id="pw_add" style="margin-top:6px">${icon('plus', 14)} Thêm khung giờ</button>
    <label style="display:flex;gap:8px;align-items:center;margin-top:10px;font-size:.9rem"><input type="checkbox" id="pw_hw" ${p.hw ? 'checked' : ''}> Thử gửi lệnh hẹn giờ <b>tắt/bật nguồn</b> cho bo mạch (chỉ một số bo màn quảng cáo hỗ trợ; không hỗ trợ thì màn chỉ ngủ)</label>
    ${st ? `<div class="sub" style="margin-top:8px">${st}</div>` : ''}</div>`;
};
const powerBind = () => {
  const bindDel = () => $$('[data-pwdel]').forEach(b => b.onclick = () => { b.closest('.pwr').remove(); });
  const on = () => { if ($('#pw_on') && !$('#pw_on').checked) { $('#pw_on').checked = true; toast('Đã bật hẹn giờ cho màn này', 'ok'); } };
  $('#pw_add') && ($('#pw_add').onclick = () => { $('#pw_rules').insertAdjacentHTML('beforeend', pwRow()); bindDel(); on(); });
  // sửa giờ / ngày tức là muốn hẹn giờ: tự tích ô bật (trước đây dễ quên tích → lưu lịch nhưng màn không tắt)
  $('#pw_rules') && $('#pw_rules').addEventListener('change', on);
  bindDel();
};
const powerRead = () => ({
  on: $('#pw_on').checked, hw: $('#pw_hw').checked,
  rules: $$('#pw_rules .pwr').map(r => ({ days: [...r.querySelectorAll('[data-pwd]')].filter(x => x.checked).map(x => +x.dataset.pwd), on: r.querySelector('[data-pwon]').value, off: r.querySelector('[data-pwoff]').value })).filter(r => r.on && r.off),
});
const powerChanged = (pw, old) => JSON.stringify([pw.on, pw.hw, pw.rules]) !== JSON.stringify([!!old.on, !!old.hw, old.rules || []]);
const ledDisplayRead = () => {
  const v = id => { const s = $('#' + id).value.trim(); return s === '' ? null : +s; };
  return { base_w: v('fd_bw'), base_h: v('fd_bh'), x: v('fd_x'), y: v('fd_y'), w: v('fd_w'), h: v('fd_h'), fit: $('#fd_fit').value, rotate: +$('#fd_rot').value, qr: $('#fd_qr').checked, test: $('#fd_test').checked };
};

// Tin của trường trên màn chờ kiosk trường học (server/campus_news.py): quét ngay, ẩn hoặc hiện từng tin
const campusNewsBox = (v) => `<div class="field" id="cn_box" style="border:1px solid #e3e8ef;border-radius:14px;padding:12px 14px;margin-top:6px">
    <b>📰 Tin của trường trên màn chờ</b>
    <div class="sub" style="margin:4px 0 8px">Tự quét trang web của trường 2 giờ một lần, cả ngày lẫn đêm. Dùng chung cho mọi màn của trường.</div>
    <button type="button" class="btn pri sm" id="cn_scan">Quét ngay</button> <span class="sub" id="cn_last"></span>
    <div id="cn_list" class="sub" style="margin-top:8px">Đang tải…</div>
    <a class="sub" href="/sb/admin?b=${esc(encodeURIComponent(v.building))}" target="_blank" rel="noopener">Mở trang quản trị của trường</a></div>`;
const campusNewsLoad = async (slug) => {
  const url = `/api/admin/campus-news/${encodeURIComponent(slug)}`, box = $('#cn_box');
  const live = () => box && box.isConnected; // hộp thoại có thể đã đóng khi quét xong
  const day = (x) => new Date(x * 1000).toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' });
  const show = async () => {
    try {
      const d = await api(url), l = d.last || {};
      if (!live()) return;
      $('#cn_last').textContent = l.at ? `Quét lần cuối ${fmtTime(l.at)}: thêm ${l.added || 0} tin${(l.errors || []).length ? ` · lỗi: ${l.errors[0]}` : ''}` : 'Chưa quét lần nào';
      $('#cn_list').innerHTML = d.items.length ? d.items.map(x => `<div style="display:flex;gap:10px;align-items:center;padding:8px 0;border-top:1px solid #eef1f5${x.hidden ? ';opacity:.55' : ''}">
        ${x.image ? `<img src="${esc(x.image)}" alt="" style="width:72px;height:50px;object-fit:cover;border-radius:8px;flex:none">` : ''}
        <div style="flex:1;min-width:0"><b>${esc(x.title)}</b><div class="sub">${x.on ? 'Đang chiếu' : x.hidden ? 'Đã ẩn' : 'Tin cũ, không chiếu'}${x.date ? ' · đăng ' + day(x.date) : ''}${x.event_at ? ' · diễn ra ' + day(x.event_at) : ''} · <a href="${esc(x.url)}" target="_blank" rel="noopener">bài gốc</a></div></div>
        <button type="button" class="btn sec sm" data-cnh="${esc(x.id)}" data-v="${x.hidden ? 0 : 1}">${x.hidden ? 'Hiện lại' : 'Ẩn'}</button></div>`).join('') : 'Chưa có tin. Bấm Quét ngay để lấy tin đầu tiên.';
      box.querySelectorAll('[data-cnh]').forEach(b => b.onclick = async () => {
        b.disabled = true;
        try { await api(`${url}/${b.dataset.cnh}`, { method: 'PUT', body: { hidden: b.dataset.v === '1' } }); } catch (e) { fail(e); }
        if (live()) show();
      });
    } catch (e) { if (live()) $('#cn_list').textContent = e.message; }
  };
  $('#cn_scan').onclick = async () => {
    const b = $('#cn_scan'); b.disabled = true; b.textContent = 'Đang quét, khoảng 2 phút…';
    try {
      const r = await api(`${url}/scan`, { method: 'POST' });
      toast(r.left ? `Đã thêm ${r.added} tin. Còn ${r.left} bài, bấm Quét ngay lần nữa để lấy tiếp` : `Đã quét xong, thêm ${r.added} tin`, 'ok');
    } catch (e) { fail(e); }
    if (!live()) return;
    b.disabled = false; b.textContent = 'Quét ngay'; show();
  };
  show();
};

PAGES.fleet = async () => {
  const mng = can('devices.manage');
  setHead('Đội màn hình', 'Ứng dụng Xanh24 Go! Kiosk trên màn LCD cảm ứng và màn LED quảng cáo', (mng ? `<a class="btn sm" href="/sb/admin/" target="_blank" rel="noopener">Smart Building</a> <button class="btn pri sm" id="flPair">${icon('plus', 16)} Ghép nối màn hình</button>` : ''));
  const [d, rel] = await Promise.all([api('/api/admin/fleet'), api('/api/admin/releases')]);
  if (!d.enabled) { $('#page').innerHTML = `<div class="card"><div class="empty">API thiết bị v1 chưa bật trên máy chủ (biến môi trường <b>XANH24_DEVICE_V1=1</b>).</div></div>`; return; }
  const prof = { lcd: 'LCD cảm ứng', led: 'LED quảng cáo', sb: 'SB · toà nhà' };
  const mb = (v) => v == null ? '—' : v >= 1024 ? (v / 1024).toFixed(1) + ' GB' : v + ' MB';
  // Nền tảng Xanh24 Go! (mã WEB): màn ảo là các vùng quảng cáo trên web xanh24.com, không cần ghép app
  d.items.sort((a, b) => (b.code === 'WEB') - (a.code === 'WEB'));
  const paired = d.items.filter(i => i.paired), on = paired.filter(i => i.online).length, nWeb = d.items.filter(i => i.code === 'WEB').length;
  $('#page').innerHTML = `
    <div class="card" style="margin-bottom:16px"><div class="card-b" style="display:flex;gap:24px;flex-wrap:wrap">
      <div><b style="font-size:1.4rem">${on}/${paired.length}</b><div class="sub">màn đã ghép đang trực tuyến</div></div>
      <div><b style="font-size:1.4rem">${paired.filter(i => i.profile === 'lcd').length} · ${paired.filter(i => i.profile === 'led').length} · ${paired.filter(i => i.profile === 'sb').length}</b><div class="sub">LCD · LED · SB</div></div>
      <div><b style="font-size:1.4rem">${d.items.length - paired.length - nWeb}</b><div class="sub">màn chưa ghép app mới</div></div>
      ${d.pending.length ? `<div><b style="font-size:1.4rem">${d.pending.length}</b><div class="sub">mã ghép đang chờ: ${d.pending.map(p => `<b>${esc(p.code)}</b>${p.info?.app === 'go-kiosk-led' ? ' (LED)' : p.info?.app === 'go-sb' ? ' (SB)' : p.info?.app === 'go-kiosk' ? ' (LCD)' : ''}`).join(', ')}</div></div>` : ''}</div></div>
    <div class="card"><table class="tbl"><thead><tr><th>Trạng thái</th><th>Màn hình</th><th>Loại · kênh</th><th>Ứng dụng</th><th>Máy</th><th>Lần cuối</th><th></th></tr></thead><tbody>
    ${d.items.map(v => { const m = v.metrics || {}; if (v.code === 'WEB') return `<tr style="background:#FFF7ED"><td><span class="devdot ${v.active ? 'on' : ''}"></span>${v.active ? 'Luôn bật' : 'Đã tắt'}</td>
      <td><div class="name">🌐 ${esc(v.name)}</div><div class="sub">WEB · vùng quảng cáo trên bản đồ, Sự kiện, Mai, Cá nhân, Đối tác</div></td>
      <td>Nền tảng web<div class="sub">không cần ghép app</div></td><td>—</td><td class="sub">Đối tác chọn được khi đặt chiến dịch</td><td></td>
      <td style="text-align:right;white-space:nowrap"><a class="btn sec sm" href="#/ads">Quảng cáo trên web</a></td></tr>`; return `<tr><td><span class="devdot ${v.online ? 'on' : ''}"></span>${!v.paired ? 'Chưa ghép' : v.online ? 'Trực tuyến' : 'Mất kết nối'}</td>
      <td><div class="name">${esc(v.name)}</div><div class="sub">${esc(v.code)}${v.address ? ' · ' + esc(v.address) : ''}</div></td>
      <td>${v.paired ? `${esc(prof[v.profile] || v.profile)}<div class="sub">${v.channel === 'pilot' ? 'Thử nghiệm' : 'Chính thức'}${v.has_pin ? '' : ' · <span style="color:#b42318">chưa đặt PIN</span>'}</div>` : '—'}</td>
      <td>${v.paired ? `${esc(m.app_version || '—')}<div class="sub">${m.device_owner ? 'Device Owner' : 'Chưa Device Owner'}${m.lock_task ? ' · khoá màn' : ''}</div>` : '—'}</td>
      <td class="sub">${v.paired ? `${esc(m.model || v.info?.model || '')} · Android ${esc(m.android || v.info?.android || '?')}<br>RAM trống ${mb(m.ram_free_mb)} · bộ nhớ trống ${mb(m.storage_free_mb)}${m.net ? ' · ' + esc(m.net) : ''}<br>Lượt phát 24h: <b>${v.plays_24h || 0}</b>${m.plays_pending ? ` · chờ gửi ${m.plays_pending}` : ''}${m.now_playing && !['standby', 'kiosk-web'].includes(m.now_playing) ? ' · đang phát: ' + esc(m.now_playing.replace(/^\d+:/, '')) : ''}` : ''}</td>
      <td class="sub">${v.paired ? ago(v.last_seen) : ''}</td>
      <td style="text-align:right;white-space:nowrap">${v.campus_news && mng ? `<button class="btn sec sm" data-fl="${esc(v.uid)}" data-news="1">📰 Tin của trường</button> ` : ''}${v.paired && mng ? `<button class="btn sec sm" data-fl="${esc(v.uid)}">${icon('edit', 16)} Quản lý</button>` : ''}</td></tr>`; }).join('')}</tbody></table></div>
    <div class="card" style="margin-top:16px"><div class="card-h"><h3>Bản phát hành Xanh24 Go! Kiosk</h3></div>
    ${rel.items.length ? `<table class="tbl"><thead><tr><th>Phiên bản</th><th>Kênh</th><th>Kích thước</th><th>SHA-256</th><th>Ngày</th><th></th></tr></thead><tbody>
    ${rel.items.map(r => `<tr><td><b>${r.app === 'go-kiosk-led' ? 'LED' : r.app === 'go-sb' ? 'SB' : r.app === 'go-mai' ? 'Xanh24 Go! Cho ông bà' : r.app === 'go-app' ? 'Xanh24 Go! (mọi người)' : 'LCD'} ${esc(r.version_name)}</b><div class="sub">mã ${r.version_code}${r.active ? '' : ' · đã tắt'}</div></td><td>${r.channel === 'stable' ? 'Chính thức' : 'Thử nghiệm'}</td><td>${(r.size / 1048576).toFixed(1)} MB</td><td class="sub" style="font-family:monospace">${esc(r.sha256.slice(0, 16))}…</td><td class="sub">${fmtTime(r.created_at)}<br>${esc(r.created_by)}</td>
      <td style="text-align:right;white-space:nowrap">${mng ? `${r.channel === 'pilot' && r.active ? `<button class="btn pri sm" data-rel="${r.id}" data-act="stable">Đưa lên chính thức</button> ` : ''}<button class="btn sec sm" data-rel="${r.id}" data-act="${r.active ? 'off' : 'on'}">${r.active ? 'Tắt' : 'Bật lại'}</button>` : ''}</td></tr>`).join('')}</tbody></table>`
    : '<div class="empty">Chưa có bản phát hành. CI tự đăng bản mới sau mỗi lần build.</div>'}
    <div class="card-b note" style="border:0">Màn hình tự kiểm tra bản mới mỗi ngày (khung 2–4 giờ sáng) và khi khởi động. Màn kênh <b>Thử nghiệm</b> nhận bản mới trước; khi ổn, bấm “Đưa lên chính thức” để mọi màn cùng cập nhật. Tệp APK cũng có ở trang <a href="/download" target="_blank">/download</a> (cần PIN).</div></div>`;
  $('#flPair') && ($('#flPair').onclick = () => {
    modal(`<div class="mh"><h3>Ghép nối màn hình</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <p class="sub">Mở app Xanh24 Go! (Kiosk, LED hoặc SB) trên màn hình mới, nhập mã 6 số đang hiện. Mã có hiệu lực 10 phút. Loại màn hình tự nhận theo app.</p>
      <div class="row2"><div class="field"><label>Mã ghép nối</label><input class="in" id="fp_code" inputmode="numeric" maxlength="6" placeholder="123456" style="font-size:1.4rem;letter-spacing:.2em"></div>
      <div class="field"><label>Loại màn hình</label><select class="in" id="fp_prof"><option value="auto" selected>Tự nhận theo ứng dụng trên máy</option><option value="lcd">LCD cảm ứng (quảng cáo + bản đồ)</option><option value="led">LED ngoài trời (chỉ quảng cáo)</option><option value="sb">SB · kiosk toà nhà (Xanh24 Go! SB)</option></select></div></div>
      <div class="field"><label>Gắn vào màn hình</label><select class="in" id="fp_dev">${d.items.map(v => `<option value="${esc(v.code)}">${esc(v.code)} — ${esc(v.name)}${v.paired ? ' (đang có thiết bị)' : ''}</option>`).join('')}</select></div>
      <p class="sub">Chưa có màn trong danh sách? Thêm ở mục Màn hình kiosk trước.</p></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="fp_ok">Ghép nối</button></div>`);
    $('#fp_ok').onclick = async () => {
      const body = { code: $('#fp_code').value.trim(), device_code: $('#fp_dev').value, profile: $('#fp_prof').value };
      try { await api('/api/admin/fleet/pair', { method: 'POST', body }); }
      catch (e) {
        if (!/thiết bị khác/.test(e.message || '')) return fail(e);
        if (await confirmBox('Thay thiết bị', 'Màn này đang gắn với một thiết bị khác. Thu hồi thiết bị cũ và gắn thiết bị mới?', { danger: true, okText: 'Thay thế' }) === null) return;
        try { await api('/api/admin/fleet/pair', { method: 'POST', body: { ...body, replace: true } }); } catch (e2) { return fail(e2); }
      }
      closeModal(); toast('Đã ghép nối. Màn hình sẽ tự nhận trong vài giây', 'ok'); PAGES.fleet();
    };
  });
  $$('[data-fl]').forEach(b => b.onclick = () => {
    const v = d.items.find(x => x.uid === b.dataset.fl);
    modal(`<div class="mh"><h3>${esc(v.code)} · ${esc(v.name)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row2"><div class="field"><label>Loại màn hình</label><select class="in" id="fm_prof"><option value="lcd" ${v.profile === 'lcd' ? 'selected' : ''}>LCD cảm ứng</option><option value="led" ${v.profile === 'led' ? 'selected' : ''}>LED quảng cáo</option><option value="sb" ${v.profile === 'sb' ? 'selected' : ''}>SB · kiosk toà nhà</option></select></div>
      <div class="field"><label>Kênh cập nhật</label><select class="in" id="fm_ch"><option value="stable" ${v.channel !== 'pilot' ? 'selected' : ''}>Chính thức</option><option value="pilot" ${v.channel === 'pilot' ? 'selected' : ''}>Thử nghiệm (nhận bản mới trước)</option></select></div></div>
      <div class="field"><label>PIN menu kỹ thuật (6–8 số, để trống nếu không đổi)</label><input class="in" id="fm_pin" inputmode="numeric" maxlength="8" autocomplete="off"></div>
      ${v.profile === 'led' ? ledDisplayForm(v) : ''}
      ${v.profile === 'sb' ? `<div class="field"><label>Chiều màn hình</label><select class="in" id="fm_or">${[['', 'Theo hồ sơ toà nhà (mặc định: dọc)'], ['portrait', 'Màn dọc'], ['landscape', 'Màn ngang']].map(([k, l]) => `<option value="${k}" ${k === (v.orient || '') ? 'selected' : ''}>${l}</option>`).join('')}</select><p class="sub">Màn đang bật tự đổi giao diện trong khoảng 1 phút sau khi lưu.</p></div>` : ''}
      ${v.campus_news ? campusNewsBox(v) : ''}
      ${powerForm(v)}
      <p class="sub">Ghép lúc ${fmtTime(v.paired_at)} bởi ${esc(v.paired_by || '')} · mã thiết bị ${esc(v.uid)}</p>
      <div id="fm_logs" class="sub">Đang tải nhật ký…</div></div>
      <div class="mf"><button class="btn no" id="fm_rev" style="margin-right:auto">Thu hồi</button><button class="btn sec" data-close>Đóng</button><button class="btn pri" id="fm_save">Lưu</button></div>`, { wide: true });
    powerBind();
    if (v.campus_news) campusNewsLoad(v.building);
    if (b.dataset.news) $('#cn_box').scrollIntoView({ block: 'start' });
    $('#fd_full') && ($('#fd_full').onclick = () => { ['fd_x', 'fd_y', 'fd_w', 'fd_h'].forEach(k => { $('#' + k).value = ''; }); });
    api(`/api/admin/fleet/${encodeURIComponent(v.uid)}/logs`).then(r => { $('#fm_logs').innerHTML = r.items.length ? `<b>Nhật ký gần đây</b><br>${r.items.slice(0, 20).map(l => `${fmtTime(l.at)} · ${esc(l.level)} · ${esc(l.type)} ${esc(l.message || '')}`).join('<br>')}` : 'Chưa có nhật ký'; }).catch(() => { $('#fm_logs').textContent = ''; });
    $('#fm_save').onclick = async () => {
      try {
        const body = { profile: $('#fm_prof').value }; if ($('#fm_pin').value) body.pin = $('#fm_pin').value;
        if ($('#fd_box')) body.display = ledDisplayRead();
        if ($('#fm_or') && $('#fm_or').value !== (v.orient || '')) body.orient = $('#fm_or').value;
        const pw = powerRead();
        if (pw.on && !pw.rules.length) return toast('Thêm ít nhất một khung giờ bật (chọn ngày, giờ bật, giờ tắt)', 'err');
        if (powerChanged(pw, v.power || {})) body.power = pw;
        await api(`/api/admin/fleet/${encodeURIComponent(v.uid)}`, { method: 'PUT', body });
        if ($('#fm_ch').value !== (v.channel || 'stable')) await api(`/api/admin/fleet/${encodeURIComponent(v.uid)}/channel`, { method: 'PUT', body: { channel: $('#fm_ch').value } });
        closeModal(); toast('Đã lưu', 'ok'); PAGES.fleet();
      } catch (e) { fail(e); }
    };
    $('#fm_rev').onclick = async () => {
      if (await confirmBox('Thu hồi thiết bị', 'Màn hình sẽ ngừng nhận nội dung và quay về màn ghép nối. Tiếp tục?', { danger: true, okText: 'Thu hồi' }) === null) return;
      try { await api(`/api/admin/fleet/${encodeURIComponent(v.uid)}/revoke`, { method: 'POST' }); closeModal(); PAGES.fleet(); } catch (e) { fail(e); }
    };
  });
  $$('[data-rel]').forEach(b => b.onclick = async () => {
    const body = b.dataset.act === 'stable' ? { channel: 'stable' } : { active: b.dataset.act === 'on' };
    if (b.dataset.act === 'stable' && await confirmBox('Đưa lên chính thức', 'Mọi màn kênh chính thức sẽ tự cập nhật bản này trong lần kiểm tra hằng ngày tới. Tiếp tục?', { okText: 'Đưa lên' }) === null) return;
    try { await api(`/api/admin/releases/${b.dataset.rel}`, { method: 'PUT', body }); PAGES.fleet(); } catch (e) { fail(e); }
  });
};

// Chọn màn phát quảng cáo: nhóm theo loại (LED chỉ quảng cáo / LCD tương tác / toà nhà) + trạng thái trực tuyến
const screenPicker = (devs, fleet, selected) => {
  const fl = {}; ((fleet && fleet.items) || []).forEach(f => { fl[f.code] = f; });
  const now = Date.now() / 1000, onSec = (fleet && fleet.online_sec) || 180;
  const sel = new Set(selected || []);
  const groups = [
    ['led', 'Màn LED · chỉ phát quảng cáo (không tương tác)', '#7A3EB1'],
    ['lcd', 'Màn LCD cảm ứng · tương tác (bản đồ + quảng cáo)', '#1E4FA0'],
    ['web', 'Nền tảng Xanh24 Go! · vùng quảng cáo trên web xanh24.com', '#C2410C'],
    ['sb', 'Màn toà nhà (SB) · chỉ nhận quảng cáo chọn đúng màn', '#0E6B58'],
    ['none', 'Chưa ghép thiết bị · chưa phát được', '#8A94A6'],
  ];
  const kind = (dv) => { if (dv.code === 'WEB') return 'web'; const f = fl[dv.code]; return f && f.paired ? f.profile : 'none'; };
  const status = (dv) => {
    const f = fl[dv.code];
    if (!dv.active) return ['Ngừng hoạt động', false, '#b42318'];
    if (dv.code === 'WEB') return ['Luôn bật trên web', true, '#17A673'];
    if (f && f.paired) return f.online ? ['Trực tuyến', true, '#17A673'] : ['Mất kết nối' + (f.last_seen ? ' · ' + fmtTime(f.last_seen) : ''), false, '#b54708'];
    if (dv.last_seen && now - dv.last_seen < onSec) return ['Trực tuyến (bản web)', true, '#17A673'];
    return ['Chưa ghép', false, '#8A94A6'];
  };
  const rows = groups.map(([k, label, col]) => {
    const list = devs.items.filter(dv => kind(dv) === k);
    if (!list.length) return '';
    const on = list.filter(dv => status(dv)[1]).length;
    return `<div class="spk-g" data-g="${k}" style="margin-bottom:10px">
      <div style="display:flex;align-items:center;gap:8px;padding:6px 8px;background:${col}14;border-left:4px solid ${col};border-radius:6px">
        <b style="color:${col};font-size:.85rem;flex:1">${label}</b><span class="sub" style="font-size:.75rem">${on}/${list.length} trực tuyến</span>
        <button type="button" class="btn sec sm" data-spk-all="${k}">Chọn cả nhóm</button></div>
      ${list.map(dv => { const [st, ok, sc] = status(dv); return `<label style="display:flex;align-items:center;gap:10px;padding:5px 8px;border-bottom:1px solid #EEF1F5;cursor:pointer;${dv.active ? '' : 'opacity:.55'}">
        <input type="checkbox" value="${esc(dv.code)}" ${sel.has(dv.code) ? 'checked' : ''}>
        <span class="devdot ${ok ? 'on' : ''}" style="${ok ? '' : 'background:' + sc}"></span>
        <b style="min-width:58px">${esc(dv.code)}</b><span style="flex:1">${esc(dv.name || '')}</span>
        <span style="font-size:.75rem;color:${sc};white-space:nowrap">${esc(st)}</span></label>`; }).join('')}</div>`;
  }).join('');
  return `<div id="a_dev" style="max-height:280px;overflow:auto;border:1px solid #DCE2EA;border-radius:10px;padding:8px">${rows || '<div class="sub">Chưa có màn hình</div>'}</div>
    <div class="sub" id="a_dev_sum" style="margin-top:6px;font-size:.8rem"></div>`;
};
const screenPickerWire = () => {
  const sum = () => { const c = [...$$('#a_dev input:checked')].map(i => i.value); $('#a_dev_sum').innerHTML = c.length ? `Đã chọn ${c.length} màn: ${esc(c.join(', '))}` : 'Chưa chọn màn nào = phát trên <b>mọi màn công cộng</b> (LED + LCD), <b>không</b> gồm màn toà nhà'; };
  $$('#a_dev input').forEach(i => { i.onchange = sum; });
  $$('[data-spk-all]').forEach(b => { b.onclick = () => { const box = $$(`.spk-g[data-g="${b.dataset.spkAll}"] input`); const all = box.every(i => i.checked); box.forEach(i => { i.checked = !all; }); sum(); }; });
  sum();
};
const screenPickerValue = () => [...$$('#a_dev input:checked')].map(i => i.value);

// ---- Rà soát quảng cáo (server/ad_review.py): che logo công cụ AI, rà nội dung để tự duyệt. AR.enabled = false thì mọi thứ như cũ.
let AR = { enabled: false, settings: {}, items: {} };
const arOwn = (u) => /^\/(uploads|media)\/[^?#]+\.(jpe?g|png|webp|mp4|webm|mov|m4v)$/i.test(u || '');
const arTools = (r) => [...new Set((r.boxes || []).map(b => b.tool).filter(Boolean))].join(', ');
function arHtml(r) { // kết quả rà của một tệp, dùng chung cho thẻ quảng cáo, hộp sửa và tab đối tác
  if (!r) return '';
  const t = arTools(r), out = [];
  if (r.logo === 'covered') out.push(`<span class="tag green">Đã che logo AI${t ? ': ' + esc(t) : ''}</span>`);
  if (r.logo === 'found') out.push(`<span class="tag amber">Có logo AI chưa che${t ? ': ' + esc(t) : ''}</span>`);
  if (r.logo === 'left') out.push('<span class="tag amber">Logo AI chưa che hết</span>');
  if (r.logo === 'big') out.push('<span class="tag amber">Logo AI quá lớn, cần khoanh tay</span>');
  if (r.logo === 'none') out.push('<span class="tag">Không thấy logo AI</span>');
  if (r.verdict === 'ok') out.push('<span class="tag green">Nội dung đạt</span>');
  if (r.verdict === 'hold') out.push('<span class="tag amber">Nội dung cần người xem</span>');
  if (r.sound === 'unheard') out.push('<span class="tag amber">Chưa nghe được tiếng</span>');
  const why = (r.flags || []).map(f => `<li><b>${esc(f.label)}</b>: ${esc(f.why)}</li>`).join('');
  return `<div class="ar-tags">${out.join('')}</div>${r.summary ? `<div class="sub ar-sum">${esc(r.summary)}</div>` : ''}${why ? `<ul class="ar-why">${why}</ul>` : ''}`
    + (r.orig_url ? `<div class="sub ar-sum"><a href="${esc(r.orig_url)}" target="_blank" rel="noopener">Xem bản gốc</a></div>` : '');
}
// Rà rồi che một tệp. say(chữ) báo tiến độ. Trả kết quả cuối; AI lỗi → ném lỗi, nơi gọi vẫn cho lưu (chờ người duyệt).
async function arRun(url, say) {
  const both = !can('ads.publish');
  say(both ? 'AI đang tìm logo và rà nội dung, video mất khoảng nửa phút…' : 'AI đang tìm logo AI, video mất khoảng nửa phút…');
  let r = (await api('/api/admin/ad-review/scan', { method: 'POST', body: { url } })).review;
  AR.items[r.url] = r;
  if (r.logo === 'found') {
    say(`Thấy logo ${esc(arTools(r) || 'AI')}, đang che…`);
    r = (await api('/api/admin/ad-review/clean', { method: 'POST', body: { url } })).review;
    AR.items[r.url] = r;
  }
  return r;
}
const arWants = () => AR.enabled && (AR.settings.logo || !can('ads.publish'));
// Tự khoanh vùng che. Luôn làm trên bản gốc để không che chồng lên bản đã che.
function arEditor(ad) {
  const r = AR.items[ad.media_url], src = r?.orig_url || ad.media_url, vid = ad.media_type === 'video';
  const boxes = (r && ['found', 'big', 'left', 'covered'].includes(r.logo) ? r.boxes : []).map(b => ({ ...b }));
  modal(`<div class="mh"><h3>Che logo AI</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
    <p class="sub" style="margin:0 0 10px">Kéo chuột (hoặc ngón tay) trên hình để khoanh vùng cần che.${vid ? ' Tua video tới đoạn có logo trước khi khoanh.' : ''}</p>
    <div class="ar-stage"><div class="ar-fit">${vid ? `<video id="arM" src="${esc(src)}" muted playsinline preload="auto"></video>` : `<img id="arM" src="${esc(src)}" alt="" draggable="false">`}<div class="ar-ov" id="arOv"></div></div></div>
    ${vid ? '<div class="ar-seek"><input type="range" id="arT" min="0" max="1" step="0.05" value="0" aria-label="Tua video"><span id="arTt">0,0 giây</span></div>' : ''}
    <div id="arL"></div>
    <label class="ar-chk"><input type="checkbox" id="arLb" ${AR.settings.label ? 'checked' : ''}> Gắn nhãn nhỏ “Tạo bằng AI” thay cho logo</label></div>
    <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="arGo">Che và thay tệp</button></div>`, { wide: true });
  const ov = $('#arOv'), m = $('#arM'), sec = (t) => (+t).toFixed(1).replace('.', ',');
  const now = () => vid ? m.currentTime : 0, active = (b) => (b.t0 == null || now() >= b.t0) && (b.t1 == null || now() <= b.t1);
  const box = (b, i) => `<div class="ar-box" style="left:${b.box[0] * 100}%;top:${b.box[1] * 100}%;width:${b.box[2] * 100}%;height:${b.box[3] * 100}%"><i>${i + 1}</i></div>`;
  const drawOv = () => { ov.innerHTML = boxes.map((b, i) => active(b) ? box(b, i) : '').join(''); };
  const draw = () => {
    drawOv(); $('#arGo').disabled = !boxes.length;
    $('#arL').innerHTML = boxes.map((b, i) => `<div class="ar-row"><b>Vùng ${i + 1}</b><span class="sub">${esc(b.tool || 'tự khoanh')}</span>
      ${vid ? `<label>từ giây <input class="in" type="number" min="0" step="0.1" data-t="t0" data-i="${i}" value="${b.t0 ?? ''}" placeholder="đầu"></label><label>đến <input class="in" type="number" min="0" step="0.1" data-t="t1" data-i="${i}" value="${b.t1 ?? ''}" placeholder="cuối"></label>` : ''}
      <button class="btn no sm" data-rm="${i}">Bỏ</button></div>`).join('') || '<div class="sub" style="margin:10px 0">Chưa có vùng nào.</div>';
    $$('#arL [data-rm]').forEach(x => { x.onclick = () => { boxes.splice(+x.dataset.rm, 1); draw(); }; });
    $$('#arL [data-t]').forEach(x => { x.onchange = () => { boxes[+x.dataset.i][x.dataset.t] = x.value === '' ? null : +x.value; drawOv(); }; });
  };
  let from = null;
  const at = (e) => { const c = ov.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - c.left) / c.width)), Math.min(1, Math.max(0, (e.clientY - c.top) / c.height))]; };
  const rect = (p) => [Math.min(from[0], p[0]), Math.min(from[1], p[1]), Math.abs(p[0] - from[0]), Math.abs(p[1] - from[1])];
  ov.onpointerdown = (e) => { e.preventDefault(); ov.setPointerCapture(e.pointerId); from = at(e); };
  ov.onpointermove = (e) => { if (from) { drawOv(); ov.insertAdjacentHTML('beforeend', box({ box: rect(at(e)) }, boxes.length)); } };
  ov.onpointerup = (e) => { if (!from) return; const b = rect(at(e)); from = null; if (b[2] > .006 && b[3] > .006) boxes.push({ tool: '', box: b, t0: null, t1: null }); draw(); };
  ov.onpointercancel = () => { from = null; drawOv(); };
  if (vid) {
    m.onloadedmetadata = () => { $('#arT').max = m.duration || 1; };
    m.ontimeupdate = m.onseeked = () => { $('#arTt').textContent = sec(m.currentTime) + ' giây'; drawOv(); };
    $('#arT').oninput = () => { m.currentTime = +$('#arT').value; };
  }
  draw();
  $('#arGo').onclick = async () => {
    const b = $('#arGo'); b.disabled = true; b.textContent = 'Đang che…';
    try { await api('/api/admin/ad-review/clean', { method: 'POST', body: { url: src, boxes, label: $('#arLb').checked, ad_id: ad.id } }); if (b.isConnected) closeModal(); toast('Đã che và thay tệp, bản gốc vẫn giữ', 'ok'); if (location.hash.startsWith('#/ads')) PAGES.ads(); }
    catch (e) { fail(e); b.disabled = false; b.textContent = 'Che và thay tệp'; }
  };
}

PAGES.ads = async () => {
  setHead('Quảng cáo màn hình chờ', 'Nội dung phát khi kiosk không có thao tác (idle)', can('ads.propose') ? `<button class="btn pri sm" id="adNew">${icon('plus', 16)} Thêm nội dung</button>` : '');
  const [d, devs, fleet, web, ar] = await Promise.all([api('/api/admin/ads'), api('/api/admin/devices'), api('/api/admin/fleet').catch(() => null), api('/api/admin/web-ads').catch(() => null), api('/api/admin/ad-review').catch(() => null)]);
  AR = ar || { enabled: false, settings: {}, items: {} };
  // Video: tuỳ chọn âm thanh lưu dạng JSON trong cột html (cột này chỉ dùng cho loại HTML) → không cần đổi cấu trúc CSDL
  const adSound = (a) => { try { return JSON.parse(a.html || '{}').sound !== false; } catch (e) { return true; } };
  const prev = (a) => a.media_type === 'image' ? `<img src="${esc(a.media_url)}">` : a.media_type === 'video' ? `<video src="${esc(a.media_url)}" muted></video>` : a.media_type === 'url' ? `<div class="empty" style="color:#fff">${esc(a.media_url)}</div>` : a.html;
  $('#page').innerHTML = `<div class="note info" style="margin-bottom:16px">Nội dung phát theo thứ tự ưu tiên (cao trước). ${AR.enabled && AR.settings.auto_staff ? 'Nội dung co-worker gửi được AI rà soát: đạt thì phát luôn, còn vướng thì chờ Admin S1 duyệt.' : 'Co-worker tạo nội dung ở trạng thái chờ duyệt; Admin S1 duyệt để phát.'} Có thể giới hạn theo thời gian, thiết bị hoặc phường.</div>
    ${web ? `<div class="card" style="margin-bottom:16px;border-left:4px solid #C2410C"><div class="card-b" style="display:flex;gap:16px;align-items:center;flex-wrap:wrap">
      <div style="flex:1;min-width:240px"><b>🌐 Nền tảng Xanh24 Go! (web xanh24.com)</b><div class="sub" style="font-size:.82rem;margin-top:4px">Vùng quảng cáo trên bản đồ, Sự kiện, Mai, trang Cá nhân và cổng Đối tác. Chọn màn <b>WEB</b> khi đăng nội dung để chỉ phát trên web. Đối tác cũng chọn được nền tảng này khi đặt chiến dịch. Đang hiện: <b>${web.live}</b> nội dung.</div></div>
      <label style="display:flex;gap:6px;align-items:center;font-size:.88rem"><input type="checkbox" id="wOn" ${web.settings.on ? 'checked' : ''} ${can('ads.publish') ? '' : 'disabled'}> Bật vùng quảng cáo trên web</label>
      <label style="display:flex;gap:6px;align-items:center;font-size:.88rem" title="Nội dung không chọn màn nào (đang phát trên mọi màn công cộng) cũng hiện trên web"><input type="checkbox" id="wGen" ${web.settings.general ? 'checked' : ''} ${can('ads.publish') ? '' : 'disabled'}> Hiện cả quảng cáo chung đang phát</label></div></div>` : ''}
    ${AR.enabled && can('ads.publish') ? `<div class="card" style="margin-bottom:16px;border-left:4px solid #17A673"><div class="card-b"><b>AI rà soát quảng cáo tải lên</b>
      <div class="sub" style="font-size:.82rem;margin:4px 0 10px">Tệp do admin tải chỉ qua bước che logo. Tệp của co-worker và đối tác được rà thêm nội dung, có điểm nào vướng thì chờ bạn duyệt.</div>
      <div class="ar-set">${[['logo', 'Tìm và che logo AI'], ['label', 'Gắn nhãn “Tạo bằng AI” chỗ logo'], ['auto_staff', 'Tự duyệt nội dung của co-worker'], ['auto_partner', 'Tự duyệt quảng cáo đối tác đã trả tiền']].map(([k, l]) => `<label class="ar-chk"><input type="checkbox" data-ars="${k}" ${AR.settings[k] ? 'checked' : ''}> ${l}</label>`).join('')}</div>
      ${AR.settings.logo ? `<div class="ar-sweep"><button class="btn pri sm" id="arAll">Quét logo AI tất cả quảng cáo</button><span class="sub" id="arAllS">${AR.todo ? `Còn ${AR.todo} tệp chưa quét, gồm cả đang phát, đã dừng và do admin tải. Hệ thống tự quét dần 5 phút một lượt; bấm để quét ngay.` : 'Mọi quảng cáo đã được quét. Bấm để quét lại từ đầu.'}</span></div>` : ''}</div></div>` : ''}
    <div class="grid g3">${d.items.map(a => `<div class="card"><div class="card-b"><div class="adprev">${prev(a)}</div>
      <div style="display:flex;gap:8px;align-items:center;margin-top:12px"><b style="flex:1">${esc(a.title)}</b>${statusTag(a.status === 'published' ? 'published' : a.status)}</div>
      <div class="sub muted" style="font-size:.8rem">${esc(a.media_type)} · ${a.duration_sec}s · ưu tiên ${a.priority}${a.start_at ? ' · từ ' + fmtTime(a.start_at) : ''}${a.end_at ? ' đến ' + fmtTime(a.end_at) : ''}${a.target_devices?.length ? ' · ' + esc(a.target_devices.join(', ')) : ' · <span style="color:#b54708" title="Màn toà nhà (SB) chỉ phát quảng cáo chọn đúng màn">mọi màn công cộng' + (web && web.settings.on && web.settings.general ? ' + web' : '') + ', không gồm màn toà nhà</span>'}${a.media_type === 'video' ? (adSound(a) ? ' · 🔊 có tiếng' : ' · 🔇 tắt tiếng') : ''}</div>
      ${AR.enabled ? arHtml(AR.items[a.media_url]) : ''}
      <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap">${can('ads.propose') ? `<button class="btn sec sm" data-edit="${a.id}">${icon('edit', 16)} Sửa</button>` : ''}${can('ads.publish') && a.status !== 'published' ? `<button class="btn ok sm" data-ad="${a.id}" data-a="approve">Duyệt phát</button>` : ''}${can('ads.publish') && a.status === 'published' ? `<button class="btn sec sm" data-ad="${a.id}" data-a="archive">Dừng phát</button>` : ''}${AR.enabled && can('ads.publish') && arOwn(a.media_url) ? `<button class="btn sec sm" data-arscan="${a.id}">AI rà soát</button><button class="btn sec sm" data-arbox="${a.id}">Che logo</button>` : ''}${can('ads.publish') ? `<button class="btn no sm icon" data-del="${a.id}">${icon('trash', 16)}</button>` : ''}</div></div></div>`).join('') || '<div class="empty">Chưa có nội dung</div>'}</div>`;
  const wSave = async () => { try { await api('/api/admin/web-ads', { method: 'PUT', body: { on: $('#wOn').checked, general: $('#wGen').checked } }); toast('Đã lưu cài đặt quảng cáo trên web', 'ok'); } catch (e) { fail(e); } };
  $('#wOn') && ($('#wOn').onchange = wSave); $('#wGen') && ($('#wGen').onchange = wSave);
  $$('[data-ars]').forEach(c => { c.onchange = async () => { try { AR.settings = (await api('/api/admin/ad-review/settings', { method: 'PUT', body: { [c.dataset.ars]: c.checked } })).settings; toast('Đã lưu cài đặt rà soát', 'ok'); } catch (e) { c.checked = !c.checked; fail(e); } }; });
  $('#arAll') && ($('#arAll').onclick = async () => {
    const b = $('#arAll'), say = (h) => { const el = $('#arAllS'); if (b.isConnected && el) el.innerHTML = h; }, n = { covered: 0, none: 0, hand: 0, error: 0 };
    b.disabled = true; b.textContent = 'Đang quét…';
    try {
      let x = await api('/api/admin/ad-review/sweep', { method: 'POST', body: { count: true } }), again = 0;
      if (!x.left) {
        again = x.now; x = await api('/api/admin/ad-review/sweep', { method: 'POST', body: { count: true, again } });
        if (!x.left || await confirmBox('Quét lại tất cả', `Quét lại ${x.left} tệp đã rà trước đó? Mỗi tệp tốn một lượt gọi AI.`, { okText: 'Quét lại' }) === null) { PAGES.ads(); return; }
      }
      const all = x.left; let k = 0;
      while (x.left && k < all + 5 && b.isConnected) { // rời trang thì dừng, phần còn lại lịch tự quét
        say(`<span class="ar-run">Đang quét ${Math.min(k + 1, all)}/${all}. Đã che ${n.covered} tệp. Bạn có thể rời trang, hệ thống sẽ tự quét tiếp.</span>`);
        x = await api('/api/admin/ad-review/sweep', { method: 'POST', body: { again } }); k++;
        if (x.done) n[{ covered: 'covered', none: 'none', left: 'hand', big: 'hand' }[x.done.logo] || 'error']++;
      }
      if (!b.isConnected) return;
      toast(`Đã quét ${k} tệp: che logo ${n.covered}, không có logo ${n.none}${n.hand ? `, cần khoanh tay ${n.hand}` : ''}${n.error ? `, lỗi ${n.error}` : ''}`, n.error ? '' : 'ok'); PAGES.ads();
    } catch (e) { fail(e); b.disabled = false; b.textContent = 'Quét logo AI tất cả quảng cáo'; say('Quét bị ngắt giữa chừng, bấm để quét tiếp.'); }
  });
  $$('[data-arbox]').forEach(b => { b.onclick = () => arEditor(d.items.find(x => x.id === +b.dataset.arbox)); });
  $$('[data-arscan]').forEach(b => { b.onclick = async () => {
    const a = d.items.find(x => x.id === +b.dataset.arscan); b.disabled = true; b.textContent = 'Đang rà…';
    try {
      const r = (await api('/api/admin/ad-review/scan', { method: 'POST', body: { url: a.media_url, content: true } })).review;
      if (r.logo === 'found') { b.textContent = 'Đang che logo…'; await api('/api/admin/ad-review/clean', { method: 'POST', body: { url: a.media_url, ad_id: a.id } }); }
      toast('Đã rà xong', 'ok'); if (b.isConnected) PAGES.ads();
    } catch (e) { fail(e); b.disabled = false; b.textContent = 'AI rà soát'; }
  }; });
  $$('[data-ad]').forEach(b => b.onclick = async () => { try { await api(`/api/admin/ads/${b.dataset.ad}/${b.dataset.a}`, { method: 'POST' }); toast('Đã cập nhật', 'ok'); PAGES.ads(); } catch (e) { fail(e); } });
  $$('[data-del]').forEach(b => b.onclick = async () => { if (await confirmBox('Xoá nội dung', 'Xoá nội dung quảng cáo này?', { danger: true, okText: 'Xoá' }) === null) return; await api(`/api/admin/ads/${b.dataset.del}`, { method: 'DELETE' }); PAGES.ads(); });
  const edit = (a = { title: '', media_type: 'image', duration_sec: 10, priority: 0, target_devices: [], target_wards: [] }) => {
    const wasVideo = a.media_type === 'video';
    const dt = (t) => t ? new Date(t * 1000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16) : '';
    modal(`<div class="mh"><h3>${a.id ? 'Sửa nội dung' : 'Thêm nội dung quảng cáo'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="field"><label>Tiêu đề</label><input class="in" id="a_title" value="${esc(a.title)}"></div>
      <div class="row3"><div class="field"><label>Loại</label><select class="in" id="a_type">${opt('image', 'Ảnh', a.media_type)}${opt('video', 'Video', a.media_type)}${opt('html', 'HTML (mẫu Xanh24)', a.media_type)}${opt('url', 'Trang web (iframe)', a.media_type)}</select></div>
        <div class="field"><label>Thời lượng (giây)</label><input class="in" type="number" id="a_dur" value="${a.duration_sec}"></div><div class="field"><label>Ưu tiên</label><input class="in" type="number" id="a_pri" value="${a.priority}"></div></div>
      <div id="a_media"></div>
      <div class="row2"><div class="field"><label>Bắt đầu</label><input class="in" type="datetime-local" id="a_start" value="${dt(a.start_at)}"></div><div class="field"><label>Kết thúc</label><input class="in" type="datetime-local" id="a_end" value="${dt(a.end_at)}"></div></div>
      <div class="field" style="grid-column:1/-1"><label>Phát trên màn (tích chọn; để trống = mọi màn công cộng${web && web.settings.on && web.settings.general ? ' và web' : ''}, <b>không</b> gồm màn toà nhà)</label>${screenPicker(devs, fleet, a.target_devices)}</div></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button>${can('ads.publish') ? `<button class="btn sec" id="a_save">Lưu (chờ duyệt)</button><button class="btn pri" id="a_pub">Lưu & phát ngay</button>` : `<button class="btn pri" id="a_save">${icon('send', 16)} Gửi duyệt</button>`}</div>`);
    const media = () => { const tp = $('#a_type').value; $('#a_media').innerHTML = tp === 'html' ? `<div class="field"><label>Nội dung HTML</label><textarea class="in" id="a_html" rows="6" style="font-family:monospace;font-size:.8rem">${esc((a.media_type === 'html' && a.html) || "<div class='ad-hero ad-g1'><div class='ad-kicker'>Thông báo</div><h1>Tiêu đề lớn</h1><p>Nội dung ngắn gọn.</p></div>")}</textarea><span class="hint">Lớp có sẵn: ad-hero, ad-kicker, ad-g1/ad-g2/ad-g3 (nền thương hiệu)</span></div>` : `<div class="field"><label>${tp === 'url' ? 'Địa chỉ trang' : 'Tệp'}</label><div style="display:flex;gap:8px"><input class="in" id="a_url" value="${esc(a.media_url || '')}">${tp !== 'url' ? `<button class="btn sec" id="a_up">${icon('upload', 16)}</button>` : ''}</div><span class="hint">Khuyến nghị 1920×1080 (ngang) hoặc 1080×1920 (dọc)</span><div id="a_ar">${AR.enabled && tp !== 'url' ? arHtml(AR.items[a.media_url]) : ''}</div></div>${tp === 'video' ? `<div class="field"><label>Âm thanh khi phát</label><select class="in" id="a_snd">${opt('1', '🔊 Có tiếng', adSound(a) ? '1' : '0')}${opt('0', '🔇 Tắt tiếng', adSound(a) ? '1' : '0')}</select><span class="hint">Video luôn phát hết độ dài; "Thời lượng" chỉ áp dụng cho ảnh. Banner khi khách đang thao tác luôn tắt tiếng.</span></div>` : ''}`; $('#a_up') && ($('#a_up').onclick = async () => { const [f] = await pickFiles(tp === 'video' ? 'video/*' : 'image/*', false); if (!f) return; try { toast('Đang tải…'); $('#a_url').value = (await upload(f, tp)).url; } catch (e) { fail(e); return; } if (arWants()) await arCheck(); }); };
    let arBusy = null; // đang rà: nút lưu bị khoá để không lưu nhầm bản còn logo
    const arCheck = () => {
      const u = $('#a_url'), start = u.value.trim();
      if (!arOwn(start)) return null;
      const btns = ['#a_save', '#a_pub', '#a_up'].map(x => $(x)).filter(Boolean), say = (h) => { const el = $('#a_ar'); if (u.isConnected && el) el.innerHTML = h; };
      btns.forEach(x => { x.disabled = true; }); u.readOnly = true; $('#a_type').disabled = true;
      arBusy = arRun(start, (t) => say(`<div class="ar-run">${t}</div>`)).then((r) => { if (u.isConnected) { u.value = r.url; say(arHtml(r) + (r.logo === 'covered' ? `<div class="sub ar-sum"><a href="${esc(r.url)}" target="_blank" rel="noopener">Xem bản đã che</a></div>` : '')); } })
        .catch((e) => say(`<div class="note warn" style="margin-top:8px">${esc(e.message)}. ${can('ads.publish') ? 'Bạn vẫn lưu được như thường.' : 'Bạn vẫn gửi được, nội dung sẽ chờ admin duyệt.'}</div>`))
        .finally(() => { arBusy = null; btns.forEach(x => { x.disabled = false; }); u.readOnly = false; if ($('#a_type')) $('#a_type').disabled = false; });
      return arBusy;
    };
    $('#a_type').onchange = media; media(); screenPickerWire();
    const save = async (publish) => {
      if (arBusy) return;
      const mu = $('#a_url')?.value.trim();
      if (AR.enabled && !can('ads.publish') && ['image', 'video'].includes($('#a_type').value) && arOwn(mu) && !['ok', 'hold'].includes(AR.items[mu]?.verdict)) await arCheck();
      if (!$('#a_title')) return; // đã đóng hộp trong lúc rà
      const sb = $('#a_save'), st0 = sb.innerHTML; sb.disabled = true; if (AR.enabled && !can('ads.publish')) sb.textContent = 'Đang gửi…';
      const ts = (v) => v ? Math.floor(new Date(v).getTime() / 1000) : null;
      const body = { title: $('#a_title').value, media_type: $('#a_type').value, duration_sec: +$('#a_dur').value || 10, priority: +$('#a_pri').value || 0, media_url: $('#a_url')?.value || '', html: $('#a_type').value === 'video' ? JSON.stringify({ sound: ($('#a_snd')?.value ?? '1') === '1' }) : ($('#a_html')?.value || (wasVideo ? '' : a.html || '')), start_at: ts($('#a_start').value), end_at: ts($('#a_end').value), target_devices: screenPickerValue(), publish };
      try { await api('/api/admin/ads' + (a.id ? '/' + a.id : ''), { method: a.id ? 'PUT' : 'POST', body }).then((x) => {
        closeModal(); PAGES.ads();
        if (!AR.enabled || can('ads.publish')) toast('Đã lưu', 'ok');
        else if (x.status === 'published') toast('AI đã rà đạt, nội dung đang phát', 'ok');
        else modal(`<div class="mh"><h3>Đã gửi, chờ admin duyệt</h3></div><div class="mb"><p style="margin:0 0 6px">Nội dung chưa phát ngay vì:</p><ul class="ar-why">${(x.why || []).map(w => `<li>${esc(w)}</li>`).join('')}</ul></div><div class="mf"><button class="btn pri" data-close>Đã hiểu</button></div>`);
      }); } catch (e) { fail(e); sb.disabled = false; sb.innerHTML = st0; }
    };
    $('#a_save').onclick = () => save(false); $('#a_pub') && ($('#a_pub').onclick = () => save(true));
  };
  $('#adNew') && ($('#adNew').onclick = () => edit());
  $$('[data-edit]').forEach(b => b.onclick = () => edit(d.items.find(x => x.id === +b.dataset.edit)));
};

// ---- Lịch phát & Báo cáo: lịch theo màn (quảng cáo nội bộ + đối tác) và nhật ký lượt phát có chữ ký từ app
const VNDAY = (d) => d.split('-').reverse().join('/');
const dur = (ms) => { const s = Math.round((ms || 0) / 1000); return s < 60 ? s + ' giây' : s < 3600 ? Math.round(s / 60) + ' phút' : (s / 3600).toFixed(1) + ' giờ'; };
const kindTag = (k) => k === 'partner' ? '<span class="tag green">Đối tác</span>' : '<span class="tag blue">Nội bộ</span>';
PAGES.plays = async (tab) => {
  tab = String(tab || '').split('?')[0]; if (!['schedule', 'log', 'shots', 'review'].includes(tab)) tab = 'schedule';
  setHead('Lịch phát & Báo cáo', 'Màn nào phát gì, đã phát bao nhiêu lượt', '');
  const tabs = `<div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap">${[['schedule', 'Lịch phát theo màn', 'calendar'], ['log', 'Nhật ký phát', 'history']].concat(PLAYS_EXTRA_TABS).map(([k, l, ic]) => `<a class="btn ${k === tab ? 'pri' : 'sec'} sm" href="#/plays/${k}">${icon(ic, 16)} ${l}</a>`).join('')}</div>`;
  if (tab === 'log') return playsLog(tabs);
  if (PLAYS_EXTRA[tab]) return PLAYS_EXTRA[tab](tabs);
  const d = await api('/api/admin/schedule');
  const days = 14, t0 = (() => { const x = new Date(); x.setHours(0, 0, 0, 0); return x.getTime() / 1000; })(), t1 = t0 + days * 86400;
  const head = Array.from({ length: days }, (_, i) => { const x = new Date((t0 + i * 86400) * 1000); return `<span style="flex:1;text-align:center;font-size:.68rem;letter-spacing:0" class="muted">${x.getDate()}${i === 0 || x.getDate() === 1 ? '/' + (x.getMonth() + 1) : ''}</span>`; }).join('');
  const bar = (it) => {
    const a = Math.max(t0, it.start_at || t0), z = Math.min(t1, it.end_at || t1);
    if (z <= t0 || a >= t1) return '<div class="muted" style="font-size:.75rem">ngoài 14 ngày tới</div>';
    const l = (a - t0) / (t1 - t0) * 100, w = Math.max(1, (z - a) / (t1 - t0) * 100);
    const col = it.status !== 'published' ? '#E8A23A' : it.kind === 'partner' ? 'var(--green)' : 'var(--series-1, #2A62B8)';
    return `<div style="position:relative;height:14px;background:#EEF2F8;border-radius:7px"><span title="${esc(fmtTime(it.start_at) + ' → ' + (it.end_at ? fmtTime(it.end_at) : 'không hạn'))}" style="position:absolute;left:${l}%;width:${w}%;top:0;bottom:0;border-radius:7px;background:${col};${it.status !== 'published' ? 'opacity:.6' : ''}"></span></div>`;
  };
  const devs = d.devices.filter(dv => dv.active);
  $('#page').innerHTML = tabs + `<div class="note info" style="margin-bottom:16px">Mỗi màn hiển thị các quảng cáo sẽ phát, theo đúng luật lọc của danh sách phát (thiết bị, phường, thời gian). Màn toà nhà chỉ phát quảng cáo đặt riêng cho màn. Thanh màu: <b style="color:var(--series-1,#2A62B8)">nội bộ</b>, <b style="color:var(--green)">đối tác</b>, <b style="color:#C27C12">chờ duyệt</b>. Lượt 24h lấy từ nhật ký phát của app.</div>
    <div class="toolbar"><input class="in" id="schQ" placeholder="Tìm màn (mã, tên)…" style="max-width:280px"><label style="display:flex;gap:6px;align-items:center;font-size:.85rem"><input type="checkbox" id="schEmpty"> Hiện cả màn chưa có quảng cáo</label></div>
    <div id="schList"></div>`;
  const draw = () => {
    const qv = $('#schQ').value.trim().toLowerCase(), showEmpty = $('#schEmpty').checked;
    const list = devs.filter(dv => (showEmpty || dv.items.length) && (!qv || (dv.code + ' ' + dv.name).toLowerCase().includes(qv)));
    $('#schList').innerHTML = list.map(dv => `<div class="card" style="margin-bottom:14px"><div class="card-b">
      <div style="display:flex;gap:10px;align-items:center;margin-bottom:10px"><b>${esc(dv.code)}</b><span>${esc(dv.name)}</span>${dv.building ? '<span class="tag violet">Toà nhà</span>' : ''}<span class="sp" style="flex:1"></span><span class="muted" style="font-size:.8rem">${dv.items.filter(i => i.live).length} đang phát · ${dv.items.reduce((n, i) => n + i.plays_24h, 0)} lượt 24h</span><a class="btn sec sm" href="#/plays/log?device=${encodeURIComponent(dv.code)}">${icon('history', 14)} Nhật ký</a></div>
      ${dv.items.length ? `<table class="tbl"><thead><tr><th style="width:28%">Quảng cáo</th><th>Loại</th><th>Thời lượng</th><th style="width:38%"><div style="display:flex">${head}</div></th><th>Lượt 24h</th></tr></thead><tbody>
      ${dv.items.map(it => `<tr><td><div class="name">${esc(it.title)}</div><div class="sub">${it.live ? '<span class="tag green">Đang phát</span>' : it.status !== 'published' ? '<span class="tag amber">Chờ duyệt</span>' : '<span class="tag">Chưa tới giờ</span>'} ưu tiên ${it.priority}${it.targeted ? '' : ' · phát chung'}</div></td><td>${kindTag(it.kind)}</td><td>${it.duration_sec}s · ${esc(it.media_type)}</td><td>${bar(it)}</td><td><b>${it.plays_24h}</b></td></tr>`).join('')}</tbody></table>` : '<div class="empty">Chưa có quảng cáo nào cho màn này</div>'}</div></div>`).join('') || '<div class="empty">Không có màn nào phù hợp</div>';
  };
  $('#schQ').oninput = draw; $('#schEmpty').onchange = draw; draw();
};
// Khung ảnh chụp theo đúng tỉ lệ thật của từng ảnh (ngang/dọc), không có nền thừa. Trước khi ảnh tải xong, giữ chỗ theo chiều
// màn (orient). fixRot: ảnh cũ của màn dọc bị lưu nằm nghiêng → xoay lại khi xem.
const shotFrame = (url, orient) => `<span class="shot-f ${orient === 'landscape' ? 'land' : ''}">${url ? `<img src="${esc(url)}" loading="lazy" alt="Ảnh chụp màn hình">` : '<span class="muted">không tải được</span>'}</span>`;
const fitShots = (root, fixRot) => root.querySelectorAll('.shot-f img').forEach(im => {
  const box = im.parentElement, card = box.closest('.shot');
  const fit = () => {
    const w = im.naturalWidth, h = im.naturalHeight; if (!w || !h) return;
    const turn = fixRot && w > h, W = turn ? h : w, H = turn ? w : h;
    box.style.aspectRatio = `${W}/${H}`; box.style.setProperty('--r', W / H);
    if (turn) { im.classList.add('turn'); im.style.width = `${w / h * 100}%`; im.style.transform = `translate(-50%,-50%) rotate(${-fixRot}deg)`; }
    box.classList.toggle('land', W > H); card?.classList.toggle('land', W > H);
  };
  im.addEventListener('load', fit); im.addEventListener('error', () => { box.innerHTML = '<span class="muted">không tải được</span>'; });
  if (im.complete) fit();
});
const PLAYS_EXTRA_TABS = [['shots', 'Ảnh chụp màn hình', 'eye']], PLAYS_EXTRA = {};
// Ảnh chụp màn hình do app gửi lên (bằng chứng phát): theo màn và theo ngày
PLAYS_EXTRA.shots = async (tabs) => {
  const qs = new URLSearchParams(location.hash.split('?')[1] || '');
  const devs = (await api('/api/admin/devices')).items;
  const device = qs.get('device') || devs.find(x => x.code === 'OP-01')?.code || devs[0]?.code || '';
  if (!device) { $('#page').innerHTML = tabs + '<div class="empty">Chưa có màn hình</div>'; return; }
  let d;
  try { d = await api('/api/admin/shots?' + new URLSearchParams({ device, day: qs.get('day') || '' })); }
  catch (e) { $('#page').innerHTML = tabs + `<div class="note warn">${esc(e.message)}</div>`; return; }
  const manage = can('devices.manage');
  const kind = ['proof', 'watch'].includes(qs.get('kind')) ? qs.get('kind') : 'all';
  const shown = d.items.filter(it => kind === 'all' || (kind === 'proof') === !!it.proof);
  const nP = d.items.filter(it => it.proof).length;
  $('#page').innerHTML = tabs + `<div class="note info" style="margin-bottom:16px"><b>Bằng chứng phát:</b> khi một quảng cáo đã lên lịch cho màn bắt đầu hiện, app chụp ngay lúc đó và gắn đúng quảng cáo ấy ${d.proof_min ? `(mỗi quảng cáo tối đa 1 ảnh mỗi <b>${d.proof_min} phút</b>)` : '<b>(đang tắt)</b>'}. Đối tác chỉ thấy loại ảnh này trong báo cáo.<br><b>Giám sát:</b> ${d.interval_min ? `cứ <b>${d.interval_min} phút</b> chụp một ảnh` : 'chụp định kỳ <b>đang tắt</b>'} để quản trị xem màn đang chạy thế nào; mỗi ảnh được tự kiểm tra (màn đen, trắng xoá, đứng hình), màn mất kết nối quá 10 phút cũng được báo qua Telegram. Ảnh giữ ${d.keep_days} ngày. Bằng chứng phát cần app SB 0.2.5 / Kiosk 0.4.6 trở lên.</div>
    ${Object.values(d.issues || {}).map(x => `<div class="note warn" style="margin-bottom:12px">⚠️ <b>${esc(d.issue_names[x.kind] || x.kind)}</b> từ ${fmtTime(x.since)}</div>`).join('')}
    <div class="toolbar" style="flex-wrap:wrap"><select class="in" id="shDev" style="max-width:300px">${devs.map(x => opt(x.code, x.code + ' — ' + x.name, device)).join('')}</select>
      <select class="in" id="shDay" style="max-width:180px">${d.days.length ? d.days.map(x => opt(x, VNDAY(x), d.day)).join('') : opt('', 'Chưa có ảnh', '')}</select>
      <select class="in" id="shKind" style="max-width:240px">${opt('all', `Tất cả ảnh (${d.items.length})`, kind)}${opt('proof', `Bằng chứng phát (${nP})`, kind)}${opt('watch', `Giám sát (${d.items.length - nP})`, kind)}</select>
      ${manage ? `<button class="btn pri sm" id="shNow">${icon('eye', 16)} Chụp ngay</button>` : ''}</div>
    ${manage ? `<div class="toolbar" style="flex-wrap:wrap"><label class="muted" style="font-size:.85rem">Bằng chứng: mỗi quảng cáo 1 ảnh mỗi</label><input class="in" type="number" id="shProof" min="0" max="720" value="${d.proof_min}" style="max-width:90px"><span class="muted" style="font-size:.85rem">phút</span>
      <span style="width:14px"></span><label class="muted" style="font-size:.85rem">Giám sát: chụp mỗi</label><input class="in" type="number" id="shInt" min="0" max="720" value="${d.interval_min}" style="max-width:90px"><span class="muted" style="font-size:.85rem">phút (0 = tắt)</span><button class="btn sec sm" id="shIntSave">Lưu</button></div>` : ''}
    <div class="shots" id="shGrid">${shown.map((it, i) => `<a class="card shot ${d.orient === 'landscape' ? 'land' : ''}" data-shot="${i}" href="${esc(it.url || '#')}" target="_blank" rel="noopener">
      ${shotFrame(it.url, d.orient)}
      <div class="card-b" style="padding:10px 12px"><b>${fmtTime(it.at)}</b> ${it.proof ? '<span class="tag blue">Bằng chứng</span>' : '<span class="tag">Giám sát</span>'} ${it.check && it.check !== 'ok' ? `<span class="tag red">${esc(d.issue_names[it.check] || it.check)}</span>` : it.check ? '<span class="tag green">Bình thường</span>' : ''}<div class="sub">${it.ad_title ? 'Đang phát: ' + esc(it.ad_title) : it.ad_id ? 'Quảng cáo #' + it.ad_id : 'Không có quảng cáo (khách đang dùng / màn thông tin)'}</div></div></a>`).join('') || '<div class="empty" style="flex:1">Chưa có ảnh nào cho ngày này</div>'}</div>`;
  fitShots($('#shGrid'), d.fix_rot);
  // Bấm ảnh: xem lớn ngay trong trang, đúng chiều. Ctrl/chuột giữa vẫn mở tệp gốc ở thẻ mới.
  $$('[data-shot]').forEach(a => a.onclick = (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    const it = shown[+a.dataset.shot]; if (!it.url) return;
    modal(`<div class="shot-big">${shotFrame(it.url, d.orient)}<div class="shot-cap"><b>${esc(device)}</b> · ${fmtTime(it.at)}${it.ad_title ? ' · Đang phát: ' + esc(it.ad_title) : ''}<span style="flex:1"></span><button class="btn sec sm" id="shClose">Đóng</button></div></div>`, { wide: true });
    fitShots($('#modalCard'), d.fix_rot); $('#shClose').onclick = closeModal;
  });
  const reload = (dev, day, k) => { const p = new URLSearchParams({ device: dev }); if (day) p.set('day', day); if (k && k !== 'all') p.set('kind', k); location.hash = '#/plays/shots?' + p; };
  $('#shDev').onchange = () => reload($('#shDev').value, '', kind);
  $('#shDay').onchange = () => reload(device, $('#shDay').value, kind);
  $('#shKind').onchange = () => reload(device, d.day, $('#shKind').value);
  $('#shNow') && ($('#shNow').onclick = async () => {
    try { const r = await api('/api/admin/shots/request', { method: 'POST', body: { device } }); if (r && r.warning) { toast(r.warning, 'err'); return; } toast('Đã gửi lệnh. Màn sẽ chụp trong khoảng 1 phút, trang tự tải lại.', 'ok'); setTimeout(() => { if (location.hash.startsWith('#/plays/shots')) PAGES.plays('shots'); }, 75000); } catch (e) { fail(e); }
  });
  if (manage) {
    const box = document.createElement('div'); box.className = 'card'; box.style.marginTop = '18px';
    $('#page').appendChild(box);
    const wc = await api('/api/admin/watch/config').catch(() => null);
    if (wc) {
      box.innerHTML = `<div class="card-b"><b>Cảnh báo qua Telegram</b><div class="sub" style="margin:4px 0 10px">${wc.token_set ? 'Bot Telegram đã cấu hình.' : 'Chưa có bot: đặt biến môi trường <code>TELEGRAM_BOT_TOKEN</code> trên Vercel rồi Redeploy.'} Nhập mã chat nhận cảnh báo (người hoặc nhóm), nhiều mã cách nhau dấu phẩy.</div>
        <div class="toolbar" style="flex-wrap:wrap"><input class="in" id="wcChats" placeholder="VD 123456789, -1001234567890" value="${esc(wc.chats)}" style="max-width:360px"><button class="btn sec sm" id="wcSave">Lưu</button><button class="btn sec sm" id="wcTest">Gửi thử</button><button class="btn sec sm" id="wcFind">Tìm nhóm</button></div><div id="wcList" style="margin-top:10px"></div></div>`;
      $('#wcSave').onclick = async () => { try { await api('/api/admin/watch/config', { method: 'PUT', body: { chats: $('#wcChats').value } }); toast('Đã lưu', 'ok'); } catch (e) { fail(e); } };
      const TGT = { group: 'Nhóm', supergroup: 'Nhóm', channel: 'Kênh', private: 'Cá nhân' };
      $('#wcFind').onclick = async () => {
        const box = $('#wcList'); box.innerHTML = '<span class="muted">Đang tìm…</span>';
        let r; try { r = await api('/api/admin/watch/chats'); } catch (e) { box.innerHTML = `<div class="note warn">${esc(e.message)}</div>`; return; }
        const have = () => $('#wcChats').value.split(/[,;]/).map(x => x.trim()).filter(Boolean);
        box.innerHTML = r.items.length ? `<div class="sub" style="margin-bottom:6px">Các chat bot đã thấy. Bấm Thêm, rồi Lưu và Gửi thử.</div>` + r.items.map(x => `<div class="toolbar" style="gap:8px;margin:4px 0"><span class="tag">${esc(TGT[x.type] || x.type)}</span><b>${esc(x.title)}</b><span class="muted">${esc(x.id)}</span><button class="btn sec sm" data-tg="${esc(x.id)}" ${have().includes(x.id) ? 'disabled' : ''}>${have().includes(x.id) ? 'Đã có' : 'Thêm'}</button></div>`).join('')
          : `<div class="note info">Bot chưa thấy nhóm nào trong 24 giờ qua. Vào nhóm Telegram, gõ <code>/start@${esc(r.bot || 'ten_bot')}</code> rồi bấm Tìm nhóm lại.</div>`;
        box.querySelectorAll('[data-tg]').forEach(b => b.onclick = () => { const v = have(); if (!v.includes(b.dataset.tg)) v.push(b.dataset.tg); $('#wcChats').value = v.join(', '); b.disabled = true; b.textContent = 'Đã thêm'; });
      };
      $('#wcTest').onclick = async () => { try { await api('/api/admin/watch/config', { method: 'PUT', body: { chats: $('#wcChats').value } }); const r = await api('/api/admin/watch/test', { method: 'POST' }); toast(`Đã gửi tới ${r.sent} chat`, 'ok'); } catch (e) { fail(e); } };
    }
  }
  $('#shIntSave') && ($('#shIntSave').onclick = async () => { try { const r = await api('/api/admin/shots/interval', { method: 'PUT', body: { minutes: +$('#shInt').value, proof_minutes: +$('#shProof').value } }); toast(`Bằng chứng: ${r.proof_minutes ? r.proof_minutes + ' phút/quảng cáo' : 'tắt'} · Giám sát: ${r.minutes ? 'mỗi ' + r.minutes + ' phút' : 'tắt'}`, 'ok'); PAGES.plays('shots'); } catch (e) { fail(e); } });
};
// ---- Xem trực tiếp: mọi màn đang chạy trong một lưới, ảnh mới vài giây một lần (server/live_view.py).
// Màn chỉ gửi ảnh khi trang này đang mở và đang hiện; ẩn thẻ trình duyệt, rời trang hoặc để yên LIVE_IDLE_MIN phút là ngừng.
const LIVE_IDLE_MIN = 60, LIVE_SIZES = [['s', 'Nhỏ'], ['m', 'Vừa'], ['l', 'Lớn']];
let liveRun = 0;
PAGES.live = async () => {
  const run = ++liveRun, shown = {}, urls = {};
  let focus = '', first = true, timer = 0, paused = false, touched = Date.now(), items = [], skew = 0, order = '';
  const alive = () => run === liveRun && /^#\/live\b/.test(location.hash);
  let size = store.get('x24_live_size'); if (!LIVE_SIZES.some(x => x[0] === size)) size = 'm';
  setHead('Xem trực tiếp', 'Tất cả màn hình đang chạy, ảnh mới vài giây một lần');
  $('#page').innerHTML = `<div class="toolbar"><b id="lvSum">Đang tải…</b><span style="flex:1"></span>
      <span class="muted" style="font-size:.85rem">Cỡ ô</span>${LIVE_SIZES.map(([k, l]) => `<button class="btn ${k === size ? 'pri' : 'sec'} sm" data-lvs="${k}">${l}</button>`).join('')}
      <button class="btn sec sm" id="lvPause">Tạm dừng</button></div>
    <div class="note warn" id="lvNote" hidden style="margin-bottom:12px"></div>
    <div class="lv ${size}" id="lvGrid"></div>
    <p class="muted" style="font-size:.82rem;margin-top:16px">Màn chỉ gửi ảnh khi trang này đang mở, nên lúc không xem thì không tốn dữ liệu. Ảnh ở đây được xoá mỗi ngày và không lẫn với ảnh bằng chứng phát.</p>`;
  const secs = (it) => Math.max(0, Math.round(Date.now() / 1000 - skew - it.at));
  // Còn "trực tiếp" khi ảnh mới hơn 20 giây (app cũ: 1 ảnh/phút nên cho tới 100 giây)
  const fresh = (it) => it.online && it.at && secs(it) < (it.mode === 'slow' ? 100 : 20);
  const status = (it) => {
    const old = it.at ? ` · ${secs(it) < 90 ? secs(it) + ' giây' : ago(it.at + skew).replace(' trước', '')} trước` : '';
    if (!it.online) return ['off', 'Mất kết nối ' + ago(it.last_seen)];
    if (it.asleep) return ['zz', 'Đang tắt theo lịch hẹn giờ'];
    if (it.mode === 'none') return ['off', `App ${it.app_version} chưa biết chụp màn hình`];
    if (paused) return ['zz', 'Đã tạm dừng' + old];
    if (!fresh(it)) return ['wait', 'Đang chờ màn gửi ảnh' + old];
    return it.mode === 'slow' ? ['on', 'App cũ, 1 ảnh/phút' + old] : ['on', 'Trực tiếp' + old];
  };
  const empty = (it) => !it.online ? 'Màn đang mất kết nối' : it.asleep ? 'Màn đang tắt theo lịch' : it.mode === 'none' ? 'Cần cập nhật app trên màn' : 'Ảnh đầu tiên tới trong khoảng 1 phút';
  // Đặt ảnh vào khung: tải xong mới thay nên không nháy; ảnh nằm nghiêng (rot) được xoay lại
  const paint = (box, it, im) => {
    const w = im.naturalWidth, h = im.naturalHeight, turn = it.rot && w > h, W = turn ? h : w, H = turn ? w : h;
    const el = im.cloneNode(); el.alt = 'Màn ' + it.code;
    if (turn) { el.className = 'turn'; el.style.width = `${w / h * 100}%`; el.style.transform = `translate(-50%,-50%) rotate(${-it.rot}deg)`; }
    box.style.setProperty('--r', W / H); box.replaceChildren(el);
  };
  const boxes = (code) => $$(`[data-lvbox="${code}"]`);
  const refreshText = () => {
    items.forEach(it => { const [c, t] = status(it); $$(`[data-lvst="${it.code}"]`).forEach(e => { e.className = 'lv-st ' + c; e.textContent = t; }); $$(`[data-lvad="${it.code}"]`).forEach(e => { e.textContent = it.ad_title && fresh(it) ? 'Đang phát: ' + it.ad_title : ''; }); });
    const on = items.filter(i => i.online).length;
    $('#lvSum').textContent = items.length ? `${on}/${items.length} màn trực tuyến · ${paused ? 'đã tạm dừng' : items.filter(fresh).length + ' màn đang gửi ảnh'}` : '';
  };
  const frame = (it, cls = '') => `<span class="lv-f ${cls}" data-lvbox="${esc(it.code)}" style="--r:${it.orient === 'landscape' ? 1.7778 : .5625}"><span class="muted">${esc(empty(it))}</span></span>`;
  const draw = () => {
    const key = items.map(i => i.code).join();
    if (key !== order) {
      order = key;
      $('#lvGrid').innerHTML = items.map(it => `<button type="button" class="card lv-c" data-lv="${esc(it.code)}">${frame(it)}<span class="lv-t"><b>${esc(it.name)}</b><span class="sub">${esc(it.code)}</span><span class="lv-st" data-lvst="${esc(it.code)}"></span><span class="sub lv-ad" data-lvad="${esc(it.code)}"></span></span></button>`).join('') || '<div class="empty" style="flex:1">Chưa có màn nào ghép app</div>';
      $$('[data-lv]').forEach(b => b.onclick = () => open(b.dataset.lv));
      items.forEach(it => { if (shown[it.code]) boxes(it.code).forEach(b => paint(b, it, shown[it.code].im)); });
    }
    items.forEach(it => {
      if (!shown[it.code]) boxes(it.code).forEach(b => { const s = b.querySelector('.muted'); if (s) s.textContent = empty(it); });
      if (!it.url || urls[it.code] === it.n) return;
      urls[it.code] = it.n;
      const im = new Image();
      im.onload = () => { if (!alive() || urls[it.code] !== it.n) return; shown[it.code] = { it, im }; boxes(it.code).forEach(b => paint(b, it, im)); };
      im.onerror = () => { if (urls[it.code] === it.n) delete urls[it.code]; };
      im.src = it.url;
    });
    refreshText();
  };
  const open = (code) => {
    const it = items.find(x => x.code === code); if (!it) return;
    focus = code;
    modal(`<div class="shot-big">${frame(it, 'big')}<div class="shot-cap"><b>${esc(it.name)}</b> <span class="sub">${esc(code)}</span> <span class="lv-st" data-lvst="${esc(code)}"></span> <span class="sub" data-lvad="${esc(code)}"></span><span style="flex:1"></span><a class="btn sec sm" id="lvHist" href="#/plays/shots?device=${encodeURIComponent(code)}">Ảnh đã lưu</a><button class="btn sec sm" id="lvClose">Đóng</button></div></div>`, { wide: true, onClose: () => { focus = ''; } });
    if (shown[code]) boxes(code).forEach(b => paint(b, shown[code].it, shown[code].im));
    $('#lvClose').onclick = $('#lvHist').onclick = closeModal;
    refreshText(); poll();
  };
  const note = (t) => { const n = $('#lvNote'); n.hidden = !t; n.textContent = t || ''; };
  const setPaused = (p, why) => { paused = p; note(why); $('#lvPause').textContent = p ? 'Xem tiếp' : 'Tạm dừng'; $('#lvPause').className = `btn ${p ? 'pri' : 'sec'} sm`; if (!p) { touched = Date.now(); poll(); } refreshText(); };
  let busy = false;
  const poll = async () => {
    clearTimeout(timer);
    if (!alive()) return;
    if (!paused && Date.now() - touched > LIVE_IDLE_MIN * 60000) setPaused(true, `Đã tự tạm dừng sau ${LIVE_IDLE_MIN} phút không thao tác để đỡ tốn dữ liệu. Bấm "Xem tiếp" để xem lại.`);
    if (paused || document.hidden || busy) return;
    busy = true;
    let wait = 5000;
    try {
      const d = await api('/api/admin/live', { method: 'POST', body: { focus, first, have: urls } });
      if (!alive()) return;
      if (!d.enabled) { $('#lvSum').textContent = 'API thiết bị v1 chưa bật trên máy chủ'; return; }
      first = false; items = d.items; skew = Date.now() / 1000 - d.server_time;
      wait = focus ? d.focus_ms : d.every_ms;
      if (!paused) note('');
      draw();
    } catch (e) { if (!alive()) return; note('Chưa tải được: ' + e.message + '. Trang tự thử lại.'); wait = 10000; }
    finally { busy = false; }
    timer = setTimeout(poll, wait);
  };
  $$('[data-lvs]').forEach(b => b.onclick = () => { store.set('x24_live_size', b.dataset.lvs); $('#lvGrid').className = 'lv ' + b.dataset.lvs; $$('[data-lvs]').forEach(x => { x.className = `btn ${x === b ? 'pri' : 'sec'} sm`; }); });
  $('#lvPause').onclick = () => setPaused(!paused);
  const onVis = () => { if (!alive()) return off(); if (!document.hidden) poll(); };
  const onAct = () => { if (!alive()) return off(); touched = Date.now(); };
  const clock = setInterval(() => { if (!alive()) return off(); refreshText(); }, 1000);
  const off = () => { clearTimeout(timer); clearInterval(clock); document.removeEventListener('visibilitychange', onVis); document.removeEventListener('pointerdown', onAct); document.removeEventListener('keydown', onAct); };
  document.addEventListener('visibilitychange', onVis); document.addEventListener('pointerdown', onAct); document.addEventListener('keydown', onAct);
  await poll();
};
// Duyệt quảng cáo đối tác (trước đây ở trang riêng /go/review): xem trước, duyệt/từ chối, xác nhận tiền
PLAYS_EXTRA_TABS.push(['review', 'Duyệt quảng cáo đối tác', 'check']);
const RV_TABS = [['in_review', 'Chờ duyệt'], ['draft', 'Chờ thanh toán'], ['scheduled', 'Đã lên lịch'], ['live', 'Đang phát'], ['ended', 'Đã phát xong'], ['rejected', 'Đã từ chối'], ['all', 'Tất cả']];
const RV_ST = { draft: 'Nháp', in_review: 'Chờ duyệt', scheduled: 'Đã lên lịch', live: 'Đang phát', ended: 'Đã phát xong', rejected: 'Đã từ chối', cancelled: 'Đã huỷ', pending_payment: 'chờ thanh toán', paid: 'đã thanh toán', refunded: 'đã hoàn tiền' };
PLAYS_EXTRA.review = async (tabs) => {
  if (!can('users.manage')) { $('#page').innerHTML = tabs + '<div class="note warn">Tài khoản này không có quyền duyệt quảng cáo đối tác.</div>'; return; }
  const qs = new URLSearchParams(location.hash.split('?')[1] || '');
  const st = RV_TABS.some(([k]) => k === qs.get('status')) ? qs.get('status') : 'in_review';
  let d;
  try { d = await api(PARTNER_API + '/go/campaigns?status=' + st); }
  catch (e) { $('#page').innerHTML = tabs + `<div class="note warn">${esc(e.message)}</div>`; return; }
  const sub = `<div style="display:flex;gap:6px;margin-bottom:14px;flex-wrap:wrap">${RV_TABS.map(([k, l]) => `<a class="btn ${k === st ? 'pri' : 'sec'} sm" href="#/plays/review?status=${k}">${l}</a>`).join('')}</div>`;
  const card = (c) => {
    const ct = c.content || {}, p = c.partner || {}, o = c.order || {};
    const txt = [ct.a, ct.b, ct.h, ct.sub].concat(Object.values(ct.lay || {})).filter(Boolean).map(esc).join(' • ');
    const scr = (c.screen_info || []).map(s => `${esc(s.code)} <span class="muted">${esc(String(s.name || '').replace(' — Công viên Cầu Giấy', ''))}</span>`).join(', ');
    const rev = c.status === 'in_review' && c.order_status === 'in_review', pend = c.order_status === 'pending_payment';
    const row = (k, v) => `<tr><td class="muted" style="width:120px;vertical-align:top">${k}</td><td>${v}</td></tr>`;
    return `<div class="card" style="margin-bottom:14px"><div class="card-b" style="display:grid;grid-template-columns:200px minmax(0,1fr);gap:18px">
      <div><iframe src="/go/play/${c.id}?admin=1" title="Xem trước" loading="lazy" style="width:200px;aspect-ratio:9/16;border:0;border-radius:10px;background:#0D2554"></iframe></div>
      <div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px"><b style="font-size:1.05rem">${esc(c.name)}</b><span class="tag ${rev ? 'amber' : c.status === 'live' ? 'green' : c.status === 'rejected' ? 'red' : ''}">${esc(RV_ST[c.status] || c.status)} · ${esc(RV_ST[c.order_status] || c.order_status)}</span><span class="tag">${c.mode === 'custom' ? 'Chữ tự viết / ảnh riêng' : 'Lời chúc mẫu'}${c.play_now ? ' · Phát ngay' : ''}</span></div>
        <table class="tbl" style="font-size:.88rem"><tbody>
        ${row('Khách', `${esc(p.company || '')}${p.contact ? ' — ' + esc(p.contact) : ''}${p.phone ? ' — ' + esc(p.phone) : ''}${p.email ? ' — ' + esc(p.email) : ''}`)}
        ${row('Nội dung chữ', txt || '<span class="muted">(chỉ ảnh)</span>')}
        ${row('Đơn', `${esc(o.code || '')} · <b>${VND(o.amount_vnd)}</b> · thanh toán: ${o.paid_at ? isoTime(o.paid_at) : '—'}${o.review_due_at ? ` · <b>hạn duyệt ${isoTime(o.review_due_at)}</b>` : ''}`)}
        ${row('Lịch', `${esc(c.starts_on || '')} → ${esc(c.ends_on || '')}${c.play_now ? ' (phát ngay)' : ' · khung: ' + esc((c.slot_keys || []).join(', '))} · ${c.dur_sec} giây/lượt`)}
        ${row(`Màn (${(c.screens || []).length})`, scr)}
        ${(c.building_opinions || []).map(o => row('Ban quản lý', `<span class="tag ${o.decision === 'ok' ? 'green' : 'red'}">${o.decision === 'ok' ? 'Đồng ý phát' : 'Đề nghị không phát'}</span> ${esc(o.building)} · ${esc(o.author)}${o.note ? ': ' + esc(o.note) : ''}`)).join('')}
        ${c.review_note ? row('Ghi chú duyệt', esc(c.review_note)) : ''}${c.ai_review ? row('AI rà soát', arHtml({ ...c.ai_review, orig_url: '' })) : ''}</tbody></table>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
          ${rev ? `<button class="btn pri sm" data-rv="approve" data-id="${c.id}">${icon('check', 16)} Duyệt và lên lịch</button><button class="btn no sm" data-rv="reject" data-id="${c.id}">Từ chối và hoàn tiền</button>` : ''}
          ${pend ? `<button class="btn sec sm" data-rv="pay" data-id="${c.id}">Xác nhận đã nhận tiền</button>` : ''}
          <a class="btn sec sm" href="/go/play/${c.id}?admin=1" target="_blank" rel="noopener">${icon('eye', 16)} Xem toàn màn hình</a>
          ${['live', 'ended'].includes(c.status) ? `<a class="btn sec sm" href="#/plays/log">${icon('history', 16)} Nhật ký phát</a>` : ''}</div></div></div></div>`;
  };
  $('#page').innerHTML = tabs + `<div class="note info" style="margin-bottom:14px">Đối tác tạo chiến dịch ở <a href="/go/" target="_blank" rel="noopener">xanh24.com/go</a> và thanh toán. Duyệt thì hệ thống tự lên lịch phát trên các màn đã chọn; từ chối thì đơn được ghi hoàn 100% và khách nhận lý do.</div>` + sub +
    (d.items.length ? d.items.map(card).join('') : '<div class="empty">Không có chiến dịch ở mục này</div>');
  $$('[data-rv]').forEach(b => b.onclick = async () => {
    const c = d.items.find(x => String(x.id) === b.dataset.id), a = b.dataset.rv;
    try {
      if (a === 'approve') {
        if (await confirmBox('Duyệt chiến dịch', `Duyệt nội dung và lên lịch phát cho <b>${esc(c.name)}</b> trên ${(c.screens || []).length} màn?`, { okText: 'Duyệt' }) === null) return;
        await api(PARTNER_API + '/go/campaigns/' + c.id + '/review', { method: 'POST', body: { decision: 'approve', note: '' } }); toast('Đã duyệt, lịch phát đã tạo', 'ok');
      } else if (a === 'reject') {
        const note = await confirmBox('Từ chối chiến dịch', `Khách sẽ đọc lý do và đơn <b>${esc(c.order?.code || '')}</b> được ghi hoàn 100% (${VND(c.order?.amount_vnd)}). Bạn vẫn phải chuyển khoản hoàn lại ngoài hệ thống.`, { input: 'Lý do từ chối (bắt buộc)', okText: 'Từ chối', danger: true });
        if (note === null) return; if (!note) { toast('Cần ghi lý do để khách sửa nội dung', 'err'); return; }
        await api(PARTNER_API + '/go/campaigns/' + c.id + '/review', { method: 'POST', body: { decision: 'reject', note } }); toast('Đã từ chối và ghi hoàn tiền', 'ok');
      } else if (a === 'pay') {
        const ref = await confirmBox('Xác nhận đã nhận tiền', `Cần nhận <b>${VND(c.order.amount_vnd)}</b>, nội dung chuyển khoản <b>${esc(c.order.code)}</b>.`, { input: 'Mã giao dịch ngân hàng', okText: 'Xác nhận' });
        if (!ref) return;
        await api(PARTNER_API + '/orders/' + c.order.id + '/confirm-payment', { method: 'POST', body: { bank_ref: ref, amount_vnd: c.order.amount_vnd } }); toast('Đã xác nhận thanh toán', 'ok');
      }
      PAGES.plays('review');
    } catch (e) { fail(e); }
  });
};
async function playsLog(tabs) {
  const qs = new URLSearchParams(location.hash.split('?')[1] || '');
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const from = qs.get('from') || new Date(Date.now() - 6 * 86400000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10), to = qs.get('to') || today, device = qs.get('device') || '';
  const params = new URLSearchParams({ from, to }); if (device) params.set('device', device);
  const [d, devs] = await Promise.all([api('/api/admin/plays?' + params), api('/api/admin/devices')]);
  if (!d.enabled) { $('#page').innerHTML = tabs + `<div class="note warn">${esc(d.error || 'Chưa có nhật ký phát')}</div>`; return; }
  $('#page').innerHTML = tabs + `<div class="toolbar" style="flex-wrap:wrap">
      <label class="muted" style="font-size:.85rem">Từ</label><input class="in" type="date" id="lgFrom" value="${esc(from)}" style="max-width:170px">
      <label class="muted" style="font-size:.85rem">đến</label><input class="in" type="date" id="lgTo" value="${esc(to)}" style="max-width:170px">
      <select class="in" id="lgDev" style="max-width:280px">${opt('', 'Tất cả màn', device)}${devs.items.map(x => opt(x.code, x.code + ' — ' + x.name, device)).join('')}</select>
      <button class="btn pri sm" id="lgGo">Xem</button><span style="flex:1"></span><button class="btn sec sm" id="lgCsv">${icon('download', 16)} Tải Excel (CSV)</button></div>
    <div class="grid g4" style="margin-bottom:16px">
      <div class="card kpi"><span class="ki">${icon('chart')}</span><span><b>${d.total.toLocaleString('vi-VN')}</b><small>Lượt phát</small><div class="delta">${VNDAY(from)} → ${VNDAY(to)}</div></span></div>
      <div class="card kpi"><span class="ki" style="background:#E9F8F1;color:var(--green)">${icon('clock')}</span><span><b>${dur(d.total_ms)}</b><small>Tổng thời gian hiển thị</small></span></div>
      <div class="card kpi"><span class="ki" style="background:#EFE9FF;color:var(--violet)">${icon('device')}</span><span><b>${d.by_device.length}</b><small>Màn có phát</small></span></div>
      <div class="card kpi"><span class="ki" style="background:#FFF5E6;color:#A8640F">${icon('ad')}</span><span><b>${d.by_ad.length}</b><small>Quảng cáo đã phát</small></span></div></div>
    <div class="card" style="margin-bottom:16px"><div class="card-b"><b>Lượt phát theo ngày</b><div id="lgChart" style="margin-top:8px"></div></div></div>
    <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin-bottom:16px">
      <div class="card"><div class="card-b"><b>Theo màn</b><table class="tbl" style="margin-top:8px"><thead><tr><th>Màn</th><th>Lượt</th><th>Thời gian</th><th>Lần cuối</th></tr></thead><tbody>${d.by_device.map(x => `<tr><td><div class="name">${esc(x.code)}</div><div class="sub">${esc(x.name)}</div></td><td><b>${x.plays}</b></td><td>${dur(x.ms)}</td><td class="sub">${fmtTime(x.last)}</td></tr>`).join('') || '<tr><td colspan="4" class="empty">Chưa có lượt phát</td></tr>'}</tbody></table></div></div>
      <div class="card"><div class="card-b"><b>Theo quảng cáo</b><table class="tbl" style="margin-top:8px"><thead><tr><th>Quảng cáo</th><th>Loại</th><th>Lượt</th><th>Màn</th></tr></thead><tbody>${d.by_ad.map(x => `<tr><td><div class="name">${esc(x.title)}</div><div class="sub">${dur(x.ms)}</div></td><td>${x.kind ? kindTag(x.kind) : ''}</td><td><b>${x.plays}</b></td><td class="sub">${esc(x.devices.join(', '))}</td></tr>`).join('') || '<tr><td colspan="4" class="empty">Chưa có lượt phát</td></tr>'}</tbody></table></div></div></div>
    <div class="card"><div class="card-b"><b>Nhật ký chi tiết</b> <span class="muted" style="font-size:.8rem">${d.log_truncated ? `(hiện 1.000 lượt mới nhất, tải CSV để xem đủ ${d.total.toLocaleString('vi-VN')} lượt)` : ''}</span>
      <table class="tbl" style="margin-top:8px"><thead><tr><th>Thời điểm</th><th>Màn</th><th>Quảng cáo</th><th>Hiển thị</th><th>Ghi chú</th></tr></thead><tbody>
      ${d.log.map(r => `<tr><td>${fmtTime(r.at)}</td><td>${esc(r.device)}</td><td>${esc(r.title)}${r.campaign_id ? ` <span class="sub">· chiến dịch #${r.campaign_id}</span>` : ''}</td><td>${dur(r.ms)}</td><td class="sub">${r.offline ? 'ghi khi mất mạng, gửi lúc ' + fmtTime(r.received_at) : ''}</td></tr>`).join('') || '<tr><td colspan="5" class="empty">Chưa có lượt phát trong khoảng này</td></tr>'}</tbody></table></div></div>`;
  lineChart($('#lgChart'), d.days, [{ key: 'plays', label: 'Lượt phát', color: 'var(--series-1, #2A62B8)' }]);
  const go = () => { const p = new URLSearchParams({ from: $('#lgFrom').value, to: $('#lgTo').value }); if ($('#lgDev').value) p.set('device', $('#lgDev').value); location.hash = '#/plays/log?' + p; };
  $('#lgGo').onclick = go;
  $('#lgCsv').onclick = async () => {
    try {
      const p = new URLSearchParams({ from: $('#lgFrom').value, to: $('#lgTo').value, format: 'csv' }); if ($('#lgDev').value) p.set('device', $('#lgDev').value);
      const r = await fetch('/api/admin/plays?' + p, { headers: A.token ? { Authorization: 'Bearer ' + A.token } : {} });
      if (!r.ok) throw new Error('Không tải được tệp (' + r.status + ')');
      const url = URL.createObjectURL(await r.blob()); const a = document.createElement('a');
      a.href = url; a.download = (r.headers.get('Content-Disposition') || '').split('filename=')[1] || 'nhat-ky-phat.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) { fail(e); }
  };
}

// ---- Devices
PAGES.devices = async () => {
  setHead('Màn hình kiosk', 'Màn hình LCD Android tương tác đặt tại điểm công cộng', can('devices.manage') ? `<button class="btn pri sm" id="dvNew">${icon('plus', 16)} Thêm màn hình</button>` : '');
  const d = await api('/api/admin/devices');
  const base = location.origin;
  $('#page').innerHTML = `<div class="card">${d.items.length ? `<table class="tbl"><thead><tr><th>Trạng thái</th><th>Màn hình</th><th>Phường</th><th>Vị trí</th><th>Chờ (giây)</th><th>Lần cuối</th><th></th></tr></thead><tbody>
    ${d.items.map(v => `<tr><td><span class="devdot ${v.online ? 'on' : ''}"></span>${v.online ? 'Trực tuyến' : 'Ngoại tuyến'}</td><td><div class="name">${esc(v.name)}</div><div class="sub">${esc(v.code)} · ${esc(v.address || '')}</div></td>
      <td>${wardName(v.ward_slug)}</td><td class="sub">${v.lat ? `${(+v.lat).toFixed(5)}, ${(+v.lng).toFixed(5)}` : '—'}${v.gps_lat ? `<br><span title="Vị trí thiết bị tự báo về">📡 GPS ${(+v.gps_lat).toFixed(5)}, ${(+v.gps_lng).toFixed(5)} ±${Math.round(v.gps_acc || 0)} m · ${ago(v.gps_at)}</span>` : ''}<br>${({ auto: 'Tự động', fixed: 'Cố định', gps: 'Theo GPS' })[v.location_mode || 'auto']}</td><td>${v.idle_timeout || 'Mặc định'}</td><td class="sub">${ago(v.last_seen)}<br>${esc(v.screen || '')}</td>
      <td style="text-align:right;white-space:nowrap"><button class="btn sec sm" data-setup="${v.id}">${icon('qr', 16)} Cài đặt</button> ${can('devices.manage') ? `<button class="btn sec sm" data-dev="${v.id}">${icon('edit', 16)} Sửa</button>` : ''}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">Chưa có màn hình</div>'}</div>
    <div class="card" style="margin-top:16px"><div class="card-h"><h3>Hướng dẫn cài đặt trên màn hình Android</h3></div><div class="card-b note" style="border:0;border-radius:0 0 18px 18px">
      <b>Khuyến nghị:</b> cài ứng dụng <a href="/downloads/Xanh24-Kiosk.apk" download>Xanh24 Kiosk (APK Android)</a> → mở lần đầu nhập địa chỉ máy chủ và mã màn hình; ứng dụng tự chạy toàn màn hình, lưu bộ nhớ đệm và tự cập nhật dữ liệu. Menu ẩn: chạm nhanh 5 lần góc trên bên phải + PIN.<br>Hoặc dùng trình duyệt: 1. Cài trình duyệt kiosk (VD: Fully Kiosk Browser hoặc Chrome ở chế độ ghim ứng dụng). 2. Đặt trang khởi động là liên kết cài đặt của thiết bị (nút “Cài đặt”). 3. Bật tự khởi động cùng máy, tắt tắt-màn-hình, khoá điều hướng hệ thống. 4. Màn hình tự về chế độ chờ và phát quảng cáo sau ${esc(String((await api('/api/admin/settings')).idle_timeout || 40))} giây không có thao tác. Giữ logo 3 giây + nhập PIN để mở menu thiết bị.</div></div>`;
  $$('[data-setup]').forEach(b => b.onclick = () => { const v = d.items.find(x => x.id === +b.dataset.setup); const url = `${base}/?device=${encodeURIComponent(v.code)}`; modal(`<div class="mh"><h3>Cài đặt ${esc(v.code)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb"><div class="qrwrap"><div class="q">${qrSVG(url, { size: 180 })}</div><div><p>Mở liên kết sau trên màn hình kiosk (hoặc quét QR bằng máy tính bảng):</p><p><code>${esc(url)}</code></p><a class="btn sec sm" href="${esc(url)}" target="_blank">${icon('eye', 16)} Xem thử</a></div></div></div>`); });
  const edit = async (v = { code: '', name: '', active: 1 }) => {
    modal(`<div class="mh"><h3>${v.id ? 'Sửa màn hình' : 'Thêm màn hình'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row2"><div class="field"><label>Mã thiết bị</label><input class="in" id="d_code" value="${esc(v.code)}" ${v.id ? 'disabled' : ''} placeholder="HK-02"></div><div class="field"><label>Tên hiển thị</label><input class="in" id="d_name" value="${esc(v.name)}"></div></div>
      <div class="row2"><div class="field"><label>Phường</label><select class="in" id="d_ward">${wardOptions(v.ward_slug, '— Không gán —')}</select></div><div class="field"><label>Thời gian chờ về idle (giây)</label><input class="in" type="number" id="d_idle" value="${v.idle_timeout || ''}" placeholder="Mặc định hệ thống"></div></div>
      <div class="field"><label>Vị trí lắp đặt</label><input class="in" id="d_addr" value="${esc(v.address || '')}"></div>
      <div class="minimap" id="dmap" style="height:260px"></div><div class="row2" style="margin-top:10px"><input class="in" id="d_lat" value="${v.lat ?? ''}" placeholder="Vĩ độ"><input class="in" id="d_lng" value="${v.lng ?? ''}" placeholder="Kinh độ"></div>
      <div class="row2" style="margin-top:10px"><div class="field"><label>Nguồn vị trí “Bạn đang ở đây”</label><select class="in" id="d_mode">
        <option value="auto" ${(v.location_mode || 'auto') === 'auto' ? 'selected' : ''}>Tự động — GPS thiết bị khi chính xác (≤ 100 m) hoặc khi toạ độ trên lệch xa vị trí thật</option>
        <option value="fixed" ${v.location_mode === 'fixed' ? 'selected' : ''}>Cố định — luôn dùng toạ độ khai báo ở trên</option>
        <option value="gps" ${v.location_mode === 'gps' ? 'selected' : ''}>Theo GPS — luôn dùng vị trí thiết bị báo về</option></select></div>
        <div class="field"><label>Vị trí thiết bị báo về</label><div class="sub" style="padding-top:8px">${v.gps_lat ? `${(+v.gps_lat).toFixed(6)}, ${(+v.gps_lng).toFixed(6)} · sai số ±${Math.round(v.gps_acc || 0)} m · ${esc(v.gps_src || '')} · ${ago(v.gps_at)} <button type="button" class="btn sec sm" id="d_usegps" style="margin-left:6px">Dùng vị trí này</button>` : 'Chưa nhận được (cài ứng dụng Xanh24 Kiosk và cho phép Vị trí)'}</div></div></div>
      <label style="display:flex;gap:8px;align-items:center;margin-top:12px;font-weight:600"><input type="checkbox" id="d_act" ${v.active ? 'checked' : ''}> Đang hoạt động</label></div>
      <div class="mf">${v.id ? `<button class="btn no" id="d_del" style="margin-right:auto">Xoá</button>` : ''}<button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="d_save">Lưu</button></div>`, { wide: true });
    await mapPicker($('#dmap'), v.lat, v.lng, (la, ln) => { $('#d_lat').value = la.toFixed(6); $('#d_lng').value = ln.toFixed(6); });
    $('#d_usegps') && ($('#d_usegps').onclick = () => { $('#d_lat').value = (+v.gps_lat).toFixed(6); $('#d_lng').value = (+v.gps_lng).toFixed(6); toast('Đã điền vị trí GPS — bấm Lưu để áp dụng', 'ok'); });
    $('#d_save').onclick = async () => { try { await api('/api/admin/devices' + (v.id ? '/' + v.id : ''), { method: v.id ? 'PUT' : 'POST', body: { code: $('#d_code').value.trim(), name: $('#d_name').value, ward_slug: $('#d_ward').value || null, idle_timeout: +$('#d_idle').value || null, address: $('#d_addr').value, lat: parseFloat($('#d_lat').value) || null, lng: parseFloat($('#d_lng').value) || null, location_mode: $('#d_mode').value, active: $('#d_act').checked ? 1 : 0 } }); closeModal(); toast('Đã lưu', 'ok'); PAGES.devices(); } catch (e) { fail(e); } };
    $('#d_del') && ($('#d_del').onclick = async () => { if (await confirmBox('Xoá màn hình', 'Xoá thiết bị này?', { danger: true, okText: 'Xoá' }) === null) return; await api('/api/admin/devices/' + v.id, { method: 'DELETE' }); PAGES.devices(); });
  };
  $('#dvNew') && ($('#dvNew').onclick = () => edit());
  $$('[data-dev]').forEach(b => b.onclick = () => edit(d.items.find(x => x.id === +b.dataset.dev)));
};

// ---- Wards
PAGES.wards = async (slug) => {
  setHead('Ranh giới phường / xã', 'Số hoá từ bản đồ phương án thành lập ĐVHC (VN-2000 → WGS84)', `<a class="btn sec sm" href="/api/admin/wards/export.geojson" id="wExp">${icon('download', 16)} Xuất GeoJSON</a>`);
  $('#wExp').onclick = async (e) => { e.preventDefault(); const r = await fetch('/api/admin/wards/export.geojson', { headers: { Authorization: 'Bearer ' + A.token } }); const b = await r.blob(); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'xanh24_ranh_gioi.geojson'; a.click(); };
  const d = await api('/api/admin/wards?geometry=1');
  $('#page').innerHTML = `<div class="split"><div class="card" style="overflow:hidden"><div class="card-h"><input class="in" id="wq" placeholder="Tìm phường…"></div><div id="wl" style="max-height:calc(100vh - 240px);overflow:auto"></div></div>
    <div class="grid"><div class="card"><div class="minimap" id="wmap" style="height:420px;border:0;border-radius:18px 18px 0 0"></div><div class="card-b" id="wdet"><p class="muted" style="margin:0">Chọn phường để xem chi tiết, đối chiếu bản đồ gốc và cập nhật ranh giới.</p></div></div></div></div>`;
  const draw = () => { const q = $('#wq').value.toLowerCase(); $('#wl').innerHTML = d.items.filter(w => w.name.toLowerCase().includes(q)).map(w => `<div class="revitem" data-s="${w.slug}"><span style="flex:1"><b>${esc(w.name)}</b><small>${w.area_km2 ?? '—'} km² · ${w.n} địa điểm · sai số khớp ${w.info?.fit_rms_m ?? '—'} m</small></span>${w.published ? '' : '<span class="tag amber">Ẩn</span>'}</div>`).join(''); $$('#wl .revitem').forEach(el => el.onclick = () => pick(el.dataset.s)); };
  $('#wq').oninput = draw; draw();
  const m = new maplibregl.Map({ container: 'wmap', style: tileStyle(), center: [105.83, 21.02], zoom: 10.5, attributionControl: { compact: true } }); mapsToClean.push(m);
  const fc = { type: 'FeatureCollection', features: d.items.filter(w => w.geometry).map(w => ({ type: 'Feature', id: w.slug, properties: { slug: w.slug, name: w.name }, geometry: w.geometry })) };
  m.on('load', () => {
    m.addSource('w', { type: 'geojson', data: fc, promoteId: 'slug' });
    m.addLayer({ id: 'wf', type: 'fill', source: 'w', paint: { 'fill-color': ['case', ['boolean', ['feature-state', 'sel'], false], '#22C98A', '#2A62B8'], 'fill-opacity': ['case', ['boolean', ['feature-state', 'sel'], false], 0.3, 0.08] } });
    m.addLayer({ id: 'wlines', type: 'line', source: 'w', paint: { 'line-color': '#14346F', 'line-width': 1.2 } });
    m.on('click', 'wf', (e) => pick(e.features[0].properties.slug));
    if (slug) pick(slug);
  });
  let sel = null;
  function pick(s) {
    const w = d.items.find(x => x.slug === s); if (!w) return;
    if (sel) m.setFeatureState({ source: 'w', id: sel }, { sel: false }); sel = s; m.setFeatureState({ source: 'w', id: s }, { sel: true });
    $$('#wl .revitem').forEach(el => el.classList.toggle('on', el.dataset.s === s));
    if (w.geometry) { const b = new maplibregl.LngLatBounds(); const add = (c) => typeof c[0] === 'number' ? b.extend(c) : c.forEach(add); add(w.geometry.coordinates); m.fitBounds(b, { padding: 40, duration: 600 }); }
    $('#wdet').innerHTML = `<div style="display:flex;gap:10px;align-items:center;margin-bottom:12px"><h3 style="margin:0;color:var(--navy);flex:1">${esc(w.name)}</h3>${can('wards.edit_info') ? `<label style="display:flex;gap:8px;align-items:center;font-weight:600">Hiển thị công khai <span class="switch ${w.published ? 'on' : ''}" id="wPub"></span></label>` : ''}</div>
      <div class="grid g3" style="margin-bottom:14px"><div class="note"><b>${w.area_km2 ?? '—'} km²</b><br><small>Diện tích tính từ polygon</small></div><div class="note"><b>${w.n}</b><br><small>Địa điểm công khai</small></div><div class="note"><b>${w.info?.fit_rms_m ?? '—'} m</b><br><small>Sai số khớp lưới toạ độ</small></div></div>
      <p class="muted" style="font-size:.8rem">Nguồn: ${esc(w.source || '')}<br>Cập nhật: ${fmtTime(w.updated_at)} · ${esc(w.updated_by || '')}</p>
      <div class="row2"><div><b style="font-size:.85rem">Bản đồ phương án gốc</b><div class="scan" style="margin-top:6px"><a href="${esc(w.scan_image || '')}" target="_blank"><img src="${esc(w.scan_image || '')}" alt="" loading="lazy"></a></div></div>
      <div>${can('wards.edit_geometry') ? `<b style="font-size:.85rem">Cập nhật ranh giới (S0)</b><p class="muted" style="font-size:.8rem">Tải lên tệp GeoJSON (Polygon/MultiPolygon, WGS84) từ dữ liệu chính thức của Sở TN&MT để thay thế ranh giới số hoá.</p>
        <button class="btn sec sm" id="wUp">${icon('upload', 16)} Tải GeoJSON</button><label style="display:flex;gap:8px;align-items:center;margin-top:10px;font-size:.82rem"><input type="checkbox" id="wRe" checked> Gán lại phường cho các địa điểm</label>` : '<div class="note">Chỉ Admin S0 được thay đổi ranh giới hành chính.</div>'}</div></div>`;
    $('#wPub') && ($('#wPub').onclick = async () => { try { await api('/api/admin/wards/' + s, { method: 'PUT', body: { published: w.published ? 0 : 1 } }); w.published = w.published ? 0 : 1; wardGeoCache = null; pick(s); draw(); } catch (e) { fail(e); } });
    $('#wUp') && ($('#wUp').onclick = async () => {
      const [f] = await pickFiles('.geojson,.json', false); if (!f) return;
      try { const g = JSON.parse(await f.text()); if (await confirmBox('Thay ranh giới', `Thay ranh giới <b>${esc(w.name)}</b> bằng dữ liệu từ ${esc(f.name)}?`, { okText: 'Cập nhật' }) === null) return; await api('/api/admin/wards/' + s, { method: 'PUT', body: { geometry: g, source: 'Tải lên: ' + f.name, reassign: $('#wRe').checked } }); toast('Đã cập nhật ranh giới', 'ok'); wardGeoCache = null; PAGES.wards(s); } catch (e) { fail(e); }
    });
  }
};

// ---- Transit
PAGES.transit = async () => {
  setHead('Xe buýt & Metro', 'Tuyến, nhà ga, trạm dừng dùng cho gợi ý lộ trình', can('transit.manage') ? `<button class="btn sec sm" id="stNew">${icon('plus', 16)} Trạm dừng</button><button class="btn pri sm" id="lnNew">${icon('plus', 16)} Tuyến</button>` : '');
  const d = await api('/api/admin/transit');
  $('#page').innerHTML = `<div class="grid g2"><div class="card"><div class="card-h"><h3>Tuyến</h3></div><table class="tbl"><tbody>${d.lines.map(l => `<tr><td><span class="tag" style="background:${esc(l.color)};color:#fff;border:0">${esc(l.code)}</span></td><td><div class="name">${esc(l.name)}</div><div class="sub">${esc(l.kind)} · ${(l.stops || []).length} trạm · ${esc(l.status)}</div></td><td style="text-align:right">${can('transit.manage') ? `<button class="btn sec sm" data-ln="${l.id}">${icon('edit', 16)}</button>` : ''}</td></tr>`).join('')}</tbody></table></div>
    <div class="card"><div class="card-h"><h3>Trạm dừng / Nhà ga (${d.stops.length})</h3></div><div style="max-height:600px;overflow:auto"><table class="tbl"><tbody>${d.stops.map(s => `<tr><td><div class="name">${esc(s.name)}</div><div class="sub">${esc((s.lines || []).join(', '))} · ${(+s.lat).toFixed(5)}, ${(+s.lng).toFixed(5)}</div></td><td>${s.verified ? '<span class="tag green">Đã xác minh</span>' : '<span class="tag amber">Cần xác minh</span>'}</td><td style="text-align:right">${can('transit.manage') ? `<button class="btn sec sm" data-st="${s.id}">${icon('edit', 16)}</button>` : ''}</td></tr>`).join('')}</tbody></table></div></div></div>`;
  const editStop = async (s = { kind: 'bus', name: '', lines: [], verified: 0 }) => {
    modal(`<div class="mh"><h3>${s.id ? 'Sửa trạm' : 'Thêm trạm'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row3"><div class="field"><label>Loại</label><select class="in" id="s_kind">${opt('bus', 'Xe buýt', s.kind)}${opt('metro', 'Metro', s.kind)}${opt('brt', 'BRT', s.kind)}</select></div><div class="field" style="grid-column:span 2"><label>Tên</label><input class="in" id="s_name" value="${esc(s.name)}"></div></div>
      <div class="field"><label>Mã tuyến đi qua (cách nhau dấu phẩy)</label><input class="in" id="s_lines" value="${esc((s.lines || []).join(', '))}"></div>
      <div class="minimap" id="smap" style="height:260px"></div><div class="row2" style="margin-top:10px"><input class="in" id="s_lat" value="${s.lat ?? ''}"><input class="in" id="s_lng" value="${s.lng ?? ''}"></div>
      <label style="display:flex;gap:8px;align-items:center;margin-top:10px;font-weight:600"><input type="checkbox" id="s_ver" ${s.verified ? 'checked' : ''}> Đã xác minh thực địa</label></div>
      <div class="mf">${s.id ? '<button class="btn no" id="s_del" style="margin-right:auto">Xoá</button>' : ''}<button class="btn pri" id="s_save">Lưu</button></div>`, { wide: true });
    await mapPicker($('#smap'), s.lat, s.lng, (la, ln) => { $('#s_lat').value = la.toFixed(6); $('#s_lng').value = ln.toFixed(6); });
    $('#s_save').onclick = async () => { try { await api('/api/admin/transit/stops' + (s.id ? '/' + s.id : ''), { method: s.id ? 'PUT' : 'POST', body: { kind: $('#s_kind').value, name: $('#s_name').value, lines: $('#s_lines').value.split(',').map(x => x.trim()).filter(Boolean), lat: +$('#s_lat').value, lng: +$('#s_lng').value, verified: $('#s_ver').checked ? 1 : 0 } }); closeModal(); PAGES.transit(); } catch (e) { fail(e); } };
    $('#s_del') && ($('#s_del').onclick = async () => { await api('/api/admin/transit/stops/' + s.id, { method: 'DELETE' }); closeModal(); PAGES.transit(); });
  };
  const editLine = (l = { kind: 'bus', code: '', name: '', color: '#2A62B8', status: 'operating', stops: [] }) => {
    modal(`<div class="mh"><h3>${l.id ? 'Sửa tuyến' : 'Thêm tuyến'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row3"><div class="field"><label>Loại</label><select class="in" id="l_kind">${opt('bus', 'Xe buýt', l.kind)}${opt('metro', 'Metro', l.kind)}${opt('brt', 'BRT', l.kind)}</select></div><div class="field"><label>Mã tuyến</label><input class="in" id="l_code" value="${esc(l.code)}"></div><div class="field"><label>Màu</label><input class="in" type="color" id="l_color" value="${esc(l.color)}"></div></div>
      <div class="field"><label>Tên tuyến</label><input class="in" id="l_name" value="${esc(l.name)}"></div>
      <div class="row2"><div class="field"><label>Đơn vị vận hành</label><input class="in" id="l_op" value="${esc(l.operator || '')}"></div><div class="field"><label>Trạng thái</label><select class="in" id="l_st">${opt('operating', 'Đang khai thác', l.status)}${opt('construction', 'Đang xây dựng', l.status)}${opt('suspended', 'Tạm dừng', l.status)}</select></div></div>
      <div class="field"><label>Các trạm theo thứ tự (giữ Ctrl để chọn nhiều; thứ tự theo danh sách)</label><select class="in" id="l_stops" multiple style="height:180px">${d.stops.map(s => `<option value="${s.id}" ${(l.stops || []).includes(s.id) ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select></div>
      <div class="field"><label>Thông tin</label><textarea class="in" id="l_info">${esc(l.info || '')}</textarea></div></div>
      <div class="mf">${l.id ? '<button class="btn no" id="l_del" style="margin-right:auto">Xoá</button>' : ''}<button class="btn pri" id="l_save">Lưu</button></div>`);
    $('#l_save').onclick = async () => {
      const ids = [...$('#l_stops').selectedOptions].map(o => +o.value);
      const ordered = (l.stops || []).filter(i => ids.includes(i)).concat(ids.filter(i => !(l.stops || []).includes(i)));
      const geom = { type: 'LineString', coordinates: ordered.map(i => d.stops.find(s => s.id === i)).filter(Boolean).map(s => [s.lng, s.lat]) };
      try { await api('/api/admin/transit/lines' + (l.id ? '/' + l.id : ''), { method: l.id ? 'PUT' : 'POST', body: { kind: $('#l_kind').value, code: $('#l_code').value, name: $('#l_name').value, color: $('#l_color').value, operator: $('#l_op').value, status: $('#l_st').value, info: $('#l_info').value, stops: ordered, geometry: geom.coordinates.length > 1 ? geom : null } }); closeModal(); PAGES.transit(); } catch (e) { fail(e); }
    };
    $('#l_del') && ($('#l_del').onclick = async () => { await api('/api/admin/transit/lines/' + l.id, { method: 'DELETE' }); closeModal(); PAGES.transit(); });
  };
  $('#stNew') && ($('#stNew').onclick = () => editStop()); $('#lnNew') && ($('#lnNew').onclick = () => editLine());
  $$('[data-st]').forEach(b => b.onclick = () => editStop(d.stops.find(s => s.id === +b.dataset.st)));
  $$('[data-ln]').forEach(b => b.onclick = () => editLine(d.lines.find(s => s.id === +b.dataset.ln)));
};

// ---- Modules
PAGES.modules = async () => {
  setHead('Module mở rộng', 'Cổng mở cho các tính năng phát triển sau', can('modules.manage') ? `<button class="btn pri sm" id="mdNew">${icon('plus', 16)} Đăng ký module</button>` : '');
  const d = await api('/api/admin/modules');
  $('#page').innerHTML = `<div class="note info" style="margin-bottom:16px">Module kiểu <b>iframe</b> được mở trong kiosk và nhận ngữ cảnh (thiết bị, phường, ngôn ngữ, vị trí) qua <code>postMessage</code> — có thể yêu cầu mở địa điểm/chỉ đường. Module kiểu <b>link</b> hiển thị QR để mở trên điện thoại. Module phía máy chủ đặt tệp Python trong <code>server/modules/</code>. Xem <code>docs/MODULES.md</code>.</div>
    <div class="grid g3">${d.items.map(m => `<div class="card"><div class="card-b"><div style="display:flex;gap:12px;align-items:center"><span class="ki" style="width:46px;height:46px;border-radius:14px;display:grid;place-items:center;background:${esc(m.color)};color:#fff">${icon(m.icon || 'grid', 22)}</span><span style="flex:1"><b>${esc(m.name)}</b><div class="sub muted" style="font-size:.78rem">${esc(m.key)} · ${esc(m.kind)} · v${esc(m.version || '1.0')}</div></span>${can('modules.manage') ? `<span class="switch ${m.enabled ? 'on' : ''}" data-tg="${esc(m.key)}"></span>` : (m.enabled ? '<span class="tag green">Bật</span>' : '<span class="tag">Tắt</span>')}</div>
      <p class="muted" style="font-size:.85rem;min-height:40px">${esc(m.description || '')}</p><div class="sub" style="font-size:.78rem;word-break:break-all"><code>${esc(m.entry_url || '(chưa cấu hình)')}</code></div>
      ${can('modules.manage') ? `<div style="margin-top:10px"><button class="btn sec sm" data-md="${esc(m.key)}">${icon('edit', 16)} Cấu hình</button></div>` : ''}</div></div>`).join('')}</div>`;
  $$('[data-tg]').forEach(s => s.onclick = async () => { const m = d.items.find(x => x.key === s.dataset.tg); try { await api('/api/admin/modules/' + m.key, { method: 'PUT', body: { enabled: m.enabled ? 0 : 1 } }); PAGES.modules(); } catch (e) { fail(e); } });
  const edit = (m = { key: '', name: '', kind: 'iframe', entry_url: '', icon: 'grid', color: '#2A62B8', placement: 'kiosk_menu', enabled: 0, config: {}, sort: 10 }) => {
    modal(`<div class="mh"><h3>${m.name ? 'Cấu hình module' : 'Đăng ký module'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row2"><div class="field"><label>Mã module</label><input class="in" id="m_key" value="${esc(m.key)}" ${m.name ? 'disabled' : ''}></div><div class="field"><label>Tên hiển thị</label><input class="in" id="m_name" value="${esc(m.name)}"></div></div>
      <div class="row3"><div class="field"><label>Kiểu</label><select class="in" id="m_kind">${opt('iframe', 'iframe (mở trong kiosk)', m.kind)}${opt('link', 'link (QR trên kiosk)', m.kind)}${opt('api', 'api (chỉ máy chủ)', m.kind)}</select></div><div class="field"><label>Biểu tượng</label><input class="in" id="m_icon" value="${esc(m.icon)}"></div><div class="field"><label>Màu</label><input class="in" type="color" id="m_color" value="${esc(m.color)}"></div></div>
      <div class="field"><label>Địa chỉ (entry URL)</label><input class="in" id="m_url" value="${esc(m.entry_url || '')}" placeholder="/modules/ten-module/index.html hoặc https://…"></div>
      <div class="row2"><div class="field"><label>Thứ tự</label><input class="in" type="number" id="m_sort" value="${m.sort || 0}"></div><div class="field"><label>Phiên bản</label><input class="in" id="m_ver" value="${esc(m.version || '1.0')}"></div></div>
      <div class="field"><label>Mô tả</label><textarea class="in" id="m_desc">${esc(m.description || '')}</textarea></div>
      <div class="field"><label>Cấu hình riêng (JSON)</label><textarea class="in" id="m_cfg" style="font-family:monospace;font-size:.8rem">${esc(JSON.stringify(m.config || {}, null, 2))}</textarea></div></div>
      <div class="mf">${m.name ? '<button class="btn no" id="m_del" style="margin-right:auto">Gỡ module</button>' : ''}<button class="btn pri" id="m_save">Lưu</button></div>`);
    $('#m_save').onclick = async () => { let cfg; try { cfg = JSON.parse($('#m_cfg').value || '{}'); } catch { return toast('JSON cấu hình không hợp lệ', 'err'); } const body = { key: $('#m_key').value, name: $('#m_name').value, kind: $('#m_kind').value, icon: $('#m_icon').value, color: $('#m_color').value, entry_url: $('#m_url').value, sort: +$('#m_sort').value, version: $('#m_ver').value, description: $('#m_desc').value, config: cfg };
      try { await api('/api/admin/modules' + (m.name ? '/' + m.key : ''), { method: m.name ? 'PUT' : 'POST', body }); closeModal(); PAGES.modules(); } catch (e) { fail(e); } };
    $('#m_del') && ($('#m_del').onclick = async () => { if (await confirmBox('Gỡ module', 'Gỡ đăng ký module này?', { danger: true }) === null) return; await api('/api/admin/modules/' + m.key, { method: 'DELETE' }); PAGES.modules(); });
  };
  $('#mdNew') && ($('#mdNew').onclick = () => edit());
  $$('[data-md]').forEach(b => b.onclick = () => edit(d.items.find(x => x.key === b.dataset.md)));
};

// ---- Cổng đối tác (gói quảng cáo, đơn hàng, tài khoản nhận tiền)
const VND = (n) => n == null ? '—' : Number(n).toLocaleString('vi-VN') + ' đ';
const isoTime = (t) => t ? new Date(t).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' }) : '—';
const PARTNER_UNITS = { plays_per_day: 'lượt phát/ngày', plays_total: 'lượt phát (tổng)', days: 'ngày' };
const ORDER_STATUS = { draft: 'Nháp', pending_payment: 'Chờ chuyển khoản', paid: 'Đã nhận tiền', in_review: 'Chờ duyệt nội dung', approved: 'Đã duyệt', scheduled: 'Đã lên lịch', live: 'Đang chạy', completed: 'Hoàn tất', refunded: 'Đã hoàn tiền', cancelled: 'Đã huỷ' };
const PARTNER_API = '/api/modules/partner/admin';
PAGES.partner = async (tab) => {
  tab = String(tab || '').split('?')[0]; if (!['packages', 'orders', 'bank'].includes(tab)) tab = 'packages';
  setHead('Cổng đối tác', 'Gói quảng cáo, đơn hàng và tài khoản nhận tiền', tab === 'packages' ? `<button class="btn pri sm" id="pkNew">${icon('plus', 16)} Thêm gói</button>` : '');
  const tabs = `<div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap">${[['packages', 'Gói quảng cáo'], ['orders', 'Đơn hàng'], ['bank', 'Tài khoản nhận tiền']].map(([k, l]) => `<a class="btn ${k === tab ? 'pri' : 'sec'} sm" href="#/partner/${k}">${l}</a>`).join('')}
    <a class="btn sec sm" href="/partner/" target="_blank" style="margin-left:auto">${icon('link', 16)} Mở trang đối tác</a></div>`;
  const off = (e) => { $('#page').innerHTML = tabs + `<div class="note warn">${/not found|404/i.test(e.message) ? 'Cổng đối tác chưa được bật trên máy chủ này (thiếu biến môi trường <code>DATABASE_URL_PARTNER</code>).' : esc(e.message)}</div>`; };
  try {
    if (tab === 'packages') {
      const d = await api(PARTNER_API + '/packages');
      $('#page').innerHTML = tabs + `<div class="note info" style="margin-bottom:16px">Chỉ gói đang <b>bật bán</b> mới hiện cho đối tác. Gói đã có đơn hàng thì không xoá được, hãy tắt bán. Ảnh gói dùng địa chỉ <code>https://…</code>.</div>
        <div class="card"><table class="tbl"><thead><tr><th>Gói</th><th>Giá trị</th><th>Nội dung gói</th><th>Đơn</th><th>Bán</th><th></th></tr></thead><tbody>
        ${d.items.map(p => `<tr><td><div class="name">${esc(p.name)}</div><div class="sub">${esc(p.code)} · thứ tự ${p.sort}</div></td><td><b>${VND(p.price_vnd)}</b></td>
          <td class="sub">${p.quantity} ${esc(PARTNER_UNITS[p.unit] || p.unit)} · ${p.duration_days} ngày<br>${(p.benefits || []).length} quyền lợi${p.image_url ? ' · có ảnh' : ''}</td><td>${p.order_count}</td>
          <td><span class="switch ${p.active ? 'on' : ''}" data-tg="${esc(p.code)}"></span></td><td style="text-align:right"><button class="btn sec sm" data-pk="${esc(p.code)}">${icon('edit', 16)} Sửa</button></td></tr>`).join('') || '<tr><td colspan="6" class="empty">Chưa có gói</td></tr>'}</tbody></table></div>`;
      $$('[data-tg]').forEach(sw => sw.onclick = async () => { const p = d.items.find(x => x.code === sw.dataset.tg); try { await api(PARTNER_API + '/packages/' + p.code, { method: 'PUT', body: { active: !p.active } }); PAGES.partner('packages'); } catch (e) { fail(e); } });
      const edit = (p = { code: '', name: '', description: '', unit: 'plays_per_day', quantity: 100, duration_days: 30, price_vnd: '', sort: (d.items.length + 1) * 10, active: false, image_url: '', benefits: [], order_count: 0 }) => {
        const isNew = !p.code;
        modal(`<div class="mh"><h3>${isNew ? 'Thêm gói quảng cáo' : 'Sửa gói: ' + esc(p.name)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
          <div class="row2"><div class="field"><label>Mã gói</label><input class="in" id="k_code" value="${esc(p.code)}" ${isNew ? 'placeholder="vd: premium"' : 'disabled'}><span class="hint">a-z, 0-9, gạch ngang. Không đổi được sau khi tạo.</span></div><div class="field"><label>Tên gói</label><input class="in" id="k_name" value="${esc(p.name)}"></div></div>
          <div class="field"><label>Nội dung / mô tả</label><textarea class="in" id="k_desc" rows="3">${esc(p.description)}</textarea></div>
          <div class="row3"><div class="field"><label>Đơn vị</label><select class="in" id="k_unit">${Object.entries(PARTNER_UNITS).map(([k, l]) => opt(k, l, p.unit)).join('')}</select></div><div class="field"><label>Số lượng</label><input class="in" type="number" min="1" id="k_qty" value="${p.quantity}"></div><div class="field"><label>Thời hạn (ngày)</label><input class="in" type="number" min="1" id="k_days" value="${p.duration_days}"></div></div>
          <div class="row2"><div class="field"><label>Giá trị / giá bán (đồng)</label><input class="in" type="number" min="0" id="k_price" value="${p.price_vnd ?? ''}"></div><div class="field"><label>Thứ tự hiển thị</label><input class="in" type="number" id="k_sort" value="${p.sort}"></div></div>
          <div class="field"><label>Ảnh minh hoạ (địa chỉ https://…)</label><input class="in" id="k_img" value="${esc(p.image_url)}" placeholder="https://…"></div>
          <div class="field"><label>Quyền lợi (mỗi dòng một quyền lợi, tối đa 12)</label><textarea class="in" id="k_ben" rows="5">${esc((p.benefits || []).join('\n'))}</textarea></div>
          <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="k_act" ${p.active ? 'checked' : ''}> Bật bán (cần có giá)</label></div>
          <div class="mf">${!isNew && !p.order_count ? '<button class="btn no" id="k_del" style="margin-right:auto">Xoá gói</button>' : ''}<button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="k_save">Lưu</button></div>`);
        $('#k_save').onclick = async () => {
          const body = { name: $('#k_name').value, description: $('#k_desc').value, unit: $('#k_unit').value, quantity: +$('#k_qty').value, duration_days: +$('#k_days').value, price_vnd: $('#k_price').value, sort: +$('#k_sort').value, image_url: $('#k_img').value.trim(), benefits: $('#k_ben').value.split('\n'), active: $('#k_act').checked };
          if (isNew) body.code = $('#k_code').value;
          try { await api(PARTNER_API + '/packages' + (isNew ? '' : '/' + p.code), { method: isNew ? 'POST' : 'PUT', body }); closeModal(); toast('Đã lưu gói', 'ok'); PAGES.partner('packages'); } catch (e) { fail(e); }
        };
        $('#k_del') && ($('#k_del').onclick = async () => { if (await confirmBox('Xoá gói', `Xoá gói <b>${esc(p.name)}</b>? Không hoàn tác được.`, { danger: true, okText: 'Xoá' }) === null) return; try { await api(PARTNER_API + '/packages/' + p.code, { method: 'DELETE' }); closeModal(); PAGES.partner('packages'); } catch (e) { fail(e); } });
      };
      $('#pkNew').onclick = () => edit(); $$('[data-pk]').forEach(b => b.onclick = () => edit(d.items.find(x => x.code === b.dataset.pk)));
    } else if (tab === 'orders') {
      const status = new URLSearchParams(location.hash.split('?')[1] || '').get('s') || '';
      const d = await api(PARTNER_API + '/orders' + (status ? '?status=' + encodeURIComponent(status) : ''));
      $('#page').innerHTML = tabs + `<div class="toolbar"><select class="in" id="oFilter" style="max-width:240px">${opt('', 'Tất cả trạng thái', status)}${Object.entries(ORDER_STATUS).map(([k, l]) => opt(k, l, status)).join('')}</select></div>
        <div class="card"><table class="tbl"><thead><tr><th>Mã đơn</th><th>Đối tác</th><th>Gói</th><th>Số tiền</th><th>Trạng thái</th><th>Hạn duyệt</th><th></th></tr></thead><tbody>
        ${d.items.map(o => `<tr><td><b>${esc(o.code || '')}</b><div class="sub">${isoTime(o.created_at)}</div></td><td><div class="name">${esc(o.company_name || '—')}</div><div class="sub">${esc(o.phone || '')} ${esc(o.email || '')}</div></td><td>${esc(o.package_name)}</td><td>${VND(o.amount_vnd)}</td>
          <td><span class="tag ${['paid', 'in_review', 'approved', 'live', 'completed'].includes(o.status) ? 'green' : (o.status === 'pending_payment' ? 'amber' : (['refunded', 'cancelled'].includes(o.status) ? 'red' : ''))}">${esc(ORDER_STATUS[o.status] || o.status)}</span>${o.refund_requests > 0 && ['paid', 'in_review'].includes(o.status) ? ' <span class="tag red">Yêu cầu hoàn tiền</span>' : ''}</td>
          <td class="sub">${o.review_due_at && o.status === 'in_review' ? isoTime(o.review_due_at) : '—'}</td>
          <td style="text-align:right;white-space:nowrap">${o.status === 'pending_payment' ? `<button class="btn pri sm" data-cf="${esc(o.id)}">Xác nhận đã nhận tiền</button>` : ''}${['paid', 'in_review'].includes(o.status) ? `<button class="btn no sm" data-rf="${esc(o.id)}">Hoàn tiền</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="7" class="empty">Chưa có đơn</td></tr>'}</tbody></table></div>`;
      $('#oFilter').onchange = (e) => { location.hash = '#/partner/orders' + (e.target.value ? '?s=' + e.target.value : ''); };
      $$('[data-cf]').forEach(b => b.onclick = () => { const o = d.items.find(x => x.id === b.dataset.cf);
        modal(`<div class="mh"><h3>Xác nhận đã nhận tiền</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
          <div class="note info" style="margin-bottom:12px">Đối chiếu sao kê ngân hàng: nội dung chuyển khoản phải là <b>${esc(o.code)}</b>, số tiền <b>${VND(o.amount_vnd)}</b>.</div>
          <div class="field"><label>Mã giao dịch ngân hàng</label><input class="in" id="c_ref" placeholder="VD: FT26337xxxxxxx"></div>
          <div class="field"><label>Số tiền đã nhận (đồng)</label><input class="in" type="number" id="c_amt" value="${o.amount_vnd}"></div></div>
          <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="c_ok">Xác nhận</button></div>`);
        $('#c_ok').onclick = async () => { try { const r = await api(PARTNER_API + '/orders/' + o.id + '/confirm-payment', { method: 'POST', body: { bank_ref: $('#c_ref').value, amount_vnd: +$('#c_amt').value } }); closeModal(); toast('Đã xác nhận. Hạn duyệt: ' + isoTime(r.review_due_at), 'ok'); PAGES.partner('orders'); } catch (e) { fail(e); } }; });
      $$('[data-rf]').forEach(b => b.onclick = async () => { const o = d.items.find(x => x.id === b.dataset.rf);
        const reason = await confirmBox('Hoàn tiền 100%', `Đơn <b>${esc(o.code)}</b> — hoàn <b>${VND(o.amount_vnd)}</b> cho <b>${esc(o.company_name || '')}</b>. Hệ thống chỉ ghi nhận; bạn phải chuyển khoản hoàn lại ngoài hệ thống.`, { input: 'Lý do (không bắt buộc)', okText: 'Ghi nhận hoàn tiền', danger: true });
        if (reason === null) return; try { await api(PARTNER_API + '/orders/' + o.id + '/refund', { method: 'POST', body: { reason } }); toast('Đã ghi nhận hoàn tiền', 'ok'); PAGES.partner('orders'); } catch (e) { fail(e); } });
    } else {
      const s = await api(PARTNER_API + '/settings');
      $('#page').innerHTML = tabs + `<div class="card" style="max-width:640px"><div class="card-h"><h3>Tài khoản nhận tiền</h3></div><div class="card-b">
        <p class="muted" style="margin-top:0;font-size:.85rem">Hiển thị cho đối tác khi họ gửi đơn. Nội dung chuyển khoản là mã đơn, hệ thống tự sinh.</p>
        <div class="field"><label>Ngân hàng</label><input class="in" id="b_bank" value="${esc(s.bank_name)}"></div>
        <div class="field"><label>Số tài khoản</label><input class="in" id="b_num" value="${esc(s.account_number)}"></div>
        <div class="field"><label>Chủ tài khoản (người hưởng lợi)</label><input class="in" id="b_holder" value="${esc(s.account_holder)}"></div>
        <button class="btn pri" id="b_save">Lưu</button></div></div>`;
      $('#b_save').onclick = async () => { try { await api(PARTNER_API + '/settings', { method: 'PUT', body: { bank_name: $('#b_bank').value, account_number: $('#b_num').value, account_holder: $('#b_holder').value } }); toast('Đã lưu', 'ok'); } catch (e) { fail(e); } };
    }
  } catch (e) { off(e); }
};

// ---- Kho dữ liệu trợ lý (lễ tân ảo Mai trên kiosk toà nhà)
const MAI_TABS = [['queue', 'Chưa có câu trả lời', 'inbox', 'review'], ['ai', 'Mai đã tự trả lời', 'chat', 'review'], ['warn', 'Cảnh báo', 'flag', 'warn'], ['docs', 'Tài liệu đào tạo', 'upload', 'review'], ['kb', 'Kiến thức của Mai', 'list', 'review'], ['cards', 'Thẻ foodtour', 'food', 'review'], ['perms', 'Phân quyền', 'shield', 's0']];
const MAI = { b: store.get('x24_mai_loc') || '_all', drafting: new Set() };
const maiLocs = (st) => [{ slug: '_all', name: 'Tất cả địa điểm' }, ...st.buildings];
const maiLocName = (st, slug) => (st.buildings.find(b => b.slug === slug) || {}).name || slug;
const maiConf = { high: '<span class="tag green">Tin cậy cao</span>', medium: '<span class="tag amber">Tin cậy vừa</span>', low: '<span class="tag red">Tin cậy thấp</span>' };
PAGES.mai = async (arg) => {
  const [tab0, qstr] = (arg || 'queue').split('?'); const qs = new URLSearchParams(qstr || '');
  const st = await api('/api/admin/mai/state');
  const allowed = MAI_TABS.filter(t => t[3] === 's0' ? can('users.manage') : st.perms.includes(t[3]));
  const tab = allowed.find(t => t[0] === tab0) ? tab0 : (allowed[0] || [])[0];
  if (!maiLocs(st).some(b => b.slug === MAI.b)) MAI.b = '_all';
  const bsel = `<label class="muted" style="font-size:.85rem;align-self:center">Lọc theo địa điểm</label><select class="in" id="maiB" style="max-width:240px">${maiLocs(st).map(b => opt(b.slug, b.name, MAI.b)).join('')}</select>`;
  setHead('Kho dữ liệu trợ lý', 'Một kho dữ liệu chung cho Mai · kiosk ưu tiên nội dung của địa điểm đặt màn, web/app dùng toàn bộ', bsel);
  $('#maiB').onchange = (e) => { MAI.b = e.target.value; store.set('x24_mai_loc', MAI.b); PAGES.mai(tab); };
  const cnt = st.counts || {};
  const tabs = `<div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap">${allowed.map(([k, l, ic]) => `<a class="btn ${k === tab ? 'pri' : 'sec'} sm" href="#/mai/${k}">${icon(ic, 16)} ${l}${k === 'queue' && cnt.unanswered ? ` (${cnt.unanswered})` : ''}${k === 'ai' && cnt.ai ? ` (${cnt.ai})` : ''}${k === 'warn' && cnt.warning ? ` (${cnt.warning})` : ''}${k === 'docs' && cnt.doc ? ` (${cnt.doc})` : ''}</a>`).join('')}</div>`;
  if (!allowed.length) { $('#page').innerHTML = '<div class="empty">Bạn chưa được phân quyền cho Kho dữ liệu trợ lý. Liên hệ admin S0.</div>'; return; }
  if (!st.enabled && tab !== 'perms') {
    $('#page').innerHTML = tabs + `<div class="note warn">Kho dữ liệu trợ lý chưa bật. Mai vẫn trả lời từ kiến thức gốc của toà nhà, nhưng chưa ghi nhận câu hỏi.
      Để bật: đặt biến <code>XANH24_MAI=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo 3 bảng sb_mai_*).</div>`; return;
  }
  const P = $('#page');
  // ---------- hàng chờ "Chưa có câu trả lời" (+ câu rút từ tài liệu khi lọc theo tài liệu)
  if (tab === 'queue' || tab === 'warn' || tab === 'ai') {
    const kind = tab === 'warn' ? 'warning' : tab === 'ai' ? 'ai' : (qs.get('doc') ? 'doc' : 'unanswered'), done = qs.get('status') === 'done';
    const p = new URLSearchParams({ kind, b: MAI.b }); if (done) p.set('status', 'done'); if (qs.get('doc')) p.set('doc', qs.get('doc'));
    const d = await api('/api/admin/mai/questions?' + p);
    const sub = `<div style="display:flex;gap:6px;margin-bottom:12px;align-items:center;flex-wrap:wrap"><a class="btn ${done ? 'sec' : 'pri'} sm" href="#/mai/${tab}${qs.get('doc') ? '?doc=' + qs.get('doc') : ''}">Đang chờ</a><a class="btn ${done ? 'pri' : 'sec'} sm" href="#/mai/${tab}?status=done${qs.get('doc') ? '&doc=' + qs.get('doc') : ''}">Đã xử lý</a>
      <span class="sp" style="flex:1"></span>${tab === 'queue' && !st.ai ? '<span class="tag amber">Chưa đặt ANTHROPIC_API_KEY: chưa tự tìm được trên internet</span>' : ''}${qs.get('doc') ? `<button class="btn pri sm" id="docAll">${icon('check', 16)} Duyệt tất cả từ tài liệu này</button>` : ''}</div>`;
    const intro = tab === 'warn'
      ? '<div class="note" style="margin-bottom:12px">Câu hỏi bất lịch sự hoặc không phù hợp. Mai đã trả lời: “Mai xin phép không trả lời câu hỏi này do không phù hợp dữ liệu!”</div>'
      : tab === 'ai' ? `<div class="note" style="margin-bottom:12px">Câu Mai đã tự phân tích ý và trả lời bằng AI từ dữ liệu toà nhà (khi kiosk có mạng). Ô bên dưới là câu Mai đã nói. Câu đúng: bấm Duyệt để Mai nhớ vĩnh viễn (trả lời ngay, cả khi mất mạng). Câu chưa đúng: sửa rồi duyệt.${st.chat ? '' : ' <b>Hiện AI chưa bật</b> (cần ANTHROPIC_API_KEY trên Vercel).'}</div>`
      : '<div class="note" style="margin-bottom:12px">Câu khách hỏi mà Mai chưa có dữ liệu (câu giống nhau được gộp). Hệ thống tự tìm trên internet từ nguồn công khai và soạn nháp; bạn sửa rồi bấm Duyệt, Mai sẽ tự trả lời các câu tương tự từ lần sau.</div>';
    const row = (x) => {
      const m = x.meta || {};
      const src = (m.sources || []).map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title || s.url)}</a>`).join(' · ');
      const head = `<div style="display:flex;gap:10px;align-items:flex-start"><div style="flex:1;min-width:0"><b style="font-size:1rem">“${esc(x.question)}”</b>
        <div class="sub">${x.hits > 1 ? `<b>${x.hits} lần hỏi</b> · ` : ''}${fmtTime(x.last_at || x.created_at)}${x.screen ? ' · màn ' + esc(x.screen) : ''}${x.lang === 'en' ? ' · tiếng Anh' : ''}${x.reason ? ' · ' + esc(x.reason) : ''}${x.updated_by ? ' · ' + esc(x.updated_by) : ''}</div></div>
        ${done ? `<span class="tag ${x.status === 'approved' || x.status === 'covered' ? 'green' : ''}">${{ approved: 'Đã duyệt', covered: 'Đã có câu trả lời', dismissed: tab === 'warn' ? 'Đã xem' : 'Bỏ qua' }[x.status] || esc(x.status)}</span>` : ''}</div>`;
      if (tab === 'warn') return `<div class="card card-b" style="margin-bottom:10px">${head}${done ? '' : `<div style="display:flex;gap:8px;margin-top:10px"><button class="btn sec sm" data-mact="seen" data-id="${x.id}">${icon('check', 14)} Đã xem</button>${st.perms.includes('review') ? `<button class="btn sec sm" data-mact="not_bad" data-id="${x.id}">Không vi phạm, chuyển sang chờ trả lời</button>` : ''}</div>`}</div>`;
      if (done) return `<div class="card card-b" style="margin-bottom:10px">${head}${x.draft ? `<div style="margin-top:8px">${esc(x.draft)}</div>` : ''}${x.status === 'dismissed' ? `<button class="btn sec sm" style="margin-top:8px" data-mact="reopen" data-id="${x.id}">Mở lại</button>` : ''}</div>`;
      const busy = MAI.drafting.has(x.id);
      return `<div class="card card-b" style="margin-bottom:10px" id="mq${x.id}">${head}
        <div class="field" style="margin:10px 0 6px"><label>Câu trả lời của Mai ${m.confidence ? maiConf[m.confidence] || '' : ''} ${busy ? '<span class="tag">Đang tìm trên internet…</span>' : ''}</label>
          <textarea class="in" rows="3" id="ma${x.id}" placeholder="${m.error ? esc('Lỗi khi soạn nháp: ' + m.error) : (m.note ? esc(m.note) : 'Nhập câu trả lời ngắn gọn (tối đa 3 câu)…')}">${esc(x.draft || '')}</textarea>
          ${src ? `<span class="hint">Nguồn: ${src}</span>` : ''}${m.note && x.draft ? `<span class="hint">${esc(m.note)}</span>` : ''}</div>
        <details><summary class="muted" style="cursor:pointer;font-size:.85rem">Cách hỏi khác & từ khoá (giúp Mai nhận ra câu tương tự)</summary>
          <div class="row2" style="margin-top:8px"><div class="field"><label>Cách hỏi khác (mỗi dòng một câu)</label><textarea class="in" rows="3" id="mv${x.id}">${esc((m.variants || []).join('\n'))}</textarea></div>
          <div class="field"><label>Từ khoá (mỗi dòng một từ)</label><textarea class="in" rows="3" id="mk${x.id}">${esc((m.keywords || []).join('\n'))}</textarea></div></div></details>
        <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;align-items:center"><button class="btn pri sm" data-mapp="${x.id}">${icon('check', 14)} Duyệt & nạp cho Mai</button>
          <select class="in" id="ml${x.id}" style="max-width:220px;padding:4px 6px" title="Địa điểm gắn kèm câu trả lời">${st.buildings.map(b => opt(b.slug, b.slug === '_chung' ? 'Gắn với: Chung (mọi nơi)' : 'Gắn với: ' + b.name, x.building)).join('')}</select>
          ${st.ai ? `<button class="btn sec sm" data-mdraft="${x.id}" ${busy ? 'disabled' : ''}>${icon('search', 14)} ${x.draft ? 'Tìm lại trên internet' : 'Tìm trên internet'}</button>` : ''}
          <button class="btn sec sm" data-mact="dismiss" data-id="${x.id}">Bỏ qua</button></div></div>`;
    };
    P.innerHTML = tabs + intro + sub + (d.items.length ? d.items.map(row).join('') : '<div class="empty">Không có câu nào</div>');
    $$('[data-mact]').forEach(b => b.onclick = async () => { try { await api(`/api/admin/mai/questions/${b.dataset.id}`, { method: 'POST', body: { action: b.dataset.mact } }); toast('Đã cập nhật', 'ok'); PAGES.mai(arg); } catch (e) { fail(e); } });
    $$('[data-mapp]').forEach(b => b.onclick = async () => {
      const id = b.dataset.mapp, lines = (sel) => $(sel).value.split('\n').map(x => x.trim()).filter(Boolean);
      try { await api(`/api/admin/mai/questions/${id}/approve`, { method: 'POST', body: { answer: $('#ma' + id).value, variants: lines('#mv' + id), keywords: lines('#mk' + id), loc: $('#ml' + id)?.value } }); toast('Đã duyệt. Mai sẽ trả lời câu này trên kiosk trong vòng 1 phút.', 'ok'); PAGES.mai(arg); } catch (e) { fail(e); }
    });
    const runDraft = async (id) => { MAI.drafting.add(id); try { await api(`/api/admin/mai/questions/${id}/draft`, { method: 'POST' }); } catch (e) { fail(e); } finally { MAI.drafting.delete(id); } };
    $$('[data-mdraft]').forEach(b => b.onclick = async () => { b.disabled = true; b.textContent = 'Đang tìm…'; await runDraft(+b.dataset.mdraft); PAGES.mai(arg); });
    $('#docAll') && ($('#docAll').onclick = async () => { try { const r = await api(`/api/admin/mai/docs/${qs.get('doc')}/approve_all`, { method: 'POST' }); toast(`Đã nạp ${r.approved} câu cho Mai`, 'ok'); location.hash = '#/mai/docs'; } catch (e) { fail(e); } });
    // tự tìm trên internet cho các câu chưa có nháp (tối đa 3 câu mỗi lần mở trang)
    if (tab === 'queue' && kind === 'unanswered' && !done && st.ai) {
      const todo = d.items.filter(x => !x.draft && !(x.meta || {}).at && !(x.meta || {}).error && !MAI.drafting.has(x.id)).slice(0, 3);
      if (todo.length) { for (const x of todo) await runDraft(x.id); if (location.hash.startsWith('#/mai/queue')) PAGES.mai(arg); }
    }
    return;
  }
  // ---------- tài liệu đào tạo
  if (tab === 'docs') {
    const d = await api('/api/admin/mai/docs?b=' + encodeURIComponent(MAI.b));
    P.innerHTML = tabs + `<div class="card"><div class="card-h"><h3>Tải tài liệu đào tạo</h3></div><div class="card-b">
      <p class="muted" style="margin-top:0">PDF, DOCX, TXT hoặc MD, tối đa 4 MB. Hệ thống đọc tài liệu, rút ra các cặp hỏi–đáp ngắn gọn cho Mai. Mặc định các cặp này chờ duyệt; chọn “Nạp ngay” nếu tài liệu đã được kiểm duyệt.</p>
      <div class="field" style="max-width:420px"><label>Địa điểm gắn kèm</label><select class="in" id="docLoc">${st.buildings.map(b => opt(b.slug, b.slug === '_chung' ? 'Chung, không gắn địa điểm (VD ẩm thực, du lịch Hà Nội)' : b.name + ' (thông tin riêng của toà nhà)', MAI.b === '_all' ? '_chung' : MAI.b)).join('')}</select>
        <span class="hint">Tất cả nằm trong một kho. Kiosk ở toà nhà nào thì ưu tiên nội dung của toà nhà đó cộng nội dung chung; Mai trên web/app dùng toàn bộ kho.</span></div>
      <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><button class="btn pri" id="docUp">${icon('upload', 16)} Chọn tài liệu</button>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="docAuto"> Nạp ngay cho Mai, không cần duyệt</label><span id="docSt" class="muted"></span></div></div></div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Tài liệu đã tải</h3></div>${d.items.length ? `<table class="tbl mai-docs"><thead><tr><th>Tài liệu</th><th>Số câu</th><th>Trạng thái</th></tr></thead><tbody>
      ${d.items.map(x => `<tr><td><div class="name" style="word-break:break-word">${esc(x.name)}</div><div class="sub">${Math.round(x.size / 1024)} KB · ${esc(x.created_by)} · ${fmtTime(x.created_at)} · <span class="tag">${esc(x.building === '_chung' ? 'Chung' : maiLocName(st, x.building))}</span></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;align-items:center">${x.items ? `<a class="btn sec sm" href="#/mai/queue?doc=${x.id}${x.status === 'approved' ? '&status=done' : ''}">Xem các câu</a> ` : ''}${x.status !== 'error' ? `<select class="in" data-dscope="${x.id}" style="width:auto;max-width:220px;display:inline-block;padding:4px 6px" title="Chuyển tài liệu và các câu rút từ nó sang phạm vi khác">${opt('', 'Đổi địa điểm…', '')}${st.buildings.filter(b => b.slug !== x.building).map(b => opt(b.slug, b.slug === '_chung' ? 'Chung (mọi nơi)' : b.name, '')).join('')}</select> ` : ''}<button class="btn no sm" data-ddel="${x.id}" data-dn="${esc(x.name)}" data-dok="${x.status === 'error' ? '' : '1'}" title="Xoá">${icon('trash', 14)} Xoá</button></div></td><td>${x.items}</td>
        <td>${x.status === 'error' ? `<span class="tag red" title="${esc(x.error)}">Lỗi</span><div class="sub">${esc(x.error)}</div>` : x.status === 'approved' ? '<span class="tag green">Đã nạp cho Mai</span>' : '<span class="tag amber">Chờ duyệt</span>'}</td></tr>`).join('')}</tbody></table>${d.hidden ? `<div class="sub" style="padding:8px 14px">Đã ẩn ${d.hidden} lần tải lỗi của tài liệu đã nạp thành công sau đó.</div>` : ''}` : '<div class="empty">Chưa có tài liệu</div>'}</div>`;
    $$('[data-dscope]').forEach(sel => sel.onchange = async () => { const to = sel.value; if (!to) return; const nm = (st.buildings.find(b => b.slug === to) || {}).name || to;
      if (await confirmBox('Đổi địa điểm gắn kèm', `Gắn tài liệu này và các câu hỏi–đáp rút từ nó với <b>${esc(nm)}</b>?`, { okText: 'Đổi' }) === null) { sel.value = ''; return; }
      try { const r = await api(`/api/admin/mai/docs/${sel.dataset.dscope}/scope`, { method: 'POST', body: { b: to } }); toast(`Đã gắn ${r.answers} câu với ${nm}`, 'ok'); PAGES.mai('docs'); } catch (e) { fail(e); sel.value = ''; } });
    $$('[data-ddel]').forEach(b => b.onclick = async () => { const hasAns = b.dataset.dok === '1';
      const v = await confirmBox('Xoá tài liệu', hasAns ? `Xoá «${esc(b.dataset.dn)}» và <b>các câu hỏi–đáp rút từ tài liệu này</b> (Mai thôi dùng)?` : `Xoá dòng tải lỗi «${esc(b.dataset.dn)}»?`, { okText: 'Xoá', danger: true });
      if (v === null) return; try { const r = await api(`/api/admin/mai/docs/${b.dataset.ddel}${hasAns ? '?answers=1' : ''}`, { method: 'DELETE' }); toast(hasAns ? `Đã xoá tài liệu và ${r.answers_deleted} câu trả lời` : 'Đã xoá', 'ok'); PAGES.mai('docs'); } catch (e) { fail(e); } });
    $('#docUp').onclick = async () => {
      const [f] = await pickFiles('.pdf,.docx,.txt,.md', false); if (!f) return;
      const fd = new FormData(); fd.append('file', f); fd.append('b', $('#docLoc').value); fd.append('auto', $('#docAuto').checked ? '1' : '0');
      $('#docSt').textContent = 'Đang đọc tài liệu, có thể mất 1–2 phút…'; $('#docUp').disabled = true;
      try { const r = await api('/api/admin/mai/docs', { method: 'POST', body: fd }); toast(r.auto ? `Đã nạp ${r.items} câu cho Mai` : `Đã rút ${r.items} câu, chờ duyệt`, 'ok'); location.hash = r.auto ? '#/mai/docs' : `#/mai/queue?doc=${r.id}`; PAGES.mai(r.auto ? 'docs' : `queue?doc=${r.id}`); }
      catch (e) { fail(e); $('#docSt').textContent = ''; $('#docUp').disabled = false; }
    };
    return;
  }
  // ---------- kiến thức của Mai: thử hỏi, câu đã duyệt, kiến thức gốc
  // ---------- thẻ foodtour: infographic có ảnh, khách chọn trước rồi Mai mới lên lịch chi tiết
  if (tab === 'cards') {
    const d = await api('/api/admin/mai/cards');
    const C = d.items;
    const save = async (msg = 'Đã lưu') => { const r = await api('/api/admin/mai/cards', { method: 'PUT', body: { items: C } }); toast(msg, 'ok'); return r; };
    const cr = (c) => c.credit && c.credit.author ? `Ảnh: ${c.credit.page ? `<a href="${esc(c.credit.page)}" target="_blank" rel="noopener">${esc(c.credit.author)}</a>` : esc(c.credit.author)} · ${esc(c.credit.license || '')}` : '<span style="color:#b42318">Chưa có ảnh</span>';
    const noImg = C.filter(c => c.active && !c.image).length;
    P.innerHTML = tabs + `<div class="note">Khi khách hỏi chung kiểu “tư vấn foodtour Hà Nội”, “nên ăn gì ở Hà Nội”, Mai trên web và kiosk hiện các thẻ dưới đây (không tốn phí AI). Khách bấm “Chọn hành trình này”, Mai mới lên lịch chi tiết theo thẻ đó.
      Ảnh chỉ lấy từ ảnh bạn tự tải lên, hoặc ảnh có giấy phép tự do cho dùng thương mại (CC0, CC BY, CC BY-SA) từ Wikimedia Commons và Openverse. Ảnh được lưu vào kho của Xanh24 và luôn ghi tên tác giả, giấy phép. Nút “Tự tìm ảnh” cho AI xem từng ảnh và chỉ gắn ảnh đúng món, đúng cảnh của thẻ; không thấy ảnh đạt thì để trống để bạn tự chọn. Từ khoá tìm ảnh nên là tên món bằng tiếng Anh hoặc không dấu (VD: pho bo, bun cha, egg coffee).</div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Thẻ foodtour (${C.length})${d.default ? ' · bộ mẫu, chưa lưu' : ''}</h3><span class="sp"></span>
        ${noImg ? `<button class="btn sec sm" id="cAuto">${icon('download', 16)} Tự tìm ảnh có giấy phép (${noImg} thẻ)</button>` : ''}<button class="btn pri sm" id="cNew">${icon('plus', 16)} Thêm thẻ</button></div>
      <div class="card-b" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px">${C.map((c, i) => `<div style="border:1px solid #DCE2EA;border-radius:14px;overflow:hidden;display:flex;flex-direction:column;${c.active ? '' : 'opacity:.55'}">
        <div style="aspect-ratio:16/10;background:linear-gradient(135deg,#FFE3D6,#DDF6F3);display:flex;align-items:center;justify-content:center;font-size:2.6rem;position:relative">${c.image ? `<img src="${esc(c.image)}" alt="" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">` : esc(c.emoji || '🍽️')}</div>
        <div style="padding:10px 12px;display:flex;flex-direction:column;gap:6px;flex:1"><b>${esc(c.emoji || '')} ${esc(c.title)}</b><div class="sub" style="font-size:.78rem">${cr(c)}</div>
          <div class="sub">${[c.time, c.area, c.price].filter(Boolean).map(esc).join(' · ')} · ${c.stops.length} điểm dừng${c.active ? '' : ' · <b>đang tắt</b>'}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:auto"><button class="btn sec sm" data-ced="${i}">${icon('edit', 14)} Sửa</button><button class="btn sec sm" data-cimg="${i}">${icon('search', 14)} Ảnh</button>
          <button class="btn sec sm" data-cup="${i}">${icon('upload', 14)} Tải ảnh</button>${c.image ? `<button class="btn sec sm" data-crm="${i}" title="Gỡ ảnh khỏi thẻ">${icon('close', 14)} Gỡ ảnh</button>` : ''}<button class="btn no sm" data-cdel="${i}" title="Xoá">${icon('trash', 14)}</button></div></div></div>`).join('')}</div></div>`;
    const reload = () => PAGES.mai('cards');
    const edit = (i) => {
      const c = i == null ? { id: '', topic: 'food', emoji: '🍽️', title: '', title_en: '', tagline: '', time: '', area: '', price: '', stops: [], img_query: '', active: true } : C[i];
      modal(`<div class="mh"><h3>${i == null ? 'Thêm thẻ foodtour' : 'Sửa thẻ'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        <div class="row2"><div class="field"><label>Tiêu đề</label><input class="in" id="kT" value="${esc(c.title)}" maxlength="80"></div><div class="field"><label>Biểu tượng</label><input class="in" id="kE" value="${esc(c.emoji || '')}" maxlength="8"></div></div>
        <div class="field"><label>Một câu giới thiệu</label><textarea class="in" rows="2" id="kG" maxlength="220">${esc(c.tagline || '')}</textarea></div>
        <div class="row3"><div class="field"><label>Giờ đi</label><input class="in" id="kH" value="${esc(c.time || '')}" placeholder="6:30–10:00"></div><div class="field"><label>Khu vực</label><input class="in" id="kA" value="${esc(c.area || '')}"></div><div class="field"><label>Chi phí</label><input class="in" id="kP" value="${esc(c.price || '')}" placeholder="~150.000đ/người"></div></div>
        <div class="field"><label>Điểm dừng (mỗi dòng: Tên quán | ghi chú)</label><textarea class="in" rows="4" id="kS">${esc(c.stops.map(s => s.name + (s.note ? ' | ' + s.note : '')).join('\n'))}</textarea><span class="hint">Mai chỉ dùng các điểm này để lên lịch chi tiết, không tự bịa quán mới.</span></div>
        <div class="row2"><div class="field"><label>Tiêu đề tiếng Anh (không bắt buộc)</label><input class="in" id="kN" value="${esc(c.title_en || '')}"></div><div class="field"><label>Từ khoá tìm ảnh</label><input class="in" id="kQ" value="${esc(c.img_query || '')}" placeholder="VD: pho bo, bun cha, egg coffee"></div></div>
        <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="kOn" ${c.active ? 'checked' : ''}> Đang hiện cho khách</label></div>
        <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="kSave">Lưu</button></div>`);
      $('#kSave').onclick = async () => {
        const n = { ...c, title: $('#kT').value.trim(), emoji: $('#kE').value.trim(), tagline: $('#kG').value.trim(), time: $('#kH').value.trim(), area: $('#kA').value.trim(), price: $('#kP').value.trim(),
          title_en: $('#kN').value.trim(), img_query: $('#kQ').value.trim(), active: $('#kOn').checked,
          stops: $('#kS').value.split('\n').map(l => l.split('|')).filter(p => p[0].trim()).map(p => ({ name: p[0].trim(), note: (p.slice(1).join('|') || '').trim() })) };
        if (!n.title) return toast('Thẻ cần tiêu đề', 'err');
        if (i == null) C.push(n); else C[i] = n;
        try { await save(); closeModal(); reload(); } catch (e) { fail(e); }
      };
    };
    const pickImg = (i) => {
      const c = C[i];
      modal(`<div class="mh"><h3>Ảnh có giấy phép cho “${esc(c.title)}”</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        <form id="iF" style="display:flex;gap:8px"><input class="in" id="iQ" value="${esc(c.img_query || c.title)}"><button class="btn pri">${icon('search', 16)} Tìm</button></form>
        <p class="sub" style="margin:8px 0">Nguồn: Wikimedia Commons và Openverse. Chỉ hiện ảnh CC0, phạm vi công cộng, CC BY, CC BY-SA. Ảnh AI thấy đúng chủ đề có nhãn “Hợp chủ đề” và đứng đầu. Bấm một ảnh để lưu vào kho Xanh24. Nên tìm bằng tên món tiếng Anh hoặc không dấu.</p>
        <div id="iR" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px"></div></div>`, { wide: true });
      const run = async () => {
        $('#iR').innerHTML = '<div class="empty" style="grid-column:1/-1">Đang tìm…</div>';
        try {
          const r = await api('/api/admin/mai/cards/images?card=' + encodeURIComponent(c.id) + '&q=' + encodeURIComponent($('#iQ').value));
          $('#iR').innerHTML = r.items.map((x, k) => `<button data-ik="${k}" style="text-align:left;border:1px solid #DCE2EA;border-radius:10px;overflow:hidden;background:#fff;padding:0"><img src="${esc(x.thumb)}" alt="" loading="lazy" style="width:100%;aspect-ratio:4/3;object-fit:cover;display:block;${x.fit === false && r.ai ? 'opacity:.45' : ''}"><div class="sub" style="padding:6px 8px;font-size:.72rem">${x.fit ? '<span class="tag green">Hợp chủ đề</span> ' : ''}${esc(x.author)} · ${esc(x.license)}${x.source ? ' · ' + esc(x.source) : ''}</div></button>`).join('') || '<div class="empty" style="grid-column:1/-1">Không có ảnh có giấy phép phù hợp. Thử từ khoá khác, hoặc tự tải ảnh lên.</div>';
          $$('[data-ik]').forEach(b => b.onclick = async () => { const x = r.items[+b.dataset.ik]; b.disabled = true; b.style.opacity = .5;
            try { await api(`/api/admin/mai/cards/${encodeURIComponent(c.id)}/image`, { method: 'POST', body: x }); closeModal(); toast('Đã lưu ảnh vào kho', 'ok'); reload(); } catch (e) { fail(e); b.disabled = false; b.style.opacity = 1; } });
        } catch (e) { $('#iR').innerHTML = `<div class="empty" style="grid-column:1/-1">${esc(e.message)}</div>`; }
      };
      $('#iF').onsubmit = (e) => { e.preventDefault(); run(); }; run();
    };
    const needSaved = async () => { if (d.default) { await save('Đã lưu bộ thẻ mẫu'); d.default = false; } };
    $('#cNew').onclick = () => edit(null);
    if ($('#cAuto')) $('#cAuto').onclick = async (e) => { const b = e.currentTarget; b.disabled = true; b.textContent = 'Đang tìm và lưu ảnh…';
      try { await needSaved(); const r = await api('/api/admin/mai/cards/autoimg', { method: 'POST' }); toast(`Đã gắn ảnh cho ${r.done} thẻ` + (r.errors.length ? `, ${r.errors.length} thẻ chưa có: ${r.errors.join('; ')}` : ''), r.errors.length ? 'err' : 'ok'); reload(); } catch (er) { fail(er); reload(); } };
    $$('[data-ced]').forEach(b => b.onclick = () => edit(+b.dataset.ced));
    $$('[data-cimg]').forEach(b => b.onclick = async () => { try { await needSaved(); pickImg(+b.dataset.cimg); } catch (e) { fail(e); } });
    $$('[data-cup]').forEach(b => b.onclick = async () => { const [f] = await pickFiles('image/*', false); if (!f) return; const c = C[+b.dataset.cup];
      try { await needSaved(); const fd = new FormData(); fd.append('file', f); await api(`/api/admin/mai/cards/${encodeURIComponent(c.id)}/image`, { method: 'POST', body: fd }); toast('Đã tải ảnh lên', 'ok'); reload(); } catch (e) { fail(e); } });
    $$('[data-crm]').forEach(b => b.onclick = async () => { const c = C[+b.dataset.crm];
      try { await api(`/api/admin/mai/cards/${encodeURIComponent(c.id)}/image`, { method: 'DELETE' }); toast('Đã gỡ ảnh', 'ok'); reload(); } catch (e) { fail(e); } });
    $$('[data-cdel]').forEach(b => b.onclick = async () => { const i = +b.dataset.cdel; if (await confirmBox('Xoá thẻ', `Xoá thẻ “${esc(C[i].title)}”?`, { okText: 'Xoá', danger: true }) === null) return; C.splice(i, 1); try { await save('Đã xoá'); reload(); } catch (e) { fail(e); } });
    return;
  }
  if (tab === 'kb') {
    const d = await api('/api/admin/mai/answers?b=' + encodeURIComponent(MAI.b));
    P.innerHTML = tabs + `<div class="card"><div class="card-h"><h3>Thử hỏi Mai</h3></div><div class="card-b"><form id="tF" style="display:flex;gap:8px"><input class="in" id="tQ" placeholder="VD: Gửi xe ở đâu?"><button class="btn pri">${icon('send', 16)} Hỏi</button></form><div id="tA" style="margin-top:10px"></div></div></div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Câu trả lời đã duyệt (${d.learned.length})</h3><span class="sp"></span><button class="btn pri sm" id="aNew">${icon('plus', 16)} Thêm câu hỏi–trả lời</button></div>
      ${d.learned.length ? `<table class="tbl"><thead><tr><th>Câu hỏi</th><th>Câu trả lời</th><th>Trạng thái</th><th></th></tr></thead><tbody>${d.learned.map(x => `<tr><td class="name" style="max-width:280px">${esc(x.questions[0] || '')}<div class="sub"><span class="tag">${esc(x.building === '_chung' ? 'Chung' : x.loc || x.building)}</span> ${x.questions.length > 1 ? `+${x.questions.length - 1} cách hỏi · ` : ''}${esc(x.source || '')}</div></td><td style="max-width:420px">${esc(x.answer)}</td>
        <td>${x.active ? '<span class="tag green">Đang dùng</span>' : '<span class="tag">Tắt</span>'}</td><td style="text-align:right;white-space:nowrap"><button class="btn sec sm" data-aed="${x.id}">${icon('edit', 14)} Sửa</button> <button class="btn no sm" data-adel="${x.id}">${icon('trash', 14)}</button></td></tr>`).join('')}</tbody></table>` : '<div class="empty">Chưa có câu nào được duyệt</div>'}</div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Kiến thức gốc của toà nhà (${d.base.length})</h3></div><div class="card-b"><p class="muted" style="margin-top:0;font-size:.85rem">${esc(d.source)}. Muốn sửa một câu, thêm câu hỏi–trả lời mới cùng ý: câu đã duyệt được ưu tiên.</p>
      <table class="tbl"><thead><tr><th>Nhóm</th><th>Câu hỏi mẫu</th><th>Câu trả lời</th></tr></thead><tbody>${d.base.map(x => `<tr><td class="sub">${esc(x.t || '')}</td><td style="max-width:260px">${esc(x.q[0])}${d.suggested.some(s => s.id === x.id) ? ' <span class="tag green">Gợi ý</span>' : ''}</td><td style="max-width:460px">${esc(x.a)}</td></tr>`).join('')}</tbody></table></div></div>`;
    $('#tF').onsubmit = async (e) => { e.preventDefault(); try { const r = await api('/api/admin/mai/test', { method: 'POST', body: { b: MAI.b, q: $('#tQ').value } }); $('#tA').innerHTML = `<span class="tag ${r.kind === 'answer' || r.kind === 'general' ? 'green' : r.kind === 'refused' ? 'red' : 'amber'}">${{ answer: 'Có câu trả lời', general: 'Xã giao / phổ thông', refused: 'Từ chối', unknown: 'Chưa có dữ liệu' }[r.kind]}</span> ${esc(r.text)}${(r.units || []).length ? `<div class="sub" style="margin-top:4px">Nút chỉ đường: ${r.units.map(esc).join(' · ')}</div>` : ''}<div class="sub" style="margin-top:4px">${r.ai ? `AI phân tích ý${r.intent ? ': “' + esc(r.intent) + '”' : ''}. Sự kiện được kiosk tra riêng.` : (r.ai_error ? 'AI lỗi (' + esc(r.ai_error) + '), đang dùng kho có sẵn. ' : 'AI chưa bật, đang dùng kho có sẵn. ') + 'Danh bạ theo tầng và sự kiện được kiosk tra riêng.'}</div>`; } catch (er) { fail(er); } };
    const edit = (x = { questions: [], keywords: [], answer: '', answer_en: '', active: 1 }) => {
      modal(`<div class="mh"><h3>${x.id ? 'Sửa câu trả lời' : 'Thêm câu hỏi–trả lời'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        <div class="field"><label>Câu hỏi (mỗi dòng một cách hỏi)</label><textarea class="in" rows="4" id="eQ">${esc(x.questions.join('\n'))}</textarea></div>
        <div class="field"><label>Câu trả lời của Mai</label><textarea class="in" rows="3" id="eA">${esc(x.answer)}</textarea></div>
        <div class="field"><label>Bản tiếng Anh (không bắt buộc)</label><textarea class="in" rows="2" id="eE">${esc(x.answer_en || '')}</textarea></div>
        <div class="field"><label>Từ khoá (mỗi dòng một từ)</label><textarea class="in" rows="2" id="eK">${esc(x.keywords.join('\n'))}</textarea></div>
        ${x.id ? `<label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="eOn" ${x.active ? 'checked' : ''}> Mai đang dùng câu này</label>` : ''}</div>
        <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="eSave">Lưu</button></div>`);
      $('#eSave').onclick = async () => {
        const L = (id) => $(id).value.split('\n').map(v => v.trim()).filter(Boolean);
        const body = { b: MAI.b, questions: L('#eQ'), keywords: L('#eK'), answer: $('#eA').value, answer_en: $('#eE').value };
        if (x.id) body.active = $('#eOn').checked;
        try { await api('/api/admin/mai/answers' + (x.id ? '/' + x.id : ''), { method: x.id ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu', 'ok'); PAGES.mai('kb'); } catch (e) { fail(e); }
      };
    };
    $('#aNew').onclick = () => edit();
    $$('[data-aed]').forEach(b => b.onclick = () => edit(d.learned.find(x => x.id === +b.dataset.aed)));
    $$('[data-adel]').forEach(b => b.onclick = async () => { if (await confirmBox('Xoá câu trả lời', 'Mai sẽ không dùng câu này nữa. Xoá?', { okText: 'Xoá', danger: true }) === null) return; try { await api('/api/admin/mai/answers/' + b.dataset.adel, { method: 'DELETE' }); PAGES.mai('kb'); } catch (e) { fail(e); } });
    return;
  }
  // ---------- phân quyền (S0)
  const d = await api('/api/admin/mai/perms');
  P.innerHTML = tabs + `<div class="card"><div class="card-h"><h3>Ai được làm việc với Kho dữ liệu trợ lý</h3><span class="sp"></span><button class="btn pri sm" id="pSave">${icon('check', 16)} Lưu</button></div>
    <div class="card-b"><p class="muted" style="margin-top:0">Admin S0 luôn có đủ quyền. “Duyệt câu trả lời”: xem câu chưa trả lời, sửa, duyệt, tải tài liệu đào tạo. “Xem Cảnh báo”: xem các câu hỏi không phù hợp.</p>
    <table class="tbl"><thead><tr><th>Người dùng</th><th>Vai trò</th><th>Duyệt câu trả lời</th><th>Xem Cảnh báo</th></tr></thead><tbody>
    ${d.users.map(u => `<tr><td class="name">${esc(u.full_name || u.username)}<div class="sub">${esc(u.username)}${u.active ? '' : ' · đã khoá'}</div></td><td><span class="rolepill ${u.role}">${u.role}</span></td>
      ${['review', 'warn'].map(p => `<td><input type="checkbox" data-pu="${esc(u.username)}" data-pp="${p}" ${u.perms.includes(p) ? 'checked' : ''} ${u.role === 'S0' ? 'disabled' : ''}></td>`).join('')}</tr>`).join('')}</tbody></table></div></div>`;
  $('#pSave').onclick = async () => {
    const perms = {}; $$('[data-pu]').forEach(c => { if (c.checked && !c.disabled) (perms[c.dataset.pu] ||= []).push(c.dataset.pp); });
    try { await api('/api/admin/mai/perms', { method: 'PUT', body: { perms } }); toast('Đã lưu phân quyền', 'ok'); } catch (e) { fail(e); }
  };
};

// ---- Sự kiện (xanh24.com/events): sự kiện chung + sự kiện toà nhà do BQL nhập, check-in khách
const vnInput = (ts) => ts ? new Date((ts + 7 * 3600) * 1000).toISOString().slice(0, 16) : '';
PAGES.events = async (arg) => {
  const st = await api('/api/admin/x24-events/state');
  const tab = arg === 'perms' && can('users.manage') ? 'perms' : arg === 'auto' && st.general ? 'auto' : 'list';
  setHead('Sự kiện', 'xanh24.com/events · hiện trên mọi kiosk; sự kiện toà nhà có QR check-in ở màn chờ', `<a class="btn sec sm" href="/events/" target="_blank">${icon('link', 16)} Xem trang sự kiện</a>`);
  const tabs = can('users.manage') || st.general ? `<div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap"><a class="btn ${tab === 'list' ? 'pri' : 'sec'} sm" href="#/events">${icon('calendar', 16)} Danh sách</a>${st.general ? `<a class="btn ${tab === 'auto' ? 'pri' : 'sec'} sm" href="#/events/auto">${icon('refresh', 16)} Thu thập tự động</a>` : ''}${can('users.manage') ? `<a class="btn ${tab === 'perms' ? 'pri' : 'sec'} sm" href="#/events/perms">${icon('shield', 16)} Phân quyền BQL</a>` : ''}</div>` : '';
  const P = $('#page');
  if (!st.enabled && tab !== 'perms') {
    P.innerHTML = tabs + `<div class="note warn">Sự kiện chưa bật trên máy chủ. Để bật: đặt biến <code>XANH24_EVENTS=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo 2 bảng x24_events, x24_event_checkins).</div>`; return;
  }
  const bname = (slug) => slug ? ((st.buildings.find(b => b.slug === slug) || {}).name || slug) : 'Sự kiện chung (mọi kiosk)';
  if (tab === 'perms') {
    const d = await api('/api/admin/x24-events/perms');
    const cols = [['*', 'Sự kiện chung']].concat(d.buildings.map(b => [b.slug, b.name]));
    P.innerHTML = tabs + `<div class="card"><div class="card-h"><h3>Ai được đăng sự kiện</h3><span class="sp"></span><button class="btn pri sm" id="pSave">${icon('check', 16)} Lưu</button></div><div class="card-b">
      <p class="muted" style="margin-top:0">Admin S0 luôn có đủ quyền. Tích toà nhà cho tài khoản Ban quản lý để họ tự nhập sự kiện của toà nhà và xem danh sách check-in.</p>
      <table class="tbl"><thead><tr><th>Người dùng</th><th>Vai trò</th>${cols.map(c => `<th>${esc(c[1])}</th>`).join('')}</tr></thead><tbody>
      ${d.users.map(u => `<tr><td class="name">${esc(u.full_name || u.username)}<div class="sub">${esc(u.username)}</div></td><td><span class="rolepill ${u.role}">${u.role}</span></td>
        ${cols.map(c => `<td><input type="checkbox" data-pu="${esc(u.username)}" data-pp="${esc(c[0])}" ${(d.perms[u.username] || []).includes(c[0]) ? 'checked' : ''}></td>`).join('')}</tr>`).join('') || '<tr><td colspan="9" class="empty">Chưa có người dùng nào khác S0</td></tr>'}</tbody></table></div></div>`;
    $('#pSave').onclick = async () => {
      const perms = {}; $$('[data-pu]').forEach(c => { if (c.checked) (perms[c.dataset.pu] ||= []).push(c.dataset.pp); });
      try { await api('/api/admin/x24-events/perms', { method: 'PUT', body: { perms } }); toast('Đã lưu phân quyền', 'ok'); } catch (e) { fail(e); }
    };
    return;
  }
  if (tab === 'auto') return eventsAuto(P, tabs);
  const d = await api('/api/admin/x24-events');
  const nowS = Date.now() / 1000;
  P.innerHTML = tabs + `<div class="card"><div class="card-h"><h3>Sự kiện (${d.items.length})</h3><span class="sp"></span><button class="btn pri sm" id="evNew">${icon('plus', 16)} Thêm sự kiện</button></div>
    ${d.items.length ? `<table class="tbl"><thead><tr><th>Sự kiện</th><th>Thời gian</th><th>Hiện ở</th><th>Check-in</th><th></th></tr></thead><tbody>
    ${d.items.map(e => `<tr><td class="name">${esc(e.title)}${e.status === 'hidden' ? ' <span class="tag">Đang ẩn</span>' : ''}${e.status === 'review' ? ' <span class="tag">Chờ duyệt</span>' : ''}${e.created_by === 'auto' ? ' <span class="tag">Tự động</span>' : ''}${(e.ends_at || e.starts_at + 7200) < nowS ? ' <span class="tag">Đã qua</span>' : ''}<div class="sub">${esc(e.place || '')}</div></td>
      <td>${fmtTime(e.starts_at)}</td><td>${esc(bname(e.building))}</td>
      <td>${e.checkin ? `<a href="#" data-eci="${e.id}">${e.n_checkin} người</a>` : '<span class="muted">Không</span>'}</td>
      <td style="white-space:nowrap"><button class="btn sec sm" data-eed="${e.id}">Sửa</button> <button class="btn sec sm" data-edel="${e.id}">Xoá</button></td></tr>`).join('')}</tbody></table>`
    : '<div class="empty">Chưa có sự kiện. Bấm “Thêm sự kiện”.</div>'}</div>`;
  const edit = (x = { building: st.general ? '' : (st.buildings[0] || {}).slug || '', checkin: false, status: 'published' }) => {
    const bopts = (st.general ? [['', 'Sự kiện chung (mọi kiosk)']] : []).concat(st.buildings.map(b => [b.slug, 'Toà nhà: ' + b.name]));
    modal(`<div class="mh"><h3>${x.id ? 'Sửa sự kiện' : 'Thêm sự kiện'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="field"><label>Tên sự kiện</label><input class="in" id="eT" value="${esc(x.title || '')}"></div>
      <div class="row2"><div class="field"><label>Bắt đầu (giờ Việt Nam)</label><input class="in" type="datetime-local" id="eS" value="${vnInput(x.starts_at)}"></div>
        <div class="field"><label>Kết thúc</label><input class="in" type="datetime-local" id="eE" value="${vnInput(x.ends_at)}"></div></div>
      <div class="field"><label>Hiện ở</label><select class="in" id="eB">${bopts.map(([v, l]) => opt(v, l, x.building || '')).join('')}</select></div>
      <div class="row2"><div class="field"><label>Địa điểm (VD: Hội trường tầng 3)</label><input class="in" id="eP" value="${esc(x.place || '')}"></div>
        <div class="field"><label>Đơn vị tổ chức</label><input class="in" id="eO" value="${esc(x.organizer || '')}"></div></div>
      <div class="field"><label>Địa chỉ (sự kiện ngoài toà nhà)</label><input class="in" id="eA" value="${esc(x.address || '')}"></div>
      <div class="field"><label>Tóm tắt (hiện trên kiosk)</label><textarea class="in" rows="2" id="eSu">${esc(x.summary || '')}</textarea></div>
      <div class="field"><label>Nội dung chi tiết (trang xanh24.com/events)</label><textarea class="in" rows="4" id="eBo">${esc(x.body || '')}</textarea></div>
      <div class="field"><label>Ảnh</label><div style="display:flex;gap:8px"><input class="in" id="eI" placeholder="https://…" value="${esc(x.image_url || '')}"><button class="btn sec sm" id="eUp" type="button">${icon('upload', 16)} Tải ảnh</button></div></div>
      <div class="field"><label>Trang sự kiện bên ngoài (không bắt buộc)</label><input class="in" id="eU" placeholder="https://…" value="${esc(x.url || '')}"></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="eC" ${x.checkin ? 'checked' : ''}> Cho khách check-in (QR ở màn chờ + nút Check-in trên kiosk)</label>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin-top:6px"><input type="checkbox" id="eH" ${x.status === 'hidden' ? 'checked' : ''}> Tạm ẩn</label></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="eSave">Lưu</button></div>`);
    $('#eUp').onclick = async () => { const [f] = await pickFiles('image/*', false); if (!f) return; try { const r = await upload(f, 'image'); $('#eI').value = r.url; toast('Đã tải ảnh', 'ok'); } catch (e) { fail(e); } };
    $('#eSave').onclick = async () => {
      const body = { title: $('#eT').value, starts_at: $('#eS').value, ends_at: $('#eE').value, building: $('#eB').value, place: $('#eP').value, organizer: $('#eO').value,
        address: $('#eA').value, summary: $('#eSu').value, body: $('#eBo').value, image_url: $('#eI').value, url: $('#eU').value, checkin: $('#eC').checked, status: $('#eH').checked ? 'hidden' : 'published' };
      try { await api('/api/admin/x24-events' + (x.id ? '/' + x.id : ''), { method: x.id ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu. Kiosk nhận trong vòng 1 phút.', 'ok'); PAGES.events(); } catch (e) { fail(e); }
    };
  };
  $('#evNew').onclick = () => edit();
  $$('[data-eed]').forEach(b => b.onclick = () => edit(d.items.find(x => x.id === +b.dataset.eed)));
  $$('[data-edel]').forEach(b => b.onclick = async () => { if (await confirmBox('Xoá sự kiện', 'Sự kiện sẽ biến mất khỏi kiosk và xanh24.com/events. Xoá?', { okText: 'Xoá', danger: true }) === null) return; try { await api('/api/admin/x24-events/' + b.dataset.edel, { method: 'DELETE' }); PAGES.events(); } catch (e) { fail(e); } });
  $$('[data-eci]').forEach(b => b.onclick = async (ev) => {
    ev.preventDefault();
    try {
      const r = await api(`/api/admin/x24-events/${b.dataset.eci}/checkins`);
      modal(`<div class="mh"><h3>Check-in: ${esc(r.event.title)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        ${r.items.length ? `<table class="tbl"><thead><tr><th>Họ tên</th><th>Điện thoại</th><th>Công ty</th><th>Mã</th><th>Lúc</th></tr></thead><tbody>${r.items.map(c => `<tr><td>${esc(c.name)}</td><td>${esc(c.phone)}</td><td>${esc(c.company || '')}</td><td>${esc(c.code)}</td><td>${fmtTime(c.created_at)}<div class="sub">${c.source === 'kiosk' ? 'Kiosk ' + esc(c.screen || '') : 'Điện thoại'}</div></td></tr>`).join('')}</tbody></table>` : '<div class="empty">Chưa có ai check-in</div>'}</div>
        <div class="mf"><button class="btn sec" id="ciCsv">${icon('download', 16)} Tải CSV</button><button class="btn pri" data-close>Đóng</button></div>`);
      $('#ciCsv').onclick = async () => {
        const res = await fetch(`/api/admin/x24-events/${b.dataset.eci}/checkins?format=csv`, { headers: { Authorization: 'Bearer ' + A.token } });
        const url = URL.createObjectURL(await res.blob()); const a = document.createElement('a'); a.href = url; a.download = `checkin-su-kien-${b.dataset.eci}.csv`; a.click();
      };
    } catch (e) { fail(e); }
  });
};

// ---- Sự kiện: thu thập tự động (x24_events_auto.py)
async function eventsAuto(P, tabs) {
  let a;
  try { a = await api('/api/admin/x24-events/auto'); } catch (e) {
    P.innerHTML = tabs + `<div class="note warn">${esc(e.message)}. Để bật: đặt thêm biến <code>XANH24_EVENTS_AUTO=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo 4 bảng x24_event_sources, x24_event_raw, x24_event_meta, x24_event_acts). Cần <code>ANTHROPIC_API_KEY</code> và lịch gọi <code>/api/public/x24-events/cron</code> (Bearer CRON_SECRET) mỗi 30 phút.</div>`;
    return;
  }
  const stName = { new: 'Chờ biên tập', done: 'Đã đăng', skip: 'Bỏ qua', dup: 'Trùng', error: 'Lỗi' };
  P.innerHTML = tabs + `${a.ai ? '' : '<div class="note warn">Thiếu ANTHROPIC_API_KEY: chưa biên tập được bài.</div>'}
  <div class="grid g3" style="margin-bottom:16px">${['done', 'new', 'skip', 'dup', 'error'].map(k => `<div class="card card-b"><div class="muted">${stName[k]}</div><h3 style="margin:4px 0 0">${a.stats[k] || 0}</h3></div>`).join('')}</div>
  ${a.cinema ? `<div class="note" style="margin-bottom:16px">Lịch chiếu phim: <b>${a.cinema.films}</b> phim · <b>${a.cinema.cinemas}</b> rạp · <b>${a.cinema.shows}</b> suất sắp chiếu. <a href="/events/phim" target="_blank">Xem trang lịch chiếu ↗</a></div>` : ''}
  <div class="card"><div class="card-h"><h3>Chờ duyệt (${a.review.length})</h3><span class="sp"></span><label style="display:flex;gap:6px;align-items:center;font-weight:600"><input type="checkbox" id="auPub" ${a.auto_publish ? 'checked' : ''}> Tự đăng bài AI chắc chắn</label></div>
    ${a.review.length ? `<table class="tbl"><tbody>${a.review.map(r => `<tr><td class="name">${esc(r.title)}<div class="sub">${esc(r.category || '')} · ${esc(r.place || '')} · <a href="${esc(r.source_url || '#')}" target="_blank" rel="noopener">${esc(r.source_name || 'nguồn')}</a></div></td><td>${fmtTime(r.starts_at)}</td>
      <td style="white-space:nowrap"><button class="btn pri sm" data-apv="${r.id}">Đăng</button> <button class="btn sec sm" data-rej="${r.id}">Bỏ</button></td></tr>`).join('')}</tbody></table>` : '<div class="empty">Không có bài chờ duyệt</div>'}</div>
  <div class="card" style="margin-top:16px"><div class="card-h"><h3>Nguồn (${a.sources.length})</h3><span class="sp"></span><button class="btn sec sm" id="auRun">${icon('refresh', 16)} Chạy ngay</button> <button class="btn pri sm" id="auNew">${icon('plus', 16)} Thêm nguồn</button></div>
    <table class="tbl"><thead><tr><th>Nguồn</th><th>Lần quét</th><th>Đã đăng</th><th></th></tr></thead><tbody>${a.sources.map(s => `<tr><td class="name">${esc(s.name)}${s.kind === 'cinema' ? ' <span class="tag">Lịch chiếu</span>' : s.kind === 'places' ? ' <span class="tag">Theo địa điểm</span>' : s.kind === 'calendar' ? ' <span class="tag">Lịch lễ hội</span>' : ''}${s.enabled ? '' : ' <span class="tag">Tắt</span>'}<div class="sub">${esc(s.list_url)}</div>${s.last_error ? `<div class="sub" style="color:#C62828">${esc(s.last_error)}</div>${s.hint ? `<div class="sub" style="color:#8a5a00">→ ${esc(s.hint)}</div>` : ''}` : ''}</td>
      <td>${s.last_run ? fmtTime(s.last_run) : '<span class="muted">Chưa</span>'}<div class="sub">mỗi ${Math.round(s.interval_min / 6) / 10} giờ</div></td><td>${s.n_posted}<div class="sub">${s.kind === 'cinema' ? 'suất lần quét gần nhất' : s.n_found + ' link'}</div></td>
      <td style="white-space:nowrap"><button class="btn sec sm" data-srun="${s.id}">Chạy</button> <button class="btn sec sm" data-sed="${s.id}">Sửa</button></td></tr>`).join('')}</tbody></table></div>
  <div class="card" style="margin-top:16px"><div class="card-h"><h3>Nhật ký gần đây</h3></div><table class="tbl"><tbody>${a.recent.map(r => `<tr><td><span class="tag">${stName[r.status] || esc(r.status)}</span></td><td class="name" style="max-width:420px;overflow:hidden;text-overflow:ellipsis"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.url)}</a><div class="sub">${esc(r.source || '')} ${esc(r.note || '')}</div></td><td>${r.event_id ? `<a href="/events/${r.event_id}" target="_blank">#${r.event_id}</a>` : ''}</td><td class="sub">${fmtTime(r.created_at)}</td></tr>`).join('') || '<tr><td class="empty">Chưa chạy lần nào</td></tr>'}</tbody></table></div>`;
  const run = async (sid) => {
    toast('Đang chạy, có thể mất 1–2 phút…');
    try { const r = await api('/api/admin/x24-events/auto/run', { method: 'POST', body: sid ? { source_id: sid } : {} }); const cin = r.crawled.filter(x => x.cinema); toast(`Xong: ${r.processed.filter(x => x.event_id && x.note !== 'trùng').length} bài mới${cin.length ? ` · lịch chiếu ${cin.map(x => x.shows).reduce((p, c) => p + c, 0)} suất` : ''}`, 'ok'); PAGES.events('auto'); } catch (e) { fail(e); }
  };
  $('#auRun').onclick = () => run();
  $$('[data-srun]').forEach(b => b.onclick = () => run(+b.dataset.srun));
  $('#auPub').onchange = async (ev) => { try { await api('/api/admin/x24-events/auto/settings', { method: 'PUT', body: { auto_publish: ev.target.checked } }); toast('Đã lưu', 'ok'); } catch (e) { fail(e); } };
  $$('[data-apv]').forEach(b => b.onclick = async () => { try { await api(`/api/admin/x24-events/${b.dataset.apv}/approve`, { method: 'POST', body: {} }); PAGES.events('auto'); } catch (e) { fail(e); } });
  $$('[data-rej]').forEach(b => b.onclick = async () => { try { await api(`/api/admin/x24-events/${b.dataset.rej}/approve`, { method: 'POST', body: { publish: false } }); PAGES.events('auto'); } catch (e) { fail(e); } });
  const sedit = (x = { kind: 'html', interval_min: 120, enabled: 1 }) => {
    modal(`<div class="mh"><h3>${x.id ? 'Sửa nguồn' : 'Thêm nguồn'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="field"><label>Tên nguồn (hiện ở “Nguồn tổng hợp”)</label><input class="in" id="sN" value="${esc(x.name || '')}"></div>
      <div class="field"><label>Link trang danh sách sự kiện / RSS</label><input class="in" id="sU" value="${esc(x.list_url || '')}"></div>
      <div class="row2"><div class="field"><label>Loại</label><select class="in" id="sK">${opt('html', 'Trang web', x.kind)}${opt('rss', 'RSS', x.kind)}${opt('cinema', 'Lịch chiếu phim', x.kind)}${opt('places', 'Tin theo địa điểm du lịch & di tích', x.kind)}${opt('calendar', 'Lịch lễ hội truyền thống', x.kind)}</select></div>
        <div class="field"><label>Quét mỗi (phút)</label><input class="in" type="number" id="sI" value="${x.interval_min}"></div></div>
      <div class="field"><label>${x.kind === 'cinema' ? 'Cấu hình lịch chiếu (JSON: chain, book, req = [{url, method, headers, form}], {date} = từng ngày)' : 'Mẫu link bài (biểu thức regex, không bắt buộc; nguồn Lịch chiếu phim: cấu hình JSON)'}</label><textarea class="in" id="sR" rows="${x.kind === 'cinema' ? 6 : 1}" style="font-family:monospace;font-size:.85rem">${esc(x.link_re || '')}</textarea></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="sE" ${x.enabled ? 'checked' : ''}> Đang bật</label></div>
      <div class="mf">${x.id ? '<button class="btn sec" id="sDel">Xoá</button>' : ''}<button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="sSave">Lưu</button></div>`);
    $('#sSave').onclick = async () => {
      try { await api('/api/admin/x24-events/auto/sources' + (x.id ? '/' + x.id : ''), { method: x.id ? 'PUT' : 'POST', body: { name: $('#sN').value, list_url: $('#sU').value, kind: $('#sK').value, interval_min: +$('#sI').value, link_re: $('#sR').value, enabled: $('#sE').checked } }); closeModal(); PAGES.events('auto'); } catch (e) { fail(e); }
    };
    if (x.id) $('#sDel').onclick = async () => { try { await api('/api/admin/x24-events/auto/sources/' + x.id, { method: 'DELETE' }); closeModal(); PAGES.events('auto'); } catch (e) { fail(e); } };
  };
  $('#auNew').onclick = () => sedit();
  $$('[data-sed]').forEach(b => b.onclick = () => sedit(a.sources.find(s => s.id === +b.dataset.sed)));
}

// ---- Người dùng đăng ký trên xanh24.com (S1 chỉ xem; S0 sửa, khoá, tải CSV; server/site_users.py)
PAGES.members = async () => {
  const full = can('users.manage');
  setHead('Người dùng đăng ký', 'Khách tự mở tài khoản trên xanh24.com' + (full ? '' : ' · chỉ xem'), full ? `<button class="btn sec sm" id="mbCsv">${icon('download', 16)} Tải Excel (CSV)</button>` : '');
  $('#page').innerHTML = `<div class="grid g4" style="margin-bottom:16px" id="mbStats"></div>
    <div class="toolbar"><input class="in search" id="mbQ" placeholder="Tìm theo tên, tên đăng nhập, điện thoại, email, công ty" aria-label="Tìm người dùng">
      <select class="in" id="mbKind" aria-label="Loại tài khoản">${opt('', 'Tất cả người dùng')}${opt('user', 'Người dùng thường')}${opt('partner', 'Đối tác quảng cáo')}</select></div>
    <div id="mbNote"></div><div class="card" id="mbList"><div class="empty">Đang tải…</div></div>
    <div class="toolbar" id="mbPager" style="margin-top:12px;justify-content:flex-end"></div>`;
  let page = 1, seq = 0;
  const filters = () => ({ q: $('#mbQ').value.trim(), kind: $('#mbKind').value });
  const load = async () => {
    const my = ++seq;
    const d = await api('/api/admin/site-users?' + new URLSearchParams({ ...filters(), page }));
    if (my !== seq || !$('#mbList')) return; // đã gõ tiếp hoặc đã sang trang khác
    page = d.page;
    const s = d.stats, n = (v) => v == null ? '—' : v.toLocaleString('vi-VN');
    $('#mbStats').innerHTML = [['user', s.all, 'Tổng người dùng'], ['plus', s.today, 'Đăng ký hôm nay'], ['calendar', s.week, '7 ngày gần đây'], ['ad', s.partners, 'Đối tác quảng cáo']]
      .map(([ic, v, l]) => `<div class="card kpi"><span class="ki">${icon(ic)}</span><span><b>${n(v)}</b><small>${l}</small></span></div>`).join('');
    $('#mbKind').disabled = !d.partner_ok;
    $('#mbNote').innerHTML = d.partner_ok ? '' : '<div class="note warn" style="margin-bottom:12px">Chưa đọc được dữ liệu cổng đối tác nên tạm thời không phân biệt được đối tác với người dùng thường.</div>';
    $('#mbList').innerHTML = d.items.length ? `<table class="tbl"><thead><tr><th>Người dùng</th><th>Điện thoại</th><th>Email</th><th>Loại</th><th>Ngày đăng ký</th><th>Đăng nhập gần nhất</th><th>Trạng thái</th>${full ? '<th></th>' : ''}</tr></thead><tbody>
      ${d.items.map(u => `<tr><td><div class="name">${esc(u.full_name || u.username)}</div><div class="sub">${esc(u.username)}</div></td><td style="white-space:nowrap">${esc(u.phone || '—')}</td><td>${esc(u.email || '—')}</td>
        <td>${!d.partner_ok ? '—' : u.partner ? `<span class="tag blue">Đối tác</span>${u.company ? `<div class="sub">${esc(u.company)}</div>` : ''}` : '<span class="tag">Người dùng</span>'}</td>
        <td class="sub">${fmtTime(u.created_at)}</td><td class="sub">${fmtTime(u.last_login)}</td><td>${u.active ? '<span class="tag green">Hoạt động</span>' : '<span class="tag red">Đã khoá</span>'}</td>${full ? `<td style="text-align:right"><button class="btn sec sm" data-mb="${u.id}">${icon('edit', 16)} Sửa</button></td>` : ''}</tr>`).join('')}</tbody></table>`
      : `<div class="empty">${$('#mbQ').value.trim() || $('#mbKind').value ? 'Không có người dùng nào khớp' : 'Chưa có người dùng đăng ký'}</div>`;
    $('#mbPager').innerHTML = `<span class="muted">${n(d.total)} người dùng · Trang ${d.page}/${d.pages}</span><button class="btn sec sm" id="mbPrev" ${d.page <= 1 ? 'disabled' : ''}>Trang trước</button><button class="btn sec sm" id="mbNext" ${d.page >= d.pages ? 'disabled' : ''}>Trang sau</button>`;
    $$('[data-mb]').forEach(b => b.onclick = () => edit(d.items.find(u => u.id === +b.dataset.mb)));
    $('#mbPrev').onclick = () => { page--; load().catch(fail); };
    $('#mbNext').onclick = () => { page++; load().catch(fail); };
  };
  const edit = (u) => {
    modal(`<div class="mh"><h3>Sửa người dùng ${esc(u.username)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row2"><div class="field"><label for="mb_fn">Họ tên</label><input class="in" id="mb_fn" value="${esc(u.full_name || '')}"></div><div class="field"><label for="mb_ph">Điện thoại</label><input class="in" id="mb_ph" value="${esc(u.phone || '')}"></div></div>
      <div class="row2"><div class="field"><label for="mb_em">Email</label><input class="in" id="mb_em" value="${esc(u.email || '')}"></div><div class="field"><label for="mb_pw">Đặt lại mật khẩu</label><input class="in" id="mb_pw" autocomplete="off" placeholder="Để trống nếu không đổi"></div></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="mb_act" ${u.active ? 'checked' : ''}> Cho phép đăng nhập (bỏ tích để khoá tài khoản)</label></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="mb_save">Lưu</button></div>`);
    $('#mb_save').onclick = async () => {
      const body = { full_name: $('#mb_fn').value, phone: $('#mb_ph').value, email: $('#mb_em').value, active: $('#mb_act').checked };
      if ($('#mb_pw').value) body.password = $('#mb_pw').value;
      try { await api('/api/admin/site-users/' + u.id, { method: 'PUT', body }); closeModal(); toast('Đã lưu', 'ok'); await load(); } catch (e) { fail(e); }
    };
  };
  if (full) $('#mbCsv').onclick = async () => {
    try {
      const res = await fetch('/api/admin/site-users/export.csv?' + new URLSearchParams(filters()), { headers: { Authorization: 'Bearer ' + A.token } });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || 'Không tải được tệp');
      const url = URL.createObjectURL(await res.blob()); const a = document.createElement('a'); a.href = url; a.download = 'nguoi-dung-dang-ky.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) { fail(e); }
  };
  let t; $('#mbQ').oninput = () => { clearTimeout(t); t = setTimeout(() => { page = 1; load().catch(fail); }, 300); };
  $('#mbKind').onchange = () => { page = 1; load().catch(fail); };
  await load();
};

// ---- Xác thực chân dung (server/x24_kyc.py), chỉ S0
PAGES.kyc = async () => {
  setHead('Xác thực chân dung', 'Chỉ Admin S0 · mỗi lần mở ảnh đều ghi nhật ký');
  $('#page').innerHTML = `<div class="toolbar"><select class="in" id="kyS" aria-label="Trạng thái">${opt('wait', 'Chờ duyệt')}${opt('ok', 'Đã duyệt')}${opt('no', 'Đã trả lại')}</select><span class="muted" id="kyN"></span></div><div class="card" id="kyL"></div>`;
  const photo = async (id, w) => { const r = await fetch(`/api/admin/kyc/${id}/${w}`, { headers: { Authorization: 'Bearer ' + A.token } }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Không mở được ảnh'); return URL.createObjectURL(await r.blob()); };
  const load = async () => {
    const st = $('#kyS').value, d = await api('/api/admin/kyc?status=' + st); if (!$('#kyL') || $('#kyS').value !== st) return;
    if (!d.on) { $('#kyL').innerHTML = '<div class="empty">Chưa bật. Đặt XANH24_KYC_KEY (chuỗi ngẫu nhiên từ 32 ký tự) trên Vercel rồi triển khai lại.</div>'; return; }
    $('#kyN').textContent = `${d.waiting} hồ sơ chờ duyệt`;
    $('#kyL').innerHTML = d.items.length ? `<table class="tbl"><thead><tr><th>Người dùng</th><th>Điện thoại</th><th>Ngày sinh</th><th>Gửi lúc</th><th>Kết quả</th><th></th></tr></thead><tbody>${d.items.map(u => `<tr><td><div class="name">${esc(u.full_name || u.username)}</div><div class="sub">${esc(u.username)}</div></td><td>${esc(u.phone || '—')}</td><td>${esc(u.birth_date || '—')}</td><td class="sub">${fmtTime(u.at)}</td><td class="sub">${u.status === 'wait' ? '—' : `${esc(u.reviewer)} · ${fmtTime(u.reviewed_at)}${u.reason ? `<br>${esc(u.reason)}` : ''}`}</td><td style="text-align:right">${u.status === 'no' ? '' : `<button class="btn sec sm" data-ky="${u.id}">Xem ảnh</button>`}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">Không có hồ sơ nào</div>';
    $$('[data-ky]').forEach(b => b.onclick = () => view(d.items.find(u => u.id === +b.dataset.ky), d.reasons).catch(fail));
  };
  const view = async (u, why) => {
    const wait = u.status === 'wait', urls = [await photo(u.id, 'front')]; if (wait) urls.push(await photo(u.id, 'side'));
    modal(`<div class="mh"><h3>${esc(u.full_name || u.username)}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb"><div style="display:flex;gap:12px">${urls.map((x, i) => `<figure style="margin:0;flex:1"><img src="${x}" alt="" style="width:100%;border-radius:12px"><figcaption class="sub">${i ? 'Quay đầu sang ' + (u.turn === 'left' ? 'trái' : 'phải') + ' (của người chụp)' : 'Nhìn thẳng'}</figcaption></figure>`).join('')}</div>
      ${wait ? `<p class="muted">Kiểm tra: hai ảnh cùng một người, chụp trực tiếp (không phải chụp lại màn hình hay ảnh in), hợp với giới tính và tuổi trong hồ sơ${u.gender || u.birth_date ? '' : ' (hồ sơ chưa khai)'}.</p><div class="field"><label for="kyW">Lý do nếu trả lại</label><select class="in" id="kyW">${opt('', 'Chọn lý do')}${Object.entries(why).map(([k, t]) => opt(k, t)).join('')}</select></div></div><div class="mf"><button class="btn sec" id="kyNo">Trả lại</button><button class="btn pri" id="kyOk">Duyệt</button>` : ''}</div>`, { onClose: () => urls.forEach(x => URL.revokeObjectURL(x)) });
    const send = async (ok) => { try { await api('/api/admin/kyc/' + u.id, { method: 'POST', body: { ok, why: ok ? '' : $('#kyW').value, at: u.at } }); closeModal(); toast(ok ? 'Đã duyệt' : 'Đã trả lại', 'ok'); await load(); } catch (e) { fail(e); } };
    if (wait) { $('#kyOk').onclick = () => send(true); $('#kyNo').onclick = () => send(false); }
  };
  $('#kyS').onchange = () => load().catch(fail);
  await load();
};

// ---- Users
PAGES.users = async () => {
  setHead('Tài khoản nhân viên & phân quyền', 'Admin S0 · Admin S1 · Co-worker', `<button class="btn pri sm" id="usNew">${icon('plus', 16)} Thêm người dùng</button>`);
  const d = await api('/api/admin/users');
  $('#page').innerHTML = `<div class="grid g3" style="margin-bottom:16px">
      <div class="card card-b"><span class="rolepill S0">S0</span><h3 style="margin:10px 0 4px;color:var(--navy)">Admin S0 — Toàn quyền</h3><p class="muted" style="margin:0;font-size:.85rem">Quản lý người dùng, cấu hình hệ thống, module, API, ranh giới hành chính, xoá vĩnh viễn.</p></div>
      <div class="card card-b"><span class="rolepill S1">S1</span><h3 style="margin:10px 0 4px;color:var(--navy)">Admin S1 — Phê duyệt</h3><p class="muted" style="margin:0;font-size:.85rem">Duyệt/từ chối, chỉnh sửa & publish trực tiếp, quản lý quảng cáo, màn hình, giao thông, xem nhật ký.</p></div>
      <div class="card card-b"><span class="rolepill CW">CW</span><h3 style="margin:10px 0 4px;color:var(--navy)">Co-worker — Nhập liệu</h3><p class="muted" style="margin:0;font-size:.85rem">Thêm/sửa địa điểm, nhập Excel, đề xuất quảng cáo; mọi thay đổi phải được phê duyệt. Có thể giới hạn theo phường.</p></div></div>
    <div class="card"><table class="tbl"><thead><tr><th>Người dùng</th><th>Vai trò</th><th>Phạm vi phường</th><th>Đăng nhập gần nhất</th><th>Trạng thái</th><th></th></tr></thead><tbody>
    ${d.items.map(u => `<tr><td><div class="name">${esc(u.full_name || u.username)}</div><div class="sub">${esc(u.username)} · ${esc(u.email || '')}</div></td><td><span class="rolepill ${u.role}">${u.role}</span></td><td class="sub">${u.wards?.length ? u.wards.map(s => esc(A.wardMap[s]?.short || s)).join(', ') : 'Tất cả'}</td><td class="sub">${fmtTime(u.last_login)}</td><td>${u.active ? '<span class="tag green">Hoạt động</span>' : '<span class="tag red">Đã khoá</span>'}</td><td style="text-align:right"><button class="btn sec sm" data-u="${u.id}">${icon('edit', 16)} Sửa</button></td></tr>`).join('')}</tbody></table></div>`;
  const edit = (u = { username: '', role: 'CW', wards: [], active: 1 }) => {
    modal(`<div class="mh"><h3>${u.id ? 'Sửa người dùng' : 'Thêm người dùng'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
      <div class="row2"><div class="field"><label>Tên đăng nhập</label><input class="in" id="u_un" value="${esc(u.username)}" ${u.id ? 'disabled' : ''}></div><div class="field"><label>Họ tên</label><input class="in" id="u_fn" value="${esc(u.full_name || '')}"></div></div>
      <div class="row2"><div class="field"><label>Email</label><input class="in" id="u_em" value="${esc(u.email || '')}"></div><div class="field"><label>Điện thoại</label><input class="in" id="u_ph" value="${esc(u.phone || '')}"></div></div>
      <div class="row2"><div class="field"><label>Vai trò</label><select class="in" id="u_role">${Object.entries(d.roles).map(([k, l]) => opt(k, l, u.role)).join('')}</select></div><div class="field"><label>${u.id ? 'Đặt lại mật khẩu' : 'Mật khẩu'}</label><input class="in" id="u_pw" type="text" placeholder="${u.id ? 'Để trống nếu không đổi' : 'Tối thiểu 8 ký tự, Hoa/thường/số'}"></div></div>
      <div class="field"><label>Giới hạn phường (Ctrl để chọn nhiều, để trống = tất cả)</label><select class="in" id="u_w" multiple style="height:140px">${A.wards.map(w => `<option value="${w.slug}" ${u.wards?.includes(w.slug) ? 'selected' : ''}>${esc(w.name)}</option>`).join('')}</select></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="u_act" ${u.active ? 'checked' : ''}> Cho phép đăng nhập</label></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="u_save">Lưu</button></div>`);
    $('#u_save').onclick = async () => { const body = { username: $('#u_un').value, full_name: $('#u_fn').value, email: $('#u_em').value, phone: $('#u_ph').value, role: $('#u_role').value, wards: [...$('#u_w').selectedOptions].map(o => o.value), active: $('#u_act').checked ? 1 : 0 }; if ($('#u_pw').value) body.password = $('#u_pw').value;
      try { await api('/api/admin/users' + (u.id ? '/' + u.id : ''), { method: u.id ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu', 'ok'); PAGES.users(); } catch (e) { fail(e); } };
  };
  $('#usNew').onclick = () => edit(); $$('[data-u]').forEach(b => b.onclick = () => edit(d.items.find(x => x.id === +b.dataset.u)));
};

// ---- Settings
PAGES.settings = async () => {
  setHead('Cấu hình hệ thống', 'Chỉ Admin S0', `<button class="btn pri sm" id="sSave">${icon('check', 16)} Lưu cấu hình</button>`);
  const s = await api('/api/admin/settings');
  const J = (v) => esc(JSON.stringify(v, null, 2));
  $('#page').innerHTML = `<div class="grid g2">
    <div class="card"><div class="card-h"><h3>Thông tin chung</h3></div><div class="card-b">
      <div class="field"><label>Tên phần mềm</label><input class="in" id="s_app_name" value="${esc(s.app_name)}"></div>
      <div class="field"><label>Dòng bản quyền (chân trang)</label><input class="in" id="s_copyright" value="${esc(s.copyright)}"></div>
      <div class="row2"><div class="field"><label>Tên khu vực mặc định</label><input class="in" id="s_region_name" value="${esc(s.region_name)}"></div><div class="field"><label>Địa chỉ công khai (cho mã QR)</label><input class="in" id="s_public_base_url" value="${esc(s.public_base_url || '')}" placeholder="https://maps.xanh24.vn"></div></div>
      <div class="row3"><div class="field"><label>Idle sau (giây)</label><input class="in" type="number" id="s_idle_timeout" value="${s.idle_timeout}"></div><div class="field"><label>Cảnh báo trước (giây)</label><input class="in" type="number" id="s_idle_warning" value="${s.idle_warning}"></div><div class="field"><label>Zoom mặc định</label><input class="in" type="number" step="0.1" id="s_default_zoom" value="${s.default_zoom}"></div></div>
      <div class="field"><label>Tâm bản đồ mặc định [kinh độ, vĩ độ]</label><input class="in" id="s_default_center" value="${esc(JSON.stringify(s.default_center))}"></div></div></div>
    <div class="card"><div class="card-h"><h3>Kiosk</h3></div><div class="card-b">
      <div class="row2"><div class="field"><label>PIN mở menu thiết bị</label><input class="in" id="k_pin" value="${esc(s.kiosk?.admin_exit_pin || '')}"></div><div class="field"><label>Màn hình khởi động</label><select class="in" id="k_start">${opt('idle', 'Chế độ chờ (quảng cáo)', s.kiosk?.start_screen)}${opt('map', 'Bản đồ', s.kiosk?.start_screen)}</select></div></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" id="k_osk" ${s.kiosk?.on_screen_keyboard !== false ? 'checked' : ''}> Bàn phím ảo tiếng Việt</label>
      <div class="field" style="margin-top:14px"><label>Bản đồ nền (JSON)</label><textarea class="in" id="s_tiles" rows="10" style="font-family:monospace;font-size:.78rem">${J(s.tiles)}</textarea><span class="hint">Có thể thêm nguồn tile riêng (Vietmap, MapTiler, máy chủ nội bộ…). "active" là nguồn mặc định.</span></div></div></div>
    <div class="card"><div class="card-h"><h3>Định tuyến (chỉ đường)</h3></div><div class="card-b"><textarea class="in" id="s_routing" rows="9" style="font-family:monospace;font-size:.78rem">${J(s.routing)}</textarea><p class="hint muted" style="font-size:.78rem">Tương thích OSRM (/route/v1). Khuyến nghị tự triển khai OSRM với dữ liệu OSM Việt Nam cho vận hành chính thức.</p></div></div>
    <div class="card"><div class="card-h"><h3>Gọi xe & giao thông công cộng</h3></div><div class="card-b"><div class="field"><label>Cấu hình Grab / Xanh SM (JSON)</label><textarea class="in" id="s_ride" rows="10" style="font-family:monospace;font-size:.78rem">${J(s.ride)}</textarea><span class="hint">app_url hỗ trợ {lat} {lng} {name} {addr}. Cập nhật deep link chính thức khi có hợp tác với đối tác.</span></div>
      <div class="field"><label>Tra cứu xe buýt (JSON)</label><textarea class="in" id="s_transit" rows="4" style="font-family:monospace;font-size:.78rem">${J(s.transit)}</textarea></div></div></div></div>`;
  $('#sSave').onclick = async () => {
    try {
      const P = (id) => JSON.parse($(id).value);
      const body = { app_name: $('#s_app_name').value, copyright: $('#s_copyright').value, region_name: $('#s_region_name').value, public_base_url: $('#s_public_base_url').value.trim(), idle_timeout: +$('#s_idle_timeout').value, idle_warning: +$('#s_idle_warning').value, default_zoom: +$('#s_default_zoom').value, default_center: P('#s_default_center'),
        kiosk: { ...(s.kiosk || {}), admin_exit_pin: $('#k_pin').value, start_screen: $('#k_start').value, on_screen_keyboard: $('#k_osk').checked }, tiles: P('#s_tiles'), routing: P('#s_routing'), ride: P('#s_ride'), transit: P('#s_transit') };
      await api('/api/admin/settings', { method: 'PUT', body }); toast('Đã lưu — các màn hình kiosk sẽ tự cập nhật khi về chế độ chờ', 'ok');
    } catch (e) { fail(e.name === 'SyntaxError' ? new Error('JSON không hợp lệ: ' + e.message) : e); }
  };
};

// ---- Integrations
PAGES.integrations = async () => {
  setHead('API & Webhook', 'Kết nối hệ thống bên ngoài');
  const d = await api('/api/admin/webhooks');
  $('#page').innerHTML = `<div class="grid g2">
    <div class="card"><div class="card-h"><h3>API key (chỉ đọc)</h3><span class="sp"></span><button class="btn pri sm" id="kNew">${icon('plus', 16)} Tạo key</button></div><div class="card-b"><p class="muted" style="margin-top:0;font-size:.85rem">Gửi header <code>X-API-Key</code> để đọc <code>/api/admin/*</code> (GET). API công khai <code>/api/public/*</code> không cần key.</p>
      ${d.api_keys.map(k => `<div class="revitem" style="cursor:default"><span style="flex:1"><b>${esc(k.name)}</b><small><code>${esc(k.prefix)}…</code> · tạo ${fmtTime(k.created_at)} · dùng ${fmtTime(k.last_used)}</small></span>${k.active ? `<button class="btn no sm" data-k="${k.id}">Thu hồi</button>` : '<span class="tag red">Đã thu hồi</span>'}</div>`).join('') || '<div class="empty">Chưa có</div>'}</div></div>
    <div class="card"><div class="card-h"><h3>Webhook</h3><span class="sp"></span><button class="btn pri sm" id="wNew">${icon('plus', 16)} Thêm webhook</button></div><div class="card-b"><p class="muted" style="margin-top:0;font-size:.85rem">Sự kiện: poi.created, poi.updated, poi.archived, poi.status, revision.pending, revision.approved, ward.updated, module.* — ký HMAC-SHA256 trong header <code>X-Xanh24-Signature</code>.</p>
      ${d.webhooks.map(w => `<div class="revitem" style="cursor:default"><span style="flex:1;min-width:0"><b style="word-break:break-all">${esc(w.url)}</b><small>${esc((w.events || []).join(', '))} · ${esc(w.last_status || 'chưa gửi')}</small></span><button class="btn no sm" data-w="${w.id}">Xoá</button></div>`).join('') || '<div class="empty">Chưa có</div>'}</div></div></div>`;
  $('#kNew').onclick = async () => { const n = await confirmBox('Tạo API key', 'Tên gợi nhớ cho key:', { input: 'VD: Cổng thông tin phường', okText: 'Tạo' }); if (n === null) return; const r = await api('/api/admin/apikeys', { method: 'POST', body: { name: n || 'API key' } }); modal(`<div class="mh"><h3>API key mới</h3></div><div class="mb"><div class="note warn">Sao chép ngay — key chỉ hiển thị một lần.</div><p><code style="font-size:.95rem">${esc(r.key)}</code></p></div><div class="mf"><button class="btn pri" data-close>Đã sao chép</button></div>`, { onClose: () => PAGES.integrations() }); };
  $('#wNew').onclick = async () => { const u = await confirmBox('Thêm webhook', 'Địa chỉ nhận (https://…):', { input: 'https://', okText: 'Thêm' }); if (!u) return; try { const r = await api('/api/admin/webhooks', { method: 'POST', body: { url: u } }); modal(`<div class="mh"><h3>Webhook đã tạo</h3></div><div class="mb"><p>Secret ký HMAC (chỉ hiển thị một lần):</p><p><code>${esc(r.secret)}</code></p></div><div class="mf"><button class="btn pri" data-close>Đóng</button></div>`, { onClose: () => PAGES.integrations() }); } catch (e) { fail(e); } };
  $$('[data-k]').forEach(b => b.onclick = async () => { await api('/api/admin/apikeys/' + b.dataset.k, { method: 'DELETE' }); PAGES.integrations(); });
  $$('[data-w]').forEach(b => b.onclick = async () => { await api('/api/admin/webhooks/' + b.dataset.w, { method: 'DELETE' }); PAGES.integrations(); });
};

// ---- Audit
PAGES.audit = async () => {
  setHead('Nhật ký hoạt động', '300 thao tác gần nhất');
  $('#page').innerHTML = `<div class="toolbar"><input class="in search" id="aq" placeholder="Lọc theo người dùng, thao tác…"></div><div class="card" id="al"></div>`;
  const load = async () => { const d = await api('/api/admin/audit?q=' + encodeURIComponent($('#aq').value)); $('#al').innerHTML = `<table class="tbl"><thead><tr><th>Thời gian</th><th>Người dùng</th><th>Thao tác</th><th>Đối tượng</th><th>Chi tiết</th><th>IP</th></tr></thead><tbody>${d.items.map(a => `<tr><td class="sub">${fmtTime(a.at)}</td><td>${esc(a.username)}</td><td><code>${esc(a.action)}</code></td><td class="sub">${esc(a.entity)} ${esc(a.entity_id)}</td><td class="sub" style="max-width:360px;word-break:break-word">${esc(JSON.stringify(a.detail) === '{}' ? '' : JSON.stringify(a.detail))}</td><td class="sub">${esc(a.ip || '')}</td></tr>`).join('')}</tbody></table>`; };
  let t; $('#aq').oninput = () => { clearTimeout(t); t = setTimeout(load, 250); }; load();
};

// ---------------------------------------------------------------- go
(async () => { try { A.meta = await (await fetch('/api/health')).json(); } catch { } if (A.token) start(); else renderLogin(); })();

// ---- Chi phí AI (Claude): theo dõi chi tiết + ngân sách + cảnh báo (server/ai_usage.py)
const usd = (v, d = 2) => '$' + Number(v || 0).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const ktok = (n) => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'K' : String(n || 0);
PAGES.aicost = async () => {
  setHead('Chi phí AI', 'Claude · Gemini · Groq: theo dõi chi tiết, ngân sách, tự chuyển engine và kho hỏi–đáp');
  const d = await api('/api/admin/ai/usage?days=30');
  const P = $('#page'), b = d.budget || {}, F = d.features || {};
  const setupNote = d.enabled ? '' : `<div class="note warn" style="margin-bottom:16px">Chưa bật ghi chi phí. Để bật: đặt biến <code>XANH24_AI_USAGE=1</code> trên Vercel rồi triển khai lại
    (máy chủ tự tạo bảng <code>ai_usage</code>). Ngân sách và model bên dưới vẫn lưu được ngay.</div>`;
  const cr = d.credit || {};
  const creditNote = cr.since ? `<div class="note warn" style="margin-bottom:16px;border-color:#D64545"><b>Tài khoản Anthropic (Claude API) đã hết tiền</b>
    từ ${new Date(cr.since * 1000).toLocaleString('vi-VN')}: Mai web không trả lời được bằng AI, đọc tài liệu và thu thập sự kiện cũng dừng.
    Nạp tiền ở <a href="https://console.anthropic.com/settings/billing" target="_blank" rel="noopener">console.anthropic.com → Billing → Buy credits</a>
    (nên bật Auto-reload). Cảnh báo tự tắt sau lần gọi AI thành công đầu tiên.</div>` : '';
  const lim = +b.monthly_usd || 0, spent = d.month?.usd || 0, pct = lim ? Math.min(100, spent / lim * 100) : 0;
  const bar = lim ? `<div style="height:10px;border-radius:6px;background:#EEF2F7;overflow:hidden;margin-top:8px"><div style="height:100%;width:${pct}%;background:${pct >= 100 ? '#D64545' : pct >= 80 ? '#E39B2B' : '#1F9D6B'}"></div></div>` : '';
  const kpis = d.enabled ? `<div class="grid g4" style="margin-bottom:16px">
      <div class="card kpi"><span class="ki">${icon('chart')}</span><span><b>${usd(spent)}</b><small>Tháng này${lim ? ` / ngân sách ${usd(lim, 0)}` : ''}</small>${bar}</span></div>
      <div class="card kpi"><span class="ki" style="background:#E9F8F1;color:var(--green)">${icon('clock')}</span><span><b>${usd(d.today.usd)}</b><small>Hôm nay · ${d.today.calls} lượt gọi</small></span></div>
      <div class="card kpi"><span class="ki" style="background:#EFE9FF;color:var(--violet)">${icon('calendar')}</span><span><b>${usd(d.forecast)}</b><small>Dự báo cả tháng (theo tốc độ hiện tại)</small></span></div>
      <div class="card kpi"><span class="ki" style="background:#FFF5E6;color:#A8640F">${icon('chat')}</span><span><b>${usd(d.per_answer, 4)}</b><small>Trung bình mỗi câu Mai trả lời</small></span></div></div>
    ${d.blocked ? '<div class="note warn" style="margin-bottom:16px"><b>Đã hết ngân sách tháng:</b> AI đang tạm dừng. Mai trên kiosk trả lời bằng kho có sẵn; Mai web báo tạm nghỉ. Nâng ngân sách hoặc tắt “Dừng khi hết ngân sách” để mở lại.</div>' : ''}` : '';
  const maxDay = Math.max(0.0001, ...(d.by_day || []).map(x => x.usd));
  const days = d.enabled ? `<div class="card" style="margin-bottom:16px"><div class="card-b"><b>Chi phí 30 ngày gần nhất (ước tính theo bảng giá)</b>
      <div style="display:flex;align-items:flex-end;gap:3px;height:120px;margin-top:12px">${(d.by_day || []).map(x => `<div title="${esc(x.day)}: ${usd(x.usd, 3)} · ${x.calls} lượt" style="flex:1;min-width:4px;background:#2E6BE6;border-radius:3px 3px 0 0;height:${Math.max(2, x.usd / maxDay * 100)}%"></div>`).join('') || '<div class="empty" style="width:100%">Chưa có lượt gọi AI</div>'}</div>
      <div class="sub" style="display:flex;justify-content:space-between;margin-top:4px"><span>${esc((d.by_day || [])[0]?.day || '')}</span><span>${esc((d.by_day || []).slice(-1)[0]?.day || '')}</span></div></div></div>` : '';
  const tbl = (rows, label) => `<table class="tbl" style="margin-top:8px"><thead><tr><th>${label}</th><th>Lượt</th><th>Token vào / ra</th><th>Đọc cache</th><th>Chi phí</th></tr></thead><tbody>${rows.map(x => `<tr><td><div class="name">${esc(label === 'Chức năng' ? (F[x.key] || x.key || 'Khác') : x.key || '—')}</div>${x.errors ? `<div class="sub">${x.errors} lỗi</div>` : ''}${x.web ? `<div class="sub">${x.web} lượt tìm web</div>` : ''}</td><td>${x.calls}</td><td class="sub">${ktok(x.in)} / ${ktok(x.out)}</td><td class="sub">${ktok(x.cache_read)}</td><td><b>${usd(x.usd, 3)}</b></td></tr>`).join('') || '<tr><td colspan="5" class="empty">Chưa có dữ liệu</td></tr>'}</tbody></table>`;
  const groups = d.enabled ? `<div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin-bottom:16px">
      <div class="card"><div class="card-b"><b>Tháng này theo chức năng</b>${tbl(d.by_feature || [], 'Chức năng')}</div></div>
      <div class="card"><div class="card-b"><b>Tháng này theo model</b>${tbl(d.by_model || [], 'Model')}</div></div></div>
    <div class="card" style="margin-bottom:16px"><div class="card-b"><b>20 lượt gọi gần nhất</b><table class="tbl" style="margin-top:8px"><thead><tr><th>Lúc</th><th>Chức năng</th><th>Model</th><th>Vào / ra</th><th>Đọc cache</th><th>Chi phí</th></tr></thead><tbody>
      ${(d.recent || []).slice(0, 20).map(x => `<tr><td class="sub">${fmtTime(x.at)}</td><td>${esc(F[x.feature] || x.feature || 'Khác')}</td><td class="sub">${esc(x.model)}</td><td class="sub">${ktok(x.in)} / ${ktok(x.out)}</td><td class="sub">${ktok(x.cache_read)}</td><td>${usd(x.usd, 4)}</td></tr>`).join('') || '<tr><td colspan="6" class="empty">Chưa có</td></tr>'}</tbody></table></div></div>` : '';
  const mods = Object.entries(d.model_keys || {}).map(([k, l]) => `<div class="field"><label>${esc(l)}</label><select class="in" data-mk="${k}">${opt('', 'Mặc định máy chủ (' + (d.defaults?.[k] || '') + ')', d.models?.[k] || '')}${(d.model_choices || []).map(([v, t]) => opt(v, t, d.models?.[k] || '')).join('')}</select></div>`).join('');
  const form = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Ngân sách & cảnh báo</h3></div><div class="card-b">
      <div class="row2"><div class="field"><label>Ngân sách mỗi tháng (USD, 0 = không giới hạn)</label><input class="in" id="bLim" type="number" min="0" step="1" value="${esc(b.monthly_usd || 0)}"></div>
      <div class="field"><label>Gửi cảnh báo khi đạt (% ngân sách, cách nhau dấu phẩy)</label><input class="in" id="bWarn" value="${esc((b.warn || [50, 80, 100]).join(', '))}"></div></div>
      <div class="field"><label>Email nhận cảnh báo (tối đa 5, cách nhau dấu phẩy)</label><input class="in" id="bMail" value="${esc((b.emails || []).join(', '))}" placeholder="ban@xanh24.com"></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0"><input type="checkbox" id="bStop"${b.hard_stop ? ' checked' : ''}> Dừng gọi AI khi hết ngân sách tháng (Mai dùng kho có sẵn đến đầu tháng sau)</label>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0 14px"><input type="checkbox" id="bKb"${b.kb_first ? ' checked' : ''}> Mai web trả lời thẳng từ kho khi câu hỏi khớp chắc một câu đã duyệt (miễn phí, không gọi AI)</label>
      <b>Model dùng cho từng việc</b><p class="muted" style="margin:4px 0 8px">Haiku rẻ hơn Opus khoảng 40 lần, hợp với hỏi–đáp ngắn dựa trên dữ liệu có sẵn. Đổi xong hãy thử vài câu ở Kho dữ liệu trợ lý → Kiến thức của Mai.</p>
      <div class="row2">${mods}</div>
      <button class="btn pri" id="bSave">${icon('check', 16)} Lưu</button>
      <p class="sub" style="margin:10px 0 0">Ngoài ra nên đặt giới hạn chi tiêu và email cảnh báo ngay trên platform.claude.com → Settings → Limits (Anthropic tự chặn khi chạm hạn mức).</p></div></div>`;
  const MC = d.model_choices || [], fbCur = (d.fallback && d.fallback.length ? d.fallback : d.fallback_default || []);
  const pill = (ok, t) => `<span style="display:inline-block;padding:2px 10px;border-radius:999px;font-size:.8rem;font-weight:600;background:${ok ? '#E9F8F1' : '#F1F3F6'};color:${ok ? '#1F9D6B' : '#6B7280'}">${t}</span>`;
  const engines = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Engine AI & tự chuyển khi lỗi</h3></div><div class="card-b">
      <p class="muted" style="margin:0 0 8px">Model chính của mỗi việc lỗi (hết tiền, quá tải, mất mạng) thì Mai tự thử lần lượt các model dự phòng bên dưới, bỏ qua engine chưa có khoá. Việc cần công cụ riêng của Claude (tìm web, đọc PDF, xem ảnh) chỉ chạy trên Claude. Gemini và Groq cũng chọn được làm model chính ở mục “Model dùng cho từng việc”.</p>
      <table class="tbl"><thead><tr><th>Engine</th><th>Khoá trên Vercel</th><th>Trạng thái</th><th>Lấy khoá</th></tr></thead><tbody>${(d.engines || []).map(e => `<tr><td><b>${esc(e.name)}</b></td><td><code>${esc(e.env)}</code></td><td>${pill(e.ready, e.ready ? 'Sẵn sàng' : 'Chưa có khoá')}</td><td class="sub">${esc(e.get_key)}</td></tr>`).join('')}</tbody></table>
      <div class="row2" style="margin-top:12px">${[0, 1, 2].map(i => `<div class="field"><label>Dự phòng ${i + 1}</label><select class="in" data-fb="${i}">${opt('', '— không dùng —', fbCur[i] || '')}${MC.map(([v, t]) => opt(v, t, fbCur[i] || '')).join('')}</select></div>`).join('')}</div>
      <p class="sub" style="margin:4px 0 0">Đổi dự phòng là lưu ngay.</p></div></div>`;
  const qa = d.qa || {}, qm = qa.month || {};
  const qaCard = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Kho hỏi–đáp: dùng lại câu trả lời cho câu hỏi cùng nghĩa</h3></div><div class="card-b">
      ${qa.enabled ? '' : '<div class="note warn" style="margin-bottom:10px">Chưa bật. Đặt biến <code>XANH24_QA_CACHE=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo bảng <code>mai_qa_cache</code>).</div>'}
      ${qa.enabled ? `<div class="grid g4" style="margin-bottom:12px"><div class="card kpi"><span><b>${qm.hits || 0}</b><small>Lượt trả lời lại tháng này (không gọi AI)</small></span></div>
        <div class="card kpi"><span><b>${qm.rate || 0}%</b><small>Tỉ lệ câu Mai trả lời từ kho</small></span></div>
        <div class="card kpi"><span><b>${usd(qm.saved || 0, 3)}</b><small>Tiền AI tiết kiệm tháng này</small></span></div>
        <div class="card kpi"><span><b>${qa.embed ? 'Theo nghĩa' : 'Gần trùng chữ'}</b><small>${qa.embed ? 'Gemini Embedding' : 'Thêm GEMINI_API_KEY để khớp theo nghĩa'}</small></span></div></div>` : ''}
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0"><input type="checkbox" id="qaOn"${qa.on !== false ? ' checked' : ''}> Bật kho hỏi–đáp (không bao giờ dùng lại câu về thời tiết, sự kiện, phim, giá, ví / tài khoản, mua sắm)</label>
      <div class="field" style="max-width:380px"><label>Độ giống tối thiểu (0.85–0.99; cao = chắc hơn, ít dùng lại hơn)</label><input class="in" id="qaSim" type="number" min="0.85" max="0.99" step="0.01" value="${esc(qa.sim || 0.93)}"></div>
      ${qa.enabled ? '<div style="display:flex;gap:8px;align-items:center;margin-top:8px"><button class="btn" id="qaLoad">Xem câu đã lưu</button><button class="btn" id="qaClear">Xoá hết</button></div><div id="qaList" style="margin-top:10px"></div>' : ''}</div></div>`;
  const official = `<div class="card"><div class="card-h"><h3>Số liệu chính thức của Anthropic</h3></div><div class="card-b" id="offB">${d.admin_key ? '<div class="muted">Đang tải…</div>' :
    'Đặt biến <code>ANTHROPIC_ADMIN_KEY</code> (khoá Admin dạng <code>sk-ant-admin…</code>, tạo ở platform.claude.com → Settings → Admin keys) trên Vercel để xem chi phí đúng theo hoá đơn, cập nhật trễ khoảng 4 giờ. Số ở trên là ước tính tức thời theo bảng giá.'}</div></div>`;
  P.innerHTML = creditNote + setupNote + kpis + qaCard + days + groups + form + engines + official;
  $('#bSave').onclick = async () => {
    const models = {}; $$('[data-mk]').forEach(el => { if (el.value) models[el.dataset.mk] = el.value; });
    const body = { monthly_usd: +$('#bLim').value || 0, warn: $('#bWarn').value.split(/[,;\s]+/).filter(Boolean).map(Number), emails: $('#bMail').value.split(/[,;\s]+/).filter(Boolean),
      hard_stop: $('#bStop').checked, kb_first: $('#bKb').checked, models,
      fallback: $$('[data-fb]').map(el => el.value).filter(Boolean), qa_cache: $('#qaOn').checked, qa_sim: +$('#qaSim').value || 0.93 };
    try { await api('/api/admin/ai/budget', { method: 'PUT', body }); toast('Đã lưu', 'ok'); PAGES.aicost(); } catch (e) { fail(e); }
  };
  $$('[data-fb]').forEach(el => { el.onchange = () => $('#bSave').click(); });
  $('#qaOn').onchange = () => $('#bSave').click();
  $('#qaSim').onchange = () => $('#bSave').click();
  const qaShow = async () => {
    const r = await api('/api/admin/ai/qa');
    $('#qaList').innerHTML = `<div class="sub" style="margin-bottom:6px">${r.total} câu đang lưu · đã dùng lại ${r.hits} lượt</div><table class="tbl"><thead><tr><th>Câu hỏi</th><th>Câu trả lời</th><th>Phạm vi · loại</th><th>Dùng lại</th><th>Hết hạn</th><th></th></tr></thead><tbody>${(r.items || []).map(x => `<tr><td><b>${esc(x.question)}</b></td><td class="sub" style="max-width:420px">${esc(x.text)}</td><td class="sub">${esc(x.scope === '_chung' ? 'Web / chung' : x.scope)} · ${esc(x.topic)}</td><td>${x.hits}</td><td class="sub">${fmtTime(x.expires_at)}</td><td><button class="btn" data-qadel="${x.id}">Xoá</button></td></tr>`).join('') || '<tr><td colspan="6" class="empty">Chưa có câu nào</td></tr>'}</tbody></table>`;
    $$('[data-qadel]').forEach(b => { b.onclick = async () => { try { await api('/api/admin/ai/qa/' + b.dataset.qadel, { method: 'DELETE' }); qaShow(); } catch (e) { fail(e); } }; });
  };
  if ($('#qaLoad')) {
    $('#qaLoad').onclick = () => qaShow().catch(fail);
    $('#qaClear').onclick = async () => { if (await confirmBox('Xoá hết câu đã lưu', 'Mai sẽ hỏi AI lại từ đầu cho mọi câu. Tiếp tục?', { okText: 'Xoá hết', danger: true }) === null) return; try { await api('/api/admin/ai/qa', { method: 'DELETE' }); toast('Đã xoá', 'ok'); qaShow(); } catch (e) { fail(e); } };
  }
  if (d.admin_key) {
    try {
      const o = await api('/api/admin/ai/official?days=31');
      $('#offB').innerHTML = o.error ? `<div class="note warn">${esc(o.error)}</div>` : `<div style="display:flex;gap:24px;flex-wrap:wrap;margin-bottom:8px"><div><b style="font-size:1.4rem">${usd(o.total)}</b><div class="sub">31 ngày gần nhất</div></div><div class="sub">Cập nhật đến ${esc(o.refreshed_at || '—')}</div></div>
        <table class="tbl"><thead><tr><th>Model</th><th>Chi phí</th></tr></thead><tbody>${(o.by_model || []).map(x => `<tr><td>${esc(x.model)}</td><td><b>${usd(x.usd, 2)}</b></td></tr>`).join('') || '<tr><td colspan="2" class="empty">Chưa có</td></tr>'}</tbody></table>`;
    } catch (e) { $('#offB').innerHTML = `<div class="note warn">${esc(e.message)}</div>`; }
  }
};

// ---------------------------------------------------------------- Xưởng game AI (server/game_studio.py)
const GAME_TABS = [['', 'KPI'], ['kich-ban', 'Kịch bản'], ['dang-lam', 'Đang làm'], ['test', 'Game test'], ['hoan-thien', 'Hoàn thiện'], ['da-ra-mat', 'Games'], ['bai-hoc', 'Bài học'], ['cai-dat', 'Cài đặt']];
const GAME_ST = { build: ['AI đang chờ lập trình', ''], check: ['Chờ máy chơi thử', ''], fix: ['AI đang sửa', 'amber'], look: ['Chờ AI xem hình', ''], test: ['Chờ anh duyệt', 'amber'], deep: ['Đang phát triển 50 ván', 'blue'], deepcheck: ['Máy đang chơi thử 50 ván', 'blue'], ready: ['Xong, chờ ra mắt', 'green'], live: ['Đang mở cho khách', 'green'], hidden: ['Đang ẩn', ''], failed: ['Không đạt', 'red'], rejected: ['Anh đã loại', ''] };
async function gameKpi(P, head) {
  const k = await api('/api/admin/games/kpi'), days = k.days, sel = days.find(x => x.day === A.gameK) || days[days.length - 1], prev = days[days.indexOf(sel) - 1], live = sel.day === k.today, S = sel.s || {}, w = k.week, vn = (s) => s.slice(8) + '/' + s.slice(5, 7);
  const bc = (b) => b == null ? '#8A97A8' : b >= k.growth ? '#1F9D6B' : b >= k.floor ? '#B97410' : '#D64545', bt = (b) => b == null ? '—' : (b > 0 ? '+' : '') + filmNum(b) + '%', wk = Math.min(100, 100 * w.done / w.target);
  const row = (m) => { const v = (sel.m || {})[m.key], s = (S.kpi || {})[m.key], e = (sel.each || {})[m.key]; return `<tr><td>${esc(m.name)}</td><td><b>${filmNum(v, m.unit)}</b></td><td class="sub">${filmNum(prev?.m?.[m.key], m.unit)}</td><td>${filmNum((sel.t || {})[m.key], m.unit)}</td><td>${s == null ? `<span class="sub">${m.play ? 'có khi game đầu tiên ra mắt' : 'chưa có số'}</span>` : `<div style="display:flex;gap:8px;align-items:center">${kpiBar(s)}<b style="color:${kpiColor(s)}">${s}</b></div>`}</td><td class="sub">${e == null ? '' : `gấp ${filmNum(e)} lần`}</td></tr>`; };
  P.innerHTML = head + `<div class="card" style="margin-bottom:16px"><div class="card-b" style="display:flex;gap:28px;flex-wrap:wrap;align-items:flex-end">
      <div><div class="sub">${live ? 'Hôm nay' : 'Ngày ' + vn(sel.day)} tốt hơn hôm trước</div><b style="font-size:2.6rem;line-height:1.1;color:${bc(sel.better)}">${bt(sel.better)}</b><div class="sub">${sel.better == null ? 'So được từ ngày thứ hai' : `Mục tiêu +${k.growth}%, tối thiểu +${k.floor}%${live ? ', ngày chưa hết' : ''}`}</div></div>
      <div><div class="sub">Riêng đồ hoạ và độ mượt</div><b style="font-size:2.6rem;line-height:1.1;color:${bc(sel.art)}">${bt(sel.art)}</b><div class="sub">${sel.better == null || live ? `Cũng phải tự đạt +${k.floor}%` : sel.ok ? '<b style="color:#1F9D6B">Ngày đạt mức tối thiểu</b>' : '<b style="color:#D64545">Không đạt, hôm sau siết chặt</b>'}</div></div>
      <div style="flex:1;min-width:240px;max-width:560px"><div class="sub" style="margin-bottom:6px">Điểm KPI 14 ngày, bấm vào cột để xem</div><div style="display:flex;gap:6px;align-items:flex-end;height:84px">${days.slice(-14).map(x => `<button data-gd="${x.day}" title="${vn(x.day)}: ${x.s?.total ?? '—'} điểm, ${bt(x.better)}" aria-label="Ngày ${vn(x.day)}, ${x.s?.total ?? 'chưa có'} điểm" style="flex:1;max-width:44px;border:0;background:none;padding:0;cursor:pointer;display:flex;flex-direction:column;justify-content:flex-end;height:100%"><span style="display:block;height:${Math.max(3, (x.s?.total || 0) * .6)}px;background:${bc(x.better)};border-radius:4px 4px 0 0;opacity:${x === sel ? 1 : .45}"></span><small style="font-size:.7rem;padding-top:3px;font-weight:${x === sel ? 800 : 400}">${vn(x.day)}</small></button>`).join('')}</div></div>
      <div style="min-width:240px"><div class="sub">Game hoàn thiện tuần này (${vn(w.from)} tới ${vn(w.to)})</div><b style="font-size:2.6rem;line-height:1.1;color:${w.done >= w.target ? '#1F9D6B' : '#B97410'}">${w.done}/${w.target}</b><div style="height:8px;border-radius:4px;background:#EEF2F7;overflow:hidden;margin:4px 0"><div style="height:100%;width:${wk}%;background:#1F9D6B"></div></div><div class="sub">${w.names.length ? esc(w.names.join(', ')) + '. ' : ''}${w.doing ? `${w.doing} game đang phát triển. ` : ''}${w.done + w.doing < w.target ? `<a href="#/games/test">Duyệt thêm ${Math.min(w.wait, w.target - w.done - w.doing) || w.target - w.done - w.doing} game</a>, còn ${w.left} ngày.` : ''}</div></div></div></div>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px">${k.pillars.map(p => { const s = (S.pillar || {})[p.key]; return `<div class="card kpi" title="${esc(p.desc)}"><span style="width:100%"><b style="color:${kpiColor(s)}">${s ?? '—'}</b><small>${esc(p.name)}, chiếm ${p.w}%</small>${kpiBar(s)}</span></div>`; }).join('')}</div>
    <div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Lệnh ép hôm nay</h3>${k.strict ? '<span class="tag red">Đang siết: hôm trước không đạt</span>' : ''}</div><div class="card-b">${k.weak.length ? `<p class="sub" style="margin:0 0 8px">Lấy từ KPI thấp nhất, đưa thẳng vào đề bài của AI thiết kế và AI lập trình.</p><ol style="margin:0;padding-left:18px">${k.weak.map(x => `<li style="margin-bottom:6px">${esc(x.do)}</li>`).join('')}</ol>` : '<p class="sub" style="margin:0">Có từ ngày thứ hai, khi đã có kết quả của một ngày để so.</p>'}</div></div>
    <div class="card"><div style="overflow-x:auto"><table class="tbl"><thead><tr><th>KPI</th><th>${live ? 'Hôm nay' : vn(sel.day)}</th><th>Hôm trước</th><th>Mục tiêu</th><th style="min-width:150px">Điểm</th><th></th></tr></thead><tbody>${k.pillars.map(p => `<tr><td colspan="6" style="background:var(--surface-2)"><b>${esc(p.name)}</b> <span class="sub">${esc(p.desc)}</span></td></tr>${k.kpis.filter(m => m.pillar === p.key).map(row).join('')}`).join('')}</tbody></table></div></div>
    <p class="sub" style="margin:12px 0 0">Tốt hơn 100% nghĩa là: số không có trần (người chơi, phút chơi, Xu) phải gấp đôi hôm trước; điểm và tỷ lệ có trần 100 thì phần còn thiếu phải giảm một nửa, ví dụ 80 lên 90; tối thiểu 50% thì giảm một phần ba, 80 lên 87. Từ 95 điểm coi như đạt trần. Đồ hoạ và độ mượt kéo con số chung mạnh gấp ba, rút kinh nghiệm gấp hai các nhóm khác. Độ mượt đo trên trình duyệt bị làm chậm 6 lần, điểm hình do AI chấm.</p>`;
  $$('[data-gd]').forEach(b => { b.onclick = () => { A.gameK = b.dataset.gd; PAGES.games(''); }; });
}
PAGES.games = async (arg = '') => {
  setHead('Xanh24 Games · Xưởng game AI', 'Mỗi ngày 50 kịch bản, chọn 5, AI làm 5 ván đầu · anh duyệt ở Game test · bản hoàn thiện ra mắt ở mục Games trong tab Tiện ích');
  const P = $('#page'), d = await api('/api/admin/games');
  if (!d.enabled) { P.innerHTML = '<div class="note warn">Chưa bật xưởng game. Đặt biến <code>XANH24_GAMES=1</code> trên Vercel rồi triển khai lại, máy chủ tự tạo các bảng <code>game_*</code> và nạp 5 game đầu tiên.</div>'; return; }
  const c = d.cfg, g = d.games, sum = (...a) => a.reduce((n, x) => n + (g[x] || 0), 0), again = () => PAGES.games(arg), cn = Object.fromEntries(d.crit.map(x => [x.k, x]));
  const n = { 'dang-lam': sum('build', 'check', 'fix', 'look'), test: g.test, 'hoan-thien': sum('deep', 'deepcheck', 'ready'), 'da-ra-mat': g.live };
  const head = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">${GAME_TABS.map(([k, l]) => `<a class="btn sm${k === arg ? ' pri' : ''}" href="#/games${k ? '/' + k : ''}">${l}${n[k] ? ` (${n[k]})` : ''}</a>`).join('')}</div>`;
  const put = async (url, body, msg, method = 'PUT') => { try { const r = await api(url, { method, body }); if (msg) toast(msg, 'ok'); return r; } catch (e) { fail(e); return null; } };
  const marks = (s) => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:4px 14px">${d.crit.map(x => `<div class="sub" title="${esc(x.desc)}. Trọng số ${x.w}%" style="display:flex;justify-content:space-between;gap:6px"><span>${esc(x.name)}</span><b style="color:${kpiColor(s[x.k])}">${s[x.k] ?? '—'}</b></div>`).join('')}</div>`;

  if (arg === '') return gameKpi(P, head);

  if (arg === 'kich-ban') {
    const r = await api('/api/admin/games/scripts' + (A.gameD ? '?day=' + A.gameD : '')), p = d.progress, L = p.last || {};
    P.innerHTML = head + `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px">${[[`${p.ideas}/${p.ideas_target}`, 'Kịch bản hôm nay'], [p.scored, 'Đã chấm điểm'], [`${p.picked}/${p.pick_target}`, 'Được chọn để làm'], [`${usd(d.spent, 2)} / ${usd(c.ai_budget, 0)}`, 'Tiền AI xưởng game tháng này']].map(([a, b]) => `<div class="card kpi"><span><b>${a}</b><small>${b}</small></span></div>`).join('')}</div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:14px"><button class="btn sec sm" id="gRun">Chạy tiếp ngay</button><span class="sub" id="gRunT">${L.error ? `<span style="color:#D64545">Lần chạy gần nhất lỗi: ${esc(L.error)}</span>` : L.at ? 'Lần chạy gần nhất: ' + filmDay(L.at) : 'Chưa chạy lần nào'}. AI tự chạy 10 phút một lần${c.on ? '' : ' (đang tắt)'}.</span>
        <select class="in" id="gDay" aria-label="Chọn ngày" style="width:auto;margin-left:auto">${r.days.map(x => `<option value="${x}"${x === r.day ? ' selected' : ''}>${x.split('-').reverse().join('/')}</option>`).join('')}</select></div>
      <div class="card"><div style="overflow-x:auto"><table class="tbl"><thead><tr><th style="width:64px">Điểm</th><th>Kịch bản</th><th style="min-width:270px">Tám mặt chấm</th><th style="width:130px"></th></tr></thead><tbody>${r.items.map(x => `<tr><td>${filmScore(Math.round(x.score))}</td>
        <td><div class="name">${esc(x.title)}</div><div>${esc(x.pitch)}</div><div style="margin:4px 0"><span class="tag">${esc(d.mech[x.mech] || '')}</span> <span class="tag">${esc(d.aud[x.aud] || '')}</span></div><details><summary class="sub" style="cursor:pointer">Đọc kịch bản</summary><p style="margin:6px 0"><b>Một ván:</b> ${esc(x.body.loop)}</p><p style="margin:6px 0"><b>Phát triển:</b> ${esc(x.body.grow)}</p><p style="margin:6px 0"><b>Tiêu Xu:</b> ${esc(x.body.xu)}</p></details></td>
        <td>${marks(x.scores)}${x.notes ? `<div class="sub" style="margin-top:6px">${esc(x.notes)}</div>` : ''}</td>
        <td>${x.game ? `<span class="tag ${GAME_ST[x.game]?.[1] || ''}">${GAME_ST[x.game]?.[0] || ''}</span>` : x.score ? `<button class="btn sm" data-mk="${x.id}">Làm game này</button>` : '<span class="sub">Chờ chấm</span>'}</td></tr>`).join('') || '<tr><td colspan="4" class="empty">Chưa có kịch bản nào</td></tr>'}</tbody></table></div></div>`;
    $('#gDay').onchange = (e) => { A.gameD = e.target.value; again(); };
    $$('[data-mk]').forEach(b => { b.onclick = async () => { b.disabled = true; if (await put(`/api/admin/games/scripts/${b.dataset.mk}/make`, {}, 'AI sẽ lập trình game này ở lượt chạy kế tiếp', 'POST')) again(); else b.disabled = false; }; });
    $('#gRun').onclick = async (e) => {
      const b = e.target; b.disabled = true;
      try {
        while (document.body.contains(b)) {
          $('#gRunT').textContent = 'AI đang làm, mỗi bước 1 đến 4 phút. Anh có thể rời trang này.';
          const x = await api('/api/admin/games/run', { method: 'POST' });
          if (x.busy) { toast('AI đang chạy ở lượt khác, anh thử lại sau vài phút', 'err'); break; }
          if (!x.done) { toast('Hiện không còn việc nào cho AI', 'ok'); break; }
        }
        if (document.body.contains(b)) { A.gameD = ''; again(); }
      } catch (er) { fail(er); b.disabled = false; }
    };
    return;
  }

  const LIST = { 'dang-lam': ['moi', 'Hiện không có game nào đang làm'], test: ['test', 'Chưa có game nào chờ duyệt. Game mới vào đây sau khi máy chơi thử qua đủ 5 ván.'], 'hoan-thien': ['sau', 'Duyệt một game ở Game test để phát triển đủ 50 ván'], 'da-ra-mat': ['games', 'Chưa có game nào ra mắt'] }[arg];
  if (LIST) {
    const [r, bad] = await Promise.all([api('/api/admin/games/list?tab=' + LIST[0]), arg === 'dang-lam' ? api('/api/admin/games/list?tab=bo') : null]);
    const card = (x) => { const lv = x.qc.levels || [], ok = lv.filter(l => l.win).length, s = GAME_ST[x.status]; return `<div class="card" data-gid="${x.id}"><div style="display:grid;grid-template-columns:repeat(4,1fr);gap:3px;background:#2B2360;border-radius:14px 14px 0 0;overflow:hidden">${Object.entries(x.shots).slice(0, 4).map(([k, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener"><img src="${esc(u)}" alt="${k === 'home' ? 'Màn mở đầu' : 'Ván ' + k.slice(1)}" loading="lazy" style="width:100%;aspect-ratio:390/844;object-fit:cover;display:block"></a>`).join('')}</div><div class="card-b">
      <div style="display:flex;justify-content:space-between;gap:10px;align-items:start"><div><div class="name" style="font-size:1.1rem">${esc(x.title)}</div><div style="margin-top:4px"><span class="tag ${s[1]}">${s[0]}</span> <span class="tag">${esc(d.aud[x.aud] || '')}</span></div></div>${x.score ? `<div style="text-align:right">${filmScore(Math.round(x.score))}<div class="sub">kịch bản</div></div>` : ''}</div>
      <p style="margin:10px 0">${esc(x.how)}</p>${Object.keys(x.scores).length ? marks(x.scores) : ''}
      <div class="sub" style="margin-top:10px">${lv.length ? `Máy chơi thử: qua ${ok}/${lv.length} ván${x.qc.fix ? `, AI đã sửa ${x.qc.fix} lần` : ''}. ` : ''}${x.qc.smooth != null ? `Độ mượt ${x.qc.smooth} điểm. ` : ''}${x.qc.look ? `AI chấm hình ${x.qc.look} điểm${x.qc.parts ? ': ' + d.look.map(([k, l]) => `${esc(l.toLowerCase())} ${x.qc.parts[k] ?? '—'}`).join(', ') : ''}. ${esc(x.qc.look_note || '')}` : ''}${x.qc.broken?.length ? ` <span style="color:#D64545">Chưa làm theo: ${esc(x.qc.broken.join('; '))}</span>` : ''}</div>
      ${x.play.begins ? `<div class="sub">${filmNum(x.play.who)} người chơi, ${filmNum(x.play.min)} phút, thắng ${filmNum(x.play.wins)}, thua ${filmNum(x.play.loses)}${x.status === 'live' || x.status === 'hidden' ? `, đã tiêu ${filmNum(x.play.xu)} Xu` : ''}</div>` : ''}
      ${x.feedback ? `<div class="sub">Anh dặn: ${esc(x.feedback)}</div>` : ''}${x.error ? `<div class="note warn" style="margin-top:8px">${esc(x.error)}</div>` : ''}
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:12px">${x.url ? `<button class="btn ${x.status === 'test' ? 'sec' : ''} sm" data-ga="play">${icon('play', 14)} Chơi thử</button>` : ''}${x.status === 'test' ? `<button class="btn pri sm" data-ga="approve">${icon('check', 14)} Duyệt, làm hoàn thiện</button>` : ''}${x.status === 'ready' || x.status === 'hidden' ? '<button class="btn pri sm" data-ga="launch">Ra mắt</button>' : ''}${['test', 'ready', 'hidden', 'failed', 'rejected'].includes(x.status) ? '<button class="btn sm" data-ga="revise">Yêu cầu sửa</button>' : ''}${x.status === 'live' ? '<button class="btn sm" data-ga="hide">Ẩn</button>' : ''}${Object.keys(x.prices).length ? '<button class="btn sm" data-ga="prices">Giá Xu</button>' : ''}${['test', 'ready', 'hidden'].includes(x.status) ? '<button class="btn sm" data-ga="reject">Loại</button>' : ''}</div></div></div>`; };
    const grid = (a, e) => `<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,360px),1fr));gap:16px;align-items:start">${a.map(card).join('') || `<div class="empty">${e}</div>`}</div>`;
    P.innerHTML = head + (arg === 'dang-lam' && !d.worker_key ? '<div class="note warn" style="margin-bottom:14px">Máy chơi thử chưa có khoá <code>STUDIO_WORKER_KEY</code> nên game mới sẽ đứng ở bước chờ chơi thử.</div>' : '') + (d.kick_err ? `<div class="note warn" style="margin-bottom:14px">Chưa gọi được máy chơi thử: ${esc(d.kick_err)}. Máy vẫn tự hỏi việc 20 phút một lần.</div>` : '') + grid(r.items, LIST[1]) + (bad?.items.length ? `<h3 style="margin:26px 0 12px">Không đạt và đã loại</h3>${grid(bad.items, '')}` : '');
    const all = r.items.concat(bad?.items || []);
    $$('[data-ga]').forEach(b => { b.onclick = async () => {
      const x = all.find(i => i.id === +b.closest('[data-gid]').dataset.gid), a = b.dataset.ga, url = '/api/admin/games/' + x.id;
      if (a === 'play') return gamePlay(x);
      if (a === 'prices') return gamePrices(x, put, again);
      const body = { action: a };
      if (a === 'approve') { const t = await confirmBox('Duyệt ' + x.title, 'Xưởng phát triển đủ 50 ván, máy chơi thử lại từ đầu. Xong thì game sang mục Hoàn thiện để anh ra mắt.', { okText: 'Duyệt', input: 'Anh muốn thêm gì ở bản hoàn thiện? (không bắt buộc)' }); if (t === null) return; body.feedback = t === true ? '' : t; }
      if (a === 'revise') { const t = await confirmBox('Yêu cầu sửa ' + x.title, 'Anh ghi rõ chỗ chưa ưng. AI sửa, máy chơi thử lại rồi game quay về Game test.', { okText: 'Gửi cho AI', input: 'VD: ván 3 khó quá, xe to hơn một chút…' }); if (t === null) return; body.feedback = t === true ? '' : t; }
      if (a === 'reject') { const t = await confirmBox('Loại ' + x.title, 'Anh chưa ưng chỗ nào? AI đọc lời này để rút kinh nghiệm.', { okText: 'Loại', danger: true, input: 'VD: giống game cũ quá, hình rối…' }); if (t === null) return; body.feedback = t === true ? '' : t; }
      if (a === 'launch' && await confirmBox('Ra mắt ' + x.title, `Game hiện ngay ở xanh24.com/games và tab Tiện ích cho mọi người${c.xu_on && d.xu && Object.keys(x.prices).length ? ', vật phẩm trừ Xu thật' : ''}. Trò chơi điện tử trên mạng cần giấy phép hoặc thông báo phát hành theo Nghị định 147/2024, anh nhớ kiểm tra trước với pháp chế.`, { okText: 'Ra mắt' }) === null) return;
      b.disabled = true; if (await put(url, body, { approve: 'Đã duyệt, xưởng bắt đầu làm bản 50 ván', revise: 'Đã gửi cho AI', reject: 'Đã loại', launch: 'Game đã ra mắt', hide: 'Đã ẩn' }[a])) again(); else b.disabled = false;
    }; });
    return;
  }

  if (arg === 'bai-hoc') {
    const r = await api('/api/admin/games/lessons');
    P.innerHTML = head + `<div class="card" style="margin-bottom:14px"><div class="card-b"><div class="field"><label for="gL">Dặn AI một điều</label><input class="in" id="gL" placeholder="VD: game cho người già luôn để nút thật to"></div><button class="btn pri sm" id="gLa">Thêm</button></div></div>
      <div class="card"><table class="tbl"><thead><tr><th>Bài học đang áp dụng</th><th>Vì sao</th><th></th></tr></thead><tbody>${r.items.map(x => `<tr><td>${esc(x.text)}${d.kpis[x.kpi] ? `<div style="margin-top:4px"><span class="tag">${esc(d.kpis[x.kpi])}${x.base ? `, lúc rút bài: ${filmNum(x.base)}` : ''}</span></div>` : ''}</td><td class="sub">${esc(x.why)}</td><td><button class="btn sm" data-lo="${x.id}">Bỏ</button></td></tr>`).join('') || '<tr><td colspan="3" class="empty">AI bắt buộc rút bài học mỗi sáng trước khi nghĩ game mới, từ lời anh dặn, lỗi máy tìm được và số liệu người chơi</td></tr>'}</tbody></table></div>`;
    $('#gLa').onclick = async () => { if (await put('/api/admin/games/lessons', { text: $('#gL').value }, 'Đã thêm', 'POST')) again(); };
    $$('[data-lo]').forEach(b => { b.onclick = async () => { if (await put('/api/admin/games/lessons/' + b.dataset.lo, undefined, 'Đã bỏ', 'DELETE')) again(); }; });
    return;
  }

  const F = [['ideas', 'Kịch bản mỗi ngày'], ['pick', 'Game chọn làm mỗi ngày'], ['per_week', 'Game hoàn thiện mỗi tuần'], ['growth', 'Mục tiêu mỗi ngày tốt hơn hôm trước (%)'], ['floor', 'Tối thiểu mỗi ngày tốt hơn hôm trước (%)'], ['ai_budget', 'Trần tiền AI mỗi tháng (USD)'], ['min_look', 'Điểm hình tối thiểu để vào Game test'], ['min_smooth', 'Điểm mượt tối thiểu để vào Game test'], ['xu_cap', 'Một người tiêu tối đa trong Games mỗi ngày (Xu)'], ['xu_cap_u18', 'Riêng người dưới 18 tuổi (Xu)']];
  P.innerHTML = head + `<div class="card" style="max-width:720px"><div class="card-b"><label class="check" style="display:flex;gap:8px;margin-bottom:10px"><input type="checkbox" id="c_on"${c.on ? ' checked' : ''}> AI chạy mỗi ngày</label><label class="check" style="display:flex;gap:8px;margin-bottom:16px"><input type="checkbox" id="c_xu_on"${c.xu_on ? ' checked' : ''}> Bán vật phẩm bằng Xu trong game đã ra mắt</label>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0 16px">${F.map(([k, l]) => `<div class="field"><label for="c_${k}">${l}</label><input class="in" type="number" min="0" id="c_${k}" value="${c[k]}"></div>`).join('')}</div>
    <button class="btn pri" id="gSave">Lưu</button><p class="sub" style="margin:14px 0 0">Đã dùng ${usd(d.spent, 2)} tiền AI tháng này. Vật phẩm trừ Xu thưởng trước rồi Xu nạp, không dùng Xu tặng. ${d.xu ? '' : 'Túi Xu đang tắt nên chưa bán được gì. '}${d.worker_key ? '' : 'Thiếu STUDIO_WORKER_KEY nên máy chơi thử chưa chạy. '}${d.kick ? '' : 'Chưa có GITHUB_RENDER_TOKEN: máy chơi thử tự hỏi việc 20 phút một lần.'}</p></div></div>`;
  $('#gSave').onclick = async () => { const b = { on: $('#c_on').checked, xu_on: $('#c_xu_on').checked }; F.forEach(([k]) => { b[k] = +$('#c_' + k).value; }); if (await put('/api/admin/games/cfg', b, 'Đã lưu')) again(); };
};
function gamePlay(x) {
  const full = location.origin + x.url;
  modal(`<div class="mh"><h3>${esc(x.title)}</h3><button class="btn sec icon" data-close aria-label="Đóng">${icon('close', 18)}</button></div><div class="mb" style="display:flex;gap:20px;flex-wrap:wrap;justify-content:center"><iframe src="${esc(x.url)}" title="${esc(x.title)}" style="width:min(100%,320px);height:min(68vh,660px);border:0;border-radius:18px;background:#2B2360"></iframe>
    <div style="flex:1;min-width:200px;max-width:280px"><p style="margin-top:0">Quét mã bằng điện thoại để chơi như khách thật${x.status === 'live' ? '' : '. Đây là bản thử, vật phẩm không trừ Xu. Link dùng được 14 ngày, ai có link cũng mở được'}.</p><div id="gQr" style="width:200px;max-width:100%"></div><a class="btn sm" href="${esc(x.url)}" target="_blank" rel="noopener" style="margin-top:12px">Mở toàn màn hình</a></div></div>`);
  import(/* @vite-ignore */ location.origin + '/js/qr.js').then(q => { if ($('#gQr')) $('#gQr').innerHTML = q.qrSVG(full, { size: 200, margin: 2 }); }).catch(() => { });
}
function gamePrices(x, put, again) {
  modal(`<div class="mh"><h3>Giá Xu · ${esc(x.title)}</h3><button class="btn sec icon" data-close aria-label="Đóng">${icon('close', 18)}</button></div><div class="mb"><p class="sub" style="margin-top:0">100đ = 1 Xu. Giá mới áp dụng ngay cho lượt chơi sau.</p>${Object.entries(x.prices).map(([k, v]) => `<div class="field"><label for="gp_${k}">${k === 'tiep' ? 'Chơi tiếp khi thua' : 'Vật phẩm ' + esc(k)}</label><input class="in" type="number" min="1" max="500" id="gp_${k}" data-gp="${k}" value="${v}"></div>`).join('')}</div><div class="mf"><button class="btn pri" id="gpOk">Lưu giá</button></div>`);
  $('#gpOk').onclick = async () => { const p = {}; $$('[data-gp]').forEach(i => { p[i.dataset.gp] = +i.value; }); if (await put('/api/admin/games/' + x.id, { action: 'prices', prices: p }, 'Đã lưu giá')) { closeModal(); again(); } };
}

// ---------------------------------------------------------------- Xưởng phim AI (server/film_studio.py)
const FILM_TABS = [['', 'KPI'], ['kich-ban', 'Kịch bản'], ['video', 'Video'], ['bo', 'Phim nhiều tập'], ['binh-luan', 'Bình luận'], ['bai-hoc', 'Bài học'], ['cai-dat', 'Cài đặt'], ['ket-noi', 'Kết nối']];
const FILM_CH = { x24: 'X24 Comedy', linh: 'TikTok Linh cá sấu' }, FILM_WHO = { L: 'Linh', M: 'Mai' };
const studioLinks = (a) => a.map(v => `<a href="https://studio.youtube.com/video/${encodeURIComponent(v.yt_id)}/edit" target="_blank" rel="noopener">${esc(v.title)}</a>`).join(', ');
const filmDay = (t) => t ? new Date(t * 1000).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : '';
const filmScore = (s) => `<b style="color:${s >= 80 ? '#1F9D6B' : s >= 65 ? '#B97410' : '#D64545'};font-size:1.25rem">${s || '—'}</b>`;
const filmMeta = (x) => `${x.series ? `<span class="tag violet">${esc(x.series)} · tập ${x.ep_no}</span> ` : ''}${x.genre === 'drama' ? '<span class="tag amber">Hài drama</span> ' : x.genre === 'tam' ? '<span class="tag violet">Tám chuyện xã hội</span> ' + (x.src || []).map(s => `<a class="sub" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`).join(', ') + ' ' : ''}${x.trend ? `<span class="tag" title="${esc(x.trend)}">Xu hướng</span> ` : ''}<span class="tag">${FILM_CH[x.channel] || ''}</span>${x.format === 'long' ? ' <span class="tag blue">Tập dài</span>' : ''}`;
const filmNum = (v, u) => v == null ? '—' : Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + (u === '%' ? '%' : '');
const filmGoal = (g) => {
  const seg = (i) => { const a = g.steps[i - 1] || 0; return Math.max(0, Math.min(100, 100 * (g.now - a) / (g.steps[i] - a))); }, d = (s) => s.split('-').reverse().join('/');
  return `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Mốc nút bạc YouTube</h3><span class="sub">${filmNum(g.subs)} người đăng ký trước ${d(g.by)}, ${g.left >= 0 ? `còn ${g.left} ngày` : 'đã quá hạn'}</span></div><div class="card-b">${g.now == null ? '<p class="sub" style="margin:0">Chưa đọc được số người đăng ký của kênh, máy tự lấy vài giờ một lần.</p>' : `
    <div style="display:grid;grid-template-columns:repeat(${g.steps.length},1fr);gap:6px;margin-bottom:10px">${g.steps.map((s, i) => `<div><div style="height:12px;border-radius:6px;background:#EEF2F7;overflow:hidden"><div style="height:100%;width:${seg(i)}%;background:#1F9D6B"></div></div><div class="sub" style="text-align:right">${filmNum(s)}</div></div>`).join('')}</div>
    <p style="margin:0">Đang có <b>${filmNum(g.now)}</b>. ${g.next ? `Mốc kế tiếp ${filmNum(g.next)}. ` : ''}Để kịp hạn cần thêm <b>${filmNum(g.need)}</b> người mỗi ngày${g.speed == null ? '.' : `, tốc độ gần đây là <b>${filmNum(g.speed)}</b> người mỗi ngày. Giữ tốc độ này thì tới hạn có khoảng ${filmNum(g.forecast)}.`}</p>`}</div></div>`;
};
const filmSite = (items, kinds) => items.map(x => {
  const ST = { new: ['Mai đang đọc', ''], thinking: ['Mai đang đọc', ''], shown: ['Đang hiện', 'green'], hold: ['Chờ anh', 'amber'], skipped: ['Không hiện', ''], hidden: ['Đã ẩn', ''] }[x.status] || ['', ''];
  const yt = x.status !== 'shown' ? '' : { wait: 'Chờ lên YouTube', posting: 'Đang lên YouTube', half: 'Đã lên YouTube, còn thiếu trả lời', done: 'Đã lên YouTube', off: 'Không lên YouTube', error: 'Lỗi lên YouTube' }[x.yt_state] || '';
  return `<div class="card" style="margin-bottom:10px" data-sc="${x.id}"><div class="card-b"><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><b>${esc(x.name)}</b><span class="tag ${ST[1]}">${ST[0]}</span>${x.kind ? `<span class="tag">${esc(kinds[x.kind] || '')}</span>` : ''}${yt ? `<span class="tag">${yt}</span>` : ''}<span class="sub">${filmDay(x.created_at)}</span></div>
    <p style="margin:6px 0">${esc(x.text)}</p><div class="sub"><a href="/films?v=${x.video_id}" target="_blank" rel="noopener">${esc(x.video || 'Xem phim')}</a>${x.note ? ' · ' + esc(x.note) : ''}</div>
    ${x.status === 'shown' ? `<div style="margin:8px 0;padding:8px 12px;border-radius:10px;background:var(--surface-2)"><b>Mai:</b> ${esc(x.reply)}</div><button class="btn sm" data-sa="hide">Ẩn</button>`
      : `<textarea class="in" rows="2" aria-label="Câu trả lời" placeholder="Câu trả lời của Mai" style="margin-top:8px">${esc(x.reply)}</textarea><div style="display:flex;gap:6px;margin-top:8px"><button class="btn pri sm" data-sa="show">Trả lời và hiện</button>${x.status === 'hidden' ? '' : '<button class="btn sm" data-sa="hide">Ẩn</button>'}</div>`}</div></div>`;
}).join('') || '<div class="empty">Chưa có ai bình luận ở Films Xanh24</div>';
async function filmKpi(P, head, c) {
  const k = await api('/api/admin/studio/kpi'), days = k.days, sel = days.find(x => x.day === A.filmK) || days[days.length - 1];
  const i = days.indexOf(sel), prev = days[i - 1], live = sel.day === k.today, vn = (s) => s.slice(8) + '/' + s.slice(5, 7), S = sel.s || {}, ch = k.channel || {}, an = k.analytics;
  const ago = prev?.s?.total != null && S.total != null ? S.total - prev.s.total : null;
  const row = (m) => {
    const v = (sel.m || {})[m.key], t = (sel.t || {})[m.key], s = (S.kpi || {})[m.key], p = live && k.pace[m.key];
    return `<tr><td>${esc(m.name)}</td><td><b>${filmNum(v, m.unit)}</b></td><td class="sub">${filmNum(prev?.m?.[m.key], m.unit)}</td><td>${filmNum(t, m.unit)}${p > 0 && p < 1 ? `<div class="sub">giờ này cần ${filmNum(Math.ceil(t * p), m.unit)}</div>` : ''}</td>
      <td>${s == null ? `<span class="sub">${v == null ? (m.late && !an.granted ? 'cần nối lại YouTube' : m.late ? 'YouTube trả số chậm 2–3 ngày' : 'chưa có số') : 'chưa tới giờ tính'}</span>` : `<div style="display:flex;gap:8px;align-items:center">${kpiBar(s)}<b style="color:${kpiColor(s)}">${s}</b></div>`}</td></tr>`;
  };
  const bars = days.slice(-14);
  P.innerHTML = head + `${an.connected && !an.granted ? `<div class="note warn" style="margin-bottom:14px">Chưa đọc được tỷ lệ xem, người đăng ký mới, lượt tìm kiếm, và Mai chưa trả lời được bình luận. Bật YouTube Analytics API trong Google Cloud, rồi bấm Nối lại kênh ở mục <a href="#/film/ket-noi">Kết nối</a>.</div>` : ''}${an.error ? `<div class="note warn" style="margin-bottom:14px">YouTube Analytics: ${esc(an.error)}</div>` : ''}
    <div class="card" style="margin-bottom:16px"><div class="card-b" style="display:flex;gap:28px;flex-wrap:wrap;align-items:flex-end">
      <div><div class="sub">Điểm KPI ${live ? 'hôm nay, tính tới giờ này' : 'ngày ' + vn(sel.day)}</div><b style="font-size:2.6rem;line-height:1.1;color:${kpiColor(S.total)}">${S.total ?? '—'}</b><span class="sub"> / 100${ago == null ? '' : ` · ${ago >= 0 ? 'hơn' : 'kém'} hôm trước ${Math.abs(ago)} điểm`}</span></div>
      <div style="flex:1;min-width:260px;max-width:620px"><div class="sub" style="margin-bottom:6px">14 ngày gần nhất, bấm vào cột để xem ngày đó</div><div style="display:flex;gap:6px;align-items:flex-end;height:84px">${bars.map(x => `<button data-kd="${x.day}" title="${vn(x.day)}: ${x.s?.total ?? '—'} điểm" aria-label="Ngày ${vn(x.day)}, ${x.s?.total ?? 'chưa có'} điểm" style="flex:1;max-width:44px;border:0;background:none;padding:0;cursor:pointer;display:flex;flex-direction:column;justify-content:flex-end;height:100%"><span style="display:block;height:${Math.max(3, (x.s?.total || 0) * .6)}px;background:${kpiColor(x.s?.total)};border-radius:4px 4px 0 0;opacity:${x === sel ? 1 : .45}"></span><small style="font-size:.7rem;padding-top:3px;font-weight:${x === sel ? 800 : 400}">${vn(x.day)}</small></button>`).join('')}</div></div>
      ${ch.at ? `<div><div class="sub">Kênh YouTube</div><b>${filmNum(ch.subs)}</b> người đăng ký<br><b>${filmNum(ch.views)}</b> lượt xem từ trước tới nay${ch.views90 != null ? `<br><b>${filmNum(ch.views90)}</b> lượt xem 90 ngày` : ''}<div class="sub">Mốc bật kiếm tiền đầu tiên: 500 đăng ký và 3 triệu lượt xem Shorts trong 90 ngày</div></div>` : ''}</div></div>
    ${filmGoal(k.goal)}
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(max(150px,22%),1fr));gap:12px;margin-bottom:16px">${k.pillars.map(p => { const s = (S.pillar || {})[p.key]; return `<div class="card kpi" title="${esc(p.desc)}"><span style="width:100%"><b style="color:${kpiColor(s)}">${s ?? '—'}</b><small>${esc(p.name)}</small>${kpiBar(s)}</span></div>`; }).join('')}</div>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-bottom:16px">
      <div class="card"><div class="card-h"><h3>Lệnh ép hôm nay</h3></div><div class="card-b">${k.weak.length ? `<p class="sub" style="margin:0 0 8px">Lấy từ các KPI thấp nhất, đưa thẳng vào đề bài của biên kịch AI.</p><ol style="margin:0;padding-left:18px">${k.weak.map(w => `<li style="margin-bottom:6px">${esc(w.do)}</li>`).join('')}</ol>` : '<p class="sub" style="margin:0">Có từ ngày thứ hai, khi đã có kết quả của một ngày để so.</p>'}</div></div>
      <div class="card"><div class="card-h"><h3>Máy đã tự làm bù</h3></div><div class="card-b"><table class="tbl"><thead><tr><th>Việc</th><th>Hôm nay</th><th>Hôm qua</th></tr></thead><tbody>${k.push.map(x => `<tr><td>${esc(x.name)}</td><td><b>${x.today}</b></td><td class="sub">${x.yesterday}</td></tr>`).join('')}</tbody></table></div></div>
      <div class="card"><div class="card-h"><h3>Xu hướng hôm nay</h3></div><div class="card-b">${k.trends.map(x => `<div style="margin-bottom:8px"><b>${esc(x.topic)}</b><div class="sub">${esc(x.angle)}</div></div>`).join('') || '<p class="sub" style="margin:0">AI tìm một lần mỗi ngày, trước khi nghĩ ý tưởng.</p>'}</div></div></div>
    <div class="card"><div style="overflow-x:auto"><table class="tbl"><thead><tr><th>KPI</th><th>${live ? 'Hôm nay' : vn(sel.day)}</th><th>Hôm trước</th><th>Mục tiêu</th><th style="min-width:150px">Điểm</th></tr></thead><tbody>${k.pillars.map(p => `<tr><td colspan="5" style="background:var(--surface-2)"><b>${esc(p.name)}</b> <span class="sub">${esc(p.desc)}</span></td></tr>${k.kpis.filter(m => m.pillar === p.key).map(row).join('')}`).join('')}</tbody></table></div></div>
    <p class="sub" style="margin:12px 0 0">Mục tiêu tự đặt mỗi ngày: lượt xem, đăng ký, khách về web phải hơn hôm trước ${k.growth}%. Điểm chất lượng và tỷ lệ có trần nên mỗi ngày phải lấp ${k.growth}% khoảng còn thiếu. Số kịch bản, video theo kế hoạch ở <a href="#/film/cai-dat">Cài đặt</a>.</p>`;
  $$('[data-kd]').forEach(b => { b.onclick = () => { A.filmK = b.dataset.kd; PAGES.film(''); }; });
}
PAGES.film = async (arg = '') => {
  setHead('X24 Comedy · Xưởng phim AI', 'AI nghĩ ý tưởng, viết kịch bản, dựng phim · đăng YouTube · về mục Films của xanh24.com và màn chờ kiosk');
  const P = $('#page'), d = await api('/api/admin/studio');
  if (!d.enabled) { P.innerHTML = `<div class="note warn">Chưa bật xưởng phim. Đặt biến <code>XANH24_STUDIO=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo các bảng <code>film_*</code>), sau đó chạy lại <code>enable_rls.sql</code>.</div>`; return; }
  const c = d.cfg, n = { 'kich-ban': d.scripts.draft, video: d.videos.review, 'bai-hoc': d.lessons_pending }, again = () => PAGES.film(arg);
  const head = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">${FILM_TABS.map(([k, l]) => `<a class="btn sm${k === arg ? ' pri' : ''}" href="#/film${k ? '/' + k : ''}">${l}${n[k] ? ` (${n[k]})` : ''}</a>`).join('')}</div>`;
  const put = async (url, body, msg) => { try { const r = await api(url, { method: 'PUT', body }); if (msg) toast(msg, 'ok'); return r; } catch (e) { fail(e); return null; } };
  const filt = (key, items, cnt) => `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${items.map(([k, l]) => `<button class="btn sm${k === A[key] ? ' pri' : ''}" data-f="${k}">${l}${cnt[k] ? ` (${cnt[k]})` : ''}</button>`).join('')}</div>`;
  const bindF = (key) => $$('[data-f]').forEach(b => { b.onclick = () => { A[key] = b.dataset.f; again(); }; });

  if (arg === '') return filmKpi(P, head, c);

  if (arg === 'kich-ban') {
    A.filmS = A.filmS || 'draft';
    const p = d.progress, r = await api('/api/admin/studio/scripts?status=' + A.filmS);
    const L = p.last || {}, stepTxt = L.error ? `<span style="color:#D64545">Lần chạy gần nhất lỗi: ${esc(L.error)}</span>` : L.at ? `Lần chạy gần nhất: ${filmDay(L.at)}` : 'Chưa chạy lần nào';
    P.innerHTML = head + `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px">
      ${[[`${p.ideas}/${p.ideas_target}`, 'Ý tưởng hôm nay'], [p.scored, 'Đã chấm điểm'], [`${p.written}/${p.written_target}`, 'Kịch bản viết trọn'], [(d.scripts.approved || 0) + (d.scripts.rendering || 0), 'Đang chờ dựng phim'], [`${usd(d.spent, 2)} / ${usd(c.ai_budget, 0)}`, 'Tiền AI viết tháng này']].map(([a, b]) => `<div class="card kpi"><span><b>${a}</b><small>${b}</small></span></div>`).join('')}</div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:14px"><button class="btn sec sm" id="fRun">Viết tiếp ngay</button><span class="sub" id="fRunT">${stepTxt}. AI tự chạy 10 phút một lần${c.on ? '' : ' (đang tắt)'}.</span></div>`
      + filt('filmS', [['draft', 'Chờ duyệt'], ['idea', 'Ý tưởng'], ['approved', 'Đã duyệt, chờ dựng'], ['rendering', 'Đang dựng'], ['rendered', 'Đã dựng'], ['failed', 'Dựng lỗi'], ['rejected', 'Đã loại']], d.scripts)
      + (A.filmS === 'draft' && r.items.length ? `<div style="margin-bottom:12px"><button class="btn pri sm" id="fAll">${icon('check', 14)} Duyệt tất cả kịch bản từ ${c.min_script} điểm</button></div>` : '')
      + `<div class="card"><table class="tbl"><thead><tr><th style="width:64px">Điểm</th><th>Kịch bản</th><th>Nhận xét của AI</th><th style="width:210px"></th></tr></thead><tbody>${r.items.map(x => `<tr><td>${filmScore(x.score)}</td>
        <td><div class="name">${esc(x.title)}</div><div class="sub">${esc(x.logline)}</div><div style="margin-top:4px">${filmMeta(x)}</div>${x.qc?.joke ? `<div class="sub" style="margin-top:4px">Hài ${x.qc.joke} · Mở ${x.qc.hook} · Thoại ${x.qc.talk} · Lật ${x.qc.smart}</div>` : ''}</td>
        <td class="sub">${esc(x.notes)}${x.flags.map(f => `<div style="color:#D64545">⚠ ${esc(f)}</div>`).join('')}${x.error ? `<div style="color:#D64545">${esc(x.error)}</div>` : ''}${x.feedback ? `<div>Anh dặn: ${esc(x.feedback)}</div>` : ''}</td>
        <td style="white-space:nowrap">${x.status === 'idea' ? `<button class="btn sm" data-dev="${x.id}">Viết trọn</button> <button class="btn sm" data-no="${x.id}">Bỏ</button>` : `<button class="btn sm" data-open="${x.id}">Đọc</button>`}${x.status === 'draft' || x.status === 'failed' ? ` <button class="btn pri sm" data-ok="${x.id}">Duyệt</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="4" class="empty">Chưa có kịch bản nào ở mục này</td></tr>'}</tbody></table></div>`;
    bindF('filmS');
    const act = (id, body, msg) => put('/api/admin/studio/scripts/' + id, body, msg).then(x => x && again());
    $$('[data-ok]').forEach(b => { b.onclick = () => act(b.dataset.ok, { action: 'approve' }, 'Đã duyệt, chờ máy dựng phim'); });
    $$('[data-no]').forEach(b => { b.onclick = () => act(b.dataset.no, { action: 'reject' }, 'Đã bỏ'); });
    $$('[data-dev]').forEach(b => { b.onclick = () => { b.disabled = true; b.textContent = 'AI đang viết…'; act(b.dataset.dev, { action: 'develop' }, 'Đã viết xong, xem ở mục Chờ duyệt'); }; });
    $$('[data-open]').forEach(b => { b.onclick = () => filmScript(r.items.find(x => x.id === +b.dataset.open), d.places, again); });
    if ($('#fAll')) $('#fAll').onclick = async () => {
      const ok = r.items.filter(x => x.score >= c.min_script && !x.flags.length);
      if (!ok.length) return toast(`Chưa có kịch bản nào từ ${c.min_script} điểm`, 'err');
      if (await confirmBox('Duyệt ' + ok.length + ' kịch bản', 'Máy sẽ dựng phim lần lượt, mỗi tập khoảng một phút.', { okText: 'Duyệt' }) === null) return;
      try { const x = await api('/api/admin/studio/scripts/bulk', { method: 'POST', body: { ids: ok.map(i => i.id) } }); toast(`Đã duyệt ${x.approved} kịch bản`, 'ok'); again(); } catch (e) { fail(e); }
    };
    $('#fRun').onclick = async (e) => {
      const b = e.target; b.disabled = true;
      try {
        while (document.body.contains(b)) {
          $('#fRunT').textContent = 'AI đang viết, mỗi bước khoảng 1–2 phút. Anh có thể rời trang này.';
          const x = await api('/api/admin/studio/run', { method: 'POST' });
          if (x.busy) { toast('AI đang chạy ở lượt khác, anh thử lại sau vài phút', 'err'); break; }
          if (!x.done) { toast('Hôm nay đã viết đủ', 'ok'); break; }
          if (!document.body.contains(b)) return;
          $('#fRunT').textContent = `Ý tưởng ${x.progress.ideas}/${x.progress.ideas_target}, kịch bản ${x.progress.written}/${x.progress.written_target}…`;
        }
        if (document.body.contains(b)) again();
      } catch (er) { fail(er); b.disabled = false; }
    };
    return;
  }

  if (arg === 'video') {
    A.filmV = A.filmV || 'review';
    const r = await api('/api/admin/studio/videos?status=' + A.filmV);
    P.innerHTML = head + `<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap">${filt('filmV', [['review', 'Chờ duyệt'], ['published', 'Đang công khai'], ['hidden', 'Đang ẩn'], ['rejected', 'Đã loại']], d.videos)}<button class="btn sec sm" id="fAdd" style="height:fit-content">${icon('upload', 14)} Thêm video có sẵn</button></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:16px">${r.items.map(v => `<div class="card" data-vid="${v.id}"><video src="${esc(v.files.v || v.files.h || '')}" ${v.files.poster ? `poster="${esc(v.files.poster)}"` : ''} controls playsinline preload="none" style="width:100%;aspect-ratio:${v.files.v ? '9/16' : '16/9'};background:#0b1712;border-radius:14px 14px 0 0;object-fit:contain;display:block"></video>
        <div class="card-b"><div class="name">${esc(v.title)}</div><div style="margin:4px 0">${filmMeta(v)}</div>
        <div class="sub">${Math.round(v.dur)} giây${v.status === 'published' ? ` · ${v.views} lượt trên web · ${v.yt_views} lượt YouTube` : ''}${v.yt_id ? ` · <a href="https://youtu.be/${esc(v.yt_id)}" target="_blank" rel="noopener">YouTube${v.yt_at * 1000 > Date.now() ? ' (công chiếu ' + filmDay(v.yt_at) + ')' : ''}</a>` : ''}${v.feedback ? '<br>Anh dặn: ' + esc(v.feedback) : ''}</div>
        ${v.files.qc?.look ? `<div class="sub">AI xem hình: ${v.files.qc.look} điểm, nhận diện ${v.files.qc.brand}${v.files.qc.note ? '. ' + esc(v.files.qc.note) : ''}</div>` : ''}
        ${v.yt_error ? `<div class="note warn" style="margin-top:8px">${esc(v.yt_error)} <button class="btn sm" data-va="yt_retry">Thử lại</button></div>` : ''}
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">${v.status !== 'published' ? `<button class="btn pri sm" data-va="approve">${icon('check', 14)} Duyệt & đăng</button>` : '<button class="btn sm" data-va="hide">Ẩn</button>'}${v.status === 'review' ? '<button class="btn sm" data-va="reject">Loại</button>' : ''}<button class="btn sm" data-va="edit">Sửa</button>${v.status === 'published' ? '<button class="btn sm" data-va="tt">Đăng TikTok</button>' : ''}</div></div></div>`).join('') || '<div class="empty">Chưa có video nào ở mục này</div>'}</div>`;
    bindF('filmV');
    $$('[data-va]').forEach(b => { b.onclick = async () => {
      const v = r.items.find(x => x.id === +b.closest('[data-vid]').dataset.vid), a = b.dataset.va, url = '/api/admin/studio/videos/' + v.id;
      if (a === 'edit') return filmVideo(v, again);
      if (a === 'tt') return filmTikTok(v, again, d.tiktok);
      const body = { action: a };
      if (a === 'reject') { const t = await confirmBox('Loại video', 'Anh chưa ưng chỗ nào? AI đọc lời này để rút kinh nghiệm cho các tập sau.', { okText: 'Loại', danger: true, input: 'VD: miếng hài đoán trước được, khẩu hình lệch…' }); if (t === null) return; body.feedback = t; }
      if (await put(url, body, { approve: 'Đã đăng lên xanh24.com' + (d.youtube.connected && c.youtube ? ', YouTube sẽ lên theo lịch' : ''), hide: 'Đã ẩn', reject: 'Đã loại', yt_retry: 'Sẽ thử lại ở lượt chạy kế tiếp' }[a])) again();
    }; });
    $('#fAdd').onclick = () => filmAdd(again);
    return;
  }

  if (arg === 'bo') {
    const r = await api('/api/admin/studio/series');
    P.innerHTML = head + `<p class="sub" style="margin:0 0 12px">AI tự lập một bộ phim có cốt truyện xuyên suốt, mỗi ngày viết tiếp ${c.series_eps} tập, đọc lại các tập trước để giữ mạch. Hết bộ này AI nghĩ bộ mới.</p>` + (r.items.map(s => `<div class="card" style="margin-bottom:14px"><div class="card-h"><h3>${esc(s.title)}</h3><span class="sp" style="flex:1"></span>${s.status === 'active' ? `<button class="btn sm" data-ss="${s.id}" data-to="paused">Tạm dừng</button>` : s.status === 'paused' ? `<button class="btn sm" data-ss="${s.id}" data-to="active">Viết tiếp</button>` : '<span class="tag green">Đã viết hết</span>'}</div><div class="card-b"><p style="margin:0 0 8px">${esc(s.premise)}</p>
      <table class="tbl"><tbody>${s.arc.map((a, i) => `<tr><td style="width:60px">Tập ${i + 1}</td><td><div class="name">${esc(a.script?.title || a.title)}</div><div class="sub">${esc(a.plot)}</div></td><td style="width:140px" class="sub">${{ draft: 'Chờ duyệt', approved: 'Chờ dựng', rendering: 'Đang dựng', rendered: 'Đã dựng', rejected: 'Đã loại', failed: 'Dựng lỗi', idea: 'Đang viết' }[a.script?.status] || 'Chưa viết'}</td></tr>`).join('')}</tbody></table></div></div>`).join('') || '<div class="empty">Chưa có bộ phim nào</div>');
    $$('[data-ss]').forEach(b => { b.onclick = async () => { if (await put('/api/admin/studio/series/' + b.dataset.ss, { status: b.dataset.to }, 'Đã lưu')) again(); }; });
    return;
  }

  if (arg === 'binh-luan') {
    A.filmC = A.filmC ?? '';
    const site = A.filmC === 'site', [r, so] = await Promise.all([api('/api/admin/studio/comments?status=' + A.filmC), api('/api/admin/studio/site-comments')]), wait = so.items.filter(x => x.status === 'hold').length, ST = { new: ['Đang xử lý', ''], posting: ['Đang gửi', ''], replied: ['Đã trả lời', 'green'], hold: ['Chờ anh', 'amber'], skipped: ['Bỏ qua', ''], hidden: ['Đã ẩn', ''], error: ['Lỗi gửi', 'amber'] };
    P.innerHTML = head + `${r.granted ? '' : '<div class="note warn" style="margin-bottom:14px">Mai chưa có quyền đọc và trả lời bình luận. Vào <a href="#/film/ket-noi">Kết nối</a>, bấm Nối lại kênh và cho phép tất cả các mục Google hỏi.</div>'}${r.error ? `<div class="note warn" style="margin-bottom:14px">${esc(r.error)}</div>` : ''}
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px"><button class="btn sec sm" id="cRun"${r.granted ? '' : ' disabled'}>Đọc bình luận ngay</button><span class="sub">${r.at ? 'Lần đọc gần nhất: ' + filmDay(r.at) + '. ' : ''}Mai tự đọc 10 phút một lần${c.cm_on ? (c.cm_auto ? '' : ', câu trả lời chờ anh duyệt') : ' (đang tắt)'}. Bình luận lưu ở đây 30 ngày.</span></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-bottom:16px">
        <div class="card"><div class="card-h"><h3>Mai học được</h3></div><div class="card-b"><p style="margin:0">${r.lessons ? `<b>${r.lessons}</b> bài học từ bình luận đang chờ anh duyệt ở <a href="#/maikpi/bai-hoc">KPI & báo cáo Mai</a>.` : 'Chưa có bài học nào chờ duyệt.'} Câu Mai chưa biết nằm ở <a href="#/mai">Kho dữ liệu trợ lý</a>.</p></div></div>
        <div class="card"><div class="card-h"><h3>Khán giả muốn xem</h3></div><div class="card-b">${r.ideas.length ? `<ul style="margin:0;padding-left:18px">${r.ideas.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="sub" style="margin:0">Ý xin xem trong bình luận sẽ hiện ở đây và được đưa cho biên kịch.</p>'}</div></div></div>`
      + filt('filmC', [['', 'Tất cả'], ['hold', 'Chờ anh'], ['replied', 'Đã trả lời'], ['skipped', 'Bỏ qua'], ['error', 'Lỗi gửi'], ['site', 'Viết ở Films Xanh24']], { ...r.counts, site: so.items.length }) + (wait && !site ? `<div class="note warn" style="margin-bottom:12px">${wait} bình luận viết ở Films Xanh24 đang chờ anh duyệt.</div>` : '')
      + (site ? filmSite(so.items, r.kinds) : r.items.map(x => { const open = ['hold', 'error', 'skipped', 'new'].includes(x.status); return `<div class="card" style="margin-bottom:10px" data-cm="${esc(x.id)}"><div class="card-b">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><b>${esc(x.author)}</b><span class="tag ${ST[x.status]?.[1] || ''}">${ST[x.status]?.[0] || ''}</span>${x.kind ? `<span class="tag">${esc(r.kinds[x.kind] || '')}</span>` : ''}<span class="sub">${filmDay(x.at)}${x.likes ? ` · ${x.likes} thích` : ''}</span></div>
        ${x.prev ? `<div class="sub" style="margin-top:4px">Đáp lại: ${esc(x.prev)}</div>` : ''}<p style="margin:6px 0">${esc(x.text)}</p>
        <div class="sub"><a href="https://www.youtube.com/watch?v=${encodeURIComponent(x.yt_id)}&lc=${encodeURIComponent(x.id)}" target="_blank" rel="noopener">${esc(x.video || 'Xem trên YouTube')}</a>${x.note ? ' · ' + esc(x.note) : ''}</div>
        ${open ? `<textarea class="in" rows="2" aria-label="Câu trả lời" placeholder="Câu trả lời" style="margin-top:8px">${esc(x.reply)}</textarea><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px"><button class="btn pri sm" data-ca="send">Gửi trả lời</button>${x.status !== 'skipped' ? '<button class="btn sm" data-ca="skip">Bỏ qua</button>' : ''}<button class="btn sm" data-ca="hide">Ẩn trên YouTube</button></div>`
          : x.reply ? `<div style="margin-top:8px;padding:8px 12px;border-radius:10px;background:var(--surface-2)"><b>Mai:</b> ${esc(x.reply)}</div>` : ''}</div></div>`; }).join('') || '<div class="empty">Chưa có bình luận nào ở mục này</div>');
    bindF('filmC');
    $('#cRun').onclick = async (e) => { e.target.disabled = true; e.target.textContent = 'Mai đang đọc…'; try { const x = await api('/api/admin/studio/comments/run', { method: 'POST' }); toast(x.busy ? 'Mai đang đọc ở lượt khác' : x.done ? `${x.done.new} bình luận mới, đã trả lời ${x.done.sent}` : 'Không có bình luận mới', 'ok'); } catch (er) { fail(er); } again(); };
    $$('[data-sa]').forEach(b => { b.onclick = async () => { const k = b.closest('[data-sc]'), a = b.dataset.sa; b.disabled = true; if (await put('/api/admin/studio/site-comments/' + k.dataset.sc, { action: a, text: $('textarea', k)?.value }, { show: 'Đã hiện, sẽ lên YouTube ở lượt kế tiếp', hide: 'Đã ẩn, bản trên YouTube được gỡ ở lượt kế tiếp' }[a])) again(); else b.disabled = false; }; });
    $$('[data-ca]').forEach(b => { b.onclick = async () => {
      const k = b.closest('[data-cm]'), a = b.dataset.ca; b.disabled = true;
      if (await put('/api/admin/studio/comments/' + encodeURIComponent(k.dataset.cm), { action: a, text: $('textarea', k)?.value }, { send: 'Đã gửi lên YouTube', skip: 'Đã bỏ qua', hide: 'Đã ẩn, khôi phục được trong YouTube Studio' }[a])) again(); else b.disabled = false;
    }; });
    return;
  }

  if (arg === 'bai-hoc') {
    const r = await api('/api/admin/studio/lessons');
    P.innerHTML = head + `<div class="card" style="margin-bottom:16px"><div class="card-b"><div class="field"><label>Dặn tổ biên kịch AI (áp dụng cho mọi kịch bản sau này)</label><textarea class="in" id="flT" rows="2" placeholder="VD: Linh không bao giờ nói xấu người bán hàng rong."></textarea></div><button class="btn pri sm" id="flAdd">Thêm</button></div></div>
      ${r.items.map(x => `<div class="card" style="margin-bottom:10px"><div class="card-b" style="display:flex;gap:12px;align-items:flex-start"><div style="flex:1">${x.status === 'proposed' ? '<span class="tag amber">Chờ duyệt</span> ' : '<span class="tag green">Đang áp dụng</span> '}<b>${esc(x.text)}</b><div class="sub">${esc(x.why)}${x.day ? ' · ' + esc(x.day.split('-').reverse().join('/')) : ''}</div></div>${x.status === 'proposed' ? `<button class="btn pri sm" data-ls="${x.id}" data-to="active">Áp dụng</button>` : ''}<button class="btn sm" data-ls="${x.id}" data-to="off">Bỏ</button></div></div>`).join('') || '<div class="empty">Chưa có bài học. AI rút bài học mỗi ngày từ lượt xem và các bản anh loại.</div>'}`;
    $('#flAdd').onclick = async () => { try { await api('/api/admin/studio/lessons', { method: 'POST', body: { text: $('#flT').value } }); toast('Đã thêm', 'ok'); again(); } catch (e) { fail(e); } };
    $$('[data-ls]').forEach(b => { b.onclick = async () => { if (await put('/api/admin/studio/lessons/' + b.dataset.ls, { status: b.dataset.to }, 'Đã lưu')) again(); }; });
    return;
  }

  if (arg === 'cai-dat') {
    const num = (k, l) => `<div class="field"><label>${l}</label><input class="in" type="number" min="0" data-c="${k}" value="${esc(c[k])}"></div>`;
    const chk = (k, l) => `<label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:8px 0"><input type="checkbox" data-c="${k}"${c[k] ? ' checked' : ''}> ${l}</label>`;
    const box = (t, b) => `<div class="card"><div class="card-h"><h3>${t}</h3></div><div class="card-b">${b}</div></div>`;
    P.innerHTML = head + `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px">
      ${box('Biên kịch hằng ngày', chk('on', 'AI tự viết mỗi ngày') + num('ideas', 'Số ý tưởng nghĩ ra và chấm điểm') + num('develop', 'Số ý hay nhất được viết trọn kịch bản') + num('linh', 'Trong đó Linh là trung tâm (đăng cả TikTok)') + num('long', 'Trong đó tập dài X24 Comedy (màn ngang)') + num('series_eps', 'Số tập phim nhiều tập') + num('ai_budget', 'Chi tối đa mỗi tháng cho AI viết (USD)'))}
      ${box('Tám chuyện xã hội', num('news', 'Số tập từ tin thật mỗi ngày (0 là tắt)') + '<p class="sub">Lấy tin từ RSS của 7 báo và mục đang được tìm nhiều ở Việt Nam, 3 giờ một lần. Chỉ dùng dữ kiện có ít nhất hai báo nêu, ảnh có giấy phép tự do. Tập có câu không khớp tin sẽ chờ anh duyệt.</p>')}
      ${box('KPI', num('kpi_growth', 'Mục tiêu tăng mỗi ngày so với hôm trước (%)') + num('drama_max', 'Hài drama tối đa mỗi ngày (tăng dần tới số này)'))}
      ${box('Bình luận YouTube', chk('cm_on', 'Mai đọc và trả lời bình luận') + chk('cm_auto', 'Tự đăng câu trả lời (tắt: mọi câu chờ anh duyệt)') + num('cm_per_day', 'Trả lời tối đa mỗi ngày') + '<p class="sub">Khiếu nại, tiền bạc, pháp lý, sức khoẻ luôn chờ anh, kể cả khi bật tự đăng.</p>')}
      ${box('Bình luận ở Films Xanh24', chk('cm_site', 'Cho khách bình luận ở trang Films') + chk('cm_sync', 'Kênh đăng lại bình luận lên YouTube') + num('cm_sync_per_day', 'Đưa lên YouTube tối đa mỗi ngày') + '<p class="sub">Bình luận lên YouTube dưới tên kênh, có ghi tên người viết. Quá nhiều câu do kênh tự đăng dễ bị YouTube coi là spam.</p>')}
      ${box('Duyệt', chk('auto_script', 'Tự duyệt kịch bản') + num('min_script', 'Từ bao nhiêu điểm') + chk('auto_video', 'Tự duyệt và đăng video') + num('min_video', 'Từ bao nhiêu điểm kịch bản') + '<p class="sub">Kịch bản có cảnh báo (từ nhạy cảm, quá dài…) không bao giờ được duyệt tự động. Điểm do giám khảo AI độc lập chấm. Kịch bản dưới chuẩn được viết lại một lần.</p>' + chk('auto_look', 'AI xem 6 khung hình của mỗi video trước khi tự đăng') + num('min_look', 'Giữ lại nếu điểm hình dưới') + chk('auto_lessons', 'Tự áp dụng bài học AI rút ra'))}
      ${box('Phát', chk('youtube', 'Tự đăng YouTube sau khi duyệt') + num('yt_per_day', 'Số video công chiếu mỗi ngày') + num('yt_from', 'Rải đều từ mấy giờ') + num('yt_to', 'Tới mấy giờ') + chk('tiktok', 'Tự gửi bản nháp sang TikTok') + num('tt_per_day', 'Số bản nháp TikTok mỗi ngày (tối đa 5)') + chk('kiosk', 'Chiếu trọn tập phim nhiều người xem trên màn chờ mọi kiosk') + num('kiosk_n', 'Số phim luân phiên') + num('kiosk_gap', 'Cách mấy phút chiếu một phim') + num('kiosk_min_views', 'Từ bao nhiêu lượt xem'))}</div>
      <button class="btn pri" id="fcSave" style="margin-top:16px">${icon('check', 16)} Lưu</button>`;
    $('#fcSave').onclick = async () => { const body = {}; $$('[data-c]').forEach(e => { body[e.dataset.c] = e.type === 'checkbox' ? e.checked : e.value; }); if (await put('/api/admin/studio/cfg', body, 'Đã lưu')) again(); };
    return;
  }

  const y = d.youtube, t = d.tiktok, on = (b) => b ? '<span class="tag green">Đã nối</span>' : '<span class="tag amber">Chưa nối</span>', seen = d.progress.worker_at;
  P.innerHTML = head + `<div class="card" style="margin-bottom:14px"><div class="card-h"><h3>Máy dựng phim</h3>${on(seen && Date.now() / 1000 - seen < 86400)}</div><div class="card-b"><p style="margin:0">${seen ? 'Lần cuối gọi về: ' + filmDay(seen) + '.' : 'Máy dựng chưa gọi về lần nào.'} ${d.kick ? (d.kick_err ? 'Gọi máy dựng ngay khi duyệt: GitHub báo lỗi ' + esc(d.kick_err) + ', kiểm tra lại <code>GITHUB_RENDER_TOKEN</code>.' : 'Duyệt xong là máy dựng chạy ngay.') : 'Chưa có <code>GITHUB_RENDER_TOKEN</code> nên phải chờ lịch của GitHub, có khi trễ vài giờ.'} Máy chạy trên GitHub, cần một khoá bí mật <code>STUDIO_WORKER_KEY</code> (một chuỗi tự đặt) đặt giống hệt nhau ở kho mã GitHub và trên Vercel${d.worker_key ? ' (Vercel: đã có)' : ' (Vercel: chưa có)'}.</p></div></div>
    <div class="card" style="margin-bottom:14px"><div class="card-h"><h3>YouTube</h3>${on(y.connected)}</div><div class="card-b">${y.error ? `<div class="note warn" style="margin-bottom:10px">${esc(y.error)}</div>` : ''}
      ${y.connected ? `<p style="margin:0 0 10px">Đang đăng lên kênh <b>${esc(y.channel)}</b>. Mọi video được gắn nhãn nội dung tạo bằng AI theo quy định của YouTube.</p>${y.note ? `<div class="note" style="margin-bottom:10px">${esc(y.note)}. Máy tự thử lại sau vài giờ.</div>` : ''}${y.comments.kids.length ? `<div class="note warn" style="margin-bottom:10px">YouTube đang xếp ${y.comments.kids.length} video là "dành cho trẻ em" nên khoá bình luận: ${studioLinks(y.comments.kids)}. Mở từng video, xem mục Người xem.</div>` : ''}${y.comments.off.length ? `<div class="note warn" style="margin-bottom:10px">${y.comments.off.length} video đang tắt bình luận: ${studioLinks(y.comments.off)}. Bật trong YouTube Studio, mục Chi tiết, Hiện thêm, Bình luận.</div>` : ''}<button class="btn pri sm" id="ySet">Cấu hình lại kênh chuẩn SEO</button> <button class="btn sm" id="yOff">Ngắt kết nối</button> <button class="btn sm" id="yOn">Nối lại kênh</button>${y.setup.at ? `<p class="sub" style="margin:10px 0 0">Cấu hình lúc ${filmDay(y.setup.at)}: ${esc(y.setup.done.join(', '))}.${y.setup.fail.length ? ` <span style="color:#D64545">Chưa làm được: ${esc(y.setup.fail.join('; '))}</span>` : ''}</p>` : ''}`
      : y.keys ? '<p style="margin:0 0 10px">Đăng nhập bằng tài khoản Google đang quản lý kênh và cho phép quản lý kênh. Nối xong, máy tự đặt mô tả, từ khoá, quốc gia, ảnh bìa và danh sách phát.</p><button class="btn pri sm" id="yOn">Nối kênh YouTube</button>'
      : `<p style="margin:0">Cần tạo OAuth client (loại Web) trong Google Cloud, bật YouTube Data API v3, điền địa chỉ chuyển hướng <code>${esc(y.redirect)}</code>, rồi đặt <code>YOUTUBE_CLIENT_ID</code> và <code>YOUTUBE_CLIENT_SECRET</code> trên Vercel.</p>`}
      <details style="margin-top:12px"><summary style="cursor:pointer;font-weight:600">Xem nội dung cấu hình kênh</summary><p style="white-space:pre-line">${esc(y.descr)}</p><p class="sub">Từ khoá: ${esc(y.keywords.join(', '))}</p><img src="/assets/youtube/banner.jpg" alt="Ảnh bìa kênh" style="width:100%;max-width:560px;border-radius:12px"></details></div></div>
    <div class="card"><div class="card-h"><h3>TikTok</h3>${on(t.connected)}</div><div class="card-b">${t.error ? `<div class="note warn" style="margin-bottom:10px">${esc(t.error)}</div>` : ''}
      ${t.connected ? `<p style="margin:0 0 10px">Đang gửi video sang kênh <b>${esc(t.channel)}</b>. Mỗi video tới hộp thư TikTok dưới dạng bản nháp: mở thông báo trong ứng dụng, dán lời giới thiệu, bật "Nội dung do AI tạo" rồi bấm Đăng. ${t.waiting} bản nháp đang chờ, ${t.posted} video đã đăng.</p><button class="btn sm" id="tOn">Nối lại kênh</button> <button class="btn sm" id="tOff">Ngắt kết nối</button>`
      : t.keys ? '<p style="margin:0 0 10px">Đăng nhập bằng tài khoản TikTok của kênh và cho phép tải video lên.</p><button class="btn pri sm" id="tOn">Nối kênh TikTok</button>'
      : `<p style="margin:0">Tạo ứng dụng ở <a href="https://developers.tiktok.com/apps" target="_blank" rel="noopener">developers.tiktok.com</a> (chế độ Sandbox, sản phẩm Login Kit và Content Posting API), điền địa chỉ chuyển hướng <code>${esc(t.redirect)}</code>, rồi đặt <code>TIKTOK_CLIENT_KEY</code> và <code>TIKTOK_CLIENT_SECRET</code> trên Vercel.</p>`}
      <details style="margin-top:12px"${t.connected ? '' : ' open'}><summary style="cursor:pointer;font-weight:600">Xác minh trang web với TikTok</summary><p class="sub">Khi TikTok đưa tệp xác minh, dán tên tệp hoặc nội dung tệp vào đây.</p><div style="display:flex;gap:8px"><input class="in" id="tVer" value="${esc(t.verify)}" placeholder="tiktok….txt"><button class="btn sm" id="tVerS">Lưu</button></div></details></div></div>`;
  if ($('#tOn')) $('#tOn').onclick = async () => { try { location.href = (await api('/api/admin/studio/tiktok/connect', { method: 'POST' })).url; } catch (e) { fail(e); } };
  if ($('#tOff')) $('#tOff').onclick = async () => { if (await confirmBox('Ngắt TikTok', 'Video mới sẽ không gửi sang TikTok nữa.', { okText: 'Ngắt', danger: true }) === null) return; try { await api('/api/admin/studio/tiktok', { method: 'DELETE' }); again(); } catch (e) { fail(e); } };
  $('#tVerS').onclick = async () => { if (await put('/api/admin/studio/tiktok/verify', { code: $('#tVer').value }, 'Đã lưu mã xác minh')) again(); };
  if ($('#yOn')) $('#yOn').onclick = async () => { try { location.href = (await api('/api/admin/studio/youtube/connect', { method: 'POST' })).url; } catch (e) { fail(e); } };
  if ($('#ySet')) $('#ySet').onclick = async () => { const b = $('#ySet'); b.disabled = true; b.textContent = 'Đang cấu hình…'; try { const x = await api('/api/admin/studio/youtube/setup', { method: 'POST' }); toast(x.fail.length ? 'Đã xong một phần, xem chi tiết bên dưới' : 'Đã cấu hình kênh', x.fail.length ? 'err' : 'ok'); again(); } catch (e) { fail(e); b.disabled = false; b.textContent = 'Cấu hình lại kênh chuẩn SEO'; } };
  if ($('#yOff')) $('#yOff').onclick = async () => { if (await confirmBox('Ngắt YouTube', 'Video mới sẽ không tự lên YouTube nữa.', { okText: 'Ngắt', danger: true }) === null) return; try { await api('/api/admin/studio/youtube', { method: 'DELETE' }); again(); } catch (e) { fail(e); } };
};
function filmScript(x, places, reload) {
  const b = x.body, lock = !['draft', 'approved', 'failed', 'rejected'].includes(x.status);
  modal(`<div class="mh"><h3>${esc(x.title)}</h3><button class="btn sm" data-close>Đóng</button></div><div class="mb">
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px">${filmScore(x.score)} ${filmMeta(x)}</div>
    ${x.flags.map(f => `<div class="note warn" style="margin-bottom:8px">${esc(f)}</div>`).join('')}<p class="sub">${esc(x.notes)}</p>
    <div class="field"><label>Tên tập</label><input class="in" id="sT" value="${esc(x.title)}"${lock ? ' disabled' : ''}></div>
    <div class="field"><label>Bối cảnh chính</label><select class="in" id="sP"${lock ? ' disabled' : ''}>${Object.entries(places).map(([k, l]) => opt(k, l, b.place)).join('')}</select></div>
    ${b.lines.map((l, i) => `<div data-ln="${i}" style="display:grid;grid-template-columns:92px 1fr;gap:10px;margin-bottom:8px;align-items:start"><div><b style="color:${{ L: '#0F7A48', M: '#2563A8' }[l.who] || '#8A5A14'}">${esc(FILM_WHO[l.who] || l.role)}</b>${l.place ? `<div class="sub">${esc(places[l.place] || '')}</div>` : ''}</div><div><textarea class="in" rows="2" data-say${lock ? ' disabled' : ''}>${esc(l.say)}</textarea>${l.card ? `<div class="sub">Bảng hiện cạnh: ${esc([l.card.emoji, l.card.title, ...l.card.items].filter(Boolean).join(' · '))}</div>` : ''}</div></div>`).join('')}
    <div class="field"><label>Mô tả đăng kèm</label><textarea class="in" id="sD" rows="3"${lock ? ' disabled' : ''}>${esc(b.descr)}</textarea></div>
    ${lock ? '' : '<div class="field"><label>Muốn AI viết lại? Ghi điều cần sửa</label><textarea class="in" id="sF" rows="2" placeholder="VD: cú chốt yếu, để Mai trêu lại Linh"></textarea></div>'}</div>
    ${lock ? '' : `<div class="mf"><button class="btn no" id="sNo">Loại</button><button class="btn sec" id="sRe">AI viết lại</button><button class="btn sec" id="sSave">Lưu sửa</button>${x.status === 'approved' ? '' : '<button class="btn pri" id="sOk">Lưu & duyệt</button>'}</div>`}`, { wide: true });
  if (lock) return;
  const url = '/api/admin/studio/scripts/' + x.id, send = (body) => api(url, { method: 'PUT', body });
  const save = () => {
    const lines = b.lines.map((l, i) => { const say = $(`[data-ln="${i}"] [data-say]`).value.trim(); return say === l.say ? l : { ...l, say, cap: say.replace(/([,.!?…])\s+/g, '$1|') }; });
    return send({ action: 'save', title: $('#sT').value, descr: $('#sD').value, place: $('#sP').value, lines });
  };
  const run = (btn, fn, msg) => { $(btn) && ($(btn).onclick = async () => { $$('.mf .btn').forEach(z => { z.disabled = true; }); try { await fn(); closeModal(); toast(msg, 'ok'); reload(); } catch (e) { fail(e); $$('.mf .btn').forEach(z => { z.disabled = false; }); } }); };
  run('#sSave', save, 'Đã lưu');
  run('#sOk', async () => { await save(); await send({ action: 'approve' }); }, 'Đã duyệt, chờ máy dựng phim');
  run('#sNo', () => send({ action: 'reject', feedback: $('#sF').value }), 'Đã loại, AI sẽ rút kinh nghiệm');
  run('#sRe', () => { toast('AI đang viết lại, khoảng 1–2 phút'); return send({ action: 'rewrite', feedback: $('#sF').value }); }, 'AI đã viết lại');
}
function filmVideo(v, reload) {
  modal(`<div class="mh"><h3>Sửa video</h3></div><div class="mb"><div class="field"><label>Tên</label><input class="in" id="vT" value="${esc(v.title)}"></div><div class="field"><label>Mô tả</label><textarea class="in" id="vD" rows="4">${esc(v.descr)}</textarea></div>
    <div class="field"><label>Màn chờ kiosk</label><select class="in" id="vK">${opt('auto', 'Tự chọn theo lượt xem', v.kiosk)}${opt('on', 'Luôn chiếu', v.kiosk)}${opt('off', 'Không chiếu', v.kiosk)}</select></div>
    <div class="field"><label>Link YouTube (nếu đã đăng tay)</label><input class="in" id="vY" value="${esc(v.yt_id ? 'https://youtu.be/' + v.yt_id : '')}"></div></div>
    <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="vS">Lưu</button></div>`);
  $('#vS').onclick = async () => { try { await api('/api/admin/studio/videos/' + v.id, { method: 'PUT', body: { action: 'save', title: $('#vT').value, descr: $('#vD').value, kiosk: $('#vK').value, yt: $('#vY').value } }); closeModal(); toast('Đã lưu', 'ok'); reload(); } catch (e) { fail(e); } };
}
function filmTikTok(v, reload, tt) {
  const st = tt.sent[v.id], ST = { PUBLISH_COMPLETE: 'Đã đăng trên TikTok', FAILED: 'TikTok báo lỗi, gửi lại được', SEND_TO_USER_INBOX: 'Đang nằm trong hộp thư TikTok, chờ bấm Đăng' };
  const cap = `${v.title}\n${v.descr}\n${[...v.tags, 'linhcasau', 'xanh24'].map(t => '#' + t.replace(/\s+/g, '')).join(' ')}`;
  modal(`<div class="mh"><h3>Đăng lên TikTok</h3></div><div class="mb">${tt.connected ? `<div class="note" style="margin-bottom:12px">${st ? ST[st] || 'TikTok đang nhận video' : 'Máy gửi thẳng video vào hộp thư TikTok của kênh, khỏi tải về.'}${!st || st === 'FAILED' ? ' <button class="btn pri sm" id="ttGo">Gửi sang TikTok</button>' : ''}</div>` : ''}<ol style="padding-left:18px;margin:0 0 12px"><li><a href="${esc(v.files.v || v.files.h)}" target="_blank" rel="noopener" download>Tải video về máy</a></li><li>Sao chép lời giới thiệu bên dưới</li><li>Đăng trong ứng dụng TikTok, bật mục "Nội dung do AI tạo"</li><li>Dán link bài đăng vào ô cuối để theo dõi</li></ol>
    <div class="field"><textarea class="in" id="ttC" rows="5" readonly>${esc(cap)}</textarea></div><button class="btn sec sm" id="ttB">Sao chép lời giới thiệu</button><div class="field" style="margin-top:12px"><label>Link bài đăng TikTok</label><input class="in" id="ttU" value="${esc(v.tiktok_url)}" placeholder="https://www.tiktok.com/@…"></div></div>
    <div class="mf"><button class="btn sec" data-close>Đóng</button><button class="btn pri" id="ttS">Lưu link</button></div>`);
  if ($('#ttGo')) $('#ttGo').onclick = async () => { const b = $('#ttGo'); b.disabled = true; b.textContent = 'Đang gửi…'; try { await api('/api/admin/studio/tiktok/send/' + v.id, { method: 'POST' }); closeModal(); toast('Đã gửi, mở thông báo trong ứng dụng TikTok để đăng', 'ok'); reload(); } catch (e) { fail(e); b.disabled = false; b.textContent = 'Gửi sang TikTok'; } };
  $('#ttB').onclick = () => navigator.clipboard.writeText(cap).then(() => toast('Đã sao chép', 'ok')).catch(() => { $('#ttC').select(); });
  $('#ttS').onclick = async () => { try { await api('/api/admin/studio/videos/' + v.id, { method: 'PUT', body: { action: 'save', tiktok_url: $('#ttU').value } }); closeModal(); toast('Đã lưu', 'ok'); reload(); } catch (e) { fail(e); } };
}
async function filmAdd(reload) {
  const [f] = await pickFiles('video/mp4', false); if (!f) return;
  const vd = document.createElement('video'); vd.muted = true; vd.src = URL.createObjectURL(f);
  try {
    await new Promise((ok, no) => { vd.onloadeddata = ok; vd.onerror = () => no(new Error('Không đọc được video này')); });
    vd.currentTime = Math.min(1.5, vd.duration / 3); await new Promise(ok => { vd.onseeked = ok; });
    const cv = document.createElement('canvas'); cv.width = vd.videoWidth; cv.height = vd.videoHeight; cv.getContext('2d').drawImage(vd, 0, 0);
    const jpg = await new Promise(ok => cv.toBlob(ok, 'image/jpeg', 0.85));
    modal(`<div class="mh"><h3>Thêm video có sẵn</h3></div><div class="mb"><div class="field"><label>Tên</label><input class="in" id="aT" value="${esc(f.name.replace(/\.\w+$/, ''))}"></div><div class="field"><label>Mô tả</label><textarea class="in" id="aD" rows="3"></textarea></div></div><div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="aS">Tải lên</button></div>`);
    $('#aS').onclick = async () => { const b = $('#aS'); b.disabled = true; b.textContent = 'Đang tải lên…';
      try { const u = await upload(f, 'video'), po = await upload(new File([jpg], 'bia.jpg', { type: 'image/jpeg' })); await api('/api/admin/studio/videos', { method: 'POST', body: { title: $('#aT').value, descr: $('#aD').value, dur: vd.duration, files: { [vd.videoHeight >= vd.videoWidth ? 'v' : 'h']: u.url, poster: po.url } } }); closeModal(); A.filmV = 'review'; toast('Đã thêm, chờ anh duyệt', 'ok'); reload(); } catch (e) { fail(e); b.disabled = false; b.textContent = 'Tải lên'; } };
  } catch (e) { fail(e); }
}

// ---------------------------------------------------------------- KPI & báo cáo hằng ngày của Mai (server/mai_kpi.py)
const KPI_TABS = [['', 'Tổng quan'], ['bai-hoc', 'Bài học của Mai'], ['cai-dat', 'Mục tiêu & cài đặt']];
const kpiColor = (s) => s == null ? '#9AA4B2' : s >= 90 ? '#1F9D6B' : s >= 60 ? '#E39B2B' : '#D64545';
const kpiVal = (unit, v) => v == null ? '—' : unit === '%' ? v + '%' : unit === 'vnd' ? Number(v).toLocaleString('vi-VN') + 'đ' : unit === 'usd' ? usd(v, 4) : String(v);
const kpiBar = (s) => `<div style="height:8px;border-radius:5px;background:#EEF2F7;overflow:hidden;min-width:80px"><div style="height:100%;width:${s ?? 0}%;background:${kpiColor(s)}"></div></div>`;
const kpiHead = (tab) => `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">${KPI_TABS.map(([k, l]) => `<a class="btn sm${k === tab ? ' pri' : ''}" href="#/maikpi${k ? '/' + k : ''}">${l}</a>`).join('')}</div>`;
const LSTAT = { proposed: '<span class="tag amber">Chờ duyệt</span>', approved: '<span class="tag green">Đang áp dụng</span>', rejected: '<span class="tag red">Đã bỏ</span>', retired: '<span class="tag">Ngừng áp dụng</span>' };
function kpiPillars(meta, sc) {
  return `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px">
    <div class="card kpi"><span><b style="color:${kpiColor(sc.total)};font-size:1.8rem">${sc.total ?? '—'}</b><small>Điểm KPI tổng / 100</small></span></div>
    ${meta.pillars.map(p => { const s = (sc.pillars || {})[p.key]; return `<div class="card kpi" title="${esc(p.desc)}"><span style="width:100%"><b style="color:${kpiColor(s)}">${s ?? '—'}</b><small>${esc(p.name)}</small>${kpiBar(s)}</span></div>`; }).join('')}</div>`;
}
function kpiTable(meta, m, targets, prev) {
  const sc = m.score || {};
  return `<table class="tbl"><thead><tr><th>KPI</th><th>Kết quả</th>${prev ? '<th>Hôm trước</th>' : ''}<th>Mục tiêu</th><th style="width:160px">Điểm</th></tr></thead><tbody>
    ${meta.pillars.map(p => `<tr><td colspan="${prev ? 5 : 4}" style="background:var(--surface-2)"><b>${esc(p.name)}</b> <span class="sub">· ${esc(p.desc)}</span></td></tr>` +
      meta.kpis.filter(k => k.pillar === p.key).map(k => { const s = (sc.kpi || {})[k.key]; return `<tr><td><div class="name">${esc(k.label)}</div><div class="sub">${esc(k.how)}</div></td>
        <td><b>${kpiVal(k.unit, (m.kpi || {})[k.key])}</b></td>${prev ? `<td class="sub">${kpiVal(k.unit, (prev.kpi || {})[k.key])}</td>` : ''}
        <td class="sub">${k.higher ? '≥' : '≤'} ${kpiVal(k.unit, targets[k.key])}</td><td>${s == null ? '<span class="sub">chưa có số liệu</span>' : `<div style="display:flex;gap:8px;align-items:center">${kpiBar(s)}<b>${s}</b></div>`}</td></tr>`; }).join('')).join('')}</tbody></table>`;
}
function lessonRow(x, meta) {
  const kn = x.kind === 'knowledge';
  const kinds = Object.entries(meta.lesson_kinds).filter(([k]) => (k === 'knowledge') === kn);
  return `<div class="card" style="margin-bottom:10px" data-lid="${x.id}"><div class="card-b">
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px">${LSTAT[x.status] || ''}
      ${kn ? '<span class="tag blue">Kiến thức (hỏi–đáp)</span>' : `<select class="in" data-lk style="width:auto;height:32px">${kinds.map(([k, l]) => opt(k, l, x.kind)).join('')}</select>
      <select class="in" data-ls style="width:auto;height:32px">${Object.entries(meta.scopes).map(([k, l]) => opt(k, l, x.scope)).join('')}</select>`}
      <span class="sub">${esc(x.day || '')}${x.updated_by ? ' · ' + esc(x.updated_by) : ''}</span></div>
    ${kn ? `<div class="field"><label>Câu hỏi</label><input class="in" data-lq value="${esc(x.q)}"></div><div class="field"><label>Câu trả lời (Mai sẽ dùng nguyên văn; kiểm tra đúng sai trước khi duyệt)</label><textarea class="in" data-la rows="3">${esc(x.a)}</textarea></div>`
      : `<textarea class="in" data-lt rows="2">${esc(x.text)}</textarea>`}
    ${x.why ? `<div class="sub" style="margin:6px 0">Lý do: ${esc(x.why)}</div>` : ''}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
      ${x.status !== 'approved' ? `<button class="btn pri sm" data-lact="approved">${icon('check', 14)} Duyệt${kn ? ' vào kho Dữ liệu chung' : ' & áp dụng cho Mai'}</button>` : `<button class="btn sm" data-lact="save">Lưu sửa đổi</button><button class="btn sm" data-lact="retired">Ngừng áp dụng</button>`}
      ${x.status === 'proposed' ? '<button class="btn sm" data-lact="rejected">Bỏ</button>' : ''}${x.status === 'rejected' || x.status === 'retired' ? '<button class="btn sm" data-lact="proposed">Đưa về chờ duyệt</button>' : ''}</div></div></div>`;
}
function bindLessons(root, reload) {
  $$('[data-lid]', root).forEach(card => {
    $$('[data-lact]', card).forEach(b => { b.onclick = async () => {
      const body = {}; const v = (s) => $(s, card)?.value;
      if ($('[data-lt]', card)) body.text = v('[data-lt]');
      if ($('[data-lk]', card)) body.kind = v('[data-lk]');
      if ($('[data-ls]', card)) body.scope = v('[data-ls]');
      if ($('[data-lq]', card)) { body.q = v('[data-lq]'); body.a = v('[data-la]'); }
      if (b.dataset.lact !== 'save') body.status = b.dataset.lact;
      try { await api('/api/admin/mai/kpi/lessons/' + card.dataset.lid, { method: 'PUT', body }); toast(b.dataset.lact === 'approved' ? 'Đã duyệt, Mai áp dụng từ câu hỏi kế tiếp' : 'Đã lưu', 'ok'); reload(); } catch (e) { fail(e); }
    }; });
  });
}
PAGES.maikpi = async (arg = '') => {
  setHead('KPI & báo cáo của Mai', 'Đo hằng ngày: học hỏi, chăm sóc, gần gũi, bán hàng, hiệu quả kinh tế · bài học đã duyệt được nạp vào Mai');
  const P = $('#page');
  P.innerHTML = '<div class="empty">Đang tải số liệu (lần đầu trong ngày Mai lập báo cáo hôm qua, có thể mất ~1 phút)…</div>';
  const d = await api('/api/admin/mai/kpi');
  const meta = d.meta, T = d.cfg.targets;
  const off = d.enabled ? '' : `<div class="note warn" style="margin-bottom:16px">Chưa bật lưu báo cáo và bài học. Đặt biến <code>XANH24_MAI_KPI=1</code> trên Vercel rồi triển khai lại
    (máy chủ tự tạo bảng <code>mai_reports</code>, <code>mai_lessons</code>, xem <code>server/migrations_main/0015_mai_kpi.sql</code>), sau đó chạy lại <code>enable_rls.sql</code>. Số liệu trực tiếp của hôm nay vẫn xem được bên dưới.</div>`;
  if (/^\d{4}-\d{2}-\d{2}$/.test(arg)) return kpiReport(arg, d);
  if (arg === 'bai-hoc') {
    if (!d.enabled) { P.innerHTML = kpiHead(arg) + off; return; }
    const st = A.kpiLs || 'approved';
    const r = await api('/api/admin/mai/kpi/lessons' + (st === 'all' ? '' : '?status=' + st));
    P.innerHTML = kpiHead(arg) + `<div class="grid" style="grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:16px">
      <div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${[['approved', 'Đang áp dụng'], ['proposed', 'Chờ duyệt'], ['retired', 'Ngừng áp dụng'], ['rejected', 'Đã bỏ'], ['all', 'Tất cả']].map(([k, l]) => `<button class="btn sm${k === st ? ' pri' : ''}" data-lf="${k}">${l}${d.lessons?.[k] ? ` (${d.lessons[k]})` : ''}</button>`).join('')}</div>
        ${(r.items || []).map(x => lessonRow(x, meta)).join('') || '<div class="empty">Chưa có bài học nào</div>'}</div>
      <div><div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Thêm bài học</h3></div><div class="card-b">
        <div class="row2"><div class="field"><label>Loại</label><select class="in" id="nlK">${Object.entries(meta.lesson_kinds).map(([k, l]) => opt(k, l, 'care')).join('')}</select></div>
        <div class="field"><label>Áp dụng cho</label><select class="in" id="nlS">${Object.entries(meta.scopes).map(([k, l]) => opt(k, l, 'all')).join('')}</select></div></div>
        <div id="nlBody"></div><button class="btn pri" id="nlAdd">${icon('check', 16)} Thêm & áp dụng</button></div></div>
        <div class="card"><div class="card-h"><h3>Mai đang nhận được</h3></div><div class="card-b"><p class="muted" style="margin:0 0 8px">Khối chữ này được thêm vào cuối hướng dẫn của Mai (tối đa 20 bài học mới nhất mỗi nơi).</p>
          <b>Web/app</b><pre style="white-space:pre-wrap;font-size:.8rem;background:var(--surface-2);padding:10px;border-radius:8px">${esc(r.prompt_web || '(chưa có)')}</pre>
          <b>Kiosk toà nhà</b><pre style="white-space:pre-wrap;font-size:.8rem;background:var(--surface-2);padding:10px;border-radius:8px">${esc(r.prompt_kiosk || '(chưa có)')}</pre></div></div></div></div>`;
    $$('[data-lf]').forEach(b => { b.onclick = () => { A.kpiLs = b.dataset.lf; PAGES.maikpi('bai-hoc'); }; });
    const nlBody = () => { $('#nlBody').innerHTML = $('#nlK').value === 'knowledge' ? '<div class="field"><label>Câu hỏi</label><input class="in" id="nlQ"></div><div class="field"><label>Câu trả lời</label><textarea class="in" id="nlA" rows="3"></textarea></div>'
      : '<div class="field"><label>Lời dặn cho Mai (cụ thể, làm được ngay)</label><textarea class="in" id="nlT" rows="3" placeholder="VD: Khi khách hỏi đi Sa Pa, gợi ý mùa đẹp và một tour 2 ngày của đối tác."></textarea></div>'; };
    $('#nlK').onchange = nlBody; nlBody();
    $('#nlAdd').onclick = async () => { const k = $('#nlK').value; const body = { kind: k, scope: $('#nlS').value, text: $('#nlT')?.value, q: $('#nlQ')?.value, a: $('#nlA')?.value };
      try { await api('/api/admin/mai/kpi/lessons', { method: 'POST', body }); toast('Đã thêm', 'ok'); PAGES.maikpi('bai-hoc'); } catch (e) { fail(e); } };
    bindLessons(P, () => PAGES.maikpi('bai-hoc'));
    return;
  }
  if (arg === 'cai-dat') {
    P.innerHTML = kpiHead(arg) + off + `<div class="card"><div class="card-h"><h3>Mục tiêu KPI mỗi ngày</h3></div><div class="card-b">
      <p class="muted" style="margin:0 0 10px">Điểm mỗi KPI = kết quả so với mục tiêu (tối đa 100). Nâng mục tiêu dần khi Mai đạt đều để luôn có áp lực tiến bộ.</p>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px">${meta.kpis.map(k => `<div class="field"><label>${esc(k.label)} (${k.higher ? 'tối thiểu' : 'tối đa'}${k.unit === '%' ? ', %' : k.unit === 'vnd' ? ', đồng' : k.unit === 'usd' ? ', USD' : ''})</label><input class="in" type="number" min="0" step="any" data-kt="${k.key}" value="${esc(T[k.key])}"></div>`).join('')}</div>
      <div class="field"><label>Email nhận thông báo khi có báo cáo mới (tối đa 5, cách nhau dấu phẩy)</label><input class="in" id="kMail" value="${esc((d.cfg.emails || []).join(', '))}"></div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0"><input type="checkbox" id="kAi"${d.cfg.ai ? ' checked' : ''}> AI viết phân tích, bài học và kiến thức đề xuất (tắt: chỉ có số liệu)</label>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0 14px"><input type="checkbox" id="kAuto"${d.cfg.auto_lessons ? ' checked' : ''}> Tự áp dụng bài học AI đề xuất, không chờ duyệt (kiến thức hỏi–đáp vẫn luôn chờ duyệt)</label>
      <button class="btn pri" id="kSave">${icon('check', 16)} Lưu</button>
      <p class="sub" style="margin:10px 0 0">Báo cáo hôm qua tự lập khi cron <code>/api/public/mai/kpi/cron</code> (hoặc <code>/api/public/mai/cron</code>) chạy, hoặc khi mở trang này. Vercel Schedules tự gọi lúc 6:00 sáng (giờ Hà Nội) mỗi ngày (lịch <code>mai-kpi-daily</code> trong <code>vercel.json</code>).</p></div></div>`;
    $('#kSave').onclick = async () => { const targets = {}; $$('[data-kt]').forEach(el => { if (el.value !== '') targets[el.dataset.kt] = +el.value; });
      try { await api('/api/admin/mai/kpi/cfg', { method: 'PUT', body: { targets, emails: $('#kMail').value, ai: $('#kAi').checked, auto_lessons: $('#kAuto').checked } }); toast('Đã lưu', 'ok'); PAGES.maikpi('cai-dat'); } catch (e) { fail(e); } };
    return;
  }
  const rs = d.reports || [];
  const pend = d.lessons?.proposed || 0;
  P.innerHTML = kpiHead('') + off + (d.auto_error ? `<div class="note warn" style="margin-bottom:16px">Chưa lập được báo cáo hôm qua: ${esc(d.auto_error)}</div>` : '')
    + (pend ? `<div class="note" style="margin-bottom:16px"><b>${pend} bài học / kiến thức đang chờ duyệt.</b> Mở báo cáo ngày để xem và duyệt, hoặc vào <a href="#/maikpi/bai-hoc" data-kpip>Bài học của Mai</a>.</div>` : '')
    + `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Hôm nay (trực tiếp, tính đến giờ)</h3><span class="sub">${esc(d.today.day)} · ${d.today.raw.questions} câu hỏi · ${d.today.raw.conversations} cuộc trò chuyện</span></div><div class="card-b">${kpiPillars(meta, d.today.score)}
      <details><summary style="cursor:pointer;font-weight:600">Xem 15 KPI hôm nay</summary><div style="margin-top:10px">${kpiTable(meta, d.today, T)}</div></details></div></div>
    <div class="card"><div class="card-h"><h3>Báo cáo hằng ngày</h3></div><div class="card-b" style="overflow:auto">
      ${rs.length ? `<table class="tbl"><thead><tr><th>Ngày</th><th>Điểm</th>${meta.pillars.map(p => `<th>${esc(p.name)}</th>`).join('')}<th>Câu hỏi</th><th>Doanh thu qua Mai</th><th>👍 / 👎</th><th>Trạng thái</th></tr></thead><tbody>
      ${rs.map(r => `<tr style="cursor:pointer" data-kday="${r.day}"><td><b>${esc(r.day)}</b><div class="sub" style="max-width:340px">${esc(r.summary)}</div></td>
        <td><b style="color:${kpiColor(r.score)};font-size:1.2rem">${r.score}</b></td>${meta.pillars.map(p => `<td style="color:${kpiColor(r.pillars[p.key])};font-weight:700">${r.pillars[p.key] ?? '—'}</td>`).join('')}
        <td>${r.raw.questions ?? 0}</td><td>${kpiVal('vnd', r.kpi.revenue_vnd)}</td><td>${r.raw.fb_up ?? 0} / ${r.raw.fb_down ?? 0}</td>
        <td>${r.status === 'reviewed' ? `<span class="tag green">Đã xem</span><div class="sub">${esc(r.reviewed_by)}</div>` : '<span class="tag amber">Chờ xem</span>'}</td></tr>`).join('')}</tbody></table>`
      : `<div class="empty">${d.enabled ? 'Chưa có báo cáo nào' : 'Bật XANH24_MAI_KPI để lưu báo cáo hằng ngày'}</div>`}</div></div>`;  $$('[data-kday]').forEach(tr => { tr.onclick = () => { location.hash = '#/maikpi/' + tr.dataset.kday; }; });
  $('[data-kpip]')?.addEventListener('click', () => { A.kpiLs = 'proposed'; });
};
async function kpiReport(day, d) {
  const P = $('#page'), meta = d.meta;
  const r = await api('/api/admin/mai/kpi/report/' + day);
  const rep = r.report, b = rep.body || {}, m = rep.metrics || {}, sc = m.score || {};
  const ls = r.lessons || [];
  setHead('Báo cáo của Mai · ' + day, `Điểm KPI ${rep.score}/100 · ${rep.status === 'reviewed' ? 'đã xem bởi ' + (rep.reviewed_by || '') : 'chờ xem'}${rep.model ? ' · viết bởi ' + rep.model : ''}`,
    `<a class="btn sec" href="#/maikpi">← Tổng quan</a><button class="btn sec" id="rpBuild">Lập lại báo cáo</button>`);
  const raw = m.raw || {};
  P.innerHTML = kpiPillars(meta, sc) + (b.ai_error ? `<div class="note warn" style="margin-bottom:16px">AI chưa viết được phân tích (${esc(b.ai_error)}); báo cáo chỉ có số liệu.</div>` : '')
    + `<div class="grid" style="grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:16px;margin-bottom:16px">
      <div class="card"><div class="card-h"><h3>Báo cáo kinh doanh</h3></div><div class="card-b">
        <div class="field"><label>Tóm tắt</label><textarea class="in" id="rpSum" rows="5">${esc(b.summary || '')}</textarea></div>
        ${(b.wins || []).length ? `<b>Điểm làm tốt</b><ul style="margin:6px 0 12px">${b.wins.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
        <b>Vấn đề cần rút kinh nghiệm</b>${(b.issues || []).map(i => `<div style="border-left:3px solid #E39B2B;padding:6px 10px;margin:8px 0;background:var(--surface-2);border-radius:6px"><b>${esc(i.title)}</b><div class="sub">${esc(i.detail)}</div>${i.example ? `<div class="sub"><i>“${esc(i.example)}”</i></div>` : ''}</div>`).join('') || '<div class="sub" style="margin:6px 0">Không có</div>'}
        <div class="field" style="margin-top:10px"><label>Việc ưu tiên ngày mai</label><textarea class="in" id="rpFocus" rows="2">${esc(b.focus || '')}</textarea></div>
        <div class="field"><label>Ghi chú của quản trị viên</label><textarea class="in" id="rpNote" rows="2">${esc(rep.note || '')}</textarea></div>
        <div style="display:flex;gap:8px"><button class="btn" id="rpSave">Lưu</button><button class="btn pri" id="rpOk">${icon('check', 16)} Lưu & đánh dấu đã xem</button></div></div></div>
      <div class="card"><div class="card-h"><h3>Số liệu trong ngày</h3></div><div class="card-b"><table class="tbl"><tbody>
        ${[['Câu hỏi ghi lại (web + kiosk mang sang điện thoại)', raw.questions], ['Lượt Mai kiosk gọi AI', raw.kiosk_ai_calls], ['Cuộc trò chuyện', raw.conversations], ['Tài khoản / quay lại', `${raw.accounts ?? 0} / ${raw.returning_accounts ?? 0}`],
           ['Chưa có dữ liệu / từ chối / lỗi', `${raw.unknown ?? 0} / ${raw.refused ?? 0} / ${raw.errors ?? 0}`], ['👍 / 👎', `${raw.fb_up ?? 0} / ${raw.fb_down ?? 0}`],
           ['Bấm sang nơi bán', `${raw.out_clicks ?? 0}${(raw.out_hosts || []).length ? ` (${raw.out_hosts.slice(0, 4).map(h => `${esc(h[0])} ${Number(h[1]) || 0}`).join(', ')})` : ''}`], ['Thẻ bán hàng hiện / bấm', `${raw.offers ?? 0} / ${raw.offer_clicks ?? 0}`], ['Thẻ quảng cáo Go! hiện / bấm', `${raw.go_ad_shown ?? 0} / ${raw.go_ad_clicks ?? 0}`],
           ['Đơn Go! từ Mai / đã trả', `${raw.mai_orders ?? 0} / ${raw.mai_orders_paid ?? 0}${raw.orders_on ? '' : ' (chưa nối CSDL đối tác)'}`], ['Tiền đơn Go! từ Mai', kpiVal('vnd', raw.mai_orders_vnd)],
           ['Nạp Xu Go!', `${raw.topups ?? 0} đơn · ${kpiVal('vnd', raw.topup_vnd)}`], ['Mời Mai nước', `${raw.gifts ?? 0} lượt · ${raw.gift_xu ?? 0} Xu`],
           ['Chi phí AI của Mai', usd(raw.ai_usd, 3)], ['Dùng lại kho hỏi–đáp', raw.cache_hits], ['Kiến thức mới / câu chờ đã giải', `${raw.answers_added ?? 0} / ${raw.unanswered_closed ?? 0}`]]
          .map(([k, v]) => `<tr><td class="sub">${k}</td><td><b>${v ?? 0}</b></td></tr>`).join('')}</tbody></table>
        ${(m.top_unanswered || []).length ? `<b style="display:block;margin-top:12px">Khách hỏi mà Mai chưa trả lời được</b><ul style="margin:6px 0">${m.top_unanswered.map(x => `<li>${esc(x.question)} <span class="sub">(${x.hits} lượt)</span></li>`).join('')}</ul><a class="btn sm" href="#/mai">Mở Kho dữ liệu trợ lý</a>` : ''}</div></div></div>
    <div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Bài học & kiến thức đề xuất (${ls.length})</h3></div><div class="card-b">
      <p class="muted" style="margin:0 0 10px">Sửa chữ cho đúng ý rồi bấm Duyệt: bài học vào hướng dẫn của Mai từ câu hỏi kế tiếp; kiến thức vào kho Dữ liệu chung.</p>
      ${ls.map(x => lessonRow(x, meta)).join('') || '<div class="empty">Không có đề xuất</div>'}</div></div>
    <div class="card"><div class="card-h"><h3>15 KPI so với mục tiêu</h3></div><div class="card-b" style="overflow:auto">${kpiTable(meta, m, d.cfg.targets, r.prev)}</div></div>`;
  const save = async (status) => { try { await api('/api/admin/mai/kpi/report/' + day, { method: 'PUT', body: { summary: $('#rpSum').value, focus: $('#rpFocus').value, note: $('#rpNote').value, ...(status ? { status } : {}) } }); toast('Đã lưu', 'ok'); kpiReport(day, d); } catch (e) { fail(e); } };
  $('#rpSave').onclick = () => save();
  $('#rpOk').onclick = () => save('reviewed');
  $('#rpBuild').onclick = async () => { if (await confirmBox('Lập lại báo cáo', 'Tính lại số liệu và để AI viết lại. Đề xuất chưa duyệt của ngày này sẽ được thay; bài học đã duyệt giữ nguyên.', { okText: 'Lập lại' }) === null) return;
    $('#rpBuild').disabled = true; toast('Đang lập lại báo cáo…'); try { await api('/api/admin/mai/kpi/report/' + day + '/build', { method: 'POST' }); kpiReport(day, d); } catch (e) { fail(e); $('#rpBuild').disabled = false; } };
  bindLessons(P, () => kpiReport(day, d));
}

// ---------------------------------------------------------------- Túi Xu Go! (Xu là điểm thưởng nội bộ, KHÔNG phải tiền)
const XU_ALERT = { balance_mismatch: 'Số dư lệch sổ cái', topup_mismatch: 'Đơn nạp lệch số Xu', topup_unpaid_credit: 'Cộng Xu cho đơn chưa thanh toán', topup_orphan: 'Dòng nạp không có đơn', voucher_stuck: 'Voucher kẹt ở Đang dùng', sepay_unsettled: 'Tiền về, đơn chưa ghi nhận', sepay_amount: 'Tiền về khác giá đơn', sepay_double: 'Nhận tiền nhiều lần', sepay_unknown: 'Tiền về không rõ đơn', sepay_missing: 'SePay không có giao dịch', manual_paid: 'Xác nhận tay, cần so sao kê', sepay_down: 'Không đọc được SePay' };
const XU_BUCKET = { qua: 'Xu tặng', thuong: 'Xu thưởng', mua: 'Xu mua' };
const XU_KIND = { welcome: 'Quà chào mừng', earn: 'Mai tặng', gift: 'Tặng quà Mai', redeem: 'Đổi voucher', game: 'Vật phẩm game', topup: 'Nạp Xu', adjust: 'Điều chỉnh tay', refund: 'Hoàn Xu', expire: 'Hết hạn' };
const vndF = (n) => Number(n || 0).toLocaleString('vi-VN') + 'đ';
PAGES.xu = async (tab = 'tong') => {
  setHead('Quản lý tài chính', 'Túi Xu “Xanh24 Go!”: Xu tặng / Xu thưởng / Xu mua (100đ = 1 Xu Go!), nạp Xu, sổ cái, đối soát');
  const P = $('#page');
  let d;
  try { d = await api('/api/admin/xu/overview'); } catch (e) {
    P.innerHTML = `<div class="note warn">${esc(e.message)}. Để bật: đặt biến <code>XANH24_XU=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo các bảng <code>xu_*</code>, xem <code>server/migrations_main/0012_tui_xu.sql</code>), sau đó chạy lại <code>enable_rls.sql</code>.</div>`;
    return;
  }
  const TABS = [['tong', 'Tổng quan'], ['tk', 'Ví khách'], ['nap', 'Nạp Xu'], ['socai', 'Sổ cái'], ['doisoat', 'Đối soát'], ['quay', 'Quầy voucher'], ['danhmuc', 'Mời Mai & voucher'], ['caidat', 'Cài đặt']];
  const st = d.stats || {}, c = d.cfg || {}, fin = d.finance || { flows: {} }, bank = c.bank || {};
  const head = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px">${TABS.map(([k, l]) => `<a class="btn sm${k === tab ? ' pri' : ''}" href="#/xu/${k}">${l}${k === 'doisoat' && d.alerts.length ? ` (${d.alerts.length})` : ''}</a>`).join('')}</div>`;
  const chanTxt = d.pay_channel === 'vnpayqr' ? 'QR VNPAY điểm thu' : d.pay_channel === 'bank' ? `QR chuyển khoản ${esc(bank.bank_name)} ***${esc(String(bank.account_no || '').slice(-4))}` : 'chưa có (nhập tài khoản ngân hàng ở tab Cài đặt)';
  const flowRows = () => { const out = []; for (const b of ['qua', 'thuong', 'mua']) { const f = fin.flows[b] || {}; const ks = Object.keys(f);
      if (!ks.length) { out.push(`<tr><td><b>${XU_BUCKET[b]}</b></td><td colspan="4" class="sub">Chưa có giao dịch</td></tr>`); continue; }
      ks.forEach((k, i) => { const r = f[k]; out.push(`<tr><td>${i ? '' : `<b>${XU_BUCKET[b]}</b>`}</td><td>${esc(XU_KIND[k] || k)}</td><td style="color:var(--green)">${r.plus_d ? '+' + r.plus_d.toLocaleString('vi-VN') : ''}${r.minus_d ? ` <span style="color:#D64545">−${r.minus_d.toLocaleString('vi-VN')}</span>` : ''}</td><td>${r.plus ? '+' + r.plus.toLocaleString('vi-VN') : ''}${r.minus ? ` <span style="color:#D64545">−${r.minus.toLocaleString('vi-VN')}</span>` : ''}</td></tr>`); }); }
    return out.join(''); };
  const body = {
    tong: () => `<div class="grid g4" style="margin-bottom:16px">
        <div class="card kpi"><span class="ki" style="background:#FFF0F3;color:#C23A5B">${icon('star')}</span><span><b>${Number(st.xu_qua || 0).toLocaleString('vi-VN')}</b><small>Xu tặng khách đang giữ (chỉ mời Mai)</small></span></div>
        <div class="card kpi"><span class="ki" style="background:#E9F8F1;color:var(--green)">${icon('star')}</span><span><b>${Number(st.xu_thuong || 0).toLocaleString('vi-VN')}</b><small>Xu thưởng đang có · hôm nay Mai tặng ${st.earned_today}</small></span></div>
        <div class="card kpi"><span class="ki" style="background:#EFE9FF;color:var(--violet)">${icon('star')}</span><span><b>${Number(st.xu_mua || 0).toLocaleString('vi-VN')}</b><small>Xu mua chưa dùng ≈ ${vndF(fin.liability_vnd)} phải phục vụ</small></span></div>
        <div class="card kpi"><span class="ki" style="background:#FFF5E6;color:#A8640F">${icon('chart')}</span><span><b>${vndF(fin.topup_paid_vnd_d)}</b><small>Tiền nạp Xu ${fin.days} ngày (${fin.topup_paid_n_d} đơn) · tổng ${vndF(fin.topup_paid_vnd)}</small></span></div></div>
      <div class="grid g2" style="margin-bottom:16px">
        <div class="card"><div class="card-h"><h3>Quà chào mừng ${Number(c.welcome_xu || 0).toLocaleString('vi-VN')} Xu tặng</h3></div><div class="card-b">
          <p class="muted" style="margin:0 0 8px">Mỗi tài khoản mới đăng ký tự nhận ${Number(c.welcome_xu || 0).toLocaleString('vi-VN')} Xu tặng, <b>chỉ dùng để mời Mai cốc nước</b> (không đổi voucher, không mua hàng; mời bằng Xu tặng thì Mai không tặng lại Xu thưởng). Đổi số Xu ở tab Cài đặt (0 = tắt).</p>
          <p style="margin:0 0 10px"><b>${st.welcome_accounts}</b> tài khoản đã nhận · <b>${st.welcome_missing}</b> tài khoản người dùng cũ chưa nhận</p>
          ${st.welcome_missing && c.welcome_xu ? `<button class="btn pri sm" id="xBack">Tặng bù cho ${st.welcome_missing} tài khoản cũ</button>` : ''}</div></div>
        <div class="card"><div class="card-h"><h3>Nạp Xu</h3><a class="btn sm" href="#/xu/nap">Mở danh sách</a></div><div class="card-b">
          <p style="margin:0 0 6px">Nạp Xu bằng tiền: ${c.topup_on ? '<span class="tag green">Đang mở</span>' : '<span class="tag">Đang tắt</span>'} · Đơn chờ tiền: <b>${st.topups_pending}</b></p>
          <p class="muted" style="margin:0">Kênh nhận tiền: ${chanTxt}. Tỷ lệ ${Number(c.vnd_per_xu || 0).toLocaleString('vi-VN')}đ = 1 Xu.</p></div></div></div>
      <div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Dòng Xu theo loại</h3><a class="btn sm" href="#/xu/socai">Xem sổ cái</a></div><div class="card-b">
        <table class="tbl"><thead><tr><th>Loại Xu</th><th>Nghiệp vụ</th><th>${fin.days} ngày qua</th><th>Từ trước tới nay</th></tr></thead><tbody>${flowRows()}</tbody></table></div></div>
      <div class="note">${esc(d.terms)}${d.alerts.length ? `<br><b>Có ${d.alerts.length} cảnh báo đối soát</b>: xem tab <a href="#/xu/doisoat">Đối soát</a>.` : ''}</div>`,
    doisoat: () => `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Cảnh báo đối soát</h3><button class="btn sm" id="xRecon">${icon('refresh', 16)} Chạy đối soát ngay</button></div><div class="card-b">
        <p class="muted" style="margin:0 0 8px">Hằng ngày máy chủ so sổ cái với số dư (cả Xu tặng, Xu thưởng, Xu mua), đơn nạp với số Xu đã cộng, và tiền vào SePay với đơn; có lệch thì gửi email kế toán. Hệ thống <b>chỉ cảnh báo, không tự sửa số</b>. Kiểm tra rồi điều chỉnh tay (có lý do) ở tab Ví khách.
        ${d.recon_last ? `Lần chạy gần nhất: ${fmtTime(d.recon_last.at)} · ${d.recon_last.wallets} ví · tiền nạp đã nhận ${vndF(d.recon_last.topups_paid_vnd)}.` : 'Chưa chạy lần nào.'}
        ${(() => { const k = Object.keys(d.recon_sepay || {}).sort().pop(); if (!k) return ''; const s = d.recon_sepay[k]; return `SePay ngày ${k.split('-').reverse().join('/')}: ${s.n} giao dịch, ${vndF(s.vnd)}, khớp ${s.matched} đơn${s.hand ? `, ${s.hand} đơn xác nhận tay` : ''}.`; })()}</p>
        <table class="tbl"><thead><tr><th>Ngày</th><th>Loại</th><th>Chi tiết</th><th></th></tr></thead><tbody>${d.alerts.map(x => `<tr><td class="sub">${esc(x.day)}</td><td><span class="tag red">${esc(XU_ALERT[x.kind] || x.kind)}</span></td><td>${esc(x.detail)}</td><td><button class="btn sm" data-xres="${x.id}">Đã xử lý</button></td></tr>`).join('') || '<tr><td colspan="4" class="empty">Không có cảnh báo</td></tr>'}</tbody></table></div></div>
      <div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Bảng kê lập hoá đơn</h3></div><div class="card-b">
        <p class="muted" style="margin:0 0 8px">Sau 0 giờ mỗi đêm, máy chủ gửi email tiền vào qua SePay của hôm trước: một tệp đúng mẫu nhập của MISA và một tệp đối chiếu. Có thể tải hoặc gửi lại của một ngày ở đây.</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end"><div class="field" style="margin:0"><label>Ngày</label><input class="in" id="ivD" type="date" value="${new Date(Date.now() + 7 * 36e5).toISOString().slice(0, 10)}"></div>
        <button class="btn" data-iv="misa">${icon('download', 16)} Tải tệp MISA</button><button class="btn" data-iv="check">${icon('download', 16)} Tải tệp đối chiếu</button><button class="btn pri" id="ivS">Gửi email ngay</button></div></div></div>`,
    socai: () => `<div class="card"><div class="card-b"><form id="lF" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
        <div class="field" style="flex:1;min-width:180px;margin:0"><label>Tài khoản</label><input class="in" id="lQ" placeholder="Tên đăng nhập, SĐT, email hoặc mã"></div>
        <div class="field" style="margin:0"><label>Loại Xu</label><select class="in" id="lB">${opt('', 'Tất cả')}${opt('qua', 'Xu tặng')}${opt('thuong', 'Xu thưởng')}${opt('mua', 'Xu mua')}</select></div>
        <div class="field" style="margin:0"><label>Nghiệp vụ</label><select class="in" id="lK">${opt('', 'Tất cả')}${Object.entries(XU_KIND).map(([k, l]) => opt(k, l)).join('')}</select></div>
        <div class="field" style="margin:0"><label>Từ ngày</label><input class="in" id="lFr" type="date"></div><div class="field" style="margin:0"><label>Đến ngày</label><input class="in" id="lTo" type="date"></div>
        <button class="btn pri">${icon('search', 16)} Lọc</button><button class="btn" type="button" id="lCsv">${icon('upload', 16)} Tải CSV</button></form>
        <div id="lR" style="margin-top:14px"><div class="empty">Đang tải…</div></div></div></div>`,
    tk: () => `<div class="card"><div class="card-b"><form id="xFind" style="display:flex;gap:8px"><input class="in" id="xQ" placeholder="Tên đăng nhập, email, số điện thoại hoặc mã tài khoản" style="flex:1"><button class="btn pri">${icon('search', 16)} Tìm</button></form><div id="xAcc" style="margin-top:14px"></div></div></div>`,
    quay: () => `<div class="card"><div class="card-h"><h3>Quầy: kiểm tra và dùng voucher</h3></div><div class="card-b">
      <p class="muted" style="margin:0 0 10px">Khách đưa mã <b>XV…</b>. Bấm Kiểm tra, nhập mã đơn và số tiền đơn, rồi <b>Giữ cho đơn</b>. Thanh toán xong bấm <b>Xác nhận đã dùng</b>; đơn huỷ thì <b>Mở lại</b>. Mỗi mã chỉ dùng một lần.</p>
      <div class="row2"><div class="field"><label>Mã voucher</label><input class="in" id="vC" placeholder="XV…" style="text-transform:uppercase"></div><div class="field"><label>Số tiền đơn (đ)</label><input class="in" id="vA" type="number" min="0"></div></div>
      <div class="field"><label>Mã đơn / hoá đơn tại quầy</label><input class="in" id="vO"></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn" data-va="check">Kiểm tra</button><button class="btn pri" data-va="lock">Giữ cho đơn</button><button class="btn pri" data-va="use">Xác nhận đã dùng</button><button class="btn" data-va="unlock">Mở lại</button></div>
      <div id="vR" style="margin-top:12px"></div></div></div>`,
    danhmuc: () => '<div id="xCat"><div class="empty">Đang tải…</div></div>',
    nap: () => '<div id="xTop"><div class="empty">Đang tải…</div></div>',
    caidat: () => { const E = c.earn || {};
      return `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Quà chào mừng tài khoản mới</h3></div><div class="card-b">
        <p class="muted" style="margin:0 0 8px">Số Xu tặng mỗi tài khoản mới đăng ký nhận một lần. Xu tặng <b>chỉ dùng mời Mai cốc nước</b>, không đổi voucher, không mua hàng, không đổi sang Xu khác. Nhập 0 để tắt.</p>
        <div class="row2"><div class="field"><label>Xu tặng khi đăng ký</label><input class="in" id="cWel" type="number" min="0" max="100000" value="${c.welcome_xu ?? 1000}"></div><div></div></div></div></div>
      <div class="card"><div class="card-h"><h3>Mai tặng Xu thưởng</h3></div><div class="card-b">
        <p class="muted" style="margin:0 0 8px">Chỉ tài khoản có số điện thoại mới nhận Xu thưởng. Giới hạn mỗi ngày tính theo <b>số điện thoại</b> (nhiều tài khoản cùng số dùng chung lượt).</p>
        <table class="tbl"><thead><tr><th>Việc</th><th>Xu mỗi lần</th><th>Lượt / ngày</th></tr></thead><tbody>${Object.entries(E).map(([k, r]) => `<tr><td>${esc(r.label || k)}</td><td><input class="in" type="number" min="0" max="1000" data-ex="${k}" value="${r.xu}" style="width:90px"></td><td>${r.once ? '<span class="sub">Một lần</span>' : `<input class="in" type="number" min="0" max="1000" data-ed="${k}" value="${r.day}" style="width:90px">`}</td></tr>`).join('')}</tbody></table>
        <div class="row2" style="margin-top:10px"><div class="field"><label>Tổng Xu thưởng tối đa / ngày / số điện thoại</label><input class="in" id="cCap" type="number" min="0" value="${c.earn_day_cap}"></div>
        <div class="field"><label>Voucher kẹt "Đang dùng" quá (phút) thì cảnh báo + mở lại</label><input class="in" id="cTo" type="number" min="10" value="${c.using_timeout_min}"></div></div></div></div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Mời Mai cốc nước</h3></div><div class="card-b">
        <p class="muted" style="margin:0 0 8px">Mai chỉ "khát nước" khi khách đã nói chuyện liên tục đủ lâu, nói một câu mời duy nhất, khách bỏ qua thì không nhắc lại. Luôn có nước lọc miễn phí. Giá từng món sửa ở tab Quà & voucher.</p>
        <div class="row2"><div class="field"><label>Nói chuyện liên tục bao nhiêu phút thì Mai khát</label><input class="in" id="tA" type="number" min="0" value="${c.thirst?.after_min ?? 10}"></div>
        <div class="field"><label>Nghỉ quá bao nhiêu phút thì tính lại từ đầu</label><input class="in" id="tG" type="number" min="1" value="${c.thirst?.gap_min ?? 1}"></div></div>
        <div class="row2"><div class="field"><label>Tối đa 1 lần mời trong (phút)</label><input class="in" id="tE" type="number" min="1" value="${c.thirst?.every_min ?? 30}"></div>
        <div class="field"><label>Dưới 18 tuổi: tối đa số cốc trả phí / ngày</label><input class="in" id="tU" type="number" min="0" value="${c.u18_gifts_day ?? 2}"></div></div>
        <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0"><input type="checkbox" id="tT"${c.gift_thuong ? ' checked' : ''}> Cho mời Mai bằng Xu thưởng. Thứ tự trừ: Xu tặng → Xu thưởng → Xu mua. Bỏ chọn = Xu tặng rồi Xu mua.</label></div></div>
      <div class="card" style="margin-top:16px"><div class="card-h"><h3>Nạp Xu bằng tiền (giai đoạn 2)</h3></div><div class="card-b">
        <div class="note warn" style="margin-bottom:10px">Chỉ mở khi đã chốt tỷ lệ quy đổi, gói nạp, giá quà và đã kiểm tra pháp lý (Xu mua chỉ dùng cho hàng hoá/dịch vụ do Xanh24 cung cấp). Cần tài khoản nhận tiền: QR VNPAY điểm thu (khi đã bật) hoặc tài khoản ngân hàng công ty bên dưới.</div>
        <b>Tài khoản ngân hàng nhận tiền nạp Xu</b> <span class="sub">(khách quét QR chuyển khoản có sẵn số tiền + nội dung là mã đơn XU…; kế toán đối chiếu sao kê rồi bấm Đã nhận tiền)</span>
        <div class="row2" style="margin-top:8px"><div class="field"><label>Ngân hàng (BIDV, VCB, MB, TCB… hoặc mã BIN 6 số)</label><input class="in" id="bN" value="${esc(bank.bank_name || '')}"></div>
        <div class="field"><label>Số tài khoản</label><input class="in" id="bA" value="${esc(bank.account_no || '')}"></div></div>
        <div class="field"><label>Tên chủ tài khoản</label><input class="in" id="bH" value="${esc(bank.holder || '')}" placeholder="CONG TY ..."></div>
        <p class="sub" style="margin:0 0 10px">Kênh đang dùng: ${chanTxt}${d.pay_channel === 'vnpayqr' ? ' (VNPAY được ưu tiên khi đã bật)' : ''}.</p>
        <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0 10px"><input type="checkbox" id="cOn"${c.topup_on ? ' checked' : ''}> Mở nạp Xu</label>
        <div class="row2"><div class="field"><label>Bao nhiêu đồng = 1 Xu</label><input class="in" id="cRate" type="number" min="1" value="${c.vnd_per_xu}"></div>
        <div class="field"><label>Các gói nạp (đồng, cách nhau dấu phẩy)</label><input class="in" id="cPacks" value="${esc((c.packs || []).join(', '))}"></div></div>
        <div class="row2"><div class="field"><label>Tối đa / ngày (đ)</label><input class="in" id="cDay" type="number" value="${c.topup_day_vnd}"></div><div class="field"><label>Tối đa / tuần (đ)</label><input class="in" id="cWeek" type="number" value="${c.topup_week_vnd}"></div></div>
        <div class="field"><label>Dưới 18 tuổi: tối đa / tháng (đ), cần phụ huynh xác nhận lần đầu</label><input class="in" id="cU18" type="number" value="${c.u18_month_vnd}"></div>
        <div class="card" style="margin:6px 0 12px;background:#FFF8F3"><div class="card-b"><b>Khuyến mại nạp Xu</b> <span class="sub">(Mai đọc mục này để tư vấn khách; Xu thưởng khuyến mại cộng khi tiền về, mức thưởng chốt lúc khách tạo đơn)</span>
          <label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:8px 0"><input type="checkbox" id="pOn"${c.promo?.on ? ' checked' : ''}> Đang chạy khuyến mại</label>
          <div class="row2"><div class="field"><label>Tên chương trình</label><input class="in" id="pT" maxlength="80" value="${esc(c.promo?.title || '')}" placeholder="VD: Mừng Xanh24 Go! ra mắt"></div>
          <div class="field"><label>Tặng thêm (% số Xu nạp, trả bằng Xu thưởng)</label><input class="in" id="pP" type="number" min="0" max="100" value="${c.promo?.bonus_pct || 0}"></div></div>
          <div class="row2"><div class="field"><label>Áp dụng cho đơn từ (đ)</label><input class="in" id="pM" type="number" min="0" value="${c.promo?.min_vnd || 0}"></div>
          <div class="field"><label>Hết hạn sau ngày (trống = chưa đặt hạn)</label><input class="in" id="pU" type="date" value="${esc(c.promo?.until || '')}"></div></div></div></div>
        <button class="btn pri" id="cSave">${icon('check', 16)} Lưu cài đặt</button></div></div>`; },
  };
  P.innerHTML = head + (body[tab] || body.tong)();
  const reload = () => PAGES.xu(tab);
  $$('[data-xres]').forEach(b => { b.onclick = async () => { try { await api(`/api/admin/xu/alerts/${b.dataset.xres}/resolve`, { method: 'POST' }); reload(); } catch (e) { fail(e); } }; });
  if ($('#xRecon')) $('#xRecon').onclick = async () => { try { const r = await api('/api/admin/xu/recon', { method: 'POST' }); toast(`Đã đối soát: ${r.recon.new_alerts || 0} cảnh báo mới`, 'ok'); reload(); } catch (e) { fail(e); } };
  if ($('#xBack')) $('#xBack').onclick = async () => {
    if (!(await confirmBox('Tặng bù Xu chào mừng?', `${st.welcome_missing} tài khoản người dùng cũ, mỗi tài khoản ${Number(c.welcome_xu).toLocaleString('vi-VN')} Xu tặng (chỉ dùng mời Mai). Mỗi tài khoản chỉ nhận một lần.`, { okText: 'Tặng bù' }))) return;
    try { const r = await api('/api/admin/xu/welcome/backfill', { method: 'POST' }); toast(`Đã tặng ${r.xu.toLocaleString('vi-VN')} Xu cho ${r.accounts} tài khoản`, 'ok'); reload(); } catch (e) { fail(e); }
  };
  if (tab === 'doisoat') {
    const busy = (b, fn) => async () => { b.disabled = true; try { await fn(encodeURIComponent($('#ivD').value)); } catch (e) { fail(e); } b.disabled = false; };
    $$('[data-iv]').forEach((b) => { b.onclick = busy(b, async (day) => {
      const r = await fetch(`/api/admin/xu/invoice?kind=${b.dataset.iv}&day=${day}`, { headers: { Authorization: 'Bearer ' + A.token } });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
      const url = URL.createObjectURL(await r.blob()), a = document.createElement('a');
      a.href = url; a.download = `${b.dataset.iv === 'check' ? 'doi-chieu' : 'hoa-don-misa'}-${$('#ivD').value}.xlsx`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000);
    }); });
    $('#ivS').onclick = busy($('#ivS'), async (day) => { const r = await api('/api/admin/xu/invoice/send?day=' + day, { method: 'POST' }); toast(`Đã gửi ${r.n} giao dịch tới ${r.to}`, 'ok'); });
  }
  if (tab === 'socai') {
    const qs = () => { const p = new URLSearchParams(); [['q', '#lQ'], ['bucket', '#lB'], ['kind', '#lK'], ['from', '#lFr'], ['to', '#lTo']].forEach(([k, id]) => { const v = $(id).value.trim(); if (v) p.set(k, v); }); return p; };
    const load = async () => {
      try {
        const r = await api('/api/admin/xu/ledger?' + qs().toString()), T = r.totals || {};
        $('#lR').innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">${Object.entries(T).map(([b, t]) => `<span class="tag">${esc(XU_BUCKET[b] || b)}: <b style="color:var(--green)">+${t.plus.toLocaleString('vi-VN')}</b> / <b style="color:#D64545">−${t.minus.toLocaleString('vi-VN')}</b></span>`).join('')}${r.truncated ? '<span class="tag amber">Hiện 200 dòng mới nhất, tải CSV để xem đủ</span>' : ''}</div>
          <table class="tbl"><thead><tr><th>Lúc</th><th>Tài khoản</th><th>Loại</th><th>Xu</th><th>Số dư sau</th><th>Lý do</th><th>Người làm</th></tr></thead><tbody>${r.items.map(x => `<tr><td class="sub">${fmtTime(x.created_at)}</td><td>${esc(x.full_name || x.username || '#' + x.account_id)}<div class="sub">#${x.account_id}${x.phone ? ' · ' + esc(x.phone) : ''}</div></td><td>${esc(XU_KIND[x.kind] || x.kind)}<div class="sub">${esc(XU_BUCKET[x.bucket] || x.bucket)}</div></td><td><b style="color:${x.amount > 0 ? 'var(--green)' : '#D64545'}">${x.amount > 0 ? '+' : ''}${x.amount}</b></td><td>${x.balance_after}</td><td>${esc(x.reason)}</td><td class="sub">${esc(x.actor)}</td></tr>`).join('') || '<tr><td colspan="7" class="empty">Không có dòng nào</td></tr>'}</tbody></table>`;
      } catch (e) { $('#lR').innerHTML = `<div class="note warn">${esc(e.message)}</div>`; }
    };
    $('#lF').onsubmit = (ev) => { ev.preventDefault(); load(); };
    $('#lCsv').onclick = async () => {
      const p = qs(); p.set('format', 'csv');
      try {
        const r = await fetch('/api/admin/xu/ledger?' + p.toString(), { headers: { Authorization: 'Bearer ' + A.token } });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
        const url = URL.createObjectURL(await r.blob()), a = document.createElement('a');
        a.href = url; a.download = (r.headers.get('Content-Disposition') || '').split('filename=')[1] || 'so-cai-xu.csv'; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000);
      } catch (e) { fail(e); }
    };
    load();
  }
  if (tab === 'caidat') $('#cSave').onclick = async () => {
    const earn = {}; $$('[data-ex]').forEach(el => { earn[el.dataset.ex] = { xu: +el.value || 0 }; }); $$('[data-ed]').forEach(el => { earn[el.dataset.ed].day = +el.value || 0; });
    const body = { welcome_xu: +$('#cWel').value || 0, bank: { bank_name: $('#bN').value.trim(), account_no: $('#bA').value.trim(), holder: $('#bH').value.trim() }, earn, earn_day_cap: +$('#cCap').value || 0, using_timeout_min: +$('#cTo').value || 120, topup_on: $('#cOn').checked, vnd_per_xu: +$('#cRate').value || 0,
      packs: $('#cPacks').value.split(/[,;\s]+/).filter(Boolean).map(Number), topup_day_vnd: +$('#cDay').value || 0, topup_week_vnd: +$('#cWeek').value || 0, u18_month_vnd: +$('#cU18').value || 0,
      thirst: { after_min: +$('#tA').value || 0, gap_min: +$('#tG').value || 1, every_min: +$('#tE').value || 30 }, u18_gifts_day: +$('#tU').value || 0, gift_thuong: $('#tT').checked,
      promo: { on: $('#pOn').checked, title: $('#pT').value.trim(), bonus_pct: +$('#pP').value || 0, min_vnd: +$('#pM').value || 0, until: $('#pU').value || '' } };
    if (body.topup_on && !c.topup_on && !(await confirmBox('Mở nạp Xu bằng tiền?', 'Người dùng sẽ thấy nút nạp Xu và chuyển tiền thật qua QR. Chỉ mở khi đã chốt giá và kiểm tra pháp lý.', { okText: 'Mở nạp Xu' }))) return;
    try { await api('/api/admin/xu/config', { method: 'PUT', body }); toast('Đã lưu', 'ok'); reload(); } catch (e) { fail(e); }
  };
  if (tab === 'quay') {
    const show = (r) => { const v = r.voucher || {}; $('#vR').innerHTML = `<div class="note${r.problem ? ' warn' : ''}"><b>${esc(v.code)}</b> · ${esc(v.name)} · giảm <b>${vndF(v.value_vnd)}</b>${v.min_order_vnd ? ` (đơn từ ${vndF(v.min_order_vnd)})` : ''} · trạng thái <b>${esc(v.status)}</b>${v.lock_ref ? ` · đang giữ cho đơn ${esc(v.lock_ref)}` : ''} · hạn ${fmtTime(v.expires_at)}${r.problem ? `<br>${esc(r.problem)}` : ''}</div>`; };
    $$('[data-va]').forEach(b => { b.onclick = async () => {
      const code = $('#vC').value.trim().toUpperCase(), a = b.dataset.va; if (!code) return toast('Nhập mã voucher', 'err');
      try {
        if (a === 'check') return show(await api(`/api/admin/xu/voucher/${encodeURIComponent(code)}?amount=${+$('#vA').value || ''}`));
        await api(`/api/admin/xu/voucher/${encodeURIComponent(code)}/${a}`, { method: 'POST', body: { order_ref: $('#vO').value.trim(), order_amount: +$('#vA').value || 0 } });
        toast({ lock: 'Đã giữ voucher cho đơn', use: 'Đã xác nhận dùng voucher', unlock: 'Đã mở lại voucher' }[a], 'ok');
        show(await api(`/api/admin/xu/voucher/${encodeURIComponent(code)}`));
      } catch (e) { fail(e); }
    }; });
  }
  if (tab === 'tk') {
    const open = async (qv) => {
      try {
        const r = await api('/api/admin/xu/account?q=' + encodeURIComponent(qv));
        const n0 = (v) => Number(v || 0).toLocaleString('vi-VN');
        const accRow = (m) => `<tr><td><div class="name">${esc(m.full_name || m.username)}</div><div class="sub">#${m.id} · ${esc(m.username)}${m.role && m.role !== 'USER' ? ' · ' + esc(m.role) : ''}${m.active === 0 ? ' · đã khoá' : ''}</div></td>
          <td>${n0(m.xu_qua)}<div class="sub">Xu tặng</div></td><td>${n0(m.xu_thuong)}<div class="sub">Xu thưởng</div></td><td>${n0(m.xu_mua)}<div class="sub">Xu mua</div></td>
          <td class="sub">tạo ${m.created_at ? fmtTime(m.created_at) : '—'}<br>đăng nhập ${m.last_login ? fmtTime(m.last_login) : 'chưa'}</td><td><button class="btn sm pri" data-acc="${m.id}">Mở ví</button></td></tr>`;
        const bindAcc = () => $$('[data-acc]').forEach(b => { b.onclick = () => open(b.dataset.acc); });
        if (r.matches) {
          $('#xAcc').innerHTML = `<div class="note warn" style="margin-bottom:10px">Có <b>${r.matches.length} tài khoản</b> dùng chung SĐT / email này. Mỗi tài khoản có ví riêng: chọn đúng tài khoản khách đang đăng nhập (xem tên đăng nhập và lần đăng nhập gần nhất).</div>
            <table class="tbl"><tbody>${r.matches.map(accRow).join('')}</tbody></table>`;
          bindAcc();
          return;
        }
        const a = r.account, w = r.wallet || { xu_mua: 0, xu_thuong: 0, xu_qua: 0 };
        const twins = (r.twins || []).length ? `<div class="note warn" style="margin-bottom:12px">SĐT / email của khách này còn gắn với ${r.twins.length} tài khoản khác. Kiểm tra đúng ví trước khi điều chỉnh:
            <table class="tbl" style="margin-top:6px"><tbody>${r.twins.map(accRow).join('')}</tbody></table></div>` : '';
        const wel = r.welcome_xu ? (r.welcomed ? `<span class="tag green">Đã nhận Xu chào mừng</span>` : `<button class="btn sm pri" id="aWel">Tặng ${n0(r.welcome_xu)} Xu chào mừng</button>`) : '';
        $('#xAcc').innerHTML = twins + `<div style="display:flex;gap:24px;flex-wrap:wrap;align-items:center"><div><div class="name">${esc(a.full_name || a.username)} <span class="sub">#${a.id} · ${esc(a.username)}</span></div><div class="sub">${esc(a.phone || 'chưa có SĐT')} · ${esc(a.email || '')}${r.age != null ? ` · ${r.age} tuổi` : ''}</div></div>
          <div><b style="font-size:1.3rem">${w.xu_qua || 0}</b><div class="sub">Xu tặng</div></div><div><b style="font-size:1.3rem">${w.xu_thuong}</b><div class="sub">Xu thưởng</div></div><div><b style="font-size:1.3rem">${w.xu_mua}</b><div class="sub">Xu mua</div></div>
          <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="aPar"${w.parent_ok ? ' checked' : ''}> Phụ huynh đã xác nhận</label><label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="aLock"${w.locked ? ' checked' : ''}> Khoá ví</label>${wel}</div>
          <div class="card" style="margin:14px 0;background:#FAFBFD"><div class="card-b"><b>Tặng / điều chỉnh Xu cho khách này</b><p class="muted" style="margin:4px 0 0">Tặng bù: chọn Xu thưởng (dùng được cho voucher) hoặc Xu tặng (chỉ mời Mai), nhập số dương. Trừ: nhập số âm.</p><div class="row2" style="margin-top:8px"><div class="field"><label>Loại Xu</label><select class="in" id="jB">${opt('thuong', 'Xu thưởng')}${opt('qua', 'Xu tặng (chỉ mời Mai)')}${opt('mua', 'Xu mua')}</select></div><div class="field"><label>Số Xu (âm để trừ)</label><input class="in" id="jA" type="number"></div></div>
          <div class="field"><label>Lý do (bắt buộc, lưu vào sổ cái và nhật ký)</label><input class="in" id="jR" placeholder="VD: bù Xu do lỗi check-in sự kiện ngày 15/12"></div><button class="btn pri" id="jS">Ghi vào ví</button></div></div>
          <b>Sổ cái</b><table class="tbl" style="margin-top:6px"><thead><tr><th>Lúc</th><th>Loại</th><th>Xu</th><th>Số dư sau</th><th>Lý do</th><th>Người làm</th></tr></thead><tbody>${r.ledger.map(x => `<tr><td class="sub">${fmtTime(x.created_at)}</td><td>${esc(XU_KIND[x.kind] || x.kind)} <span class="sub">${esc(XU_BUCKET[x.bucket] || x.bucket)}</span></td><td><b style="color:${x.amount > 0 ? 'var(--green)' : '#D64545'}">${x.amount > 0 ? '+' : ''}${x.amount}</b></td><td>${x.balance_after}</td><td>${esc(x.reason)}</td><td class="sub">${esc(x.actor)}</td></tr>`).join('') || '<tr><td colspan="6" class="empty">Chưa có</td></tr>'}</tbody></table>
          <b style="display:block;margin-top:12px">Voucher</b><table class="tbl" style="margin-top:6px"><tbody>${r.vouchers.map(v => `<tr><td>${esc(v.code)}</td><td>${esc(v.name)}</td><td>${esc(v.status)}</td><td class="sub">hạn ${fmtTime(v.expires_at)}</td></tr>`).join('') || '<tr><td class="empty">Chưa có</td></tr>'}</tbody></table>`;
        const flags = async () => { try { await api('/api/admin/xu/wallets/' + a.id, { method: 'PUT', body: { parent_ok: $('#aPar').checked, locked: $('#aLock').checked } }); toast('Đã lưu', 'ok'); } catch (e) { fail(e); } };
        $('#aPar').onchange = flags; $('#aLock').onchange = flags;
        bindAcc();
        if ($('#aWel')) $('#aWel').onclick = async () => { try { const x = await api('/api/admin/xu/welcome/' + a.id, { method: 'POST' }); toast(`Đã tặng ${n0(x.xu)} Xu chào mừng`, 'ok'); open(String(a.id)); } catch (e) { fail(e); } };
        $('#jS').onclick = async () => { try { await api('/api/admin/xu/adjust', { method: 'POST', body: { account_id: a.id, bucket: $('#jB').value, amount: +$('#jA').value, reason: $('#jR').value } }); toast('Đã ghi điều chỉnh', 'ok'); open(String(a.id)); } catch (e) { fail(e); } };
      } catch (e) { $('#xAcc').innerHTML = `<div class="note warn">${esc(e.message)}</div>`; }
    };
    $('#xFind').onsubmit = (ev) => { ev.preventDefault(); if ($('#xQ').value.trim()) open($('#xQ').value.trim()); };
  }
  if (tab === 'danhmuc') {
    const k = await api('/api/admin/xu/catalog');
    const gRow = (g) => `<tr><td style="font-size:1.4rem">${esc(g.emoji)}</td><td><div class="name">${esc(g.name)}</div><div class="sub">${esc(g.code)} · ${esc(g.line)}</div></td><td>${g.xu_cost ? g.xu_cost + ' Xu Go!' : '<span class="tag green">Miễn phí</span>'}</td><td>${g.active ? '<span class="tag green">Đang dùng</span>' : '<span class="tag">Tắt</span>'}</td><td><button class="btn sm" data-eg="${esc(g.code)}">Sửa</button></td></tr>`;
    const vRow = (v) => `<tr><td><div class="name">${esc(v.name)}</div><div class="sub">${esc(v.code)}${v.note ? ' · ' + esc(v.note) : ''}</div></td><td>${vndF(v.value_vnd)}${v.min_order_vnd ? `<div class="sub">đơn từ ${vndF(v.min_order_vnd)}</div>` : ''}</td><td>${v.xu_cost} Xu<div class="sub">${v.small ? 'thưởng trước, rồi mua' : 'chỉ Xu mua'}</div></td><td class="sub">${v.days_valid} ngày · ${v.per_user_month}/tháng${v.stock != null ? ` · còn ${v.stock}` : ''}</td><td>${v.active ? '<span class="tag green">Đang dùng</span>' : '<span class="tag">Tắt</span>'}</td><td><button class="btn sm" data-ev="${esc(v.code)}">Sửa</button></td></tr>`;
    $('#xCat').innerHTML = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Mời Mai cốc nước</h3><button class="btn sm pri" data-eg="">${icon('plus', 16)} Thêm quà</button></div><div class="card-b"><p class="muted" style="margin:0 0 8px">Luôn giữ ít nhất một món miễn phí (nước lọc). Mai tặng lại Xu Go! thưởng chỉ khi được mời món có giá. Giai đoạn đầu chỉ bật Nước lọc, Trà đá, Cà phê.</p><table class="tbl"><tbody>${k.gifts.map(gRow).join('')}</tbody></table></div></div>
      <div class="card"><div class="card-h"><h3>Voucher Xanh24 đổi bằng Xu Go!</h3><button class="btn sm pri" data-ev="">${icon('plus', 16)} Thêm voucher</button></div><div class="card-b"><p class="muted" style="margin:0 0 8px">Voucher Xanh24 chỉ dùng trên Xanh24 (không dùng trên Shopee). Mặc định có sẵn 5.000đ / 10.000đ / 100.000đ nhưng đang tắt: chỉ bật khi đã có nơi nhận voucher (quầy hoặc chợ Xanh24).</p><table class="tbl"><thead><tr><th>Voucher</th><th>Giảm</th><th>Giá</th><th>Giới hạn</th><th></th><th></th></tr></thead><tbody>${k.vouchers.map(vRow).join('') || '<tr><td colspan="6" class="empty">Chưa có voucher</td></tr>'}</tbody></table></div></div>`;
    const F = (id, label, val, type = 'text') => `<div class="field"><label>${label}</label><input class="in" id="${id}" type="${type}" value="${esc(val ?? '')}"></div>`;
    const chk = (id, label, on) => `<label style="display:flex;gap:8px;align-items:center;font-weight:600;margin:6px 0"><input type="checkbox" id="${id}"${on ? ' checked' : ''}> ${label}</label>`;
    $$('[data-eg]').forEach(b => { b.onclick = () => { const g = k.gifts.find(x => x.code === b.dataset.eg) || { active: 1, xu_cost: 0, emoji: '🎁' };
      modal(`<div class="mh"><h3>${g.code ? 'Sửa quà' : 'Thêm quà'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        ${g.code ? '' : F('gC', 'Mã (chữ thường, không dấu)', '')}<div class="row2">${F('gN', 'Tên', g.name)}${F('gE', 'Biểu tượng (emoji)', g.emoji)}</div>${F('gX', 'Giá (Xu Go!, 0 = miễn phí)', g.xu_cost, 'number')}${F('gL', 'Câu Mai đáp lại', g.line)}${F('gS', 'Thứ tự', g.sort || 0, 'number')}${chk('gA', 'Đang dùng', g.active)}
        </div><div class="mf"><button class="btn pri" id="gSave">Lưu</button></div>`);
      $('#gSave').onclick = async () => { const body = { name: $('#gN').value, emoji: $('#gE').value, xu_cost: +$('#gX').value || 0, line: $('#gL').value, sort: +$('#gS').value || 0, active: $('#gA').checked };
        if (!g.code) body.code = $('#gC').value;
        try { await api('/api/admin/xu/gifts' + (g.code ? '/' + g.code : ''), { method: g.code ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu', 'ok'); reload(); } catch (e) { fail(e); } };
    }; });
    $$('[data-ev]').forEach(b => { b.onclick = () => { const v = k.vouchers.find(x => x.code === b.dataset.ev) || { active: 1, small: 1, days_valid: 30, per_user_month: 2, min_order_vnd: 0 };
      modal(`<div class="mh"><h3>${v.code ? 'Sửa voucher' : 'Thêm voucher'}</h3><button class="btn sec icon" data-close>${icon('close', 18)}</button></div><div class="mb">
        ${v.code ? '' : F('vCo', 'Mã (chữ thường, không dấu)', '')}${F('vN', 'Tên hiển thị', v.name)}<div class="row2">${F('vV', 'Giảm (đồng)', v.value_vnd, 'number')}${F('vM', 'Đơn tối thiểu (đồng)', v.min_order_vnd, 'number')}</div>
        <div class="row2">${F('vX', 'Giá (Xu)', v.xu_cost, 'number')}${F('vD', 'Hạn dùng (ngày)', v.days_valid, 'number')}</div><div class="row2">${F('vP', 'Mỗi người / tháng', v.per_user_month, 'number')}${F('vS', 'Số lượng còn (trống = không giới hạn)', v.stock, 'number')}</div>
        ${F('vNo', 'Ghi chú (nơi dùng)', v.note)}${chk('vSm', 'Voucher nhỏ: trừ Xu thưởng trước rồi mới tới Xu mua (bỏ chọn = chỉ dùng Xu mua)', v.small)}${chk('vA2', 'Đang dùng', v.active)}
        </div><div class="mf"><button class="btn pri" id="vSave">Lưu</button></div>`);
      $('#vSave').onclick = async () => { const body = { name: $('#vN').value, value_vnd: +$('#vV').value || 0, min_order_vnd: +$('#vM').value || 0, xu_cost: +$('#vX').value || 0, days_valid: +$('#vD').value || 30,
          per_user_month: +$('#vP').value || 0, stock: $('#vS').value, note: $('#vNo').value, small: $('#vSm').checked, active: $('#vA2').checked };
        if (!v.code) body.code = $('#vCo').value;
        try { await api('/api/admin/xu/vouchers' + (v.code ? '/' + v.code : ''), { method: v.code ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu', 'ok'); reload(); } catch (e) { fail(e); } };
    }; });
  }
  if (tab === 'nap') {
    const t = await api('/api/admin/xu/topups');
    const TS = { PENDING: '<span class="tag amber">Chờ tiền</span>', PAID: '<span class="tag green">Đã nhận</span>', CANCELLED: '<span class="tag">Đã huỷ</span>' };
    $('#xTop').innerHTML = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Nạp hộ khách</h3></div><div class="card-b">
      <p class="muted" style="margin:0 0 8px">Khách trả tiền mặt tại quầy, hoặc chuyển khoản nhưng quên ghi mã đơn: nhập tài khoản, số tiền thật nhận và số phiếu thu / mã giao dịch ngân hàng (mỗi mã chỉ dùng một lần). Xu mua = số tiền ÷ ${Number(c.vnd_per_xu || 100).toLocaleString('vi-VN')}đ.</p>
      <div class="row2"><div class="field"><label>Tài khoản khách</label><input class="in" id="mAcc" placeholder="Tên đăng nhập, SĐT, email hoặc mã"></div><div class="field"><label>Số tiền đã nhận (đ)</label><input class="in" id="mAmt" type="number" min="0" step="1000"></div></div>
      <div class="row2"><div class="field"><label>Hình thức</label><select class="in" id="mCh">${opt('bank', 'Chuyển khoản')}${opt('cash', 'Tiền mặt tại quầy')}</select></div><div class="field"><label>Mã giao dịch / số phiếu thu</label><input class="in" id="mTx"></div></div>
      <div class="field"><label>Ghi chú</label><input class="in" id="mNo"></div><button class="btn pri" id="mGo">Cộng Xu mua</button></div></div>
      <div class="card"><div class="card-h"><h3>Đơn nạp Xu</h3></div><div class="card-b">${c.topup_on ? '' : '<div class="note" style="margin-bottom:10px">Khách tự nạp Xu đang tắt. Bật ở tab Cài đặt khi đã chốt giá và nhập tài khoản nhận tiền.</div>'}
      <p class="muted" style="margin:0 0 8px">Kênh nhận tiền: ${chanTxt}. Khách chuyển tiền với nội dung mã <b>XU…</b>. Đối chiếu sao kê ngân hàng / báo cáo VNPAY rồi bấm Đã nhận tiền (cần mã giao dịch; số tiền phải đúng số của đơn).</p>
      <table class="tbl"><thead><tr><th>Mã</th><th>Tài khoản</th><th>Số tiền</th><th>Xu</th><th>Lúc</th><th>Trạng thái</th><th></th></tr></thead><tbody>${t.items.map(x => `<tr><td><b>${esc(x.code)}</b>${x.provider_txn_id ? `<div class="sub">GD ${esc(x.provider_txn_id)}</div>` : ''}</td><td>${esc(x.username || '#' + x.account_id)}<div class="sub">${esc(x.phone || '')}</div></td><td>${vndF(x.amount_vnd)}<div class="sub">${esc({ vnpayqr: 'VNPAY', bank: 'Chuyển khoản QR', 'manual-bank': 'Nạp hộ · CK', 'manual-cash': 'Nạp hộ · tiền mặt' }[x.provider] || x.provider || '')}</div></td><td>${x.xu_amount}</td><td class="sub">${fmtTime(x.created_at)}</td><td>${TS[x.status] || esc(x.status)}</td>
        <td style="white-space:nowrap">${x.status === 'PENDING' ? `<button class="btn sm pri" data-tp="${esc(x.code)}" data-amt="${x.amount_vnd}">Đã nhận tiền</button> <button class="btn sm" data-tc="${esc(x.code)}">Huỷ</button>` : x.status === 'CANCELLED' && /(^| )(qua-han|khach-huy)( |$)/.test(x.note || '') ? `<button class="btn sm" data-tp="${esc(x.code)}" data-amt="${x.amount_vnd}">Tiền về muộn</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="7" class="empty">Chưa có đơn nạp</td></tr>'}</tbody></table></div></div>`;
    $$('[data-tp]').forEach(b => { b.onclick = async () => {
      const txn = await confirmBox('Xác nhận đã nhận tiền ' + b.dataset.tp, 'Nhập mã giao dịch VNPAY / ngân hàng. Số tiền phải đúng ' + vndF(b.dataset.amt) + ', lệch thì không cộng Xu.', { okText: 'Cộng Xu', input: 'Mã giao dịch' });
      if (!txn) return;
      try { await api(`/api/admin/xu/topups/${b.dataset.tp}/paid`, { method: 'POST', body: { txn, amount_vnd: +b.dataset.amt } }); toast('Đã cộng Xu', 'ok'); reload(); } catch (e) { fail(e); }
    }; });
    $('#mGo').onclick = async () => {
      const body = { account: $('#mAcc').value.trim(), amount_vnd: +$('#mAmt').value || 0, channel: $('#mCh').value, txn: $('#mTx').value.trim(), note: $('#mNo').value.trim() };
      if (!body.account || !body.amount_vnd) return toast('Nhập tài khoản và số tiền', 'err');
      const xu = Math.floor(body.amount_vnd / (c.vnd_per_xu || 100));
      if (!(await confirmBox('Cộng ' + xu.toLocaleString('vi-VN') + ' Xu mua?', `Tài khoản ${esc(body.account)} · đã nhận ${vndF(body.amount_vnd)} · mã ${esc(body.txn || '(trống)')}. Thao tác ghi vào sổ cái và nhật ký, không xoá được.`, { okText: 'Cộng Xu' }))) return;
      try { const r = await api('/api/admin/xu/topups/manual', { method: 'POST', body }); toast(`Đã cộng ${r.xu_amount} Xu mua cho ${r.account.username} (đơn ${r.code})`, 'ok'); reload(); } catch (e) { fail(e); }
    };
    $$('[data-tc]').forEach(b => { b.onclick = async () => { if (!(await confirmBox('Huỷ đơn nạp ' + b.dataset.tc + '?', 'Chỉ huỷ khi chắc chắn chưa nhận tiền.', { okText: 'Huỷ đơn', danger: true }))) return;
      try { await api(`/api/admin/xu/topups/${b.dataset.tc}/cancel`, { method: 'POST' }); reload(); } catch (e) { fail(e); } }; });
  }
};

// ---------------------------------------------------------------- đánh giá của người dùng + tool làm giàu dữ liệu 6 tiếng/lần
PAGES.reviews = async (arg) => {
  setHead('Đánh giá & cập nhật tự động', 'Chấm sao, nhận xét của người dùng Xanh24 và tool cập nhật địa điểm 6 tiếng/lần');
  const P = $('#page');
  const st = arg === 'hidden' ? 'hidden' : '';
  const [rv, en] = await Promise.all([api('/api/admin/reviews' + (st ? '?status=hidden' : '')), api('/api/admin/poi-enrich').catch(() => null)]);
  const last = en?.last || {}, run = en?.running || {}, sx = last.stats || {};
  const LBL = { osm: 'địa điểm OSM quét được', matched: 'khớp địa điểm sẵn có', filled: 'được bổ sung thông tin', added: 'địa điểm mới', article: 'bài viết mới', info: 'cập nhật website', images: 'ảnh mới', image_misses: 'chưa tìm được ảnh' };
  const enrich = `<div class="card" style="margin-bottom:16px"><div class="card-h"><h3>Tool cập nhật dữ liệu bản đồ</h3></div><div class="card-b">
    ${en ? `<p class="muted" style="margin:0 0 8px">${en.enabled ? `Đang bật, ${en.every_hours} tiếng chạy một chu kỳ (chạy kèm cron Go! 15 phút/lần).` : 'Đang tắt (biến POI_ENRICH=0).'}
      Nguồn: OpenStreetMap, Wikidata, Wikipedia, ảnh Wikimedia Commons / Openverse có giấy phép. Đã thêm tổng cộng <b>${en.added_total}</b> địa điểm.</p>
      ${run.stage ? `<div class="note" style="margin-bottom:8px">Đang chạy: bước <b>${esc(run.stage)}</b> (bắt đầu ${fmtTime(run.started)})</div>` : ''}
      ${last.finished ? `<b>Lần chạy gần nhất:</b> ${fmtTime(last.started)} → ${fmtTime(last.finished)}<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">${Object.entries(LBL).filter(([k]) => sx[k] != null).map(([k, l]) => `<span class="tag">${sx[k]} ${l}</span>`).join('')}</div>${sx.discover_error ? `<div class="note warn" style="margin-top:8px">Quét OSM lỗi: ${esc(sx.discover_error)}</div>` : ''}` : '<span class="muted">Chưa chạy chu kỳ nào.</span>'}` : '<span class="muted">Không đọc được trạng thái.</span>'}</div></div>`;
  const off = rv.enabled === false ? `<div class="note warn" style="margin-bottom:16px">Chưa bật đánh giá. Để bật: đặt biến <code>XANH24_REVIEWS=1</code> trên Vercel rồi triển khai lại (máy chủ tự tạo bảng <code>poi_reviews</code>), sau đó chạy lại <code>enable_rls.sql</code>.</div>` : '';
  const rows = (rv.items || []).map(x => `<tr><td><div class="name">${esc(x.poi_name)}</div><div class="sub">#${x.poi_id}</div></td><td style="color:#E0A100;white-space:nowrap">${'★'.repeat(x.stars)}<span style="color:#D5DAE3">${'★'.repeat(5 - x.stars)}</span></td>
    <td style="max-width:420px;white-space:pre-line">${esc(x.comment || '—')}</td><td><div>${esc(x.name || '')}</div><div class="sub">${esc(x.email || '')}</div></td><td class="sub">${fmtTime(x.updated_at)}</td>
    <td>${x.status === 'hidden' ? '<span class="tag amber">Đang ẩn</span>' : '<span class="tag green">Hiện</span>'}</td>
    <td style="white-space:nowrap"><button class="btn sm" data-rv="${x.id}" data-st="${x.status === 'hidden' ? 'published' : 'hidden'}">${x.status === 'hidden' ? 'Hiện lại' : 'Ẩn'}</button> <button class="btn sm danger" data-rvdel="${x.id}">Xoá</button></td></tr>`).join('');
  P.innerHTML = enrich + off + `<div class="card"><div class="card-h"><h3>Đánh giá của người dùng</h3><div><a class="btn sm${st ? '' : ' pri'}" href="#/reviews">Tất cả</a> <a class="btn sm${st ? ' pri' : ''}" href="#/reviews/hidden">Đang ẩn</a></div></div><div class="card-b">
    <table class="tbl"><thead><tr><th>Địa điểm</th><th>Sao</th><th>Nhận xét</th><th>Người viết</th><th>Lúc</th><th>Trạng thái</th><th></th></tr></thead><tbody>${rows || '<tr><td colspan="7" class="empty">Chưa có đánh giá</td></tr>'}</tbody></table></div></div>`;
  $$('[data-rv]').forEach(b => { b.onclick = async () => { try { await api('/api/admin/reviews/' + b.dataset.rv, { method: 'POST', body: { status: b.dataset.st } }); toast('Đã cập nhật', 'ok'); PAGES.reviews(arg); } catch (e) { fail(e); } }; });
  $$('[data-rvdel]').forEach(b => { b.onclick = async () => { if (!(await confirmBox('Xoá hẳn đánh giá này?', 'Không khôi phục được.', { okText: 'Xoá', danger: true }))) return; try { await api('/api/admin/reviews/' + b.dataset.rvdel, { method: 'DELETE' }); toast('Đã xoá', 'ok'); PAGES.reviews(arg); } catch (e) { fail(e); } }; });
};
