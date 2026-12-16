"""Mai tìm khách sạn (Agoda), tour (Viator) và lên lịch trình ngay trong ô chat, kiếm hoa hồng affiliate.

Luồng: khách hỏi về một điểm đến (server/mai_travel.py) và nhắc tới chỗ ở / tour / lịch trình
→ Mai đọc ngày đi, số đêm, số người trong câu → tìm song song:
  - Agoda "Long Tail Search API" (affiliate): khách sạn theo thành phố + ngày, có giá/đêm, ảnh, sao, điểm, link đặt có mã của mình;
  - Viator Partner API (affiliate, basic access): tour theo điểm đến, ảnh, đánh giá, giá từ, link đặt có mã của mình;
→ thẻ khách sạn + thẻ tour trong ô chat, và (nếu khách hỏi lịch trình) lịch trình theo ngày ghép từ bản tin điểm đến,
  khách sạn, tour và ưu đãi của đối tác Xanh24 (đối tác của mình luôn đứng trước).
Đặt phòng / tour vẫn hoàn tất trên trang Agoda / Viator (luật affiliate: hoa hồng chỉ tính khi đơn chốt ở đó).

Không cào trang của các hãng; chỉ dùng API chính thức. Không bao giờ bịa giá: chưa có khoá → không có thẻ
(trừ chế độ "demo": dữ liệu MẪU, ghi rõ trên thẻ, để duyệt giao diện).

Env:
  XANH24_STAY = 0 (mặc định, tắt) | demo (dữ liệu mẫu) | 1 (dữ liệu thật, cần khoá bên dưới)
  AGODA_SITE_ID, AGODA_API_KEY            khoá Agoda affiliate (quản lý tài khoản Agoda cấp)
  AGODA_CITY_IDS                          JSON {"Sa Pa": 17188, ...} (hoặc settings "stay:agoda_cities"); lấy số city=… trên link Agoda
  AGODA_SUBID_PARAM (mặc định "tag")      tham số mã phụ thêm vào link đặt để biết đơn từ kênh nào
  VIATOR_API_KEY                          khoá Viator Partner API (affiliate)
  VIATOR_DEST_IDS                         JSON {"Sa Pa": 4713, ...} (không có thì tự tra danh sách điểm đến của Viator, lưu 7 ngày)
  VIATOR_CURRENCY (mặc định USD), VIATOR_SUBID_PARAM (mặc định "campaign")
  STAY_TTL (giây, mặc định 1800)           lưu kết quả tìm trong bộ nhớ; giá đổi liên tục nên giữ ngắn
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))
AGODA_URL = "http://affiliateapi7643.agoda.com/affiliateservice/lt_v1"  # địa chỉ trong tài liệu Agoda (HTTPS: hỏi quản lý tài khoản)
VIATOR_URL = "https://api.viator.com/partner"

HOTEL_RE = re.compile(r" (khach san|resort|homestay|home stay|villa|nha nghi|cho o|cho nghi|ngu (o )?dau|nghi (o )?dau|o khach san nao|"
                      r"dat phong|thue phong|phong (don|doi|gia dinh|view)|luu tru|hotel|hotels|stay|bungalow|glamping) ")
TOUR_RE = re.compile(r" (tour|tham quan|trai nghiem|hoat dong|ve (vao|tham quan|cap treo)|cap treo|du thuyen|trekking|trek|"
                     r"leo nui|chinh phuc|kayak|activity|activities) ")
PLAN_RE = re.compile(r" (lich trinh|len lich|ke hoach|plan|itinerary|\d+ ?n ?\d+ ?d|\d+ ngay \d+ dem) ")
_mem = {}
_lock = threading.Lock()


def mode():
    m = os.environ.get("XANH24_STAY", "0").strip().lower()
    return m if m in ("demo", "1") else "0"


def enabled():
    return mode() != "0"


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def wants(question):
    """Khách muốn gì trong câu: {"hotel", "tour", "plan"} (rỗng = không hỏi chỗ ở / tour / lịch trình)."""
    n = _norm(question)
    out = set()
    if HOTEL_RE.search(n):
        out.add("hotel")
    if TOUR_RE.search(n):
        out.add("tour")
    if PLAN_RE.search(n):
        out |= {"plan", "hotel", "tour"}
    return out


# ------------------------------------------------------------------ đọc ngày đi, số đêm, số người
def _today():
    return datetime.now(VN_TZ).date()


def trip(question, today=None):
    """{"checkin": date, "nights": n, "adults": a, "children": c, "guessed": bool}. Mặc định: thứ Bảy tới, 1 đêm, 2 người lớn."""
    today = today or _today()
    n = _norm(question)
    nights, adults, children, ci, guessed = 1, 2, 0, None, True
    m = re.search(r" (\d+) ?n ?(\d+) ?d ", n) or re.search(r" (\d+) ngay (\d+) dem ", n)
    if m:
        nights = int(m.group(2))
    else:
        m = re.search(r" (\d+) dem ", n)
        if m:
            nights = int(m.group(1))
        else:
            m = re.search(r" (\d+) ngay ", n)
            if m and not re.search(r" (\d+) ngay (toi|nua) ", n):
                nights = max(1, int(m.group(1)) - 1)
    nights = max(1, min(nights, 14))
    m = re.search(r" (\d+) (nguoi lon|nguoi|khach|ban|adults?|people) ", n)
    if m:
        adults = max(1, min(int(m.group(1)), 12))
    elif re.search(r" (hai vo chong|vo chong|cap doi|hai dua|2 dua|em va nguoi yeu|nguoi yeu) ", n):
        adults = 2
    elif re.search(r" (mot minh|di mot minh|solo) ", n):
        adults = 1
    m = re.search(r" (\d+) (be|chau|tre em|tre con|con|children|kids?) ", n)
    if m:
        children = max(0, min(int(m.group(1)), 8))
    m = re.search(r" (\d{1,2})[ /.-](\d{1,2})(?:[ /.-](\d{4}))? ", n)
    if m:
        try:
            d, mo = int(m.group(1)), int(m.group(2))
            y = int(m.group(3)) if m.group(3) else today.year
            ci = date(y, mo, d)
            if not m.group(3) and ci < today:
                ci = date(y + 1, mo, d)
        except ValueError:
            ci = None
    if not ci:
        sat = today + timedelta(days=(5 - today.weekday()) % 7 or 7)
        if re.search(r" (ngay mai|mai di|toi mai) ", n):
            ci = today + timedelta(days=1)
        elif re.search(r" (hom nay|toi nay|ngay bay gio) ", n):
            ci = today
        elif re.search(r" (cuoi tuan sau|tuan sau nua) ", n):
            ci = sat + timedelta(days=7)
        elif re.search(r" (tuan sau|tuan toi) ", n):
            ci = today + timedelta(days=7 - today.weekday())  # thứ Hai tuần sau
        elif re.search(r" (cuoi tuan|thu bay|t7) ", n):
            ci = sat
        else:
            ci = sat
    else:
        guessed = False
    if re.search(r" (ngay mai|hom nay|cuoi tuan|tuan sau|tuan toi|thu bay) ", n):
        guessed = False
    if ci < today:
        ci = today
    return {"checkin": ci, "nights": nights, "adults": adults, "children": children, "guessed": guessed}


def _trip_label(t, lang="vi"):
    co = t["checkin"] + timedelta(days=t["nights"])
    wd = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    if lang == "en":
        return f"{t['checkin']:%d/%m} – {co:%d/%m} · {t['nights']} night{'s' if t['nights'] > 1 else ''} · {t['adults']} adult{'s' if t['adults'] > 1 else ''}" + \
               (f", {t['children']} child{'ren' if t['children'] > 1 else ''}" if t["children"] else "")
    return (f"{wd[t['checkin'].weekday()]} {t['checkin']:%d/%m} – {wd[co.weekday()]} {co:%d/%m} · {t['nights']} đêm · {t['adults']} người lớn"
            + (f", {t['children']} trẻ em" if t["children"] else ""))


# ------------------------------------------------------------------ gọi API
def _http(url, body=None, headers=None, timeout=8.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=dict({"Content-Type": "application/json"} if data else {}, **(headers or {})),
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            import gzip
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def _id_map(env, setting):
    raw = os.environ.get(env) or ""
    if not raw:
        try:
            from db import get_setting
            raw = get_setting(setting) or ""
        except Exception:
            raw = ""
    try:
        d = json.loads(raw) if isinstance(raw, str) and raw else (raw if isinstance(raw, dict) else {})
    except ValueError:
        d = {}
    return {_norm(k).strip(): v for k, v in (d or {}).items()}


def _lookup(m, place):
    import mai_offers
    for a in mai_offers.aliases(place) or {_norm(place)}:
        v = m.get(a.strip())
        if v:
            return v
    return None


def _with_sub(url, param, sub):
    if not sub or not param or not re.match(r"^https?://", url or ""):
        return url
    p = urllib.parse.urlsplit(url)
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if k != param] + [(param, sub)]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(qs), p.fragment))


def _https(u):
    u = str(u or "").strip()
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("http://"):
        u = "https://" + u[7:]
    return u if u.startswith("https://") else ""


def agoda_ready():
    return bool(os.environ.get("AGODA_SITE_ID") and os.environ.get("AGODA_API_KEY"))


def agoda_hotels(place, t, lang="vi", sub="", limit=6):
    """Khách sạn Agoda theo thành phố + ngày. Không có khoá / mã thành phố / lỗi → []."""
    if not agoda_ready():
        return []
    city = _lookup(_id_map("AGODA_CITY_IDS", "stay:agoda_cities"), place)
    if not city:
        print(f"  (mai stay: chưa có mã thành phố Agoda cho {place!r}, thêm vào AGODA_CITY_IDS)")
        return []
    site, key = os.environ["AGODA_SITE_ID"], os.environ["AGODA_API_KEY"]
    body = {"criteria": {"checkInDate": t["checkin"].isoformat(), "checkOutDate": (t["checkin"] + timedelta(days=t["nights"])).isoformat(),
                         "cityId": int(city),
                         "additional": {"currency": "VND", "dailyRate": {"minimum": 1, "maximum": 100000000}, "discountOnly": False,
                                        "language": "en-us" if lang == "en" else "vi-vn", "maxResult": max(limit, 10),
                                        "minimumReviewScore": 7, "minimumStarRating": 0,
                                        "occupancy": {"numberOfAdult": t["adults"], "numberOfChildren": t["children"],
                                                      **({"childrenAges": [8] * t["children"]} if t["children"] else {})},
                                        "sortBy": "Recommended"}}}
    j = _http(AGODA_URL, body, {"Authorization": f"{site}:{key}", "Accept-Encoding": "gzip,deflate"}, timeout=float(os.environ.get("STAY_TIMEOUT", "8")))
    out = []
    for r in (j or {}).get("results") or []:
        url = _https(r.get("landingURL"))
        if not (r.get("hotelName") and url and r.get("dailyRate")):
            continue
        rate, old = float(r.get("dailyRate") or 0), float(r.get("crossedOutRate") or 0)
        out.append({"id": f"A{r.get('hotelId')}", "name": str(r["hotelName"])[:90], "stars": float(r.get("starRating") or 0),
                    "score": float(r.get("reviewScore") or 0), "reviews": int(r.get("reviewCount") or 0),
                    "price": round(rate), "old": round(old) if old > rate else 0, "currency": r.get("currency") or "VND",
                    "off": int(r.get("discountPercentage") or 0), "img": _https(r.get("imageURL")),
                    "breakfast": bool(r.get("includeBreakfast")), "wifi": bool(r.get("freeWifi")),
                    "url": _with_sub(url, os.environ.get("AGODA_SUBID_PARAM", "tag"), sub), "src": "Agoda"})
        if len(out) >= limit:
            break
    return out


def viator_ready():
    return bool(os.environ.get("VIATOR_API_KEY"))


def _viator_headers():
    return {"exp-api-key": os.environ.get("VIATOR_API_KEY", ""), "Accept": "application/json;version=2.0", "Accept-Language": "en-US"}


def _viator_dest(place):
    v = _lookup(_id_map("VIATOR_DEST_IDS", "stay:viator_dests"), place)
    if v:
        return v
    from db import get_setting, set_setting
    try:
        raw = get_setting("stay:viator_dest_cache")
        d = json.loads(raw) if isinstance(raw, str) and raw else None
    except Exception:
        d = None
    if not isinstance(d, dict) or time.time() - (d.get("at") or 0) > 7 * 86400:
        try:
            j = _http(VIATOR_URL + "/destinations", headers=_viator_headers(), timeout=15)
        except Exception as e:
            print(f"  (mai stay: danh sách điểm đến Viator lỗi: {type(e).__name__}: {e})")
            j = {}
        rows = j.get("destinations") if isinstance(j, dict) else None
        if rows:
            vn = {r.get("destinationId") for r in rows if _norm(r.get("name")).strip() == "vietnam"}
            keep = {}
            for r in rows:  # chỉ giữ điểm đến ở Việt Nam (theo cây cha) cho gọn
                if r.get("destinationId") in vn or (r.get("lookupId") and any(f".{x}." in f".{r['lookupId']}." for x in vn)):
                    keep[_norm(r.get("name")).strip()] = r.get("destinationId")
            d = {"at": int(time.time()), "map": keep}
            try:
                set_setting("stay:viator_dest_cache", json.dumps(d, ensure_ascii=False))
            except Exception:
                pass
    return _lookup((d or {}).get("map") or {}, place)


def viator_tours(place, t, lang="vi", sub="", limit=6):
    """Tour Viator theo điểm đến (ngày đi trong khoảng chuyến). Không có khoá / không thấy điểm đến / lỗi → []."""
    if not viator_ready():
        return []
    dest = _viator_dest(place)
    if not dest:
        print(f"  (mai stay: chưa tìm thấy điểm đến Viator cho {place!r})")
        return []
    end = t["checkin"] + timedelta(days=max(t["nights"], 1))
    body = {"filtering": {"destination": str(dest), "startDate": t["checkin"].isoformat(), "endDate": end.isoformat()},
            "sorting": {"sort": "TRAVELER_RATING", "order": "DESCENDING"}, "pagination": {"start": 1, "count": limit},
            "currency": os.environ.get("VIATOR_CURRENCY", "USD")}
    j = _http(VIATOR_URL + "/products/search", body, _viator_headers(), timeout=float(os.environ.get("STAY_TIMEOUT", "8")))
    out = []
    for p in (j or {}).get("products") or []:
        url = _https(p.get("productUrl"))
        if not (p.get("title") and url):
            continue
        img = ""
        for im in p.get("images") or []:
            vs = sorted([v for v in im.get("variants") or [] if v.get("url")], key=lambda v: abs((v.get("width") or 0) - 720))
            if vs:
                img = _https(vs[0]["url"])
                break
        pr = ((p.get("pricing") or {}).get("summary") or {})
        rv = p.get("reviews") or {}
        du = p.get("duration") or {}
        mins = du.get("fixedDurationInMinutes") or du.get("variableDurationFromMinutes") or 0
        out.append({"id": f"V{p.get('productCode')}", "title": str(p["title"])[:110], "img": img,
                    "rating": round(float(rv.get("combinedAverageRating") or 0), 1), "reviews": int(rv.get("totalReviews") or 0),
                    "price": pr.get("fromPrice") or 0, "currency": (p.get("pricing") or {}).get("currency") or body["currency"],
                    "duration": _dur(mins, lang), "free_cancel": "FREE_CANCELLATION" in (p.get("flags") or []),
                    "url": _with_sub(url, os.environ.get("VIATOR_SUBID_PARAM", "campaign"), sub), "src": "Viator"})
    return out


def _dur(mins, lang="vi"):
    mins = int(mins or 0)
    if not mins:
        return ""
    if mins >= 1440:
        d = round(mins / 1440)
        return f"{d} ngày" if lang == "vi" else f"{d} day{'s' if d > 1 else ''}"
    h, m = divmod(mins, 60)
    if lang == "en":
        return f"{h}h{m:02d}" if h and m else (f"{h} hours" if h else f"{m} min")
    return f"{h} giờ {m} phút" if h and m else (f"{h} giờ" if h else f"{m} phút")


# ------------------------------------------------------------------ dữ liệu MẪU (XANH24_STAY=demo) để duyệt giao diện
def demo_hotels(place, t, lang="vi"):
    base = [("Khách sạn Mẫu Hướng Núi", 4, 8.9, 1240, 1450000, 1890000, True), ("Homestay Mẫu Bản Làng", 3, 9.3, 410, 650000, 0, True),
            ("Resort Mẫu Mây Trắng", 5, 9.0, 860, 3200000, 3900000, True), ("Nhà nghỉ Mẫu Trung Tâm", 2, 8.1, 305, 380000, 0, False)]
    return [{"id": f"DH{i}", "name": f"{n} {place}", "stars": s, "score": sc, "reviews": rv, "price": p, "old": o,
             "off": round((1 - p / o) * 100) if o else 0, "currency": "VND", "img": "", "breakfast": b, "wifi": True,
             "url": "https://www.agoda.com/", "src": "Agoda", "demo": True}
            for i, (n, s, sc, rv, p, o, b) in enumerate(base)]


def demo_tours(place, t, lang="vi"):
    base = [(f"Tour mẫu: trekking bản làng {place} cả ngày", 4.8, 512, 38, 480, True),
            (f"Tour mẫu: ngắm hoàng hôn và ẩm thực đêm {place}", 4.7, 230, 25, 240, True),
            (f"Tour mẫu: {place} 2 ngày 1 đêm trọn gói từ Hà Nội", 4.6, 1180, 129, 2880, False)]
    return [{"id": f"DT{i}", "title": ti, "img": "", "rating": r, "reviews": rv, "price": p, "currency": "USD",
             "duration": _dur(mins, lang), "free_cancel": fc, "url": "https://www.viator.com/", "src": "Viator", "demo": True}
            for i, (ti, r, rv, p, mins, fc) in enumerate(base)]


# ------------------------------------------------------------------ lịch trình
PLAN_SYSTEM = """Bạn là Mai, trợ lý du lịch của Xanh24 Go!. Lên lịch trình theo ngày cho khách dựa trên DỮ LIỆU.
Quy tắc: chỉ dùng khách sạn, tour, ưu đãi có trong DỮ LIỆU (ghi mã ref đúng như dữ liệu, vd "H1", "T2", "O1");
ưu đãi đối tác Xanh24 (mã O…) được ưu tiên đưa vào nếu hợp; điểm chơi / món ăn lấy từ bản tin; không bịa giá, giờ mở cửa.
Mỗi ngày 3–5 mục, mốc "Sáng" / "Trưa" / "Chiều" / "Tối" (hoặc giờ ước lượng), mỗi mục ≤ 22 từ.
Ngày đầu có di chuyển từ Hà Nội (theo phần ĐI LẠI nếu có), ngày cuối có về Hà Nội.
Chỉ trả lời JSON: {"title": "≤ 60 ký tự", "days": [{"label": "Ngày 1 · Thứ Bảy 20/12", "items": [{"time": "Sáng", "text": "…", "ref": "H1 hoặc null"}]}],
"tip": "1 lời khuyên ngắn theo thời tiết/mùa"}. lang=en → tiếng Anh."""


def _plan_ctx(place, t, b, hotels, tours, offers, lang):
    lines = [f"ĐIỂM ĐẾN: {place}", "CHUYẾN ĐI: " + _trip_label(t, lang)]
    b = b or {}
    for k, ti in (("now", "THỜI ĐIỂM NÀY"), ("highlights", "ĐIỂM CHƠI"), ("food", "MÓN NGON"), ("tips", "KINH NGHIỆM")):
        v = b.get(k)
        if v:
            lines.append(f"{ti}: " + ("; ".join(v) if isinstance(v, list) else v))
    if b.get("transport"):
        lines.append("ĐI LẠI: " + "; ".join(" ".join(x for x in (tr.get("mode"), tr.get("time"), tr.get("price")) if x) for tr in b["transport"]))
    for i, o in enumerate(offers or [], 1):
        lines.append(f"O{i}: ưu đãi đối tác Xanh24 — {o.get('title')} {o.get('sub') or ''}".strip())
    for i, h in enumerate(hotels or [], 1):
        lines.append(f"H{i}: khách sạn {h['name']} ({h['stars']:g} sao, điểm {h['score']:g})")
    for i, x in enumerate(tours or [], 1):
        lines.append(f"T{i}: tour {x['title']} ({x.get('duration') or ''})")
    return "\n".join(lines)


def _days(t):
    wd = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    return [t["checkin"] + timedelta(days=i) for i in range(t["nights"] + 1)], wd


def _plan_basic(place, t, b, hotels, tours, offers, lang="vi"):
    """Lịch trình dựng sẵn từ dữ liệu (khi AI không gọi được / chế độ mẫu)."""
    b = b or {}
    hl, food = list(b.get("highlights") or []), list(b.get("food") or [])
    tr = (b.get("transport") or [{}])[0]
    days, wd = _days(t)
    pool = [("T", i) for i in range(len(tours or []))] + [("O", i) for i in range(len(offers or []))]
    out = []
    for i, d in enumerate(days):
        it = []
        if i == 0:
            it.append({"time": "Sáng", "text": f"Từ Hà Nội đi {place}" + (f" bằng {tr['mode'].lower()} ({tr.get('time')})" if tr.get("mode") else ""), "ref": None})
            if hotels:
                it.append({"time": "Trưa", "text": f"Nhận phòng {hotels[0]['name']}, nghỉ ngơi", "ref": "H1"})
        if pool:
            k, j = pool.pop(0)
            it.append({"time": "Chiều" if i == 0 else "Sáng", "text": (tours[j]["title"] if k == "T" else offers[j]["title"]), "ref": f"{k}{j + 1}"})
        if hl:
            it.append({"time": "Chiều" if i else "Chiều muộn", "text": hl.pop(0), "ref": None})
        if food and i < len(days) - 1:
            it.append({"time": "Tối", "text": "Ăn tối, thử " + food.pop(0).lower(), "ref": None})
        if i == len(days) - 1 and i:
            it.append({"time": "Chiều", "text": "Trả phòng, về Hà Nội", "ref": None})
        out.append({"label": f"Ngày {i + 1} · {wd[d.weekday()]} {d:%d/%m}", "items": it[:5]})
    return {"title": f"{place} {t['nights'] + 1} ngày {t['nights']} đêm", "days": out, "tip": (b.get("tips") or [""])[0]}


def _plan_clean(p, refs):
    if not isinstance(p, dict):
        return None
    days = []
    for d in (p.get("days") or [])[:8]:
        if not isinstance(d, dict):
            continue
        items = []
        for x in (d.get("items") or [])[:6]:
            if isinstance(x, dict) and str(x.get("text") or "").strip():
                ref = str(x.get("ref") or "").strip().upper()
                items.append({"time": str(x.get("time") or "")[:14], "text": re.sub(r"\s+", " ", str(x["text"])).strip()[:160],
                              "ref": ref if ref in refs else None})
        if items:
            days.append({"label": str(d.get("label") or "")[:40], "items": items})
    if not days:
        return None
    return {"title": str(p.get("title") or "")[:70], "days": days, "tip": str(p.get("tip") or "")[:200]}


def plan(place, t, b, hotels, tours, offers, lang="vi", use_ai=True):
    refs = {f"H{i}" for i in range(1, len(hotels or []) + 1)} | {f"T{i}" for i in range(1, len(tours or []) + 1)} | \
           {f"O{i}" for i in range(1, len(offers or []) + 1)}
    if use_ai:
        try:
            import sb_mai
            if sb_mai.ai_key():
                body = {"_feature": "mai_stay_plan", "model": sb_mai._chat_model(), "max_tokens": 1500, "output_config": {"effort": "low"},
                        "system": PLAN_SYSTEM, "messages": [{"role": "user", "content": f"(lang={lang})\nDỮ LIỆU:\n" +
                                                             _plan_ctx(place, t, b, hotels, tours, offers, lang)}]}
                j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_CHAT_TIMEOUT", "25")))
                p = _plan_clean(sb_mai._json_from("".join(x.get("text") or "" for x in j.get("content") or [] if x.get("type") == "text")), refs)
                if p:
                    return p
        except Exception as e:
            print(f"  (mai stay plan: {type(e).__name__}: {e})")
    return _plan_clean(_plan_basic(place, t, b, hotels, tours, offers, lang), refs)


# ------------------------------------------------------------------ ghép lại cho Mai
def _cached(key, fn):
    ttl = int(os.environ.get("STAY_TTL", "1800"))
    c = _mem.get(key)
    if c and time.time() - c[0] < ttl:
        return c[1]
    try:
        v = fn()
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
        print(f"  (mai stay {key[0]}: {type(e).__name__}: {e})")
        return []
    with _lock:
        if len(_mem) > 400:
            _mem.clear()
        _mem[key] = (time.time(), v)
    return v


def find(place, t, want, lang="vi", sub="mai"):
    """(hotels, tours) tìm song song. Chế độ demo → dữ liệu mẫu."""
    if mode() == "demo":
        return (demo_hotels(place, t, lang) if "hotel" in want else []), (demo_tours(place, t, lang) if "tour" in want else [])
    k = (place, t["checkin"].isoformat(), t["nights"], t["adults"], t["children"], lang, sub)
    res = {"hotel": [], "tour": []}
    jobs = []
    if "hotel" in want:
        jobs.append(threading.Thread(target=lambda: res.__setitem__("hotel", _cached(("agoda",) + k, lambda: agoda_hotels(place, t, lang, sub)))))
    if "tour" in want:
        jobs.append(threading.Thread(target=lambda: res.__setitem__("tour", _cached(("viator",) + k, lambda: viator_tours(place, t, lang, sub)))))
    for j in jobs:
        j.start()
    for j in jobs:
        j.join(float(os.environ.get("STAY_TIMEOUT", "8")) + 2)
    return res["hotel"], res["tour"]


def for_question(question, place, brief=None, offers=None, lang="vi", kiosk=False, plan_ai=True):
    """Khối "stay" cho câu trả lời du lịch của Mai, hoặc None (tắt / khách không hỏi / không có dữ liệu)."""
    if not enabled():
        return None
    want = wants(question)
    if not want:
        return None
    t = trip(question)
    hotels, tours = find(place, t, want, lang, sub="mai-kiosk" if kiosk else "mai-web")
    nq = _norm(question)
    hotels = sorted(hotels, key=lambda h: _norm(h["name"]) not in nq)  # khách bấm "Chọn chỗ này" → khách sạn đó đứng đầu, vào lịch trình
    hotels, tours = hotels[:4], tours[:4]
    p = plan(place, t, brief, hotels, tours, offers or [], lang, use_ai=plan_ai and mode() == "1") if "plan" in want else None
    if not (hotels or tours or p):
        return None
    return {"place": place, "trip": _trip_label(t, lang), "checkin": t["checkin"].isoformat(), "nights": t["nights"],
            "adults": t["adults"], "children": t["children"], "guessed": t["guessed"], "hotels": hotels, "tours": tours,
            "plan": p, "demo": mode() == "demo"}


def ctx_line(st):
    """Một dòng cho lời trò chuyện của Mai (AI chỉ nhắc tới những gì có trong thẻ)."""
    if not st:
        return ""
    parts = [f"CHUYẾN ĐI KHÁCH HỎI: {st['trip']}" + (" (Mai tự đoán ngày, mời khách đổi nếu cần)" if st.get("guessed") else "")]
    if st.get("hotels"):
        parts.append("KHÁCH SẠN (thẻ bên dưới, giá/đêm từ Agoda): " + "; ".join(f"{h['name']} {h['price']:,.0f}đ".replace(",", ".") for h in st["hotels"][:3]))
    if st.get("tours"):
        parts.append("TOUR (thẻ bên dưới, Viator): " + "; ".join(x["title"] for x in st["tours"][:3]))
    if st.get("plan"):
        parts.append("LỊCH TRÌNH: đã lên ở thẻ bên dưới, chỉ cần tóm 1 câu")
    if st.get("demo"):
        parts.append("LƯU Ý: đây là DỮ LIỆU MẪU, không nêu tên hay giá cụ thể")
    return "\n".join(parts)


def choices(place, lang="vi"):
    """Nút gợi ý mở luồng đặt phòng / tour khi khách mới hỏi chung về điểm đến."""
    if not enabled():
        return []
    if lang == "en":
        return [{"emoji": "🏨", "label": "Hotels this weekend", "ask": f"Hotels in {place} this weekend"},
                {"emoji": "🗓️", "label": "Plan 2 days 1 night", "ask": f"Plan a 2 days 1 night trip to {place} this weekend"}]
    return [{"emoji": "🏨", "label": "Khách sạn cuối tuần", "ask": f"Gợi ý khách sạn ở {place} cuối tuần này"},
            {"emoji": "🗓️", "label": "Lịch trình 2N1Đ", "ask": f"Lên lịch trình {place} 2 ngày 1 đêm cuối tuần này, có tour và chỗ ở"}]
