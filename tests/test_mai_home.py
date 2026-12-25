"""Địa chỉ nhà: nói hoặc gõ một lần, lưu vào tài khoản, "chỉ đường về nhà" là đi luôn; trong app Mai không đẩy sang xanh24.com (server/mai_home.py)."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test", "MAI_TONE": "0"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import geocode, mai_home as H, sb_mai, x24_guest as G

app = create_app(); c = app.test_client(); G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# máy tìm địa chỉ giả
def fake(settings, text, **k):
    n = H._norm(text)
    if "ba trieu" in n:
        return [{"name": "38 Phố Bà Triệu", "address": "38 Phố Bà Triệu, Cửa Nam, Hà Nội", "lat": 21.0185, "lng": 105.851}]
    if "kim ma" in n:
        return [{"name": "Phố Kim Mã", "address": "Phố Kim Mã, Hà Nội", "lat": 21.03, "lng": 105.82}]
    return [{"name": "Quán cà phê Xa Lắc", "address": "Quán cà phê Xa Lắc, Hà Nội", "lat": 21.1, "lng": 105.9}]
geocode.search = fake
geocode.reverse = lambda s, la, ln, **k: {"name": "Số 7 Ngõ Yên", "address": "Số 7 Ngõ Yên, Hà Nội", "lat": la, "lng": ln}
HERE = (21.04, 105.83)

def reg(n):
    j = c.post("/api/cms/register", json={"username": n, "phone": "09120000" + str(10 + len(n)), "email": n + "@example.com", "password": "Matkhau2026"}).get_json()
    return {"Authorization": "Bearer " + j["token"]}
U, V = reg("ongnoi"), reg("bangoai1")
with app.app_context():
    from db import q
    uid, vid = [q("SELECT id FROM cms_accounts WHERE username=?", (n,), one=True)["id"] for n in ("ongnoi", "bangoai1")]

    # nhận đúng câu
    for s in ("Chỉ đường về nhà", "Mai ơi, chỉ đường cho tôi về nhà", "đưa tôi về nhà", "dẫn đường về nhà tôi", "đường về nhà", "gọi xe về nhà", "Gọi Grab về nhà", "tôi muốn về nhà", "làm sao để về nhà"):
        r = H.act(s, None, uid)
        check(r and H.ASK in r["text"] and r.get("home"), f"chưa có địa chỉ, '{s}': Mai hỏi địa chỉ và hiện ô nhập")
    for s in ("Nhập địa chỉ nhà", "tôi muốn nhập địa chỉ nhà riêng", "sửa địa chỉ nhà", "lưu địa chỉ nhà của tôi", "địa chỉ nhà"):
        r = H.act(s, None, uid)
        check(r and r.get("home") and "xanh24" not in r["text"].lower(), f"'{s}': hiện ô nhập ngay, không đẩy sang trang khác")
    for s in ("chỉ đường tới nhà hát lớn", "chỉ đường tới nhà hàng Sen", "nhà vệ sinh ở đâu", "nhà tôi có 3 người", "bao giờ con tôi về nhà", "nhà tôi ở quê", "địa chỉ nhà hát lớn ở đâu", "địa chỉ của Vincom Bà Triệu", "gọi cho con trai tôi", "nhà của Bác Hồ ở đâu", "tôi buồn vì nhà vắng người", "nhà tôi ở xa quá", "nhà tôi ở phố Huế có quán phở nào ngon", "nhà tôi ở 5 người", "nhà tôi ở gần đường lớn", "tôi buồn quá, tôi muốn về nhà"):
        check(H.act(s, None, uid) is None, f"'{s}': không phải chuyện địa chỉ nhà")

    # nói địa chỉ
    r = H.act("Nhà tôi ở số 38 phố Bà Triệu, phường Cửa Nam", None, uid)
    h = H.get(uid)
    check(h["lat"] == 21.0185 and h["exact"] == 1 and "38 phố Bà Triệu" in h["address"] and "đã lưu" in r["text"], "nói địa chỉ: lưu, ghim đúng số nhà")
    r = H.act("Chỉ đường về nhà", None, uid, HERE)
    check(r["go"] and r["spots"][0]["lat"] == 21.0185 and r["spots"][0]["route"].startswith("/?mode=web&pt="), "đã có địa chỉ: chỉ đường luôn trên bản đồ Xanh24")
    check("38 phố Bà Triệu" in H.act("nhà tôi ở đâu", None, uid)["text"], "'nhà tôi ở đâu': đọc lại địa chỉ")
    # trả lời câu Mai vừa hỏi, đang muốn về nhà
    hist = [{"q": "chỉ đường về nhà", "a": H.act("chỉ đường về nhà", None, vid)["text"]}]
    r = H.act("dạ số 12 phố Kim Mã", hist, vid)
    check(r["go"] and r["spots"] and "ghim tạm ở phố" in r["text"] and H.get(vid)["address"] == "số 12 phố Kim Mã", "trả lời câu hỏi của Mai: lưu rồi chỉ đường luôn, nói rõ mới ghim ở phố")
    check(H.act("thôi để sau", hist, vid) is None and H.act("mở nhạc bolero", hist, vid) is None, "đổi chuyện sau khi Mai hỏi: không lưu nhầm")
    # không tìm ra: không ghim bừa
    r = H.act("địa chỉ nhà tôi là số 5 thôn Đoài, xã Lạ Hoắc", None, vid)
    check(H.get(vid)["lat"] is None and "Đây là nhà tôi" in r["text"], "máy tìm trả chỗ không liên quan: giữ chữ, không ghim bừa")
    r = H.act("đưa tôi về nhà", None, vid)
    check(r["spots"][0]["lat"] is None and "find=" in r["spots"][0]["route"], "chưa có toạ độ: mở bản đồ Xanh24 tìm theo địa chỉ")
    check(H.act("đây là nhà tôi", None, vid).get("need_geo"), "'đây là nhà tôi' khi chưa có vị trí: xin vị trí")
    H.act("đây là nhà tôi", None, vid, HERE)
    check(H.get(vid)["lat"] == 21.04 and H.get(vid)["exact"] == 1 and "thôn Đoài" in H.get(vid)["address"], "đang đứng ở nhà: ghim đúng chỗ, giữ địa chỉ đã nói")
    H.act("xoá địa chỉ nhà", None, vid)
    check(H.get(vid) is None and H.get(uid), "xoá địa chỉ nhà: chỉ xoá của mình")
    r = H.act("chỉ đường về nhà", None, None)
    check(r and not r.get("home"), "chưa đăng nhập: không hiện ô lưu")

# kết quả thật của máy tìm địa chỉ (25/12): quán ở đúng số nhà, chỗ trùng tên một phần
geocode.search = lambda s, t, **k: [
    {"name": "Nhà Hàng New York Sports Bar", "address": "38 Phố Bà Triệu, Tổ dân phố Lý Thường Kiệt, Hà Nội", "lat": 21.02364, "lng": 105.85086}] if "Triệu" in t else [
    {"name": "Công an phường Ngọc Hà (Cơ sở 4)", "address": "252 Phố Kim Mã, Vạn Phúc, Hà Nội", "lat": 21.03179, "lng": 105.82333}] if "Kim" in t else [
    {"name": "25 Ngõ 80 Phố Trịnh Xá", "address": "Trịnh Xá, Bắc Ninh", "lat": 21.11455, "lng": 105.93326}, {"name": "Trước số 7 Thôn Đoài 20", "address": "Đê Vân Phúc, Hà Nội", "lat": 21.15, "lng": 105.57}]
with app.app_context():
    check(H.find("38 Bà Triệu") == (21.02364, 105.85086, True), "đúng số nhà dù tên trả về là tên quán, người nói bỏ chữ phố")
    check(H.find("số 12 phố Kim Mã, phường Kim Mã")[2] is False, "đúng phố, khác số nhà: chỉ ghim tạm")
    check(H.find("số 25 ngõ 80 Chùa Láng") is None and H.find("số 7 thôn Đoài, xã Đông Anh") is None, "chỗ trùng tên một phần: bỏ")
geocode.search = fake

# API
check(c.get("/api/public/home").status_code == 401 and c.put("/api/public/home", json={"address": "38 Bà Triệu"}).status_code == 401, "API: phải đăng nhập")
check(c.get("/api/public/home", headers=U).get_json()["home"]["exact"] and c.get("/api/public/home", headers=V).get_json()["home"] is None, "API: ai chỉ thấy nhà người ấy")
check(c.put("/api/public/home", json={"address": "x"}, headers=V).status_code == 400, "API: địa chỉ quá ngắn bị từ chối")
j = c.put("/api/public/home", json={"lat": 21.04, "lng": 105.83}, headers=V).get_json()
check(j["home"]["address"] == "Số 7 Ngõ Yên, Hà Nội", "API: chỉ gửi vị trí thì tự có địa chỉ")
c.put("/api/public/home", json={"address": "<b>9</b> phố Kim Mã", "lat": 999, "lng": "a"}, headers=V)
j = c.get("/api/public/home", headers=V).get_json()["home"]
check("<" not in j["address"] and j["lat"] == 21.03, "API: toạ độ sai thì tìm theo chữ, bỏ ký tự HTML")
check(c.delete("/api/public/home", headers=V).get_json()["home"] is None, "API: xoá")

# câu nói tự nhiên không khớp mẫu: AI nghe ra, máy chủ lưu thật (ảnh Giang gửi 21:38: Mai bảo "chưa lưu thẳng vào tài khoản được")
geocode.search = lambda s, t, **k: [{"name": "Ngõ Lí Thường Kiệt", "address": "Ngõ Lí Thường Kiệt, Yên Thế, Hà Nội", "lat": 21.0240, "lng": 105.8460}]
with app.app_context():
    for s in ("Lưu địa chỉ nhà tôi số 5 ngõ Lý Thường Kiệt phường Cửa Nam", "địa chỉ nhà số 5 ngõ Lý Thường Kiệt", "Nhà bác ở số 5 ngõ Lý Thường Kiệt, Cửa Nam"):
        H.act("xoá địa chỉ nhà", None, vid)
        r = H.act(s, None, vid)
        h = H.get(vid)
        check(r and h and h["lat"] == 21.0240 and not h["exact"] and "5 ngõ" in h["address"], f"'{s}': lưu ngay, Lý hay Lí đều tìm ra")
    H.act("xoá địa chỉ nhà", None, vid)
    H.act("số 5 ngõ Lý Thường Kiệt", [{"q": "lưu nhà cho tôi", "a": "Bác cho cháu xin số nhà với tên phố ạ"}], vid)
    check(H.get(vid), "AI hỏi số nhà, người dùng đọc số nhà: lưu")
    H.act("xoá địa chỉ nhà", None, vid)
    r = H.heard(vid, "số 5 ngõ Lý Thường Kiệt, phường Cửa Nam, Hà Nội", "nhớ giúp tôi nhé, số 5 ngõ Lý Thường Kiệt, Cửa Nam ấy, chỗ tôi ở")
    check("đã lưu" in r["text"] and H.get(vid)["address"].startswith("số 5 ngõ Lý Thường Kiệt"), "AI nghe ra địa chỉ: máy chủ lưu và báo đã lưu")
    H.act("xoá địa chỉ nhà", None, vid)
    r = H.heard(vid, "số 12 phố Huế, Hà Nội", "lưu nhà tôi đi")
    check(H.get(vid) is None and "chưa lưu" in r["text"] and r["home"], "AI tự bịa địa chỉ: không lưu, nói thật là chưa lưu")
    H.save(vid, "", (21.0243, 105.8462)); H.save(vid, "số 5 ngõ Lý Thường Kiệt")
    h = H.get(vid)
    check(h["lat"] == 21.0243 and h["exact"] == 1 and h["address"] == "số 5 ngõ Lý Thường Kiệt", "đã ghim đúng chỗ rồi nói lại địa chỉ: giữ chỗ ghim")
geocode.search = fake

# qua ô chat thật + ngữ cảnh "đang ở trong app"
seen = []
sb_mai.chat_on = lambda: True
def claude(body, timeout=30):
    seen.append(str(body)); return {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"text":"Dạ.","kind":"answer"}'}], "usage": {}}
sb_mai._claude = claude
t = c.post("/api/public/guest/start", json={}, headers=U).get_json()
tok = t["token"]
ask = lambda s, **k: c.post(f"/api/public/guest/{tok}/ask", json=dict({"q": s, "mv": 1}, **k), headers=U)
r = ask("Nhập địa chỉ nhà", app=1); j = r.get_json()
check(r.status_code == 200 and j["home"] is True and "keep" not in j and not seen, "ô chat: hiện ô nhập, không gọi AI")
j = ask("chỉ đường về nhà", app=1).get_json()
check(j["go"] and "38 phố Bà Triệu" in j["text"] and not seen, "ô chat: chỉ đường về nhà, không gọi AI")
ask("Làm sao để đổi ảnh đại diện của tôi thế nhỉ", app=1)
check(seen and "ĐANG Ở TRONG APP" in seen[-1] and "KHÔNG bảo họ mở xanh24.com" in seen[-1], "trong app: AI được dặn không đẩy sang xanh24.com")
n = len(seen); ask("Làm sao để đổi tên hiển thị của tôi thế nhỉ")
check(len(seen) > n and "ĐANG Ở TRONG APP" not in seen[-1], "trên web: không thêm lời dặn của app")
sb_mai._claude = lambda body, timeout=30: {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"text":"Cháu chưa lưu được ạ.","kind":"answer","home":"số 40 phố Bà Triệu"}'}], "usage": {}}
j = ask("nhớ giúp bác nhé, bác sống tại số 40 phố Bà Triệu đấy", app=1).get_json()
check("đã lưu" in j["text"] and "home_say" not in j and "40 phố Bà Triệu" in c.get("/api/public/home", headers=U).get_json()["home"]["address"], "ô chat: AI nghe ra địa chỉ thì lưu vào tài khoản, web thấy ngay")
sql = open(os.path.join(ROOT, "server/migrations_main/0026_home.sql"), encoding="utf-8").read()
check("ENABLE ROW LEVEL SECURITY" in sql and all(x in sql for x in ("uid", "address", "lat", "lng", "exact", "updated_at")), "tệp SQL khớp bảng, bật RLS")
rd = lambda p: open(os.path.join(ROOT, p), encoding="utf-8").read()
check(all("/js/x24-address.js" in rd(p) for p in ("web/guest/index.html", "web/user/index.html")) and "localStorage" not in rd("web/js/x24-address.js"), "ô địa chỉ dùng chung ở chat và trang Cá nhân")
print(f"OK {ok}")
