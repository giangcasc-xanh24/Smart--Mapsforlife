"""Mai tìm khách sạn (Agoda), tour (Viator), lên lịch trình (server/mai_stay.py): tắt mặc định, chế độ dữ liệu mẫu,
đọc API thật (giả lập), link đặt có mã theo dõi, câu hỏi tiếp không nhắc tên điểm đến, web + kiosk."""
import os, sys, tempfile, json
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "MAI_CHAT": "1", "ANTHROPIC_API_KEY": "sk-test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "GEMINI_API_KEY", "GROQ_API_KEY", "XANH24_STAY",
          "AGODA_SITE_ID", "AGODA_API_KEY", "VIATOR_API_KEY", "AGODA_CITY_IDS", "VIATOR_DEST_IDS"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_stay as S
import mai_travel as T
import sb_mai
import x24_guest
import x24_weather as W

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

W._http = lambda url, params, timeout=6.0: (_ for _ in ()).throw(OSError("no weather in test"))
T._image = lambda label, q: None
T._search_brief = lambda label: {"best_time": "Tháng 9–10", "now": "Mùa săn mây", "highlights": ["Fansipan", "Bản Cát Cát", "Mường Hoa"],
                                 "food": ["Lợn cắp nách", "Cá hồi"], "transport": [{"mode": "Xe limousine", "from": "Hà Nội", "time": "5–6 giờ", "price": "350.000đ", "note": ""}],
                                 "tips": ["Mang áo khoác dày"], "recent": [], "image_query": ""}
calls = []
def fake_claude(body, timeout=110):
    f = body.get("_feature"); calls.append(f)
    if f == "mai_stay_plan":
        d = body["messages"][0]["content"]
        check("H1: khách sạn Sapa Clay House" in d and "T1: tour Fansipan" in d, "AI lên lịch trình từ đúng khách sạn / tour tìm được")
        return {"content": [{"type": "text", "text": json.dumps({"title": "Sa Pa 2N1Đ", "days": [
            {"label": "Ngày 1 · Thứ Bảy 20/12", "items": [{"time": "Sáng", "text": "Limousine lên Sa Pa", "ref": None},
                                                         {"time": "Trưa", "text": "Nhận phòng", "ref": "H1"}, {"time": "Chiều", "text": "Bịa", "ref": "H9"}]},
            {"label": "Ngày 2", "items": [{"time": "Sáng", "text": "Lên Fansipan", "ref": "T1"}]}], "tip": "Mang áo ấm"}, ensure_ascii=False)}]}
    sysd = json.dumps(body.get("system"), ensure_ascii=False)
    if "CHUYẾN ĐI KHÁCH HỎI" in sysd:
        calls.append("talk_has_stay")
    return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
        {"text": "Sa Pa cuối tuần này đẹp lắm anh ạ, Mai tìm được mấy chỗ ở và tour bên dưới.",
         "choices": [{"emoji": "🚌", "label": "Đi bằng gì", "ask": "Đi Sa Pa bằng gì"}, {"emoji": "🍲", "label": "Ăn gì", "ask": "Sa Pa ăn gì"}]}, ensure_ascii=False)}]}
sb_mai._claude = fake_claude

# ---- hiểu câu hỏi
today = date(2026, 12, 16)  # thứ Tư
check(S.wants("Gợi ý khách sạn ở Sa Pa cuối tuần này") == {"hotel"}, "hỏi khách sạn")
check(S.wants("Sa Pa có tour gì hay") == {"tour"}, "hỏi tour")
check(S.wants("Lên lịch trình Sa Pa 2N1Đ") == {"plan", "hotel", "tour"}, "hỏi lịch trình → cả chỗ ở + tour")
for q in ["Sa Pa có gì chơi", "phong cảnh Sa Pa đẹp không", "Sa Pa chơi ở đâu", "3 ngày tới Sa Pa mưa không"]:
    check(not S.wants(q), f"không phải hỏi đặt chỗ: {q}")
