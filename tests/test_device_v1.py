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
time.sleep(1.1)
r2 = d1.post("/api/device/v1/heartbeat", {"app_version": "0.1.0", "version_code": 1, "model": "LCD43", "android": "11", "screen": "1920x1080",
                                          "ram_free_mb": 900, "location": {"lat": 21.03, "lng": 105.79, "acc": 30, "src": "wifi"}})
check(r2.json["config"] == r.json["config"] and "server_time" not in r.json["config"] and r2.json.get("server_time"),
      "cấu hình không đổi giữa hai heartbeat (app dựng lại WebView mỗi khi cấu hình khác)")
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
r = c.get(f"/api/download/release/{rid}"); check(r.status_code == 302 and "/api/releases/file/" in r.headers["Location"], "link cũ vẫn chuyển sang link có hạn")
nc = app.test_client()  # trình tải của Android không có cookie, không có phiên PIN
r = nc.get(item["url"])
check(r.status_code == 200 and r.data == apk and r.content_length == len(apk) and r.mimetype == "application/vnd.android.package-archive"
      and item["url"].endswith(".apk") and item["name"] in r.headers["Content-Disposition"], "link tải trả thẳng tệp, đủ kích thước, không cần cookie")
r2 = nc.get(item["url"], headers={"Range": "bytes=4-", "If-Match": r.headers["ETag"]})
check(r2.status_code == 206 and r2.data == apk[4:], "tải dở thì tải tiếp được")
rid_, tk, nm = item["url"].split("/")[-3:]
bad = [f"/api/download/apk/{rid_}/{tk[:-1]}{'0' if tk[-1] != '0' else '1'}/{nm}", f"/api/download/apk/{int(rid_) + 1}/{tk}/{nm}",
       f"/api/download/apk/{rid_}/9{tk}/{nm}", f"/api/download/apk/{rid_}/{int(time.time()) - 5}-{device_v1._local_sig(rid, 'direct:' + str(int(time.time()) - 5))}/{nm}"]
check(all(nc.get(u).status_code == 403 for u in bad), "sai chữ ký, sai bản, sửa hạn hoặc hết hạn thì không tải được")

# --- app LED riêng
r = c.post("/api/admin/releases", headers={"Authorization": "Bearer " + "t" * 40}, content_type="multipart/form-data",
           data={"app": "go-kiosk-led", "version_code": "5", "version_name": "0.3.0", "channel": "stable", "apk": (io.BytesIO(apk), "led.apk")})
check(r.status_code == 200 and r.json["release"]["app"] == "go-kiosk-led", "CI đăng bản LED riêng")
check(c.post("/api/admin/releases", headers={"Authorization": "Bearer " + "t" * 40}, json={"app": "khac", "version_code": 6, "version_name": "0.3.0", "sha256": "a" * 64, "path": "x/6.apk"}).status_code == 400, "chỉ nhận app LCD hoặc LED")
u = d2.post("/api/device/v1/update", {"version_code": 1, "app": "go-kiosk-led"}).json
check(u["available"] and u["app"] == "go-kiosk-led" and u["version_code"] == 5, "màn LED chạy app LED nhận đúng bản LED")
u = d2.post("/api/device/v1/update", {"version_code": 1}).json
check(u.get("app") != "go-kiosk-led", "app LCD không nhận nhầm bản LED")
names = [i["title"] for i in device_v1.download_page_items()]
check(any("Kiosk LED" in n for n in names) and any(n.startswith("Xanh24 Go! Kiosk ·") for n in names), "trang /download liệt kê riêng bản LCD và LED")
d3 = Dev(); r = c.post("/api/device/v1/pair/start", json={"public_key": d3.pub, "app": "go-kiosk-led", "profile_hint": "led"})
c.post("/api/admin/devices", headers=H, json={"code": "LED-02", "name": "LED 2"})
r2 = c.post("/api/admin/fleet/pair", headers=H, json={"code": r.json["code"], "device_code": "LED-02", "profile": "lcd"})
check(r2.status_code == 400 and r2.json.get("code") == "wrong_app", "không ghép app LED vào loại LCD")
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": r.json["code"], "device_code": "LED-02", "profile": "led"}).status_code == 200, "app LED ghép loại LED")

