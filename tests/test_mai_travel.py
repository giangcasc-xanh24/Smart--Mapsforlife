"""Mai tư vấn du lịch (server/mai_travel.py): nhận ra câu hỏi điểm đến, bản tin tìm web (lưu lại), ảnh có giấy phép,
lời trò chuyện + tour đối tác, web + kiosk, AI lỗi vẫn trả lời bằng dữ liệu thật."""
import os, sys, tempfile, json
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "MAI_CHAT": "1", "ANTHROPIC_API_KEY": "sk-test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "GEMINI_API_KEY", "GROQ_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import x24_weather as W
import mai_travel as T
import mai_cards
import sb_mai
import x24_guest
import mai_general as MG

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def fake_http(url, params, timeout=6.0):
    now = datetime.now(timezone(timedelta(hours=7))).replace(minute=0, second=0, microsecond=0)
    if "geocoding" in url:
        return {"results": [{"name": "Phú Yên", "latitude": 13.1, "longitude": 109.3}]} if params["name"] == "Phú Yên" else {"results": []}
    hrs = [now.replace(hour=0) + timedelta(hours=i) for i in range(168)]
    ts = [h.strftime("%Y-%m-%dT%H:%M") for h in hrs]
    if "air-quality" in url:
        return {"current": {"us_aqi": 30, "pm2_5": 8}, "hourly": {"time": ts[:72], "us_aqi": [30] * 72}}
    days = [(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    return {"current": {"time": now.strftime("%Y-%m-%dT%H:%M"), "temperature_2m": 8, "relative_humidity_2m": 85, "apparent_temperature": 5,
                        "is_day": 1, "precipitation": 0, "weather_code": 3, "wind_speed_10m": 5},
            "hourly": {"time": ts, "temperature_2m": [8] * 168, "precipitation_probability": [5] * 168, "weather_code": [2] * 168, "is_day": [1] * 168},
            "daily": {"time": days, "weather_code": [3] * 7, "temperature_2m_max": [12] * 7, "temperature_2m_min": [5] * 7,
                      "precipitation_probability_max": [10] * 7, "precipitation_sum": [0] * 7, "uv_index_max": [3] * 7,
                      "sunrise": [d + "T06:30" for d in days], "sunset": [d + "T17:18" for d in days]}}
W._http = fake_http

# ---- nhận ra câu hỏi điểm đến (không cần AI)
for qq, want in [("Lạnh thế này, không biết trên sapa thế nào nhỉ", "Sa Pa"), ("Sa Pa có gì chơi", "Sa Pa"), ("cuối tuần này đi Mộc Châu được không", "Mộc Châu"),
                 ("Đà Lạt mùa nào đẹp", "Đà Lạt"), ("đi Hạ Long bằng gì", "Hạ Long"), ("Ninh Bình ăn gì ngon", "Ninh Bình"), ("Sa Pa có tuyết không", "Sa Pa")]:
    d = T.detect(qq)
    check(d and d[0] == want, f"điểm đến: {qq} → {want}")
for qq in ["Hà Nội có gì chơi", "thời tiết hôm nay", "Sa Pa", "toà nhà có mấy tầng", "Công ty Đà Lạt Xanh ở tầng mấy"]:
    check(not T.detect(qq), f"không phải câu tư vấn du lịch: {qq}")

# ---- AI giả: bản tin (có kết quả tìm web), lời trò chuyện, duyệt ảnh
calls = []
MODE = {"talk": "ok"}
def fake_claude(body, timeout=110):
    f = body.get("_feature"); calls.append(f)
    if f == "mai_travel_brief":
        brief = {"best_time": "Tháng 9–10 lúa chín và tháng 12–2 săn mây, băng tuyết.", "now": "Giữa tháng 12 Sa Pa vào mùa săn mây đẹp nhất, có ngày đỉnh Fansipan đóng băng.",
                 "highlights": ["Đỉnh Fansipan bằng cáp treo", "Bản Cát Cát", "Thung lũng Mường Hoa"], "food": ["Lợn cắp nách", "Cá hồi Sa Pa"],
                 "transport": [{"mode": "Xe limousine", "from": "Hà Nội", "time": "5–6 giờ", "price": "300.000–450.000đ", "note": "đón phố cổ"},
                               {"mode": "Tàu hoả", "from": "Hà Nội", "time": "8 giờ đến Lào Cai", "price": "", "note": ""}],
                 "tips": ["Mang áo khoác dày"], "recent": [{"title": "Sa Pa đón khách săn băng", "url": "https://vnexpress.net/sa-pa-bang?utm_source=x", "source": "VnExpress", "date": "14/12/2026"},
                                                           {"title": "Bài bịa", "url": "https://fake.example/bia", "source": "?"}],
                 "image_query": "Sapa rice terraces"}
        return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [
            {"type": "server_tool_use", "name": "web_search"},
            {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": "https://vnexpress.net/sa-pa-bang", "title": "Sa Pa đón khách săn băng"}]},
            {"type": "text", "text": json.dumps(brief, ensure_ascii=False)}]}
    if f == "mai_cards_img":
        return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"ok":[1,0]}'}]}
    if f in ("mai_travel", "mai_kiosk") and "DỮ LIỆU:" in json.dumps(body.get("system"), ensure_ascii=False) and "Mai, trợ lý du lịch" in body["system"][0]["text"]:
        if MODE["talk"] == "fail":
            raise sb_mai.AIError("down")
        sysd = body["system"][1]["text"]
        if "ĐIỂM ĐẾN: Sa Pa" in sysd:
          check("THỜI TIẾT THẬT (Open-Meteo): Sa Pa" in sysd and "khá lạnh" in sysd and ("Xe limousine từ Hà Nội 5–6 giờ 300.000–450.000đ" in sysd) != ("BẢN TIN ĐIỂM ĐẾN: đang tìm" in sysd), "lời trò chuyện dựa trên số liệu thật + bản tin")
          check(("Giảm 20% tour Sa Pa" in sysd) == bool(MODE.get("offer")), "AI biết có / không có ưu đãi đối tác")
        if f == "mai_kiosk":
            check("MÀN HÌNH CÔNG CỘNG" in body["system"][0]["text"], "kiosk: lời ngắn, nhắc quét QR")
        return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps({
            "text": "Sa Pa lúc này 8°C, trời khá lạnh anh ạ. Đúng mùa săn mây, nhiều bạn đi về kể sáng sớm trên Fansipan đẹp như tranh. Đi limousine 5–6 tiếng là tới.",
            "choices": [{"emoji": "🗺️", "label": "Lịch trình 2 ngày", "ask": "Lên lịch trình Sa Pa 2 ngày"}, {"emoji": "🚌", "label": "Đi bằng gì", "ask": "Đi Sa Pa bằng gì tiện nhất"}]}, ensure_ascii=False)}]}
    # câu AI chung (mai_general / kiosk think)
    return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(MODE.get("general") or {"kind": "general", "text": "Chào anh"})}]}
