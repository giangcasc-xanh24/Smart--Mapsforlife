"""Thời tiết cho Mai và màn hình kiosk (dữ liệu thật, miễn phí, không cần khoá).

Nguồn: Open-Meteo (https://open-meteo.com, giấy phép CC BY 4.0, phải ghi "Dữ liệu: Open-Meteo.com"):
  - api.open-meteo.com/v1/forecast        : hiện tại, theo giờ, 7 ngày
  - air-quality-api.open-meteo.com         : chỉ số chất lượng không khí (US AQI, PM2.5)
  - geocoding-api.open-meteo.com           : tên tỉnh/thành không có trong bảng dựng sẵn
Cache phía máy chủ 15 phút theo toạ độ (làm tròn ~1 km); lỗi mạng thì dùng bản cũ tối đa 6 giờ.
API công khai /api/public/weather (?slug=<toà nhà> | ?lat=&lng= | ?city=) có Cache-Control để CDN của Vercel giữ 10 phút.
Tắt hẳn bằng env XANH24_WEATHER=0. Đổi máy chủ (VD gói trả phí của Open-Meteo) bằng WEATHER_API_URL / WEATHER_AQ_URL.
"""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request

wx = Blueprint("x24_weather", __name__)

UA = "Xanh24-Weather/1.0 (+https://www.xanh24.com)"
VN_TZ = timezone(timedelta(hours=7))
TTL, STALE = 900, 6 * 3600
HANOI = ("Hà Nội", 21.0285, 105.8542)
SRC = "Open-Meteo.com"
_cache, _lock = {}, threading.Lock()

# tên hay hỏi (không dấu) → (tên hiển thị, vĩ độ, kinh độ). Tên lạ thì hỏi dịch vụ geocoding của Open-Meteo.
CITIES = [
    (("ha noi", "hanoi", "thu do"), "Hà Nội", 21.0285, 105.8542),
    (("ho chi minh", "sai gon", "saigon", "hcm", "tphcm", "tp hcm"), "TP. Hồ Chí Minh", 10.7769, 106.7009),
    (("da nang",), "Đà Nẵng", 16.0544, 108.2022),
    (("hai phong",), "Hải Phòng", 20.8449, 106.6881),
    (("can tho",), "Cần Thơ", 10.0452, 105.7469),
    (("hue",), "Huế", 16.4637, 107.5909),
    (("hoi an",), "Hội An", 15.8801, 108.338),
    (("nha trang",), "Nha Trang", 12.2388, 109.1967),
    (("da lat",), "Đà Lạt", 11.9404, 108.4583),
    (("sa pa", "sapa"), "Sa Pa", 22.3364, 103.8438),
    (("ha long", "vinh ha long"), "Hạ Long", 20.9599, 107.0425),
    (("cat ba",), "Cát Bà", 20.7279, 107.0479),
    (("vung tau",), "Vũng Tàu", 10.346, 107.0843),
    (("phu quoc",), "Phú Quốc", 10.2899, 103.984),
    (("quy nhon",), "Quy Nhơn", 13.7765, 109.2237),
    (("phan thiet", "mui ne"), "Phan Thiết", 10.9289, 108.1021),
    (("ninh binh", "trang an", "tam coc"), "Ninh Bình", 20.2506, 105.9745),
    (("ha giang",), "Hà Giang", 22.8233, 104.9836),
    (("moc chau",), "Mộc Châu", 20.8466, 104.6378),
    (("tam dao",), "Tam Đảo", 21.4577, 105.6466),
    (("ba vi",), "Ba Vì", 21.0773, 105.3618),
    (("buon ma thuot", "buon me thuot"), "Buôn Ma Thuột", 12.6667, 108.05),
    (("vinh",), "Vinh", 18.6796, 105.6813),
    (("thanh hoa", "sam son"), "Thanh Hoá", 19.8067, 105.7852),
    (("quang ninh",), "Quảng Ninh", 21.0064, 107.2925),
    (("lao cai",), "Lào Cai", 22.4856, 103.9707),
    (("cao bang",), "Cao Bằng", 22.6657, 106.2577),
    (("con dao",), "Côn Đảo", 8.6829, 106.6089),
    # các tỉnh quanh Hà Nội (tên tiếng Việt dễ trùng nơi khác: "Hà Nam" = tỉnh Hà Nam của Trung Quốc trong từ điển địa danh)
    (("ha nam", "phu ly"), "Hà Nam", 20.5411, 105.9139),
    (("nam dinh",), "Nam Định", 20.4388, 106.1621),
    (("thai binh",), "Thái Bình", 20.4463, 106.3366),
    (("bac ninh",), "Bắc Ninh", 21.1861, 106.0763),
    (("hung yen",), "Hưng Yên", 20.6464, 106.0511),
    (("hai duong",), "Hải Dương", 20.9373, 106.3146),
    (("vinh phuc", "vinh yen"), "Vĩnh Phúc", 21.3089, 105.6049),
    (("thai nguyen",), "Thái Nguyên", 21.5942, 105.8482),
    (("bac giang",), "Bắc Giang", 21.2731, 106.1946),
    (("phu tho", "viet tri"), "Phú Thọ", 21.3227, 105.4019),
    (("hoa binh",), "Hoà Bình", 20.8172, 105.3376),
    (("lang son",), "Lạng Sơn", 21.8537, 106.7615),
    (("son la",), "Sơn La", 21.3256, 103.9188),
    (("dien bien",), "Điện Biên", 21.3860, 103.0230),
    (("tuyen quang",), "Tuyên Quang", 21.8233, 105.2140),
    (("yen bai",), "Yên Bái", 21.7229, 104.9113),
    (("bac kan",), "Bắc Kạn", 22.1470, 105.8348),
    (("bangkok",), "Bangkok", 13.7563, 100.5018),
    (("singapore",), "Singapore", 1.3521, 103.8198),
    (("seoul",), "Seoul", 37.5665, 126.978),
    (("tokyo",), "Tokyo", 35.6762, 139.6503),
]

