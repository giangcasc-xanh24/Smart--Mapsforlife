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
import geocode, mai_place as MP
real = lambda name, addr, lat, lng: {"name": name, "address": addr, "lat": lat, "lng": lng, "kind": "", "src": "photon"}
# kết quả THẬT của máy tìm (25/12/2026) cho từng cách ghi
BT = [real("Nhà Hàng New York Sports Bar", "38 Phố Bà Triệu, Tổ dân phố Lý Thường Kiệt, Hà Nội", 21.0236407, 105.8508563),
      real("Phố Bà Triệu", "Hà Trì, Hà Nội", 20.9669, 105.7826), real("38 Triệu Việt Vương", "Nguyễn Du 2, Hà Nội", 21.0174, 105.8503)]
FOUND = {"38 bà triệu": BT, "82 hai bà trưng": [real("82 Đường Hai Bà Trưng", "Xóm Tây, Bắc Ninh", 21.1451, 106.0216)],
         "phố hai bà trưng": [real("Phố Hai Bà Trưng", "Tổ dân phố Quán Sứ, Hà Nội", 21.0260, 105.8466)],
         "120/5 hoàng quốc việt": [real("Ngõ 5 Hoàng Quốc Việt", "Làng Dâu, Hà Nội", 21.0438, 105.8045), real("Ngõ 120 Đường Hoàng Quốc Việt", "Nghĩa Đô, Hà Nội", 21.0473, 105.7924)],
         "38 phố bà triệu cửa nam": BT, "phố bà triệu": BT[1:2] + [real("Phố Bà Triệu", "Tổ dân phố Lý Thường Kiệt, Hà Nội", 21.0233, 105.8508)],
         "bà triệu hà đông": BT[1:2], "tòa nhà lotte": [real("Tòa nhà Sông Đà", "162A Nguyễn Tuân, Hà Nội", 21.0009, 105.8018)]}
asked = []
def fake_search(settings, text, *a, **k):
    asked.append(text); return FOUND.get(text.lower(), [])
geocode.search = fake_search
HERE = (21.0190, 105.8495)

