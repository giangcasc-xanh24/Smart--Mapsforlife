"""Mục Khách (xanh24.com/guest): QR cạnh Mai trên kiosk → trò chuyện tiếp trên điện thoại, giữ lịch sử, gắn vào tài khoản."""
import json, os, re, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_SB": "1", "XANH24_MAI": "1", "XANH24_EVENTS": "1", "XANH24_EVENTS_AUTO": "1", "XANH24_GUEST": "1",
                   "ANTHROPIC_API_KEY": "test", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
os.environ.pop("MAI_CHAT", None)
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai as M
import x24_guest as G

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

calls = []
def fake_chat(body, timeout=110):
    calls.append(body)
    qq = body["messages"][-1]["content"]
    out = {"kind": "answer", "intent": "tìm chỗ ăn", "text": "Anh/chị có thể ăn tại Nhà hàng tầng 19.", "units": ["Nhà hàng tầng 19"], "ids": []} if "ăn" in qq \
        else {"kind": "general", "intent": "chào", "text": "Xin chào, Mai giúp gì được ạ?", "units": [], "ids": []}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake_chat
M._chat_cache.clear()

# --- trang
r = c.get("/guest/")
check(r.status_code == 200 and b"Mai" in r.data and r.headers.get("X-Robots-Tag") == "noindex", "trang /guest mở được, không cho máy tìm kiếm lập chỉ mục")
check(c.get("/guest/abcdefghijklmnopqrstuv").status_code == 200, "trang /guest/<mã> mở được")

# --- kiosk tạo phiên + QR
check(c.post("/api/public/guest/handoff", json={"b": "khong-co"}).status_code == 404, "toà nhà không tồn tại → từ chối")
kmsgs = [{"q": "Gửi xe ở đâu?", "a": "Bãi xe ở tầng hầm B1, B2.", "t": int(time.time()) - 60}]
r = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01", "lang": "vi", "msgs": kmsgs}).json
tok = r["token"]
check(r["ok"] and G.TOKEN_RE.match(tok) and r["url"] == f"https://www.xanh24.com/guest/{tok}", "kiosk nhận mã phiên khó đoán + link xanh24.com/guest/<mã>")
check(isinstance(r["qr"], list) and len(r["qr"]) >= 21, "kèm ma trận QR để kiosk vẽ cạnh avatar Mai")

# --- kiosk gửi thêm câu hỏi
kmsgs.append({"q": "VIMC ở tầng nào?", "a": "VIMC ở tầng 17.", "units": ["VIMC"], "t": int(time.time()) - 30})
check(c.post(f"/api/public/guest/{tok}/sync", json={"msgs": kmsgs}).json["ok"], "kiosk đồng bộ lịch sử sau mỗi câu trả lời")

# --- điện thoại mở link
d = c.get(f"/api/public/guest/{tok}").json
check(d["ok"] and [m["q"] for m in d["msgs"]] == ["Gửi xe ở đâu?", "VIMC ở tầng nào?"] and all(m["src"] == "kiosk" for m in d["msgs"]),
      "điện thoại thấy lại đúng đoạn chat vừa rồi ở kiosk")
check(d["building_name"] and d["mai"].get("video_loop", "").endswith("mai-loop.mp4") and len(d["suggested"]) >= 2, "có tên toà nhà, video Mai và gợi ý câu hỏi")
check(d["ai"] is True and d["claimed"] is False, "AI bật, phiên chưa thuộc tài khoản nào")

# --- hỏi tiếp trên điện thoại (AI, có ngữ cảnh 3 câu gần nhất)
r = c.post(f"/api/public/guest/{tok}/ask", json={"q": "Trưa nay ăn gì gần đây?"}).json
check(r["ok"] and "tầng 19" in r["text"] and r["units"] == ["Nhà hàng tầng 19"], "Mai trả lời trên điện thoại bằng cùng dữ liệu toà nhà")
msgs = calls[-1]["messages"]
check(any("VIMC ở tầng nào" in (m["content"] if isinstance(m["content"], str) else json.dumps(m["content"], ensure_ascii=False)) for m in msgs),
      "AI nhận lịch sử chat ở kiosk làm ngữ cảnh")
check(c.post(f"/api/public/guest/{tok}/ask", json={"q": ""}).status_code == 400, "câu hỏi rỗng bị từ chối")

# --- kiosk đồng bộ tiếp không xoá câu khách hỏi trên điện thoại; kết thúc phiên kiosk
c.post(f"/api/public/guest/{tok}/sync", json={"msgs": kmsgs, "end": True})
d = c.get(f"/api/public/guest/{tok}").json
check(len(d["msgs"]) == 3 and d["msgs"][-1]["src"] == "web", "đồng bộ kiosk giữ nguyên câu hỏi trên điện thoại")
check(c.post(f"/api/public/guest/{tok}/sync", json={"msgs": kmsgs}).status_code == 404, "kiosk hết phiên → không ghi thêm được")

