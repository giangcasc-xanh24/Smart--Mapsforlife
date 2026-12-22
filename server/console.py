"""Trung tâm điều hành toà nhà (console.xanh24.com, hoặc xanh24.com/console): cổng quản trị cho đối tác toà nhà.

Ba vai trò, tài khoản riêng (bảng cs_users), KHÔNG dùng chung với tài khoản quản trị Xanh24 (users) hay tài khoản khách (cms_accounts):
- bql    Ban quản lý: toàn quyền trong toà nhà của mình.
- letan  Lễ tân / bảo vệ: khách ra vào, giao hàng, gọi doanh nghiệp, bàn giao ca (/console/front-desk).
- tenant Doanh nghiệp thuê: chỉ thấy khách của đơn vị mình, mời khách, duyệt khách (/console/tenant/visitors).
Quản trị viên Xanh24 (users, quyền devices.manage) đăng nhập cùng trang bằng tên đăng nhập quản trị, chọn được mọi toà nhà
và tạo tài khoản Ban quản lý đầu tiên.

Lượt khách (cs_visits): pending (chờ duyệt) → issued (đã cấp mã) → inside (trong toà nhà) → out (đã ra).
Ngoài ra rejected, revoked (thu hồi), expired (hết hạn). Mã QR là link /pass/<mã>, mã có chữ ký HMAC, hạn dùng nằm ở máy chủ
nên gia hạn / thu hồi có hiệu lực ngay. Quên quét ra thì tự đóng khi hết hạn và đánh dấu "chưa checkout".

Barrier (gói nâng cao, cần hạ tầng "gate"): POST /api/barrier/scan với khoá riêng từng cổng (X-Gate-Key). Chiều ra luôn mở.

Bảng cs_* chỉ tạo khi XANH24_CONSOLE=1 (SQL xem trước: server/migrations_main/0017_console.sql).
Thông báo, giao hàng, bật/tắt tính năng dùng bảng sb_* nên cần thêm XANH24_SB=1; huấn luyện Mai cần XANH24_MAI=1.
"""
import functools
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import jwt
from flask import Blueprint, Response, g, jsonify, request, send_from_directory

import sb
from auth import (check_password, has_perm, hash_password, login_failed, login_ok, login_throttled, password_problem)
from db import connect, ex, get_db, get_setting, now, q, set_setting

console = Blueprint("console", __name__)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web", "console")
VN = timezone(timedelta(hours=7))
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
ROLES = {"bql": "Ban quản lý", "letan": "Lễ tân / Bảo vệ", "tenant": "Doanh nghiệp thuê"}
STATUS = {"pending": "Chờ duyệt", "issued": "Đã cấp mã", "inside": "Đang trong toà nhà", "out": "Đã checkout",
          "expired": "Hết hạn", "rejected": "Từ chối", "revoked": "Đã thu hồi"}
PURPOSES = {"meeting": "Họp / làm việc", "interview": "Phỏng vấn", "delivery": "Giao nhận tài liệu", "visit": "Thăm người quen",
            "service": "Sửa chữa / dịch vụ", "other": "Khác"}
SOURCES = {"kiosk": "Kiosk", "desk": "Lễ tân", "tenant": "Doanh nghiệp mời"}
CONFIG = {"approval": 0, "long_stay_h": 4, "show_revenue": 1}
RETENTION_DAYS = 90
OFFLINE_SEC = 10 * 60
LATE_DELIVERY = 30 * 60
TTL, TTL_LONG = 12 * 3600, 30 * 86400
OTP_WINDOW = 300
OTP_FAILS, OTP_MAILS = 5, 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS cs_users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  role TEXT NOT NULL,
  unit TEXT DEFAULT '',
  name TEXT NOT NULL,
  email TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  password_hash TEXT NOT NULL,
  must_change INTEGER DEFAULT 1,
  active INTEGER DEFAULT 1,
  last_login INTEGER,
  created_at INTEGER, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS cs_users_b ON cs_users(building, role);
