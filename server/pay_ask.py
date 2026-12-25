"""Nhờ người thân, bạn bè trả hộ (Giang 26/12/2026): gửi đơn quảng cáo hoặc đơn nạp Xu đang chờ vào cuộc trò chuyện, người nhận mở là có mã QR để trả.

Mã QR không nằm trong tin nhắn: mỗi lần người nhận mở, máy chủ lấy lại từ chính đơn đó. Nhờ vậy tài khoản nhận luôn là của Xanh24
(không ai gửi được QR giả trong thẻ này), và đơn đã trả hoặc đã huỷ thì không hiện mã nữa. Chỉ người trong cuộc trò chuyện mở được.
Bảng tạo cùng mục Mai chăm sóc người thân (XANH24_CARE=1).
"""
import re

from flask import Blueprint, current_app, jsonify, request

from db import ex, now, q

ask_bp = Blueprint("pay_ask", __name__)
KINDS = {"ad": "đơn quảng cáo", "xu": "đơn nạp Xu Go!"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_room_pays(
  msg_id INTEGER PRIMARY KEY, room_id INTEGER NOT NULL, owner INTEGER NOT NULL,
  kind TEXT NOT NULL, ref TEXT NOT NULL, code TEXT DEFAULT '', amount INTEGER DEFAULT 0,
  status TEXT DEFAULT 'pending', created_at INTEGER, updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_room_pays_r ON x24_room_pays(room_id)
"""
TABLES = tuple(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA))


def _K():
    import mai_care
    return mai_care


@ask_bp.errorhandler(Exception)
def _err(e):
    if isinstance(e, _K().Bad):
        return jsonify(ok=False, error=str(e)), e.code
    raise e


def _order(kind, owner, ref, qr=True):
    """Đơn của đúng chủ đơn: {status: pending | paid | off, code, amount_vnd, + thông tin trả tiền khi qr và còn chờ}. None: không có đơn."""
    try:
        if kind == "xu":
            import tui_xu
            return tui_xu.topup_view(owner, ref, qr) if tui_xu.enabled() else None
        f = current_app.config.get("X24_ORDER_PAY")  # partner_pay_routes, chỉ có khi đã nối CSDL đối tác
        return f(owner, ref, qr) if f else None
    except Exception as e:
        print(f"  (nhờ trả hộ: {type(e).__name__}: {e})")
        raise _K().Bad("Chưa mở được đơn lúc này, bạn thử lại sau ít phút nhé", 503)


def of_room(rid, ids):
    """Thẻ nhờ trả hộ của các tin vừa đọc + trạng thái mọi đơn còn mới trong phòng (để thẻ đang hiện tự đổi khi đã trả)."""
    rows = q("SELECT * FROM x24_room_pays WHERE room_id=? ORDER BY msg_id DESC LIMIT 100", (rid,))
    return ({r["msg_id"]: {"kind": r["kind"], "code": r["code"], "amount": r["amount"], "status": r["status"]} for r in rows if r["msg_id"] in ids},
            {r["msg_id"]: r["status"] for r in rows})


@ask_bp.route("/api/public/care/pay/to")
def targets():
    """Người nhận chọn được: bạn bè (gồm người thân đang nhờ Mai chăm sóc) và nhóm."""
    K = _K()
    uid = K._uid()
    groups = [{"room": r["id"], "name": K._room_name(r, uid)} for r in q(
        "SELECT r.* FROM x24_rooms r JOIN x24_room_members m ON m.room_id=r.id WHERE m.uid=? AND m.left_at IS NULL AND r.duo='' ORDER BY r.updated_at DESC LIMIT 30", (uid,))]
    return jsonify(ok=True, friends=[{"uid": f["uid"], "name": f["name"]} for f in K.friends(uid) if not f["ask"]], groups=groups)


@ask_bp.route("/api/public/care/pay", methods=["POST"])
def send():
    K = _K()
    uid = K._uid()
    K._limit(f"payask|{uid}", 20, 3600)
    d = K._body()
    kind, ref = str(d.get("kind") or ""), str(d.get("ref") or "")[:60]
    if kind not in KINDS:
        raise K.Bad("Không tìm thấy đơn", 404)
    if d.get("room"):
        rid = K._fid(d["room"])
        K._member(rid, uid)
        r = q("SELECT * FROM x24_rooms WHERE id=?", (rid,), one=True)
        if r["duo"]:
            raise K.Bad("Chọn người nhận trong danh sách bạn bè")
    else:
        to = K._fid(d.get("uid"))
        if to == uid or not K.are_friends(uid, to):
            raise K.Bad("Chỉ gửi được cho người đã kết bạn", 403)
        r = None
    o = _order(kind, uid, ref, qr=False)
    if not o:
        raise K.Bad("Không tìm thấy đơn", 404)
    if o["status"] != "pending":
        raise K.Bad("Đơn này đã thanh toán rồi" if o["status"] == "paid" else "Đơn này đã huỷ", 409)
    if r is None:
        rid = K.duo_room(uid, to)
        r = q("SELECT * FROM x24_rooms WHERE id=?", (rid,), one=True)
    if q("SELECT 1 FROM x24_room_pays WHERE room_id=? AND kind=? AND ref=? AND created_at>?", (rid, kind, ref, now() - 60), one=True):
        return jsonify(ok=True, room=rid, again=True)  # bấm hai lần liền nhau
    t = now()
    text = f"Nhờ trả hộ {KINDS[kind]} {o['code']}: {o['amount_vnd']:,}đ".replace(",", ".")
    mid = ex("INSERT INTO x24_room_msgs(room_id,uid,text,created_at) VALUES(?,?,?,?)", (rid, uid, text, t))
    ex("INSERT INTO x24_room_pays(msg_id,room_id,owner,kind,ref,code,amount,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
       (mid, rid, uid, kind, ref, o["code"], o["amount_vnd"], t, t))
    ex("UPDATE x24_rooms SET updated_at=? WHERE id=?", (t, rid))
    K._push_room(r, uid)
    return jsonify(ok=True, room=rid, id=mid), 201


@ask_bp.route("/api/public/care/pay/<int:mid>", methods=["GET", "POST"])
def show(mid):
    """POST: lấy mã QR để trả. GET: chỉ hỏi đã nhận tiền chưa (trang hỏi lại đều đều khi đang mở mã)."""
    K = _K()
    uid = K._uid()
    p = q("SELECT * FROM x24_room_pays WHERE msg_id=?", (mid,), one=True)
    if not p:
        raise K.Bad("Không tìm thấy đơn", 404)
    K._member(p["room_id"], uid)
    want = request.method == "POST"
    if want:
        K._limit(f"payqr|{uid}", 20)
    o = _order(p["kind"], p["owner"], p["ref"], qr=want)
    if not o:
        raise K.Bad("Không tìm thấy đơn", 404)
    if o["status"] != p["status"]:
        ex("UPDATE x24_room_pays SET status=?, updated_at=? WHERE kind=? AND ref=?", (o["status"], now(), p["kind"], p["ref"]))
    return jsonify(ok=True, kind=p["kind"], owner=K._nm(p["owner"]), **o)
