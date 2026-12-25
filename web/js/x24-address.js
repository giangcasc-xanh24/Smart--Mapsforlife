/* Địa chỉ nhà: một ô dùng chung cho ô chat của Mai, trang Cá nhân và app "Cho ông bà". Lưu trong tài khoản (server/mai_home.py).
 * X24Address.mount(khung, {ask}): ask(câu) = bấm "Chỉ đường về nhà" thì hỏi Mai ngay trong ô chat; không có thì mở bản đồ. */
(function () {
  "use strict";
  var W = window, esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
  var css = ".x24h{border:1px solid #CDEBD6;background:#F6FBF7;border-radius:16px;padding:12px;margin:6px 0;font-size:1rem;text-align:left}.x24h b{display:block}.x24h p{margin:4px 0 8px;line-height:1.45}.x24h small{display:block;color:#5b6b63;margin:0 0 8px;font-size:.86em}.x24h input{width:100%;box-sizing:border-box;font:inherit;padding:11px 12px;border:1px solid #b9d3c1;border-radius:12px;background:#fff;color:#111;margin:6px 0 8px}.x24h .r{display:flex;flex-wrap:wrap;gap:8px}.x24h button{font:inherit;font-weight:700;border:1px solid #b9d3c1;background:#fff;color:#00702F;border-radius:12px;padding:10px 14px;min-height:46px;cursor:pointer;flex:1 1 auto}.x24h button.p{background:#00702F;color:#fff;border-color:#00702F}.x24h button:disabled{opacity:.6}.x24h .e{color:#B3261E}.x24h .l{display:grid;gap:6px;margin:0 0 8px}.x24h .l button{text-align:left;font-weight:500;color:#111}";
  function api(method, body) {
    var t = W.X24Auth ? X24Auth.token() : "";
    return fetch("/api/public/home", {method: method, cache: "no-store", headers: Object.assign({"Content-Type": "application/json"}, t ? {Authorization: "Bearer " + t} : {}), body: body ? JSON.stringify(body) : undefined})
      .then(function (r) { return r.json().then(function (j) { if (!r.ok || !j.ok) throw new Error(j.error || "Chưa lưu được, bạn thử lại nhé"); return j.home; }); });
  }
  function mount(el, o) {
    if (!el || el.dataset.x24h) return; el.dataset.x24h = "1"; o = o || {};
    if (!document.getElementById("x24hcss")) { var s = document.createElement("style"); s.id = "x24hcss"; s.textContent = css; document.head.appendChild(s); }
    el.classList.add("x24h"); var home = null;
    var $ = function (q) { return el.querySelector(q); }, err = function (m) { var e = $(".e"); if (e) e.textContent = m; };
    var busy = function (on) { [].forEach.call(el.querySelectorAll("button"), function (b) { b.disabled = on; }); };
    var put = function (body) { busy(true); err(""); return api("PUT", body).then(function (h) { home = h; view(); }, function (e) { busy(false); err(e.message); }); };
    var here = function () {
      if (!navigator.geolocation) return err("Máy này không xem được vị trí");
      busy(true); err("Đang tìm vị trí…");
      var geo = navigator.geolocation, id, done = false, t0 = Date.now(), end = function () { done = true; clearTimeout(tm); setTimeout(function () { geo.clearWatch(id); }); };
      var tm = setTimeout(function () { if (done) return; end(); busy(false); err("Vị trí chưa đủ chính xác, bạn ra gần cửa sổ rồi bấm lại nhé"); }, 25000);
      id = geo.watchPosition(function (p) { // chờ vị trí mới và đủ chính xác, vì ghim một lần dùng mãi
        if (done || t0 - p.timestamp > 30000 || p.coords.accuracy > 100) return;
        end(); put({address: home ? home.address : ($("input") || {}).value || "", lat: p.coords.latitude, lng: p.coords.longitude});
      }, function (e) { if (done) return; end(); busy(false); err(e.code === 1 ? "Bạn cho phép xem vị trí rồi bấm lại nhé" : "Chưa bắt được vị trí, bạn thử lại nhé"); }, {enableHighAccuracy: true, timeout: 20000, maximumAge: 10000});
    };
    function edit() {
      el.innerHTML = '<b>Địa chỉ nhà</b><input maxlength="160" autocomplete="street-address" enterkeyhint="done" placeholder="Số nhà, tên phố, phường" aria-label="Địa chỉ nhà" value="' + esc(home ? home.address : "") + '"><p class="e" role="status"></p><div class="r"><button class="p" data-k="s">Lưu</button><button data-k="h">Tôi đang ở nhà</button>' + (home ? '<button data-k="x">Thôi</button>' : "") + "</div>";
      $("input").onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); $("[data-k=s]").click(); } };
    }
    function view() {
      if (!home) return edit();
      el.innerHTML = "<b>Nhà mình</b><p>" + esc(home.address) + "</p>" + (home.lat == null ? "<small>Chưa tìm thấy chỗ này trên bản đồ. Lúc ở nhà, bạn bấm “Tôi đang ở nhà” để ghim đúng chỗ.</small>" : home.exact ? "" : "<small>Mới ghim tạm ở phố. Lúc ở nhà, bạn bấm “Tôi đang ở nhà” để ghim đúng chỗ.</small>") +
        '<p class="e" role="status"></p><div class="r"><button class="p" data-k="g">Chỉ đường về nhà</button>' + (home.exact ? "" : '<button data-k="h">Tôi đang ở nhà</button>') + '<button data-k="e">Sửa</button><button data-k="d">Xoá</button></div>';
    }
    el.addEventListener("click", function (ev) {
      var b = ev.target.closest("button"), k = b && b.dataset.k; if (!k) return;
      if (k === "s") { var v = $("input").value.trim(); return v.length < 5 ? err("Bạn ghi rõ số nhà, tên phố, phường nhé") : put({address: v}); }
      if (k === "h") return here();
      if (k === "e") { edit(); return $("input").focus(); }
      if (k === "x") return view();
      if (k === "d") { busy(true); return api("DELETE").then(function () { home = null; edit(); }, function (e) { busy(false); err(e.message); }); }
      if (k === "g") {
        if (o.ask) return o.ask("Chỉ đường về nhà");
        if (W.X24App) return W.X24App.ask("Chỉ đường về nhà"); // trong app: về màn Mai, đường đi hiện ngay ở đó
        location.href = home.lat == null ? "/?mode=web&dir=driving&locate=1&find=" + encodeURIComponent(home.address) : "/?mode=web&pt=" + home.lat + "," + home.lng + "&name=" + encodeURIComponent("Nhà mình") + "&dir=driving&locate=1";
      }
    });
    el.innerHTML = "<p>Đang mở…</p>";
    api("GET").then(function (h) { home = h; view(); }, function (e) { el.innerHTML = '<p class="e">' + esc(e.message) + "</p>"; });
  }
  W.X24Address = {mount: mount};
})();
