"""Xanh24 Go! Smart Building (SB) — kiosk cho toà nhà văn phòng, dùng chung nền tảng xanh24.com.

Mô hình
- Mỗi toà nhà là một hồ sơ JSON ở server/sb_data/buildings/<slug>.json: thông tin, danh bạ theo tầng, tiện ích, màn hình,
  gói dịch vụ, hạ tầng, tính năng. Thêm toà nhà mới = thêm một file (hoặc sửa ở trang quản trị khi đã bật CSDL).
- Tính năng bật theo 3 lớp (đề xuất SB, phần 13): S0 (Xanh24) cấp theo gói và khai hạ tầng, S1 (BQL) bật/tắt trong phạm vi
  được cấp. Hiệu lực = lõi, hoặc (thuộc gói và đủ hạ tầng và đủ phụ thuộc và đã xác nhận pháp lý nếu cần và (khoá bật hoặc S1 bật)).
- Kiosk là trang web /sb/kiosk/ chạy trong app "Xanh24 Go! SB" (WebView, như app LCD), lấy một gói dữ liệu duy nhất
  /api/public/sb/<slug>/bundle: hồ sơ toà nhà + tính năng hiệu lực + thông báo + sự kiện + danh sách quảng cáo của màn.
  Trang lưu bản gần nhất để chạy tiếp khi mất mạng.
- Quảng cáo dùng chung hệ Go!/Partner: màn hình toà nhà là thiết bị trong bảng devices (mã OP-01…), nên đối tác chọn được
  màn của một toà, mọi toà (mạng Smart Building), điểm công cộng (Công viên Cầu Giấy CG-xx) hoặc tất cả.
- Sự kiện: của toà nhà, của cả mạng (building='*'), và nguồn sự kiện xanh24.com (XANH24_SB_EVENTS_URL, JSON) tự cập nhật.

Bật/tắt CSDL: bảng sb_* (thông báo, sự kiện, hồ sơ sửa trên web, nhật ký cấu hình) chỉ được tạo khi XANH24_SB=1.
Chưa bật thì mọi thứ chạy từ file JSON, chỉ đọc; API quản trị trả 503. Merge code không động vào CSDL thật.
Bản SQL tương ứng: server/migrations_main/0003_sb.sql.
"""
import copy
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.request

from flask import Blueprint, Response, g, jsonify, request, send_from_directory

from auth import audit, has_perm, require
from db import connect, ex, now, q
import sb_campus

sb = Blueprint("sb", __name__)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sb_data", "buildings")
WEB_SB = os.path.join(ROOT, "web", "sb")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
CODE_RE = re.compile(r"^[A-Z]{2,4}-[A-Z0-9]{1,6}$")
PUBLIC_PREFIXES = ("CG-",)  # điểm công cộng hiện có: 21 màn Công viên Cầu Giấy

# ------------------------------------------------------------------ danh mục tính năng
# key: (tên, nhóm, lõi, hạ tầng cần, phụ thuộc, nhạy cảm cần xác nhận pháp lý)
# Theo Pilot V2 (08/12/2026): "Go Cơ sở" đi kèm kiosk, luôn bật; "Go Nâng cao" trả phí, S0 cấp riêng từng tính năng (entitled).
# Toà nhà thí điểm không có cổng kiểm soát: khách tự do là mặc định, giao hàng là luồng kiểm soát duy nhất, check-in chỉ là dịch vụ trả phí.
CATALOG = {
    "info":            ("Thông tin toà nhà", "Go Cơ sở", True, (), (), False),
    "directory":       ("Danh bạ + sơ đồ tầng", "Go Cơ sở", True, (), (), False),
    "notices":         ("Thông báo của BQL", "Go Cơ sở", True, (), (), False),
    "emergency":       ("Thông báo khẩn, ghi đè 100%, chỉ lối thoát", "Go Cơ sở", True, (), (), False),
    "wayfinding":      ("Tìm đường tự do (xe lăn, QR gửi sang điện thoại)", "Go Cơ sở", False, (), ("directory",), False),
    "events":          ("Sự kiện chung + sự kiện toà nhà (xanh24.com/events, check-in)", "Go Cơ sở", False, (), (), False),
    "assistant":       ("Lễ tân ảo cơ bản (FAQ đã duyệt)", "Go Cơ sở", False, (), ("directory",), False),
    "wifi_qr":         ("Wi-Fi khách bằng QR", "Go Cơ sở", False, ("wifi",), (), False),
    "ads_idle":        ("Quảng cáo khi chờ (80% QC / 20% thông tin)", "Go Cơ sở", False, (), (), False),
    "ads_banner":      ("Banner quảng cáo khi thao tác", "Go Cơ sở", False, (), ("ads_idle",), False),
    "ads_selfbook":    ("QR tự đặt quảng cáo (Partner CRM)", "Go Cơ sở", False, ("crm",), (), False),
    "delivery":        ("Luồng giao hàng (shipper không tự lên tầng)", "Go Cơ sở", False, ("desk",), ("directory",), False),
    "mai_identify":    ("Mai nhận ra khách có tài khoản Xanh24 (khách quét QR, Mai chào tên)", "Go Cơ sở", False, (), ("assistant",), False),
    "account_checkin": ("Check-in toà nhà bằng tài khoản Xanh24 (khách gửi thông tin từ điện thoại)", "Go Nâng cao", False, (), ("mai_identify",), False),
    "premium_checkin": ("Check-in khách + báo người được gặp", "Go Nâng cao", False, ("notify",), ("directory",), False),
    "pass_qr":         ("Mã xác nhận gặp mặt (QR)", "Go Nâng cao", False, (), ("premium_checkin",), False),
    "barrier":         ("Barrier quét QR vào / ra (Trung tâm điều hành)", "Go Nâng cao", False, ("gate",), (), False),
    "lift_code":       ("Mã thang máy gọi theo tầng đích", "Go Nâng cao", False, ("elevator",), ("wayfinding",), False),
    "room_booking":    ("Đặt phòng họp + thanh toán QR", "Go Nâng cao", False, ("booking",), (), False),
    "incident_report": ("Báo sự cố (ticket BQL)", "Go Nâng cao", False, ("ticketing",), (), False),
    "live_call":       ("Gọi video lễ tân", "Go Nâng cao", False, ("video",), (), False),
    "id_scan":         ("Quét CCCD", "Go Nâng cao", False, ("id_reader",), ("premium_checkin",), True),
    "photo":           ("Chụp ảnh khách", "Go Nâng cao", False, ("camera",), ("premium_checkin",), True),
    "face":            ("Nhận diện khuôn mặt", "Go Nâng cao", False, ("camera",), ("premium_checkin",), True),
    "reports_adv":     ("Báo cáo nâng cao (giờ cao điểm, điểm đến)", "Go Nâng cao", False, (), (), False),
}
# Tên cũ (bản V1 trong PR #31) → tên mới, để hồ sơ đã lưu vẫn đọc được.
LEGACY_KEYS = {"ad_booking": "ads_selfbook", "visitor_checkin": "premium_checkin", "access_qr": "pass_qr"}
INFRA = {"crm": "CRM / Partner Xanh24", "desk": "Có người trực lễ tân / bảo vệ sảnh", "notify": "Kênh báo tin (Zalo ZNS, SMS)",
         "gate": "Cổng kiểm soát ra/vào", "elevator": "API điều khiển thang máy", "booking": "Hệ thống đặt phòng",
         "id_reader": "Đầu đọc CCCD", "camera": "Camera kiosk", "printer": "Máy in biên nhận",
         "video": "Gọi video lễ tân", "ticketing": "Hệ thống ticket BQL", "wifi": "Wi-Fi khách (khai trong hồ sơ)"}
