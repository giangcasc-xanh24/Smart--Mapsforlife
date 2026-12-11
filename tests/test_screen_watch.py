"""Giám sát màn từ ảnh chụp: màn đen, trắng xoá, đứng hình, mất kết nối, cảnh báo Telegram."""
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
import device_v1, screen_shots, screen_watch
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

def jpeg(color=None, noise=0, seed=0):
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", (405, 720), color or (20, 60, 120))
    if noise:
        px = im.load()
        for y in range(0, 720, 8):
            for x in range(0, 405, 8):
                v = rnd.randint(0, 255)
                for dy in range(8):
                    for dx in range(8):
                        if x + dx < 405 and y + dy < 720:
                            px[x + dx, y + dy] = (v, 255 - v, (v * 3) % 255)
    b = io.BytesIO(); im.save(b, "JPEG", quality=80); return b.getvalue()

check(screen_watch.analyze(jpeg((2, 2, 2)))["verdict"] == "black", "nhận ra màn đen")
check(screen_watch.analyze(jpeg((252, 252, 252)))["verdict"] == "blank", "nhận ra màn trắng xoá")
check(screen_watch.analyze(jpeg((90, 30, 160)))["verdict"] == "flat", "nhận ra màn một màu")
check(screen_watch.analyze(jpeg(noise=1, seed=1))["verdict"] == "ok", "ảnh có nội dung là bình thường")
check(screen_watch.analyze(b"not a jpeg") is None, "ảnh hỏng không làm lỗi")

sent = []
screen_watch.alert = lambda code, text, jpeg=None, chats=None: sent.append((code, text, bool(jpeg))) or 1
def shot(data, ad=0):
    screen_shots._last.clear()
    return signed("/api/device/v1/shot", {"at": int(time.time()), "ad_id": ad, "jpeg": base64.b64encode(data).decode(), "requested": True})

check(shot(jpeg(noise=1, seed=1)).status_code == 200 and not sent, "ảnh bình thường: không cảnh báo")
shot(jpeg((2, 2, 2)))
check(len(sent) == 1 and "đen" in sent[0][1] and sent[0][2], "màn đen: cảnh báo kèm ảnh")
shot(jpeg((2, 2, 2)))
check(len(sent) == 1, "cùng sự cố không báo lặp")
shot(jpeg(noise=1, seed=2))
check(len(sent) == 2 and "bình thường" in sent[1][1], "hết sự cố: báo đã bình thường")
with app.app_context():
    db.ex("INSERT INTO ads(title,media_type,media_url,status,created_at,updated_at) VALUES('v','video','/media/x.mp4','published',0,0)")
    vid = db.q("SELECT id FROM ads WHERE title='v'", one=True)["id"]
shot(jpeg((2, 2, 2)), vid)
check(len(sent) == 2, "đang phát video: 1 ảnh đen (có thể cảnh đen trong video) chưa báo")
shot(jpeg((2, 2, 2)), vid)
check(len(sent) == 3 and "đen" in sent[2][1], "đang phát video: 2 ảnh đen liên tiếp → báo màn đen")
for s_ in range(3):
    shot(jpeg(noise=1, seed=7))
check(len(sent) == 5 and "bình thường" in sent[3][1] and "đứng hình" in sent[4][1], "hết đen báo bình thường; 3 ảnh giống hệt liên tiếp: cảnh báo đứng hình")
shot(jpeg(noise=1, seed=8))
check(len(sent) == 6 and "bình thường" in sent[5][1], "hình chạy lại: báo bình thường")
# Vùng quảng cáo đen, chỉ còn thanh logo/QR sáng ở mép (như ảnh OP-01 9:19): vẫn là màn đen
im = Image.new("RGB", (720, 405), (0, 0, 0)); im.paste((240, 120, 40), (0, 0, 40, 405)); im.paste((255, 255, 255), (680, 0, 720, 405))
b = io.BytesIO(); im.save(b, "JPEG", quality=80)
a_ = screen_watch.analyze(b.getvalue())
check(a_["verdict"] == "black" and a_["std"] > 6, "ảnh đen phần lớn (còn thanh sáng ở mép) vẫn là màn đen")
check(screen_watch.analyze(jpeg((40, 25, 15)))["verdict"] != "black", "nền tối nhưng có màu (cảnh quảng cáo tối) không tính là đen")
sent_before = len(sent)
# Ảnh giống hệt nhưng app vẫn ghi lượt phát nhiều quảng cáo (quảng cáo ảnh tĩnh lặp lại): không phải đứng hình
with app.app_context():
    tnow = int(time.time())
    for i, ad_ in enumerate((101, 102)):
        db.ex("INSERT INTO dv_plays(device_uid,event_id,device_code,ad_id,started_at,duration_ms,offline,received_at) VALUES(?,?,?,?,?,?,?,?)",
              ("u", f"e{i}", "OP-01", ad_, tnow - 60, 10000, 0, tnow))
