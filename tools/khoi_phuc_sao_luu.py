#!/usr/bin/env python3
"""Mở hoặc khôi phục bản sao lưu do server/backup.py gửi qua email.

  XANH24_BACKUP_KEY=... python3 tools/khoi_phuc_sao_luu.py ban-sao.x24bk                       # xem có những bảng nào
  XANH24_BACKUP_KEY=... python3 tools/khoi_phuc_sao_luu.py ban-sao.x24bk --ra thu-muc          # giải mã ra thư mục
  XANH24_BACKUP_KEY=... python3 tools/khoi_phuc_sao_luu.py ban-sao.x24bk --vao postgresql://…  # dựng lại vào CSDL TRỐNG

--vao chỉ chạy khi các schema trong bản sao chưa có bảng nào ở CSDL đích, nên không thể ghi đè dữ liệu đang dùng.
Tất cả nằm trong một giao dịch: lỗi giữa chừng thì CSDL đích giữ nguyên.
Tài khoản dùng để chạy ứng dụng phải có BYPASSRLS, vì schema partner ép RLS mà không có policy.
"""
import argparse
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))


def restore(z, man, dsn):
    import psycopg
    from psycopg import sql
    I = sql.Identifier
    with psycopg.connect(dsn, prepare_threshold=None) as c, c.cursor() as cur:   # thoát khối không lỗi mới COMMIT
        cur.execute("SET search_path=''")
        for s in sorted({t["schema"] for t in man["tables"]}):
            cur.execute("SELECT count(*) FROM pg_tables WHERE schemaname=%s", (s,))
            if cur.fetchone()[0]:
                raise SystemExit(f"Dừng: schema {s} ở CSDL đích đã có bảng. Hãy dùng một CSDL trống.")
            cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(I(s)))
        for q in man["sequences"]:
            if not q["identity"]:
                cur.execute(sql.SQL("CREATE SEQUENCE {}.{}").format(I(q["schema"]), I(q["name"])))
        for t in man["tables"]:
            cols = []
            for x in t["columns"]:
                d = f'{I(x["name"]).as_string(c)} {x["type"]}'
                if x["identity"]:
                    d += " GENERATED " + ("ALWAYS" if x["identity"] == "a" else "BY DEFAULT") + " AS IDENTITY"
                elif x["generated"]:
                    d += f' GENERATED ALWAYS AS ({x["default"]}) STORED'
                elif x["default"] is not None:
                    d += f' DEFAULT {x["default"]}'
                cols.append(d + (" NOT NULL" if x["notnull"] else ""))
            name = f'{I(t["schema"]).as_string(c)}.{I(t["name"]).as_string(c)}'
            cur.execute(f"CREATE TABLE {name} ({', '.join(cols)})")
            if t["rows"] is not None:
                names = ", ".join(I(x["name"]).as_string(c) for x in t["columns"] if not x["generated"])
                with z.open(f"{t['schema']}.{t['name']}.copy") as f, cur.copy(f"COPY {name} ({names}) FROM STDIN") as cp:
                    while chunk := f.read(1 << 20):
                        cp.write(chunk)
                if cur.rowcount != t["rows"]:
                    raise SystemExit(f"Dừng: {name} có {cur.rowcount} dòng, bản sao ghi {t['rows']}")
        for kinds in ("puc", "f"):   # khoá ngoài đặt sau cùng
            for t in man["tables"]:
                for con, kind, body in t["constraints"]:
                    if kind in kinds:
                        cur.execute(f'ALTER TABLE {I(t["schema"]).as_string(c)}.{I(t["name"]).as_string(c)} ADD CONSTRAINT {I(con).as_string(c)} {body}')
        for t in man["tables"]:
            for ix in t["indexes"]:
                cur.execute(ix)
            name = f'{I(t["schema"]).as_string(c)}.{I(t["name"]).as_string(c)}'
            if t["rls"]:
                cur.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
            if t["force_rls"]:
                cur.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
        for v in man["views"]:
            opt = f' WITH ({", ".join(v["options"])})' if v["options"] else ""
            cur.execute(f'CREATE VIEW {I(v["schema"]).as_string(c)}.{I(v["name"]).as_string(c)}{opt} AS {v["body"]}')
        for q in man["sequences"]:
            if q["identity"]:
                cur.execute("SELECT pg_get_serial_sequence(%s, %s)", (q["table"], q["column"]))
                seq = cur.fetchone()[0]
            else:
                seq = f'{I(q["schema"]).as_string(c)}.{I(q["name"]).as_string(c)}'
                if q["table"]:
                    cur.execute(f'ALTER SEQUENCE {seq} OWNED BY {q["table"]}.{I(q["column"]).as_string(c)}')
            if q["last"] is not None:
                cur.execute("SELECT setval(%s::regclass, %s)", (seq, q["last"]))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("tep")
    a.add_argument("--ra", help="thư mục để giải mã ra")
    a.add_argument("--vao", help="chuỗi kết nối tới Postgres trống")
    o = a.parse_args()
    from backup import decrypt
    pw = os.environ.get("XANH24_BACKUP_KEY", "").strip()
    if not pw:
        raise SystemExit("Đặt mật khẩu vào biến XANH24_BACKUP_KEY trước.")
    with open(o.tep, "rb") as f:
        blob = f.read()
    try:
        z = zipfile.ZipFile(io.BytesIO(decrypt(blob, pw)))
    except Exception as e:
        raise SystemExit(f"Không mở được: sai mật khẩu hoặc tệp hỏng ({type(e).__name__})")
    man = json.loads(z.read("manifest.json"))
    print(f"Bản sao lúc {man['at']}: {len(man['tables'])} bảng, {sum(t['rows'] or 0 for t in man['tables'])} dòng")
    if o.ra:
        z.extractall(o.ra)
        print("Đã giải mã ra", o.ra)
    if o.vao:
        restore(z, man, o.vao)
        print("Đã khôi phục xong")
    if not o.ra and not o.vao:
        for t in man["tables"]:
            print(f"  {t['schema']}.{t['name']}: {'bỏ dữ liệu' if t['rows'] is None else t['rows']}")


if __name__ == "__main__":
    main()