with app.app_context():
    r = A.act("Có bệnh viện nào gần đây?")
    check(r and r.get("need_geo") and "vị trí" in r["text"], "hỏi 'gần đây' khi chưa có vị trí: Mai xin vị trí (không gọi AI, không bịa)")
    r = A.act("Có bệnh viện nào gần đây?", geo=HERE)
    real = [x for x in r["spots"] if not x.get("ext")]
    check(len(real) == 2 and real[0]["name"].startswith("Bệnh viện Hữu nghị") and real[0]["dist"] < real[1]["dist"],
          "có vị trí: danh sách bệnh viện gần nhất trước, bỏ chỗ không tên")
    check(r["spots"][-1].get("ext") and r["spots"][-1]["map"].startswith("https://www.google.com/maps/search/"),
          "ít kết quả: thêm thẻ xem tất cả quanh đây trên Google Maps")
    s0 = r["spots"][0]
    check("dir=foot&locate=1" in s0["route"] and s0["route"].startswith("/?mode=web&pt=") and "Chỉ đường" in r["text"],
          "thẻ có nút Chỉ đường mở bản đồ, tự lấy vị trí và vẽ đường (gần thì đi bộ)")
    over[:] = [__import__("urllib.parse").parse.unquote(x) for x in over]
    check('amenity"="hospital' in over[0] and "around:2500,21.019,105.8495" in over[0], "tìm OSM đúng loại chỗ, quanh vị trí người dùng")
    r = A.act("Chỉ đường cho tôi tới 38 bà triệu, phường cửa nam, hà nội", geo=HERE)
    check(len(r["spots"]) == 1 and r["spots"][0]["name"] == "38 Phố Bà Triệu", "chỉ đường tới địa chỉ: tìm ra 38 Bà Triệu, hiện địa chỉ chứ không hiện tên quán ở đó")
    # ảnh Giang gửi 25/12 21:44: số đọc bằng lời
    asked.clear()
    r = A.act("Chỉ đường đến tòa nhà ba mươi tám bà triệu, phường cửa nam", geo=HERE)
    check(r["spots"] and r["spots"][0]["lat"] == 21.023641 and asked == ["38 bà triệu"], "'tòa nhà ba mươi tám bà triệu, phường cửa nam': ra đúng 38 Bà Triệu, chỉ tìm một lần")
    for s in ("chỉ đường 38 Bà Triệu", "tìm đường cho tôi tới ba tám Bà Triệu", "chỉ đường tới số 38 phố Bà Triệu Cửa Nam"):
        r = A.act(s, geo=HERE)
        check(r["spots"] and r["spots"][0]["name"] == "38 Phố Bà Triệu", f"'{s}': cũng ra")
    r = A.act("chỉ đường tới tám mươi hai Hai Bà Trưng", geo=HERE)
    check(r["spots"][0]["name"] == "Phố Hai Bà Trưng" and "chưa có đúng số 82" in r["text"], "không có đúng số nhà ở Hà Nội: dẫn tới phố và nói rõ, không dẫn sang Bắc Ninh")
    r = A.act("chỉ đường tới một trăm hai mươi xuyệt năm hoàng quốc việt", geo=HERE)
    check(r["spots"][0]["name"].startswith("Ngõ 120 "), "120 xuyệt 5: ngõ 120, không phải ngõ 5")
    r = A.act("chỉ đường tới bà triệu hà đông", geo=HERE)
    check(r["spots"][0]["lat"] == 20.9669, "nói cả quận: đúng phố ở quận ấy")
    A._get = lambda *a, **k: []
    check(not A.act("chỉ đường tới tòa nhà lotte", geo=HERE)["spots"], "máy tìm trả toà nhà khác tên: không nhận bừa")
    A._get = fake_get
    for s, want in {"tám mươi hai hai bà trưng": "82 hai bà trưng", "ba mươi hai bà trưng": "30 hai bà trưng", "hai mươi ba đình thôn": "23 đình thôn", "số năm ngõ sáu mươi hai láng": "số 5 ngõ 62 láng",
                    "ba mươi tám a phố huế": "38A phố huế", "một trăm linh năm láng hạ": "105 láng hạ", "ba đình": "ba đình", "phố hai bà trưng": "phố hai bà trưng", "hồ bảy mẫu": "hồ bảy mẫu", "chùa một cột": "chùa một cột"}.items():
        check(MP.digits(s, True) == want, f"đổi số: '{s}' thành '{want}'")
    for s in ("nhà tôi có ba người", "tôi sống ở ba mươi năm rồi", "năm nay tôi tám mươi tuổi", "tôi ở hai bà trưng"):
        check(MP.digits(s) == s, f"không phải số nhà, giữ nguyên: '{s}'")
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
    n0 = len(over)
    r = A.act("Quanh đây có quán phở nào ngon không Mai", geo=HERE)
    check(len(over) > n0 and 'amenity"="restaurant' in __import__('urllib.parse').parse.unquote(over[-1]),
          "'quán phở quanh đây' → tìm quán ăn gần, không rơi xuống AI")
    check("quán phở" not in str(A.act("Thành phố có gì hay gần đây", geo=HERE) or ""), "'thành phố' không bị hiểu là phở")

    # Overpass máy chính hết giờ → máy dự phòng trả lời (hỏi song song, lấy kết quả về trước)
    _ok_get = A._get
    def slow_main(url, params, timeout=8.0, data=None):
        if "overpass-api.de" in url:
            raise TimeoutError("The read operation timed out")
        return _ok_get(url, params, timeout, data)
    A._get = slow_main
    r = A.act("Có bệnh viện nào gần đây?", geo=(21.0191, 105.8496))
    check(len([x for x in r["spots"] if not x.get("ext")]) == 2, "Overpass chính hết giờ: vẫn có kết quả từ máy dự phòng")
    # không nguồn nào có quán (bản đồ trống + OSM lỗi) → KHÔNG dừng ở "chưa tìm thấy": giao cho AI + thẻ Google Maps
    def all_fail(url, params, timeout=8.0, data=None):
        if "reverse" in url:
            return {"address": {"road": "Phố Huế", "suburb": "Phường Hai Bà Trưng", "city": "Hà Nội"}}
        raise TimeoutError("The read operation timed out")
    A._get = all_fail
    r = A.act("Quanh đây có chỗ nào ăn sáng ngon Mai nhỉ", geo=HERE)
    check(r.get("handoff") and r["near"]["what"] == "quán ăn sáng" and "Phố Huế" in r["near"]["area"]
          and r["spots"][0]["ext"] and "qu%C3%A1n%20%C4%83n%20s%C3%A1ng/@21.01900,105.84950" in r["spots"][0]["map"],
          "ăn sáng quanh đây mà không có dữ liệu: chuyển AI kèm khu vực + thẻ tìm 'quán ăn sáng' quanh vị trí trên Google Maps")
    # có khoá Google Places: bản đồ + OSM không có quán → hỏi Google, thẻ ghi nguồn Google Maps, mở bằng Google Maps
    import io, json as _json
    gp = []
    class _R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def fake_open(req, timeout=None):
        gp.append((req.full_url, _json.loads(req.data), dict(req.header_items())))
        return _R(_json.dumps({"places": [
            {"id": "ChIJ1", "displayName": {"text": "Bánh cuốn Bà Hoành"}, "formattedAddress": "66 Tô Hiến Thành, Hà Nội",
             "location": {"latitude": 21.0200, "longitude": 105.8500}, "googleMapsUri": "https://maps.google.com/?cid=1",
             "primaryTypeDisplayName": {"text": "Nhà hàng"}},
            {"id": "ChIJ2", "displayName": {"text": "Quán xa lắm"}, "location": {"latitude": 21.3, "longitude": 105.5}}]}).encode())
    _uo = A.urllib.request.urlopen
    A.urllib.request.urlopen = fake_open
    os.environ["GOOGLE_PLACES_KEY"] = "test-key"
    try:
        r = A.act("Quanh đây có chỗ nào ăn sáng ngon Mai nhỉ", geo=HERE)
    finally:
        A.urllib.request.urlopen = _uo
    g0 = r["spots"][0] if r and r.get("spots") else {}
    check(gp and gp[0][1]["textQuery"] == "quán ăn sáng" and gp[0][1]["locationBias"]["circle"]["center"]["latitude"] == 21.019
          and "places.displayName" in gp[0][2].get("X-goog-fieldmask", ""), "Google Places: tìm 'quán ăn sáng' quanh vị trí khách")
    check(r["kind"] == "answer" and g0.get("name") == "Bánh cuốn Bà Hoành" and "Google Maps" in g0["kind"] and g0["map"] == "https://maps.google.com/?cid=1"
          and "destination_place_id=ChIJ1" in g0["route"] and not any(x["name"] == "Quán xa lắm" for x in r["spots"]),
          "thẻ Google: ghi nguồn, mở bằng Google Maps (không vẽ trên bản đồ Xanh24), bỏ quán quá xa")
    from db import get_setting
    check(get_setting("mai_places_usage", {}).get("n") == 1, "đếm lượt gọi Google trong tháng")
    os.environ["MAI_PLACES_MONTHLY"] = "1"
    A.urllib.request.urlopen = fake_open
    try:
        r = A.act("Quanh đây có chỗ nào ăn sáng ngon Mai nhỉ", geo=(21.0195, 105.8497))
    finally:
        A.urllib.request.urlopen = _uo
        os.environ.pop("GOOGLE_PLACES_KEY"); os.environ.pop("MAI_PLACES_MONTHLY")
    check(len(gp) == 1 and r.get("handoff"), "hết lượt Google trong tháng: không gọi nữa, chuyển AI + thẻ tìm")
    A._get = fake_get

