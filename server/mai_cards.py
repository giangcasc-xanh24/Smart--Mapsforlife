"""Thẻ gợi ý của Mai (foodtour…): khi khách hỏi chung chung kiểu "tư vấn foodtour Hà Nội", Mai không trả lời một đoạn
chữ dài mà hiện vài thẻ infographic ngắn gọn, mỗi thẻ có ảnh món ăn, giờ đi, khu vực, chi phí và các điểm dừng. Khách
chọn một thẻ, Mai mới phát triển lịch trình chi tiết theo thẻ đó.

- Thẻ lưu trong settings.mai_cards (không cần bảng mới). Chưa lưu lần nào → dùng bộ thẻ mẫu DEFAULT_CARDS, soạn từ
  tài liệu "cam_nang_huan_luyen_ai_am_thuc_ha_noi.pdf" đã nạp cho Mai.
- Ảnh chỉ lấy từ nguồn hợp lệ: ảnh tự tải lên, hoặc ảnh Wikimedia Commons có giấy phép tự do (CC0, phạm vi công cộng,
  CC BY, CC BY-SA). Ảnh Commons được tải về và lưu trong kho của mình (/uploads/mai-cards/…), luôn hiện tên tác giả và
  giấy phép kèm liên kết nguồn. Không dùng ảnh lấy bừa trên mạng.
- Hiện thẻ không gọi AI (miễn phí). Chỉ khi khách chọn thẻ, Mai mới gọi AI để viết lịch trình chi tiết.
"""
import json
import re
import time
import urllib.parse
import urllib.request
import uuid

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import get_setting, set_setting

mc = Blueprint("mai_cards", __name__)

KEY = "mai_cards"
UA = "Xanh24Bot/1.0 (https://xanh24.com; licensed images for Mai assistant)"
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
# Máy chủ chỉ tải ảnh từ các nguồn này (chống tải URL tuỳ ý)
IMG_HOSTS = ("upload.wikimedia.org", "live.staticflickr.com", "api.openverse.org")
PICK = "Chọn hành trình: "
PICK_EN = "Choose tour: "
# Giấy phép cho phép dùng lại kể cả thương mại, chỉ cần ghi công (BY) hoặc chia sẻ tương tự (SA)
LIC_OK = re.compile(r"^(cc0|public domain|pd\b.*|cc[ -]by(-sa)?[ -]?\d(\.\d)?.*|cc[ -]by(-sa)?)$", re.I)
LIC_BAD = re.compile(r"\b(nc|nd)\b|noncommercial|noderiv|fair use", re.I)

# Hỏi chung chung về ăn uống / foodtour → hiện thẻ. Hỏi cụ thể (tên quán, món, địa chỉ) → Mai trả lời bình thường.
ASK = ["food tour", "foodtour", "tour am thuc", "hanh trinh am thuc", "am thuc ha noi", "an gi", "nen an", "mon ngon",
       "goi y an", "di an o dau", "an uong o ha noi", "an o dau", "dac san ha noi", "kham pha am thuc", "tu van an",
       "what to eat", "food in hanoi", "hanoi food", "street food", "food tours"]
# Trên kiosk toà nhà, "quán ăn ở đâu", "ăn gì" thường là hỏi chỗ ăn quanh toà nhà → chỉ hiện thẻ khi hỏi rõ về foodtour / ẩm thực Hà Nội
ASK_KIOSK = ["food tour", "foodtour", "tour am thuc", "hanh trinh am thuc", "am thuc ha noi", "mon ngon ha noi", "dac san ha noi",
             "kham pha am thuc", "an gi o ha noi", "nen an gi o ha noi", "hanoi food", "food in hanoi", "street food", "food tours"]
NEAR = ["gan day", "gan toa nha", "quanh day", "quanh toa nha", "trong toa nha", "near here", "nearby"]

