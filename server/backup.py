"""Sao lưu cơ sở dữ liệu mỗi đêm: xuất mọi bảng, nén, mã hoá rồi gửi email. Không phụ thuộc gói Supabase, dùng được cả khi chuyển máy chủ.

Bật bằng XANH24_BACKUP_KEY (mật khẩu mã hoá, từ 16 ký tự). MẤT MẬT KHẨU LÀ KHÔNG MỞ ĐƯỢC BẢN SAO: giữ một bản ngoài Vercel.
Nơi nhận: XANH24_BACKUP_MAIL, bỏ trống thì dùng địa chỉ nhận bảng kê hoá đơn. Lịch: /api/public/backup/cron (vercel.json), mỗi ngày gửi một lần,
lỗi thì lượt sau làm lại, lượt cuối vẫn lỗi thì báo Telegram. Khôi phục: tools/khoi_phuc_sao_luu.py.

Tệp: MAGIC + muối 16 byte + nonce 12 byte + AES-256-GCM(zip). Trong zip: manifest.json (cấu trúc bảng, số dòng) và <schema>.<bảng>.copy (COPY dạng chữ).
Không có ảnh trong media_files và tệp trong kho Storage (quá lớn để gửi email).
"""
import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify

import db

backup_bp = Blueprint("backup", __name__)
ICT = timezone(timedelta(hours=7))
MAGIC = b"X24BK1\n"
SKIP_DATA = {"media_files", "dv_nonces", "x24_call_sig"}   # giữ cấu trúc, bỏ dữ liệu: ảnh nặng và mã dùng một lần
MAX_MAIL = 17 * 1024 * 1024   # Gmail nhận tối đa 25 MB, tệp đính kèm phình thêm khoảng 1/3
LAST_TRY = (3, 30)   # từ 3:30 mà vẫn lỗi thì báo Telegram (lượt cuối 3:40)


def key():
    k = os.environ.get("XANH24_BACKUP_KEY", "").strip()
    return k if len(k) >= 16 else ""


def mail_to():
    import xu_invoice
    return os.environ.get("XANH24_BACKUP_MAIL", "").strip() or xu_invoice.mail_to()


def _aes(password, salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32))


def encrypt(data, password):
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + _aes(password, salt).encrypt(nonce, data, MAGIC)


def decrypt(blob, password):
    n = len(MAGIC)
    if blob[:n] != MAGIC:
        raise ValueError("không phải tệp sao lưu Xanh24")
    return _aes(password, blob[n:n + 16]).decrypt(blob[n + 16:n + 28], blob[n + 28:], MAGIC)


def _sources():
    """[(chuỗi kết nối, schema)]: CSDL chính và schema partner (có thể nằm ở chuỗi kết nối riêng)."""
    from modules.partner import _dsn
    out = [(db.DATABASE_URL, db.PG_SCHEMA or "public")] if db.IS_PG else []
    if _dsn():
        out.append((_dsn(), "partner"))
    return out


def _structure(cur, schema):
    """Cấu trúc các bảng của schema, đủ để dựng lại trên một Postgres trống."""
    cur.execute("SELECT c.oid, c.relname, c.relrowsecurity, c.relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relkind='r' ORDER BY c.relname", (schema,))
    tables = []
    for oid, name, rls, force in cur.fetchall():
        cur.execute("SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid), a.attidentity, a.attgenerated "
                    "FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum "
                    "WHERE a.attrelid=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum", (oid,))
        cols = [dict(zip(("name", "type", "notnull", "default", "identity", "generated"), r)) for r in cur.fetchall()]
        cur.execute("SELECT conname, contype::text, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid=%s AND contype IN ('p','u','c','f') ORDER BY conname", (oid,))
        cons = [list(r) for r in cur.fetchall()]
        cur.execute("SELECT pg_get_indexdef(i.indexrelid) FROM pg_index i WHERE i.indrelid=%s AND NOT EXISTS "
                    "(SELECT 1 FROM pg_constraint k WHERE k.conindid=i.indexrelid AND k.conrelid=i.indrelid) ORDER BY 1", (oid,))
        tables.append({"schema": schema, "name": name, "columns": cols, "constraints": cons, "indexes": [r[0] for r in cur.fetchall()],
                       "rls": rls, "force_rls": force})
    cur.execute("SELECT s.sequencename, s.last_value, d.refobjid::regclass::text, a.attname, d.deptype::text FROM pg_sequences s "
                "JOIN pg_class c ON c.relname=s.sequencename AND c.relkind='S' JOIN pg_namespace n ON n.oid=c.relnamespace AND n.nspname=s.schemaname "
                "LEFT JOIN pg_depend d ON d.objid=c.oid AND d.classid='pg_class'::regclass AND d.deptype IN ('a','i') AND d.refobjsubid>0 "
                "LEFT JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid WHERE s.schemaname=%s ORDER BY 1", (schema,))
    seqs = [{"schema": schema, "name": n, "last": last, "table": t, "column": col, "identity": dep == "i"} for n, last, t, col, dep in cur.fetchall()]
    cur.execute("SELECT c.relname, pg_get_viewdef(c.oid), c.reloptions FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=%s AND c.relkind='v' ORDER BY c.oid", (schema,))   # theo oid: view tạo trước đứng trước
    views = [{"schema": schema, "name": n, "body": body, "options": opt or []} for n, body, opt in cur.fetchall()]
    return tables, seqs, views


