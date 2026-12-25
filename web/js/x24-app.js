/* Trang Xanh24 mở bên trong app "Xanh24 Go! Cho ông bà" (khung trong web/mai/mai.js). Ở trình duyệt thường thì tệp này không làm gì.
 * App chỉ có một màn hình, nên những thứ trình duyệt tự lo được nối sang app: vị trí, mở Grab / app ngân hàng / trang ngoài, đọc thành tiếng.
 * window.X24App (chỉ có khi ở trong app): {watch, unwatch, link, open, say, clip, ask, size, keep, jobs, box}  box: "fr" thẻ dưới câu trả lời, "sh" cả trang. */
(function () {
  "use strict";
  var P = null, W = window, box = "";
  try { P = W.parent !== W && W.parent.X24MaiApp; box = P && W.frameElement ? W.frameElement.id : ""; } catch (e) { P = null; }
  if (!P) return;
  var A = W.X24App = Object.create(P); A.box = box;
  document.documentElement.classList.add("in-mai");

  var ids = {}, n = 0;
  var pos = function (m) { return {coords: {latitude: m.lat, longitude: m.lng, accuracy: m.acc || 30, heading: m.head == null ? null : m.head, speed: m.spd == null ? null : m.spd, altitude: null, altitudeAccuracy: null}, timestamp: m.at || Date.now()}; };
  var geo = {
    watchPosition: function (ok, no) { var id = ++n; ids[id] = P.watch(function (m) { ok(pos(m)); }, function (code) { if (no) no({code: code, message: "", PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3}); }); return id; },
    clearWatch: function (id) { if (ids[id]) { P.unwatch(ids[id]); delete ids[id]; } },
    getCurrentPosition: function (ok, no) { var done = false, id = geo.watchPosition(function (p) { if (done) return; done = true; setTimeout(function () { geo.clearWatch(id); }); ok(p); }, function (e) { if (done) return; done = true; setTimeout(function () { geo.clearWatch(id); }); if (no) no(e); }); }
  };
  try { Object.defineProperty(navigator, "geolocation", {value: geo, configurable: true}); } catch (e) {}
  W.addEventListener("pagehide", function () { Object.keys(ids).forEach(function (k) { geo.clearWatch(k); }); });

  var here = function (u) { return u.origin === location.origin; };
  var go = A.go = function (href) {
    var u; try { u = new URL(href, location.href); } catch (e) { return; }
    if (!here(u)) P.link(u.href); else if (box === "fr") P.open(u.pathname + u.search + u.hash); else location.href = u.href;
  };
  W.open = function (u) { if (u) go(u); return null; };
  W.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a[href]"); if (!a || ev.defaultPrevented) return;
    var h = a.getAttribute("href"); if (!h || h.charAt(0) === "#") return;
    ev.preventDefault(); go(a.href);
  });
})();
