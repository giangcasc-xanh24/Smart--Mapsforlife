"""Gọi thoại, gọi video (server/mai_call.py): đúng người, đổ chuông, nghe một máy, từ chối, nhỡ, dọn dẹp, và câu nhờ Mai gọi."""
import os, re, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GUEST": "1", "XANH24_CARE": "1",
                   "GO_MAIL_MODE": "outbox", "CRON_SECRET": "s" * 32})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "XANH24_PUSH", "XANH24_CALL", "CF_TURN_KEY_ID", "CF_TURN_API_TOKEN"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_call as V
import mai_care as K
import x24_guest as G
import x24_push as X

app = create_app(); c = app.test_client(); G._rate_ok = lambda *a, **k: True; K._limit = lambda *a, **k: None
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)
PUSHED = []
X.send = lambda items, only="": PUSHED.extend(items) or len(items)
def pushed():
    x = PUSHED[:]; PUSHED.clear(); return x

def reg(name, phone, full):
    j = c.post("/api/cms/register", json={"username": name, "phone": phone, "email": name + "@example.com", "password": "Matkhau2026"}).get_json()
    db.ex("UPDATE cms_accounts SET full_name=? WHERE username=?", (full, name))
    return j["token"], db.q("SELECT id FROM cms_accounts WHERE username=?", (name,), one=True)["id"]
def call(tok, path, body=None):
    r = c.open("/api/public/care" + path, method="GET" if body is None else "POST", json=body, headers={"Authorization": "Bearer " + tok} if tok else {})
    return r.status_code, r.get_json()
lan, lan_id = reg("lan", "0912000001", "Nguyễn Lan"); nam, nam_id = reg("nam", "0912000002", "Trần Nam"); hoa, hoa_id = reg("hoa", "0912000003", "Lê Hoa")
K._befriend(lan_id, nam_id)
st = lambda i: db.q("SELECT * FROM x24_calls WHERE id=?", (i,), one=True)

print("1. Quyền gọi")
check(call(None, "/call", {"uid": nam_id})[0] == 401, "chưa đăng nhập thì không gọi được")
check(call(hoa, "/call", {"uid": nam_id})[0] == 403 and call(lan, "/call", {"uid": lan_id})[0] >= 400 and call(lan, "/call", {"uid": "x"})[0] >= 400, "chỉ gọi người đã kết bạn")
db.ex("INSERT INTO x24_care(carer_id,elder_id,status,rel,pron,created_at) VALUES(?,?,?,?,?,?)", (hoa_id, nam_id, "active", "bố", "bác", db.now()))
check(V.can_call(hoa_id, nam_id) and V.can_call(nam_id, hoa_id), "người đang chăm sóc nhau gọi được dù chưa kết bạn")

