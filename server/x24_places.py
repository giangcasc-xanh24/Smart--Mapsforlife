"""Sự kiện, lễ hội tại các địa điểm du lịch & di tích Hà Nội (Giang 13/12/2026).

Hai nguồn mới cho bộ thu thập sự kiện tự động (server/x24_events_auto.py), cùng chạy theo cron:
  1. kind='places' – "Tin sự kiện tại địa điểm du lịch & di tích": mỗi lượt lấy vài địa điểm (bảng pois, nhóm di tích / du lịch)
     lâu chưa quét nhất + một truy vấn theo mùa (Noel, năm mới, Tết, khai hội xuân, Trung thu, Quốc khánh...), đọc kết quả
     Bing News dạng RSS (định dạng công khai, robots.txt cho phép), mở bài báo gốc (tôn trọng robots.txt của từng báo) rồi
     để AI biên tập như các nguồn khác: chỉ nhận bài báo trước một sự kiện có ngày cụ thể, bỏ tin tường thuật đã qua.
  2. kind='calendar' – "Lịch lễ hội truyền thống Hà Nội": lễ hội cố định theo âm lịch / dương lịch (khai hội chùa Hương,
     Gò Đống Đa, Cổ Loa, Hội Gióng, chợ hoa Hàng Lược, phố Trung thu Hàng Mã, đêm Giáng sinh Nhà thờ Lớn...). Ngày tính bằng
     amlich.py, bài viết sẵn (không tốn AI), tự đăng trước 60 ngày, ảnh lấy từ ảnh của địa điểm nếu có.
Gắn sự kiện với địa điểm: theo tên địa điểm có trong tên / nơi tổ chức / địa chỉ, hoặc toạ độ cách ≤ 150 m (poi_for).
"""
import calendar
import json
import re
import time
import datetime as _dt
import urllib.parse

import amlich
from db import ex, get_setting, now, q, set_setting

PLACE_CATS = ("di-tich", "du-lich", "cong-vien")
NEWS_RSS = "https://www.bing.com/news/search?format=rss&mkt=vi-VN&setlang=vi&q="
PLACES_PER_RUN = 3
LINKS_PER_QUERY = 3
AHEAD_DAYS = 60
_SKIP_HOSTS = re.compile(r"(^|\.)(bing\.com|msn\.com|facebook\.com|youtube\.com|tiktok\.com|instagram\.com|x\.com|twitter\.com)$", re.I)

PLACES_SOURCE = ("Tin sự kiện tại địa điểm du lịch & di tích", "places", NEWS_RSS, "")
CALENDAR_SOURCE = ("Lịch lễ hội truyền thống Hà Nội", "calendar", "https://www.xanh24.com/events#lich-le-hoi", "")

_NOTE = ("Ngày tổ chức tính theo lịch âm truyền thống của lễ hội. Giờ giấc, chương trình và quy định cụ thể do ban tổ chức "
         "địa phương công bố hằng năm, bạn nên kiểm tra thông báo chính thức trước khi đi.")
_TIPS = ("Lễ hội đầu năm thường rất đông, nhất là cuối tuần và ngày chính hội. Nên đi sớm, mặc trang phục lịch sự khi vào "
         "nơi thờ tự, giữ gìn tư trang, gửi xe ở bãi có vé và không đặt tiền lẻ, đồ lễ sai quy định.")

