"""Xác thực chân dung (server/x24_kyc.py): đồng ý trước, ảnh mã hoá trong bảng, chỉ S0 xem, duyệt / trả lại, xoá."""
import base64, io, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_KYC_KEY": "k" * 40, "XANH24_GUEST": "1", "XANH24_SB": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
os.environ.pop("DATABASE_URL_PARTNER", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db
import x24_guest as G
from PIL import Image
from app import create_app
from auth import hash_password

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def jpg(w=600, h=800, fmt="JPEG", color="#a86"):
    im, o = Image.new("RGB", (w, h), color), io.BytesIO(); ex = Image.Exif(); ex[0x010F] = "MAYBIMAT"
    im.save(o, fmt, **({"exif": ex} if fmt == "JPEG" else {}))
    return "data:image/jpeg;base64," + base64.b64encode(o.getvalue()).decode()
def login(u, p): return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": p}).json["token"]}
def reg(n): r = c.post("/api/cms/register", json={"username": n, "password": "Khach@2026x", "email": n + "@example.com", "phone": "+84 98765" + str(1000 + len(n) + ord(n[0]))}).json; return r["user"]["id"], {"Authorization": "Bearer " + r["token"]}
S0 = login("admin", "Admin@2026x"); U = "/api/public/kyc"; AD = "/api/admin/kyc"
db.ex("INSERT INTO users(username,password_hash,full_name,role,wards,active,must_change_password,created_at) VALUES('s1',?,'S1','S1','[]',1,0,?)", (hash_password("Khach@2026x"), db.now()))
S1 = login("s1", "Khach@2026x"); uid, H = reg("lan_kyc"); uid2, H2 = reg("minh_kyc_b")
good = {"agree": True, "front": jpg(), "side": jpg(), "turn": "left"}

check(c.get(U).json == {"on": True, "login": False, "status": "none"} and c.post(U, json=good).status_code == 401, "chưa đăng nhập thì không gửi được")
check(c.post(U, json={**good, "agree": "1"}, headers=H).status_code == 400, "chưa đồng ý thì không nhận ảnh")
check(all(c.post(U, json={**good, "side": x}, headers=H).status_code == 400 for x in ("", "data:image/jpeg;base64,abcd", jpg(100, 100), jpg(fmt="PNG"), jpg(3000, 400))), "tệp lạ, ảnh quá nhỏ hoặc quá to bị từ chối")
check(c.post(U, json=good, headers=H).json["status"] == "wait" and c.get(U, headers=H).json["status"] == "wait", "gửi xong thì chờ duyệt")
r = db.q("SELECT * FROM x24_kyc WHERE account_id=?", (uid,), one=True)
raw = base64.b64decode(r["front"]); check(b"JFIF" not in raw and raw[:2] != b"\xff\xd8", "ảnh trong bảng đã mã hoá")
import x24_kyc as Y
clean = Y._open(r["front"], uid); check(clean[:2] == b"\xff\xd8" and b"MAYBIMAT" not in clean, "bỏ thông tin máy ảnh trong tệp")
try: Y._open(r["front"], uid2); bad = False
except Exception: bad = True
check(bad, "ảnh của người này không ghép được sang người khác")
check(c.post(U, json=good, headers=H).status_code == 409, "đang chờ thì không gửi chồng")
check(all(c.get(p, headers=h).status_code in (401, 403) for h in (S1, H, {}) for p in (AD, f"{AD}/{uid}/front")) and c.post(f"{AD}/{uid}", json={"ok": True}, headers=S1).status_code == 403, "S1, người dùng, khách không xem và không duyệt được")
q = c.get(AD, headers=S0).json; check(q["waiting"] == 1 and q["items"][0]["username"] == "lan_kyc" and "front" not in q["items"][0], "S0 thấy hồ sơ chờ, danh sách không kèm ảnh")
p = c.get(f"{AD}/{uid}/side", headers=S0); check(p.mimetype == "image/jpeg" and p.headers["Cache-Control"] == "no-store" and db.q("SELECT 1 FROM audit WHERE action='kyc.view'", one=True), "S0 mở ảnh, có ghi nhật ký")
at = q["items"][0]["at"]
check(c.post(f"{AD}/{uid}", json={"ok": False, "at": at}, headers=S0).status_code == 400 and c.post(f"{AD}/{uid}", json={"ok": True, "at": at - 5}, headers=S0).status_code == 409, "trả lại phải có lý do; ảnh đã đổi thì không duyệt nhầm")
c.post(f"{AD}/{uid}", json={"ok": False, "why": "mo", "at": at}, headers=S0); r = db.q("SELECT * FROM x24_kyc WHERE account_id=?", (uid,), one=True)
check(r["status"] == "no" and not r["front"] and not r["side"] and "mờ" in c.get(U, headers=H).json["reason"], "trả lại thì xoá cả hai ảnh và nói lý do")
c.post(U, json=good, headers=H); at = c.get(AD, headers=S0).json["items"][0]["at"]; c.post(f"{AD}/{uid}", json={"ok": True, "at": at}, headers=S0); r = db.q("SELECT * FROM x24_kyc WHERE account_id=?", (uid,), one=True)
check(c.get(U, headers=H).json["status"] == "ok" and r["front"] and not r["side"], "duyệt thì giữ một ảnh, bỏ ảnh quay đầu")
c.delete(U, headers=H); r = db.q("SELECT * FROM x24_kyc WHERE account_id=?", (uid,), one=True)
check(c.get(U, headers=H).json["status"] == "none" and not r["front"], "người dùng xoá được")
codes = []
for _ in range(6): codes.append(c.post(U, json=good, headers=H2).status_code); c.delete(U, headers=H2)
check(codes == [200] * 5 + [429], "mỗi ngày gửi tối đa 5 lần, xoá rồi gửi lại vẫn tính")
check(c.get("/xac-thuc").status_code == 200, "mở được trang /xac-thuc")

seen = []
G._ask_general = lambda q, lang, hist, geo=None, uid=None, *a: seen.append((uid, len(hist))) or {"ok": True, "text": "Dạ"}
G._rate_ok = lambda *a, **k: True
t = c.post("/api/public/guest/start", json={}, headers=H).json; t = t.get("token") or t["chat"]["token"]
for b in ({"q": "xin chào"}, {"q": "ví của tôi còn bao nhiêu"}, {"q": "ví của tôi còn bao nhiêu", "str": 1}): c.post(f"/api/public/guest/{t}/ask", json=b, headers=H)
check(seen == [(uid, 0), (uid, 1), (None, 0)], "máy nghe ra giọng lạ: Mai không đọc hồ sơ, không đọc chuyện cũ")
os.environ.pop("XANH24_KYC_KEY"); check(c.get(U).json == {"on": False} and c.post(U, json=good, headers=H).status_code == 404 and c.get(AD, headers=S0).json["on"] is False, "chưa đặt khoá thì tắt hẳn")
print(f"OK {ok} kiểm tra")
