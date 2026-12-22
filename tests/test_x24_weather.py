"""Thời tiết cho Mai và kiosk (server/x24_weather.py): nhận câu hỏi, số liệu thật → câu trả lời + thẻ, API công khai có cache."""
import os, sys, tempfile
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
import mai_actions
import sb_mai

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# Open-Meteo giả (mạng ngoài bị chặn khi chạy thử): đúng khuôn JSON của api.open-meteo.com
calls = []
def fake_http(url, params, timeout=6.0):
    calls.append((url, dict(params)))
    now = datetime.now(timezone(timedelta(hours=7))).replace(minute=0, second=0, microsecond=0)
    if "geocoding" in url:
        return {"results": [{"name": "Quảng Bình", "latitude": 17.47, "longitude": 106.62}]} if params["name"] == "Quảng Bình" else {"results": [{"name": "Nơi khác", "latitude": 1, "longitude": 2}]}
    hrs = [now.replace(hour=0) + timedelta(hours=i) for i in range(168)]
    ts = [h.strftime("%Y-%m-%dT%H:%M") for h in hrs]
    if "air-quality" in url:
        return {"current": {"us_aqi": 158, "pm2_5": 68.4}, "hourly": {"time": ts[:72], "us_aqi": [80] * 24 + [120] * 24 + [40] * 24}}
    days = [(now + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    return {"current": {"time": now.strftime("%Y-%m-%dT%H:%M"), "temperature_2m": 21.6, "relative_humidity_2m": 72, "apparent_temperature": 19.4,
                        "is_day": 1, "precipitation": 0, "weather_code": 3, "wind_speed_10m": 9.4},
            "hourly": {"time": ts, "temperature_2m": [18 + (h.hour % 12) * .5 for h in hrs], "precipitation_probability": [60 if 12 <= h.hour < 18 else 5 for h in hrs],
                       "weather_code": [61 if 12 <= h.hour < 18 else 2 for h in hrs], "is_day": [1 if 6 <= h.hour < 18 else 0 for h in hrs]},
            "daily": {"time": days, "weather_code": [3, 61, 80, 2, 0, 95, 1], "temperature_2m_max": [24, 22.4, 20, 23, 25, 26, 24],
                      "temperature_2m_min": [17, 11.2, 14, 15, 18, 19, 17], "precipitation_probability_max": [20, 70, 55, 10, 0, 80, 15],
                      "precipitation_sum": [0, 4, 2, 0, 0, 12, 0], "uv_index_max": [5, 3, 2, 6, 8.5, 4, 6],
                      "sunrise": [d + "T06:30" for d in days], "sunset": [d + "T17:18" for d in days]}}
W._http = fake_http

for qq in ["Thời tiết hôm nay thế nào?", "ngày mai có mưa không", "Chiều nay có mưa không em", "hôm nay mấy độ", "có cần mang ô không",
           "Mai ơi trời có lạnh không", "không khí hôm nay có ô nhiễm không", "chỉ số AQI bao nhiêu", "What's the weather tomorrow?", "có mưa không",
           "Lạnh thế này, không biết trên sapa thế nào nhỉ", "rét quá", "Đà Lạt mấy độ", "Sa Pa có tuyết không"]:
    check(W.is_weather(qq), f"nhận ra câu thời tiết: {qq}")
for qq in ["toà nhà có bao nhiêu tầng", "tôi muốn mua áo mưa", "mùa đông Hà Nội đi đâu chơi", "có bao nhiêu công ty", "chỉ đường tới Bờ Hồ",
           "Mai ơi cho mình hỏi mấy giờ đóng cửa", "quán cà phê gần đây", "Sa Pa có gì chơi", "Đà Lạt mùa nào đẹp"]:
    check(not W.is_weather(qq), f"không nhầm sang thời tiết: {qq}")

r = W.answer("Thời tiết hôm nay thế nào?")
check(r["text"].startswith("Hà Nội lúc này 22°C") and "AQI 158" in r["text"] and "khẩu trang" in r["text"], "hôm nay: nhiệt độ thật + chất lượng không khí + lời khuyên")
w = r["weather"]
check(len(w["days"]) == 7 and len(w["hours"]) == 8 and w["focus"] == 0 and w["src"] == "Open-Meteo.com", "thẻ có 7 ngày, 8 mốc giờ, ghi công nguồn")
check(w["aqi"]["label"] == "Xấu" and w["aqi"]["pm25"] == 68, "AQI 158 → mức Xấu, PM2.5")
r = W.answer("ngày mai có mưa không")
check(r["weather"]["focus"] == 1 and "ngày mai" in r["text"] and "70%" in r["text"] and "mang ô" in r["text"] and "rét" in r["text"],
      "ngày mai: đúng ngày, khả năng mưa, nhắc mang ô + mặc ấm (11°C)")
r = W.answer("Chiều nay có mưa không em")
check("Buổi chiều" in r["text"] and "60%" in r["text"] and "mang ô" in r["text"], "chiều nay: số liệu theo buổi chiều")
r = W.answer("thời tiết Đà Lạt tuần này")
check(r["text"].startswith("Đà Lạt 7 ngày tới") and r["weather"]["focus"] == -1 and r["weather"]["place"] == "Đà Lạt", "địa danh trong bảng + cả tuần")
check(any(abs(float(p["latitude"]) - 11.94) < .01 for u, p in calls if "forecast" in u), "Đà Lạt: hỏi đúng toạ độ")
r = W.answer("Thời tiết Quảng Bình")
check(r["weather"]["place"] == "Quảng Bình", "địa danh lạ: tra geocoding của Open-Meteo")
r = W.answer("thời tiết ở Xyz Abc")
check(r["weather"]["place"] == "Hà Nội", "geocoding trả tên không khớp → không đoán, dùng Hà Nội")
r = W.answer("What's the weather tomorrow?", "en")
check("tomorrow" in r["text"] and "chance of rain" in r["text"] and r["weather"]["days"][0]["desc"] == "Overcast", "tiếng Anh")
n = len(calls); W.answer("thời tiết hôm nay"); W.answer("nhiệt độ bây giờ")
check(len(calls) == n, "cache phía máy chủ: hỏi lại không gọi Open-Meteo")

# nguồn lỗi: còn bản cũ thì dùng, không có thì nói thật
W._cache.clear()
def boom(url, params, timeout=6.0):
    raise OSError("down")
W._http = boom
r = W.answer("thời tiết hôm nay")
check("chưa lấy được" in r["text"] and "weather" not in r, "Open-Meteo lỗi, chưa có bản cũ: Mai nói thật, không bịa số")
W._http = fake_http
W.answer("thời tiết hôm nay")
for k in list(W._cache):
    W._cache[k] = (W._cache[k][0] - 3600, W._cache[k][1])
W._http = boom
check(W.answer("thời tiết hôm nay")["weather"]["now"]["t"] == 22, "Open-Meteo lỗi: dùng bản cũ (≤ 6 giờ)")
W._http = fake_http

with app.app_context():
    a = mai_actions.act("Hôm nay trời có mưa không?", "vi", (21.03, 105.85))
    check(a and a.get("weather") and a["kind"] == "answer", "Mai web: câu thời tiết trả thẻ trước khi gọi AI")
    check(mai_actions.act("Có bệnh viện nào gần đây?") .get("need_geo"), "Mai web: câu 'gần đây' vẫn như cũ")
    w2 = sb_mai.weather("ocean-park", "thời tiết hôm nay", "vi")
    check(w2 and w2["ok"] and abs(w2["weather"]["lat"] - 21.009) < .01, "kiosk toà nhà: lấy thời tiết tại toạ độ Ocean Park")

r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Ngày mai có mưa không Mai?", "lang": "vi"})
j = r.get_json()
check(r.status_code == 200 and j["ok"] and j["weather"]["focus"] == 1, "kiosk hỏi Mai khi AI tắt: thời tiết vẫn trả lời (không cần AI)")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Công ty ABC ở tầng mấy", "lang": "vi"})
check(r.status_code == 503, "câu khác khi AI tắt: như cũ (503 → kiosk dùng bộ não tại máy)")

r = c.get("/api/public/weather?slug=ocean-park")
j = r.get_json()
check(r.status_code == 200 and j["chip"]["t"] == 22 and j["chip"]["aqi"]["v"] == 158 and "s-maxage" in r.headers["Cache-Control"], "API công khai cho góc màn hình kiosk + cache CDN")
check(c.get("/api/public/weather?lat=10.77&lng=106.7&name=HCM").get_json()["weather"]["place"] == "HCM", "API theo toạ độ (kiosk bản đồ)")
check(c.get("/api/public/weather?lat=abc&lng=1").get_json()["weather"]["place"] == "Hà Nội", "toạ độ sai → Hà Nội")
# câu nói kiểu trò chuyện mà bộ lọc chữ không bắt được → AI trả kind "weather" + địa danh → số liệu thật, không để AI đoán
import json as _json, mai_general as MG
W._cache.clear(); W._http = fake_http
_ai = {"place": "Sa Pa"}
sb_mai._claude = lambda body, timeout=110: {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text",
    "text": _json.dumps({"kind": "weather", "place": _ai["place"], "text": ""})}]}
