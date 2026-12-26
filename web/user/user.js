import { icon } from '/js/icons.js';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
const norm = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase();
const state = {
  token: X24Auth.token(), user: null, categories: [], wards: [], pois: [],
  saved: new Set(), geo: null, query: '', category: '', ward: '', detail: null, xu: null,
};
let toastTimer;

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token && (path.startsWith('/api/user/') || path.startsWith('/api/cms/') || path.startsWith('/api/xu/'))) headers.Authorization = `Bearer ${state.token}`;
  const init = { ...options, headers };
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, init);
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(result.error || `Lỗi ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return result;
}

function toast(message) {
  const element = $('#toast');
  element.textContent = message;
  element.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { element.hidden = true; }, 4000);
}

function category(id) { return state.categories.find(item => item.id === id) || {}; }
function wardName(slug) { return state.wards.find(item => item.slug === slug)?.name || ''; }
function color(id) { const value = category(id).color || ''; return /^#[0-9a-fA-F]{6}$/.test(value) ? value : '#287ab0'; }
function imageUrl(place) {
  const image = place.images?.[0];
  const path = image?.thumb || image?.url || '';
  return typeof path === 'string' && (/^\/uploads\//.test(path) || /^https:\/\//.test(path)) ? path : '';
}
function safeLink(value) {
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) ? url.href : '';
  } catch { return ''; }
}
function distance(place) {
  if (!state.geo || place.lat == null || place.lng == null || !Number.isFinite(Number(place.lat)) || !Number.isFinite(Number(place.lng))) return null;
  const r = Math.PI / 180;
  const dLat = (place.lat - state.geo.lat) * r;
  const dLng = (place.lng - state.geo.lng) * r;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(state.geo.lat * r) * Math.cos(place.lat * r) * Math.sin(dLng / 2) ** 2;
  return 6371000 * 2 * Math.asin(Math.sqrt(a));
}
function distanceLabel(place) {
  const meters = distance(place);
  return meters === null ? '' : meters < 1000 ? `${Math.round(meters / 10) * 10} m` : `${(meters / 1000).toFixed(1).replace('.', ',')} km`;
}
function mapUrl(place, directions = false) {
  return `/?mode=web&poi=${encodeURIComponent(place.id)}${directions ? '&dir=foot&locate=1' : ''}`;
}
function media(place, detail = false) {
  const picture = imageUrl(place);
  const style = `--accent:${color(place.category)}`;
  return `<div class="${detail ? 'detail-media' : 'place-media'}" style="${style}">${picture ? `<img src="${esc(picture)}" alt="${esc(place.name)}" loading="lazy">` : icon(category(place.category).icon || 'pin', detail ? 85 : 58)}${detail ? '' : `<button type="button" class="place-media-button" data-action="open" data-id="${place.id}" aria-label="Xem ${esc(place.name)}"></button><button type="button" class="save-button ${state.saved.has(place.id) ? 'saved' : ''}" data-action="save" data-id="${place.id}" aria-label="${state.saved.has(place.id) ? 'Bỏ lưu' : 'Lưu'} ${esc(place.name)}" title="${state.saved.has(place.id) ? 'Bỏ lưu' : 'Lưu địa điểm'}">${icon('star', 19)}</button>`}</div>`;
}
function card(place) {
  const name = category(place.category).name || 'Địa điểm';
  const location = wardName(place.ward_slug) || place.address || 'Hà Nội';
  return `<article class="place-card" style="--accent:${color(place.category)}">${media(place)}<div class="place-body"><div class="place-meta"><span>${esc(name)}</span><span>${esc(location)}</span></div><button type="button" class="place-title" data-action="open" data-id="${place.id}">${esc(place.name)}</button><p class="place-address">${esc(place.address || location)}</p><div class="place-foot"><span>${distanceLabel(place) || (place.has_vr ? 'Có tham quan 360°' : 'Khám phá địa điểm')}</span><button type="button" data-action="open" data-id="${place.id}">Xem chi tiết →</button></div></div></article>`;
}
function cards(items, layout = '') { return `<div class="place-grid ${layout}">${items.map(card).join('')}</div>`; }
function section(title, subtitle, items, action = '', layout = '') {
  if (!items.length) return '';
  return `<section class="section"><div class="section-heading"><div><h2>${esc(title)}</h2>${subtitle ? `<p>${esc(subtitle)}</p>` : ''}</div>${action}</div>${cards(items, layout)}</section>`;
}
function empty(title, message, action = '') {
  return `<div class="empty-state">${icon('compass', 34)}<h3>${esc(title)}</h3><p>${esc(message)}</p>${action}</div>`;
}
function placesInCategory(categoryId) {
  return state.pois.filter(place => place.category === categoryId)
    .sort((a, b) => Number(!!imageUrl(b)) - Number(!!imageUrl(a)) || Number(b.featured) - Number(a.featured) || a.name.localeCompare(b.name, 'vi'));
}
function savedPlaces() { return [...state.saved].map(id => state.pois.find(place => place.id === id)).filter(Boolean); }

// Lối tắt tới các tính năng chung của Xanh24 cho mọi tài khoản người dùng
const SHORTCUTS = [
  ['/events/', 'calendar', 'Sự kiện Hà Nội', 'Lịch diễn, triển lãm, hội chợ, phim', '#d9480f'],
  ['/films', 'star', 'Films Xanh24', 'Phim hài ngắn của Linh cá sấu và Mai', '#c2255c'],
  ['/guest/', 'chat', 'Hỏi trợ lý Mai', 'Hỏi đường, ăn gì, chơi đâu', '#7048e8'],
  ['/scan/', 'qr', 'Quét QR màn hình', 'Mai chào bạn, check-in toà nhà', '#00a39a'],
  ['/partner', 'ad', 'Đăng quảng cáo', 'Lên màn hình Xanh24 Go!', '#0c8599'],
  ['#saved', 'star', 'Địa điểm đã lưu', 'Những nơi bạn muốn ghé', '#b37800'],
];
function shortcuts() {
  let hasFilms = false; // x24-tabbar.js ghi lại khi đã có phim công khai
  try { hasFilms = localStorage.getItem('x24_films') === '1'; } catch (e) { /* trình duyệt chặn lưu trữ */ }
  const all = SHORTCUTS.filter(s => hasFilms || s[0] !== '/films');
  let base = all;
  try { // trường mà sinh viên đã mở trang tin sau khi đăng nhập (web/truong/)
    const s = JSON.parse(localStorage.getItem('x24_truong') || 'null');
    if (s && /^[a-z0-9-]{2,40}$/.test(s.slug)) base = [[`/truong/${s.slug}`, 'calendar', 'Tin của trường', esc(s.name || 'Tin và sự kiện mới'), '#0D4A5E'], ...all];
  } catch (e) { /* trình duyệt chặn lưu trữ */ }
  const list = state.xu ? [...base, ['#xu', 'star', 'Túi Xu “Xanh24 Go!”', `${state.xu.xu_mua + state.xu.xu_thuong + (state.xu.xu_qua || 0)} Xu Go! · mời Mai, đổi Voucher Xanh24`, '#15996b']] : base;
  return `<section class="section shortcut-section" aria-label="Tiện ích"><div class="shortcut-grid">${list.map(([href, ic, title, text, tint]) =>
    `<a class="shortcut" href="${href}" style="--tint:${tint}"><span class="shortcut-icon">${icon(ic, 22)}</span><span><b>${title}</b><small>${text}</small></span></a>`).join('')}</div></section>`;
}
function missingProfile() {
  const user = state.user;
  return !user.full_name || !user.birth_date || !user.gender;
}

function discover() {
  const firstName = (state.user.full_name || state.user.username).trim().split(/\s+/).pop();
  const tourism = placesInCategory('du-lich').slice(0, 4);
  const heritage = placesInCategory('di-tich').slice(0, 4);
  const nearby = state.geo ? [...state.pois].filter(place => distance(place) !== null).sort((a, b) => distance(a) - distance(b)).slice(0, 4) : [];
  return `<div class="hero"><div class="hero-copy"><div class="eyebrow">Xanh24 · Khám phá Hà Nội</div><h1>Chào ${esc(firstName)}, hôm nay bạn muốn đi đâu?</h1><p>Khám phá những nơi thú vị, tìm địa điểm phù hợp với bạn và lưu lại hành trình của riêng mình.</p><div class="hero-actions"><a class="light-btn" href="#browse">${icon('search', 18)} Khám phá địa điểm</a><a class="outline-btn" href="/?mode=web">${icon('map', 18)} Mở bản đồ</a></div></div><div class="hero-visual"><div class="hero-orbit">${icon('pin', 92)}</div><div class="hero-badge">${state.pois.length} địa điểm để khám phá</div></div></div>
    ${shortcuts()}
    ${missingProfile() ? `<div class="notice-panel profile-nudge"><div><h3>Hoàn thiện hồ sơ của bạn</h3><p>Thêm họ tên, ngày sinh, giới tính để Xanh24 gợi ý địa điểm và sự kiện hợp với bạn hơn.</p></div><a class="primary-btn" href="#profile">Bổ sung ngay</a></div>` : ''}
    ${section('Địa điểm du lịch nổi bật', 'Những điểm du lịch đáng khám phá tại Hà Nội', tourism, '<button type="button" class="text-link" data-action="browse-category" data-category="du-lich">Xem tất cả →</button>', tourism.length === 3 ? 'three' : '')}
    ${section('Di tích lịch sử', 'Tìm hiểu lịch sử và văn hóa qua những địa danh', heritage, '<button type="button" class="text-link" data-action="browse-category" data-category="di-tich">Xem tất cả →</button>')}
    <section class="section"><div class="section-heading"><div><h2>${state.geo ? 'Gần bạn' : 'Khám phá gần bạn'}</h2><p>${state.geo ? 'Các địa điểm gần vị trí hiện tại của bạn' : 'Chỉ cần bật vị trí khi bạn muốn tìm quanh mình'}</p></div>${!state.geo ? '<button type="button" class="text-link" data-action="use-location">Dùng vị trí hiện tại →</button>' : ''}</div>${nearby.length ? cards(nearby) : `<div class="notice-panel near-panel"><div><h3>Tìm địa điểm quanh bạn</h3><p>Bạn có thể cho phép sử dụng vị trí hoặc lọc theo khu vực trong mục Khám phá.</p></div><button type="button" class="primary-btn" data-action="use-location">${icon('locate', 18)} Dùng vị trí</button></div>`}</section>
    ${section('Địa điểm đã lưu', 'Những nơi bạn muốn ghé thăm', savedPlaces().slice(0, 4), '<a class="text-link" href="#saved">Xem danh sách →</a>')}`;
}

function browse() {
  let places = state.pois.filter(place =>
    (!state.category || place.category === state.category) &&
    (!state.ward || place.ward_slug === state.ward) &&
    (!state.query || norm(`${place.name} ${place.address} ${place.tags || ''} ${category(place.category).name || ''} ${wardName(place.ward_slug)}`).includes(norm(state.query)))
  );
  places = places.sort((a, b) => state.geo ? (distance(a) ?? Infinity) - (distance(b) ?? Infinity) : Number(b.featured) - Number(a.featured) || a.name.localeCompare(b.name, 'vi'));
  return `<div class="page-title"><div class="eyebrow">Bộ sưu tập địa điểm</div><h1>${state.query ? `Kết quả cho “${esc(state.query)}”` : 'Khám phá địa điểm'}</h1><p>Tìm nơi phù hợp rồi xem trên bản đồ hoặc lưu để ghé thăm sau.</p></div>
    <div class="filterbar"><select id="categoryFilter" aria-label="Lọc theo danh mục"><option value="">Tất cả danh mục</option>${state.categories.map(item => `<option value="${esc(item.id)}" ${state.category === item.id ? 'selected' : ''}>${esc(item.name)}</option>`).join('')}</select><select id="wardFilter" aria-label="Lọc theo khu vực"><option value="">Toàn bộ khu vực</option>${state.wards.map(item => `<option value="${esc(item.slug)}" ${state.ward === item.slug ? 'selected' : ''}>${esc(item.name)}</option>`).join('')}</select><button type="button" class="outline-btn" data-action="use-location">${icon('locate', 16)} ${state.geo ? 'Đang xếp theo khoảng cách' : 'Gần tôi'}</button><span class="result-count">${places.length} địa điểm</span></div>
    ${places.length ? cards(places) : empty('Chưa tìm thấy địa điểm', 'Thử từ khóa, danh mục hoặc khu vực khác.', '<button type="button" class="outline-btn" data-action="reset-filters">Xóa bộ lọc</button>')}`;
}

function savedView() {
  const places = savedPlaces();
  return `<div class="page-title"><div class="eyebrow">Bộ sưu tập của bạn</div><h1>Địa điểm đã lưu</h1><p>Lưu những nơi muốn ghé thăm và mở lại bất cứ lúc nào.</p></div>${places.length ? cards(places) : empty('Chưa lưu địa điểm nào', 'Khi thấy một địa điểm yêu thích, bấm biểu tượng ngôi sao để lưu.', '<a class="primary-btn" href="#browse">Khám phá ngay</a>')}`;
}

function birthParts() {
  const value = state.user.birth_date || '';
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value.split('-').map(Number) : [0, 0, 0];
}
function numberOptions(start, end, selected, placeholder, descending = false) {
  const numbers = Array.from({ length: end - start + 1 }, (_, index) => descending ? end - index : start + index);
  return `<option value="">${placeholder}</option>` + numbers.map(value => `<option value="${value}" ${value === selected ? 'selected' : ''}>${value}</option>`).join('');
}
function daysIn(year, month) { return month ? new Date(year || 2000, month, 0).getDate() : 0; }
/* Trang Cá nhân: thẻ tài khoản gọn (thông tin đã lưu chỉ hiện dạng tóm tắt, bấm Sửa mới mở form),
   Túi Xu ngay đầu trang, lối tắt các tiện ích, đổi mật khẩu tách riêng. */
const GENDER = { male: 'Nam', female: 'Nữ', undisclosed: 'Không tiết lộ' };
function profileForm(user) {
  const [year, month, day] = birthParts();
  return `<form id="profileForm"><div class="form-field"><label for="profileName">Họ tên</label><input id="profileName" value="${esc(user.full_name)}" autocomplete="name" placeholder="Chưa nhập"></div><span class="form-label">Ngày sinh</span><div class="birth-row"><div class="form-field"><label for="birthYear">Năm</label><select id="birthYear">${numberOptions(1900, new Date().getFullYear(), year, 'Năm', true)}</select></div><div class="form-field"><label for="birthMonth">Tháng</label><select id="birthMonth">${numberOptions(1, 12, month, 'Tháng')}</select></div><div class="form-field"><label for="birthDay">Ngày</label><select id="birthDay" ${month ? '' : 'disabled'}>${numberOptions(1, daysIn(year, month), day, 'Ngày')}</select></div></div><div class="form-field"><label for="profileGender">Giới tính</label><select id="profileGender"><option value="">Chọn giới tính</option>${Object.entries(GENDER).map(([k, v]) => `<option value="${k}" ${user.gender === k ? 'selected' : ''}>${v}</option>`).join('')}</select></div><div class="form-field"><label for="profileEmail">Email</label><input id="profileEmail" type="email" value="${esc(user.email)}" required></div><div class="form-field"><label for="profilePhone">Số điện thoại</label><input id="profilePhone" type="tel" value="${esc(user.phone || '')}" required></div><div class="inline-actions"><button type="submit" class="primary-btn">Lưu hồ sơ</button>${missingProfile() ? '' : '<button type="button" class="outline-btn" data-action="edit-cancel">Huỷ</button>'}</div></form>`;
}
function profile() {
  const user = state.user, w = state.xu;
  const name = (user.full_name || user.username).trim();
  const editing = state.editProfile || missingProfile();
  const [year, month, day] = birthParts();
  const row = (k, v) => `<div><dt>${k}</dt><dd>${v ? esc(v) : '<span class="subtle">Chưa nhập</span>'}</dd></div>`;
  const card = `<section class="panel me-card"><div class="me-head"><span class="me-av">${esc(name.charAt(0).toUpperCase())}</span><div class="me-name"><h2>${esc(name)}</h2><p>@${esc(user.username)}</p></div>${editing ? '' : '<button type="button" class="outline-btn" data-action="edit-profile">Sửa</button>'}</div>
    ${editing ? `${missingProfile() ? '<p class="panel-intro">Họ tên, ngày sinh, giới tính không bắt buộc. Bổ sung để Mai gợi ý hợp với bạn hơn (và nhận Xu Go! thưởng).</p>' : ''}${profileForm(user)}`
      : `<dl class="me-info">${row('Email', user.email)}${row('Điện thoại', user.phone)}${row('Ngày sinh', year ? `${day}/${month}/${year}` : '')}${row('Giới tính', GENDER[user.gender])}</dl>`}</section>`;
  const active = w ? (w.vouchers || []).filter(v => v.status === 'ACTIVE').length : 0;
  const wallet = w ? `<a class="me-xu" href="#xu"><div><small>Túi Xu “Xanh24 Go!”</small><b>${w.xu_mua + w.xu_thuong + (w.xu_qua || 0)} <span>Xu Go!</span></b><em>${w.xu_qua ? `${w.xu_qua} tặng · ` : ''}${w.xu_thuong} thưởng · ${w.xu_mua} mua${active ? ` · ${active} voucher dùng được` : ''}</em></div><span class="light-btn">Mở Túi Xu →</span></a>` : '';
  const links = [
    ['#saved', 'star', 'Địa điểm đã lưu', `${state.saved.size} nơi`],
    ['/events/?tab=saved', 'calendar', 'Sự kiện đã lưu', 'Lịch của bạn'],
    ['/guest/', 'chat', 'Hỏi trợ lý Mai', 'Tìm, chỉ đường, gợi ý'],
    ['/scan/', 'qr', 'Quét QR màn hình', 'Check-in toà nhà'],
    ['/scan/#ma-cua-toi', 'qr', 'Mã của tôi', 'Đưa vào máy quét của màn hình'],
    ['/partner', 'ad', 'Đăng quảng cáo', 'Lên màn hình Xanh24 Go!'],
    ['/cms/login?partner=1', 'pin', 'Ghim đối tác', 'Đưa cửa hàng lên bản đồ'],
  ];
  return `<div class="page-title"><div class="eyebrow">Tài khoản cá nhân</div><h1>Góc của ${esc(name.split(/\s+/).pop())}</h1></div><div class="profile-layout">
    ${wallet}${card}<div id="homeBox"></div>
    <section class="section"><div class="me-links">${links.map(([href, ic, t, s]) => `<a href="${href}"><span class="shortcut-icon">${icon(ic, 20)}</span><span><b>${t}</b><small>${s}</small></span></a>`).join('')}</div></section>
    <details class="panel me-pw"><summary>Đổi mật khẩu</summary><form id="pwForm"><div class="form-field"><label for="currentPassword">Mật khẩu hiện tại</label><input id="currentPassword" type="password" autocomplete="current-password" required></div><div class="form-field"><label for="newPassword">Mật khẩu mới</label><input id="newPassword" type="password" autocomplete="new-password" required minlength="8"></div><button type="submit" class="primary-btn">Đổi mật khẩu</button></form></details>
    <button type="button" class="outline-btn me-out" data-action="logout">Đăng xuất</button></div>`;
}

/* ---------- Túi Xu “Xanh24 Go!” (chỉ hiện khi máy chủ bật XANH24_XU) ----------
   Xu là điểm thưởng nội bộ, không phải tiền. Ba loại: Xu tặng (quà chào mừng, chỉ mời Mai), Xu thưởng (Mai tặng) và Xu mua (nạp tiền). */
const XU_BK = { qua: 'Xu Go! tặng', thuong: 'Xu Go! thưởng', mua: 'Xu Go! mua' };
const TST = { PENDING: 'Chờ chuyển tiền', PAID: 'Đã cộng Xu', CANCELLED: 'Đã huỷ' };
const qrSvg = m => { const n = m.length, q = 4; let d = ''; m.forEach((row, y) => { for (let x = 0; x < n; x++) if (row[x] === '1') d += `M${x + q} ${y + q}h1v1h-1z`; });
  return `<svg viewBox="0 0 ${n + 2 * q} ${n + 2 * q}" shape-rendering="crispEdges" role="img" aria-label="Mã QR chuyển khoản"><rect width="100%" height="100%" fill="#fff"/><path d="${d}" fill="#0d2240"/></svg>`; };
/* Lưu ảnh QR (iPhone/Android: bảng chia sẻ → "Lưu hình ảnh" vào thư viện Ảnh) và Thanh toán ngay (mở app ngân hàng / ví) — /js/x24-pay.js */
function qrDownload(p) {
  if (!p || !p.qr || !p.qr.m) return;
  if (window.X24Pay) return window.X24Pay.saveQr(p);
  toast('Bạn chụp màn hình mã QR rồi quét trong app ngân hàng nhé.');
}
function payNow(p) {
  if (!p) return;
  if (window.X24Pay) return window.X24Pay.payNow(p);
  toast('Mở app ngân hàng → Quét QR để thanh toán nhé.');
}
const XU_KIND = { welcome: 'Quà chào mừng', earn: 'Mai tặng', gift: 'Mời Mai cốc nước', redeem: 'Đổi voucher', topup: 'Nạp Xu', adjust: 'Điều chỉnh', refund: 'Hoàn Xu', expire: 'Hết hạn' };
const VST = { ACTIVE: 'Dùng được', USING: 'Đang dùng', USED: 'Đã dùng', EXPIRED: 'Hết hạn', CANCELLED: 'Đã huỷ' };
const vnd = n => `${Number(n || 0).toLocaleString('vi-VN')}đ`;
const fdt = s => { const d = /^\d{9,11}$/.test(String(s)) ? new Date(s * 1000) : new Date(String(s || '').replace(' ', 'T')); return isNaN(d) ? esc(s || '') : d.toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }); };
function xuView() {
  const w = state.xu;
  if (!w) return empty('Túi Xu chưa mở', 'Túi Xu “Xanh24 Go!” sẽ sớm có mặt. Bạn quay lại sau nhé.', '<a class="primary-btn" href="#discover">Về trang chính</a>');
  const total = w.xu_mua + w.xu_thuong;
  const tp = w.topup || {}, pay = state.xuPay;
  const payBox = pay ? `<div class="xu-pay"><div class="xu-qr">${pay.qr && pay.qr.m ? qrSvg(pay.qr.m) : ''}</div><div class="xu-pay-info">
      <b>${vnd(pay.amount_vnd)} → ${Number(pay.xu_amount).toLocaleString('vi-VN')} Xu Go! mua</b>
      <p>Bấm <b>Thanh toán ngay</b> để mở app ngân hàng / ví trên máy (có sẵn số tiền và nội dung), hoặc quét mã QR. Nếu chuyển tay, ghi <b>đúng nội dung</b>:</p>
      <div class="xu-code">${esc(pay.transfer_content || pay.code)}</div>
      ${pay.bank ? `<p class="subtle">${esc(pay.bank.bank_name)} · ${esc(pay.bank.account_no)}${pay.bank.holder ? ` · ${esc(pay.bank.holder)}` : ''}</p>` : ''}
      <p class="subtle">Trạng thái: <b>${TST[pay.status || 'PENDING'] || esc(pay.status)}</b>. ${pay.auto ? 'Chuyển <b>đúng số tiền</b> vào số tài khoản riêng của đơn này, tiền về là Xu tự cộng và trang tự báo.' : 'Xanh24 đối chiếu tiền về rồi mới cộng Xu.'}</p>
      <div class="inline-actions"><button type="button" class="primary-btn" data-action="xu-topup-pay">💳 Thanh toán ngay</button><button type="button" class="outline-btn" data-action="xu-topup-dl">⬇️ Tải ảnh QR</button><button type="button" class="outline-btn" data-action="xu-topup-ask">👪 Nhờ người thân trả hộ</button><button type="button" class="outline-btn" data-action="xu-topup-check" data-code="${esc(pay.code)}">Kiểm tra</button><button type="button" class="outline-btn" data-action="xu-topup-close">Đóng</button><button type="button" class="outline-btn xu-cancel" data-action="xu-topup-cancel" data-code="${esc(pay.code)}">Huỷ đơn</button></div></div></div>` : '';
  const orders = (w.topups || []).map(t => `<li><span><b>${vnd(t.amount_vnd)} → ${t.xu_amount} Xu Go!</b><small>Mã ${esc(t.code)} · ${fdt(t.created_at)} · ${TST[t.status] || esc(t.status)}</small></span>${t.status === 'PENDING' ? `<span class="xu-acts"><button type="button" class="outline-btn" data-action="xu-topup-open" data-code="${esc(t.code)}">Mở QR</button><button type="button" class="outline-btn xu-cancel" data-action="xu-topup-cancel" data-code="${esc(t.code)}">Huỷ đơn</button></span>` : ''}</li>`).join('');
  const topup = tp.on ? `<section class="panel xu-topup"><h2>Nạp Xu Go!</h2><p class="panel-intro">${Number(tp.vnd_per_xu || 100).toLocaleString('vi-VN')}đ = 1 Xu Go! mua. Xu Go! mua dùng mời Mai và đổi Voucher Xanh24, không đổi lại thành tiền.</p>
      ${tp.promo ? `<p class="xu-promo">🎉 <b>${esc(tp.promo.title || 'Khuyến mại nạp Xu')}</b>: tặng thêm ${tp.promo.bonus_pct}% Xu thưởng${tp.promo.min_vnd ? ` cho đơn từ ${vnd(tp.promo.min_vnd)}` : ''}${tp.promo.until ? `, đến hết ${tp.promo.until.slice(8, 10)}/${tp.promo.until.slice(5, 7)}` : ''}.</p>` : ''}
      <div class="xu-packs">${(tp.packs || []).map(a => { const x = Math.floor(a / (tp.vnd_per_xu || 100)), bo = tp.promo && a >= (tp.promo.min_vnd || 0) ? Math.floor(x * tp.promo.bonus_pct / 100) : 0;
        return `<button type="button" class="outline-btn" data-action="xu-topup" data-amt="${a}">${vnd(a)}<small>${x.toLocaleString('vi-VN')} Xu Go!${bo ? ` + ${bo.toLocaleString('vi-VN')} thưởng` : ''}</small></button>`; }).join('')}</div>
      ${payBox}${orders ? `<ul class="xu-list">${orders}</ul>` : ''}</section>` : '';
  const earn = (w.earn || []).map(e => `<li><span>${esc(e.label)}</span><b>+${e.xu} Xu Go!</b><small>${e.once ? (e.left ? 'Một lần' : 'Đã nhận') : `Còn ${e.left} lượt hôm nay`}</small></li>`).join('');
  const cat = (w.voucher_catalog || []).map(v => { const can = v.small ? total >= v.xu_cost : w.xu_mua >= v.xu_cost;
    return `<div class="xu-v"><b>${esc(v.name)}</b><small>Giảm ${vnd(v.value_vnd)}${v.min_order_vnd ? ` cho đơn từ ${vnd(v.min_order_vnd)}` : ''} · dùng trong ${v.days_valid} ngày${v.note ? ` · ${esc(v.note)}` : ''}</small>
      <div class="xu-v-foot"><span>${v.xu_cost} Xu Go!${v.small ? '' : ' mua'}</span><button type="button" class="primary-btn" data-action="xu-redeem" data-code="${esc(v.code)}" ${can ? '' : 'disabled'}>Đổi</button></div></div>`; }).join('');
  const mine = (w.vouchers || []).map(v => `<li><span><b>${esc(v.name)}</b><small>Mã ${esc(v.code)} · ${VST[v.status] || esc(v.status)}${v.status === 'ACTIVE' ? ` · hạn ${fdt(v.expires_at)}` : ''}</small></span><b>${vnd(v.value_vnd)}</b></li>`).join('');
  const hist = (w.history || []).map(h => `<li><span>${esc(h.reason || XU_KIND[h.kind] || h.kind)}<small>${fdt(h.created_at)} · ${XU_BK[h.bucket] || 'Xu Go!'}</small></span><b class="${h.amount > 0 ? 'xu-plus' : 'xu-minus'}">${h.amount > 0 ? '+' : ''}${h.amount}</b></li>`).join('');
  return `<div class="page-title"><div class="eyebrow">Túi Xu “Xanh24 Go!” · 100đ = 1 Xu Go!</div><h1>Túi Xu của bạn</h1><p>${esc(w.terms)}</p></div>
    <div class="xu-bal xu-bal3"><div class="xu-gift"><small>Xu Go! tặng</small><b>${w.xu_qua || 0}</b><span>Quà chào mừng, dùng để mời Mai cốc nước</span></div><div><small>Xu Go! thưởng</small><b>${w.xu_thuong}</b><span>Mai tặng khi bạn dùng Xanh24</span></div><div><small>Xu Go! mua</small><b>${w.xu_mua}</b><span>${tp.on ? 'Nạp bằng QR chuyển khoản' : 'Nạp Xu Go! sắp có'}</span></div></div>
    ${topup}
    ${w.has_phone ? '' : '<div class="notice-panel"><div><h3>Thêm số điện thoại để nhận Xu Go!</h3><p>Mỗi số điện thoại nhận Xu Go! thưởng một lần cho mỗi việc, để công bằng cho mọi người.</p></div><a class="primary-btn" href="#profile">Thêm số</a></div>'}
    <div class="profile-layout xu-grid">
      <section class="panel"><h2>Nhận Xu Go! thưởng</h2><p class="panel-intro">Mai tặng Xu Go! khi bạn làm những việc này. Mai không bao giờ ép bạn mời hay mua.</p><ul class="xu-list">${earn || '<li>Chưa có</li>'}</ul></section>
      <section class="panel"><h2>Đổi Voucher Xanh24</h2><p class="panel-intro">Voucher Xanh24 chỉ dùng trên Xanh24. Voucher nhỏ trừ Xu Go! thưởng trước rồi mới tới Xu Go! mua; voucher lớn chỉ dùng Xu Go! mua.</p>${cat || '<p class="subtle">Chưa có voucher để đổi.</p>'}</section>
      <section class="panel"><h2>Voucher của tôi</h2><ul class="xu-list">${mine || '<li class="subtle">Bạn chưa đổi voucher nào.</li>'}</ul><p class="subtle">Đưa mã voucher cho quầy khi thanh toán. Mỗi mã chỉ dùng được một lần.</p></section>
      <section class="panel"><h2>Lịch sử Xu Go!</h2><ul class="xu-list">${hist || '<li class="subtle">Chưa có giao dịch.</li>'}</ul>
        <label class="xu-opt"><input type="checkbox" id="xuBoard" ${w.board_ok ? 'checked' : ''}> Hiện tên mình trong bảng "Người cảm ơn Mai" (không hiện số Xu Go!)</label></section>
    </div>`;
}
async function loadXu() { try { state.xu = await api('/api/xu/me'); } catch { state.xu = null; } }
async function xuTopup(amount, btn) {
  btn.disabled = true;
  try {
    state.xuPay = await api('/api/xu/topup', { method: 'POST', body: { amount_vnd: amount, idem: `t${amount}${Date.now()}` } });
    await loadXu(); render(); xuPayShow();
  } catch (error) { btn.disabled = false; toast(error.message); }
}
async function xuTopupOpen(code, check) {
  try {
    const r = await api(`/api/xu/topup/${encodeURIComponent(code)}`);
    if (r.status !== 'PENDING') return xuPayDone(r);
    state.xuPay = r; render(); if (!check) xuPayShow(); if (check) toast('Xanh24 chưa nhận được tiền. Bạn kiểm tra lại sau ít phút nhé.');
  } catch (error) { toast(error.message); }
}
/* Khung QR nằm phía trên danh sách đơn: cuộn tới để người dùng thấy đơn vừa mở. */
function xuPayShow() { $('.xu-pay')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); xuPayWatch(); }
/* Đơn có số tài khoản riêng: hỏi tiền về chưa cho tới khi xong (js/x24-pay.js). Mã đơn được nhớ lại, phòng khi máy tải lại trang lúc khách đang ở app ngân hàng. */
const XU_WAIT = 'x24_xu_wait';
let xuPayStop = null;
function xuPayWatch() {
  if (xuPayStop) xuPayStop();
  const p = state.xuPay; if (!p || !p.auto || !window.X24Pay) return;
  try { localStorage.setItem(XU_WAIT, p.code); } catch { /* bỏ qua */ }
  xuPayStop = window.X24Pay.watch(async () => { const r = await api(`/api/xu/topup/${encodeURIComponent(p.code)}?st=1`); return r.status !== 'PENDING' && r; }, r => xuPayDone(r));
}
function xuWaitClear() { if (xuPayStop) { xuPayStop(); xuPayStop = null; } try { localStorage.removeItem(XU_WAIT); } catch { /* bỏ qua */ } }
async function xuPayDone(r) {
  xuWaitClear(); state.xuPay = null;
  if (r.status === 'PAID' && window.X24Pay) window.X24Pay.paid('Thanh toán thành công', `Đã cộng ${Number(r.xu_amount).toLocaleString('vi-VN')} Xu Go! vào Túi Xu của bạn.`);
  else toast(r.status === 'PAID' ? `Đã cộng ${r.xu_amount} Xu Go! vào Túi Xu` : 'Đơn nạp đã huỷ');
  await loadXu(); render();
}
async function xuWaitCheck() {
  let code = ''; try { code = localStorage.getItem(XU_WAIT) || ''; } catch { /* bỏ qua */ }
  if (!code || state.xuPay) return;
  try { const r = await api(`/api/xu/topup/${encodeURIComponent(code)}?st=1`); if (r.status === 'PENDING') return xuTopupOpen(code); if (r.status === 'PAID') return xuPayDone(r); } catch { /* đơn của tài khoản khác */ }
  xuWaitClear();
}
/* Huỷ đơn chưa chuyển tiền: bấm hai lần để tránh huỷ nhầm. */
async function xuTopupCancel(code, btn) {
  if (!btn.dataset.sure) {
    btn.dataset.sure = '1'; btn.textContent = 'Bấm lần nữa để huỷ';
    setTimeout(() => { if (btn.isConnected && !btn.disabled) { delete btn.dataset.sure; btn.textContent = 'Huỷ đơn'; } }, 4000);
    return;
  }
  btn.disabled = true;
  let msg = 'Đã huỷ đơn nạp. Bạn đừng chuyển tiền theo mã QR cũ nữa nhé.';
  try { await api(`/api/xu/topup/${encodeURIComponent(code)}/cancel`, { method: 'POST', body: {} }); if (state.xuPay && state.xuPay.code === code) { xuWaitClear(); state.xuPay = null; } } catch (error) { msg = error.message; }
  await loadXu(); render(); $('.xu-topup .xu-list')?.scrollIntoView({ block: 'center' }); toast(msg);  // khung QR vừa mất: giữ người dùng ở danh sách đơn
}
async function xuRedeem(code, btn) {
  btn.disabled = true;
  try {
    const r = await api('/api/xu/redeem', { method: 'POST', body: { code, idem: `r${code}${Date.now()}` } });
    await loadXu(); render(); toast(`Đã đổi voucher. Mã của bạn: ${r.voucher.code}`);
  } catch (error) { btn.disabled = false; toast(error.message); }
}

// Vùng quảng cáo Nền tảng Xanh24 Go! (web/js/x24-ads.js): quảng cáo dọc 9:16.
// Máy tính rộng: hai cột hai bên. Hẹp hơn / điện thoại: dải thẻ dọc (Khám phá: trước mục đầu tiên, trang khác: cuối trang).
function placeAd(current) {
  if (!window.x24Ads) return;
  const view = $('#view'), ref = current === 'discover' ? view.querySelector('.section .section-heading')?.closest('.section') : null;
  view.insertBefore(window.x24Ads.zone('user', 'strip', 'x24ad-user rh'), ref);
  window.x24Ads.rails('#view', 76); // máy tính màn rộng: cột quảng cáo dọc hai bên (dải trên bị ẩn khi có cột)
  window.x24Ads.place();
}

function render() {
  const page = location.hash.replace(/^#/, '') || 'discover';
  const current = ['discover', 'browse', 'saved', 'profile', 'xu'].includes(page) ? page : 'discover';
  $('#view').innerHTML = ({ discover, browse, saved: savedView, profile, xu: xuView })[current]();
  placeAd(current);
  if (window.X24Address) X24Address.mount($('#homeBox'));
  $$('[data-nav]').forEach(link => link.classList.toggle('active', link.dataset.nav === current || (current === 'browse' && link.dataset.nav === 'discover')));
  $('#accountName').textContent = state.user.full_name || state.user.username;
  $('#avatar').textContent = (state.user.full_name || state.user.username).trim().charAt(0).toUpperCase();
  $('#searchInput').value = state.query;
  document.title = `${current === 'saved' ? 'Đã lưu' : current === 'profile' ? 'Cá nhân' : current === 'xu' ? 'Túi Xu Go!' : 'Khám phá'} · Xanh24 Go!`;
}

async function openPlace(id) {
  try {
    const place = await api(`/api/public/pois/${id}`);
    state.detail = place;
    renderDetail();
    $('#placeDialog').showModal();
    loadReviews(id);
  } catch (error) { toast(error.message); }
}
// Bài viết địa danh: đoạn cách nhau một dòng trống, dòng "## " là tiêu đề mục, dòng "- " là gạch đầu dòng
function article(text) {
  return String(text || '').split(/\n{2,}/).map(block => {
    const lines = block.split('\n');
    let head = '';
    if (/^##\s+/.test(lines[0])) head = `<h3>${esc(lines.shift().replace(/^##\s+/, ''))}</h3>`;
    const items = lines.filter(line => /^-\s+/.test(line));
    const body = items.length === lines.length && items.length
      ? `<ul>${items.map(line => `<li>${esc(line.replace(/^-\s+/, ''))}</li>`).join('')}</ul>`
      : lines.length ? `<p>${esc(lines.join('\n'))}</p>` : '';
    return head + body;
  }).join('');
}
function credit(place) {
  const c = place.images?.[0]?.credit;
  if (!c || !(c.author || c.license)) return '';
  const page = safeLink(c.page);
  const lic = safeLink(c.license_url);
  return `<p class="photo-credit">Ảnh: ${page ? `<a href="${esc(page)}" target="_blank" rel="noopener noreferrer">${esc(c.author || 'Không rõ tác giả')}</a>` : esc(c.author || 'Không rõ tác giả')}${c.license ? ` · ${lic ? `<a href="${esc(lic)}" target="_blank" rel="noopener noreferrer">${esc(c.license)}</a>` : esc(c.license)}` : ''}${c.source ? ` · ${esc(c.source)}` : ''}</p>`;
}
function sources(place) {
  const list = (place.extra?.sources || []).map(s => ({ title: s.title, url: safeLink(s.url) })).filter(s => s.url);
  if (!list.length) return '';
  return `<div class="detail-sources"><h3>Nguồn tham khảo</h3><ul>${list.map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer nofollow">${esc(s.title || s.url)}</a></li>`).join('')}</ul>${place.extra?.updated ? `<p>Thông tin cập nhật ${esc(place.extra.updated)}. Giờ mở cửa, giá vé có thể thay đổi, nên kiểm tra lại trước khi đi.</p>` : ''}</div>`;
}
// Đánh giá của người dùng Xanh24 (server/poi_reviews.py): 1–5 sao + nhận xét
const rate = n => Number(n || 0).toFixed(1).replace('.', ',');
const starRow = n => `<span class="rv-stars">${[1, 2, 3, 4, 5].map(i => `<span class="${i <= Math.round(n) ? 'on' : ''}">★</span>`).join('')}</span>`;
state.reviews = {}; state.rvDraft = {};
const draftOf = id => (state.rvDraft[id] = state.rvDraft[id] || { stars: state.reviews[id]?.mine?.stars || 0, comment: state.reviews[id]?.mine?.comment || '' });
async function loadReviews(id) {
  try { state.reviews[id] = await api(`/api/public/pois/${id}/reviews`, { headers: state.token ? { Authorization: `Bearer ${state.token}` } : {} }); }
  catch { state.reviews[id] = { enabled: false }; }
  if (state.detail?.id === id) paintReviews();
}
function paintReviews() { const box = $('#rvUser'); if (box && state.detail) box.outerHTML = reviewsBlock(state.detail); }
function reviewsBlock(place) {
  const r = state.reviews[place.id];
  if (!r) return '<div id="rvUser" class="rv-box"><p class="rv-note">Đang tải đánh giá…</p></div>';
  if (r.enabled === false) return '<div id="rvUser"></div>';
  const d = draftOf(place.id);
  const head = r.n ? `<div class="rv-sum"><b>${rate(r.avg)}</b><span>${starRow(r.avg)}<small>${r.n} lượt đánh giá</small></span></div>` : '<p class="rv-note">Chưa có đánh giá nào. Hãy là người đầu tiên chấm sao nơi này!</p>';
  const form = `<div class="rv-form"><div class="rv-pick">${[1, 2, 3, 4, 5].map(n => `<button type="button" class="${n <= d.stars ? 'on' : ''}" data-action="rv-star" data-n="${n}" aria-label="${n} sao">★</button>`).join('')}<small>${r.mine ? 'Đánh giá của bạn' : 'Chạm để chấm sao'}</small></div><textarea id="rvUserText" maxlength="1000" rows="3" placeholder="Chia sẻ trải nghiệm của bạn (không bắt buộc)">${esc(d.comment)}</textarea><div class="rv-btns"><button type="button" class="primary-btn" data-action="rv-send">${r.mine ? 'Cập nhật đánh giá' : 'Gửi đánh giá'}</button>${r.mine ? '<button type="button" class="outline-btn" data-action="rv-del">Xoá</button>' : ''}</div>${r.mine?.status === 'hidden' ? '<p class="rv-note">Nhận xét của bạn đang bị ẩn do chưa phù hợp quy định.</p>' : ''}</div>`;
  const items = (r.items || []).map(x => `<div class="rv-item"><div class="rv-who"><b>${esc(x.name)}${x.mine ? ' (bạn)' : ''}</b>${starRow(x.stars)}<small>${new Date(x.updated_at * 1000).toLocaleDateString('vi-VN')}</small></div>${x.comment ? `<p>${esc(x.comment)}</p>` : ''}</div>`).join('');
  return `<div id="rvUser" class="rv-box"><h3>Đánh giá của người dùng Xanh24</h3>${head}${form}${items ? `<div class="rv-list">${items}</div>` : ''}</div>`;
}
async function sendReview(del = false) {
  const place = state.detail; if (!place) return;
  const d = draftOf(place.id); d.comment = $('#rvUserText')?.value ?? d.comment;
  if (!del && !d.stars) { toast('Hãy chọn số sao trước'); return; }
  try {
    const r = await api(`/api/user/reviews/${place.id}`, del ? { method: 'DELETE' } : { method: 'POST', body: { stars: d.stars, comment: d.comment } });
    state.reviews[place.id] = r; delete state.rvDraft[place.id];
    place.rating = r.n ? { avg: r.avg, n: r.n } : null;
    const card = state.pois.find(x => x.id === place.id); if (card) card.rating = place.rating;
    renderDetail();
    toast(del ? 'Đã xoá đánh giá' : 'Cảm ơn bạn đã đánh giá!');
  } catch (error) { toast(error.message); }
}
document.addEventListener('input', event => { if (event.target.id === 'rvUserText' && state.detail) draftOf(state.detail.id).comment = event.target.value; });

function renderDetail() {
  const place = state.detail;
  if (!place) return;
  const website = safeLink(place.website);
  const phone = String(place.phone || '').replace(/[^+\d]/g, '');
  $('#placeDialog').innerHTML = `${media(place, true)}${credit(place)}<button type="button" class="detail-close" data-action="close-detail" aria-label="Đóng">${icon('close', 20)}</button><div class="detail-body"><div class="place-meta" style="--accent:${color(place.category)}"><span>${esc(category(place.category).name || 'Địa điểm')}</span><span>${esc(place.ward_name || wardName(place.ward_slug) || 'Hà Nội')}</span></div><h2>${esc(place.name)}</h2>${place.rating ? `<p class="rv-chip">★ ${rate(place.rating.avg)} · ${place.rating.n} đánh giá</p>` : ''}<p class="detail-address">${esc(place.address || '')}</p><div class="detail-facts">${place.hours ? `<div>${icon('clock', 18)}<span>${esc(place.hours)}</span></div>` : ''}${phone ? `<div>${icon('phone', 18)}<a href="tel:${esc(phone)}">${esc(place.phone)}</a></div>` : ''}${website ? `<div>${icon('globe', 18)}<a href="${esc(website)}" target="_blank" rel="noopener noreferrer">Website địa điểm</a></div>` : ''}${place.extra?.price ? `<div>${icon('info', 18)}<span>${esc(place.extra.price)}</span></div>` : ''}${place.extra?.closed ? `<div>${icon('calendar', 18)}<span>Nghỉ: ${esc(place.extra.closed)}</span></div>` : ''}${place.vr360 ? `<div>${icon('vr', 18)}<span>Có tham quan 360° trên bản đồ</span></div>` : ''}</div>${place.extra?.hn || place.extra?.article ? `<div class="detail-article">${article(place.description)}</div>${sources(place)}` : place.description ? `<p class="detail-description">${esc(place.description)}</p>` : ''}${reviewsBlock(place)}<div class="detail-actions"><a class="primary-btn" href="${mapUrl(place)}">${icon('map', 18)} Xem trên bản đồ</a><a class="outline-btn" href="${mapUrl(place, true)}">${icon('route', 18)} Chỉ đường</a><button type="button" class="save-button ${state.saved.has(place.id) ? 'saved' : ''}" data-action="save" data-id="${place.id}">${icon('star', 18)} ${state.saved.has(place.id) ? 'Đã lưu' : 'Lưu địa điểm'}</button></div></div>`;
}

function updateDays() {
  const year = Number($('#birthYear')?.value), month = Number($('#birthMonth')?.value), day = $('#birthDay');
  if (!day) return;
  const selected = Number(day.value);
  day.innerHTML = numberOptions(1, daysIn(year, month), selected, 'Ngày');
  day.disabled = !month;
}

async function toggleSave(id) {
  const wasSaved = state.saved.has(id);
  try {
    await api(`/api/user/saved/${id}`, { method: wasSaved ? 'DELETE' : 'POST' });
    if (wasSaved) state.saved.delete(id); else state.saved = new Set([id, ...state.saved]);
    render();
    if ($('#placeDialog').open) renderDetail();
    toast(wasSaved ? 'Đã bỏ lưu địa điểm' : 'Đã lưu địa điểm');
  } catch (error) { toast(error.message); }
}

function useLocation() {
  if (!navigator.geolocation) { toast('Trình duyệt không hỗ trợ lấy vị trí'); return; }
  navigator.geolocation.getCurrentPosition(position => {
    state.geo = { lat: position.coords.latitude, lng: position.coords.longitude };
    render();
    toast('Đã cập nhật các địa điểm gần bạn');
  }, () => toast('Không lấy được vị trí. Bạn có thể chọn khu vực trong mục Cá nhân.'),
  { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
}

document.addEventListener('click', event => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  const action = button.dataset.action;
  if (action === 'open') openPlace(Number(button.dataset.id));
  if (action === 'save') toggleSave(Number(button.dataset.id));
  if (action === 'browse-category') {
    state.category = button.dataset.category;
    state.query = '';
    location.hash = '#browse';
    render();
  }
  if (action === 'use-location') useLocation();
  if (action === 'reset-filters') { state.category = ''; state.ward = ''; state.query = ''; render(); }
  if (action === 'close-detail') $('#placeDialog').close();
  if (action === 'rv-star' && state.detail) { const d = draftOf(state.detail.id); d.comment = $('#rvUserText')?.value ?? d.comment; d.stars = Number(button.dataset.n); paintReviews(); }
  if (action === 'rv-send') sendReview();
  if (action === 'rv-del') sendReview(true);
  if (action === 'edit-profile') { state.editProfile = true; render(); return; }
  if (action === 'edit-cancel') { state.editProfile = false; render(); return; }
  if (action === 'xu-redeem') { const b = event.target.closest('[data-action]'); xuRedeem(b.dataset.code, b); return; }
  if (action === 'xu-topup') { const b = event.target.closest('[data-action]'); xuTopup(+b.dataset.amt, b); return; }
  if (action === 'xu-topup-open' || action === 'xu-topup-check') { xuTopupOpen(event.target.closest('[data-action]').dataset.code, action === 'xu-topup-check'); return; }
  if (action === 'xu-topup-cancel') { const b = event.target.closest('[data-action]'); xuTopupCancel(b.dataset.code, b); return; }
  if (action === 'xu-topup-close') { xuWaitClear(); state.xuPay = null; render(); return; }
  if (action === 'xu-topup-dl') { qrDownload(state.xuPay); return; }
  if (action === 'xu-topup-ask') { if (window.X24Pay && state.xuPay) window.X24Pay.askFamily({ ...state.xuPay, ask: { kind: 'xu', ref: state.xuPay.code } }); return; }
  if (action === 'xu-topup-pay') { payNow(state.xuPay); return; }
  if (action === 'logout') {  // máy này thôi nhận thông báo tin nhắn của tài khoản vừa rời
    const off = window.X24Notify ? window.X24Notify.logout() : Promise.resolve();
    X24Auth.clear(); off.finally(() => location.assign('/cms/login'));
  }
});
$('#placeDialog').addEventListener('click', event => { if (event.target === $('#placeDialog')) $('#placeDialog').close(); });
$('#searchForm').addEventListener('submit', event => {
  event.preventDefault();
  state.query = $('#searchInput').value.trim();
  state.category = '';
  state.ward = '';
  location.hash = '#browse';
  render();
});
document.addEventListener('change', event => {
  if (event.target.id === 'categoryFilter') { state.category = event.target.value; render(); }
  if (event.target.id === 'wardFilter') { state.ward = event.target.value; render(); }
  if (['birthYear', 'birthMonth'].includes(event.target.id)) updateDays();
  if (event.target.id === 'xuBoard') api('/api/xu/board', { method: 'POST', body: { on: event.target.checked } }).then(() => { state.xu.board_ok = event.target.checked; toast('Đã lưu'); }).catch(error => toast(error.message));
});
document.addEventListener('submit', async event => {
  if (event.target.id === 'profileForm') {
    event.preventDefault();
    const year = $('#birthYear').value, month = $('#birthMonth').value, day = $('#birthDay').value;
    if ((year || month || day) && !(year && month && day)) { toast('Cần chọn đủ năm, tháng và ngày sinh, hoặc để trống cả ba'); return; }
    try {
      const result = await api('/api/cms/profile', { method: 'PUT', body: {
        full_name: $('#profileName').value,
        birth_date: year ? `${year}-${month.padStart(2, '0')}-${day.padStart(2, '0')}` : '',
        gender: $('#profileGender').value, email: $('#profileEmail').value, phone: $('#profilePhone').value,
      } });
      state.user = result.user; state.editProfile = false;
      if (result.xu) await loadXu();
      render();
      toast(result.xu ? `Đã lưu hồ sơ. Mai tặng bạn ${result.xu} Xu Go! 💚` : 'Đã lưu hồ sơ');
    } catch (error) { toast(error.message); }
  }
});
document.addEventListener('submit', async event => {
  if (event.target.id !== 'pwForm') return;
  event.preventDefault();
  const u = state.user;
  try {
    const result = await api('/api/cms/profile', { method: 'PUT', body: { full_name: u.full_name || '', birth_date: u.birth_date || '', gender: u.gender || '', email: u.email, phone: u.phone || '',
      current_password: $('#currentPassword').value, new_password: $('#newPassword').value } });
    state.user = result.user; render(); toast('Đã đổi mật khẩu');
  } catch (error) { toast(error.message); }
});
window.addEventListener('hashchange', () => { if (state.user) { render(); window.scrollTo(0, 0); if (location.hash === '#xu') xuWaitCheck(); } });

async function start() {
  $$('[data-icon]').forEach(element => { element.innerHTML = icon(element.dataset.icon, 22); });
  $('#searchIcon').innerHTML = icon('search', 19);
  if (!state.token) { location.replace('/cms/login'); return; }
  try {
    state.user = (await api('/api/cms/me')).user;
    if (state.user.role !== 'USER') {
      location.replace(state.user.role === 'OWNER' ? '/dashboard/kiosk' : '/dashboard/admin');
      return;
    }
    const [bootstrap, places, saved] = await Promise.all([
      api('/api/public/bootstrap'), api('/api/public/pois'), api('/api/user/saved'), loadXu(),
    ]);
    state.categories = bootstrap.categories || [];
    state.wards = bootstrap.wards || [];
    state.pois = places.items || [];
    state.saved = new Set(saved.items || []);
    render();
    if (location.hash === '#xu') xuWaitCheck();
  } catch (error) {
    if (error.status === 401) {  // mã này hết hạn: còn mã khác (đăng nhập ở Mai, Sự kiện) thì dùng mã đó
      state.token = X24Auth.drop(state.token);
      if (state.token) return start();
      location.replace('/cms/login'); return;
    }
    $('#view').innerHTML = empty('Chưa tải được dữ liệu', error.message, '<button type="button" class="primary-btn" data-action="retry">Thử lại</button>');
  }
}
document.addEventListener('click', event => { if (event.target.closest('[data-action="retry"]')) start(); });
X24Auth.onChange(token => { if (token !== state.token) location.reload(); });  // đăng xuất, đổi tài khoản ở thẻ khác hoặc trong cửa sổ Mai
start();
