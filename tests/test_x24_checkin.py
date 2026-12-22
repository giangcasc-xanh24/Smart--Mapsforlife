"""Quét QR hai chiều với Mai: khách có tài khoản Xanh24 quét QR trên kiosk → Mai chào tên, check-in toà nhà (bật/tắt theo toà)."""
import os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_SB": "1", "XANH24_MAI": "1", "XANH24_GUEST": "1", "XANH24_CHECKIN": "1",
                   "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import x24_checkin as XC

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def user(name, full, gender, phone):
    r = c.post("/api/cms/register", json={"username": name, "password": "Khach@2026x", "email": f"{name}@example.com", "phone": phone}).json
    H = {"Authorization": "Bearer " + r["token"]}
    c.put("/api/cms/profile", headers=H, json={"full_name": full, "gender": gender, "email": f"{name}@example.com", "phone": phone})
    return H

UG = user("giang01", "Nguyễn Văn Giang", "male", "0912345678")
UL = user("lan01", "Trần Thị Lan", "female", "0987654321")

# Ocean Park đã bật check-in trong hồ sơ (Giang 16/12/2026); toà nhà mặc định (chưa bật) thì check-in tắt
H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
import sb as SB
check(SB.feature_state({})["account_checkin"]["on"] is False and SB.feature_state({})["mai_identify"]["on"] is True,
      "toà nhà mới: nhận diện bật, check-in mặc định tắt")
check(c.get("/api/admin/sb/ocean-park", headers=H).json["features"]["account_checkin"]["on"], "Ocean Park: check-in đã bật sẵn trong hồ sơ")
c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"account_checkin": {"entitled": False}}})

# --- kiosk mở Lễ tân ảo: QR như cũ + khoá kiosk; toà nhà bật nhận diện mặc định, check-in mặc định tắt
r = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01", "lang": "vi"}).json
tok, kk = r["token"], r.get("kkey")
check(r["ok"] and r["url"].endswith("/guest/" + tok) and r["identify"] is True and r["checkin"] is False and kk,
      "QR cạnh Mai vẫn là link trò chuyện tiếp; kèm khoá kiosk, nhận diện bật, check-in tắt khi S0 chưa cấp")
check(c.get(f"/api/public/guest/{tok}/kiosk?k=sai").status_code == 403, "không có khoá kiosk thì không đọc được trạng thái phiên")
check(c.get(f"/api/public/guest/{tok}/kiosk?k={kk}").json["who"] is None, "chưa có ai quét")

# --- điện thoại chưa đăng nhập mở QR: thấy lời mời đăng nhập
d = c.get(f"/api/public/guest/{tok}").json
check(d["kiosk"]["identify"] and d["kiosk"]["live"] and d["kiosk"]["hello"] is None and not d["kiosk"]["checkin"], "khách chưa đăng nhập: trang biết đây là màn hình đang mở")
check(c.post(f"/api/public/guest/{tok}/hello").status_code == 401, "chưa đăng nhập thì không chào được")

# --- khách đăng nhập bấm "Chào Mai" → kiosk chào tên
r = c.post(f"/api/public/guest/{tok}/hello", headers=UG).json
check(r["ok"] and r["greet"] == "anh Giang", "đăng nhập + đồng ý → Mai gọi \"anh Giang\" (theo giới tính, tên cuối)")
w = c.get(f"/api/public/guest/{tok}/kiosk?k={kk}").json["who"]
check(w == {"greet": "anh Giang", "status": "hello"}, "kiosk nhận được tên gọi ngắn, không có số điện thoại")
check(c.get(f"/api/public/guest/{tok}", headers=UG).json["claimed"], "phiên trò chuyện cũng được gắn vào tài khoản")
check(c.post(f"/api/public/guest/{tok}/hello", headers=UL).status_code in (403, 409), "người thứ hai không chiếm được màn hình đang chào người khác")
check(c.post(f"/api/public/guest/{tok}/checkin", headers=UG, json={}).status_code == 403, "toà nhà chưa bật check-in → từ chối")