# key, tiêu đề, (tháng, ngày) âm lịch hoặc ("solar", tháng, ngày), số ngày, giờ bắt đầu, nhóm, thẻ, nơi, địa chỉ,
# tên địa điểm để gắn, tóm tắt, các đoạn bài.
FESTIVALS = [
    {"key": "cho-hoa-hang-luoc", "title": "Chợ hoa Tết phố Hàng Lược – sắc xuân giữa phố cổ",
     "lunar": (12, 23), "days": 7, "hour": 7, "end_before_tet": True, "category": "Hội chợ",
     "tags": ["Tết Nguyên Đán", "Chợ hoa", "Phố cổ"], "place": "Phố Hàng Lược",
     "address": "Phố Hàng Lược, phường Hoàn Kiếm, Hà Nội", "poi": ["Hàng Lược"],
     "summary": "Chợ hoa Tết lâu đời của phố cổ họp những ngày giáp Tết, bày bán đào, quất, hoa tươi và đồ trang trí năm mới.",
     "body": ["Những ngày cuối tháng Chạp, phố Hàng Lược và các tuyến phố quanh đó trở thành chợ hoa Tết, một nét sinh hoạt "
              "được nhiều thế hệ người Hà Nội gìn giữ. Dọc phố là đào thế, đào cành, quất, mai, thuỷ tiên cùng hoa tươi và đồ "
              "trang trí đón năm mới.",
              "Chợ hợp với gia đình muốn sắm hoa Tết, người thích chụp ảnh không khí phố cổ ngày cuối năm và du khách muốn "
              "thấy nếp Tết truyền thống của Hà Nội. Buổi sáng sớm và tối muộn là lúc dễ đi lại hơn.",
              "Chợ đông nhất vào mấy ngày cuối, nhất là chiều 29 và 30 Tết. Nên đi bộ hoặc gửi xe ở bãi xa một chút, hỏi giá "
              "trước khi mua và nhờ người bán buộc cây chắc chắn nếu chở bằng xe máy."]},
    {"key": "le-hoi-go-dong-da", "title": "Lễ hội Gò Đống Đa – mừng chiến thắng Ngọc Hồi – Đống Đa",
     "lunar": (1, 5), "days": 1, "hour": 7, "category": "Lễ hội", "tags": ["Lễ hội đầu xuân", "Di tích lịch sử", "Tết"],
     "place": "Công viên Văn hoá Gò Đống Đa", "address": "Phố Tây Sơn, phường Đống Đa, Hà Nội", "poi": ["Gò Đống Đa"],
     "summary": "Lễ hội mùng 5 Tết tưởng nhớ vua Quang Trung và chiến thắng Ngọc Hồi – Đống Đa mùa xuân Kỷ Dậu 1789.",
     "body": ["Mùng 5 tháng Giêng hằng năm, Công viên Văn hoá Gò Đống Đa tổ chức lễ hội kỷ niệm chiến thắng Ngọc Hồi – Đống Đa, "
              "khi nghĩa quân Tây Sơn do vua Quang Trung chỉ huy giải phóng Thăng Long mùa xuân năm Kỷ Dậu 1789.",
              "Phần lễ thường có dâng hương tại tượng đài vua Quang Trung và rước kiệu; phần hội có các tiết mục võ cổ truyền, "
              "múa lân và trò chơi dân gian. Đây là dịp tốt để gia đình đưa trẻ nhỏ đi chơi xuân và tìm hiểu lịch sử."]},
    {"key": "le-hoi-co-loa", "title": "Lễ hội Cổ Loa – tưởng nhớ An Dương Vương đầu xuân",
     "lunar": (1, 6), "days": 1, "hour": 7, "category": "Lễ hội", "tags": ["Lễ hội đầu xuân", "Di tích quốc gia đặc biệt"],
     "place": "Khu di tích Cổ Loa", "address": "Cổ Loa, Đông Anh, Hà Nội", "poi": ["Cổ Loa"],
     "summary": "Chính hội mùng 6 tháng Giêng tại đền Thượng Cổ Loa với lễ rước của các làng quanh thành cổ.",
     "body": ["Lễ hội Cổ Loa tưởng nhớ An Dương Vương, người dựng nước Âu Lạc và xây thành Cổ Loa. Chính hội diễn ra ngày mùng 6 "
              "tháng Giêng, các ngày hội xuân quanh khu di tích thường kéo dài thêm vài ngày.",
              "Điểm nhấn là đám rước kiệu của các làng về đền Thượng, cùng các trò chơi dân gian như đấu vật, chọi gà, đánh đu. "
              "Khu di tích có các dấu tích thành đất, giếng Ngọc, đình Ngự Triều Di Quy, rất hợp với người yêu lịch sử."]},
    {"key": "khai-hoi-chua-huong", "title": "Khai hội chùa Hương – mùa trẩy hội lớn nhất đầu năm",
     "lunar": (1, 6), "until": (3, 30), "hour": 6, "category": "Lễ hội", "tags": ["Lễ hội đầu xuân", "Tâm linh", "Du lịch"],
     "place": "Quần thể danh thắng Hương Sơn (chùa Hương)", "address": "Chùa Hương, xã Hương Sơn, Hà Nội", "poi": ["Chùa Hương", "Hương Sơn"],
     "summary": "Mùa lễ hội chùa Hương khai hội mùng 6 tháng Giêng và kéo dài tới cuối tháng Ba âm lịch.",
     "body": ["Lễ hội chùa Hương khai hội ngày mùng 6 tháng Giêng và kéo dài tới hết tháng Ba âm lịch, là mùa trẩy hội lớn và kéo "
              "dài nhất của Hà Nội. Du khách đi thuyền trên suối Yến, viếng đền Trình, chùa Thiên Trù và động Hương Tích.",
              "Lên động Hương Tích có thể đi bộ theo đường núi hoặc đi cáp treo. Tháng Giêng là lúc đông nhất; tháng Hai, tháng Ba "
              "vắng hơn, hợp với người lớn tuổi và gia đình có trẻ nhỏ.",
              "Nên mua vé thắng cảnh, vé đò tại quầy chính thức, mang giày đế bám, áo mưa mỏng và nước uống."]},
    {"key": "hoi-giong-den-soc", "title": "Hội Gióng đền Sóc – di sản UNESCO mùa xuân Sóc Sơn",
     "lunar": (1, 6), "days": 3, "hour": 7, "category": "Lễ hội", "tags": ["Lễ hội đầu xuân", "Di sản UNESCO"],
     "place": "Đền Sóc", "address": "Đền Sóc, Sóc Sơn, Hà Nội", "poi": ["Đền Sóc"],
     "summary": "Hội Gióng tại đền Sóc diễn ra từ mùng 6 đến mùng 8 tháng Giêng với lễ rước và tục cướp lộc hoa tre.",
     "body": ["Hội Gióng ở đền Phù Đổng và đền Sóc được UNESCO ghi danh là di sản văn hoá phi vật thể đại diện của nhân loại năm 2010. "
              "Tại đền Sóc, nơi tương truyền Thánh Gióng bay về trời, hội diễn ra từ mùng 6 đến mùng 8 tháng Giêng.",
              "Điểm nhấn là lễ rước voi bông, ngựa bông, áo Thánh và lễ hoá voi, ngựa; người dự hội thường xin lộc hoa tre để cầu "
              "may đầu năm. Khu di tích nằm trên núi Vệ Linh, có nhiều bậc thang, nên đi giày thoải mái."]},
    {"key": "hoi-chua-thay", "title": "Hội chùa Thầy – rối nước và hội xuân dưới chân núi Sài Sơn",
     "lunar": (3, 5), "days": 3, "hour": 7, "category": "Lễ hội", "tags": ["Lễ hội truyền thống", "Múa rối nước"],
     "place": "Chùa Thầy", "address": "Chùa Thầy, Quốc Oai, Hà Nội", "poi": ["Chùa Thầy"],
     "summary": "Hội chùa Thầy từ mùng 5 đến mùng 7 tháng Ba âm lịch, tưởng nhớ Thiền sư Từ Đạo Hạnh.",
     "body": ["Hội chùa Thầy diễn ra từ mùng 5 đến mùng 7 tháng Ba âm lịch, tưởng nhớ Thiền sư Từ Đạo Hạnh, người gắn với tích "
              "nghề múa rối nước. Trong ngày hội thường có biểu diễn rối nước tại thuỷ đình giữa hồ Long Trì.",
              "Ngoài phần lễ, du khách có thể leo núi Sài Sơn, thăm các hang động và cầu Nhật Tiên, Nguyệt Tiên. Đường núi dốc "
              "và trơn khi mưa, nên đi giày đế bám và mang theo nước."]},
    {"key": "hoi-giong-phu-dong", "title": "Hội Gióng đền Phù Đổng – di sản UNESCO tại Gia Lâm",
     "lunar": (4, 7), "days": 3, "hour": 7, "category": "Lễ hội", "tags": ["Lễ hội truyền thống", "Di sản UNESCO"],
     "place": "Đền Phù Đổng", "address": "Đền Phù Đổng, Gia Lâm, Hà Nội", "poi": ["Phù Đổng"],
     "summary": "Hội Gióng làng Phù Đổng, quê hương Thánh Gióng, diễn ra từ mùng 7 đến mùng 9 tháng Tư âm lịch.",
     "body": ["Hội Gióng ở đền Phù Đổng và đền Sóc được UNESCO ghi danh năm 2010. Tại làng Phù Đổng, quê hương Thánh Gióng, hội "
              "diễn ra từ mùng 7 đến mùng 9 tháng Tư âm lịch, với chính hội ngày mùng 9.",
              "Hội nổi tiếng với các nghi lễ mô phỏng trận đánh giặc Ân: lễ rước, múa cờ, trận đánh giữa phe Thánh và phe giặc, "
              "với nhiều vai diễn truyền thống do người trong làng đảm nhận."]},
    {"key": "pho-trung-thu-hang-ma", "title": "Phố Trung thu Hàng Mã – đèn lồng, đồ chơi truyền thống",
     "lunar": (8, 1), "until": (8, 15), "hour": 8, "category": "Lễ hội", "tags": ["Trung thu", "Gia đình & trẻ em", "Phố cổ"],
     "place": "Phố Hàng Mã", "address": "Phố Hàng Mã, phường Hoàn Kiếm, Hà Nội", "poi": ["Hàng Mã"],
     "summary": "Nửa đầu tháng Tám âm lịch, phố Hàng Mã rực đèn lồng, đèn ông sao, đầu lân và đồ chơi Trung thu.",
     "body": ["Những ngày trước Tết Trung thu (rằm tháng Tám âm lịch), phố Hàng Mã và các phố lân cận trong phố cổ bày bán đèn lồng, "
              "đèn ông sao, đèn kéo quân, mặt nạ giấy bồi, đầu lân và nhiều đồ chơi truyền thống lẫn hiện đại.",
              "Đây là điểm hẹn quen thuộc của các gia đình có trẻ nhỏ và người thích chụp ảnh. Buổi tối đông và đẹp nhất; "
              "nên giữ trẻ nhỏ sát bên, đi bộ từ các bãi gửi xe quanh phố cổ."]},
    {"key": "giang-sinh-nha-tho-lon", "title": "Đêm Giáng sinh tại Nhà thờ Lớn Hà Nội",
     "solar": (12, 24), "days": 2, "hour": 18, "category": "Lễ hội", "tags": ["Giáng sinh", "Noel", "Phố cổ"],
     "place": "Nhà thờ Lớn Hà Nội", "address": "40 Nhà Chung, phường Hoàn Kiếm, Hà Nội", "poi": ["Nhà thờ Lớn"],
     "summary": "Tối 24 và ngày 25/12, khu vực Nhà thờ Lớn trang hoàng hang đá, đèn và là điểm hẹn đông vui mùa Noel.",
     "body": ["Mỗi dịp Giáng sinh, Nhà thờ Lớn Hà Nội (Nhà thờ chính toà Thánh Giuse) cùng khu phố Nhà Chung, Lý Quốc Sư được trang "
              "hoàng hang đá, cây thông và đèn trang trí. Tối 24/12 có thánh lễ đêm Giáng sinh dành cho giáo dân.",
              "Với người dân và du khách, đây là một trong những điểm đón Noel đông vui nhất Hà Nội để chụp ảnh và cảm nhận "
              "không khí cuối năm. Khi vào khuôn viên nhà thờ, hãy giữ trật tự và tôn trọng giờ lễ.",
              "Tối 24/12 rất đông: nên đi bộ hoặc đi taxi, hẹn điểm gặp rõ ràng và giữ gìn tư trang."], "tips": False, "note": False},
]


