/* Mai nhắc cắm sạc, mọi trang người dùng (x24-tabbar.js nạp ở trang ngoài cùng). Đang mở ô chat với Mai: nhắn vào ô chat; trang khác: thẻ báo đầu trang. Kèm giọng Mai.
 * App Xanh24 Go! tự theo dõi pin rồi gọi window.x24Batt(mức pin), 0 = vừa cắm sạc (android/go/.../Charge.kt). Trình duyệt cho xem pin (Chrome trên Android) thì trang tự theo dõi,
 * cùng các mức với android/chung/kotlin/LowBattery.kt. iPhone, Firefox không cho trang xem pin. */
(function () {
  'use strict';
  if (window.x24Batt || window.self !== window.top) return;
  var QUIET = 'x24_batt_quiet', TOLD = 'x24_batt_told';
  var get = function (k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } }, put = function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} };
  var APP = !!(window.X24GoCan && window.X24GoCan.batt && window.X24GoPort), box = null, off = 0;

  /** Trang có ô chat đang mở: chính trang này hoặc cửa sổ Mai. */
  function chat() {
    if (window.maiTell) return window;
    var s = document.querySelector('#x24mai.open:not(.mini) iframe'); try { return s && s.contentWindow.maiTell ? s.contentWindow : null; } catch (e) { return null; }
  }
  function shut() { clearTimeout(off); if (box) box.remove(); box = null; }
  function speak(t) {
    var go = function () { if (window.MaiSpeak && !document.hidden) window.MaiSpeak.say(t, 'vi', {}); };
    if (window.MaiSpeak) return go();
    var s = document.createElement('script'); s.src = '/js/mai-speak.js'; s.onload = go; document.head.appendChild(s);
  }
  function quiet(on) { put(QUIET, on ? '1' : '0'); if (APP) window.X24GoPort.postMessage(JSON.stringify({ k: 'batt', voice: !on })); }
  function card(level, text) {
    shut();
    box = document.createElement('div'); box.setAttribute('role', 'alert');
    box.style.cssText = 'position:fixed;z-index:2147483001;left:12px;right:12px;top:calc(12px + env(safe-area-inset-top));max-width:460px;margin:auto;background:#fff;color:#111827;border-radius:18px;box-shadow:0 14px 40px rgba(11,32,58,.28);padding:12px 14px;display:flex;gap:12px;align-items:center;font:500 15px/1.4 "Be Vietnam Pro",system-ui,sans-serif';
    var btn = 'min-height:44px;padding:0 14px;border-radius:999px;font:inherit;font-weight:700;cursor:pointer;border:0;';
    box.innerHTML = '<div style="flex:none;width:46px;height:46px;border-radius:14px;background:#FDECEC;color:#B42318;display:grid;place-items:center;font-weight:800;font-size:14px">' + level + '%</div>' +
      '<div style="flex:1;min-width:0"><p style="margin:0 0 6px">' + text + '</p><button type="button" data-ok style="' + btn + 'background:#FF5500;color:#fff">Đã biết</button> ' +
      '<button type="button" data-q style="' + btn + 'background:none;color:#008B3E;padding:0 6px">' + (get(QUIET) === '1' ? 'Đọc thành tiếng' : 'Chỉ nhắc bằng chữ') + '</button></div>';
    box.querySelector('[data-ok]').onclick = shut;
    box.querySelector('[data-q]').onclick = function () { var q = get(QUIET) !== '1'; quiet(q); if (q && window.MaiSpeak) window.MaiSpeak.stop(); shut(); };
    document.body.appendChild(box); off = setTimeout(shut, 30000);
  }
  window.x24Batt = function (level) {
    if (!level) { shut(); return true; }
    if (document.hidden) return false;
    var text = 'Máy còn ' + level + '% pin. Bạn cắm sạc giúp Mai nhé.', loud = get(QUIET) !== '1', w = chat();
    if (w && w.maiTell(text, loud)) return true;
    card(level, text); if (loud) speak(text);
    return true;
  };

  if (APP || !navigator.getBattery) return;
  function step(l, h) { return l <= 5 ? 5 : l <= 10 ? 10 : l <= 20 ? 20 : l <= 30 && h >= 19 ? 30 : 0; }
  navigator.getBattery().then(function (b) {
    function look() {
      var l = Math.round(b.level * 100), h = new Date().getHours(), t = get(TOLD).split('|'), told = +t[0] || 101, at = +t[1] || 0;
      if (b.charging || l > 35) { if (told !== 101) put(TOLD, '101|0'); shut(); return; }
      var s = step(l, h); if (document.hidden || h >= 22 || h < 6 || !s || !(s < told || (l <= 10 && Date.now() - at >= 1800000))) return;
      if (window.x24Batt(l)) put(TOLD, s + '|' + Date.now());
    }
    b.addEventListener('levelchange', look); b.addEventListener('chargingchange', look); document.addEventListener('visibilitychange', look); setTimeout(look, 4000);
  }).catch(function () {});
})();