# --- giai đoạn 2: danh sách phát + lượt phát có chữ ký
t0 = int(time.time())
seeded = {r["id"] for r in db.q("SELECT id FROM ads")}  # quảng cáo mẫu có sẵn
def ad(title, mtype, url, devs, start=None, end=None, status="published", dur=10):
    return db.ex("INSERT INTO ads(title,media_type,media_url,html,duration_sec,start_at,end_at,priority,target_devices,target_wards,status,created_at,updated_at) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (title, mtype, url, "", dur, start, end, 0, __import__("json").dumps(devs), "[]", status, t0, t0))
a_img = ad("Ảnh chung", "image", "/uploads/a.jpg", [])
a_go = ad("Go! #77 Quán A", "url", "https://www.xanh24.com/go/play/77", ["LED-01"])
a_other = ad("Chỉ LCD", "video", "/uploads/v.mp4", ["LCD-01"])
a_later = ad("Ngày mai", "image", "/uploads/b.jpg", ["LED-01"], start=t0 + 3600 * 5)
a_far = ad("Tuần sau", "image", "/uploads/c.jpg", ["LED-01"], start=t0 + 86400 * 7)
a_old = ad("Hết hạn", "image", "/uploads/d.jpg", ["LED-01"], end=t0 - 60)
ad("Chưa duyệt", "image", "/uploads/e.jpg", ["LED-01"], status="pending")
check(c.post("/api/device/v1/playlist", json={}).status_code == 401, "danh sách phát cần chữ ký")
pl = d2.post("/api/device/v1/playlist").json
ids = {i["id"]: i for i in pl["items"] if i["id"] not in seeded}
check(set(ids) == {a_img, a_go, a_later}, "LED-01 nhận đúng quảng cáo của mình, gồm lịch 24 giờ tới, bỏ hết hạn / chưa duyệt / màn khác")
check(ids[a_img]["url"].startswith("http") and ids[a_img]["offline"], "ảnh có link tuyệt đối, được lưu để phát khi mất mạng")
check(ids[a_go]["campaign_id"] == 77 and "dev=LED-01" in ids[a_go]["url"] and "player=native" in ids[a_go]["url"], "quảng cáo Go! biết màn + chiến dịch")
check(d2.post("/api/device/v1/playlist", {"version": pl["version"]}).json.get("unchanged"), "không đổi thì không gửi lại danh sách")
legacy = {i["id"]: i for i in c.get("/api/public/ads?device=LED-01").json["items"]}
check(legacy[a_go]["media_url"].endswith("?dev=LED-01"), "API cũ: trang Go! có mã màn (sửa lỗi dồn lượt phát)")
html_items = [i for i in pl["items"] if i["kind"] == "html"]
check(html_items and all("<style>" in i["html"] and ".ad-hero" in i["html"] and i["html"].startswith("<!doctype html>") for i in html_items),
      "quảng cáo HTML gửi cho app LED đã kèm kiểu dáng (không còn chữ đen trên nền đen)")
check(device_v1.ad_document("<html><body>x</body></html>") == "<html><body>x</body></html>", "trang HTML hoàn chỉnh giữ nguyên")

# --- khung hình LED (vùng card LED lấy từ tín hiệu HDMI)
check(d2.post("/api/device/v1/heartbeat", {}).json["config"].get("display") == {}, "LED chưa cấu hình: toàn màn hình")
bad = c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"display": {"base_w": 1920, "base_h": 1080, "x": 1800, "y": 0, "w": 384, "h": 192}})
check(bad.status_code == 400 and "vượt" in bad.json["error"], "vùng LED vượt khung bị từ chối")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"display": {"base_w": 1920, "base_h": 1080, "w": 384}}).status_code == 400, "thiếu chiều cao bị từ chối")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"display": {"fit": "zoom"}}).status_code == 400, "cách co giãn lạ bị từ chối")
ok_disp = {"base_w": 1920, "base_h": 1080, "x": 0, "y": 0, "w": 384, "h": 192, "fit": "cover", "rotate": 90, "qr": False, "test": True}
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"display": ok_disp}).status_code == 200, "lưu khung hình LED")
cfg = d2.post("/api/device/v1/heartbeat", {}).json["config"]
check(cfg["display"] == ok_disp, "màn LED nhận khung hình qua cấu hình")
fl = {i["code"]: i for i in c.get("/api/admin/fleet", headers=H).json["items"]}
check(fl["LED-01"]["display"]["w"] == 384, "Đội màn hình hiện khung hình đã lưu")
c.put("/api/admin/devices/" + str(db.q("SELECT id FROM devices WHERE code='LED-01'", one=True)["id"]), headers=H, json={"name": "LED thử 2"})
check(d2.post("/api/device/v1/heartbeat", {}).json["config"]["display"]["w"] == 384, "sửa thông tin màn không xoá khung hình")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"display": {}}).status_code == 200
      and d2.post("/api/device/v1/heartbeat", {}).json["config"]["display"] == {}, "xoá khung hình → về toàn màn hình")