BASE = [k for k, v in CATALOG.items() if v[1] == "Go Cơ sở" and not v[2]]
PLANS = {
    "co-so": ("Go Cơ sở", BASE),
    "nang-cao": ("Go Nâng cao (trọn gói)", [k for k in CATALOG if not CATALOG[k][2]]),
}
# Tính năng mặc định tắt (tuỳ toà nhà): BQL/S0 tự bật trong /sb/admin khi toà có quy trình phù hợp.
DEFAULT_OFF = {"delivery", "account_checkin"}
PLAN_ALIASES = {"co-ban": "co-so", "tieu-chuan": "co-so", "base": "co-so"}
# Quy tắc quảng cáo V2: vòng chờ 60 giây = 4 spot QC (tối đa 15 giây, tắt tiếng) + 1 slot thông tin toà nhà; banner 12% khi thao tác.
# idle_sound: video quảng cáo ở màn chờ có tiếng (1) hay tắt tiếng (0); sound_volume: âm lượng % của trang (âm lượng máy vẫn theo Android)
ADS_DEFAULT = {"idle_ads_percent": 80, "idle_info_percent": 20, "max_spot_seconds": 15, "banner_height_percent": 12, "idle_sound": 1, "sound_volume": 80, "image_seconds": 10}
SESSION_DEFAULT = {"timeout_seconds": 30, "warn_seconds": 5, "welcome_voice": 1}
# Lễ tân ảo Mai: video chào phát 1 lần mỗi phiên khi khách mở "Lễ tân ảo", rồi video lặp trong lúc khách dùng.
# Tệp mặc định ở web/sb/media/ (đi cùng mã); toà nhà có thể thay bằng URL riêng trong hồ sơ: "mai": {"video_intro": ..., "video_loop": ...}
MAI_MEDIA = os.path.join(WEB_SB, "media")
MAI_DEFAULT = {"video_intro": "/sb/media/mai-intro.mp4", "video_loop": "/sb/media/mai-loop.mp4", "poster": "/sb/media/mai-intro.jpg",
               "wave": "/sb/media/mai-wave.webp",  # Mai vẫy tay cạnh nút "Chạm để bắt đầu" (ảnh động nền trong suốt); "" = ảnh tĩnh
               "video_go": "/assets/home/hero-mai-9x16.mp4"}  # video_go: Mai giới thiệu Xanh24 Go! (khổ dọc), phát ở slot thông tin của màn chờ; để "" là tắt
DELIVERY_ESCALATE_SEC = 180
VISIT_RETENTION_DAYS = 30
LOCKED_ALWAYS = ("emergency",)  # S0 khoá bật bắt buộc

SB_SCHEMA = """
CREATE TABLE IF NOT EXISTS sb_buildings(
  slug TEXT PRIMARY KEY,
  data TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  emergency TEXT DEFAULT '',
  updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sb_notices(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT DEFAULT '',
  level TEXT DEFAULT 'info',
  start_at INTEGER, end_at INTEGER,
  created_at INTEGER, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_notices_b ON sb_notices(building, end_at);
CREATE TABLE IF NOT EXISTS sb_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL DEFAULT '*',
  title TEXT NOT NULL,
  place TEXT DEFAULT '',
  summary TEXT DEFAULT '',
  url TEXT DEFAULT '',
  image_url TEXT DEFAULT '',
  starts_at INTEGER NOT NULL, ends_at INTEGER,
  active INTEGER DEFAULT 1,
  created_at INTEGER, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_events_b ON sb_events(building, starts_at);
CREATE TABLE IF NOT EXISTS sb_visits(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'delivery',
  code TEXT NOT NULL,
  token TEXT NOT NULL,
  screen TEXT DEFAULT '',
  receiver TEXT NOT NULL,
  receiver_floor TEXT DEFAULT '',
  shipper_name TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  order_code TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'waiting',
  note TEXT DEFAULT '',
  created_at INTEGER NOT NULL, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_visits_b ON sb_visits(building, created_at);
CREATE TABLE IF NOT EXISTS sb_config_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  actor TEXT DEFAULT '',
  role TEXT DEFAULT '',
  change TEXT DEFAULT '{}',
  version INTEGER,
  at INTEGER NOT NULL
)
"""


def enabled():
    return os.environ.get("XANH24_SB", "").strip() == "1"


def init_sb(log=print):
    """Tạo bảng sb_* và màn hình của các toà nhà trong bảng devices (nếu chưa có). Chỉ khi XANH24_SB=1. Chạy lặp lại an toàn."""
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SB_SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    n = 0
    for b in _file_buildings().values():
        for s in b.get("screens") or []:
            if not CODE_RE.match(s.get("code") or "") or q("SELECT 1 FROM devices WHERE code=?", (s["code"],), one=True):
                continue
            try:
                ex("INSERT INTO devices(code,name,address,lat,lng,orientation,config,notes,active,created_at) VALUES(?,?,?,?,?,?,?,?,1,?)",
                   (s["code"], s.get("name") or s["code"], f"{s.get('place') or ''}, {b.get('name')}, {b.get('address') or ''}".strip(", "),
                    b.get("lat"), b.get("lng"), s.get("orientation") or "portrait",
                    json.dumps({"building": b["slug"], "sb": True}), "Màn hình Xanh24 Go! SB", now()))
                n += 1
            except Exception:
                pass  # tiến trình khác vừa tạo
    log(f"  (Smart Building: đã bật, bảng sb_* sẵn sàng{f', thêm {n} màn hình' if n else ''})")
    return True


# ------------------------------------------------------------------ hồ sơ toà nhà
_cache = {"files": None, "mtime": 0}


def _file_buildings():
    """Đọc các file JSON (đọc lại khi file đổi). Bỏ qua file hỏng, không làm sập máy chủ."""
    try:
        names = sorted(f for f in os.listdir(DATA_DIR) if f.endswith(".json"))
    except FileNotFoundError:
        return {}
    mt = max([os.path.getmtime(os.path.join(DATA_DIR, f)) for f in names] or [0])
    if _cache["files"] is not None and mt == _cache["mtime"]:
        return _cache["files"]
    out = {}
    for f in names:
        try:
            with open(os.path.join(DATA_DIR, f), encoding="utf-8") as fh:
                b = json.load(fh)
            if SLUG_RE.match(b.get("slug") or ""):
                out[b["slug"]] = b
        except Exception as e:
            print(f"  (sb: bỏ qua {f}: {type(e).__name__})")
    _cache.update(files=out, mtime=mt)
    return out


def _db_row(slug):
    if not enabled():
        return None
    try:
        return q("SELECT * FROM sb_buildings WHERE slug=?", (slug,), one=True)
    except Exception:
        return None


def buildings():
    out = {k: v for k, v in _file_buildings().items()}
    if enabled():
        try:
            for r in q("SELECT slug,data FROM sb_buildings"):
                out[r["slug"]] = json.loads(r["data"])
        except Exception:
            pass
    return out


def building(slug):
    """Hồ sơ toà nhà (bản sửa trên web nếu có, không thì file JSON) và số phiên bản cấu hình."""
    r = _db_row(slug)
    if r:
        return json.loads(r["data"]), r["version"]
    b = _file_buildings().get(slug)
    return (copy.deepcopy(b), 1) if b else (None, 0)