t = S.trip("khách sạn Sa Pa cuối tuần này", today)
check(t["checkin"] == date(2026, 12, 19) and t["nights"] == 1 and t["adults"] == 2 and not t["guessed"], "cuối tuần này → thứ Bảy 19/12, 1 đêm, 2 người")
t = S.trip("Lên lịch trình Sa Pa 3 ngày 2 đêm từ 24/12, 4 người lớn, 2 bé", today)
check((t["checkin"], t["nights"], t["adults"], t["children"]) == (date(2026, 12, 24), 2, 4, 2), "đọc ngày, số đêm, người lớn, trẻ em")
check(S.trip("tour Hạ Long 2N1Đ", today)["guessed"] and S.trip("khách sạn 5/1", today)["checkin"] == date(2027, 1, 5), "không nói ngày → đoán; ngày đã qua → năm sau")

# ---- tắt mặc định
check(not S.enabled() and S.for_question("khách sạn Sa Pa", "Sa Pa") is None, "XANH24_STAY chưa bật → không có thẻ")
r = x24_guest._ask_general0("Sa Pa có khách sạn nào đẹp", "vi", [], None, None, None, None)
check("stay" not in r and not any("Khách sạn cuối tuần" == ch["label"] for ch in r["choices"]), "web: tắt thì giữ nguyên như cũ")

# ---- chế độ mẫu
os.environ["XANH24_STAY"] = "demo"
r = x24_guest._ask_general0("Sa Pa có gì chơi", "vi", [], None, None, None, None)
check("stay" not in r and r["choices"][0]["label"] == "Khách sạn cuối tuần", "hỏi chung về điểm đến → nút mời xem khách sạn / lịch trình")
r = x24_guest._ask_general0("Lên lịch trình Sa Pa 2 ngày 1 đêm cuối tuần này", "vi", [], None, None, None, None)
st = r["stay"]
check(st["demo"] and len(st["hotels"]) == 4 and len(st["tours"]) == 3 and all(h["demo"] for h in st["hotels"]), "demo: thẻ khách sạn + tour MẪU, ghi rõ")
check(st["plan"] and len(st["plan"]["days"]) == 2 and "mai_stay_plan" not in calls, "demo: lịch trình dựng từ dữ liệu, không gọi AI")
check("talk_has_stay" in calls, "lời Mai biết có thẻ chỗ ở / tour")
hist = [{"q": "Sa Pa có gì chơi", "a": "..."}]
r = x24_guest._ask_general0("khách sạn nào view đẹp?", "vi", hist, None, None, None, None)
check(r.get("stay", {}).get("place") == "Sa Pa", "hỏi tiếp không nhắc tên → hiểu là Sa Pa (câu trước)")
check(T.detect("khách sạn nào view đẹp?", [{"q": "thời tiết hôm nay", "a": ""}]) is None, "câu trước không có điểm đến → không đoán bừa")

# ---- dữ liệu thật (API giả lập)
os.environ.update({"XANH24_STAY": "1", "AGODA_SITE_ID": "1900", "AGODA_API_KEY": "k-agoda", "VIATOR_API_KEY": "k-viator",
                   "AGODA_CITY_IDS": json.dumps({"Sa Pa": 17188})})
