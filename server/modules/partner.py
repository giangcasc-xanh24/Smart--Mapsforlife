"""Cổng đối tác (đặt quảng cáo tự phục vụ) — giai đoạn 1: đăng ký, chọn gói, đơn hàng, chuyển khoản, hoàn tiền.

Dữ liệu đơn hàng/thanh toán/chiến dịch/proof-of-play nằm ở Postgres (Supabase, schema `partner`),
tách khỏi CSDL chính. Module CHỈ hoạt động khi đặt biến môi trường DATABASE_URL_PARTNER;
không đặt thì không đăng ký route nào và ứng dụng chạy như cũ.

Lưu ý tên biến: cố ý KHÔNG kết thúc bằng `_URL` để hàm tìm CSDL chính trong db.py không nhặt nhầm.
Lược đồ: server/migrations_partner/*.sql (chạy thủ công/qua công cụ migrate, không tự chạy khi khởi động).
"""
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import g, jsonify, request

import go_mail
import go_notify

KEY = "partner"
ENV = "DATABASE_URL_PARTNER"


def _dsn():
    v = os.environ.get(ENV, "").strip()
    return v if v.startswith(("postgres://", "postgresql://")) else ""


def _dsn_shape(dsn):
    """Mô tả hình dạng chuỗi kết nối để chẩn đoán, KHÔNG gồm mật khẩu."""
    import re
    m = re.match(r"^(postgres(?:ql)?)://([^:/@]*):(.*)@([^@/?#]*?)(?::(\d+))?(/[^?]*)?(\?.*)?$", dsn, re.S)
    if not m:
        return "dsn không khớp dạng user:mật-khẩu@host:cổng/db"
    scheme, user, pw, host, port, db, _q = m.groups()
    special = "".join(sorted({ch for ch in pw if ch in "[]@#/?: %\"'\\"}))
    return (f"user={user} host={host} port={port} db={(db or '')[1:]} "
            f"pw_len={len(pw)} pw_ky_tu_dac_biet={special or 'không'}")


def _log_error(where, e, dsn):
    """Ghi lý do lỗi vào log máy chủ để chẩn đoán, KHÔNG lộ mật khẩu/chuỗi kết nối."""
    import re
    msg = " ".join(str(e).split())
    m = re.match(r"^postgres(?:ql)?://[^:/@]*:(.*)@", dsn, re.S)
    for secret in filter(None, {dsn, m.group(1) if m else None}):
        msg = msg.replace(secret, "***")
    print(f"    (partner: {where} lỗi {type(e).__name__}: {msg[:300]!r} | {_dsn_shape(dsn)})")


def _connect(dsn):
    import psycopg  # đã có trong requirements.txt
    # prepare_threshold=None: tương thích pooler (PgBouncer/Supavisor)
    return psycopg.connect(dsn, autocommit=True, prepare_threshold=None, connect_timeout=8)