def screen_building(code):
    """Toà nhà của một màn hình: theo hồ sơ toà nhà, hoặc cấu hình màn (devices.config.building)."""
    for slug, b in buildings().items():
        if any(s.get("code") == code for s in b.get("screens") or []):
            return slug
    # Màn mới ghép nối nhưng chưa khai trong hồ sơ: nhận theo tiền tố mã của toà nhà (VD "OP-" → Ocean Park)
    for slug, b in buildings().items():
        pre = str(b.get("screen_prefix") or "").upper()
        if pre and str(code or "").upper().startswith(pre):
            return slug
    try:
        r = q("SELECT config FROM devices WHERE code=?", (code,), one=True)
        slug = (json.loads(r["config"] or "{}") or {}).get("building") if r else None
        return slug if slug in buildings() else None
    except Exception:
        return None


def screen_info(code):
    slug = screen_building(code)
    if not slug:
        return None, None
    b, _ = building(slug)
    scr = next((s for s in b.get("screens") or [] if s.get("code") == code), {"code": code})
    try:  # quản trị chọn chiều màn ở Đội màn hình (devices.config.orient) thì thắng hồ sơ toà nhà
        r = q("SELECT config FROM devices WHERE code=?", (code,), one=True)
        o = (json.loads(r["config"] or "{}") or {}).get("orient") if r else None
        if o in ("portrait", "landscape"):
            scr = dict(scr, orientation=o)
    except Exception:
        pass
    return slug, scr


# ------------------------------------------------------------------ tính năng hiệu lực
def plan_key(b):
    p = b.get("plan") or "co-so"
    p = PLAN_ALIASES.get(p, p)
    return p if p in PLANS else "co-so"


def ads_config(b):
    a = dict(ADS_DEFAULT)
    a.update({k: v for k, v in (b.get("ads") or {}).items() if k in ADS_DEFAULT and isinstance(v, (int, float))})
    a["idle_ads_percent"] = max(0, min(100, int(a["idle_ads_percent"])))
    a["idle_info_percent"] = 100 - a["idle_ads_percent"]
    a["max_spot_seconds"] = max(5, min(30, int(a["max_spot_seconds"])))
    a["banner_height_percent"] = max(8, min(15, int(a["banner_height_percent"])))
    a["idle_sound"] = 1 if a["idle_sound"] else 0
    a["sound_volume"] = max(0, min(100, int(a["sound_volume"])))
    a["image_seconds"] = max(5, min(30, int(a["image_seconds"])))  # ảnh / slide trên màn chờ tự đổi sau N giây
    return a


def mai_media(b):
    m = dict(MAI_DEFAULT)
    m.update({k: v.strip() for k, v in (b.get("mai") or {}).items() if k in MAI_DEFAULT and isinstance(v, str)})
    for k, v in m.items():  # tệp mặc định chưa có (vd. video lặp chưa gửi) → bỏ trống, trang giữ khung hình cuối
        if v.startswith("/sb/media/") and not os.path.isfile(os.path.join(MAI_MEDIA, v[len("/sb/media/"):])):
            m[k] = ""
    return m


def session_config(b):
    s = dict(SESSION_DEFAULT)
    s.update({k: int(v) for k, v in (b.get("session") or {}).items() if k in SESSION_DEFAULT and isinstance(v, (int, float))})
    if "session" not in b:  # hồ sơ cũ dùng idle_timeout / warn_sec
        s["timeout_seconds"] = int(b.get("idle_timeout") or s["timeout_seconds"])
        s["warn_seconds"] = int(b.get("warn_sec") or s["warn_seconds"])
    s["timeout_seconds"] = max(30, min(300, s["timeout_seconds"]))
    s["warn_seconds"] = max(5, min(30, s["warn_seconds"]))
    s["welcome_voice"] = 1 if s["welcome_voice"] else 0  # lời chào bằng giọng nói khi khách chạm "Chạm để bắt đầu"
    return s


def feature_state(b):
    """{key: {on, why, entitled, locked_on, s1_enabled, ...}} theo công thức 3 lớp."""
    plan = PLANS[plan_key(b)]
    infra = dict(b.get("infra") or {})
    infra["wifi"] = bool((b.get("wifi") or {}).get("ssid")) if isinstance(b.get("wifi"), dict) else False
    raw = dict(b.get("features") or {})
    for old, new in LEGACY_KEYS.items():
        if old in raw and new not in raw:
            raw[new] = raw[old]
    out = {}

    def one(k, seen=()):
        if k in out:
            return out[k]["on"]
        name, group, core, needs, deps, sensitive = CATALOG[k]
        f = raw.get(k) or {}
        entitled = bool(f.get("entitled", core or k in plan[1]))
        locked = k in LOCKED_ALWAYS or bool(f.get("locked_on"))
        s1 = bool(f.get("s1_enabled", k not in DEFAULT_OFF))
        missing = [x for x in needs if not infra.get(x)]
        dep_off = [d for d in deps if d not in seen and not one(d, seen + (k,))]
        legal = (not sensitive) or bool(f.get("legal_attested_at"))
        if core:
            on, why = True, "Tính năng lõi"
        elif not entitled:
            on, why = False, f"Không thuộc gói {plan[0]}"
        elif missing:
            on, why = False, "Thiếu hạ tầng: " + ", ".join(INFRA.get(x, x) for x in missing)
        elif dep_off:
            on, why = False, "Cần bật trước: " + ", ".join(CATALOG[d][0] for d in dep_off)
        elif not legal:
            on, why = False, "Chưa xác nhận pháp lý (dữ liệu cá nhân)"
        elif not (locked or s1):
            on, why = False, "BQL đã tắt"
        else:
            on, why = True, "Đang chạy" + (" (S0 khoá bật)" if locked and not core else "")
        out[k] = {"on": on, "why": why, "name": name, "group": group, "core": core, "entitled": entitled, "locked_on": locked,
                  "s1_enabled": s1, "needs": list(needs), "deps": list(deps), "sensitive": sensitive}
        return on

    for k in CATALOG:
        one(k)
    return out


# ------------------------------------------------------------------ nội dung: thông báo, sự kiện, lễ tân ảo
def _norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))).strip()


def notices(slug, t=None):
    t = now() if t is None else t
    b, _ = building(slug)
    items = [n for n in (b or {}).get("notices") or [] if (not n.get("end_at") or n["end_at"] > t) and (not n.get("start_at") or n["start_at"] <= t)]
    if enabled():
        try:
            for r in q("SELECT * FROM sb_notices WHERE building=? AND (end_at IS NULL OR end_at>?) AND (start_at IS NULL OR start_at<=?) "
                       "ORDER BY id DESC LIMIT 20", (slug, t, t)):
                items.append({"id": r["id"], "title": r["title"], "body": r["body"] or "", "level": r["level"] or "info",
                              "start_at": r["start_at"], "end_at": r["end_at"]})
        except Exception:
            pass
    return items[:20]


_feed = {"at": 0, "items": [], "lock": threading.Lock()}
FEED_TTL = 600


