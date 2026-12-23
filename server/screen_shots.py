"""Ảnh chụp màn hình từ app kiosk.

Hai mục đích tách riêng:
- Giám sát (quản trị xem màn đang chạy thế nào): app chụp định kỳ (shot_interval_sec) và khi quản trị bấm "Chụp ngay".
- Bằng chứng phát (báo cáo cho đối tác): app chụp vài giây sau khi một quảng cáo ĐÃ LÊN LỊCH cho màn đó bắt đầu hiện,
  lúc chụp vẫn đúng quảng cáo đó, mỗi quảng cáo tối đa một ảnh mỗi proof_every_sec. Tên tệp có đuôi "-p".
  Báo cáo đối tác chỉ dùng ảnh bằng chứng (ảnh giám sát rơi đúng lúc quảng cáo đang phát chỉ là tình cờ).
- App gửi JPEG nhỏ (≤ 400 KB) qua POST /api/device/v1/shot có chữ ký thiết bị, kèm "rot" = góc trang kiosk đang xoay
  nội dung. Màn LCD ngang dựng đứng: cửa sổ Android vẫn ngang, trang tự xoay 90°, nên ảnh cửa sổ nằm ngang →
  máy chủ xoay lại cho đúng chiều người xem. App cũ không gửi "rot", hoặc gửi góc mâu thuẫn với ảnh: xem shot_rot.
- Trang quản trị và báo cáo đối tác vẽ khung theo đúng tỉ lệ từng ảnh (ngang/dọc), không có nền thừa.
- Lưu ở Supabase Storage (bucket riêng tư như video quảng cáo), đường dẫn shots/<mã màn>/<YYYY-MM-DD>/<HHMMSS>-<mã QC>[-p].jpg (giờ VN).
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
DEFAULT_PROOF_MIN = 60
MIN_GAP_SEC = 50
PROOF_GAP_SEC = 8
CODE_RE = re.compile(r"^[A-Za-z0-9_-]{2,20}$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FILE_RE = re.compile(r"^\d{6}-\d{1,9}(-p)?\.jpg$")
_last = {}
_last_proof = {}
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


def proof_every_sec():
    """Mỗi quảng cáo trên mỗi màn: tối đa một ảnh bằng chứng trong khoảng này (0 = tắt)."""
    v = get_setting("shot_proof_min", None)
    try:
        v = int(v) if v is not None else DEFAULT_PROOF_MIN
    except (TypeError, ValueError):
        v = DEFAULT_PROOF_MIN
    return 0 if v <= 0 else max(5, min(v, 720)) * 60


def parse_name(n):
    """'091413-5-p.jpg' → ('091413', 5, True)."""
    parts = n[:-4].split("-")
    return parts[0], int(parts[1]), len(parts) > 2 and parts[2] == "p"


def upright(data, rot):
    """Xoay ảnh JPEG ngược lại góc trang đã xoay nội dung (CSS rotate theo chiều kim đồng hồ) để ảnh đúng chiều."""
    if rot not in (90, 180, 270):
        return data
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGB").rotate(rot, expand=True)  # PIL xoay ngược chiều kim đồng hồ
        out = io.BytesIO()
        im.save(out, "JPEG", quality=80, optimize=True)
        b = out.getvalue()
        return b if len(b) <= SHOT_MAX_BYTES else data
    except Exception as e:  # noqa
        print(f"  (shots: xoay ảnh lỗi: {type(e).__name__})")
        return data


def is_landscape(data):
    """Ảnh JPEG nằm ngang? None nếu không đọc được."""
    try:
        import io
        from PIL import Image
        w, h = Image.open(io.BytesIO(data)).size
        return w > h
    except Exception:
        return None


def shot_rot(dv, data, sent=None):
    """Góc cần xoay lại cho một ảnh. Tin góc app báo, trừ khi góc đó mâu thuẫn với chính tấm ảnh:
    - trang chỉ xoay 90/270 khi cửa sổ nằm ngang, nên ảnh đã dọc thì không xoay nữa;
    - màn cấu hình dọc mà cửa sổ ngang thì trang luôn xoay, nên "0" kèm ảnh ngang là góc cũ/của cửa sổ khác
      (gặp trên OP-01 sau giờ bật màn: ảnh lưu bị nằm nghiêng) → suy ra từ cấu hình màn."""
    if sent is None:
        return guess_rot(dv, data)
    if sent in (90, 270):
        return 0 if is_landscape(data) is False else sent
    if sent == 0:
        return guess_rot(dv, data)
    return sent


# Ảnh lưu trước ngày này có thể còn nằm nghiêng (chưa có shot_rot): lúc xem thì xoay theo cấu hình màn.
SIDEWAYS_BEFORE = "2026-12-25"


def view_hint(code, day):
    """Gợi ý khung hiển thị ảnh của một màn: orient = chiều màn (giữ chỗ trước khi ảnh tải xong, "" nếu không rõ),
    fix_rot = góc trang đã xoay, áp cho ảnh NẰM NGANG còn sót của màn dọc (0 = không cần)."""
    orient, rot = "", 0
    try:
        import sb
        slug, scr = sb.screen_info(code)
        if slug:
            orient = (scr or {}).get("orientation") or "portrait"
            if orient == "portrait" and day < SIDEWAYS_BEFORE:
                rot = 270 if scr.get("rotation") == 270 else 90
        else:
            r = q("SELECT orientation FROM devices WHERE code=?", (code,), one=True)
            orient = (r["orientation"] if r else "") or ""
    except Exception:
        pass
    return {"orient": orient if orient in ("portrait", "landscape") else "", "fix_rot": rot}


def guess_rot(dv, data):
    """App cũ không báo góc xoay: màn toà nhà cấu hình dọc mà ảnh cửa sổ nằm ngang → trang đã xoay theo cấu hình màn."""
    try:
        if (dv.get("profile") or "") != "sb":
            return 0
        import io
        from PIL import Image
        w, h = Image.open(io.BytesIO(data)).size
        if w <= h:
            return 0
        import sb
        _, scr = sb.screen_info(dv["device_code"])
        scr = scr or {}
        if (scr.get("orientation") or "portrait") != "portrait":
            return 0
        return 270 if scr.get("rotation") == 270 else 90
    except Exception:
        return 0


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


def save_shot(code, data, at, ad_id, proof=False):
    """Lưu một ảnh JPEG; trả đường dẫn tương đối <code>/<day>/<file>."""
    dt = datetime.fromtimestamp(at, VN)
    day, fn = dt.strftime("%Y-%m-%d"), f"{dt.strftime('%H%M%S')}-{int(ad_id or 0)}{'-p' if proof else ''}.jpg"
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


def sig_ok(rel):
    """Link ký cục bộ của yêu cầu hiện tại còn hạn và đúng chữ ký?"""
    exp = request.args.get("exp", "")
    return exp.isdigit() and int(exp) >= time.time() and hmac.compare_digest(request.args.get("sig", ""), _local_sig(rel, int(exp)))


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
    """Ảnh bằng chứng (đuôi -p) của quảng cáo thuộc ad_ids, trên các màn devices, ngày d0..d1 (date, giờ VN).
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
            names = [n for n in list_files(code, day) if parse_name(n)[2] and parse_name(n)[1] in ads][:limit - len(out)]
            urls = signed_urls(code, day, names)
            hint = view_hint(code, day) if names else {}
            for n in names:
                ts = int(datetime.strptime(f"{day} {n[:6]}", "%Y-%m-%d %H%M%S").replace(tzinfo=VN).timestamp())
                out.append({"device": code, "at": ts, "url": urls.get(n), "ad_id": parse_name(n)[1], **hint})
    out.sort(key=lambda x: -x["at"])
    return out


