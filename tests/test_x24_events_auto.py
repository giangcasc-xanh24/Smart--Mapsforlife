"""Thu thập + AI biên tập sự kiện Hà Nội, lưu / thích / gợi ý trên xanh24.com/events (không gọi mạng thật: trang nguồn và AI giả lập)."""
import io, json, os, sys, tempfile, time, urllib.robotparser
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_EVENTS": "1", "XANH24_EVENTS_AUTO": "1", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai as M
import x24_events_auto as A
from PIL import Image

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
t0 = int(time.time())
iso = lambda ts: time.strftime("%Y-%m-%dT%H:%M:00+07:00", time.gmtime(ts + 7 * 3600))

# --- nguồn mặc định
srcs = c.get("/api/admin/x24-events/auto", headers=H).json["sources"]
check(len(srcs) == len(A.DEFAULT_SOURCES) + 2 and any(s["name"] == "Ticketbox" for s in srcs)
      and {x["kind"] for x in srcs} >= {"places", "calendar"}, "tạo sẵn các nguồn mặc định (Ticketbox, Saigoneer, cổng Sở..., tin theo địa điểm, lịch lễ hội)")
db.ex("UPDATE x24_event_sources SET enabled=0 WHERE kind IN ('places','calendar')")  # thử riêng ở cuối
check(all(x["interval_min"] == 120 for x in srcs if x["kind"] != "calendar") and not any("hanoigrapevine.com/events" in x["list_url"] or "elleman" in x["list_url"] for x in srcs),
      "nguồn mặc định quét mỗi 2 giờ, bỏ link chết (Grapevine, Elle Man)")
# nguồn cũ (5 giờ, link chết) được sửa một lần khi khởi động
_cn = db.connect()
_cn.execute("DELETE FROM settings WHERE key='events_src_v2'")
_cn.execute("UPDATE x24_event_sources SET interval_min=300")
_cn.execute("INSERT INTO x24_event_sources(name,kind,list_url,link_re,enabled,interval_min,created_at) VALUES('Hanoi Grapevine','html','https://hanoigrapevine.com/events/','',1,300,0)")
_cn.execute("INSERT INTO x24_event_sources(name,kind,list_url,link_re,enabled,interval_min,created_at) VALUES('Elle Man','html','https://www.elleman.vn/su-kien/','',1,300,0)")
_cn.commit(); A._migrate_sources(_cn)
_rows = [dict(r) for r in _cn.execute("SELECT name,list_url,enabled,interval_min FROM x24_event_sources").fetchall()]
_cn.execute("UPDATE x24_event_sources SET interval_min=300 WHERE name='Ticketbox'"); _cn.commit(); A._migrate_sources(_cn)
_tb = _cn.execute("SELECT interval_min FROM x24_event_sources WHERE name='Ticketbox'").fetchone()[0]
_cn.execute("DELETE FROM x24_event_sources WHERE created_at=0"); _cn.commit(); _cn.close()
check(all(r["interval_min"] == 120 for r in _rows) and any(r["list_url"] == "https://saigoneer.com/hanoi-events" and r["enabled"] for r in _rows)
      and any(r["name"] == "Elle Man" and not r["enabled"] for r in _rows) and _tb == 300,
      "nguồn cũ: 5 giờ → 2 giờ, Grapevine → Saigoneer, Elle Man tắt; chỉ sửa một lần (admin đặt lại 300 vẫn giữ)")
# máy cũ (đã chạy v2, chưa có nguồn mới trong danh sách Giang gửi) → thêm một lần, không trùng, admin xoá rồi không thêm lại
_cn = db.connect()
_new = [u for _, _, u, _ in A.EXTRA_SOURCES_V3]
_cn.execute("DELETE FROM x24_event_sources WHERE list_url IN (%s)" % ",".join("?" * len(_new)), _new)
_cn.execute("DELETE FROM settings WHERE key='events_src_v3'"); _cn.commit()
A._migrate_sources(_cn)
_n1 = _cn.execute("SELECT COUNT(*) FROM x24_event_sources WHERE list_url IN (%s)" % ",".join("?" * len(_new)), _new).fetchone()[0]
_cn.execute("DELETE FROM x24_event_sources WHERE list_url=?", (_new[0],)); _cn.commit(); A._migrate_sources(_cn)
_n2 = _cn.execute("SELECT COUNT(*) FROM x24_event_sources WHERE list_url IN (%s)" % ",".join("?" * len(_new)), _new).fetchone()[0]
_cn.close()
check(_n1 == len(_new) and _n2 == len(_new) - 1, "thêm nguồn mới (Ticketgo, Noise Hanoi, Grapevine, VEC, Thăng Long, Hà Nội Online) đúng một lần")
import re as _re
check(_re.search(A.TICKETGO_RE, "https://ticketgo.vn/event/circus-bamboo-my-village") and _re.search(A.EXTRA_SOURCES_V3[2][3], "https://hanoigrapevine.com/vi/2026/12/trien-lam-abc/")
      and not _re.search(A.TICKETGO_RE, "https://ticketgo.vn/su-kien-da-dien-ra") and not _re.search(A.TICKETGO_RE, "https://ticketgo.vn/event/category/am-nhac")
      and _re.search(A.SAIGONEER_RE, "https://saigoneer.com/saigon-events/296-hanoi-events/24945-musical-les-miserables")
      and not _re.search(A.SAIGONEER_RE, "https://saigoneer.com/saigon-events/296-hanoi-events?start=20"), "mẫu link bài của nguồn mới")
