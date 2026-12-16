"""Vùng quảng cáo trên web Xanh24 Go! (xanh24.com): bản đồ "/", /events, /guest (Mai), /dashboard/user, /partner.

"Nền tảng Xanh24 Go!" là một "màn hình" ảo mã WEB trong đội màn hình (bảng devices):
- Admin chọn WEB khi đăng nội dung ở trang Quảng cáo, đối tác chọn WEB khi đặt chiến dịch ở /partner (như một màn kiosk).
- Trang web lấy danh sách quảng cáo đang phát cho WEB qua /api/public/web/ads và hiện trong các vùng quảng cáo
  (web/js/x24-ads.js). Lượt hiển thị chiến dịch đối tác được ghi vào báo cáo như lượt phát ở màn hình.
- Cài đặt (settings.web_ads): on = bật/tắt mọi vùng; general = có hiện cả quảng cáo chung đang phát trên mọi màn công cộng
  (quảng cáo admin không chọn màn) hay chỉ quảng cáo chọn đúng WEB.
Chiến dịch đối tác trên WEB chỉ nhận nội dung doanh nghiệp (mẫu cá nhân như tỏ tình, sinh nhật chỉ phát ở điểm công cộng).
"""
import json
import re
import threading

from flask import Blueprint, jsonify, request

from auth import audit, require
from db import ex, get_setting, now, q, set_setting

WEB_CODE = "WEB"
WEB_NAME = "Nền tảng Xanh24 Go! (xanh24.com)"
WEB_ADDR = "Website xanh24.com: bản đồ, sự kiện, trợ lý Mai, trang cá nhân, cổng đối tác"
DEFAULTS = {"on": True, "general": True}
SLOTS = ("map", "events", "guest", "user", "partner")
MAX_ITEMS = 12
GO_PLAY_RE = re.compile(r"/go/play/(\d+)")

web_ads = Blueprint("web_ads", __name__)

# Thẻ quảng cáo của chiến dịch Go! (tiêu đề, màu, ảnh...). modules/partner → go_routes gắn hàm này khi có CSDL đối tác.
go_card_sink = None

_lock = threading.Lock()
_state = {"ensured": False, "seen": 0}


def ensure_web_device():
    """Thêm "Nền tảng Xanh24 Go!" vào đội màn hình (một dòng trong bảng devices) nếu chưa có. Chạy lặp lại an toàn."""
    if _state["ensured"]:
        return
    try:
        if not q("SELECT 1 FROM devices WHERE code=?", (WEB_CODE,), one=True):
            ex("INSERT INTO devices(code,name,ward_slug,address,notes,active,created_at) VALUES(?,?,?,?,?,1,?)",
               (WEB_CODE, WEB_NAME, None, WEB_ADDR, "Màn hình ảo: quảng cáo hiện trên các trang web xanh24.com", now()))
        _state["ensured"] = True
    except Exception as e:  # đã có (chạy song song) hoặc CSDL tạm lỗi: lần sau thử lại
        print(f"    (web_ads: chưa thêm được màn WEB: {type(e).__name__})")


def is_web(code):
    return code == WEB_CODE


def settings():
    s = get_setting("web_ads", None)
    out = dict(DEFAULTS)
    if isinstance(s, dict):
        out.update({k: bool(s[k]) for k in DEFAULTS if k in s})
    return out


def web_active():
    """WEB đang bật trong đội màn hình (admin có thể tắt như mọi màn khác)."""
    try:
        r = q("SELECT active FROM devices WHERE code=?", (WEB_CODE,), one=True)
        return bool(r and r["active"])
    except Exception:
        return False


def _touch():
    """Đánh dấu WEB "trực tuyến" (last_seen) tối đa mỗi phút một lần, để admin/đối tác thấy nền tảng đang chạy."""
    t = now()
    with _lock:
        if t - _state["seen"] < 60:
            return
        _state["seen"] = t
    try:
        ex("UPDATE devices SET last_seen=? WHERE code=?", (t, WEB_CODE))
    except Exception:
        pass


def _link_of(r):
    if r["link_poi"]:
        return f"/?mode=web&poi={int(r['link_poi'])}"
    return ""


def items_for_web(t=None):
    """Quảng cáo đang phát trên nền tảng web lúc này (đã duyệt, trong khung giờ)."""
    from device_v1 import ad_document  # tránh vòng import khi khởi động
    t = now() if t is None else t
    st = settings()
    if not st["on"] or not web_active():
        return []
    out = []
    for r in q("SELECT * FROM ads WHERE status='published' ORDER BY priority DESC, id"):
        if r["start_at"] and r["start_at"] > t:
            continue
        if r["end_at"] and r["end_at"] < t:
            continue
        try:
            td = json.loads(r["target_devices"] or "[]")
            tw = json.loads(r["target_wards"] or "[]")
        except Exception:
            continue
        if td:
            if WEB_CODE not in td:
                continue
        elif tw or not st["general"]:
            continue  # quảng cáo theo phường chỉ hợp với màn đặt tại phường đó
        kind = r["media_type"] if r["media_type"] in ("image", "video", "html", "url") else "image"
        url = (r["media_url"] or "").strip()
        m = GO_PLAY_RE.search(url) if kind == "url" else None
        item = {"id": r["id"], "kind": kind, "title": r["title"] or "", "url": url, "html": "", "link": _link_of(r),
                "duration_sec": max(5, min(int(r["duration_sec"] or 10), 60))}
        if m:
            cid = int(m.group(1))
            card = None
            if go_card_sink:
                try:
                    card = go_card_sink(cid)
                except Exception as e:
                    print(f"    (web_ads: thẻ chiến dịch {cid} lỗi: {type(e).__name__})")
            if not card:
                continue  # chiến dịch không còn phát / chưa có CSDL đối tác
            item.update(kind="go", cid=cid, card=card, url=f"/go/play/{cid}?dev={WEB_CODE}&player=native",
                        title=card.get("title") or item["title"], link=card.get("link") or "")
            if any(x.get("cid") == cid for x in out):
                continue  # một chiến dịch có nhiều khung giờ → nhiều dòng ads; trên web chỉ cần một thẻ
        elif kind == "html":
            item["html"] = ad_document(r["html"])
        elif kind == "url" and not re.match(r"^https?://", url, re.I) and not url.startswith("/"):
            continue
        elif kind in ("image", "video") and not url:
            continue
        out.append(item)
        if len(out) >= MAX_ITEMS:
            break
    return out


@web_ads.route("/api/public/web/ads")
def public_web_ads():
    ensure_web_device()
    slot = request.args.get("slot") or ""
    if slot not in SLOTS:
        slot = ""
    try:
        items = items_for_web()
    except Exception as e:
        print(f"    (web_ads: {type(e).__name__}: {e})")
        items = []
    if items:
        _touch()
    resp = jsonify(items=items, slot=slot, screen=WEB_CODE, cta="/partner/?screen=" + WEB_CODE)
    resp.headers["Cache-Control"] = "public, max-age=60"
    return resp


@web_ads.route("/api/admin/web-ads", methods=["GET"])
@require("poi.read")
def admin_web_ads_get():
    ensure_web_device()
    r = q("SELECT active,last_seen FROM devices WHERE code=?", (WEB_CODE,), one=True)
    return jsonify(settings=settings(), code=WEB_CODE, name=WEB_NAME, active=bool(r and r["active"]),
                   last_seen=r["last_seen"] if r else None, live=len(items_for_web()))


@web_ads.route("/api/admin/web-ads", methods=["PUT"])
@require("ads.publish")
def admin_web_ads_put():
    d = request.get_json(silent=True) or {}
    s = settings()
    s.update({k: bool(d[k]) for k in DEFAULTS if k in d})
    set_setting("web_ads", s)
    audit("ads.web_settings", "settings", "web_ads", s)
    return jsonify(ok=True, settings=s)
