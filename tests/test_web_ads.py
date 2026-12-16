"""Vùng quảng cáo trên web Xanh24 Go! (server/web_ads.py): màn ảo WEB trong đội màn hình, lọc quảng cáo, cài đặt, luật nội dung."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ.pop("DATABASE_URL_PARTNER", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
from app import create_app
import db, go_venue, web_ads
from sb import go_codes

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# màn ảo WEB có sẵn trong đội màn hình và chọn được khi đặt quảng cáo Go!
w = db.q("SELECT * FROM devices WHERE code='WEB'", one=True)
check(w is not None and w["active"] == 1 and w["lat"] is None, "WEB nằm trong bảng devices, không có toạ độ")
web_ads.ensure_web_device()
check(db.q("SELECT COUNT(*) n FROM devices WHERE code='WEB'", one=True)["n"] == 1, "thêm WEB chạy lặp lại không tạo trùng")
check("WEB" in go_codes(), "WEB là mã màn đối tác chọn được")

# quảng cáo: dọn dữ liệu mẫu, thêm các trường hợp
db.ex("DELETE FROM ads")
t = db.now()
def ad(title, td=(), tw=(), status="published", start=None, end=None, kind="image", url="/a.jpg", link_poi=None):
    return db.ex("INSERT INTO ads(title,media_type,media_url,html,duration_sec,start_at,end_at,priority,target_devices,target_wards,status,created_at,updated_at,link_poi) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (title, kind, url, "", 10, start, end, 0, json.dumps(list(td)), json.dumps(list(tw)), status, t, t, link_poi))
ad("web", td=["WEB"], link_poi=7)
ad("chung")
ad("phuong", tw=["cau-giay"])
ad("kiosk-rieng", td=["CG-01"])
ad("cho-duyet", td=["WEB"], status="pending")
ad("het-han", td=["WEB"], end=t - 10)
ad("chua-toi", td=["WEB"], start=t + 3600)
ad("go", td=["WEB", "CG-02"], kind="url", url="http://x/go/play/5")

titles = lambda: [i["title"] for i in web_ads.items_for_web()]
got = titles()
check("web" in got and "chung" in got, "hiện quảng cáo chọn WEB và quảng cáo chung đang phát")
check(not {"phuong", "kiosk-rieng", "cho-duyet", "het-han", "chua-toi"} & set(got), "không hiện quảng cáo theo phường, màn khác, chờ duyệt, ngoài giờ")
check("go" not in got, "chiến dịch đối tác không có CSDL đối tác → không hiện (không có thẻ)")
item = next(i for i in web_ads.items_for_web() if i["title"] == "web")
check(item["link"] == "/?mode=web&poi=7", "quảng cáo gắn địa điểm mở bản đồ đúng điểm")

web_ads.go_card_sink = lambda cid: {"title": f"Chiến dịch {cid}", "sub": "", "link": ""} if cid == 5 else None
go = [i for i in web_ads.items_for_web() if i["kind"] == "go"]
check(len(go) == 1 and go[0]["cid"] == 5 and go[0]["title"] == "Chiến dịch 5", "chiến dịch đối tác hiện bằng thẻ nhỏ")
check("dev=WEB" in go[0]["url"] and "player=native" in go[0]["url"], "bấm xem chiến dịch: trình phát biết là web, không ghi lượt phát đôi")
ad("go-khung-2", td=["WEB"], kind="url", url="http://x/go/play/5")
check(len([i for i in web_ads.items_for_web() if i.get("cid") == 5]) == 1, "nhiều khung giờ của một chiến dịch chỉ ra một thẻ")
web_ads.go_card_sink = None

# cài đặt
db.set_setting("web_ads", {"on": True, "general": False})
check(titles() == ["web"], "tắt quảng cáo chung → chỉ còn quảng cáo chọn WEB")
db.set_setting("web_ads", {"on": False, "general": True})
check(titles() == [], "tắt vùng quảng cáo web → không hiện gì")
db.set_setting("web_ads", {"on": True, "general": True})
db.ex("UPDATE devices SET active=0 WHERE code='WEB'")
check(titles() == [] and "WEB" not in go_codes(), "tắt màn WEB trong đội màn hình → không hiện, đối tác không chọn được")
db.ex("UPDATE devices SET active=1 WHERE code='WEB'")

# API công khai
r = c.get("/api/public/web/ads?slot=events")
j = r.get_json()
check(r.status_code == 200 and j["screen"] == "WEB" and j["cta"].endswith("screen=WEB") and j["items"], "API /api/public/web/ads trả nội dung + link đặt quảng cáo")
check("max-age=60" in r.headers.get("Cache-Control", ""), "API được cache ngắn")
check(db.q("SELECT last_seen FROM devices WHERE code='WEB'", one=True)["last_seen"], "web có quảng cáo → WEB hiện trực tuyến")

# API quản trị
check(c.get("/api/admin/web-ads").status_code == 401, "cài đặt web cần đăng nhập")
tok = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).get_json()["token"]
H = {"Authorization": "Bearer " + tok}
r = c.put("/api/admin/web-ads", json={"general": False}, headers=H)
check(r.status_code == 200 and r.get_json()["settings"] == {"on": True, "general": False}, "admin lưu cài đặt")
check(c.get("/api/admin/web-ads", headers=H).get_json()["live"] == 1, "admin thấy số nội dung đang hiện")

# luật nội dung: nền tảng web chỉ nhận quảng cáo doanh nghiệp
check(go_venue.venue_problem(["WEB"], True, False) is not None, "mẫu cá nhân trên WEB bị từ chối")
check(go_venue.venue_problem(["WEB"], False, False) is None, "mẫu doanh nghiệp trên WEB được")
check(go_venue.venue_problem(["WEB"], True, True) is None, "ảnh/thiết kế riêng (duyệt tay) trên WEB được")
check(go_venue.venue_problem(["CG-01"], True, False) is None, "mẫu cá nhân ở điểm công cộng vẫn được")
tpl = go_venue.builtin_templates(os.path.join(ROOT, "web", "go", "app.html"))
check(tpl.get(50, {}).get("head") and tpl[50].get("bg"), "đọc được tiêu đề + nền mẫu dựng sẵn để vẽ thẻ web")

# trang web có vùng quảng cáo
for path, needle in (("/events/", "x24-ads.js"), ("/guest/", 'data-x24ad="guest"'), ("/dashboard/user", "x24-ads.js"), ("/partner/", "x24-ads.js")):
    check(needle in c.get(path).get_data(as_text=True), f"{path} có vùng quảng cáo web")
check(c.get("/js/x24-ads.js").status_code == 200, "tệp /js/x24-ads.js được phục vụ")
print(f"OK ({ok})")