# ------------------------------------------------------------------ địa điểm
_cache = {"t": 0, "rows": []}


def _poi_images(r):
    try:
        imgs = json.loads(r["images"] or "[]")
    except (ValueError, TypeError, KeyError):
        return []
    out = []
    for x in imgs if isinstance(imgs, list) else []:
        u = x.get("url") or x.get("src") if isinstance(x, dict) else x
        if isinstance(u, str) and (u.startswith("http") or u.startswith("/")):
            out.append(u)
    return out


def poi_image(p):
    """Ảnh đại diện từ ảnh của địa điểm: ảnh đã nằm trong kho của hệ thống (/uploads/...) dùng luôn, ảnh ngoài thì tải + nén."""
    for u in p["images"]:
        if u.startswith("/") and not u.startswith("//"):
            return u
    import x24_events_auto as A
    ext = [u for u in p["images"] if u.startswith("http")]
    return A.pick_image(ext[:4]) if ext else ""


def places(cats=None):
    """Địa điểm du lịch / di tích đang hiển thị (lưu đệm 10 phút)."""
    from x24_events_auto import norm
    if time.time() - _cache["t"] < 600 and cats is None:
        return _cache["rows"]
    cats = tuple(cats or get_setting("events_place_cats") or PLACE_CATS)
    try:
        rows = q(f"SELECT id, name, address, lat, lng, images, category, website FROM pois WHERE status='published' "
                 f"AND category IN ({','.join('?' * len(cats))}) ORDER BY id", cats)
    except Exception as e:
        print(f"  (events places: không đọc được pois: {type(e).__name__})")
        return []
    out = []
    for r in rows:
        names = [x.strip() for x in re.split(r"[()]", r["name"] or "") if len(x.strip()) >= 4]
        out.append({"id": r["id"], "name": r["name"], "address": r["address"] or "", "lat": r["lat"], "lng": r["lng"],
                    "images": _poi_images(r), "keys": [norm(x) for x in names if len(norm(x)) >= 6]})
    _cache.update(t=time.time(), rows=out)
    return out