sb_mai._claude = fake_claude
imgs = [{"title": "map", "url": "https://upload.wikimedia.org/a.jpg", "thumb": "https://upload.wikimedia.org/a_s.jpg", "author": "X", "license": "CC BY-SA 4.0", "license_url": "https://cc/l", "page": "https://commons/a", "source": "Wikimedia Commons"},
        {"title": "terraces", "url": "https://upload.wikimedia.org/b.jpg", "thumb": "https://upload.wikimedia.org/b_s.jpg", "author": "Nguyễn A", "license": "CC BY 4.0", "license_url": "https://cc/by", "page": "https://commons/b", "source": "Wikimedia Commons"}]
fetched = []
mai_cards.search_images = lambda qq, limit=12: imgs
mai_cards._fetch_image = lambda u: (fetched.append(u), b"\xff\xd8\xff\xe0" + b"0" * 64)[1]
mai_cards._save_img = lambda data: {"url": "/media/mai-cards/sp.jpg", "thumb": "/media/mai-cards/sp_t.jpg"}

r = x24_guest._ask_general0("Lạnh thế này, không biết trên sapa thế nào nhỉ", "vi", [], None, None, None, None)
check(r["ok"] and r["text"].startswith("Sa Pa lúc này 8°C") and "săn mây" in r["text"], "web: Mai trò chuyện về Sa Pa (thời tiết thật + cảm xúc + đi lại)")
check("mai_travel_brief" not in calls and "mai_travel" in calls and r["travel_need"] == "Sa Pa" and not r["travel"]["image"],
      "nơi chưa có bản tin: trả lời ngay, không bắt khách chờ tìm web")
check(T.read_job(T.job("Sa Pa", "tok"), "tok") == "Sa Pa" and not T.read_job(T.job("Sa Pa", "tok"), "khac") and not T.read_job("x.y", "tok"),
      "phiếu tìm bản tin có chữ ký, chỉ dùng cho đúng cuộc trò chuyện")
jb = c.post("/api/public/sb/ocean-park/mai/travel", json={"job": T.job("Sa Pa", "sb:ocean-park")}).get_json()
check(jb["ok"] and jb["travel"]["image"] and calls.count("mai_travel_brief") == 1, "bước sau: tìm web 1 lần, trả thẻ có ảnh")
check(c.post("/api/public/sb/ocean-park/mai/travel", json={"job": "gia.mao"}).status_code == 400, "phiếu giả → 400")
r = x24_guest._ask_general0("Lạnh thế này, không biết trên sapa thế nào nhỉ", "vi", [], None, None, None, None)
check("travel_need" not in r, "đã có bản tin mới → không tìm nữa")
tv = r["travel"]

