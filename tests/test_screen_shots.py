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

# Trang kiosk (app cũ) gửi dòng chẩn đoán thẳng lên máy chủ
r = c.post("/api/public/sb/ocean-park/diag", json={"device": "OP-01", "type": "ad_fail", "message": "QC 5 lỗi"})
check(r.status_code == 200, "nhận dòng chẩn đoán từ trang kiosk")
with app.app_context():
    lg = db.q("SELECT type, message FROM dv_logs WHERE type='page.ad_fail'", one=True)
check(lg and lg["message"] == "QC 5 lỗi", "chẩn đoán ghi vào nhật ký màn")
check(c.post("/api/public/sb/ocean-park/diag", json={"device": "HK-99", "type": "x", "message": "y"}).status_code == 404, "màn không thuộc toà nhà bị từ chối")
for _ in range(31):
    last = c.post("/api/public/sb/ocean-park/diag", json={"device": "OP-01", "type": "ad_fail", "message": "z"})
check(last.status_code == 429, "giới hạn 30 dòng/giờ/màn")

# Ảnh nhiều chi tiết (base64 > 64 KB): trước đây bị 401 "quá lớn" ở bước kiểm chữ ký
import random
rnd = random.Random(3); big = Image.new("RGB", (405, 720)); px = big.load()
for y in range(720):
    for x in range(405):
        px[x, y] = (rnd.randint(0, 255), rnd.randint(0, 255), rnd.randint(0, 255))
bb = io.BytesIO(); big.save(bb, "JPEG", quality=60); bigb = bb.getvalue()
check(64 * 1024 < len(base64.b64encode(bigb)) < 560 * 1024, "ảnh thử lớn hơn 64 KB khi mã hoá")
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(bigb).decode(), "requested": True})
check(r.status_code == 200, "nhận ảnh chụp nhiều chi tiết (> 64 KB) có chữ ký")
check(signed("/api/device/v1/heartbeat", {"pad": "x" * 70000}).status_code == 401, "yêu cầu khác vẫn giới hạn 64 KB")

# Ảnh nằm ngang do trang tự xoay 90° trên màn dọc → máy chủ xoay lại đúng chiều
def land(w=720, h=405):
    im = Image.new("RGB", (w, h), (0, 0, 0)); im.paste((255, 255, 255), (w - 60, 0, w, h))  # CSS rotate(90deg) đưa đỉnh nội dung sang mép phải cửa sổ
    b = io.BytesIO(); im.save(b, "JPEG", quality=80); return b.getvalue()
def stored(rel):
    return Image.open(os.path.join(tmp, "shots", *rel.split("/")))
screen_shots._last.clear()
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(land()).decode(), "requested": True, "rot": 90})
im = stored(r.json["path"])
check(im.size[0] < im.size[1], "ảnh có rot=90 được xoay thành ảnh dọc")
check(sum(im.crop((0, 0, im.size[0], 40)).convert("L").get_flattened_data()) / (im.size[0] * 40) > 200, "đỉnh nội dung nằm trên cùng sau khi xoay")
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(land()).decode(), "requested": True})
check(stored(r.json["path"]).size[0] < stored(r.json["path"]).size[1], "app cũ không gửi rot: màn dọc + ảnh ngang → tự xoay theo cấu hình màn")
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(land()).decode(), "requested": True, "rot": 0})
check(stored(r.json["path"]).size[0] < stored(r.json["path"]).size[1], "rot=0 mâu thuẫn (màn dọc, ảnh ngang): vẫn xoay theo cấu hình màn")
tall = io.BytesIO(); Image.new("RGB", (405, 720), (30, 90, 60)).save(tall, "JPEG", quality=95)
tall = tall.getvalue() + b"\0" * 600
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(tall).decode(), "requested": True, "rot": 90})
check(stored(r.json["path"]).size == (405, 720), "ảnh đã dọc thì không xoay thêm dù app báo rot=90")
# Màn chuyển sang chiều ngang: ảnh ngang giữ nguyên, khung xem báo đúng chiều
h = screen_shots.view_hint("OP-01", "2026-12-18")
check(h == {"orient": "portrait", "fix_rot": 90}, "màn dọc: ảnh cũ nằm nghiêng được xoay khi xem")
check(screen_shots.view_hint("OP-01", "2027-01-05")["fix_rot"] == 0, "ảnh mới không xoay lúc xem nữa")
old_cfg = db.q("SELECT config FROM devices WHERE code='OP-01'", one=True)["config"]
db.ex("UPDATE devices SET config=? WHERE code='OP-01'", (json.dumps({"orient": "landscape"}),))
r = signed("/api/device/v1/shot", {"jpeg": base64.b64encode(land()).decode(), "requested": True, "rot": 0})
check(stored(r.json["path"]).size[0] > stored(r.json["path"]).size[1], "màn ngang, rot=0: giữ nguyên ảnh")
check(screen_shots.view_hint("OP-01", "2026-12-18") == {"orient": "landscape", "fix_rot": 0}, "màn ngang: khung ngang, không xoay")
check(c.get("/api/admin/shots?device=OP-01", headers=H).json["orient"] == "landscape", "API trả chiều màn cho trang quản trị")
db.ex("UPDATE devices SET config=? WHERE code='OP-01'", (old_cfg,))

# Bằng chứng phát: gắn đúng quảng cáo, tách khỏi ảnh giám sát
check(cfg.get("proof_every_sec") == 3600 or signed("/api/device/v1/config", {}).json["config"]["proof_every_sec"] == 3600, "mặc định bằng chứng: mỗi quảng cáo 1 ảnh/giờ")
r = signed("/api/device/v1/shot", {"jpeg": jpg, "ad_id": ad, "proof": True})
check(r.status_code == 200 and r.json["path"].endswith(f"-{ad}-p.jpg"), "ảnh bằng chứng có đuôi -p")
check(signed("/api/device/v1/shot", {"jpeg": jpg, "ad_id": ad, "proof": True}).status_code == 429, "bằng chứng gửi quá dày bị chặn")
screen_shots._last_proof.clear()
r = signed("/api/device/v1/shot", {"jpeg": jpg, "ad_id": 0, "proof": True})
check(r.status_code in (200, 429) and not (r.json.get("path") or "").endswith("-p.jpg"), "không có quảng cáo thì không tính là bằng chứng")
d = c.get("/api/admin/shots?device=OP-01", headers=H).json
pr = [x for x in d["items"] if x["proof"]]
check(len(pr) == 1 and pr[0]["ad_id"] == ad and d["proof_min"] == 60, "quản trị thấy ảnh bằng chứng tách riêng")
from datetime import date, timedelta as _td
cs = screen_shots.campaign_shots(["OP-01"], [ad], date.today() - _td(days=1), date.today() + _td(days=1))
check(len(cs) == 1 and cs[0]["ad_id"] == ad, "báo cáo đối tác chỉ lấy ảnh bằng chứng, không lấy ảnh giám sát")
r = c.put("/api/admin/shots/interval", headers=H, json={"proof_minutes": 30}).json
check(r["proof_minutes"] == 30 and signed("/api/device/v1/config", {}).json["config"]["proof_every_sec"] == 1800, "đổi khoảng bằng chứng")
check(c.put("/api/admin/shots/interval", headers=H, json={}).status_code == 400, "thiếu số phút bị từ chối")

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