# --- đăng ký tài khoản → gắn phiên
check(c.post(f"/api/public/guest/{tok}/claim").status_code == 401, "gắn phiên cần đăng nhập")
check(c.get("/api/public/guest/mine").status_code == 401, "lịch sử trò chuyện cần đăng nhập")
r = c.post("/api/cms/register", json={"username": "khach02", "password": "Khach@2026x", "full_name": "Khách Hai", "email": "k2@example.com",
                                      "phone": "0912345679", "birth_date": "1990-01-01", "gender": "undisclosed"})
check(r.status_code in (200, 201) and r.json.get("token"), "khách đăng ký tài khoản Xanh24")
U = {"Authorization": "Bearer " + r.json["token"]}
check(c.post(f"/api/public/guest/{tok}/claim", headers=U).json["ok"], "phiên gắn vào tài khoản")
d = c.get(f"/api/public/guest/{tok}", headers=U).json
check(d["mine"] and d["claimed"], "chủ tài khoản mở lại được cuộc trò chuyện")
check(c.get(f"/api/public/guest/{tok}").status_code == 403 and c.get(f"/api/public/guest/{tok}").json["code"] == "login",
      "người khác cầm link không đọc được cuộc trò chuyện đã gắn tài khoản")
mine = c.get("/api/public/guest/mine", headers=U).json["items"]
check(len(mine) == 1 and mine[0]["token"] == tok and mine[0]["n"] == 3, "mục Lịch sử liệt kê các cuộc trò chuyện của tài khoản")
r2 = c.post("/api/cms/register", json={"username": "khach03", "password": "Khach@2026x", "full_name": "Khách Ba", "email": "k3@example.com",
                                       "phone": "0912345670", "birth_date": "1991-01-01", "gender": "female"}).json
check(c.post(f"/api/public/guest/{tok}/claim", headers={"Authorization": "Bearer " + r2["token"]}).status_code in (403, 404), "không chiếm được phiên của tài khoản khác")

# --- phiên mới trên web (không qua kiosk), đã đăng nhập → thuộc tài khoản luôn
s = c.post("/api/public/guest/start", json={}, headers=U).json
check(s["ok"] and s["source"] == "web" and s["claimed"] and s["msgs"] == [], "mở cuộc trò chuyện mới trên web, gắn tài khoản ngay")
check(c.post(f"/api/public/guest/{s['token']}/sync", json={"msgs": kmsgs}).status_code == 404, "phiên web không nhận dữ liệu từ kiosk")
check(c.get("/api/public/guest/xx").status_code == 404, "mã sai định dạng → 404")

# --- phiên web/app: Mai dùng dữ liệu chung (sự kiện, phim, địa điểm, Go!), không gắn toà nhà (Giang 12/12/2026)
check(s["mode"] == "general" and s["building"] == "" and s["building_name"] == "Xanh24" and "toà nhà" not in " ".join(s["suggested"]).lower(),
      "phiên web: chế độ chung, không gắn Ocean Park, gợi ý câu hỏi chung")
_t0 = int(time.time()) + 86400
db.ex("INSERT INTO x24_events(title,summary,place,address,starts_at,ends_at,status,building,created_at) VALUES(?,?,?,?,?,?,'published','',?)",
      ("Hoà nhạc mùa đông", "Đêm nhạc cổ điển", "Nhà hát Lớn", "1 Tràng Tiền", _t0, _t0 + 7200, _t0))
_eid = db.q("SELECT id FROM x24_events WHERE title='Hoà nhạc mùa đông'", one=True)["id"]
db.ex("INSERT INTO x24_events(title,place,starts_at,ends_at,status,building,created_at) VALUES(?,?,?,?,'published','ocean-park',?)",
      ("Họp cư dân VIMC nội bộ", "Sảnh", _t0, _t0 + 3600, _t0))
gcalls = []
def fake_general(body, timeout=110):
    gcalls.append(body)
    ctx = body["system"][1]["text"]
    out = {"kind": "answer", "intent": "sự kiện cuối tuần", "text": "Mai gợi ý Hoà nhạc mùa đông ở Nhà hát Lớn.", "events": [f"E{_eid}", "E99999"], "films": ["F1"], "places": [],
           "choices": [{"emoji": "🎵", "label": "Hoà nhạc khác", "ask": "Còn hoà nhạc nào nữa?"}, {"emoji": "👨‍👩‍👧", "label": "Đi cùng gia đình", "ask": "Sự kiện cho gia đình"}]}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake_general