# v4: máy đã có nguồn cũ (sau "Chạy ngay" 12/12) → tắt nguồn chết, sửa link Saigoneer / Sở VH&TT / Ticketgo, đúng một lần
_cn = db.connect()
_cn.execute("DELETE FROM settings WHERE key='events_src_v4'")
for _nm, _u in [("iVé", "https://ive.vn/"), ("Metaticket", "https://metaticket.vn/"), ("Noise", "https://www.noisehanoi.com/gigs"),
                ("TL", "https://thanglong.chinhphu.vn/"), ("HNO", "https://hanoionline.vn/"), ("Sai", "https://saigoneer.com/hanoi-events"),
                ("So", "https://sovhtt.hanoi.gov.vn/"), ("Ticketgo", "https://ticketgo.vn/")]:
    _cn.execute("DELETE FROM x24_event_sources WHERE list_url=?", (_u,))
    _cn.execute("INSERT INTO x24_event_sources(name,kind,list_url,link_re,enabled,interval_min,created_at) VALUES(?,'html',?,'',1,120,1)", (_nm, _u))
_cn.execute("DELETE FROM x24_event_sources WHERE list_url LIKE 'https://ticketgo.vn/event/category/%' OR list_url=? OR list_url=?",
            (A.SAIGONEER_URL, "https://sovhtt.hanoi.gov.vn/feed/"))
_cn.commit(); A._migrate_sources(_cn)
_v = {r["name"]: dict(r) for r in _cn.execute("SELECT name,kind,list_url,link_re,enabled,last_error FROM x24_event_sources WHERE created_at IN (1) OR list_url LIKE 'https://ticketgo.vn/%'").fetchall()}
_cn.execute("UPDATE x24_event_sources SET enabled=1 WHERE name='iVé'"); _cn.commit(); A._migrate_sources(_cn)
_again = _cn.execute("SELECT enabled FROM x24_event_sources WHERE name='iVé'").fetchone()[0]
_cn.execute("DELETE FROM x24_event_sources WHERE created_at=1"); _cn.commit(); _cn.close()
check(all(not _v[n]["enabled"] and "tắt" in _v[n]["last_error"] for n in ("iVé", "Metaticket", "Noise", "TL", "HNO"))
      and _v["Sai"]["enabled"] and _v["Sai"]["list_url"] == A.SAIGONEER_URL
      and _v["So"]["kind"] == "rss" and _v["So"]["list_url"].endswith("/feed/")
      and _v["Ticketgo – Âm nhạc"]["link_re"] == A.TICKETGO_RE and "Ticketgo – Văn hoá nghệ thuật" in _v and _again == 1,
      "v4: tắt iVé/Metaticket/Noise/Thăng Long/HN Online, sửa Saigoneer, Sở VH&TT → RSS, Ticketgo theo chuyên mục; admin bật lại vẫn giữ")
# trang dựng bằng JS: link nằm trong JSON của trang
_js = '<html><body><div id="__next"></div><script id="__NEXT_DATA__">{"events":[{"url":"https:\\/\\/ticketbox.vn\\/live-concert-abc-24567"},{"slug":"/hoa-nhac-mua-dong-24568"},{"img":"/_next/static/x-1.js"}]}</script></body></html>'
_l = A.discover({"kind": "html", "link_re": r"ticketbox\.vn/[a-z0-9-]+-\d+"}, _js, "https://ticketbox.vn/search?q=x")
check(_l == ["https://ticketbox.vn/live-concert-abc-24567", "https://ticketbox.vn/hoa-nhac-mua-dong-24568"], "lấy link sự kiện nằm trong dữ liệu JSON (Ticketbox)")
# lỗi nguồn có lời giải thích + thử lại qua IPv4 khi Errno 16
check("chặn" in A.explain("HTTPError: HTTP Error 403: Forbidden") and "sửa link" in A.explain("HTTPError: HTTP Error 404: Not Found")
      and "www." in A.explain("certificate verify failed: Hostname mismatch") and "thử lại" in A.explain("URLError: <urlopen error [Errno 16] Device or resource busy>")
      and A.explain("") == "", "giải thích lỗi nguồn cho admin (403/404/SSL/Errno 16)")
import urllib.request as _ur, urllib.error as _ue
_orig_open, _orig_v4 = _ur.urlopen, A._v4
class _V4:
    def __init__(s): s.n = 0
    def open(s, req, timeout=None): s.n += 1; return "v4-ok"
_busy = lambda req, timeout=None: (_ for _ in ()).throw(_ue.URLError(OSError(16, "Device or resource busy")))
A._v4 = _V4(); _ur.urlopen = _busy
_r = A._open(_ur.Request("https://ive.vn/"), 5)
_ur.urlopen = lambda req, timeout=None: (_ for _ in ()).throw(_ue.HTTPError(req.full_url, 403, "Forbidden", {}, None))
try:
    A._open(_ur.Request("https://cticket.vn/"), 5); _h = False
except _ue.HTTPError:
    _h = True
_ur.urlopen, A._v4 = _orig_open, _orig_v4
check(_r == "v4-ok" and _h, "Errno 16 → tự thử lại qua IPv4; lỗi 403 không thử lại")
srcs = c.get("/api/admin/x24-events/auto", headers=H).json["sources"]
check(all("hint" in x for x in srcs), "API nguồn trả kèm gợi ý xử lý lỗi")

# --- trang giả lập
def jpg(w, h, color=(200, 80, 40)):  # ảnh "thật": nhiều màu (ảnh một màu bị coi là logo)
    im = Image.blend(Image.new("RGB", (w, h), color), Image.effect_noise((w, h), 90).convert("RGB"), 0.6)
    b = io.BytesIO(); im.save(b, "JPEG"); return b.getvalue()
