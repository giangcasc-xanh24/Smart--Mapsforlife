"""Xanh24 Go! Kiosk — API thiết bị v1 (giai đoạn 1: ghép nối, danh tính, heartbeat, cấu hình, nhật ký).

Danh tính màn hình
- App tạo cặp khoá EC P-256 trong Android Keystore (khoá bí mật không rời máy) và gửi khoá công khai khi xin ghép nối.
- Màn hình hiện mã 6 số; admin nhập mã ở /admin → Đội màn hình, chọn màn (bảng devices) và loại LCD/LED.
- Từ đó mọi yêu cầu của app được ký ECDSA (SHA-256) trên chuỗi chuẩn hoá:
      METHOD \n PATH \n TIMESTAMP \n NONCE \n SHA256_HEX(BODY)
  gửi kèm header X-Device-Id, X-Timestamp, X-Nonce, X-Signature (base64 DER).
  Máy chủ chỉ lưu khoá công khai: lộ CSDL cũng không giả được màn hình.
- Chống gửi lại: lệch giờ tối đa 5 phút, nonce chỉ dùng một lần (bảng dv_nonces).
- Thu hồi: admin bấm "Thu hồi", mọi yêu cầu sau đó trả 401 code=revoked, app quay về màn ghép nối.

Bật/tắt: bảng dv_* chỉ được tạo khi biến môi trường XANH24_DEVICE_V1=1. Khi chưa bật, các API trả 503,
để merge code không tự động động vào CSDL thật. Bản SQL tương ứng: server/migrations_main/0001_device_v1.sql.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import time

from flask import Blueprint, g, jsonify, request

from auth import audit, has_perm, login_failed, login_throttled, require
from db import connect, ex, now, q, row2dict
import device_power as device_power_mod

device_v1 = Blueprint("device_v1", __name__)

PROFILES = ("lcd", "led", "sb")
# Hai ứng dụng riêng, cùng khoá ký: LCD cảm ứng (bản đồ + quảng cáo) và LED/Android box (chỉ phát quảng cáo)
# + Xanh24 Go! SB: kiosk cảm ứng cho toà nhà văn phòng (Smart Building, server/sb.py)
APPS = {"go-kiosk": "Xanh24 Go! Kiosk", "go-kiosk-led": "Xanh24 Go! Kiosk LED", "go-sb": "Xanh24 Go! SB", "go-mai": "Xanh24 Go! Cho ông bà", "go-app": "Xanh24 Go!"}
# go-mai (server/mai_app.py) chỉ dùng chung kho bản phát hành; gắn máy bằng QR của con cháu, không nằm trong Đội màn hình
# App cho người dùng, tải công khai ở /tien-ich (Giang 25/12/2026). App màn hình chỉ nằm ở /download sau mã PIN.
# go-app: app cho mọi người (android/go), mở xanh24.com như một ứng dụng.
PUBLIC_APPS = {"go-app": "xanh24-go", "go-mai": "mai-cho-ong-ba"}
GITHUB_PATH = r"giangcasc-xanh24/Smart--Mapsforlife/releases/download/[A-Za-z0-9._-]{1,60}/[A-Za-z0-9._-]{1,80}\.apk"
APP_PROFILE = {"go-kiosk": "lcd", "go-kiosk-led": "led", "go-sb": "sb"}
PAIR_TTL = 600          # mã ghép nối sống 10 phút
CLOCK_SKEW = 300        # lệch giờ tối đa giữa máy và máy chủ
ONLINE_SEC = 150        # heartbeat mỗi 60 giây → quá 150 giây coi là mất kết nối
HEARTBEAT_SEC = 60
PIN_ITER = 60000        # PBKDF2-HMAC-SHA256 cho PIN menu kỹ thuật (app kiểm tra được khi mất mạng)
MAX_BODY = 64 * 1024
SHOT_MAX_BODY = 600 * 1024  # ảnh chụp màn hình (JPEG ≤ 400 KB, base64)
SHOT_PATHS = ("/api/device/v1/shot", "/api/device/v1/live")
PLAYLIST_AHEAD = 24 * 3600   # gửi trước lịch 24 giờ tới để màn hình phát được khi mất mạng
PLAYS_MAX_AGE = 7 * 86400    # nhật ký phát giữ trên máy tối đa 7 ngày khi mất mạng
GO_PLAY_RE = re.compile(r"/go/play/(\d+)(?:[/?#]|$)")

# Cổng Partner (go_routes) gắn hàm này để lượt phát có chữ ký được ghi vào báo cáo chiến dịch:
#   sink(campaign_id, device_code, event_id, started_at_unix, duration_ms) -> None
go_play_sink = None

DV_SCHEMA = """
CREATE TABLE IF NOT EXISTS dv_pairings(
  pair_id TEXT PRIMARY KEY,
  code TEXT NOT NULL,
  public_key TEXT NOT NULL,
  info TEXT DEFAULT '{}',
  ip TEXT DEFAULT '',
  status TEXT DEFAULT 'pending',
  device_uid TEXT,
  created_at INTEGER, expires_at INTEGER
);
CREATE INDEX IF NOT EXISTS dv_pairings_code ON dv_pairings(code, status);
CREATE TABLE IF NOT EXISTS dv_devices(
  uid TEXT PRIMARY KEY,
  device_code TEXT NOT NULL,
  profile TEXT NOT NULL DEFAULT 'lcd',
  public_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  pin_salt TEXT DEFAULT '', pin_hash TEXT DEFAULT '',
  info TEXT DEFAULT '{}',
  metrics TEXT DEFAULT '{}',
  last_seen INTEGER, last_ip TEXT DEFAULT '',
  channel TEXT NOT NULL DEFAULT 'stable',
  paired_at INTEGER, paired_by TEXT DEFAULT '',
  revoked_at INTEGER, revoked_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS dv_devices_code ON dv_devices(device_code, status);
CREATE TABLE IF NOT EXISTS dv_nonces(
  device_uid TEXT NOT NULL,
  nonce TEXT NOT NULL,
  at INTEGER NOT NULL,
  PRIMARY KEY(device_uid, nonce)
);
CREATE TABLE IF NOT EXISTS dv_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_uid TEXT NOT NULL,
  level TEXT DEFAULT 'info',
  type TEXT NOT NULL,
  message TEXT DEFAULT '',
  data TEXT DEFAULT '{}',
  at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS dv_logs_dev ON dv_logs(device_uid, at);
CREATE TABLE IF NOT EXISTS dv_releases(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  app TEXT NOT NULL DEFAULT 'go-kiosk',
  channel TEXT NOT NULL DEFAULT 'pilot',
  version_code INTEGER NOT NULL,
  version_name TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  signer_sha256 TEXT DEFAULT '',
  size INTEGER DEFAULT 0,
  storage TEXT NOT NULL,
  path TEXT NOT NULL,
  notes TEXT DEFAULT '',
  active INTEGER DEFAULT 1,
  created_at INTEGER, created_by TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS dv_releases_ver ON dv_releases(app, version_code);
CREATE TABLE IF NOT EXISTS dv_plays(
  device_uid TEXT NOT NULL,
  event_id TEXT NOT NULL,
  device_code TEXT NOT NULL,
  ad_id INTEGER,
  campaign_id INTEGER,
  started_at INTEGER NOT NULL,
  duration_ms INTEGER DEFAULT 0,
  offline INTEGER DEFAULT 0,
  received_at INTEGER NOT NULL,
  PRIMARY KEY(device_uid, event_id)
);
CREATE INDEX IF NOT EXISTS dv_plays_ad ON dv_plays(ad_id, started_at);
CREATE INDEX IF NOT EXISTS dv_plays_dev ON dv_plays(device_code, started_at)
"""


def enabled():
    return os.environ.get("XANH24_DEVICE_V1", "").strip() == "1"


def init_device_v1(log=print):
    """Tạo bảng dv_* nếu đã bật cờ. Chạy lặp lại an toàn."""
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in DV_SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (thiết bị v1: đã bật, bảng dv_* sẵn sàng)")
    return True


# ------------------------------------------------------------------ tiện ích
def _err(msg, status=400, **kw):
    return jsonify(error=msg, **kw), status


def _off():
    return _err("API thiết bị v1 chưa được bật trên máy chủ", 503, code="disabled")


def _ip():
    return (request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip())[:60]


def _json():
    limit = SHOT_MAX_BODY if request.path in SHOT_PATHS else MAX_BODY
    if request.content_length and request.content_length > limit:
        return None
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def _txt(v, n):
    return str(v if v is not None else "")[:n]


def _num(v, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or f < lo or f > hi:
        return None
    return f


def _load_pub(b64):
    """Khoá công khai EC P-256 dạng SubjectPublicKeyInfo DER (base64), đúng như Android Keystore xuất ra."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_der_public_key
    try:
        raw = base64.b64decode(b64, validate=True)
        key = load_der_public_key(raw)
    except Exception:
        return None
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != "secp256r1":
        return None
    return key


def canonical(method, path, ts, nonce, body_bytes):
    return "\n".join([method.upper(), path, str(ts), nonce, hashlib.sha256(body_bytes or b"").hexdigest()]).encode()


def _verify(pub_b64, message, sig_b64):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    key = _load_pub(pub_b64)
    if key is None:
        return False
    try:
        key.verify(base64.b64decode(sig_b64, validate=True), message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def _use_nonce(uid, nonce, t):
    if t % 20 == 0:  # dọn nonce cũ thỉnh thoảng
        ex("DELETE FROM dv_nonces WHERE at<?", (t - 2 * CLOCK_SKEW,))
    if q("SELECT 1 FROM dv_nonces WHERE device_uid=? AND nonce=?", (uid, nonce), one=True):
        return False
    try:
        ex("INSERT INTO dv_nonces(device_uid,nonce,at) VALUES(?,?,?)", (uid, nonce, t))
    except Exception:
        return False  # hai yêu cầu cùng nonce chạy song song
    return True


def _check_signed(pub_b64, uid):
    """Kiểm chữ ký của yêu cầu hiện tại. Trả None nếu hợp lệ, hoặc (thông báo, mã lỗi)."""
    ts, nonce, sig = request.headers.get("X-Timestamp", ""), request.headers.get("X-Nonce", ""), request.headers.get("X-Signature", "")
    if not ts.isdigit() or not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce) or not sig:
        return "Thiếu chữ ký", "unsigned"
    t = now()
    if abs(t - int(ts)) > CLOCK_SKEW:
        return "Đồng hồ thiết bị lệch quá 5 phút", "clock"
    # Ảnh chụp màn hình (base64) lớn hơn các yêu cầu khác: trước đây giới hạn chung 64 KB làm mọi ảnh có nội dung
    # (ảnh quảng cáo nhiều chi tiết, > ~48 KB JPEG) bị từ chối 401, app bỏ ảnh → chỉ còn ảnh tối/đơn giản được lưu.
    limit = SHOT_MAX_BODY if request.path in SHOT_PATHS else MAX_BODY
    if request.content_length and request.content_length > limit:
        return "Yêu cầu quá lớn", "too_large"
    msg = canonical(request.method, request.path, ts, nonce, request.get_data(cache=True))
    if not _verify(pub_b64, msg, sig):
        return "Chữ ký không hợp lệ", "bad_signature"
    if not _use_nonce(uid, nonce, t):
        return "Yêu cầu đã được gửi trước đó", "replay"
    return None


def signed_device(fn):
    """Decorator: yêu cầu phải đến từ một màn hình đã ghép nối, còn hiệu lực, chữ ký đúng."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not enabled():
            return _off()
        uid = request.headers.get("X-Device-Id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", uid):
            return _err("Thiếu mã thiết bị", 401, code="unknown")
        d = q("SELECT * FROM dv_devices WHERE uid=?", (uid,), one=True)
        if not d:
            return _err("Thiết bị chưa ghép nối", 401, code="unknown")
        bad = _check_signed(d["public_key"], uid)
        if bad:
            return _err(bad[0], 401, code=bad[1])
        if d["status"] != "active":  # kiểm sau chữ ký để không lộ trạng thái cho người lạ
            return _err("Thiết bị đã bị thu hồi", 401, code="revoked")
        g.dv = d
        return fn(*a, **kw)
    return wrapper


def pin_hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), PIN_ITER).hex()


def _device_row(code):
    return q("SELECT * FROM devices WHERE code=?", (code,), one=True)


def _config(dv):
    dev = _device_row(dv["device_code"])
    base = (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/"))
    cfg = {
        "device_uid": dv["uid"], "device_code": dv["device_code"], "profile": dv["profile"],
        "name": dev["name"] if dev else dv["device_code"],
        # KHÔNG đưa giờ máy chủ hay giá trị đổi theo từng lần gọi vào đây: app so sánh cấu hình mỗi heartbeat,
        # khác là dựng lại WebView → trang kiosk tải lại mỗi phút, chớp đen (giờ máy chủ đã có ở ngoài, trong phản hồi heartbeat).
        "heartbeat_sec": HEARTBEAT_SEC,
        "pin": {"algo": "pbkdf2-sha256", "iter": PIN_ITER, "salt": dv["pin_salt"], "hash": dv["pin_hash"]} if dv["pin_hash"] else None,
        "allowed_hosts": [h for h in (os.environ.get("XANH24_KIOSK_HOSTS", "www.xanh24.com,xanh24.com").split(",")) if h.strip()],
    }
    # Lời mời đặt quảng cáo: QR trên màn mở cổng Partner, chọn sẵn đúng màn này (src=qr để đo nguồn khách)
    site = base or "https://www.xanh24.com"
    cfg["partner_url"] = f"{site}/partner/?screen={dv['device_code']}&src=qr"
    try:
        import go_qr
        cfg["partner_qr"] = go_qr.encode(cfg["partner_url"])
    except Exception:
        cfg["partner_qr"] = None
    if dv["profile"] == "led":
        cfg["display"] = device_display(dev)
    # Hẹn giờ bật/tắt màn (server/device_power.py); chỉ gửi khi đã đặt, để màn chưa đặt lịch không bị đổi cấu hình
    pw = device_power(dev)
    if pw:
        cfg["power"] = pw
    if dv["profile"] == "lcd":
        cfg["kiosk_url"] = f"{base}/?device={dv['device_code']}&mode=kiosk" if base else f"/?device={dv['device_code']}&mode=kiosk"
        cfg["idle_timeout"] = (dev["idle_timeout"] if dev and dev["idle_timeout"] else None)
    if dv["profile"] == "sb":
        # Kiosk toà nhà: trang /sb/kiosk/ của đúng toà nhà; QR đặt quảng cáo chọn sẵn toà nhà + màn này
        import sb
        slug, scr = sb.screen_info(dv["device_code"])
        cfg["building"] = slug
        cfg["orientation"] = (scr or {}).get("orientation") or (dev["orientation"] if dev and dev["orientation"] in ("portrait", "landscape") else "portrait")
        cfg["rotation"] = 270 if (scr or {}).get("rotation") == 270 else 90
        path = f"/sb/kiosk/?b={slug or ''}&device={dv['device_code']}&o={cfg['orientation']}"
        cfg["kiosk_url"] = f"{base}{path}"
        if slug:
            cfg["partner_url"] = f"{site}/partner/?building={slug}&screen={dv['device_code']}&src=sb"
            try:
                import go_qr
                cfg["partner_qr"] = go_qr.encode(cfg["partner_url"])
            except Exception:
                pass
    try:
        import screen_shots
        cfg["shot_interval_sec"] = screen_shots.interval_sec()
        cfg["proof_every_sec"] = screen_shots.proof_every_sec()
    except Exception:
        cfg["shot_interval_sec"] = 0
    if dev and dev["lat"] is not None:
        cfg["location"] = {"lat": dev["lat"], "lng": dev["lng"], "mode": dev["location_mode"] or "auto"}
    return cfg


# ------------------------------------------------------------------ ghép nối (phía màn hình)
@device_v1.route("/api/device/v1/pair/start", methods=["POST"])
def pair_start():
    if not enabled():
        return _off()
    key = f"dvpair|{_ip()}"
    wait = login_throttled(key)
    if wait:
        return _err(f"Thử lại sau {wait} giây", 429)
    d = _json()
    if d is None:
        return _err("Yêu cầu quá lớn", 413)
    pub = _txt(d.get("public_key"), 400)
    if _load_pub(pub) is None:
        login_failed(key)
        return _err("Khoá công khai không hợp lệ (cần EC P-256, DER, base64)")
    info = {k: _txt(d.get(k), 80) for k in ("model", "manufacturer", "android", "app_version", "screen", "profile_hint", "app", "abi")}
    try:
        info["version_code"] = int(d.get("version_code") or 0)
    except (TypeError, ValueError):
        info["version_code"] = 0
    t = now()
    ex("DELETE FROM dv_pairings WHERE expires_at<?", (t - 86400,))
    # Mỗi IP tối đa 20 mã đang chờ trong 10 phút: chặn spam mã ghép nối
    n = q("SELECT COUNT(*) AS n FROM dv_pairings WHERE ip=? AND status='pending' AND expires_at>?", (_ip(), t), one=True)
    if n and n["n"] >= 20:
        login_failed(key)
        return _err("Quá nhiều yêu cầu ghép nối", 429)
    for _ in range(20):
        code = f"{secrets.randbelow(1_000_000):06d}"
        if not q("SELECT 1 FROM dv_pairings WHERE code=? AND status='pending' AND expires_at>?", (code, t), one=True):
            break
    else:
        return _err("Máy chủ bận, thử lại", 503)
    pair_id = secrets.token_urlsafe(24)
    ex("INSERT INTO dv_pairings(pair_id,code,public_key,info,ip,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?)",
       (pair_id, code, pub, json.dumps(info, ensure_ascii=False), _ip(), "pending", t, t + PAIR_TTL))
    return jsonify(pair_id=pair_id, code=code, expires_at=t + PAIR_TTL, poll_sec=5, server_time=t)


@device_v1.route("/api/device/v1/pair/status", methods=["POST"])
def pair_status():
    """App hỏi đã được ghép chưa. Ký bằng khoá của chính lần xin ghép (X-Device-Id = pair_id)."""
    if not enabled():
        return _off()
    pid = request.headers.get("X-Device-Id", "")
    p = q("SELECT * FROM dv_pairings WHERE pair_id=?", (pid,), one=True) if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", pid) else None
    if not p:
        return _err("Không tìm thấy yêu cầu ghép nối", 404, code="unknown")
    bad = _check_signed(p["public_key"], "pair:" + pid)
    if bad:
        return _err(bad[0], 401, code=bad[1])
    if p["status"] == "claimed" and p["device_uid"]:
        dv = q("SELECT * FROM dv_devices WHERE uid=?", (p["device_uid"],), one=True)
        if dv and dv["status"] == "active":
            return jsonify(status="claimed", device_uid=dv["uid"], config=_config(dv))
        return jsonify(status="revoked")
    if p["expires_at"] < now():
        return jsonify(status="expired")
    return jsonify(status="pending", code=p["code"], expires_at=p["expires_at"])


# ------------------------------------------------------------------ màn hình đã ghép nối
@device_v1.route("/api/device/v1/config", methods=["POST"])
@signed_device
def device_config():
    return jsonify(config=_config(g.dv))


@device_v1.route("/api/device/v1/heartbeat", methods=["POST"])
@signed_device
def device_heartbeat():
    d = _json() or {}
    dv = g.dv
    t = now()
    m = {"app_version": _txt(d.get("app_version"), 30), "android": _txt(d.get("android"), 20), "model": _txt(d.get("model"), 80),
         "net": _txt(d.get("net"), 20), "screen": _txt(d.get("screen"), 20), "now_playing": _txt(d.get("now_playing"), 120)}
    for k, hi in (("version_code", 1e9), ("uptime_s", 1e9), ("app_uptime_s", 1e9), ("ram_free_mb", 1e6), ("ram_total_mb", 1e6),
                  ("storage_free_mb", 1e8), ("storage_total_mb", 1e8), ("signal", 100), ("plays_pending", 1e6)):
        v = _num(d.get(k), -200, hi)
        if v is not None:
            m[k] = int(v)
    m["device_owner"] = bool(d.get("device_owner"))
    m["lock_task"] = bool(d.get("lock_task"))
    m["live"] = bool(d.get("live"))  # app biết gửi ảnh xem trực tiếp (server/live_view.py)
    pw = device_power_mod.clean_report(d.get("power"))
    if pw:
        m["power"] = pw  # lịch hẹn giờ máy đang áp dụng + đang bật/ngủ
    ex("UPDATE dv_devices SET last_seen=?, last_ip=?, metrics=? WHERE uid=?", (t, _ip(), json.dumps(m, ensure_ascii=False), dv["uid"]))
    # Giữ trang /admin cũ và cổng Go! hiển thị đúng trạng thái trực tuyến
    ex("UPDATE devices SET last_seen=?, last_ip=?, user_agent=?, screen=? WHERE code=?",
       (t, _ip(), f"Xanh24GoKiosk/{m['app_version']} ({m['model']}; Android {m['android']})"[:300], m["screen"], dv["device_code"]))
    loc = d.get("location") if dv["profile"] in ("lcd", "sb") else None
    if isinstance(loc, dict):
        lat, lng, acc = _num(loc.get("lat"), -90, 90), _num(loc.get("lng"), -180, 180), _num(loc.get("acc"), 0, 1e6)
        if lat is not None and lng is not None:
            ex("UPDATE devices SET gps_lat=?, gps_lng=?, gps_acc=?, gps_src=?, gps_at=? WHERE code=?",
               (lat, lng, acc if acc is not None else 9999, _txt(loc.get("src"), 20), t, dv["device_code"]))
    import screen_shots
    import screen_watch
    screen_watch.sweep()  # màn khác mất kết nối? (tối đa 1 lần/phút)
    import live_view
    commands = screen_shots.take_command(dv["uid"])
    live = live_view.on_heartbeat(dict(dv), m["live"], commands)
    return jsonify(ok=True, server_time=t, config=_config(dv), commands=commands, live=live)


@device_v1.route("/api/device/v1/shot", methods=["POST"])
@signed_device
def device_shot():
    """Ảnh chụp màn hình (bằng chứng phát) do app gửi lên."""
    import screen_shots
    return screen_shots.device_shot()


@device_v1.route("/api/device/v1/live", methods=["POST"])
@signed_device
def device_live():
    """Ảnh nhỏ cho trang "Xem trực tiếp", chỉ gửi khi có người đang xem."""
    import live_view
    return live_view.device_live()


@device_v1.route("/api/device/v1/logs", methods=["POST"])
@signed_device
def device_logs():
    d = _json() or {}
    items = d.get("items") if isinstance(d.get("items"), list) else []
    t = now()
    n = 0
    for it in items[:50]:
        if not isinstance(it, dict):
            continue
        typ = _txt(it.get("type"), 40)
        if not re.fullmatch(r"[a-z0-9_.]{2,40}", typ):
            continue
        lvl = it.get("level") if it.get("level") in ("info", "warn", "error", "security") else "info"
        at = _num(it.get("at"), t - 7 * 86400, t + CLOCK_SKEW)
        ex("INSERT INTO dv_logs(device_uid,level,type,message,data,at) VALUES(?,?,?,?,?,?)",
           (g.dv["uid"], lvl, typ, _txt(it.get("message"), 500), json.dumps(it.get("data") or {}, ensure_ascii=False)[:2000], int(at or t)))
        n += 1
    return jsonify(ok=True, stored=n)


# ------------------------------------------------------------------ danh sách phát & nhật ký phát có chữ ký (giai đoạn 2)
def _abs_url(u, base):
    u = (u or "").strip()
    if not u or re.match(r"^https?://", u, re.I):
        return u
    if u.startswith("//"):
        return "https:" + u
    return (base or "") + (u if u.startswith("/") else "/" + u)


def _with_query(u, **kw):
    sep = "&" if "?" in u else "?"
    return u + sep + "&".join(f"{k}={v}" for k, v in kw.items())


def ad_sound(media_type, html):
    """Video quảng cáo có phát tiếng không. Tuỳ chọn lưu dạng JSON {"sound": false} trong cột html
    (cột này chỉ dùng cho loại HTML), mặc định có tiếng."""
    if media_type != "video" or not html:
        return True
    try:
        o = json.loads(html)
        return not (isinstance(o, dict) and o.get("sound") is False)
    except Exception:
        return True


# Quảng cáo HTML viết sẵn (ad-hero, ad-g1…) chỉ là đoạn <div>, kiểu chữ/nền nằm ở trang kiosk.
# Trình phát gốc trên app (màn LED) nạp đoạn này vào WebView trống → chữ đen trên nền đen = màn đen.
# Bọc thành trang đầy đủ kèm kiểu dáng. Cỡ chữ theo vw (khung LED có thể rất nhỏ); khai báo kép để
# WebView cũ (không hiểu clamp) vẫn có cỡ chữ hợp lý.
AD_CSS = (
    '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    "<style>html,body{margin:0;height:100%;background:#0D2554;color:#fff;"
    'font-family:Inter,"Be Vietnam Pro",Roboto,system-ui,sans-serif;overflow:hidden}'
    ".ad-hero{position:absolute;top:0;right:0;bottom:0;left:0;display:flex;flex-direction:column;justify-content:center;padding:0 8vw;color:#fff}"
    ".ad-hero h1{font-size:4.6vw;font-size:clamp(14px,4.6vw,4.4rem);line-height:1.08;margin:.3em 0;font-weight:800}"
    ".ad-hero p{font-size:1.8vw;font-size:clamp(10px,1.8vw,1.5rem);max-width:60vw;opacity:.9;line-height:1.5;margin:0}"
    ".ad-kicker{display:inline-block;align-self:flex-start;padding:.5em 1em;border-radius:999px;background:rgba(255,255,255,.16);"
    "font-weight:700;letter-spacing:.06em;text-transform:uppercase;font-size:1.2vw;font-size:clamp(9px,1.2vw,.9rem)}"
    ".ad-g1{background:radial-gradient(circle at 85% 20%,rgba(34,201,138,.55),transparent 45%),"
    "radial-gradient(circle at 10% 90%,rgba(31,163,184,.5),transparent 45%),linear-gradient(135deg,#14346F,#0D2554)}"
    ".ad-g2{background:radial-gradient(circle at 80% 80%,rgba(42,98,184,.7),transparent 45%),linear-gradient(135deg,#0E6B58,#14346F)}"
    ".ad-g3{background:radial-gradient(circle at 20% 20%,rgba(255,255,255,.12),transparent 45%),linear-gradient(135deg,#1E4FA0,#17A673)}"
    "@media (max-height:320px){.ad-hero h1{font-size:9vh}.ad-hero p{font-size:5vh;max-width:none}.ad-kicker{display:none}}"
    "</style>"
)


def ad_document(html):
    """Đoạn HTML quảng cáo → trang đầy đủ có kiểu dáng (giữ nguyên nếu đã là trang hoàn chỉnh)."""
    h = html or ""
    low = h[:2000].lower()
    if "<html" in low or "<body" in low:
        return h
    return f"<!doctype html><html><head>{AD_CSS}</head><body>{h}</body></html>"


# Khung hình màn LED: bộ điều khiển LED (Novastar, Colorlight…) chỉ lấy một vùng của tín hiệu HDMI.
# Lưu ở devices.config.display; app LED chỉ vẽ quảng cáo trong vùng này.
FITS = ("contain", "cover", "stretch")


def clean_display(raw):
    """Kiểm tra cấu hình khung hình; trả về dict sạch, hoặc chuỗi lỗi."""
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict):
        return "Cấu hình khung hình không hợp lệ"

    def num(k, lo, hi):
        v = raw.get(k)
        if v in (None, ""):
            return None
        try:
            v = int(round(float(v)))
        except (TypeError, ValueError):
            raise ValueError(k)
        if not lo <= v <= hi:
            raise ValueError(k)
        return v

    try:
        out = {}
        bw, bh = num("base_w", 64, 8192), num("base_h", 64, 8192)
        x, y, w, h = num("x", 0, 8191), num("y", 0, 8191), num("w", 8, 8192), num("h", 8, 8192)
    except ValueError as e:
        return f"Giá trị {e.args[0]} không hợp lệ"
    if (w is None) != (h is None):
        return "Nhập đủ cả rộng và cao của vùng LED"
    if w is not None:
        if not (bw and bh):
            return "Nhập độ phân giải tín hiệu HDMI (rộng × cao)"
        x, y = x or 0, y or 0
        if x + w > bw or y + h > bh:
            return f"Vùng LED ({x}+{w} × {y}+{h}) vượt ra ngoài khung {bw}×{bh}"
        out.update(base_w=bw, base_h=bh, x=x, y=y, w=w, h=h)
    fit = raw.get("fit") or "contain"
    if fit not in FITS:
        return "Cách co giãn không hợp lệ"
    rot = raw.get("rotate") or 0
    try:
        rot = int(rot)
    except (TypeError, ValueError):
        rot = -1
    if rot not in (0, 90, 180, 270):
        return "Góc xoay chỉ được 0, 90, 180 hoặc 270"
    out.update(fit=fit, rotate=rot, qr=bool(raw.get("qr", True)), test=bool(raw.get("test", False)))
    return out


def device_power(dev):
    try:
        conf = json.loads((dev["config"] if dev else None) or "{}") or {}
    except Exception:
        return {}
    return device_power_mod.from_config(conf)


def save_power(code, power):
    dev = _device_row(code)
    try:
        conf = json.loads((dev["config"] if dev else None) or "{}") or {}
    except Exception:
        conf = {}
    if power:
        conf["power"] = power
    else:
        conf.pop("power", None)
    ex("UPDATE devices SET config=? WHERE code=?", (json.dumps(conf, ensure_ascii=False), code))


@device_v1.route("/api/device/v1/power", methods=["POST"])
@signed_device
def device_power_push():
    """Kỹ thuật viên đổi lịch hẹn giờ ngay trên máy (Menu kỹ thuật): lưu nếu mới hơn bản trên máy chủ (rev lớn hơn)."""
    d = _json() or {}
    p = device_power_mod.clean_power(d.get("power"))
    if isinstance(p, str):
        return _err(p)
    code = g.dv["device_code"]
    cur = device_power(_device_row(code))
    rev = int(p.get("rev") or 0) if p else int(d.get("rev") or 0)
    if rev <= int(cur.get("rev") or 0):
        return jsonify(ok=True, applied=False, power=cur)  # bản trên máy chủ mới hơn: app lấy bản này
    p = dict(p or {"on": False, "rules": [], "hw": False}, rev=rev, by="device")
    save_power(code, p)
    audit("device.power", "device", code, {"uid": g.dv["uid"], "by": "device", "power": device_power_mod.summary(p)})
    ex("INSERT INTO dv_logs(device_uid, at, level, type, message) VALUES(?,?,?,?,?)",
       (g.dv["uid"], now(), "info", "power.edit", ("Đổi hẹn giờ trên máy: " + device_power_mod.summary(p))[:300]))
    return jsonify(ok=True, applied=True, power=p)


def device_display(dev):
    try:
        d = (json.loads((dev["config"] if dev else None) or "{}") or {}).get("display")
    except Exception:
        return {}
    c = clean_display(d)
    return c if isinstance(c, dict) else {}


def go_campaign_of(media_url):
    """Quảng cáo do cổng Go!/Partner sinh ra có media_url .../go/play/<cid>."""
    m = GO_PLAY_RE.search(media_url or "")
    return int(m.group(1)) if m else None


def playlist_for(code, t=None, ahead=PLAYLIST_AHEAD, targeted_only=False):
    """Các quảng cáo đã duyệt cho một màn hình, gồm cả lịch trong `ahead` giây tới (để phát khi mất mạng).
    Cùng luật lọc với /api/public/ads (thiết bị, phường, thời gian)."""
    t = now() if t is None else t
    dev = _device_row(code)
    base = (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) or request.host_url.rstrip("/")
    out = []
    for r in q("SELECT * FROM ads WHERE status='published' ORDER BY priority DESC, id"):
        if r["start_at"] and r["start_at"] > t + ahead:
            continue
        if r["end_at"] and r["end_at"] < t:
            continue
        td = json.loads(r["target_devices"] or "[]")
        tw = json.loads(r["target_wards"] or "[]")
        if td and code not in td:
            continue
        if targeted_only and code not in td:
            continue  # màn toà nhà (SB): chỉ phát quảng cáo đặt cho đúng màn, không phát quảng cáo chung của kiosk công cộng
        if tw and (not dev or dev["ward_slug"] not in tw):
            continue
        kind = r["media_type"] if r["media_type"] in ("image", "video", "html", "url") else "image"
        url = _abs_url(r["media_url"], base)
        cid = go_campaign_of(url) if kind == "url" else None
        if cid:
            # Trang Go! biết đang ở màn nào; player=native: app tự ghi lượt phát có chữ ký, trang không gửi proof nữa
            url = _with_query(url, dev=code, player="native")
        item = {"id": r["id"], "kind": kind, "title": r["title"] or "", "url": url, "html": ad_document(r["html"]) if kind == "html" else "",
                "duration_sec": max(3, min(int(r["duration_sec"] or 10), 600)), "start_at": r["start_at"], "end_at": r["end_at"],
                "priority": r["priority"] or 0, "campaign_id": cid, "offline": kind in ("image", "video"),
                "sound": ad_sound(kind, r["html"])}
        item["rev"] = hashlib.sha256(json.dumps([item, r["updated_at"]], sort_keys=True, default=str).encode()).hexdigest()[:16]
        out.append(item)
    ver = hashlib.sha256("|".join(i["rev"] for i in out).encode()).hexdigest()[:16]
    return {"version": ver, "items": out, "server_time": t, "valid_until": t + ahead}


@device_v1.route("/api/device/v1/playlist", methods=["POST"])
@signed_device
def device_playlist():
    # Màn toà nhà (SB) chỉ phát quảng cáo đặt cho đúng màn (giống gói dữ liệu /sb/kiosk/): app chỉ tải về máy đúng các tệp đó
    pl = playlist_for(g.dv["device_code"], targeted_only=g.dv["profile"] == "sb")
    if g.dv["profile"] == "led":  # màn cảm ứng và màn toà nhà lấy phim X24 Comedy ngay trong trang kiosk
        import film_studio
        film = film_studio.led_item(os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/") or request.host_url.rstrip("/"))
        if film:
            pl["items"].append(film)
            pl["version"] = hashlib.sha256((pl["version"] + film["rev"] + str(film["duration_sec"])).encode()).hexdigest()[:16]
    d = _json() or {}
    if d.get("version") and d.get("version") == pl["version"]:
        return jsonify(unchanged=True, version=pl["version"], server_time=pl["server_time"], valid_until=pl["valid_until"])
    return jsonify(pl)


@device_v1.route("/api/device/v1/plays", methods=["POST"])
@signed_device
def device_plays():
    """Màn hình gửi lô lượt phát (kể cả lượt phát khi mất mạng). Mỗi lượt có event_id do máy sinh, duy nhất theo máy:
    gửi lại không bị đếm đôi. Lượt của chiến dịch Go! được chuyển sang báo cáo Partner."""
    d = _json()
    if d is None:
        return _err("Yêu cầu quá lớn", 413)
    items = d.get("items") if isinstance(d.get("items"), list) else []
    dv, t = g.dv, now()
    ads = {}
    accepted, rejected = [], []
    for it in items[:200]:
        if not isinstance(it, dict):
            continue
        ev = _txt(it.get("ev"), 64)
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", ev):
            continue
        at = _num(it.get("at"), t - PLAYS_MAX_AGE, t + CLOCK_SKEW)
        ms = _num(it.get("ms"), 0, 3_600_000)
        try:
            ad_id = int(it.get("ad"))
        except (TypeError, ValueError):
            ad_id = None
        if at is None or ad_id is None:
            rejected.append(ev)
            continue
        if ad_id not in ads:
            ads[ad_id] = q("SELECT id, media_url, target_devices FROM ads WHERE id=?", (ad_id,), one=True)
        ad = ads[ad_id]
        td = json.loads(ad["target_devices"] or "[]") if ad else []
        if not ad or (td and dv["device_code"] not in td):
            rejected.append(ev)  # quảng cáo không tồn tại / không dành cho màn này: không tính
            continue
        cid = go_campaign_of(ad["media_url"])
        ex("INSERT INTO dv_plays(device_uid,event_id,device_code,ad_id,campaign_id,started_at,duration_ms,offline,received_at) "
           "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
           (dv["uid"], ev, dv["device_code"], ad_id, cid, int(at), int(ms or 0), 1 if it.get("offline") else 0, t))
        if cid and go_play_sink:
            try:
                go_play_sink(cid, dv["device_code"], f"dv:{dv['uid'][:16]}:{ev}", int(at), int(ms or 0))
            except Exception as e:  # CSDL Partner lỗi: lượt phát vẫn nằm ở dv_plays, không mất
                print(f"  (device_v1: không ghi được lượt phát Go! #{cid}: {type(e).__name__})")
        accepted.append(ev)
    return jsonify(ok=True, accepted=accepted, rejected=rejected)


# ------------------------------------------------------------------ quản trị: Đội màn hình
def _fleet_item(dev, dv, t):
    item = {"code": dev["code"], "name": dev["name"], "address": dev["address"] or "", "ward_slug": dev["ward_slug"],
            "lat": dev["lat"], "lng": dev["lng"], "active": bool(dev["active"]), "paired": False}
    if dv:
        metrics = row2dict(dv, ("metrics", "info"))
        item.update(paired=True, uid=dv["uid"], profile=dv["profile"], channel=dv["channel"], status=dv["status"], last_seen=dv["last_seen"],
                    online=bool(dv["last_seen"] and t - dv["last_seen"] < ONLINE_SEC), metrics=metrics["metrics"],
                    info=metrics["info"], paired_at=dv["paired_at"], paired_by=dv["paired_by"], has_pin=bool(dv["pin_hash"]))
    item["display"] = device_display(dev)
    try:
        item["orient"] = (json.loads(dev["config"] or "{}") or {}).get("orient") or ""
    except Exception:
        item["orient"] = ""
    item["power"] = device_power(dev)
    item["power_text"] = device_power_mod.summary(item["power"])
    return item


def _sb_building(code):
    try:
        import sb
        import campus_news
        slug = sb.screen_building(code)
        b = sb.building(slug)[0] if slug else None
        return slug or "", bool(b and campus_news.conf(b))
    except Exception as e:
        print(f"  (device_v1: không đọc được toà nhà của màn {code}: {type(e).__name__})")
        return "", False


@device_v1.route("/api/admin/fleet")
@require("poi.read")
def fleet_list():
    if not enabled():
        return jsonify(enabled=False, items=[], pending=[])
    t = now()
    dvs = {}
    for r in q("SELECT * FROM dv_devices WHERE status='active'"):
        dvs[r["device_code"]] = r
    items = [_fleet_item(dev, dvs.get(dev["code"]), t) for dev in q("SELECT * FROM devices ORDER BY code")]
    plays = {r["device_code"]: r["n"] for r in q("SELECT device_code, COUNT(*) AS n FROM dv_plays WHERE started_at>? GROUP BY device_code", (t - 86400,))}
    for it in items:
        it["plays_24h"] = plays.get(it["code"], 0)
        if it.get("profile") == "sb":  # toà nhà của màn, và có mục tin của trường hay không (server/campus_news.py)
            it["building"], it["campus_news"] = _sb_building(it["code"])
    pending = []
    if has_perm(g.user, "devices.manage"):
        for p in q("SELECT code,info,created_at,expires_at FROM dv_pairings WHERE status='pending' AND expires_at>? ORDER BY created_at DESC", (t,)):
            pending.append({"code": p["code"], "info": json.loads(p["info"] or "{}"), "created_at": p["created_at"], "expires_at": p["expires_at"]})
    return jsonify(enabled=True, items=items, pending=pending, online_sec=ONLINE_SEC, server_time=t)


@device_v1.route("/api/admin/fleet/pair", methods=["POST"])
@require("devices.manage")
def fleet_pair():
    if not enabled():
        return _off()
    d = request.get_json(silent=True) or {}
    code, dcode, profile = _txt(d.get("code"), 6), _txt(d.get("device_code"), 40), d.get("profile")
    if not re.fullmatch(r"\d{6}", code):
        return _err("Mã ghép nối gồm 6 chữ số")
    auto = profile in (None, "", "auto")
    if not auto and profile not in PROFILES:
        return _err("Chọn loại màn hình: LCD cảm ứng, LED hoặc SB (toà nhà)")
    if not _device_row(dcode):
        return _err("Không có màn hình mã này. Thêm màn hình ở mục Màn hình kiosk trước")
    t = now()
    p = q("SELECT * FROM dv_pairings WHERE code=? AND status='pending' AND expires_at>?", (code, t), one=True)
    if not p:
        return _err("Mã không đúng hoặc đã hết hạn. Xem mã mới trên màn hình", 404)
    app = (json.loads(p["info"] or "{}") or {}).get("app")
    if auto:  # tự nhận loại theo ứng dụng cài trên máy (go-kiosk → LCD, go-kiosk-led → LED, go-sb → SB)
        profile = APP_PROFILE.get(app)
        if not profile:
            return _err("Không nhận ra ứng dụng trên máy. Chọn loại màn hình bằng tay")
    if app in APP_PROFILE and APP_PROFILE[app] != profile:
        return _err(f"Màn hình này cài {APPS[app]}, chỉ ghép được loại {APP_PROFILE[app].upper()}", code="wrong_app")
    old = q("SELECT uid FROM dv_devices WHERE device_code=? AND status='active'", (dcode,), one=True)
    if old and not d.get("replace"):
        return _err("Màn hình này đang gắn với một thiết bị khác. Chọn thay thế để thu hồi thiết bị cũ", 409, code="in_use")
    if old:
        ex("UPDATE dv_devices SET status='revoked', revoked_at=?, revoked_by=? WHERE uid=?", (t, g.user["username"], old["uid"]))
    uid = "d_" + secrets.token_urlsafe(18)
    ex("INSERT INTO dv_devices(uid,device_code,profile,public_key,status,info,metrics,paired_at,paired_by) VALUES(?,?,?,?,?,?,?,?,?)",
       (uid, dcode, profile, p["public_key"], "active", p["info"], "{}", t, g.user["username"]))
    ex("UPDATE dv_pairings SET status='claimed', device_uid=? WHERE pair_id=?", (uid, p["pair_id"]))
    audit("device.pair", "device", dcode, {"uid": uid, "profile": profile, "replaced": old["uid"] if old else None})
    return jsonify(ok=True, uid=uid)


@device_v1.route("/api/admin/fleet/<uid>", methods=["PUT"])
@require("devices.manage")
def fleet_update(uid):
    if not enabled():
        return _off()
    dv = q("SELECT * FROM dv_devices WHERE uid=? AND status='active'", (uid,), one=True)
    if not dv:
        return _err("Không tìm thấy thiết bị", 404)
    d = request.get_json(silent=True) or {}
    changed = {}
    if "profile" in d:
        if d["profile"] not in PROFILES:
            return _err("Loại màn hình không hợp lệ")
        ex("UPDATE dv_devices SET profile=? WHERE uid=?", (d["profile"], uid))
        changed["profile"] = d["profile"]
    if "pin" in d:
        pin = str(d.get("pin") or "")
        if not re.fullmatch(r"\d{6,8}", pin) or len(set(pin)) < 3:
            return _err("PIN 6–8 chữ số, không dùng dãy lặp như 111111")
        salt = secrets.token_hex(16)
        ex("UPDATE dv_devices SET pin_salt=?, pin_hash=? WHERE uid=?", (salt, pin_hash(pin, salt), uid))
        changed["pin"] = "đã đổi"
    if "display" in d:
        disp = clean_display(d.get("display"))
        if isinstance(disp, str):
            return _err(disp)
        dev = _device_row(dv["device_code"])
        try:
            conf = json.loads((dev["config"] if dev else None) or "{}") or {}
        except Exception:
            conf = {}
        if disp:
            conf["display"] = disp
        else:
            conf.pop("display", None)
        ex("UPDATE devices SET config=? WHERE code=?", (json.dumps(conf, ensure_ascii=False), dv["device_code"]))
        changed["display"] = disp
    if "orient" in d:  # chiều màn kiosk toà nhà: "" = theo hồ sơ toà nhà
        if d["orient"] not in ("", "portrait", "landscape"):
            return _err("Chiều màn không hợp lệ")
        dev = _device_row(dv["device_code"])
        try:
            conf = json.loads((dev["config"] if dev else None) or "{}") or {}
        except Exception:
            conf = {}
        conf.pop("orient", None)
        if d["orient"]:
            conf["orient"] = d["orient"]
        ex("UPDATE devices SET config=? WHERE code=?", (json.dumps(conf, ensure_ascii=False), dv["device_code"]))
        changed["orient"] = d["orient"] or "theo hồ sơ"
    if "power" in d:
        pw = device_power_mod.clean_power(d.get("power"))
        if isinstance(pw, str):
            return _err(pw)
        if not pw:  # xoá lịch cũng là một lần sửa (rev mới), để lịch cũ trên máy không "thắng" lại
            pw = {"on": False, "rules": [], "hw": False}
        if pw:
            pw["rev"] = int(time.time() * 1000)
            pw["by"] = "admin:" + str(g.user["username"])[:40]
        save_power(dv["device_code"], pw)
        changed["power"] = device_power_mod.summary(pw)
    audit("device.update", "device", dv["device_code"], {"uid": uid, **changed})
    return jsonify(ok=True)


@device_v1.route("/api/admin/fleet/<uid>/revoke", methods=["POST"])
@require("devices.manage")
def fleet_revoke(uid):
    if not enabled():
        return _off()
    dv = q("SELECT * FROM dv_devices WHERE uid=? AND status='active'", (uid,), one=True)
    if not dv:
        return _err("Không tìm thấy thiết bị", 404)
    ex("UPDATE dv_devices SET status='revoked', revoked_at=?, revoked_by=? WHERE uid=?", (now(), g.user["username"], uid))
    audit("device.revoke", "device", dv["device_code"], {"uid": uid})
    return jsonify(ok=True)


@device_v1.route("/api/admin/fleet/<uid>/logs")
@require("poi.read")
def fleet_logs(uid):
    if not enabled():
        return _off()
    rows = [row2dict(r, ("data",)) for r in q("SELECT * FROM dv_logs WHERE device_uid=? ORDER BY at DESC, id DESC LIMIT 200", (uid,))]
    return jsonify(items=rows)



# ------------------------------------------------------------------ kho bản phát hành APK (riêng tư) + tự cập nhật
# Nơi lưu file APK:
#   supabase: bucket riêng tư trên Supabase Storage (SUPABASE_URL, SUPABASE_SERVICE_KEY, XANH24_RELEASE_BUCKET).
#             CI tải file lên bucket rồi gọi POST /api/admin/releases để đăng ký. Máy chủ chỉ phát link ký sống 10 phút (trang /download: xem _direct_url),
#             nên không vướng giới hạn 4,5 MB của Vercel và link không dùng lại được.
#   github:   GitHub Releases của kho mã công khai, chỉ cho app ai cũng tải được (go-mai). Supabase gói miễn phí chỉ cho 5 GB lượt tải mỗi tháng,
#             vượt là chặn cả dự án, tức khoảng 100 lượt tải app 50 MB; GitHub Releases không giới hạn băng thông.
#   local:    thư mục XANH24_DATA_DIR/releases trên máy chủ thuê; tải lên trực tiếp (multipart, trường "apk").
# Kênh: "pilot" (vài màn thử trước) và "stable" (mọi màn). Màn kênh pilot nhận cả bản pilot lẫn stable.
CHANNELS = ("pilot", "stable")
URL_TTL = 600


def _release_dir():
    from db import DATA_DIR
    return os.path.join(DATA_DIR, "releases")


def _sb():
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    return url, key, (os.environ.get("XANH24_RELEASE_BUCKET") or "kiosk-releases").strip()


def _local_sig(rid, exp):
    import hmac as _h
    from auth import secret
    return _h.new(str(secret()).encode(), f"release:{rid}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def release_url(r):
    """Link tải có hạn 10 phút cho một bản phát hành. None nếu kho chưa cấu hình."""
    if r["storage"] == "local":
        exp = now() + URL_TTL
        return f"/api/releases/file/{r['id']}?exp={exp}&sig={_local_sig(r['id'], exp)}"
    if r["storage"] == "github":
        return "https://github.com/" + r["path"]
    if r["storage"] == "supabase":
        import urllib.parse
        import urllib.request
        url, key, bucket = _sb()
        if not url or not key:
            return None
        req = urllib.request.Request(f"{url}/storage/v1/object/sign/{bucket}/{urllib.parse.quote(r['path'])}",
                                     data=json.dumps({"expiresIn": URL_TTL}).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                signed = json.loads(resp.read().decode()).get("signedURL") or ""
        except Exception as e:  # noqa
            print(f"  (release: không tạo được link ký: {type(e).__name__})")
            return None
        return f"{url}/storage/v1{signed}" if signed.startswith("/") else signed or None
    return None


def _release_view(r, with_url=False):
    d = {k: r[k] for k in ("id", "app", "channel", "version_code", "version_name", "sha256", "signer_sha256", "size", "notes", "active", "created_at", "created_by")}
    d["active"] = bool(d["active"])
    if with_url:
        d["url"] = release_url(r)
    return d


def latest_release(channel, above=0, app="go-kiosk"):
    chans = ("pilot", "stable") if channel == "pilot" else ("stable",)
    rows = q(f"SELECT * FROM dv_releases WHERE app=? AND active=1 AND version_code>? AND channel IN ({','.join('?' * len(chans))}) "
             "ORDER BY version_code DESC LIMIT 1", (app, int(above), *chans))
    return rows[0] if rows else None


def _ci_token_ok():
    import hmac as _h
    tok = os.environ.get("XANH24_RELEASE_TOKEN", "")
    got = request.headers.get("Authorization", "")
    return bool(tok) and len(tok) >= 32 and _h.compare_digest(got, "Bearer " + tok)


@device_v1.route("/api/admin/releases", methods=["POST"])
def release_register():
    if not enabled():
        return _off()
    if _ci_token_ok():
        actor = "ci"
    else:
        from auth import _load_user_from_request
        u = _load_user_from_request()
        if not u:
            return _err("Chưa đăng nhập", 401)
        if not has_perm(u, "devices.manage"):
            return _err("Không có quyền", 403)
        g.user = u
        actor = u["username"]
    f = request.files.get("apk")
    d = (request.form.to_dict() if f else request.get_json(silent=True)) or {}
    try:
        vc = int(d.get("version_code"))
    except (TypeError, ValueError):
        return _err("Thiếu version_code")
    vn = _txt(d.get("version_name"), 30)
    channel = d.get("channel") if d.get("channel") in CHANNELS else "pilot"
    app = d.get("app") or "go-kiosk"
    if app not in APPS:
        return _err("app phải là " + ", ".join(APPS))
    if not re.fullmatch(r"\d+(\.\d+){1,3}([-+][A-Za-z0-9.]+)?", vn) or vc <= 0:
        return _err("version_name dạng 1.2.3, version_code > 0")
    signer = _txt(d.get("signer_sha256"), 64).lower()
    if signer and not re.fullmatch(r"[0-9a-f]{64}", signer):
        return _err("signer_sha256 phải là 64 ký tự hex")
    if q("SELECT 1 FROM dv_releases WHERE app=? AND version_code=?", (app, vc), one=True):
        return _err("Đã có bản phát hành với version_code này", 409)
    if f:
        raw = f.read(200 * 1024 * 1024 + 1)
        if raw[:2] != b"PK" or len(raw) > 200 * 1024 * 1024:
            return _err("Tệp không phải APK")
        os.makedirs(_release_dir(), exist_ok=True)
        path = f"{app}-{vc}.apk"
        with open(os.path.join(_release_dir(), path), "wb") as out:
            out.write(raw)
        storage, sha, size = "local", hashlib.sha256(raw).hexdigest(), len(raw)
    else:
        storage, path = "supabase", _txt(d.get("path"), 200)
        sha = _txt(d.get("sha256"), 64).lower()
        try:
            size = int(d.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if d.get("storage") == "github":
            storage = "github"
            if app not in PUBLIC_APPS or not re.fullmatch(GITHUB_PATH, path):
                return _err("Đường dẫn GitHub Releases không hợp lệ")
        if not re.fullmatch(r"[A-Za-z0-9._/-]{3,200}", path) or ".." in path:
            return _err("Đường dẫn tệp trên kho không hợp lệ")
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            return _err("sha256 phải là 64 ký tự hex")
    ex("INSERT INTO dv_releases(app,channel,version_code,version_name,sha256,signer_sha256,size,storage,path,notes,active,created_at,created_by) "
       "VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?)", (app, channel, vc, vn, sha, signer, size, storage, path, _txt(d.get("notes"), 500), now(), actor))
    r = q("SELECT * FROM dv_releases WHERE app=? AND version_code=?", (app, vc), one=True)
    try:
        audit("release.add", "release", r["id"], {"version": vn, "channel": channel, "by": actor})
    except Exception:
        pass
    return jsonify(ok=True, release=_release_view(r))


@device_v1.route("/api/admin/releases")
@require("poi.read")
def release_list():
    if not enabled():
        return jsonify(enabled=False, items=[])
    return jsonify(enabled=True, items=[_release_view(r) for r in q("SELECT * FROM dv_releases ORDER BY version_code DESC LIMIT 50")])


@device_v1.route("/api/admin/releases/<int:rid>", methods=["PUT"])
@require("devices.manage")
def release_update(rid):
    if not enabled():
        return _off()
    r = q("SELECT * FROM dv_releases WHERE id=?", (rid,), one=True)
    if not r:
        return _err("Không tìm thấy bản phát hành", 404)
    d = request.get_json(silent=True) or {}
    if "channel" in d:
        if d["channel"] not in CHANNELS:
            return _err("Kênh không hợp lệ")
        ex("UPDATE dv_releases SET channel=? WHERE id=?", (d["channel"], rid))
    if "active" in d:
        ex("UPDATE dv_releases SET active=? WHERE id=?", (1 if d["active"] else 0, rid))
    audit("release.update", "release", rid, {k: d[k] for k in ("channel", "active") if k in d})
    return jsonify(ok=True)


@device_v1.route("/api/admin/fleet/<uid>/channel", methods=["PUT"])
@require("devices.manage")
def fleet_channel(uid):
    if not enabled():
        return _off()
    ch = (request.get_json(silent=True) or {}).get("channel")
    if ch not in CHANNELS:
        return _err("Kênh không hợp lệ")
    ex("UPDATE dv_devices SET channel=? WHERE uid=? AND status='active'", (ch, uid))
    audit("device.channel", "device", uid, {"channel": ch})
    return jsonify(ok=True)


@device_v1.route("/api/device/v1/update", methods=["POST"])
@signed_device
def device_update():
    d = _json() or {}
    try:
        cur = int(d.get("version_code") or 0)
    except (TypeError, ValueError):
        cur = 0
    app = d.get("app") if d.get("app") in APPS else "go-kiosk"
    r = latest_release(g.dv["channel"] or "stable", cur, app)
    if not r:
        return jsonify(available=False)
    url = release_url(r)
    if not url:
        return jsonify(available=False, error="Kho bản phát hành chưa cấu hình")
    out = _release_view(r)
    out.update(available=True, url=url, url_expires_in=URL_TTL)
    return jsonify(out)


@device_v1.route("/api/releases/file/<int:rid>")
def release_file(rid):
    """Tải tệp APK lưu trên máy chủ (kho local) bằng link có chữ ký và hạn dùng."""
    import hmac as _h
    from flask import send_file
    exp, sig = request.args.get("exp", ""), request.args.get("sig", "")
    if not enabled() or not exp.isdigit() or int(exp) < now() or not _h.compare_digest(sig, _local_sig(rid, int(exp))):
        return _err("Link tải đã hết hạn", 403)
    r = q("SELECT * FROM dv_releases WHERE id=? AND storage='local'", (rid,), one=True)
    p = os.path.join(_release_dir(), r["path"]) if r else ""
    if not r or not os.path.isfile(p):
        return _err("Không tìm thấy tệp", 404)
    return send_file(p, mimetype="application/vnd.android.package-archive", as_attachment=True,
                     download_name=f"{APPS.get(r['app'], 'Xanh24 Go! Kiosk').replace('!', '').replace(' ', '-')}-{r['version_name']}.apk")


# Link tải thẳng cho trang /download. Trình tải của Android (DownloadManager) trên một số kiosk hỏng khi theo link chuyển hướng
# sang kho Supabase: nó thử lại nhiều lần cho tới khi link ký 10 phút hết hạn. Link này nằm trên xanh24.com, chỉ phát sau khi
# nhập PIN, có chữ ký và sống 24 giờ, không cần cookie, trả thẳng tệp kèm kích thước nên tải lại hay tải tiếp đều được.
DIRECT_TTL = 24 * 3600
DIRECT_MAX = 4 * 1024 * 1024  # Vercel giới hạn trả lời 4,5 MB; tệp lớn hơn vẫn chuyển sang link ký của kho


def _direct_url(r, name, site=""):
    if (r["size"] or 0) > DIRECT_MAX:
        return f"/api/download/release/{r['id']}" + (f"?site={site}" if site else "")
    exp = now() + DIRECT_TTL
    return f"/api/download/apk/{r['id']}/{exp}-{_local_sig(r['id'], f'direct:{exp}')}/{name}"


def _release_bytes(r):
    """Nội dung tệp APK, chỉ trả khi đúng mã sha256 đã đăng ký. None nếu không đọc được."""
    import urllib.request
    try:
        if r["storage"] == "local":
            with open(os.path.join(_release_dir(), r["path"]), "rb") as f:
                data = f.read()
        else:
            url = release_url(r)
            if not url:
                return None
            with urllib.request.urlopen(url, timeout=20) as resp:
                data = resp.read(DIRECT_MAX + 1)
    except Exception as e:  # noqa
        print(f"  (download: không đọc được tệp APK: {type(e).__name__})")
        return None
    if hashlib.sha256(data).hexdigest() != str(r["sha256"]).lower():
        print(f"  (download: tệp APK {r['id']} sai mã sha256)")
        return None
    return data


@device_v1.route("/api/download/apk/<int:rid>/<ticket>/<name>")
def download_direct(rid, ticket, name):
    import hmac as _h
    import io
    from app import BUILD_TAG
    from flask import send_file
    exp, _, sig = ticket.partition("-")
    if not enabled() or not re.fullmatch(r"[0-9]{1,12}", exp) or int(exp) < now() \
            or not _h.compare_digest(sig.encode(), _local_sig(rid, f"direct:{exp}").encode()):
        return _err("Link tải đã hết hạn. Mở lại trang tải để lấy link mới", 403)
    r = q("SELECT * FROM dv_releases WHERE id=? AND active=1", (rid,), one=True)
    if not r or not re.fullmatch(r"[A-Za-z0-9._-]{1,120}\.apk", name):
        return _err("Không tìm thấy bản phát hành", 404)
    data = _release_bytes(r)
    if data is None:
        return _err("Chưa đọc được tệp, thử lại sau ít phút", 503)
    resp = send_file(io.BytesIO(data), mimetype="application/vnd.android.package-archive", as_attachment=True,
                     download_name=name, conditional=True, etag=f"{str(r['sha256'])[:32]}.{BUILD_TAG}")  # đuôi BUILD_TAG: app.headers giữ nguyên ETag, tải tiếp mới khớp
    resp.headers["Cache-Control"] = "private, no-transform, max-age=600"
    return resp


def download_page_items():
    """Các bản kiosk hiện trên trang /download (đã qua PIN), cho từng app (LCD, LED):
    bản stable mới nhất và bản pilot nếu mới hơn."""
    if not enabled():
        return []
    try:
        out = []
        for app, title in APPS.items():
            if app in PUBLIC_APPS:  # ai cũng tải được ở trang Tiện ích, không lẫn với app màn hình
                continue
            stable = latest_release("stable", 0, app)
            pilot = latest_release("pilot", stable["version_code"] if stable else 0, app)
            fname = title.replace("!", "").replace(" ", "-")
            for r, label in ((stable, "chính thức"), (pilot, "thử nghiệm")):
                if r:
                    out.append({"id": f"{app}-{r['id']}", "name": f"{fname}-{r['version_name']}.apk",
                                "title": f"{title} · {label}", "version": r["version_name"], "size": r["size"],
                                "url": _direct_url(r, f"{fname}-{r['version_name']}.apk"), "sha256": r["sha256"]})
        return out
    except Exception as e:  # noqa
        print(f"  (download: không đọc được bản phát hành: {type(e).__name__})")
        return []


# Mỗi toà nhà / trường có hồ sơ và có màn hình (server/sb_data/buildings) tự có một thẻ và một tên tệp riêng trên trang /download.
# Tệp nào cũng là app Xanh24 Go! SB đã ký, bản mới nhất, nên không phải đăng tay mỗi lần nâng cấp và các máy vẫn tự cập nhật chung.
# Máy nhận đúng toà nhà khi được ghép với mã màn của nơi đó. SITE_DOWNLOADS: chỉ khai khi muốn tên khác tên mặc định.
SITE_APP = "go-sb"
SITE_DOWNLOADS = {
    "dong-do": {"title": "LCD Kiosk · Đại học Đông Đô", "file": "LCD_kiosk_Dong_Do_ver"},
}


def download_sites():
    """{slug: {title, file, codes}} cho từng nơi có kiosk SB."""
    import unicodedata
    import sb
    codes = {}
    for d in q("SELECT code FROM devices WHERE active=1 ORDER BY code"):
        slug = sb.screen_building(d["code"])
        if slug:
            codes.setdefault(slug, []).append(d["code"])
    out = {}
    for slug, b in sorted(sb.buildings().items()):
        if not b.get("screens"):
            continue
        short = b.get("short") or b.get("name") or slug
        ascii_ = unicodedata.normalize("NFD", short.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
        fname = re.sub(r"[^A-Za-z0-9]+", "_", ascii_).strip("_") or slug
        out[slug] = {"title": f"LCD Kiosk · {b.get('name') or short}", "file": f"LCD_kiosk_{fname}_ver",
                     "codes": codes.get(slug) or [x["code"] for x in b["screens"] if x.get("code")], **SITE_DOWNLOADS.get(slug, {})}
    return out


def download_site_items():
    if not enabled():
        return []
    try:
        r = latest_release("pilot", 0, SITE_APP)
        if not r:
            return []
        return [{"id": key, "name": f"{s['file']}_{r['version_name']}.apk", "title": s["title"], "version": r["version_name"], "codes": s["codes"],
                 "size": r["size"], "url": _direct_url(r, f"{s['file']}_{r['version_name']}.apk", key), "sha256": r["sha256"]}
                for key, s in download_sites().items()]
    except Exception as e:  # noqa
        print(f"  (download: không đọc được bản phát hành: {type(e).__name__})")
        return []


@device_v1.route("/api/download/release/<int:rid>")
def download_release(rid):
    from flask import redirect, session
    if session.get("download_access") is not True:
        return _err("Cần nhập mã PIN trước khi tải ứng dụng", 401)
    if not enabled():
        return _off()
    r = q("SELECT * FROM dv_releases WHERE id=? AND active=1", (rid,), one=True)
    url = release_url(r) if r else None
    if not url:
        return _err("Không tìm thấy bản phát hành", 404)
    site = download_sites().get(request.args["site"]) if request.args.get("site") else None
    if site and r["app"] == SITE_APP and r["storage"] == "supabase":  # Supabase đặt tên tệp tải về theo tham số download
        import urllib.parse
        url += ("&" if "?" in url else "?") + "download=" + urllib.parse.quote(f"{site['file']}_{r['version_name']}.apk")
    return redirect(url, 302)


# ------------------------------------------------------------------ trang Tiện ích: app cho mọi người, không cần PIN
def public_release(app):
    """Bản chính thức mới nhất; chưa có bản chính thức nào thì lấy bản thử nghiệm để mọi người vẫn tải được."""
    if app == "go-mai":
        import mai_app
        if not mai_app.enabled():
            return None
    if not enabled():
        return None
    return latest_release("stable", 0, app) or latest_release("pilot", 0, app)


def newer_release(app, vc):
    """Bản mới hơn bản trên máy, cho app tự cập nhật. Máy theo bản chính thức (đưa lên ở /admin → Đội màn hình); chưa có bản chính thức nào,
    hoặc máy đang chạy bản thử mới hơn bản chính thức (tải ở /tien-ich), thì theo tiếp các bản thử để không bị đứng lại."""
    if vc <= 0 or not enabled():
        return None
    s = latest_release("stable", 0, app)
    r = latest_release("stable" if s and vc <= s["version_code"] else "pilot", vc, app)
    url = release_url(r) if r else None
    return {"version_code": r["version_code"], "version_name": r["version_name"], "sha256": r["sha256"], "size": r["size"], "url": url} if url else None


@device_v1.route("/tien-ich")
@device_v1.route("/tien-ich/")
def utilities_page():
    from app import LEGACY_WEB_DIR
    from flask import send_from_directory
    return send_from_directory(os.path.join(LEGACY_WEB_DIR, "tien-ich"), "index.html")


@device_v1.route("/api/public/tien-ich")
def utilities_list():
    out = []
    for app, slug in PUBLIC_APPS.items():
        try:
            r = public_release(app)
        except Exception as e:  # noqa
            print(f"  (tiện ích: không đọc được bản phát hành: {type(e).__name__})")
            r = None
        if r:
            out.append({"id": slug, "title": APPS[app], "version": r["version_name"], "size": r["size"], "at": r["created_at"],
                        "trial": r["channel"] != "stable", "url": f"/tien-ich/tai/{slug}.apk"})
    return jsonify(items=out)


@device_v1.route("/api/public/tien-ich/ban-moi")
def utilities_update():
    """App Xanh24 Go! hỏi có bản mới không. App Cho ông bà hỏi qua /api/public/mai-app/hello vì còn kèm trạng thái máy."""
    app = next((a for a, s in PUBLIC_APPS.items() if s == request.args.get("app") and a != "go-mai"), None)
    vc = request.args.get("vc", "")
    return jsonify(update=newer_release(app, int(vc)) if app and vc.isdigit() and len(vc) < 10 else None)


@device_v1.route("/tien-ich/tai/<slug>.apk")
def utilities_download(slug):
    from flask import redirect
    app = next((a for a, s in PUBLIC_APPS.items() if s == slug), None)
    r = public_release(app) if app else None
    url = release_url(r) if r else None
    if not url:
        return _err("Chưa có bản tải về, bạn quay lại sau nhé", 404)
    resp = redirect(url, 302)
    resp.headers["Cache-Control"] = "no-store"
    return resp