# qua API trang Mai web: gửi kèm vị trí, kết quả lưu vào lịch sử
st = c.post("/api/public/guest/start", json={}).get_json()
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Có nhà thuốc nào gần đây không?", "geo": list(HERE)}).get_json()
check(j["ok"] and j.get("spots") and j["kind"] == "answer", "API: hỏi nhà thuốc gần đây trả thẻ kết quả")
h = c.get(f"/api/public/guest/{st['token']}").get_json()
check(h["msgs"][-1].get("spots"), "kết quả lưu trong lịch sử trò chuyện")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "ATM gần nhất ở đâu?"}).get_json()
check(j.get("need_geo"), "API: chưa gửi vị trí thì trả need_geo để trang hiện nút 'Dùng vị trí của tôi'")

# hỏi ăn sáng quanh đây, bản đồ không có quán → AI gợi ý món + quán nổi tiếng theo khu vực, thẻ Google Maps cho từng quán
import mai_general as MG
calls = []
def fake_ai(body, timeout=110):
    calls.append(body)
    out = {"kind": "general", "intent": "ăn sáng gần đây", "text": "Sáng nay anh thử phở bò hoặc bánh cuốn nóng nhé.",
           "maps": ["Phở Thìn Lò Đúc", "Phở Thìn Lò Đúc", "x"], "choices": [{"emoji": "🍜", "label": "Món nước", "ask": "Gợi ý món nước"}]}
    return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": __import__("json").dumps(out, ensure_ascii=False)}]}