check(tv["place"] == "Sa Pa" and tv["image"] == "/media/mai-cards/sp.jpg" and tv["credit"]["author"] == "Nguyễn A" and fetched[-1].endswith("b.jpg"),
      "ảnh có giấy phép: AI chọn ảnh ruộng bậc thang (bỏ bản đồ), chép về kho, ghi công tác giả")
check([x["url"] for x in tv["recent"]] == ["https://vnexpress.net/sa-pa-bang"], "bài viết gần đây: chỉ giữ link có thật trong kết quả tìm kiếm")
check(len(tv["transport"]) == 2 and tv["transport"][0]["price"] == "300.000–450.000đ", "đi lại: phương tiện, thời gian, giá tham khảo")
check(r["weather"]["place"] == "Sa Pa" and len(r["choices"]) == 2, "kèm thẻ thời tiết + nút hỏi tiếp")
check(not r["links"], "chưa có ưu đãi đối tác → không có thẻ tour")

calls.clear()
r = x24_guest._ask_general0("Sa Pa có gì chơi", "vi", [], None, None, None, None)
check("mai_travel_brief" not in calls and r["travel"]["now"].startswith("Giữa tháng 12"), "câu sau: dùng bản tin đã lưu, không tìm web lại")
T._mem.clear()
calls.clear()
r = x24_guest._ask_general0("Sa Pa ăn gì ngon", "vi", [], None, None, None, None)
check("mai_travel_brief" not in calls and r["travel"]["food"], "bản tin lưu trong CSDL (máy chủ khởi động lại vẫn dùng)")

# ---- có ưu đãi đối tác → thẻ tour + AI được biết để mời
t0 = db.now()
poi = db.ex("INSERT INTO pois(code,category,name,address,description,status,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            ("sp1", "Du lịch", "Sapa Green Travel", "Lào Cai", "Tour Sa Pa", "published", "[]", t0, t0))
db.ex("INSERT INTO ads(title,media_type,media_url,status,link_poi,priority,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
      ("Giảm 20% tour Sa Pa 2N1Đ", "image", "/media/a.jpg", "published", poi, 5, t0, t0))
import mai_offers; mai_offers._cache.clear()
MODE["offer"] = True
r = x24_guest._ask_general0("cuối tuần này đi Sa Pa được không", "vi", [], None, None, None, None)
check(r["links"] and r["links"][0]["kind"] == "offer" and r["links"][0]["title"] == "Sapa Green Travel", "web: thẻ tour đối tác dưới lời Mai")

# ---- kiosk
rr = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Sa Pa có gì chơi", "lang": "vi"}).get_json()
check(rr["ok"] and rr["travel"]["place"] == "Sa Pa" and rr["ads"] and rr["ads"][0]["place"]["qr"], "kiosk: thẻ điểm đến + tour đối tác có mã QR")

# ---- AI lỗi → vẫn trả lời bằng dữ liệu thật
MODE["talk"] = "fail"
r = T.answer("Sa Pa có lạnh không", ("Sa Pa", 22.3364, 103.8438))
check(r["text"].startswith("Sa Pa lúc này 8°C") and "săn mây" in r["text"] and r["travel"]["image"], "AI lỗi: ghép thời tiết + điều đặc biệt lúc này + ảnh")
MODE["talk"] = "ok"

# ---- điểm đến lạ: AI nhận ra (kind travel) → geocode
MODE["general"] = {"kind": "travel", "place": "Phú Yên", "text": ""}
calls.clear()
r = MG.think("Mình đang tính ra Phú Yên chơi mấy hôm", "vi")
check(r.get("travel", {}).get("place") == "Phú Yên" and r["travel_need"] == "Phú Yên" and "mai_travel_brief" not in calls, "điểm đến ngoài bảng: AI nhận ra → trả lời ngay, giao phiếu tìm bản tin")
check("B4c" in MG.SYSTEM and '"travel"' in sb_mai.CHAT_SYSTEM, "lời dặn AI có loại câu 'travel' (web + kiosk)")

# ---- cron làm mới bản tin
calls.clear()
done = T.prewarm(["Sa Pa", "Đà Lạt"], budget=60)
check(done == ["Đà Lạt"] and calls.count("mai_travel_brief") == 1, "cron: chỉ tìm điểm chưa có / sắp hết hạn")
os.environ["XANH24_TRAVEL"] = "0"
check(T.detect("Sa Pa có gì chơi") is None, "XANH24_TRAVEL=0 tắt")
print(f"OK {ok} checks")