seen = []
def fake_http(url, body=None, headers=None, timeout=8.0):
    seen.append((url, body, headers))
    if "agoda" in url:
        check(headers["Authorization"] == "1900:k-agoda" and body["criteria"]["cityId"] == 17188, "Agoda: khoá site:key + mã thành phố")
        return {"results": [
            {"hotelId": 1, "hotelName": "Sapa Clay House", "starRating": 4, "reviewScore": 9.1, "reviewCount": 820, "currency": "VND",
             "dailyRate": 1250000.4, "crossedOutRate": 1600000, "discountPercentage": 22, "imageURL": "http://pix.agoda.net/1.jpg",
             "landingURL": "https://www.agoda.com/partners/partnersearch.aspx?hid=1&cid=1900", "includeBreakfast": True, "freeWifi": True},
            {"hotelId": 2, "hotelName": "No price", "landingURL": "https://www.agoda.com/x"}]}
    if url.endswith("/destinations"):
        return {"destinations": [{"destinationId": 20, "name": "Vietnam", "lookupId": "2.20"},
                                 {"destinationId": 4713, "name": "Sapa", "lookupId": "2.20.4713"},
                                 {"destinationId": 99, "name": "Sapa", "lookupId": "1.99"}]}
    if url.endswith("/products/search"):
        check(headers["exp-api-key"] == "k-viator" and body["filtering"]["destination"] == "4713", "Viator: khoá API + điểm đến tự tra (Sapa ở Việt Nam)")
        return {"products": [{"productCode": "P1", "title": "Fansipan cable car day trip", "productUrl": "https://www.viator.com/tours/P1?mcid=42&pid=P0",
                              "images": [{"variants": [{"url": "https://media.tacdn.com/s.jpg", "width": 200}, {"url": "https://media.tacdn.com/m.jpg", "width": 720}]}],
                              "reviews": {"totalReviews": 310, "combinedAverageRating": 4.83}, "pricing": {"summary": {"fromPrice": 59.5}, "currency": "USD"},
                              "duration": {"fixedDurationInMinutes": 480}, "flags": ["FREE_CANCELLATION"]}]}
    raise AssertionError(url)
S._http = fake_http
S._mem.clear()
r = x24_guest._ask_general0("Lên lịch trình Sa Pa 2 ngày 1 đêm từ 20/12", "vi", [], None, None, None, None)
st = r["stay"]
h, v = st["hotels"][0], st["tours"][0]
check(len(st["hotels"]) == 1 and h["price"] == 1250000 and h["old"] == 1600000 and h["img"].startswith("https://"), "Agoda: giá/đêm, giá gạch, ảnh https, bỏ khách sạn không có giá")
check("tag=mai-web" in h["url"] and "cid=1900" in h["url"], "link đặt Agoda giữ mã đối tác + thêm mã kênh mai-web")
check(v["img"].endswith("m.jpg") and v["rating"] == 4.8 and v["duration"] == "8 giờ" and v["free_cancel"] and "campaign=mai-web" in v["url"], "Viator: ảnh vừa cỡ, đánh giá, thời lượng, link có mã")
check(st["plan"]["days"][0]["items"][1]["ref"] == "H1" and st["plan"]["days"][0]["items"][2]["ref"] is None, "lịch trình AI: giữ mã thật, bỏ mã bịa")
check(not st["demo"] and st["checkin"] == "2026-12-20", "dữ liệu thật, đúng ngày khách nói")
n = len(seen)
x24_guest._ask_general0("khách sạn Sa Pa từ 20/12", "vi", [], None, None, None, None)
check(len(seen) == n, "kết quả tìm được lưu ngắn hạn, không gọi API lại")

# ---- thiếu khoá / thiếu mã thành phố → không bịa
os.environ.pop("AGODA_CITY_IDS")
S._mem.clear()
check(S.agoda_hotels("Sa Pa", S.trip("x"), "vi") == [], "chưa có mã thành phố Agoda → không có thẻ khách sạn")
os.environ.pop("VIATOR_API_KEY")
check(S.viator_tours("Sa Pa", S.trip("x"), "vi") == [] and S.for_question("tour Sa Pa", "Sa Pa") is None, "thiếu khoá → không thẻ, không dữ liệu giả")

# ---- kiosk
os.environ["XANH24_STAY"] = "demo"
rr = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Gợi ý khách sạn ở Sa Pa cuối tuần này", "lang": "vi"}).get_json()
check(rr["ok"] and rr["stay"]["hotels"], "kiosk: có khối khách sạn (màn hình tóm tắt, đặt qua điện thoại)")
html = open(os.path.join(ROOT, "web", "guest", "index.html"), encoding="utf-8").read()
check("function stcard" in html and 'rel="noopener sponsored nofollow"' in html and "Xanh24 có thể nhận hoa hồng" in html, "trang Khách: thẻ + công bố hoa hồng")
check("stayKiosk(r.stay)" in open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read(), "kiosk.html hiện khối chỗ ở / tour")
print(f"OK {ok} checks")
