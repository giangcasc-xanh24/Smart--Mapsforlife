"""Năm tab chân trang, trang Khám phá, Giải trí và tìm địa điểm."""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["XANH24_DATA_DIR"] = tempfile.mkdtemp()
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import app as A
A.create_app()
c = A.app.test_client()
ok = 0


def check(v, name):
    global ok
    assert v, name
    ok += 1


read = lambda p: open(os.path.join(ROOT, p), encoding="utf-8").read()
tab = read("web/js/x24-tabbar.js")
hrefs = re.findall(r"label: '([^']+)'.*?href: '([^']+)'", tab)
check(hrefs == [("Khám phá", "/kham-pha"), ("Giải trí", "/giai-tri"), ("Quảng cáo", "/partner"), ("Tiện ích", "/tien-ich")], "đúng bốn tab quanh Mai")
for _, u in hrefs:
    check(c.get(u, follow_redirects=True).status_code == 200, u)
for p in ("home", "kham-pha", "giai-tri", "tien-ich", "events", "guest", "user", "phim", "scan", "truong"):
    s = read(f"web/{p}/index.html")
    check("/js/x24-topbar.js" in s and s.index("/js/x24-auth.js") < s.index("/js/x24-topbar.js"), f"{p} có đầu trang chung, nạp sau x24-auth.js")
    check("/js/x24-tabbar.js" in s, f"{p} có thanh chân trang")

near = "/api/public/pois?near=21.0285,105.8522&limit=5"
r = c.get(near).get_json()
check(r and "items" in r, f"trả danh sách: {r}")
rows = r["items"]
check(len(rows) <= 5, "limit giới hạn số địa điểm")
for bad in ("near=abc", "near=1,2,3", "near=nan,nan", "limit=x", "limit=-1", "limit=²", "q=%25%27"):
    check(c.get("/api/public/pois?" + bad).status_code == 200, "tham số sai không làm hỏng trang: " + bad)
print(f"OK {ok} kiểm tra")