def flatjpg(w, h):  # chữ cam trên nền trắng như logo Eventbrite
    from PIL import ImageDraw
    im = Image.new("RGB", (w, h), (255, 255, 255)); ImageDraw.Draw(im).rectangle((w // 5, h // 3, w * 4 // 5, h // 2), fill=(240, 85, 55))
    b = io.BytesIO(); im.save(b, "JPEG"); return b.getvalue()

LIST = """<html><body><a href="/live-concert-ha-noi-12345">Concert</a><a href="/expo-2027-99999">Expo</a>
<a href="/search?q=x">search</a><a href="https://other.vn/live-concert-1">ngoài</a><a href="/old-show-55555">Cũ</a>
<a href="/live-concert-ha-noi-12345?utm_source=fb">trùng</a></body></html>"""
def detail(title, start, img):
    ld = {"@context": "https://schema.org", "@type": "MusicEvent", "name": title, "startDate": start,
          "location": {"@type": "Place", "name": "Cung Điền kinh Mỹ Đình", "address": "Lê Đức Thọ, Nam Từ Liêm, Hà Nội"},
          "offers": {"price": "500000", "priceCurrency": "VND"}, "image": img}
    return f"""<html><head><title>{title}</title><meta property="og:image" content="{img}">
<script type="application/ld+json">{json.dumps(ld)}</script></head><body><nav>menu</nav><h1>{title}</h1>
<p>Đêm nhạc lớn nhất năm tại Hà Nội với nhiều ca sĩ.</p><img src="/logo.png"><footer>chân trang</footer></body></html>"""
PAGES = {
    "https://tix.test/hn": (LIST, "text/html"),
    "https://tix.test/live-concert-ha-noi-12345": (detail("Live Concert Hà Nội", iso(t0 + 5 * 86400), "https://cdn.tix.test/poster.jpg"), "text/html"),
    "https://tix.test/expo-2027-99999": (detail("Expo đồ cũ", iso(t0 + 9 * 86400), "https://cdn.tix.test/small.jpg"), "text/html"),
    "https://tix.test/old-show-55555": (detail("Show đã qua", iso(t0 - 9 * 86400), ""), "text/html"),
    "https://cdn.tix.test/poster.jpg": (jpg(1600, 2000), "image/jpeg"),
    "https://cdn.tix.test/small.jpg": (jpg(400, 300), "image/jpeg"),
}
fetched = []
def fake_fetch(url, binary=False, limit=A.MAX_PAGE, timeout=15):
    fetched.append(url)
    key = url.split("?")[0]
    if key not in PAGES:
        raise OSError("404")
    data, ct = PAGES[key]
    return (data if binary else data), ct, key
A.fetch = fake_fetch
A.geocode_addr = lambda addr, place: (21.0205, 105.7637)

BODY = " ".join(["Đêm nhạc hội tụ nhiều nghệ sĩ nổi tiếng, phù hợp cho bạn trẻ yêu nhạc sống và gia đình."] * 14)
def fake_claude(body, timeout=110):
    data = json.loads(body["messages"][0]["content"].split("\n", 2)[2])
    sys_txt = body["system"][0]["text"]
    assert "cache_control" in body["system"][0] and body["output_config"]["effort"] == "low"
    assert "Âm nhạc" in sys_txt
    ev = (data.get("schema_org_event") or [{}])[0]
    name = ev.get("name", "")
    if "đã qua" in name:
        out = {"relevant": True, "title": name, "starts_at": ev.get("startDate"), "body": BODY, "category": "Âm nhạc"}
    elif "Expo" in name:
        out = {"relevant": True, "title": "Hội chợ đồ cũ Expo 2027 tại Mỹ Đình", "summary": "Hội chợ đồ cũ.", "body": BODY,
               "category": "Hội chợ", "tags": ["Đồ cũ", "Miễn phí vé"], "starts_at": ev.get("startDate"), "ends_at": None,
               "venue": "Cung Điền kinh Mỹ Đình", "address": "Lê Đức Thọ, Hà Nội", "area": "phường Từ Liêm", "price_text": "Miễn phí",
               "price_min": 0, "is_free": True, "confidence": 0.4, "image": "https://cdn.tix.test/small.jpg"}
    else:
        out = {"relevant": True, "title": "Live Concert Hà Nội 2027 tại sân Mỹ Đình", "summary": "Đêm nhạc lớn nhất năm.", "body": BODY,
               "category": "Âm nhạc", "tags": ["Âm nhạc", "Concert", "Nhạc Việt"], "starts_at": ev.get("startDate"), "ends_at": None,
               "venue": "Cung Điền kinh Mỹ Đình", "address": "Lê Đức Thọ, Nam Từ Liêm, Hà Nội", "area": "Từ Liêm",
               "price_text": "Từ 500.000đ", "price_min": 500000, "is_free": False, "confidence": 0.9, "image": "https://cdn.tix.test/poster.jpg"}
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake_claude

# --- robots.txt
rp = urllib.robotparser.RobotFileParser(); rp.parse(["User-agent: *", "Disallow: /"])
A._robots["https://blocked.test"] = (rp, time.time() + 999)
check(not A._robots_ok("https://blocked.test/su-kien/1"), "robots.txt cấm → không thu thập")

# --- phân tích trang
check(A.url_fp("https://www.tix.test/a/?utm_source=x") == A.url_fp("https://tix.test/a"), "lọc trùng link (bỏ www, utm, dấu /)")
p = A.page_raw("https://tix.test/live-concert-ha-noi-12345", PAGES["https://tix.test/live-concert-ha-noi-12345"][0])
check(p["jsonld"] and p["jsonld"][0]["name"] == "Live Concert Hà Nội" and p["images"][0] == "https://cdn.tix.test/poster.jpg"
      and not any("logo" in i for i in p["images"]) and "menu" not in p["text"], "đọc JSON-LD Event, ảnh og:image, bỏ logo/menu")
check(A.discover({"kind": "rss", "link_re": ""}, "<?xml version='1.0'?><rss><channel><item><link>https://tix.test/bai-viet-su-kien-1</link></item></channel></rss>",
                 "https://tix.test/rss") == ["https://tix.test/bai-viet-su-kien-1"], "đọc nguồn RSS")

# --- nguồn thử + chạy cron
r = c.post("/api/admin/x24-events/auto/sources", headers=H, json={"name": "Tix thử", "list_url": "https://tix.test/hn", "link_re": r"tix\.test/[a-z0-9-]+-\d+$"})
sid = r.json["id"]
db.ex("UPDATE x24_event_sources SET enabled=0 WHERE id != ?", (sid,))
check(c.post("/api/admin/x24-events/auto/sources", headers=H, json={"name": "x", "list_url": "ftp://a"}).status_code == 400, "nguồn sai link → báo lỗi")
check(c.get("/api/public/x24-events/cron").status_code == 401, "cron cần CRON_SECRET")
res = c.post("/api/public/x24-events/cron", headers={"Authorization": "Bearer cron-test"}).json
check(res["crawled"][0]["links"] == 3 and res["crawled"][0]["new"] == 3, "quét danh sách: 3 link bài, bỏ link ngoài / tìm kiếm / trùng utm")
notes = {x["url"].rsplit("/", 1)[1]: x for x in res["processed"]}
check(notes["old-show-55555"]["event_id"] is None and "đã qua" in notes["old-show-55555"]["note"], "sự kiện đã qua → bỏ")
eid = notes["live-concert-ha-noi-12345"]["event_id"]
xid = notes["expo-2027-99999"]["event_id"]
check(eid and notes["live-concert-ha-noi-12345"]["note"] == "published", "sự kiện chắc chắn → đăng ngay")
check(xid and notes["expo-2027-99999"]["note"] == "review", "AI không chắc → chờ duyệt, chưa hiện công khai")
e = c.get(f"/api/public/x24-events/{eid}").json
check(e["source_name"] == "Tix thử" and e["source_url"].endswith("live-concert-ha-noi-12345") and e["category"] == "Âm nhạc"
      and e["area"] == "Phường Từ Liêm" and e["price_text"] == "Từ 500.000đ" and e["lat"] == 21.0205, "bài có nguồn, nhóm, khu vực, giá, toạ độ")
check(e["image_url"].startswith("/uploads/events/") and e["image_url"].endswith(".webp"), "ảnh lưu về kho hệ thống dạng WebP")
im = Image.open(os.path.join(db.UPLOAD_DIR, e["image_url"][len("/uploads/"):]))
check(im.format == "WEBP" and im.width == 1280 and abs(im.width / im.height - 4 / 3) < 0.01, "ảnh dọc cắt về 4:3, rộng 1280px")
check(c.get("/api/public/x24-events/%d" % xid).status_code == 404, "bài chờ duyệt không mở công khai")
xr = db.q("SELECT image_url FROM x24_events WHERE id=?", (xid,), one=True)
check(xr["image_url"] == "", "ảnh < 800px → không dùng")
meta = db.q("SELECT * FROM x24_event_meta WHERE event_id=?", (xid,), one=True)
check(meta["area"] == "Phường Từ Liêm" and "Miễn phí vé" in json.loads(meta["tags"]) and meta["is_free"] == 1, "chuẩn hoá khu vực theo phường/xã mới, thêm thẻ Miễn phí vé")
st = c.get("/api/admin/x24-events/auto", headers=H).json
check([x["id"] for x in st["review"]] == [xid], "admin thấy hàng chờ duyệt")
check(c.post(f"/api/admin/x24-events/{xid}/approve", headers=H, json={}).json["ok"] and c.get(f"/api/public/x24-events/{xid}").status_code == 200, "duyệt → hiện công khai")

# chạy lại: không thu thập trùng; cùng sự kiện ở trang khác → gộp
res2 = c.post("/api/admin/x24-events/auto/run", headers=H, json={"source_id": sid}).json
check(res2["crawled"][0]["new"] == 0, "chạy lại: link đã thu thập không tải lại")
PAGES["https://tix.test/hn"] = ('<a href="/live-concert-ha-noi-ban-2-777">x</a>', "text/html")
PAGES["https://tix.test/live-concert-ha-noi-ban-2-777"] = PAGES["https://tix.test/live-concert-ha-noi-12345"]
res3 = c.post("/api/admin/x24-events/auto/run", headers=H, json={"source_id": sid}).json
check(res3["processed"][0]["event_id"] == eid and res3["processed"][0]["note"] == "trùng", "cùng sự kiện, link khác → nhận ra trùng, không đăng lại")

# --- công khai: danh sách kèm meta
lst = c.get("/api/public/x24-events").json
check(lst["auto"] and {x["id"] for x in lst["items"]} >= {eid, xid} and all("tags" in x for x in lst["items"]), "danh sách công khai kèm thẻ / nhóm")

# --- lưu / thích / gợi ý
anon = "a_" + "1" * 20
check(c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "save"}).status_code == 400, "thiếu mã người xem → từ chối")
r = c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "save", "anon": anon}).json
check(r["ok"] and not r["logged_in"], "khách chưa đăng nhập lưu tin (mã ẩn danh)")
c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "like", "anon": anon})
c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "view", "dwell": 45, "anon": anon})
me = c.get(f"/api/public/x24-events/me?anon={anon}").json
check(me["saved"] == [eid] and me["liked"] == [eid], "danh sách đã lưu / đã thích")
c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "like", "on": False, "anon": anon})
check(c.get(f"/api/public/x24-events/me?anon={anon}").json["liked"] == [], "bỏ thích")
# thêm sự kiện cùng nhóm Âm nhạc và một sự kiện khác nhóm để kiểm tra gợi ý
def add(title, cat, tags, area, days, free=False):
    i = db.ex("INSERT INTO x24_events(title,starts_at,status,building,created_at) VALUES(?,?,'published','',?)", (title, t0 + days * 86400, t0))
    db.ex("INSERT INTO x24_event_meta(event_id,category,tags,area,is_free,price_min,created_at) VALUES(?,?,?,?,?,?,?)",
          (i, cat, json.dumps(tags, ensure_ascii=False), area, 1 if free else 0, 0 if free else 400000, t0))
    return i
