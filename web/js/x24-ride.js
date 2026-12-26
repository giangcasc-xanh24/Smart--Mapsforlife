/* Gọi xe theo lộ trình Mai vừa chỉ (Giang 26/12/2026): Mai hỏi "đúng đường chưa ạ", khách bấm Đúng rồi thì điểm đón, điểm đến sang app Grab, khách chỉ xác nhận trong Grab.
 * Dùng chung cho ô chat (web/guest), bản đồ (frontend map) và app Cho ông bà (web/mai/mai.js). Máy chủ: server/mai_ride.py.
 * window.X24Ride: link(cfg, to, from) → link mở Grab; card(ride, o) + mount(root, o) → thẻ xác nhận trong ô chat; open(url) → mở khi không có cú bấm. */
(function () {
  "use strict";
  var W = window, D = document, E = encodeURIComponent, FRESH = 180000;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); };
  var num = function (x) { return Number(x).toFixed(6); };
  var far = function (d) { return d < 1000 ? Math.round(d / 10) * 10 + " m" : (d / 1000).toFixed(1).replace(".", ",") + " km"; };
  var label = function (p) { return /^nhà mình$/i.test(p.name || "") && p.address ? p.address : p.name || p.address || "Điểm đến"; };

  /** cfg = {app: "grab://…{lat}{lng}{name}", one: OneLink}. from chỉ đưa vào khi biết chắc chỗ đón; không có thì Grab tự lấy vị trí của máy. */
  function link(cfg, to, from) {
    var f = String(cfg.app || "").split("{lat}").join(num(to.lat)).split("{lng}").join(num(to.lng)).split("{name}").join(E(label(to))).split("{addr}").join(E(to.address || label(to)));
    if (from && from.lat != null && /^grab:/.test(f) && !/pickUpLatitude/i.test(f)) f += "&pickUpLatitude=" + num(from.lat) + "&pickUpLongitude=" + num(from.lng) + (from.name ? "&pickUpKeywords=" + E(label(from)) : "");
    return cfg.one ? cfg.one.split("{deeplink}").join(E(f)) : f;
  }
  var phone = function () { return /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1); };
  var hanoi = function (p) { return p.lat > 20.4 && p.lat < 21.5 && p.lng > 104.9 && p.lng < 106.4; };
  var where = function (p) { return "pt=" + num(p.lat) + "," + num(p.lng) + "&name=" + E(p.name || ""); };
  /** Điểm đón: chỗ khách nói, hoặc vị trí máy vừa lấy trong 3 phút (cũ hơn thì khách có thể đã đi chỗ khác). */
  function start(r, o) { return r.from || (o.geo && Date.now() - o.at < FRESH ? {lat: o.geo[0], lng: o.geo[1]} : null); }

  /** o = {geo: [lat, lng] hoặc null, at: lúc lấy, last: có phải câu mới nhất} */
  function card(r, o) {
    var to = r.to, a = start(r, o), full = o.last;
    var map = full && a && hanoi(to) && hanoi(a) ? '<iframe title="Bản đồ lộ trình" loading="lazy" src="' + esc("/?mode=web&" + where(to) + "&dir=driving&mini=1&from=" + a.lat + "," + a.lng) + '"></iframe>' : "";
    var walk = "/?mode=web&" + where(to) + "&dir=driving&" + (r.from ? "from=" + r.from.lat + "," + r.from.lng : "locate=1");
    var btn = phone() ? '<a class="ok" data-grab="1" target="_blank" rel="noopener" href="' + esc(link(r.grab, to, a)) + '">' + (r.go ? "Mở Grab" : "Đúng rồi, gọi Grab") + "</a>"
      : '<a class="ok" href="' + esc(walk) + '">Mở bản đồ để quét mã gọi Grab</a>';
    return '<div class="x24ride" data-to="' + esc(JSON.stringify(r)) + '">' + map +
      '<div class="ln"><i></i><span><small>Điểm đón</small><b>' + esc(r.from ? label(r.from) : "Vị trí của bạn") + '</b></span></div><div class="ln to"><i></i><span><small>Điểm đến</small><b>' + esc(to.name) + "</b>" +
      (to.address && to.address !== to.name ? "<em>" + esc(to.address) + "</em>" : "") + "</span></div>" +
      '<div class="km"' + (full && a ? ' data-km="' + esc("/api/public/route?mode=driving&from=" + a.lng + "," + a.lat + "&to=" + to.lng + "," + to.lat) + '"' : "") + "></div>" +
      (to.approx ? '<div class="wr">Bản đồ chưa có đúng số ' + esc(to.approx) + ", bạn xem kỹ điểm đến trong Grab nhé.</div>" : "") +
      (full && !a ? '<button class="lo" data-ridegeo="1">Dùng vị trí của tôi để xem đường đi</button>' : "") +
      (r.go ? "" : "<p>Đúng đường chưa ạ? Mai đưa lộ trình sang Grab, bạn chỉ xem giá rồi bấm đặt.</p>") +
      '<div class="bt">' + btn + (full && !r.go ? '<button data-pick="Chưa đúng chỗ, đổi điểm đến giúp tôi">Chưa đúng</button>' : "") + '<a href="' + esc(walk) + '">Tự đi, xem đường</a></div></div>';
  }
  /** o: hàm trả {geo, at} mới nhất. Link được dựng lại đúng lúc bấm để điểm đón không bị cũ. */
  function mount(root, o) {
    root.querySelectorAll(".x24ride [data-grab]").forEach(function (a) {
      a.addEventListener("click", function () { var r = JSON.parse(a.closest(".x24ride").dataset.to); a.href = link(r.grab, r.to, start(r, o())); }, true);
    });
    root.querySelectorAll(".x24ride [data-km]").forEach(function (e) {
      fetch(e.dataset.km).then(function (x) { return x.ok ? x.json() : null; }).then(function (j) {
        if (j && j.distance) e.textContent = (j.source === "osrm" ? "" : "Ước chừng ") + far(j.distance) + ", khoảng " + Math.max(1, Math.round(j.duration / 60)) + " phút đi xe";
      }).catch(function () {});
    });
  }
  /** Khách nói "đúng rồi" thay vì bấm: trong app thì mở Grab luôn. Trình duyệt chặn mở app khi không có cú bấm nên trả false, khách bấm nút trên thẻ. */
  function open(url) {
    if (W.X24App) { W.X24App.link(url); return true; }
    if (/Xanh24GoApp\//.test(navigator.userAgent)) { try { W.top.location.href = url; } catch (e) { location.href = url; } return true; }
    return false;
  }
  var s = D.createElement("style");
  s.textContent = ".x24ride{background:#fff;border:1px solid #CFE9D8;border-radius:16px;padding:12px;max-width:92%;margin:-2px 0 4px;display:flex;flex-direction:column;gap:8px}" +
    ".x24ride iframe{width:100%;height:150px;border:0;border-radius:12px;background:#EEF3EF}.x24ride .ln{display:flex;gap:10px;align-items:flex-start}.x24ride .ln i{flex:none;width:12px;height:12px;border-radius:50%;background:#2A62B8;margin-top:5px}" +
    ".x24ride .ln.to i{background:#FF5B00;border-radius:3px}.x24ride small{display:block;color:#5B6779;font-size:.74rem}.x24ride b{display:block;font-size:.95rem;line-height:1.35}.x24ride em{display:block;font-style:normal;color:#5B6779;font-size:.8rem;line-height:1.4}" +
    ".x24ride .km{font-size:.88rem;font-weight:700;color:#00702F}.x24ride .km:empty{display:none}.x24ride .wr{font-size:.82rem;color:#B45309}.x24ride p{margin:0;font-size:.9rem;line-height:1.45}" +
    ".x24ride .bt{display:flex;flex-wrap:wrap;gap:8px}.x24ride .bt>*,.x24ride .lo{flex:1 1 40%;min-height:44px;display:flex;align-items:center;justify-content:center;text-align:center;border:1px solid #CDEBD6;border-radius:12px;background:#fff;color:#007A36;font:inherit;font-size:.88rem;font-weight:700;padding:8px 10px;text-decoration:none;cursor:pointer}" +
    ".x24ride .bt .ok{flex:1 1 100%;background:#008B3E;border-color:#008B3E;color:#fff;font-size:1rem;min-height:50px}";
  D.head.appendChild(s);
  W.X24Ride = {link: link, card: card, mount: mount, open: open, start: start};
})();
