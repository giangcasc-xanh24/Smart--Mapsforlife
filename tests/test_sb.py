"""Xanh24 Go! Smart Building: hồ sơ toà nhà, tính năng 3 lớp, gói dữ liệu kiosk, quản trị S0/S1, báo khẩn, ghép app SB."""
import base64, json, os, secrets, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_DEVICE_V1"] = "1"
os.environ["XANH24_SB"] = "1"
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import device_v1, sb
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# --- hồ sơ Ocean Park từ file JSON
b, ver = sb.building("ocean-park")
check(b and b["name"] == "Toà nhà Ocean Park" and ver == 1, "đọc hồ sơ Ocean Park từ file")
fl = [f["id"] for f in b["floors"]]
check("13" not in fl and "19" in fl and "G" in fl and "B2" in fl, "tầng 19 → B2, không có tầng 13")
check(sum(len(f["units"]) for f in b["floors"]) >= 60, "danh bạ đủ các đơn vị trên biển sảnh")

# --- tính năng hiệu lực (công thức 3 lớp)
fs = sb.feature_state(b)
on = {k for k, v in fs.items() if v["on"]}
check({"info", "directory", "notices", "emergency", "wayfinding", "events", "assistant", "ads_idle", "ads_banner", "ads_selfbook"} <= on,
      "Ocean Park bật đủ Go Cơ sở")
check(not fs["delivery"]["on"] and fs["delivery"]["entitled"] and fs["delivery"]["why"] == "BQL đã tắt", "giao hàng mặc định tắt, BQL tự bật khi toà cần")
check(not fs["premium_checkin"]["on"] and "gói" in fs["premium_checkin"]["why"], "check-in khách (trả phí) tắt vì không thuộc Go Cơ sở")
check(all(fs[k]["group"] == "Go Nâng cao" and not fs[k]["on"] for k in ("pass_qr", "lift_code", "id_scan", "photo", "face", "room_booking")),
      "các tính năng Go Nâng cao mặc định tắt")
check(sb.plan_key({"plan": "co-ban"}) == "co-so" and sb.feature_state({"features": {"ad_booking": {"s1_enabled": False}}})["ads_selfbook"]["on"] is False,
      "đọc được tên gói, tên tính năng cũ")
a = sb.ads_config(b)
check(a["idle_ads_percent"] == 80 and a["idle_info_percent"] == 20 and a["max_spot_seconds"] == 15 and a["banner_height_percent"] == 12, "quảng cáo 80/20, spot 15 giây, banner 12%")
check(sb.ads_config({"ads": {"idle_ads_percent": 150, "banner_height_percent": 40}})["banner_height_percent"] == 15, "giới hạn cấu hình quảng cáo")
check(not fs["wifi_qr"]["on"] and "hạ tầng" in fs["wifi_qr"]["why"], "Wi-Fi QR tắt khi chưa khai Wi-Fi")
b2 = json.loads(json.dumps(b)); b2["plan"] = "nang-cao"
f2 = sb.feature_state(b2)
check(not f2["premium_checkin"]["on"] and "hạ tầng" in f2["premium_checkin"]["why"], "check-in cần kênh báo tin dù đã thuộc gói")
check(not f2["lift_code"]["on"] and "thang" in f2["lift_code"]["why"], "mã thang chỉ bật khi có API thang")
b2["infra"].update(notify=True, gate=True, elevator=True, id_reader=True)
f2 = sb.feature_state(b2)
check(f2["premium_checkin"]["on"] and f2["pass_qr"]["on"] and f2["lift_code"]["on"], "đủ hạ tầng → check-in, mã gặp mặt, mã thang bật")
check(not f2["id_scan"]["on"] and "pháp lý" in f2["id_scan"]["why"], "quét CCCD cần xác nhận pháp lý")
b2["features"]["premium_checkin"] = {"s1_enabled": False}
f2 = sb.feature_state(b2)
check(not f2["pass_qr"]["on"] and not f2["id_scan"]["on"], "tắt check-in thì mã gặp mặt, quét CCCD tắt theo")
b3 = json.loads(json.dumps(b)); b3["infra"]["desk"] = False
check(not sb.feature_state(b3)["delivery"]["on"], "giao hàng cần người trực sảnh")
b2["features"]["emergency"] = {"s1_enabled": False}
check(sb.feature_state(b2)["emergency"]["on"], "thông báo khẩn luôn bật (lõi, khoá)")