def _external_events():
    """Sự kiện từ nguồn xanh24.com (JSON {items:[{title,starts_at,ends_at,place,url,image_url,summary,building?}]}).
    starts_at là giây Unix hoặc ISO 8601. Lỗi mạng: giữ bản cũ. Chỉ nhận https."""
    url = os.environ.get("XANH24_SB_EVENTS_URL", "").strip()
    if not url.startswith("https://"):
        return []
    t = time.time()
    if t - _feed["at"] < FEED_TTL:
        return _feed["items"]
    with _feed["lock"]:
        if t - _feed["at"] < FEED_TTL:
            return _feed["items"]
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Xanh24GoSB/1", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read(512 * 1024).decode("utf-8"))
            items = []
            for e in (data.get("items") if isinstance(data, dict) else data) or []:
                ev = _clean_event(e, source="xanh24")
                if ev:
                    items.append(ev)
            _feed["items"] = items[:100]
        except Exception as e:
            print(f"  (sb: không đọc được nguồn sự kiện: {type(e).__name__})")
        _feed["at"] = t
    return _feed["items"]


def _ts(v):
    if isinstance(v, (int, float)):
        return int(v)
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp())
    except Exception:
        return None


def _clean_event(e, source="building"):
    if not isinstance(e, dict) or not str(e.get("title") or "").strip():
        return None
    s = _ts(e.get("starts_at"))
    if not s:
        return None
    link = str(e.get("url") or "")
    img = str(e.get("image_url") or "")
    return {"title": str(e["title"])[:140], "place": str(e.get("place") or "")[:120], "summary": str(e.get("summary") or "")[:400],
            "starts_at": s, "ends_at": _ts(e.get("ends_at")), "url": link if link.startswith("https://") else "",
            "image_url": img if img.startswith(("https://", "/")) else "", "building": str(e.get("building") or "*"), "source": source}


def events(slug, t=None, limit=12, screen=None):
    """Sự kiện sắp diễn ra / đang diễn ra: sự kiện chung + của toà nhà trên xanh24.com/events (server/x24_events.py,
    có QR check-in), sự kiện nhập trong /sb/admin (sb_events) và nguồn ngoài XANH24_SB_EVENTS_URL."""
    t = now() if t is None else t
    b, _ = building(slug)
    items = [ev for ev in (_clean_event(e) for e in (b or {}).get("events") or []) if ev]
    if enabled():
        try:
            for r in q("SELECT * FROM sb_events WHERE active=1 AND building IN (?, '*') AND COALESCE(ends_at, starts_at + 7200) > ? "
                       "ORDER BY starts_at LIMIT 50", (slug, t)):
                items.append({"id": r["id"], "title": r["title"], "place": r["place"] or "", "summary": r["summary"] or "",
                              "starts_at": r["starts_at"], "ends_at": r["ends_at"], "url": r["url"] or "", "image_url": r["image_url"] or "",
                              "building": r["building"], "source": "building" if r["building"] == slug else "network"})
        except Exception:
            pass
    items += [e for e in _external_events() if e["building"] in ("*", slug)]
    try:
        import x24_events
        items += x24_events.for_kiosk(slug, screen)
    except Exception as e:
        print(f"  (sb: không đọc được sự kiện xanh24.com/events: {type(e).__name__})")
    items = [e for e in items if (e["ends_at"] or e["starts_at"] + 7200) > t]
    items.sort(key=lambda e: e["starts_at"])
    return items[:limit]


def faq(b):
    """Câu hỏi thường gặp cho lễ tân ảo: sinh từ dữ liệu toà nhà (đã duyệt) + câu BQL tự thêm. Không trả lời ngoài dữ liệu này."""
    if sb_campus.is_campus(b):
        return sb_campus.faq(b)
    units = [(f["id"], u) for f in b.get("floors") or [] for u in f.get("units") or []]

    def where(cat):
        return "; ".join(f"{u['name']} (tầng {fl})" for fl, u in units if u.get("cat") == cat)

    out = []
    if any(fl.startswith("B") for fl, _ in units):
        out.append({"k": ["gui xe", "do xe", "bai xe", "ham", "parking", "o to", "xe may"],
                    "a": "Hầm gửi xe ở tầng B1 và B2, xuống bằng thang máy hoặc lối dốc bên ngoài toà nhà."})
    if where("visa"):
        out.append({"k": ["visa", "thi thuc", "dai su quan", "ho chieu", "sinh trac", "vfs"],
                    "a": "Các trung tâm thị thực trong toà nhà: " + where("visa") + ". Nhớ mang theo giấy hẹn và hộ chiếu."})
    if where("fnb"):
        out.append({"k": ["an", "uong", "nha hang", "cafe", "ca phe", "an trua", "restaurant"],
                    "a": "Ăn uống trong toà nhà: " + where("fnb") + "."})
    if b.get("wifi") and isinstance(b["wifi"], dict) and b["wifi"].get("ssid"):
        out.append({"k": ["wifi", "mang", "internet"], "a": f"Wi-Fi khách: {b['wifi']['ssid']}. Quét mã QR Wi-Fi trên màn hình để kết nối."})
    if b.get("hours"):
        out.append({"k": ["gio lam", "mo cua", "dong cua", "may gio"], "a": "Giờ làm việc: " + "; ".join(f"{h['label']} {h['value']}" for h in b["hours"]) + "."})
    out.append({"k": ["tang 13"], "a": "Toà nhà không có tầng 13: sau tầng 12 là tầng 14."} if not any(fl == "13" for fl, _ in units) else None)
    out.append({"k": ["thang may", "thang", "len tang"], "a": (b.get("lifts") or {}).get("note") or "Đi thang máy ở sảnh."})
    if b.get("manager"):
        out.append({"k": ["ban quan ly", "bql", "quan ly toa nha", "khieu nai", "su co"],
                    "a": f"Ban quản lý toà nhà: {b['manager']}." + (f" Hotline: {b['hotline']}." if b.get("hotline") else "")})
    out.append({"k": ["quang cao", "dat quang cao", "man hinh"], "a": "Quét mã QR \"Đặt quảng cáo\" trên màn hình để đặt quảng cáo tại toà nhà này hoặc cả mạng Xanh24 Go!."})
    out += [x for x in b.get("faq") or [] if isinstance(x, dict) and x.get("a")]
    return [x for x in out if x]


# ------------------------------------------------------------------ gói dữ liệu cho kiosk
PUBLIC_KEYS = ("slug", "kind", "name", "short", "display_name", "alt_name", "class", "address", "area", "facts", "city", "lat", "lng", "owner", "owner_url", "manager", "intro", "hours", "hotline", "lifts",
               "categories", "floors", "idle_timeout", "warn_sec", "languages", "theme", "reception", "delivery_point", "exits")


def _public_base():
    return (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) or "https://www.xanh24.com"


def _partner_qr(slug, code):
    base = _public_base()
    url = f"{base}/partner/?building={slug}" + (f"&screen={code}" if code else "") + "&src=sb"
    try:
        import go_qr
        return url, go_qr.encode(url)
    except Exception:
        return url, None


def _wifi_qr(w):
    if not isinstance(w, dict) or not w.get("ssid"):
        return None
    esc = lambda s: re.sub(r"([\\;,:\"])", r"\\\1", str(s or ""))  # noqa: E731
    s = f"WIFI:T:{'WPA' if w.get('password') else 'nopass'};S:{esc(w['ssid'])};" + (f"P:{esc(w['password'])};" if w.get("password") else "") + ";"
    try:
        import go_qr
        return go_qr.encode(s)
    except Exception:
        return None


def _mai_kb(slug):
    """Kho kiến thức của lễ tân ảo Mai (server/sb_mai.py): kiến thức gốc + câu trả lời đã duyệt."""
    try:
        import sb_mai
        return sb_mai.kiosk_kb(slug)
    except Exception as e:
        print(f"  (sb: không tải được kho kiến thức Mai: {type(e).__name__}: {e})")
        return {}


