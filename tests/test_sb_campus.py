"""Kiosk trường học (server/sb_campus.py, web/sb/skins/campus): hồ sơ Đông Đô, link ngắn, quán quanh trường, Mai, và không ảnh hưởng Ocean Park."""
import json, os, re, subprocess, sys, tempfile, time
from urllib.parse import parse_qs, urlparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ.update(XANH24_DEVICE_V1="1", XANH24_MAI="1", XANH24_EVENTS="1", XANH24_GUEST="1")
for k in ("XANH24_SB", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import go_venue, sb, sb_campus, sb_mai, mai_general, x24_guest

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

b, _ = sb.building("dong-do"); op, _ = sb.building("ocean-park")
S = "dong-do"

# --- hồ sơ và tính năng
on = {k for k, v in sb.feature_state(b).items() if v["on"]}
check({"events", "assistant", "ads_idle", "ads_selfbook"} <= on and not on & {"ads_banner", "delivery", "account_checkin", "wayfinding"},
      "Đông Đô bật Mai, sự kiện; tắt tìm phòng (chưa có danh sách phòng ở Roman Plaza), giao hàng, check-in, tự đặt quảng cáo")
check(sb.ads_config(b)["idle_ads_percent"] == 60 and sb.ads_config(b)["idle_sound"] == 1, "quảng cáo chiếm 60% lượt màn chờ, video có tiếng")
check(sb.screen_building("DDU-01") == S and sb.screen_building("DDU-02") == S and sb.screen_building("OP-01") == "ocean-park", "mã DDU-xx thuộc Đông Đô, OP-xx vẫn thuộc Ocean Park")

# --- trang kiosk: chèn giao diện riêng cho trường, Ocean Park nhận đúng tệp gốc
page = c.get(f"/sb/kiosk/?b={S}&device=DDU-01"); base = c.get("/sb/kiosk/?b=ocean-park").data.decode()
html = page.data.decode()
check("window.SB_SKIN = function" in html and ".cmai{" in html, "trang của trường có sẵn giao diện campus (một tệp, chạy được khi mất mạng)")
check(base == open(os.path.join(ROOT, "web/sb/kiosk.html"), encoding="utf-8").read(), "trang Ocean Park không đổi, không có giao diện campus")
check(c.get(f"/sb/kiosk/?b={S}", headers={"If-None-Match": page.headers["ETag"]}).status_code == 304, "có ETag, tải lại nhẹ")
check(html.index("window.SB_SKIN = function") < html.index("if (window.SB_SKIN)") < html.rindex("load();"), "giao diện riêng chạy trước khi tải dữ liệu")
j = c.get(f"/api/public/sb/{S}/bundle?device=DDU-01").get_json(); jo = c.get("/api/public/sb/ocean-park/bundle?device=OP-01").get_json()
check(j["page_rev"] and j["page_rev"] != jo["page_rev"] and "campus" not in jo, "dấu phiên bản trang riêng cho từng loại địa điểm")
check(j["building"]["kind"] == "campus" and j["partner_qr"] and "building=dong-do&screen=DDU-01" in j["partner_url"] and "verify" not in j["building"], "gói dữ liệu đúng loại trường, không lộ mục chờ xác nhận")
j2 = c.get(f"/api/public/sb/{S}/bundle?device=DDU-02").get_json()
check(j["screen"]["place"] == "Tầng 1, toà nhà Roman Plaza" and j2["screen"]["place"] == "Tầng 2, toà nhà Roman Plaza" and "Roman Plaza" in j2["building"]["address"] and "screen=DDU-02" in j2["partner_url"], "DDU-01 ở tầng 1, DDU-02 ở tầng 2 Roman Plaza, mã đặt quảng cáo trỏ đúng màn")
js = os.path.join(ROOT, "web/sb/skins/campus/skin.js")
check(subprocess.run(["node", "--check", js]).returncode == 0, "skin.js đúng cú pháp")

# --- link ngắn sau mã QR
links = b["campus"]["links"]
check(all(j["campus"]["links"][k]["qr"] for k in links), "mọi link có mã QR")
used = {x["key"] for g in ("learn", "explore") for x in b["campus"][g] if x.get("key")} | {"mai", "tai-khoan", "an-gi"}
check(used <= set(links), "mọi khoá dùng trên giao diện đều có link")
for k, x in links.items():
    for l in ("vi", "en"):
        r = c.get(f"/c/{S}/{k}?l={l}"); u = urlparse(r.headers["Location"]); qs = parse_qs(u.query)
        assert r.status_code == 302 and not u.netloc and qs["utm_campaign"] == [S] and qs["utm_content"] == [k], (k, l)
        for p in ("q", "p"):
            if x.get(p):
                assert u.path == "/guest/" and len(qs[p][0]) <= 300 and (l == "vi") == (qs[p][0].strip() == x[p].strip()), (k, l, p)
        if u.path != "/guest/":
            assert c.get(u.path).status_code in (200, 302, 308), u.path
check(True, "link ngắn chuyển đúng trang xanh24.com, có nhãn đếm lượt quét, câu tiếng Việt và tiếng Anh")
check(c.get(f"/c/{S}/khong-co").headers["Location"] == "/" and c.get("/c/ocean-park/mai").headers["Location"] == "/", "khoá lạ về trang chủ")
check(sb_campus.target({"slug": "x", "campus": {"links": {"a": {"to": "//evil.com"}, "b": {"to": "https://evil.com"}}}}, "a") is None
      and sb_campus.target({"slug": "x", "campus": {"links": {"b": {"to": "https://evil.com"}}}}, "b") is None, "không chuyển ra ngoài xanh24.com")
study = [links[k][p] for k in ("tieng-anh", "cv", "email", "tom-tat", "on-thi", "thuyet-trinh") for p in ("q", "p") if links[k].get(p)]
check(all(mai_general.is_task(s) for s in study), "việc học đi thẳng tới AI, không bị lối tắt thời tiết, sự kiện trả lời thay")

# --- quán quanh trường
for cat, name, tags, dlat in (("an-uong", "Phở Thử", "quán ăn, nhà hàng", .001), ("an-uong", "Cà Phê Thử", "quán cà phê, cà phê", .002), ("an-uong", "Căng tin", "quán ăn", .0005),
                              ("an-uong", "Quán Xa", "quán ăn", .05), ("y-te", "Bệnh viện Thử", "", .003), ("hanh-chinh", "UBND", "", .001)):
    with app.app_context():
        db.ex("INSERT INTO pois(category,name,tags,lat,lng,status) VALUES(?,?,?,?,?,'published')", (cat, name, tags, b["lat"] + dlat, b["lng"]))
sb_campus._near.clear()
near = c.get(f"/api/public/sb/{S}/nearby").get_json()["items"]
got = {p["name"]: p for p in near}
check(got["Phở Thử"]["kind"] == "food" and got["Cà Phê Thử"]["kind"] == "cafe" and got["Bệnh viện Thử"]["kind"] == "health", "chia nhóm quán ăn, cà phê, y tế")
check(not {"Căng tin", "Quán Xa", "UBND"} & set(got), "bỏ căng tin nơi khác, chỗ quá 2 km, trụ sở hành chính")
check(near == sorted(near, key=lambda p: p["distance"]) and all(p["qr"] and p["walk_min"] for p in near), "gần trước, có số phút đi bộ và QR chỉ đường")
check(c.get("/api/public/sb/ocean-park/nearby").status_code == 404, "chỉ trường học có danh sách này")

# --- Mai
rules = sb_mai._campus_rules(S)
check("KHÔNG có và không xem được" in rules and sb_mai._campus_rules("ocean-park") == "", "Mai ở trường có quy tắc riêng, Ocean Park giữ nguyên")
check("Trường:" in sb_mai.chat_context(S) and "Chủ đầu tư: None" not in sb_mai.chat_context(S), "dữ liệu cho Mai mô tả trường, không phải toà nhà")
for ques in ("Xem điểm thi ở đâu", "Học phí kỳ này bao nhiêu", "lịch học của tôi hôm nay"):
    a = sb_mai.answer(S, ques)
    assert a["kind"] == "answer" and "Mai không xem được" in a["text"], (ques, a)
check(True, "hỏi điểm, học phí, lịch học: nói thẳng Mai không xem được, chỉ về nhà trường")
check(sb_mai.answer(S, "Liên hệ tuyển sinh ở đâu")["id"] == "admission", "hỏi tuyển sinh ra đúng liên hệ")
check(all("quang cao" not in " ".join(x["k"]) and "tang 13" not in x["k"] for x in sb.faq(b)), "không lẫn câu của toà nhà văn phòng")
check(any("tang 13" in x["k"] for x in sb.faq(op)), "câu hỏi của Ocean Park vẫn đủ")

# --- quét QR cạnh Mai: điện thoại mở trợ lý riêng, giữ lịch sử
h = c.post("/api/public/guest/handoff", json={"b": S, "screen": "DDU-01", "msgs": [{"q": "a?", "a": "b", "t": int(time.time())}]}).get_json()
g1 = c.get("/api/public/guest/" + h["token"]).get_json()
check(g1["mode"] == "general" and g1["campus"] is True and len(g1["msgs"]) == 1 and g1["suggested"][0] == b["campus"]["prompts"][0]["vi"], "điện thoại mở trợ lý riêng, còn lịch sử, có gợi ý cho sinh viên")
h2 = c.post("/api/public/guest/handoff", json={"b": "ocean-park", "screen": "OP-01", "msgs": []}).get_json()
check(c.get("/api/public/guest/" + h2["token"]).get_json()["mode"] == "building", "khách ở Ocean Park vẫn gặp lễ tân toà nhà")
seen = {}
x24_guest._ask_general = lambda q_, lang, hist, geo=None, uid=None, playing=False: seen.update(geo=geo) or {"ok": True, "kind": "general", "text": "x", "links": []}
c.post(f"/api/public/guest/{h['token']}/ask", json={"q": "quán ăn gần đây"})
check(seen["geo"] == [b["lat"], b["lng"]], "chưa có vị trí điện thoại: Mai hiểu khách đang ở trường")
c.post(f"/api/public/guest/{h['token']}/ask", json={"q": "quán ăn gần đây", "geo": [21.03, 105.85]})
check(seen["geo"] == [21.03, 105.85], "có vị trí điện thoại thì dùng vị trí thật")
with app.app_context():
    db.ex("UPDATE x24_guest_chats SET created_at=created_at-7200 WHERE token=?", (h["token"],))
c.post(f"/api/public/guest/{h['token']}/ask", json={"q": "quán ăn gần đây"})
check(seen["geo"] is None, "sau 45 phút không giả định khách còn ở trường")

# --- đối tác đặt được quảng cáo lên màn của trường; hồ sơ vẫn có khoá partner_ads khi cần
with app.app_context():
    for code in ("DDU-01", "DDU-02", "OP-01"):
        db.ex("INSERT INTO devices(code,name,active,created_at) VALUES(?,?,1,?)", (code, code, int(time.time())))
    codes = sb.go_codes()
nets = c.get("/api/public/sb/networks").get_json()["groups"]
check({"OP-01", "DDU-01", "DDU-02"} <= set(codes), "đối tác tự chọn được màn của trường")
check(sb.partner_ads({"partner_ads": False}) is False, "hồ sơ vẫn khoá được khi cần")
check(any("DDU-01" in g["codes"] for g in nets) and any("OP-01" in g["codes"] for g in nets), "màn trường nằm trong nhóm màn bán quảng cáo")
venues = go_venue.building_screens()
check(venues["DDU-01"]["partner_ads"] is True and venues["OP-01"]["partner_ads"] is True, "đối tác chọn được màn trường")
# --- câu có sẵn "Làm sao quảng cáo trên màn hình này?" trên kiosk; /admin viết lại được
import sb_mai
with app.app_context():
    kb = sb_mai.kiosk_kb("dong-do")
    first = kb["suggested"][0]; it = next(x for x in kb["items"] if x["id"] == first["id"])
    check(first["vi"] == "Làm sao quảng cáo trên màn hình này?" and it["qr"] == "partner" and "99.000" in it["a"], "kiosk có sẵn câu hỏi về quảng cáo, kèm mã QR")
    import go_logic
    check(go_logic.price(1, False, 15, 1, 1)[1] == 99000, "giá Mai nói khớp giá trang đặt quảng cáo")
    for qn in ("giá quảng cáo ở đây bao nhiêu", "tôi muốn đăng quảng cáo", "lam sao quang cao tren man hinh nay"):
        check((sb_mai.match(qn, kb["items"]) or {}).get("id") == "ads", f"mất mạng vẫn trả lời: {qn}")
    if sb_mai.enabled():
        sb_mai.save_answer("dong-do", ["Làm sao quảng cáo trên màn hình này?"], [], "Câu Giang viết lại.", "", "", "nhập tay", "t")
        kb = sb_mai.kiosk_kb("dong-do"); it = next(x for x in kb["items"] if x["id"] == kb["suggested"][0]["id"])
        check(it["a"] == "Câu Giang viết lại." and it["qr"] == "partner", "câu viết ở /admin thay câu gốc trên nút gợi ý, vẫn có mã QR")
# --- trang /download: thẻ Đông Đô là app SB mới nhất, tệp cũ không còn
import device_v1
os.environ["XANH24_DOWNLOAD_PIN"] = "123456"
with app.app_context():
    for vc, vn, ch in ((1001, "0.3.0.1", "stable"), (1002, "0.3.0.2", "pilot")):
        db.ex("INSERT INTO dv_releases(app,channel,version_code,version_name,sha256,signer_sha256,size,storage,path,notes,active,created_at,created_by) "
              "VALUES('go-sb',?,?,?,'a','b',97882,'supabase',?,'',1,?,'t')", (ch, vc, vn, f"go-sb/{vc}.apk", int(time.time())))
check(c.get("/api/download/files").status_code == 401, "chưa nhập PIN thì không thấy tệp")
c.post("/api/download/login", json={"pin": "123456"})
files = c.get("/api/download/files").get_json()["files"]
dd = [f for f in files if "Đông Đô" in f["title"]]
check(len(dd) == 1 and dd[0]["version"] == "0.3.0.2" and dd[0]["name"] == "LCD_kiosk_Dong_Do_ver_0.3.0.2.apk", "trang tải có một thẻ Đông Đô, bản mới nhất")
op = next((f for f in files if f["id"] == "ocean-park"), None)
check(op and op["name"] == "LCD_kiosk_Ocean_Park_ver_0.3.0.2.apk" and "Ocean Park" in op["title"] and op["codes"] == ["OP-01"] and dd[0]["codes"] == ["DDU-01", "DDU-02"],
      "Ocean Park có thẻ và tên tệp riêng, mỗi thẻ ghi mã màn cần ghép")
check(op["url"] != dd[0]["url"] and not any(f["id"].startswith("go-sb-") for f in files), "không còn thẻ SB chung dễ nhầm")
check(c.get("/api/download/file/dong-do-2.0.0").status_code == 404, "tệp Đông Đô 2.0.0 cũ không tải được nữa")
device_v1.release_url = lambda r: f"https://x.supabase.co/sign/{r['path']}?token=t"
check(c.get("/api/download/release/%s?site=dong-do" % dd[0]["url"].split("/")[4]).headers["Location"] == "https://x.supabase.co/sign/go-sb/1002.apk?token=t&download=LCD_kiosk_Dong_Do_ver_0.3.0.2.apk", "link cũ tải đúng tệp đã ký, tên tệp mang tên Đông Đô")
import hashlib, io, urllib.request
asked, open0 = [], urllib.request.urlopen
urllib.request.urlopen = lambda u, timeout=0: (asked.append(u), io.BytesIO(b"apk-dong-do"))[1]
check(c.get(dd[0]["url"]).status_code == 503, "tệp sai mã sha256 thì không phát")
with app.app_context():
    db.ex("UPDATE dv_releases SET sha256=? WHERE version_code=1002", (hashlib.sha256(b"apk-dong-do").hexdigest(),))
r = app.test_client().get(dd[0]["url"])
urllib.request.urlopen = open0
check(r.status_code == 200 and r.data == b"apk-dong-do" and "go-sb/1002.apk" in asked[-1] and "LCD_kiosk_Dong_Do_ver_0.3.0.2.apk" in r.headers["Content-Disposition"], "tải thẳng từ xanh24.com, không cần cookie, tên tệp mang tên Đông Đô")
print(f"OK {ok} kiểm tra")