DEFAULT_CARDS = [
    {"id": "sang-pho-co", "topic": "food", "emoji": "🍜", "title": "Sáng phở & cà phê trứng phố cổ",
     "title_en": "Old Quarter pho & egg coffee morning",
     "tagline": "Bát phở di sản trước 8 giờ, xôi xéo rồi cà phê trứng nơi món này ra đời.",
     "time": "6:30–10:00", "area": "Hoàn Kiếm", "price": "~150.000đ/người",
     "stops": [{"name": "Phở Gia Truyền Bát Đàn", "note": "49 Bát Đàn · Bib Gourmand · đi trước 8h, chỉ nhận tiền mặt"},
               {"name": "Xôi Yến", "note": "35B Nguyễn Hữu Huân · xôi xéo thập cẩm"},
               {"name": "Café Giảng", "note": "39 Nguyễn Hữu Huân · cà phê trứng từ 1946"}],
     "img_query": "Phở bò Hà Nội", "active": True},
    {"id": "trua-bun-cha-cha-ca", "topic": "food", "emoji": "🥢", "title": "Trưa bún chả & chả cá di sản",
     "title_en": "Heritage bun cha & cha ca lunch",
     "tagline": "Bún chả than hoa kiểu Hà Nội rồi chả cá Thăng Long chính gốc, kết thúc bằng cà phê nhìn Hồ Gươm.",
     "time": "11:00–14:30", "area": "Hoàn Kiếm", "price": "~300.000đ/người",
     "stops": [{"name": "Bún Chả Đắc Kim", "note": "1 Hàng Mành · Michelin Selected · suất đầy đặn"},
               {"name": "Chả Cá Thăng Long", "note": "6B Đường Thành · bản chính gốc, mở 10h–14h30"},
               {"name": "Cafe Đinh", "note": "13 Đinh Tiên Hoàng · cà phê trứng ngắm Hồ Gươm"}],
     "img_query": "Bún chả Hà Nội", "active": True},
    {"id": "chieu-an-vat", "topic": "food", "emoji": "🥗", "title": "Chiều ăn vặt quanh Nhà Thờ Lớn",
     "title_en": "Afternoon street snacks by St Joseph's",
     "tagline": "Nộm bò khô 80 năm, nem chua nướng trong ngõ nhỏ và bánh mì Hàng Cá. Đi bộ là tới.",
     "time": "14:00–18:00", "area": "Hoàn Kiếm", "price": "~150.000đ/người",
     "stops": [{"name": "Nộm Bò Khô Long Vi Dung", "note": "23 Hồ Hoàn Kiếm · ghế nhựa vỉa hè"},
               {"name": "Nem Chua Nướng Cô Phượng", "note": "10 Ấu Triệu · mở từ 13h30"},
               {"name": "Bánh Mì 25", "note": "25 Hàng Cá · có thực đơn chay"}],
     "img_query": "Bánh mì Việt Nam", "active": True},
    {"id": "toi-sen-tay-ho", "topic": "food", "emoji": "🌅", "title": "Tối buffet ven Hồ Tây",
     "title_en": "West Lake buffet evening",
     "tagline": "Hơn 200 món Việt trong quần thể 12.000 m² bên Hồ Tây. Hợp đi gia đình, đi nhóm.",
     "time": "18:00–22:00", "area": "Tây Hồ", "price": "390–510.000đ/người",
     "stops": [{"name": "Dạo Hồ Tây lúc hoàng hôn", "note": "đường Thanh Niên, Lạc Long Quân"},
               {"name": "Khu Văn Hóa Ẩm Thực Sen Tây Hồ", "note": "614 Lạc Long Quân · 18h–22h · nên đặt bàn trước"}],
     "img_query": "Hồ Tây Hà Nội hoàng hôn", "active": True},
    {"id": "dem-pho-co", "topic": "food", "emoji": "🌙", "title": "Đêm phố cổ & ăn khuya",
     "title_en": "Old Quarter night & late eats",
     "tagline": "Phố bia Tạ Hiện cuối tuần, xôi Yến mở tới nửa đêm, phở đêm bên đường tàu.",
     "time": "20:00–24:00", "area": "Hoàn Kiếm", "price": "~200.000đ/người",
     "stops": [{"name": "Phố bia Tạ Hiện, Lương Ngọc Quyến", "note": "sôi động nhất tối thứ Sáu đến Chủ nhật"},
               {"name": "Xôi Yến", "note": "35B Nguyễn Hữu Huân · mở đến 12h đêm"},
               {"name": "Phở Đường Tàu", "note": "03 Trần Phú · 18h–4h sáng · 35–45.000đ"}],
     "img_query": "Tạ Hiện Hà Nội ban đêm", "active": True},
]


