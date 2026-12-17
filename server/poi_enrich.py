"""Tự động làm giàu dữ liệu bản đồ Xanh24 (Giang 13/12/2026): cập nhật địa điểm sẵn có và tìm thêm địa điểm mới
(bệnh viện, nơi thường tổ chức sự kiện, di tích, bảo tàng, công viên) — 6 tiếng/lần.

Nguồn (đều cho phép dùng lại, có ghi nguồn):
- OpenStreetMap qua Overpass API (ODbL): tên, toạ độ, địa chỉ, giờ mở cửa, điện thoại, website, mã Wikidata.
- Wikidata (CC0): ảnh đại diện (P18), website, Wikipedia tương ứng.
- Wikipedia (CC BY-SA): đoạn tóm tắt làm tư liệu cho AI viết bài giới thiệu (chỉ dùng thông tin có trong tư liệu).
- Ảnh: Wikimedia Commons / Openverse có giấy phép tự do, lưu về kho ảnh của mình, ghi tác giả + giấy phép.
Không lấy đánh giá / ảnh từ Google Maps (điều khoản Google cấm lưu và cấm dùng trên bản đồ không phải Google).

Quy tắc ghi: chỉ điền trường đang TRỐNG (không ghi đè dữ liệu do người quản trị nhập). Bài viết tự động chỉ thay mô tả
ngắn (< 250 ký tự) hoặc bài tự động trước đó; địa danh có bài biên soạn tay (extra.hn) không bị đổi nội dung.

Lịch: một "chu kỳ" mỗi 6 giờ, chia thành nhiều lượt nhỏ (mỗi lượt cron tối đa ~150 giây) qua các bước
discover (quét OSM, khớp / thêm địa điểm) → content (Wikidata + Wikipedia + AI viết bài) → images (ảnh có giấy phép) → xong.
Chạy kèm cron Go! 15 phút/lần (/api/public/go/cron/tick) hoặc gọi riêng /api/public/poi-enrich/cron?key=CRON_SECRET
(&force=1 để bắt đầu chu kỳ mới ngay). Trạng thái: GET /api/admin/poi-enrich.
Tắt bằng biến môi trường POI_ENRICH=0.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

from flask import Blueprint, jsonify, request

from auth import require
from db import ex, get_setting, now, q, set_setting

pe = Blueprint("poi_enrich", __name__)

STATE_KEY = "poi_enrich_state"
LAST_KEY = "poi_enrich_last"
FAIL_KEY = "poi_enrich_img_fail"
EVERY = 6 * 3600
UA = "Xanh24Bot/1.0 (https://xanh24.com; map data enrichment)"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]
WIKIDATA = "https://www.wikidata.org/w/api.php"
BBOX = (20.53, 105.28, 21.39, 106.02)  # Hà Nội (nam, tây, bắc, đông)
MAX_NEW = 60        # địa điểm mới tối đa mỗi chu kỳ
MAX_ARTICLES = 25   # bài viết AI tối đa mỗi chu kỳ (giữ chi phí)
SHORT = 250         # mô tả ngắn hơn mức này được viết lại

# (danh mục Xanh24, bộ lọc Overpass, là nơi tổ chức sự kiện)
GROUPS = [
    ("y-te", '["amenity"="hospital"]["name"]', False),
    ("du-lich", '["amenity"~"^(theatre|arts_centre|conference_centre|exhibition_centre|events_venue)$"]["name"]', True),
    ("du-lich", '["leisure"="stadium"]["name"]', True),
    ("du-lich", '["tourism"~"^(museum|gallery|zoo|theme_park|attraction)$"]["name"]["wikidata"]', False),
    ("di-tich", '["historic"]["name"]["wikidata"]', False),
    ("di-tich", '["amenity"="place_of_worship"]["name"]["wikidata"]', False),
    ("cong-vien", '["leisure"="park"]["name"]["wikidata"]', False),
]
CATS = sorted({g[0] for g in GROUPS})  # bước ảnh chỉ chạy cho các nhóm này (quán ăn không tìm ảnh Commons)
# Quán ăn, quán cà phê (Giang 17/12/2026: Mai cần biết quán thật quanh khách). Quét riêng một bước "food" vì số lượng lớn;
# không viết bài AI, không tìm ảnh. Tắt bằng POI_ENRICH_FOOD=0.
FOOD_GROUPS = [
    ("an-uong", '["amenity"~"^(restaurant|fast_food|food_court|cafe|ice_cream)$"]["name"]', False),
]
FOOD_KIND = {"restaurant": "quán ăn, nhà hàng", "fast_food": "quán ăn nhanh", "food_court": "khu ẩm thực",
             "cafe": "quán cà phê", "ice_cream": "quán kem"}
CUISINE_VI = {"vietnamese": "món Việt", "noodle": "bún phở", "pho": "phở", "noodle_soup": "phở bún", "coffee_shop": "cà phê",
              "bubble_tea": "trà sữa", "tea": "trà", "bakery": "bánh", "sandwich": "bánh mì", "banh_mi": "bánh mì", "rice": "cơm",
              "hot_pot": "lẩu", "barbecue": "nướng", "seafood": "hải sản", "chicken": "gà", "vegetarian": "chay", "vegan": "chay",
              "korean": "Hàn Quốc", "japanese": "Nhật", "chinese": "Trung Hoa", "thai": "Thái", "pizza": "pizza",
              "burger": "burger", "breakfast": "ăn sáng", "ice_cream": "kem", "dessert": "chè, tráng miệng", "beer": "bia"}
MAX_NEW_FOOD = int(os.environ.get("POI_ENRICH_FOOD_MAX", "600"))  # quán mới tối đa mỗi chu kỳ (6 giờ)
# tổng số quán tự thêm tối đa: trang bản đồ tải mọi địa điểm một lần (giới hạn phản hồi 4,5 MB của Vercel)
MAX_FOOD_TOTAL = int(os.environ.get("POI_ENRICH_FOOD_TOTAL", "3000"))


def food_on():
    return os.environ.get("POI_ENRICH_FOOD", "1") != "0"
VENUE_TAG = "địa điểm tổ chức sự kiện"

ARTICLE_PROMPT = (
    "Bạn là biên tập viên bản đồ du lịch Xanh24. Viết bài giới thiệu tiếng Việt cho địa điểm ở Hà Nội dưới đây, "
    "CHỈ dùng thông tin có trong phần TƯ LIỆU (không thêm năm, số liệu, giờ mở cửa, giá vé nếu tư liệu không có). "
    "Tư liệu tiếng Anh thì dịch ý sang tiếng Việt. Văn phong thân thiện, chính xác.\n"
    "Trả về JSON duy nhất: {\"summary\": \"1 câu 20–40 từ\", \"body\": \"bài 180–350 từ, chia 2–3 mục bằng dòng bắt đầu '## ' "
    "(ví dụ ## Giới thiệu, ## Lịch sử, ## Tham quan / ## Dịch vụ), có thể có gạch đầu dòng '- '\"}. "
    "Tư liệu quá ít để viết 120 từ đúng sự thật thì trả {\"summary\": \"\", \"body\": \"\"}.\n\n")


def enabled():
    return os.environ.get("POI_ENRICH", "1") != "0"


# ------------------------------------------------------------------ tiện ích
def _jl(s, default):
    try:
        v = json.loads(s) if isinstance(s, str) else s
        return v if v is not None else default
    except Exception:
        return default


def _fold(s):
    import hn_places
    return hn_places._fold(s)


def _get(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _dist(a1, o1, a2, o2):
    import math
    r = math.pi / 180
    x = math.sin((a2 - a1) * r / 2) ** 2 + math.cos(a1 * r) * math.cos(a2 * r) * math.sin((o2 - o1) * r / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(x))


_STOP = {"benh", "vien", "chua", "den", "dinh", "nha", "tho", "cong", "vien", "bao", "tang", "ha", "noi", "hanoi", "the", "of",
         "va", "trung", "tam", "khu", "di", "tich"}


def _tokens(name):
    return {t for t in _fold(name).split() if t not in _STOP and len(t) > 1}


def _same_name(a, b):
    fa, fb = _fold(a), _fold(b)
    if not fa or not fb:
        return False
    if fa == fb or fa in fb or fb in fa:
        return True
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.6


_DAYS = {"Mo": "T2", "Tu": "T3", "We": "T4", "Th": "T5", "Fr": "T6", "Sa": "T7", "Su": "CN", "PH": "ngày lễ"}


def hours_vi(oh):
    """Giờ mở cửa dạng OSM ("Mo-Fr 07:30-17:00; Sa 08:00-12:00") → tiếng Việt dễ đọc."""
    oh = str(oh or "").strip()
    if not oh:
        return ""
    if oh == "24/7":
        return "Mở cửa 24/7"
    s = re.sub(r"\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b", lambda m: _DAYS[m.group(1)], oh)
    s = s.replace(" off", " nghỉ").replace("; ", "; ").replace("-", "–")
    return s[:200]


def _url_ok(u):
    return isinstance(u, str) and re.match(r"^https?://[^\s]+$", u) and len(u) < 300


# ------------------------------------------------------------------ OSM
def overpass_query(groups=None):
    s, w, n, e = BBOX
    parts = "".join(f"nwr{flt}({s},{w},{n},{e});" for _, flt, _ in (groups or GROUPS))
    return f"[out:json][timeout:90];({parts});out center tags;"


def fetch_osm(groups=None):
    """Tải danh sách địa điểm từ OSM; thử máy chủ dự phòng khi lỗi (máy bận hay trả trang lỗi HTML thay cho JSON)."""
    data = urllib.parse.urlencode({"data": overpass_query(groups)}).encode()
    last = None
    for url in OVERPASS:
        try:
            return _get(url, data=data, timeout=120).get("elements") or []
        except Exception as e:  # noqa
            last = e
            print(f"  (poi_enrich: Overpass {url} lỗi: {type(e).__name__}: {e})")
    raise last or RuntimeError("Overpass")


def _group_of(tags):
    for cat, flt, venue in GROUPS:
        ok = True
        for k, op, v in re.findall(r'\["([^"]+)"(?:(=|~)"([^"]*)")?\]', flt):
            val = tags.get(k)
            if val is None or (op == "=" and val != v) or (op == "~" and not re.search(v, val)):
                ok = False
                break
        if ok:
            return cat, venue
    return None, False


def candidate(el):
    """Phần tử OSM → địa điểm ứng viên (hoặc None nếu thiếu tên / toạ độ)."""
    t = el.get("tags") or {}
    name = (t.get("name:vi") or t.get("name") or "").strip()
    lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
    lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
    cat, venue = _group_of(t)
    tags = ""
    if not cat and t.get("amenity") in FOOD_KIND:
        cat = "an-uong"
        cu = [CUISINE_VI.get(x.strip().lower(), "") for x in re.split(r"[;,]", t.get("cuisine") or "")]
        tags = ", ".join(dict.fromkeys(x for x in [FOOD_KIND[t["amenity"]]] + cu if x))
    if not name or lat is None or lng is None or not cat:
        return None
    addr = ", ".join(x for x in [" ".join(x for x in [t.get("addr:housenumber"), t.get("addr:street")] if x),
                                 t.get("addr:subdistrict") or t.get("addr:quarter") or "", "Hà Nội"] if x)
    web = t.get("website") or t.get("contact:website") or t.get("url") or ""
    return {"osm": f"{el.get('type')}/{el.get('id')}", "name": name[:200], "name_en": (t.get("name:en") or "")[:200],
            "cat": cat, "venue": venue, "lat": round(float(lat), 6), "lng": round(float(lng), 6),
            "address": addr if addr != "Hà Nội" else "", "phone": (t.get("phone") or t.get("contact:phone") or "")[:60],
            "website": web if _url_ok(web) else "", "hours": hours_vi(t.get("opening_hours")),
            "wikidata": t.get("wikidata") or "" if re.match(r"^Q\d+$", t.get("wikidata") or "") else "", "tags": tags}


def _ward(c):
    import hn_places
    import hn_wards
    u = hn_wards.from_address(c.get("address") or "") or hn_wards.from_point(c["lat"], c["lng"])
    if not u:
        return None
    s = hn_places.ward_slug(u)
    return s if q("SELECT 1 FROM wards WHERE slug=?", (s,), one=True) else None


def _cell(lat, lng):
    return (int(lat * 50), int(lng * 50))  # ô ~2 km để chỉ so tên với địa điểm ở gần (nhanh khi có hàng nghìn quán)


def discover(cands, log=print, max_new=None):
    """Khớp ứng viên OSM với địa điểm sẵn có (điền trường trống) hoặc thêm mới. Trả thống kê."""
    max_new = MAX_NEW if max_new is None else max_new
    rows = [dict(r) for r in q("SELECT id, name, name_en, category, lat, lng, address, phone, website, hours, tags, extra "
                               "FROM pois WHERE status='published'")]
    by_osm = {}
    for r in rows:
        r["_e"] = _jl(r["extra"], {}) if isinstance(_jl(r["extra"], {}), dict) else {}
        if r["_e"].get("osm"):
            by_osm[r["_e"]["osm"]] = r
    grid = {}
    for r in rows:
        if r["lat"] is not None and r["lng"] is not None:
            grid.setdefault(_cell(r["lat"], r["lng"]), []).append(r)
    t = now()
    matched = filled = added = 0
    for c in cands:
        r = by_osm.get(c["osm"])
        if not r:
            best = None
            ci, cj = _cell(c["lat"], c["lng"])
            near = [x for di in (-1, 0, 1) for dj in (-1, 0, 1) for x in grid.get((ci + di, cj + dj), ())]
            for x in near:
                if x["lat"] is None or x["lng"] is None or not _same_name(x["name"], c["name"]):
                    continue
                d = _dist(x["lat"], x["lng"], c["lat"], c["lng"])
                if d < (1500 if _fold(x["name"]) == _fold(c["name"]) else 400) and (not best or d < best[0]):
                    best = (d, x)
            r = best[1] if best else None
        if r:
            matched += 1
            sets = {k: c[k] for k in ("name_en", "address", "phone", "website", "hours") if c[k] and not (r.get(k) or "").strip()}
            e = dict(r["_e"])
            e.update({"osm": c["osm"], "enrich_at": t})
            if c["wikidata"]:
                e["wikidata"] = c["wikidata"]
            if c["venue"]:
                e["venue"] = True
                tags = r.get("tags") or ""
                if VENUE_TAG not in tags:
                    sets["tags"] = (tags + ", " if tags else "") + VENUE_TAG
            sets["extra"] = json.dumps(e, ensure_ascii=False)
            if len(sets) > 1:
                filled += 1
            ex(f"UPDATE pois SET {','.join(f'{k}=?' for k in sets)}, updated_at=? WHERE id=?", (*sets.values(), t, r["id"]))
            r.update(sets)
            r["_e"] = e
            by_osm[c["osm"]] = r
            continue
        if added >= max_new:
            continue
        e = {"osm": c["osm"], "enrich_at": t, "auto": True}
        if c["wikidata"]:
            e["wikidata"] = c["wikidata"]
        if c["venue"]:
            e["venue"] = True
        fields = {"name": c["name"], "name_en": c["name_en"], "category": c["cat"], "ward_slug": _ward(c),
                  "address": c["address"], "phone": c["phone"], "website": c["website"], "hours": c["hours"],
                  "description": "", "lat": c["lat"], "lng": c["lng"], "tags": VENUE_TAG if c["venue"] else (c.get("tags") or ""),
                  "featured": 0, "images": "[]", "extra": json.dumps(e, ensure_ascii=False)}
        cols = list(fields)
        pid = ex(f"INSERT INTO pois({','.join(cols)},status,created_at,updated_at,published_at,published_by) "
                 f"VALUES({','.join('?' * len(cols))},'published',?,?,?,?)", (*fields.values(), t, t, t, "poi_enrich"))
        if pid is None:
            pid = q("SELECT id FROM pois WHERE published_by='poi_enrich' ORDER BY id DESC LIMIT 1", one=True)["id"]
        ex("UPDATE pois SET code=? WHERE id=?", (f"X24-{pid:05d}", pid))
        new = dict(fields, id=pid, _e=e)
        rows.append(new)
        grid.setdefault(_cell(c["lat"], c["lng"]), []).append(new)
        by_osm[c["osm"]] = new
        added += 1
    log(f"  (poi_enrich: OSM {len(cands)} địa điểm — khớp {matched}, bổ sung {filled}, thêm mới {added})")
    return {"osm": len(cands), "matched": matched, "filled": filled, "added": added}


# ------------------------------------------------------------------ Wikidata / Wikipedia / AI
def wikidata(qid):
    j = _get(WIKIDATA + "?" + urllib.parse.urlencode({"action": "wbgetentities", "ids": qid, "format": "json",
                                                      "props": "claims|sitelinks|labels", "languages": "vi|en"}), timeout=20)
    ent = (j.get("entities") or {}).get(qid) or {}
    cl = ent.get("claims") or {}

    def val(p):
        try:
            return cl[p][0]["mainsnak"]["datavalue"]["value"]
        except Exception:
            return None
    sl = ent.get("sitelinks") or {}
    return {"image": val("P18") or "", "website": val("P856") or "",
            "viwiki": (sl.get("viwiki") or {}).get("title") or "", "enwiki": (sl.get("enwiki") or {}).get("title") or "",
            "label_en": ((ent.get("labels") or {}).get("en") or {}).get("value") or ""}


def wiki_summary(lang, title):
    if not title:
        return None
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    j = _get(url, timeout=20)
    text = (j.get("extract") or "").strip()
    page = ((j.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
    return {"text": text, "url": page, "title": j.get("title") or title} if text else None


def write_article(p, docs):
    """AI viết bài từ tư liệu Wikipedia. Trả (summary, body) hoặc None."""
    import sb_mai
    import ai_usage
    facts = [f"Tên: {p['name']}", f"Địa chỉ: {p.get('address') or ''}", f"Giờ mở cửa (OSM): {p.get('hours') or ''}"]
    src = "\n\n".join(f"[{d['lang']}] {d['title']}: {d['text']}" for d in docs)[:6000]
    body = {"_feature": "poi_enrich", "model": ai_usage.model_for("poi_enrich", os.environ.get("POI_ENRICH_MODEL", "claude-haiku-5-5")),
            "max_tokens": 1500, "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": ARTICLE_PROMPT + "\n".join(facts) + "\n\nTƯ LIỆU:\n" + src}]}
    j = sb_mai._claude(body, timeout=60)
    text = "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")
    d = sb_mai._json_from(text) or {}
    s, b = str(d.get("summary") or "").strip(), str(d.get("body") or "").strip()
    return (s, b) if s and len(b) > 300 else None


def _needs_content(r, e):
    if e.get("hn"):
        return False
    desc = (r["description"] or "").strip()
    return not e.get("content_at") and (len(desc) < SHORT or e.get("article_auto"))


def content_one(r, budget_left):
    """Bổ sung website + bài viết cho một địa điểm có mã Wikidata. Trả 'article' | 'info' | ''."""
    e = _jl(r["extra"], {}) or {}
    wd = wikidata(e["wikidata"])
    sets, done = {}, ""
    if wd["website"] and _url_ok(wd["website"]) and not (r["website"] or "").strip():
        sets["website"] = wd["website"]
        done = "info"
    if wd["label_en"] and not (r["name_en"] or "").strip():
        sets["name_en"] = wd["label_en"][:200]
    e["wd_image"] = wd["image"]
    sources = [{"title": "OpenStreetMap", "url": f"https://www.openstreetmap.org/{e['osm']}"}] if e.get("osm") else []
    sources.append({"title": "Wikidata", "url": f"https://www.wikidata.org/wiki/{e['wikidata']}"})
    if _needs_content(r, e) and budget_left > 25:
        docs = []
        for lang, title in (("vi", wd["viwiki"]), ("en", wd["enwiki"])):
            try:
                s = wiki_summary(lang, title)
            except Exception as ex_:  # noqa
                print(f"  (poi_enrich: Wikipedia {lang} '{title}' lỗi: {type(ex_).__name__})")
                s = None
            if s:
                docs.append(dict(s, lang=lang))
                sources.append({"title": f"Wikipedia ({lang}) – {s['title']}", "url": s["url"]})
        import hashlib
        h = hashlib.sha1("\n".join(d["text"] for d in docs).encode()).hexdigest()[:16] if docs else ""
        if docs and not (e.get("article_auto") and e.get("src_hash") == h):  # tư liệu không đổi thì không viết lại
            art = write_article(dict(r), docs)
            if art:
                sets["description"] = art[0] + "\n\n" + art[1]
                e.update({"article": True, "article_auto": True, "summary": art[0], "updated": time.strftime("%m/%Y"), "src_hash": h})
                done = "article"
        e["content_at"] = now()
    e["sources"] = e.get("sources") if e.get("hn") else sources
    sets["extra"] = json.dumps(e, ensure_ascii=False)
    ex(f"UPDATE pois SET {','.join(f'{k}=?' for k in sets)}, updated_at=? WHERE id=?", (*sets.values(), now(), r["id"]))
    return done


# ------------------------------------------------------------------ ảnh
RULES = ("Bạn chọn ảnh minh hoạ cho địa điểm trên bản đồ Hà Nội: {subject}\n"
         "Ảnh đạt: ảnh chụp thật, nhìn rõ ĐÚNG công trình / cảnh quan / toà nhà của địa điểm này (cổng, mặt tiền, toàn cảnh, "
         "không gian bên trong đặc trưng), sáng, rõ nét. Loại: địa điểm khác, bản đồ, sơ đồ, logo, ảnh có chữ lớn, áp phích, "
         "tranh vẽ, chân dung cận mặt, ảnh mờ tối, ảnh người bệnh / cảnh điều trị. "
         'Chỉ trả lời JSON: {{"ok":[chỉ số ảnh đạt, ảnh đúng nhất đứng đầu]}}. Không có ảnh đạt thì {{"ok":[]}}.')


def _save(f):
    import mai_cards
    saved = mai_cards._save_img(mai_cards._fetch_image(f["url"]))
    return {"url": saved["url"], "thumb": saved.get("thumb") or saved["url"], "w": saved.get("w"), "h": saved.get("h"),
            "credit": {k: f.get(k) or "" for k in ("author", "license", "license_url", "page", "source")}}


def image_one(r):
    """Ảnh cho một địa điểm: ảnh Wikidata (P18) trước, không có thì tìm + AI duyệt. Trả (ảnh, lý do)."""
    import mai_cards
    e = _jl(r["extra"], {}) or {}
    if e.get("wd_image"):
        try:
            f = mai_cards.commons_file(e["wd_image"])
            if f:
                return _save(f), None
        except Exception as ex_:  # noqa
            print(f"  (poi_enrich: ảnh Wikidata '{e['wd_image']}' lỗi: {type(ex_).__name__}: {ex_})")
    subject = f"\"{r['name']}\" ({r['name_en'] or ''}), {r['address'] or 'Hà Nội'}"[:300]
    seen = 0
    for qy in [x for x in dict.fromkeys([r["name_en"] or "", r["name"]]) if x][:2]:
        try:
            found = mai_cards.search_images(qy + ("" if "hanoi" in _fold(qy) or "ha noi" in _fold(qy) else " Hanoi"), limit=8)
        except Exception:
            continue
        seen += len(found)
        if not found:
            continue
        fit = mai_cards.ai_fit(subject, found, rules=RULES.format(subject=subject))
        if fit is None:
            fit = mai_cards._kw_fit(qy, found)
        for i in fit[:2]:
            try:
                return _save(found[i]), None
            except Exception:
                continue
    return None, (f"đã xem {seen} ảnh, chưa ảnh nào đúng" if seen else "không có ảnh có giấy phép")


# ------------------------------------------------------------------ chu kỳ
def _content_todo(after):
    out = []
    for r in q("SELECT id, name, name_en, address, hours, website, description, extra FROM pois "
               "WHERE status='published' AND id>? ORDER BY id", (after,)):
        e = _jl(r["extra"], {}) or {}
        if isinstance(e, dict) and e.get("wikidata") and not e.get("content_at"):
            out.append(r)
    return out


def _image_todo(after, fails):
    out = []
    for r in q("SELECT id, name, name_en, address, category, images, extra FROM pois "
               "WHERE status='published' AND id>? ORDER BY id", (after,)):
        if r["category"] not in CATS or _jl(r["images"], []):
            continue
        e = _jl(r["extra"], {}) or {}
        if not isinstance(e, dict) or e.get("hn") or not e.get("osm"):  # địa danh biên soạn tay do hn_places lo ảnh
            continue
        if (fails.get(str(r["id"])) or 0) >= 3:
            continue
        out.append(r)
    return out


def tick(budget=150, force=False, log=print):
    """Chạy một lượt. Bắt đầu chu kỳ mới khi đã quá 6 giờ (hoặc force). Trả trạng thái."""
    if not enabled():
        return {"off": True}
    t0 = time.time()
    st = get_setting(STATE_KEY, {}) or {}
    last = get_setting(LAST_KEY, {}) or {}
    if not st.get("stage"):
        if not force and now() - int(last.get("started") or 0) < EVERY:
            return {"idle": True, "next_in_min": int((EVERY - (now() - int(last.get("started") or 0))) / 60)}
        st = {"stage": "discover", "started": now(), "cursor": 0, "stats": {}}
    stats = st.setdefault("stats", {})
    try:
        if st["stage"] == "discover":
            try:
                cands = [c for c in (candidate(el) for el in fetch_osm()) if c]
                stats.update(discover(cands, log))
            except Exception as e:  # noqa
                stats["discover_error"] = f"{type(e).__name__}: {e}"[:200]
                log(f"  (poi_enrich: quét OSM lỗi: {stats['discover_error']})")
            st.update(stage="food" if food_on() else "content", cursor=0)
        if st["stage"] == "food":
            try:
                cands = [c for c in (candidate(el) for el in fetch_osm(FOOD_GROUPS)) if c and c["cat"] == "an-uong"]
                have = q("SELECT COUNT(*) n FROM pois WHERE category='an-uong' AND published_by='poi_enrich'", one=True)["n"]
                # gần vị trí trung tâm trước (quận nội thành), để giới hạn tổng không bỏ sót phố cổ
                cands.sort(key=lambda c: _dist(c["lat"], c["lng"], 21.0285, 105.8542))
                fs = discover(cands, log, max(0, min(MAX_NEW_FOOD, MAX_FOOD_TOTAL - have)))
                stats.update({f"food_{k}": v for k, v in fs.items()})
            except Exception as e:  # noqa
                stats["food_error"] = f"{type(e).__name__}: {e}"[:200]
                log(f"  (poi_enrich: quét quán ăn OSM lỗi: {stats['food_error']})")
            st.update(stage="content", cursor=0)
        if st["stage"] == "content":
            todo = _content_todo(st["cursor"])
            for r in todo:
                left = budget - (time.time() - t0)
                if left < 15:
                    break
                ai_ok = (stats.get("articles") or 0) < MAX_ARTICLES
                try:
                    done = content_one(r, left if ai_ok else 0)
                    stats[done or "checked"] = (stats.get(done or "checked") or 0) + 1
                except Exception as e:  # noqa
                    stats["content_errors"] = (stats.get("content_errors") or 0) + 1
                    log(f"  (poi_enrich: nội dung '{r['name']}' lỗi: {type(e).__name__}: {e})")
                    e2 = _jl(r["extra"], {}) or {}
                    e2["content_at"] = now()
                    ex("UPDATE pois SET extra=? WHERE id=?", (json.dumps(e2, ensure_ascii=False), r["id"]))
                st["cursor"] = r["id"]
            else:
                st.update(stage="images", cursor=0)
        if st["stage"] == "images":
            fails = get_setting(FAIL_KEY, {}) or {}
            todo = _image_todo(st["cursor"], fails)
            for r in todo:
                if budget - (time.time() - t0) < 25:
                    break
                try:
                    img, why = image_one(r)
                except Exception as e:  # noqa
                    img, why = None, f"{type(e).__name__}"
                if img:
                    ex("UPDATE pois SET images=?, updated_at=? WHERE id=?", (json.dumps([img], ensure_ascii=False), now(), r["id"]))
                    stats["images"] = (stats.get("images") or 0) + 1
                else:
                    fails[str(r["id"])] = (fails.get(str(r["id"])) or 0) + 1
                    stats["image_misses"] = (stats.get("image_misses") or 0) + 1
                st["cursor"] = r["id"]
            else:
                st["stage"] = "done"
            set_setting(FAIL_KEY, fails)
        if st["stage"] == "done":
            # Chu kỳ sau đọc lại Wikidata / Wikipedia cho mọi địa điểm (thông tin mới) — xoá dấu đã xử lý.
            for r in q("SELECT id, extra FROM pois WHERE extra LIKE ?", ('%"content_at"%',)):
                e = _jl(r["extra"], {}) or {}
                if isinstance(e, dict) and e.pop("content_at", None) is not None:
                    ex("UPDATE pois SET extra=? WHERE id=?", (json.dumps(e, ensure_ascii=False), r["id"]))
            set_setting(LAST_KEY, {"started": st["started"], "finished": now(), "stats": stats})
            set_setting(FAIL_KEY, {})
            log(f"  (poi_enrich: xong chu kỳ — {stats})")
            st = {}
    finally:
        set_setting(STATE_KEY, st)
    return {"stage": st.get("stage") or "done", "stats": stats, "seconds": round(time.time() - t0, 1)}


def status():
    st = get_setting(STATE_KEY, {}) or {}
    last = get_setting(LAST_KEY, {}) or {}
    n = q("SELECT COUNT(*) n FROM pois WHERE status='published' AND published_by='poi_enrich'", one=True)
    return {"enabled": enabled(), "running": st, "last": last, "every_hours": EVERY // 3600, "added_total": n["n"] if n else 0}


@pe.route("/api/public/poi-enrich/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    budget = min(max(int(request.args.get("budget") or 150), 20), 240)
    return jsonify(ok=True, **tick(budget=budget, force=request.args.get("force") == "1"))


@pe.route("/api/admin/poi-enrich")
@require()
def admin_status():
    return jsonify(status())