r = MG.think("Mai ơi, lên vùng núi phía bắc chơi giờ có ổn không", "vi")
check(r.get("weather") and r["text"].startswith("Sa Pa") and r["kind"] == "answer", "Mai web: AI nhận ra câu thời tiết → thẻ thời tiết thật ở Sa Pa")
_ai["place"] = ""
r = sb_mai.think("ocean-park", "đi ra ngoài giờ có ổn không em", "vi")
check(r.get("weather") and r["kind"] == "answer", "Mai kiosk: AI nhận ra câu thời tiết → số liệu thật tại toà nhà")
W._cache.clear(); W._http = boom
check(c.get("/api/public/weather").status_code == 503, "nguồn lỗi → 503 (kiosk giữ số liệu cũ)")
# "Hà Nam": tên trùng tỉnh Hà Nam (Henan) của Trung Quốc → phải ra tỉnh Hà Nam, Việt Nam
g = W.geocode("Hà Nam")
check(g[0] == "Hà Nam" and abs(g[1] - 20.54) < 0.1, "Hà Nam: bảng tỉnh Việt Nam, không ra Henan (Trung Quốc)")
W._cache.clear()
W._http = lambda url, params, timeout=6.0: {"results": [
    {"name": "Thị Trấn X", "latitude": 34.0, "longitude": 113.0, "country_code": "CN", "country": "Trung Quốc"},
    {"name": "Thị Trấn X", "latitude": 21.1, "longitude": 105.9, "country_code": "VN", "country": "Việt Nam"}]}
g = W.geocode("Thị trấn X")
check(g and abs(g[1] - 21.1) < 0.01, "geocoding nhiều nơi trùng tên: ưu tiên nơi ở Việt Nam")
W._http = lambda url, params, timeout=6.0: {"results": [{"name": "Kyoto Y", "latitude": 35.0, "longitude": 135.7, "country_code": "JP", "country": "Nhật Bản"}]}
g = W.geocode("Kyoto Y")
check(g and "(Nhật Bản)" in g[0], "nơi ngoài Việt Nam: tên kèm tên nước")
os.environ["XANH24_WEATHER"] = "0"
check(c.get("/api/public/weather").status_code == 404 and W.answer("thời tiết hôm nay") is None, "XANH24_WEATHER=0 tắt hẳn")
print(f"OK {ok} checks")