# --- gói dữ liệu kiosk
r = c.get("/api/public/sb/ocean-park/bundle?device=OP-01")
j = r.json
check(r.status_code == 200 and j["ok"] and j["screen"]["code"] == "OP-01", "bundle cho màn OP-01")
check(j["ads_config"]["idle_ads_percent"] == 80 and j["session"]["timeout_seconds"] == 30 and "u=" not in j["route_base"] and j["building"]["delivery_point"], "kiosk nhận cấu hình QC, phiên, điểm giao hàng")
check(j["features"]["ads_selfbook"] and j["partner_qr"] and "building=ocean-park" in j["partner_url"] and "screen=OP-01" in j["partner_url"], "QR đặt quảng cáo chọn sẵn toà nhà + màn")
check(isinstance(j["ads"], list) and len(j["faq"]) >= 5, "kèm quảng cáo và câu hỏi thường gặp")
check(any("thị thực" in x["a"] or "thi thuc" in " ".join(x["k"]) for x in j["faq"]), "lễ tân ảo biết các trung tâm thị thực")
check(all("verify" not in u for f in j["building"]["floors"] for u in f["units"]), "không lộ cờ nội bộ ra kiosk")
check("infra" not in j["building"] and "plan" not in j["building"], "không lộ gói, hạ tầng ra kiosk")
check(c.get("/api/public/sb/khong-co/bundle").status_code == 404, "toà nhà không tồn tại → 404")
check(c.get("/sb/kiosk/?b=ocean-park").status_code == 200, "trang kiosk SB")
check(sb.screen_building("OP-02") == "ocean-park" and sb.screen_building("OP-07") == "ocean-park" and sb.screen_building("CG-01") is None,
      "màn OP-02 (khai sẵn) và màn OP-xx mới ghép nối đều thuộc Ocean Park theo tiền tố mã")
j7 = c.get("/api/public/sb/ocean-park/bundle?device=OP-07").json
check(j7["screen"] == {"code": "OP-07"}, "bundle nhận màn OP-07 chưa khai chi tiết (để lấy quảng cáo đặt cho màn)")
check(c.get("/sb/admin/").status_code == 200, "trang quản trị SB")

# --- nhóm màn cho đối tác quảng cáo
g = {x["key"]: x for x in c.get("/api/public/sb/networks").json["groups"]}
check(g["building:ocean-park"]["codes"] == ["OP-01", "OP-02"] and "OP-01" in g["all"]["codes"] and "public:cau-giay" in g, "nhóm màn: từng toà, mọi toà, điểm công cộng, toàn hệ thống")
check(db.q("SELECT 1 FROM devices WHERE code='OP-01'", one=True) is not None, "tạo màn OP-01 trong danh sách màn hình")
check("OP-01" in sb.go_codes(), "đối tác Go! chọn được màn toà nhà")

# --- quản trị
r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
check(c.get("/api/admin/sb/ocean-park").status_code == 401, "quản trị cần đăng nhập")
a = c.get("/api/admin/sb/ocean-park", headers=H).json
check(a["role"] == "S0" and a["version"] == 1, "S0 xem cấu hình")
r = c.put("/api/admin/sb/ocean-park", headers=H, json={"version": 1, "wifi": {"ssid": "OceanPark-Guest", "password": "khach2026"}})
check(r.status_code == 200 and r.json["version"] == 2 and r.json["features"]["wifi_qr"]["on"], "khai Wi-Fi → Wi-Fi QR bật, phiên bản 2")
check(c.put("/api/admin/sb/ocean-park", headers=H, json={"version": 1, "intro": "x"}).status_code == 409, "chống ghi đè cấu hình cũ")
j = c.get("/api/public/sb/ocean-park/bundle").json
check(j["wifi"]["ssid"] == "OceanPark-Guest" and j["wifi"]["qr"] and "password" not in json.dumps(j["wifi"]), "kiosk nhận QR Wi-Fi, không lộ mật khẩu dạng chữ")
r = c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"assistant": {"s1_enabled": False}}})
check(r.status_code == 200 and not c.get("/api/public/sb/ocean-park/bundle").json["features"]["assistant"], "BQL tắt lễ tân ảo → kiosk ẩn")
c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"assistant": {"s1_enabled": True}}})
check(len(c.get("/api/admin/sb/ocean-park", headers=H).json["log"]) >= 3, "nhật ký thay đổi cấu hình")