for s_ in range(3):
    shot(jpeg(noise=1, seed=9))
check(len(sent) == sent_before, "ảnh giống nhau nhưng app vẫn phát đủ quảng cáo: không báo đứng hình")
with app.app_context():
    db.ex("DELETE FROM dv_plays WHERE event_id IN ('e0','e1')")
shot(jpeg(noise=1, seed=10))
sent_before = len(sent)
d = c.get("/api/admin/shots?device=OP-01", headers=H).json
check(d["items"] and all(i["check"] in ("ok", "black", "frozen") for i in d["items"] if i["check"]) and any(i["check"] for i in d["items"]), "quản trị thấy kết quả kiểm tra từng ảnh")

with app.app_context():
    db.ex("UPDATE dv_devices SET last_seen=? WHERE device_code='OP-01'", (int(time.time()) - 3600,))
    screen_watch.sweep(force=True)
check(len(sent) == 7 and "Mất kết nối" in sent[6][1], "màn mất tín hiệu quá 10 phút: cảnh báo mất kết nối")
with app.app_context():
    screen_watch.sweep(force=True)
check(len(sent) == 7, "mất kết nối không báo lặp")
d = c.get("/api/admin/shots?device=OP-01", headers=H).json
check(d["issues"].get("net", {}).get("kind") == "offline", "trang quản trị hiện sự cố đang có")
signed("/api/device/v1/heartbeat", {})
with app.app_context():
    screen_watch.sweep(force=True)
check(len(sent) == 8 and "bình thường" in sent[7][1], "có tín hiệu lại: báo bình thường")
with app.app_context():
    logs = [r["type"] for r in db.q("SELECT type FROM dv_logs ORDER BY id")]
check("watch.black" in logs and "watch.offline" in logs and "watch.ok" in logs, "sự cố ghi vào nhật ký màn")

os.environ.pop("CRON_SECRET", None); os.environ["CRON_SECRET"] = "s3cret"
check(c.get("/api/public/screens/cron").status_code == 401, "cron cần khoá")
check(c.get("/api/public/screens/cron", headers={"Authorization": "Bearer s3cret"}).json["ok"], "cron kiểm tra mất kết nối")

check(c.put("/api/admin/watch/config", headers=H, json={"chats": "abc"}).status_code == 400, "chặn mã chat sai")
check(c.put("/api/admin/watch/config", headers=H, json={"chats": "123456, -1001234"}).json["chats"] == "123456,-1001234", "lưu chat nhận cảnh báo")
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
check(c.post("/api/admin/watch/test", headers=H).status_code == 400, "chưa có token bot: báo rõ")
check(c.get("/api/admin/watch/config").status_code == 401, "cấu hình cần đăng nhập")
check(c.get("/api/admin/watch/chats", headers=H).status_code == 400, "Tìm nhóm: chưa có token thì báo rõ")
os.environ["TELEGRAM_BOT_TOKEN"] = "1:x"
UPD = [{"update_id": 1, "my_chat_member": {"chat": {"id": -4812345678, "title": "Giám sát màn hình", "type": "group"}, "new_chat_member": {"status": "member"}}},
       {"update_id": 2, "message": {"chat": {"id": 2134654646, "first_name": "Giang", "type": "private"}, "text": "Start"}}]
def fake_tg(tok, method, payload):
    return {"ok": True, "result": {"username": "x24_watch_bot"}} if method == "getMe" else {"ok": True, "result": UPD}
screen_watch._tg = fake_tg
r = c.get("/api/admin/watch/chats", headers=H).json
check(r["bot"] == "x24_watch_bot" and r["items"][0]["id"] == "-4812345678" and r["items"][0]["title"] == "Giám sát màn hình", "Tìm nhóm: liệt kê nhóm bot đã được thêm vào (nhóm lên đầu)")
check(any(x["id"] == "2134654646" for x in r["items"]), "Tìm nhóm: cả chat cá nhân")
UPD = []
check(c.get("/api/admin/watch/chats", headers=H).json["items"][0]["id"] == "-4812345678", "nhớ nhóm đã thấy sau khi Telegram xoá tin cũ (24 giờ)")
UPD = [{"update_id": 3, "my_chat_member": {"chat": {"id": -4812345678, "title": "Giám sát màn hình", "type": "group"}, "new_chat_member": {"status": "left"}}}]
check(all(x["id"] != "-4812345678" for x in c.get("/api/admin/watch/chats", headers=H).json["items"]), "bot bị xoá khỏi nhóm: ẩn nhóm đó")
print("OK", ok, "checks")
