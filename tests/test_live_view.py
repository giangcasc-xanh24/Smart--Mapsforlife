"""Xem trực tiếp: màn chỉ gửi ảnh khi có người xem, app cũ, giới hạn bộ nhớ, dọn mỗi ngày."""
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
import device_v1, live_view, screen_shots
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

def hb(live=1, ver="0.3.1"):
    return signed("/api/device/v1/heartbeat", {"app_version": ver, "live": live}).json
def jpeg(w=270, h=480, color=(20, 60, 120)):
    b = io.BytesIO(); Image.new("RGB", (w, h), color).save(b, "JPEG", quality=70); return b.getvalue()
def b64(b): return base64.b64encode(b).decode()
def view(**kw):
    return c.post("/api/admin/live", headers=H, json=kw)
def item(**kw):
    return next(x for x in view(**kw).json["items"] if x["code"] == "OP-01")
def push(**kw):
    return signed("/api/device/v1/live", kw)
def in_app(fn):
    with app.app_context():
        return fn()
clock = [int(time.time())]
live_view.now = lambda: clock[0]

check(c.post("/api/admin/live", json={}).status_code == 401, "xem trực tiếp cần đăng nhập")
check(c.post("/api/device/v1/live", json={"jpeg": b64(jpeg())}).status_code == 401, "ảnh không chữ ký bị từ chối")
check(hb()["live"] is None, "không ai xem: heartbeat không xin ảnh")
r = push(jpeg=b64(jpeg()))
check(r.json["live"] is None and not os.path.exists(os.path.join(tmp, "shots", "_live")), "không ai xem: ảnh gửi tới không được lưu, app được báo dừng")

it = item(first=True)
check(it["online"] and it["mode"] == "live" and it["n"] == 0 and it["url"] is None and it["orient"] == "portrait", "mở trang: thấy màn đang chạy, chưa có ảnh")
p = hb()["live"]
check(p == live_view.GRID, "có người xem: heartbeat bảo app gửi ảnh nhỏ mỗi 5 giây")
r = push(jpeg=b64(jpeg()), ad_id=0, rot=0)
check(r.json["live"]["every_ms"] == 5000, "nhận ảnh, trả nhịp kế tiếp")
it = item()
img = c.get(it["url"])
check(it["n"] > 0 and img.status_code == 200 and img.data == jpeg(), "trang nhận link ảnh mới")
check(c.get(it["url"].replace("sig=", "sig=0")).status_code == 403, "link sửa chữ ký bị chặn")
check(item(have={"OP-01": it["n"]})["url"] is None, "ảnh chưa đổi thì không gửi lại link")

clock[0] += 5
check(push(same=True).json["live"] and item()["at"] == clock[0] and item()["n"] == it["n"], "màn không đổi: chỉ cập nhật giờ, không tốn ảnh")
item(focus="OP-01")
check(push(jpeg=b64(jpeg(color=(9, 9, 9)))).json["live"] == live_view.FOCUS, "phóng to một màn: ảnh lớn hơn, 2 giây một lần")
clock[0] += 16
item()
check(push(same=True).json["live"] == live_view.GRID, "đóng phóng to: về nhịp thường")

big = io.BytesIO(); Image.effect_noise((450, 800), 90).convert("RGB").save(big, "JPEG", quality=65)
check(len(b64(big.getvalue())) > 64 * 1024 and push(jpeg=b64(big.getvalue())).status_code == 200, "ảnh phóng to > 64 KB vẫn nhận")
check(push(jpeg=b64(b"x" * 2000)).status_code == 400, "chỉ nhận JPEG")
push(jpeg=b64(jpeg(480, 270)), rot=90)
check(item()["rot"] == 90, "màn dọc gửi ảnh nằm ngang: trang được báo góc để xoay lại")

for i in range(live_view.SLOTS + 5):
    push(jpeg=b64(jpeg(color=(i, 0, 0))))
files = os.listdir(os.path.join(tmp, "shots", "_live", "OP-01"))
check(len(files) == live_view.SLOTS, "ghi đè vòng tròn: bộ nhớ mỗi màn có giới hạn")
check(c.get("/api/admin/shots?device=OP-01", headers=H).json["items"] == [], "không lẫn vào Ảnh chụp màn hình")