r = c.post(f"/api/public/guest/{s['token']}/ask", json={"q": "Cuối tuần có sự kiện gì?"}, headers=U).json
import mai_general as MG
ctx = gcalls[-1]["system"][1]["text"]; sysp = gcalls[-1]["system"][0]["text"]
check(r["ok"] and "Hoà nhạc" in r["text"] and [(l["kind"], l["label"], l["url"]) for l in r["links"]] == [("event", "Hoà nhạc mùa đông", f"/events/{_eid}")]
      and r["links"][0]["title"] == "Hoà nhạc mùa đông" and r["links"][0]["sub"],
      "Mai web trả lời từ sự kiện chung, chỉ giữ id có thật trong dữ liệu (bỏ id bịa); thẻ có tên + ngày giờ để vẽ")
check([x["label"] for x in r.get("choices") or []] == ["Hoà nhạc khác", "Đi cùng gia đình"], "Mai đồ hoạ hoá: nút chọn tiếp có emoji")
check("Hoà nhạc mùa đông" in ctx and "Họp cư dân VIMC" not in ctx and "DANH BẠ THEO TẦNG" not in ctx and "Ocean Park" not in ctx
      and "XANH24 GO!" in ctx and "không bịa" in sysp.lower(), "dữ liệu cho Mai web: sự kiện chung + Go!, không có dữ liệu toà nhà / sự kiện nội bộ")
check(MG._short("Đêm disco và giao lưu sáng tạo Hà Nội – Bristol tại RIFF, phố Trương Hán Siêu").endswith("…"), "tên dài trên nút được cắt gọn theo từ")
check(c.get(f"/api/public/guest/{s['token']}", headers=U).json["msgs"][-1]["links"][0]["url"] == f"/events/{_eid}", "nút mở sự kiện được lưu trong lịch sử")
db.ex("INSERT INTO pois(category,name,address,description,status) VALUES('cafe','Cà phê Lặng','12 Hàng Bông','Quán cà phê yên tĩnh, đọc sách','published')")
import mai_general as MG
ptxt, pl = MG.places_ctx("Gợi ý quán cà phê yên tĩnh", [])
check(any(p["name"] == "Cà phê Lặng" for p in pl.values()) and "Cà phê Lặng" in ptxt, "tìm địa điểm trên bản đồ Xanh24 theo từ khoá câu hỏi")
M._claude = lambda body, timeout=110: (_ for _ in ()).throw(M.AIError("400 balance too low"))
r = c.post(f"/api/public/guest/{s['token']}/ask", json={"q": "Tối nay đi đâu?"}, headers=U).json
check(r["ok"] and "thử lại" in r["text"], "AI lỗi (hết credit) → Mai báo thử lại, không sập trang")
M._claude = fake_chat
kt = c.post("/api/public/guest/handoff", json={"b": "ocean-park"}).json["token"]
check(c.get(f"/api/public/guest/{kt}").json["mode"] == "building", "phiên mở từ QR kiosk vẫn dùng dữ liệu toà nhà")

# --- phiên ẩn danh hết hạn sau 7 ngày
t = c.post("/api/public/guest/handoff", json={"b": "ocean-park"}).json["token"]
db.ex("UPDATE x24_guest_chats SET updated_at=? WHERE token=?", (int(time.time()) - G.ANON_TTL - 10, t))
check(c.get(f"/api/public/guest/{t}").json.get("code") == "expired", "phiên ẩn danh quá 7 ngày → hết hạn")

# --- tắt XANH24_GUEST → mọi API trả 404 (kiosk ẩn mã QR)
os.environ["XANH24_GUEST"] = "0"
check(c.post("/api/public/guest/handoff", json={"b": "ocean-park"}).status_code == 404, "chưa bật XANH24_GUEST → kiosk không hiện QR")
os.environ["XANH24_GUEST"] = "1"

# --- trang web + kiosk: cú pháp JS
for p in ("web/guest/index.html", "web/sb/kiosk.html"):
    html = open(os.path.join(ROOT, p), encoding="utf-8").read()
    js = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    f = os.path.join(tmp, "x.js"); open(f, "w").write(js)
    check(subprocess.run(["node", "--check", f], capture_output=True).returncode == 0, f"{p}: JavaScript hợp lệ")
k = open(os.path.join(ROOT, "web/sb/kiosk.html"), encoding="utf-8").read()
check("/api/public/guest/handoff" in k and "maiBadge()" in k and "guestSync(true)" in k, "kiosk: QR cạnh Mai, đồng bộ và đóng phiên khi về màn chờ")
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check('id="brand"' in g and "!USER && isBld()" in g, "đã đăng nhập hoặc vào từ web: tiêu đề Xanh24 Go!, không hiện Guest")
check("muted loop playsinline" in g and "X24Auth.set(TOKEN)" in g and "/claim" in g, "trang Khách: video Mai lặp không tiếng, dùng chung tài khoản, gắn phiên khi đăng nhập")

