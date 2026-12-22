"""Kiosk trường học (campus) trên nền Xanh24 Go! SB: phần riêng của hồ sơ có "kind": "campus" (trường đầu tiên: dong-do).

Tách riêng khỏi server/sb.py để nâng cấp kiosk trường không đụng tới kiosk toà nhà văn phòng:
- Nội dung từng trường: server/sb_data/buildings/<slug>.json (khoá "campus") và server/sb_data/knowledge/<slug>.json.
- Giao diện: web/sb/skins/campus/ (skin.css, skin.js), máy chủ chèn vào trang /sb/kiosk/ khi hồ sơ có "skin": "campus".
- Mục tiêu là dẫn sinh viên về xanh24.com và trợ lý Mai. Không nối CSDL của trường, không thu họ tên hay mã sinh viên ở kiosk.

Link ngắn /c/<slug>/<khoá>: mã QR trên kiosk trỏ vào đây rồi chuyển tới trang đích, nên đổi đích không phải đổi mã QR đã in.
"""
import math
import threading
import time
import unicodedata
from urllib.parse import quote, urlencode

from flask import Blueprint, jsonify, redirect, request

from db import now, q

campus = Blueprint("sb_campus", __name__)

NEAR_M = 2000
NEAR_LIMIT = {"food": 24, "cafe": 18, "fun": 10, "health": 8}
NEAR_TTL = 600
GEO_TTL = 45 * 60  # phiên mở từ kiosk: trong 45 phút đầu coi khách vẫn ở trường khi điện thoại chưa cho vị trí
_near, _lock = {}, threading.Lock()


def is_campus(b):
    return bool(b) and b.get("kind") == "campus"


def _conf(b):
    return (b or {}).get("campus") or {}


def _base():
    import sb
    return sb._public_base()


def _qr(url):
    try:
        import go_qr
        return go_qr.encode(url)
    except Exception as e:
        print(f"  (campus: không tạo được QR: {type(e).__name__})")
        return None


# ------------------------------------------------------------------ link ngắn
def target(b, key, lang="vi"):
    """Đường dẫn đích của một link ngắn (nội bộ xanh24.com), kèm utm để đếm lượt quét. None nếu không có khoá này."""
    x = (_conf(b).get("links") or {}).get(key)
    if not x:
        return None
    utm = {"utm_source": "kiosk", "utm_medium": "qr", "utm_campaign": b["slug"], "utm_content": key}
    for p in ("q", "p"):  # q: Mai trả lời ngay; p: điền sẵn, sinh viên viết tiếp
        if x.get(p):
            text = x.get(p + "_en") if lang == "en" and x.get(p + "_en") else x[p]
            return f"/guest/?{p}={quote(text)}&{urlencode(utm)}"
    to = str(x.get("to") or "/")
    if not to.startswith("/") or to.startswith("//"):  # chỉ chuyển trong xanh24.com
        return None
    return to + ("&" if "?" in to else "?") + urlencode(utm)


@campus.route("/c/<slug>/<key>")
def short(slug, key):
    import sb
    b = sb.building(slug)[0] if sb.SLUG_RE.match(slug) else None
    to = target(b, key, "en" if request.args.get("l") == "en" else "vi") if is_campus(b) else None
    if not to and is_campus(b) and key.startswith("tin-"):
        import campus_news
        to = campus_news.target(b, key)
    resp = redirect(to or "/")
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ------------------------------------------------------------------ gói dữ liệu kiosk
def bundle(b):
    c, base = _conf(b), f"{_base()}/c/{b['slug']}/"
    links = {}
    for k, x in (c.get("links") or {}).items():
        links[k] = {"qr": _qr(base + k)}
        if x.get("q_en") or x.get("p_en"):
            links[k]["qr_en"] = _qr(base + k + "?l=en")
    try:
        import tui_xu
        xu = tui_xu.enabled()
    except Exception:
        xu = False
    import campus_news
    return {"links": links, "xu": xu, "news": campus_news.public(b), **{k: c.get(k) or [] for k in ("prompts", "learn", "explore", "contacts")},
            "sites": [dict(s, qr=_qr(s["url"])) for s in c.get("sites") or [] if str(s.get("url") or "").startswith("https://")]}


def _norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def place_kind(category, tags):
    """Nhóm địa điểm trên kiosk: ăn, cà phê, đi chơi, y tế. None = không hiện."""
    if category == "an-uong":
        first = _norm(tags).split(",")[0].strip()
        return "cafe" if any(w in first for w in ("ca phe", "tra sua", "kem")) else "food"
    return {"y-te": "health", "du-lich": "fun", "di-tich": "fun", "cong-vien": "fun", "mua-sam": "fun"}.get(category)


