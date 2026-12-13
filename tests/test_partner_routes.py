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

# Bật đăng quảng cáo cho tài khoản USER có sẵn (không tạo tài khoản mới)
check(c.post("/api/partner/activate", json=good).status_code == 401, "bật đăng quảng cáo cần đăng nhập")
UH = {"Authorization": "Bearer " + tok}
r = c.post("/api/partner/activate", json={**good, "company_name": ""}, headers=UH)
check(r.status_code == 400 and "doanh nghiệp" in r.get_json()["error"], "bật đăng quảng cáo: thiếu tên cửa hàng bị từ chối")
r = c.post("/api/partner/activate", json={**good, "username": "khac"}, headers=UH)
check(r.status_code == 503, "bật đăng quảng cáo hợp lệ (bỏ qua username gửi lên) → chạm Postgres (503 khi hỏng)")
check(db.q("SELECT 1 FROM cms_accounts WHERE username='khac'", one=True) is None, "bật đăng quảng cáo không tạo tài khoản mới")


# API quản lý gói (Admin S0): kiểm tra đầu vào chạy trước khi chạm Postgres
al = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
check(al.status_code == 200, "đăng nhập admin S0")
H = {"Authorization": "Bearer " + al.get_json()["token"]}
good_pkg = {"code": "vip", "name": "VIP", "description": "Gói VIP", "unit": "plays_per_day", "quantity": 50, "duration_days": 7, "price_vnd": 1000, "benefits": ["A", "B"], "image_url": "https://example.com/a.jpg"}
for bad, frag in (({"code": "A B"}, "Mã gói"), ({"name": ""}, "Tên gói"), ({"unit": "xyz"}, "Đơn vị"), ({"quantity": 0}, "Số lượng"),
                  ({"duration_days": "abc"}, "Thời hạn"), ({"price_vnd": -5}, "Giá"), ({"image_url": "javascript:alert(1)"}, "Ảnh"),
                  ({"image_url": "http://example.com/a.jpg"}, "Ảnh"), ({"benefits": ["x"] * 13}, "Quyền lợi")):
    r = c.post("/api/modules/partner/admin/packages", json={**good_pkg, **bad}, headers=H)
    check(r.status_code == 400 and frag in r.get_json()["error"], f"tạo gói: từ chối {list(bad)[0]} sai")
r = c.post("/api/modules/partner/admin/packages", json=good_pkg, headers=H)
check(r.status_code == 503, "tạo gói hợp lệ nhưng Postgres hỏng → 503 (đã qua kiểm tra đầu vào)")
r = c.put("/api/modules/partner/admin/packages/vip", json={"price_vnd": "abc"}, headers=H)
check(r.status_code == 400, "sửa gói: giá sai bị từ chối")
r = c.put("/api/modules/partner/admin/packages/vip", json={}, headers=H)
check(r.status_code == 400, "sửa gói: không có gì để cập nhật")
r = c.put("/api/modules/partner/admin/packages/vip", json={"benefits": "dòng 1\ndòng 2"}, headers=H)
check(r.status_code == 503, "quyền lợi dạng chuỗi nhiều dòng được chấp nhận")
check(c.delete("/api/modules/partner/admin/packages/vip").status_code == 401, "xoá gói cần đăng nhập")

# Vai trò khác USER không vào cổng đối tác
a = c.post("/api/cms/login", json={"username": "admin", "password": "Admin@2026x", "section": "admin"})
if a.status_code == 200:
    r = c.get("/api/partner/orders", headers={"Authorization": "Bearer " + a.get_json()["token"]})
    check(r.status_code in (401, 403), "tài khoản quản trị không dùng được API đối tác")
r = c.get("/partner/")
check(r.status_code == 200 and "Cổng đối tác" in r.get_data(as_text=True), "trang /partner/ được phục vụ")
check(r.headers.get("X-Robots-Tag") == "noindex", "trang đối tác không cho công cụ tìm kiếm lập chỉ mục")

# Thanh toán tự động
for method, path in (("get", "/api/partner/payment-methods"), ("post", "/api/partner/orders/x/pay")):
    check(getattr(c, method)(path).status_code in (401, 403), f"{path} cần đăng nhập đối tác")
r = c.get("/api/public/partner/pay/vnpay/ipn?vnp_TxnRef=X&vnp_SecureHash=bad")
check(r.get_json() == {"RspCode": "97", "Message": "Invalid signature"}, "IPN VNPay sai chữ ký → RspCode 97")
check(c.post("/api/public/partner/pay/momo/ipn", json={"orderId": "x", "signature": "bad"}).status_code == 400, "IPN MoMo sai chữ ký → 400")
check(c.post("/api/public/partner/webhook/bank", json={"content": "X24ABC234", "transferAmount": 1}).status_code == 401, "webhook ngân hàng không khoá → 401")
check(c.get("/api/public/partner/pay/vnpay/return?vnp_TxnRef=X24ABC234ZZ").headers["Location"].startswith("/partner/?pay=unverified"), "return không chữ ký → unverified")
html = c.get("/partner/").get_data(as_text=True)
check("payment-methods" in html and "/pay" in html, "trang đối tác có nút chọn cổng thanh toán")
print("OK")