m1 = add("Đêm nhạc jazz phố cổ", "Âm nhạc", ["Âm nhạc", "Jazz"], "Nam Từ Liêm", 12)
s1 = add("Giải chạy Hồ Tây", "Thể thao", ["Thể thao", "Chạy bộ"], "Tây Hồ", 1)
rec = c.get(f"/api/public/x24-events/recommend?anon={anon}").json
ids = [x["id"] for x in rec["items"]]
check(rec["personal"] and eid not in ids and ids.index(m1) < ids.index(s1), "gợi ý theo sở thích: nhạc trước thể thao, bỏ tin đã lưu")
new = c.get("/api/public/x24-events/recommend?anon=a_" + "2" * 20).json
check(not new["personal"] and new["items"][0]["id"] == s1, "người mới: gợi ý sự kiện sắp diễn ra / được quan tâm")
sim = [x["id"] for x in c.get(f"/api/public/x24-events/{eid}/similar").json["items"]]
check(sim[0] == m1, "cuối bài: sự kiện tương tự (cùng nhóm, khu vực)")

# đăng nhập → gộp lịch sử ẩn danh
r = c.post("/api/cms/register", json={"username": "khach01", "password": "Khach@2026x", "full_name": "Khách Một", "email": "k1@example.com", "phone": "0912345678", "birth_date": "1995-05-05", "gender": "undisclosed"})
check(r.status_code == 201, "đăng ký tài khoản Xanh24")
U = {"Authorization": "Bearer " + r.json["token"]}
check(c.post("/api/public/x24-events/sync", headers=U, json={"anon": anon}).json["merged"] >= 2, "đăng nhập: gộp tin đã lưu trên máy vào tài khoản")
me = c.get("/api/public/x24-events/me", headers=U).json
check(me["logged_in"] and me["saved"] == [eid], "tài khoản giữ danh sách đã lưu")
check(c.get(f"/api/public/x24-events/me?anon={anon}").json["saved"] == [], "mã ẩn danh không còn giữ bản sao")
check(c.post(f"/api/public/x24-events/{m1}/act", headers=U, json={"kind": "like"}).json["logged_in"], "đã đăng nhập: thích tin lưu vào tài khoản")