# mã thời tiết WMO → (tiếng Việt, tiếng Anh, biểu tượng ngày, biểu tượng đêm)
WMO = {
    0: ("Trời quang", "Clear sky", "☀️", "🌙"), 1: ("Ít mây", "Mainly clear", "🌤️", "🌙"),
    2: ("Có mây", "Partly cloudy", "⛅", "☁️"), 3: ("Nhiều mây", "Overcast", "☁️", "☁️"),
    45: ("Sương mù", "Fog", "🌫️", "🌫️"), 48: ("Sương mù", "Fog", "🌫️", "🌫️"),
    51: ("Mưa phùn nhẹ", "Light drizzle", "🌦️", "🌧️"), 53: ("Mưa phùn", "Drizzle", "🌦️", "🌧️"),
    55: ("Mưa phùn dày", "Dense drizzle", "🌧️", "🌧️"), 56: ("Mưa phùn lạnh", "Freezing drizzle", "🌧️", "🌧️"),
    57: ("Mưa phùn lạnh", "Freezing drizzle", "🌧️", "🌧️"),
    61: ("Mưa nhỏ", "Light rain", "🌦️", "🌧️"), 63: ("Mưa vừa", "Rain", "🌧️", "🌧️"), 65: ("Mưa to", "Heavy rain", "🌧️", "🌧️"),
    66: ("Mưa lạnh", "Freezing rain", "🌧️", "🌧️"), 67: ("Mưa lạnh", "Freezing rain", "🌧️", "🌧️"),
    71: ("Tuyết nhẹ", "Light snow", "🌨️", "🌨️"), 73: ("Có tuyết", "Snow", "🌨️", "🌨️"), 75: ("Tuyết dày", "Heavy snow", "❄️", "❄️"),
    77: ("Mưa tuyết", "Snow grains", "🌨️", "🌨️"),
    80: ("Mưa rào nhẹ", "Light showers", "🌦️", "🌧️"), 81: ("Mưa rào", "Showers", "🌧️", "🌧️"),
    82: ("Mưa rào rất to", "Violent showers", "⛈️", "⛈️"), 85: ("Tuyết rào", "Snow showers", "🌨️", "🌨️"),
    86: ("Tuyết rào", "Snow showers", "🌨️", "🌨️"),
    95: ("Có dông", "Thunderstorm", "⛈️", "⛈️"), 96: ("Dông, mưa đá", "Thunderstorm with hail", "⛈️", "⛈️"),
    99: ("Dông, mưa đá", "Thunderstorm with hail", "⛈️", "⛈️"),
}
# chất lượng không khí theo thang US AQI (cùng ngưỡng với VN_AQI của Bộ TN&MT)
AQI = [(50, "Tốt", "Good", "#16a34a"), (100, "Trung bình", "Moderate", "#ca8a04"), (150, "Kém", "Unhealthy for sensitive groups", "#ea580c"),
       (200, "Xấu", "Unhealthy", "#dc2626"), (300, "Rất xấu", "Very unhealthy", "#7c3aed"), (10 ** 6, "Nguy hại", "Hazardous", "#7f1d1d")]
DOW_VI = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
DOW_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def enabled():
    return os.environ.get("XANH24_WEATHER", "1") != "0"


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def _http(url, params, timeout=6.0):
    u = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _cached(key, fn, ttl=TTL):
    """Giữ kết quả `ttl` giây; nguồn lỗi thì trả bản cũ (≤ 6 giờ) thay vì báo lỗi."""
    with _lock:
        c = _cache.get(key)
    if c and time.time() - c[0] < ttl:
        return c[1]
    try:
        v = fn()
    except Exception as e:
        print(f"  (weather {key[0]}: {type(e).__name__}: {e})")
        if c and time.time() - c[0] < STALE:
            return c[1]
        raise
    with _lock:
        if len(_cache) > 300:
            _cache.clear()
        _cache[key] = (time.time(), v)
    return v


