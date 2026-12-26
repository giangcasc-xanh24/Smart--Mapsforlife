"""Mai làm thay người dùng trên web/app: tìm chỗ gần đây, chỉ đường tới một địa chỉ / địa điểm, mở đúng chức năng của Xanh24.

Chạy TRƯỚC khi gọi AI (không tốn tiền AI). Trả kết quả dạng thẻ để người dùng chỉ việc chọn rồi bấm "Chỉ đường" / "Xem bản đồ".
Nguồn: địa điểm trên bản đồ Xanh24 (bảng pois) trước, rồi OpenStreetMap (Overpass cho "gần đây", Nominatim cho địa chỉ).
Có thể tắt nguồn ngoài bằng env MAI_OSM=0.
"""
import json
import math
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from db import q

UA = "Xanh24-Mai/1.0 (+https://www.xanh24.com)"
HN = (20.9, 105.65, 21.2, 106.05)  # khung Hà Nội (nam, tây, bắc, đông) để tìm địa chỉ
_cache, _lock, _last = {}, threading.Lock(), [0.0]

# loại chỗ hay hỏi: từ khoá (không dấu) → (tên hiển thị, thẻ OSM, từ khoá tìm trong địa điểm Xanh24)
NEAR_KINDS = [
    (("benh vien", "cap cuu"), "bệnh viện", ['amenity"="hospital'], ("benh vien",)),
    (("phong kham", "phong mach", "bac si"), "phòng khám", ['amenity"="clinic', 'amenity"="doctors'], ("phong kham",)),
    (("nha thuoc", "hieu thuoc", "quay thuoc", "mua thuoc"), "nhà thuốc", ['amenity"="pharmacy'], ("nha thuoc", "hieu thuoc")),
    (("atm", "rut tien"), "cây ATM", ['amenity"="atm'], ("atm",)),
    (("ngan hang",), "ngân hàng", ['amenity"="bank'], ("ngan hang",)),
    (("cay xang", "tram xang", "do xang", "bom xang"), "cây xăng", ['amenity"="fuel'], ("xang",)),
    (("tram sac", "sac xe", "sac dien"), "trạm sạc xe điện", ['amenity"="charging_station'], ("tram sac",)),
    (("ca phe", "cafe", "cafe", "coffee", "quan nuoc"), "quán cà phê", ['amenity"="cafe'], ("ca phe", "cafe", "coffee")),
    (("nha hang", "quan an", "an trua", "an toi", "an sang", "an gi", "do an", "an uong", "an vat", "an dem", "quan pho", "an pho",
      "pho bo", "pho ga", "quan bun", "bun cha", "bun bo", "bun rieu", "banh mi", "banh cuon", "quan com", "com tam", "quan lau",
      "quan nuong", "quan chay"), "quán ăn",
     ['amenity"="restaurant', 'amenity"="fast_food'], ("nha hang", "quan an", "am thuc")),
    (("khach san", "nha nghi", "homestay", "cho ngu", "luu tru"), "khách sạn", ['tourism"="hotel', 'tourism"="guest_house'], ("khach san", "homestay")),
    (("sieu thi", "cua hang tien loi", "tien loi", "circle k", "winmart"), "siêu thị / cửa hàng tiện lợi",
     ['shop"="supermarket', 'shop"="convenience'], ("sieu thi",)),
    (("di cho", "cho dan sinh", "cho dem", "cho nao"), "chợ", ['amenity"="marketplace'], (" cho ",)),
    (("cong an", "dong canh sat"), "công an", ['amenity"="police'], ("cong an",)),
    (("nha ve sinh", "toilet", "wc", "ve sinh cong cong"), "nhà vệ sinh công cộng", ['amenity"="toilets'], ("ve sinh",)),
    (("gui xe", "do xe", "bai xe", "bai do"), "chỗ gửi xe", ['amenity"="parking'], ("gui xe", "bai do")),
    (("cong vien", "vuon hoa"), "công viên", ['leisure"="park'], ("cong vien",)),
    (("truong hoc",), "trường học", ['amenity"="school'], ("truong",)),
    (("buu dien",), "bưu điện", ['amenity"="post_office'], ("buu dien",)),
    (("ngoi chua", "chua nao", "den chua", "dinh den", "di le"), "đình, đền, chùa", ['amenity"="place_of_worship'], ("chua", "den", "dinh")),
]
NEAR_RE = re.compile(r"\b(gan (day|nhat|toi|minh|em|cho|khu|ben)|quanh (day|toi|minh|khu)|xung quanh|lan can|o gan|gan nhat)\b")
DIR_RE = re.compile(r"(chi (giup |dum |ho )?(toi |minh |em |anh |chi )?duong|\btim (giup |dum |ho )?(cho )?(toi |minh |em |anh |chi |bac |ong |ba )?duong (cho|di|toi|den|ve|ra|sang)\b|duong (di )?(toi|den|ra|vao|sang)|"
                    r"(?<!cong )(?<!nguoi )(?<!nhan )\bdan (toi |minh |em |anh |chi )?(toi|den|di) |lam (sao|the nao) (de )?(di|toi|den)|cach (di|toi|den)|"
                    r"\bdi (toi|den|ra) .*(the nao|nhu nao|ra sao|duong nao)|\bdirections?\b|how (do i |to )?get to)")
