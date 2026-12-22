"""Tin của trường trên màn chờ (server/campus_news.py): đọc danh sách, lọc, biên tập, ẩn hiện, và chiều màn của từng kiosk. Không gọi mạng."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ.update(XANH24_DEVICE_V1="1", XANH24_MAI="1", XANH24_EVENTS="1", XANH24_GUEST="1", CRON_SECRET="cr0n")
for k in ("XANH24_SB", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import campus_news as cn, sb, sb_campus, sb_mai, x24_events_auto as ea

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

S, W = "dong-do", "https://hdiu.edu.vn/"
day = lambda k: time.strftime("%d-%m-%Y", time.gmtime(time.time() + 25200 + k * 86400))
dm = lambda k: time.strftime("%d/%m/%Y", time.gmtime(time.time() + 25200 + k * 86400))
def row(slug, nid, k, des=""):
    u = f"{W}tin-tuc/{slug}-{nid}.html"
    return (f'<div class="row"><a class="x" href="{u}"><img data-src="uploads/{nid}.jpg"></a><a href="{u}">Bài {nid}</a>'
            f'<p class="info"><span class="date"><i></i> <span> {day(k)} </span></span></p><div>{des}</div></div>')
menu = f'<a href="{W}tin-tuc/gioi-thieu-chung-9006.html">Giới thiệu</a><a href="{W}danh-muc/x-30.html">x</a>'
def art(title, body, img="uploads/images/a.jpg"):
    return (f'<html><head><title>{title}</title><meta property="og:title" content="{title}"><meta property="og:description" content="{title}">'
            f'<meta property="og:image" content="{W}{img}"></head><body>{menu}<p>Mục menu dài không liên quan gì tới bài viết này, chỉ là chữ ở đầu trang web.</p>'
            f'<h3 class="blog-details-title mb-20">{title}</h3><p>{body}</p><img src="/uploads/images/b.jpg"><img src="https://scontent.fbcdn.net/c.jpg">'
            f'<h3>Bình luận (0)</h3><p>Bài viết liên quan 999 tin khác hoàn toàn không thuộc bài viết này đâu nhé các bạn.</p></body></html>')
up = dm(3)
PAGES = {
    W: menu + row("toan-van-sau-bao-ve-luan-an", 9012, 0) + row("le-ra-quan-thuc-tap", 9011, -1, f"Sự kiện ngày {dm(-9)}") + row("ngay-hoi-viec-lam", 9010, -1)
       + row("tuyen-sinh-cu", 8800, -120),
    W + "danh-muc/tin-tuc-su-kien-30.html": menu + "".join(f'<a href="{W}tin-tuc/bai-{i}-{i}.html">b</a> {dm(-300)}' for i in (9011, 9005, 8700)),
    W + "danh-muc/hoat-dong-sinh-vien-108.html": menu + f'<a href="{W}tin-tuc/bai-9005-9005.html">b</a><a href="https://trang-khac.vn/tin-tuc/gia-9020.html">g</a>',
    "9012": art("Toàn văn sau bảo vệ luận án của NCS A", "Nội dung luận án rất dài, không phù hợp để đưa lên màn hình chờ của kiosk."),
    "9011": art("Lễ ra quân thực tập", "Sáng 20/12, trường tổ chức lễ ra quân cho 45 sinh viên thực tập tại doanh nghiệp đối tác."),
    "9010": art("NGÀY HỘI VIỆC LÀM 2026", f"Ngày hội việc làm diễn ra lúc 8h30 ngày {up} tại sảnh tầng 1, có 12 doanh nghiệp tham gia tuyển dụng."),
    "9005": art("Bài không ghi ngày", "Bài này chỉ có trong trang danh mục, không ghi ngày đăng nhưng mã bài vẫn còn mới."),
}
got = []
def fake_fetch(url, binary=False, **kw):
    got.append(url)
    if url in PAGES:
        return PAGES[url], "text/html", url
    k = url.rsplit("-", 1)[-1].split(".")[0]
    if k in PAGES:
        return PAGES[k], "text/html", url
    raise OSError("404")
ea.fetch = fake_fetch
pics = []
ea.pick_image = lambda us: pics.append(us[0]) or "/media/x.webp"
cn._wait = lambda c: None
b = sb.building(S)[0]

with app.app_context():
    con = cn.conf(b)
    L = cn.links(con, PAGES[W], W)
    check(set(L) == {9012, 9011, 9010, 9006, 8800} and L[9006]["date"] is None, "đọc link bài và mã bài từ trang chủ")
    check(time.strftime("%d-%m-%Y", time.gmtime(L[9011]["date"] + 25200)) == day(-1), "ngày đăng lấy đúng chỗ, không nhầm ngày trong mô tả")
    check(cn.conf(sb.building("ocean-park")[0]) is None and cn.public(sb.building("ocean-park")[0]) == [], "toà nhà văn phòng không có mục này")

    # --- không có AI: dùng lời của chính trang trường
    r = cn.run(b)
    st = cn.store(S)
    ids = [x["id"] for x in st["items"]]
    check(r["ok"] and ids == [9011, 9010, 9005], f"chỉ nhận bài mới; bỏ luận án, bài cũ, mục menu, trang khác ({ids})")
    check(st["seen"]["9012"]["why"] == "loại bài không chiếu" and r["skipped"] == 1, "bài bị bỏ có ghi lý do")
    x = st["items"][0]
    check(x["by"] == "goc" and x["title"] == "Lễ ra quân thực tập" and x["summary"].startswith("Sáng 20/12"), "mô tả lặp tiêu đề thì lấy đoạn đầu của bài")
    check(all("fbcdn" not in p for p in pics) and pics[0] == W + "uploads/images/a.jpg", "ảnh lấy từ trang trường, ảnh đại diện trước")
    n = len(got); r2 = cn.run(b)
    check(r2["added"] == 0 and len(got) == n + 3, "lượt sau chỉ đọc trang danh sách, không đọc lại bài cũ")

    raw = cn.read(con, W + "tin-tuc/ngay-hoi-viec-lam-9010.html")
    check("menu dài" not in raw["text"] and "liên quan" not in raw["text"] and "12 doanh nghiệp" in raw["text"], "chỉ đọc phần bài, bỏ menu và bài liên quan")

    # --- toàn văn
    H = (f'<h3>Tên bài</h3><p>Đoạn một của bài.</p><p><strong>Đề mục</strong></p><p>Đoạn <b>hai</b> &amp; hết.</p><ul><li>Ý một</li><li>Ý hai</li></ul>'
         f'<p><img src="/uploads/images/b.jpg"><br>Nguồn: Báo X</p><img src="https://khac.vn/z.jpg"><script>alert(1)</script><p>Link báo chí:</p><p><a href="#">https://bao.vn/1</a></p>')
    bl = cn.blocks(con, H, W, "Tên bài")
    check([(y["k"], y.get("t") or y["src"]) for y in bl] == [("p", "Đoạn một của bài."), ("h", "Đề mục"), ("p", "Đoạn hai & hết."), ("li", "Ý một"), ("li", "Ý hai"),
          ("img", W + "uploads/images/b.jpg"), ("cap", "Nguồn: Báo X")], "tách bài thành đoạn, đề mục, ảnh; bỏ tiêu đề lặp, link trần, ảnh trang khác, mã script")
    a = cn.article_public(b, 9011)
    check(a["body"][0] == {"k": "p", "t": "Sáng 20/12, trường tổ chức lễ ra quân cho 45 sinh viên thực tập tại doanh nghiệp đối tác."} and all(y.get("t") or y["url"] == "/media/x.webp" for y in a["body"]), "có toàn văn của tin")
    check(cn.article_public(b, 9012) is None, "bài không chiếu thì không đọc được")
    db.ex("DELETE FROM settings WHERE key=?", (cn._bkey(S, 9011),))
    keep = PAGES.pop("9011"); cn.run(b)
    check(cn.body_of(S, 9011) is None, "đọc bài lỗi thì chưa chốt")
    PAGES["9011"] = keep; cn.run(b)
    check(cn.body_of(S, 9011)["blocks"], "tin cũ chưa có toàn văn được đọc bù ở lượt sau")
    check(not any(k.startswith("campus_news_body") for k in db.all_settings()), "toàn văn không lẫn vào danh sách cài đặt chung")

    # --- có AI
    sb_mai.ai_key = lambda: "k"
    iso = lambda k: time.strftime("%Y-%m-%d", time.gmtime(time.time() + 25200 + k * 86400))
    base = {"show": True, "kind": "su-kien", "title": "Ngày hội việc làm 2026", "summary": "12 doanh nghiệp tuyển dụng ngay tại sảnh tầng 1.", "event_date": iso(3), "event_end": None, "event_time": "08:30", "place": "Sảnh tầng 1"}
    ans = {}
    sb_mai._claude = lambda body, timeout=0: {"content": [{"type": "text", "text": json.dumps(ans)}]}
    t = db.now()
    def ed(**kw):
        ans.clear(); ans.update(base, **kw); return cn.edit(raw, t)
    it, _ = ed()
    check(it["by"] == "ai" and it["kind"] == "su-kien" and it["place"] == "Sảnh tầng 1" and it["event_hm"], "AI viết lại, có ngày giờ và nơi diễn ra")
    check(time.strftime("%H:%M", time.gmtime(it["event_at"] + 25200)) == "08:30", "đúng giờ Việt Nam")
    it, _ = ed(summary="Có 50 doanh nghiệp tham gia.")
    check(it["by"] == "goc" and "50" not in it["summary"], "AI tự thêm số thì bỏ, dùng lời gốc")
    it, _ = ed(event_date=iso(9))
    check(it["event_at"] is None, "ngày sự kiện không có trong bài thì không hiện")
    check(ed(show=False, why="tin buồn") == (None, "tin buồn"), "AI thấy không hợp màn chờ thì bỏ")
    def boom(*a, **k): raise sb_mai.AIError("hết tiền")
    ans.clear(); ans.update(base, title="Lễ ra quân", summary="45 sinh viên bắt đầu thực tập.", event_date=None, event_time=None)
    was = db.get_setting("campus_news:" + S)
    cn.run(b)
    y = next(x for x in cn.store(S)["items"] if x["id"] == 9011)
    check(y["by"] == "ai" and y["title"] == "Lễ ra quân" and y["image"] and y["url"] and y["src_title"] == "Lễ ra quân thực tập", "tin đang dùng lời gốc được AI biên tập lại, giữ ảnh và link")
    db.set_setting("campus_news:" + S, was)
    sb_mai._claude = lambda body, timeout=0: {"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"show": true, "ti'}]}
    check(cn.edit(raw, t)[0]["by"] == "goc", "AI trả lời dở dang thì dùng lời gốc")
    sb_mai._claude = boom
    check(cn.edit(raw, t)[0]["by"] == "goc", "AI lỗi vẫn có tin")
    sb_mai.ai_key = lambda: ""

    # --- thứ tự và hết hạn
    st = cn.store(S)
    for x in st["items"]:
        if x["id"] == 9010:
            x.update(event_at=t + 3 * 86400, event_end=None, event_hm=True, place="Sảnh tầng 1")
    db.set_setting("campus_news:" + S, st)
    p = cn.public(b)
    check([x["id"] for x in p] == [9010, 9011, 9005] and p[0]["qr"] and p[0]["event_at"], "sự kiện sắp tới đứng trước, có mã QR")
    p = cn.public(b, t + 5 * 86400)
    check([x["id"] for x in p] == [9011, 9010, 9005] and p[1]["event_at"] is None, "sự kiện đã qua thành tin thường")
    check(cn.public(b, t + 60 * 86400) == [], "tin quá cũ tự rút khỏi màn chờ")
    check("Ngày hội" in sb_campus.brief(b) or "NGÀY HỘI" in sb_campus.brief(b), "Mai biết tin mới của trường")

j = c.get(f"/api/public/sb/{S}/bundle?device=DDU-01").get_json()
check(len(j["campus"]["news"]) == 3 and "url" not in j["campus"]["news"][0], "gói dữ liệu kiosk có tin")
loc = lambda k: c.get(f"/c/{S}/{k}").headers["Location"]
check(loc("tin-9011") == W + "tin-tuc/le-ra-quan-thuc-tap-9011.html" and loc("tin-1") == W and loc("tin-x") == "/", "mã QR mở đúng bài gốc trên trang của trường")
check("campus" not in c.get("/api/public/sb/ocean-park/bundle").get_json(), "Ocean Park không đổi")

r = c.get(f"/api/public/sb/{S}/news")
check([x["id"] for x in r.get_json()["items"]] == [9010, 9011, 9005] and "qr" not in r.get_json()["items"][0], "điện thoại đọc được danh sách tin")
r = c.get(f"/api/public/sb/{S}/news/9011").get_json()
check(r["body"] and r["url"].startswith(W) and c.get(f"/api/public/sb/{S}/news/1").status_code == 404 and c.get("/api/public/sb/ocean-park/news").status_code == 404, "đọc một tin kèm toàn văn")
check(c.get(f"/truong/{S}").status_code == 200 and c.get(f"/truong/{S}/9011").status_code == 200 and c.get("/truong/ocean-park").status_code == 404, "trang tin của trường trên điện thoại")
check(loc("theo-doi").startswith(f"/events/?login=1&next=/truong/{S}&utm_"), "mã QR chân bài mở đăng nhập rồi về trang tin của trường")

# --- quản trị
check(c.get(f"/api/admin/campus-news/{S}").status_code == 401 and c.post(f"/api/admin/campus-news/{S}/scan").status_code == 401, "phải đăng nhập quản trị")
check(c.get("/api/public/campus-news/cron").status_code == 401 and c.get("/api/public/campus-news/cron", headers={"Authorization": "Bearer cr0n"}).get_json()["runs"][S]["ok"], "lịch quét cần mã")
H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).get_json()["token"]}
check(c.put(f"/api/admin/campus-news/{S}/9011", json={"hidden": True}, headers=H).status_code == 200, "ẩn một tin")
news = lambda: [x["id"] for x in c.get(f"/api/public/sb/{S}/bundle").get_json()["campus"]["news"]]
check(news() == [9010, 9005], "tin đã ẩn không còn trên kiosk")
check(c.post(f"/api/admin/campus-news/{S}/scan", headers=H).get_json()["added"] == 0 and news() == [9010, 9005], "quét lại không làm tin đã ẩn hiện ra")
a = c.get(f"/api/admin/campus-news/{S}", headers=H).get_json()
check([x["on"] for x in a["items"]] == [False, True, True] and a["last"]["at"], "trang quản trị thấy tin nào đang chiếu")
c.put(f"/api/admin/campus-news/{S}/9011", json={"hidden": False}, headers=H)
check(9011 in news() and c.put(f"/api/admin/campus-news/{S}/1", json={"hidden": True}, headers=H).status_code == 404, "hiện lại được")
PAGES.pop(W)
with app.app_context():
    r = cn.run(b)
check(len(news()) == 3 and r["errors"], "trang trường lỗi thì tin cũ vẫn còn")

# --- chiều màn của từng kiosk (Đội màn hình)
with app.app_context():
    t = db.now()
    if not db.q("SELECT 1 FROM devices WHERE code='DDU-01'"):
        db.ex("INSERT INTO devices(code,name,config,active,created_at) VALUES('DDU-01','Kiosk Đông Đô','{}',1,?)", (t,))
    cols = [r["name"] for r in db.q("PRAGMA table_info(dv_devices)")]
    v = {"uid": "u1", "device_code": "DDU-01", "profile": "sb", "status": "active", "channel": "stable", "paired_at": t, "pubkey": "x", "public_key": "x", "created_at": t, "info": "{}", "metrics": "{}"}
    v = {k: v[k] for k in v if k in cols}
    db.ex(f"INSERT INTO dv_devices({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values()))
    check(sb.screen_info("DDU-01")[1]["orientation"] == "portrait", "mặc định theo hồ sơ: màn dọc")
check(c.put("/api/admin/fleet/u1", json={"orient": "landscape"}, headers=H).status_code == 200, "chọn màn ngang ở Đội màn hình")
with app.app_context():
    import device_v1
    dv = db.q("SELECT * FROM dv_devices WHERE uid='u1'", one=True)
    check(sb.screen_info("DDU-01")[1]["orientation"] == "landscape" and sb.screen_info("DDU-01")[1]["name"], "kiosk nhận màn ngang, giữ các thông tin khác")
fl = [x for x in c.get("/api/admin/fleet", headers=H).get_json()["items"] if x["code"] == "DDU-01"][0]
check(fl["orient"] == "landscape", "Đội màn hình nhớ lựa chọn")
check(fl["building"] == S and fl["campus_news"] is True, "Đội màn hình có mục tin của trường cho màn của trường")
check(c.put("/api/admin/fleet/u1", json={"orient": "xoay"}, headers=H).status_code == 400, "giá trị lạ bị từ chối")
c.put("/api/admin/fleet/u1", json={"orient": ""}, headers=H)
with app.app_context():
    check(sb.screen_info("DDU-01")[1]["orientation"] == "portrait", "bỏ chọn thì về theo hồ sơ")
print(f"OK {ok} kiểm tra")