def _forecast(lat, lng):
    return _http(os.environ.get("WEATHER_API_URL", "https://api.open-meteo.com/v1/forecast"), {
        "latitude": f"{lat:.3f}", "longitude": f"{lng:.3f}", "timezone": "Asia/Ho_Chi_Minh", "forecast_days": 7,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m",
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,uv_index_max,sunrise,sunset"})


def _air(lat, lng):
    return _http(os.environ.get("WEATHER_AQ_URL", "https://air-quality-api.open-meteo.com/v1/air-quality"), {
        "latitude": f"{lat:.3f}", "longitude": f"{lng:.3f}", "timezone": "Asia/Ho_Chi_Minh", "forecast_days": 3,
        "current": "us_aqi,pm2_5", "hourly": "us_aqi"})


def geocode(name):
    """Tên địa danh → (tên, lat, lng) hoặc None. Bảng dựng sẵn trước, rồi Open-Meteo geocoding."""
    n = _norm(name)
    for keys, label, la, ln in CITIES:
        if any(f" {k} " in n for k in keys):
            return label, la, ln
    raw = re.sub(r"\s+", " ", str(name or "")).strip(" ,.?!")
    if len(raw) < 2:
        return None

    def go():
        j = _http("https://geocoding-api.open-meteo.com/v1/search", {"name": raw, "count": 10, "language": "vi", "format": "json"})
        b = _norm(raw)
        ok = [r for r in (j.get("results") or []) if _norm(r.get("name") or "").strip()
              and (_norm(r.get("name") or "") in b or b in _norm(r.get("name") or ""))]  # tên phải khớp chữ khách gõ
        if not ok:
            return None
        # tên tiếng Việt hay trùng địa danh nước ngoài (VD "Hà Nam" = Henan, Trung Quốc): ưu tiên nơi ở Việt Nam
        r = next((x for x in ok if (x.get("country_code") or "").upper() == "VN"), ok[0])
        name = r.get("name") or raw
        if (r.get("country_code") or "").upper() not in ("VN", "") and r.get("country"):
            name = f"{name} ({r['country']})"  # nơi ngoài Việt Nam: nói rõ nước để khách không nhầm
        return name, float(r["latitude"]), float(r["longitude"])
    try:
        return _cached(("geo", raw.lower()), go, ttl=7 * 86400)
    except Exception:
        return None


def aqi_info(v, lang="vi"):
    if v is None:
        return None
    for top, vi, en, color in AQI:
        if v <= top:
            return {"v": int(round(v)), "label": vi if lang != "en" else en, "color": color}
    return None


def _code(c, day=True, lang="vi"):
    w = WMO.get(int(c) if c is not None else -1)
    if not w:
        return ("Không rõ" if lang != "en" else "Unknown"), "🌡️"
    return (w[1] if lang == "en" else w[0]), (w[2] if day else w[3])


def _r(x):
    return None if x is None else int(round(float(x)))


def get(lat, lng, place=None, lang="vi"):
    """Thời tiết đã gọn lại cho thẻ (hiện tại, 24 giờ tới, 7 ngày, chất lượng không khí). Lỗi nguồn → Exception."""
    lat, lng = float(lat), float(lng)
    key = (round(lat, 2), round(lng, 2))
    f = _cached(("fc",) + key, lambda: _forecast(lat, lng))
    try:
        a = _cached(("aq",) + key, lambda: _air(lat, lng))
    except Exception:
        a = {}
    cur = f.get("current") or {}
    day = bool(cur.get("is_day", 1))
    desc, icon = _code(cur.get("weather_code"), day, lang)
    out = {"place": place or HANOI[0], "lat": round(lat, 3), "lng": round(lng, 3), "src": SRC, "src_url": "https://open-meteo.com/",
           "at": cur.get("time") or "",
           "now": {"t": _r(cur.get("temperature_2m")), "feel": _r(cur.get("apparent_temperature")), "hum": _r(cur.get("relative_humidity_2m")),
                   "wind": _r(cur.get("wind_speed_10m")), "rain": cur.get("precipitation"), "code": cur.get("weather_code"),
                   "desc": desc, "icon": icon, "day": day}}
    # 24 giờ tới, mỗi 3 giờ một ô (bắt đầu từ giờ hiện tại)
    h = f.get("hourly") or {}
    times = h.get("time") or []
    now_s = (cur.get("time") or datetime.now(VN_TZ).strftime("%Y-%m-%dT%H:%M"))[:13]
    i0 = next((i for i, t in enumerate(times) if t[:13] >= now_s), 0)
    hours = []
    for i in range(i0, min(i0 + 24, len(times)), 3):
        d2, ic = _code((h.get("weather_code") or [None] * len(times))[i], bool((h.get("is_day") or [1] * len(times))[i]), lang)
        hours.append({"h": times[i][11:13] + "h", "t": _r((h.get("temperature_2m") or [None] * len(times))[i]), "icon": ic, "desc": d2,
                      "p": _r((h.get("precipitation_probability") or [None] * len(times))[i])})
    out["hours"] = hours
    # buổi sáng / chiều / tối của hôm nay và ngày mai (trả lời "chiều nay có mưa không")
    parts = {}
    col = lambda k, i: (h.get(k) or [None] * len(times))[i]  # noqa: E731
    for i, t in enumerate(times):
        hr = int(t[11:13])
        name = "sang" if 6 <= hr < 12 else "chieu" if 12 <= hr < 18 else "toi" if 18 <= hr < 24 else None
        if not name or t[:13] < now_s:  # giờ đã qua
            continue
        p = parts.setdefault(t[:10], {}).setdefault(name, {"t": [], "p": [], "c": []})
        p["t"].append(col("temperature_2m", i))
        p["p"].append(col("precipitation_probability", i))
        p["c"].append(col("weather_code", i))
    out["parts"] = {}
    for ds, ps in list(parts.items())[:2]:
        out["parts"][ds] = {}
        for name, p in ps.items():
            ts = [x for x in p["t"] if x is not None]
            cs = [x for x in p["c"] if x is not None]
            if not ts:
                continue
            worst = max(cs) if cs else None
            out["parts"][ds][name] = {"lo": _r(min(ts)), "hi": _r(max(ts)), "p": _r(max([x for x in p["p"] if x is not None] or [0])),
                                      "desc": _code(worst, name != "toi", lang)[0], "icon": _code(worst, name != "toi", lang)[1]}
    dd = f.get("daily") or {}
    days = []
    for i, ds in enumerate(dd.get("time") or []):
        dt = datetime.strptime(ds, "%Y-%m-%d")
        d3, ic = _code((dd.get("weather_code") or [None] * 7)[i], True, lang)
        col = lambda k: (dd.get(k) or [None] * 7)[i]  # noqa: E731
        days.append({"date": ds, "d": (DOW_EN if lang == "en" else DOW_VI)[dt.weekday()], "dm": f"{dt.day}/{dt.month}",
                     "lo": _r(col("temperature_2m_min")), "hi": _r(col("temperature_2m_max")), "p": _r(col("precipitation_probability_max")),
                     "mm": col("precipitation_sum"), "uv": col("uv_index_max"), "icon": ic, "desc": d3,
                     "sunrise": (col("sunrise") or "")[11:16], "sunset": (col("sunset") or "")[11:16]})
    out["days"] = days
    ac = (a or {}).get("current") or {}
    out["aqi"] = aqi_info(ac.get("us_aqi"), lang)
    if out["aqi"] and ac.get("pm2_5") is not None:
        out["aqi"]["pm25"] = _r(ac["pm2_5"])
    # AQI cao nhất từng ngày (dự báo 3 ngày) để trả lời "mai không khí thế nào"
    ah = (a or {}).get("hourly") or {}
    mx = {}
    for t, v in zip(ah.get("time") or [], ah.get("us_aqi") or []):
        if v is not None:
            mx[t[:10]] = max(mx.get(t[:10], 0), v)
    for d in days:
        if d["date"] in mx:
            d["aqi"] = aqi_info(mx[d["date"]], lang)
    return out


# ------------------------------------------------------------------ Mai hiểu câu hỏi thời tiết
WX_RE = re.compile(
    r" (thoi tiet|du bao|nhiet do|bao nhieu do|may do|do am|chi so uv|tia uv|tia cuc tim|chat luong khong khi|khong khi .*(the nao|ra sao|o nhiem|ban|sach)"
    r"|o nhiem (khong khi|bui)|bui min|pm2 5|pm 2 5|aqi|mang o|mang ao mua|mua phun|mua rao|troi mua|troi nang|troi lanh|troi nong"
    r"|troi (co )?(mua|nang|lanh|nong|ret|am|dep|gio|mat|oi|u am|am u|the nao|ra sao)|troi (hom nay|bay gio|luc nay|sang nay|chieu nay|toi nay|dem nay|ngay mai|sang mai|chieu mai|toi mai|cuoi tuan|ha noi) (the nao|ra sao)|nong (the nao|bao nhieu)|ret (dam|hai|khong|ko)|gio mua"
    r"|con bao|bao so|ap thap nhiet doi|weather|forecast|temperature|umbrella|raining|will it rain|air quality) ")
# câu ngắn có từ thời gian + mưa/nắng/nóng/lạnh: "chiều nay có mưa không", "mai lạnh không"
WX_SHORT_RE = re.compile(r" (hom nay|bay gio|luc nay|sang nay|trua nay|chieu nay|toi nay|dem nay|ngay mai|sang mai|chieu mai|toi mai|mai|ngay kia"
                         r"|cuoi tuan|tuan nay|tuan toi|today|tomorrow|tonight) (.* )?(mua|nang|nong|lanh|ret|mat) (khong|ko|k|chua|ha|nhi|the nao|ra sao|qua|lam|to|$)"
                         r"| (mua|nang|nong|lanh|ret) (khong|ko|k) (hom nay|ngay mai|chieu nay|toi nay|cuoi tuan)"
                         r"|^ (troi )?(co )?(mua|lanh|ret) (khong|ko|k) $")


# cảm thán thời tiết lúc này: "lạnh thế này", "rét quá", "nóng ghê"
WX_FEEL_RE = re.compile(r" (lanh|ret|nong|oi buc|oi a|buc) (the nay|qua|ghe|vay|the) | mua (the nay|to qua) ")
# nhắc một địa danh + từ thời tiết: "trên Sa Pa có lạnh không", "Đà Lạt mấy độ", "Sa Pa có tuyết không"
WX_PLACE_WORD_RE = re.compile(r" (lanh|ret|nong|tuyet|bang gia|suong muoi|suong mu|do am|may do|bao nhieu do|mua (khong|ko|to|nhieu|rao|phun))")


def _city_in(n):
    return any(f" {k} " in n for keys, _l, _a, _b in CITIES for k in keys)


def _ask(q):
    """Câu hỏi đã bỏ dấu, gỡ hai chỗ dễ nhầm khi mất dấu: "Mai" là tên trợ lý (không phải ngày mai), "mua" là mua sắm (không phải mưa)."""
    s = str(q or "")
    s = re.sub(r"(?<!ngày )(?<!Ngày )\b[Mm]ai (ơi|à|nhỉ|nhé|này|oi)\b", " ", s)
    s = re.sub(r"(?<=\S )(?<!gày )Mai\b", " ", s)  # viết hoa giữa câu = gọi tên
    s = re.sub(r"\b[Mm]ai (?=(giúp|tìm|gợi ý|tư vấn|cho (mình|tôi|anh|chị|em)|biết|có biết|xem|chọn|nói|kể|dạy|soạn|viết|lên lịch|mua)\b)", " ", s)
    if not s.isascii():  # khách gõ có dấu thì "mua" chắc chắn không phải "mưa"
        s = re.sub(r"\bmua\b", "sắm", s, flags=re.I)
    return _norm(s)


def _hit(n):
    return bool(WX_RE.search(n) or WX_SHORT_RE.search(n) or WX_FEEL_RE.search(n) or (_city_in(n) and WX_PLACE_WORD_RE.search(n)))


# Nhắc thời tiết chỉ để làm nền cho một câu hỏi khác ("trời lạnh thế này tối nấu món gì", "mưa thì nên đi đâu chơi")
CARRY_RE = re.compile(r" (nen |can |co nen |phai )*(mang|dem|cam) (theo )?(o|ao mua|ao am|ao khoac|du)( khong| ko)? ")
OTHER_RE = re.compile(
    r" (nau|mon|an|uong|bua|lau|nuong|nhau|quan|nha hang|ca phe|cafe|choi|di dau|o dau|cho nao|phim|su kien|nghi duong|hen ho|ban gai|ban trai|nguoi yeu"
    r"|mac|dien|lam gi|lam sao|nen|goi y|tu van|giup|tim|dat|tang|tap|chay bo|the duc|boi|hoc|day|viet|soan|tho|caption|status|bai hat|nhac"
    r"|om|benh|cam cum|suc khoe|cham soc|giat|phoi|cay|rua xe|chup|tai sao|vi sao|sao lai|la gi|nghia la|giai thich|chuyen|tam su|buon"
    r"|cook|eat|food|dinner|lunch|drink|wear|movie|watch|why|recommend|suggest) ")
FILL_RE = re.compile(
    r" (troi|thoi tiet|hom nay|bay gio|luc nay|sang|trua|chieu|toi|dem|nay|mai|ngay|kia|cuoi|tuan|lanh|ret|nong|mua|nang|oi|buc|a|the|nay|qua|ghe|vay|nhi|nhe"
    r"|khong|ko|co|biet|tren|duoi|o|ngoai|day|do|thi|la|dang|nhu|nao|ra|sao|em|anh|chi|minh|toi|ban|that|lam|roi|va|voi|cu|con|ha noi|to|nho|phun|roi|day|hay|sap|gio|ngoai troi|ha|ta|chung|gi|ma|hoi|muon|lai|luon|cang|them|bac|quy khach|you)(?= )")


def background(q):
    """Câu có nhắc thời tiết nhưng ý chính là chuyện khác → để AI trả lời, kèm số liệu thời tiết thật làm ngữ cảnh (context)."""
    n = _ask(q)
    if not _hit(n):
        return False
    rest = CARRY_RE.sub(" ", n)
    if OTHER_RE.search(rest):
        return True
    if _city_in(n) or re.search(r" (thoi tiet|du bao|nhiet do|may do|bao nhieu do|do am|uv|khong khi|aqi|bui min|weather|forecast|temperature) ", n):
        return False
    # than trời ("rét quá") kèm bất kỳ ý nào khác ("tìm mua mũ lông") → ý đó mới là việc chính; còn lại chỉ tính khi vế kia đủ dài
    return len(FILL_RE.sub("", rest).split()) >= (1 if WX_FEEL_RE.search(n) else 4)


def is_weather(q):
    return _hit(_ask(q)) and not background(q)


def context(question, geo=None, default=None):
    """Một dòng số liệu thật cho AI khi thời tiết là bối cảnh của câu hỏi. "" nếu không cần / nguồn lỗi."""
    if not enabled() or not background(question):
        return ""
    try:
        name, la, ln = default or (("chỗ khách đang ở", float(geo[0]), float(geo[1])) if geo and geo[0] is not None else HANOI)
        w = get(la, ln, name)
        idx, _m = _when(_ask(question), datetime.now(VN_TZ).date())
        n, d = w["now"], w["days"][min(idx, len(w["days"]) - 1)]
        return (f"\nTHỜI TIẾT THẬT tại {name}: lúc này {n['t']}°C, {n['desc'].lower()}; {d['d']} {d['dm']}: {rng(d['lo'], d['hi'])}, "
                f"{d['desc'].lower()}, khả năng mưa {d['p'] or 0}%. Đây chỉ là BỐI CẢNH: trả lời đúng việc khách hỏi, nhắc thời tiết tối đa nửa câu.")
    except Exception as e:
        print(f"  (weather context: {type(e).__name__}: {e})")
        return ""


def _when(n, today):
    """Ngày khách hỏi: (chỉ số ngày từ hôm nay, 'week' | None)."""
    if re.search(r" (tuan nay|tuan toi|may ngay toi|vai ngay toi|7 ngay|bay ngay|ca tuan|next week|this week|week) ", n):
        return 0, "week"
    if re.search(r" (ngay kia|ngay mot|day after tomorrow) ", n):
        return 2, None
    if re.search(r" (ngay mai|sang mai|trua mai|chieu mai|toi mai|dem mai|tomorrow) ", n) or re.search(r"^ mai (troi|co|nong|lanh|ret|mua|nang|thoi tiet) ", n):
        return 1, None
    if re.search(r" (cuoi tuan|weekend) ", n):
        return (0, None) if today.weekday() == 6 else ((5 - today.weekday()) % 7, "weekend")
    m = re.search(r" (thu (2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)|chu nhat) ", n)
    if m:
        w = {"2": 0, "hai": 0, "3": 1, "ba": 1, "4": 2, "tu": 2, "5": 3, "nam": 3, "6": 4, "sau": 4, "7": 5, "bay": 5}.get(m.group(2) or "", 6)
        return (w - today.weekday()) % 7, None
    return 0, None


PLACE_RE = re.compile(r"(?:thời tiết|nhiệt độ|dự báo|weather|forecast)\s+(?:ở|tại|của|in|at)?\s*(.+)$", re.I)
PLACE_IN_RE = re.compile(r"\b(?:ở|tại|in|at)\s+(.+)$", re.I)
TAIL_RE = re.compile(r"\s*\b(hôm nay|bây giờ|lúc này|hiện tại|sáng nay|trưa nay|chiều nay|tối nay|đêm nay|ngày mai|sáng mai|chiều mai|tối mai|ngày kia|"
                     r"cuối tuần|tuần này|tuần tới|today|tomorrow|now|this week|thế nào|như thế nào|ra sao|bao nhiêu độ|có mưa không|có lạnh không|"
                     r"có nóng không|dạo này|như nào|sao|không|ko|vậy|nhỉ|ạ|nhé|nha|thế)\b.*$", re.I)


def _place(question):
    """Tên địa danh khách nhắc trong câu ("thời tiết Đà Lạt cuối tuần") → (tên, lat, lng) hoặc None."""
    n = _norm(question)
    for keys, label, la, ln in CITIES:
        if any(f" {k} " in n for k in keys):
            return label, la, ln
    s = re.sub(r"[?!.]+$", "", question.strip())
    m = PLACE_IN_RE.search(s) or PLACE_RE.search(s)
    if not m:
        return None
    raw = TAIL_RE.sub("", m.group(1)).strip(" ,.")
    raw = re.sub(r"^(thời tiết|nhiệt độ|dự báo)\s+", "", raw, flags=re.I).strip()
    if len(raw) < 2 or len(raw) > 40 or _norm(raw).strip() in ("day", "nay", "do", "mai", "ngoai", "ngoai troi", "ben ngoai", "khu nay", "khu vuc nay", "toa nha", "here", "the", "sao"):
        return None
    return geocode(raw)


def _advice(d, now=None, lang="vi"):
    tips = []
    p = d.get("p") or 0
    code = None
    if now:
        code = now.get("code")
    rainy = p >= 50 or (code is not None and int(code) >= 51)
    if lang == "en":
        if rainy:
            tips.append("bring an umbrella")
        if (d.get("lo") or 99) <= 15:
            tips.append("dress warmly")
        if (d.get("uv") or 0) >= 8:
            tips.append("strong sun, use sunscreen")
        return ("Tip: " + ", ".join(tips) + ".") if tips else ""
    if rainy:
        tips.append("nhớ mang ô hoặc áo mưa")
    if (d.get("lo") or 99) <= 12:
        tips.append("mặc thật ấm vì trời rét")
    elif (d.get("lo") or 99) <= 17:
        tips.append("mặc thêm áo khoác")
    if (d.get("hi") or 0) >= 35:
        tips.append("uống đủ nước vì trời nắng nóng")
    if (d.get("uv") or 0) >= 8:
        tips.append("che chắn kỹ vì tia UV rất cao")
    return ("Anh/chị " + ", ".join(tips) + " nhé.") if tips else ""


def _vibe(t, rainy, lang="vi"):
    """Một câu nhận xét kiểu người thật cho nơi khách định đến (ngoài con số): trời thế nào, hợp đi chơi kiểu gì."""
    if t is None:
        return ""
    if lang == "en":
        s = ("Freezing cold, frost is possible up high: great for cloud hunting if you pack warm clothes" if t <= 5 else
             "Quite cold, good for a gentle trip, sightseeing and hot local food" if t <= 12 else
             "Cool and pleasant, nice for strolling and exploring" if t <= 20 else
             "Mild and comfortable, ideal for outdoor activities" if t <= 28 else
             "Warm, best to go out early morning or late afternoon" if t <= 33 else
             "Hot, choose indoor activities or set off early")
        return s + (", with some rain so keep plans flexible." if rainy else ".")
    s = ("Trời rét đậm, trên cao có thể có băng giá, rất hợp săn mây nếu chuẩn bị đủ áo ấm" if t <= 5 else
         "Trời khá lạnh, phù hợp cho chuyến đi nhẹ nhàng, ngắm cảnh và thưởng thức đồ nướng, lẩu nóng" if t <= 12 else
         "Trời se lạnh dễ chịu, rất hợp để dạo chơi, khám phá" if t <= 20 else
         "Thời tiết mát mẻ, lý tưởng cho các hoạt động ngoài trời" if t <= 28 else
         "Trời ấm, nên đi chơi vào sáng sớm hoặc chiều muộn" if t <= 33 else
         "Trời nắng nóng, nên chọn điểm tham quan trong nhà hoặc đi thật sớm")
    return s + ("; có mưa nên giữ lịch trình linh hoạt." if rainy else ".")


def rng(lo, hi):
    return f"{lo}°C" if lo == hi else f"{lo}–{hi}°C"


def _aqi_txt(a, lang="vi"):
    if not a:
        return ""
    if lang == "en":
        return f" Air quality: {a['label']} (AQI {a['v']})."
    tip = " Nên đeo khẩu trang khi ra đường." if a["v"] > 150 else " Người nhạy cảm nên hạn chế ra ngoài lâu." if a["v"] > 100 else ""
    return f" Không khí: {a['label']} (AQI {a['v']}).{tip}"


def answer(question, lang="vi", geo=None, default=None, place=None, force=False):
    """Câu hỏi thời tiết → {kind, text, weather} (thẻ đồ hoạ) hoặc None nếu không phải câu thời tiết.
    geo = (lat, lng) của khách (web) ; default = (tên, lat, lng) của toà nhà/kiosk. Không có gì thì lấy Hà Nội.
    place = tên địa danh AI đã nhận ra; force=True khi AI đã nhận ra câu thời tiết (câu kiểu nói chuyện mà bộ lọc chữ không bắt được)."""
    if not enabled() or not (force or place or is_weather(question)):
        return None
    lang = "en" if lang == "en" else "vi"
    pl = (geocode(place) if place and _norm(place).strip() not in ("", "day", "o day", "here") else None) or _place(question)
    dest = bool(pl) and not (default and _norm(pl[0]) == _norm(default[0]))  # khách hỏi về nơi khác (nơi định đến)
    if pl:
        name, la, ln = pl
    elif default:
        name, la, ln = default
    elif geo:
        name, la, ln = ("Chỗ bạn đang đứng" if lang == "vi" else "Your location"), geo[0], geo[1]
    else:
        name, la, ln = HANOI
    try:
        w = get(la, ln, name, lang)
    except Exception:
        return {"kind": "answer", "links": [], "text": "Mai chưa lấy được dữ liệu thời tiết lúc này, anh/chị thử lại sau ít phút nhé." if lang == "vi"
                else "Mai can't reach the weather service right now, please try again in a few minutes."}
    today = datetime.now(VN_TZ).date()
    idx, mode = _when(_ask(question), today)
    days = w["days"]
    idx = min(idx, max(len(days) - 1, 0))
    w["focus"] = idx
    n = w["now"]
    if not days:
        txt = f"{name}: {n['t']}°C, {n['desc'].lower()}."
    elif mode == "week":
        w["focus"] = -1
        rainy = [d["d"] for d in days if (d.get("p") or 0) >= 50]
        lo, hi = min(d["lo"] for d in days if d["lo"] is not None), max(d["hi"] for d in days if d["hi"] is not None)
        if lang == "en":
            txt = f"{name}, next 7 days: {lo}–{hi}°C." + (f" Rain likely on {', '.join(rainy)}." if rainy else " Little chance of rain.")
        else:
            txt = f"{name} 7 ngày tới: nhiệt độ {lo}–{hi}°C." + (f" Có khả năng mưa vào {', '.join(rainy)}." if rainy else " Ít khả năng mưa.")
        if dest:
            txt += " " + _vibe((lo + hi) / 2, len(rainy) >= 3, lang)
    else:
        if mode == "weekend":
            pair = [d for d in days[idx:idx + 2]]
            d = pair[0]
            if len(pair) == 2:
                w["focus2"] = idx + 1
        else:
            d = days[idx]
        en = lang == "en"
        rain = (lambda x: f"{x or 0}% chance of rain") if en else (lambda x: f"khả năng mưa {x or 0}%")
        if en:
            head = f"{name} now: {n['t']}°C, feels like {n['feel']}°C, {n['desc'].lower()}. " if idx == 0 else f"{name}, "
            day_part = "Today" if idx == 0 else "tomorrow" if idx == 1 else d["d"]
        else:
            feel = f", cảm giác như {n['feel']}°C" if n.get("feel") is not None and n.get("t") is not None and abs(n["feel"] - n["t"]) >= 2 else ""
            head = f"{name} lúc này {n['t']}°C{feel}, {n['desc'].lower()}, độ ẩm {n['hum']}%. " if idx == 0 else f"{name}, "
            day_part = "Hôm nay" if idx == 0 else "ngày mai" if idx == 1 else "ngày kia" if idx == 2 else d["d"]
        sents = [f"{head}{day_part} ({d['dm'] if en or idx == 0 or idx > 2 else d['d'] + ', ' + d['dm']}): {rng(d['lo'], d['hi'])}, {d['desc'].lower()}, {rain(d['p'])}."]
        if mode == "weekend" and len(days) > idx + 1:
            s2 = days[idx + 1]
            sents.append(f"{s2['d']} ({s2['dm']}): {rng(s2['lo'], s2['hi'])}, {s2['desc'].lower()}, {rain(s2['p'])}.")
        pm = re.search(r" (sang|trua|chieu|toi|dem) (nay|mai) ", _ask(question))
        if pm and idx in (0, 1):
            part = {"sang": "sang", "trua": "chieu", "chieu": "chieu", "toi": "toi", "dem": "toi"}[pm.group(1)]
            pp = (w.get("parts") or {}).get(d["date"], {}).get(part)
            if pp:
                lbl = ({"sang": "Morning", "chieu": "Afternoon", "toi": "Evening"} if en else {"sang": "Buổi sáng", "chieu": "Buổi chiều", "toi": "Buổi tối"})[part]
                sents.append(f"{lbl}: {rng(pp['lo'], pp['hi'])}, {pp['desc'].lower()}, {rain(pp['p'])}.")
                d = dict(d, p=pp["p"])  # lời khuyên theo đúng buổi khách hỏi
        if dest:  # nơi khách định đến: thêm một câu nhận xét như người thật (trời ra sao, hợp đi chơi kiểu gì)
            t0 = n.get("t") if idx == 0 and not pm else (d["lo"] + d["hi"]) / 2 if d.get("lo") is not None and d.get("hi") is not None else None
            code = n.get("code") if idx == 0 and not pm else None
            sents.append(_vibe(t0, (d.get("p") or 0) >= 50 or (code is not None and int(code) >= 51), lang))
        aq = _aqi_txt(w["aqi"] if idx == 0 else d.get("aqi"), lang).strip()
        if aq:
            sents.append(aq)
        tip = _advice(d, n if idx == 0 and not pm else None, lang)
        if tip:
            sents.append(tip)
        txt = " ".join(sents)
    res = {"kind": "answer", "intent": "thời tiết", "links": [], "text": re.sub(r"\s+", " ", txt).strip(), "weather": w}
    if dest:  # gợi ý thêm tour / ưu đãi của đối tác tại nơi đó (chỉ khi có thật trong quảng cáo đang chạy)
        try:
            import mai_offers
            offers = mai_offers.for_place(name, lang)
        except Exception as e:
            print(f"  (weather offers: {type(e).__name__}: {e})")
            offers = []
        if offers:
            res["offers"] = offers
            res["links"] = mai_offers.links(offers)
            res["text"] += " " + mai_offers.say(name, offers, lang)
        short = name.split(",")[0].strip()
        res["choices"] = [{"emoji": "🗺️", "label": (f"Lịch trình {short} 2 ngày" if lang == "vi" else f"2-day {short} itinerary")[:30],
                           "ask": f"Gợi ý lịch trình du lịch {short} 2 ngày 1 đêm" if lang == "vi" else f"Suggest a 2-day itinerary for {short}"}]
    return res


def chip(w):
    """Bản rất gọn cho góc màn hình kiosk (cạnh đồng hồ)."""
    if not w:
        return None
    n, d0 = w.get("now") or {}, (w.get("days") or [{}])[0]
    return {"t": n.get("t"), "icon": n.get("icon"), "desc": n.get("desc"), "lo": d0.get("lo"), "hi": d0.get("hi"), "p": d0.get("p"),
            "aqi": w.get("aqi"), "place": w.get("place"), "src": w.get("src")}


# ------------------------------------------------------------------ API công khai
def building_point(slug):
    try:
        import sb as sbm
        b, _ = sbm.building(slug)
    except Exception:
        b = None
    if b and b.get("lat") is not None and b.get("lng") is not None:
        return (b.get("city") or b.get("district") or HANOI[0]), float(b["lat"]), float(b["lng"])
    return None


@wx.route("/api/public/weather")
def public_weather():
    if not enabled():
        return jsonify(ok=False, error="Chưa bật thời tiết"), 404
    a = request.args
    lang = "en" if a.get("lang") == "en" else "vi"
    pt = None
    if a.get("slug"):
        pt = building_point(str(a["slug"])[:60])
    elif a.get("city"):
        pt = geocode(str(a["city"])[:60])
    elif a.get("lat") and a.get("lng"):
        try:
            la, ln = float(a["lat"]), float(a["lng"])
            if -90 <= la <= 90 and -180 <= ln <= 180:
                pt = (str(a.get("name") or "")[:40] or HANOI[0], la, ln)
        except ValueError:
            pt = None
    name, la, ln = pt or HANOI
    try:
        w = get(la, ln, name, lang)
    except Exception:
        return jsonify(ok=False, error="Chưa lấy được dữ liệu thời tiết"), 503
    r = jsonify(ok=True, weather=w, chip=chip(w))
    r.headers["Cache-Control"] = "public, max-age=300, s-maxage=600, stale-while-revalidate=1800"
    return r