def poi_for(e, plist=None):
    """Địa điểm du lịch / di tích của một sự kiện: tên địa điểm nằm trong nơi tổ chức / địa chỉ / tiêu đề, hoặc toạ độ ≤ 150 m."""
    from x24_events_auto import norm
    from geoutil import haversine_m
    plist = places() if plist is None else plist
    if not plist:
        return None
    hay = " " + norm(" ".join(str(e.get(k) or "") for k in ("place", "address", "title"))) + " "
    best = None
    for p in plist:
        for k in p["keys"]:
            if f" {k} " in hay and (not best or len(k) > best[0]):
                best = (len(k), p)
    if best:
        return best[1]
    if e.get("lat") is not None and e.get("lng") is not None:
        near = [(haversine_m(e["lat"], e["lng"], p["lat"], p["lng"]), p) for p in plist if p["lat"] is not None and p["lng"] is not None]
        near = [x for x in near if x[0] <= 150]
        if near:
            return min(near, key=lambda x: x[0])[1]
    return None


def find_poi(names, plist=None):
    """Địa điểm có tên chứa một trong các tên cho trước (vd. "Nhà thờ Lớn" → "Nhà thờ Lớn Hà Nội")."""
    from x24_events_auto import norm
    plist = places() if plist is None else plist
    for n in names:
        k = " " + norm(n) + " "
        for p in plist:
            if any(k in " " + key + " " for key in p["keys"]) or k in " " + norm(p["name"]) + " ":
                return p
    return None


