"""Dữ liệu 103 trung tâm thương mại Việt Nam cho bản đồ Xanh24 (Giang 15/12/2026).

Danh sách gốc: https://seohot.vn/trung-tam-thuong-mai-viet-nam/ (tên + trang chính thức của từng TTTM), lưu sẵn ở
server/malls/seohot-103.json; mỗi chu kỳ thử tải lại trang đó để nhận thêm TTTM mới (lỗi thì dùng bản lưu sẵn).

Với từng TTTM, công cụ bổ sung (chỉ nguồn cho phép dùng lại, có ghi nguồn):
- Vị trí: OpenStreetMap (ODbL) — toạ độ, địa chỉ, giờ mở cửa, điện thoại, website, mã Wikidata; không có trên OSM thì
  tra Nominatim (OSM) theo tên + khu vực.
- Nhãn hàng / nhà hàng / dịch vụ: các cửa hàng có tên nằm TRONG ranh giới TTTM trên OSM (shop=*, amenity=*, leisure=*),
  chia 3 nhóm; thêm danh sách gian hàng nếu trang chính thức có dữ liệu có cấu trúc (JSON-LD / __NEXT_DATA__).
- Thông tin từ trang chính thức: mô tả (meta), điện thoại, địa chỉ, giờ mở cửa ở JSON-LD. KHÔNG lấy ảnh / logo trên trang
  chính thức (không có giấy phép rõ ràng).
- Ảnh: ảnh Wikidata (P18) hoặc ảnh Wikimedia Commons / Openverse có giấy phép tự do (mai_cards), AI duyệt đúng công trình,
  lưu về kho ảnh của mình, ghi tác giả + giấy phép.
- Bài giới thiệu: AI viết CHỈ từ tư liệu thu được (OSM, trang chính thức, Wikipedia), kèm danh sách nhãn hàng / nhà hàng /
  dịch vụ.

Ghi vào bảng pois (danh mục "mua-sam", thẻ "trung tâm thương mại", extra.mall = dữ liệu chi tiết). Chỉ điền trường đang
TRỐNG — không ghi đè dữ liệu người quản trị nhập. TTTM ở Hà Nội được gắn phường / xã nếu nhận ra.

Lịch: chu kỳ 7 ngày, chia lượt nhỏ ≤150 giây: list → locate → tenants → official → content → images → xong.
Chạy kèm cron sự kiện (/api/public/x24-events/cron) hoặc gọi riêng /api/public/malls/cron?key=CRON_SECRET (&force=1).
Trạng thái: GET /api/admin/malls. Dữ liệu công khai: GET /api/public/malls. Tắt: MALLS_ENRICH=0.
"""
import hashlib
import json
import math
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request

from flask import Blueprint, jsonify, request

from auth import require
from db import ex, get_setting, now, q, set_setting

mb = Blueprint("x24_malls", __name__)

SEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "malls", "seohot-103.json")
LISTING = "https://seohot.vn/trung-tam-thuong-mai-viet-nam/"
LISTING_API = "https://seohot.vn/wp-json/wp/v2/pages?slug=trung-tam-thuong-mai-viet-nam"
STATE_KEY = "malls_state"
LAST_KEY = "malls_last"
LIST_KEY = "malls_list"
EVERY = 7 * 86400
UA = "Xanh24Bot/1.0 (https://xanh24.com; map data enrichment)"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
WIKIDATA = "https://www.wikidata.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
CATEGORY = "mua-sam"
TAG = "trung tâm thương mại"
MAX_ARTICLES = 30
MAX_LIST = 60  # số tên tối đa mỗi nhóm lưu lại

FOOD = {"restaurant", "cafe", "fast_food", "food_court", "ice_cream", "bar", "pub", "biergarten"}
FOOD_SHOP = {"bakery", "confectionery", "tea", "coffee", "pastry", "beverages"}
SERVICE_AMENITY = {"cinema", "bank", "atm", "pharmacy", "clinic", "dentist", "doctors", "theatre", "arts_centre", "bureau_de_change",
                   "post_office", "car_wash", "childcare", "kindergarten", "toilets", "parking", "charging_station",
                   "money_transfer", "nightclub", "karaoke_box", "spa", "events_venue", "library", "payment_centre"}
SERVICE_SHOP = {"hairdresser", "beauty", "massage", "laundry", "dry_cleaning", "mobile_phone_accessories", "travel_agency",
                "copyshop", "photo", "tattoo", "optician", "money_lender", "pawnbroker", "rental", "repair"}
SERVICE_LEISURE = {"fitness_centre", "sports_centre", "amusement_arcade", "playground", "bowling_alley", "ice_rink",
                   "water_park", "escape_game", "trampoline_park", "swimming_pool", "indoor_play"}
_NOT_TENANT = {"toilets", "parking", "parking_entrance", "bicycle_parking", "motorcycle_parking", "vending_machine", "bench",
               "waste_basket", "recycling", "shelter", "fountain", "drinking_water", "atm"}

ARTICLE_PROMPT = (
    "Bạn là biên tập viên bản đồ Xanh24. Viết bài giới thiệu tiếng Việt cho trung tâm thương mại dưới đây, "
    "CHỈ dùng thông tin có trong DỮ KIỆN và TƯ LIỆU (không bịa năm khai trương, diện tích, số gian hàng, giờ mở cửa nếu không có). "
    "Tư liệu tiếng Anh thì dịch ý. Văn phong thân thiện, chính xác, hữu ích cho người đi mua sắm.\n"
    "Trả về JSON duy nhất: {\"summary\": \"1 câu 20–40 từ\", \"body\": \"bài 150–300 từ, chia 2–3 mục bằng dòng bắt đầu '## ' "
    "(ví dụ ## Giới thiệu, ## Mua sắm & ăn uống, ## Đi lại), có thể có gạch đầu dòng '- '\"}. "
    "Không liệt kê lại toàn bộ danh sách cửa hàng (danh sách được hiện riêng), chỉ nêu vài tên tiêu biểu nếu có. "
    "Tư liệu quá ít để viết 100 từ đúng sự thật thì trả {\"summary\": \"\", \"body\": \"\"}.\n\n")

