"""Trang công khai cho Google: robots.txt, sitemap.xml, địa chỉ chuẩn, thẻ chia sẻ, mã 404 cho tin đã gỡ."""
import os, re, sys, tempfile, time
import xml.etree.ElementTree as ET
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_EVENTS": "1", "XANH24_EVENTS_AUTO": "1", "XANH24_CINEMA": "1", "XANH24_STUDIO": "1", "XANH24_GAMES": "1"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "XANH24_PUBLIC_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db
from app import create_app
import seo as S

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

BASE = "https://www.xanh24.com"
t0 = int(time.time())
def event(title, start, building="", status="published"):
    db.ex("INSERT INTO x24_events(title,summary,starts_at,ends_at,building,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
          (title, "Tóm tắt", start, start + 7200, building, status, t0, t0))
    return db.q("SELECT max(id) AS i FROM x24_events", one=True)["i"]
new = event("Lễ hội <đèn> & hoa", t0 + 86400)
old = event("Đã qua", t0 - 9 * 86400)
inner = event("Họp cư dân toà nhà", t0 + 90000, "ocean-park")
gone = event("Đã gỡ", t0 + 86400 * 5, status="deleted")
db.ex("INSERT INTO x24_films(id,nkey,title,poster) VALUES(5,'mai','Mai','https://x.vn/p.jpg')")
db.ex("INSERT INTO x24_cinemas(id,nkey,name,chain) VALUES(3,'cgv-ba-trieu','CGV Bà Triệu','cgv')")
db.ex("INSERT INTO x24_showtimes(film_id,cinema_id,starts_at) VALUES(5,3,?)", (t0 + 60,))

r = c.get("/robots.txt")
check(r.status_code == 200 and r.mimetype == "text/plain" and f"Sitemap: {BASE}/sitemap.xml" in r.text, "robots.txt có và trỏ tới sitemap")
check("Disallow: /admin" in r.text and "/api/public" not in r.text and "Disallow: /\n" not in r.text, "robots.txt chặn quản trị, không chặn nội dung công khai")

r = c.get("/sitemap.xml")
urls = [x.text for x in ET.fromstring(r.data).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
check(r.mimetype == "application/xml" and len(urls) == len(set(urls)) and f"{BASE}/events/{new}" in urls and f"{BASE}/events/phim/5" in urls, "sitemap có sự kiện sắp diễn ra và phim đang chiếu")
check(not {f"{BASE}/events/{i}" for i in (old, inner, gone)} & set(urls), "sitemap bỏ sự kiện đã qua, đã gỡ và sự kiện riêng của toà nhà")

for p in S.PAGES:
    r = c.get(p)
    built = p != "/ban-do" or os.path.isdir(os.path.join(ROOT, "frontend", "dist"))  # /ban-do lấy từ bản dựng React
    check(r.status_code == 200 and "noindex" not in r.text[:3000] + r.headers.get("X-Robots-Tag", ""), f"{p} mở được, không cấm Google")
    if built:
        check(r.text.count('rel="canonical"') == 1 and f'<link rel="canonical" href="{BASE}{p}">' in r.text, f"{p} có đúng một địa chỉ chuẩn")
        check(re.search(r'og:image" content="https://', r.text) and '<meta name="description"' in r.text, f"{p} có mô tả và ảnh chia sẻ đầy đủ")

r = c.get("/events")
check(f'<a href="/events/{new}">Lễ hội &lt;đèn&gt; &amp; hoa</a>' in r.text and "Họp cư dân" not in r.text, "danh sách sự kiện có liên kết ngay trong HTML gốc")
check('<a href="/events/phim/5">Mai</a>' in c.get("/events/phim").text, "lịch chiếu phim có liên kết tới từng phim")
r = c.get(f"/events/{new}?s=OP-01")
check(r.text.count('rel="canonical"') == 1 and f'href="{BASE}/events/{new}"' in r.text, "trang sự kiện quét từ kiosk vẫn về một địa chỉ chuẩn")
check(c.get(f"/events/{gone}").status_code == 404 and c.get("/events/99999").status_code == 404 and c.get("/events/phim/99").status_code == 404, "tin đã gỡ hoặc không có trả mã 404")
check(c.get(f"/events/{old}").status_code == 200, "sự kiện đã qua vẫn mở được")
js = open(os.path.join(ROOT, "web", "events", "index.html"), encoding="utf-8").read()
import x24_events as E
check(f"FREE_LIMIT = {E.FREE_LIMIT};" in js and E.LOADING in js, "số sự kiện và chỗ trống khớp với web/events/index.html")
print(f"OK {ok}")
