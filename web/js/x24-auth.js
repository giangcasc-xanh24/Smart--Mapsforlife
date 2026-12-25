/* Phiên đăng nhập dùng chung cho mọi trang người dùng của xanh24.com. Nhúng ở đầu trang, trước mọi mã đọc phiên.
 * Hai khoá có sẵn trên máy: x24_go_token (Mai, Sự kiện, Xanh24 Go!) và x24_cms_token (/cms/login, trang Cá nhân, trang quản trị).
 * Trước đây mỗi trang tự chọn một khoá, nên một khoá hết hạn che mất khoá còn dùng được. Quy ước ở đây:
 *   token()      mã đăng nhập gần nhất trong hai khoá
 *   me()         hỏi máy chủ "đang là ai": {token, user} hoặc null (chưa đăng nhập). Mã bị từ chối thì bỏ mã đó, thử mã còn lại.
 *                Lỗi mạng, máy chủ bận: báo lỗi (throw), KHÔNG coi là đã đăng xuất.
 *   set(t)       vừa đăng nhập (set(t, true): thay mọi phiên trên máy)      renew(cũ, mới)  gia hạn đúng phiên cũ
 *   drop(t)      mã này hết hạn, trả mã còn lại         clear()         đăng xuất
 *   onChange(fn) đăng nhập / đăng xuất ở trang này, khung Mai hoặc thẻ khác của trình duyệt
 */
(function () {
  'use strict';
  if (window.X24Auth) return;
  var GO = 'x24_go_token', CMS = 'x24_cms_token', fns = [], last = '';
  function get(k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } }
  function put(k, v) { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (e) {} }
  function claims(t) {
    try { return JSON.parse(atob(t.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))) || {}; } catch (e) { return {}; }
  }
  function token() {
    var g = get(GO), c = get(CMS);
    if (!g || !c || g === c) return g || c;
    return (claims(c).iat || 0) > (claims(g).iat || 0) ? c : g;
  }
  function tell() {
    var t = token(); if (t === last) return; last = t;
    fns.forEach(function (f) { try { f(t); } catch (e) { setTimeout(function () { throw e; }); } });
  }
  function set(t, all) {
    /* Khoá CMS đang giữ phiên còn hạn của tài khoản khác (nhân viên, chủ kiosk) thì để nguyên, không đá họ ra */
    var c = claims(get(CMS)), other = c.sub && (c.sub !== claims(t).sub || !c.cms) && c.exp * 1000 > Date.now();
    put(GO, t); if (all || !other) put(CMS, t); tell();
  }
  function renew(old, t) { [GO, CMS].forEach(function (k) { if (get(k) === old) put(k, t); }); tell(); }
  function drop(t) { [GO, CMS].forEach(function (k) { if (get(k) === t) put(k, ''); }); tell(); return token(); }
  function clear() { put(GO, ''); put(CMS, ''); tell(); }
  function me(tries) {
    var t = token(), left = tries == null ? 2 : tries;
    if (!t) return Promise.resolve(null);
    var again = function (e) {
      if (left < 1) throw e;
      return new Promise(function (ok) { setTimeout(ok, left > 1 ? 1500 : 4000); }).then(function () { return me(left - 1); });
    };
    return fetch('/api/cms/me', { headers: { Authorization: 'Bearer ' + t }, cache: 'no-store' }).then(function (r) {
      if (r.status === 401) return drop(t) ? me(tries) : null;
      if (!r.ok) return again(new Error('Máy chủ đang bận (' + r.status + ')'));
      return r.json().then(function (j) { return { token: t, user: j.user }; });
    }, again);
  }
  last = token();
  window.addEventListener('storage', function (e) { if (!e.key || e.key === GO || e.key === CMS) tell(); });
  window.addEventListener('pageshow', tell);   // bấm Quay lại: trang cũ được mở lại nguyên trạng
  window.X24Auth = { token: token, me: me, set: set, renew: renew, drop: drop, clear: clear, onChange: function (f) { fns.push(f); } };
})();
