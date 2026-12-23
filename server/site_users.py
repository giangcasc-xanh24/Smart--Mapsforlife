"""Danh sách khách tự đăng ký trên xanh24.com (trang /admin → Người dùng đăng ký).

Phân quyền (chủ dự án chốt 23/12/2026):
  S1: chỉ xem, không tải, không sửa. Máy chủ chia trang nên không lấy được cả danh sách một lần.
  S0: toàn quyền: xem, sửa thông tin, đặt lại mật khẩu, khoá / mở khoá, tải CSV.
Không trả mật khẩu, ngày sinh, giới tính.
"""
import csv
import io
import re
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Response, jsonify, request

from auth import audit, hash_password, password_problem, require
from db import ex, now, q

site_users = Blueprint("site_users", __name__)
PAGE_SIZE = 50
DAY = 86400
ICT = 7 * 3600


def partner_companies():
    """{account_id: tên công ty} từ cổng đối tác; None khi chưa cấu hình hoặc tạm thời không kết nối được."""
    from modules import partner as pm
    dsn = pm._dsn()
    if not dsn:
        return None
    try:
        with pm._connect(dsn) as c, c.cursor() as cur:
            cur.execute("SELECT account_id, company_name FROM partner.profiles")
            return {int(r[0]): r[1] or "" for r in cur.fetchall()}
    except Exception as e:
        pm._log_error("site_users", e, dsn)
        return None


def _like(text):
    return "%" + re.sub(r"([!%_])", r"!\1", text) + "%"


def _filter(companies):
    """Điều kiện lọc (ô tìm kiếm + loại tài khoản) dùng chung cho danh sách và tệp tải về."""
    known = companies or {}
    where, args = ["role='USER'"], []

    text = str(request.args.get("q") or "").strip()[:100]
    if text:
        ors = [f"{col} LIKE ? ESCAPE '!'" for col in ("username", "full_name", "email", "phone")]
        vals = [_like(text)] * 4
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 6 and re.fullmatch(r"[\d\s.()+-]+", text):
            # 0912 345 678 = +84912345678: so phần số sau đầu 0 / 84, bỏ khoảng trắng và dấu
            core = re.sub(r"^(84|0)", "", digits)
            ors.append("REPLACE(REPLACE(REPLACE(phone,' ',''),'.',''),'-','') LIKE ?")
            vals.append(f"%{core}%")
        hits = [i for i, name in known.items() if text.casefold() in name.casefold()]
        if hits:
            ors.append(f"id IN ({','.join('?' * len(hits))})")
            vals += hits
        where.append("(" + " OR ".join(ors) + ")")
        args += vals

    kind = request.args.get("kind")
    if kind in ("partner", "user") and companies is not None:
        ids = list(known)
        if ids:
            where.append(f"id {'IN' if kind == 'partner' else 'NOT IN'} ({','.join('?' * len(ids))})")
            args += ids
        elif kind == "partner":
            where.append("1=0")
    return " AND ".join(where), args


@site_users.route("/api/admin/site-users")
@require("members.read")  # S1 trở lên
def site_user_list():
    companies = partner_companies()
    known = companies or {}
    cond, args = _filter(companies)
    total = q(f"SELECT COUNT(*) n FROM cms_accounts WHERE {cond}", args, one=True)["n"]
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(max(1, request.args.get("page", 1, type=int)), pages)
    rows = q("SELECT id,username,full_name,email,phone,active,created_at,last_login FROM cms_accounts "
             f"WHERE {cond} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
             [*args, PAGE_SIZE, (page - 1) * PAGE_SIZE])
    items = []
    for r in rows:
        d = dict(r)
        d["active"] = bool(d["active"])
        d["partner"] = d["id"] in known
        d["company"] = known.get(d["id"], "")
        items.append(d)

    t = now()
    today = (t + ICT) // DAY * DAY - ICT  # 0 giờ hôm nay, giờ Việt Nam
    s = q("SELECT COUNT(*) n, SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END) today, "
          "SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END) week FROM cms_accounts WHERE role='USER'",
          (today, today - 6 * DAY), one=True)
    ids = {r["id"] for r in q("SELECT id FROM cms_accounts WHERE role='USER'")} if known else set()
    resp = jsonify(items=items, total=total, page=page, pages=pages, page_size=PAGE_SIZE,
                   partner_ok=companies is not None,
                   stats={"all": s["n"], "today": s["today"] or 0, "week": s["week"] or 0,
                          "partners": len(ids & set(known)) if companies is not None else None})
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _csv_cell(v):
    """Chặn công thức: khách tự nhập họ tên, Excel sẽ chạy ô bắt đầu bằng = + - @."""
    v = str(v if v is not None else "")
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _csv_time(t):
    return datetime.fromtimestamp(t, timezone(timedelta(seconds=ICT))).strftime("%d/%m/%Y %H:%M") if t else ""