# --- trang web
html_ = c.get("/events/").data.decode()
for k in ("/api/public/x24-events/recommend", "/act", "Xanh24 Go!", "nofollow noopener", "/api/cms/login", "/go/app"):
    check(k in html_, f"trang /events có {k}")

pg = c.get(f"/events/{eid}").data.decode()
check('property="og:title" content="Live Concert Hà Nội 2027' in pg and '"@type": "Event"' in pg and "<title>Live Concert" in pg
      and pg.count("<title>") == 1, "trang chi tiết có tiêu đề, Open Graph, schema.org Event (chuẩn SEO)")

# --- chống trùng
check(A.url_fp("https://www.eventbrite.com/e/icuc-hanoi-burns-supper-27-tickets-1234567890?aff=ebdssbdestsearch")
      == A.url_fp("https://www.eventbrite.sg/e/icuc-hanoi-burns-supper-2027-tickets-1234567890"), "link Eventbrite khác tên miền / tham số → cùng một sự kiện")
d28 = t0 + 20 * 86400
check(A.same_event({"title": "ICUC Hanoi Burns Supper '27: tiệc tối tôn vinh Robert Burns tại Sheraton Hà Nội, Tây Hồ", "starts_at": d28, "place": "Sheraton Hanoi Hotel"},
                   {"title": "ICUC Hanoi Burns Supper 2027: tiệc tối tôn vinh Robert Burns tại Sheraton Hà Nội", "starts_at": d28 + 600, "place": "Sheraton Hanoi Hotel"})
      and A.same_event({"title": "Hội thảo quốc tế ICSTEM về khoa học, công nghệ, kỹ thuật và quản lý tại khách sạn Bảo Sơn, Hà Nội", "starts_at": d28, "place": "Khách sạn Bảo Sơn"},
                       {"title": "Hội thảo quốc tế về khoa học, công nghệ, kỹ thuật và quản lý ICSTEM tại khách sạn Bảo Sơn, Hà Nội", "starts_at": d28, "place": "Khách sạn Bảo Sơn"})
      and not A.same_event({"title": "Đêm nhạc Trịnh Công Sơn tại Nhà hát Lớn", "starts_at": d28, "place": "Nhà hát Lớn"},
                           {"title": "Hội chợ sách mùa đông tại Hoàng Thành", "starts_at": d28, "place": "Hoàng Thành Thăng Long"})
      and not A.same_event({"title": "Đêm disco RIFF", "starts_at": d28, "place": "RIFF"}, {"title": "Đêm disco RIFF", "starts_at": d28 + 3 * 86400, "place": "RIFF"}),
      "nhận ra cùng sự kiện dù AI viết tiêu đề khác; khác sự kiện / khác ngày thì không gộp")
_ids = [db.ex("INSERT INTO x24_events(title,place,starts_at,status,building,created_at) VALUES(?,?,?,'published','',?)", (tt, "RIFF", d28 + 3600, t0))
        for tt in ("Đêm disco và giao lưu sáng tạo Hà Nội – Bristol tại RIFF, phố Trương Hán Siêu",
                   "Đêm disco và giao lưu sáng tạo Hà Nội – Bristol tại RIFF, phố Trương Hán Siêu",
                   "Đêm disco giao lưu sáng tạo Hà Nội Bristol tại RIFF")]
