"""Ảnh chụp màn hình từ app: nhận ảnh có chữ ký, lưu theo màn/ngày, quản trị xem ảnh, "Chụp ngay" qua heartbeat, cấu hình khoảng chụp."""
import base64, io, json, os, secrets, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_DEVICE_V1"] = "1"
os.environ["XANH24_SB"] = "1"
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import device_v1, screen_shots
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
key = ec.generate_private_key(ec.SECP256R1())
pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
p = c.post("/api/device/v1/pair/start", json={"public_key": pub, "app": "go-sb", "profile_hint": "sb"}).json
uid = c.post("/api/admin/fleet/pair", headers=H, json={"code": p["code"], "device_code": "OP-01", "profile": "auto"}).json["uid"]
def signed(path, data):
    body = json.dumps(data).encode(); ts = str(int(time.time())); nonce = secrets.token_urlsafe(18)
    sig = key.sign(device_v1.canonical("POST", path, ts, nonce, body), ec.ECDSA(hashes.SHA256()))
    return c.post(path, data=body, headers={"X-Device-Id": uid, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": base64.b64encode(sig).decode(), "Content-Type": "application/json"})

cfg = signed("/api/device/v1/config", {}).json["config"]
check(cfg["shot_interval_sec"] == 1800, "mặc định tự chụp mỗi 30 phút")
buf = io.BytesIO(); Image.new("RGB", (405, 720), (20, 60, 120)).save(buf, "JPEG", quality=70)
jpg = base64.b64encode(buf.getvalue()).decode()
with app.app_context():
    ad = db.q("SELECT id FROM ads ORDER BY id LIMIT 1", one=True)["id"]
r = signed("/api/device/v1/shot", {"at": int(time.time()), "ad_id": ad, "jpeg": jpg})
check(r.status_code == 200 and r.json["path"].startswith("OP-01/"), "nhận ảnh có chữ ký, lưu theo màn/ngày")
check(signed("/api/device/v1/shot", {"jpeg": jpg}).status_code == 429, "chặn gửi ảnh quá dày")
check(signed("/api/device/v1/shot", {"jpeg": base64.b64encode(b"x" * 2000).decode(), "requested": True}).status_code == 400, "chỉ nhận JPEG")
check(c.post("/api/device/v1/shot", json={"jpeg": jpg}).status_code == 401, "ảnh không chữ ký bị từ chối")

check(c.get("/api/admin/shots?device=OP-01").status_code == 401, "xem ảnh cần đăng nhập")
d = c.get("/api/admin/shots?device=OP-01", headers=H).json
check(len(d["days"]) == 1 and len(d["items"]) == 1 and d["items"][0]["ad_id"] == ad and d["items"][0]["ad_title"], "quản trị thấy ảnh kèm quảng cáo đang phát")
u = d["items"][0]["url"]
img = c.get(u)
check(img.status_code == 200 and img.data[:2] == b"\xff\xd8", "link ảnh ký có hạn mở được")
check(c.get(u.split("&sig=")[0] + "&sig=sai").status_code == 403, "link sửa chữ ký bị chặn")

check(signed("/api/device/v1/heartbeat", {"app_version": "0.2.0"}).json["commands"] == [], "chưa có lệnh")
check(c.post("/api/admin/shots/request", headers=H, json={"device": "OP-01"}).status_code == 200, "quản trị bấm Chụp ngay")
check(signed("/api/device/v1/heartbeat", {}).json["commands"] == [{"type": "shot"}], "app nhận lệnh chụp ở heartbeat")
check(signed("/api/device/v1/heartbeat", {}).json["commands"] == [], "lệnh chỉ giao một lần")
check(signed("/api/device/v1/shot", {"jpeg": jpg, "requested": True}).status_code == 200, "ảnh theo yêu cầu không bị giới hạn khoảng cách")
check(c.post("/api/admin/shots/request", headers=H, json={"device": "HK-99"}).status_code == 404, "màn chưa ghép app thì báo lỗi")

check(c.put("/api/admin/shots/interval", headers=H, json={"minutes": 2}).json["minutes"] == 5, "khoảng chụp tối thiểu 5 phút")
check(signed("/api/device/v1/config", {}).json["config"]["shot_interval_sec"] == 300, "app nhận khoảng chụp mới")
c.put("/api/admin/shots/interval", headers=H, json={"minutes": 0})
check(signed("/api/device/v1/config", {}).json["config"]["shot_interval_sec"] == 0, "tắt tự chụp")

old = os.path.join(tmp, "shots", "OP-01", "2020-01-01"); os.makedirs(old)
open(os.path.join(old, "101010-0.jpg"), "wb").write(buf.getvalue())
screen_shots._last.clear()
signed("/api/device/v1/shot", {"jpeg": jpg})
check(not os.path.exists(old), f"dọn ảnh cũ hơn {screen_shots.SHOT_KEEP_DAYS} ngày")

# Supabase: tải lên đúng bucket/đường dẫn, xem ảnh bằng link ký
calls = []
def fake(method, path, payload=None, raw=None, ctype="application/json"):
    calls.append((method, path, payload, ctype))
    if path.startswith("object/list/"):
        return [{"name": "2026-12-09", "id": None}] if payload["prefix"].count("/") == 2 else [{"name": "093000-0.jpg", "id": "x"}]
    if path.startswith("object/sign/"):
        return [{"path": pth, "signedURL": "/object/sign/b/" + pth + "?token=t"} for pth in payload["paths"]]
    return {}
screen_shots._sb = fake
os.environ["SUPABASE_URL"] = "https://x.supabase.co"; os.environ["SUPABASE_SERVICE_KEY"] = "k"
screen_shots._last.clear()
r = signed("/api/device/v1/shot", {"jpeg": jpg})
up = [x for x in calls if x[0] == "POST" and x[1].startswith("object/kiosk-releases/shots/OP-01/")]
check(r.status_code == 200 and up and up[0][3] == "image/jpeg", "lưu lên Supabase: bucket riêng tư, thư mục shots/<màn>/<ngày>")
d = c.get("/api/admin/shots?device=OP-01", headers=H).json
check(d["days"] == ["2026-12-09"] and d["items"][0]["url"].startswith("https://x.supabase.co/storage/v1/object/sign/"), "xem ảnh trên Supabase bằng link ký")
print(f"OK {ok} checks")