sb_mai._claude = fake_ai
A._get = all_fail
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Quanh đây có chỗ nào ăn sáng ngon Mai nhỉ", "geo": list(HERE)}).get_json()
dyn = calls[-1]["system"][2]["text"] if calls else ""
check(j["ok"] and j["kind"] == "general" and "phở" in j["text"] and "VỊ TRÍ KHÁCH" in dyn and "Phố Huế" in dyn,
      "API: không có quán trong dữ liệu → AI trả lời theo khu vực khách đang đứng (không còn câu cụt)")
sp = j.get("spots") or []
check(len(sp) == 2 and sp[0]["name"] == "Phở Thìn Lò Đúc" and "/maps/dir/?api=1&destination=" in sp[0]["route"] and "ext" in sp[1]
      and "/maps/search/" in sp[1]["map"], "thẻ quán Mai gợi ý (bỏ trùng, bỏ tên rác) + thẻ tìm tất cả quanh đây")
check("B7" in MG.SYSTEM and '"maps"' in MG.SYSTEM, "prompt Mai web cho phép gợi ý quán nổi tiếng có thật khi dữ liệu chưa có")
sb_mai._claude = lambda body, timeout=110: (_ for _ in ()).throw(sb_mai.AIError("400 balance too low"))
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Gần đây có quán ăn nào không", "geo": list(HERE)}).get_json()
check(j["ok"] and j["kind"] == "answer" and j["spots"] and j["spots"][0]["ext"], "AI lỗi: vẫn trả câu ngắn + thẻ tìm quanh đây trên Google Maps")
A._get = fake_get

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
import mai_actions as MAX_
check(MAX_.x24_find("Phở Thìn", "13 Lò Đúc") == "/?mode=web&find=Ph%E1%BB%9F%20Th%C3%ACn%2C%2013%20L%C3%B2%20%C4%90%C3%BAc&dir=driving&locate=1" and MAX_.gmaps_search("quán phở")["x24"].startswith("/?mode=web&q="), "chỗ chưa có toạ độ: có đường mở bản đồ Xanh24")
gv = open(os.path.join(ROOT, "server/x24_guest.py"), encoding="utf-8").read(); mj = open(os.path.join(ROOT, "web/mai/mai.js"), encoding="utf-8").read()
check(all(f'"{k_}"' in mj.split("var RICH = ")[1].split(";")[0] and f'"{k_}"' in gv for k_ in ("drinks", "wallet", "products", "travel", "stay", "weather", "go_ad", "tour")), "app cho ông bà: hiện đủ các thẻ Mai có trên web")
print(f"OK {ok} kiểm tra")