TARGET_RE = re.compile(r"(?:tới|đến|về|ra|vào|sang|qua|to)\s+(.+)$")
# chức năng của nền tảng: người dùng muốn mở / làm gì → nút mở thẳng trang đó
FEATURES = [
    (("tui xu", "xu go", "vi xu", "so xu", "doi voucher", "voucher"), "Túi Xu “Xanh24 Go!”", "/dashboard/user#xu",
     "Túi Xu của bạn ở đây: xem số Xu Go!, đổi Voucher Xanh24 và lịch sử."),
    (("dang quang cao", "chay quang cao", "quang cao len man hinh", "tao chien dich"), "Đăng quảng cáo Xanh24 Go!", "/partner",
     "Bạn đăng quảng cáo lên màn hình Xanh24 Go! ở trang đối tác, Mai mở sẵn cho bạn nhé."),
    (("su kien da luu", "lich cua toi", "su kien cua toi"), "Sự kiện đã lưu", "/events/?tab=saved", "Đây là các sự kiện bạn đã lưu."),
    (("dia diem da luu", "noi da luu", "cho da luu"), "Địa điểm đã lưu", "/dashboard/user#saved", "Đây là các địa điểm bạn đã lưu."),
    (("doi mat khau", "sua ho so", "thong tin ca nhan", "doi so dien thoai", "doi email", "ho so cua toi"), "Trang cá nhân",
     "/dashboard/user#profile", "Bạn sửa thông tin, đổi mật khẩu ở trang Cá nhân."),
    (("quet qr", "quet ma", "check in", "checkin"), "Quét QR màn hình", "/scan/", "Bạn bấm nút dưới để mở máy quét QR nhé."),
    (("lich chieu", "rap phim"), "Lịch chiếu phim Hà Nội", "/events/phim", "Lịch chiếu các rạp ở Hà Nội đây bạn."),
    (("ban do",), "Bản đồ Xanh24", "/?mode=web", "Mai mở bản đồ Xanh24 cho bạn."),
    (("ghim doi tac", "dua cua hang len ban do", "dang ky doi tac"), "Ghim đối tác", "/cms/login?partner=1",
     "Bạn đăng ký ghim cửa hàng lên bản đồ Xanh24 ở đây."),
]
# từ khoá tìm trên Google Maps cho từng loại chỗ, và theo bữa (ăn sáng → "quán ăn sáng")
SEARCH_WORD = {"quán ăn": "quán ăn", "quán cà phê": "quán cà phê", "siêu thị / cửa hàng tiện lợi": "cửa hàng tiện lợi",
               "đình, đền, chùa": "chùa", "nhà vệ sinh công cộng": "nhà vệ sinh công cộng"}
MEAL_WORD = ((" quan pho ", "quán phở"), (" an pho ", "quán phở"), (" pho bo ", "quán phở"), (" pho ga ", "quán phở gà"),
             (" bun cha ", "bún chả"), (" bun bo ", "bún bò"), (" bun rieu ", "bún riêu"), (" quan bun ", "quán bún"),
             (" banh cuon ", "bánh cuốn"), (" banh mi ", "bánh mì"), (" com tam ", "cơm tấm"), (" quan com ", "quán cơm"),
             (" lau ", "quán lẩu"), (" nuong ", "quán nướng"), (" chay ", "quán chay"),
             (" an sang ", "quán ăn sáng"), (" an trua ", "quán cơm trưa"), (" an toi ", "nhà hàng ăn tối"), (" an vat ", "quán ăn vặt"),
             (" an dem ", "quán ăn đêm"))
# món cụ thể: (chữ có dấu, chữ không dấu, tên hiển thị). Khớp theo dấu để "phố" không thành "phở", "lâu" không thành "lẩu".
DISHES = [(re.compile(rf"\b({a}|{b})\b"), re.compile(rf"\b({a})\b"), f" {b} ", what) for a, b, what in (
    ("phở", "pho", "quán phở"), ("bún chả", "bun cha", "quán bún chả"), ("bún bò", "bun bo", "quán bún bò"),
    ("bún riêu", "bun rieu", "quán bún riêu"), ("bún", "bun", "quán bún"), ("bánh cuốn", "banh cuon", "quán bánh cuốn"),
    ("bánh mì|bánh mỳ", "banh mi", "quán bánh mì"), ("cơm tấm", "com tam", "quán cơm tấm"), ("cơm", "com", "quán cơm"),
    ("lẩu", "lau", "quán lẩu"), ("nướng", "nuong", "quán nướng"), ("chay", "chay", "quán chay"))]
