"""Cổng đối tác (đặt quảng cáo tự phục vụ) — giai đoạn 0: khung kết nối CSDL Postgres riêng.

Dữ liệu đơn hàng/thanh toán/chiến dịch/proof-of-play nằm ở Postgres (Supabase, schema `partner`),
tách khỏi CSDL chính. Module CHỈ hoạt động khi đặt biến môi trường DATABASE_URL_PARTNER;
không đặt thì không đăng ký route nào và ứng dụng chạy như cũ.

Lưu ý tên biến: cố ý KHÔNG kết thúc bằng `_URL` để hàm tìm CSDL chính trong db.py không nhặt nhầm.
Lược đồ: server/migrations_partner/*.sql (chạy thủ công/qua công cụ migrate, không tự chạy khi khởi động).
"""
import os

from flask import jsonify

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
                cur.execute("SELECT code, name, description, unit, quantity, duration_days, price_vnd "
                            "FROM partner.packages WHERE active ORDER BY sort, id")
                cols = [d.name for d in cur.description]
                items = [dict(zip(cols, r)) for r in cur.fetchall()]
        except Exception as e:
            _log_error("packages", e, dsn)
            return jsonify(error="Dịch vụ tạm thời không khả dụng"), 503
        return jsonify(items=items)
