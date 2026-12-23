"""Khách đăng ký trên xanh24.com: S1 chỉ xem (không sửa, không tải), S0 toàn quyền, CW không vào được."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x"})
os.environ.pop("DATABASE_URL_PARTNER", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db
import site_users as SU
from app import create_app
from auth import hash_password

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

URL = "/api/admin/site-users"
def login(u, p):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": p}).json["token"]}
H = login("admin", "Admin@2026x")
base = c.get(URL, headers=H).json["stats"]["all"]

r = c.post("/api/cms/register", json={"username": "lan_01", "password": "Khach@2026x", "email": "lan@example.com", "phone": "+84 987 654 321"})
check(r.status_code == 201, "khách tự đăng ký")
UH = {"Authorization": "Bearer " + r.json["token"]}
lan = r.json["user"]["id"]
pw = hash_password("Khach@2026x")
def add(name, role="USER", at=None, full=""):
    return db.ex("INSERT INTO cms_accounts(username,password_hash,full_name,email,phone,role,wards,active,read_only,created_at) VALUES(?,?,?,?,?,?,'[]',1,0,?)",
                 (name, pw, full, name + "@x.vn", "0900000000", role, at or db.now()))
add("nhanvien", "AREA")
for i in range(60):
    add(f"cu{i:02d}", at=1000 + i)

d = c.get(URL, headers=H).json
check(d["items"][0]["username"] == "lan_01" and d["stats"]["all"] == base + 61, "S0 thấy người mới đăng ký ở đầu, đúng tổng số")
check(d["stats"]["today"] >= 1 and d["stats"]["week"] >= 1 and d["stats"]["today"] < d["stats"]["all"], "đếm hôm nay / 7 ngày")
check(set(d["items"][0]) == {"id", "username", "full_name", "email", "phone", "active", "created_at", "last_login", "partner", "company"},
      "không trả mật khẩu, ngày sinh, giới tính")
check(len(d["items"]) == 50 and d["pages"] >= 2, "chia trang 50 dòng")
check(len(c.get(URL + "?page_size=9999&limit=9999", headers=H).json["items"]) == 50, "không lấy được cả danh sách một lần")
p2 = c.get(URL + "?page=2", headers=H).json
check(p2["page"] == 2 and not {x["id"] for x in p2["items"]} & {x["id"] for x in d["items"]}, "trang 2 không trùng trang 1")
check(c.get(URL + "?page=999", headers=H).json["page"] == d["pages"] and c.get(URL + "?page=-3", headers=H).json["page"] == 1, "số trang ngoài khoảng được kéo về")

def names(qs):
    return [x["username"] for x in c.get(URL + "?" + qs, headers=H).json["items"]]
check(names("q=nhanvien") == [], "tài khoản vai trò khác không lẫn vào")
check(names("q=0987654321") == ["lan_01"] and names("q=LAN@example") == ["lan_01"], "tìm theo số điện thoại (0… = +84…) và email")
check(names("q=n_0") == ["lan_01"] and names("q=%25") == [], "ký tự _ và % được tìm đúng nghĩa đen")

check(c.get(URL, headers=H).headers["Cache-Control"] == "no-store", "không lưu đệm dữ liệu cá nhân")

# phân quyền
CSV = URL + "/export.csv"
check(c.get(URL).status_code == 401 and c.get(URL, headers=UH).status_code == 401, "chưa đăng nhập hoặc tài khoản khách → 401")
S = {}
for role in ("S1", "CW"):
    db.ex("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)", ("nv" + role.lower(), hash_password("Nhanvien@2026"), role, db.now()))
    S[role] = login("nv" + role.lower(), "Nhanvien@2026")
check(c.get(URL, headers=S["S1"]).json["total"] == d["total"], "S1 xem được danh sách")
for role in ("S1", "CW"):
    check(c.get(CSV, headers=S[role]).status_code == 403 and c.put(f"{URL}/{lan}", headers=S[role], json={"active": False}).status_code == 403, f"{role} không tải, không sửa được")
check(c.get(URL, headers=S["CW"]).status_code == 403, "CW không xem được")

# S0 toàn quyền
def put(uid, **kw):
    return c.put(f"{URL}/{uid}", headers=H, json=kw)
def signin(pw_):
    return c.post("/api/cms/login", json={"username": "lan_01", "password": pw_, "section": "user"}).status_code
check(put(lan, full_name="=Lan", phone="0987654322").status_code == 200 and names("q=0987654322") == ["lan_01"], "S0 sửa họ tên, số điện thoại")
check(put(lan, email="sai").status_code == 400 and put(lan, phone="12").status_code == 400 and put(lan, password="yeu").status_code == 400, "dữ liệu sai bị từ chối")
check(put(lan, email="CU01@x.vn").status_code == 409, "email của người khác bị từ chối")
check(put(lan, active=False).status_code == 200 and signin("Khach@2026x") == 401 and c.get("/api/cms/me", headers=UH).status_code == 401, "khoá → mất phiên, không đăng nhập được")
check(put(lan, active=True, password="Moi@2026xx").status_code == 200 and signin("Moi@2026xx") == 200, "mở khoá + đặt lại mật khẩu")
staff = db.q("SELECT id FROM cms_accounts WHERE username='nhanvien'", one=True)["id"]
check(put(staff, active=False).status_code == 404, "không sửa được tài khoản vai trò khác qua đường này")
log = str([dict(r) for r in db.q("SELECT action,detail FROM audit WHERE action='site_user.update'")])
check("password" in log and "0987654322" not in log and "Moi@2026xx" not in log, "có nhật ký, không chép thông tin cá nhân")
r = c.get(CSV, headers=H); body = r.get_data(as_text=True)
check(r.status_code == 200 and body.startswith("\ufeffHọ tên") and len(body.strip().splitlines()) == d["total"] + 1, "S0 tải đủ danh sách")
check("'=Lan" in body and "nhanvien" not in body, "ô bắt đầu bằng = không thành công thức Excel")
check(len(c.get(CSV + "?q=lan_01", headers=H).get_data(as_text=True).strip().splitlines()) == 2, "tệp tải theo đúng bộ lọc")

# đối tác
check(d["partner_ok"] is False and d["stats"]["partners"] is None, "chưa nối cổng đối tác → báo không phân biệt được")
SU.partner_companies = lambda: {lan: "Công ty Hoa Lan", 999999: "Đã xoá"}
d = c.get(URL + "?kind=partner", headers=H).json
check([x["company"] for x in d["items"]] == ["Công ty Hoa Lan"] and d["stats"]["partners"] == 1, "lọc đối tác, kèm tên công ty")
check("lan_01" not in names("kind=user") and names("q=HOA LAN") == ["lan_01"], "lọc người dùng thường; tìm theo tên công ty")
SU.partner_companies = lambda: {}
check(names("kind=partner") == [], "chưa có đối tác nào → danh sách trống")
print(f"OK {ok} kiểm tra")