@site_users.route("/api/admin/site-users/export.csv")
@require("users.manage")  # chỉ Admin S0
def site_user_export():
    companies = partner_companies()
    known = companies or {}
    cond, args = _filter(companies)
    rows = q("SELECT id,username,full_name,email,phone,active,created_at,last_login FROM cms_accounts "
             f"WHERE {cond} ORDER BY created_at DESC, id DESC", args)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Họ tên", "Tên đăng nhập", "Điện thoại", "Email", "Loại", "Công ty", "Ngày đăng ký", "Đăng nhập gần nhất", "Trạng thái"])
    for r in rows:
        kind = "" if companies is None else "Đối tác" if r["id"] in known else "Người dùng"
        w.writerow([_csv_cell(v) for v in (
            r["full_name"], r["username"], r["phone"], r["email"], kind, known.get(r["id"], ""),
            _csv_time(r["created_at"]), _csv_time(r["last_login"]), "Hoạt động" if r["active"] else "Đã khoá")])
    audit("site_user.export", "cms_account", "", {"rows": len(rows)})
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": "attachment; filename=nguoi-dung-dang-ky.csv", "Cache-Control": "no-store"})


@site_users.route("/api/admin/site-users/<int:uid>", methods=["PUT"])
@require("users.manage")  # chỉ Admin S0
def site_user_update(uid):
    from cms import EMAIL_PATTERN, PHONE_PATTERN, contact_taken
    row = q("SELECT * FROM cms_accounts WHERE id=? AND role='USER'", (uid,), one=True)
    if not row:
        return jsonify(error="Không tìm thấy người dùng"), 404
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(error="Dữ liệu không hợp lệ"), 400
    # chỉ kiểm tra ô thật sự đổi, để tài khoản cũ thiếu thông tin vẫn khoá / sửa được
    new = {k: str(d[k] or "").strip() for k in ("full_name", "email", "phone") if k in d}
    if "email" in new:
        new["email"] = new["email"].lower()
    upd = {k: v for k, v in new.items() if v != str(row[k] or "")}
    if len(upd.get("full_name", "")) > 150:
        return jsonify(error="Họ tên quá dài"), 400
    if "email" in upd and (len(upd["email"]) > 200 or not EMAIL_PATTERN.fullmatch(upd["email"])):
        return jsonify(error="Cần email hợp lệ"), 400
    if "phone" in upd and (not PHONE_PATTERN.fullmatch(upd["phone"]) or not 9 <= len(re.sub(r"\D", "", upd["phone"])) <= 15):
        return jsonify(error="Cần số điện thoại hợp lệ"), 400
    taken = contact_taken(upd.get("email", ""), upd.get("phone", ""), except_id=uid)
    if taken:
        return jsonify(error=taken.split(".")[0] + "."), 409
    if "active" in d and bool(d["active"]) != bool(row["active"]):
        upd["active"] = 1 if d["active"] else 0
    if d.get("password"):
        problem = password_problem(str(d["password"]))
        if problem:
            return jsonify(error=problem), 400
        upd["password_hash"] = hash_password(str(d["password"]))
    if upd:
        ex(f"UPDATE cms_accounts SET {','.join(k + '=?' for k in upd)} WHERE id=?", (*upd.values(), uid))
        # nhật ký chỉ ghi ô nào đổi, không chép lại thông tin cá nhân
        audit("site_user.update", "cms_account", uid,
              {"fields": ["password" if k == "password_hash" else k for k in upd], **({"active": upd["active"]} if "active" in upd else {})})
    return jsonify(ok=True)