def events_at(poi_id, limit=10):
    """Sự kiện sắp tới gắn với địa điểm (dùng cho /api/public/pois/<id> và bộ lọc /events?poi=)."""
    import x24_events
    p = next((x for x in places() if x["id"] == poi_id), None)
    if not p:
        return []
    return [e for e in x24_events.upcoming(limit=200) if (poi_for(e, [p]) or {}).get("id") == poi_id][:limit]


# ------------------------------------------------------------------ tin theo địa điểm (Bing News RSS)
def season_queries(d=None):
    """Truy vấn theo mùa cho ngày d (giờ Hà Nội)."""
    d = d or _dt.datetime.utcfromtimestamp(now() + 7 * 3600).date()
    y = d.year
    qs = []
    tet = amlich.tet(y) if d <= amlich.tet(y) + _dt.timedelta(days=45) else amlich.tet(y + 1)
    if d.month in (11, 12):
        qs += [f"Hà Nội Giáng sinh Noel {y} sự kiện", f"Hà Nội đón năm mới {y + 1} countdown"]
    if d.month == 1 and d.day <= 3:
        qs.append(f"Hà Nội đón năm mới {y} sự kiện")
    if -50 <= (d - tet).days <= 45:
        qs += [f"Hà Nội lễ hội Tết {tet.year}", f"Hà Nội khai hội xuân {tet.year}", "Hà Nội chợ hoa Tết", f"Hà Nội hội xuân {tet.year} di tích"]
    mid = amlich.to_solar(15, 8, y)
    if mid and -30 <= (d - mid).days <= 1:
        qs.append(f"Hà Nội Trung thu {y} sự kiện")
    if d.month == 4:
        qs.append(f"Hà Nội lễ hội 30/4 {y}")
    if d.month in (8, 9):
        qs.append(f"Hà Nội Quốc khánh 2/9 {y} sự kiện")
    if d.month in (9, 10):
        qs.append(f"Hà Nội kỷ niệm Giải phóng Thủ đô 10/10 {y}")
    qs += ["Hà Nội lễ hội sắp diễn ra", "Hà Nội sự kiện văn hoá cuối tuần này"]
    return qs