def register(app, ctx):
    dsn = _dsn()
    if not dsn:
        print(f"    (partner: bỏ qua — chưa đặt {ENV})")
        return

    @app.route(f"/api/modules/{KEY}/health", endpoint=f"mod_{KEY}_health")
    @ctx.require("users.manage")  # chỉ Admin S0
    def health():
        try:
            with _connect(dsn) as c, c.cursor() as cur:
                cur.execute("SELECT version FROM partner.schema_migrations ORDER BY applied_at")
                versions = [r[0] for r in cur.fetchall()]
        except Exception as e:  # không lộ chi tiết kết nối ra ngoài
            _log_error("health", e, dsn)
            return jsonify(ok=False, error=type(e).__name__), 503
        return jsonify(ok=True, migrations=versions)

    @app.route("/api/public/partner/packages", endpoint=f"mod_{KEY}_packages")
    def packages():
        """Danh sách gói đang bán (chỉ gói có giá và được bật)."""
        try:
            with _connect(dsn) as c, c.cursor() as cur:
                cur.execute("SELECT code, name, description, unit, quantity, duration_days, price_vnd, image_url, benefits "
                            "FROM partner.packages WHERE active ORDER BY sort, id")
                cols = [d.name for d in cur.description]
                items = [dict(zip(cols, r)) for r in cur.fetchall()]
        except Exception as e:
            _log_error("packages", e, dsn)
            return jsonify(error="Dịch vụ tạm thời không khả dụng"), 503
        return jsonify(items=items)

    # ------------------------------------------------------------------ giai đoạn 1
    import functools
    import cms as cms_mod
    import partner_logic as pl
    from auth import hash_password, login_failed, login_throttled, password_problem
    from db import ex as main_ex, now as main_now, q as main_q

    def err(msg, status=400, **extra):
        return jsonify(error=msg, **extra), status

    def body():
        return request.get_json(silent=True) or {}

    def ser(v):
        if isinstance(v, (datetime,)):
            return v.astimezone(pl.ICT).isoformat()
        if isinstance(v, uuid.UUID):
            return str(v)
        if isinstance(v, dict):
            return {k: ser(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [ser(x) for x in v]
        return v

    def rows(cur):
        cols = [d.name for d in cur.description]
        return [ser(dict(zip(cols, r))) for r in cur.fetchall()]

    @contextmanager
    def tx():
        """Một giao dịch Postgres; lỗi thì hoàn tác."""
        with _connect(dsn) as c:
            with c.transaction():
                with c.cursor() as cur:
                    yield cur

    def db_failure(where, e):
        _log_error(where, e, dsn)
        return err("Dịch vụ tạm thời không khả dụng", 503)

    ORDER_COLS = ("o.id, o.code, o.status, o.amount_vnd, o.note, o.created_at, o.paid_at, o.review_due_at, "
                  "p.code AS package_code, p.name AS package_name, p.duration_days, o.partner_account_id")

    def event(cur, order_id, frm, to, actor, reason=""):
        cur.execute("INSERT INTO partner.order_events(order_id, from_status, to_status, actor, reason) VALUES (%s,%s,%s,%s,%s)",
                    (order_id, frm, to, actor, reason[:500]))

    after_paid_hooks = []

    def after_paid(cur, oid):
        """Gọi sau khi đơn chuyển sang in_review (đã nhận tiền) — dùng cho Xanh24 Go! (tự duyệt lời chúc mẫu)."""
        for f in after_paid_hooks:
            f(cur, oid)

    def settings_map(cur):
        cur.execute("SELECT key, value FROM partner.settings")
        return {k: v for k, v in cur.fetchall()}

    def payment_info(cur, order_code, amount):
        s = settings_map(cur)
        info = {"bank_name": s.get("bank_name", ""), "account_number": s.get("account_number", ""),
                "account_holder": s.get("account_holder", ""), "transfer_content": order_code, "amount_vnd": amount}
        return info if info["bank_name"] and info["account_number"] and info["account_holder"] else None

    # ---- đối tác: đăng ký / hồ sơ
    @app.route("/api/public/partner/register", methods=["POST"], endpoint=f"mod_{KEY}_register")
    def register_partner():
        if request.content_length and request.content_length > 4096:
            return err("Thông tin đăng ký quá dài", 413)
        d = body()
        key = f"partner-reg|{request.remote_addr}"
        wait = login_throttled(key)
        if wait:
            return err(f"Thử lại sau {wait} giây", 429)
        v, problem = pl.clean_registration(d)
        if not problem:
            problem = password_problem(str(d.get("password") or ""))
        if problem:
            return err(problem)
        if main_q("SELECT 1 FROM cms_accounts WHERE lower(username)=?", (v["username"],), one=True) or main_q(
                "SELECT 1 FROM users WHERE lower(username)=?", (v["username"],), one=True):
            return err("Tên đăng nhập đã tồn tại")
        from cms import contact_taken
        taken = contact_taken(v["email"], v["phone"])
        if taken:
            return err(taken, 409)
        login_failed(key)  # mỗi đăng ký tính một lượt: quá 5 lượt/IP sẽ bị giãn cách
        try:
            uid = main_ex("INSERT INTO cms_accounts(username,password_hash,full_name,email,phone,birth_date,gender,role,wards,active,read_only,created_at) "
                          "VALUES(?,?,?,?,?,'','','USER','[]',1,0,?)",
                          (v["username"], hash_password(str(d["password"])), v["contact_name"], v["email"], v["phone"], main_now()))
        except Exception:
            if main_q("SELECT 1 FROM cms_accounts WHERE lower(username)=?", (v["username"],), one=True):
                return err("Tên đăng nhập đã tồn tại")
            raise
        try:
            with tx() as cur:
                cur.execute("INSERT INTO partner.profiles(account_id, company_name, tax_id, contact_name, phone, email, source) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (uid, v["company_name"], v["tax_id"], v["contact_name"], v["phone"], v["email"], v["source"]))
                go_notify.welcome(cur, uid, v["email"], v["contact_name"], v["username"])
        except Exception as e:
            main_ex("DELETE FROM cms_accounts WHERE id=?", (uid,))  # hoàn tác: không để tài khoản mồ côi
            return db_failure("register", e)
        try:
            go_mail.flush(tx, 5)  # gửi thư chào mừng; lỗi gửi không làm hỏng đăng ký (thư vẫn nằm trong hàng đợi)
        except Exception:
            pass
        try:  # Túi Xu Go!: quà chào mừng cho tài khoản mới (chỉ dùng mời Mai)
            import tui_xu
            if tui_xu.enabled():
                tui_xu.welcome_safe(uid)
        except Exception:
            pass
        row = main_q("SELECT * FROM cms_accounts WHERE id=?", (uid,), one=True)
        return jsonify(ok=True, token=cms_mod.token_for(row), user=cms_mod.account_public(row)), 201

    def partner_required(fn):
        """Đăng nhập CMS (vai trò USER) và đã có hồ sơ đối tác."""
        @cms_mod.authenticate
        @functools.wraps(fn)
        def wrapped(*a, **kw):
            if g.cms_user.get("role") != "USER":
                return err("Không có quyền", 403)
            try:
                with tx() as cur:
                    cur.execute("SELECT company_name, tax_id, contact_name, phone, email FROM partner.profiles WHERE account_id=%s",
                                (g.cms_user["id"],))
                    prof = rows(cur)
            except Exception as e:
                return db_failure("profile", e)
            if not prof:
                return err("Tài khoản chưa đăng ký làm đối tác", 403, need_register=True)
            g.partner = prof[0]
            return fn(*a, **kw)
        return wrapped

    @app.route("/api/partner/activate", methods=["POST"], endpoint=f"mod_{KEY}_activate")
    @cms_mod.authenticate
    def activate_partner():
        """Tài khoản người dùng Xanh24 đã có (đăng ký ở xanh24.com, Sự kiện, Mai) bật tính năng đăng quảng cáo:
        chỉ thêm hồ sơ đối tác, không tạo tài khoản mới."""
        if request.content_length and request.content_length > 4096:
            return err("Thông tin quá dài", 413)
        if g.cms_user.get("role") != "USER":
            return err("Chỉ tài khoản người dùng mới bật được đăng quảng cáo", 403)
        d = dict(body() or {})
        d["username"] = "tai-khoan-co-san"  # tài khoản đã có: chỉ kiểm tra phần thông tin cửa hàng
        v, problem = pl.clean_registration(d)
        if problem:
            return err(problem)
        v["username"] = g.cms_user["username"]
        try:
            with tx() as cur:
                cur.execute("SELECT 1 FROM partner.profiles WHERE account_id=%s", (g.cms_user["id"],))
                if cur.fetchone():
                    return jsonify(ok=True, already=True)
                cur.execute("INSERT INTO partner.profiles(account_id, company_name, tax_id, contact_name, phone, email, source) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (g.cms_user["id"], v["company_name"], v["tax_id"], v["contact_name"], v["phone"], v["email"], v["source"]))
                go_notify.welcome(cur, g.cms_user["id"], v["email"], v["contact_name"], v["username"])
        except Exception as e:
            return db_failure("activate", e)
        try:
            go_mail.flush(tx, 5)
        except Exception:
            pass
        return jsonify(ok=True), 201

    @app.route("/api/partner/me", endpoint=f"mod_{KEY}_me")
    @partner_required
    def partner_me():
        return jsonify(profile=g.partner, username=g.cms_user["username"])

    # ---- đối tác: đơn hàng
    def own_order(cur, oid, lock=False, owner=None):
        try:
            oid = uuid.UUID(str(oid))
        except ValueError:
            return None
        cur.execute(f"SELECT {ORDER_COLS} FROM partner.orders o JOIN partner.packages p ON p.id=o.package_id "
                    f"WHERE o.id=%s AND o.partner_account_id=%s" + (" FOR UPDATE OF o" if lock else ""),
                    (oid, owner or g.cms_user["id"]))
        r = rows(cur)
        return r[0] if r else None

    @app.route("/api/partner/orders", methods=["GET"], endpoint=f"mod_{KEY}_orders")
    @partner_required
    def my_orders():
        try:
            with tx() as cur:
                cur.execute(f"SELECT {ORDER_COLS} FROM partner.orders o JOIN partner.packages p ON p.id=o.package_id "
                            "WHERE o.partner_account_id=%s ORDER BY o.created_at DESC LIMIT 200", (g.cms_user["id"],))
                items = rows(cur)
        except Exception as e:
            return db_failure("orders", e)
        return jsonify(items=items)

    @app.route("/api/partner/orders", methods=["POST"], endpoint=f"mod_{KEY}_order_create")
    @partner_required
    def create_order():
        d = body()
        code = str(d.get("package_code") or "").strip()
        note = str(d.get("note") or "").strip()[:500]
        try:
            with tx() as cur:
                cur.execute("SELECT id, price_vnd FROM partner.packages WHERE code=%s AND active", (code,))
                pk = cur.fetchone()
                if not pk:
                    return err("Gói không tồn tại hoặc chưa mở bán", 404)
                cur.execute("SELECT count(*) FROM partner.orders WHERE partner_account_id=%s AND status='draft'", (g.cms_user["id"],))
                if cur.fetchone()[0] >= 10:
                    return err("Bạn đang có quá nhiều đơn nháp, hãy huỷ bớt")
                for _ in range(5):  # mã đơn ngẫu nhiên, thử lại nếu trùng
                    oc = pl.new_order_code()
                    cur.execute("SELECT 1 FROM partner.orders WHERE code=%s", (oc,))
                    if not cur.fetchone():
                        break
                cur.execute("INSERT INTO partner.orders(partner_account_id, package_id, status, amount_vnd, note, code) "
                            "VALUES (%s,%s,'draft',%s,%s,%s) RETURNING id", (g.cms_user["id"], pk[0], pk[1], note, oc))
                oid = cur.fetchone()[0]
                event(cur, oid, None, "draft", f"partner:{g.cms_user['id']}")
                order = own_order(cur, oid)
        except Exception as e:
            return db_failure("order_create", e)
        return jsonify(ok=True, order=order), 201

    @app.route("/api/partner/orders/<oid>", methods=["GET"], endpoint=f"mod_{KEY}_order_get")
    @partner_required
    def get_order(oid):
        try:
            with tx() as cur:
                order = own_order(cur, oid)
                if not order:
                    return err("Không tìm thấy đơn", 404)
                pay = payment_info(cur, order["code"], order["amount_vnd"]) if order["status"] == "pending_payment" else None
                cur.execute("SELECT from_status, to_status, actor, reason, at FROM partner.order_events WHERE order_id=%s ORDER BY at, id",
                            (order["id"],))
                events = rows(cur)
        except Exception as e:
            return db_failure("order_get", e)
        return jsonify(order=order, payment=pay, events=events)

    @app.route("/api/partner/orders/<oid>/submit", methods=["POST"], endpoint=f"mod_{KEY}_order_submit")
    @partner_required
    def submit_order(oid):
        try:
            with tx() as cur:
                order = own_order(cur, oid, lock=True)
                if not order:
                    return err("Không tìm thấy đơn", 404)
                if not pl.can_transition(order["status"], "pending_payment"):
                    return err("Đơn không ở trạng thái nháp")
                pay = payment_info(cur, order["code"], order["amount_vnd"])
                if not pay:
                    return err("Hệ thống chưa cấu hình tài khoản nhận tiền, vui lòng liên hệ quản trị", 409)
                cur.execute("UPDATE partner.orders SET status='pending_payment', updated_at=now() WHERE id=%s", (order["id"],))
                event(cur, order["id"], order["status"], "pending_payment", f"partner:{g.cms_user['id']}")
                order = own_order(cur, oid)
        except Exception as e:
            return db_failure("order_submit", e)
        return jsonify(ok=True, order=order, payment=pay)

    @app.route("/api/partner/orders/<oid>/cancel", methods=["POST"], endpoint=f"mod_{KEY}_order_cancel")
    @partner_required
    def cancel_order(oid):
        try:
            with tx() as cur:
                order = own_order(cur, oid, lock=True)
                if not order:
                    return err("Không tìm thấy đơn", 404)
                if order["status"] not in pl.PARTNER_CANCELLABLE:
                    return err("Đơn đã thanh toán: hãy gửi yêu cầu hoàn tiền", 409)
                cur.execute("UPDATE partner.orders SET status='cancelled', updated_at=now() WHERE id=%s", (order["id"],))
                event(cur, order["id"], order["status"], "cancelled", f"partner:{g.cms_user['id']}")
                order = own_order(cur, oid)
        except Exception as e:
            return db_failure("order_cancel", e)
        hook = app.config.get("X24_SEPAY_CANCEL")  # huỷ VA SePay còn chờ của đơn (partner_pay_routes)
        if hook:
            hook(order["id"])
        return jsonify(ok=True, order=order)

    @app.route("/api/partner/orders/<oid>/refund-request", methods=["POST"], endpoint=f"mod_{KEY}_order_refund_request")
    @partner_required
    def refund_request(oid):
        try:
            with tx() as cur:
                order = own_order(cur, oid, lock=True)
                if not order:
                    return err("Không tìm thấy đơn", 404)
                if order["status"] not in pl.REFUNDABLE:
                    return err("Chỉ hoàn tiền được khi nội dung chưa được duyệt", 409)
                event(cur, order["id"], order["status"], order["status"], f"partner:{g.cms_user['id']}",
                      "Đối tác yêu cầu hoàn tiền: " + str(body().get("reason") or "")[:300])
        except Exception as e:
            return db_failure("refund_request", e)
        return jsonify(ok=True, message="Đã ghi nhận yêu cầu hoàn tiền, quản trị sẽ xử lý")

    # ---- quản trị (Admin S0)
    def actor():
        return f"admin:{g.user['username']}"

    @app.route(f"/api/modules/{KEY}/admin/orders", endpoint=f"mod_{KEY}_admin_orders")
    @ctx.require("users.manage")
    def admin_orders():
        status = request.args.get("status", "")
        try:
            with tx() as cur:
                cur.execute(f"SELECT {ORDER_COLS}, pr.company_name, pr.phone, pr.email, "
                            "(SELECT count(*) FROM partner.order_events e WHERE e.order_id=o.id AND e.reason LIKE 'Đối tác yêu cầu hoàn tiền%%') AS refund_requests "
                            "FROM partner.orders o JOIN partner.packages p ON p.id=o.package_id "
                            "LEFT JOIN partner.profiles pr ON pr.account_id=o.partner_account_id "
                            "WHERE (%s='' OR o.status=%s) ORDER BY o.created_at DESC LIMIT 300", (status, status))
                items = rows(cur)
        except Exception as e:
            return db_failure("admin_orders", e)
        return jsonify(items=items)

    @app.route(f"/api/modules/{KEY}/admin/orders/<oid>/confirm-payment", methods=["POST"], endpoint=f"mod_{KEY}_admin_confirm")
    @ctx.require("users.manage")
    def confirm_payment(oid):
        d = body()
        bank_ref = str(d.get("bank_ref") or "").strip()[:100]
        if not bank_ref:
            return err("Cần mã giao dịch ngân hàng để đối soát")
        try:
            oid_u = uuid.UUID(str(oid))
        except ValueError:
            return err("Mã đơn không hợp lệ", 404)
        try:
            with tx() as cur:
                cur.execute("SELECT status, amount_vnd FROM partner.orders WHERE id=%s FOR UPDATE", (oid_u,))
                o = cur.fetchone()
                if not o:
                    return err("Không tìm thấy đơn", 404)
                if o[0] != "pending_payment":
                    return err("Đơn không ở trạng thái chờ thanh toán", 409)
                try:
                    amount = int(d.get("amount_vnd"))
                except (TypeError, ValueError):
                    return err("Cần số tiền đã nhận")
                if amount != o[1]:
                    return err(f"Số tiền nhận ({amount}) khác số tiền đơn ({o[1]}); xử lý ngoài hệ thống rồi nhập lại đúng số", 409)
                cur.execute("SELECT 1 FROM partner.payments WHERE provider='manual_transfer' AND provider_txn_id=%s", (bank_ref,))
                if cur.fetchone():
                    return err("Mã giao dịch này đã được dùng cho đơn khác", 409)
                cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status, raw) "
                            "VALUES (%s,'manual_transfer',%s,%s,'succeeded', %s::jsonb)",
                            (oid_u, bank_ref, amount, '{"confirmed_by": "%s"}' % g.user["username"].replace('"', "")))
                due = pl.add_working_hours(datetime.now(timezone.utc))
                cur.execute("UPDATE partner.orders SET status='in_review', paid_at=now(), review_due_at=%s, updated_at=now() WHERE id=%s",
                            (due, oid_u))
                event(cur, oid_u, "pending_payment", "paid", actor(), f"Đã nhận tiền, mã GD {bank_ref}")
                event(cur, oid_u, "paid", "in_review", "system", "Chờ duyệt nội dung (hạn 4 giờ làm việc)")
                after_paid(cur, oid_u)
        except Exception as e:
            return db_failure("confirm_payment", e)
        ctx.audit("partner.confirm_payment", "partner_order", str(oid_u), {"bank_ref": bank_ref})
        return jsonify(ok=True, review_due_at=ser(due))

    @app.route(f"/api/modules/{KEY}/admin/orders/<oid>/refund", methods=["POST"], endpoint=f"mod_{KEY}_admin_refund")
    @ctx.require("users.manage")
    def refund_order(oid):
        reason = str(body().get("reason") or "").strip()[:300]
        try:
            oid_u = uuid.UUID(str(oid))
        except ValueError:
            return err("Mã đơn không hợp lệ", 404)
        try:
            with tx() as cur:
                cur.execute("SELECT status, amount_vnd FROM partner.orders WHERE id=%s FOR UPDATE", (oid_u,))
                o = cur.fetchone()
                if not o:
                    return err("Không tìm thấy đơn", 404)
                if o[0] not in pl.REFUNDABLE:
                    return err("Chỉ hoàn tiền được khi nội dung chưa được duyệt", 409)
                cur.execute("UPDATE partner.payments SET status='refunded', updated_at=now() WHERE order_id=%s AND status='succeeded'", (oid_u,))
                cur.execute("UPDATE partner.orders SET status='refunded', updated_at=now() WHERE id=%s", (oid_u,))
                event(cur, oid_u, o[0], "refunded", actor(), reason or "Hoàn tiền 100% (chưa duyệt nội dung)")
        except Exception as e:
            return db_failure("refund", e)
        ctx.audit("partner.refund", "partner_order", str(oid_u), {"amount_vnd": o[1]})
        return jsonify(ok=True, refund_amount_vnd=o[1], note="Hoàn tiền thực tế bằng chuyển khoản ngoài hệ thống")

    @app.route(f"/api/modules/{KEY}/admin/packages", endpoint=f"mod_{KEY}_admin_packages")
    @ctx.require("users.manage")
    def admin_packages():
        try:
            with tx() as cur:
                cur.execute("SELECT code, name, description, unit, quantity, duration_days, price_vnd, active, sort, image_url, benefits, "
                            "(SELECT count(*) FROM partner.orders o WHERE o.package_id=partner.packages.id) AS order_count "
                            "FROM partner.packages ORDER BY sort, id")
                items = rows(cur)
        except Exception as e:
            return db_failure("admin_packages", e)
        return jsonify(items=items)

    UNITS = ("plays_per_day", "plays_total", "days")

    def clean_package(d, creating):
        """Kiểm tra và chuẩn hoá dữ liệu gói. Trả về (dict cột→giá trị, lỗi)."""
        out = {}
        def text(f, limit, required=False):
            if f in d:
                v = " ".join(str(d[f] or "").split()) if f != "description" else str(d[f] or "").strip()
                if required and not v:
                    return f"{f} không được trống"
                out[f] = v[:limit]
            elif creating and required:
                return f"Thiếu {f}"
        for f, lim, req in (("name", 120, True), ("description", 1000, False)):
            e = text(f, lim, req)
            if e:
                return None, e.replace("name", "Tên gói").replace("description", "Mô tả")
        if "unit" in d or creating:
            if d.get("unit", "plays_per_day") not in UNITS:
                return None, "Đơn vị gói không hợp lệ"
            out["unit"] = d.get("unit", "plays_per_day")
        for f, label in (("quantity", "Số lượng"), ("duration_days", "Thời hạn (ngày)")):
            if f in d or creating:
                try:
                    v = int(d.get(f))
                except (TypeError, ValueError):
                    return None, f"{label} không hợp lệ"
                if not 0 < v <= 1000000:
                    return None, f"{label} phải từ 1 đến 1.000.000"
                out[f] = v
        if "price_vnd" in d:
            try:
                v = None if d["price_vnd"] in (None, "") else int(d["price_vnd"])
            except (TypeError, ValueError):
                return None, "Giá không hợp lệ"
            if v is not None and not 0 <= v <= 100_000_000_000:
                return None, "Giá không hợp lệ"
            out["price_vnd"] = v
        if "sort" in d:
            try:
                out["sort"] = int(d["sort"])
            except (TypeError, ValueError):
                return None, "Thứ tự không hợp lệ"
        if "active" in d:
            out["active"] = bool(d["active"])
        if "image_url" in d:
            u = str(d["image_url"] or "").strip()
            if u and not (u.startswith("https://") or u.startswith("/uploads/")) or len(u) > 500 or any(c in u for c in " \"'<>"):
                return None, "Ảnh phải là địa chỉ https:// hoặc /uploads/…"
            out["image_url"] = u
        if "benefits" in d:
            b = d["benefits"]
            if isinstance(b, str):
                b = b.splitlines()
            if not isinstance(b, list) or len(b) > 12:
                return None, "Quyền lợi tối đa 12 dòng"
            b = [" ".join(str(x or "").split())[:200] for x in b]
            out["benefits"] = [x for x in b if x]
        return out, None

    def pkg_sql_values(cols):
        names, ph, args = [], [], []
        for k, v in cols.items():
            names.append(k)
            if k == "benefits":
                ph.append("%s::jsonb")
                args.append(json.dumps(v, ensure_ascii=False))
            else:
                ph.append("%s")
                args.append(v)
        return names, ph, args

    @app.route(f"/api/modules/{KEY}/admin/packages", methods=["POST"], endpoint=f"mod_{KEY}_admin_package_create")
    @ctx.require("users.manage")
    def admin_package_create():
        d = body()
        code = str(d.get("code") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", code):
            return err("Mã gói gồm 2–40 ký tự a-z, 0-9, dấu gạch ngang")
        cols, problem = clean_package(d, creating=True)
        if problem:
            return err(problem)
        cols["code"] = code
        names, ph, args = pkg_sql_values(cols)
        try:
            with tx() as cur:
                cur.execute(f"INSERT INTO partner.packages({', '.join(names)}) VALUES ({', '.join(ph)}) RETURNING code", args)
                cur.fetchone()
        except Exception as e:
            msg = str(e)
            if "packages_code_key" in msg or "duplicate key" in msg:
                return err("Mã gói đã tồn tại", 409)
            if "packages_active_needs_price" in msg:
                return err("Chỉ bật bán khi gói đã có giá", 409)
            return db_failure("admin_package_create", e)
        ctx.audit("partner.package_create", "partner_package", code, {"price_vnd": cols.get("price_vnd")})
        return jsonify(ok=True, code=code), 201

    @app.route(f"/api/modules/{KEY}/admin/packages/<code>", methods=["PUT"], endpoint=f"mod_{KEY}_admin_package_put")
    @ctx.require("users.manage")
    def admin_package_put(code):
        cols, problem = clean_package(body(), creating=False)
        if problem:
            return err(problem)
        if not cols:
            return err("Không có gì để cập nhật")
        names, ph, args = pkg_sql_values(cols)
        try:
            with tx() as cur:
                cur.execute(f"UPDATE partner.packages SET {', '.join(n + '=' + p for n, p in zip(names, ph))}, updated_at=now() "
                            "WHERE code=%s RETURNING code", (*args, code))
                if not cur.fetchone():
                    return err("Không tìm thấy gói", 404)
        except Exception as e:
            if "packages_active_needs_price" in str(e):
                return err("Chỉ bật bán khi gói đã có giá", 409)
            return db_failure("admin_package_put", e)
        ctx.audit("partner.package_update", "partner_package", code, {k: cols[k] for k in cols if k in ("price_vnd", "active")})
        return jsonify(ok=True)

    @app.route(f"/api/modules/{KEY}/admin/packages/<code>", methods=["DELETE"], endpoint=f"mod_{KEY}_admin_package_delete")
    @ctx.require("users.manage")
    def admin_package_delete(code):
        try:
            with tx() as cur:
                cur.execute("SELECT id FROM partner.packages WHERE code=%s FOR UPDATE", (code,))
                r = cur.fetchone()
                if not r:
                    return err("Không tìm thấy gói", 404)
                cur.execute("SELECT count(*) FROM partner.orders WHERE package_id=%s", (r[0],))
                if cur.fetchone()[0]:
                    return err("Gói đã có đơn hàng nên không xoá được, hãy tắt bán", 409)
                cur.execute("DELETE FROM partner.packages WHERE id=%s", (r[0],))
        except Exception as e:
            return db_failure("admin_package_delete", e)
        ctx.audit("partner.package_delete", "partner_package", code, {})
        return jsonify(ok=True)

    SETTING_KEYS = ("bank_name", "account_number", "account_holder")

    @app.route(f"/api/modules/{KEY}/admin/settings", methods=["GET", "PUT"], endpoint=f"mod_{KEY}_admin_settings")
    @ctx.require("users.manage")
    def admin_settings():
        try:
            with tx() as cur:
                if request.method == "PUT":
                    d = body()
                    for k in SETTING_KEYS:
                        if k in d:
                            val = " ".join(str(d[k] or "").split())[:120]
                            cur.execute("INSERT INTO partner.settings(key, value) VALUES (%s,%s) "
                                        "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=now()", (k, val))
                s = settings_map(cur)
        except Exception as e:
            return db_failure("admin_settings", e)
        if request.method == "PUT":
            ctx.audit("partner.settings_update", "partner_settings", "", {"keys": [k for k in SETTING_KEYS if k in body()]})
        return jsonify(**{k: s.get(k, "") for k in SETTING_KEYS})

    # ---- thanh toán tự động (VNPay / MoMo / VietQR + webhook ngân hàng)
    import types
    import partner_pay_routes
    partner_pay_routes.register(app, ctx, types.SimpleNamespace(
        tx=tx, err=err, body=body, event=event, settings_map=settings_map, partner_required=partner_required,
        own_order=own_order, db_failure=db_failure, log=lambda where, e: _log_error(where, e, dsn),
        after_paid=after_paid, after_paid_hooks=after_paid_hooks, ser=ser, rows=rows))

    # ---- Xanh24 Go!: chiến dịch, lịch phát, ảnh, trình phát kiosk, duyệt nội dung
    import go_routes
    go_routes.register(app, ctx, types.SimpleNamespace(
        tx=tx, err=err, body=body, event=event, partner_required=partner_required, db_failure=db_failure,
        after_paid_hooks=after_paid_hooks, ser=ser, rows=rows),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "web", "go"))
