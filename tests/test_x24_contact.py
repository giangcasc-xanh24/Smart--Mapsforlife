"""Nhắn thẳng cho hotline Synera Group (server/x24_contact.py): /alo, chọn tài khoản nhận tin, nhắn không cần kết bạn."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "XANH24_CARE": "1", "GO_MAIL_MODE": "outbox", "CRON_SECRET": "s" * 32})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "XANH24_CONTACT_USER"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db
from app import create_app
import x24_contact as T, x24_guest as G
app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)
def reg(name, phone):
    j = c.post("/api/cms/register", json={"username": name, "phone": phone, "email": name + "@example.com", "password": "Matkhau2026"}).get_json()
    return j["token"], db.q("SELECT id FROM cms_accounts WHERE username=?", (name,), one=True)["id"]
def call(tok, path, body=None):
    r = c.open("/api/public/care" + path, method="GET" if body is None else "POST", json=body, headers={"Authorization": "Bearer " + tok} if tok else {})
    return r.status_code, r.get_json()

khach, kid = reg("khach", "0912000001")
lan, lid = reg("lan", "0912000002")
check(c.get("/api/public/contact").get_json()["chat"] is False and call(khach, "/contact", {})[0] == 503, "chưa có tài khoản giữ hotline: ẩn nút, báo rõ")
chu, oid = reg("chu", "+84 941 651 688")
j = c.get("/api/public/contact").get_json()
check(j["chat"] is True and j["zalo"] == "https://zalo.me/0941651688" and str(oid) not in str(j), "hiện nút, có Zalo, không lộ mã tài khoản")
for p in ("/alo", "/lien-he"):
    r = c.get(p); h = r.get_data(as_text=True)
    check(r.status_code == 200 and "0941 651 688" in h and "zalo.me/0941651688" in h, f"trang {p}")
check(call(None, "/contact", {})[0] == 401, "chưa đăng nhập thì không mở được cuộc trò chuyện")
st, j = call(khach, "/contact", {}); rid = j["id"]
check(st == 200 and call(khach, "/contact", {})[1]["id"] == rid, "mở lại vào đúng cuộc cũ")
check(call(chu, "/state")[1]["rooms"] == [] and call(khach, "/state")[1]["rooms"][0]["name"].startswith("Synera Group · "), "khách thấy tên Synera Group; chưa viết gì thì chủ hotline không bị rác")
check(call(khach, f"/rooms/{rid}/msg", {"text": "Cho hỏi giá quảng cáo"})[0] == 200, "nhắn được dù chưa kết bạn")
r = call(chu, "/state")[1]
check(r["rooms"][0]["unread"] == 1 and "Synera" not in r["rooms"][0]["name"] and r["friends"] == [], "chủ hotline nhận tin, thấy tên khách, danh sách bạn không đổi")
check(call(chu, f"/rooms/{rid}/msg", {"text": "Chào bạn"})[0] == 200 and call(khach, "/unread")[1]["top"][0]["t"].startswith("Synera Group"), "trả lời được, khách có thông báo")
check(call(khach, f"/rooms/{rid}")[1]["peer"] == 0, "không mở nút gọi khi chưa kết bạn")
check(call(khach, "/rooms", {"uids": [lid]})[0] == 403 and call(khach, "/rooms", {"uids": [oid]})[0] == 403, "người khác vẫn phải kết bạn trước")
check(call(lan, f"/rooms/{rid}")[0] == 404 and call(lan, f"/rooms/{rid}/msg", {"text": "a"})[0] == 404, "người ngoài không đọc, không nhắn vào được")
call(chu, f"/rooms/{rid}/leave", {})
call(khach, f"/rooms/{rid}/msg", {"text": "Còn đó không"})
check("Còn đó" in call(chu, "/state")[1]["rooms"][0]["last"], "chủ hotline lỡ rời, khách nhắn lại vẫn nhận được")
check(call(chu, "/contact", {})[0] == 400, "chủ hotline không nhắn cho chính mình")
# hai tài khoản cùng số (tạo trước khi có luật mỗi số một tài khoản)
db.ex("UPDATE cms_accounts SET phone='0941651688' WHERE id=?", (lid,))
check(T.owners() == [lid, oid], "hai tài khoản cùng số: tài khoản cũ hơn đứng đầu")
check(call(khach, "/contact", {})[1]["id"] == rid, "khách đã nhắn với tài khoản nào thì vẫn vào đúng cuộc đó")
db.ex("INSERT INTO x24_push(k,uid,endpoint,p256dh,auth,created_at) VALUES('k',?,?,?,?,?)", (oid, "https://e/1", "a", "b", 1))
check(T.owners()[0] == oid, "ưu tiên tài khoản đã bật thông báo")
os.environ["XANH24_CONTACT_USER"] = "Lan"
check(T.owners() == [lid], "đặt được tài khoản nhận tin bằng biến môi trường")
del os.environ["XANH24_CONTACT_USER"]
db.ex("INSERT INTO x24_friends(a_id,b_id,by_id,status) VALUES(?,?,?,'block')", (min(kid, oid), max(kid, oid), oid))
check(call(khach, f"/rooms/{rid}/msg", {"text": "x"})[0] == 403 and call(khach, "/contact", {})[0] == 403, "đã chặn thì không nhắn được")
print(f"OK {ok} kiểm tra")
