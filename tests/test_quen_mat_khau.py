"""Quên mật khẩu (tài khoản người dùng xanh24.com): thư gồm link + mã 6 số, email gắn nhiều tài khoản, dùng một lần, chống dò mã."""
import glob, os, re, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "GO_MAIL_MODE": "outbox", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_PARTNER"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import email
from email import policy
from app import create_app
from auth import hash_password
from db import ex, now, q
import cms_password
app = create_app(); c = app.test_client()
ok = 0
OUT = os.path.join(tmp, "go-mail-outbox")


def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)


def mails():
    out = []
    for f in sorted(glob.glob(os.path.join(OUT, "*.eml"))):
        m = email.message_from_string(open(f, encoding="utf-8").read(), policy=policy.default)
        out.append((m["To"], m["Subject"], m.get_body(preferencelist=("plain",)).get_content(), m.get_body(preferencelist=("html",)).get_content()))
        os.remove(f)
    return out


def account(username, mail, phone, role="USER"):
    ex("INSERT INTO cms_accounts(username,password_hash,full_name,email,phone,role,wards,active,read_only,created_at) VALUES(?,?,?,?,?,?,'[]',1,0,?)",
       (username, hash_password("Cu@2026xx"), "", mail, phone, role, now()))


def login(u, pw):
    return c.post("/api/cms/login", json={"section": "user", "username": u, "password": pw})


account("lan01", "lan@example.com", "0912345678")
account("lan_cu", "Lan@Example.com", "0912000111")       # tài khoản cũ cùng email (trước khi chặn trùng)
account("minh01", "minh@example.com", "+84 987 654 321")
account("nhanvien", "nv@example.com", "0900000001", role="AREA")

check(c.get("/quen-mat-khau").status_code == 200 and b"Qu\xc3\xaan m\xe1\xba\xadt kh\xe1\xba\xa9u" in c.get("/quen-mat-khau").data, "trang /quen-mat-khau mở được")

# 1) email gắn 2 tài khoản → MỘT thư liệt kê cả hai, mỗi tài khoản một mã + một nút
r = c.post("/api/cms/password/forgot", json={"identifier": "LAN@example.com"})
check(r.status_code == 200 and "kiểm tra" in r.json["message"].lower(), "yêu cầu bằng email → câu trả lời chung")
ms = mails()
check(len(ms) == 1 and ms[0][0] == "lan@example.com" and "lan01" in ms[0][2] and "lan_cu" in ms[0][2] and "2 tài khoản" in ms[0][2],
      "email gắn 2 tài khoản: một thư, nêu đủ cả hai tên đăng nhập")
codes = dict(re.findall(r"“([^”]+)”: mã xác nhận (\d{6})", ms[0][2]))
links = re.findall(r"https://www\.xanh24\.com/quen-mat-khau\?token=([\w.-]+)", ms[0][2])
check(set(codes) == {"lan01", "lan_cu"} and codes["lan01"] != codes["lan_cu"] and len(links) == 2, "mỗi tài khoản một mã 6 số và một link riêng")
check(ms[0][3].count("quen-mat-khau?token=") == 2, "thư HTML có 2 nút")

# 2) đặt lại bằng mã: đúng tài khoản của mã đó
r = c.post("/api/cms/password/reset", json={"identifier": "lan@example.com", "code": codes["lan_cu"], "password": "Moi@2026xx"})
check(r.status_code == 200 and r.json["user"]["username"] == "lan_cu" and r.json["token"], "mã của lan_cu → đổi đúng lan_cu, đăng nhập luôn")
check(c.get("/api/cms/me", headers={"Authorization": "Bearer " + r.json["token"]}).json["user"]["username"] == "lan_cu", "token trả về dùng được")
check(login("lan_cu", "Moi@2026xx").status_code == 200 and login("lan01", "Cu@2026xx").status_code == 200, "lan_cu có mật khẩu mới, lan01 giữ nguyên")
ms = mails()
check(len(ms) == 1 and "đã được đổi" in ms[0][1].lower(), "gửi thư báo mật khẩu đã đổi")
r = c.post("/api/cms/password/reset", json={"identifier": "lan@example.com", "code": codes["lan_cu"], "password": "Lai@2026xxx"})
check(r.status_code == 400, "mã đã dùng thì hết hiệu lực")