# --- S0 cấp + BQL bật check-in trong /sb/admin
fs = c.get("/api/admin/sb/ocean-park", headers=H).json["features"]
check(fs["mai_identify"]["on"] and not fs["account_checkin"]["on"] and fs["account_checkin"]["group"] == "Go Nâng cao", "admin thấy 2 dòng tính năng mới")
r = c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"account_checkin": {"entitled": True, "s1_enabled": True}}}).json
check(r["features"]["account_checkin"]["on"], "S0 cấp + BQL bật → check-in hiệu lực")

d = c.get(f"/api/public/guest/{tok}", headers=UG).json["kiosk"]
check(d["checkin"] and d["hello"]["status"] == "hello" and d["me"]["phone"] == "0912345678" and any(u["name"] == "Tổng công ty Hàng hải Việt Nam (VIMC)" and "," in u["floor"] for u in d["units"]),
      "điện thoại hiện form check-in, điền sẵn điện thoại, danh sách đơn vị của toà")
check(c.get(f"/api/public/guest/{tok}", headers=UL).json.get("code") == "busy", "tài khoản khác mở cùng QR thấy màn hình đang bận")

bad = c.post(f"/api/public/guest/{tok}/checkin", headers=UG, json={"name": "Giang", "phone": "0912345678", "unit": "Không có"})
check(bad.status_code == 400, "đơn vị phải có trong danh bạ toà nhà")
r = c.post(f"/api/public/guest/{tok}/checkin", headers=UG, json={"name": "Nguyễn Văn Giang", "phone": "0912 345 678", "unit": "VIMC Lines", "purpose": "meeting", "people": 2}).json
check(r["ok"] and r["code"].startswith("CI-") and r["unit"] == "VIMC Lines" and r["floor"], "check-in xong: mã CI-XXXX + tầng")
w = c.get(f"/api/public/guest/{tok}/kiosk?k={kk}").json["who"]
check(w["status"] == "checked_in" and w["code"] == r["code"] and w["unit"] == "VIMC Lines" and w["people"] == 2 and "phone" not in w,
      "kiosk nhận check-in để Mai xác nhận + chỉ đường")
items = c.get("/api/admin/sb/ocean-park/checkins", headers=H).json["items"]
check(len(items) == 1 and items[0]["phone"] == "0912345678" and items[0]["purpose"] == "Họp / làm việc", "BQL / lễ tân xem danh sách check-in (có số điện thoại)")
check(c.post(f"/api/public/guest/{tok}/checkin", headers=UG, json={}).json.get("again"), "gửi lại không tạo bản ghi trùng")

# --- kiosk hết phiên: QR cũ không còn nhận diện
t2 = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01"}).json["token"]
c.post(f"/api/public/guest/{t2}/sync", json={"msgs": [], "end": True})
check(c.post(f"/api/public/guest/{t2}/hello", headers=UL).status_code == 410, "khách rời kiosk → mã QR cũ hết hiệu lực nhận diện")
t3 = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01"}).json["token"]
db.ex("UPDATE x24_guest_chats SET updated_at=? WHERE token=?", (int(time.time()) - XC.LIVE_SEC - 5, t3))
check(c.post(f"/api/public/guest/{t3}/hello", headers=UL).status_code == 410, "QR quá 20 phút không dùng → hết hiệu lực")

