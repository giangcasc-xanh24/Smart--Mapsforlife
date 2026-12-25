"""App "Xanh24 Go! Cho ông bà" (server/mai_app.py): gắn máy bằng QR / 6 số, đồng ý trên máy, gỡ máy là mã hết tác dụng, nút báo khẩn, bản cập nhật."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "XANH24_CARE": "1", "XANH24_MAI_APP": "1", "XANH24_DEVICE_V1": "1", "GO_MAIL_MODE": "outbox", "MAI_TONE": "0",
                   "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_app as A
import x24_guest as G

app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def reg(name, phone, full):
    j = c.post("/api/cms/register", json={"username": name, "phone": phone, "email": name + "@example.com", "password": "Matkhau2026"}).get_json()
    db.ex("UPDATE cms_accounts SET full_name=? WHERE username=?", (full, name))
    return j["token"], db.q("SELECT id FROM cms_accounts WHERE username=?", (name,), one=True)["id"]
def call(path, body=None, tok=None, m=None, base="/api/public/mai-app"):
    r = c.open(base + path, method=m or ("GET" if body is None else "POST"), json=body, headers={"Authorization": "Bearer " + tok} if tok else {})
    return r.status_code, r.get_json()
care = lambda path, body=None, tok=None, m=None: call(path, body, tok, m, "/api/public/care")

lan, lan_id = reg("lan", "0912000001", "Nguyễn Lan")
la, la_id = reg("nguoila", "0912000003", "Người Lạ")
cid = care("", {"name": "Phạm Thị Hoa", "year": "1948", "gender": "female", "rel": "mẹ", "pron": "bà", "contacts": [{"name": "Cô Tám", "phone": "0988111222", "email": "tam@example.com"}]}, lan)[1]["id"]

print("1. Gắn máy, người thân đồng ý ngay trên máy")
s, p = call("/pair", {"kind": "tablet", "model": "Galaxy Tab A9", "v": "0.1.0"})
check(s == 200 and len(p["code"]) == 6 and p["qr"] and "/guest/?tab=kn&may=" in p["url"], "máy nhận mã 6 số và QR, không cần đăng nhập")
link = p["url"].split("may=")[1]
check(not db.q("SELECT 1 FROM x24_mai_devices WHERE hash=? OR link=?", (p["key"], link), one=True), "khoá máy và mã QR không lưu nguyên văn")
check(call("/hello", {"key": p["key"]})[1]["status"] == "waiting", "chưa ai quét thì chờ")
check(call("/claim/" + link)[0] == 401, "chưa đăng nhập thì không gắn được")
s, j = call("/claim/" + link, tok=lan)
check(j["device"] == "Máy tính bảng Galaxy Tab A9" and j["people"][0]["name"] == "Phạm Thị Hoa" and not j["people"][0]["ready"], "con quét thấy đúng máy và người thân")
check(call("/claim/" + link, {"care": cid}, la)[0] == 403, "người lạ không gắn được vào tài khoản của bà")
s, j = call("/claim/" + p["code"], {"care": cid}, lan)
check(s == 200 and j["wait"], "gắn bằng 6 số, còn chờ bà đồng ý")
check(call("/claim/" + link, {"care": cid}, lan)[0] == 410, "mã chỉ dùng một lần")
h = call("/hello", {"key": p["key"]})[1]
check(h["status"] == "consent" and h["by"] == "Nguyễn Lan" and h["pron"] == "bà" and "token" not in h, "máy hỏi ý bà trước, chưa cho vào tài khoản")
check(care("/state", tok=lan)[1]["caring"][0]["status"] == "invited", "chưa đồng ý thì chưa báo tin")
h = call("/agree", {"key": p["key"], "agree": True})[1]
check(h["status"] == "active" and h["token"] and h["pron"] == "bà" and [x["name"] for x in h["people"]] == ["Nguyễn Lan", "Cô Tám"], "đồng ý xong vào thẳng, có sẵn số để gọi")
tok = h["token"]
st = care("/state", tok=lan)[1]
check(st["caring"][0]["status"] == "active" and st["caring"][0]["devices"][0]["name"] == "Máy tính bảng Galaxy Tab A9", "con thấy máy đang gắn")
check(care("/state", tok=tok)[1]["cared"][0]["name"] == "Nguyễn Lan" and care("/state", tok=tok)[1]["token"] == "", "máy dùng đúng tài khoản của bà, không đổi được sang mã 90 ngày")

print("2. Hỏi Mai bằng máy đã gắn, chung kho với web")
chat = c.post("/api/public/guest/start", json={}, headers={"Authorization": "Bearer " + tok}).get_json()
r = c.post(f"/api/public/guest/{chat['token']}/ask", json={"q": "Tôi bị đau ngực khó thở"}, headers={"Authorization": "Bearer " + tok}).get_json()
check(r["tel"] and r["care_flush"], "nói dấu hiệu nguy cấp: cùng bộ xử lý của Mai trên web, có nút gọi 115")
check(c.get("/mai-oi/").status_code == 200, "trang trong app mở được")

print("3. Nút báo khẩn")
db.ex("DELETE FROM x24_care_notes")
s, j = call("/sos", {"key": p["key"]})
call("/sos", {"key": p["key"]})
n = [x for x in care("/state", tok=lan)[1]["notes"] if x["kind"] == "emergency"]
check(j["told"] == ["Nguyễn Lan"] and len(n) == 1 and "nút báo khẩn" in n[0]["text"] and "0988111222" in n[0]["text"], "báo cho con đúng một tin, kèm số khẩn cấp")
mail = db.q("SELECT mail_status FROM x24_care_notes WHERE kind='emergency'", one=True)["mail_status"]
check(mail == "sent", "thư báo đi ngay")
check(call("/sos", {"key": "khoa-sai"})[0] == 403, "khoá sai thì không báo được")

print("3b. Gọi qua mạng với người nhà")
ps = call("/hello", {"key": p["key"]})[1]["people"]
check(ps[0].get("uid") == lan_id and "uid" not in ps[1], "con cháu gọi được qua mạng, số khẩn cấp chỉ gọi bằng SIM")
check(call("/ring", {"key": p["key"]})[1]["call"] is None and call("/ring", {"key": "khoa-sai"})[1]["call"] is None, "không ai gọi thì không đổ chuông")
elder = db.q("SELECT uid FROM x24_mai_devices WHERE status='active'", one=True)["uid"]
db.ex("DELETE FROM x24_care_days")
cl = care("/call", {"uid": elder, "video": True}, lan)[1]
r = call("/ring", {"key": p["key"]})[1]["call"]
check(r == {"id": cl["id"], "name": "Nguyễn Lan", "video": True}, "con gọi tới thì máy của bà đổ chuông")
check(not db.q("SELECT 1 FROM x24_care_days", one=True), "máy tự hỏi không bị tính là bà có phản hồi")
check(care(f"/call/{r['id']}/answer", {}, tok)[0] == 200 and call("/ring", {"key": p["key"]})[1]["call"] is None, "bà nghe máy bằng mã của máy, chuông tắt")
care(f"/call/{r['id']}/end", {"k": cl["k"]}, lan)
import mai_care as K
K._befriend(elder, la_id)
ps = call("/hello", {"key": p["key"]})[1]["people"]
check(ps[-1] == {"name": "Người Lạ", "phone": "", "uid": la_id}, "bạn bè gọi được qua mạng, không lộ số điện thoại")
os.environ["XANH24_CALL"] = "0"
check(all("uid" not in x and x["phone"] for x in call("/hello", {"key": p["key"]})[1]["people"]), "tắt gọi qua mạng thì chỉ còn số điện thoại")
del os.environ["XANH24_CALL"]

print("4. Máy thứ hai, gỡ máy")
_, p2 = call("/pair", {"kind": "watch", "model": "Galaxy Watch"})
j = call("/claim/" + p2["code"], {"care": cid}, lan)[1]
check(not j["wait"] and call("/hello", {"key": p2["key"]})[1]["status"] == "active", "bà đã đồng ý từ trước thì đồng hồ vào thẳng")
check(any("gắn thêm một máy" in x["text"] for x in care("/state", tok=tok)[1]["notes"]), "bà được báo có máy mới")
d1 = care("/state", tok=lan)[1]["caring"][0]["devices"][0]["id"]
check(call(f"/devices/{d1}", tok=la, m="DELETE")[0] == 404, "người lạ không gỡ được")
check(call(f"/devices/{d1}", tok=lan, m="DELETE")[0] == 200 and call("/hello", {"key": p["key"]})[1]["status"] == "gone", "con gỡ máy, máy quay về màn chờ gắn")
check(care("/state", tok=tok)[1]["login"] is False, "mã đăng nhập cũ của máy đã gỡ hết tác dụng ngay")
_, p3 = call("/pair", {"kind": "phone"})
check(call("/claim/" + p3["code"], {"care": 0}, tok=call("/hello", {"key": p2["key"]})[1]["token"])[0] == 403, "máy của ông bà không tự gắn thêm máy khác")
check(call("/claim/" + p3["code"], {"care": 0}, la)[1]["wait"] is False and call("/hello", {"key": p3["key"]})[1]["name"] == "Người Lạ", "gắn máy cho chính mình")
_, p3b = call("/pair", {"kind": "phone"})
lt = c.post("/api/cms/login", json={"username": "nguoila", "password": "Matkhau2026", "section": "user"}).get_json()["token"]
check(call("/hello", {"key": p3b["key"]})[1]["status"] == "waiting", "đăng nhập trên web thôi thì máy chưa được gắn")
check(call("/claim/" + p3b["code"], tok=lt)[1]["people"] == [] and call("/claim/" + p3b["code"], {"care": 0}, lt)[1]["ok"] and call("/hello", {"key": p3b["key"]})[1]["status"] == "active", "đăng nhập ngay trong app là vào được, không cần quét")
_, p4 = call("/pair", {})
db.ex("UPDATE x24_mai_devices SET expires_at=1 WHERE status='waiting'")
check(call("/hello", {"key": p4["key"]})[1]["status"] == "gone" and call("/claim/" + p4["code"], tok=lan)[0] == 410, "mã quá 10 phút thì hết hạn")

print("5. Không đồng ý")
cid2 = care("", {"name": "Trần Văn Tư", "rel": "bố", "pron": "ông"}, lan)[1]["id"]
_, p5 = call("/pair", {"kind": "phone"})
call("/claim/" + p5["code"], {"care": cid2}, lan)
check(call("/agree", {"key": p5["key"], "agree": False})[1]["status"] == "gone", "bấm không đồng ý thì máy không vào tài khoản")
check(any("chưa bấm đồng ý" in x["text"] for x in care("/state", tok=lan)[1]["notes"]), "con được báo để giải thích thêm")

print("6. Bản cập nhật")
db.ex("INSERT INTO dv_releases(app,channel,version_code,version_name,sha256,signer_sha256,size,storage,path,notes,active,created_at,created_by) VALUES('go-mai','pilot',1200,'0.1.0.200',?,'',9,'local','x.apk','',1,1,'ci')", ("a" * 64,))
check(call("/hello", {"key": p2["key"], "vc": 1100})[1]["update"]["version_code"] == 1200, "chưa có bản chính thức nào thì máy tự theo bản thử mới nhất")
db.ex("INSERT INTO dv_releases(app,channel,version_code,version_name,sha256,signer_sha256,size,storage,path,notes,active,created_at,created_by) VALUES('go-mai','stable',1150,'0.1.0.150',?,'',9,'local','x.apk','',1,1,'ci')", ("a" * 64,))
check(call("/hello", {"key": p2["key"], "vc": 1100})[1]["update"]["version_code"] == 1150 and "update" not in call("/hello", {"key": p2["key"], "vc": 1150})[1], "có bản chính thức thì máy chỉ theo bản chính thức")
check(call("/hello", {"key": p2["key"], "vc": 1160})[1]["update"]["version_code"] == 1200, "máy đang chạy bản thử mới hơn thì theo tiếp bản thử, không bị đứng lại")
db.ex("DELETE FROM dv_releases WHERE version_code=1150")
db.ex("UPDATE dv_releases SET channel='stable'")
u = call("/hello", {"key": p2["key"], "vc": 1100})[1]["update"]
check(u["version_code"] == 1200 and u["url"] and "update" not in call("/hello", {"key": p2["key"], "vc": 1200})[1], "đưa lên chính thức thì máy nhận")

print("6b. Trang Tiện ích: ai cũng tải được, không cần PIN")
GH = "giangcasc-xanh24/Smart--Mapsforlife/releases/download/mai-0.4.0.201/Mai-cho-ong-ba-0.4.0.201.apk"
os.environ["XANH24_RELEASE_TOKEN"] = "t" * 40
def reg(**k):
    return c.post("/api/admin/releases", headers={"Authorization": "Bearer " + "t" * 40}, json={"app": "go-mai", "version_code": 1201, "version_name": "0.4.0.201", "sha256": "b" * 64, "size": 50, "path": GH, "storage": "github", **k})
check(reg(app="go-sb").status_code == 400, "app màn hình không được đưa lên kho công khai")
check(reg(path="ai-do/khac/releases/download/x/y.apk").status_code == 400, "không nhận link của kho khác")
check(reg().status_code == 200, "CI đăng ký bản trên GitHub Releases")
j = c.get("/api/public/tien-ich").get_json()["items"]
check(len(j) == 1 and j[0]["version"] == "0.1.0.200" and not j[0]["trial"], "ưu tiên bản chính thức")
db.ex("UPDATE dv_releases SET channel='pilot'")
j = c.get("/api/public/tien-ich").get_json()["items"][0]
check(j["trial"] and j["version"] == "0.4.0.201", "chưa có bản chính thức thì đưa bản thử nghiệm, có ghi rõ")
r = c.get(j["url"])
check(r.status_code == 302 and r.headers["Location"] == "https://github.com/" + GH, "bấm tải là về đúng tệp")
check(c.get("/tien-ich/tai/go-sb.apk").status_code == 404 and c.get("/tien-ich").status_code == 200, "chỉ có app công khai")
import device_v1
check(not [x for x in device_v1.download_page_items() if x["id"].startswith("go-mai")], "trang /download chỉ còn app màn hình")

print("6c. App Xanh24 Go! cho mọi người")
upd = lambda vc, app="xanh24-go": c.get(f"/api/public/tien-ich/ban-moi?app={app}&vc={vc}").get_json()["update"]
check(upd(1) is None, "chưa có bản nào thì không báo cập nhật")
GO = "giangcasc-xanh24/Smart--Mapsforlife/releases/download/go-0.1.0.300/Xanh24-Go-0.1.0.300.apk"
check(reg(app="go-app", version_code=1300, version_name="0.1.0.300", path=GO).status_code == 200, "CI đăng ký app")
j = c.get("/api/public/tien-ich").get_json()["items"]
check([x["id"] for x in j] == ["xanh24-go", "mai-cho-ong-ba"] and j[0]["version"] == "0.1.0.300", "đứng trước app Cho ông bà")
check(c.get("/tien-ich/tai/xanh24-go.apk").headers["Location"].endswith(GO), "tải đúng tệp")
u = upd(1299)
check(u["version_code"] == 1300 and u["sha256"] == "b" * 64 and u["url"], "máy cũ được báo bản mới")
check(upd(1300) is None and upd(0) is None and upd("abc") is None and upd(1, "mai-cho-ong-ba") is None and upd(1, "go-sb") is None, "đúng bản, số sai hoặc app khác thì không có gì")
check(not [x for x in device_v1.download_page_items() if x["id"].startswith("go-app")], "không lẫn vào trang tải app màn hình")
import mai_platform
check("K20" in [p[0] for p in mai_platform.pages()], "Mai biết có app")

print("7. Tắt tính năng")
os.environ["XANH24_MAI_APP"] = "0"
check([x["id"] for x in c.get("/api/public/tien-ich").get_json()["items"]] == ["xanh24-go"], "tắt thì trang Tiện ích chỉ còn app cho mọi người")
check(call("/pair", {})[0] == 404 and care("/state", tok=lan)[1]["app"] is False, "chưa bật thì không có gì thay đổi")
sql = open(os.path.join(ROOT, "server/migrations_main/0025_mai_app.sql"), encoding="utf-8").read()
check("FORCE ROW LEVEL SECURITY" in sql, "tệp SQL khoá bảng")
print(f"OK {ok} kiểm tra")