print("2. Gọi, nghe, nối máy, tắt")
s, j = call(lan, "/call", {"uid": nam_id, "video": True}); cid, ka = j["id"], j["k"]
check(s == 201 and j["ice"][0]["urls"][0].startswith("stun:") and j["name"] == "Trần Nam", "gọi đi, có máy chủ dò đường")
p = pushed(); check(len(p) == 1 and p[0][0] == nam_id and p[0][1]["call"] == cid and p[0][1]["t"] == "Nguyễn Lan" and p[0][1]["ttl"] == 45 and f"call={cid}" in p[0][1]["u"], "đổ chuông tới máy người nhận")
check(call(nam, "/unread")[1]["call"] == {"id": cid, "name": "Nguyễn Lan", "video": True} and call(lan, "/unread")[1]["call"] is None, "trang đang mở biết có cuộc gọi đến")
check(call(hoa, f"/call/{cid}")[0] == 404 and call(hoa, f"/call/{cid}/answer", {})[0] == 404 and call(hoa, f"/call/{cid}/end", {})[0] == 404, "người ngoài không thấy, không nghe, không tắt được")
check(call(lan, f"/call/{cid}/sig", {"k": ka, "items": [{"kind": "offer", "data": {"sdp": "v=0"}}, {"kind": "ice", "data": {"candidate": "1.2.3.4"}}, {"kind": "xau", "data": {}}]})[0] == 200, "máy gọi gửi lời chào")
g = call(nam, f"/call/{cid}")[1]; check(g["status"] == "ringing" and g["sig"] == [] and not g["here"] and "1.2.3.4" not in str(g), "chưa nghe máy thì chưa lộ địa chỉ mạng")
db.ex("UPDATE x24_calls SET ring_at=ring_at-10 WHERE id=?", (cid,)); call(lan, f"/call/{cid}?k={ka}"); check(len(pushed()) == 1, "nhắc chuông lại sau vài giây")
call(lan, f"/call/{cid}?k={ka}"); check(not pushed(), "không nhắc dồn dập")
check(call(lan, f"/call/{cid}/answer", {})[0] == 404, "người gọi không tự nghe được")
s, a = call(nam, f"/call/{cid}/answer", {}); kb = a["k"]
check(s == 200 and st(cid)["status"] == "active" and pushed()[0][1].get("stop"), "nghe máy, gỡ chuông trên máy khác")
check(call(nam, f"/call/{cid}/answer", {})[0] == 409, "máy thứ hai của cùng người không nghe chồng")
g = call(nam, f"/call/{cid}?k={kb}")[1]; check([x["kind"] for x in g["sig"]] == ["offer", "ice"] and g["here"], "máy đã nghe nhận lời chào đúng thứ tự, bỏ loại lạ")
check(call(nam, f"/call/{cid}?k={kb}&after={g['sig'][-1]['id']}")[1]["sig"] == [] and call(nam, f"/call/{cid}")[1]["sig"] == [], "không nhận lại lời chào cũ; máy không giữ cuộc gọi không nhận gì")
check(call(nam, f"/call/{cid}/sig", {"k": "sai", "items": []})[0] == 409, "mã máy sai thì không gửi được")
call(nam, f"/call/{cid}/sig", {"k": kb, "items": [{"kind": "answer", "data": {"sdp": "v=0"}}, {"kind": "ice", "data": {"x": "a" * 50000}}]})
check([x["kind"] for x in call(lan, f"/call/{cid}?k={ka}")[1]["sig"]] == ["answer"], "máy gọi nhận trả lời, gói quá lớn bị bỏ")
check(call(hoa, "/call", {"uid": nam_id})[1].get("reason") == "busy", "gọi người đang bận thì báo bận")
check(st(cid)["status"] == "active", "cuộc đang nói không bị ảnh hưởng")
db.ex("UPDATE x24_calls SET answered_at=answered_at-125 WHERE id=?", (cid,)); call(nam, f"/call/{cid}/end", {})
check(st(cid)["status"] == "active", "máy khác của cùng tài khoản không tắt được cuộc đang nói")
call(nam, f"/call/{cid}/end", {"k": kb}); r = st(cid)
check(r["status"] == "ended" and r["reason"] == "done" and not db.q("SELECT 1 FROM x24_call_sig WHERE call_id=?", (cid,)), "tắt máy xoá sạch lời chào, địa chỉ mạng")
rid = K.duo_room(lan_id, nam_id); m = db.q("SELECT * FROM x24_room_msgs WHERE room_id=? ORDER BY id DESC", (rid,), one=True)
check(m["text"].startswith("Cuộc gọi video, 2 phút") and m["uid"] == lan_id, "ghi lại cuộc gọi trong trò chuyện riêng")
check(not any(x.get("room") == rid for x in call(nam, "/unread")[1]["top"]), "cuộc đã nghe không báo chưa đọc")
check(call(nam, f"/rooms/{rid}")[1]["peer"] == lan_id, "trò chuyện riêng biết gọi cho ai"); pushed()

print("3. Từ chối, nhỡ, mất máy")
def dial(v=False):
    pushed(); j = call(lan, "/call", {"uid": nam_id, "video": v})[1]; p = pushed(); return j["id"], j["k"], p[-1][1]["dk"]
i, k, dk = dial(); call(None, f"/call/{i}/end", {"dk": "sai"}); check(st(i)["status"] == "ringing", "mã từ chối sai thì bỏ qua")
call(None, f"/call/{i}/end", {"dk": dk}); check(st(i)["reason"] == "declined" and pushed()[0][1].get("stop"), "từ chối ngay trên thông báo, không cần mở trang")
check(call(nam, f"/call/{i}/answer", {})[0] == 409, "đã từ chối thì không nghe lại được")
i, k, _ = dial(); call(nam, f"/call/{i}/end", {}); check(call(lan, f"/call/{i}?k={k}")[1]["reason"] == "declined", "từ chối trên màn hình gọi")
i, k, _ = dial(); pushed(); db.ex("UPDATE x24_calls SET created_at=created_at-50 WHERE id=?", (i,)); g = call(lan, f"/call/{i}?k={k}")[1]
p = pushed(); check(g["status"] == "ended" and g["reason"] == "missed" and "nhỡ" in p[0][1]["b"] and p[0][1]["g"] == f"call-{i}" and not p[0][1].get("call"), "quá 45 giây thành cuộc gọi nhỡ, thay chuông bằng lời báo")
check(any(x.get("room") == rid for x in call(nam, "/unread")[1]["top"]), "cuộc gọi nhỡ nằm trong tin chưa đọc")
i, k, _ = dial(); call(lan, f"/call/{i}/end", {"k": k}); check(st(i)["reason"] == "cancel" and "nhỡ" in pushed()[0][1]["b"], "người gọi thôi gọi cũng báo nhỡ")
i, k, _ = dial(); db.ex("UPDATE x24_calls SET a_seen=a_seen-20 WHERE id=?", (i,)); check(call(nam, "/unread")[1]["call"] is None and st(i)["status"] == "ended", "máy gọi tắt trang thì thôi đổ chuông")
i, k, _ = dial(); call(nam, f"/call/{i}/answer", {}); db.ex("UPDATE x24_calls SET b_seen=b_seen-100 WHERE id=?", (i,)); V.sweep(); check(st(i)["reason"] == "lost", "một máy mất hẳn thì lịch 15 phút đóng cuộc gọi")
i, k, _ = dial(); j = call(nam, "/call", {"uid": lan_id})[1]; check(j.get("incoming") == i, "hai người gọi nhau cùng lúc thì vào chung một cuộc")
i2, k2, _ = dial(); check(st(i)["status"] == "ended" and st(i2)["status"] == "ringing", "gọi lại sau khi tải lại trang không bị kẹt"); call(lan, f"/call/{i2}/end", {"k": k2})
db.ex("UPDATE x24_friends SET status='blocked'")
check(call(lan, "/call", {"uid": nam_id})[0] == 403 and call(nam, f"/rooms/{rid}")[1]["peer"] == 0, "đã chặn thì không gọi được")
db.ex("DELETE FROM x24_friends"); K._befriend(lan_id, nam_id)