IMG_RULES = ("Bạn chọn ảnh minh hoạ cho trung tâm thương mại trên bản đồ Xanh24: {subject}\n"
             "Ảnh đạt: ảnh chụp thật, nhìn rõ ĐÚNG toà nhà / mặt tiền / sảnh bên trong của trung tâm thương mại này, sáng, rõ nét. "
             "Loại: TTTM khác cùng thương hiệu ở thành phố khác, logo, bản đồ, sơ đồ, áp phích quảng cáo, ảnh có chữ lớn, ảnh mờ tối, "
             "chân dung người. "
             'Chỉ trả lời JSON: {{"ok":[chỉ số ảnh đạt, ảnh đúng nhất đứng đầu]}}. Không có ảnh đạt thì {{"ok":[]}}.')


def enabled():
    return os.environ.get("MALLS_ENRICH", "1") != "0"


# ------------------------------------------------------------------ tiện ích
def _jl(s, default):
    try:
        v = json.loads(s) if isinstance(s, str) else s
        return v if v is not None else default
    except Exception:
        return default


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("+", " plus ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s):
    return fold(s).replace(" ", "-")


def _http(url, data=None, timeout=60, accept="application/json"):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": accept,
                                                          "Accept-Language": "vi,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(6 * 1024 * 1024).decode("utf-8", "replace")


def _get(url, data=None, timeout=60):
    return json.loads(_http(url, data=data, timeout=timeout))


def _dist(a1, o1, a2, o2):
    r = math.pi / 180
    x = math.sin((a2 - a1) * r / 2) ** 2 + math.cos(a1 * r) * math.cos(a2 * r) * math.sin((o2 - o1) * r / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(x))


def _url_ok(u):
    return isinstance(u, str) and bool(re.match(r"^https?://[^\s<>\"]+$", u)) and len(u) < 300


_DAYS = {"Mo": "T2", "Tu": "T3", "We": "T4", "Th": "T5", "Fr": "T6", "Sa": "T7", "Su": "CN", "PH": "ngày lễ"}


def hours_vi(oh):
    oh = str(oh or "").strip()
    if not oh:
        return ""
    if oh == "24/7":
        return "Mở cửa 24/7"
    s = re.sub(r"\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b", lambda m: _DAYS[m.group(1)], oh)
    return s.replace(" off", " nghỉ").replace("-", "–")[:200]


# Từ chung của tên TTTM: bỏ khi so tên để chỉ còn phần riêng (vd. "Long Biên", "Royal City").
_GENERIC = {"vincom", "plaza", "center", "centre", "mega", "mall", "aeon", "plus", "trung", "tam", "thuong", "mai", "tttm",
            "shopping", "the", "vn", "viet", "nam", "vietnam", "tp", "thanh", "pho", "quan", "q"}
_BRANDS = ("vincom", "aeon", "crescent", "thiso", "saigon centre", "estella", "gigamall", "giga mall")


def _brand(name):
    f = fold(name)
    for b in _BRANDS:
        if b in f:
            return b.replace("giga mall", "gigamall")
    return ""


def _distinct(name):
    return {t for t in fold(name).split() if t not in _GENERIC and len(t) > 1}


def name_score(seed_name, osm_name):
    """Mức giống tên (0–1) giữa TTTM trong danh sách và tên trên OSM. Khác thương hiệu → 0."""
    bs, bo = _brand(seed_name), _brand(osm_name)
    if bs and bo and bs != bo:
        return 0.0
    if fold(seed_name) == fold(osm_name):
        return 1.0
    a, b = _distinct(seed_name), _distinct(osm_name)
    if not a:
        return 0.9 if bs and bs == bo else 0.0
    if not b:
        return 0.0
    s = len(a & b) / len(a)
    if bs and not bo:
        s *= 0.8
    return round(s, 3)


# ------------------------------------------------------------------ danh sách 103 TTTM
def load_seed():
    with open(SEED, encoding="utf-8") as f:
        return json.load(f)["malls"]


_OBJ = re.compile(r"\{[^{}]{0,2000}\}", re.S)


def _field(obj, k):
    m = re.search(r"(?:^|[,{\s])[\"']?" + k + r"[\"']?\s*:\s*(['\"])(.*?)(?<!\\)\1", obj, re.S)
    return m.group(2).strip() if m else ""


def parse_listing(html):
    """Đọc mảng TTTM nhúng trong trang seohot (mỗi phần tử {n: tên, u: trang, d: tên miền, c: vùng, t: thẻ, x: mô tả})."""
    html = html.replace("\\/", "/").replace('\\"', '"')
    out, seen = [], set()
    for m in _OBJ.finditer(html):
        obj = m.group(0)
        name = _field(obj, "n")
        url = _field(obj, "u")
        if not name or not _url_ok(url) or len(name) > 120:
            continue
        key = slug(name)
        if key in seen:
            continue
        seen.add(key)
        out.append({"key": key, "name": name, "url": url, "region": _field(obj, "c") or "other", "area": "", "operator": ""})
    return out


def fetch_listing():
    """Tải lại danh sách từ seohot (trang hoặc API WordPress). Trả [] khi lỗi / không đọc được."""
    for url in (LISTING_API, LISTING):
        try:
            text = _http(url, timeout=30, accept="text/html,application/json")
            if url == LISTING_API:
                try:
                    text = (json.loads(text) or [{}])[0].get("content", {}).get("rendered") or text
                except Exception:
                    pass
            items = parse_listing(text)
            if len(items) >= 50:
                return items
        except Exception as e:  # noqa
            print(f"  (malls: tải danh sách {url} lỗi: {type(e).__name__}: {e})")
    return []


def mall_list(refresh=False, log=print):
    """Danh sách hiện hành = bản lưu sẵn + TTTM mới thấy trên seohot (giữ khu vực / đơn vị vận hành từ bản lưu sẵn)."""
    seed = load_seed()
    extra = get_setting(LIST_KEY, []) or []
    if refresh:
        got = fetch_listing()
        if got:
            have = {m["key"] for m in seed}
            extra = [m for m in got if m["key"] not in have]
            set_setting(LIST_KEY, extra)
            log(f"  (malls: seohot có {len(got)} TTTM, {len(extra)} chưa có trong bản lưu sẵn)")
    return seed + [m for m in extra if isinstance(m, dict) and m.get("key")]


# ------------------------------------------------------------------ OSM: vị trí
def _overpass(ql, timeout=120):
    data = urllib.parse.urlencode({"data": ql}).encode()
    last = None
    for url in OVERPASS:
        try:
            return _get(url, data=data, timeout=timeout).get("elements") or []
        except Exception as e:  # noqa
            last = e
            print(f"  (malls: Overpass {url} lỗi: {type(e).__name__}: {e})")
    raise last or RuntimeError("Overpass")


def fetch_osm_malls():
    """Mọi TTTM có tên trên OSM ở Việt Nam."""
    return _overpass('[out:json][timeout:110];area["ISO3166-1"="VN"][admin_level=2]->.vn;'
                     '(nwr["shop"~"^(mall|department_store)$"]["name"](area.vn);'
                     'nwr["building"="retail"]["name"~"Vincom|AEON|Aeon|Mall|Plaza|Centre|Center",i](area.vn););out center tags;')


def _addr(t):
    parts = [" ".join(x for x in [t.get("addr:housenumber"), t.get("addr:street")] if x),
             t.get("addr:subdistrict") or t.get("addr:quarter") or t.get("addr:suburb") or "",
             t.get("addr:district") or "", t.get("addr:city") or t.get("addr:province") or ""]
    return ", ".join(x for x in parts if x)


def osm_info(el):
    t = el.get("tags") or {}
    lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
    lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
    web = t.get("website") or t.get("contact:website") or t.get("url") or ""
    wd = t.get("wikidata") or ""
    return {"osm": f"{el.get('type')}/{el.get('id')}", "name": (t.get("name:vi") or t.get("name") or "").strip(),
            "name_en": (t.get("name:en") or "").strip(), "lat": round(float(lat), 6) if lat is not None else None,
            "lng": round(float(lng), 6) if lng is not None else None, "address": _addr(t),
            "phone": (t.get("phone") or t.get("contact:phone") or "")[:60], "website": web if _url_ok(web) else "",
            "hours": hours_vi(t.get("opening_hours")), "wikidata": wd if re.match(r"^Q\d+$", wd) else "",
            "floors": t.get("building:levels") or "", "operator": t.get("operator") or "", "brand": t.get("brand") or ""}


def match_osm(mall, elements):
    """Chọn phần tử OSM đúng TTTM: tên giống nhất (≥0.6); hoà điểm thì ưu tiên địa chỉ chứa khu vực, rồi shop=mall."""
    area = _distinct(mall.get("area") or "") | set(fold(mall.get("area") or "").split())
    best = None
    for el in elements:
        t = el.get("tags") or {}
        names = [t.get(k) for k in ("name", "name:vi", "name:en", "alt_name", "official_name") if t.get(k)]
        s = max([name_score(mall["name"], n) for n in names] or [0])
        if s < 0.6:
            continue
        hay = set(fold(" ".join(str(v) for k, v in t.items() if k.startswith("addr:") or k in ("name", "is_in"))).split())
        bonus = (0.05 if area and area & hay else 0) + (0.02 if t.get("shop") == "mall" else 0) + (0.01 if el.get("type") != "node" else 0)
        sc = s + bonus
        if not best or sc > best[0]:
            best = (sc, el)
    return best[1] if best else None


def nominatim(mall):
    """Dự phòng khi OSM không có TTTM đúng tên: tra Nominatim (1 yêu cầu/giây theo chính sách sử dụng)."""
    time.sleep(1.1)
    qy = f"{mall['name']}, {mall.get('area') or ''}, Việt Nam".replace(", ,", ",")
    rows = _get(NOMINATIM + "?" + urllib.parse.urlencode({"q": qy, "format": "jsonv2", "countrycodes": "vn", "limit": 3,
                                                          "addressdetails": 1, "extratags": 1}), timeout=20)
    for r in rows or []:
        if name_score(mall["name"], r.get("name") or r.get("display_name") or "") < 0.6:
            continue
        t = dict(r.get("extratags") or {})
        t["name"] = r.get("name") or mall["name"]
        el = {"type": r.get("osm_type"), "id": r.get("osm_id"), "lat": float(r["lat"]), "lon": float(r["lon"]), "tags": t}
        info = osm_info(el)
        info["address"] = info["address"] or ", ".join((r.get("display_name") or "").split(", ")[:-2])[:200]
        return info
    return None


# ------------------------------------------------------------------ OSM: nhãn hàng / nhà hàng / dịch vụ
def tenant_query(osm, lat, lng):
    kind, _, oid = (osm or "").partition("/")
    inner = '(nwr["shop"]["name"](area.m);nwr["amenity"]["name"](area.m);nwr["leisure"]["name"](area.m););'
    if kind == "way" and oid.isdigit():
        return f"[out:json][timeout:60];way({oid});map_to_area->.m;{inner}out center tags;"
    if kind == "relation" and oid.isdigit():
        return f"[out:json][timeout:60];relation({oid});map_to_area->.m;{inner}out center tags;"
    r = 70
    return (f'[out:json][timeout:60];(node["shop"]["name"](around:{r},{lat},{lng});node["amenity"]["name"](around:{r},{lat},{lng});'
            f'node["leisure"]["name"](around:{r},{lat},{lng}););out tags;')


def classify(t):
    """Phần tử OSM → ('brands' | 'restaurants' | 'services' | None)."""
    shop, amen, leis = t.get("shop"), t.get("amenity"), t.get("leisure")
    if shop in ("mall", "department_store") and not t.get("brand"):
        return None
    if amen in _NOT_TENANT or amen == "parking":
        return None
    if amen in FOOD or shop in FOOD_SHOP:
        return "restaurants"
    if amen in SERVICE_AMENITY or shop in SERVICE_SHOP or leis in SERVICE_LEISURE:
        return "services"
    if shop:
        return "brands"
    if amen or leis:
        return "services"
    return None


_KIND_VI = {"restaurant": "nhà hàng", "cafe": "cà phê", "fast_food": "đồ ăn nhanh", "food_court": "khu ẩm thực",
            "ice_cream": "kem", "bar": "quầy bar", "pub": "quán bia", "bakery": "bánh", "tea": "trà", "coffee": "cà phê",
            "cinema": "rạp chiếu phim", "bank": "ngân hàng", "pharmacy": "nhà thuốc", "clinic": "phòng khám",
            "dentist": "nha khoa", "fitness_centre": "phòng tập", "amusement_arcade": "khu trò chơi", "playground": "khu vui chơi",
            "bowling_alley": "bowling", "ice_rink": "sân trượt băng", "hairdresser": "làm tóc", "beauty": "làm đẹp",
            "spa": "spa", "karaoke_box": "karaoke", "supermarket": "siêu thị", "clothes": "thời trang", "shoes": "giày dép",
            "cosmetics": "mỹ phẩm", "electronics": "điện máy", "mobile_phone": "điện thoại", "books": "sách",
            "toys": "đồ chơi", "jewelry": "trang sức", "sports": "thể thao", "bag": "túi xách", "watches": "đồng hồ",
            "optician": "kính mắt", "furniture": "nội thất", "baby_goods": "mẹ & bé", "convenience": "cửa hàng tiện lợi",
            "chemist": "dược mỹ phẩm", "perfumery": "nước hoa", "gift": "quà tặng", "computer": "máy tính"}


def tenants_from(elements):
    out = {"brands": [], "restaurants": [], "services": []}
    seen = set()
    for el in elements:
        t = el.get("tags") or {}
        grp = classify(t)
        name = (t.get("brand") or t.get("name") or "").strip()
        if not grp or not name or len(name) > 80:
            continue
        k = (grp, fold(name))
        if k in seen:
            continue
        seen.add(k)
        kind = t.get("cuisine") if grp == "restaurants" and t.get("cuisine") else (t.get("shop") or t.get("amenity") or t.get("leisure") or "")
        item = {"name": name, "kind": _KIND_VI.get(kind, kind.replace("_", " ").replace(";", ", "))[:40]}
        if t.get("level"):
            item["level"] = str(t["level"])[:10]
        out[grp].append(item)
    for k in out:
        out[k] = sorted(out[k], key=lambda x: fold(x["name"]))[:MAX_LIST]
    return out


# ------------------------------------------------------------------ trang chính thức
_TENANT_KEYS = re.compile(r'"(?:brandName|storeName|shopName|tenantName|brand_name|store_name|shop_name|tenant_name)"\s*:\s*"([^"]{2,60})"')
_CAT_HINT = re.compile(r'"(?:category|categoryName|category_name|type|group)"\s*:\s*"([^"]{2,60})"')


def parse_official(html):
    """Thông tin có cấu trúc trên trang chính thức: mô tả, điện thoại, địa chỉ, giờ mở cửa, tên gian hàng."""
    out = {"description": "", "phone": "", "address": "", "hours": "", "tenants": []}
    m = re.search(r'<meta[^>]+(?:name|property)=["\'](?:og:)?description["\'][^>]+content=["\']([^"\']{20,600})', html, re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']{20,600})["\'][^>]+(?:name|property)=["\'](?:og:)?description', html, re.I)
    if m:
        import html as h
        out["description"] = re.sub(r"\s+", " ", h.unescape(m.group(1))).strip()
    for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(blk.strip())
        except Exception:
            continue
        for o in (d if isinstance(d, list) else (d.get("@graph") or [d]) if isinstance(d, dict) else []):
            if not isinstance(o, dict):
                continue
            out["phone"] = out["phone"] or str(o.get("telephone") or "")[:60]
            a = o.get("address")
            if isinstance(a, dict):
                a = ", ".join(str(a.get(k)) for k in ("streetAddress", "addressLocality", "addressRegion") if a.get(k))
            if isinstance(a, str):
                out["address"] = out["address"] or a[:200]
            oh = o.get("openingHours")
            if isinstance(oh, list):
                oh = "; ".join(str(x) for x in oh)
            if isinstance(oh, str):
                out["hours"] = out["hours"] or hours_vi(oh)
    if not out["phone"]:
        m = re.search(r'href=["\']tel:([+\d][\d .\-]{7,18})', html)
        if m:
            out["phone"] = m.group(1).strip()
    if not out["hours"]:
        m = re.search(r"(?:Giờ mở cửa|Opening hours?)[^0-9]{0,40}(\d{1,2}[:h]\d{2}\s*[-–]\s*\d{1,2}[:h]\d{2})", re.sub(r"<[^>]+>", " ", html), re.I)
        if m:
            out["hours"] = m.group(1).replace(" ", "")
    names = []
    for nm in _TENANT_KEYS.findall(html):
        nm = nm.strip()
        if nm and fold(nm) not in {fold(x) for x in names}:
            names.append(nm)
    out["tenants"] = names[:150]
    return out


def official(mall):
    html = _http(mall["url"], timeout=25, accept="text/html")
    return parse_official(html)


# ------------------------------------------------------------------ Wikidata / Wikipedia / ảnh
def wd_search(name):
    j = _get(WIKIDATA + "?" + urllib.parse.urlencode({"action": "wbsearchentities", "search": name, "language": "vi",
                                                      "uselang": "vi", "type": "item", "limit": 5, "format": "json"}), timeout=20)
    for r in j.get("search") or []:
        if fold(r.get("label")) == fold(name):
            return r.get("id") or ""
    return ""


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
    j = _get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_")), timeout=20)
    text = (j.get("extract") or "").strip()
    page = ((j.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
    return {"text": text, "url": page, "title": j.get("title") or title} if text else None


def commons_file(title):
    """Thông tin một tệp Commons (ảnh P18) nếu có giấy phép tự do cho phép thương mại, ngược lại None."""
    import mai_cards as K
    title = str(title or "").strip()
    if not title:
        return None
    if not title.lower().startswith("file:"):
        title = "File:" + title
    p = {"action": "query", "format": "json", "titles": title, "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size",
         "iiurlwidth": "1280", "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl|ObjectName"}
    j = _get(COMMONS + "?" + urllib.parse.urlencode(p), timeout=20)
    for pg in ((j.get("query") or {}).get("pages") or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = K._strip((md.get("LicenseShortName") or {}).get("value"))
        url = K._https(ii.get("thumburl") or ii.get("url") or "")
        if ii.get("mime") in ("image/jpeg", "image/png", "image/webp") and K.license_ok(lic) and K.url_ok(url):
            return {"url": url, "thumb": K._small(url), "author": K._strip((md.get("Artist") or {}).get("value"))[:120] or "Không rõ tác giả",
                    "license": lic, "license_url": (md.get("LicenseUrl") or {}).get("value") or "",
                    "page": ii.get("descriptionurl") or "", "source": "Wikimedia Commons"}
    return None


def _save(f):
    import mai_cards
    saved = mai_cards._save_img(mai_cards._fetch_image(f["url"]))
    return {"url": saved["url"], "thumb": saved.get("thumb") or saved["url"], "w": saved.get("w"), "h": saved.get("h"),
            "credit": {k: f.get(k) or "" for k in ("author", "license", "license_url", "page", "source")}}


def image_one(r, m):
    import mai_cards
    if m.get("wd_image"):
        try:
            f = commons_file(m["wd_image"])
            if f:
                return _save(f), None
        except Exception as e:  # noqa
            print(f"  (malls: ảnh Wikidata '{m['wd_image']}' lỗi: {type(e).__name__}: {e})")
    city = m.get("area") or ""
    subject = f"\"{r['name']}\" ({r['name_en'] or ''}), {r['address'] or city}"[:300]
    seen = 0
    for qy in [x for x in dict.fromkeys([r["name"], r["name_en"] or ""]) if x][:2]:
        try:
            found = mai_cards.search_images(qy, limit=8)
        except Exception:
            continue
        seen += len(found)
        if not found:
            continue
        fit = mai_cards.ai_fit(subject, found, rules=IMG_RULES.format(subject=subject))
        if fit is None:
            fit = mai_cards._kw_fit(qy, found)
        for i in fit[:2]:
            try:
                return _save(found[i]), None
            except Exception:
                continue
    return None, (f"đã xem {seen} ảnh, chưa ảnh nào đúng" if seen else "không có ảnh có giấy phép")


# ------------------------------------------------------------------ ghi vào pois
def _ward(lat, lng, address, area):
    if "ha noi" not in fold(area) and "ha noi" not in fold(address):
        return None
    try:
        import hn_wards
        u = hn_wards.from_address(address or "") or (hn_wards.from_point(lat, lng) if lat is not None else None)
        if not u:
            return None
        import hn_places
        s = hn_places.ward_slug(u)
        return s if q("SELECT 1 FROM wards WHERE slug=?", (s,), one=True) else None
    except Exception:
        return None


def _rows():
    out = {}
    for r in q("SELECT * FROM pois WHERE status!='archived' AND (tags LIKE ? OR extra LIKE ?)", (f"%{TAG}%", '%"mall"%')):
        e = _jl(r["extra"], {})
        if isinstance(e, dict) and isinstance(e.get("mall"), dict) and e["mall"].get("key"):
            out[e["mall"]["key"]] = dict(r)
    return out


def _find_existing(mall, info):
    """POI sẵn có cùng tên (gần toạ độ nếu biết) — để không thêm trùng TTTM người quản trị đã nhập."""
    for r in q("SELECT * FROM pois WHERE status!='archived' AND category=?", (CATEGORY,)):
        if fold(r["name"]) != fold(mall["name"]) and name_score(mall["name"], r["name"]) < 0.99:
            continue
        if info and info.get("lat") is not None and r["lat"] is not None and _dist(r["lat"], r["lng"], info["lat"], info["lng"]) > 1500:
            continue
        return dict(r)
    return None


def upsert(mall, info, log=print):
    """Tạo / cập nhật POI của một TTTM từ thông tin vị trí (info có thể None nếu chưa định vị được). Trả id."""
    t = now()
    rows = _rows()
    r = rows.get(mall["key"]) or _find_existing(mall, info)
    info = info or {}
    m = {"key": mall["key"], "region": mall.get("region") or "", "area": mall.get("area") or "", "url": mall["url"],
         "operator": mall.get("operator") or info.get("operator") or "", "listing": LISTING}
    if info.get("osm"):
        m["osm"] = info["osm"]
    if info.get("wikidata"):
        m["wikidata"] = info["wikidata"]
    if info.get("floors"):
        m["floors"] = info["floors"]
    web = mall["url"] if _url_ok(mall["url"]) else info.get("website") or ""
    if r:
        e = _jl(r["extra"], {}) or {}
        old = e.get("mall") if isinstance(e.get("mall"), dict) else {}
        e["mall"] = dict(old, **m)
        sets = {k: v for k, v in (("name_en", info.get("name_en")), ("address", info.get("address")), ("phone", info.get("phone")),
                                  ("website", web), ("hours", info.get("hours"))) if v and not (r.get(k) or "").strip()}
        if r["lat"] is None and info.get("lat") is not None:
            sets.update(lat=info["lat"], lng=info["lng"])
        if not r.get("ward_slug"):
            w = _ward(info.get("lat"), info.get("lng"), info.get("address") or "", m["area"])
            if w:
                sets["ward_slug"] = w
        tags = r.get("tags") or ""
        if TAG not in tags:
            sets["tags"] = (tags + ", " if tags else "") + TAG
        sets["extra"] = json.dumps(e, ensure_ascii=False)
        ex(f"UPDATE pois SET {','.join(f'{k}=?' for k in sets)}, updated_at=? WHERE id=?", (*sets.values(), t, r["id"]))
        return r["id"]
    if info.get("lat") is None:
        return None  # chưa biết vị trí thì chưa đưa lên bản đồ
    fields = {"name": mall["name"], "name_en": info.get("name_en") or "", "category": CATEGORY,
              "ward_slug": _ward(info["lat"], info["lng"], info.get("address") or "", m["area"]),
              "address": info.get("address") or m["area"], "phone": info.get("phone") or "", "website": web,
              "hours": info.get("hours") or "", "description": "", "lat": info["lat"], "lng": info["lng"], "tags": TAG,
              "featured": 0, "images": "[]", "extra": json.dumps({"mall": m, "auto": True}, ensure_ascii=False)}
    cols = list(fields)
    pid = ex(f"INSERT INTO pois({','.join(cols)},status,created_at,updated_at,published_at,published_by) "
             f"VALUES({','.join('?' * len(cols))},'published',?,?,?,?)", (*fields.values(), t, t, t, "x24_malls"))
    if pid is None:
        pid = q("SELECT id FROM pois WHERE published_by='x24_malls' ORDER BY id DESC LIMIT 1", one=True)["id"]
    ex("UPDATE pois SET code=? WHERE id=?", (f"X24-{pid:05d}", pid))
    return pid


def _set_mall(pid, fn):
    r = q("SELECT extra FROM pois WHERE id=?", (pid,), one=True)
    e = _jl(r["extra"], {}) or {}
    m = e.get("mall") if isinstance(e.get("mall"), dict) else {}
    fn(m)
    e["mall"] = m
    ex("UPDATE pois SET extra=? WHERE id=?", (json.dumps(e, ensure_ascii=False), pid))
    return m


def lists_md(m):
    """Danh sách nhãn hàng / nhà hàng / dịch vụ dạng mục '## ' để trang chi tiết địa điểm hiện được."""
    out = []
    for key, title in (("brands", "Nhãn hàng"), ("restaurants", "Nhà hàng & ăn uống"), ("services", "Dịch vụ & vui chơi")):
        items = (m.get("tenants") or {}).get(key) or []
        if not items:
            continue
        lines = []
        for it in items[:40]:
            extra = ", ".join(x for x in [it.get("kind") or "", ("tầng " + it["level"]) if it.get("level") else ""] if x)
            lines.append(f"- {it['name']}" + (f" ({extra})" if extra else ""))
        more = len(items) - 40
        out.append(f"## {title}\n" + "\n".join(lines) + (f"\n- … và {more} nơi khác" if more > 0 else ""))
    if out:
        out.append("_Danh sách tổng hợp từ OpenStreetMap" + (" và trang chính thức" if m.get("official_tenants") else "") +
                   f", cập nhật {time.strftime('%m/%Y')}; có thể chưa đầy đủ._")
    return "\n\n".join(out)


def render(r, m):
    """Mô tả = bài AI (nếu có) hoặc mô tả trang chính thức + danh sách gian hàng. Không đụng mô tả do người nhập."""
    head = m.get("article") or ""
    if not head:
        head = (m.get("official_desc") or "").strip()
        if head:
            head = head + f"\n\n_Nguồn mô tả: trang chính thức {urllib.parse.urlparse(m.get('url') or '').hostname or ''}_"
    return "\n\n".join(x for x in [head, lists_md(m)] if x).strip()


def _desc_auto(r):
    """Mô tả hiện tại là do công cụ này viết (hoặc trống / quá ngắn) → được phép thay."""
    d = (r.get("description") or "").strip()
    e = _jl(r.get("extra"), {}) or {}
    m = e.get("mall") or {}
    return not d or len(d) < 200 or m.get("desc_hash") == hashlib.sha1(d.encode()).hexdigest()[:16]


def write_desc(pid):
    r = dict(q("SELECT * FROM pois WHERE id=?", (pid,), one=True))
    if not _desc_auto(r):
        return False
    m = (_jl(r["extra"], {}) or {}).get("mall") or {}
    d = render(r, m)
    if not d or d == (r["description"] or "").strip():
        return False
    ex("UPDATE pois SET description=?, updated_at=? WHERE id=?", (d, now(), pid))
    _set_mall(pid, lambda mm: mm.update(desc_hash=hashlib.sha1(d.encode()).hexdigest()[:16]))
    return True


def write_article(r, m, docs):
    import ai_usage
    import sb_mai
    t = m.get("tenants") or {}
    facts = [f"Tên: {r['name']}", f"Khu vực: {m.get('area') or ''}", f"Địa chỉ: {r.get('address') or ''}",
             f"Giờ mở cửa: {r.get('hours') or ''}", f"Đơn vị vận hành: {m.get('operator') or ''}",
             f"Số tầng (OSM): {m.get('floors') or ''}",
             "Một số nhãn hàng: " + ", ".join(x["name"] for x in (t.get("brands") or [])[:15]),
             "Một số nhà hàng: " + ", ".join(x["name"] for x in (t.get("restaurants") or [])[:10]),
             "Một số dịch vụ: " + ", ".join(x["name"] for x in (t.get("services") or [])[:10])]
    src = "\n\n".join(f"[{d['lang']}] {d['title']}: {d['text']}" for d in docs)[:6000]
    body = {"_feature": "malls", "model": ai_usage.model_for("malls", os.environ.get("MALLS_MODEL", "claude-haiku-5-5")),
            "max_tokens": 1500, "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": ARTICLE_PROMPT + "DỮ KIỆN:\n" + "\n".join(facts) + "\n\nTƯ LIỆU:\n" + (src or "(không có)")}]}
    j = sb_mai._claude(body, timeout=60)
    text = "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")
    d = sb_mai._json_from(text) or {}
    s, b = str(d.get("summary") or "").strip(), str(d.get("body") or "").strip()
    return (s, b) if s and len(b) > 250 else None


# ------------------------------------------------------------------ các bước
def step_locate(mall, osm_elements, log=print):
    info = None
    el = match_osm(mall, osm_elements) if osm_elements else None
    if el:
        info = osm_info(el)
    else:
        try:
            info = nominatim(mall)
        except Exception as e:  # noqa
            log(f"  (malls: Nominatim '{mall['name']}' lỗi: {type(e).__name__}: {e})")
    pid = upsert(mall, info, log)
    return pid, bool(info)


def step_tenants(r):
    m = (_jl(r["extra"], {}) or {}).get("mall") or {}
    els = _overpass(tenant_query(m.get("osm"), r["lat"], r["lng"]), timeout=70)
    ten = tenants_from(els)
    _set_mall(r["id"], lambda mm: mm.update(tenants=ten, tenants_at=now(),
                                            counts={k: len(v) for k, v in ten.items()}))
    write_desc(r["id"])
    return sum(len(v) for v in ten.values())


def step_official(r):
    m = (_jl(r["extra"], {}) or {}).get("mall") or {}
    if not _url_ok(m.get("url")):
        return False
    o = official({"url": m["url"]})
    sets = {k: o[k] for k in ("phone", "address", "hours") if o[k] and not (r.get(k) or "").strip()}
    if sets:
        ex(f"UPDATE pois SET {','.join(f'{k}=?' for k in sets)}, updated_at=? WHERE id=?", (*sets.values(), now(), r["id"]))

    def upd(mm):
        mm["official_at"] = now()
        if o["description"]:
            mm["official_desc"] = o["description"][:600]
        if o["tenants"]:
            ten = mm.get("tenants") or {"brands": [], "restaurants": [], "services": []}
            have = {fold(x["name"]) for v in ten.values() for x in v}
            add = [{"name": n, "kind": ""} for n in o["tenants"] if fold(n) not in have]
            ten["brands"] = sorted((ten.get("brands") or []) + add, key=lambda x: fold(x["name"]))[:MAX_LIST * 2]
            mm["tenants"] = ten
            mm["official_tenants"] = len(o["tenants"])
            mm["counts"] = {k: len(v) for k, v in ten.items()}
    _set_mall(r["id"], upd)
    write_desc(r["id"])
    return bool(sets or o["description"] or o["tenants"])


def step_content(r, ai_ok):
    m = (_jl(r["extra"], {}) or {}).get("mall") or {}
    qid = m.get("wikidata") or ""
    if not qid:
        try:
            qid = wd_search(r["name"])
        except Exception:
            qid = ""
    wd = {}
    if qid:
        try:
            wd = wikidata(qid)
        except Exception as e:  # noqa
            print(f"  (malls: Wikidata {qid} lỗi: {type(e).__name__})")
    sources = [{"title": "Danh sách 103 TTTM – seohot.vn", "url": LISTING}]
    if m.get("osm"):
        sources.append({"title": "OpenStreetMap", "url": f"https://www.openstreetmap.org/{m['osm']}"})
    if _url_ok(m.get("url")):
        sources.append({"title": "Trang chính thức", "url": m["url"]})
    if qid:
        sources.append({"title": "Wikidata", "url": f"https://www.wikidata.org/wiki/{qid}"})
    docs = []
    for lang, title in (("vi", wd.get("viwiki")), ("en", wd.get("enwiki"))):
        try:
            s = wiki_summary(lang, title)
        except Exception:
            s = None
        if s:
            docs.append(dict(s, lang=lang))
            sources.append({"title": f"Wikipedia ({lang}) – {s['title']}", "url": s["url"]})
    if m.get("official_desc"):
        docs.append({"lang": "vi", "title": "Trang chính thức", "text": m["official_desc"]})
    if wd.get("label_en") and not (r.get("name_en") or "").strip():
        ex("UPDATE pois SET name_en=? WHERE id=?", (wd["label_en"][:200], r["id"]))
    h = hashlib.sha1(json.dumps([d["text"] for d in docs] + [m.get("counts")], ensure_ascii=False).encode()).hexdigest()[:16]
    art = None
    if ai_ok and _desc_auto(r) and (docs or sum((m.get("counts") or {}).values()) >= 5) and m.get("src_hash") != h:
        try:
            art = write_article(r, m, docs)
        except Exception as e:  # noqa
            print(f"  (malls: AI viết bài '{r['name']}' lỗi: {type(e).__name__}: {e})")

    def upd(mm):
        mm.update(content_at=now(), sources=sources)
        if qid:
            mm["wikidata"] = qid
        if wd.get("image"):
            mm["wd_image"] = wd["image"]
        if art:
            mm.update(article=art[0] + "\n\n" + art[1], summary=art[0], src_hash=h)
    _set_mall(r["id"], upd)
    write_desc(r["id"])
    return "article" if art else "info"


# ------------------------------------------------------------------ chu kỳ
def _todo(stage, after):
    rows = sorted(_rows().values(), key=lambda r: r["id"])
    out = []
    for r in rows:
        if r["id"] <= after:
            continue
        m = (_jl(r["extra"], {}) or {}).get("mall") or {}
        if stage == "tenants" and r["lat"] is not None:
            out.append(r)
        elif stage == "official" and _url_ok(m.get("url")):
            out.append(r)
        elif stage == "content":
            out.append(r)
        elif stage == "images" and not _jl(r["images"], []) and (m.get("img_fail") or 0) < 3:
            out.append(r)
    return out


STAGES = ["locate", "tenants", "official", "content", "images", "done"]


def tick(budget=150, force=False, log=print):
    """Chạy một lượt; bắt đầu chu kỳ mới khi đã quá 7 ngày (hoặc force)."""
    if not enabled():
        return {"off": True}
    t0 = time.time()
    st = get_setting(STATE_KEY, {}) or {}
    last = get_setting(LAST_KEY, {}) or {}
    if not st.get("stage"):
        if not force and now() - int(last.get("started") or 0) < EVERY:
            return {"idle": True, "next_in_h": int((EVERY - (now() - int(last.get("started") or 0))) / 3600)}
        st = {"stage": "locate", "started": now(), "cursor": 0, "stats": {}}
    stats = st.setdefault("stats", {})

    def left():
        return budget - (time.time() - t0)

    def inc(k, n=1):
        stats[k] = (stats.get(k) or 0) + n
    try:
        if st["stage"] == "locate":
            malls = mall_list(refresh=st["cursor"] == 0, log=log)
            stats["listed"] = len(malls)
            osm = []
            if left() > 40:
                try:
                    osm = fetch_osm_malls()
                    stats["osm_malls"] = len(osm)
                except Exception as e:  # noqa
                    stats["osm_error"] = f"{type(e).__name__}: {e}"[:200]
                    log(f"  (malls: tải TTTM trên OSM lỗi: {stats['osm_error']})")
            i = int(st["cursor"])
            while i < len(malls) and left() > 10:
                try:
                    pid, found = step_locate(malls[i], osm, log)
                    inc("located" if found else "not_found")
                    if not pid:
                        st.setdefault("missing", []).append(malls[i]["name"])
                except Exception as e:  # noqa
                    inc("locate_errors")
                    log(f"  (malls: định vị '{malls[i]['name']}' lỗi: {type(e).__name__}: {e})")
                i += 1
            st["cursor"] = i
            if i >= len(malls):
                st.update(stage="tenants", cursor=0)
        for stage in ("tenants", "official", "content", "images"):
            if st["stage"] != stage:
                continue
            need = {"tenants": 20, "official": 20, "content": 25, "images": 30}[stage]
            todo = _todo(stage, st["cursor"])
            for r in todo:
                if left() < need:
                    break
                try:
                    if stage == "tenants":
                        inc("tenants", step_tenants(r))
                        inc("tenant_malls")
                        time.sleep(1)  # nhẹ tay với Overpass công cộng
                    elif stage == "official":
                        inc("official_ok" if step_official(r) else "official_empty")
                    elif stage == "content":
                        inc(step_content(r, (stats.get("article") or 0) < MAX_ARTICLES and left() > 40))
                    else:
                        m = (_jl(r["extra"], {}) or {}).get("mall") or {}
                        img, why = image_one(r, m)
                        if img:
                            ex("UPDATE pois SET images=?, updated_at=? WHERE id=?", (json.dumps([img], ensure_ascii=False), now(), r["id"]))
                            inc("images")
                        else:
                            _set_mall(r["id"], lambda mm: mm.update(img_fail=(mm.get("img_fail") or 0) + 1, img_why=why))
                            inc("image_misses")
                except Exception as e:  # noqa
                    inc(f"{stage}_errors")
                    log(f"  (malls: {stage} '{r['name']}' lỗi: {type(e).__name__}: {e})")
                st["cursor"] = r["id"]
            else:
                st.update(stage=STAGES[STAGES.index(stage) + 1], cursor=0)
        if st["stage"] == "done":
            set_setting(LAST_KEY, {"started": st["started"], "finished": now(), "stats": stats, "missing": st.get("missing") or []})
            log(f"  (malls: xong chu kỳ — {stats})")
            st = {}
    finally:
        set_setting(STATE_KEY, st)
    return {"stage": st.get("stage") or "done", "stats": stats, "seconds": round(time.time() - t0, 1)}


def status():
    st = get_setting(STATE_KEY, {}) or {}
    last = get_setting(LAST_KEY, {}) or {}
    rows = list(_rows().values())
    n_img = sum(1 for r in rows if _jl(r["images"], []))
    n_ten = sum(1 for r in rows if ((_jl(r["extra"], {}) or {}).get("mall") or {}).get("counts"))
    return {"enabled": enabled(), "running": st, "last": last, "every_days": EVERY // 86400, "listed": len(mall_list()),
            "on_map": len(rows), "with_images": n_img, "with_tenants": n_ten}


def public_item(r):
    m = (_jl(r["extra"], {}) or {}).get("mall") or {}
    imgs = _jl(r["images"], [])
    return {"id": r["id"], "code": r["code"], "name": r["name"], "name_en": r["name_en"], "region": m.get("region"),
            "area": m.get("area"), "address": r["address"], "lat": r["lat"], "lng": r["lng"], "phone": r["phone"],
            "website": r["website"], "hours": r["hours"], "summary": m.get("summary") or "", "image": imgs[0] if imgs else None,
            "tenants": m.get("tenants") or {}, "counts": m.get("counts") or {}, "sources": m.get("sources") or []}


@mb.route("/api/public/malls")
def public_malls():
    region = request.args.get("region") or ""
    items = [public_item(r) for r in _rows().values() if r["status"] == "published"]
    if region:
        items = [x for x in items if x["region"] == region]
    items.sort(key=lambda x: fold(x["name"]))
    return jsonify(items=items, total=len(items))


@mb.route("/api/public/malls/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    budget = min(max(int(request.args.get("budget") or 150), 20), 240)
    return jsonify(ok=True, **tick(budget=budget, force=request.args.get("force") == "1"))


@mb.route("/api/admin/malls")
@require()
def admin_status():
    return jsonify(status())
