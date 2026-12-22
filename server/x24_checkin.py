"""Quét QR hai chiều với Mai trên kiosk toà nhà: điện thoại có tài khoản Xanh24 → kiosk nhận ra khách, Mai chào tên, check-in.

Chiều 1 (đã có, server/x24_guest.py): khách quét QR cạnh Mai → trò chuyện tiếp trên điện thoại.
Chiều 2 (mô-đun này), dùng chính mã phiên đó:
- Khách đã đăng nhập Xanh24 quét QR (bằng camera điện thoại, hoặc nút "Quét QR" trong trang xanh24.com đang đăng nhập)
  → trang /guest/<mã> hỏi khách có muốn Mai chào mình trên màn hình không (quét từ trong trang = đồng ý luôn)
  → POST /api/public/guest/<mã>/hello gắn tài khoản vào phiên kiosk.
- Kiosk đang mở Lễ tân ảo hỏi trạng thái mỗi vài giây (GET /api/public/guest/<mã>/kiosk?k=<khoá kiosk>)
  → Mai chào "Xin chào anh Giang!" trong đoạn chat.
- Toà nhà bật "Check-in bằng tài khoản Xanh24" (/sb/admin, theo hạ tầng từng toà): khách điền trên điện thoại
  (họ tên, điện thoại có sẵn từ tài khoản; đơn vị đến gặp, mục đích, số người) → POST /checkin → mã CI-XXXX,
  kiosk hiện "Đã check-in, mời lên tầng N" + nút chỉ đường; BQL/lễ tân xem danh sách ở /sb/admin.

Chiều 3 (máy quét QR cắm USB vào kiosk): khách mở "Mã của tôi" ở xanh24.com/scan/, đưa điện thoại vào máy quét
  → kiosk POST /api/public/guest/<mã>/scan → Mai chào tên như chiều 2. Hướng dẫn: docs/MAY_QUET_QR.md.

Màn hình công cộng chỉ hiện tên gọi ngắn (anh/chị + tên) và đơn vị đến gặp; số điện thoại chỉ BQL thấy.
Khoá kiosk (k) = HMAC của mã phiên: ai chỉ chụp được QR không đọc được trạng thái phiên.

Bảng x24_checkins chỉ tạo khi XANH24_CHECKIN=1 (SQL: server/migrations_main/0011_x24_checkins.sql). Cần cả XANH24_GUEST=1.
"""
import hashlib
import hmac
import os
import re
import secrets

from flask import Blueprint, jsonify, redirect, request, send_from_directory

from db import connect, ex, now, q

