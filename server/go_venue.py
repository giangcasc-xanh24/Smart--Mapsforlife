"""Màn hình toà nhà (Smart Building) trong cổng đối tác Go!: danh sách màn, luật nội dung riêng.

Màn toà nhà văn phòng chỉ nhận quảng cáo doanh nghiệp: mẫu "cá nhân" (tỏ tình, sinh nhật, cầu hôn, lời chúc...)
không được đặt lên màn toà nhà. Ảnh/thiết kế riêng của khách vẫn được vì luôn qua duyệt tay.
"""
import json
import os
import threading

PERSONAL_DB_TAGS = {"tinh", "sn", "sang"}  # mẫu động do studio sinh (partner.go_templates) chỉ có tag
WEB_CODE = "WEB"                           # Nền tảng Xanh24 Go! (server/web_ads.py): cũng chỉ nhận quảng cáo doanh nghiệp
DB_TPL_OFFSET = 50000                      # app gán id = 50000 + go_templates.id
_lock = threading.Lock()
_types = {"path": None, "mtime": None, "map": {}, "tpl": {}}


def building_screens():
    """{mã màn: thông tin} cho mọi màn khai báo trong hồ sơ toà nhà SB."""
    try:
        from sb import buildings
        blds = buildings()
    except Exception:
        return {}
    out = {}
    for slug, b in blds.items():
        for s in b.get("screens") or []:
            code = str(s.get("code") or "").strip()
            if code:
                out[code] = {"code": code, "building": slug, "building_name": b.get("name") or slug, "place": s.get("place") or "",
                             "name": s.get("name") or code, "address": b.get("address") or "", "lat": b.get("lat"), "lng": b.get("lng"),
                             "partner_ads": b.get("partner_ads", True) is not False}
    return out


def builtin_types(app_html):
    """{tid: 'me'|'biz'} đọc từ khối DATA trong web/go/app.html (nguồn duy nhất của mẫu dựng sẵn). Đọc lại khi file đổi."""
    return _load(app_html)["map"]


TPL_KEYS = ("name", "type", "bg", "col", "emoji", "head", "sub", "ratio")


def builtin_templates(app_html):
    """{tid: {name, type, bg, col, emoji, head, sub}}: đủ để vẽ thẻ quảng cáo nhỏ trên web (server/web_ads.py)."""
    return _load(app_html)["tpl"]


def _load(app_html):
    try:
        mt = os.path.getmtime(app_html)
    except OSError:
        return {"map": {}, "tpl": {}}
    with _lock:
        if _types["path"] == app_html and _types["mtime"] == mt:
            return _types
        m, tpl = {}, {}
        try:
            with open(app_html, encoding="utf-8") as f:
                s = f.read()
            i = s.find("let DATA=")
            if i >= 0:
                data, _ = json.JSONDecoder().raw_decode(s, i + len("let DATA="))
                m = {int(t["id"]): t.get("type") for t in data.get("templates") or [] if "id" in t}
                tpl = {int(t["id"]): {k: t.get(k) for k in TPL_KEYS if t.get(k) not in (None, "None")}
                       for t in data.get("templates") or [] if "id" in t}
        except Exception as e:  # noqa
            print(f"    (go_venue: không đọc được danh sách mẫu: {type(e).__name__})")
        _types.update(path=app_html, mtime=mt, map=m, tpl=tpl)
        return _types


def is_personal(tid, app_html, db_tag=None):
    """Mẫu cá nhân? db_tag: tag của mẫu động (khi tid >= 50000)."""
    try:
        tid = int(tid)
    except (TypeError, ValueError):
        return False
    if tid >= DB_TPL_OFFSET:
        return (db_tag or "") in PERSONAL_DB_TAGS
    return builtin_types(app_html).get(tid) == "me"


def venue_problem(screens, personal, custom):
    """Lỗi (chuỗi) nếu nội dung không được phát trên các màn đã chọn, None nếu được.
    custom = ảnh/thiết kế riêng của khách (luôn qua duyệt tay) → không xét theo mẫu."""
    if custom or not personal:
        return None
    if WEB_CODE in screens:
        return ("Nền tảng Xanh24 Go! (web xanh24.com) chỉ nhận quảng cáo doanh nghiệp. "
                "Hãy chọn mẫu doanh nghiệp, dùng ảnh của bạn hoặc bỏ chọn nền tảng web.")
    bs = building_screens()
    picked = [s for s in screens if s in bs]
    if not picked:
        return None
    names = sorted({bs[s]["building_name"] for s in picked})
    return ("Màn hình trong toà nhà văn phòng (" + ", ".join(names) + ") chỉ nhận quảng cáo doanh nghiệp. "
            "Hãy chọn mẫu doanh nghiệp hoặc bỏ các màn toà nhà.")