# --- máy quét QR cắm vào kiosk: khách đưa "Mã của tôi" trên điện thoại vào máy quét
check(c.get("/api/public/me/qr").status_code == 401, "chưa đăng nhập thì không có mã cá nhân")
r = c.get("/api/public/me/qr", headers=UL).json
check(r["ok"] and len(r["qr"]) >= 21 and r["ttl"] == XC.ME_TTL, "đăng nhập → có mã QR cá nhân, sống 2 phút")
uid = db.q("SELECT id FROM cms_accounts WHERE username='lan01'", one=True)["id"]
mine = "https://www.xanh24.com/me/" + XC.me_code(uid)[0]
h4 = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01"}).json
scan = lambda code, k=h4["kkey"], t=h4["token"]: c.post(f"/api/public/guest/{t}/scan", json={"k": k, "code": code})
check(scan(mine, "sai").status_code == 403, "không có khoá kiosk thì không gửi được mã quét")
check(scan(mine[:-1] + ("0" if mine[-1] != "0" else "1")).json["code"] == "invalid", "mã bị sửa → từ chối")
exp = int(time.time()) - 5
check(scan(f"https://www.xanh24.com/me/{uid}.{exp}.{XC._me_sig(uid, exp)}").json["code"] == "code_expired", "mã quá 2 phút → báo hết hạn")
r = scan(mine.upper()).json
check(r["ok"] and r["greet"] == "chị Lan", "máy quét đọc mã (kể cả đang bật Caps Lock) → kiosk biết \"chị Lan\"")
check(c.get(f"/api/public/guest/{h4['token']}/kiosk?k={h4['kkey']}").json["who"]["greet"] == "chị Lan", "Mai chào tên theo đúng luồng cũ")
gid = db.q("SELECT id FROM cms_accounts WHERE username='giang01'", one=True)["id"]
check(scan(XC.me_code(gid)[0]).json["code"] == "busy", "người thứ hai quét khi phiên còn mở → kiosk được báo để mở phiên mới")
code = items[0]["code"]
r = scan(code.lower()).json
check(r["visit"]["unit"] == "VIMC Lines" and r["visit"]["floor"] and set(r["visit"]) == {"code", "unit", "floor"}, "quét mã CI-XXXX → đơn vị + tầng, không lộ tên hay số điện thoại")
check(scan("CI-0000").status_code == 404, "mã CI không có → báo không thấy")
check(c.get("/me/1.2.3").status_code == 302 and c.get("/sb/quet-thu").status_code == 200, "link mã cá nhân mở trang Quét QR; có trang mã mẫu")
check(any(scan("CI-0001").status_code == 429 for _ in range(15)), "dò mã CI liên tục → bị chặn")

# --- phiên web (không qua kiosk): không có thẻ màn hình
s = c.post("/api/public/guest/start", json={}, headers=UL).json
check(not c.get(f"/api/public/guest/{s['token']}", headers=UL).json.get("kiosk"), "trò chuyện trên web không có thẻ chào màn hình")
check(c.post(f"/api/public/guest/{s['token']}/hello", headers=UL).status_code == 404, "không chào được bằng mã không phải của màn hình")

# --- BQL tắt nhận diện → kiosk không hiện dòng "Quét để Mai chào bạn"
c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"mai_identify": {"s1_enabled": False}}})
r = c.post("/api/public/guest/handoff", json={"b": "ocean-park"}).json
check(r["identify"] is False and "kkey" not in r, "BQL tắt nhận diện → QR chỉ còn chiều tiếp tục trên điện thoại")

# --- trang
check(c.get("/scan/").status_code == 200 and b"jsqr.min.js" in c.get("/scan/").data and b"?hi=1" in c.get("/scan/").data, "trang /scan: camera + jsQR, mã màn hình mở /guest/<mã>?hi=1")
k = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
check("whoPoll" in k and "/kiosk?k=" in k and "scanIdC" in k, "kiosk: hỏi trạng thái bằng khoá, Mai chào tên, dòng mời quét có tài khoản")
g = open(os.path.join(ROOT, "web", "guest", "index.html"), encoding="utf-8").read()
check("kioHello" in g and "/checkin" in g and 'href="/scan/"' in g, "trang Khách: thẻ Chào Mai + form check-in + nút Quét QR")
print(f"OK {ok} kiểm tra")