def cards(active_only=False, topic=None):
    try:
        cs = get_setting(KEY, None)
    except Exception:
        cs = None
    if not isinstance(cs, list):
        cs = [dict(c) for c in DEFAULT_CARDS]
    out = [c for c in cs if isinstance(c, dict) and c.get("id") and c.get("title")]
    if active_only:
        out = [c for c in out if c.get("active", True)]
    if topic:
        out = [c for c in out if (c.get("topic") or "food") == topic]
    return out


def public(c, lang="vi"):
    """Phần gửi cho trình duyệt khách (không lộ img_query, ghi chú nội bộ)."""
    title = c.get("title_en") if lang == "en" and c.get("title_en") else c["title"]
    return {"id": c["id"], "emoji": c.get("emoji") or "", "title": title, "tagline": c.get("tagline") or "",
            "time": c.get("time") or "", "area": c.get("area") or "", "price": c.get("price") or "",
            "stops": [{"name": str(s.get("name") or ""), "note": str(s.get("note") or "")} for s in c.get("stops") or []
                      if isinstance(s, dict) and s.get("name")][:6],
            "image": c.get("image") or "", "thumb": c.get("thumb") or c.get("image") or "",
            "credit": c.get("credit") or None,
            "pick": (PICK_EN if lang == "en" else PICK) + title}


def wants_cards(question, kiosk=False):
    """Câu hỏi chung chung về ăn uống / foodtour?"""
    import sb_mai
    n = " " + sb_mai.norm(question) + " "
    if any((" " + k + " ") in n for k in NEAR):
        return False  # "ăn gì gần đây" → Mai trả lời theo vị trí, không đưa foodtour
    return any((" " + k + " ") in n for k in (ASK_KIOSK if kiosk else ASK))


def picked(question, lang="vi"):
    """Khách bấm "Chọn hành trình: …" → thẻ tương ứng (hoặc None)."""
    import sb_mai
    qn = sb_mai.norm(question)
    for pre in (PICK, PICK_EN):
        pn = sb_mai.norm(pre)
        if qn.startswith(pn):
            rest = qn[len(pn):].strip()
            for c in cards(active_only=True):
                if rest in (sb_mai.norm(c["title"]), sb_mai.norm(c.get("title_en") or "")):
                    return c
    return None


def offer(question, lang="vi", kiosk=False):
    """Hiện thẻ thay cho câu trả lời chữ. Trả None nếu không phải câu hỏi chung về ẩm thực hoặc chưa có thẻ."""
    if not wants_cards(question, kiosk):
        return None
    cs = cards(active_only=True, topic="food")
    if len(cs) < 2:
        return None
    text = ("Mai có vài hành trình ăn uống ở Hà Nội cho bạn. Bạn chọn một thẻ, Mai sẽ lên lịch chi tiết từng điểm nhé:"
            if lang != "en" else "Here are a few Hanoi food tours. Pick one and Mai will plan it stop by stop:")
    return {"kind": "answer", "text": text, "links": [], "intent": "foodtour", "model": "the", "cards": [public(c, lang) for c in cs]}


def clean_text(raw, limit=1400):
    """Lịch trình chi tiết: giữ xuống dòng giữa các điểm, gọn khoảng trắng."""
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", str(raw or ""))).strip()[:limit]