print("4. Nhờ Mai gọi")
db.ex("UPDATE cms_accounts SET full_name='Trần Hoà Nam' WHERE id=?", (nam_id,))
who = lambda t, u=lan_id: (lambda r: None if r is None else (r["video"], [x["uid"] for x in r["to"]]))(V.ask(t, u))
for t, w in (("gọi video cho Nam", (True, [nam_id])), ("Mai ơi, gọi cho Nam giúp bác nhé", (False, [nam_id])), ("Mai ơi gọi điện cho Trần Hoà Nam", (False, [nam_id])), ("cho tôi gọi video với Nam", (True, [nam_id])),
             ("nhờ Mai nối máy với Nam", (False, [nam_id])), ("Tôi muốn gọi video cho Nam", (True, [nam_id])), ("gọi cho nam", (False, [nam_id])), ("gọi video cho Tuấn", (True, []))):
    check(who(t) == w, f"“{t}” → {who(t)}")
check(who("gọi video cho bố tôi", hoa_id) == (True, [nam_id]) and who("gọi cho con gái", nam_id) == (False, [hoa_id]), "gọi theo vai trong nhà: bố, con gái")
for t in ("gọi 115", "gọi cấp cứu cho Nam", "gọi xe cho Nam", "gọi taxi", "gọi món", "gọi cho thợ điện", "gọi video là gì", "Nam gọi cho tôi lúc nãy", "cây này gọi là gì", "gọi cho Tuấn", "tại sao Nam không gọi cho tôi"):
    check(who(t) is None, f"“{t}” không phải nhờ gọi")
j = K.handle("gọi video cho Nam", lan_id); check(j["care"] == "call" and j["call"] == {"video": True, "to": [{"uid": nam_id, "name": "Trần Hoà Nam"}]} and "Trần Hoà Nam" in j["text"], "Mai trả lời kèm nút gọi")
check("đăng nhập" in K.handle("gọi video cho Nam", None)["text"] and "kết bạn" in K.handle("gọi video cho Tuấn", lan_id)["text"], "chưa đăng nhập, chưa kết bạn thì Mai chỉ cách")
check(not (K.handle("tôi đau ngực dữ dội, gọi cho Nam", lan_id) or {}).get("call"), "đang nguy cấp thì không nối máy bạn bè thay cho 115")

print("5. Cấu hình")
os.environ.update({"CF_TURN_KEY_ID": "k", "CF_TURN_API_TOKEN": "t"})
import io, json, urllib.request as U
old = U.urlopen; seen = []
U.urlopen = lambda rq, timeout=0: seen.append(rq) or io.BytesIO(json.dumps({"iceServers": [{"urls": ["turn:x"], "username": "u", "credential": "c"}]}).encode())
check(V.ice()[0]["username"] == "u" and "rtc.live.cloudflare.com" in seen[0].full_url, "có khoá thì dùng máy chuyển tiếp")
kid, tok = "a" * 32, "b" * 64
os.environ.update({"CF_TURN_KEY_ID": f' "{tok}"', "CF_TURN_API_TOKEN": f"Bearer {kid}\n"}); V.ice()
check(f"/keys/{kid}/" in seen[-1].full_url and seen[-1].headers["Authorization"] == f"Bearer {tok}", "dán nhầm hai ô, thừa dấu nháy hay chữ Bearer vẫn dùng được")
def boom(*a, **k): raise OSError("x")
U.urlopen = boom; check(V.ice()[0]["urls"][0].startswith("stun:"), "Cloudflare lỗi thì vẫn gọi được đường thẳng"); U.urlopen = old
os.environ["XANH24_CALL"] = "0"; check(call(lan, "/call", {"uid": nam_id})[0] == 404 and call(lan, "/unread")[1]["call"] is None and V.ask("gọi video cho Nam", lan_id) is None and call(lan, "/state")[1]["call"] is False, "tắt bằng XANH24_CALL=0"); del os.environ["XANH24_CALL"]
sql = open(os.path.join(ROOT, "server/migrations_main/0024_calls.sql")).read()
check(all(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY" in sql for t in V.TABLES) and set(re.findall(r"^  (\w+) ", sql, re.M)) >= {"caller", "call_id"}, "tệp SQL khoá đủ các bảng")
print(f"OK {ok} kiểm tra")
