"""Câu thời tiết về nơi khách định đến (vd Sa Pa): thêm lời nhận xét như người thật + gợi ý tour / ưu đãi của đối tác (server/mai_offers.py)."""
import os, sys, tempfile, json
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "MAI_CHAT": "0"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import x24_weather as W
import mai_offers as O
import mai_actions
import sb_mai
import web_ads

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

TEMP = {"t": 9.0, "code": 3}
def fake_http(url, params, timeout=6.0):
    now = datetime.now(timezone(timedelta(hours=7))).replace(minute=0, second=0, microsecond=0)
    if "geocoding" in url:
        return {"results": []}
    hrs = [now.replace(hour=0) + timedelta(hours=i) for i in range(168)]
    ts = [h.strftime("%Y-%m-%dT%H:%M") for h in hrs]
    if "air-quality" in url:
        return {"current": {"us_aqi": 30, "pm2_5": 8}, "hourly": {"time": ts[:72], "us_aqi": [30] * 72}}
    days = [(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    return {"current": {"time": now.strftime("%Y-%m-%dT%H:%M"), "temperature_2m": TEMP["t"], "relative_humidity_2m": 80, "apparent_temperature": TEMP["t"] - 2,
                        "is_day": 1, "precipitation": 0, "weather_code": TEMP["code"], "wind_speed_10m": 5},
            "hourly": {"time": ts, "temperature_2m": [TEMP["t"]] * 168, "precipitation_probability": [5] * 168, "weather_code": [2] * 168, "is_day": [1] * 168},
            "daily": {"time": days, "weather_code": [3] * 7, "temperature_2m_max": [TEMP["t"] + 3] * 7, "temperature_2m_min": [TEMP["t"] - 3] * 7,
                      "precipitation_probability_max": [10] * 7, "precipitation_sum": [0] * 7, "uv_index_max": [3] * 7,
                      "sunrise": [d + "T06:30" for d in days], "sunset": [d + "T17:18" for d in days]}}
W._http = fake_http

check(O.aliases("Sa Pa") >= {" sa pa ", " sapa "}, "Sa Pa: nhận cả cách viết liền 'Sapa'")
check(O.aliases("") == set() and O.aliases("A") == set(), "tên rỗng / quá ngắn → không tìm ưu đãi")

# chưa có ưu đãi nào: vẫn có lời nhận xét + nút lịch trình, không bịa tour
r = W.answer("Lạnh thế này, không biết trên sapa thế nào nhỉ")
check(r["text"].startswith("Sa Pa lúc này 9°C") and "khá lạnh, phù hợp cho chuyến đi nhẹ nhàng" in r["text"], "Sa Pa 9°C: số thật + nhận xét 'khá lạnh, hợp chuyến đi nhẹ nhàng'")
check(not r.get("offers") and not r["links"] and "Đối tác" not in r["text"], "chưa có ưu đãi Sa Pa → không nhắc tour")
check(r["choices"][0]["ask"] == "Gợi ý lịch trình du lịch Sa Pa 2 ngày 1 đêm" and len(r["choices"][0]["label"]) <= 30, "nút hỏi tiếp lịch trình Sa Pa 2 ngày")
r = W.answer("Thời tiết hôm nay thế nào?")
check("chuyến đi" not in r["text"] and not r.get("choices"), "hỏi thời tiết chỗ mình (Hà Nội mặc định): không thêm nhận xét du lịch")
w = sb_mai.weather("ocean-park", "thời tiết hôm nay", "vi")
check(w and "chuyến đi" not in w["text"] and w["ads"] == [], "kiosk hỏi thời tiết tại toà nhà: như cũ")

# quảng cáo đối tác đang chạy
t = db.now()
poi = db.ex("INSERT INTO pois(code,category,name,address,description,status,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            ("sp1", "Du lịch", "Sapa Green Travel", "Lào Cai", "Tour trekking bản Cát Cát, Fansipan", "published", json.dumps([{"url": "/media/sp.jpg"}]), t, t))
def ad(title, link=None, url="/media/a.jpg", typ="image", status="published", start=None, end=None, prio=0):
    return db.ex("INSERT INTO ads(title,media_type,media_url,status,link_poi,start_at,end_at,priority,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (title, typ, url, status, link, start, end, prio, t, t))
ad("Khuyến mãi trà sữa", None)                       # không liên quan
ad("Giảm 20% tour Sa Pa 2N1Đ", poi, prio=5)            # khớp qua tiêu đề + địa điểm
ad("Homestay sapa view ruộng bậc thang", poi)          # cùng POI, khớp 'sapa'
ad("Tour Sa Pa hết hạn", poi, end=t - 10)              # hết hạn
ad("Tour Sa Pa chưa duyệt", poi, status="pending")     # chưa duyệt
ad("Ưu đãi Sa Pa không có trang", None)                # không có trang để mở
web_ads.go_card_sink = lambda cid: {"title": "Combo Sapa Express", "sub": "Xe limousine + khách sạn", "brand": "Sapa Express", "img": "https://cdn.x/s.jpg"} if cid == 7 else None
ad("Chiến dịch 7", url="/go/play/7", typ="url")
ad("Chiến dịch 7 khung giờ 2", url="/go/play/7", typ="url")
ad("Chiến dịch 8 đã dừng", url="/go/play/8", typ="url")
O._cache.clear()
of = O.for_place("Sa Pa")
check(len(of) == 3 and all(o["travel"] for o in of), "Sa Pa: 3 ưu đãi du lịch đang chạy (bỏ hết hạn, chưa duyệt, không liên quan)")
check([o["title"] for o in of][:1] == ["Sapa Green Travel"] and of[0]["sub"] == "Giảm 20% tour Sa Pa 2N1Đ" and of[0]["url"] == f"/?poi={poi}&src=go", "ưu tiên cao xếp trước, mở trang địa điểm đối tác")
go = [o for o in of if o["url"].startswith("/go/play/7")]
check(len(go) == 1 and go[0]["img"] == "https://cdn.x/s.jpg" and go[0]["brand"] == "Sapa Express", "chiến dịch Xanh24 Go! nhiều khung giờ → một thẻ, có ảnh + thương hiệu")
check(O.for_place("Đà Lạt") == [], "nơi khác (Đà Lạt): không lấy nhầm ưu đãi Sa Pa")

O._cache.clear()
r = W.answer("Sa Pa hôm nay thế nào, có lạnh không?")
check("Đối tác của Xanh24 Go! đang có tour và ưu đãi cho Sa Pa" in r["text"] and len(r["links"]) == 3 and r["links"][0]["kind"] == "offer", "câu trả lời mời xem tour đối tác + thẻ ưu đãi trên web")
check(r["text"].index("khá lạnh") < r["text"].index("Đối tác"), "thứ tự: số liệu → nhận xét → mời xem tour")
r = mai_actions.act("Sa Pa hôm nay thế nào, có lạnh không?", [], "vi", None) if mai_actions.act.__code__.co_argcount >= 4 else None
w = sb_mai.weather("ocean-park", "Sa Pa hôm nay thời tiết thế nào", "vi")
check(w and len(w["ads"]) == 3 and w["ads"][0]["place"]["qr"] is not None and w["ads"][0]["place"]["name"] == "Sapa Green Travel", "kiosk: ưu đãi hiện dạng thẻ quảng cáo có mã QR")
check(w["ads"][0]["place"]["distance"] is None, "kiosk: không tính 'đi bộ' tới Sa Pa")
rr = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Sa Pa hôm nay thời tiết thế nào", "lang": "vi"}).get_json()
check(rr["ok"] and len(rr["ads"]) == 3 and rr["links"][0]["kind"] == "offer", "API kiosk trả thẻ ưu đãi")

# nhận xét theo nhiệt độ
for tt, want in [(3, "rét đậm"), (16, "se lạnh"), (25, "mát mẻ"), (31, "Trời ấm"), (37, "nắng nóng")]:
    TEMP["t"] = tt; W._cache.clear()
    check(want in W.answer("thời tiết Sa Pa hôm nay")["text"], f"{tt}°C → '{want}'")
TEMP["t"], TEMP["code"] = 9, 61; W._cache.clear()
check("có mưa nên giữ lịch trình linh hoạt" in W.answer("thời tiết Sa Pa hôm nay")["text"], "đang mưa → nhắc lịch trình linh hoạt")
TEMP["code"] = 3; W._cache.clear(); O._cache.clear()
r = W.answer("Weather in Sapa today?", "en")
check("Quite cold, good for a gentle trip" in r["text"] and "partners have tours and deals for Sa Pa" in r["text"], "tiếng Anh: nhận xét + mời xem tour")
r = W.answer("Sa Pa tuần này thời tiết thế nào")
check("7 ngày tới" in r["text"] and "khá lạnh" in r["text"], "hỏi cả tuần: vẫn có nhận xét")

# Mai web (AI nhận ra câu thời tiết kiểu trò chuyện) → cùng thẻ ưu đãi
import mai_general as MG
sb_mai._claude = lambda body, timeout=110: {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text",
    "text": json.dumps({"kind": "weather", "place": "Sa Pa", "text": ""})}]}
r = MG.think("Lạnh thế này không biết trên kia thế nào nhỉ", "vi")
check(r.get("weather") and len(r["links"]) == 3 and r.get("choices"), "Mai web qua AI: thẻ ưu đãi + nút lịch trình")
import mai_qa
check(not mai_qa.storable(r), "câu thời tiết kèm ưu đãi không vào kho hỏi–đáp (dữ liệu sống)")
print(f"OK {ok} checks")