db.ex("INSERT INTO x24_event_acts(who,event_id,kind,created_at,updated_at) VALUES('u:1',?,'save',?,?)", (_ids[1], t0, t0))
db.ex("INSERT INTO x24_event_acts(who,event_id,kind,created_at,updated_at) VALUES('u:2',?,'like',?,?)", (_ids[2], t0, t0))
_m = A.merge_dups()
_st = {r["id"]: r["status"] for r in db.q(f"SELECT id,status FROM x24_events WHERE id IN ({','.join(map(str, _ids))})")}
_acts = db.q("SELECT who FROM x24_event_acts WHERE event_id=?", (_ids[0],))
check(_st[_ids[0]] == "published" and _st[_ids[1]] == _st[_ids[2]] == "deleted" and len(_m) == 2 and len(_acts) == 2,
      "gộp bản trùng đang có: giữ bản đầu, xoá bản sau, chuyển lượt lưu/thích sang bản giữ lại")
check(A.find_dup({"title": "Đêm disco & giao lưu sáng tạo Hà Nội–Bristol ở RIFF", "starts_at": d28 + 7200, "place": "RIFF"}) == _ids[0],
      "bài mới trùng sự kiện đã đăng → không đăng thêm")
for _i in _ids:
    db.ex("DELETE FROM x24_events WHERE id=?", (_i,))
_rid = db.ex("INSERT INTO x24_event_raw(source_id,url,fp,raw,status,created_at) VALUES(1,'https://x.test/a','fp-claim','{}','new',?)", (t0,))
check(A._claim(_rid) and not A._claim(_rid), "hai lượt chạy cùng lúc không xử lý cùng một bài")
db.ex("DELETE FROM x24_event_raw WHERE id=?", (_rid,))
# --- ảnh: bỏ logo
_raw = A.page_raw("https://www.eventbrite.com/e/x-123456789", """<html><head><meta property="og:image" content="https://cdn.evbstatic.com/s3-build/images/eventbrite-logo.png">
<script type="application/ld+json">{"@type":"Event","name":"X","image":"https://img.evbuc.com/https%3A%2F%2Fcdn.evbuc.com%2Fimages%2F1%2Fposter.jpg"}</script></head>
<body><img src="/static/brand/logo-orange.png"><img src="https://img.evbuc.com/real2.jpg"></body></html>""")
check(not any("evbstatic" in i or "logo" in i for i in _raw["images"]) and any("img.evbuc.com" in i for i in _raw["images"]),
      "lọc logo / ảnh mặc định của trang nguồn (Eventbrite), giữ ảnh sự kiện")
check(A.make_thumb(flatjpg(1600, 900)) is None and A.make_thumb(jpg(1600, 900)) is not None, "ảnh nền trơn kiểu logo không được dùng làm ảnh đại diện")

# --- tắt bằng biến môi trường

# --- ảnh đại diện (12/12/2026): srcset/lazy-load, poster nền tối, bỏ ảnh dùng chung của trang nguồn
check(A._best_src("a.jpg 300w, https://x.vn/b.jpg 1024w, c.jpg 768w") == "https://x.vn/b.jpg", "srcset → lấy ảnh lớn nhất")
_pg = A.parse_page('<img src="data:image/gif;base64,R0" data-lazy-src="/wp/poster.jpg"><img srcset="/s.jpg 300w, /l.jpg 1200w" src="/s.jpg">')
check([x[0] for x in _pg.imgs] == ["/wp/poster.jpg", "/l.jpg"], "nhận ảnh lazy-load (data-lazy-src) và srcset")
_dark = Image.new("RGB", (1200, 675), (8, 8, 10))
from PIL import ImageDraw as _ID
_d = _ID.Draw(_dark)
for _k in range(14):
    _d.rectangle((60 + _k * 70, 200 + (_k % 3) * 60, 110 + _k * 70, 420 + (_k % 4) * 40), fill=((_k * 37) % 255, 90 + _k * 9, 200 - _k * 11))
_logo = Image.new("RGB", (1200, 675), (255, 255, 255)); _ID.Draw(_logo).rectangle((500, 300, 700, 380), fill=(230, 30, 40))
check(not A.is_flat(_dark) and A.is_flat(_logo), "poster nền tối vẫn nhận, logo trên nền trơn vẫn bỏ")
_sid = db.ex("INSERT INTO x24_event_sources(name,kind,list_url,link_re,enabled,interval_min,created_at) VALUES('VEC thử','html','https://vec.test/events','',0,120,0)")
for _k in range(3):
    db.ex("INSERT INTO x24_event_raw(source_id,url,fp,raw,status,created_at) VALUES(?,?,?,?,'done',0)",
          (_sid, f"https://vec.test/e{_k}", f"fpvec{_k}", json.dumps({"images": ["https://vec.test/og-default.jpg", f"https://vec.test/poster{_k}.jpg"]})))
