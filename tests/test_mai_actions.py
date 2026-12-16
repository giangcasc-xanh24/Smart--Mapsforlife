"""Mai làm thay người dùng trên web: tìm chỗ gần đây, chỉ đường tới địa chỉ, mở chức năng Xanh24 (server/mai_actions.py)."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_actions as A
import sb_mai

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# mạng ngoài giả: Overpass trả 2 bệnh viện, Nominatim trả 38 Bà Triệu
over, geo_q = [], []
def fake_get(url, params, timeout=8.0, data=None):
    if "overpass" in url:
        over.append(data)
        return {"elements": [{"type": "node", "lat": 21.0200, "lon": 105.8500, "tags": {"name": "Bệnh viện Hữu nghị Việt Đức", "addr:street": "Phủ Doãn", "addr:housenumber": "40"}},
                             {"type": "way", "center": {"lat": 21.0300, "lon": 105.8600}, "tags": {"name": "Bệnh viện Bạch Mai"}},
                             {"type": "node", "lat": 21.02, "lon": 105.85, "tags": {}}]}
    geo_q.append(params["q"])
    return [{"lat": "21.0185", "lon": "105.8510", "name": "", "display_name": "38, Bà Triệu, Phường Cửa Nam, Hà Nội, 10000, Việt Nam"}]
A._get = fake_get
HERE = (21.0190, 105.8495)

with app.app_context():
    r = A.act("Có bệnh viện nào gần đây?")
    check(r and r.get("need_geo") and "vị trí" in r["text"], "hỏi 'gần đây' khi chưa có vị trí: Mai xin vị trí (không gọi AI, không bịa)")
    r = A.act("Có bệnh viện nào gần đây?", geo=HERE)
    check(len(r["spots"]) == 2 and r["spots"][0]["name"].startswith("Bệnh viện Hữu nghị") and r["spots"][0]["dist"] < r["spots"][1]["dist"],
          "có vị trí: danh sách bệnh viện gần nhất trước, bỏ chỗ không tên")
    s0 = r["spots"][0]
    check("dir=foot&locate=1" in s0["route"] and s0["route"].startswith("/?mode=web&pt=") and "Chỉ đường" in r["text"],
          "thẻ có nút Chỉ đường mở bản đồ, tự lấy vị trí và vẽ đường (gần thì đi bộ)")
    over[:] = [__import__("urllib.parse").parse.unquote(x) for x in over]
    check('amenity"="hospital' in over[0] and "around:2500,21.019,105.8495" in over[0], "tìm OSM đúng loại chỗ, quanh vị trí người dùng")
    r = A.act("Chỉ đường cho tôi tới 38 bà triệu, phường cửa nam, hà nội", geo=HERE)
    check(r["spots"] and "Bà Triệu" in r["spots"][0]["address"] and geo_q[-1].startswith("38 bà triệu"), "chỉ đường tới địa chỉ: tìm ra 38 Bà Triệu")
    check("Hà Nội, Hà Nội" not in geo_q[-1], "địa chỉ đã có Hà Nội thì không thêm lần nữa")
    r = A.act("Làm sao để đi đến hồ gươm?")
    check(r and r["spots"] and "driving" in r["spots"][0]["route"], "chưa có vị trí: vẫn tìm ra nơi đến, chỉ đường bằng xe")
    r = A.act("chỉ đường giúp mình")
    check(r and "tới đâu" in r["text"], "chỉ đường mà chưa nói nơi đến: Mai hỏi lại")
    r = A.act("Mở túi xu của tôi")
    check(r and r["links"][0]["url"] == "/dashboard/user#xu", "mở chức năng: Túi Xu")
    r = A.act("Muốn đăng quảng cáo lên màn hình thì vào đâu?")
    check(r and r.get("go_ad") and r["go_ad"]["packs"][1]["url"].startswith("/partner/?"), "đăng quảng cáo: thẻ kế hoạch + nút đặt ngay (mở /partner)")
    check(A.act("Túi Xu là gì?")["kind"] == "wallet", "Túi Xu là gì → thẻ chính sách Xu (không cần AI)")
    check(A.act("Tối nay xem phim gì?") is None and A.act("Cuối tuần này Hà Nội có sự kiện gì?") is None,
          "câu hỏi thường (là gì, xem phim gì, sự kiện) vẫn để Mai AI trả lời")
    r = A.act("Công viên nào gần đây?", geo=HERE)
    check('leisure"="park' in __import__('urllib.parse').parse.unquote(over[-1]), "công viên không bị nhầm thành bệnh viện")
    r = A.act("Tìm cho tôi quán cà phê gần đây", geo=HERE)
    check('amenity"="cafe' in __import__('urllib.parse').parse.unquote(over[-1]), "'cho tôi' không bị nhầm thành chợ")

# qua API trang Mai web: gửi kèm vị trí, kết quả lưu vào lịch sử
st = c.post("/api/public/guest/start", json={}).get_json()
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Có nhà thuốc nào gần đây không?", "geo": list(HERE)}).get_json()
check(j["ok"] and j.get("spots") and j["kind"] == "answer", "API: hỏi nhà thuốc gần đây trả thẻ kết quả")
h = c.get(f"/api/public/guest/{st['token']}").get_json()
check(h["msgs"][-1].get("spots"), "kết quả lưu trong lịch sử trò chuyện")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "ATM gần nhất ở đâu?"}).get_json()
check(j.get("need_geo"), "API: chưa gửi vị trí thì trả need_geo để trang hiện nút 'Dùng vị trí của tôi'")

# muốn mời Mai nước / hỏi menu nước (chưa tới lúc Mai khát) → menu nước ngay, không để AI "giả vờ" nhận quà
for t in ("Tặng cốc trà đá nhé", "Mời Mai cà phê nha", "menu nước", "Mai có khát không", "tặng quà cho Mai"):
    check(A.wants_drink(A._norm(t)), f"muốn mời Mai: “{t}” → menu nước")
for t in ("trà đá ở đâu ngon", "quán cà phê gần đây", "cho tôi xem menu nhà hàng", "mời bạn đi xem phim"):
    check(not A.wants_drink(A._norm(t)), f"không phải mời Mai: “{t}”")
check(A.wants_drink(A._norm("Menu để chọn đâu"), [{"q": "x", "a": "Menu nước mời Mai gồm nước lọc, trà đá 50 Xu Go!"}]),
      "“Menu để chọn đâu” ngay sau câu Mai nói về mời nước → menu nước")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Tặng cốc trà đá nhé"}).get_json()
check(j["drinks"] and j["drink"] == "tra_da" and j["k"] == "general" and "Trà đá".lower() in j["text"].lower() and "đã nhận" not in j["text"],
      "API: trả menu nước (chọn sẵn trà đá), câu Mai không nói đã nhận quà; câu này dùng được để mời (k=general)")
import mai_general as MG
ch = MG.choices([{"emoji": "🍜", "label": "Món nước", "ask": "Gợi ý món nước"}, {"label": "x"}, {"emoji": "🥗", "label": "Ăn chay", "ask": "Quán chay <b>"},
                 {"emoji": "🍢", "label": "Ăn vặt", "ask": "Gợi ý ăn vặt"}])
check([c_["label"] for c_ in ch] == ["Món nước", "Ăn vặt"], "nút chọn tiếp của AI: bỏ nhãn quá ngắn / có thẻ HTML, tối đa 4")
check(MG.choices([{"emoji": "🍜", "label": "Một nút", "ask": "a b"}]) == [], "chỉ một nút thì không hiện")

g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("function rcard(" in g and "drinkMenu(j.mid" in g and 'class="chs"' in g, "trang Mai: thẻ ảnh sự kiện/phim/địa điểm, nút chọn tiếp, menu nước khi khách muốn mời")
check("function spot(" in g and "data-geo" in g and "geo: GEO" in g, "trang Mai: thẻ kết quả + nút Dùng vị trí + gửi vị trí khi hỏi")
u = open(os.path.join(ROOT, "web/user/user.js"), encoding="utf-8").read()
check("me-xu" in u and "edit-profile" in u and "pwForm" in u, "trang Cá nhân: Túi Xu đầu trang, thông tin đã lưu thu gọn (bấm Sửa), đổi mật khẩu riêng")
print(f"OK {ok} kiểm tra")
