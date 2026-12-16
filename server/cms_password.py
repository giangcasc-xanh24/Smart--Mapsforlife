"""Quên mật khẩu cho tài khoản người dùng xanh24.com (cms_accounts, vai trò USER / OWNER).

Luồng: khách nhập tên đăng nhập, email hoặc SĐT → hệ thống gửi email gồm một link đặt lại mật khẩu và một mã 6 số.
Khách bấm link (trang /quen-mat-khau?token=...) hoặc gõ mã vào trang /quen-mat-khau, đặt mật khẩu mới và được đăng nhập luôn.

Không cần bảng mới: link là JWT ký bằng khoá CMS, mã là HMAC theo khung 15 phút. Cả hai gắn với "dấu vân tay" của
mật khẩu hiện tại, nên đổi mật khẩu xong thì link và mã cũ tự hết hiệu lực (dùng một lần).
Giới hạn gửi thư và số lần nhập sai mã được đếm trong bảng audit, nên đúng cả khi chạy nhiều máy chủ.

Một email / SĐT có thể gắn nhiều tài khoản cũ (trước khi chặn đăng ký trùng): thư liệt kê từng tên đăng nhập,
mỗi tài khoản một nút và một mã riêng. Tài khoản khác email thì gửi thư riêng tới đúng email của tài khoản đó.
"""
import hashlib
import hmac
import json
import re
import time

import jwt
from flask import Blueprint, jsonify, request

from auth import hash_password, login_failed, login_ok, login_throttled, password_problem
from cms import account_public, data, error, phone_key, secret, token_for
from db import ex, now, q

password = Blueprint("cms_password", __name__)

ROLES = ("USER", "OWNER")       # tài khoản khách; nhân sự / quản trị do Admin đặt lại
LINK_MINUTES = 30
WINDOW = 900                    # mã 6 số đổi mỗi 15 phút, nhận khung hiện tại + 2 khung trước (30–45 phút)
MAILS_PER_HOUR = 3              # mỗi tài khoản
CODE_FAILS_PER_HOUR = 5         # nhập sai quá số này thì mã của tài khoản bị khoá tới hết giờ
PAGE = "/quen-mat-khau"
GENERIC = ("Nếu thông tin khớp với một tài khoản Xanh24 có email, chúng tôi vừa gửi thư gồm link và mã 6 số để đặt lại mật khẩu. "
           "Hãy kiểm tra cả hộp thư rác / quảng cáo.")


def _key():
    # Khoá RIÊNG cho link/mã đặt lại mật khẩu. KHÔNG dùng thẳng secret(): JWT ký bằng secret() mà thiếu claim "cms"
    # sẽ được auth.py hiểu là phiên của bảng users (quản trị) — link đặt lại mật khẩu không bao giờ được thành phiên đăng nhập.
    return hashlib.sha256(("x24-pwreset|" + secret()).encode()).hexdigest()


def _fp(row):
    return hashlib.sha256(("pw|" + str(row["password_hash"] or "")).encode()).hexdigest()[:20]


def _code(row, window):
    msg = f"{row['id']}|{_fp(row)}|{window}".encode()
    n = int.from_bytes(hmac.new(_key().encode(), msg, hashlib.sha256).digest()[:6], "big")
    return f"{n % 1_000_000:06d}"