xc = Blueprint("xc", __name__)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_SCAN = os.path.join(ROOT, "web", "scan")
LIVE_SEC = 20 * 60          # QR trên kiosk còn nhận diện được trong 20 phút kể từ lần kiosk cập nhật cuối
RETENTION_DAYS = 90
PURPOSES = {"meeting": "Họp / làm việc", "interview": "Phỏng vấn", "delivery": "Giao nhận tài liệu", "visit": "Thăm người quen",
            "service": "Sửa chữa / dịch vụ", "other": "Khác"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_checkins(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token TEXT NOT NULL UNIQUE,
  building TEXT NOT NULL,
  screen TEXT DEFAULT '',
  account_id INTEGER NOT NULL,
  name TEXT DEFAULT '',
  greet TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  unit TEXT DEFAULT '',
  floor TEXT DEFAULT '',
  purpose TEXT DEFAULT '',
  people INTEGER DEFAULT 1,
  note TEXT DEFAULT '',
  code TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'hello',
  hello_at INTEGER, checkin_at INTEGER, updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_checkins_b ON x24_checkins(building, checkin_at);
CREATE INDEX IF NOT EXISTS x24_checkins_a ON x24_checkins(account_id, hello_at)
"""


def enabled():
    return os.environ.get("XANH24_CHECKIN", "").strip() == "1"


def init_checkin(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Check-in bằng tài khoản Xanh24: đã bật, bảng x24_checkins sẵn sàng)")
    return True


def kiosk_key(token):
    """Khoá riêng của kiosk cho một phiên (không nằm trong QR)."""
    from auth import secret
    return hmac.new(str(secret()).encode(), ("kiosk|" + token).encode(), hashlib.sha256).hexdigest()[:24]


def _features(slug):
    """(mai_identify, account_checkin) đang hiệu lực ở toà nhà, kể cả khi máy chủ chưa bật bảng."""
    import sb
    try:
        b, _ = sb.building(slug)
    except Exception:
        b = None
    if not b:
        return None, False, False
    fs = sb.feature_state(b)
    return b, bool(fs.get("mai_identify", {}).get("on")), bool(fs.get("account_checkin", {}).get("on"))


def _pass(token):
    """Link mã QR ra vào đã cấp cho lượt check-in này (khi bật Trung tâm điều hành), không có thì None."""
    try:
        import console
        return console.pass_of(token)
    except Exception:
        return None


def _live(r):
    return bool(r and r["source"] == "kiosk" and r["kiosk_open"] and (r["updated_at"] or 0) > now() - LIVE_SEC)


def _greet(acc):
    """Tên gọi ngắn hiện trên màn hình công cộng: "anh Giang", "chị Lan", "bạn khach02"."""
    full = re.sub(r"\s+", " ", str(acc["full_name"] or "")).strip()
    first = full.split(" ")[-1] if full else str(acc["username"] or "")
    pre = {"male": "anh", "female": "chị"}.get(str(acc["gender"] or ""), "anh/chị" if full else "bạn")
    return f"{pre} {first}".strip()


def _account_row(uid):
    return q("SELECT id, username, full_name, phone, gender FROM cms_accounts WHERE id=? AND active=1", (uid,), one=True)


def _units(b):
    """Danh sách đơn vị để khách chọn "Đến gặp" (tên, tầng)."""
    seen = {}
    for f in b.get("floors") or []:
        for u in f.get("units") or []:
            if u.get("name"):
                fl = seen.setdefault(u["name"], [])
                if str(f.get("id") or "") not in fl:
                    fl.append(str(f.get("id") or ""))
    # đơn vị ở nhiều tầng (VD VIMC tầng 16, 17, 18) gộp một dòng
    return [{"name": n, "floor": ", ".join(fl)} for n, fl in seen.items()]


def state_for_phone(r, uid):
    """Phần thêm vào /api/public/guest/<mã> để trang điện thoại hiện thẻ "Chào Mai trên màn hình" / form check-in."""
    if r["source"] != "kiosk" or not r["building"]:
        return {}
    b, ident, chk = _features(r["building"])
    if not b or not ident:
        return {}
    out = {"identify": enabled(), "live": _live(r), "checkin": bool(chk and enabled()), "hello": None}
    if not enabled():
        return out
    row = q("SELECT * FROM x24_checkins WHERE token=?", (r["token"],), one=True)
    if row and row["account_id"] == uid:
        out["hello"] = {"greet": row["greet"], "status": row["status"], "code": row["code"], "unit": row["unit"], "floor": row["floor"]}
        if row["status"] == "checked_in":
            out["hello"]["pass"] = _pass(row["token"])
    elif row:
        out["busy"] = True  # màn hình đang chào một tài khoản khác
    if out["checkin"]:
        out["units"] = _units(b)
        out["purposes"] = PURPOSES
        acc = _account_row(uid) if uid else None
        if acc:
            out["me"] = {"name": acc["full_name"] or "", "phone": acc["phone"] or ""}
    return out


# ------------------------------------------------------------------ trang quét QR trong xanh24.com
@xc.route("/scan")
@xc.route("/scan/")
def scan_page():
    r = send_from_directory(WEB_SCAN, "index.html")
    r.headers["Cache-Control"] = "no-cache"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


# ------------------------------------------------------------------ điện thoại → kiosk
def _guest_row(token):
    import x24_guest
    return x24_guest._row(token)


def _off():
    return jsonify(ok=False, error="Máy chủ chưa bật nhận diện khách (XANH24_CHECKIN=1)", code="off"), 404


@xc.route("/api/public/guest/<token>/hello", methods=["POST"])
def hello(token):
    """Khách đã đăng nhập đồng ý cho kiosk nhận ra mình: Mai chào tên trên màn hình."""
    import x24_guest
    if not (enabled() and x24_guest.enabled()):
        return _off()
    uid = x24_guest._account()
    if not uid:
        return jsonify(ok=False, error="Bạn đăng nhập tài khoản Xanh24 để Mai nhận ra nhé", code="login"), 401
    if not x24_guest._rate_ok("hello|" + str(uid), limit=10):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    return _greet_on_screen(token, uid)


def _greet_on_screen(token, uid):
    """Gắn tài khoản vào phiên kiosk đang mở (dùng chung cho khách quét QR màn hình và khách đưa "Mã của tôi" vào máy quét)."""
    r = _guest_row(token)
    if not r or r["source"] != "kiosk":
        return jsonify(ok=False, error="Mã QR không phải của màn hình toà nhà"), 404
    if not _live(r):
        return jsonify(ok=False, error="Màn hình đã kết thúc phiên này. Bạn chạm Lễ tân ảo trên màn hình rồi quét mã mới nhé.", code="expired"), 410
    b, ident, chk = _features(r["building"])
    if not ident:
        return jsonify(ok=False, error="Toà nhà này chưa bật nhận diện khách", code="feature_off"), 403
    acc = _account_row(uid)
    if not acc:
        return jsonify(ok=False, error="Tài khoản không hợp lệ"), 401
    row = q("SELECT * FROM x24_checkins WHERE token=?", (token,), one=True)
    if row and row["account_id"] != uid:
        return jsonify(ok=False, error="Màn hình đang phục vụ một khách khác. Bạn chờ lượt sau nhé.", code="busy"), 409
    t = now()
    greet = _greet(acc)
    if not row:
        ex("INSERT INTO x24_checkins(token,building,screen,account_id,name,greet,phone,status,hello_at,updated_at) VALUES(?,?,?,?,?,?,?,'hello',?,?)",
           (token, r["building"], r["screen"] or "", uid, acc["full_name"] or acc["username"], greet, acc["phone"] or "", t, t))
    # gắn luôn phiên trò chuyện vào tài khoản (giữ lịch sử như khi đăng nhập trên trang Khách)
    if not r["account_id"]:
        ex("UPDATE x24_guest_chats SET account_id=? WHERE id=?", (uid, r["id"]))
    return jsonify(ok=True, greet=greet, checkin=bool(chk))


# ------------------------------------------------------------------ máy quét QR cắm vào kiosk
# Máy quét USB hoạt động như bàn phím: trang kiosk nhận chuỗi, tự phân loại, chỉ gửi lên đây hai loại cần tra cứu:
#   - "Mã của tôi" trên điện thoại khách: https://www.xanh24.com/me/<tài khoản>.<hạn>.<chữ ký>, đổi liên tục, sống 2 phút
#   - mã check-in CI-XXXX của toà nhà này (trong ngày): trả đơn vị + tầng để chỉ đường, không trả tên hay số điện thoại
ME_TTL = 120
ME_RE = re.compile(r"(?:^|\D)(\d{1,10})\.(\d{9,11})\.([0-9a-f]{20})/?$")
CI_RE = re.compile(r"^CI-[0-9A-F]{4,6}$")


def _me_sig(uid, exp):
    from auth import secret
    return hmac.new(str(secret()).encode(), f"me|{uid}|{exp}".encode(), hashlib.sha256).hexdigest()[:20]


def me_code(uid):
    exp = now() + ME_TTL
    return f"{uid}.{exp}.{_me_sig(uid, exp)}", exp


def me_uid(text):
    """(tài khoản, lỗi) từ chuỗi máy quét đọc được."""
    m = ME_RE.search(str(text or "").strip().lower())  # máy quét có thể đang bật Caps Lock
    if not m or not hmac.compare_digest(m.group(3), _me_sig(int(m.group(1)), int(m.group(2)))):
        return None, "invalid"
    return (int(m.group(1)), None) if int(m.group(2)) >= now() else (None, "code_expired")


@xc.route("/api/public/me/qr")
def me_qr():
    """Trang Quét QR trên điện thoại: mã QR cá nhân để đưa vào máy quét của kiosk."""
    import x24_guest
    if not (enabled() and x24_guest.enabled()):
        return _off()
    uid = x24_guest._account()
    if not uid:
        return jsonify(ok=False, error="Bạn đăng nhập tài khoản Xanh24 để lấy mã nhé", code="login"), 401
    import go_qr
    code, exp = me_code(uid)
    r = jsonify(ok=True, qr=go_qr.encode(f"{x24_guest.public_base()}/me/{code}"), ttl=exp - now())
    r.headers["Cache-Control"] = "no-store"
    return r


@xc.route("/me/<code>")
def me_link(code):
    """Quét "Mã của tôi" bằng camera thường: không lộ gì, chỉ mở trang Quét QR."""
    return redirect("/scan/")


def scan_lookup(slug, text):
    """Mã giấy tờ của toà nhà (hiện có CI-XXXX). Loại mã mới của toà nhà thì nối thêm ở đây."""
    import console  # mã QR ra vào của trung tâm điều hành: kiosk chỉ chỉ đường, việc ghi vào / ra ở quầy và barrier
    if console.enabled() and console.PASS_RE.search(str(text or "").strip()):
        v = console.visit_by_pass(text)
        ok = v and v["building"] == slug and v["status"] in ("issued", "inside") and v["expires_at"] > now()
        return {"code": v["code"], "unit": v["unit"], "floor": v["floor"]} if ok else {}
    code = str(text or "").strip().upper()
    if not CI_RE.match(code):
        return None
    row = q("SELECT unit, floor, code FROM x24_checkins WHERE building=? AND code=? AND status='checked_in' AND checkin_at>? ORDER BY checkin_at DESC",
            (slug, code, now() - 86400), one=True)
    return {"code": row["code"], "unit": row["unit"], "floor": row["floor"]} if row else {}


@xc.route("/api/public/guest/<token>/scan", methods=["POST"])
def kiosk_scan(token):
    """Kiosk gửi mã vừa quét, kèm khoá kiosk của phiên đang mở."""
    import x24_guest
    if not (enabled() and x24_guest.enabled()):
        return _off()
    d = request.get_json(silent=True) or {}
    if not x24_guest.TOKEN_RE.match(token or "") or not hmac.compare_digest(str(d.get("k") or "").encode(), kiosk_key(token).encode()):
        return jsonify(ok=False, error="Sai khoá kiosk"), 403
    # mã CI chỉ có 4 số: chặn dò theo từng phiên và theo địa chỉ mạng
    if not x24_guest._rate_ok("scan|" + token, limit=12) or not x24_guest._rate_ok("scan|" + x24_guest._ip(), limit=30):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    r = _guest_row(token)
    if not r or not _live(r):
        return jsonify(ok=False, error="Phiên đã đóng", code="expired"), 410
    text = str(d.get("code") or "")[:200]
    v = scan_lookup(r["building"], text)
    if v is not None:
        return jsonify(ok=True, visit=v) if v else (jsonify(ok=False, error="Không thấy mã check-in này trong hôm nay", code="not_found"), 404)
    uid, err = me_uid(text)
    if err:
        return jsonify(ok=False, error="Mã đã hết hạn" if err == "code_expired" else "Mã không hợp lệ", code=err), 410 if err == "code_expired" else 400
    return _greet_on_screen(token, uid)


@xc.route("/sb/quet-thu")
@xc.route("/sb/quet-thu/")
def scan_test_page():
    """Mã mẫu để thử máy quét (mở trên điện thoại hoặc in ra) và ô thử khi cắm máy quét vào máy tính."""
    r = send_from_directory(os.path.join(ROOT, "web", "sb"), "quet-thu.html")
    r.headers["Cache-Control"] = "no-cache"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


def _code(slug):
    for _ in range(20):
        c = "CI-" + "".join(secrets.choice("23456789") for _ in range(4))
        if not q("SELECT 1 FROM x24_checkins WHERE building=? AND code=? AND checkin_at>?", (slug, c, now() - 86400), one=True):
            return c
    return "CI-" + secrets.token_hex(3).upper()


@xc.route("/api/public/guest/<token>/checkin", methods=["POST"])
def checkin(token):
    """Khách gửi thông tin check-in từ điện thoại; kiosk nhận và Mai xác nhận trên màn hình."""
    import x24_guest
    if not (enabled() and x24_guest.enabled()):
        return _off()
    uid = x24_guest._account()
    if not uid:
        return jsonify(ok=False, error="Bạn đăng nhập tài khoản Xanh24 để check-in", code="login"), 401
    if not x24_guest._rate_ok("checkin|" + str(uid), limit=6):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    r = _guest_row(token)
    if not r or r["source"] != "kiosk":
        return jsonify(ok=False, error="Mã QR không phải của màn hình toà nhà"), 404
    b, ident, chk = _features(r["building"])
    if not chk:
        return jsonify(ok=False, error="Toà nhà này chưa bật check-in bằng tài khoản", code="feature_off"), 403
    row = q("SELECT * FROM x24_checkins WHERE token=?", (token,), one=True)
    if not row or row["account_id"] != uid:
        return jsonify(ok=False, error="Bạn bấm \"Chào Mai trên màn hình\" trước nhé", code="hello_first"), 409
    if row["status"] == "checked_in":
        return jsonify(ok=True, code=row["code"], unit=row["unit"], floor=row["floor"], again=True, **{"pass": _pass(token)})
    if not _live(r):
        return jsonify(ok=False, error="Màn hình đã kết thúc phiên này. Bạn quét mã mới trên màn hình nhé.", code="expired"), 410
    d = request.get_json(silent=True) or {}
    name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()[:120]
    phone = re.sub(r"[^\d+]", "", str(d.get("phone") or ""))[:20]
    unit = str(d.get("unit") or "").strip()[:160]
    purpose = d.get("purpose") if d.get("purpose") in PURPOSES else "other"
    try:
        people = max(1, min(20, int(d.get("people") or 1)))
    except (TypeError, ValueError):
        people = 1
    note = re.sub(r"\s+", " ", str(d.get("note") or "")).strip()[:200]
    if len(name) < 2:
        return jsonify(ok=False, error="Bạn nhập họ tên"), 400
    if not re.match(r"^\+?\d{9,15}$", phone):
        return jsonify(ok=False, error="Số điện thoại chưa đúng"), 400
    units = {u["name"]: u["floor"] for u in _units(b)}
    if unit not in units:
        return jsonify(ok=False, error="Bạn chọn đơn vị cần đến trong danh sách"), 400
    t = now()
    code = _code(r["building"])
    ex("UPDATE x24_checkins SET name=?, phone=?, unit=?, floor=?, purpose=?, people=?, note=?, code=?, status='checked_in', checkin_at=?, updated_at=? WHERE id=?",
       (name, phone, unit, units[unit], purpose, people, note, code, t, t, row["id"]))
    try:  # giữ 90 ngày
        ex("DELETE FROM x24_checkins WHERE COALESCE(checkin_at, hello_at) < ?", (t - RETENTION_DAYS * 86400,))
    except Exception:
        pass
    xu = 0
    try:  # Túi Xu Go!: check-in toà nhà bằng tài khoản Xanh24 → Xu thưởng (mỗi ngày 1 lần)
        import tui_xu
        xu = tui_xu.earn_safe(row["account_id"], "building_checkin", r["token"]) if tui_xu.enabled() else 0
    except Exception as e:
        print(f"  (checkin xu: {type(e).__name__}: {e})")
    ps = None
    try:  # Trung tâm điều hành toà nhà: tạo lượt khách + mã QR ra vào trên điện thoại (server/console.py)
        import console
        ps = console.from_checkin(r["building"], {"name": name, "phone": phone, "unit": unit, "purpose": purpose, "people": people, "note": note}, token)
    except Exception as e:
        print(f"  (checkin mã ra vào: {type(e).__name__}: {e})")
    return jsonify(ok=True, code=code, unit=unit, floor=units[unit], xu=xu, **{"pass": ps})


@xc.route("/api/public/guest/<token>/kiosk")
def kiosk_state(token):
    """Kiosk hỏi: có khách nào vừa quét mã bằng tài khoản chưa, đã check-in chưa. Cần khoá kiosk k."""
    if not enabled():
        return jsonify(ok=True, who=None)
    k = str(request.args.get("k") or "")
    import x24_guest
    if not x24_guest.TOKEN_RE.match(token or "") or not hmac.compare_digest(k, kiosk_key(token)):
        return jsonify(ok=False), 403
    row = q("SELECT * FROM x24_checkins WHERE token=?", (token,), one=True)
    if not row:
        return jsonify(ok=True, who=None)
    out = {"greet": row["greet"], "status": row["status"]}
    if row["status"] == "checked_in":
        out.update(code=row["code"], unit=row["unit"], floor=row["floor"], people=row["people"] or 1)
    return jsonify(ok=True, who=out)


# ------------------------------------------------------------------ BQL / lễ tân
def admin_list(slug, days=2):
    if not enabled():
        return None
    rows = q("SELECT * FROM x24_checkins WHERE building=? AND status='checked_in' AND checkin_at>? ORDER BY checkin_at DESC LIMIT 300",
             (slug, now() - days * 86400))
    return [{"id": r["id"], "code": r["code"], "name": r["name"], "phone": r["phone"], "unit": r["unit"], "floor": r["floor"],
             "purpose": PURPOSES.get(r["purpose"], r["purpose"] or ""), "people": r["people"] or 1, "note": r["note"] or "",
             "screen": r["screen"] or "", "at": r["checkin_at"]} for r in rows]


def handoff_extra(token, slug):
    """Thêm vào phản hồi /api/public/guest/handoff: khoá kiosk + toà nhà có bật nhận diện / check-in không."""
    _, ident, chk = _features(slug)
    if not (enabled() and ident):
        return {"identify": False}
    return {"identify": True, "checkin": bool(chk), "kkey": kiosk_key(token)}
