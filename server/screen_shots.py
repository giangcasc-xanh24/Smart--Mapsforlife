"""Ảnh chụp màn hình từ app kiosk (bằng chứng phát).

- App chụp chính cửa sổ của mình định kỳ (cấu hình shot_interval_sec) và khi quản trị bấm "Chụp ngay",
  gửi JPEG nhỏ (≤ 400 KB) qua POST /api/device/v1/shot có chữ ký thiết bị.
- Lưu ở Supabase Storage (bucket riêng tư như video quảng cáo), đường dẫn shots/<mã màn>/<YYYY-MM-DD>/<HHMMSS>-<mã QC>.jpg (giờ VN).
  Không có Supabase (máy chủ thuê): lưu ở XANH24_DATA_DIR/shots/… . Không tạo bảng mới.
- Lệnh "Chụp ngay" để trong bảng settings (khoá dv_cmd:<uid>), app nhận ở heartbeat kế tiếp.
- Giữ ảnh SHOT_KEEP_DAYS ngày (mặc định 30), dọn ảnh cũ tối đa một lần/ngày/màn khi có ảnh mới.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, g, jsonify, request, send_file

from auth import audit, require
from db import DATA_DIR, ex, get_setting, now, q, set_setting

screen_shots = Blueprint("screen_shots", __name__)
VN = timezone(timedelta(hours=7))
SHOT_MAX_BYTES = 400 * 1024
SHOT_KEEP_DAYS = int(os.environ.get("XANH24_SHOT_KEEP_DAYS", "30") or 30)
DEFAULT_INTERVAL_SEC = 1800
MIN_GAP_SEC = 50
CODE_RE = re.compile(r"^[A-Za-z0-9_-]{2,20}$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FILE_RE = re.compile(r"^\d{6}-\d{1,9}\.jpg$")
_last = {}
_purged = {}
_sign_cache = {}


def _storage():
    from media import storage_cfg
    url, key, bucket = storage_cfg()
    return (url, key, bucket) if url and key else (None, None, None)


def _sb(method, path, payload=None, raw=None, ctype="application/json"):
    url, key, _ = _storage()
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(f"{url}/storage/v1/{path}", data=data, method=method,
                                 headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": ctype, "x-upsert": "true"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read().decode() or "null"
    return json.loads(body)


def _local_dir():
    return os.path.join(DATA_DIR, "shots")


def interval_sec():
    v = get_setting("shot_interval_min", None)
    try:
        v = int(v) if v is not None else DEFAULT_INTERVAL_SEC // 60
    except (TypeError, ValueError):
        v = DEFAULT_INTERVAL_SEC // 60
    return 0 if v <= 0 else max(5, min(v, 720)) * 60


def take_command(uid):
    """Lệnh chờ cho một màn (đọc rồi xoá). Gọi trong heartbeat."""
    try:
        c = get_setting(f"dv_cmd:{uid}", None)
        if c:
            ex("DELETE FROM settings WHERE key=?", (f"dv_cmd:{uid}",))
            return c if isinstance(c, list) else [c]
    except Exception:
        pass
    return []


def save_shot(code, data, at, ad_id):
    """Lưu một ảnh JPEG; trả đường dẫn tương đối <code>/<day>/<file>."""
    dt = datetime.fromtimestamp(at, VN)
    day, fn = dt.strftime("%Y-%m-%d"), f"{dt.strftime('%H%M%S')}-{int(ad_id or 0)}.jpg"
    rel = f"{code}/{day}/{fn}"
    url, key, bucket = _storage()
    if url:
        _sb("POST", f"object/{bucket}/{urllib.parse.quote('shots/' + rel)}", raw=data, ctype="image/jpeg")
        _purge_remote(code)
    else:
        d = os.path.join(_local_dir(), code, day)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, fn), "wb") as f:
            f.write(data)
        _purge_local(code)
    return rel


def _old_days(days):
    cut = (datetime.now(VN) - timedelta(days=SHOT_KEEP_DAYS)).strftime("%Y-%m-%d")
    return [d for d in days if DAY_RE.match(d) and d < cut]


def _purge_remote(code):
    today = datetime.now(VN).strftime("%Y-%m-%d")
    if _purged.get(code) == today:
        return
    _purged[code] = today
    try:
        _, _, bucket = _storage()
        for day in _old_days(list_days(code)):
            files = [f"shots/{code}/{day}/{n}" for n in list_files(code, day)]
            if files:
                _sb("DELETE", f"object/{bucket}", {"prefixes": files})
    except Exception as e:  # noqa
        print(f"  (shots: dọn ảnh cũ lỗi: {type(e).__name__})")


def _purge_local(code):
    import shutil
    base = os.path.join(_local_dir(), code)
    for day in _old_days(os.listdir(base) if os.path.isdir(base) else []):
        shutil.rmtree(os.path.join(base, day), ignore_errors=True)


def list_days(code):
    url, _, bucket = _storage()
    if url:
        res = _sb("POST", f"object/list/{bucket}", {"prefix": f"shots/{code}/", "limit": 200, "offset": 0, "sortBy": {"column": "name", "order": "desc"}}) or []
        return sorted({r["name"] for r in res if DAY_RE.match(r.get("name") or "")}, reverse=True)
    base = os.path.join(_local_dir(), code)
    return sorted([d for d in os.listdir(base) if DAY_RE.match(d)], reverse=True) if os.path.isdir(base) else []


def list_files(code, day):
    url, _, bucket = _storage()
    if url:
        res = _sb("POST", f"object/list/{bucket}", {"prefix": f"shots/{code}/{day}/", "limit": 1000, "offset": 0, "sortBy": {"column": "name", "order": "desc"}}) or []
        return sorted([r["name"] for r in res if FILE_RE.match(r.get("name") or "")], reverse=True)
    d = os.path.join(_local_dir(), code, day)
    return sorted([f for f in os.listdir(d) if FILE_RE.match(f)], reverse=True) if os.path.isdir(d) else []


def _local_sig(rel, exp):
    from auth import secret
    return hmac.new(str(secret()).encode(), f"shot:{rel}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def signed_urls(code, day, names):
    url, _, bucket = _storage()
    if not names:
        return {}
    if url:
        paths = [f"shots/{code}/{day}/{n}" for n in names]
        out, need = {}, []
        t = time.time()
        for p in paths:
            hit = _sign_cache.get(p)
            if hit and hit[1] > t + 300:
                out[p.rsplit("/", 1)[1]] = hit[0]
            else:
                need.append(p)
        for i in range(0, len(need), 100):
            res = _sb("POST", f"object/sign/{bucket}", {"expiresIn": 3600, "paths": need[i:i + 100]}) or []
            for r in res:
                s = r.get("signedURL") or r.get("signedUrl") or ""
                if s:
                    full = f"{url}/storage/v1{s}" if s.startswith("/") else s
                    _sign_cache[r["path"]] = (full, t + 3600)
                    out[r["path"].rsplit("/", 1)[1]] = full
        if len(_sign_cache) > 5000:
            _sign_cache.clear()
        return out
    exp = int(time.time()) + 3600
    return {n: f"/api/admin/shots/file/{code}/{day}/{n}?exp={exp}&sig={_local_sig(f'{code}/{day}/{n}', exp)}" for n in names}


def campaign_shots(devices, ad_ids, d0, d1, limit=48, max_lists=60):
    """Ảnh chụp lúc quảng cáo thuộc ad_ids đang hiển thị, trên các màn devices, ngày d0..d1 (date, giờ VN).
    Chỉ xét những ngày còn giữ ảnh; tối đa max_lists lần đọc kho. Trả về list mới nhất trước."""
    ads = {int(a) for a in ad_ids or []}
    if not ads or not devices:
        return []
    today = datetime.now(VN).date()
    a, z = max(d0, today - timedelta(days=SHOT_KEEP_DAYS)), min(d1, today)
    days = []
    while z >= a:
        days.append(z.isoformat())
        z -= timedelta(days=1)
    out, lists = [], 0
    for day in days:
        for code in sorted(devices):
            if lists >= max_lists or len(out) >= limit or not CODE_RE.match(code):
                break
            lists += 1
            names = [n for n in list_files(code, day) if int(n[:-4].split("-")[1]) in ads][:limit - len(out)]
            urls = signed_urls(code, day, names)
            for n in names:
                ts = int(datetime.strptime(f"{day} {n[:6]}", "%Y-%m-%d %H%M%S").replace(tzinfo=VN).timestamp())
                out.append({"device": code, "at": ts, "url": urls.get(n)})
    out.sort(key=lambda x: -x["at"])
    return out


# ------------------------------------------------------------------ app gửi ảnh (gắn vào device_v1, có chữ ký)
def device_shot():
    """Gọi từ route /api/device/v1/shot (đã qua signed_device)."""
    import device_v1
    d = request.get_json(silent=True) or {}
    dv = g.dv
    code = dv["device_code"]
    t = now()
    try:
        data = base64.b64decode(str(d.get("jpeg") or ""), validate=True)
    except Exception:
        return device_v1._err("Ảnh không hợp lệ")
    if len(data) < 500 or len(data) > SHOT_MAX_BYTES or not data.startswith(b"\xff\xd8"):
        return device_v1._err("Ảnh phải là JPEG dưới 400 KB")
    if t - _last.get(code, 0) < MIN_GAP_SEC and not d.get("requested"):
        return device_v1._err("Gửi ảnh quá dày", 429, code="rate")
    _last[code] = t
    at = device_v1._num(d.get("at"), t - 86400, t + 300) or t
    ad_id = device_v1._num(d.get("ad_id"), 0, 1e9) or 0
    try:
        rel = save_shot(code, data, int(at), int(ad_id))
    except Exception as e:  # noqa
        print(f"  (shots: lưu ảnh {code} lỗi: {type(e).__name__}: {str(e)[:200]})")
        return device_v1._err("Chưa lưu được ảnh, thử lại sau", 503, code="storage")
    import screen_watch
    screen_watch.on_shot(dict(dv), rel, data, int(ad_id))
    return jsonify(ok=True, path=rel)


# ------------------------------------------------------------------ quản trị
@screen_shots.route("/api/admin/shots")
@require("stats.read")
def admin_shots():
    code = (request.args.get("device") or "").strip()
    if not CODE_RE.match(code):
        return jsonify(error="Chọn màn hình"), 400
    try:
        days = list_days(code)
        day = request.args.get("day") or (days[0] if days else "")
        names = list_files(code, day) if DAY_RE.match(day or "") else []
        urls = signed_urls(code, day, names)
    except Exception as e:  # noqa
        print(f"  (shots: đọc kho lỗi: {type(e).__name__}: {str(e)[:200]})")
        return jsonify(error="Không đọc được kho ảnh, thử lại sau"), 502
    ads = {r["id"]: r["title"] for r in q("SELECT id, title FROM ads")}
    import screen_watch
    screen_watch.sweep()
    w = screen_watch.status(code)
    items = []
    for n in names:
        hhmmss, ad = n[:-4].split("-")
        ts = int(datetime.strptime(f"{day} {hhmmss}", "%Y-%m-%d %H%M%S").replace(tzinfo=VN).timestamp())
        items.append({"name": n, "at": ts, "ad_id": int(ad) or None, "ad_title": ads.get(int(ad)) if int(ad) else None, "url": urls.get(n),
                      "check": w["recent"].get(n)})
    return jsonify(device=code, days=days, day=day, items=items, interval_min=interval_sec() // 60, keep_days=SHOT_KEEP_DAYS,
                   issues=w["issues"], issue_names=screen_watch.ISSUE_VI)


@screen_shots.route("/api/admin/shots/file/<code>/<day>/<name>")
def admin_shot_file(code, day, name):
    """Chỉ dùng khi lưu cục bộ: link ký sống 1 giờ (thẻ <img> không gửi được token đăng nhập)."""
    if not (CODE_RE.match(code) and DAY_RE.match(day) and FILE_RE.match(name)):
        abort(404)
    exp = request.args.get("exp", "")
    if not exp.isdigit() or int(exp) < time.time() or not hmac.compare_digest(request.args.get("sig", ""), _local_sig(f"{code}/{day}/{name}", int(exp))):
        abort(403)
    p = os.path.join(_local_dir(), code, day, name)
    if not os.path.isfile(p):
        abort(404)
    return send_file(p, mimetype="image/jpeg", max_age=3600)


@screen_shots.route("/api/admin/shots/request", methods=["POST"])
@require("devices.manage")
def admin_shot_request():
    d = request.get_json(silent=True) or {}
    code = str(d.get("device") or "")
    if not CODE_RE.match(code):
        return jsonify(error="Chọn màn hình"), 400
    try:
        dv = q("SELECT uid, info, metrics FROM dv_devices WHERE device_code=? AND status='active'", (code,), one=True)
    except Exception:
        dv = None
    if not dv:
        return jsonify(error="Màn này chưa ghép nối app"), 404
    set_setting(f"dv_cmd:{dv['uid']}", [{"type": "shot"}])
    audit("devices.shot_request", "device", code)
    ver, need = shot_support(dict(dv))
    if need:
        return jsonify(ok=True, warning=f"Màn {code} đang chạy app {ver or 'cũ'}: bản này chưa biết chụp màn hình. "
                                        f"Cần {need} trở lên, cập nhật app trên màn rồi bấm lại.")
    return jsonify(ok=True)


# Bản app đầu tiên biết chụp màn hình: Xanh24 Go! SB 0.2.0, Xanh24 Go! Kiosk (và LED) 0.4.0
SHOT_MIN = {"go-sb": ((0, 2), "SB 0.2.0"), "go-kiosk": ((0, 4), "Kiosk 0.4.0"), "go-kiosk-led": ((0, 4), "Kiosk LED 0.4.0")}


def shot_support(dv):
    """(phiên bản app, "" nếu chụp được | tên bản tối thiểu nếu app trên màn quá cũ)."""
    def _j(v):
        if isinstance(v, dict):
            return v
        try:
            return json.loads(v or "{}")
        except (TypeError, ValueError):
            return {}
    info, met = _j(dv.get("info")), _j(dv.get("metrics"))
    ver = str(met.get("app_version") or info.get("app_version") or "")
    app = str(info.get("app") or "")
    if app not in SHOT_MIN or not ver:
        return ver, ""
    try:
        mm = tuple(int(x) for x in ver.split(".")[:2])
    except ValueError:
        return ver, ""
    floor, label = SHOT_MIN[app]
    return ver, (label if mm < floor else "")


@screen_shots.route("/api/admin/shots/interval", methods=["PUT"])
@require("devices.manage")
def admin_shot_interval():
    d = request.get_json(silent=True) or {}
    try:
        m = int(d.get("minutes"))
    except (TypeError, ValueError):
        return jsonify(error="Số phút không hợp lệ"), 400
    m = 0 if m <= 0 else max(5, min(m, 720))
    set_setting("shot_interval_min", m)
    audit("devices.shot_interval", "setting", "shot_interval_min", {"minutes": m})
    return jsonify(ok=True, minutes=m)