_c = A.image_cands({"images": ["https://vec.test/og-default.jpg", "https://vec.test/poster9.jpg"]}, _sid, None, "https://vec.test/og-default.jpg")
check(_c == ["https://vec.test/poster9.jpg"], "ảnh minh hoạ chung của trang nguồn (lặp ở nhiều bài) bị bỏ, dùng poster trong bài")
_small = io.BytesIO(); _dark.resize((640, 360)).save(_small, "JPEG")
_of = A.fetch
A.fetch = lambda u, binary=False, limit=0, timeout=0: (_small.getvalue(), "image/jpeg", u)
check(A.pick_image(["https://x.test/p.jpg"]).endswith(".webp"), "chỉ có ảnh vừa (640px) vẫn lấy làm ảnh đại diện")
A.fetch = _of
# --- khu vực theo 126 phường/xã mới
import hn_wards as W
check(len(W.PHUONG) == 51 and len(W.XA) == 75 and len(set(W.UNITS)) == 126, "đủ 51 phường + 75 xã của Hà Nội")
check(W.from_address("Tầng 7, 101A Nguyễn Khuyến, phường Văn Miếu – Quốc Tử Giám, Hà Nội") == "Phường Văn Miếu - Quốc Tử Giám"
      and W.canon("xã Đông Anh") == "Xã Đông Anh" and W.canon("Đống Đa") == "Phường Đống Đa" and W.canon("Quận Cầu Giấy") == "", "nhận tên phường/xã mới")
db.ex("UPDATE x24_event_meta SET area='Đống Đa' WHERE event_id=?", (eid,))
db.ex("UPDATE x24_events SET lat=NULL, lng=NULL, address='12 Hào Nam, phường Ô Chợ Dừa, Hà Nội' WHERE id=?", (eid,))
db.ex("DELETE FROM settings WHERE key='events_area_v2'")
A.fix_areas()
check(db.q("SELECT area FROM x24_event_meta WHERE event_id=?", (eid,), one=True)["area"] == "Phường Ô Chợ Dừa", "sự kiện cũ: khu vực quận → phường mới theo địa chỉ")
check(len(c.get("/api/public/x24-events").json.get("areas") or []) == 126, "API trả đủ danh sách phường/xã cho bộ lọc")
# --- ảnh: CDN trả 403 cho robots.txt không phải lệnh cấm ảnh; bộ lọc logo/tracker; chạy bù ảnh đọc lại trang gốc
import urllib.error as _ue
_oo = A._open
def _deny(req, t=8):
    raise _ue.HTTPError(req.full_url, 403, "Forbidden", {}, None)
A._open = _deny
A._robots.pop("https://img403.test", None); A._robots_code.pop("https://img403.test", None)
check(A._robots_ok("https://img403.test/a.jpg", image=True) and not A._robots_ok("https://img403.test/page", image=False),
      "kho ảnh trả 403 cho robots.txt: vẫn tải ảnh, nhưng trang HTML thì vẫn tôn trọng chặn")
A._open = _oo
check(all(A._LOGO.search(u) for u in ["https://www.facebook.com/tr?id=1&ev=PageView", "https://x.test/spinner.gif", "https://www.gravatar.com/avatar/1"]),
      "bỏ pixel Facebook, ảnh gif, gravatar")
_rw = db.q("SELECT id, url FROM x24_event_raw WHERE event_id=? ORDER BY id LIMIT 1", (eid,), one=True)
db.ex("UPDATE x24_event_raw SET raw=? WHERE id=?", (json.dumps({"images": []}), _rw["id"]))
db.ex("UPDATE x24_events SET image_url='', status='published' WHERE id=?", (eid,))
db.ex("UPDATE x24_event_meta SET ai_note=NULL WHERE event_id=?", (eid,))
fetched.clear()
_fx = A.fix_images()
check(eid in _fx and (db.q("SELECT image_url FROM x24_events WHERE id=?", (eid,), one=True)["image_url"] or "").endswith(".webp")
      and _rw["url"] in fetched, "chạy bù ảnh: đọc lại trang gốc, lấy poster cho tin chưa có ảnh")
check("img4" in db.q("SELECT ai_note FROM x24_event_meta WHERE event_id=?", (eid,), one=True)["ai_note"] and eid not in A.fix_images(),
      "tin đã chạy bù không bị xử lý lại")
# --- sự kiện, lễ hội tại địa điểm du lịch & di tích (x24_places)
import amlich, calendar as _cal, x24_places as PL
check([str(amlich.tet(y)) for y in (2026, 2027, 2028)] == ["2026-02-17", "2027-02-06", "2028-01-26"]
      and str(amlich.to_solar(15, 8, 2026)) == "2026-09-25", "đổi âm lịch → dương lịch (Tết 2026–2028, rằm Trung thu 2026)")
_t = _cal.timegm((2027, 1, 20, 3, 0, 0))
_occ = {f["key"]: PL.occurrences(f, _t) for f in PL.FESTIVALS}
_d = lambda ts: time.strftime("%Y-%m-%d", time.gmtime(ts + 7 * 3600))
check(_d(_occ["le-hoi-go-dong-da"][0][0]) == "2027-02-10" and _d(_occ["khai-hoi-chua-huong"][0][0]) == "2027-02-11"
      and _d(_occ["khai-hoi-chua-huong"][0][1]) == "2027-05-05" and _d(_occ["cho-hoa-hang-luoc"][0][1]) == "2027-02-05"
      and not _occ["giang-sinh-nha-tho-lon"] and not _occ["pho-trung-thu-hang-ma"], "lịch lễ hội: Gò Đống Đa mùng 5, chùa Hương mùng 6 tới hết tháng Ba, chợ hoa tới 30 Tết")
check(_d(PL.occurrences(PL.FESTIVALS[-1], _cal.timegm((2026, 12, 13, 3, 0, 0)))[0][0]) == "2026-12-24", "đêm Giáng sinh Nhà thờ Lớn 24/12")
_pois = PL.places()
_nt = PL.find_poi(["Nhà thờ Lớn"], _pois)
check(_nt and "Nhà thờ Lớn" in _nt["name"] and PL.poi_for({"title": "Hội xuân ở Đền Ngọc Sơn", "place": ""}, _pois)["name"] == "Đền Ngọc Sơn"
      and PL.poi_for({"title": "Hoà nhạc", "place": "Nhà hát", "lat": _nt["lat"] + 0.0005, "lng": _nt["lng"]}, _pois)["id"] == _nt["id"]
      and PL.poi_for({"title": "Hoà nhạc Mỹ Đình", "place": "", "lat": 21.0, "lng": 105.7}, _pois) is None,
      "gắn sự kiện với di tích theo tên hoặc toạ độ ≤ 150 m")