def _films(b, code=None):
    """Phim chiếu rạp hôm nay gần toà nhà (server/x24_cinema.py) cho slide màn chờ; chưa bật XANH24_CINEMA → rỗng."""
    try:
        import x24_cinema
        if not x24_cinema.enabled():
            return []
        return x24_cinema.for_kiosk(b.get("lat"), b.get("lng"), code)
    except Exception as e:
        print(f"  (sb: không tải được lịch chiếu phim: {type(e).__name__}: {e})")
        return []


def bundle(slug, code=None):
    b, ver = building(slug)
    if not b:
        return None
    feats = feature_state(b)
    on = {k: v["on"] for k, v in feats.items()}
    pub = {k: b.get(k) for k in PUBLIC_KEYS if k in b}
    for f in pub.get("floors") or []:
        for u in f.get("units") or []:
            u.pop("verify", None)
    screen = next((s for s in b.get("screens") or [] if s.get("code") == code), None) if code else None
    if code and not screen and screen_building(code) == slug:
        screen = {"code": code}  # màn thuộc toà nhà (tiền tố mã / cấu hình màn) nhưng chưa khai chi tiết: vẫn phát quảng cáo đặt cho màn
    if screen:  # chiều màn chọn ở Đội màn hình thắng hồ sơ toà nhà
        sl, scr = screen_info(code)
        if sl == slug and scr and scr.get("orientation"):
            screen = dict(screen, orientation=scr["orientation"])
    out = {"building": pub, "screen": screen or ({"code": code} if code else None), "features": on, "config_version": ver,
           "notices": notices(slug) if on["notices"] else [], "events": events(slug, screen=code) if on["events"] else [],
           "faq": faq(b) if on["assistant"] else [], "mai": mai_media(b) if on["assistant"] else {},
           "mai_kb": _mai_kb(slug) if on["assistant"] else {}, "emergency": None, "ads": [], "server_time": now(),
           "ads_config": ads_config(b), "session": session_config(b), "route_base": _public_base() + "/sb/kiosk/?b=" + slug,
           "page_rev": _page_rev(skin_of(b))}
    out["films"] = _films(b, code) if on["events"] else []
    import film_studio
    out["shorts"] = film_studio.kiosk_items() if ads_config(b).get("films", 1) != 0 else []  # phim X24 Comedy, chiếu trọn tập ở slot thông tin màn chờ
    out["shorts_gap"] = film_studio.kiosk_gap()
    if sb_campus.is_campus(b):
        out["campus"] = sb_campus.bundle(b)
    r = _db_row(slug)
    if r and r["emergency"]:
        try:
            out["emergency"] = json.loads(r["emergency"])
        except Exception:
            pass
    if on["ads_selfbook"]:
        out["partner_url"], out["partner_qr"] = _partner_qr(slug, code)
    if on["delivery"]:
        # QR cho shipper khai giao hàng trên điện thoại (trang kiosk chế độ điện thoại, mở thẳng màn Giao hàng)
        try:
            import go_qr
            out["delivery_qr"] = go_qr.encode(out["route_base"] + "&d=1")
        except Exception:
            out["delivery_qr"] = None
    if on["wifi_qr"]:
        out["wifi"] = {"ssid": b["wifi"]["ssid"], "qr": _wifi_qr(b["wifi"])}
    if (on["ads_idle"]) and code and screen:
        try:
            import device_v1
            out["ads"] = device_v1.playlist_for(code, targeted_only=True)["items"]
        except Exception as e:
            print(f"  (sb: không lấy được quảng cáo cho {code}: {type(e).__name__})")
    body = json.dumps(out, sort_keys=True, default=str, ensure_ascii=False)
    out["rev"] = hashlib.sha256(re.sub(r'"server_time": \d+', "", body).encode()).hexdigest()[:16]
    return out


def _err(msg, status=400, **kw):
    return jsonify(ok=False, error=msg, **kw), status


def _off():
    return _err("Smart Building chưa bật trên máy chủ (XANH24_SB=1)", 503, code="sb_disabled")


@sb.route("/api/public/sb/buildings")
def public_buildings():
    items = []
    for slug, b in sorted(buildings().items()):
        items.append({"slug": slug, "name": b.get("name"), "address": b.get("address"), "lat": b.get("lat"), "lng": b.get("lng"),
                      "screens": [{"code": s["code"], "name": s.get("name"), "place": s.get("place"), "orientation": s.get("orientation")}
                                  for s in b.get("screens") or []]})
    resp = jsonify(items=items)
    resp.headers["Cache-Control"] = "public, max-age=60"
    return resp


@sb.route("/api/public/sb/networks")
def public_networks():
    """Nhóm màn hình cho đối tác quảng cáo: từng toà nhà, cả mạng toà nhà, điểm công cộng, toàn hệ thống."""
    groups, all_b = [], []
    for slug, b in sorted(buildings().items()):
        if not partner_ads(b):
            continue
        codes = [s["code"] for s in b.get("screens") or [] if s.get("code")]
        all_b += codes
        groups.append({"key": f"building:{slug}", "label": b.get("name"), "kind": "building", "codes": codes})
    try:
        pub = [r["code"] for r in q("SELECT code FROM devices WHERE active=1 AND code LIKE 'CG-%' ORDER BY code")]
    except Exception:
        pub = []
    groups.append({"key": "buildings", "label": "Mọi toà nhà Smart Building", "kind": "network", "codes": sorted(set(all_b))})
    groups.append({"key": "public:cau-giay", "label": "Công viên Cầu Giấy (điểm công cộng)", "kind": "public", "codes": pub})
    groups.append({"key": "all", "label": "Toàn hệ thống Xanh24 Go!", "kind": "all", "codes": sorted(set(all_b) | set(pub))})
    resp = jsonify(groups=groups)
    resp.headers["Cache-Control"] = "public, max-age=60"
    return resp


def partner_ads(b):
    """Đối tác có được tự chọn màn của địa điểm này không. Đặt "partner_ads": false trong hồ sơ để khoá."""
    return b.get("partner_ads", True) is not False


def go_codes():
    """Mã màn hình đối tác được chọn khi đặt quảng cáo Go!: điểm công cộng CG-xx + màn của các toà nhà SB + nền tảng web (WEB)."""
    codes = set()
    try:
        codes = {r["code"] for r in q("SELECT code FROM devices WHERE active=1 AND code LIKE 'CG-%'")}
        sb_codes = {s["code"] for b in buildings().values() if partner_ads(b) for s in b.get("screens") or [] if s.get("code")}
        if sb_codes:
            codes |= {r["code"] for r in q("SELECT code FROM devices WHERE active=1") if r["code"] in sb_codes}
        if q("SELECT 1 FROM devices WHERE code='WEB' AND active=1", one=True):
            codes.add("WEB")  # Nền tảng Xanh24 Go! (web xanh24.com), xem server/web_ads.py
    except Exception:
        pass
    return codes


# Giao diện riêng theo loại địa điểm (hồ sơ có "skin": "campus"): web/sb/skins/<tên>/skin.css + skin.js, chèn thẳng vào trang kiosk
# để app lưu một tệp HTML là đủ chạy khi mất mạng.
SKIN_DIR = os.path.join(WEB_SB, "skins")
_PAGES = {}


def skin_of(b):
    k = str((b or {}).get("skin") or "")
    return k if SLUG_RE.match(k) and os.path.isfile(os.path.join(SKIN_DIR, k, "skin.js")) else ""