NOT_MEAL_RE = re.compile(r"^\s*quán (cà phê|kem)\b")  # nhãn đầu của quán trên bản đồ: không phải chỗ ăn bữa


def _low(s):
    return unicodedata.normalize("NFC", str(s or "")).lower()


def _dish(question, nq):
    """Món khách hỏi đích danh (phở, bún chả, lẩu…), None nếu chỉ hỏi quán ăn nói chung."""
    q0 = _low(question)
    marked = any(ord(ch) > 127 for ch in q0)  # câu gõ có dấu thì chỉ nhận chữ đúng dấu
    if "cơm trưa" in q0 or " com trua " in nq:  # "cơm trưa" là bữa, không phải món
        return None
    for d in DISHES:
        if d[1].search(q0) or (not marked and any(d[2].strip() in k and k in nq for k, _ in MEAL_WORD)):
            return d
    return None


OPEN_RE = re.compile(r"^(mo|vao|xem|cho (toi|minh|em) (xem|vao)|dua (toi|minh|em) (toi|den|vao))\b|"
                     r"(o dau|cho nao|lam sao de|lam the nao de|cach nao de|muon (mo|vao|doi|dang|quet))")


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def osm_on():
    return os.environ.get("MAI_OSM", "1") != "0"


def _get(url, params, timeout=8.0, data=None):
    key = url + json.dumps(params, sort_keys=True) + (data or "")
    with _lock:
        c = _cache.get(key)
        if c and time.time() - c[0] < 3600:
            return c[1]
        if "nominatim" in url:  # chính sách Nominatim: tối đa 1 yêu cầu/giây
            wait = 1.05 - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
    u = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(u, data=data.encode() if data else None, headers={"User-Agent": UA, "Accept-Language": "vi,en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read().decode("utf-8"))
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (time.time(), out)
    return out


def dist_m(a, b):
    if not a or not b:
        return None
    la1, ln1, la2, ln2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((ln2 - ln1) / 2) ** 2
    return int(6371000 * 2 * math.asin(math.sqrt(h)))


def _card(name, address, lat, lng, geo=None, poi=None, kind=""):
    d = dist_m(geo, (lat, lng)) if geo else None
    mode = "foot" if d is not None and d <= 1500 else "driving"
    where = f"poi={poi}" if poi else f"pt={lat:.6f},{lng:.6f}&name={urllib.parse.quote(name)}"
    return {"name": name, "address": address or "", "kind": kind, "lat": round(lat, 6), "lng": round(lng, 6), "dist": d,
            "map": f"/?mode=web&{where}", "route": f"/?mode=web&{where}&dir={mode}&locate=1"}


def _pois(words, geo=None, radius=None, name_only=False, keep=None):
    try:
        sql = ("SELECT p.id, p.name, p.address, p.lat, p.lng, p.tags, p.description, COALESCE(c.name,'') AS cat "
               "FROM pois p LEFT JOIN categories c ON c.id=p.category WHERE p.status='published' AND p.lat IS NOT NULL")
        args = ()
        if geo and radius:  # bản đồ có hàng nghìn quán: chỉ đọc ô quanh vị trí
            dl = radius / 111000 + 0.002
            dg = dl / max(math.cos(math.radians(geo[0])), 0.2)
            sql += " AND p.lat BETWEEN ? AND ? AND p.lng BETWEEN ? AND ?"
            args = (geo[0] - dl, geo[0] + dl, geo[1] - dg, geo[1] + dg)
        rows = q(sql, args)
    except Exception as e:
        print(f"  (mai actions: pois {type(e).__name__})")
        return []
    out = []
    for r in rows:
        hay = _norm(r["name"]) if name_only else _norm(" ".join(str(r[k] or "") for k in ("name", "cat", "tags", "address")))
        if not any(w in hay for w in words) or (keep and not keep(r["name"], r["tags"])):
            continue
        d = dist_m(geo, (r["lat"], r["lng"])) if geo else None
        if radius and (d is None or d > radius):
            continue
        out.append((d if d is not None else 0, r))
    out.sort(key=lambda x: x[0])
    return [_card(r["name"], r["address"], r["lat"], r["lng"], geo, poi=r["id"], kind=r["cat"]) for _, r in out]


OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter")


def _overpass_urls():
    env = os.environ.get("MAI_OVERPASS_URL", "")
    return [u.strip() for u in env.split(",") if u.strip()] or list(OVERPASS)


def _cuisine(t):
    from poi_enrich import CUISINE_VI
    return ", ".join(CUISINE_VI.get(x.strip().lower(), "") for x in re.split(r"[;,]", t.get("cuisine") or ""))


def _overpass(tags, geo, radius=2500, limit=8, keep=None):
    """Hỏi song song vài máy chủ Overpass (máy chính hay quá tải, từ Vercel hay bị hết giờ) và lấy kết quả về trước."""
    body = "[out:json][timeout:8];(" + "".join(f'nwr["{t}"](around:{radius},{geo[0]},{geo[1]});' for t in tags) + f");out center {150 if keep else 40};"
    data = "data=" + urllib.parse.quote(body)
    urls = _overpass_urls()
    import concurrent.futures as cf
    ex = cf.ThreadPoolExecutor(max_workers=len(urls))
    futs = [ex.submit(_get, u, None, float(os.environ.get("MAI_OVERPASS_TIMEOUT", "7")), data) for u in urls]
    j, err = None, None
    try:
        for f in cf.as_completed(futs, timeout=float(os.environ.get("MAI_OVERPASS_TIMEOUT", "7")) + 1):
            try:
                j = f.result()
                break
            except Exception as e:
                err = e
    except cf.TimeoutError as e:
        err = e
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    if j is None:
        raise err or TimeoutError("overpass")
    out = []
    for e in j.get("elements") or []:
        t = e.get("tags") or {}
        name = t.get("name:vi") or t.get("name")
        lat, lng = e.get("lat") or (e.get("center") or {}).get("lat"), e.get("lon") or (e.get("center") or {}).get("lon")
        if not name or lat is None or (keep and not keep(name, _cuisine(t))):
            continue
        addr = ", ".join(x for x in (" ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x),) if x)
        out.append(_card(name, addr, lat, lng, geo))
    out.sort(key=lambda c: c["dist"] if c["dist"] is not None else 1e9)
    return out[:limit]


# ------------------------------------------------------------------ Google Places (Giang 17/12/2026: dùng cả OSM + Google)
# Chỉ gọi khi bản đồ Xanh24 + OSM chưa đủ quán. Kết quả hiện ngay trong ô chat với nhãn Google Maps, KHÔNG lưu vào bảng pois
# và KHÔNG vẽ lên bản đồ Xanh24 (điều khoản Google Maps Platform): nút Xem / Chỉ đường mở Google Maps.
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_FIELDS = "places.id,places.displayName,places.formattedAddress,places.location,places.googleMapsUri,places.primaryTypeDisplayName"


def places_key():
    return os.environ.get("GOOGLE_PLACES_KEY") or os.environ.get("GOOGLE_MAPS_API_KEY") or ""


def _places_quota_ok():
    """Giới hạn lượt gọi mỗi tháng (mặc định 4.500 < 5.000 lượt miễn phí của Text Search Pro). Đếm trong settings."""
    from db import get_setting, set_setting
    month = time.strftime("%Y-%m")
    cap = int(os.environ.get("MAI_PLACES_MONTHLY", "4500"))
    with _lock:
        u = get_setting("mai_places_usage", {}) or {}
        if u.get("month") != month:
            u = {"month": month, "n": 0}
        if u["n"] >= cap:
            return False
        u["n"] += 1
        set_setting("mai_places_usage", u)
    return True


def google_places(query, geo, radius=2500, limit=5):
    """Tìm quán quanh vị trí bằng Google Places (New) Text Search. Không có khoá / hết lượt / lỗi → []."""
    key = places_key()
    if not key or not geo or not _places_quota_ok():
        return []
    rating = os.environ.get("MAI_PLACES_RATING") == "1"  # điểm đánh giá là trường Enterprise (giá cao hơn, 1.000 lượt miễn phí)
    body = {"textQuery": query, "languageCode": "vi", "regionCode": "VN", "pageSize": limit, "rankPreference": "DISTANCE",
            "locationBias": {"circle": {"center": {"latitude": geo[0], "longitude": geo[1]}, "radius": float(radius)}}}
    req = urllib.request.Request(PLACES_URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": PLACES_FIELDS + (",places.rating,places.userRatingCount" if rating else "")})
    try:
        with urllib.request.urlopen(req, timeout=float(os.environ.get("MAI_PLACES_TIMEOUT", "6"))) as r:
            j = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # in lý do Google trả về (API chưa bật, khoá giới hạn sai, chưa bật thanh toán…)
        try:
            why = json.loads(e.read().decode("utf-8")).get("error") or {}
            why = f"{why.get('status') or ''}: {(why.get('message') or '')[:300]}"
        except Exception:
            why = ""
        print(f"  (mai actions google places: HTTP {e.code} {why})")
        return []
    except Exception as e:
        print(f"  (mai actions google places: {type(e).__name__}: {e})")
        return []
    out = []
    for p in j.get("places") or []:
        loc = p.get("location") or {}
        name = (p.get("displayName") or {}).get("text") or ""
        if not name or loc.get("latitude") is None:
            continue
        d = dist_m(geo, (loc["latitude"], loc["longitude"]))
        if d is not None and d > radius * 1.6:
            continue
        kind = (p.get("primaryTypeDisplayName") or {}).get("text") or ""
        if rating and p.get("rating"):
            kind = f"★ {p['rating']:.1f} ({p.get('userRatingCount') or 0})" + (f" · {kind}" if kind else "")
        qq = urllib.parse.quote(name)
        pid = urllib.parse.quote(p.get("id") or "")
        out.append({"name": name, "address": p.get("formattedAddress") or "", "kind": (kind + " · " if kind else "") + "Google Maps",
                    "dist": d, "ext": 1, "src": "google", "x24": x24_find(name, p.get("formattedAddress") or ""),
                    "map": p.get("googleMapsUri") or f"https://www.google.com/maps/search/?api=1&query={qq}&query_place_id={pid}",
                    "route": f"https://www.google.com/maps/dir/?api=1&destination={qq}&destination_place_id={pid}"})
    out.sort(key=lambda c: c["dist"] if c["dist"] is not None else 1e9)
    return out[:limit]


def x24_find(name, area=""):
    """Chỗ chưa có toạ độ: bản đồ Xanh24 tự tìm theo tên + địa chỉ rồi chỉ đường (web/js/app.js openFind)."""
    text = f"{name}, {area}" if area and area.lower() not in name.lower() else name
    return f"/?mode=web&find={urllib.parse.quote(text[:120])}&dir=driving&locate=1"


def gmaps_search(query, geo=None):
    """Thẻ "tìm trên Google Maps" (luôn dùng được, không cần khoá): mở danh sách quán thật quanh vị trí khách."""
    qs = urllib.parse.quote(query)
    near = f"/@{geo[0]:.5f},{geo[1]:.5f},16z" if geo else ""
    return {"name": f"Tìm “{query}” trên Google Maps", "address": "", "kind": "quanh vị trí của bạn" if geo else "Hà Nội",
            "dist": None, "ext": 1, "x24": f"/?mode=web&q={qs}", "map": f"https://www.google.com/maps/search/{qs}{near}",
            "route": f"https://www.google.com/maps/search/{qs}{near}"}


def gmaps_place(name, area="Hà Nội"):
    """Thẻ cho một quán / địa điểm Mai gợi ý theo hiểu biết (không có toạ độ): xem và chỉ đường bằng Google Maps."""
    qq = urllib.parse.quote(f"{name}, {area}" if area and area.lower() not in name.lower() else name)
    return {"name": name, "address": "", "kind": "Mai gợi ý", "dist": None, "ext": 1, "x24": x24_find(name, area),
            "map": f"https://www.google.com/maps/search/?api=1&query={qq}",
            "route": f"https://www.google.com/maps/dir/?api=1&destination={qq}"}


def area_name(geo):
    """Tên khu vực quanh vị trí khách (phố, phường) để Mai nói và gợi ý đúng khu. Lỗi / tắt nguồn ngoài → ""."""
    if not geo or not osm_on():
        return ""
    try:
        j = _get("https://nominatim.openstreetmap.org/reverse", {"lat": f"{geo[0]:.4f}", "lon": f"{geo[1]:.4f}", "format": "jsonv2",
                 "zoom": 16, "addressdetails": 1}, timeout=4)
        a = (j or {}).get("address") or {}
        parts = [a.get("road"), a.get("quarter") or a.get("suburb") or a.get("neighbourhood"), a.get("city_district") or a.get("county"),
                 a.get("city") or a.get("state")]
        seen, out = set(), []
        for x in parts:
            if x and x not in seen:
                seen.add(x)
                out.append(x)
        return ", ".join(out[:4])
    except Exception as e:
        print(f"  (mai actions reverse: {type(e).__name__}: {e})")
        return ""


def geocode(text, limit=3):
    s, w, n, e = HN
    j = _get("https://nominatim.openstreetmap.org/search", {"q": text if re.search(r"h[àa] n[ộo]i", text, re.I) else text + ", Hà Nội",
             "format": "jsonv2", "limit": limit, "countrycodes": "vn", "viewbox": f"{w},{n},{e},{s}", "bounded": 1, "addressdetails": 0})
    out = []
    for r in j or []:
        try:
            lat, lng = float(r["lat"]), float(r["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        disp = r.get("display_name") or text
        name = r.get("name") or disp.split(",")[0]
        out.append((name, ", ".join(disp.split(", ")[:4]), lat, lng))
    return out


def _fmt_d(d):
    return "" if d is None else (f"{d} m" if d < 1000 else f"{d / 1000:.1f} km".replace(".", ","))


def _nearby(nq, geo, lang, question=""):
    kind = next((k for k in NEAR_KINDS if any(w in nq for w in k[0])), None)
    dish = _dish(question or nq, nq) if kind is None or kind[1] == "quán ăn" else None
    if kind is None and dish:  # "chỗ nào bán phở gần đây"
        kind = next(k for k in NEAR_KINDS if k[1] == "quán ăn")
    if not kind:
        return None
    food = kind[1] == "quán ăn"
    label = dish[3] if dish else kind[1]
    keep = None
    if dish:      # hỏi phở thì chỉ đưa quán phở, không đưa quán gần nhất bất kỳ
        keep = lambda name, tags: bool(dish[0].search(_low(f"{name} , {tags or ''}")))
    elif food:  # hỏi quán ăn thì bỏ quán cà phê, quán kem
        keep = lambda name, tags: not NOT_MEAL_RE.search(_low(tags))
    if not geo:
        return {"kind": "answer", "need_geo": True, "links": [],
                "text": f"Mai tìm {label} gần bạn ngay. Bạn bấm “Dùng vị trí của tôi” để Mai biết bạn đang ở đâu nhé."}
    cards = _pois([f" {w}" for w in kind[3]], geo, radius=3000, keep=keep)[:4]
    # quán ăn trên bản đồ Xanh24 vốn lấy từ OSM: đủ 3 quán thì không chờ hỏi OSM lại (hay hết giờ, khách phải đợi thêm 7 giây)
    if osm_on() and len(cards) < (3 if food else 5):
        try:
            seen = {c["name"].lower() for c in cards}
            cards += [c for c in _overpass(kind[2], geo, keep=keep) if c["name"].lower() not in seen][:6 - len(cards)]
        except Exception as e:
            print(f"  (mai actions overpass: {type(e).__name__}: {e})")
    what = SEARCH_WORD.get(label, label)
    for k, v in MEAL_WORD if not dish else ():
        if k in nq:
            what = v
            break
    if len(cards) < 3 and places_key():  # vẫn thiếu → Google Places (giới hạn lượt / tháng)
        seen = {c["name"].lower() for c in cards}
        cards += [c for c in google_places(what, geo) if c["name"].lower() not in seen][:5 - len(cards)]
    cards.sort(key=lambda c: c["dist"] if c["dist"] is not None else 1e9)
    if not cards:
        # Bản đồ chưa có dữ liệu (hoặc OSM không trả lời kịp): KHÔNG dừng ở câu "chưa tìm thấy". Giao cho AI gợi ý theo khu vực
        # (món / quán nổi tiếng quanh đó, hỏi thêm khẩu vị) + luôn kèm thẻ tìm ngay trên Google Maps quanh vị trí khách.
        area = area_name(geo)
        return {"kind": "handoff", "handoff": True, "links": [],
                "near": {"label": label, "what": what, "area": area, "geo": [round(geo[0], 5), round(geo[1], 5)]},
                "spots": [gmaps_search(what, geo)],
                "text": f"Bản đồ Xanh24 chưa có {label} quanh{(' ' + area) if area else ' bạn'}. Bạn bấm thẻ dưới để xem ngay các {label} "
                        f"gần nhất trên Google Maps nhé."}
    c0 = cards[0]
    if food or label == "quán cà phê" or len(cards) < 3:  # thêm lựa chọn: xem tất cả quanh đây trên Google Maps
        cards = cards + [gmaps_search(what, geo)]
    return {"kind": "answer", "links": [], "spots": cards,
            "text": f"Mai tìm được {len([c for c in cards if c.get('dist') is not None])} {label} gần bạn. Gần nhất là {c0['name']}{' (' + _fmt_d(c0['dist']) + ')' if c0['dist'] is not None else ''}. "
                    f"Bạn chọn một nơi rồi bấm “Chỉ đường” nhé."}


def _directions(question, nq, geo, lang):
    if not DIR_RE.search(nq):
        return None
    m = TARGET_RE.search(re.sub(r"[?!.]+$", "", question.strip()).lower())
    if not m:  # "chỉ đường 38 Bà Triệu", không có chữ tới / đến
        m = re.search(r"(?:chỉ|tìm|xem) (?:giúp |cho |hộ )*(?:tôi |mình |em |bác |ông |bà |anh |chị )?đường\s+(?:cho (?:tôi|mình|em|bác|ông|bà|anh|chị)\s*)?(.+)$", re.sub(r"[?!.]+$", "", question.strip()).lower())
        if m and re.fullmatch(r"(?:(?:giúp|cho|hộ|với|tôi|mình|em|bác|ông|bà|anh|chị|cháu|nhé|đi|ạ)\s*)+", m.group(1)):
            m = None
    raw = re.sub(r"\b(the nao|như thế nào|thế nào|như nào|ra sao|đường nào|với|nhé|nha|ạ|giúp|đi)\s*$", "", (m.group(1) if m else "").strip(), flags=re.I).strip(" ,.")
    if len(raw) < 3:
        return {"kind": "answer", "links": [], "text": "Bạn muốn Mai chỉ đường tới đâu? Bạn gõ tên địa điểm hoặc số nhà, tên phố nhé."}
    if re.fullmatch(r"nha( (toi|minh|em|anh|chi|ba|ong|bac|co|chu|cua .*))?", _norm(raw).strip()):  # "chỉ đường về nhà": đừng đoán bừa một chỗ tên có chữ "nhà"
        return {"kind": "answer", "links": [], "text": "Mai chưa biết địa chỉ nhà mình. Bạn nói số nhà, tên phố, phường để Mai chỉ đường nhé."}
    import mai_place
    raw = mai_place.digits(raw, True)  # máy nghe hay viết số bằng chữ: "ba mươi tám bà triệu"
    num, note = mai_place.split(raw)[0], ""
    if num and osm_on():  # có số nhà: tìm đúng số, đúng phố
        try:
            r = mai_place.find(raw, geo)
        except Exception as e:
            print(f"  (mai place: {type(e).__name__}: {e})")
            r = []
        if r:
            if not r[0]["exact"]:
                note = NEARBY_NOTE.format(num)
            return _found([_place_card(x, geo) for x in r], note)
    words = [w for w in _norm(raw).split() if len(w) >= 2]
    cards = _pois([" " + " ".join(words) + " "], geo, name_only=True)[:3] if words else []
    if not cards and osm_on():
        try:
            import app
            import geocode as G
            hits = [x for x in mai_place.named(raw, G.search(app.all_settings(), raw, **({"lat": geo[0], "lng": geo[1]} if geo else {}))) if app.ward_for(x["lat"], x["lng"])]
            street = [] if hits and not re.match(r"(phố|đường|ngõ|ngách)\b", raw) else mai_place.find(raw, geo)
            if street and not street[0]["exact"]:
                note = NEARBY_NOTE.format(street[0]["num"])
            cards = [_place_card(x, geo) for x in street or hits[:3]] or [_card(n, a, la, ln, geo) for n, a, la, ln in geocode(raw)]
        except Exception as e:
            print(f"  (mai actions nominatim: {type(e).__name__}: {e})")
    if not cards:
        return {"kind": "answer", "links": [], "spots": [],
                "text": f"Mai chưa tìm ra “{raw}” trên bản đồ. Bạn ghi rõ hơn (số nhà, tên phố, phường) giúp Mai nhé."}
    return _found(cards, note)


NEARBY_NOTE = "Bản đồ chưa có đúng số {}, Mai dẫn tới chỗ gần nhất tìm được. "


def _place_card(x, geo):
    c = _card(x["name"], x["address"], x["lat"], x["lng"], geo)
    return c if x.get("exact", True) else dict(c, approx=x["num"])  # app đọc cho người dùng biết là chưa đúng số nhà


def _found(cards, note=""):
    c0 = cards[0]
    extra = f", cách bạn khoảng {_fmt_d(c0['dist'])}" if c0["dist"] is not None else ""
    return {"kind": "answer", "links": [], "spots": cards, "way": True,
            "text": f"{note}Mai tìm thấy {c0['name']}{(' – ' + c0['address'].removeprefix(c0['name'] + ', ')) if c0['address'] and c0['address'] != c0['name'] else ''}{extra}. "
                    f"Bạn bấm “Chỉ đường”, bản đồ sẽ lấy vị trí hiện tại và vẽ đường đi cho bạn."}


def _feature(nq):
    if " la gi " in nq or not OPEN_RE.search(nq.strip()):
        return None
    for keys, label, url, text in FEATURES:
        if any(f" {k} " in nq or f" {k}" in nq for k in keys):
            return {"kind": "answer", "text": text, "links": [{"kind": "open", "label": label, "url": url}]}
    return None


# Khách muốn mời Mai nước / hỏi menu nước (không cần chờ Mai "khát"): hiện ngay menu nước có giá Xu Go! trong ô chat.
DRINK_RE = re.compile(r" (moi|tang|bao|dai|khao|mua) (cho )?(mai|em|co|ban|chi) (\w+ )?(nuoc|tra|ca phe|cafe|coc|ly|uong|do uong|qua) "
                      r"| (menu|thuc don|bang gia) (nuoc|do uong|moi mai|tang mai|cua mai) | mai (co )?(khat|uong gi|thich uong|muon uong) "
                      r"| (tang qua|tang nuoc|moi nuoc) (cho )?mai | moi mai | tang mai "
                      r"| (moi|tang|khao|bao|gui) (\w+ )?(\w+ )?(coc |ly |chai |cai )?(tra da|ca phe|cafe|nuoc loc|tra sua|banh quy|nuoc uong) ")
DRINK_CTX_RE = re.compile(r" (menu|thuc don|chon|mon nao|o dau|the nao|bang gia) ")


def wants_drink(nq, hist=None):
    if re.search(r" (moi|dan|dua|ru) (em |co |ban )?mai (cung )?(di|ve|den|toi|sang|qua|an) ", nq):  # "mời Mai đi ăn phở": trò chuyện, không phải mời nước
        return False
    if DRINK_RE.search(nq):
        return True
    if re.search(r" (qr|quet|tinh nang|ban do|duong|xu|vi) ", nq):  # hỏi việc khác ngay sau khi nói chuyện mời nước
        return False
    last = _norm((hist or [{}])[-1].get("a") or "") if hist else ""
    # "Menu để chọn đâu" ngay sau khi Mai nói về mời nước / Xu Go!
    return bool(DRINK_CTX_RE.search(nq) and re.search(r" (moi mai|xu go|tra da|nuoc loc) ", last))


OFFER_RE = re.compile(r" (moi|tang|bao|dai|khao|gui) ")


def _drinks(lang, offered=False):
    """Menu nước. Chỉ cảm ơn khi khách thật sự ngỏ ý mời ("mời / tặng Mai…"); hỏi "menu nước đâu" thì chỉ đưa menu."""
    import tui_xu
    if not tui_xu.enabled():
        return None
    gs = tui_xu.gift_catalog()
    if not gs:
        return None
    if lang == "en":
        txt = "Aww, thank you! Here is the drink menu, pick one below to treat Mai." if offered else "Here is Mai's drink menu, pick one below if you'd like to treat Mai."
    else:
        items = ", ".join(f"{g['name'].split(' +')[0].lower()} {'miễn phí' if not g['xu_cost'] else str(g['xu_cost']) + ' Xu Go!'}" for g in gs)
        txt = (f"Mai cảm ơn anh/chị nhiều! Menu nước đây ạ: {items}. Anh/chị chọn một món bên dưới nhé." if offered else
               f"Menu nước của Mai đây ạ: {items}. Anh/chị muốn mời Mai món nào thì chọn bên dưới nhé.")
    return {"kind": "general", "text": txt, "links": [], "drinks": True}


DRINK_CODE = ((" tra da ", "tra_da"), (" ca phe ", "ca_phe"), (" cafe ", "ca_phe"), (" nuoc loc ", "nuoc_loc"),
              (" tra sua ", "tra_sua"), (" banh quy ", "banh_quy"))


def act(question, lang="vi", geo=None, hist=None, uid=None):
    """Trả dict câu trả lời (kind/text/links/spots/need_geo) nếu Mai tự làm được, None để hỏi AI như thường.
    uid = tài khoản đang đăng nhập (máy chủ xác định): Mai đọc Túi Xu của CHÍNH người đó."""
    nq = _norm(question)
    if not DRINK_RE.search(nq):  # mời Mai rõ ràng thì ra menu nước; còn lại câu về ví được ưu tiên trước "menu ở đâu" theo ngữ cảnh
        try:
            import mai_wallet
            w = mai_wallet.act(question, nq, uid, lang)
        except Exception as e:
            print(f"  (mai wallet: {type(e).__name__}: {e})")
            w = None
        if w:
            return w
    if wants_drink(nq, hist):
        try:
            d = _drinks(lang, bool(OFFER_RE.search(nq)))
        except Exception as e:
            print(f"  (mai drinks: {type(e).__name__}: {e})")
            d = None
        if d:
            code = next((c for w, c in DRINK_CODE if w in nq), "")
            return dict(d, drink=code) if code else d
    try:  # muốn đăng / chạy quảng cáo → thẻ tư vấn Xanh24 Go! (mục tiêu, màn hình, 3 gói có giá, nút đặt ngay)
        import mai_go_ad
        if mai_go_ad.wants_ad(nq):
            return mai_go_ad.answer(nq, hist, lang)
    except Exception as e:
        print(f"  (mai go ad: {type(e).__name__}: {e})")
    try:
        geo = (float(geo[0]), float(geo[1])) if geo and geo[0] is not None else None
    except (TypeError, ValueError, IndexError):
        geo = None
    try:  # hỏi thời tiết → số liệu thật (Open-Meteo) + thẻ đồ hoạ, không gọi AI
        import x24_weather
        w = x24_weather.answer(question, lang, geo)
        if w:
            return w
    except Exception as e:
        print(f"  (mai weather: {type(e).__name__}: {e})")
    try:
        return _directions(question, nq, geo, lang) or (_nearby(nq, geo, lang, question) if NEAR_RE.search(nq) else None) or _feature(nq)
    except Exception as e:
        print(f"  (mai actions: {type(e).__name__}: {e})")
        return None