_cs = db.q("SELECT * FROM x24_event_sources WHERE kind='calendar'", one=True)
_r1 = PL.run_calendar(dict(_cs), _t); _r2 = PL.run_calendar(dict(_cs), _t)
_ev = db.q("SELECT e.*, m.category, m.area FROM x24_events e JOIN x24_event_meta m ON m.event_id=e.id WHERE e.id IN (%s)" % ",".join("?" * len(_r1["events"])), tuple(_r1["events"]))
check(_r1["new"] == 5 and _r2["new"] == 0 and all(e["status"] == "published" and e["category"] in ("Lễ hội", "Hội chợ") and len(e["body"].split()) > 80 for e in _ev),
      "lịch lễ hội tự đăng 5 lễ hội đầu xuân (60 ngày tới), bài viết sẵn, không đăng lại")
_noel = PL.run_calendar(dict(_cs), _cal.timegm((2026, 12, 13, 3, 0, 0)))
_ne = c.get(f"/api/public/x24-events/{_noel['events'][0]}").json
check(_ne.get("poi", {}).get("id") == _nt["id"] and not _ne.get("source_url"),
      "Noel Nhà thờ Lớn gắn đúng địa điểm")
_lst = c.get(f"/api/public/x24-events?poi={_nt['id']}").json["items"]
_mc = db.q("SELECT id FROM pois WHERE name LIKE 'Chùa Một Cột%'", one=True)["id"]
db.ex("UPDATE pois SET name='Chùa Một Cột (Diên Hựu Tự)', images=? WHERE id=?", (json.dumps([{"url": "/uploads/places/mot-cot.jpg", "thumb": "/uploads/places/mot-cot_t.jpg", "credit": {"author": "x"}}]), _mc))
PL._cache["t"] = 0
_mp = PL.poi_for({"title": "Lễ dâng hương chùa Diên Hựu", "place": "Chùa Một Cột"})
check(_mp and _mp["id"] == _mc and PL.poi_image(_mp) == "/uploads/places/mot-cot.jpg", "tên có phần trong ngoặc vẫn khớp; ảnh địa điểm trong kho dùng luôn")
check(_lst and all(e["poi"]["id"] == _nt["id"] for e in _lst), "/events?poi= lọc sự kiện tại một địa điểm")
check(any(e["id"] == _noel["events"][0] for e in c.get(f"/api/public/pois/{_nt['id']}").json.get("events", [])), "trang địa điểm có mục sự kiện sắp diễn ra")
_rss = """<rss><channel><item><title>Đền Ngọc Sơn mở hội xuân</title><link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid=1&amp;url=https%3a%2f%2fnews.test%2fhoi-xuan-den-ngoc-son-2027&amp;c=1</link></item>
<item><link>https://www.facebook.com/x/posts/1</link></item><item><link>https://news.test/le-hoi-khac</link></item></channel></rss>"""
check(PL.news_links(_rss) == ["https://news.test/hoi-xuan-den-ngoc-son-2027", "https://news.test/le-hoi-khac"], "đọc link bài báo gốc trong RSS tin tức (bỏ Facebook)")
PAGES["https://www.bing.com/news/search"] = (_rss, "application/rss+xml")
PAGES["https://news.test/hoi-xuan-den-ngoc-son-2027"] = (detail("Hội xuân Đền Ngọc Sơn", iso(t0 + 20 * 86400), ""), "text/html")
PAGES["https://news.test/le-hoi-khac"] = (detail("Lễ hội khác", iso(t0 + 21 * 86400), ""), "text/html")
_ps = dict(db.q("SELECT * FROM x24_event_sources WHERE kind='places'", one=True))
db.set_setting("events_places_scan", {str(p["id"]): (0 if p["name"] == "Đền Ngọc Sơn" else 9e9) for p in _pois})
fetched.clear()
_cr = A.crawl_source(_ps, time.time() + 60)
_raw = db.q("SELECT raw FROM x24_event_raw WHERE url='https://news.test/hoi-xuan-den-ngoc-son-2027'", one=True)
check("Đền Ngọc Sơn" in _cr["places"] and _raw and json.loads(_raw["raw"])["place_hint"]["name"] == "Đền Ngọc Sơn"
      and any("bing.com/news/search" in u and "Ng%E1%BB%8Dc" in u for u in fetched),
      "tin theo địa điểm: tìm tin lễ hội của địa điểm lâu chưa quét, lưu bài kèm địa điểm cho AI")
check(len(PL.season_queries(__import__("datetime").date(2026, 12, 13))) >= 3 and any("Noel" in x for x in PL.season_queries(__import__("datetime").date(2026, 12, 13)))
      and any("Tết" in x for x in PL.season_queries(__import__("datetime").date(2027, 1, 20))), "truy vấn theo mùa: Noel tháng 12, Tết đầu năm")
os.environ["XANH24_EVENTS_AUTO"] = "0"
check(c.post(f"/api/public/x24-events/{eid}/act", json={"kind": "save", "anon": anon}).status_code == 404 and
      c.get("/api/public/x24-events/recommend").json["items"] == [], "XANH24_EVENTS_AUTO tắt → API lưu/gợi ý tắt, danh sách vẫn chạy")
check(c.get("/api/public/x24-events").status_code == 200, "danh sách sự kiện vẫn chạy khi tắt tự động")
print(f"OK {ok} kiểm tra")