def place_query(p):
    name = re.split(r"[()]", p["name"])[0].strip()
    return f'"{name}" (lễ hội OR sự kiện OR triển lãm OR khai mạc)'


def news_links(rss_text):
    """Link bài báo gốc trong RSS của Bing News (link apiclick.aspx?url=... → url thật)."""
    out = []
    for item in re.findall(r"<item>(.*?)</item>", rss_text, re.S):
        m = re.search(r"<link>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", item)
        if not m:
            continue
        u = m.group(1).replace("&amp;", "&")
        pu = urllib.parse.urlsplit(u)
        if "bing.com" in pu.netloc:
            u = (urllib.parse.parse_qs(pu.query).get("url") or [""])[0]
            pu = urllib.parse.urlsplit(u)
        if pu.scheme in ("http", "https") and pu.netloc and not _SKIP_HOSTS.search(pu.netloc.split(":")[0]):
            out.append(u)
    return out


def crawl_places(src, deadline, per_source=8):
    """Một lượt: PLACES_PER_RUN địa điểm lâu chưa quét nhất + một truy vấn theo mùa. Lưu bài mới vào x24_event_raw."""
    import x24_events_auto as A
    t = now()
    seen = get_setting("events_places_scan") or {}
    plist = sorted(places(), key=lambda p: seen.get(str(p["id"]), 0))[:PLACES_PER_RUN]
    sq = season_queries()
    k = int(get_setting("events_season_i") or 0)
    jobs = [(place_query(p), p) for p in plist] + [(sq[k % len(sq)], None)]
    found, errs, n_links = 0, [], 0
    for query, p in jobs:
        if found >= per_source or time.time() > deadline:
            break
        try:
            text, _c, _f = A.fetch(NEWS_RSS + urllib.parse.quote(query))
            links = news_links(text)
            n_links += len(links)
        except Exception as e:
            errs.append(f"{query[:40]}: {type(e).__name__}")
            continue
        finally:
            if p:
                seen[str(p["id"])] = t
        took = 0
        for u in links:
            if took >= LINKS_PER_QUERY or found >= per_source or time.time() > deadline:
                break
            fp = A.url_fp(u)
            if q("SELECT 1 FROM x24_event_raw WHERE fp=?", (fp,), one=True):
                continue
            try:
                page, _c, fu = A.fetch(u)
                raw = A.page_raw(fu, page)
                if p:
                    raw["place_hint"] = {"poi": p["id"], "name": p["name"], "address": p["address"]}
                ex("INSERT INTO x24_event_raw(source_id,url,fp,raw,status,created_at) VALUES(?,?,?,?,'new',?)",
                   (src["id"], u, fp, json.dumps(raw, ensure_ascii=False), t))
            except Exception as e:
                ex("INSERT INTO x24_event_raw(source_id,url,fp,raw,status,note,created_at,done_at) VALUES(?,?,?,'','error',?,?,?)",
                   (src["id"], u, fp, f"{type(e).__name__}: {str(e)[:150]}", t, t))
            took += 1
            found += 1
    set_setting("events_places_scan", seen)
    set_setting("events_season_i", k + 1)
    err = "; ".join(errs)[:300] if errs and not n_links else ""
    ex("UPDATE x24_event_sources SET last_run=?, last_ok=?, last_error=?, n_found=n_found+? WHERE id=?",
       (t, t if not err else None, err, found, src["id"]))
    out = {"source": src["name"], "places": [p["name"] for p in plist], "links": n_links, "new": found}
    if err:
        out["error"] = err
    return out


# ------------------------------------------------------------------ lịch lễ hội cố định
def _ts_vn(d, hour=0):
    return calendar.timegm((d.year, d.month, d.day, hour, 0, 0)) - 7 * 3600


def occurrences(f, t=None):
    """Các lần diễn ra (start_ts, end_ts, năm) của lễ hội trong khoảng [hôm nay, +AHEAD_DAYS] hoặc đang diễn ra."""
    t = now() if t is None else t
    today = _dt.datetime.utcfromtimestamp(t + 7 * 3600).date()
    out = []
    for y in (today.year - 1, today.year, today.year + 1):
        if "solar" in f:
            start = _dt.date(y, *f["solar"])
        else:
            start = amlich.to_solar(f["lunar"][1], f["lunar"][0], y)
        if not start:
            continue
        if f.get("end_before_tet"):
            end = amlich.tet(y + 1) - _dt.timedelta(days=1)
        elif f.get("until"):
            m, dd = f["until"]
            if dd >= 29:  # "hết tháng": tháng âm có 29 hoặc 30 ngày → ngày trước mùng 1 tháng sau
                end = amlich.to_solar(1, m + 1, y) - _dt.timedelta(days=1)
            else:
                end = amlich.to_solar(dd, m, y)
        else:
            end = start + _dt.timedelta(days=f.get("days", 1) - 1)
        st, en = _ts_vn(start, f.get("hour", 7)), _ts_vn(end, 21)
        if en > t and st <= t + AHEAD_DAYS * 86400:
            out.append((st, en, y))
    return out


def _body(f):
    paras = list(f["body"])
    if f.get("tips", f["category"] == "Lễ hội" and f.get("lunar", (0,))[0] in (1, 3, 4)):
        paras.append(_TIPS)
    if f.get("note", "lunar" in f):
        paras.append(_NOTE)
    return "\n\n".join(paras)


def run_calendar(src, t=None):
    """Đăng các lễ hội sắp tới chưa có (khoá raw 'cal:<key>:<năm>'). Không tốn AI."""
    import x24_events_auto as A
    import hn_wards
    t = now() if t is None else t
    posted = []
    plist = places()
    for f in FESTIVALS:
        for st, en, y in occurrences(f, t):
            fp = f"cal:{f['key']}:{y}"
            if q("SELECT 1 FROM x24_event_raw WHERE fp=?", (fp,), one=True):
                continue
            e = {"title": f["title"], "place": f["place"], "address": f["address"]}
            p = find_poi(f["poi"], plist)
            lat, lng = (p["lat"], p["lng"]) if p and p["lat"] is not None else A.geocode_addr(f["address"], f["place"])
            area = hn_wards.from_point(lat, lng) or hn_wards.from_address(f["address"]) or ""
            img = poi_image(p) if p else ""
            dk = A.dedup_key(f["title"], st)
            dup = A.find_dup({"title": f["title"], "starts_at": st, "place": f["place"]})
            link = f"/?poi={p['id']}&src=go" if p else ""
            rid = ex("INSERT INTO x24_event_raw(source_id,url,fp,raw,status,created_at,done_at) VALUES(?,?,?,?,'done',?,?)",
                     (src["id"], link or f"amlich:{f['key']}", fp, json.dumps({"calendar": f["key"], "images": p["images"] if p else []},
                                                                            ensure_ascii=False), t, t))
            if dup:
                ex("UPDATE x24_event_raw SET status='dup', event_id=?, note='trùng sự kiện đã có' WHERE id=?", (dup, rid))
                continue
            eid = ex("INSERT INTO x24_events(title,summary,body,place,address,lat,lng,building,image_url,url,organizer,starts_at,ends_at,"
                     "checkin,status,created_by,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,'',?,?,?,?,?,0,'published','auto',?,?,'auto')",
                     (f["title"], f["summary"], _body(f), f["place"], f["address"], lat, lng, img, "", "", st, en, t, t))
            tags = [f["category"]] + [x for x in f["tags"] if x != f["category"]]
            ex("INSERT INTO x24_event_meta(event_id,source_id,source_name,source_url,category,tags,area,price_text,price_min,is_free,dedup,ai_note,created_at) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (eid, src["id"], src["name"], "", f["category"], json.dumps(tags, ensure_ascii=False), area, "", None, 0, dk,
                "calendar img4", t))
            ex("UPDATE x24_event_raw SET event_id=? WHERE id=?", (eid, rid))
            posted.append(eid)
    ex("UPDATE x24_event_sources SET last_run=?, last_ok=?, last_error='', n_found=n_found+?, n_posted=n_posted+? WHERE id=?",
       (t, t, len(posted), len(posted), src["id"]))
    return {"source": src["name"], "new": len(posted), "events": posted}
