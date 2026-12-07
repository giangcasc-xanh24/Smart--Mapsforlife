/* Xanh24 Go! — bộ render mẫu động (canvas). Dùng chung cho cổng khách, trình phát ở trạm, trang /go/studio và công cụ xuất video.
 * Không phụ thuộc thư viện ngoài, không phụ thuộc nhà cung cấp hosting.
 *
 * Mẫu = "spec" (JSON nhỏ) + 1 ảnh gốc:
 *   {v:1, ratio:"9/16", src:"url|pid:p01", focus:[0.5,0.5], motion:"zin|zout|panl|panr|drift",
 *    layout:"top|bottom|mid|topleft|botleft|ribbon|frame", font:"mont|lora|anton|fira", tone:"light|dark",
 *    accent:"#ff4d8d", fx:"hearts|sparkle|snow|petal|bokeh|confetti|none", shine:true, dur:10,
 *    text:{title:"Lan ơi, *anh yêu em*", sub:"…", sig:"— Minh"}}
 * Chữ: *từ* = tô màu nhấn. Mỗi khối chữ xếp dọc trong MỘT hộp tự co cỡ theo độ dài, nên không bao giờ đè lên nhau.
 * Hoạt hình luôn lặp liền mạch (zoom/pan dạng cos, hạt theo pha nguyên chu kỳ). */
