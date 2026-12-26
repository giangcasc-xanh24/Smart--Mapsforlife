/* Thẻ game dùng chung cho /games, /tien-ich và /giai-tri. Gọi X24Games.load().then(d => X24Games.cards(d.items)) */
(function () {
  'use strict';
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var css = '.gm{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:18px 14px}.gm a{display:block;min-width:0;color:inherit;text-decoration:none}' +
    '.gm .im{position:relative;display:block;aspect-ratio:3/4;border-radius:20px;overflow:hidden;background:linear-gradient(160deg,#6CC7FF,#5B22B5)}.gm img{width:100%;height:100%;object-fit:cover;object-position:50% 9%;display:block;transition:transform .3s}.gm a:hover img{transform:scale(1.03)}' +
    '.gm .n{position:absolute;left:8px;bottom:8px;background:var(--or,#F50);color:#fff;font-weight:800;font-size:.76rem;border-radius:8px;padding:4px 9px}.gm b{display:block;font-weight:700;font-size:1rem;line-height:1.3;margin-top:9px}.gm small{color:var(--mu,#5b6b63);font-size:.86rem;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}' +
    '.gm.row{grid-auto-flow:column;grid-auto-columns:176px;grid-template-columns:none;overflow-x:auto;scrollbar-width:none;scroll-snap-type:x proximity}.gm.row::-webkit-scrollbar{display:none}.gm.row a{scroll-snap-align:start}' +
    '@media(max-width:760px){.gm{grid-template-columns:1fr 1fr}.gm.row{grid-auto-columns:42vw}}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  window.X24Games = {
    load: function () { return fetch('/api/games').then(function (r) { return r.ok ? r.json() : Promise.reject(); }); },
    cards: function (a) { return a.map(function (g) { return '<a href="/games/' + encodeURIComponent(g.slug) + '"><span class="im">' + (g.shots.home ? '<img src="' + esc(g.shots.home) + '" alt="" loading="lazy">' : '') + (g.new ? '<span class="n">Mới</span>' : '') + '</span><b>' + esc(g.title) + '</b><small>' + esc(g.how) + '</small></a>'; }).join(''); }
  };
})();
