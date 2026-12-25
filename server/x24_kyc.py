"""Xác thực chân dung (KYC) cho người dùng xanh24.com (Giang 26/12/2026). Trang /xac-thuc hướng dẫn chụp: nhìn thẳng rồi quay đầu theo hướng ngẫu nhiên để
chắc có người thật trước máy; ảnh gửi về đây, quản trị viên S0 xem rồi duyệt hoặc trả lại.

Ảnh chân dung là dữ liệu cá nhân nhạy cảm (Luật 91/2025/QH15): chỉ nhận khi người dùng bấm đồng ý, mã hoá AES-GCM trước khi ghi vào bảng, không có đường dẫn công khai,
mỗi lần nhân viên mở ảnh đều ghi nhật ký. Duyệt xong bỏ ảnh quay đầu, trả lại thì bỏ cả hai; người dùng xoá lúc nào cũng được.
Chỉ chạy khi Vercel có XANH24_KYC_KEY (từ 32 ký tự). Mất hoặc đổi khoá là không mở lại được ảnh cũ.
Xác thực này cho biết có người thật và nhân viên đã xem ảnh; không đối chiếu căn cước nên không thay được eKYC của ngân hàng.
"""
import base64
import hashlib
import io
import os
import secrets

from flask import Blueprint, Response, jsonify, request

from auth import audit, require
from db import connect, ex, now, q