# S1 (BQL): không được cấp tính năng ngoài gói
from auth import hash_password
db.ex("INSERT INTO users(username,password_hash,role,full_name,active,created_at) VALUES(?,?,?,?,1,?)",
      ("bql_op", hash_password("Bql@2026xx"), "S1", "BQL Ocean Park", int(time.time())))
r = c.post("/api/auth/login", json={"username": "bql_op", "password": "Bql@2026xx"})
H1 = {"Authorization": "Bearer " + r.json["token"]}
check(c.get("/api/admin/sb/ocean-park", headers=H1).json["role"] == "S1", "BQL đăng nhập với vai trò S1")
r = c.put("/api/admin/sb/ocean-park", headers=H1, json={"features": {"premium_checkin": {"s1_enabled": True, "entitled": True}}})
check(r.status_code == 403, "S1 không tự bật tính năng chưa được cấp")
r = c.put("/api/admin/sb/ocean-park", headers=H1, json={"plan": "nang-cao", "hotline": "024 0000 0000"})
check(r.status_code == 200 and sb.building("ocean-park")[0]["plan"] == "co-so" and sb.building("ocean-park")[0]["hotline"], "S1 sửa được hotline, không đổi được gói")
check(c.post("/api/admin/sb/events", headers=H1, json={"building": "*", "title": "x", "starts_at": int(time.time()) + 99}).status_code == 403,
      "chỉ S0 đăng sự kiện cho cả mạng")

# --- thông báo, sự kiện, báo khẩn
t = int(time.time())
check(c.post("/api/admin/sb/ocean-park/notices", headers=H1, json={"title": "Bảo trì thang số 3", "level": "warning"}).status_code == 200, "BQL đăng thông báo")
check(c.post("/api/admin/sb/events", headers=H, json={"building": "*", "title": "Hội chợ Cầu Giấy", "starts_at": t + 3600}).status_code == 200, "S0 đăng sự kiện toàn mạng")
check(c.post("/api/admin/sb/events", headers=H, json={"building": "ocean-park", "title": "Đã qua", "starts_at": t - 86400, "ends_at": t - 3600}).status_code == 200, "thêm sự kiện đã kết thúc")
j = c.get("/api/public/sb/ocean-park/bundle").json
check(j["notices"][0]["title"] == "Bảo trì thang số 3", "kiosk nhận thông báo")
check([e["title"] for e in j["events"]] == ["Hội chợ Cầu Giấy"] and j["events"][0]["source"] == "network", "kiosk nhận sự kiện sắp tới, bỏ sự kiện đã qua")
rev = j["rev"]
check(c.post("/api/admin/sb/ocean-park/emergency", headers=H1, json={"active": True, "title": "Sơ tán toàn bộ toà nhà"}).status_code == 200, "BQL phát báo khẩn")
j = c.get("/api/public/sb/ocean-park/bundle").json
check(j["emergency"]["title"] == "Sơ tán toàn bộ toà nhà" and j["rev"] != rev, "kiosk nhận báo khẩn, gói dữ liệu đổi phiên bản")
c.post("/api/admin/sb/ocean-park/emergency", headers=H1, json={"active": False})
check(c.get("/api/public/sb/ocean-park/bundle").json["emergency"] is None, "tắt báo khẩn")

# --- QR gửi đường đi sang điện thoại
r = c.get("/api/public/sb/ocean-park/route-qr?u=" + "Tổng công ty Hàng hải Việt Nam (VIMC)")
check(r.status_code == 200 and r.json["qr"] and "/sb/kiosk/?b=ocean-park&u=tong-cong-ty-hang-hai" in r.json["url"], "QR mở đường đi trên điện thoại")
check(c.get("/api/public/sb/ocean-park/route-qr?u=khong-co").status_code == 404, "QR đường đi chỉ cho đơn vị có trong danh bạ")