def make_code(row, t=None):
    return _code(row, int((t or time.time()) // WINDOW))


def code_ok(row, code, t=None):
    code = re.sub(r"\D", "", str(code or ""))
    if len(code) != 6:
        return False
    w = int((t or time.time()) // WINDOW)
    return any(hmac.compare_digest(_code(row, w - i), code) for i in range(3))


def make_link_token(row):
    t = int(time.time())
    return jwt.encode({"sub": str(row["id"]), "pw": _fp(row), "purpose": "pwreset", "iat": t, "exp": t + LINK_MINUTES * 60},
                      _key(), algorithm="HS256")


def account_from_link(token):
    try:
        c = jwt.decode(str(token or ""), _key(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if c.get("purpose") != "pwreset":
        return None
    row = q("SELECT * FROM cms_accounts WHERE id=?", (int(c.get("sub") or 0),), one=True)
    if not row or not row["active"] or row["role"] not in ROLES or not hmac.compare_digest(_fp(row), str(c.get("pw") or "")):
        return None
    return row


def find_accounts(ident):
    """Tên đăng nhập, email hoặc SĐT → các tài khoản khách đang hoạt động (tối đa 10)."""
    ident = str(ident or "").strip().lower()[:120]
    if not ident:
        return []
    roles = ",".join("?" * len(ROLES))
    rows = []
    if "@" in ident:
        rows = q(f"SELECT * FROM cms_accounts WHERE LOWER(email)=? AND active=1 AND role IN ({roles}) ORDER BY id LIMIT 10", (ident, *ROLES))
    else:
        rows = q(f"SELECT * FROM cms_accounts WHERE LOWER(username)=? AND active=1 AND role IN ({roles})", (ident, *ROLES))
        pk = phone_key(ident)
        if not rows and len(pk) >= 9 and re.fullmatch(r"[\d\s+().-]+", ident):
            rows = [r for r in q(f"SELECT * FROM cms_accounts WHERE phone LIKE ? AND active=1 AND role IN ({roles}) ORDER BY id LIMIT 30",
                                 ("%" + "%".join(pk[-9:]), *ROLES)) if phone_key(r["phone"]) == pk][:10]  # SĐT cũ có thể có dấu cách / gạch
    return list(rows)


def _count(action, acc_id, seconds=3600):
    r = q("SELECT COUNT(*) n FROM audit WHERE action=? AND entity='cms_account' AND entity_id=? AND at>?",
          (action, str(acc_id), now() - seconds), one=True)
    return int(r["n"] if r else 0)


def _log(action, acc, detail=None):
    try:
        ex("INSERT INTO audit(user_id,username,action,entity,entity_id,detail,ip,at) VALUES(?,?,?,?,?,?,?,?)",
           (None, acc["username"], action, "cms_account", str(acc["id"]), json.dumps(detail or {}, ensure_ascii=False),
            request.remote_addr or "", now()))
    except Exception as e:  # nhật ký hỏng không được làm hỏng việc lấy lại mật khẩu
        print(f"  (cms_password audit: {type(e).__name__}: {e})")


_asks = {}


def _ip_busy(ip, limit=10, seconds=900):
    """Tối đa 10 yêu cầu gửi thư / 15 phút / IP (trong một máy chủ) để chống dùng trang này gửi thư rác."""
    t = time.time()
    recent = [x for x in _asks.get(ip, []) if t - x < seconds]
    if len(recent) >= limit:
        _asks[ip] = recent
        return True
    _asks[ip] = recent + [t]
    if len(_asks) > 5000:
        _asks.clear()
    return False


def _base():
    import go_mail
    return go_mail.public_url() or "https://www.xanh24.com"


def _safe_next(nxt):
    nxt = str(nxt or "")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") and len(nxt) < 300 else ""


def _mail(email, accs, nxt=""):
    """Một thư cho một địa chỉ email, gồm mọi tài khoản gắn với nó."""
    import go_mail
    from urllib.parse import quote
    extra = f"&next={quote(nxt, safe='')}" if nxt else ""
    many = len(accs) > 1
    who = "bạn" if many else (accs[0]["full_name"] or accs[0]["username"])
    ps = [f"Chào {who},",
          "Bạn (hoặc ai đó) vừa yêu cầu đặt lại mật khẩu tài khoản Xanh24."]
    if many:
        ps.append(f"Email này đang gắn với {len(accs)} tài khoản. Hãy chọn đúng tài khoản bạn muốn vào lại:")
    buttons = []
    for a in accs:
        code = make_code(a)
        ps.append(f"Tài khoản “{a['username']}”: mã xác nhận {code}")
        buttons.append((f"Đặt mật khẩu mới cho “{a['username']}”" if many else "Đặt mật khẩu mới",
                        f"{_base()}{PAGE}?token={make_link_token(a)}{extra}"))
    ps += [f"Bấm nút bên dưới, hoặc mở {_base()}{PAGE} và nhập mã 6 số. Link và mã hết hạn sau {LINK_MINUTES} phút, chỉ dùng được một lần.",
           "Nếu không phải bạn yêu cầu, hãy bỏ qua thư này. Mật khẩu hiện tại vẫn giữ nguyên."]
    text, html = go_mail.compose("Đặt lại mật khẩu Xanh24", ps, buttons=buttons)
    go_mail.deliver(email, "Đặt lại mật khẩu Xanh24", text, html)


@password.route("/api/cms/password/forgot", methods=["POST"])
def forgot():
    import go_mail
    d = data()
    ident = str(d.get("identifier") or "").strip()
    if not ident:
        return error("Nhập tên đăng nhập, email hoặc số điện thoại")
    if not go_mail.ready():
        return error("Hệ thống chưa gửi được email. Vui lòng liên hệ Xanh24 để được đặt lại mật khẩu.", 503)
    if _ip_busy(request.remote_addr or "?"):
        return error("Bạn yêu cầu quá nhiều lần. Thử lại sau ít phút", 429)
    groups = {}
    for a in find_accounts(ident):
        if not a["email"] or "@" not in a["email"] or _count("password.forgot", a["id"]) >= MAILS_PER_HOUR:
            continue
        groups.setdefault(a["email"].strip().lower(), []).append(a)
    nxt = _safe_next(d.get("next"))
    for email, accs in groups.items():
        try:
            _mail(email, accs, nxt)
        except Exception as e:  # lỗi SMTP: ghi log, vẫn trả câu chung để không lộ tài khoản nào tồn tại
            print(f"  (cms_password mail: {type(e).__name__}: {e})")
            continue
        for a in accs:
            _log("password.forgot", a, {"accounts": len(accs)})
    return jsonify(ok=True, message=GENERIC)


@password.route("/api/cms/password/link")
def link_info():
    row = account_from_link(request.args.get("token"))
    if not row:
        return error("Link đã hết hạn hoặc đã được dùng. Hãy yêu cầu link mới.", 400)
    return jsonify(ok=True, username=row["username"])


@password.route("/api/cms/password/reset", methods=["POST"])
def reset():
    d = data()
    pw = str(d.get("password") or "")
    row = None
    if d.get("token"):
        row = account_from_link(d.get("token"))
        if not row:
            return error("Link đã hết hạn hoặc đã được dùng. Hãy yêu cầu link mới.", 400)
    else:
        ident = str(d.get("identifier") or "").strip().lower()[:120]
        if not ident or not d.get("code"):
            return error("Nhập tên đăng nhập / email / SĐT và mã 6 số trong email")
        key = f"pwcode|{request.remote_addr}|{ident}"
        wait = login_throttled(key)
        if wait:
            return error(f"Nhập sai nhiều lần. Thử lại sau {wait} giây", 429)
        accs = [a for a in find_accounts(ident) if _count("password.code_failed", a["id"]) < CODE_FAILS_PER_HOUR]
        row = next((a for a in accs if code_ok(a, d.get("code"))), None)
        if not row:
            login_failed(key)
            for a in accs:
                _log("password.code_failed", a)
            return error("Mã không đúng hoặc đã hết hạn. Kiểm tra lại email mới nhất, hoặc gửi lại mã.", 400)
        login_ok(key)
    problem = password_problem(pw)
    if problem:
        return error(problem)
    ex("UPDATE cms_accounts SET password_hash=?, last_login=? WHERE id=?", (hash_password(pw), now(), row["id"]))
    _log("password.reset", row, {"via": "link" if d.get("token") else "code"})
    row = q("SELECT * FROM cms_accounts WHERE id=?", (row["id"],), one=True)
    _notify_changed(row)
    return jsonify(ok=True, token=token_for(row), user=account_public(row))


def _notify_changed(row):
    try:
        import go_mail
        if row["email"] and go_mail.ready():
            text, html = go_mail.compose("Mật khẩu Xanh24 đã được đổi", [
                f"Chào {row['full_name'] or row['username']},",
                f"Mật khẩu tài khoản “{row['username']}” vừa được đặt lại.",
                "Nếu không phải bạn, hãy dùng chức năng Quên mật khẩu để đặt lại ngay và liên hệ Xanh24."])
            go_mail.deliver(row["email"], "Mật khẩu Xanh24 đã được đổi", text, html)
    except Exception as e:
        print(f"  (cms_password notify: {type(e).__name__}: {e})")
