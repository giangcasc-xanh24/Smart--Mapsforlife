"""Thông báo có tin nhắn (server/x24_push.py + /api/public/care/unread, /push): mã hoá đúng chuẩn, đúng người nhận, không lộ nội dung, tự dọn máy hỏng."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GUEST": "1", "XANH24_CARE": "1",
                   "GO_MAIL_MODE": "outbox", "CRON_SECRET": "s" * 32, "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "XANH24_PUSH"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_care as K
import x24_guest as G
import x24_push as X

app = create_app(); c = app.test_client(); G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def key_of(b64priv):
    return ec.derive_private_key(int.from_bytes(X.unb64(b64priv), "big"), ec.SECP256R1())
def decrypt(body, priv, auth):
    salt, me, ct = body[:16], body[21:21 + body[20]], body[21 + body[20]:]
    shared = priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), me))
    ikm = X._hkdf(X.unb64(auth), shared, b"WebPush: info\0" + X._point(priv.public_key()) + me, 32)
    out = AESGCM(X._hkdf(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)).decrypt(X._hkdf(salt, ikm, b"Content-Encoding: nonce\0", 12), ct, None)
    return out[:-1]

print("1. Mã hoá")
UA, AUTH = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "BTBZMqHH6r4Tts7J_aSIgg"
got = X.b64(X.encrypt(b"When I grow up, I want to be a watermelon", UA, AUTH, X.unb64("DGv6ra1nlYgDCS1FRnbzlw"), key_of("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")))
check(got == "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN",
      "khớp từng byte với ví dụ của RFC 8291")
check(decrypt(X.unb64(got), key_of("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"), AUTH) == b"When I grow up, I want to be a watermelon", "máy nhận giải mã được")
pub = X.public_key(); X._KEY.clear()
check(X.public_key() == pub and len(X.unb64(pub)) == 65, "khoá VAPID không đổi giữa các máy chủ")
t = X._auth("https://fcm.googleapis.com/fcm/send/abc"); tok = t.split("t=")[1].split(",")[0]
d = jwt.decode(tok, ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), X.unb64(pub)), algorithms=["ES256"], audience="https://fcm.googleapis.com")
check(d["sub"] == "https://www.xanh24.com" and 43000 < d["exp"] - db.now() <= 65000 and t.endswith(pub), "chữ ký VAPID hợp lệ, hạn dưới 1 ngày")
check(X._auth("https://fcm.googleapis.com/fcm/send/khac") == t, "dùng lại mã đã ký")

def reg(name, phone, full):
    j = c.post("/api/cms/register", json={"username": name, "phone": phone, "email": name + "@example.com", "password": "Matkhau2026"}).get_json()
    db.ex("UPDATE cms_accounts SET full_name=? WHERE username=?", (full, name))
    return j["token"], db.q("SELECT id FROM cms_accounts WHERE username=?", (name,), one=True)["id"]
def call(tok, path, body=None):
    r = c.open("/api/public/care" + path, method="GET" if body is None else "POST", json=body, headers={"Authorization": "Bearer " + tok} if tok else {})
    return r.status_code, r.get_json()
lan, lan_id = reg("lan", "0912000001", "Nguyễn Lan"); nam, nam_id = reg("nam", "0912000002", "Trần Nam"); hoa, hoa_id = reg("hoa", "0912000003", "Lê Hoa")
K._befriend(lan_id, nam_id); K._befriend(lan_id, hoa_id)

KEYS = {}
def device(n, host="fcm.googleapis.com/fcm/send/"):
    k = ec.generate_private_key(ec.SECP256R1()); a = X.b64(os.urandom(16)); ep = f"https://{host}{n}"
    KEYS[ep] = (k, a)
    return {"endpoint": ep, "keys": {"p256dh": X.b64(X._point(k.public_key())), "auth": a}}
sent, REPLY = [], {}
def fake(ep, body, h):
    k, a = KEYS[ep]; sent.append((ep.rsplit("/", 1)[-1], json.loads(decrypt(body, k, a)), h)); return REPLY.get(ep, 201)
X._post = fake
def flushed():
    out = list(sent); sent.clear(); return out

print("2. Bật thông báo trên máy")
check(call("", "/push")[1] == {"ok": True, "on": True, "key": pub}, "trang lấy được khoá công khai")
check(call("", "/push", device("x"))[0] == 401, "chưa đăng nhập thì không lưu")
bad = [dict(device("x"), endpoint=e) for e in ("https://evil.example/x", "http://fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://fcm.googleapis.com@127.0.0.1/x", "https://fcm.googleapis.com.evil.vn/x", "https://169.254.169.254/x", "https://[::1/x", "")]
bad += [dict(device("x"), keys={"p256dh": "AAAA", "auth": "AAAA"}), {"endpoint": "https://fcm.googleapis.com/x"}, dict(device("x"), keys="a")]
check(all(call(nam, "/push", b)[0] == 400 for b in bad) and not db.q("SELECT 1 FROM x24_push"), "chỉ nhận địa chỉ của hãng trình duyệt, khoá đúng dạng")
nam1, nam2, lan1 = device("nam1"), device("nam2", "web.push.apple.com/"), device("lan1")
check(all(call(t, "/push", d)[0] == 200 for t, d in ((nam, nam1), (nam, nam2), (lan, lan1), (nam, nam1))) and len(db.q("SELECT 1 FROM x24_push")) == 3, "mỗi máy một dòng, bấm lại không nhân đôi")
check(call(nam, "/push/test", {"endpoint": nam1["endpoint"]})[1]["n"] == 1 and [x[0] for x in flushed()] == ["nam1"], "gửi thử chỉ tới máy vừa bật")
check(call(nam, "/push/test", {"endpoint": nam1["endpoint"], "ring": True})[1]["n"] == 1 and [x[0] for x in flushed()] == ["nam1"], "thử chuông chỉ tới máy này")
check(call(None, "/push/got", {"endpoint": nam1["endpoint"], "call": 1})[0] == 200 and call(None, "/push/got", {"endpoint": "x", "call": "1"})[0] == 200, "máy báo đã hiện thông báo")
check(call(lan, "/push/test", {"endpoint": nam1["endpoint"]})[1]["n"] == 0 and call(lan, "/push/test", {})[1]["n"] == 0 and not flushed(), "không gửi thử được sang máy người khác")

print("3. Có tin nhắn")
rid = call(lan, "/rooms", {"uids": [nam_id]})[1]["id"]; flushed()
check(call(lan, f"/rooms/{rid}/msg", {"text": "Mật khẩu tủ là 4321"})[0] == 200, "Lan nhắn cho Nam")
s = flushed()
check(sorted(x[0] for x in s) == ["nam1", "nam2"], "hai máy của Nam cùng được báo, máy người gửi thì không")
d, h = s[0][1], s[0][2]
check(d["t"] == "Nguyễn Lan" and "4321" not in json.dumps(d) and d["room"] == rid and d["u"] == f"/guest/?tab=kn&room={rid}", "báo tên người gửi, không kèm nội dung, chạm vào mở đúng cuộc trò chuyện")
check(h["Urgency"] == "high" and h["TTL"] == "86400" and len(h["Topic"]) == 32 and h["Content-Encoding"] == "aes128gcm" and h["Authorization"].startswith("vapid t="), "đủ tiêu đề theo chuẩn")
call(lan, f"/rooms/{rid}/msg", {"text": "Alo"})
check("Có 2 tin nhắn mới" in flushed()[0][1]["b"], "tin thứ hai: đếm số tin chưa đọc")
u = call(nam, "/unread")[1]
check(u["n"] == 2 and u["top"][0]["t"] == "Nguyễn Lan" and u["top"][0]["room"] == rid and "4321" not in json.dumps(u), "trang đang mở hỏi: 2 tin chưa đọc")
check(call(lan, "/unread")[1]["n"] == 0 and call("", "/unread")[1] == {"ok": True, "on": True, "login": False}, "người gửi không có tin chưa đọc; chưa đăng nhập thì không trả gì")
call(nam, f"/rooms/{rid}?after=0")
check(call(nam, "/unread")[1]["n"] == 0, "đọc rồi thì hết số")
gid = call(lan, "/rooms", {"uids": [nam_id, hoa_id], "name": "Gia đình"})[1]["id"]; flushed(); call(lan, f"/rooms/{gid}/msg", {"text": "Tối nay ăn gì"})
s = flushed(); check({x[0] for x in s} == {"nam1", "nam2"} and s[0][1]["t"] == "Gia đình" and "Nguyễn Lan" in s[0][1]["b"], "nhóm: báo tên nhóm và người nhắn; người chưa bật thì thôi")
check(call(hoa, "/unread")[1]["n"] == 1, "người chưa bật vẫn thấy số khi mở trang")
call(nam, f"/rooms/{gid}/leave", {}); call(lan, f"/rooms/{gid}/msg", {"text": "Alo"})
check(not flushed(), "đã rời nhóm thì không báo nữa")

print("4. Lời mời và tin của người thân")
db.ex("DELETE FROM x24_friends WHERE a_id=? AND b_id=?", K._pair(nam_id, hoa_id))
call(hoa, "/friends/ask", {"phone": "0912000002"})
s = flushed(); check(len(s) == 2 and s[0][1]["t"] == "Lê Hoa" and "kết bạn" in s[0][1]["b"], "lời mời kết bạn")
check(any(x["key"] == "f" for x in call(nam, "/unread")[1]["top"]), "lời mời cũng có trong số chưa đọc")
call(lan, "/friend", {"uid": nam_id, "rel": "bố", "pron": "bác"})
s = flushed(); check(len(s) == 2 and "chăm sóc" in s[0][1]["b"], "lời mời để Mai chăm sóc")
K._note(nam_id, "emergency", "Mẹ nói đau ngực dữ dội, khó thở", 0, lan_id)
s = flushed(); check(s[0][1]["hot"] and "KHẨN" in s[0][1]["t"] and "đau ngực" not in json.dumps(s[0][1], ensure_ascii=False), "tin khẩn: báo gấp, không để lộ bệnh trên màn hình khoá")
K._note(nam_id, "info", "x"); check(call(nam, "/unread")[1]["top"][0]["hot"], "tin khẩn luôn đứng đầu")
flushed()

print("5. Tắt, đổi tài khoản, máy hỏng")
call("", "/push/off", {"endpoint": nam2["endpoint"]}); call(nam, f"/rooms/{rid}/msg", {"text": "a"}); flushed()
call(lan, f"/rooms/{rid}/msg", {"text": "b"}); check([x[0] for x in flushed()] == ["nam1"], "tắt được cả khi đã đăng xuất")
call(hoa, "/push", nam1); call(lan, f"/rooms/{rid}/msg", {"text": "c"}); check(not flushed(), "máy đăng nhập tài khoản khác thì không nhận tin của tài khoản cũ")
call(nam, "/push", nam1); REPLY[nam1["endpoint"]] = 410; call(lan, f"/rooms/{rid}/msg", {"text": "d"})
check(not db.q("SELECT 1 FROM x24_push WHERE uid=?", (nam_id,)), "máy đã gỡ quyền thì xoá khỏi danh sách")
REPLY.clear(); call(nam, "/push", nam1); REPLY[nam1["endpoint"]] = 503; call(lan, f"/rooms/{rid}/msg", {"text": "e"})
check(db.q("SELECT fails FROM x24_push WHERE uid=?", (nam_id,), one=True)["fails"] == 1, "dịch vụ đẩy tin lỗi tạm thời thì giữ lại")
REPLY.clear(); flushed(); call(lan, f"/rooms/{rid}/msg", {"text": "g"}); check(db.q("SELECT fails FROM x24_push WHERE uid=?", (nam_id,), one=True)["fails"] == 0 and len(flushed()) == 1, "gửi được thì tính lại từ đầu")
def boom(*a): raise RuntimeError("x")
X._post = boom; check(call(lan, f"/rooms/{rid}/msg", {"text": "h"})[0] == 200, "đẩy tin hỏng thì tin nhắn vẫn gửi được"); X._post = fake
for i in range(X.MAX_DEVICES + 3):
    call(nam, "/push", device(f"m{i}"))
check(len(db.q("SELECT 1 FROM x24_push WHERE uid=?", (nam_id,))) == X.MAX_DEVICES, "giới hạn số máy mỗi tài khoản")
db.ex("UPDATE cms_accounts SET active=0 WHERE id=?", (nam_id,)); K._note(nam_id, "info", "x"); check(not flushed(), "tài khoản bị khoá không nhận")
db.ex("UPDATE cms_accounts SET active=1 WHERE id=?", (nam_id,)); os.environ["XANH24_PUSH"] = "0"
call(lan, f"/rooms/{rid}/msg", {"text": "i"}); check(not flushed() and call("", "/push")[1]["on"] is False and call(nam, "/push", nam1)[0] == 404, "tắt chung bằng XANH24_PUSH=0")
check(call(nam, "/unread")[1]["n"] > 0, "vẫn báo được trong trang")
print(f"\nĐẠT {ok} kiểm tra")