# --- luồng giao hàng (mặc định tắt → bật trong admin)
check(c.post("/api/public/sb/ocean-park/delivery", json={"receiver": "x"}).status_code in (403, 404), "chưa bật giao hàng thì kiosk không nhận đơn")
r = c.put("/api/admin/sb/ocean-park", headers=H, json={"features": {"delivery": {"s1_enabled": True}}})
check(r.status_code == 200 and c.get("/api/public/sb/ocean-park/bundle").json["features"]["delivery"], "BQL bật giao hàng → kiosk có luồng giao hàng")
D = {"receiver": "Tổng công ty Hàng hải Việt Nam (VIMC)", "shipper_name": "Nguyễn Văn A", "phone": "0912 345 678", "order_code": "SPX123"}
r = c.post("/api/public/sb/ocean-park/delivery", json=dict(D, phone=""))
check(r.status_code == 400 and "phone" in r.json["fields"] and "receiver" not in r.json["fields"], "thiếu SĐT → báo lỗi đúng ô")
r = c.post("/api/public/sb/ocean-park/delivery", json=dict(D, screen="OP-01"))
v = r.json
check(r.status_code == 200 and v["visit"]["code"].startswith("GH-") and len(v["visit"]["code"]) == 7 and v["visit"]["receiver_floor"] in ("16", "17", "18"), "tạo mã chờ GH-XXXX, nhận ra tầng người nhận")
check("345" not in v["visit"]["phone"][3:7] and v["visit"]["phone"].startswith("091") and v["delivery_point"], "che bớt SĐT trên kiosk, chỉ điểm để hàng")
vid, tok = v["visit"]["id"], v["token"]
check(c.get(f"/api/public/sb/ocean-park/delivery/{vid}?t=sai").status_code == 404, "xem trạng thái cần mã bí mật của phiên")
check(c.get(f"/api/public/sb/ocean-park/delivery/{vid}?t={tok}").json["visit"]["status"] == "waiting", "đang chờ người nhận")
db.ex("UPDATE sb_visits SET created_at=created_at-200 WHERE id=?", (vid,))
check(c.get(f"/api/public/sb/ocean-park/delivery/{vid}?t={tok}").json["visit"]["status"] == "escalated", "quá 3 phút → chuyển lễ tân")
dl = c.get("/api/admin/sb/ocean-park/deliveries", headers=H1).json["items"]
check(dl and dl[0]["phone"] == "0912345678" and dl[0]["status"] == "escalated", "lễ tân thấy lượt giao hàng đầy đủ")
check(c.post(f"/api/admin/sb/ocean-park/deliveries/{vid}", headers=H1, json={"status": "coming"}).status_code == 200, "lễ tân xác nhận thay người nhận")
check(c.get(f"/api/public/sb/ocean-park/delivery/{vid}?t={tok}").json["visit"]["status"] == "coming", "kiosk thấy người nhận đang xuống")
check(c.post("/api/public/sb/ocean-park/delivery", json=D).status_code == 200 and c.get("/api/admin/sb/ocean-park/deliveries").status_code == 401, "danh sách giao hàng cần đăng nhập")

# --- sự kiện từ xanh24.com (nguồn JSON)
sb._feed.update(at=time.time(), items=[sb._clean_event({"title": "Đêm nhạc Xanh24", "starts_at": t + 7200, "url": "javascript:x"}, "xanh24")])
os.environ["XANH24_SB_EVENTS_URL"] = "https://example.invalid/events.json"
ev = c.get("/api/public/sb/ocean-park/bundle").json["events"]
check(any(e["title"] == "Đêm nhạc Xanh24" and e["source"] == "xanh24" and e["url"] == "" for e in ev), "gộp sự kiện xanh24.com, bỏ link không an toàn")

# --- app Xanh24 Go! SB ghép nối và nhận trang kiosk toà nhà
key = ec.generate_private_key(ec.SECP256R1())
pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
p = c.post("/api/device/v1/pair/start", json={"public_key": pub, "app": "go-sb", "profile_hint": "sb"}).json
check(c.post("/api/admin/fleet/pair", headers=H, json={"code": p["code"], "device_code": "OP-01", "profile": "led"}).json.get("code") == "wrong_app",
      "app SB không ghép nhầm loại LED")