def tour_ctx(c):
    """Ngữ cảnh cho AI khi khách đã chọn một thẻ."""
    stops = "\n".join(f"  {i + 1}. {s.get('name')}: {s.get('note') or ''}" for i, s in enumerate(c.get("stops") or []))
    return (f"\nKHÁCH VỪA CHỌN HÀNH TRÌNH \"{c['title']}\" ({c.get('time') or ''}, {c.get('area') or ''}, {c.get('price') or ''}). "
            f"{c.get('tagline') or ''}\nCác điểm dừng:\n{stops}\n"
            "Hãy phát triển hành trình này thành lịch trình chi tiết, mỗi điểm một dòng bắt đầu bằng giờ gợi ý "
            "(vd \"7:00 · Phở Bát Đàn: …\"), nêu món nên gọi, giá tham khảo, mẹo nhỏ (xếp hàng, tiền mặt, đi bộ bao xa). "
            "Dùng đúng dữ liệu đã có, không bịa quán mới. Kết thúc bằng một câu hỏi ngắn xem khách muốn điều chỉnh gì. "
            "Trường text được phép tới 1200 ký tự và dùng \\n để xuống dòng giữa các điểm.")


# ------------------------------------------------------------------ ảnh có giấy phép (Wikimedia Commons)
def _strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(html or ""))).strip()


def _get_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def license_ok(name):
    name = (name or "").strip()
    return bool(name) and not LIC_BAD.search(name) and bool(LIC_OK.match(name))


def search_images(query, limit=12):
    """Tìm ảnh có giấy phép tự do cho phép dùng thương mại: Wikimedia Commons trước, thiếu thì thêm Openverse
    (kho ảnh Creative Commons gồm Flickr, Wikimedia…). Một nguồn lỗi vẫn dùng nguồn còn lại."""
    out, errs = [], []
    for fn in (_search_commons, _search_openverse):
        if len(out) >= limit:
            break
        try:
            seen = {x["url"] for x in out}
            out += [x for x in fn(query, limit - len(out)) if x["url"] not in seen]
        except Exception as e:
            errs.append(f"{fn.__name__}: {type(e).__name__}")
            print(f"  (mai cards: {fn.__name__} lỗi: {type(e).__name__}: {e})")
    if not out and errs:
        raise RuntimeError("Không kết nối được nguồn ảnh (" + ", ".join(errs) + ")")
    return out[:limit]


def _ov_license(code, ver):
    code = (code or "").lower()
    if code == "cc0":
        return "CC0"
    if code == "pdm":
        return "Public domain"
    return ("CC " + code.upper() + (" " + ver if ver else "")).strip()


def _search_openverse(query, limit=12):
    p = {"q": query, "license_type": "commercial", "page_size": "20", "mature": "false"}
    j = _get_json(OPENVERSE + "?" + urllib.parse.urlencode(p))
    out = []
    for r in j.get("results") or []:
        lic = _ov_license(r.get("license"), r.get("license_version"))
        url = r.get("url") or ""
        if not license_ok(lic) or (urllib.parse.urlparse(url).hostname or "") not in IMG_HOSTS:
            continue
        if (r.get("width") or 0) and r["width"] < 640:
            continue
        out.append({"title": _strip(r.get("title"))[:120], "thumb": r.get("thumbnail") or url, "url": url,
                    "author": _strip(r.get("creator"))[:120] or "Không rõ tác giả", "license": lic,
                    "license_url": r.get("license_url") or "", "page": r.get("foreign_landing_url") or "",
                    "source": "Openverse"})
        if len(out) >= limit:
            break
    return out