kyc_bp = Blueprint("x24_kyc", __name__)
MAX_B64, PER_DAY = 1_400_000, 5
SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_kyc(
  account_id INTEGER PRIMARY KEY, status TEXT NOT NULL, front TEXT DEFAULT '', side TEXT DEFAULT '', turn TEXT DEFAULT '', reason TEXT DEFAULT '',
  consent_at INTEGER DEFAULT 0, at INTEGER DEFAULT 0, tries INTEGER DEFAULT 0, day INTEGER DEFAULT 0, reviewed_at INTEGER DEFAULT 0, reviewer TEXT DEFAULT ''
)"""
REASONS = {"mo": "Ảnh bị mờ hoặc tối, bạn chụp lại ở chỗ sáng nhé.", "che": "Khuôn mặt bị che, bạn bỏ khẩu trang, kính râm, mũ rồi chụp lại nhé.",
           "nguoi": "Ảnh chưa cho thấy có người thật trước máy, bạn chụp trực tiếp giúp nhé.", "khac": "Ảnh chưa khớp với thông tin tài khoản, bạn kiểm tra họ tên rồi chụp lại nhé."}


def _key():
    k = os.environ.get("XANH24_KYC_KEY", "").strip()
    return hashlib.sha256(k.encode()).digest() if len(k) >= 32 else None


def enabled():
    return _key() is not None


def init_kyc(log=print):
    if not enabled():
        return False
    from film_comments import secure
    conn = connect()
    try:
        conn.execute(SCHEMA.strip())
        secure(conn, ("x24_kyc",))
        conn.commit()
    finally:
        conn.close()
    log("  (Xác thực chân dung: đã bật)")
    return True


def _seal(raw, uid):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = secrets.token_bytes(12)
    return base64.b64encode(n + AESGCM(_key()).encrypt(n, raw, f"kyc:{uid}".encode())).decode()


def _open(text, uid):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    b = base64.b64decode(text)
    return AESGCM(_key()).decrypt(b[:12], b[12:], f"kyc:{uid}".encode())


def _photo(data):
    """Đọc ảnh, dựng lại JPEG sạch (bỏ toạ độ, tên máy trong tệp). None nếu không phải ảnh dùng được."""
    from PIL import Image
    s = str(data or "")
    if not s.startswith("data:image/jpeg;base64,") or len(s) > MAX_B64:
        return None
    try:
        im = Image.open(io.BytesIO(base64.b64decode(s.split(",", 1)[1], validate=True)))
        if im.format != "JPEG" or min(im.size) < 320 or max(im.size) > 2000:
            return None
        im = im.convert("RGB")
        im.thumbnail((900, 900))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return out.getvalue()
    except Exception:
        return None


def _uid():
    import x24_guest
    return x24_guest._account()


def _view(r):
    return {"status": r["status"], "at": r["at"], "reviewed_at": r["reviewed_at"], "reason": r["reason"]} if r and r["status"] != "off" else {"status": "none"}


@kyc_bp.route("/api/public/kyc", methods=["GET"])
def status():
    uid = _uid()
    if not enabled():
        return jsonify(on=False)
    r = q("SELECT * FROM x24_kyc WHERE account_id=?", (uid,), one=True) if uid else None
    res = jsonify(on=True, login=bool(uid), **_view(r))
    res.headers["Cache-Control"] = "no-store"
    return res


@kyc_bp.route("/api/public/kyc", methods=["POST"])
def send():
    uid = _uid()
    if not enabled():
        return jsonify(error="Chưa mở xác thực chân dung"), 404
    if not uid:
        return jsonify(error="Bạn đăng nhập rồi xác thực nhé"), 401
    d = request.get_json(silent=True) or {}
    if d.get("agree") is not True:
        return jsonify(error="Cần bạn đồng ý trước khi gửi ảnh"), 400
    r = q("SELECT status, tries, day FROM x24_kyc WHERE account_id=?", (uid,), one=True)
    if r and r["status"] in ("wait", "ok"):
        return jsonify(error="Ảnh của bạn đang chờ duyệt" if r["status"] == "wait" else "Tài khoản đã xác thực rồi"), 409
    today = (now() + 7 * 3600) // 86400
    tries = r["tries"] if r and r["day"] == today else 0
    if tries >= PER_DAY:
        return jsonify(error="Hôm nay bạn đã gửi nhiều lần, mai thử lại giúp nhé"), 429
    front, side = _photo(d.get("front")), _photo(d.get("side"))
    if not front or not side:
        return jsonify(error="Ảnh chưa dùng được, bạn chụp lại nhé"), 400
    turn = d.get("turn") if d.get("turn") in ("left", "right") else ""
    ex("INSERT INTO x24_kyc(account_id,status,front,side,turn,reason,consent_at,at,tries,day) VALUES(?,?,?,?,?,'',?,?,?,?) ON CONFLICT(account_id) DO UPDATE SET status=excluded.status, "
       "front=excluded.front, side=excluded.side, turn=excluded.turn, reason='', consent_at=excluded.consent_at, at=excluded.at, tries=excluded.tries, day=excluded.day, reviewed_at=0, reviewer=''",
       (uid, "wait", _seal(front, uid), _seal(side, uid), turn, now(), now(), tries + 1, today))
    return jsonify(ok=True, status="wait")


@kyc_bp.route("/api/public/kyc", methods=["DELETE"])
def wipe():
    """Người dùng rút đồng ý: bỏ ảnh và kết quả, chỉ giữ số lần gửi trong ngày để chặn gửi dồn."""
    uid = _uid()
    if not uid or not enabled():
        return jsonify(error="Bạn đăng nhập rồi thử lại nhé"), 401
    ex("UPDATE x24_kyc SET status='off', front='', side='', turn='', reason='', consent_at=0, reviewed_at=0, reviewer='' WHERE account_id=?", (uid,))
    return jsonify(ok=True, status="none")


# ------------------------------------------------------------------ quản trị viên S0
@kyc_bp.route("/api/admin/kyc")
@require("users.manage")
def queue():
    if not enabled():
        return jsonify(on=False, items=[])
    st = request.args.get("status") if request.args.get("status") in ("wait", "ok", "no") else "wait"
    rows = q("SELECT k.account_id id, k.status, k.at, k.turn, k.reason, k.reviewed_at, k.reviewer, a.username, a.full_name, a.phone, a.gender, a.birth_date FROM x24_kyc k "
             "JOIN cms_accounts a ON a.id=k.account_id WHERE k.status=? ORDER BY k.at " + ("ASC" if st == "wait" else "DESC") + " LIMIT 100", (st,))
    n = q("SELECT COUNT(*) n FROM x24_kyc WHERE status='wait'", one=True)["n"]
    return jsonify(on=True, items=[dict(r) for r in rows], waiting=n, reasons=REASONS)


@kyc_bp.route("/api/admin/kyc/<int:uid>/<any(front,side):which>")
@require("users.manage")
def photo(uid, which):
    r = q("SELECT front, side FROM x24_kyc WHERE account_id=?", (uid,), one=True) if enabled() else None
    if not r or not r[which]:
        return jsonify(error="Không có ảnh"), 404
    try:
        raw = _open(r[which], uid)
    except Exception:
        return jsonify(error="Không mở được ảnh, khoá XANH24_KYC_KEY có thể đã đổi"), 500
    audit("kyc.view", "cms_account", uid, {"photo": which})
    return Response(raw, mimetype="image/jpeg", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@kyc_bp.route("/api/admin/kyc/<int:uid>", methods=["POST"])
@require("users.manage")
def review(uid):
    from auth import current_user
    d = request.get_json(silent=True) or {}
    yes, why = d.get("ok") is True, REASONS.get(d.get("why"), "")
    if not yes and not why:
        return jsonify(error="Chọn lý do trả lại"), 400
    r = q("SELECT at FROM x24_kyc WHERE account_id=? AND status='wait'", (uid,), one=True)
    if not enabled() or not r:
        return jsonify(error="Hồ sơ này không còn chờ duyệt"), 409
    if d.get("at") != r["at"]:  # người dùng vừa xoá rồi gửi ảnh khác: phải xem ảnh mới
        return jsonify(error="Người dùng vừa gửi ảnh mới, bạn tải lại danh sách rồi xem lại"), 409
    ex("UPDATE x24_kyc SET status=?, side='', front=CASE WHEN ?=1 THEN front ELSE '' END, reason=?, reviewed_at=?, reviewer=? WHERE account_id=? AND status='wait' AND at=?",
       ("ok" if yes else "no", 1 if yes else 0, "" if yes else why, now(), current_user()["username"], uid, r["at"]))
    audit("kyc.ok" if yes else "kyc.no", "cms_account", uid, {} if yes else {"why": d.get("why")})
    return jsonify(ok=True)