# ------------------------------------------------------------------ app gửi ảnh (gắn vào device_v1, có chữ ký)
def decode_jpeg(b64):
    """bytes của ảnh JPEG app gửi, None nếu không hợp lệ hoặc quá lớn."""
    try:
        data = base64.b64decode(str(b64 or ""), validate=True)
    except Exception:
        return None
    return data if 500 <= len(data) <= SHOT_MAX_BYTES and data.startswith(b"\xff\xd8") else None


def sent_rot(d):
    """Góc trang app báo kèm ảnh, None nếu app không gửi."""
    try:
        return int(d["rot"]) if "rot" in d else None
    except (TypeError, ValueError):
        return None


def device_shot():
    """Gọi từ route /api/device/v1/shot (đã qua signed_device)."""
    import device_v1
    d = request.get_json(silent=True) or {}
    dv = g.dv
    code = dv["device_code"]
    t = now()
    data = decode_jpeg(d.get("jpeg"))
    if data is None:
        return device_v1._err("Ảnh phải là JPEG dưới 400 KB")
    ad_id = device_v1._num(d.get("ad_id"), 0, 1e9) or 0
    proof = bool(d.get("proof")) and ad_id > 0
    if d.get("requested") and not proof:
        import live_view
        try:
            if live_view.take_old_app_shot(dict(dv), data, ad_id, sent_rot(d)):
                return jsonify(ok=True, path="")
        except Exception as e:  # noqa
            print(f"  (live: lưu ảnh {code} lỗi: {type(e).__name__}: {str(e)[:200]})")
            return device_v1._err("Chưa lưu được ảnh, thử lại sau", 503, code="storage")
    if proof:
        if t - _last_proof.get(code, 0) < PROOF_GAP_SEC:
            return device_v1._err("Gửi ảnh quá dày", 429, code="rate")
        _last_proof[code] = t
    else:
        if t - _last.get(code, 0) < MIN_GAP_SEC and not d.get("requested"):
            return device_v1._err("Gửi ảnh quá dày", 429, code="rate")
        _last[code] = t
    at = device_v1._num(d.get("at"), t - 86400, t + 300) or t
    data = upright(data, shot_rot(dict(dv), data, sent_rot(d)))
    try:
        rel = save_shot(code, data, int(at), int(ad_id), proof)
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
        hhmmss, ad, proof = parse_name(n)
        ts = int(datetime.strptime(f"{day} {hhmmss}", "%Y-%m-%d %H%M%S").replace(tzinfo=VN).timestamp())
        items.append({"name": n, "at": ts, "ad_id": ad or None, "ad_title": ads.get(ad) if ad else None, "url": urls.get(n),
                      "proof": proof, "check": w["recent"].get(n)})
    return jsonify(device=code, days=days, day=day, items=items, interval_min=interval_sec() // 60, proof_min=proof_every_sec() // 60,
                   keep_days=SHOT_KEEP_DAYS, **view_hint(code, day or ""),
                   issues=w["issues"], issue_names=screen_watch.ISSUE_VI)


@screen_shots.route("/api/admin/shots/file/<code>/<day>/<name>")
def admin_shot_file(code, day, name):
    """Chỉ dùng khi lưu cục bộ: link ký sống 1 giờ (thẻ <img> không gửi được token đăng nhập)."""
    if not (CODE_RE.match(code) and DAY_RE.match(day) and FILE_RE.match(name)):
        abort(404)
    if not sig_ok(f"{code}/{day}/{name}"):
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
    out = {}
    for field, key in (("minutes", "shot_interval_min"), ("proof_minutes", "shot_proof_min")):
        if field not in d:
            continue
        try:
            m = int(d.get(field))
        except (TypeError, ValueError):
            return jsonify(error="Số phút không hợp lệ"), 400
        m = 0 if m <= 0 else max(5, min(m, 720))
        set_setting(key, m)
        out[field] = m
    if not out:
        return jsonify(error="Số phút không hợp lệ"), 400
    audit("devices.shot_interval", "setting", "shot_interval_min", out)
    return jsonify(ok=True, **out)
