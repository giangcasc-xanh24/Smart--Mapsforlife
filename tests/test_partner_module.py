"""Module partner: không có DATABASE_URL_PARTNER thì không đăng ký route, ứng dụng chạy bình thường."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ.pop("DATABASE_URL_PARTNER", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
from app import create_app
import re

def check(cond, msg):
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    print("  ✓", msg)

app = create_app(); c = app.test_client()
check(c.get("/api/public/partner/packages").status_code == 404, "không có biến môi trường → không có route gói")
check(c.get("/api/modules/partner/health").status_code in (401, 404), "không có biến môi trường → không có health")

# Lược đồ SQL: mọi bảng trong schema partner đều được bật + ép RLS và không nằm ở public
sql = open(os.path.join(ROOT, "server", "migrations_partner", "0001_partner_schema.sql"), encoding="utf-8").read()
tables = re.findall(r"CREATE TABLE IF NOT EXISTS partner\.(\w+)", sql)
check(len(tables) >= 8, f"có {len(tables)} bảng trong schema partner")
arr = re.search(r"ARRAY\[(.*?)\]\)", sql, re.S).group(1)
rls = re.findall(r"'(\w+)'", arr)
check(set(tables) == set(rls), "danh sách bảng bật RLS khớp với danh sách bảng được tạo")
check("FORCE ROW LEVEL SECURITY" in sql and "CREATE POLICY" not in sql, "ép RLS và không tạo policy mở")
check(not re.search(r"CREATE TABLE IF NOT EXISTS public\.", sql), "không tạo bảng trong schema public")

# Biến môi trường không bị db.py nhặt nhầm thành CSDL chính
os.environ["DATABASE_URL_PARTNER"] = "postgresql://u:p@h/db"
import importlib, db
importlib.reload(db)
check(db.DATABASE_URL == "", "DATABASE_URL_PARTNER không bị nhận làm CSDL chính")
print("OK")
