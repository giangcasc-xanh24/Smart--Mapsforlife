"""Đăng ký tài khoản Xanh24: mỗi email / SĐT chỉ một tài khoản; thư xác nhận mở tài khoản gửi tới email đăng ký."""
import glob, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "GO_MAIL_MODE": "outbox", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
from app import create_app
import cms
app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

check(cms.phone_key("+84 912-345-678") == cms.phone_key("0912345678") == "0912345678", "chuẩn hoá SĐT: +84 / dấu cách / gạch")
r = c.post("/api/cms/register", json={"username": "lan01", "password": "Khach@2026x", "email": "Lan@Example.com", "phone": "0912345678"})
check(r.status_code == 201 and r.json["mailed"], "đăng ký thành công + gửi thư xác nhận")
mails = glob.glob(os.path.join(tmp, "go-mail-outbox", "*.eml"))
import email
from email import policy
m = email.message_from_string(open(mails[0], encoding="utf-8").read(), policy=policy.default)
body = m.get_body(preferencelist=("plain",)).get_content()
check(len(mails) == 1 and m["To"] == "lan@example.com" and "Xác nhận mở tài khoản" in m["Subject"] and "lan01" in body
      and "091****678" in body and "1.000 Xu tặng" in body and "0912345678" not in body, "thư: đúng người nhận, tên đăng nhập, SĐT che bớt, quà chào mừng")
for d, why in (({"username": "lan02", "email": "lan@example.com", "phone": "0987000001"}, "Email"),
               ({"username": "lan03", "email": "lan3@example.com", "phone": "+84912345678"}, "điện thoại"),
               ({"username": "lan04", "email": "lan4@example.com", "phone": "84 912 345 678"}, "điện thoại")):
    r = c.post("/api/cms/register", json=dict(d, password="Khach@2026x"))
    check(r.status_code == 409 and why in r.json["error"], f"chặn trùng: {d['email']} / {d['phone']}")
check(len(glob.glob(os.path.join(tmp, "go-mail-outbox", "*.eml"))) == 1, "đăng ký bị chặn thì không gửi thư")
r = c.post("/api/cms/register", json={"username": "hoa01", "password": "Khach@2026x", "email": "hoa@example.com", "phone": "0987000002"})
H = {"Authorization": "Bearer " + r.json["token"]}
check(c.put("/api/cms/profile", headers=H, json={"email": "LAN@example.com", "phone": "0987000002"}).status_code == 409, "sửa hồ sơ sang email người khác → chặn")
check(c.put("/api/cms/profile", headers=H, json={"email": "hoa@example.com", "phone": "0987000002", "full_name": "Hoa"}).status_code == 200,
      "sửa hồ sơ giữ email / SĐT của chính mình → được")
print(f"OK {ok} kiểm tra")