def dump():
    """(bytes zip chưa mã hoá, manifest). Mỗi CSDL đọc trong một giao dịch chỉ đọc nên các bảng khớp nhau."""
    import psycopg
    from psycopg import sql
    src = _sources()
    if not src:
        raise RuntimeError("máy chủ không dùng Postgres")
    man = {"at": datetime.now(ICT).isoformat(timespec="seconds"), "tables": [], "sequences": [], "views": []}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dsn, schema in src:
            with psycopg.connect(dsn, autocommit=True, prepare_threshold=None, connect_timeout=15) as c, c.cursor() as cur:
                cur.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
                # RLS chặn ngầm thì báo lỗi, không được lặng lẽ xuất bảng rỗng. search_path trống để tên luôn kèm schema.
                cur.execute("SET LOCAL row_security=off")
                cur.execute("SET LOCAL search_path=''")
                cur.execute("SET LOCAL statement_timeout='120s'")
                tables, seqs, views = _structure(cur, schema)
                for t in tables:
                    t["rows"] = None
                    if t["name"] not in SKIP_DATA:
                        names = sql.SQL(",").join(sql.Identifier(x["name"]) for x in t["columns"] if not x["generated"])
                        with z.open(f"{schema}.{t['name']}.copy", "w") as f:
                            with cur.copy(sql.SQL("COPY {}.{} ({}) TO STDOUT").format(sql.Identifier(schema), sql.Identifier(t["name"]), names)) as cp:
                                for chunk in cp:
                                    f.write(chunk)
                        t["rows"] = cur.rowcount
                cur.execute("COMMIT")
            if not tables:
                raise RuntimeError(f"schema {schema} không có bảng nào")
            man["tables"] += tables
            man["sequences"] += seqs
            man["views"] += views
        z.writestr("manifest.json", json.dumps(man, ensure_ascii=False))
    return buf.getvalue(), man


def send(day):
    import go_mail
    if not go_mail.ready():
        raise RuntimeError("chưa cấu hình email (GO_SMTP_*)")
    raw, man = dump()
    blob = encrypt(raw, key())
    if len(blob) > MAX_MAIL:
        raise RuntimeError(f"bản sao lưu {len(blob) / 1048576:.1f} MB, quá lớn để gửi email")
    rows = sum(t["rows"] or 0 for t in man["tables"])
    text, html_body = go_mail.compose(f"Sao lưu dữ liệu ngày {day}", [
        f"Bản sao lưu có {len(man['tables'])} bảng, {rows} dòng, nặng {len(blob) / 1048576:.1f} MB.",
        "Tệp đã mã hoá, chỉ mở được bằng mật khẩu XANH24_BACKUP_KEY. Xin giữ lại email này, đừng chuyển tiếp ra ngoài công ty.",
        "Không gồm ảnh và phim đã tải lên."], footer="Email tự động của Xanh24 Go!")
    go_mail.deliver(mail_to(), f"Sao lưu dữ liệu Xanh24 Go! ngày {day}", text, html_body, files=[(f"xanh24-sao-luu-{day}.x24bk", blob)])
    return {"day": day, "tables": len(man["tables"]), "rows": rows, "bytes": len(blob), "at": db.now()}


def run(at=None):
    at = at or datetime.now(ICT)
    day = at.date().isoformat()
    last = db.get_setting("backup_last") or {}
    if last.get("day") == day:
        return {"ok": True, "done": True}
    try:
        res = send(day)
        db.set_setting("backup_last", res)
        return dict(res, ok=True)
    except Exception as e:
        # thông báo của psycopg có thể kèm chuỗi kết nối: chỉ ghi loại lỗi, trừ lỗi do chính tệp này đặt câu
        why = str(e)[:200] if type(e) is RuntimeError else type(e).__name__
        print(f"[backup] {day}: {why}", flush=True)
        if (at.hour, at.minute) >= LAST_TRY:
            import screen_watch
            screen_watch.alert("backup", f"⚠️ Xanh24 Go!: đêm {at:%d/%m} chưa sao lưu được dữ liệu ({why}). Bản gần nhất: {last.get('day') or 'chưa có'}.")
        return {"ok": False, "error": why}


@backup_bp.route("/api/public/backup/cron", methods=["GET", "POST"])
def api_cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(ok=False), 401
    if not key():
        return jsonify(ok=True, skipped=True)
    r = run()
    return jsonify(r), 200 if r["ok"] else 500
