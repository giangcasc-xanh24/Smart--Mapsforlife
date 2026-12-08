"""Xanh24 Go! Kiosk — API thiết bị v1: ghép nối, chữ ký ECDSA, chống gửi lại, thu hồi, PIN, bản phát hành, tự cập nhật."""
import base64, hashlib, io, os, secrets, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_DEVICE_V1"] = "1"
os.environ["XANH24_DOWNLOAD_PIN"] = "135790"
os.environ["XANH24_RELEASE_TOKEN"] = "t" * 40
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import device_v1
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

class Dev:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.pub = base64.b64encode(self.key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
        self.id = None
    def headers(self, method, path, body=b"", ts=None, nonce=None, ident=None):
        ts = str(ts or int(time.time())); nonce = nonce or secrets.token_urlsafe(18)
        sig = self.key.sign(device_v1.canonical(method, path, ts, nonce, body), ec.ECDSA(hashes.SHA256()))
        return {"X-Device-Id": ident or self.id, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": base64.b64encode(sig).decode(),
                "Content-Type": "application/json"}
    def post(self, path, data=None, **kw):
        b = (__import__("json").dumps(data) if data is not None else "{}").encode()
        return c.post(path, data=b, headers=self.headers("POST", path, b, **kw))

r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
check(c.post("/api/admin/devices", headers=H, json={"code": "LCD-01", "name": "LCD thử"}).status_code == 200, "tạo màn LCD-01")
check(c.post("/api/admin/devices", headers=H, json={"code": "LED-01", "name": "LED thử"}).status_code == 200, "tạo màn LED-01")

# --- ghép nối
check(c.post("/api/device/v1/pair/start", json={"public_key": "abc"}).status_code == 400, "từ chối khoá công khai sai")
rsa_like = base64.b64encode(ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
check(c.post("/api/device/v1/pair/start", json={"public_key": rsa_like}).status_code == 400, "chỉ nhận đường cong P-256")
d1 = Dev()
r = c.post("/api/device/v1/pair/start", json={"public_key": d1.pub, "model": "LCD43", "android": "11", "app_version": "0.1.0"})
check(r.status_code == 200 and len(r.json["code"]) == 6, "màn hình nhận mã 6 số")
pair_id, code = r.json["pair_id"], r.json["code"]
r = d1.post("/api/device/v1/pair/status", ident=pair_id)
check(r.status_code == 200 and r.json["status"] == "pending", "chưa ghép: trạng thái chờ")
other = Dev()
check(other.post("/api/device/v1/pair/status", ident=pair_id).status_code == 401, "máy khác không hỏi được trạng thái ghép")
lst = c.get("/api/admin/fleet", headers=H).json
check(lst["enabled"] and any(p["code"] == code for p in lst["pending"]), "admin thấy mã đang chờ")
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": "000000" if code != "000000" else "111111", "device_code": "LCD-01", "profile": "lcd"}).status_code == 404, "mã sai bị từ chối")
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": code, "device_code": "LCD-01", "profile": "tv"}).status_code == 400, "loại màn không hợp lệ")
check(c.post("/api/admin/fleet/pair", json={"code": code, "device_code": "LCD-01", "profile": "lcd"}).status_code == 401, "ghép nối cần đăng nhập")
r = c.post("/api/admin/fleet/pair", headers=H, json={"code": code, "device_code": "LCD-01", "profile": "lcd"})
check(r.status_code == 200, "admin ghép mã vào LCD-01")
r = d1.post("/api/device/v1/pair/status", ident=pair_id)
check(r.json["status"] == "claimed" and r.json["config"]["profile"] == "lcd" and "kiosk_url" in r.json["config"], "màn nhận danh tính + cấu hình LCD")
d1.id = r.json["device_uid"]
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": code, "device_code": "LCD-01", "profile": "lcd"}).status_code == 404, "mã ghép chỉ dùng một lần")

# --- yêu cầu có ký
r = d1.post("/api/device/v1/heartbeat", {"app_version": "0.1.0", "version_code": 1, "model": "LCD43", "android": "11", "screen": "1920x1080",
                                         "ram_free_mb": 900, "location": {"lat": 21.03, "lng": 105.79, "acc": 30, "src": "wifi"}})
check(r.status_code == 200 and r.json["config"]["device_code"] == "LCD-01", "heartbeat có ký được nhận")
dev = db.q("SELECT * FROM devices WHERE code='LCD-01'", one=True)
check(dev["last_seen"] and dev["gps_lat"] == 21.03 and "Xanh24GoKiosk" in dev["user_agent"], "bảng devices cũ cũng cập nhật trực tuyến + vị trí")
fl = {i["code"]: i for i in c.get("/api/admin/fleet", headers=H).json["items"]}
check(fl["LCD-01"]["online"] and fl["LCD-01"]["metrics"]["ram_free_mb"] == 900 and not fl["LED-01"]["paired"], "Đội màn hình: trực tuyến, số đo, màn chưa ghép")
check(other.post("/api/device/v1/heartbeat", {}, ident=d1.id).status_code == 401, "khoá khác giả màn LCD-01 bị chặn")
hd = d1.headers("POST", "/api/device/v1/heartbeat", b"{}")
check(c.post("/api/device/v1/heartbeat", data=b"{}", headers=hd).status_code == 200, "lần gửi đầu hợp lệ")
check(c.post("/api/device/v1/heartbeat", data=b"{}", headers=hd).json.get("code") == "replay", "gửi lại đúng gói cũ bị chặn")
check(d1.post("/api/device/v1/heartbeat", {}, ts=int(time.time()) - 900).json.get("code") == "clock", "lệch giờ 15 phút bị chặn")
hd = d1.headers("POST", "/api/device/v1/heartbeat", b'{"a":1}')
check(c.post("/api/device/v1/heartbeat", data=b'{"a":2}', headers=hd).json.get("code") == "bad_signature", "sửa nội dung sau khi ký bị chặn")
check(c.post("/api/device/v1/heartbeat", json={}).status_code == 401, "không ký thì bị chặn")
check(d1.post("/api/device/v1/logs", {"items": [{"type": "menu.open", "level": "security"}, {"type": "BAD TYPE"}]}).json["stored"] == 1, "nhật ký thiết bị lưu đúng mục hợp lệ")

# --- PIN menu kỹ thuật
check(c.put(f"/api/admin/fleet/{d1.id}", headers=H, json={"pin": "111111"}).status_code == 400, "chặn PIN dãy lặp")
check(c.put(f"/api/admin/fleet/{d1.id}", headers=H, json={"pin": "482913"}).status_code == 200, "đặt PIN riêng cho màn")
p = d1.post("/api/device/v1/config").json["config"]["pin"]
check(hashlib.pbkdf2_hmac("sha256", b"482913", bytes.fromhex(p["salt"]), p["iter"]).hex() == p["hash"], "màn nhận băm PIN, kiểm được khi mất mạng")

# --- LED + thay thế
d2 = Dev(); r = c.post("/api/device/v1/pair/start", json={"public_key": d2.pub}); pid2, code2 = r.json["pair_id"], r.json["code"]
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": code2, "device_code": "LCD-01", "profile": "lcd"}).status_code == 409, "không gắn đè màn đang dùng nếu chưa chọn thay thế")
c.post("/api/admin/fleet/pair", headers=H, json={"code": code2, "device_code": "LED-01", "profile": "led"})
d2.id = d2.post("/api/device/v1/pair/status", ident=pid2).json["device_uid"]
cfg = d2.post("/api/device/v1/config").json["config"]
check(cfg["profile"] == "led" and "kiosk_url" not in cfg, "LED: không có bản đồ tương tác")
check(cfg["partner_url"].endswith("/partner/?screen=LED-01&src=qr") and len(cfg["partner_qr"]) >= 21, "LED: có QR mời vào Partner, chọn sẵn màn này")
d2.post("/api/device/v1/heartbeat", {"location": {"lat": 1, "lng": 1}})
check(db.q("SELECT gps_lat FROM devices WHERE code='LED-01'", one=True)["gps_lat"] is None, "LED: bỏ qua vị trí gửi lên")

# --- bản phát hành + tự cập nhật
check(c.post("/api/admin/releases", json={"version_code": 2}).status_code == 401, "đăng ký bản phát hành cần CI token hoặc admin")
apk = b"PK\x03\x04" + os.urandom(2000)
r = c.post("/api/admin/releases", headers={"Authorization": "Bearer " + "t" * 40},
           data={"version_code": "2", "version_name": "0.2.0", "channel": "pilot", "apk": (io.BytesIO(apk), "a.apk")}, content_type="multipart/form-data")
check(r.status_code == 200 and r.json["release"]["sha256"] == hashlib.sha256(apk).hexdigest(), "CI tải lên bản 0.2.0 kênh thử nghiệm")
rid = r.json["release"]["id"]
check(d1.post("/api/device/v1/update", {"version_code": 1}).json["available"] is False, "màn kênh stable chưa nhận bản pilot")
check(c.put(f"/api/admin/fleet/{d1.id}/channel", headers=H, json={"channel": "pilot"}).status_code == 200, "chuyển LCD-01 sang kênh thử nghiệm")
u = d1.post("/api/device/v1/update", {"version_code": 1}).json
check(u["available"] and u["version_code"] == 2 and u["url"].startswith("/api/releases/file/"), "màn pilot nhận bản 0.2.0 + link có hạn")
check(c.get(u["url"]).data == apk, "tải được đúng tệp qua link ký")
check(c.get(u["url"].replace("sig=", "sig=x")).status_code == 403, "link bị sửa thì không tải được")
check(c.get(f"/api/releases/file/{rid}?exp={int(time.time()) - 5}&sig=abc").status_code == 403, "link hết hạn không tải được")
check(d1.post("/api/device/v1/update", {"version_code": 2}).json["available"] is False, "đang ở bản mới nhất thì không cập nhật")
check(c.put(f"/api/admin/releases/{rid}", headers=H, json={"channel": "stable"}).status_code == 200, "đưa bản 0.2.0 lên chính thức")
check(d2.post("/api/device/v1/update", {"version_code": 1}).json["available"], "màn stable nhận bản chính thức")

# --- trang /download (PIN)
check(c.get("/api/download/files").status_code == 401, "danh sách tải cần PIN")
check(c.get(f"/api/download/release/{rid}").status_code == 401, "tải APK kiosk cần PIN")
check(c.post("/api/download/login", json={"pin": "135790"}).status_code == 200, "nhập PIN trang tải")
files = c.get("/api/download/files").json["files"]
item = next((f for f in files if f["id"] == f"go-kiosk-{rid}"), None)
check(item and item["version"] == "0.2.0", "trang /download liệt kê Xanh24 Go! Kiosk 0.2.0")
r = c.get(item["url"]); check(r.status_code == 302 and "/api/releases/file/" in r.headers["Location"], "tải từ /download chuyển sang link có hạn")

# --- thu hồi
check(c.post(f"/api/admin/fleet/{d1.id}/revoke", headers=H).status_code == 200, "thu hồi LCD-01")
check(d1.post("/api/device/v1/heartbeat", {}).json.get("code") == "revoked", "màn bị thu hồi nhận mã revoked")
check(other.post("/api/device/v1/heartbeat", {}, ident=d1.id).json.get("code") == "bad_signature", "người lạ không biết màn đã bị thu hồi")
print(f"OK {ok} kiểm tra")