# 3) đặt lại bằng link (lan01)
tok = next(t for t in links if c.get("/api/cms/password/link?token=" + t).json.get("username") == "lan01")
check(c.get("/api/cms/password/link?token=" + tok).status_code == 200, "link hợp lệ → biết tên tài khoản")
check(c.post("/api/cms/password/reset", json={"token": tok, "password": "yeu"}).status_code == 400, "mật khẩu yếu bị từ chối")
r = c.post("/api/cms/password/reset", json={"token": tok, "password": "Link@2026xx"})
check(r.status_code == 200 and r.json["user"]["username"] == "lan01", "link → đổi mật khẩu lan01")
check(c.post("/api/cms/password/reset", json={"token": tok, "password": "Lai@2026xxx"}).status_code == 400, "link chỉ dùng một lần")
check(c.get("/api/me", headers={"Authorization": "Bearer " + tok}).status_code in (401, 404) and
      c.get("/api/cms/me", headers={"Authorization": "Bearer " + tok}).status_code == 401, "link KHÔNG dùng làm phiên đăng nhập (kể cả quản trị)")
mails()

# 4) theo SĐT (định dạng khác) và theo tên đăng nhập
check(c.post("/api/cms/password/forgot", json={"identifier": "0987654321"}).status_code == 200, "yêu cầu bằng SĐT")
ms = mails()
check(len(ms) == 1 and ms[0][0] == "minh@example.com" and "Chào minh01" in ms[0][2], "SĐT +84 khớp 0987… → thư tới email tài khoản")
code = re.search(r"mã xác nhận (\d{6})", ms[0][2]).group(1)
check(c.post("/api/cms/password/reset", json={"identifier": "minh01", "code": code, "password": "Minh@2026x"}).status_code == 200,
      "nhập mã kèm tên đăng nhập cũng được")
mails()

# 5) không lộ tài khoản; nhân sự không dùng được
r = c.post("/api/cms/password/forgot", json={"identifier": "khongco@example.com"})
check(r.status_code == 200 and r.json["message"] == cms_password.GENERIC and not mails(), "email không tồn tại: câu trả lời như nhau, không gửi thư")
c.post("/api/cms/password/forgot", json={"identifier": "nhanvien"})
check(not mails(), "tài khoản nhân sự (AREA) không đặt lại qua email")

# 6) giới hạn: 3 thư/giờ/tài khoản; 5 lần sai mã thì khoá
for _ in range(4):
    c.post("/api/cms/password/forgot", json={"identifier": "minh01"}, environ_base={"REMOTE_ADDR": "10.0.0.9"})
check(len(mails()) == 2, "tối đa 3 thư / giờ / tài khoản (1 trước đó + 2)")
row = q("SELECT * FROM cms_accounts WHERE username='minh01'", one=True)
good = cms_password.make_code(row)
for i in range(5):
    c.post("/api/cms/password/reset", json={"identifier": "minh01", "code": "000000" if good != "000000" else "111111", "password": "Minh@2026y"},
           environ_base={"REMOTE_ADDR": f"10.1.0.{i}"})
r = c.post("/api/cms/password/reset", json={"identifier": "minh01", "code": good, "password": "Minh@2026y"}, environ_base={"REMOTE_ADDR": "10.2.0.1"})
check(r.status_code == 400, "sai mã 5 lần → mã đúng cũng bị khoá (đếm chung mọi máy chủ)")
print(f"OK {ok} kiểm tra")