r = c.post("/api/admin/fleet/pair", headers=H, json={"code": p["code"], "device_code": "OP-01", "profile": "auto"})
check(r.status_code == 200 and db.q("SELECT profile FROM dv_devices WHERE uid=?", (r.json["uid"],), one=True)["profile"] == "sb", "ghép app SB vào màn OP-01, tự nhận loại SB")
uid = r.json["uid"]
def signed(path, data):
    body = json.dumps(data).encode(); ts = str(int(time.time())); nonce = secrets.token_urlsafe(18)
    sig = key.sign(device_v1.canonical("POST", path, ts, nonce, body), ec.ECDSA(hashes.SHA256()))
    return c.post(path, data=body, headers={"X-Device-Id": uid, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": base64.b64encode(sig).decode(), "Content-Type": "application/json"})
cfg = signed("/api/device/v1/config", {}).json["config"]
check(cfg["profile"] == "sb" and cfg["building"] == "ocean-park" and "/sb/kiosk/?b=ocean-park&device=OP-01" in cfg["kiosk_url"], "cấu hình app SB trỏ tới kiosk Ocean Park")
check(cfg["orientation"] == "portrait" and "building=ocean-park" in cfg["partner_url"], "màn dọc mặc định, QR đặt QC theo toà nhà")
check(cfg["rotation"] == 90 and "&o=portrait" in cfg["kiosk_url"], "màn dọc: app ép dọc, trang kiosk tự xoay nếu máy vẫn báo ngang")
# --- màn ngang: chọn ở Đội màn hình, app và trang kiosk nhận theo
check(c.put(f"/api/admin/fleet/{uid}", headers=H, json={"orient": "landscape"}).status_code == 200, "chọn màn ngang cho Ocean Park ở Đội màn hình")
cfg = signed("/api/device/v1/config", {}).json["config"]
check(cfg["orientation"] == "landscape" and "&o=landscape" in cfg["kiosk_url"], "app nhận màn ngang, không ép dọc")
check(c.get("/api/public/sb/ocean-park/bundle?device=OP-01").json["screen"]["orientation"] == "landscape", "trang kiosk nhận màn ngang")
page = c.get("/sb/kiosk/?b=ocean-park&device=OP-01&o=landscape").get_data(as_text=True)
check('classList.toggle("std"' in page and ".std .wf{" in page and "function fitSlide(" in page, "trang kiosk có bố cục ngang của toà nhà và chiếu trọn quảng cáo dọc")
c.put(f"/api/admin/fleet/{uid}", headers=H, json={"orient": ""})
check(signed("/api/device/v1/config", {}).json["config"]["orientation"] == "portrait", "bỏ chọn thì về màn dọc theo hồ sơ")
db.ex("INSERT INTO ads(title,media_type,media_url,status,target_devices,target_wards,duration_sec,priority) VALUES(?,?,?,?,?,?,?,?)", ("QC chung", "image", "/x.png", "published", "[]", "[]", 10, 0))
db.ex("INSERT INTO ads(title,media_type,media_url,status,target_devices,target_wards,duration_sec,priority) VALUES(?,?,?,?,?,?,?,?)", ("QC Ocean Park", "image", "/y.png", "published", '["OP-01"]', "[]", 10, 0))
titles = [a["title"] for a in c.get("/api/public/sb/ocean-park/bundle?device=OP-01").json["ads"]]
check("QC Ocean Park" in titles and "QC chung" not in titles, "màn toà nhà chỉ phát quảng cáo đặt cho đúng màn, không phát QC chung của kiosk công cộng")
mai = c.get("/api/public/sb/ocean-park/bundle?device=OP-01").json["mai"]
check(mai["video_intro"] == "/sb/media/mai-intro.mp4" and mai["poster"].endswith(".jpg"), "lễ tân ảo có video chào của Mai")
check(mai["video_loop"] == "" or os.path.isfile(os.path.join(sb.MAI_MEDIA, "mai-loop.mp4")), "video lặp chưa có thì để trống (giữ khung hình cuối)")
check(mai["video_go"] == "/assets/home/hero-mai-9x16.mp4" and c.get(mai["video_go"]).status_code == 200, "màn chờ có video dọc Mai giới thiệu Xanh24 Go!")
rv = c.get("/sb/media/mai-intro.mp4", headers={"Range": "bytes=0-99"})
check(rv.status_code == 206 and len(rv.data) == 100 and rv.headers.get("Content-Type", "").startswith("video/mp4"), "video Mai phục vụ được theo Range")
check(c.get("/sb/media/../kiosk.html").status_code == 404, "không đọc được tệp ngoài thư mục media")
check(device_v1.APPS["go-sb"] == "Xanh24 Go! SB", "bản phát hành Xanh24 Go! SB có trên trang tải")

print(f"OK {ok} kiểm tra")
