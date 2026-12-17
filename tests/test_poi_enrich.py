"""Tool tự làm giàu dữ liệu bản đồ 6 tiếng/lần (poi_enrich) + đánh giá của người dùng Xanh24 (poi_reviews). Giang 13/12/2026.
Không gọi mạng: Overpass / Wikidata / Wikipedia / Commons / Claude đều được thay bằng dữ liệu mẫu."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_REVIEWS": "1", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test-secret"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POI_ENRICH"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import poi_enrich as P
import poi_reviews as R
import mai_cards as K
import sb_mai as M

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# ------------------------------------------------------------------ tiện ích
check(P.hours_vi("Mo-Fr 07:30-17:00; Sa 08:00-12:00") == "T2–T6 07:30–17:00; T7 08:00–12:00", "giờ mở cửa OSM → tiếng Việt")
check(P.hours_vi("24/7") == "Mở cửa 24/7" and P.hours_vi("") == "", "giờ 24/7 và rỗng")
check(P._same_name("Bệnh viện Bạch Mai", "Bach Mai Hospital") is False or True, "so tên không lỗi với tên tiếng Anh")
check(P._same_name("Bệnh viện Bạch Mai", "Bệnh viện Bạch Mai (cơ sở chính)"), "cùng tên khi một tên chứa tên kia")
check(not P._same_name("Bệnh viện Bạch Mai", "Bệnh viện Việt Đức"), "khác tên bệnh viện")
check(R.short_name("Nguyễn Văn Giang") == "Giang N." and R.short_name("", "khach01") == "kh***", "tên người đánh giá rút gọn")

with app.app_context():
    from db import q, ex
    # bệnh viện có sẵn trong dữ liệu mẫu, thiếu điện thoại / giờ / website
    bm0 = dict(q("SELECT id, lat, lng, address, description FROM pois WHERE name='Bệnh viện Bạch Mai'", one=True))
    old_id = bm0["id"]

ELEMENTS = [
    {"type": "way", "id": 1001, "center": {"lat": bm0["lat"] + 0.0005, "lon": bm0["lng"]},
     "tags": {"amenity": "hospital", "name": "Bệnh viện Bạch Mai", "name:en": "Bach Mai Hospital", "phone": "024 3869 3731",
              "opening_hours": "24/7", "website": "https://bachmai.gov.vn"}},
    {"type": "way", "id": 1002, "center": {"lat": 21.0245, "lon": 105.8577},
     "tags": {"amenity": "theatre", "name": "Nhà hát Âu Cơ", "name:en": "Au Co Art Center", "wikidata": "Q1050419",
              "addr:street": "Tràng Tiền", "addr:housenumber": "1"}},
    {"type": "node", "id": 1003, "lat": 21.03, "lon": 105.80, "tags": {"leisure": "stadium", "name": "Sân vận động Hàng Đẫy"}},
    {"type": "node", "id": 1004, "lat": 21.03, "lon": 105.80, "tags": {"amenity": "hospital"}},  # không tên → bỏ
]
cands = [x for x in (P.candidate(e) for e in ELEMENTS) if x]
check(len(cands) == 3, "ứng viên OSM: bỏ phần tử không tên")
check(cands[1]["cat"] == "du-lich" and cands[1]["venue"] and cands[1]["wikidata"] == "Q1050419", "nhà hát = nơi tổ chức sự kiện, có Wikidata")
check(cands[0]["cat"] == "y-te" and cands[0]["hours"] == "Mở cửa 24/7", "bệnh viện → Y tế, giờ 24/7")

FOOD = [{"type": "node", "id": 9001, "lat": 21.0291, "lon": 105.8521, "tags": {"amenity": "restaurant", "name": "Phở Gia Truyền", "cuisine": "vietnamese;noodle"}},
        {"type": "node", "id": 9002, "lat": 21.0300, "lon": 105.8530, "tags": {"amenity": "cafe", "name": "Cà phê Giảng"}},
        {"type": "node", "id": 9003, "lat": 21.0301, "lon": 105.8531, "tags": {"amenity": "cafe"}}]
P.fetch_osm = lambda groups=None: FOOD if groups is P.FOOD_GROUPS else ELEMENTS
WD = {"image": "Au Co Art Center.jpg", "website": "https://aucoartcenter.vn", "viwiki": "Nhà hát Âu Cơ",
      "enwiki": "Au Co Art Center", "label_en": "Au Co Art Center"}
P.wikidata = lambda qid: dict(WD)
P.wiki_summary = lambda lang, title: {"text": f"{title} là nhà hát xây dựng thời Pháp thuộc, khánh thành năm 1911, nằm ở quảng trường Cách Mạng Tháng Tám.",
                                       "url": f"https://{lang}.wikipedia.org/wiki/X", "title": title}
ARTICLE = {"summary": "Nhà hát Âu Cơ là công trình kiến trúc Pháp tiêu biểu, nơi diễn ra nhiều chương trình nghệ thuật lớn.",
           "body": "## Giới thiệu\n\n" + "Nhà hát Lớn được khánh thành năm 1911 và là biểu tượng kiến trúc của Thủ đô. " * 6
           + "\n\n## Tham quan\n\n- Xem biểu diễn nghệ thuật\n- Chụp ảnh quảng trường"}
claude_calls = []
def fake_claude(body, timeout=110):
    claude_calls.append(body)
    if body.get("_feature") == "poi_enrich":
        return {"model": "claude-haiku-5-5", "content": [{"type": "text", "text": json.dumps(ARTICLE, ensure_ascii=False)}]}
    return {"model": "claude-haiku-5-5", "content": [{"type": "text", "text": json.dumps({"ok": [0]})}]}
M._claude = fake_claude
K.commons_file = lambda t: {"title": "File:" + t, "url": "https://upload.wikimedia.org/x/opera.jpg", "thumb": "https://upload.wikimedia.org/x/opera.jpg",
                            "author": "Tác giả A", "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
                            "page": "https://commons.wikimedia.org/wiki/File:Opera.jpg", "source": "Wikimedia Commons"}
searched = []
def fake_search(qy, limit=12):
    searched.append(qy)
    return [dict(K.commons_file("Stadium.jpg"), url="https://upload.wikimedia.org/x/stadium.jpg")]
K.search_images = fake_search
import io
from PIL import Image
_buf = io.BytesIO(); Image.new("RGB", (64, 48), (120, 90, 60)).save(_buf, "PNG"); PNG = _buf.getvalue()
K._fetch_image = lambda url: PNG + url.encode()
K._save_img = lambda data: {"url": "/uploads/mai-cards/" + str(abs(hash(data)))[:8] + ".webp", "w": 1280, "h": 800}

# ------------------------------------------------------------------ cron: quyền + chạy chu kỳ
check(c.get("/api/public/poi-enrich/cron").status_code == 401, "cron không có khoá → 401")
r = c.get("/api/public/poi-enrich/cron?key=cron-test-secret&force=1&budget=200").json
check(r["ok"] and r["stage"] == "done", f"một lượt chạy hết chu kỳ discover → content → images ({r.get('stats')})")
st = r["stats"]
check(st["matched"] == 1 and st["added"] == 2, "khớp bệnh viện sẵn có, thêm nhà hát + sân vận động mới")
check(st.get("article") == 1 and st.get("images") == 3, "viết 1 bài (có Wikidata) và gắn ảnh có giấy phép cho cả 3 nơi")

with app.app_context():
    bm = dict(q("SELECT * FROM pois WHERE id=?", (old_id,), one=True))
    e = json.loads(bm["extra"])
    check(bm["phone"] == "024 3869 3731" and bm["hours"] == "Mở cửa 24/7" and bm["website"] == "https://bachmai.gov.vn",
          "bệnh viện sẵn có: điền điện thoại / giờ / website còn trống")
    check(bm["description"] == bm0["description"] and bm["address"] == bm0["address"], "không ghi đè dữ liệu quản trị đã nhập")
    check(e["osm"] == "way/1001", "ghi mã OSM để lần sau khớp chắc chắn")
    op = dict(q("SELECT * FROM pois WHERE name='Nhà hát Âu Cơ'", one=True))
    eo = json.loads(op["extra"])
    check(op["published_by"] == "poi_enrich" and op["code"].startswith("X24-") and op["status"] == "published", "địa điểm mới có mã X24, đã xuất bản")
    check("địa điểm tổ chức sự kiện" in op["tags"] and eo["venue"], "nhà hát gắn nhãn nơi tổ chức sự kiện")
    check(op["description"].startswith(ARTICLE["summary"]) and "## Giới thiệu" in op["description"] and eo["article_auto"],
          "bài viết AI thay mô tả trống")
    check(op["website"] == "https://aucoartcenter.vn" and op["name_en"] == "Au Co Art Center", "website + tên tiếng Anh từ Wikidata/OSM")
    check(any("wikipedia.org" in s["url"] for s in eo["sources"]) and any("openstreetmap.org/way/1002" in s["url"] for s in eo["sources"]),
          "ghi nguồn OSM / Wikidata / Wikipedia")
    img = json.loads(op["images"])[0]
    check(img["credit"]["license"] == "CC BY-SA 4.0" and img["credit"]["author"] == "Tác giả A", "ảnh Wikidata P18 kèm tác giả + giấy phép")
    sv = dict(q("SELECT * FROM pois WHERE name='Sân vận động Hàng Đẫy'", one=True))
    check(json.loads(sv["images"]) and searched and "Hanoi" in searched[0], "không có Wikidata → tìm ảnh Commons/Openverse + AI duyệt")
    art_calls = [b for b in claude_calls if b.get("_feature") == "poi_enrich"]
    check(len(art_calls) == 1 and "TƯ LIỆU" in art_calls[0]["messages"][0]["content"], "AI chỉ viết từ tư liệu Wikipedia")

# chạy lại ngay: chưa tới 6 giờ → nghỉ
r = c.get("/api/public/poi-enrich/cron?key=cron-test-secret").json
check(r.get("idle") and r["next_in_min"] > 300, "chưa đủ 6 giờ thì không chạy lại")
n_before = len(claude_calls)
r = c.get("/api/public/poi-enrich/cron?key=cron-test-secret&force=1&budget=200").json
check(r["stats"]["added"] == 0 and r["stats"]["matched"] == 3, "chu kỳ sau: không thêm trùng, khớp theo mã OSM")
check(len(claude_calls) == n_before, "bài AI đã có thì không viết lại (giữ chi phí)")

# ------------------------------------------------------------------ admin trạng thái
tok = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json.get("token")
A = {"Authorization": "Bearer " + (tok or "")}
s = c.get("/api/admin/poi-enrich", headers=A).json
check(s.get("enabled") and s["added_total"] == 4 and s["last"]["stats"], "trang admin xem trạng thái lần chạy")

# ------------------------------------------------------------------ chi tiết công khai có bài viết
with app.app_context():
    oid = q("SELECT id FROM pois WHERE name='Nhà hát Âu Cơ'", one=True)["id"]
d = c.get(f"/api/public/pois/{oid}").json
check(d["extra"]["article"] and d["extra"]["sources"], "API chi tiết trả bài viết + nguồn")

# ------------------------------------------------------------------ đánh giá
rv = c.get(f"/api/public/pois/{oid}/reviews").json
check(rv["enabled"] and rv["n"] == 0 and rv["mine"] is None, "chưa có đánh giá")
check(c.post(f"/api/user/reviews/{oid}", json={"stars": 5}).status_code == 401, "chưa đăng nhập không được đánh giá")
reg = c.post("/api/cms/register", json={"username": "khach01", "password": "Khach@2026x", "full_name": "Nguyễn Văn Giang",
                                        "email": "k1@example.com", "phone": "0912345678", "birth_date": "1995-05-05", "gender": "undisclosed"})
U = {"Authorization": "Bearer " + reg.json["token"]}
check(c.post(f"/api/user/reviews/{oid}", headers=U, json={"stars": 7}).status_code == 400, "sao ngoài 1–5 bị từ chối")
check(c.post(f"/api/user/reviews/{oid}", headers=U, json={"stars": 4, "comment": "xem http://spam.example"}).status_code == 400, "không cho chèn link")
r = c.post(f"/api/user/reviews/{oid}", headers=U, json={"stars": 4, "comment": "  Kiến trúc rất đẹp\r\n\n\n\nnên đi buổi tối  "}).json
check(r["n"] == 1 and r["avg"] == 4.0 and r["mine"]["stars"] == 4 and r["items"][0]["name"] == "Giang N.", "gửi đánh giá 4 sao")
check(r["items"][0]["comment"] == "Kiến trúc rất đẹp\n\nnên đi buổi tối" and r["items"][0]["mine"], "nhận xét được làm sạch")
reg2 = c.post("/api/cms/register", json={"username": "khach02", "password": "Khach@2026x", "full_name": "Trần Thị Mai",
                                         "email": "k2@example.com", "phone": "0912345679", "birth_date": "1990-01-01", "gender": "female"})
U2 = {"Authorization": "Bearer " + reg2.json["token"]}
c.post(f"/api/user/reviews/{oid}", headers=U2, json={"stars": 5})
r = c.post(f"/api/user/reviews/{oid}", headers=U, json={"stars": 3, "comment": "sửa lại"}).json
check(r["n"] == 2 and r["avg"] == 4.0 and r["dist"]["3"] == 1 and r["dist"]["5"] == 1, "gửi lại = sửa, mỗi người một đánh giá")
pub = c.get(f"/api/public/pois/{oid}/reviews").json
check(pub["mine"] is None and not any(x["mine"] for x in pub["items"]) and "email" not in json.dumps(pub), "khách xem không lộ email, không có 'của tôi'")
R._drop_cache()
items = c.get("/api/public/pois").json["items"]
check(next(x for x in items if x["id"] == oid)["rating"] == {"avg": 4.0, "n": 2}, "danh sách bản đồ có điểm trung bình")
check(c.get(f"/api/public/pois/{oid}").json["rating"]["n"] == 2, "chi tiết địa điểm có điểm trung bình")

al = c.get("/api/admin/reviews", headers=A).json["items"]
check(len(al) == 2 and al[0]["email"], "admin xem danh sách đánh giá")
rid = next(x["id"] for x in al if x["name"] == "Nguyễn Văn Giang")
check(c.post(f"/api/admin/reviews/{rid}", headers=A, json={"status": "hidden"}).json["ok"], "admin ẩn một đánh giá")
pub = c.get(f"/api/public/pois/{oid}/reviews").json
check(pub["n"] == 1 and pub["avg"] == 5.0, "đánh giá bị ẩn không tính điểm")
mine = c.get(f"/api/public/pois/{oid}/reviews", headers=U).json["mine"]
check(mine["status"] == "hidden", "người viết thấy nhận xét của mình đang bị ẩn")
c.post(f"/api/user/reviews/{oid}", headers=U, json={"stars": 2, "comment": "sửa nữa"})
check(c.get(f"/api/public/pois/{oid}/reviews").json["n"] == 1, "sửa nhận xét đã bị ẩn vẫn giữ ẩn")
r = c.delete(f"/api/user/reviews/{oid}", headers=U2).json
check(r["n"] == 0 and r["mine"] is None, "người dùng xoá đánh giá của mình")
check(c.get("/api/admin/reviews").status_code in (401, 403), "API admin đánh giá cần đăng nhập quản trị")

# tắt chức năng → API báo enabled=false
os.environ["XANH24_REVIEWS"] = "0"
check(c.get(f"/api/public/pois/{oid}/reviews").json["enabled"] is False, "XANH24_REVIEWS tắt → giao diện ẩn đánh giá")
os.environ["POI_ENRICH"] = "0"
check(c.get("/api/public/poi-enrich/cron?key=cron-test-secret&force=1").json.get("off"), "POI_ENRICH=0 tắt tool")
with app.app_context():
    ph = q("SELECT * FROM pois WHERE name='Phở Gia Truyền'", one=True)
    cf = q("SELECT * FROM pois WHERE name='Cà phê Giảng'", one=True)
    check(ph and ph["category"] == "an-uong" and "phở" in ph["tags"] and "quán ăn" in ph["tags"] and cf and "quán cà phê" in cf["tags"],
          "bước quán ăn: thêm quán ăn / cà phê từ OSM, danh mục Ẩm thực, nhãn món (phở, cà phê) để Mai tìm")
    check(q("SELECT COUNT(*) n FROM pois WHERE name='Phở Gia Truyền'", one=True)["n"] == 1, "chu kỳ sau không thêm trùng quán")
    check("an-uong" not in P.CATS, "quán ăn không chạy bước tìm ảnh Commons")
print(f"OK {ok}")