clock[0] += live_view.LEASE_SEC + 1
check(push(same=True).json["live"] is None and hb()["live"] is None, "đóng trang: màn ngừng gửi")

# App cũ: mỗi heartbeat xin một ảnh qua lệnh "Chụp ngay"
check(hb(0, "0.3.0")["commands"] == [], "app cũ, không ai xem: không xin ảnh")
check(item()["mode"] == "slow", "app cũ được đánh dấu cập nhật chậm")
h = hb(0, "0.3.0")
check(h["commands"] == [{"type": "shot"}] and h["live"] is None, "app cũ, có người xem: xin một ảnh")
n = item()["n"]
r = signed("/api/device/v1/shot", {"jpeg": b64(jpeg()), "requested": True})
check(r.status_code == 200 and item()["n"] == n + 1 and c.get("/api/admin/shots?device=OP-01", headers=H).json["items"] == [], "ảnh app cũ vào trang xem trực tiếp, không vào lịch sử")
c.post("/api/admin/shots/request", headers=H, json={"device": "OP-01"})
check(hb(0, "0.3.0")["commands"] == [{"type": "shot"}], "Chụp ngay vẫn được giao")
signed("/api/device/v1/shot", {"jpeg": b64(jpeg()), "requested": True})
check(len(c.get("/api/admin/shots?device=OP-01", headers=H).json["items"]) == 1, "ảnh Chụp ngay vẫn lưu vào lịch sử")

# Dọn mỗi ngày
in_app(lambda: db.ex("DELETE FROM settings WHERE key='live_purged'"))
check(in_app(live_view.purge) == 0 and os.path.isdir(os.path.join(tmp, "shots", "_live", "OP-01")), "màn đang được xem: chưa dọn")
clock[0] += live_view.BUSY_SEC + 1
check(in_app(live_view.purge) == 1 and not os.path.exists(os.path.join(tmp, "shots", "_live", "OP-01")), "mỗi ngày xoá sạch ảnh xem trực tiếp")
check(item()["n"] == 0 and push(same=True).json.get("resend"), "sau khi dọn, app được yêu cầu gửi lại ảnh")
push(jpeg=b64(jpeg())); clock[0] += live_view.BUSY_SEC + 1
check(in_app(live_view.purge) == 0, "mỗi ngày chỉ dọn một lần")
check(len(c.get("/api/admin/shots?device=OP-01", headers=H).json["items"]) == 1, "dọn không đụng tới ảnh đã lưu")

# Supabase: đúng đường dẫn, ký một lần cho mọi màn, xoá đúng thư mục
calls = []
def fake(method, path, payload=None, raw=None, ctype="application/json"):
    calls.append((method, path, payload))
    if path.startswith("object/list/"):
        return [{"name": "OP-01", "id": None}]
    if path.startswith("object/sign/"):
        return [{"path": x, "signedURL": "/object/sign/b/" + x + "?token=t"} for x in payload["paths"]]
    return {}
screen_shots._sb = fake
os.environ["SUPABASE_URL"] = "https://x.supabase.co"; os.environ["SUPABASE_SERVICE_KEY"] = "k"
view(); push(jpeg=b64(jpeg()))
u = item()["url"]
check(any(x[1].startswith("object/kiosk-releases/shots/_live/OP-01/") for x in calls) and u.startswith("https://x.supabase.co/storage/v1/object/sign/") and "&v=" in u, "Supabase: lưu bucket riêng tư, xem bằng link ký")
in_app(lambda: db.ex("DELETE FROM settings WHERE key='live_purged'")); clock[0] += live_view.BUSY_SEC + 1
in_app(live_view.purge)
d = [x for x in calls if x[0] == "DELETE"]
check(len(d) == 1 and all(x.startswith("shots/_live/OP-01/") for x in d[0][2]["prefixes"]), "Supabase: chỉ xoá ảnh xem trực tiếp")
print(f"OK {ok} checks")