def nearby(b):
    """Địa điểm thật quanh trường trên bản đồ xanh24.com, gần trước, có QR chỉ đường. Lỗi CSDL → ném ra ngoài."""
    slug = b["slug"]
    c = _near.get(slug)
    if c and time.time() - c[0] < NEAR_TTL:
        return c[1]
    import sb_mai
    lat, lng = float(b["lat"]), float(b["lng"])
    dlat = NEAR_M / 111000
    dlng = dlat / math.cos(math.radians(lat))
    out, count = [], {}
    rows = q("SELECT * FROM pois WHERE status='published' AND lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?",
             (lat - dlat, lat + dlat, lng - dlng, lng + dlng))
    cards = [(r, sb_mai._place_card(r, b)) for r in rows]
    for r, p in sorted(cards, key=lambda x: x[1]["distance"]):
        k = place_kind(r["category"], r["tags"])
        if not k or p["distance"] > NEAR_M or count.get(k, 0) >= NEAR_LIMIT[k] or _norm(p["name"]).strip() in ("can tin", "cang tin"):
            continue
        count[k] = count.get(k, 0) + 1
        tags = [t.strip() for t in str(r["tags"] or "").split(",") if t.strip()]
        out.append({k2: p[k2] for k2 in ("id", "name", "address", "hours", "phone", "distance", "walk_min")}
                   | {"kind": k, "tag": tags[-1] if tags else "", "qr": _qr(p["map_url"])})
    with _lock:
        _near[slug] = (time.time(), out)
    return out


@campus.route("/api/public/sb/<slug>/nearby")
def public_nearby(slug):
    import sb
    b = sb.building(slug)[0] if sb.SLUG_RE.match(slug) else None
    if not is_campus(b):
        return jsonify(ok=False, error="Không có trường này"), 404
    try:
        items = nearby(b)
    except Exception as e:
        print(f"  (campus: không đọc được địa điểm quanh {slug}: {type(e).__name__}: {e})")
        return jsonify(ok=False, error="Chưa đọc được địa điểm"), 503
    resp = jsonify(ok=True, items=items)
    resp.headers["Cache-Control"] = f"public, max-age={NEAR_TTL}"
    return resp


# ------------------------------------------------------------------ Mai
def faq(b):
    """Câu trả lời khi mất mạng, thay cho bộ câu của toà nhà văn phòng (gửi xe, tầng 13, đặt quảng cáo…)."""
    out = []
    if (b.get("lifts") or {}).get("note"):
        out.append({"k": ["thang may", "len tang"], "a": b["lifts"]["note"]})
    return out + [x for x in b.get("faq") or [] if isinstance(x, dict) and x.get("a")]


def brief(b):
    import campus_news
    return (f"Trường: {b.get('name')} ({b.get('alt_name') or ''}), địa chỉ {b.get('address')}. Giới thiệu: {b.get('intro') or ''} "
            "Người hỏi chủ yếu là sinh viên." + campus_news.brief(b))


RULES = """

ĐIỂM ĐẶT NÀY LÀ TRƯỜNG ĐẠI HỌC, không phải toà nhà văn phòng. Các quy tắc sau thay cho quy tắc trên khi khác nhau:
A. Bạn là Mai, trợ lý Xanh24 Go! đồng hành cùng sinh viên. Xưng "Mai", gọi khách là "bạn", giọng trẻ trung, gần gũi, không suồng sã.
B. Việc chính: giúp sinh viên dùng tiện ích Xanh24 Go! (ăn uống, cà phê quanh trường, sự kiện và phim ở Hà Nội, khám phá thành phố,
   chỉ đường, học và soạn văn bản cùng Mai trên điện thoại).
C. Điểm, lịch học, lịch thi, học phí, tín chỉ, hồ sơ sinh viên: bạn KHÔNG có và không xem được. Nói thẳng điều đó, chỉ về giáo vụ khoa
   hoặc tổng đài của trường trong DỮ LIỆU, không đoán. Không nhận xét về chất lượng trường, giảng viên.
D. Khách muốn luyện tiếng Anh, viết CV, soạn email, tóm tắt, lên lịch ôn thi, dàn ý: kind = "general", nhận lời vui vẻ trong một câu và mời
   quét mã QR cạnh Mai để làm tiếp trên điện thoại. Không viết dài trên kiosk, không hỏi họ tên, mã sinh viên hay số điện thoại.
E. Hỏi ăn uống, cà phê: gợi ý ĐỊA ĐIỂM NGOÀI TOÀ NHÀ gần nhất kèm số phút đi bộ, đưa id vào "places". Không tự nói giá khi dữ liệu không có.
   Không gợi ý quán bar, rượu bia, thuốc lá, cờ bạc."""


def rules(b):
    return RULES if is_campus(b) else ""


def _of(slug):
    try:
        import sb
        return sb.building(slug)[0]
    except Exception:
        return None


def is_campus_slug(slug):
    return bool(slug) and is_campus(_of(slug))


def suggested(slug, lang="vi"):
    """Câu gợi ý trên điện thoại sau khi quét QR ở kiosk trường."""
    c = _conf(_of(slug))
    en = lang == "en"
    ask = [x.get("q_en") if en else x.get("q") for k in ("tieng-anh", "cv", "on-thi") for x in [(c.get("links") or {}).get(k) or {}]]
    return [x for x in [(p.get("en") if en else p.get("vi")) for p in c.get("prompts") or []] + ask if x]


def default_geo(r):
    """Vị trí tạm cho phiên vừa quét từ kiosk trường khi điện thoại chưa cho vị trí: toạ độ trường, trong 45 phút đầu."""
    if r["source"] != "kiosk" or (r["created_at"] or 0) < now() - GEO_TTL:
        return None
    b = _of(r["building"])
    return [b["lat"], b["lng"]] if is_campus(b) and b.get("lat") and b.get("lng") else None