def _search_commons(query, limit=12):
    p = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrlimit": "30",
         "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size",
         "iiurlwidth": "1200", "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl|Credit|ObjectName"}
    j = _get_json(COMMONS + "?" + urllib.parse.urlencode(p))
    pages = sorted(((j.get("query") or {}).get("pages") or {}).values(), key=lambda x: x.get("index", 0))
    out = []
    for pg in pages:
        ii = (pg.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = _strip((md.get("LicenseShortName") or {}).get("value"))
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp") or not license_ok(lic):
            continue
        if (ii.get("width") or 0) < 640:
            continue
        out.append({"title": _strip((md.get("ObjectName") or {}).get("value")) or pg.get("title", "").replace("File:", ""),
                    "thumb": ii.get("thumburl") or ii.get("url"), "url": ii.get("thumburl") or ii.get("url"),
                    "author": _strip((md.get("Artist") or {}).get("value"))[:120] or "Không rõ tác giả",
                    "license": lic, "license_url": (md.get("LicenseUrl") or {}).get("value") or "",
                    "page": ii.get("descriptionurl") or "", "source": "Wikimedia Commons"})
        if len(out) >= limit:
            break
    return out


def _fetch_image(url):
    host = urllib.parse.urlparse(url).hostname or ""
    if urllib.parse.urlparse(url).scheme != "https" or host not in IMG_HOSTS:
        raise ValueError("Chỉ nhận ảnh từ Wikimedia Commons / Openverse")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read(12 * 1024 * 1024 + 1)
    if len(data) > 12 * 1024 * 1024:
        raise ValueError("Ảnh quá lớn")
    return data


def _save_img(data):
    import media
    return media.save_image_bytes(data, sub="mai-cards")


def _put_image(cs, cid, saved, credit):
    for c in cs:
        if c["id"] == cid:
            c["image"], c["thumb"], c["credit"] = saved["url"], saved.get("thumb") or saved["url"], credit
            return c
    return None


def autofill(cs):
    """Thẻ chưa có ảnh → lấy ảnh Commons hợp lệ đầu tiên theo img_query (hoặc tên thẻ)."""
    done, errs = 0, []
    for c in cs:
        if c.get("image"):
            continue
        try:
            found = search_images(c.get("img_query") or c["title"], limit=1)
            if not found:
                errs.append(f"{c['title']}: không tìm thấy ảnh có giấy phép phù hợp")
                continue
            f = found[0]
            saved = _save_img(_fetch_image(f["url"]))
            _put_image(cs, c["id"], saved, {k: f[k] for k in ("author", "license", "license_url", "page")})
            done += 1
        except Exception as e:
            errs.append(f"{c['title']}: {type(e).__name__}: {e}"[:200])
    return done, errs


# ------------------------------------------------------------------ API quản trị
def _uname():
    u = g.user
    try:
        return u["full_name"] or u["username"]
    except (KeyError, IndexError, TypeError):
        return "Xanh24"


def _need():
    import sb_mai
    if "review" not in sb_mai.perms_of(g.user):
        return jsonify(error="Bạn chưa được phân quyền cho Kho dữ liệu trợ lý. Liên hệ admin S0."), 403
    return None


def _clean(c):
    s = lambda k, n=200: re.sub(r"\s+", " ", str(c.get(k) or "")).strip()[:n]
    stops = []
    for x in c.get("stops") or []:
        if isinstance(x, dict) and str(x.get("name") or "").strip():
            stops.append({"name": str(x["name"]).strip()[:80], "note": str(x.get("note") or "").strip()[:160]})
    cid = re.sub(r"[^a-z0-9-]", "", str(c.get("id") or "").lower())[:40] or uuid.uuid4().hex[:10]
    out = {"id": cid, "topic": s("topic", 20) or "food", "emoji": s("emoji", 8), "title": s("title", 80),
           "title_en": s("title_en", 80), "tagline": s("tagline", 220), "time": s("time", 30), "area": s("area", 40),
           "price": s("price", 40), "stops": stops[:6], "img_query": s("img_query", 80), "active": bool(c.get("active", True)),
           "image": s("image", 300), "thumb": s("thumb", 300)}
    cr = c.get("credit")
    if isinstance(cr, dict):
        out["credit"] = {k: str(cr.get(k) or "")[:200] for k in ("author", "license", "license_url", "page")}
    if out["image"] and not out["image"].startswith("/uploads/"):
        out["image"] = out["thumb"] = ""  # chỉ ảnh trong kho của mình
        out.pop("credit", None)
    return out


@mc.route("/api/admin/mai/cards")
@require()
def admin_list():
    err = _need()
    if err:
        return err
    return jsonify(items=cards(), default=not isinstance(get_setting(KEY, None), list))


@mc.route("/api/admin/mai/cards", methods=["PUT"])
@require()
def admin_save():
    err = _need()
    if err:
        return err
    items = (request.get_json(silent=True) or {}).get("items")
    if not isinstance(items, list) or len(items) > 30:
        return jsonify(error="Danh sách thẻ không hợp lệ"), 400
    cs = [_clean(c) for c in items if isinstance(c, dict)]
    if any(not c["title"] for c in cs):
        return jsonify(error="Thẻ nào cũng cần tiêu đề"), 400
    ids = [c["id"] for c in cs]
    if len(set(ids)) != len(ids):
        return jsonify(error="Trùng mã thẻ"), 400
    set_setting(KEY, cs)
    audit("mai.cards", "settings", KEY, {"n": len(cs)})
    return jsonify(ok=True, items=cs)


@mc.route("/api/admin/mai/cards/images")
@require()
def admin_images():
    err = _need()
    if err:
        return err
    qy = (request.args.get("q") or "").strip()[:100]
    if not qy:
        return jsonify(items=[])
    try:
        return jsonify(items=search_images(qy))
    except Exception as e:
        return jsonify(error=f"Không tìm được ảnh: {type(e).__name__}"), 502


@mc.route("/api/admin/mai/cards/<cid>/image", methods=["POST"])
@require()
def admin_image(cid):
    """Gắn ảnh cho thẻ: tệp tự tải lên (multipart 'file'), hoặc ảnh Commons đã chọn (JSON url/author/license…)."""
    err = _need()
    if err:
        return err
    cs = cards()
    if not any(c["id"] == cid for c in cs):
        return jsonify(error="Không tìm thấy thẻ"), 404
    try:
        f = request.files.get("file")
        if f:
            data = f.read(12 * 1024 * 1024 + 1)
            if len(data) > 12 * 1024 * 1024:
                return jsonify(error="Ảnh quá lớn (tối đa 12 MB)"), 400
            credit = {"author": (request.form.get("author") or _uname())[:120],
                      "license": (request.form.get("license") or "Ảnh của Xanh24")[:80], "license_url": "", "page": ""}
            saved = _save_img(data)
        else:
            d = request.get_json(silent=True) or {}
            if not license_ok(d.get("license")):
                return jsonify(error="Ảnh này không có giấy phép tự do phù hợp"), 400
            saved = _save_img(_fetch_image(str(d.get("url") or "")))
            credit = {k: str(d.get(k) or "")[:200] for k in ("author", "license", "license_url", "page")}
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=f"Không lưu được ảnh: {type(e).__name__}"), 502
    c = _put_image(cs, cid, saved, credit)
    set_setting(KEY, cs)
    audit("mai.cards.image", "settings", KEY, {"id": cid, "license": credit.get("license")})
    return jsonify(ok=True, card=c)


@mc.route("/api/admin/mai/cards/autoimg", methods=["POST"])
@require()
def admin_autoimg():
    err = _need()
    if err:
        return err
    cs = cards()
    t0 = time.time()
    done, errs = autofill(cs)
    set_setting(KEY, cs)
    audit("mai.cards.autoimg", "settings", KEY, {"done": done, "errors": len(errs), "sec": round(time.time() - t0, 1)})
    return jsonify(ok=True, done=done, errors=errs, items=cs)
