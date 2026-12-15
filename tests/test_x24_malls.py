"""Dữ liệu 103 trung tâm thương mại (Giang 15/12/2026). Không gọi mạng: seohot / Overpass / Nominatim / trang chính thức /
Wikidata / Wikipedia / Commons / Claude đều được thay bằng dữ liệu mẫu."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test-secret"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "MALLS_ENRICH"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import x24_malls as X
import mai_cards as K
import sb_mai as M

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# ------------------------------------------------------------------ danh sách
seed = X.load_seed()
check(len(seed) == 103 and len({m["key"] for m in seed}) == 103, "bản lưu sẵn có đủ 103 TTTM, khoá không trùng")
check(all(m["url"].startswith("https://") and m["region"] in ("hanoi", "hcm", "central", "other") for m in seed),
      "mỗi TTTM có trang chính thức + vùng")
check(sum(1 for m in seed if m["region"] == "hanoi") == 15, "15 TTTM ở Hà Nội (13 Vincom + 2 AEON)")

HTML = """<script>const data=[{n:"Vincom Center Bà Triệu",u:"https://vincom.com.vn/vincom-center-ba-trieu",d:"vincom.com.vn",c:"hanoi",
t:["Vincom"],x:"TTTM trung tâm"},{n:'Lotte Mall West Lake',u:'https:\\/\\/lottemall.vn\\/',d:'lottemall.vn',c:'hanoi',t:[],x:'mới'},
{"n":"AEON MALL Huế","u":"https://hue.aeonmall-vietnam.com/","c":"central"}];</script>"""
got = X.parse_listing(HTML)
check([g["name"] for g in got] == ["Vincom Center Bà Triệu", "Lotte Mall West Lake", "AEON MALL Huế"], "đọc mảng TTTM trên trang seohot (nháy đơn / kép / khoá có nháy)")
check(got[1]["url"] == "https://lottemall.vn/" and got[2]["region"] == "central", "giải mã \\/ trong link, giữ vùng")

# ------------------------------------------------------------------ so tên
check(X.name_score("Vincom Plaza Long Biên", "Vincom Plaza Long Biên") == 1.0, "trùng tên")
check(X.name_score("Vincom Plaza Long Biên", "AEON Mall Long Biên") == 0, "khác thương hiệu → không khớp")
check(X.name_score("Vincom Mega Mall Royal City", "Royal City") >= 0.6, "tên OSM thiếu thương hiệu vẫn khớp")
check(X.name_score("Vincom Plaza Trần Phú - Bạc Liêu", "Vincom Plaza Trần Phú") >= 0.5, "khớp một phần")
check(X.name_score("Vincom Plaza Trần Phú - Nha Trang", "Vincom Plaza Bạc Liêu") < 0.6, "khác thành phố → không khớp")
check(X.name_score("Vincom+ Nam Long", "Vincom Plus Nam Long") == 1.0, "Vincom+ = Vincom Plus")

# ------------------------------------------------------------------ phân loại gian hàng
ten = X.tenants_from([
    {"type": "node", "id": 1, "tags": {"shop": "clothes", "name": "Uniqlo", "brand": "Uniqlo", "level": "1"}},
    {"type": "node", "id": 2, "tags": {"shop": "clothes", "name": "UNIQLO Vincom"  , "brand": "Uniqlo"}},
    {"type": "node", "id": 3, "tags": {"amenity": "restaurant", "name": "Pizza 4P's", "cuisine": "pizza"}},
    {"type": "node", "id": 4, "tags": {"amenity": "cafe", "name": "Highlands Coffee"}},
    {"type": "node", "id": 5, "tags": {"amenity": "cinema", "name": "CGV Bà Triệu"}},
    {"type": "node", "id": 6, "tags": {"amenity": "toilets", "name": "WC"}},
    {"type": "node", "id": 7, "tags": {"leisure": "amusement_arcade", "name": "Tini World"}},
    {"type": "node", "id": 8, "tags": {"shop": "supermarket", "name": "WinMart"}},
    {"type": "way", "id": 9, "tags": {"shop": "mall", "name": "Vincom Center Bà Triệu"}},
])
check([x["name"] for x in ten["brands"]] == ["Uniqlo", "WinMart"], "nhãn hàng: gộp trùng theo brand, bỏ chính TTTM")
check(ten["brands"][0]["level"] == "1" and ten["brands"][1]["kind"] == "siêu thị", "giữ tầng, loại hình tiếng Việt")
check({x["name"] for x in ten["restaurants"]} == {"Pizza 4P's", "Highlands Coffee"}, "nhà hàng & cà phê")
check({x["name"] for x in ten["services"]} == {"CGV Bà Triệu", "Tini World"}, "dịch vụ: rạp phim, khu vui chơi; bỏ WC")

# ------------------------------------------------------------------ trang chính thức
OFF = """<html><head><meta name="description" content="Vincom Center Bà Triệu là trung tâm thương mại cao cấp tại quận Hai Bà Trưng.">
<script type="application/ld+json">{"@type":"ShoppingCenter","telephone":"024 3974 9999","address":{"streetAddress":"191 Bà Triệu",
"addressLocality":"Hà Nội"},"openingHours":"Mo-Su 09:30-22:00"}</script></head><body>
<script id="__NEXT_DATA__">{"props":{"stores":[{"storeName":"Zara","category":"Thời trang"},{"storeName":"Starbucks"},{"storeName":"Zara"}]}}</script>
</body></html>"""
o = X.parse_official(OFF)
check(o["phone"] == "024 3974 9999" and o["address"] == "191 Bà Triệu, Hà Nội" and o["hours"] == "T2–CN 09:30–22:00",
      "JSON-LD: điện thoại, địa chỉ, giờ mở cửa")
check(o["description"].startswith("Vincom Center Bà Triệu là") and o["tenants"] == ["Zara", "Starbucks"], "mô tả meta + tên gian hàng (không trùng)")

# ------------------------------------------------------------------ một chu kỳ đầy đủ (giả lập mạng)
with app.app_context():
    from db import q, ex
    # người quản trị đã nhập sẵn AEON Long Biên với mô tả tự viết → không bị ghi đè
    pid_aeon = ex("INSERT INTO pois(name, category, lat, lng, address, description, tags, extra, status, images) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  ("AEON MALL Long Biên", "mua-sam", 21.0270, 105.8990, "27 Cổ Linh, Long Biên",
                   "Mô tả do quản trị viên viết tay, dài hơn hai trăm ký tự. " * 5, "", "{}", "published", "[]"))
    if pid_aeon is None:
        pid_aeon = q("SELECT id FROM pois WHERE name='AEON MALL Long Biên'", one=True)["id"]

X.mall_list = (lambda orig: (lambda refresh=False, log=print: orig(refresh=False, log=log)[:4] + [orig()[91]]))(X.mall_list)
check([m["name"] for m in X.mall_list()] == ["Vincom Mega Mall Ocean City", "Vincom Center Bà Triệu", "Vincom Mega Mall Smart City",
                                             "Vincom Center Phạm Ngọc Thạch", "AEON MALL Long Biên"], "giới hạn 5 TTTM cho bài thử")
OSM = [
    {"type": "way", "id": 11, "center": {"lat": 21.0115, "lon": 105.8494},
     "tags": {"shop": "mall", "name": "Vincom Center Bà Triệu", "addr:street": "Bà Triệu", "addr:housenumber": "191",
              "addr:city": "Hà Nội", "opening_hours": "Mo-Su 09:30-22:00", "wikidata": "Q10833333", "building:levels": "6"}},
    {"type": "way", "id": 12, "center": {"lat": 21.0059, "lon": 105.7477}, "tags": {"shop": "mall", "name": "Vincom Mega Mall Smart City"}},
    {"type": "way", "id": 13, "center": {"lat": 21.0272, "lon": 105.8991}, "tags": {"shop": "mall", "name": "AEON Mall Long Biên",
                                                                                     "phone": "024 3269 3000"}},
    {"type": "node", "id": 14, "lat": 10.77, "lon": 106.70, "tags": {"shop": "mall", "name": "Vincom Center Đồng Khởi"}},
]
calls = {"overpass": [], "nom": [], "off": [], "ai": 0}
def fake_overpass(ql, timeout=120):
    calls["overpass"].append(ql)
    if "way(11)" in ql:
        return [{"type": "node", "id": 101, "tags": {"shop": "clothes", "name": "Zara", "brand": "Zara"}},
                {"type": "node", "id": 102, "tags": {"amenity": "cinema", "name": "CGV Vincom Bà Triệu"}},
                {"type": "node", "id": 103, "tags": {"amenity": "restaurant", "name": "Kichi-Kichi"}}]
    return []
X._overpass = fake_overpass
X.fetch_osm_malls = lambda: OSM
def fake_nom(m):
    calls["nom"].append(m["name"])
    if m["name"] == "Vincom Mega Mall Ocean City":
        return {"osm": "way/99", "name": m["name"], "name_en": "", "lat": 20.95, "lng": 105.95, "address": "Văn Giang, Hưng Yên",
                "phone": "", "website": "", "hours": "", "wikidata": "", "floors": "", "operator": "", "brand": ""}
    return None
X.nominatim = fake_nom
def fake_official(m):
    calls["off"].append(m["url"])
    return X.parse_official(OFF) if "ba-trieu" in m["url"] else {"description": "", "phone": "", "address": "", "hours": "", "tenants": []}
X.official = fake_official
X.wd_search = lambda name: ""
X.wikidata = lambda qid: {"image": "Vincom Ba Trieu.jpg", "website": "", "viwiki": "Vincom Center Bà Triệu", "enwiki": "",
                          "label_en": "Vincom Center Ba Trieu"}
X.wiki_summary = lambda lang, title: None if not title else {"text": "Vincom Center Bà Triệu là tổ hợp văn phòng và trung tâm thương mại khai trương năm 2004.",
                                      "url": "https://vi.wikipedia.org/wiki/Vincom", "title": title}
def fake_claude(body, timeout=60):
    calls["ai"] += 1
    txt = body["messages"][0]["content"]
    assert "Zara" in txt and "khai trương năm 2004" in txt
    return {"content": [{"type": "text", "text": json.dumps({"summary": "Trung tâm mua sắm cao cấp giữa phố Bà Triệu, Hà Nội.",
                                                              "body": "## Giới thiệu\n" + "Vincom Center Bà Triệu khai trương năm 2004. " * 12})}]}
M._claude = fake_claude
X.commons_file = lambda t: {"url": "https://upload.wikimedia.org/x.jpg", "thumb": "", "author": "A", "license": "CC BY-SA 4.0",
                            "license_url": "", "page": "https://commons.wikimedia.org/wiki/File:x.jpg", "source": "Wikimedia Commons"}
X._save = lambda f: {"url": "/media/x.jpg", "thumb": "/media/x.jpg", "credit": {"author": f["author"], "license": f["license"]}}
K.search_images = lambda qy, limit=8: []
X.time.sleep = lambda s: None

with app.app_context():
    r1 = X.tick(budget=300, force=True)
check(r1["stage"] == "done", f"một lượt chạy hết chu kỳ ({r1})")
s = r1["stats"]
check(s["located"] == 4 and s["not_found"] == 1, "định vị 4 TTTM (3 qua OSM, 1 qua Nominatim), 1 không tìm thấy")
check(calls["nom"] == ["Vincom Mega Mall Ocean City", "Vincom Center Phạm Ngọc Thạch"], "chỉ tra Nominatim khi OSM không có")

with app.app_context():
    rows = X._rows()
    check(set(rows) == {"vincom-mega-mall-ocean-city", "vincom-center-ba-trieu", "vincom-mega-mall-smart-city", "aeon-mall-long-bien"},
          "4 TTTM có trên bản đồ; TTTM chưa định vị không được thêm")
    bt = rows["vincom-center-ba-trieu"]
    m = json.loads(bt["extra"])["mall"]
    check(bt["category"] == "mua-sam" and "trung tâm thương mại" in bt["tags"] and bt["code"].startswith("X24-"), "danh mục Mua sắm, thẻ TTTM, có mã")
    check(bt["address"].startswith("191 Bà Triệu") and bt["hours"] == "T2–CN 09:30–22:00" and bt["phone"] == "024 3974 9999",
          "địa chỉ + giờ từ OSM, điện thoại từ trang chính thức")
    check(bt["website"] == "https://vincom.com.vn/vincom-center-ba-trieu" and bt["name_en"] == "Vincom Center Ba Trieu", "website chính thức + tên tiếng Anh")
    check(m["counts"] == {"brands": 2, "restaurants": 1, "services": 1}, f"gian hàng OSM + trang chính thức ({m['counts']})")
    check(any(x["name"] == "Starbucks" for x in m["tenants"]["brands"]), "thêm tên gian hàng từ trang chính thức")
    check(m["summary"].startswith("Trung tâm mua sắm") and "## Nhãn hàng" in bt["description"] and "- Zara" in bt["description"]
          and "## Dịch vụ & vui chơi" in bt["description"] and "OpenStreetMap" in bt["description"], "mô tả = bài AI + danh sách 3 nhóm + ghi nguồn")
    check(any(x["title"] == "OpenStreetMap" for x in m["sources"]) and any("seohot" in x["url"] for x in m["sources"]), "lưu nguồn")
    check(json.loads(bt["images"])[0]["credit"]["license"] == "CC BY-SA 4.0", "ảnh Wikidata có giấy phép, ghi công")
    check(calls["ai"] == 1, "chỉ gọi AI cho TTTM có tư liệu / đủ gian hàng")
    aeon = q("SELECT * FROM pois WHERE id=?", (pid_aeon,), one=True)
    check(aeon["description"].startswith("Mô tả do quản trị viên") and aeon["phone"] == "024 3269 3000",
          "TTTM nhập tay: giữ mô tả, chỉ điền trường trống, không thêm trùng")
    check(q("SELECT COUNT(*) n FROM pois WHERE name LIKE 'AEON%'", one=True)["n"] == 1, "không tạo bản trùng AEON")
    oc = rows["vincom-mega-mall-ocean-city"]
    check(oc["ward_slug"] is None and oc["address"] == "Văn Giang, Hưng Yên", "TTTM ngoài Hà Nội không gắn phường")
    check(json.loads(oc["extra"])["mall"]["img_fail"] == 1, "không có ảnh hợp lệ → ghi lần thất bại, không gắn ảnh bừa")

# chạy lại khi chưa đủ 7 ngày → nghỉ
with app.app_context():
    r2 = X.tick(budget=300)
check(r2.get("idle") and r2["next_in_h"] > 160, "chưa đủ 7 ngày thì không chạy lại")

# chu kỳ sau: dữ liệu giữ nguyên → không gọi AI lại; mô tả tự động được cập nhật lại an toàn
with app.app_context():
    X.tick(budget=300, force=True)
check(calls["ai"] == 1, "tư liệu không đổi → không viết lại bài (tiết kiệm AI)")

# ------------------------------------------------------------------ API
r = c.get("/api/public/malls?region=hanoi")
j = r.get_json()
check(r.status_code == 200 and j["total"] == 4 and all(x["region"] == "hanoi" for x in j["items"]), "API công khai lọc theo vùng")
bt = [x for x in j["items"] if x["name"] == "Vincom Center Bà Triệu"][0]
check(bt["counts"]["brands"] == 2 and bt["image"] and bt["summary"], "API trả gian hàng, ảnh, tóm tắt")
check(c.get("/api/public/malls/cron").status_code == 401, "cron không có khoá → 401")
r = c.get("/api/public/malls/cron?key=cron-test-secret")
check(r.status_code == 200 and r.get_json().get("idle"), "cron có khoá chạy được")
check(c.get("/api/admin/malls").status_code == 401, "trạng thái quản trị cần đăng nhập")
lg = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).get_json()
tok = lg.get("token") or lg.get("access_token") or ""
r = c.get("/api/admin/malls", headers={"Authorization": f"Bearer {tok}"})
if r.status_code == 200:
    st = r.get_json()
    check(st["on_map"] == 4 and st["with_images"] == 1 and st["with_tenants"] >= 1, f"trạng thái quản trị ({st['on_map']} trên bản đồ)")

os.environ["MALLS_ENRICH"] = "0"
with app.app_context():
    check(X.tick(force=True) == {"off": True}, "MALLS_ENRICH=0 tắt công cụ")

print(f"OK — {ok} kiểm tra đạt")