CREATE TABLE IF NOT EXISTS cs_visits(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  code TEXT NOT NULL,
  nonce TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'desk',
  ref TEXT DEFAULT '',
  name TEXT NOT NULL,
  phone TEXT DEFAULT '',
  unit TEXT NOT NULL,
  floor TEXT DEFAULT '',
  purpose TEXT DEFAULT 'other',
  people INTEGER DEFAULT 1,
  note TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'issued',
  reason TEXT DEFAULT '',
  valid_from INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  in_at INTEGER, out_at INTEGER,
  in_gate TEXT DEFAULT '', out_gate TEXT DEFAULT '',
  auto_closed INTEGER DEFAULT 0,
  decided_by TEXT DEFAULT '', decided_at INTEGER,
  created_at INTEGER NOT NULL, created_by TEXT DEFAULT '', updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS cs_visits_b ON cs_visits(building, valid_from);
CREATE INDEX IF NOT EXISTS cs_visits_s ON cs_visits(building, status);
CREATE TABLE IF NOT EXISTS cs_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  type TEXT NOT NULL,
  level TEXT DEFAULT 'info',
  title TEXT NOT NULL,
  detail TEXT DEFAULT '',
  ref INTEGER,
  actor TEXT DEFAULT '',
  status TEXT DEFAULT '',
  uid TEXT,
  at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS cs_events_b ON cs_events(building, at);
CREATE UNIQUE INDEX IF NOT EXISTS cs_events_uid ON cs_events(uid);
CREATE TABLE IF NOT EXISTS cs_gates(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  name TEXT NOT NULL,
  direction TEXT NOT NULL DEFAULT 'both',
  key_hash TEXT NOT NULL,
  active INTEGER DEFAULT 1,
  last_seen INTEGER,
  created_at INTEGER, created_by TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS cs_gates_k ON cs_gates(key_hash);
CREATE TABLE IF NOT EXISTS cs_handover(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  shift TEXT DEFAULT '',
  body TEXT NOT NULL,
  author TEXT DEFAULT '',
  at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS cs_handover_b ON cs_handover(building, at);
CREATE TABLE IF NOT EXISTS cs_ad_reviews(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  campaign_id INTEGER NOT NULL,
  decision TEXT NOT NULL,
  note TEXT DEFAULT '',
  author TEXT DEFAULT '',
  at INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS cs_ad_reviews_u ON cs_ad_reviews(building, campaign_id)
"""


def enabled():
    return os.environ.get("XANH24_CONSOLE", "").strip() == "1"


def init_console(log=print):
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
    log("  (Trung tâm điều hành toà nhà: đã bật, bảng cs_* sẵn sàng)")
    return True


# ------------------------------------------------------------------ tiện ích
def _err(msg, status=400, **kw):
    return jsonify(error=msg, **kw), status


def _body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def _txt(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _upd(sql, args):
    """UPDATE có điều kiện, trả số dòng đổi: hai lần quét cùng lúc chỉ một lần thắng."""
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.rowcount


def day_start(ts=None):
    d = datetime.fromtimestamp(now() if ts is None else ts, VN)
    return int(d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def parse_day(s):
    try:
        return int(datetime.strptime(str(s or "")[:10], "%Y-%m-%d").replace(tzinfo=VN).timestamp())
    except ValueError:
        return None


def hm(ts):
    return datetime.fromtimestamp(ts, VN).strftime("%H:%M %d/%m") if ts else ""


def phone_key(p):
    d = re.sub(r"\D", "", str(p or ""))
    return "0" + d[2:] if d.startswith("84") and len(d) >= 11 else d


def mask(p):
    p = str(p or "")
    return p[:3] + "****" + p[-3:] if len(p) >= 8 else ("****" if p else "")


def _key(purpose):
    # Khoá RIÊNG cho từng việc. Không ký bằng secret() trực tiếp: JWT đó sẽ được auth.py hiểu là phiên quản trị Xanh24.
    from auth import secret
    return hashlib.sha256(f"x24-console|{purpose}|{secret()}".encode()).hexdigest()


def config(slug):
    c = get_setting(f"console:{slug}", None)
    return {**CONFIG, **{k: v for k, v in (c if isinstance(c, dict) else {}).items() if k in CONFIG}}


def units(b):
    """[{name, floor, cat, phone, hours}] gộp đơn vị ở nhiều tầng."""
    out = {}
    for f in b.get("floors") or []:
        for u in f.get("units") or []:
            if not u.get("name"):
                continue
            x = out.setdefault(u["name"], {"name": u["name"], "floors": [], "cat": u.get("cat") or "", "phone": "", "hours": ""})
            fl = str(f.get("id") or "")
            if fl and fl not in x["floors"]:
                x["floors"].append(fl)
            x["phone"] = x["phone"] or str(u.get("phone") or "")
            x["hours"] = x["hours"] or str(u.get("hours") or "")
    for x in out.values():
        x["floor"] = ", ".join(x.pop("floors"))
    return list(out.values())


def log_event(slug, typ, title, detail="", level="info", ref=None, actor="", status="", uid=None, at=None):
    return ex("INSERT INTO cs_events(building,type,level,title,detail,ref,actor,status,uid,at) VALUES(?,?,?,?,?,?,?,?,?,?)",
              (slug, typ, level, title[:200], detail[:600], ref, actor[:80], status, uid, at or now()))


def _actor():
    c = g.cs
    return c["name"]


# ------------------------------------------------------------------ đăng nhập
def _pv(row):
    return hashlib.sha256(("pv|" + str(row["password_hash"])).encode()).hexdigest()[:16]


def _issue(kind, row, long=False, otp=False):
    t = int(time.time())
    return jwt.encode({"k": kind, "id": row["id"], "pv": _pv(row), "otp": 1 if otp else 0, "iat": t, "exp": t + (TTL_LONG if long else TTL)}, _key("jwt"), algorithm="HS256")


def _who():
    """Người đang đăng nhập → dict, hoặc None. Đọc lại CSDL mỗi lần: khoá tài khoản / đổi mật khẩu có hiệu lực ngay."""
    h = request.headers.get("Authorization", "")
    if not h.startswith("Bearer "):
        return None
    try:
        c = jwt.decode(h[7:], _key("jwt"), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if c.get("k") == "admin":
        r = q("SELECT * FROM users WHERE id=? AND active=1", (int(c["id"]),), one=True)
        if not r or not hmac.compare_digest(_pv(r), str(c.get("pv"))) or not has_perm(r, "devices.manage"):
            return None
        bs = sorted(sb.buildings())
        want = request.headers.get("X-Building") or request.args.get("b") or ""
        return {"kind": "admin", "id": r["id"], "name": r["full_name"] or r["username"], "role": "bql", "unit": "", "row": r,
                "building": want if want in bs else ("ocean-park" if "ocean-park" in bs else (bs[0] if bs else ""))}
    r = q("SELECT * FROM cs_users WHERE id=? AND active=1", (int(c.get("id") or 0),), one=True)
    if not r or not hmac.compare_digest(_pv(r), str(c.get("pv"))):
        return None
    return {"kind": "user", "id": r["id"], "name": r["name"], "role": r["role"], "unit": r["unit"] or "", "row": r, "building": r["building"],
            "otp": bool(c.get("otp")) and int(c.get("iat") or 0) > time.time() - 900}


def need(*roles):
    """Yêu cầu đăng nhập; roles rỗng = mọi vai trò. Gắn g.cs (người) và g.b (hồ sơ toà nhà)."""
    def deco(fn):
        @functools.wraps(fn)
        def w(*a, **kw):
            if not enabled():
                return _err("Trung tâm điều hành chưa bật trên máy chủ (cần đặt XANH24_CONSOLE=1)", 503, code="off")
            c = _who()
            if not c:
                return _err("Phiên đăng nhập đã hết, bạn đăng nhập lại nhé", 401)
            if roles and c["role"] not in roles:
                return _err("Tài khoản của bạn không có quyền dùng mục này", 403)
            b, _ = sb.building(c["building"])
            if not b:
                return _err("Không tìm thấy hồ sơ toà nhà", 404)
            g.cs, g.b, g.slug = c, b, c["building"]
            return fn(*a, **kw)
        return w
    return deco


def _find_user(ident):
    ident = str(ident or "").strip().lower()[:120]
    if "@" in ident:
        return q("SELECT * FROM cs_users WHERE LOWER(email)=? AND active=1", (ident,), one=True)
    p = phone_key(ident)
    return q("SELECT * FROM cs_users WHERE phone=? AND active=1", (p,), one=True) if len(p) >= 9 and re.fullmatch(r"[\d\s+().-]+", ident) else None


def _me():
    c = g.cs
    b = g.b
    out = {"name": c["name"], "role": c["role"], "role_label": "Quản trị Xanh24" if c["kind"] == "admin" else ROLES[c["role"]], "unit": c["unit"],
           "admin": c["kind"] == "admin", "must_change": bool(c["kind"] == "user" and c["row"]["must_change"]), "otp": bool(c.get("otp")),
           "building": {"slug": g.slug, "name": b.get("display_name") or b.get("name"), "address": b.get("address") or "",
                        "short": b.get("short") or b.get("name")},
           "config": config(g.slug), "purposes": PURPOSES, "statuses": STATUS,
           "on": {"sb": sb.enabled(), "mai": _mai_on(), "barrier": barrier_on(b), "delivery": sb.feature_state(b)["delivery"]["on"]}}
    if c["kind"] == "admin":
        out["buildings"] = [{"slug": s, "name": x.get("display_name") or x.get("name") or s} for s, x in sorted(sb.buildings().items())]
    if c["role"] == "tenant":
        u = next((x for x in units(b) if x["name"] == c["unit"]), None)
        out["floor"] = u["floor"] if u else ""
    return out


def _mai_on():
    try:
        import sb_mai
        return sb_mai.enabled()
    except Exception:
        return False


def _logged_in(kind, row, long, otp=False):
    if kind == "user":
        ex("UPDATE cs_users SET last_login=? WHERE id=?", (now(), row["id"]))
        log_event(row["building"], "auth.login", f"{row['name']} đăng nhập", ROLES[row["role"]], actor=row["name"])
    return jsonify(ok=True, token=_issue(kind, row, long, otp), otp=otp, role=row["role"] if kind == "user" else "bql")


@console.route("/api/console/login", methods=["POST"])
def login():
    if not enabled():
        return _err("Trung tâm điều hành chưa bật trên máy chủ (cần đặt XANH24_CONSOLE=1)", 503, code="off")
    d = _body()
    ident, pw = str(d.get("login") or "").strip(), str(d.get("password") or "")
    key = f"cs|{request.remote_addr}|{ident.lower()}"
    wait = login_throttled(key)
    if wait:
        return _err(f"Sai quá nhiều lần, thử lại sau {wait} giây", 429)
    kind, row = "user", _find_user(ident)
    if not row and ident and "@" not in ident:
        r = q("SELECT * FROM users WHERE LOWER(username)=? AND active=1", (ident.lower(),), one=True)
        if r and has_perm(r, "devices.manage"):
            kind, row = "admin", r
    if not row or not check_password(row["password_hash"], pw):
        login_failed(key)
        return _err("Email, số điện thoại hoặc mật khẩu chưa đúng", 401)
    login_ok(key)
    return _logged_in(kind, row, bool(d.get("remember")))


def _otp(row, w):
    # gắn với mật khẩu và lần đăng nhập gần nhất: dùng xong là mã hết hiệu lực
    msg = f"{row['id']}|{_pv(row)}|{row['last_login'] or 0}|{w}".encode()
    return f"{int.from_bytes(hmac.new(_key('otp').encode(), msg, hashlib.sha256).digest()[:6], 'big') % 1_000_000:06d}"


def _count(typ, uid, sec=3600):
    r = q("SELECT COUNT(*) AS n FROM cs_events WHERE type=? AND ref=? AND at>?", (typ, uid, now() - sec), one=True)
    return int(r["n"] if r else 0)


@console.route("/api/console/otp", methods=["POST"])
def otp_send():
    """Gửi mã 6 số qua email. Trả lời giống nhau dù tài khoản có tồn tại hay không."""
    if not enabled():
        return _err("Trung tâm điều hành chưa bật", 503, code="off")
    import go_mail
    if not go_mail.ready():
        return _err("Máy chủ chưa cấu hình gửi email nên chưa dùng được mã OTP. Bạn đăng nhập bằng mật khẩu nhé.", 503)
    row = _find_user(_body().get("login"))
    if row and row["email"] and _count("auth.otp", row["id"]) < OTP_MAILS:
        log_event(row["building"], "auth.otp", f"Gửi mã OTP cho {row['name']}", ref=row["id"], actor=row["name"])
        code = _otp(row, now() // OTP_WINDOW)
        text, html = go_mail.compose("Mã đăng nhập Trung tâm điều hành", [f"Mã đăng nhập của bạn là {code}, dùng được trong khoảng 10 phút.",
                                                                       "Nếu không phải bạn yêu cầu, hãy bỏ qua thư này."])
        try:
            go_mail.deliver(row["email"], f"{code} là mã đăng nhập Xanh24 Go!", text, html)
        except Exception as e:
            print(f"  (console: gửi OTP lỗi {type(e).__name__})")
            return _err("Chưa gửi được email, bạn thử lại sau ít phút", 502)
    return jsonify(ok=True, message="Nếu thông tin khớp với một tài khoản có email, mã 6 số vừa được gửi tới email đó.")


@console.route("/api/console/otp/login", methods=["POST"])
def otp_login():
    if not enabled():
        return _err("Trung tâm điều hành chưa bật", 503, code="off")
    d = _body()
    row, code = _find_user(d.get("login")), re.sub(r"\D", "", str(d.get("code") or ""))
    if row and _count("auth.otp_fail", row["id"]) >= OTP_FAILS:
        return _err("Nhập sai mã quá nhiều lần, thử lại sau 1 giờ hoặc dùng mật khẩu", 429)
    w = now() // OTP_WINDOW
    if not row or len(code) != 6 or not any(hmac.compare_digest(_otp(row, w - i), code) for i in range(3)):
        if row:
            log_event(row["building"], "auth.otp_fail", f"Nhập sai mã OTP: {row['name']}", level="warn", ref=row["id"])
        return _err("Mã chưa đúng hoặc đã hết hạn", 401)
    return _logged_in("user", row, bool(d.get("remember")), otp=True)


@console.route("/api/console/me")
@need()
def me():
    return jsonify(ok=True, **_me())


@console.route("/api/console/password", methods=["POST"])
@need()
def change_password():
    if g.cs["kind"] != "user":
        return _err("Tài khoản quản trị Xanh24 đổi mật khẩu ở trang /admin")
    d, row = _body(), g.cs["row"]
    # vừa đăng nhập bằng mã OTP (15 phút) thì đặt mật khẩu mới được ngay: đây là đường "Quên mật khẩu"
    if not g.cs["otp"] and not check_password(row["password_hash"], str(d.get("old") or "")):
        return _err("Mật khẩu hiện tại chưa đúng", 403)
    p = password_problem(d.get("new"))
    if p:
        return _err(p)
    ex("UPDATE cs_users SET password_hash=?, must_change=0 WHERE id=?", (hash_password(d["new"]), row["id"]))
    log_event(g.slug, "auth.password", f"{row['name']} đổi mật khẩu", actor=row["name"])
    return jsonify(ok=True, token=_issue("user", q("SELECT * FROM cs_users WHERE id=?", (row["id"],), one=True), True))


# ------------------------------------------------------------------ lượt khách
def _sig(vid, nonce):
    n = int.from_bytes(hmac.new(_key("pass").encode(), f"{vid}|{nonce}".encode(), hashlib.sha256).digest()[:10], "big")
    return f"{n % 10**16:016d}"


def pass_token(v):
    """Mã chỉ gồm chữ số và gạch nối: máy quét USB gõ như bàn phím, nếu máy tính đang bật bộ gõ tiếng Việt (UniKey, Telex)
    thì chữ cái bị bỏ dấu sai ("aa" → "â"), chữ số thì không."""
    return f"{v['id']}-{v['nonce']}-{_sig(v['id'], v['nonce'])}"


def pass_url(v):
    return f"{sb._public_base()}/pass/{pass_token(v)}"


PASS_RE = re.compile(r"(?<!\d)(\d{1,12})-(\d{10})-(\d{16})(?!\d)")


def visit_by_pass(s):
    """Link /pass/<mã> hoặc chỉ mã (đầu đọc trả nguyên nội dung QR) → lượt khách, None nếu chữ ký sai."""
    m = PASS_RE.search(str(s or "")[:400])
    if not m or not hmac.compare_digest(_sig(m[1], m[2]), m[3]):
        return None
    r = q("SELECT * FROM cs_visits WHERE id=?", (int(m[1]),), one=True)
    return r if r and hmac.compare_digest(r["nonce"], m[2]) else None


def scan_visit(slug, text):
    """Cách hiểu mã QR dùng chung cho mọi máy quét (máy tính lễ tân, kiosk): chuỗi máy quét gõ ra → lượt khách của toà nhà.
    Nhận: link hoặc mã /pass/<mã>; link /guest/<token> của phiên check-in với Mai (x24_checkin); mã CI-1234; mã K-1234."""
    s = str(text or "").strip()[:400]
    v = visit_by_pass(s)
    if v:
        return v if v["building"] == slug else None
    ck = None
    try:
        import x24_checkin
        if x24_checkin.enabled():
            m = re.search(r"/guest/([A-Za-z0-9_-]{8,80})", s)
            if m:
                ck = q("SELECT * FROM x24_checkins WHERE token=? AND building=? AND status='checked_in'", (m[1], slug), one=True)
            m = re.fullmatch(r"(?i)CI-([0-9A-F]{4,6})", s)
            if m:
                ck = q("SELECT * FROM x24_checkins WHERE code=? AND building=? AND status='checked_in' AND checkin_at>? ORDER BY id DESC LIMIT 1",
                       (s.upper(), slug, day_start()), one=True)
    except Exception as e:
        print(f"  (console: tra mã check-in {type(e).__name__})")
    if ck:
        if (ck["checkin_at"] or 0) >= day_start():
            from_checkin(slug, dict(ck), ck["token"])  # check-in trước khi bật trung tâm điều hành: tạo lượt khách lúc này
        return q("SELECT * FROM cs_visits WHERE building=? AND ref=? AND source='kiosk'", (slug, ck["token"]), one=True)
    m = re.fullmatch(r"(?i)(?:K-?)?(\d{4})", s)
    return q("SELECT * FROM cs_visits WHERE building=? AND code=? ORDER BY id DESC LIMIT 1", (slug, "K-" + m[1]), one=True) if m else None


BOUNCE_SEC = 8
AUTO_OUT_SEC = 60  # chế độ Tự động: vừa ghi vào thì chưa ghi ra, tránh khách để điện thoại trên máy quét hoặc quét thử lại


def toggle_scan(slug, v, gate, actor, mode="auto"):
    """Một lần quét tại quầy: đã cấp mã → ghi VÀO, đang trong toà nhà → ghi RA. mode "in" / "out" ép một chiều.
    Quét lặp ngay sau đó (8 giây; chế độ tự động 60 giây) không đổi trạng thái. Trả {ok, action, reason, again}."""
    t = now()
    if not v:
        log_event(slug, "scan.fail", f"{gate} · Quét thất bại: mã không có trong toà nhà", level="warn", actor=actor)
        return {"ok": False, "action": "", "reason": "Mã này không có trong danh sách khách của toà nhà"}
    wait = BOUNCE_SEC if mode in ("in", "out") else AUTO_OUT_SEC
    if v["status"] == "inside" and t - (v["in_at"] or 0) < wait:
        return {"ok": True, "action": "in", "reason": "", "again": True}
    if v["status"] == "out" and t - (v["out_at"] or 0) < wait:
        return {"ok": True, "action": "out", "reason": "", "again": True}
    act = mode if mode in ("in", "out") else ("out" if v["status"] == "inside" else "in")
    if act == "out":
        why = "" if v["status"] == "inside" else ("Khách chưa có lượt vào" if v["status"] in ("issued", "pending") else f"Không ghi ra được: {STATUS[v['status']].lower()}")
        ok = not why and _leave(slug, v, actor, gate)
    else:
        why = deny_reason(v, t)
        ok = not why and _enter(slug, v, actor, gate)
    if not ok:
        why = why or "Lượt khách vừa được ghi ở máy khác"
        log_event(slug, "scan.fail", f"{gate} · {v['name']}: {why}", level="warn", ref=v["id"], actor=actor)
    return {"ok": bool(ok), "action": act, "reason": why}


def _qr(v):
    import go_qr
    try:
        return go_qr.encode(pass_url(v))
    except ValueError:
        return None


def new_visit(slug, b, d, source, status, actor="", ref="", valid_from=None):
    """Tạo lượt khách. Trả (dòng, lỗi). Hạn mã: hết ngày hẹn."""
    name, unit = _txt(d.get("name"), 120), _txt(d.get("unit"), 160)
    phone = phone_key(d.get("phone"))
    u = next((x for x in units(b) if x["name"] == unit), None)
    if len(name) < 2:
        return None, "Nhập họ tên khách"
    if not u:
        return None, "Chọn doanh nghiệp trong danh bạ toà nhà"
    if phone and not re.fullmatch(r"0\d{8,10}", phone):
        return None, "Số điện thoại chưa đúng"
    try:
        people = max(1, min(50, int(d.get("people") or 1)))
    except (TypeError, ValueError):
        people = 1
    t = now()
    vf = max(valid_from or t, day_start(t))
    code = ""
    for _ in range(30):
        code = "K-" + "".join(secrets.choice("23456789") for _ in range(4))
        if not q("SELECT 1 FROM cs_visits WHERE building=? AND code=? AND expires_at>?", (slug, code, t), one=True):
            break
    vid = ex("INSERT INTO cs_visits(building,code,nonce,source,ref,name,phone,unit,floor,purpose,people,note,status,valid_from,expires_at,created_at,created_by,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (slug, code, "".join(secrets.choice("0123456789") for _ in range(10)), source, ref, name, phone, unit, u["floor"], d.get("purpose") if d.get("purpose") in PURPOSES else "other",
              people, _txt(d.get("note"), 200), status, vf, day_start(vf) + 86400 - 1, t, actor, t))
    v = q("SELECT * FROM cs_visits WHERE id=?", (vid,), one=True)
    log_event(slug, "visit.new", f"{name} đăng ký gặp {unit}", f"{SOURCES[source]} · {STATUS[status]}", ref=vid, actor=actor)
    if status == "pending":
        _mail_tenant(slug, unit, f"Khách {name} chờ bạn duyệt", [f"{name} ({people} người) đăng ký đến gặp {unit}. Mục đích: {PURPOSES.get(v['purpose'], '')}.",
                                                             "Bạn duyệt hoặc từ chối trong Trung tâm điều hành."])
    return v, None


def _mail_tenant(slug, unit, title, paras):
    """Báo doanh nghiệp qua email nếu đơn vị có tài khoản và máy chủ gửi được thư. Lỗi thư không làm hỏng thao tác."""
    import go_mail
    try:
        if not go_mail.ready():
            return 0
        rows = q("SELECT email FROM cs_users WHERE building=? AND role='tenant' AND unit=? AND active=1 AND email<>'' LIMIT 3", (slug, unit))
        text, html = go_mail.compose(title, paras, ("Mở trang duyệt khách", sb._public_base() + "/console/tenant/visitors"))
        for r in rows:
            go_mail.deliver(r["email"], title, text, html)
        return len(rows)
    except Exception as e:
        print(f"  (console: gửi thư cho doanh nghiệp lỗi {type(e).__name__})")
        return 0


def from_checkin(slug, d, ref):
    """Khách check-in bằng tài khoản Xanh24 với Mai trên kiosk (x24_checkin.py) → lượt khách + mã QR về điện thoại."""
    if not enabled():
        return None
    b, _ = sb.building(slug)
    v = q("SELECT * FROM cs_visits WHERE building=? AND ref=? AND source='kiosk'", (slug, ref), one=True)
    if not v:
        st = "pending" if config(slug)["approval"] else "issued"
        v, err = new_visit(slug, b, d, "kiosk", st, ref=ref)
        if err:  # số nước ngoài: vẫn cấp mã, số đầy đủ còn trong danh sách check-in
            v, err = new_visit(slug, b, {**d, "phone": ""}, "kiosk", st, ref=ref)
        if err:
            return None
    return {"url": "/pass/" + pass_token(v), "status": v["status"]}


def pass_of(ref):
    if not enabled() or not ref:
        return None
    v = q("SELECT * FROM cs_visits WHERE ref=? AND source='kiosk'", (ref,), one=True)
    return {"url": "/pass/" + pass_token(v), "status": v["status"]} if v else None


_swept = {}


def sweep(slug, force=False):
    """Đóng lượt hết hạn (quên quét ra), xoá dữ liệu khách quá 90 ngày. Tối đa 1 lần/phút mỗi toà nhà."""
    t = now()
    if not force and t - _swept.get(slug, 0) < 60:
        return
    _swept[slug] = t
    n = _upd("UPDATE cs_visits SET status='out', out_at=expires_at, auto_closed=1, updated_at=? WHERE building=? AND status='inside' AND expires_at<?", (t, slug, t))
    if n:
        log_event(slug, "visit.auto_out", f"Tự đóng {n} lượt khách chưa quét ra", level="warn")
    _upd("UPDATE cs_visits SET status='expired', updated_at=? WHERE building=? AND status IN ('pending','issued') AND expires_at<?", (t, slug, t))
    _upd("DELETE FROM cs_visits WHERE building=? AND valid_from<?", (slug, t - RETENTION_DAYS * 86400))
    _upd("DELETE FROM cs_events WHERE building=? AND at<?", (slug, t - RETENTION_DAYS * 86400))


def _visit(v):
    return {"id": v["id"], "code": v["code"], "name": v["name"], "phone": mask(v["phone"]), "unit": v["unit"], "floor": v["floor"] or "",
            "purpose": PURPOSES.get(v["purpose"], ""), "people": v["people"] or 1, "note": v["note"] or "", "source": SOURCES.get(v["source"], ""),
            "status": v["status"], "status_text": STATUS.get(v["status"], v["status"]), "reason": v["reason"] or "", "valid_from": v["valid_from"],
            "expires_at": v["expires_at"], "in_at": v["in_at"], "out_at": v["out_at"], "in_gate": v["in_gate"] or "", "out_gate": v["out_gate"] or "",
            "auto_closed": bool(v["auto_closed"]), "created_at": v["created_at"], "decided_by": v["decided_by"] or ""}


def _set(v, frm, to, actor, at=None, gate="", reason=""):
    """Chuyển trạng thái nguyên tử. frm: tuple trạng thái cho phép. Trả True nếu chính lần này đổi được."""
    t = at or now()
    marks = ",".join("?" * len(frm))
    sets, args = ["status=?", "updated_at=?"], [to, now()]
    if to == "inside":
        sets += ["in_at=?", "in_gate=?"]; args += [t, gate]
    elif to == "out":
        sets += ["out_at=?", "out_gate=?"]; args += [t, gate]
    else:
        sets += ["decided_by=?", "decided_at=?", "reason=?"]; args += [actor, t, reason]
    return _upd(f"UPDATE cs_visits SET {','.join(sets)} WHERE id=? AND status IN ({marks})", (*args, v["id"], *frm)) == 1


def _scoped(vid):
    v = q("SELECT * FROM cs_visits WHERE id=? AND building=?", (vid, g.slug), one=True)
    return v if v and (g.cs["role"] != "tenant" or v["unit"] == g.cs["unit"]) else None


@console.route("/api/console/visits", methods=["GET", "POST"])
@need()
def visits():
    slug, role = g.slug, g.cs["role"]
    sweep(slug)
    if request.method == "POST":
        d = _body()
        t = now()
        if role == "tenant":
            d["unit"] = g.cs["unit"]
            vf = parse_day(d.get("day")) or day_start(t)
            if not day_start(t) <= vf <= t + 60 * 86400:
                return _err("Ngày hẹn phải từ hôm nay tới 60 ngày sau")
            v, err = new_visit(slug, g.b, d, "tenant", "issued", _actor(), valid_from=vf if vf > t else None)
        else:
            enter = bool(d.get("enter"))
            pend = bool(config(slug)["approval"]) and not enter
            v, err = new_visit(slug, g.b, d, "desk", "pending" if pend else "issued", _actor())
            if v and enter:
                _enter(slug, v, _actor(), "Lễ tân")
                v = _scoped(v["id"])
        if err:
            return _err(err)
        return jsonify(ok=True, visit=_visit(v), pass_url=pass_url(v), qr=_qr(v)), 201
    a = request.args
    where, args = ["building=?"], [slug]
    if role == "tenant":
        where.append("unit=?"); args.append(g.cs["unit"])
    scope = a.get("scope") or "today"
    d0 = day_start()
    if scope == "inside":
        where.append("status='inside'")
    elif scope == "pending":
        where.append("status='pending'")
    elif scope == "upcoming":
        where.append("valid_from>=? AND status='issued'"); args.append(d0 + 86400)
    elif scope == "history":
        f = parse_day(a.get("from")) or d0 - 6 * 86400
        to = (parse_day(a.get("to")) or d0) + 86400
        where.append("valid_from>=? AND valid_from<?"); args += [f, to]
    else:
        where.append("((valid_from>=? AND valid_from<?) OR status='inside')"); args += [d0, d0 + 86400]
    rows = q(f"SELECT * FROM cs_visits WHERE {' AND '.join(where)} ORDER BY COALESCE(in_at, valid_from) DESC, id DESC LIMIT 500", tuple(args))
    kw = sb._norm(a.get("q"))
    items = [_visit(r) for r in rows if not kw or kw in sb._norm(f"{r['name']} {r['unit']} {r['code']} {r['phone']}")]
    return jsonify(ok=True, items=items, server_time=now())


@console.route("/api/console/scan", methods=["POST"])
@need("bql", "letan")
def desk_scan():
    """Máy quét QR cắm USB vào máy tính: trang gửi nguyên chuỗi máy quét gõ ra, máy chủ ghi vào / ra ngay."""
    d = _body()
    v = scan_visit(g.slug, d.get("qr"))
    r = toggle_scan(g.slug, v, "Máy quét tại quầy", _actor(), d.get("mode"))
    other = None if v else visit_by_pass(d.get("qr"))
    if other and other["building"] != g.slug:  # chọn nhầm toà nhà ở góc trên: nói rõ thay vì "không có trong danh sách"
        b = sb.building(other["building"])[0] or {}
        r["reason"] = (f"Mã này của {b.get('display_name') or b.get('name') or other['building']}. Chọn đúng toà nhà ở góc trên rồi quét lại"
                       if g.cs["kind"] == "admin" else "Mã này của toà nhà khác")
    return jsonify(**r) if not v else jsonify(**r, visit=_visit(_scoped(v["id"])))


def deny_reason(v, t):
    """Vì sao mã không vào được lúc này; "" = vào được."""
    st = v["status"]
    if st == "pending":
        return "Khách chưa được doanh nghiệp duyệt"
    if st == "inside":
        return "Mã đang được dùng: khách này đã ở trong toà nhà"
    if st == "out":
        return "Khách đã checkout, mã không dùng lại được"
    if st in ("rejected", "revoked"):
        return "Mã đã bị từ chối hoặc thu hồi"
    if st == "expired" or v["expires_at"] < t:
        return "Mã đã hết hạn"
    if v["valid_from"] > t and day_start(v["valid_from"]) > day_start(t):
        return "Chưa đến ngày hẹn"
    return "" if st == "issued" else "Mã không hợp lệ"


def _enter(slug, v, actor, gate, at=None):
    if not _set(v, ("issued",), "inside", actor, at, gate):
        return False
    log_event(slug, "visit.in", f"{v['name']} vào gặp {v['unit']}", f"{gate} · tầng {v['floor']}", ref=v["id"], actor=actor, at=at)
    return True


def _leave(slug, v, actor, gate, at=None):
    if not _set(v, ("inside",), "out", actor, at, gate):
        return False
    log_event(slug, "visit.out", f"{v['name']} đã ra", f"{gate} · {v['unit']}", ref=v["id"], actor=actor, at=at)
    return True


@console.route("/api/console/visits/<int:vid>/<action>", methods=["POST"])
@need()
def visit_action(vid, action):
    v = _scoped(vid)
    if not v:
        return _err("Không tìm thấy lượt khách", 404)
    role, slug, who, t = g.cs["role"], g.slug, _actor(), now()
    d = _body()
    done = False
    if action == "approve":
        done = _set(v, ("pending",), "issued", who)
        if done:
            log_event(slug, "visit.approved", f"{who} duyệt khách {v['name']}", v["unit"], ref=vid, actor=who)
    elif action == "reject":
        reason = _txt(d.get("reason"), 160)
        done = _set(v, ("pending",), "rejected", who, reason=reason)
        if done:
            log_event(slug, "visit.rejected", f"{who} từ chối khách {v['name']}", reason or v["unit"], level="warn", ref=vid, actor=who)
    elif action == "revoke":
        done = _set(v, ("pending", "issued"), "revoked", who, reason=_txt(d.get("reason"), 160))
        if done:
            log_event(slug, "visit.revoked", f"{who} thu hồi mã của {v['name']}", v["unit"], level="warn", ref=vid, actor=who)
    elif action == "reveal":  # xem số điện thoại đầy đủ: luôn ghi nhật ký
        log_event(slug, "privacy.phone", f"{who} xem số điện thoại của {v['name']}", v["unit"], ref=vid, actor=who)
        return jsonify(ok=True, phone=v["phone"] or "")
    elif role == "tenant":
        return _err("Chỉ lễ tân hoặc Ban quản lý ghi vào / ra", 403)
    elif action == "in":
        why = deny_reason(v, t)
        if why:
            return _err(why, 409)
        done = _enter(slug, v, who, "Lễ tân")
    elif action == "out":
        done = _leave(slug, v, who, "Lễ tân")
    elif action == "extend":
        done = _upd("UPDATE cs_visits SET expires_at=?, updated_at=? WHERE id=? AND status IN ('issued','inside')", (day_start(t) + 2 * 86400 - 1, t, vid)) == 1
        if done:
            log_event(slug, "visit.extend", f"{who} gia hạn mã của {v['name']} tới hết ngày mai", v["unit"], ref=vid, actor=who)
    else:
        return _err("Thao tác không hợp lệ")
    if not done:
        return _err("Lượt khách vừa đổi trạng thái, tải lại để xem mới nhất", 409, code="stale")
    return jsonify(ok=True, visit=_visit(_scoped(vid)))


@console.route("/api/console/visits/<int:vid>/badge")
@need()
def visit_badge(vid):
    """Dữ liệu in thẻ giấy / hiện QR: không có số điện thoại."""
    v = _scoped(vid)
    if not v:
        return _err("Không tìm thấy lượt khách", 404)
    if v["status"] not in ("issued", "inside"):
        return _err("Chỉ in thẻ cho mã còn hiệu lực", 409)
    return jsonify(ok=True, visit=_visit(v), pass_url=pass_url(v), qr=_qr(v), building=g.b.get("display_name") or g.b.get("name"))


# ------------------------------------------------------------------ mã QR trên điện thoại khách
@console.route("/pass/<token>")
def pass_page(token):
    r = send_from_directory(WEB, "pass.html")
    r.headers.update({"Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"})
    return r


@console.route("/api/public/pass/<token>")
def pass_api(token):
    v = visit_by_pass(token) if enabled() else None
    if not v:
        return _err("Không tìm thấy mã này", 404)
    if v["status"] in ("pending", "issued", "inside") and v["expires_at"] < now():
        sweep(v["building"], force=True)
        v = visit_by_pass(token)
    b, _ = sb.building(v["building"])
    live = v["status"] in ("issued", "inside")
    r = jsonify(ok=True, name=v["name"], unit=v["unit"], floor=v["floor"], people=v["people"], code=v["code"], status=v["status"],
                status_text=STATUS[v["status"]], reason=v["reason"] if v["status"] == "rejected" else "", valid_from=v["valid_from"], expires_at=v["expires_at"], in_at=v["in_at"], out_at=v["out_at"],
                building=(b or {}).get("display_name") or (b or {}).get("name") or "", address=(b or {}).get("address") or "", qr=_qr(v) if live else None)
    r.headers["Cache-Control"] = "no-store"
    return r


# ------------------------------------------------------------------ barrier
def barrier_on(b):
    return sb.feature_state(b)["barrier"]["on"]


def _scan(gate, slug, d):
    t = now()
    sid = _txt(d.get("scan_id"), 60)
    uid = f"g{gate['id']}:{sid}" if sid else None
    if uid:  # cổng gửi lại vì mất mạng: trả đúng kết quả cũ, không tính hai lần
        old = q("SELECT detail FROM cs_events WHERE uid=?", (uid,), one=True)
        if old:
            return json.loads(old["detail"])
    offline = bool(d.get("offline"))
    try:
        at = int(d.get("at") or t) if offline else t
    except (TypeError, ValueError):
        at = t
    at = max(t - 2 * 86400, min(t, at))
    v = visit_by_pass(d.get("qr"))
    if v and v["building"] != slug:
        v = None
    way = gate["direction"]
    if way == "both":
        way = d.get("direction") if d.get("direction") in ("in", "out") else ("out" if v and v["status"] == "inside" else "in")
    res = {"open": False, "direction": way, "reason": "", "name": v["name"] if v else "", "unit": v["unit"] if v else "", "floor": v["floor"] if v else ""}
    if way == "out":  # chiều ra không bao giờ giữ người lại
        res["open"] = True
        if not v:
            res["reason"] = "Mã không đọc được, vẫn mở chiều ra"
        elif not _leave(slug, v, "Barrier", gate["name"], at):
            res["reason"] = "Khách chưa có lượt vào, kiểm tra quét nhầm chiều" if v["status"] == "issued" else "Lượt này đã kết thúc trước đó"
    elif not v:
        res["reason"] = "Mã QR không hợp lệ"
    else:
        res["reason"] = deny_reason(v, at)
        if not res["reason"]:
            res["open"] = _enter(slug, v, "Barrier", gate["name"], at)
            if not res["open"]:
                res["reason"] = "Mã vừa được dùng ở cổng khác"
    title = (f"Quét thất bại: {res['reason']}" if not res["open"] else res["reason"]) or f"Quét {'ra' if way == 'out' else 'vào'} thành công"
    try:
        log_event(slug, "scan.fail" if res["reason"] else "scan.ok", f"{gate['name']} · {title}", json.dumps(res, ensure_ascii=False),
                  level="warn" if res["reason"] else "info", ref=v["id"] if v else None, actor="Barrier" + (" (đồng bộ sau mất mạng)" if offline else ""), uid=uid, at=at)
    except Exception as e:  # hai bản tin trùng scan_id tới cùng lúc
        print(f"  (barrier: ghi nhật ký {type(e).__name__})")
    return res


@console.route("/api/barrier/scan", methods=["POST"])
def barrier_scan():
    """Bộ điều khiển barrier gọi khi đầu đọc quét mã.
    Header X-Gate-Key. Body {qr, scan_id, direction?: in|out} → {ok, open, reason, ...}.
    Mất mạng: cổng giữ lại và gửi {scans: [{qr, scan_id, at, offline: true}, …]} khi có mạng."""
    if not enabled():
        return _err("Chưa bật", 503)
    k = request.headers.get("X-Gate-Key") or ""
    gate = q("SELECT * FROM cs_gates WHERE key_hash=? AND active=1", (hashlib.sha256(k.encode()).hexdigest(),), one=True) if k else None
    if not gate:
        return _err("Khoá cổng không hợp lệ", 401)
    slug = gate["building"]
    b, _ = sb.building(slug)
    if not b or not barrier_on(b):
        return _err("Toà nhà chưa mở gói barrier", 403)
    d = _body()
    ex("UPDATE cs_gates SET last_seen=? WHERE id=?", (now(), gate["id"]))
    if isinstance(d.get("scans"), list):
        items = sorted((x for x in d["scans"][:200] if isinstance(x, dict)), key=lambda x: str(x.get("at") or "").zfill(12))
        return jsonify(ok=True, results=[dict(_scan(gate, slug, {**x, "offline": True}), scan_id=x.get("scan_id")) for x in items])
    return jsonify(ok=True, **_scan(gate, slug, d))


@console.route("/api/console/gates", methods=["GET", "POST"])
@need("bql")
def gates():
    if request.method == "GET":
        return jsonify(items=[{k: r[k] for k in ("id", "name", "direction", "last_seen", "active")} for r in
                              q("SELECT * FROM cs_gates WHERE building=? AND active=1 ORDER BY id", (g.slug,))], barrier=sb.feature_state(g.b)["barrier"])
    if not barrier_on(g.b):
        return _err("Toà nhà chưa mở gói barrier", 403)
    d = _body()
    name = _txt(d.get("name"), 60)
    if len(name) < 2:
        return _err("Nhập tên cổng")
    key = "gk_" + secrets.token_urlsafe(24)
    gid = ex("INSERT INTO cs_gates(building,name,direction,key_hash,created_at,created_by) VALUES(?,?,?,?,?,?)",
             (g.slug, name, d.get("direction") if d.get("direction") in ("in", "out", "both") else "both", hashlib.sha256(key.encode()).hexdigest(), now(), _actor()))
    log_event(g.slug, "admin.gate", f"{_actor()} thêm cổng {name}", actor=_actor())
    return jsonify(ok=True, id=gid, key=key), 201


@console.route("/api/console/gates/<int:gid>", methods=["DELETE"])
@need("bql")
def gate_del(gid):
    if _upd("UPDATE cs_gates SET active=0 WHERE id=? AND building=?", (gid, g.slug)) != 1:
        return _err("Không tìm thấy cổng", 404)
    log_event(g.slug, "admin.gate", f"{_actor()} gỡ một cổng", actor=_actor(), level="warn")
    return jsonify(ok=True)


# ------------------------------------------------------------------ khách bấm "Gọi lễ tân" trên kiosk
_calls = {}


@console.route("/api/public/sb/<slug>/call", methods=["POST"])
def kiosk_call(slug):
    if not enabled():
        return _err("Chưa bật", 404)
    code = str(_body().get("screen") or "").upper()[:20]
    if not sb.SLUG_RE.match(slug) or not code or sb.screen_building(code) != slug:
        return _err("Màn không thuộc toà nhà này", 404)
    t = now()
    if t - _calls.get(code, 0) < 10 or q("SELECT 1 FROM cs_events WHERE building=? AND type='call' AND status='open' AND actor=? AND at>?", (slug, code, t - 120), one=True):
        return jsonify(ok=True, again=True)
    _calls[code] = t
    b, _ = sb.building(slug)
    s = next((x for x in b.get("screens") or [] if x.get("code") == code), {})
    log_event(slug, "call", f"Khách gọi lễ tân từ {s.get('name') or code}", s.get("place") or "", level="warn", actor=code, status="open")
    return jsonify(ok=True)


@console.route("/api/console/calls/<int:eid>/done", methods=["POST"])
@need("bql", "letan")
def call_done(eid):
    if _upd("UPDATE cs_events SET status='done', detail=? WHERE id=? AND building=? AND type='call' AND status='open'",
            (f"{_actor()} đã tới hỗ trợ lúc {hm(now())}", eid, g.slug)) != 1:
        return _err("Cuộc gọi này đã có người nhận", 409)
    return jsonify(ok=True)


# ------------------------------------------------------------------ giao hàng (bảng sb_visits của luồng giao hàng trên kiosk)
def deliveries(slug, a, b):
    if not sb.enabled():
        return []
    t = now()
    out = []
    for r in q("SELECT * FROM sb_visits WHERE building=? AND created_at>=? AND created_at<? ORDER BY id DESC LIMIT 500", (slug, a, b)):
        v = sb._visit_public(r, t)
        v.update(shipper_name=r["shipper_name"], order_code=r["order_code"], updated_by=r["updated_by"] or "", updated_at=r["updated_at"],
                 open=r["status"] in ("waiting", "coming"), wait=max(0, t - r["created_at"]) if r["status"] in ("waiting", "coming") else 0)
        out.append(v)
    return out


@console.route("/api/console/deliveries", methods=["GET", "POST"])
@need("bql", "letan")
def deliveries_api():
    if not sb.enabled():
        return _err("Giao hàng cần đặt XANH24_SB=1 trên máy chủ", 503, code="sb_off")
    slug = g.slug
    if request.method == "GET":
        d0 = day_start()
        return jsonify(ok=True, items=deliveries(slug, d0 - 2 * 86400, d0 + 86400), statuses=sb.VISIT_STATUS)
    d = _body()  # lễ tân nhận hàng trực tiếp tại quầy
    u = next((x for x in units(g.b) if x["name"] == _txt(d.get("receiver"), 160)), None)
    if not u:
        return _err("Chọn doanh nghiệp nhận hàng trong danh bạ")
    t = now()
    code = "GH-" + "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(4))
    ex("INSERT INTO sb_visits(building,kind,code,token,screen,receiver,receiver_floor,shipper_name,phone,order_code,status,note,created_at,updated_at,updated_by) "
       "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (slug, "delivery", code, secrets.token_urlsafe(16), "", u["name"], u["floor"], _txt(d.get("shipper_name"), 60),
                                                phone_key(d.get("phone"))[:16], _txt(d.get("order_code"), 40), "waiting", _txt(d.get("note"), 120) or "Gửi tại lễ tân", t, t, _actor()))
    log_event(slug, "delivery", f"Nhận hàng cho {u['name']}", code, actor=_actor())
    return jsonify(ok=True, code=code), 201


@console.route("/api/console/deliveries/<int:vid>/<action>", methods=["POST"])
@need("bql", "letan")
def delivery_action(vid, action):
    if not sb.enabled():
        return _err("Giao hàng cần đặt XANH24_SB=1 trên máy chủ", 503)
    r = q("SELECT * FROM sb_visits WHERE id=? AND building=?", (vid, g.slug), one=True)
    if not r:
        return _err("Không tìm thấy đơn", 404)
    if action == "notify":
        n = _mail_tenant(g.slug, r["receiver"], f"Có hàng {r['code']} chờ bạn ở lễ tân", [f"Đơn {r['order_code'] or r['code']} do {r['shipper_name'] or 'shipper'} giao đang chờ tại sảnh. Bạn xuống nhận giúp nhé."])
        if n:
            log_event(g.slug, "delivery", f"Đã báo {r['receiver']} nhận hàng", r["code"], actor=_actor())
        return jsonify(ok=True, sent=n)
    if action not in ("received", "coming", "refused", "closed"):
        return _err("Thao tác không hợp lệ")
    if _upd("UPDATE sb_visits SET status=?, updated_at=?, updated_by=? WHERE id=? AND status IN ('waiting','coming')", (action, now(), _actor(), vid)) != 1:
        return _err("Đơn này đã xử lý xong", 409)
    log_event(g.slug, "delivery", f"{r['receiver']}: {sb.VISIT_STATUS[action]}", r["code"], actor=_actor())
    return jsonify(ok=True)


# ------------------------------------------------------------------ trạm kiosk
def kiosks(slug, b):
    t = now()
    codes = {s["code"]: s for s in b.get("screens") or [] if s.get("code")}
    devs = {r["code"]: r for r in q("SELECT code,name,last_seen,active FROM devices")}
    pre = str(b.get("screen_prefix") or "")
    if pre:
        codes.update({c: {"code": c, "name": d["name"]} for c, d in devs.items() if c.startswith(pre) and c not in codes})
    dv = {}
    try:
        dv = {r["device_code"]: r for r in q("SELECT device_code,last_seen,info,metrics FROM dv_devices WHERE status='active'")}
    except Exception:
        pass
    out = []
    for c, s in sorted(codes.items()):
        d, v = devs.get(c), dv.get(c)
        if d is not None and not d["active"]:
            continue
        seen = max((d["last_seen"] or 0) if d else 0, (v["last_seen"] or 0) if v else 0)
        info = json.loads((v["info"] if v else None) or "{}") or {}
        power = (json.loads((v["metrics"] if v else None) or "{}") or {}).get("power") or {}
        st = "off" if power.get("state") == "off" and t - seen <= OFFLINE_SEC else ("online" if seen and t - seen <= OFFLINE_SEC else ("offline" if seen else "new"))
        out.append({"code": c, "name": s.get("name") or c, "place": s.get("place") or "", "floor": str(s.get("floor") or ""), "status": st, "last_seen": seen or None,
                    "version": info.get("version") or info.get("app_version") or ""})
    return out


@console.route("/api/console/kiosks")
@need("bql", "letan")
def kiosks_api():
    return jsonify(ok=True, items=kiosks(g.slug, g.b), server_time=now())


# ------------------------------------------------------------------ quảng cáo trên màn của toà nhà
def _partner_rows(codes):
    """Chiến dịch đối tác có màn của toà nhà, kèm phần doanh thu chia theo số khung phát ở toà nhà này."""
    from modules import partner as pm
    dsn = pm._dsn()
    if not dsn or not codes:
        return []
    m0 = datetime.now(VN).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    try:
        with pm._connect(dsn) as c, c.cursor() as cur:
            cur.execute("""
              WITH s AS (SELECT campaign_id, count(*) n_all, count(*) FILTER (WHERE device_code = ANY(%(c)s)) n_here,
                                count(*) FILTER (WHERE device_code = ANY(%(c)s) AND starts_at >= %(m)s AND starts_at < %(m)s + interval '1 month') n_month,
                                count(*) FILTER (WHERE device_code = ANY(%(c)s) AND starts_at >= %(m)s - interval '1 month' AND starts_at < %(m)s) n_prev
                           FROM partner.campaign_slots WHERE status='scheduled' GROUP BY campaign_id)
              SELECT c.id, c.name, c.status, c.starts_on, c.ends_on, c.dur_sec, c.target_devices, c.content, o.amount_vnd, o.status, p.company_name,
                     COALESCE(s.n_all,0), COALESCE(s.n_here,0), COALESCE(s.n_month,0), COALESCE(s.n_prev,0)
                FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id
                LEFT JOIN partner.profiles p ON p.account_id=c.account_id LEFT JOIN s ON s.campaign_id=c.id
               WHERE c.kind='go' AND c.target_devices && %(c)s::text[] AND c.status IN ('in_review','scheduled','live','ended')
                 AND c.ends_on >= (%(m)s - interval '1 month')::date
               ORDER BY c.created_at DESC LIMIT 300""", {"c": codes, "m": m0})
            rows = cur.fetchall()
    except Exception as e:
        pm._log_error("console_ads", e, dsn)
        return None
    out = []
    for r in rows:
        ct = r[7] or {}
        amt = int(r[8] or 0) if r[9] in ("in_review", "scheduled", "live", "completed") else 0
        n = max(1, len(r[6] or []))
        here = len([x for x in r[6] or [] if x in codes])
        out.append({"id": r[0], "name": r[1], "status": r[2], "starts_on": str(r[3]), "ends_on": str(r[4]), "dur_sec": r[5],
                    "screens": [x for x in r[6] or [] if x in codes], "company": r[10] or "",
                    "text": " · ".join(str(ct.get(k)) for k in ("a", "b", "h", "sub") if ct.get(k))[:200],
                    "image": f"/api/public/go/asset/{ct['asset']}" if ct.get("asset") else "",
                    "expected": round(amt * (r[12] / r[11] if r[11] else here / n)),
                    "month": round(amt * r[13] / r[11]) if r[11] else 0, "prev": round(amt * r[14] / r[11]) if r[11] else 0})
    return out


def opinions(ids):
    """Ý kiến của Ban quản lý về các chiến dịch, cho trang duyệt của Xanh24: {id: [{building, decision, note, author, at}]}."""
    out = {}
    if enabled() and ids:
        for r in q(f"SELECT * FROM cs_ad_reviews WHERE campaign_id IN ({','.join('?' * len(ids))})", tuple(ids)):
            b, _ = sb.building(r["building"])
            out.setdefault(r["campaign_id"], []).append({"building": (b or {}).get("name") or r["building"], "decision": r["decision"], "note": r["note"] or "",
                                                         "author": r["author"], "at": r["at"]})
    return out


def ads(slug, b, money=True):
    codes = [k["code"] for k in kiosks(slug, b)]
    rows = _partner_rows(codes)
    mine = {r["campaign_id"]: r for r in q("SELECT * FROM cs_ad_reviews WHERE building=?", (slug,))}
    t = now()
    out = {"available": rows is not None, "items": rows or []}
    for r in out["items"]:
        m = mine.get(r["id"])
        r["opinion"] = {"decision": m["decision"], "note": m["note"] or "", "author": m["author"], "at": m["at"]} if m else None
    live = []
    for r in q("SELECT id,title,media_type,media_url,start_at,end_at,target_devices FROM ads WHERE status='published' AND (end_at IS NULL OR end_at=0 OR end_at>?)", (t,)):
        td = json.loads(r["target_devices"] or "[]")
        if (r["start_at"] or 0) <= t and any(c in td for c in codes) and "/go/play/" not in (r["media_url"] or ""):
            live.append({"id": r["id"], "title": r["title"], "type": r["media_type"], "end_at": r["end_at"] or None, "screens": [c for c in td if c in codes]})
    out["house"] = live
    its = out["items"]
    out["counts"] = {"live": len(live) + sum(1 for r in its if r["status"] == "live"), "pending": sum(1 for r in its if r["status"] == "in_review" and not r["opinion"]),
                     "ended": sum(1 for r in its if r["status"] == "ended"), "scheduled": sum(1 for r in its if r["status"] == "scheduled")}
    m0 = int(datetime.now(VN).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
    out["plays"] = plays(codes, m0, t)
    if money:
        out["revenue"] = {"month": sum(r["month"] for r in its if r["status"] != "in_review"), "prev": sum(r["prev"] for r in its if r["status"] != "in_review"),
                          "expected": sum(r["expected"] for r in its if r["status"] == "in_review")}
    else:
        for r in its:
            for k in ("expected", "month", "prev"):
                r.pop(k)
    return out


def plays(codes, a, b):
    try:
        r = q(f"SELECT COUNT(*) AS n FROM dv_plays WHERE device_code IN ({','.join('?' * len(codes))}) AND started_at>=? AND started_at<?", (*codes, a, b), one=True)
        return int(r["n"])
    except Exception:
        return None


def _money():
    return bool(config(g.slug)["show_revenue"]) or g.cs["kind"] == "admin"


@console.route("/api/console/ads")
@need("bql")
def ads_api():
    return jsonify(ok=True, **ads(g.slug, g.b, _money()))


@console.route("/api/console/ads/<int:cid>", methods=["POST"])
@need("bql")
def ad_opinion(cid):
    """Ban quản lý cho ý kiến; Xanh24 duyệt cuối (từ chối thì đơn phải hoàn tiền nên không để toà nhà tự huỷ)."""
    d = _body()
    dec, note = d.get("decision"), _txt(d.get("note"), 300)
    if dec not in ("ok", "no"):
        return _err("Chọn đồng ý hoặc đề nghị không phát")
    if dec == "no" and len(note) < 4:
        return _err("Ghi lý do đề nghị không phát để Xanh24 báo lại khách")
    rows = _partner_rows([k["code"] for k in kiosks(g.slug, g.b)])
    c = next((r for r in rows or [] if r["id"] == cid and r["status"] == "in_review"), None)
    if not c:
        return _err("Chiến dịch không còn chờ duyệt", 409)
    ex("INSERT INTO cs_ad_reviews(building,campaign_id,decision,note,author,at) VALUES(?,?,?,?,?,?) "
       "ON CONFLICT(building,campaign_id) DO UPDATE SET decision=excluded.decision, note=excluded.note, author=excluded.author, at=excluded.at",
       (g.slug, cid, dec, note, _actor(), now()))
    log_event(g.slug, "ads", f"{_actor()} {'đồng ý' if dec == 'ok' else 'đề nghị không phát'} quảng cáo {c['name']}", note, actor=_actor())
    return jsonify(ok=True)


# ------------------------------------------------------------------ thông báo, tính năng (bảng sb_*)
def notices(slug):
    if not sb.enabled():
        return []
    t = now()
    return [dict({k: r[k] for k in ("id", "title", "body", "level", "start_at", "end_at", "created_at", "created_by")},
                 live=not r["start_at"] or r["start_at"] <= t)
            for r in q("SELECT * FROM sb_notices WHERE building=? AND (end_at IS NULL OR end_at>?) ORDER BY id DESC LIMIT 50", (slug, t))]


@console.route("/api/console/notices", methods=["GET", "POST"])
@need("bql", "letan")
def notices_api():
    if not sb.enabled():
        return _err("Thông báo cần đặt XANH24_SB=1 trên máy chủ", 503, code="sb_off")
    if request.method == "GET":
        return jsonify(ok=True, items=notices(g.slug))
    if g.cs["role"] != "bql":
        return _err("Chỉ Ban quản lý đăng thông báo", 403)
    d = _body()
    title = _txt(d.get("title"), 140)
    if len(title) < 3:
        return _err("Nhập tiêu đề thông báo")
    s, e = sb._ts(d.get("start_at")), sb._ts(d.get("end_at"))
    if e and e <= max(s or 0, now()):
        return _err("Giờ kết thúc phải sau giờ bắt đầu và sau hiện tại")
    ex("INSERT INTO sb_notices(building,title,body,level,start_at,end_at,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
       (g.slug, title, str(d.get("body") or "").strip()[:800], "warning" if d.get("level") == "warning" else "info", s, e, now(), _actor()))
    log_event(g.slug, "notice", f"{_actor()} đăng thông báo: {title}", actor=_actor())
    return jsonify(ok=True), 201


@console.route("/api/console/notices/<int:nid>", methods=["DELETE"])
@need("bql")
def notice_end(nid):
    if not sb.enabled() or _upd("UPDATE sb_notices SET end_at=? WHERE id=? AND building=?", (now(), nid, g.slug)) != 1:
        return _err("Không tìm thấy thông báo", 404)
    log_event(g.slug, "notice", f"{_actor()} gỡ một thông báo", actor=_actor())
    return jsonify(ok=True)


@console.route("/api/console/features", methods=["GET", "POST"])
@need("bql")
def features():
    fs = sb.feature_state(g.b)
    if request.method == "GET":
        return jsonify(ok=True, writable=sb.enabled(), plan=sb.PLANS[sb.plan_key(g.b)][0], items=[dict(v, key=k) for k, v in fs.items()])
    if not sb.enabled():
        return _err("Bật / tắt tính năng cần đặt XANH24_SB=1 trên máy chủ", 503, code="sb_off")
    d = _body()
    f = fs.get(d.get("key"))
    if not f or f["core"]:
        return _err("Tính năng này không tắt được")
    if not f["entitled"]:
        return _err("Tính năng thuộc gói nâng cấp. Liên hệ Xanh24 để mở.", 403)
    if f["locked_on"]:
        return _err("Xanh24 đã khoá bật tính năng này", 403)
    b, ver = sb.building(g.slug)
    b.setdefault("features", {}).setdefault(d["key"], {})["s1_enabled"] = bool(d.get("on"))
    # sb._save đọc g.user; người của toà nhà luôn ghi nhận là S1 (Ban quản lý)
    g.user = g.cs["row"] if g.cs["kind"] == "admin" else {"id": None, "username": f"console:{g.cs['name']}", "role": "S1"}
    sb._save(g.slug, b, ver, {"features": {d["key"]: {"s1_enabled": bool(d.get("on"))}}})
    log_event(g.slug, "admin.feature", f"{_actor()} {'bật' if d.get('on') else 'tắt'} {f['name']}", actor=_actor())
    return jsonify(ok=True)


@console.route("/api/console/config", methods=["GET", "PUT"])
@need("bql")
def config_api():
    if request.method == "PUT":
        d, c = _body(), config(g.slug)
        if "approval" in d:
            c["approval"] = 1 if d["approval"] else 0
        if "long_stay_h" in d:
            try:
                c["long_stay_h"] = max(1, min(24, int(d["long_stay_h"])))
            except (TypeError, ValueError):
                return _err("Số giờ chưa đúng")
        if "show_revenue" in d and g.cs["kind"] == "admin":  # chỉ Xanh24 quyết định toà nhà có thấy doanh thu không
            c["show_revenue"] = 1 if d["show_revenue"] else 0
        set_setting(f"console:{g.slug}", c)
        log_event(g.slug, "admin.config", f"{_actor()} đổi cài đặt", json.dumps(c), actor=_actor())
    return jsonify(ok=True, config=config(g.slug))


# ------------------------------------------------------------------ huấn luyện Mai
def _mai_rows(slug):
    if not _mai_on():
        return []
    return q("SELECT * FROM sb_mai_questions WHERE building=? AND kind IN ('unanswered','ai') AND status IN ('new','drafted') ORDER BY hits DESC, last_at DESC LIMIT 200", (slug,))


@console.route("/api/console/mai")
@need("bql")
def mai_list():
    if not _mai_on():
        return _err("Kho dữ liệu của Mai cần đặt XANH24_MAI=1 trên máy chủ", 503, code="mai_off")
    learned = [{"id": r["id"], "questions": json.loads(r["questions"] or "[]"), "answer": r["answer"], "active": bool(r["active"]), "by": r["updated_by"] or ""}
               for r in q("SELECT * FROM sb_mai_answers WHERE building=? ORDER BY id DESC LIMIT 200", (g.slug,))]
    return jsonify(ok=True, items=[{"id": r["id"], "question": r["question"], "hits": r["hits"], "draft": r["draft"] or "", "last_at": r["last_at"] or r["created_at"]}
                                   for r in _mai_rows(g.slug)], learned=learned)


@console.route("/api/console/mai/<int:qid>", methods=["POST"])
@need("bql")
def mai_answer(qid):
    """Duyệt câu trả lời hoặc bỏ qua. Chỉ dạy cho Mai ở đúng toà nhà này."""
    if not _mai_on():
        return _err("Kho dữ liệu của Mai chưa bật", 503)
    import sb_mai
    r = q("SELECT * FROM sb_mai_questions WHERE id=? AND building=? AND kind IN ('unanswered','ai')", (qid, g.slug), one=True)
    if not r:
        return _err("Không tìm thấy câu hỏi", 404)
    d, who = _body(), f"console:{g.cs['name']}"
    if d.get("dismiss"):
        ex("UPDATE sb_mai_questions SET status='dismissed', updated_at=?, updated_by=? WHERE id=?", (now(), who, qid))
        return jsonify(ok=True)
    text = str(d.get("answer") or "").strip()[:800]
    if len(text) < 4:
        return _err("Nhập câu trả lời")
    aid = sb_mai.save_answer(g.slug, [r["question"]], [], text, source="Ban quản lý", actor=who)
    ex("UPDATE sb_mai_questions SET status='approved', answer_id=?, draft=?, updated_at=?, updated_by=? WHERE id=?", (aid, text, now(), who, qid))
    log_event(g.slug, "mai", f"{_actor()} dạy Mai: {r['question'][:120]}", text[:200], actor=_actor())
    return jsonify(ok=True)


# ------------------------------------------------------------------ danh bạ, tài khoản, bàn giao ca, nhật ký
@console.route("/api/console/directory")
@need("bql", "letan")
def directory():
    acc = {}
    for r in q("SELECT unit,phone,name FROM cs_users WHERE building=? AND role='tenant' AND active=1", (g.slug,)):
        acc.setdefault(r["unit"], r)
    items = units(g.b)
    cats = g.b.get("categories") or {}
    for u in items:
        a = acc.get(u["name"])
        u.update(cat=cats.get(u["cat"], ""), account=bool(a), contact=a["name"] if a else "", phone=u["phone"] or (a["phone"] if a else ""))
    return jsonify(ok=True, items=items)


def _user(r):
    return {"id": r["id"], "role": r["role"], "role_label": ROLES[r["role"]], "unit": r["unit"] or "", "name": r["name"], "email": r["email"] or "", "phone": r["phone"] or "",
            "active": bool(r["active"]), "last_login": r["last_login"], "me": g.cs["kind"] == "user" and g.cs["id"] == r["id"]}


def _mail_account(r, pw, again=False):
    """Gửi tên đăng nhập, mật khẩu tạm và vai trò cho chủ tài khoản. Trả về sent | no_email | off | failed.
    Thư lỗi không làm hỏng việc tạo tài khoản: người tạo vẫn thấy mật khẩu trên màn hình để gửi tay."""
    if not r["email"]:
        return "no_email"
    import go_mail
    if not go_mail.ready():
        return "off"
    place = g.b.get("display_name") or g.b.get("name") or g.slug
    paras = [f"Chào {r['name']},",
             f"Mật khẩu của bạn ở Trung tâm điều hành {place} vừa được đặt lại. Mật khẩu cũ không còn dùng được." if again else
             f"Bạn vừa được cấp tài khoản Trung tâm điều hành {place}.",
             f"Vai trò: {ROLES[r['role']]}{' · ' + r['unit'] if r['unit'] else ''}",
             f"Tên đăng nhập: {r['email']}{' (hoặc số điện thoại ' + r['phone'] + ')' if r['phone'] else ''}",
             f"Mật khẩu tạm: {pw}",
             "Khi đăng nhập lần đầu, hệ thống sẽ yêu cầu bạn đặt mật khẩu mới. Bạn không chuyển tiếp thư này cho người khác nhé."]
    try:
        text, html = go_mail.compose("Thông tin đăng nhập Trung tâm điều hành", paras, ("Đăng nhập", sb._public_base() + "/console"),
                                     footer="Xanh24 Go! · Trung tâm điều hành toà nhà")
        go_mail.deliver(r["email"], f"Tài khoản Trung tâm điều hành {place}", text, html)
    except Exception as e:
        print(f"  (console: gửi thư tài khoản lỗi {type(e).__name__})")
        log_event(g.slug, "admin.user", f"Chưa gửi được email đăng nhập cho {r['name']}", level="warn", actor=_actor())
        return "failed"
    log_event(g.slug, "admin.user", f"Đã gửi email đăng nhập cho {r['name']}", actor=_actor())
    return "sent"


def _temp_password():
    a = "abcdefghjkmnpqrstuvwxyz"
    return "".join(secrets.choice(a) for _ in range(5)).capitalize() + "".join(secrets.choice("23456789") for _ in range(5))


@console.route("/api/console/users", methods=["GET", "POST"])
@need("bql")
def users():
    if request.method == "GET":
        return jsonify(ok=True, items=[_user(r) for r in q("SELECT * FROM cs_users WHERE building=? ORDER BY active DESC, role, name", (g.slug,))], roles=ROLES)
    d = _body()
    role, name, email, phone = d.get("role"), _txt(d.get("name"), 80), str(d.get("email") or "").strip().lower()[:120], phone_key(d.get("phone"))
    unit = _txt(d.get("unit"), 160) if role == "tenant" else ""
    if role not in ROLES:
        return _err("Chọn vai trò")
    if len(name) < 2:
        return _err("Nhập họ tên")
    if email and not EMAIL_RE.fullmatch(email):
        return _err("Email chưa đúng")
    if phone and not re.fullmatch(r"0\d{8,10}", phone):
        return _err("Số điện thoại chưa đúng")
    if not email and not phone:
        return _err("Cần email hoặc số điện thoại để đăng nhập")
    if role == "tenant" and unit not in {u["name"] for u in units(g.b)}:
        return _err("Chọn doanh nghiệp trong danh bạ toà nhà")
    if (email and q("SELECT 1 FROM cs_users WHERE LOWER(email)=?", (email,), one=True)) or (phone and q("SELECT 1 FROM cs_users WHERE phone=?", (phone,), one=True)):
        return _err("Email hoặc số điện thoại này đã có tài khoản", 409)
    pw = _temp_password()
    uid = ex("INSERT INTO cs_users(building,role,unit,name,email,phone,password_hash,must_change,active,created_at,created_by) VALUES(?,?,?,?,?,?,?,1,1,?,?)",
             (g.slug, role, unit, name, email, phone, hash_password(pw), now(), _actor()))
    log_event(g.slug, "admin.user", f"{_actor()} tạo tài khoản {name}", f"{ROLES[role]}{' · ' + unit if unit else ''}", actor=_actor())
    mail = _mail_account({"name": name, "role": role, "unit": unit, "email": email, "phone": phone}, pw)
    return jsonify(ok=True, id=uid, password=pw, mail=mail), 201


@console.route("/api/console/users/<int:uid>", methods=["POST"])
@need("bql")
def user_set(uid):
    r = q("SELECT * FROM cs_users WHERE id=? AND building=?", (uid, g.slug), one=True)
    if not r:
        return _err("Không tìm thấy tài khoản", 404)
    if g.cs["kind"] == "user" and g.cs["id"] == uid:
        return _err("Bạn không tự khoá hoặc đặt lại tài khoản của chính mình được")
    d = _body()
    act = d.get("action")
    if act in ("lock", "unlock"):
        ex("UPDATE cs_users SET active=? WHERE id=?", (1 if act == "unlock" else 0, uid))
        log_event(g.slug, "admin.user", f"{_actor()} {'mở khoá' if act == 'unlock' else 'khoá'} tài khoản {r['name']}", actor=_actor(), level="warn")
        return jsonify(ok=True)
    if act == "reset":
        r = dict(r)
        email = str(d.get("email") or "").strip().lower()[:120]
        if email and email != (r["email"] or "").lower():  # bổ sung hoặc sửa email gõ sai lúc tạo
            if not EMAIL_RE.fullmatch(email):
                return _err("Email chưa đúng")
            if q("SELECT 1 FROM cs_users WHERE LOWER(email)=? AND id<>?", (email, uid), one=True):
                return _err("Email này đã có tài khoản", 409)
            ex("UPDATE cs_users SET email=? WHERE id=?", (email, uid))
            log_event(g.slug, "admin.user", f"{_actor()} đổi email của {r['name']}", actor=_actor(), level="warn")
            r["email"] = email
        pw = _temp_password()
        ex("UPDATE cs_users SET password_hash=?, must_change=1 WHERE id=?", (hash_password(pw), uid))
        log_event(g.slug, "admin.user", f"{_actor()} đặt lại mật khẩu của {r['name']}", actor=_actor(), level="warn")
        return jsonify(ok=True, password=pw, mail=_mail_account(r, pw, again=bool(r["last_login"])), email=r["email"] or "")
    return _err("Thao tác không hợp lệ")


def handover(slug, n=20):
    return [dict(r) for r in q("SELECT id,shift,body,author,at FROM cs_handover WHERE building=? ORDER BY id DESC LIMIT ?", (slug, n))]


@console.route("/api/console/handover", methods=["GET", "POST"])
@need("bql", "letan")
def handover_api():
    if request.method == "POST":
        d = _body()
        text = str(d.get("body") or "").strip()[:1500]
        if len(text) < 3:
            return _err("Nhập nội dung bàn giao")
        h = datetime.now(VN).hour
        ex("INSERT INTO cs_handover(building,shift,body,author,at) VALUES(?,?,?,?,?)",
           (g.slug, "Ca sáng" if 5 <= h < 13 else "Ca chiều" if h < 21 and h >= 13 else "Ca tối", text, _actor(), now()))
        log_event(g.slug, "handover", f"{_actor()} ghi bàn giao ca", text[:200], actor=_actor())
    return jsonify(ok=True, items=handover(g.slug))


@console.route("/api/console/log")
@need("bql")
def log_api():
    return jsonify(ok=True, items=[{k: r[k] for k in ("id", "type", "level", "title", "actor", "at")} for r in
                                   q("SELECT * FROM cs_events WHERE building=? ORDER BY at DESC, id DESC LIMIT 300", (g.slug,))])


# ------------------------------------------------------------------ tổng quan, việc cần xử lý, trực tiếp
def _arrival(r):
    """Giờ khách đến: lúc quét vào; chưa quét mà đăng ký tại chỗ (kiosk / lễ tân) thì tính giờ đăng ký. Khách được mời chưa tới thì None."""
    return r["in_at"] or (r["created_at"] if r["source"] != "tenant" and r["status"] not in ("rejected", "revoked") else None)


def arrivals(slug, a, b):
    return [r for r in q("SELECT * FROM cs_visits WHERE building=? AND (in_at BETWEEN ? AND ? OR created_at BETWEEN ? AND ?)", (slug, a, b - 1, a, b - 1))
            if a <= (_arrival(r) or 0) < b]


def hourly(rows):
    h = [0] * 24
    for r in rows:
        h[datetime.fromtimestamp(_arrival(r), VN).hour] += 1
    return h


def tasks(slug, b, role, ad=None, dev=None):
    """Hàng việc, xếp theo mức gấp. Tính từ dữ liệu thật mỗi lần gọi nên xử lý xong là tự biến mất."""
    t, out = now(), []
    for r in q("SELECT * FROM cs_events WHERE building=? AND type='call' AND status='open' AND at>? ORDER BY id DESC LIMIT 10", (slug, t - 3600)):
        out.append({"kind": "call", "p": 0, "id": r["id"], "title": r["title"], "sub": r["detail"] or "", "at": r["at"]})
    for r in q("SELECT * FROM cs_visits WHERE building=? AND status='pending' AND expires_at>? ORDER BY id LIMIT 50", (slug, t)):
        out.append({"kind": "visit", "p": 1 if t - r["created_at"] < 600 else 0, "id": r["id"], "title": f"Khách {r['name']} chờ duyệt gặp {r['unit']}",
                    "sub": f"Tầng {r['floor']} · {PURPOSES.get(r['purpose'], '')} · {r['people']} người", "at": r["created_at"]})
    dl = [d for d in deliveries(slug, t - 2 * 86400, t + 1) if d["open"]]
    late = [d for d in dl if d["wait"] >= LATE_DELIVERY]
    if late and role == "bql":
        out.append({"kind": "late", "p": 1, "title": f"{len(late)} lượt giao hàng chờ quá 30 phút", "sub": "Cần liên hệ doanh nghiệp xuống nhận", "at": min(d["created_at"] for d in late)})
    if role == "letan":
        for d in dl:
            out.append({"kind": "delivery", "p": 1 if d["wait"] >= LATE_DELIVERY else 2, "id": d["id"], "title": f"Hàng {d['code']} cho {d['receiver']}" + (f" tầng {d['receiver_floor']}" if d["receiver_floor"] else ""),
                        "sub": f"Người giao: {d['shipper_name'] or 'không ghi'}", "at": d["created_at"], "wait": d["wait"], "unit": d["receiver"]})
    for k in dev or []:
        if k["status"] == "offline":
            out.append({"kind": "kiosk", "p": 1, "title": f"{k['name']} mất kết nối", "sub": f"{k['code']} · lần cuối {hm(k['last_seen'])}", "at": k["last_seen"]})
    lim = config(slug)["long_stay_h"] * 3600
    n = q("SELECT COUNT(*) AS n, MIN(in_at) AS a FROM cs_visits WHERE building=? AND status='inside' AND in_at<?", (slug, t - lim), one=True)
    if n["n"]:
        out.append({"kind": "long", "p": 2, "title": f"{n['n']} khách ở trong toà nhà quá {lim // 3600} giờ", "sub": "Kiểm tra khách quên quét ra", "at": n["a"]})
    if role == "bql":
        if ad and ad["counts"]["pending"]:
            out.append({"kind": "ads", "p": 2, "title": f"{ad['counts']['pending']} quảng cáo chờ ý kiến Ban quản lý", "sub": "Màn hình trong toà nhà", "at": None})
        m = len(_mai_rows(slug))
        if m:
            out.append({"kind": "mai", "p": 3, "title": f"{m} câu khách hỏi Mai chưa có câu trả lời đã duyệt", "sub": "Duyệt để Mai trả lời được lần sau", "at": None})
    return sorted(out, key=lambda x: (x["p"], x["at"] or t))


LIVE_TYPES = ("visit.new", "visit.in", "visit.out", "visit.approved", "visit.rejected", "visit.revoked", "scan.fail", "call", "delivery", "visit.auto_out")


def feed(slug, n=20):
    return [{k: r[k] for k in ("id", "type", "level", "title", "actor", "at")} for r in
            q(f"SELECT * FROM cs_events WHERE building=? AND type IN ({','.join('?' * len(LIVE_TYPES))}) ORDER BY at DESC, id DESC LIMIT ?", (slug, *LIVE_TYPES, n))]


def _counts(slug):
    r = {x["status"]: x["n"] for x in q("SELECT status, COUNT(*) AS n FROM cs_visits WHERE building=? AND status IN ('inside','pending') GROUP BY status", (slug,))}
    return {"inside": r.get("inside", 0), "pending": r.get("pending", 0)}


@console.route("/api/console/live")
@need("bql", "letan")
def live():
    """Bản nhẹ cho màn lễ tân và mục Trực tiếp, trang hỏi lại vài giây một lần."""
    sweep(g.slug)
    dev = kiosks(g.slug, g.b)
    t = now()
    dl = [d for d in deliveries(g.slug, t - 2 * 86400, t + 1) if d["open"]] if g.cs["role"] == "letan" or request.args.get("desk") else []
    r = jsonify(ok=True, server_time=t, counts=_counts(g.slug), tasks=tasks(g.slug, g.b, "letan", dev=dev), events=feed(g.slug),
                deliveries=dl, handover=handover(g.slug, 1), kiosks_ok=all(k["status"] != "offline" for k in dev))
    r.headers["Cache-Control"] = "no-store"
    return r


@console.route("/api/console/overview")
@need("bql")
def overview():
    slug, b = g.slug, g.b
    sweep(slug)
    t, d0 = now(), day_start()
    today, yest = arrivals(slug, d0, d0 + 86400), arrivals(slug, d0 - 86400, d0)
    dev, ad = kiosks(slug, b), ads(slug, b, _money())
    dl = [d for d in deliveries(slug, t - 2 * 86400, t + 1) if d["open"]]
    same = sum(1 for r in yest if _arrival(r) < t - 86400)  # so với cùng giờ hôm qua, không so nửa ngày với cả ngày
    r = jsonify(ok=True, server_time=t, kiosks=dev, visitors={"today": len(today), "yesterday_same": same, "hours": hourly(today), "hours_prev": hourly(yest), **_counts(slug)},
                deliveries={"open": len(dl), "late": sum(1 for d in dl if d["wait"] >= LATE_DELIVERY)},
                ads={k: v for k, v in ad.items() if k not in ("items", "house")}, tasks=tasks(slug, b, "bql", ad, dev), events=feed(slug, 12), notices=notices(slug)[:4])
    r.headers["Cache-Control"] = "no-store"
    return r


@console.route("/api/console/search")
@need("bql", "letan")
def search():
    kw = sb._norm(request.args.get("q"))
    if len(kw) < 2:
        return jsonify(ok=True, units=[], visits=[], notices=[])
    vs = q("SELECT * FROM cs_visits WHERE building=? AND valid_from>? ORDER BY id DESC LIMIT 1000", (g.slug, now() - 30 * 86400))
    return jsonify(ok=True, units=[u for u in units(g.b) if kw in sb._norm(u["name"])][:8],
                   visits=[_visit(v) for v in vs if kw in sb._norm(f"{v['name']} {v['code']}")][:8],
                   notices=[n for n in notices(g.slug) if kw in sb._norm(n["title"])][:5])


# ------------------------------------------------------------------ báo cáo
def report(slug, b, a, z, money):
    """Số liệu báo cáo từ ngày a tới hết ngày z (giây, đầu ngày)."""
    end = z + 86400
    rows = arrivals(slug, a, end)
    days = {}
    for d in range(a, end, 86400):
        days[datetime.fromtimestamp(d, VN).strftime("%d/%m")] = 0
    top = {}
    for r in rows:
        days[datetime.fromtimestamp(_arrival(r), VN).strftime("%d/%m")] += 1
        top[r["unit"]] = top.get(r["unit"], 0) + 1
    stay = [r["out_at"] - r["in_at"] for r in rows if r["in_at"] and r["out_at"] and not r["auto_closed"]]
    dl = deliveries(slug, a, end)
    dev = kiosks(slug, b)
    fails = q("SELECT COUNT(*) AS n FROM cs_events WHERE building=? AND type='scan.fail' AND at>=? AND at<?", (slug, a, end), one=True)["n"]
    h = hourly(rows)
    out = {"from": a, "to": z, "visits": len(rows), "people": sum(r["people"] or 1 for r in rows), "auto_closed": sum(1 for r in rows if r["auto_closed"]),
           "avg_stay_min": round(sum(stay) / len(stay) / 60) if stay else None, "scan_fail": fails, "days": days, "hours": h,
           "top": sorted(top.items(), key=lambda x: -x[1])[:8], "deliveries": len(dl), "deliveries_open": sum(1 for d in dl if d["open"]),
           "kiosks": dev, "plays": plays([k["code"] for k in dev], a, end), "mai_open": len(_mai_rows(slug)),
           "list": [_visit(r) for r in sorted(rows, key=_arrival, reverse=True)[:400]]}
    if money:
        out["revenue_month"] = ads(slug, b, True)["revenue"]["month"]
    tips = []
    if len(rows) >= 10:
        p = max(range(24), key=lambda i: h[i])
        tips.append(f"Khách đông nhất lúc {p}h–{p + 1}h ({h[p]} lượt, {round(h[p] * 100 / len(rows))}%). Nên bố trí thêm người trực sảnh khung giờ này.")
    if rows and out["auto_closed"] / len(rows) > .2:
        tips.append(f"{out['auto_closed']} lượt chưa quét ra ({round(out['auto_closed'] * 100 / len(rows))}%). Nên nhắc khách trả thẻ hoặc quét ra tại sảnh.")
    if out["deliveries_open"]:
        tips.append(f"Còn {out['deliveries_open']} đơn giao hàng chưa có người nhận.")
    if any(k["status"] == "offline" for k in dev):
        tips.append("Có trạm đang mất kết nối: kiểm tra điện và mạng tại sảnh.")
    if out["mai_open"]:
        tips.append(f"{out['mai_open']} câu khách hỏi Mai chưa có câu trả lời. Duyệt ở mục Huấn luyện Mai.")
    out["tips"] = tips
    return out


def _range():
    d0 = day_start()
    a, z = parse_day(request.args.get("from")) or d0, parse_day(request.args.get("to")) or d0
    if z < a:
        a, z = z, a
    return max(a, z - 91 * 86400), z


@console.route("/api/console/report")
@need("bql")
def report_api():
    a, z = _range()
    return jsonify(ok=True, **report(g.slug, g.b, a, z, _money()))


@console.route("/api/console/report.pdf")
@need("bql")
def report_pdf():
    import console_report
    a, z = _range()
    pdf = console_report.build(report(g.slug, g.b, a, z, _money()), g.b, _actor())
    log_event(g.slug, "admin.report", f"{_actor()} xuất báo cáo PDF", actor=_actor())
    fn = f"bao-cao-{g.slug}-{datetime.fromtimestamp(a, VN):%Y%m%d}-{datetime.fromtimestamp(z, VN):%Y%m%d}.pdf"
    return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fn}"', "Cache-Control": "no-store"})


# ------------------------------------------------------------------ trang
PAGES = ("", "live", "checkin", "checkin/live", "delivery", "directory", "ads", "kiosks", "notice", "mai", "plans", "reports", "settings", "users",
         "front-desk", "tenant/visitors", "login")


def _page():
    r = send_from_directory(WEB, "index.html")
    r.headers.update({"Cache-Control": "no-cache", "X-Robots-Tag": "noindex", "X-Frame-Options": "DENY"})
    return r


@console.route("/console")
@console.route("/console/")
@console.route("/console/<path:p>")
def page(p=""):
    p = p.rstrip("/")
    if p in PAGES:
        return _page()
    r = send_from_directory(WEB, p)  # css, js, ảnh
    r.headers["Cache-Control"] = "no-cache"
    return r


@console.before_app_request
def console_host():
    """console.xanh24.com/<mục> → cùng trang như xanh24.com/console/<mục>."""
    if request.method == "GET" and request.host.split(":")[0].lower().startswith("console.") and request.path.strip("/") in PAGES:
        return _page()