def _page(skin=""):
    """(HTML trang kiosk, dấu phiên bản): trang đang chạy thấy dấu khác thì tự tải lại khi về màn chờ
    (WebView chạy cả ngày không bao giờ tự lấy mã mới sau khi deploy). Đọc lại khi tệp đổi."""
    files = [os.path.join(WEB_SB, "kiosk.html")] + ([os.path.join(SKIN_DIR, skin, f) for f in ("skin.css", "skin.js")] if skin else [])
    try:
        mt = tuple(os.path.getmtime(f) for f in files)
        c = _PAGES.get(skin)
        if c and c[0] == mt:
            return c[1], c[2]
        parts = []
        for f in files:
            with open(f, encoding="utf-8") as fh:
                parts.append(fh.read())
    except OSError:
        return "", ""
    html = parts[0]
    if skin:
        html = html.replace("</head>", "<style>\n" + parts[1] + "</style>\n</head>", 1)
        html = html.replace("<body>", "<body>\n<script>\n" + parts[2] + "</script>", 1)
    rev = hashlib.sha256(html.encode()).hexdigest()[:12]
    _PAGES[skin] = (mt, html, rev)
    return html, rev


def _page_rev(skin=""):
    return _page(skin)[1]


@sb.route("/api/public/sb/<slug>/bundle")
def public_bundle(slug):
    if not SLUG_RE.match(slug):
        return _err("Mã toà nhà không hợp lệ", 404)
    code = (request.args.get("device") or "").strip().upper()[:20] or None
    if code and not CODE_RE.match(code):
        code = None
    out = bundle(slug, code)
    if not out:
        return _err("Không có toà nhà này", 404)
    resp = jsonify(ok=True, **out)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@sb.route("/sb/kiosk")
@sb.route("/sb/kiosk/")
def kiosk_page():
    slug = request.args.get("b") or ""
    skin = skin_of(building(slug)[0]) if SLUG_RE.match(slug) else ""
    if skin:
        html, rev = _page(skin)
        resp = Response(html, mimetype="text/html")
        resp.set_etag(rev)
        resp.make_conditional(request)
    else:
        resp = send_from_directory(WEB_SB, "kiosk.html")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


@sb.route("/sb/media/<path:name>")
def media_file(name):
    # video / ảnh của lễ tân ảo Mai (hỗ trợ Range để WebView tua và phát video)
    resp = send_from_directory(MAI_MEDIA, name, conditional=True)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@sb.route("/sb/admin")
@sb.route("/sb/admin/")
def admin_page():
    resp = send_from_directory(WEB_SB, "admin.html")
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


# ------------------------------------------------------------------ quản trị (S0 Xanh24, S1 BQL)
def _role():
    return "S0" if has_perm(g.user, "settings.manage") else "S1"


def _save(slug, b, ver, change):
    t = now()
    data = json.dumps(b, ensure_ascii=False)
    if _db_row(slug):
        ex("UPDATE sb_buildings SET data=?, version=?, updated_at=?, updated_by=? WHERE slug=?", (data, ver + 1, t, g.user["username"], slug))
    else:
        ex("INSERT INTO sb_buildings(slug,data,version,emergency,updated_at,updated_by) VALUES(?,?,?,?,?,?)",
           (slug, data, ver + 1, "", t, g.user["username"]))
    ex("INSERT INTO sb_config_log(building,actor,role,change,version,at) VALUES(?,?,?,?,?,?)",
       (slug, g.user["username"], _role(), json.dumps(change, ensure_ascii=False)[:4000], ver + 1, t))
    audit("sb.config", "building", slug, change)
    return ver + 1


@sb.route("/api/admin/sb/buildings")
@require("devices.manage")
def admin_buildings():
    out = []
    for slug, b in sorted(buildings().items()):
        _, ver = building(slug)
        fs = feature_state(b)
        out.append({"slug": slug, "name": b.get("name"), "plan": b.get("plan"), "version": ver, "screens": len(b.get("screens") or []),
                    "features_on": sum(1 for v in fs.values() if v["on"])})
    return jsonify(enabled=enabled(), role=_role(), items=out, plans={k: v[0] for k, v in PLANS.items()}, infra=INFRA)





@sb.route("/api/admin/sb/<slug>")
@require("devices.manage")
def admin_get(slug):
    b, ver = building(slug)
    if not b:
        return _err("Không có toà nhà này", 404)
    log = []
    if enabled():
        log = [dict(r) for r in q("SELECT actor,role,change,version,at FROM sb_config_log WHERE building=? ORDER BY id DESC LIMIT 30", (slug,))]
    r = _db_row(slug)
    b = dict(b, plan=plan_key(b), ads=ads_config(b), session=session_config(b))
    return jsonify(ok=True, enabled=enabled(), role=_role(), building=b, version=ver, features=feature_state(b), log=log,
                   plans={k: v[0] for k, v in PLANS.items()}, infra=INFRA,
                   emergency=json.loads(r["emergency"]) if r and r["emergency"] else None)


@sb.route("/api/admin/sb/<slug>", methods=["PUT"])
@require("devices.manage")
def admin_put(slug):
    """S0: sửa hồ sơ, gói, hạ tầng, cấp/khoá tính năng. S1 (BQL): chỉ bật/tắt tính năng đã được cấp + thông tin hiển thị."""
    if not enabled():
        return _off()
    b, ver = building(slug)
    if not b:
        return _err("Không có toà nhà này", 404)
    d = request.get_json(silent=True) or {}
    if d.get("version") is not None and int(d["version"]) != ver:
        return _err("Cấu hình vừa được người khác sửa, tải lại trang", 409, code="stale")
    role, change = _role(), {}
    s1_fields = ("intro", "hours", "hotline", "wifi", "faq", "lifts", "reception", "delivery_point", "exits")
    s0_fields = s1_fields + ("name", "short", "address", "lat", "lng", "owner", "manager", "floors", "categories", "screens",
                             "idle_timeout", "warn_sec", "languages", "theme", "ads", "session")
    for k in (s0_fields if role == "S0" else s1_fields):
        if k in d:
            b[k] = d[k]
            change[k] = "updated"
    if role == "S0":
        if d.get("plan") in PLANS or d.get("plan") in PLAN_ALIASES:
            d["plan"] = PLAN_ALIASES.get(d["plan"], d["plan"])
            change["plan"] = [b.get("plan"), d["plan"]]
            b["plan"] = d["plan"]
        if isinstance(d.get("infra"), dict):
            b["infra"] = {k: bool(d["infra"].get(k)) for k in INFRA if k != "wifi"}
            change["infra"] = b["infra"]
    feats = b.setdefault("features", {})
    for k, f in (d.get("features") or {}).items():
        k = LEGACY_KEYS.get(k, k)
        if k not in CATALOG or not isinstance(f, dict):
            continue
        cur = feats.setdefault(k, {})
        if role == "S0":
            for fld in ("entitled", "locked_on"):
                if fld in f:
                    cur[fld] = bool(f[fld])
            if f.get("legal_attest"):
                cur["legal_attested_at"], cur["legal_attested_by"] = now(), g.user["username"]
        if "s1_enabled" in f:
            st = feature_state(b)[k]
            if role != "S0" and not st["entitled"]:
                return _err(f"Tính năng \"{CATALOG[k][0]}\" chưa được cấp cho toà nhà này", 403)
            cur["s1_enabled"] = bool(f["s1_enabled"])
        change.setdefault("features", {})[k] = f
    if not change:
        return _err("Không có thay đổi")
    ver = _save(slug, b, ver, change)
    return jsonify(ok=True, version=ver, features=feature_state(b))


