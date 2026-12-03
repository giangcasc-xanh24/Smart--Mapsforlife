"""Route cổng đối tác khi có DATABASE_URL_PARTNER nhưng Postgres không với tới được:
kiểm tra xác thực, kiểm tra đầu vào và việc hoàn tác tài khoản mồ côi — không cần Postgres thật."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["DATABASE_URL_PARTNER"] = "postgresql://u:p@127.0.0.1:1/db"   # cổng 1: từ chối kết nối ngay
sys.path.insert(0, os.path.join(ROOT, "server"))
from app import create_app
import db


def check(cond, msg):
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    print("  ✓", msg)

app = create_app(); c = app.test_client()
good = {"username": "congty-a", "password": "Matkhau@2026ok", "company_name": "Công ty A", "tax_id": "0123456789",
        "contact_name": "Nguyễn Văn A", "phone": "0912345678", "email": "a@example.com", "source": "HK-01"}

# Cần đăng nhập
for method, path in (("get", "/api/partner/me"), ("get", "/api/partner/orders"), ("post", "/api/partner/orders"),
                     ("post", "/api/partner/orders/x/submit")):
    check(getattr(c, method)(path).status_code == 401, f"{method.upper()} {path} cần đăng nhập")
for path in ("/api/modules/partner/admin/orders", "/api/modules/partner/admin/packages", "/api/modules/partner/admin/settings"):
    check(c.get(path).status_code == 401, f"{path} chỉ dành cho quản trị")

# Đăng ký: đầu vào sai bị chặn trước khi chạm CSDL
r = c.post("/api/public/partner/register", json={**good, "password": "123"})
check(r.status_code == 400, "mật khẩu yếu bị từ chối")
r = c.post("/api/public/partner/register", json={**good, "tax_id": "12"})
check(r.status_code == 400 and "Mã số thuế" in r.get_json()["error"], "mã số thuế sai bị từ chối")
check(db.q("SELECT 1 FROM cms_accounts WHERE username='congty-a'", one=True) is None, "đầu vào sai không tạo tài khoản")

# Đăng ký hợp lệ nhưng Postgres hỏng: trả 503 và KHÔNG để lại tài khoản mồ côi
r = c.post("/api/public/partner/register", json=good)
check(r.status_code == 503, "Postgres không với tới → 503")
check(db.q("SELECT 1 FROM cms_accounts WHERE username='congty-a'", one=True) is None, "tài khoản được hoàn tác khi ghi hồ sơ lỗi")

# Tài khoản USER có sẵn nhưng chưa có hồ sơ/ Postgres hỏng không vào được cổng
from auth import hash_password
uid = db.ex("INSERT INTO cms_accounts(username,password_hash,full_name,email,phone,role,wards,active,read_only,created_at) "
            "VALUES('u1',?,'U','u@e.com','0912345678','USER','[]',1,0,?)", (hash_password("Matkhau@2026ok"), db.now()))
tok = c.post("/api/cms/login", json={"username": "u1", "password": "Matkhau@2026ok", "section": "user"}).get_json()["token"]
r = c.get("/api/partner/me", headers={"Authorization": "Bearer " + tok})
check(r.status_code == 503, "có đăng nhập nhưng Postgres hỏng → 503, không lộ chi tiết")
check("127.0.0.1" not in r.get_data(as_text=True), "phản hồi không lộ thông tin kết nối")

# Vai trò khác USER không vào cổng đối tác
a = c.post("/api/cms/login", json={"username": "admin", "password": "Admin@2026x", "section": "admin"})
if a.status_code == 200:
    r = c.get("/api/partner/orders", headers={"Authorization": "Bearer " + a.get_json()["token"]})
    check(r.status_code in (401, 403), "tài khoản quản trị không dùng được API đối tác")
r = c.get("/partner/")
check(r.status_code == 200 and "Cổng đối tác" in r.get_data(as_text=True), "trang /partner/ được phục vụ")
check(r.headers.get("X-Robots-Tag") == "noindex", "trang đối tác không cho công cụ tìm kiếm lập chỉ mục")
print("OK")