# --- hẹn giờ bật/tắt màn (đồng bộ hai chiều)
check("power" not in d2.post("/api/device/v1/heartbeat", {}).json["config"], "chưa đặt lịch: cấu hình không có power")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"power": {"on": True, "rules": [{"days": [1, 2], "on": "25:00", "off": "22:00"}]}}).status_code == 400, "giờ sai bị từ chối")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"power": {"on": True, "rules": [{"days": [], "on": "07:00", "off": "22:00"}]}}).status_code == 400, "khung giờ thiếu ngày bị từ chối")
pw = {"on": True, "hw": False, "rules": [{"days": [1, 2, 3, 4, 5], "on": "07:00", "off": "21:30"}, {"days": [6, 7], "on": "08:00", "off": "18:00"}]}
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"power": pw}).status_code == 200, "admin lưu lịch hẹn giờ")
cfgp = d2.post("/api/device/v1/heartbeat", {"power": {"rev": 1, "state": "on"}}).json["config"]["power"]
check(cfgp["rules"] == pw["rules"] and cfgp["on"] and cfgp["rev"] > 0 and cfgp["by"].startswith("admin:"), "màn nhận lịch qua heartbeat, có rev")
d2.post("/api/device/v1/heartbeat", {"power": {"rev": cfgp["rev"], "state": "off", "next": "bật T2 07:00 22/12", "method": "lock", "x": "lạ", "screen": "off", "lock_bad": True}})
fl = {i["code"]: i for i in c.get("/api/admin/fleet", headers=H).json["items"]}
rep = fl["LED-01"]["metrics"]["power"]
check(rep["rev"] == cfgp["rev"] and rep["state"] == "off" and "x" not in rep, "admin thấy màn đã nhận lịch, đang ngủ (chỉ trường biết trước)")
check(rep.get("screen") == "off" and rep.get("lock_bad") is True, "admin thấy đèn nền màn thật đang tối + máy không tự bật lại sau lockNow")
check(fl["LED-01"]["power_text"].startswith("T2–T6 bật 07:00 tắt 21:30"), "tóm tắt lịch dễ đọc")
old = {"on": True, "rules": [{"days": [1], "on": "06:00", "off": "07:00"}], "rev": cfgp["rev"] - 5, "by": "device"}
r = d2.post("/api/device/v1/power", {"power": old}).json
check(r["applied"] is False and r["power"]["rev"] == cfgp["rev"], "lịch cũ hơn từ máy không đè lịch mới của admin")
new = {"on": True, "hw": True, "rules": [{"days": [1, 2, 3, 4, 5, 6, 7], "on": "06:30", "off": "23:00"}], "rev": cfgp["rev"] + 1000, "by": "device"}
r = d2.post("/api/device/v1/power", {"power": new}).json
check(r["applied"] is True, "kỹ thuật viên sửa trên máy: máy chủ nhận bản mới hơn")
cfgp2 = d2.post("/api/device/v1/heartbeat", {}).json["config"]["power"]
check(cfgp2["rules"][0]["on"] == "06:30" and cfgp2["by"] == "device" and cfgp2["rev"] == new["rev"] and cfgp2["hw"], "lịch sửa trên máy hiện lại ở admin / cấu hình")
check(c.post("/api/device/v1/power", json={"power": new}).status_code == 401, "đổi lịch từ máy phải có chữ ký")
check(c.put(f"/api/admin/fleet/{d2.id}", headers=H, json={"power": {}}).status_code == 200, "admin xoá lịch")
cfgp3 = d2.post("/api/device/v1/heartbeat", {}).json["config"]["power"]
check(cfgp3["on"] is False and cfgp3["rev"] > new["rev"] - 10**9, "xoá lịch = bản mới (tắt hẹn giờ) để lịch cũ trên máy không thắng lại")

sunk = []
device_v1.go_play_sink = lambda *a: sunk.append(a)
plays = [{"ev": "ev-000000001", "ad": a_go, "at": t0 - 100, "ms": 10000, "offline": True},
         {"ev": "ev-000000002", "ad": a_img, "at": t0 - 50, "ms": 10000},
         {"ev": "ev-000000003", "ad": a_other, "at": t0, "ms": 1000},
         {"ev": "ev-000000004", "ad": a_go, "at": t0 - 30 * 86400, "ms": 1000},
         {"ev": "bad"}]
r = d2.post("/api/device/v1/plays", {"items": plays}).json
check(r["accepted"] == ["ev-000000001", "ev-000000002"] and set(r["rejected"]) == {"ev-000000003", "ev-000000004"}, "nhận lượt hợp lệ, từ chối quảng cáo màn khác / quá cũ")
check(len(sunk) == 1 and sunk[0][0] == 77 and sunk[0][1] == "LED-01" and sunk[0][3] == t0 - 100, "lượt phát Go! chuyển sang báo cáo Partner đúng màn, đúng giờ phát")
d2.post("/api/device/v1/plays", {"items": plays[:2]})
n = db.q("SELECT COUNT(*) AS n FROM dv_plays WHERE device_code='LED-01'", one=True)["n"]
check(n == 2, "gửi lại cùng lô không đếm đôi")
check(sunk[1][2] == sunk[0][2], "Partner nhận cùng event_id khi gửi lại (ON CONFLICT bỏ qua)")
check(c.post("/api/device/v1/plays", json={"items": plays}).status_code == 401, "lượt phát không ký bị chặn")
fl = {i["code"]: i for i in c.get("/api/admin/fleet", headers=H).json["items"]}
check(fl["LED-01"]["plays_24h"] == 2, "Đội màn hình: số lượt phát 24 giờ qua")
device_v1.go_play_sink = None

# --- thu hồi
check(c.post(f"/api/admin/fleet/{d1.id}/revoke", headers=H).status_code == 200, "thu hồi LCD-01")
check(d1.post("/api/device/v1/heartbeat", {}).json.get("code") == "revoked", "màn bị thu hồi nhận mã revoked")
check(other.post("/api/device/v1/heartbeat", {}, ident=d1.id).json.get("code") == "bad_signature", "người lạ không biết màn đã bị thu hồi")
print(f"OK {ok} kiểm tra")