@sb.route("/api/admin/sb/<slug>/emergency", methods=["POST"])
@require("devices.manage")
def admin_emergency(slug):
    """Bật/tắt thông báo khẩn: kiosk của toà nhà che quảng cáo, hiện nội dung khẩn (kiosk hỏi lại mỗi 15 giây)."""
    if not enabled():
        return _off()
    b, ver = building(slug)
    if not b:
        return _err("Không có toà nhà này", 404)
    d = request.get_json(silent=True) or {}
    if not _db_row(slug):
        _save(slug, b, ver, {"init": True})
    em = None
    if d.get("active"):
        title = str(d.get("title") or "").strip()[:120]
        if not title:
            return _err("Nhập tiêu đề thông báo khẩn")
        em = {"title": title, "body": str(d.get("body") or "")[:600], "started_at": now(), "by": g.user["username"]}
    ex("UPDATE sb_buildings SET emergency=? WHERE slug=?", (json.dumps(em, ensure_ascii=False) if em else "", slug))
    audit("sb.emergency", "building", slug, {"active": bool(em), "title": em["title"] if em else ""})
    return jsonify(ok=True, emergency=em)


@sb.route("/api/admin/sb/<slug>/notices", methods=["GET", "POST"])
@require("devices.manage")
def admin_notices(slug):
    if not enabled():
        return _off()
    if not building(slug)[0]:
        return _err("Không có toà nhà này", 404)
    if request.method == "GET":
        return jsonify(items=[dict(r) for r in q("SELECT * FROM sb_notices WHERE building=? ORDER BY id DESC LIMIT 100", (slug,))])
    d = request.get_json(silent=True) or {}
    title = str(d.get("title") or "").strip()[:140]
    if not title:
        return _err("Nhập tiêu đề thông báo")
    level = d.get("level") if d.get("level") in ("info", "warning") else "info"
    nid = ex("INSERT INTO sb_notices(building,title,body,level,start_at,end_at,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
             (slug, title, str(d.get("body") or "")[:800], level, _ts(d.get("start_at")), _ts(d.get("end_at")), now(), g.user["username"]))
    audit("sb.notice", "building", slug, {"title": title})
    return jsonify(ok=True, id=nid)


@sb.route("/api/admin/sb/<slug>/notices/<int:nid>", methods=["DELETE"])
@require("devices.manage")
def admin_notice_del(slug, nid):
    if not enabled():
        return _off()
    ex("UPDATE sb_notices SET end_at=? WHERE id=? AND building=?", (now(), nid, slug))
    audit("sb.notice_end", "building", slug, {"id": nid})
    return jsonify(ok=True)


@sb.route("/api/admin/sb/events", methods=["GET", "POST"])
@require("devices.manage")
def admin_events():
    """Sự kiện cho kiosk. building='*' = hiện ở mọi toà nhà (chỉ S0)."""
    if not enabled():
        return _off()
    if request.method == "GET":
        return jsonify(items=[dict(r) for r in q("SELECT * FROM sb_events WHERE active=1 ORDER BY starts_at DESC LIMIT 200")])
    d = request.get_json(silent=True) or {}
    bslug = d.get("building") or "*"
    if bslug == "*" and _role() != "S0":
        return _err("Chỉ Xanh24 (S0) đăng sự kiện cho cả mạng", 403)
    if bslug != "*" and not building(bslug)[0]:
        return _err("Không có toà nhà này", 404)
    ev = _clean_event(d)
    if not ev:
        return _err("Cần tiêu đề và thời gian bắt đầu")
    eid = ex("INSERT INTO sb_events(building,title,place,summary,url,image_url,starts_at,ends_at,active,created_at,created_by) "
             "VALUES(?,?,?,?,?,?,?,?,1,?,?)", (bslug, ev["title"], ev["place"], ev["summary"], ev["url"], ev["image_url"], ev["starts_at"],
                                               ev["ends_at"], now(), g.user["username"]))
    audit("sb.event", "building", bslug, {"title": ev["title"]})
    return jsonify(ok=True, id=eid)


@sb.route("/api/admin/sb/events/<int:eid>", methods=["DELETE"])
@require("devices.manage")
def admin_event_del(eid):
    if not enabled():
        return _off()
    ex("UPDATE sb_events SET active=0 WHERE id=?", (eid,))
    audit("sb.event_off", "event", str(eid), {})
    return jsonify(ok=True)


# ------------------------------------------------------------------ luồng giao hàng (Pilot V2, luồng B)
# Shipper không tự lên tầng: để hàng tại điểm giao nhận, kiosk báo người nhận và hiện mã chờ GH-XXXX.
# Ở thí điểm chưa có Zalo ZNS / SMS nên lễ tân / bảo vệ sảnh nhận tin ở trang quản trị và bấm trạng thái thay người nhận.
# Quá 3 phút không ai xác nhận → kiosk hiện "Đang gọi lễ tân". Chỉ lưu tối thiểu, tự xoá sau 30 ngày; kiosk không giữ dữ liệu sau phiên.
PHONE_RE = re.compile(r"^(\+?84|0)\d{8,10}$")
VISIT_STATUS = {"waiting": "Đang chờ người nhận", "escalated": "Đã chuyển lễ tân", "received": "Đã nhận hàng",
                "coming": "Người nhận đang xuống lấy", "refused": "Người nhận từ chối", "closed": "Đã đóng"}
_rate = {}


def _mask_phone(p):
    p = str(p or "")
    return p[:3] + "****" + p[-3:] if len(p) >= 8 else "****"


def _visit_public(r, t=None):
    t = now() if t is None else t
    st = r["status"]
    if st == "waiting" and t - r["created_at"] >= DELIVERY_ESCALATE_SEC:
        st = "escalated"
    return {"id": r["id"], "code": r["code"], "status": st, "status_text": VISIT_STATUS.get(st, st), "receiver": r["receiver"],
            "receiver_floor": r["receiver_floor"] or "", "phone": _mask_phone(r["phone"]), "created_at": r["created_at"],
            "escalate_at": r["created_at"] + DELIVERY_ESCALATE_SEC, "note": r["note"] or ""}


def _notify_host(slug, visit):
    """Chỗ nối kênh báo tin (Zalo ZNS / SMS / app). Chưa có kênh: chỉ ghi log, lễ tân xử lý ở trang quản trị."""
    print(f"  (sb: giao hàng {visit['code']} cho {visit['receiver']} tại {slug}, chờ lễ tân xác nhận)")


_DIAG = {}