(function (root) {
  "use strict";
  var TAU = Math.PI * 2;
  var clamp = function (x, a, b) { return Math.max(a, Math.min(b, x)); };
  var ease = function (p) { p = clamp(p, 0, 1); var c = 1.35; return 1 + (c + 1) * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2); }; // easeOutBack nhẹ
  var easeOut = function (p) { p = clamp(p, 0, 1); return 1 - Math.pow(1 - p, 3); };
  function rnd(seed) { var s = seed >>> 0; return function () { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

  var FONT = {
    mont:  { fam: '"X24 Heavy","Montserrat","Be Vietnam Pro",system-ui,sans-serif', w: 800, st: "", lh: 1.14, up: false, kb: 0.60 },
    lora:  { fam: '"X24 Serif","X24 Script","Lora",Georgia,serif', w: 500, st: "italic", lh: 1.2, up: false, kb: 0.50 },
    anton: { fam: '"X24 Display","Anton",Impact,"Arial Narrow",sans-serif', w: 400, st: "", lh: 1.1, up: true, kb: 0.46 },
    fira:  { fam: '"X24 Text","Fira Sans","Segoe UI",system-ui,sans-serif', w: 700, st: "", lh: 1.22, up: false, kb: 0.54 },
    serif: { fam: '"X24 Serif",Georgia,serif', w: 800, st: "", lh: 1.14, up: false, kb: 0.55 },
    cond:  { fam: '"X24 Cond","X24 Display",Impact,"Arial Narrow",sans-serif', w: 600, st: "", lh: 1.12, up: true, kb: 0.46 },
    script:{ fam: '"X24 Dancing","X24 Script",cursive', w: 700, st: "", lh: 1.15, up: false, kb: 0.50, sc: 1.18 },
    brush: { fam: '"X24 Brush","X24 Dancing",cursive', w: 400, st: "", lh: 1.3, up: false, kb: 0.58, sc: 1.0 },
    formal:{ fam: '"X24 Formal","X24 Dancing",cursive', w: 400, st: "", lh: 1.2, up: false, kb: 0.40, sc: 1.4 },
    round: { fam: '"X24 Round","X24 Heavy",system-ui,sans-serif', w: 700, st: "", lh: 1.12, up: false, kb: 0.55 }
  };
  /* Lớp phông cho "đọc thiết kế": AI/người dùng chỉ chọn lớp, bộ render chọn phông thật phù hợp (đều có đủ dấu tiếng Việt).
   * wmin/wmax: phông biến thiên → cho phép lấy độ đậm gần với chữ gốc; phông tĩnh → dùng đúng độ đậm có sẵn (tránh in đậm giả). */
  var FCLS = {
    serif_display:   { fam: '"X24 Serif",Georgia,serif', w: 800, wmin: 600, wmax: 900, st: "", lh: 1.08, cap: .70 },
    serif_text:      { fam: '"X24 Serif",Georgia,serif', w: 500, wmin: 400, wmax: 600, st: "", lh: 1.2, cap: .70 },
    serif_italic:    { fam: '"X24 Serif",Georgia,serif', w: 500, wmin: 400, wmax: 700, st: "italic", lh: 1.2, cap: .70 },
    sans_heavy:      { fam: '"X24 Sans","X24 Heavy","Montserrat",system-ui,sans-serif', w: 800, wmin: 800, wmax: 800, st: "", lh: 1.12, cap: .70 },
    sans_text:       { fam: '"X24 Sans","X24 Text",system-ui,sans-serif', w: 500, wmin: 500, wmax: 500, st: "", lh: 1.25, cap: .70 },
    condensed:       { fam: '"X24 Cond","X24 Display",Impact,sans-serif', w: 600, wmin: 400, wmax: 700, st: "", lh: 1.12, cap: .80 },
    condensed_heavy: { fam: '"X24 Display","Anton",Impact,sans-serif', w: 400, wmin: 400, wmax: 400, st: "", lh: 1.1, cap: .73 },
    script_brush:    { fam: '"X24 Brush","X24 Dancing",cursive', w: 400, wmin: 400, wmax: 400, st: "", lh: 1.3, cap: .55, sc: 1.0 },
    script_casual:   { fam: '"X24 Dancing","X24 Script",cursive', w: 700, wmin: 500, wmax: 700, st: "", lh: 1.15, cap: .52, sc: 1.15 },
    script_formal:   { fam: '"X24 Formal","X24 Dancing",cursive', w: 400, wmin: 400, wmax: 400, st: "", lh: 1.2, cap: .50, sc: 1.4 },
    rounded:         { fam: '"X24 Round","X24 Heavy",system-ui,sans-serif', w: 700, wmin: 500, wmax: 800, st: "", lh: 1.12, cap: .62 }
  };
  var FCLS_ALT = {
    serif_display: ["condensed_heavy", "sans_heavy"], serif_text: ["serif_display", "sans_text"], serif_italic: ["script_casual", "serif_display"],
    sans_heavy: ["condensed_heavy", "rounded"], sans_text: ["sans_heavy", "serif_text"], condensed: ["condensed_heavy", "sans_heavy"],
    condensed_heavy: ["serif_display", "sans_heavy"], script_brush: ["script_casual", "script_formal"], script_casual: ["script_brush", "serif_italic"],
    script_formal: ["script_casual", "serif_italic"], rounded: ["sans_heavy", "serif_display"]
  };
  var SUBFONT = { fam: '"X24 Text","Fira Sans","Segoe UI",system-ui,sans-serif', w: 500 };

  // hộp chữ theo tỉ lệ khung (x,y,w,h), neo dọc, căn lề; tmax = cỡ tiêu đề lớn nhất theo % chiều rộng
  var LAYOUT = {
    top:     { x: .07, y: .05, w: .86, h: .30, anchor: "top", align: "center", tmax: .125, scrim: "top" },
    bottom:  { x: .07, y: .64, w: .86, h: .30, anchor: "bot", align: "center", tmax: .125, scrim: "bot" },
    mid:     { x: .08, y: .36, w: .84, h: .28, anchor: "mid", align: "center", tmax: .12, scrim: "mid" },
    topleft: { x: .07, y: .05, w: .72, h: .35, anchor: "top", align: "left", tmax: .115, scrim: "top" },
    botleft: { x: .07, y: .6, w: .72, h: .35, anchor: "bot", align: "left", tmax: .115, scrim: "bot" },
    ribbon:  { x: .09, y: .66, w: .82, h: .26, anchor: "mid", align: "center", tmax: .105, scrim: "bot", plate: true },
    frame:   { x: .12, y: .09, w: .76, h: .27, anchor: "top", align: "center", tmax: .11, scrim: "top", frame: true },
    poster:  { x: .07, y: .64, w: .86, h: .30, anchor: "bot", align: "center", tmax: .125, scrim: "none" }
  };

  /* ---------------- ảnh ---------------- */
  var IMG = {};
  var api = {
    FONT: FONT, LAYOUT: LAYOUT,
    resolveSrc: function (s) {
      s = String(s || "");
      if (s.indexOf("asset:") === 0) return (api.base || "") + "/api/public/go/asset/" + s.slice(6);
      if (s.indexOf("pid:") === 0) { var k = s.slice(4); return (api.photos && api.photos[k]) || (root.PH && root.PH[k]) || k + ".jpg"; }
      return s;
    },
    photos: null, base: "",
    loadImage: function (src) {
      var u = api.resolveSrc(src);
      if (IMG[u]) return IMG[u];
      IMG[u] = new Promise(function (res, rej) {
        var im = new Image(); im.crossOrigin = "anonymous"; im.decoding = "async";
        im.onload = function () { res(im); }; im.onerror = function () { rej(new Error("img")); }; im.src = u;
      });
      return IMG[u];
    },
    fontsReady: function (spec) {
      if (!root.document || !document.fonts || !document.fonts.load) return Promise.resolve();
      var loads = [], need = !!(spec && (spec.layout === "poster" || ["lora", "serif", "cond", "script", "brush", "formal", "round"].indexOf(spec.font) >= 0));
      ['800 40px "X24 Heavy"', '400 40px "X24 Display"', 'italic 400 40px "X24 Script"', '700 40px "X24 Text"', '500 40px "X24 Text"']
        .forEach(function (f) { try { loads.push(document.fonts.load(f, "Ăâđêôơư Việt Nam")); } catch (e) {} });
      var head = Promise.all(loads).catch(function () {});
      if (!need) return head;
      return head.then(function () { return posterCss(); }).then(function () {
        var l2 = [];
        ['800 40px "X24 Serif"', 'italic 500 40px "X24 Serif"', '700 40px "X24 Dancing"', '400 40px "X24 Brush"', '400 40px "X24 Formal"', '600 40px "X24 Cond"', '700 40px "X24 Round"', '500 40px "X24 Sans"', '800 40px "X24 Sans"']
          .forEach(function (f) { try { l2.push(document.fonts.load(f, "Ăâđêôơư Việt Nam")); } catch (e) {} });
        return Promise.all(l2).catch(function () {});
      });
    }
  };
  var PCSS = null;
  function posterCss() {
    if (PCSS) return PCSS;
    PCSS = new Promise(function (res) {
      try {
        var href = api.fontsPosterUrl;
        if (!href) { var l = document.querySelector('link[href*="fonts.css"]'); href = l ? l.getAttribute("href").replace(/fonts\.css/, "fonts-poster.css") : "/go/fonts-poster.css"; }
        if (document.querySelector('link[data-x24p]')) return res();
        var k = document.createElement("link"); k.rel = "stylesheet"; k.href = href; k.setAttribute("data-x24p", "1");
        k.onload = function () { res(); }; k.onerror = function () { res(); }; document.head.appendChild(k);
        setTimeout(res, 8000);
      } catch (e) { res(); }
    });
    return PCSS;
  }

  /* ---------------- phân tích ảnh (studio) ----------------
   * Trả về năng lượng cạnh + độ sáng theo 3 dải (trên/giữa/dưới) và điểm nhấn để đặt chữ vào chỗ "yên tĩnh". */
  api.analyze = function (img) {
    var W = 48, H = Math.max(16, Math.round(48 * img.naturalHeight / img.naturalWidth));
    var c = document.createElement("canvas"); c.width = W; c.height = H;
    var x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(img, 0, 0, W, H);
    var d = x.getImageData(0, 0, W, H).data, L = new Float32Array(W * H), S = new Float32Array(W * H);
    for (var i = 0; i < W * H; i++) {
      var r = d[i * 4] / 255, g = d[i * 4 + 1] / 255, b = d[i * 4 + 2] / 255;
      L[i] = .2126 * r + .7152 * g + .0722 * b; S[i] = Math.max(r, g, b) - Math.min(r, g, b);
    }
    var E = new Float32Array(W * H);
    for (var yy = 1; yy < H - 1; yy++) for (var xx = 1; xx < W - 1; xx++) {
      var k = yy * W + xx, gx = L[k + 1] - L[k - 1], gy = L[k + W] - L[k - W];
      E[k] = Math.sqrt(gx * gx + gy * gy) + .35 * S[k] * .3;
    }
    var bands = { top: [0, .34], mid: [.34, .66], bot: [.66, 1] }, out = { energy: {}, lum: {} };
    Object.keys(bands).forEach(function (n) {
      var a = Math.floor(bands[n][0] * H), z = Math.ceil(bands[n][1] * H), e = 0, l = 0, m = 0;
      for (var y = a; y < z; y++) for (var x2 = 0; x2 < W; x2++) { e += E[y * W + x2]; l += L[y * W + x2]; m++; }
      out.energy[n] = e / m; out.lum[n] = l / m;
    });
    var sx = 0, sy = 0, sw = 0;
    for (var y = 1; y < H - 1; y++) for (var x3 = 1; x3 < W - 1; x3++) {
      var w = E[y * W + x3] + .05; sx += x3 * w; sy += y * w; sw += w;
    }
    out.focus = [clamp(sx / sw / W, .25, .75), clamp(sy / sw / H, .25, .75)];
    out.w = img.naturalWidth; out.h = img.naturalHeight;
    out.grid = { w: W, h: H, L: L };
    return out;
  };

  /* độ sáng trung bình (0..1) của một vùng [x,y,w,h] tỉ lệ ảnh, theo lưới analyze() */
  api.regionLum = function (meta, b) {
    var g = meta && meta.grid; if (!g) return .3;
    var x0 = clamp(Math.floor(b[0] * g.w), 0, g.w - 1), x1 = clamp(Math.ceil((b[0] + b[2]) * g.w), x0 + 1, g.w),
        y0 = clamp(Math.floor(b[1] * g.h), 0, g.h - 1), y1 = clamp(Math.ceil((b[1] + b[3]) * g.h), y0 + 1, g.h), t = 0, n = 0;
    for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) { t += g.L[y * g.w + x]; n++; }
    return n ? t / n : .3;
  };

  /* ---------------- biến thể tự sinh ---------------- */
  var ACC = ["#ff4d8d", "#ffc83d", "#ff6b3d", "#19e3c4", "#b48cff", "#ff3b3b"];
  var TAGFX = { love: ["hearts", "sparkle", "bokeh"], xmas: ["snow", "sparkle", "bokeh"], morning: ["sparkle", "bokeh", "petal"], biz: ["sparkle", "confetti", "bokeh"], any: ["sparkle", "hearts", "bokeh"] };
  var TAGFONT = { love: ["lora", "mont", "fira"], xmas: ["lora", "anton", "mont"], morning: ["mont", "lora", "fira"], biz: ["anton", "mont", "fira"], any: ["mont", "lora", "anton"] };
  /* meta = kết quả analyze(); copy = {title,sub,sig}; opt = {tag,n,ratio,accent,seed} */
  api.variants = function (meta, copy, opt) {
    opt = opt || {};
    if (opt.design && opt.design.blocks && opt.design.blocks.length && !opt.classic) return posterVariants(meta, copy, opt); var n = opt.n || 6, tag = TAGFX[opt.tag] ? opt.tag : "any", sd = opt.seed || 1, R = rnd(sd * 7919);
    var zones = ["top", "bot", "mid"].sort(function (a, b) { return meta.energy[a] - meta.energy[b]; });
    var LZ = { top: ["top", "topleft", "frame"], bot: ["bottom", "botleft", "ribbon"], mid: ["mid", "mid", "ribbon"] };
    var fonts = TAGFONT[tag], fxs = TAGFX[tag], motions = ["zin", "panl", "zout", "panr", "drift", "zin"];
    var acc0 = opt.accent ? [opt.accent].concat(ACC) : ACC, out = [];
    for (var i = 0; i < n; i++) {
      var zone = zones[i % 2 === 0 ? 0 : ((zones[1] !== "mid" && meta.energy[zones[1]] < meta.energy[zones[0]] * 2.2) || meta.energy[zones[1]] < meta.energy[zones[0]] * 1.3 ? 1 : 0)];
      var lay = LZ[zone][Math.floor(i / 2) % 3], cont = meta.w && meta.h && (meta.w / meta.h > .75 || meta.w / meta.h < .4);
      if (cont && lay === "mid") lay = "bottom";
      var lum = meta.lum[zone], dark = lum > .62;
      out.push({
        v: 1, ratio: opt.ratio || "9/16", src: opt.src || "", focus: meta.focus.slice(),
        motion: motions[(i + Math.floor(R() * 3)) % motions.length], layout: lay, font: fonts[i % fonts.length],
        tone: dark ? "dark" : "light", accent: acc0[(i + Math.floor(R() * 2)) % acc0.length],
        fx: fxs[(i + 1) % fxs.length], shine: i % 2 === 0, dur: 10,
        fit: (meta.w && meta.h && (meta.w / meta.h > .75 || meta.w / meta.h < .4)) ? "contain" : "cover",
        text: { title: copy.title || "", sub: copy.sub || "", sig: copy.sig || "" }, zone: zone
      });
    }
    return out;
  };


  /* ---------------- "đọc thiết kế" → hệ chữ của poster ----------------
   * design = {palette:{bg,text,accent}, blocks:[{id,text,role,box:[x,y,w,h],color,font,weight,italic,upper,track,align,lines}], head,acc,sub}
   * Kết quả: spec.poster = {head, acc, sub, sig, gap} — mỗi mục là "phong cách" lấy từ khối chữ gốc (phông, màu, cỡ, căn lề, vị trí). */
  var PH = { headline: 1, script: 2, subhead: 3, tagline: 4, badge: 5, info: 6, brand: 7, other: 8 };
  function area(b) { return b.box[2] * b.box[3]; }
  function styleOf(b) {
    if (!b) return null;
    return { box: b.box.slice(), font: FCLS[b.font] ? b.font : "sans_heavy", color: /^#[0-9a-f]{6}$/i.test(b.color || "") ? b.color : "#ffffff",
      weight: b.weight || 0, italic: b.italic == null ? null : !!b.italic, upper: !!b.upper, track: clamp(+b.track || 0, 0, .6),
      align: b.align === "left" || b.align === "right" ? b.align : "center", lines: clamp(Math.round(b.lines || 1), 1, 4) };
  }
  function isScript(f) { return /^script_/.test(f || ""); }
  api.designToPoster = function (d) {
    var B = (d.blocks || []).filter(function (b) { return b.box && b.box.length === 4 && b.box[2] > 0 && b.box[3] > 0; });
    if (!B.length) return null;
    var byId = function (id) { return B.filter(function (b) { return b.id === id; })[0]; };
    var big = B.slice().sort(function (a, b) { return area(b) - area(a); });
    var head = byId(d.head) || B.filter(function (b) { return b.role === "headline"; }).sort(function (a, b) { return area(b) - area(a); })[0] || big[0];
    var rest = B.filter(function (b) { return b !== head; });
    var pal = d.palette || {}, accCol = /^#[0-9a-f]{6}$/i.test(pal.accent || "") ? pal.accent : null;
    var acc = byId(d.acc) || rest.filter(function (b) { return isScript(b.font) || b.role === "script"; }).sort(function (a, b) { return area(b) - area(a); })[0] || null;
    var sub = byId(d.sub) || rest.filter(function (b) { return b.role === "subhead" || b.role === "tagline"; }).sort(function (a, b) { return area(b) - area(a); })[0] || null;
    var hs = styleOf(head), as = acc ? styleOf(acc) : null;
    if (!accCol) accCol = as ? as.color : hs.color;
    var P = { head: hs, acc: as ? { font: as.font, color: accCol, weight: as.weight, italic: as.italic } : { font: hs.font, color: accCol, weight: 0, italic: null },
      sub: styleOf(sub), sig: null, pal: { bg: pal.bg || "#111111", text: pal.text || hs.color, accent: accCol } };
    // dòng ký: phong cách chữ phụ nhỏ có màu nhấn
    var sg = rest.filter(function (b) { return b !== sub && b !== acc && b.role !== "info"; }).sort(function (a, b) { return area(a) - area(b); })[0];
    P.sig = styleOf(sub || sg || head);
    return P;
  };
  function fdesc(st, forceFont) {
    var c = FCLS[forceFont || st.font] || FCLS.sans_heavy, w = c.w;
    if (st.weight && c.wmax > c.wmin) w = clamp(Math.round(st.weight / 100) * 100, c.wmin, c.wmax);
    return { fam: c.fam, w: w, st: st.italic == null ? c.st : (st.italic ? "italic" : ""), lh: c.lh, sc: c.sc || 1, cap: c.cap };
  }
  function fstr(f, px) { return (f.st ? f.st + " " : "") + f.w + " " + px.toFixed(1) + "px " + f.fam; }
  function tw(ctx, txt, f, px, track) { ctx.font = fstr(f, px); var w = ctx.measureText(txt).width; return track ? w + track * px * Math.max(0, txt.length - 1) : w; }
  function drawWord(ctx, txt, x, y, track, px) {
    if (!track) { ctx.fillText(txt, x, y); return; }
    for (var i = 0; i < txt.length; i++) { ctx.fillText(txt[i], x, y); x += ctx.measureText(txt[i]).width + track * px; }
  }
  /* Xếp chữ mới vào đúng "ổ chữ" của thiết kế: đúng chỗ, cùng căn lề, cùng họ phông/màu/độ thưa.
   * Tiêu đề nằm ở ổ chữ lớn nhất; chữ *nhấn* dùng phông script + màu nhấn của poster; dòng phụ dùng kiểu chữ phụ. */
  var PCACHE = {};
  function layoutPoster(ctx, spec, W, H, tx, scale) {
    var P = spec.poster, key = [JSON.stringify(P), W, H, tx.title, tx.sub, tx.sig, scale].join("|");
    if (PCACHE[key]) return PCACHE[key];
    var hs = P.head, hb = [hs.box[0] * W, hs.box[1] * H, hs.box[2] * W, hs.box[3] * H];
    var rw = Math.min(W * .9, Math.max(hb[2], W * .78)), rx;
    if (hs.align === "left") rx = clamp(hb[0], W * .05, W * .95 - rw); else if (hs.align === "right") rx = clamp(hb[0] + hb[2] - rw, W * .05, W * .95 - rw); else rx = clamp(hb[0] + hb[2] / 2 - rw / 2, W * .05, W * .95 - rw);
    var up = !!hs.upper, hf = fdesc(hs), af = fdesc({ font: P.acc.font, weight: P.acc.weight, italic: P.acc.italic }), asc = af.sc || 1;
    var px0 = clamp(hb[3] / hs.lines / (up ? hf.cap || .72 : .98), W * .05, W * .22) * (scale || 1), maxH = Math.max(hb[3] * 1.55, H * .17);
    var tt = tokens(tx.title), best = null, px, tr = hs.track;
    function meas(toks, st0, px1, accOK) {
      var lines = [], cur = { ws: [], w: 0, h: 0 }, spw = tw(ctx, " ", fdesc(st0), px1, 0) + (accOK === false ? 0 : 0) + (st0.track ? st0.track * px1 : 0), over = false;
      toks.forEach(function (t) {
        if (t.nl) { lines.push(cur); cur = { ws: [], w: 0, h: 0 }; return; }
        var isA = accOK && t.a, f = isA ? af : fdesc(st0), p2 = isA ? px1 * asc : px1, txt = (st0.upper && !isA) || (isA && P.acc.upper) ? t.w.toUpperCase() : t.w;
        var trk = isA ? 0 : st0.track, ww = tw(ctx, txt, f, p2, trk), gl = !!t.glue && cur.ws.length > 0;
        if (cur.ws.length && !gl && cur.w + spw + ww > rw) { lines.push(cur); cur = { ws: [], w: 0, h: 0 }; }
        cur.w += (cur.ws.length && !gl ? spw : 0) + ww; cur.h = Math.max(cur.h, p2 * f.lh);
        cur.ws.push({ t: txt, a: t.a && accOK ? 1 : 0, w: ww, f: f, px: p2, tr: trk, g: gl });
        if (ww > rw * 1.001) over = true;
      });
      if (cur.ws.length) lines.push(cur);
      return { lines: lines, sp: spw, over: over, h: lines.reduce(function (a, l) { return a + l.h; }, 0) };
    }
    for (px = px0; px >= W * .04; px *= .93) {
      var A = meas(tt, hs, px, true); best = { A: A, px: px };
      if (!A.over && A.lines.length <= 4 && A.h <= maxH) break;
    }
    // chữ phụ: cỡ theo chữ phụ gốc (co theo tỉ lệ tiêu đề), cùng phong cách; chữ ký dùng màu nhấn
    var sS = P.sub, sSub = sS ? sS : hs, k = best.px / px0, subPx0 = sS ? clamp(sS.box[3] * H / sS.lines / (sS.upper ? .72 : .98), W * .026, W * .07) : best.px * .4;
    var subPx = clamp(subPx0 * Math.min(1, .55 + .45 * k), W * .026, W * .07) * (scale || 1);
    var st1 = tokens(tx.sub), sB = st1.length ? meas(st1, sSub, subPx, false) : { lines: [], h: 0 };
    var gt = tokens(tx.sig), gS = P.sig || sSub, gB = gt.length ? meas(gt, { font: P.acc.font, weight: P.acc.weight, italic: P.acc.italic, upper: false, track: 0, align: sSub.align }, subPx * .95 * (isScript(P.acc.font) ? 1.1 : 1), false) : { lines: [], h: 0 };
    var gapS = sB.lines.length ? best.px * .26 : 0, gapG = gB.lines.length ? best.px * .22 : 0, total = best.A.h + sB.h + gapS + gB.h + gapG;
    // ổ chữ phụ gốc nằm trên tiêu đề? → xếp phụ trước
    var subFirst = sS && sS.box[1] + sS.box[3] <= hs.box[1] + .005;
    var y0 = hb[1] + hb[3] / 2 - best.A.h / 2 - (subFirst ? (sB.h + gapS) : 0) - (subFirst ? 0 : 0);
    y0 = clamp(y0, H * .02, H * .98 - total);
    var items = [], y = y0, idx = 0, boxes = [];
    function place(Bk, st, kind, align) {
      Bk.lines.forEach(function (ln) {
        var x = align === "left" ? rx : align === "right" ? rx + rw - ln.w : rx + (rw - ln.w) / 2;
        ln.ws.forEach(function (w, wi) {
          items.push({ t: w.t, a: w.a, x: x, y: y + ln.h * .5, px: w.px, f: w.f, kind: kind, i: idx++, col: w.a ? P.acc.color : (kind === "t" ? hs.color : kind === "s" ? sSub.color : P.acc.color), tr: w.tr });
          var nx = ln.ws[wi + 1]; x += w.w + (nx && nx.g ? 0 : Bk.sp);
        });
        y += ln.h;
      });
    }
    var order = subFirst ? ["s", "t", "g"] : ["t", "s", "g"];
    order.forEach(function (k2) {
      if (k2 === "t") place(best.A, hs, "t", hs.align);
      else if (k2 === "s" && sB.lines.length) { place(sB, sSub, "s", hs.align); y += gapS; }
      else if (k2 === "g" && gB.lines.length) { y += gapG; place(gB, gS, "g", hs.align); }
      if (k2 === "t" && !subFirst) { /* khoảng cách tới chữ phụ thêm sau */ }
    });
    var res = { items: items, box: { x: rx, y: y0, w: rw, h: total }, textBox: { x: rx, y: y0, w: rw, h: total }, plate: false };
    PCACHE[key] = res; var ks = Object.keys(PCACHE); if (ks.length > 60) delete PCACHE[ks[0]];
    return res;
  }

  /* biến thể "theo thiết kế": giữ nguyên hệ chữ của poster, chỉ đổi cách phối (chuyển động, hạt, màu nhấn, kiểu chữ nhấn) */
  function posterVariants(meta, copy, opt) {
    var n = opt.n || 6, P0 = api.designToPoster(opt.design), sd = opt.seed || 1, R = rnd(sd * 7919), out = [];
    var tag = TAGFX[opt.tag] ? opt.tag : "any", fxs = TAGFX[tag].concat(["none"]), motions = ["zin", "panl", "drift", "zout", "panr", "zin"];
    var pal = opt.design.palette || {}, A0 = P0.pal.accent, alt = [A0].concat([pal.text, "#ffc83d", "#ff6b3d", "#19e3c4", "#ff4d8d", "#b48cff"].filter(function (c) { return c && /^#[0-9a-f]{6}$/i.test(c) && c.toLowerCase() !== A0.toLowerCase(); }));
    for (var i = 0; i < n; i++) {
      var P = JSON.parse(JSON.stringify(P0)), nm = ""; P.veil = clamp(((opt.design.clean && opt.design.clean.masked) || 0) * 3.2, 0, .55) * (i % 3 === 2 ? .6 : 1);
      if (i === 1 || i === 4) { var al = FCLS_ALT[P.acc.font] || []; if (al.length) P.acc.font = al[(i === 1 ? 0 : 1) % al.length]; }
      if (i === 2) { var ah = FCLS_ALT[P.head.font] || []; if (ah.length) P.head.font = ah[0]; P.head.weight = 0; }
      if (i === 3) { P.acc.color = alt[1 % alt.length]; }
      if (i === 4) { P.head.upper = !P.head.upper; }
      if (i === 5) { P.acc.color = alt[2 % alt.length]; var ah2 = FCLS_ALT[P.head.font] || []; if (ah2.length > 1) P.head.font = ah2[1]; P.head.weight = 0; }
      out.push({ v: 1, ratio: opt.ratio || "9/16", src: opt.src || "", focus: [.5, .5], motion: motions[i % motions.length], layout: "poster", font: "mont",
        tone: "light", accent: P.acc.color, fx: fxs[(i + (R() > .5 ? 1 : 0)) % fxs.length], shine: i % 2 === 1, dur: 10, mk: .05, fit: "cover",
        text: { title: copy.title || "", sub: copy.sub || "", sig: copy.sig || "" }, zone: "bot", poster: P });
    }
    return out;
  }

  /* ---------------- chữ ---------------- */
  function tokens(str) { // "ab *cd* ef" -> [{w:"ab",a:0},{w:"cd",a:1},...] ; "\n" = xuống dòng cưỡng bức
    var out = [], acc = 0, parts = String(str || "").split("*"), prevEnd = true; // prevEnd: phần trước kết thúc bằng khoảng trắng/đầu chuỗi
    parts.forEach(function (p, i) {
      if (i > 0) acc = acc ? 0 : 1;
      var first = true;
      p.split(/(\n)/).forEach(function (seg) {
        if (seg === "\n") { out.push({ nl: 1 }); prevEnd = true; first = false; return; }
        seg.split(/\s+/).forEach(function (w, k) {
          if (!w) return;
          // "*Giáng sinh*." — dấu câu dính liền chữ nhấn thì không chèn khoảng trắng
          var glue = first && k === 0 && i > 0 && !prevEnd && !/^\s/.test(p);
          out.push({ w: w, a: acc, glue: glue }); first = false;
        });
        if (seg) prevEnd = /\s$/.test(seg);
      });
    });
    return out;
  }
  function setFont(ctx, f, px, upper) { ctx.font = (f.st ? f.st + " " : "") + f.w + " " + px.toFixed(1) + "px " + f.fam; }
  function wrap(ctx, toks, f, px, maxW, up) {
    setFont(ctx, f, px); var sp = ctx.measureText(" ").width, lines = [], cur = { ws: [], w: 0 };
    toks.forEach(function (t) {
      if (t.nl) { lines.push(cur); cur = { ws: [], w: 0 }; return; }
      var txt = up ? t.w.toUpperCase() : t.w, ww = ctx.measureText(txt).width;
      var gl = !!t.glue && cur.ws.length > 0;
      if (cur.ws.length && !gl && cur.w + sp + ww > maxW) { lines.push(cur); cur = { ws: [], w: 0 }; }
      cur.w += (cur.ws.length && !gl ? sp : 0) + ww; cur.ws.push({ t: txt, a: t.a, w: ww, g: gl });
    });
    if (cur.ws.length) lines.push(cur);
    return { lines: lines, sp: sp, over: lines.some(function (l) { return l.w > maxW * 1.001; }) };
  }
  var TCACHE = {};
  function layoutText(ctx, spec, W, H, tx, scale) {
    var key = [spec.layout, spec.font, W, H, tx.title, tx.sub, tx.sig, scale, spec.qr ? 1 : 0].join("|");
    if (TCACHE[key]) return TCACHE[key];
    var L = LAYOUT[spec.layout] || LAYOUT.bottom, F = FONT[spec.font] || FONT.mont, pad = L.plate ? W * .05 : 0;
    var up = spec.qr && L.y + L.h > .8 ? (L.y + L.h - .8) * H : 0, bx = L.x * W + pad, by = L.y * H - up, bw = L.w * W - pad * 2, bh = L.h * H - (L.plate ? W * .06 : 0);
    var tt = tokens(tx.title), st = tokens(tx.sub), gt = tokens(tx.sig);
    var tmax = L.tmax * W * (scale || 1), tmin = W * .045, best = null, px;
    for (px = tmax; px >= tmin; px *= .94) {
      var A = wrap(ctx, tt, F, px, bw, F.up), spx = Math.max(W * .03, px * .42), sB = st.length ? wrap(ctx, st, SUBFONT, spx, bw, false) : { lines: [] };
      var gpx = Math.max(W * .028, px * .34), gB = gt.length ? wrap(ctx, gt, SUBFONT, gpx, bw, false) : { lines: [] };
      var hh = A.lines.length * px * F.lh + (sB.lines.length ? px * .28 + sB.lines.length * spx * 1.28 : 0) + (gB.lines.length ? px * .34 + gB.lines.length * gpx * 1.2 : 0);
      if (!A.over && A.lines.length <= 4 && sB.lines.length <= 3 && hh <= bh) { best = { A: A, sB: sB, gB: gB, px: px, spx: spx, gpx: gpx, hh: hh }; break; }
      best = { A: A, sB: sB, gB: gB, px: px, spx: spx, gpx: gpx, hh: hh };
    }
    var y0 = L.anchor === "top" ? by : L.anchor === "bot" ? by + bh - best.hh : by + (bh - best.hh) / 2;
    var items = [], y = y0, idx = 0;
    function addLines(B, fnt, px2, lh, kind, gapBefore) {
      if (!B.lines.length) return; y += gapBefore;
      B.lines.forEach(function (ln) {
        var x = L.align === "left" ? bx : bx + (bw - ln.w) / 2;
        ln.ws.forEach(function (w, wi) {
          items.push({ t: w.t, a: w.a, x: x, y: y + px2 * lh * .5, px: px2, f: fnt, kind: kind, i: idx++ });
          var nx = ln.ws[wi + 1]; x += w.w + (nx && nx.g ? 0 : B.sp);
        });
        y += px2 * lh;
      });
    }
    addLines(best.A, F, best.px, F.lh, "t", 0);
    addLines(best.sB, SUBFONT, best.spx, 1.28, "s", best.sB.lines.length ? best.px * .28 : 0);
    addLines(best.gB, SUBFONT, best.gpx, 1.2, "g", best.gB.lines.length ? best.px * .34 : 0);
    var res = { items: items, box: { x: bx - pad, y: L.y * H - up, w: L.w * W, h: L.h * H }, textBox: { x: bx, y: y0, w: bw, h: best.hh }, plate: !!L.plate };
    TCACHE[key] = res; var ks = Object.keys(TCACHE); if (ks.length > 80) delete TCACHE[ks[0]];
    return res;
  }

  /* ---------------- hạt hiệu ứng ---------------- */
  function heart(ctx, x, y, s) {
    ctx.beginPath(); ctx.moveTo(x, y + s * .35);
    ctx.bezierCurveTo(x - s * .9, y - s * .25, x - s * .45, y - s * .95, x, y - s * .4);
    ctx.bezierCurveTo(x + s * .45, y - s * .95, x + s * .9, y - s * .25, x, y + s * .35);
    ctx.closePath();
  }
  function star(ctx, x, y, s) {
    ctx.beginPath(); ctx.moveTo(x, y - s);
    ctx.quadraticCurveTo(x, y, x + s, y); ctx.quadraticCurveTo(x, y, x, y + s);
    ctx.quadraticCurveTo(x, y, x - s, y); ctx.quadraticCurveTo(x, y, x, y - s); ctx.closePath();
  }
  function particles(ctx, W, H, t, dur, kind, accent, seed) {
    if (!kind || kind === "none") return;
    var R = rnd(seed), n = kind === "bokeh" ? 12 : kind === "snow" ? 46 : kind === "confetti" ? 34 : kind === "sparkle" ? 22 : 20, u = t / dur;
    ctx.save();
    for (var i = 0; i < n; i++) {
      var r1 = R(), r2 = R(), r3 = R(), r4 = R(), cyc = 1 + Math.floor(r4 * 2), ph = (u * cyc + r3) % 1;
      if (kind === "hearts") {
        var s = W * (.014 + r2 * .028), x = r1 * W + Math.sin(ph * TAU * 2 + r2 * 6) * W * .035, y = H * (1.06 - ph * 1.2);
        ctx.globalAlpha = Math.sin(ph * Math.PI) * .85; ctx.fillStyle = i % 3 === 0 ? "#fff" : accent;
        ctx.shadowColor = accent; ctx.shadowBlur = s * 1.2; heart(ctx, x, y, s);ctx.fill();
      } else if (kind === "snow") {
        var s2 = W * (.004 + r2 * .009), x2 = r1 * W + Math.sin(ph * TAU * 2 + r2 * 9) * W * .03, y2 = H * (-.04 + ph * 1.1);
        ctx.globalAlpha = .55 + r2 * .4; ctx.fillStyle = "#fff"; ctx.shadowColor = "#fff"; ctx.shadowBlur = s2 * 2;
        ctx.beginPath(); ctx.arc(x2, y2, s2, 0, TAU); ctx.fill();
      } else if (kind === "sparkle") {
        var tw = .5 + .5 * Math.sin(u * TAU * (2 + Math.floor(r4 * 3)) + r3 * TAU), s3 = W * (.012 + r2 * .02) * (.4 + .6 * tw);
        ctx.globalAlpha = tw * .95; ctx.fillStyle = i % 2 ? "#fff" : accent; ctx.shadowColor = accent; ctx.shadowBlur = s3 * 2.2;
        star(ctx, r1 * W, (.05 + r2 * .9) * H, s3); ctx.fill();
      } else if (kind === "petal") {
        var s4 = W * (.012 + r2 * .016), x4 = r1 * W + Math.sin(ph * TAU + r2 * 6) * W * .08, y4 = H * (-.05 + ph * 1.12);
        ctx.globalAlpha = .8; ctx.fillStyle = i % 2 ? accent : "#fff"; ctx.translate(x4, y4); ctx.rotate(ph * TAU * 2 + r2 * 6);
        ctx.beginPath(); ctx.ellipse(0, 0, s4, s4 * .55, 0, 0, TAU); ctx.fill(); ctx.setTransform(1, 0, 0, 1, 0, 0);
        if (ctx.__dpr) ctx.scale(ctx.__dpr, ctx.__dpr);
      } else if (kind === "bokeh") {
        var s5 = W * (.04 + r2 * .07), x5 = r1 * W + Math.sin(u * TAU + r2 * 6) * W * .03, y5 = H * (.1 + ((r3 + (kind === "bokeh" ? ph * .06 : 0)) % 1) * .85);
        var gr = ctx.createRadialGradient(x5, y5, 0, x5, y5, s5);
        gr.addColorStop(0, "rgba(255,255,255,.55)"); gr.addColorStop(.7, "rgba(255,255,255,.12)"); gr.addColorStop(1, "rgba(255,255,255,0)");
        ctx.globalAlpha = .35 + .35 * Math.sin(ph * Math.PI); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x5, y5, s5, 0, TAU); ctx.fill();
      } else if (kind === "confetti") {
        var s6 = W * (.01 + r2 * .012), x6 = r1 * W + Math.sin(ph * TAU * 3 + r2 * 6) * W * .03, y6 = H * (-.05 + ph * 1.1);
        var cols = [accent, "#fff", "#ffd23f", "#19e3c4", "#ff4d8d"];
        ctx.globalAlpha = .95; ctx.fillStyle = cols[i % cols.length]; ctx.translate(x6, y6); ctx.rotate(ph * TAU * 3 + r2 * 6);
        ctx.fillRect(-s6, -s6 * .45, s6 * 2, s6 * .9); ctx.setTransform(1, 0, 0, 1, 0, 0);
        if (ctx.__dpr) ctx.scale(ctx.__dpr, ctx.__dpr);
      }
    }
    ctx.restore();
  }

  /* ---------------- vẽ một khung hình ---------------- */
  /* Ảnh không đứng (ngang, vuông, logo dài): giữ nguyên cả ảnh, không cắt. Nền là chính ảnh đó làm mờ và tối đi. */
  function blurOf(img) {
    if (img.__x24bg) return img.__x24bg;
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height, c = document.createElement("canvas"), x, b;
    c.width = 18; c.height = 32; x = c.getContext("2d"); b = Math.max(18 / iw, 32 / ih);
    x.drawImage(img, (18 - iw * b) / 2, (32 - ih * b) / 2, iw * b, ih * b);
    try { img.__x24bg = c; } catch (e) {}
    return c;
  }
  function contain(ctx, img, W, H, spec, t, dur) {
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height, u = (1 - Math.cos(t / dur * TAU)) / 2, m = spec.motion || "zin";
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
    ctx.drawImage(blurOf(img), 0, 0, W, H);
    ctx.fillStyle = "rgba(0,0,0,.38)"; ctx.fillRect(0, 0, W, H);
    var L = LAYOUT[spec.layout] || LAYOUT.bottom, up = spec.qr && L.y + L.h > .8 ? L.y + L.h - .8 : 0, ty = L.y - up, tb = L.y + L.h - up;
    var aT = .04, aB = ty - .02, bT = tb + .02, bB = .86, useTop = (aB - aT) >= (bB - bT), z0 = (useTop ? aT : bT) * H, z1 = (useTop ? aB : bB) * H;
    var s = m === "zout" ? 1.05 - .05 * u : 1 + .05 * u, k = Math.min(W * .9 / iw, (z1 - z0) * .95 / ih) * s, w = iw * k, h = ih * k, cy = (z0 + z1) / 2;
    var dx = m === "panl" ? (u - .5) * W * .03 : m === "panr" ? (.5 - u) * W * .03 : 0, x0 = (W - w) / 2 + dx, y0 = cy - h / 2;
    ctx.save(); ctx.shadowColor = "rgba(0,0,0,.45)"; ctx.shadowBlur = W * .04; ctx.shadowOffsetY = W * .012;
    rr(ctx, x0, y0, w, h, W * .025); ctx.fillStyle = "#000"; ctx.fill(); ctx.restore();
    ctx.save(); rr(ctx, x0, y0, w, h, W * .025); ctx.clip(); ctx.drawImage(img, x0, y0, w, h); ctx.restore();
  }
  function cover(ctx, img, W, H, spec, t, dur) {
    if (spec.fit === "contain") return contain(ctx, img, W, H, spec, t, dur);
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height, base = Math.max(W / iw, H / ih);
    var u = (1 - Math.cos(t / dur * TAU)) / 2, k = spec.mk != null ? clamp(+spec.mk, 0, .3) : .13, m = spec.motion || "zin", s, px = 0, py = 0;
    var fx = (spec.focus && spec.focus[0] != null) ? spec.focus[0] : .5, fy = (spec.focus && spec.focus[1] != null) ? spec.focus[1] : .5;
    if (m === "zin") s = 1 + k * u; else if (m === "zout") s = 1 + k * (1 - u); else s = 1 + k * .85;
    if (m === "panl") px = (u - .5) * 2; else if (m === "panr") px = (.5 - u) * 2; else if (m === "drift") { px = (u - .5) * 1.4; py = (.5 - u) * 1.2; }
    var sw = iw * base * s, sh = ih * base * s, ox = (W - sw) * fx, oy = (H - sh) * fy;
    var rx = Math.max(0, sw - W) / 2, ry = Math.max(0, sh - H) / 2;
    ox = clamp(ox + px * rx * .9, W - sw, 0); oy = clamp(oy + py * ry * .9, H - sh, 0);
    ctx.drawImage(img, ox, oy, sw, sh);
  }
  function scrim(ctx, W, H, spec, dark) {
    var L = LAYOUT[spec.layout] || LAYOUT.bottom, c = dark ? "255,255,255" : "8,10,24", a = dark ? .62 : .66, g;
    if (L.scrim === "top") { g = ctx.createLinearGradient(0, 0, 0, H * .62); g.addColorStop(0, "rgba(" + c + "," + a + ")"); g.addColorStop(.55, "rgba(" + c + "," + a * .45 + ")"); g.addColorStop(1, "rgba(" + c + ",0)"); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H * .62); }
    else if (L.scrim === "bot") { g = ctx.createLinearGradient(0, H, 0, H * .38); g.addColorStop(0, "rgba(" + c + "," + a + ")"); g.addColorStop(.55, "rgba(" + c + "," + a * .45 + ")"); g.addColorStop(1, "rgba(" + c + ",0)"); ctx.fillStyle = g; ctx.fillRect(0, H * .38, W, H * .62); }
    else { g = ctx.createLinearGradient(0, H * .25, 0, H * .75); g.addColorStop(0, "rgba(" + c + ",0)"); g.addColorStop(.5, "rgba(" + c + "," + a * .75 + ")"); g.addColorStop(1, "rgba(" + c + ",0)"); ctx.fillStyle = g; ctx.fillRect(0, H * .25, W, H * .5); }
  }
  function hex3(h) { var n = parseInt(String(h || "#111111").slice(1), 16); if (isNaN(n)) n = 0x111111; return (n >> 16 & 255) + "," + (n >> 8 & 255) + "," + (n & 255); }
  function lumHex(h) { var n = parseInt(String(h).slice(1), 16) || 0; return (.2126 * (n >> 16 & 255) + .7152 * (n >> 8 & 255) + .0722 * (n & 255)) / 255; }
  function shade(hex, k) { // k<1: tối đi để đủ tương phản trên nền sáng
    if (k >= 1 || !/^#[0-9a-f]{6}$/i.test(hex)) return hex; var n = parseInt(hex.slice(1), 16), r = n >> 16 & 255, g = n >> 8 & 255, b = n & 255;
    return "rgb(" + Math.round(r * k) + "," + Math.round(g * k) + "," + Math.round(b * k) + ")";
  }
  function rr(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  /* draw(ctx, spec, img, t, W, H, texts) — W,H theo đơn vị CSS (ctx đã scale theo dpr) */
  api.draw = function (ctx, spec, img, t, W, H, texts) {
    var dur = spec.dur || 10, tx = texts || spec.text || {}, dark = spec.tone === "dark";
    t = ((t % dur) + dur) % dur;
    ctx.save(); ctx.clearRect(0, 0, W, H); ctx.fillStyle = "#111"; ctx.fillRect(0, 0, W, H);
    cover(ctx, img, W, H, spec, t, dur);
    // tông màu nhẹ cho đẹp ảnh
    var vg = ctx.createRadialGradient(W / 2, H * .5, Math.min(W, H) * .35, W / 2, H * .5, Math.max(W, H) * .75);
    vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0,.22)"); ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
    var fin = easeOut(t / .9), fout = clamp((dur - t) / .8, 0, 1), env = Math.min(fin, fout);
    ctx.globalAlpha = fin * Math.min(1, fout + .0); // mở đầu mờ vào
    ctx.globalAlpha = 1;
    var PO = spec.layout === "poster" && spec.poster;
    if (!PO) scrim(ctx, W, H, spec, dark);
    // quét sáng
    if (spec.shine) {
      var sp = (t / dur * 1.0 + .18) % 1, sx = -W * .4 + sp * W * 1.8, g = ctx.createLinearGradient(sx - W * .12, 0, sx + W * .12, H * .35);
      g.addColorStop(0, "rgba(255,255,255,0)"); g.addColorStop(.5, "rgba(255,255,255," + (.16 * Math.sin(sp * Math.PI)).toFixed(3) + ")"); g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    var seed = (spec.seed || 5) * 31 + (spec.fx ? spec.fx.length : 1);
    particles(ctx, W, H, t, dur, spec.fx, spec.accent || "#ff4d8d", seed);
    var L = LAYOUT[spec.layout] || LAYOUT.bottom, lt = PO ? layoutPoster(ctx, spec, W, H, tx, spec.size || 1) : layoutText(ctx, spec, W, H, tx, spec.size || 1), textCol = dark ? "#16162a" : "#ffffff", acc = shade(spec.accent || "#ff4d8d", dark && !lt.plate ? .55 : 1);
    // màn che mềm sau chữ: giấu vết vá còn sót của ảnh đã xoá chữ, giúp chữ mới luôn đọc được
    if (PO && PO.veil > 0) {
      var vb = lt.box, vc = hex3(PO.pal && PO.pal.bg), cxv = vb.x + vb.w / 2, cyv = vb.y + vb.h / 2, rv = Math.max(vb.w * .62, vb.h * .9), vp = easeOut((t - .05) / .8) * fout;
      ctx.save(); ctx.translate(cxv, cyv); ctx.scale(1, clamp((vb.h * 1.15) / (vb.w * 1.1), .18, 1.2)); var vg2 = ctx.createRadialGradient(0, 0, 0, 0, 0, rv);
      vg2.addColorStop(0, "rgba(" + vc + "," + (PO.veil * vp).toFixed(3) + ")"); vg2.addColorStop(.6, "rgba(" + vc + "," + (PO.veil * vp * .6).toFixed(3) + ")"); vg2.addColorStop(1, "rgba(" + vc + ",0)");
      ctx.fillStyle = vg2; ctx.fillRect(-rv, -rv, rv * 2, rv * 2); ctx.restore();
    }
    // khung / tấm nền chữ
    if (lt.plate) {
      var p = easeOut((t - .15) / .7) * fout, b = lt.box, ph = b.h;
      ctx.save(); ctx.globalAlpha = p * .92; rr(ctx, b.x, b.y + (1 - p) * W * .04, b.w, ph, W * .035);
      ctx.fillStyle = dark ? "rgba(255,255,255,.88)" : "rgba(12,14,30,.72)"; ctx.fill();
      ctx.lineWidth = Math.max(2, W * .004); ctx.strokeStyle = acc; ctx.globalAlpha = p; ctx.stroke(); ctx.restore();
    }
    if (L.frame) {
      var fp = easeOut((t - .1) / 1.2) * fout, ins = W * .035, w2 = W - ins * 2, h2 = H - ins * 2, per = (w2 + h2) * 2;
      ctx.save(); ctx.globalAlpha = fp * .95; ctx.lineWidth = Math.max(2, W * .004); ctx.strokeStyle = dark ? "#16162a" : "#fff";
      ctx.setLineDash([per * fp, per]); rr(ctx, ins, ins, w2, h2, W * .02); ctx.stroke(); ctx.restore();
    }
    // chữ: từng từ nổi lên lần lượt, rồi nhẹ nhàng nhấp nhô
    var float = Math.sin(t / dur * TAU * 2) * W * .004, tcol = lt.plate ? (dark ? "#16162a" : "#ffffff") : textCol;
    ctx.textBaseline = "middle"; ctx.textAlign = "left";
    lt.items.forEach(function (it) {
      var d0 = .35 + (it.kind === "t" ? 0 : it.kind === "s" ? .55 : 1.0) + it.i * .075, p = ease((t - d0) / .6), a = clamp((t - d0) / .35, 0, 1) * fout;
      if (a <= 0) return;
      var yy = it.y + (1 - p) * it.px * .45 + float, glow = it.a ? (.5 + .5 * Math.sin(t / dur * TAU * 3)) : 0;
      ctx.save(); ctx.globalAlpha = a; ctx.font = (it.f.st ? it.f.st + " " : "") + it.f.w + " " + it.px.toFixed(1) + "px " + it.f.fam;
      if (it.kind === "t") {
        ctx.shadowColor = it.a ? acc : (dark ? "rgba(255,255,255,.65)" : "rgba(0,0,0,.55)"); ctx.shadowBlur = it.a ? W * (.016 + .014 * glow) : W * .01; ctx.shadowOffsetY = it.a ? 0 : W * .004;
      } else { ctx.shadowColor = dark ? "rgba(255,255,255,.55)" : "rgba(0,0,0,.5)"; ctx.shadowBlur = W * .008; ctx.shadowOffsetY = W * .003; }
      ctx.fillStyle = it.a ? acc : (it.kind === "g" ? (lt.plate ? acc : (dark ? "#16162a" : "#fff")) : tcol);
      if (it.kind === "g" && !it.a) ctx.globalAlpha = a * .9;
      if (it.col) { // chữ theo thiết kế: giữ đúng màu/độ thưa của poster, bóng nhẹ để vẫn đọc được trên nền
        var cl = lumHex(it.col); ctx.fillStyle = it.col; ctx.globalAlpha = a;
        ctx.shadowColor = cl > .55 ? "rgba(0,0,0,.42)" : "rgba(255,255,255,.35)"; ctx.shadowBlur = W * .012; ctx.shadowOffsetY = W * .004;
        if (it.a && it.kind === "t") { ctx.shadowColor = it.col; ctx.shadowBlur = W * (.008 + .008 * glow); ctx.shadowOffsetY = 0; }
        drawWord(ctx, it.t, it.x, yy, it.tr, it.px); ctx.restore(); return;
      }
      ctx.fillText(it.t, it.x, yy); ctx.restore();
    });
    // hiện/tắt toàn khung
    var fade = 1 - Math.min(fin, fout); if (fade > .001) { ctx.fillStyle = "rgba(0,0,0," + (fade * .75).toFixed(3) + ")"; ctx.fillRect(0, 0, W, H); }
    ctx.restore();
  };

  /* ---------------- gắn vào trang ---------------- */
  var RAF = null, LIVE = new Set(), IO = null;
  function tick(ts) {
    LIVE.forEach(function (m) { if (m.visible) m.frame(ts); });
    RAF = LIVE.size ? requestAnimationFrame(tick) : null;
  }
  function kick() { if (!RAF && LIVE.size) RAF = requestAnimationFrame(tick); }
  function ioGet() {
    if (IO || !root.IntersectionObserver) return IO;
    IO = new IntersectionObserver(function (es) { es.forEach(function (e) { var m = e.target.__x24; if (m) { m.visible = e.isIntersecting; if (m.still && m.img) m.render(m.spec.dur * .5); } }); }, { rootMargin: "120px" });
    return IO;
  }
  api.mount = function (host, spec, opts) {
    opts = opts || {};
    var cv = document.createElement("canvas"), ctx = cv.getContext("2d"), m = { visible: true, host: host, still: !!opts.still, t0: null, img: null, spec: spec, texts: opts.texts, hover: !!opts.hover, hoverOn: false };
    cv.style.cssText = "display:block;width:100%;height:100%"; host.appendChild(cv);
    function size() {
      var r = host.getBoundingClientRect(), dpr = Math.min(opts.dpr || root.devicePixelRatio || 1, 2.5), w = Math.max(40, r.width), h = Math.max(40, r.height);
      var maxW = opts.maxW || 1080; if (w * dpr > maxW) dpr = maxW / w;
      var cw = Math.round(w * dpr), ch = Math.round(h * dpr);
      if (cv.width !== cw || cv.height !== ch) { cv.width = cw; cv.height = ch; }
      m.W = w; m.H = h; m.dpr = dpr; return [w, h, dpr];
    }
    m.render = function (t) {
      if (!m.img) return; var s = size(); ctx.setTransform(s[2], 0, 0, s[2], 0, 0); ctx.__dpr = s[2];
      api.draw(ctx, m.spec, m.img, t, s[0], s[1], m.texts);
    };
    m.frame = function (ts) {
      if (m.still && !m.hoverOn) return;
      if (m.t0 == null) m.t0 = ts; m.render((ts - m.t0) / 1000);
    };
    m.setTexts = function (t) { m.texts = t; if (m.still) m.render(m.spec.dur * .5); };
    m.setSpec = function (s) { m.spec = s; if (m.still) m.render(m.spec.dur * .5); };
    m.stop = function () { LIVE.delete(m); if (IO) IO.unobserve(host); try { cv.remove(); } catch (e) {} delete host.__x24; };
    host.__x24 = m;
    var io = ioGet(); if (io) io.observe(host);
    var ro = root.ResizeObserver ? new ResizeObserver(function () { if (m.img && (m.still || !LIVE.has(m))) m.render(m.still ? m.spec.dur * .5 : 0); }) : null; if (ro) ro.observe(host);
    var prev = m.stop; m.stop = function () { if (ro) ro.disconnect(); prev(); };
    Promise.all([api.loadImage(spec.src), api.fontsReady(spec)]).then(function (r) {
      m.img = r[0]; if (m.still) { m.render(m.spec.dur * .5); if (m.hover) { host.addEventListener("pointerenter", function () { m.hoverOn = true; m.t0 = null; LIVE.add(m); kick(); }); host.addEventListener("pointerleave", function () { m.hoverOn = false; LIVE.delete(m); m.render(m.spec.dur * .5); }); } }
      else { LIVE.add(m); kick(); }
    }).catch(function () { host.style.background = "#222"; });
    return m;
  };

  /* <x24-anim data-spec='{…}' data-texts='{…}' data-mode="loop|still|hover"> — dùng được trong chuỗi HTML */
  if (root.customElements && !customElements.get("x24-anim")) {
    customElements.define("x24-anim", class extends HTMLElement {
      connectedCallback() {
        if (this.__x24) return; var spec, texts;
        try { spec = JSON.parse(this.getAttribute("data-spec")); } catch (e) { return; }
        try { texts = JSON.parse(this.getAttribute("data-texts") || "null"); } catch (e) { texts = null; }
        this.style.cssText += ";display:block;position:relative;width:100%;height:100%;overflow:hidden";
        var mode = this.getAttribute("data-mode") || "loop";
        api.mount(this, spec, { texts: texts, still: mode !== "loop", hover: mode === "hover" });
      }
      disconnectedCallback() { if (this.__x24) this.__x24.stop(); }
    });
  }

  /* ---------------- ghi video ngay trên trình duyệt (MediaRecorder) ---------------- */
  api.record = function (spec, opt) {
    opt = opt || {};
    return Promise.all([api.loadImage(spec.src), api.fontsReady(spec)]).then(function (r) {
      var img = r[0], W = opt.w || 720, H = opt.h || Math.round(W * 16 / 9), cv = document.createElement("canvas"); cv.width = W; cv.height = H;
      var ctx = cv.getContext("2d"), fps = opt.fps || 30, dur = spec.dur || 10, type = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].filter(function (t) { return root.MediaRecorder && MediaRecorder.isTypeSupported(t); })[0];
      if (!type) return Promise.reject(new Error("Trình duyệt chưa hỗ trợ ghi video"));
      var stream = cv.captureStream(fps), rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: opt.bps || 6e6 }), chunks = [], t0 = null;
      rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
      return new Promise(function (res) {
        rec.onstop = function () { res(new Blob(chunks, { type: type.split(";")[0] })); };
        rec.start(250);
        (function loop(ts) { if (t0 == null) t0 = ts; var t = (ts - t0) / 1000; if (t >= dur) { rec.stop(); return; } api.draw(ctx, spec, img, t, W, H, opt.texts); if (opt.onProgress) opt.onProgress(t / dur); requestAnimationFrame(loop); })(performance.now());
      });
    });
  };

  /* khung hình theo thời điểm cố định (cho công cụ xuất video bằng trình duyệt không đầu) */
  api.frameTo = function (canvas, spec, t, texts) {
    return Promise.all([api.loadImage(spec.src), api.fontsReady(spec)]).then(function (r) {
      var ctx = canvas.getContext("2d"); ctx.setTransform(1, 0, 0, 1, 0, 0); api.draw(ctx, spec, r[0], t, canvas.width, canvas.height, texts); return true;
    });
  };

  root.X24R = api;
})(typeof window !== "undefined" ? window : this);
