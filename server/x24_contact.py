"""Liên hệ Synera Group (Giang 26/12/2026): trang /lien-he, đường dẫn ngắn /alo, nhắn thẳng cho chủ hotline trên Xanh24 Go!.

- Bấm số hotline ở bất kỳ đâu → /alo: chọn nhắn trên Xanh24 Go!, Zalo hoặc gọi.
- Nhắn trên Xanh24 Go!: khách đăng nhập rồi vào thẳng cuộc trò chuyện với tài khoản nhận tin, không cần kết bạn (nên cũng không gọi được qua web).
- Tài khoản nhận tin: XANH24_CONTACT_USER (tên đăng nhập) nếu có đặt; không thì tài khoản đang giữ số hotline, ưu tiên máy đã bật thông báo.
  Mỗi số chỉ mở được một tài khoản (cms.contact_taken) nên người khác không tự nhận số này được khi tài khoản đó còn giữ số.
"""
import os

from flask import Blueprint, jsonify, send_from_directory

from db import q

HOTLINE = "0941651688"
HOTLINE_TEXT = "0941 651 688"
ORG = "Synera Group"
ZALO = f"https://zalo.me/{HOTLINE}"
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
contact_bp = Blueprint("x24_contact", __name__)


def owners():
    """Các tài khoản nhận tin, tài khoản chính đứng đầu. Chưa bật phần trò chuyện thì rỗng."""
    import mai_care
    from cms import phone_key
    if not mai_care.enabled():
        return []
    name = os.environ.get("XANH24_CONTACT_USER", "").strip().lower()
    if name:
        return [r["id"] for r in q("SELECT id FROM cms_accounts WHERE LOWER(username)=? AND role='USER' AND active=1", (name,))]
    ids = [r["id"] for r in q("SELECT id, phone FROM cms_accounts WHERE active=1 AND role='USER' AND phone LIKE ? ORDER BY id", ("%" + HOTLINE[-3:],)) if phone_key(r["phone"]) == HOTLINE]
    push = {r["uid"] for r in q(f"SELECT DISTINCT uid FROM x24_push WHERE uid IN ({','.join('?' * len(ids))})", ids)} if len(ids) > 1 else set()
    return sorted(ids, key=lambda i: (i not in push, i))


def is_pair(a, b):
    """Cuộc trò chuyện giữa khách và tài khoản nhận tin: nhắn được dù chưa kết bạn, trừ khi một bên đã chặn."""
    import mai_care
    own = owners()
    f = mai_care._fr(a, b) if a in own or b in own else None
    return (a in own or b in own) and not (f and f["status"] == "block")


def room(uid):
    """Mở cuộc trò chuyện với Synera Group. Đã từng nhắn với một tài khoản nhận tin thì vào lại đúng cuộc đó."""
    import mai_care as K
    own = owners()
    if not own:
        raise K.Bad("Phần nhắn tin đang tạm nghỉ. Bạn nhắn qua Zalo hoặc gọi giúp Mai nhé.", 503)
    if uid in own:
        raise K.Bad("Bạn đang dùng chính tài khoản nhận tin của Synera Group. Tin khách nhắn nằm trong mục Người thân & bạn bè.")
    to = next((o for o in own if q("SELECT 1 FROM x24_rooms WHERE duo=?", ("{}-{}-0".format(*K._pair(uid, o)),), one=True)), own[0])
    if not is_pair(uid, to):
        raise K.Bad("Không nhắn được vào tài khoản này. Bạn nhắn qua Zalo hoặc gọi giúp Mai nhé.", 403)
    return K.duo_room(uid, to)


@contact_bp.route("/lien-he")
@contact_bp.route("/lien-he/")
def contact_page():
    return send_from_directory(os.path.join(WEB, "lien-he"), "index.html")


@contact_bp.route("/alo")
@contact_bp.route("/alo/")
def alo_page():
    return send_from_directory(os.path.join(WEB, "alo"), "index.html")


@contact_bp.route("/api/public/contact")
def contact_info():
    r = jsonify(ok=True, org=ORG, hotline=HOTLINE, zalo=ZALO, chat=bool(owners()))
    r.headers["Cache-Control"] = "no-store"
    return r