check("function resumable" in g and "j.live" in g and "Trợ lý riêng của" in g and "Chuyển sang trợ lý riêng" in g,
      "vai của Mai: web/điện thoại là trợ lý riêng, chỉ phiên đang gắn kiosk mới là lễ tân toà nhà")

# --- đang ở trong app Android Xanh24 Go! (26/12/2026): không mời cài app nữa, hiểu cả khi máy nghe "màn hình" thành "mặt hình"
import mai_music
UA = lambda v: {"User-Agent": f"Mozilla/5.0 (Linux; Android 14; wv) Xanh24GoApp/{v}"}
tk = c.post("/api/public/guest/start", json={}).json["token"]
def hoi(q, ua=None, **k): return c.post(f"/api/public/guest/{tk}/ask", json=dict(k, q=q), headers=ua or {}).json
for q in ("Giảm độ sáng mặt hình", "giảm độ sáng màn hình đi", "Tối bớt màn hình đi", "tăng độ sáng mặt hình"):
    check((mai_music.handle(q, scr=2) or {}).get("music", {}).get("cmd") == "bright", "chỉnh độ sáng: " + q)
check(mai_music.light("soạn bài về mặt hình học", 2) is None, "câu khác có chữ gần giống thì không chỉnh độ sáng")
r = hoi("Giảm độ sáng mặt hình", UA("0.3.0.128"), scr=2, mv=1)
check(r["music"]["to"] == "dim" and "app" not in r["text"].lower(), "trong app: giảm độ sáng thật, không nhắc cài app")
r = hoi("Giảm độ sáng màn hình", UA("0.1.0.120"), scr=1, mv=1)
check(not r.get("music") and "Cập nhật" in r["text"], "app bản đầu chưa chỉnh được: mời cập nhật, không mời cài")
calls.clear(); hoi("Xanh24 có gì hay cho người mới dùng vậy", UA("0.4.0.1"))
sent = json.dumps(calls[-1], ensure_ascii=False)
check("ĐANG Ở TRONG APP ANDROID" in sent and "khách chưa đăng nhập" in sent, "AI biết người dùng đang ở trong app, kể cả khi chưa đăng nhập")
calls.clear(); hoi("Xanh24 có gì hay cho người mới dùng nhỉ")
check("ĐANG Ở TRONG APP ANDROID" not in json.dumps(calls[-1], ensure_ascii=False), "mở bằng trình duyệt thì không")
o = G._no_install({"links": [{"label": "App Android Xanh24 Go!", "url": "/tien-ich"}, {"label": "App Xanh24 Go! Cho ông bà", "url": "/tien-ich"}],
                   "choices": [{"label": "Cài app Android", "ask": "Cách cài app Xanh24 Go!"}, {"label": "Mở nhạc êm", "ask": "Mở nhạc êm ru ngủ"}]})
check([x["label"] for x in o["links"] + o["choices"]] == ["App Xanh24 Go! Cho ông bà", "Mở nhạc êm"], "bỏ nút mời cài app, giữ nút khác")
r = c.get("/mai-nghe"); h = r.get_data(as_text=True)
check(r.status_code == 200 and "/js/x24-auth" not in h and 'credentials: "omit"' in h and "lock: 1" in h, "màn hỏi Mai lúc máy khoá không gửi tài khoản")
check("mở khoá" in hoi("Giảm độ sáng màn hình", UA("0.4.0.1"), lock=1)["text"], "máy đang khoá: nói rõ là chưa chỉnh được độ sáng")

r = hoi("Tắt màn hình đi", UA("0.4.0.1"), lock=1)
check(r["music"]["cmd"] == "lock" and "nghỉ" in r["text"], "máy đang khoá: bảo tắt màn hình thì tắt")
check(hoi("Tắt màn hình đi", UA("0.5.0.1"), scr=3, mv=1)["music"]["cmd"] == "lock", "app 0.5: khoá máy thật")
check(hoi("Ok. Tắt đi", UA("0.5.0.1"), scr=3, mv=1)["music"]["cmd"] == "lock", "nói tiếp «Ok. Tắt đi» cũng khoá máy")
calls.clear(); hoi("Sao em bảo tắt rồi mà màn hình vẫn sáng thế", UA("0.5.0.1"), scr=3, mv=1)
check("KHÔNG nói đã tắt" in json.dumps(calls[-1], ensure_ascii=False), "AI được dặn không nhận là đã tắt màn hình")

print(f"OK {ok} kiểm tra")