@sb.route("/api/public/sb/<slug>/diag", methods=["POST"])
def public_diag(slug):
    """Trang kiosk (app cũ chưa có cầu nối ghi nhật ký) gửi dòng chẩn đoán: quảng cáo không phát được, tệp chưa có trên máy.
    Không chữ ký nên chỉ nhận cho màn đang hoạt động thuộc đúng toà nhà, tối đa 30 dòng/giờ/màn, ghi vào nhật ký màn (dv_logs)."""
    d = request.get_json(silent=True) or {}
    code = str(d.get("device") or "").upper()
    typ = re.sub(r"[^a-z_]", "", str(d.get("type") or ""))[:30]
    if not SLUG_RE.match(slug) or not re.fullmatch(r"[A-Z0-9-]{2,20}", code) or not typ:
        return _err("Dữ liệu không hợp lệ", 400)
    if screen_building(code) != slug:
        return _err("Màn không thuộc toà nhà này", 404)
    try:
        dv = q("SELECT uid FROM dv_devices WHERE device_code=? AND status='active'", (code,), one=True)
    except Exception:
        dv = None
    if not dv:
        return _err("Màn chưa ghép nối app", 404)
    h = int(time.time() // 3600)
    k = (code, h)
    if _DIAG.get(k, 0) >= 30:
        return jsonify(ok=False, limited=True), 429
    _DIAG[k] = _DIAG.get(k, 0) + 1
    if len(_DIAG) > 500:
        _DIAG.clear()
    ex("INSERT INTO dv_logs(device_uid,level,type,message,data,at) VALUES(?,?,?,?,?,?)",
       (dv["uid"], "warn", f"page.{typ}", str(d.get("message") or "")[:300], "{}", now()))
    return jsonify(ok=True)


@sb.route("/api/public/sb/<slug>/delivery", methods=["POST"])
def public_delivery(slug):
    if not SLUG_RE.match(slug):
        return _err("Mã toà nhà không hợp lệ", 404)
    b, _ = building(slug)
    if not b:
        return _err("Không có toà nhà này", 404)
    if not feature_state(b)["delivery"]["on"]:
        return _err("Toà nhà chưa bật luồng giao hàng", 403, code="feature_off")
    if not enabled():
        return _off()
    d = request.get_json(silent=True) or {}
    errs = {}
    receiver = re.sub(r"\s+", " ", str(d.get("receiver") or "")).strip()[:120]
    name = re.sub(r"\s+", " ", str(d.get("shipper_name") or "")).strip()[:60]
    phone = re.sub(r"[\s.\-()]", "", str(d.get("phone") or ""))[:16]
    order = str(d.get("order_code") or "").strip()[:40]
    if len(receiver) < 2:
        errs["receiver"] = "Chọn hoặc nhập đơn vị nhận"
    if len(name) < 2:
        errs["shipper_name"] = "Nhập tên người giao"
    if not PHONE_RE.match(phone):
        errs["phone"] = "Số điện thoại chưa đúng"
    if len(order) < 2:
        errs["order_code"] = "Nhập mã đơn"
    if errs:
        return _err("Thiếu hoặc sai thông tin", 400, fields=errs)
    t = now()
    win = _rate.setdefault(slug, [])
    win[:] = [x for x in win if t - x < 60]
    if len(win) >= 30:
        return _err("Kiosk đang bận, thử lại sau ít phút", 429)
    win.append(t)
    floor = ""
    for f in b.get("floors") or []:
        if any(_norm(u.get("name")) == _norm(receiver) for u in f.get("units") or []):
            floor = f["id"]
            break
    code = "GH-" + "".join(__import__("secrets").choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(4))
    token = __import__("secrets").token_urlsafe(16)
    screen = (str(d.get("screen") or "").strip().upper()[:20])
    mode = "Giao lên tầng (chờ người nhận đồng ý)" if d.get("mode") == "up" else "Gửi tại lễ tân"
    try:
        ex("DELETE FROM sb_visits WHERE created_at < ?", (t - VISIT_RETENTION_DAYS * 86400,))
    except Exception:
        pass
    vid = ex("INSERT INTO sb_visits(building,kind,code,token,screen,receiver,receiver_floor,shipper_name,phone,order_code,status,note,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (slug, "delivery", code, token, screen if CODE_RE.match(screen) else "", receiver, floor,
                                                      name, phone, order, "waiting", mode, t, t))
    r = q("SELECT * FROM sb_visits WHERE id=?", (vid,), one=True)
    v = _visit_public(r, t)
    _notify_host(slug, v)
    return jsonify(ok=True, token=token, visit=v, delivery_point=b.get("delivery_point") or "", reception=b.get("reception") or {})


@sb.route("/api/public/sb/<slug>/delivery/<int:vid>")
def public_delivery_status(slug, vid):
    if not enabled():
        return _off()
    tok = request.args.get("t") or ""
    r = q("SELECT * FROM sb_visits WHERE id=? AND building=?", (vid, slug), one=True)
    if not r or not tok or not __import__("hmac").compare_digest(r["token"], tok):
        return _err("Không tìm thấy", 404)
    resp = jsonify(ok=True, visit=_visit_public(r))
    resp.headers["Cache-Control"] = "no-store"
    return resp


@sb.route("/api/admin/sb/<slug>/deliveries")
@require("devices.manage")
def admin_deliveries(slug):
    if not enabled():
        return _off()
    t = now()
    rows = q("SELECT * FROM sb_visits WHERE building=? AND created_at>? ORDER BY id DESC LIMIT 200", (slug, t - 86400 * 2))
    items = []
    for r in rows:
        v = _visit_public(r, t)
        v.update(shipper_name=r["shipper_name"], phone=r["phone"], order_code=r["order_code"], updated_by=r["updated_by"] or "")
        items.append(v)
    return jsonify(ok=True, items=items, statuses=VISIT_STATUS)


@sb.route("/api/admin/sb/<slug>/checkins")
@require("devices.manage")
def admin_checkins(slug):
    """Khách đã check-in bằng tài khoản Xanh24 (quét QR với Mai) trong 2 ngày qua, cho BQL / lễ tân."""
    import x24_checkin
    items = x24_checkin.admin_list(slug)
    if items is None:
        return _err("Máy chủ chưa bật check-in (XANH24_CHECKIN=1)", 503, code="checkin_disabled")
    return jsonify(ok=True, items=items)


@sb.route("/api/admin/sb/<slug>/deliveries/<int:vid>", methods=["POST"])
@require("devices.manage")
def admin_delivery_set(slug, vid):
    if not enabled():
        return _off()
    d = request.get_json(silent=True) or {}
    st = d.get("status")
    if st not in ("received", "coming", "refused", "closed"):
        return _err("Trạng thái không hợp lệ")
    r = q("SELECT id FROM sb_visits WHERE id=? AND building=?", (vid, slug), one=True)
    if not r:
        return _err("Không tìm thấy", 404)
    ex("UPDATE sb_visits SET status=?, note=COALESCE(NULLIF(?, ''), note), updated_at=?, updated_by=? WHERE id=?",
       (st, str(d.get("note") or "")[:200], now(), g.user["username"], vid))
    audit("sb.delivery", "building", slug, {"id": vid, "status": st})
    return jsonify(ok=True)


def unit_slug(name):
    """Mã ngắn của đơn vị cho link QR (QR giới hạn độ dài): tên bỏ dấu, nối bằng '-', tối đa 48 ký tự."""
    return _norm(name).replace(" ", "-")[:48]


@sb.route("/api/public/sb/<slug>/route-qr")
def public_route_qr(slug):
    """QR mở đường đi tới một đơn vị trên điện thoại (trang kiosk ở chế độ điện thoại, không màn chờ)."""
    if not SLUG_RE.match(slug):
        return _err("Mã toà nhà không hợp lệ", 404)
    b, _ = building(slug)
    name = str(request.args.get("u") or "").strip()[:120]
    if not b or not any(_norm(u.get("name")) == _norm(name) for f in b.get("floors") or [] for u in f.get("units") or []):
        return _err("Không có đơn vị này", 404)
    url = f"{_public_base()}/sb/kiosk/?b={slug}&u={unit_slug(name)}"
    try:
        import go_qr
        rows = go_qr.encode(url)
    except Exception:
        rows = None
    resp = jsonify(ok=True, url=url, qr=rows)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp
