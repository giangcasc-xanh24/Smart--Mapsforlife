"""Xem trực tiếp: trang /admin → "Xem trực tiếp" hiện mọi màn hình đang chạy trong một lưới, ảnh mới vài giây một lần.

- Chỉ chạy khi có người xem. Trang quản trị hỏi POST /api/admin/live đều đặn; mỗi lần hỏi gia hạn "phiên xem" (LEASE_SEC).
  Hết hạn (đóng trang, ẩn thẻ trình duyệt) thì máy chủ trả live=null và app ngừng gửi. Không ai xem = không tốn dữ liệu.
- App biết có người xem qua heartbeat (≤ 60 giây), rồi gửi ảnh nhỏ qua POST /api/device/v1/live (có chữ ký thiết bị).
  Mỗi trả lời cho biết nhịp và cỡ ảnh tiếp theo: GRID cho lưới, FOCUS cho màn đang được phóng to.
  Màn hình không đổi so với ảnh trước thì app chỉ báo "same", không gửi lại ảnh.
- App bản cũ (heartbeat không có "live") chỉ biết lệnh "Chụp ngay": mỗi heartbeat xin một ảnh, tức khoảng 1 ảnh/phút.
  Ảnh đó cũng chỉ vào đây, không lẫn vào "Ảnh chụp màn hình" (ảnh giám sát, bằng chứng phát).
- Bộ nhớ: mỗi màn dùng vòng SLOTS tệp shots/_live/<mã màn>/<ô>.jpg, ghi đè lần lượt (vài ô thay vì một, để CDN của kho
  không trả ảnh cũ), và mỗi ngày xoá sạch một lần (purge). Trạng thái ở bảng settings, không tạo bảng mới.
"""
import os
import re
import shutil
import time
import urllib.parse
from datetime import datetime

from flask import Blueprint, abort, g, jsonify, request, send_file

import screen_shots as ss
from auth import require
from db import ex, get_setting, now, q, row2dict, set_setting

live_view = Blueprint("live_view", __name__)
LEASE_SEC = 45
GRID = {"every_ms": 5000, "side": 480, "quality": 55}
FOCUS = {"every_ms": 2000, "side": 800, "quality": 65}
SLOTS = 40
BUSY_SEC = 600      # màn vừa gửi ảnh trong khoảng này coi là đang được xem, dọn ở lượt sau
OLD_ASK_SEC = 150   # ảnh app cũ gửi trong khoảng này sau khi được hỏi là ảnh xem trực tiếp
SLOT_RE = re.compile(r"^\d{1,2}$")
K_VIEW, K_PURGE = "live_view", "live_purged"


def _state(code):
    s = get_setting(f"live:{code}", None)
    return s if isinstance(s, dict) else {}


def _view():
    v = get_setting(K_VIEW, None)
    return v if isinstance(v, dict) else {}


def touch(focus=""):
    """Có người đang xem: gia hạn. Chỉ ghi khi hạn cũ sắp hết để khỏi ghi DB ở mỗi lần hỏi."""
    t, v = now(), _view()
    foc = {c: u for c, u in (v.get("focus") or {}).items() if u > t}
    fresh = (v.get("until") or 0) - t > LEASE_SEC - 12
    if fresh and (not focus or foc.get(focus, 0) - t > 5):
        return
    if focus:
        foc[focus] = t + 15
    set_setting(K_VIEW, {"until": t + LEASE_SEC, "focus": foc})


def plan(code):
    """Nhịp gửi ảnh cho một màn; None = không ai xem."""
    t, v = now(), _view()
    if (v.get("until") or 0) <= t:
        return None
    return dict(FOCUS if (v.get("focus") or {}).get(code, 0) > t else GRID)


# ------------------------------------------------------------------ lưu ảnh
def _path(code, slot):
    return f"shots/_live/{code}/{slot}.jpg"


def _dir(*p):
    return os.path.join(ss._local_dir(), "_live", *p)


def store(dv, data, ad_id, sent_rot):
    code = dv["device_code"]
    # Số thứ tự ảnh bắt đầu từ giờ hiện tại, để sau khi dọn không trùng số mà trang đang mở còn nhớ
    n = int(_state(code).get("n") or now()) + 1
    slot = n % SLOTS
    # Ảnh màn dọc có thể nằm nghiêng: chỉ ghi góc, trang quản trị xoay khi hiện (khỏi nén lại ảnh ở máy chủ)
    rot = ss.shot_rot(dv, data, sent_rot)
    if rot == 180:
        data, rot = ss.upright(data, 180), 0
    url, _, bucket = ss._storage()
    if url:
        ss._sb("POST", f"object/{bucket}/{urllib.parse.quote(_path(code, slot))}", raw=data, ctype="image/jpeg")
    else:
        os.makedirs(_dir(code), exist_ok=True)
        with open(_dir(code, f"{slot}.jpg"), "wb") as f:
            f.write(data)
    set_setting(f"live:{code}", {"n": n, "at": now(), "rot": rot, "ad": int(ad_id or 0)})


def _urls(items):
    """{mã màn: link xem} cho [(mã màn, n)]. Link ký 1 giờ, thêm v=n để trình duyệt không dùng lại ảnh cũ cùng ô."""
    if not items:
        return {}
    url, _, bucket = ss._storage()
    exp = int(time.time()) + 3600
    if not url:
        return {c: f"/api/admin/live/file/{c}/{n % SLOTS}?exp={exp}&sig={ss._local_sig(f'_live/{c}/{n % SLOTS}', exp)}&v={n}" for c, n in items}
    want = {_path(c, n % SLOTS): (c, n) for c, n in items}
    out = {}
    for r in ss._sb("POST", f"object/sign/{bucket}", {"expiresIn": 3600, "paths": list(want)}) or []:
        s = r.get("signedURL") or r.get("signedUrl") or ""
        if s and r.get("path") in want:
            c, n = want[r["path"]]
            out[c] = (f"{url}/storage/v1{s}" if s.startswith("/") else s) + f"&v={n}"
    return out


def purge():
    """Mỗi ngày một lần (giờ VN) xoá hết ảnh xem trực tiếp. Màn đang được xem thì để lượt gọi sau.
    Gọi từ cron 15 phút (go_notify) và khi mở trang. Trả số màn đã xoá."""
    today = datetime.now(ss.VN).strftime("%Y-%m-%d")
    if get_setting(K_PURGE, "") == today:
        return 0
    url, _, bucket = ss._storage()
    if url:
        res = ss._sb("POST", f"object/list/{bucket}", {"prefix": "shots/_live/", "limit": 1000, "offset": 0}) or []
        codes = [r["name"] for r in res if ss.CODE_RE.match(r.get("name") or "")]
    else:
        codes = os.listdir(_dir()) if os.path.isdir(_dir()) else []
    done = busy = 0
    for code in codes:
        if now() - int(_state(code).get("at") or 0) < BUSY_SEC:
            busy += 1
            continue
        ex("DELETE FROM settings WHERE key=?", (f"live:{code}",))
        if url:
            ss._sb("DELETE", f"object/{bucket}", {"prefixes": [_path(code, i) for i in range(SLOTS)]})
        else:
            shutil.rmtree(_dir(code), ignore_errors=True)
        done += 1
    if not busy:
        set_setting(K_PURGE, today)
    return done


# ------------------------------------------------------------------ phía thiết bị (gắn vào device_v1, đã kiểm chữ ký)
def on_heartbeat(dv, supports, commands):
    """Trả kế hoạch gửi ảnh cho app mới; app cũ thì thêm lệnh chụp vào commands. Lỗi ở đây không được làm hỏng heartbeat."""
    try:
        p = plan(dv["device_code"])
        if p and not supports and not any(c.get("type") == "shot" for c in commands):
            set_setting(f"live_ask:{dv['uid']}", now())
            commands.append({"type": "shot"})
        return p if supports else None
    except Exception as e:  # noqa
        print(f"  (live: heartbeat lỗi: {type(e).__name__}: {str(e)[:200]})")
        return None


def take_old_app_shot(dv, data, ad_id, sent_rot):
    """Ảnh "Chụp ngay" của app cũ: nếu do trang xem trực tiếp xin thì lưu vào đây và trả True."""
    key = f"live_ask:{dv['uid']}"
    asked = get_setting(key, None)
    if not asked:
        return False
    ex("DELETE FROM settings WHERE key=?", (key,))
    if now() - int(asked) > OLD_ASK_SEC:
        return False
    store(dv, data, ad_id, sent_rot)
    return True


def device_live():
    import device_v1
    d = request.get_json(silent=True) or {}
    dv = dict(g.dv)
    code = dv["device_code"]
    p = plan(code)
    if not p:
        return jsonify(ok=True, live=None)
    if d.get("same"):
        s = _state(code)
        if not s.get("n"):
            return jsonify(ok=True, live=p, resend=True)  # ảnh trước đã bị dọn
        set_setting(f"live:{code}", {**s, "at": now()})
        return jsonify(ok=True, live=p)
    data = ss.decode_jpeg(d.get("jpeg"))
    if data is None:
        return device_v1._err("Ảnh phải là JPEG dưới 400 KB")
    try:
        store(dv, data, device_v1._num(d.get("ad_id"), 0, 1e9), ss.sent_rot(d))
    except Exception as e:  # noqa
        print(f"  (live: lưu ảnh {code} lỗi: {type(e).__name__}: {str(e)[:200]})")
        return device_v1._err("Chưa lưu được ảnh, thử lại sau", 503, code="storage")
    return jsonify(ok=True, live=p)


# ------------------------------------------------------------------ quản trị
@live_view.route("/api/admin/live", methods=["POST"])
@require("stats.read")
def admin_live():
    """Trạng thái + ảnh mới nhất của mọi màn đã ghép app. have = {mã màn: n đang hiện} để chỉ ký link ảnh mới."""
    import device_v1
    if not device_v1.enabled():
        return jsonify(enabled=False, items=[])
    d = request.get_json(silent=True) or {}
    have = d.get("have") if isinstance(d.get("have"), dict) else {}
    focus = str(d.get("focus") or "")
    touch(focus if ss.CODE_RE.match(focus) else "")
    if d.get("first"):
        try:
            purge()
        except Exception as e:  # noqa
            print(f"  (live: dọn ảnh lỗi: {type(e).__name__}: {str(e)[:200]})")
    t, items, need = now(), [], []
    states = {r["key"][5:]: r for r in q("SELECT key, value FROM settings WHERE key LIKE ?", ("live:%",))}
    ads = {r["id"]: r["title"] for r in q("SELECT id, title FROM ads")}
    for r in q("SELECT v.*, d.name AS name FROM dv_devices v JOIN devices d ON d.code=v.device_code WHERE v.status='active' ORDER BY v.device_code"):
        code = r["device_code"]
        m = row2dict(r, ("metrics",))["metrics"] or {}
        s = row2dict(states[code], ("value",))["value"] if code in states else {}
        n = int(s.get("n") or 0)
        ver, too_old = ss.shot_support(dict(r))
        items.append({"code": code, "name": r["name"], "profile": r["profile"], "last_seen": r["last_seen"],
                      "online": bool(r["last_seen"] and t - r["last_seen"] < device_v1.ONLINE_SEC),
                      "asleep": (m.get("power") or {}).get("state") == "off",
                      "mode": "none" if too_old else "live" if m.get("live") else "slow", "app_version": ver,
                      "n": n, "at": s.get("at"), "rot": s.get("rot") or 0, "ad_title": ads.get(s.get("ad")),
                      # chỉ để giữ chỗ trước tấm ảnh đầu; có ảnh rồi thì khung theo ảnh
                      "orient": "" if n else ss.view_hint(code, "9999-12-31")["orient"]})
        if n and have.get(code) != n:
            need.append((code, n))
    try:
        urls = _urls(need)
    except Exception as e:  # noqa
        print(f"  (live: ký link lỗi: {type(e).__name__}: {str(e)[:200]})")
        urls = {}
    for it in items:
        it["url"] = urls.get(it["code"])
    return jsonify(enabled=True, items=items, server_time=t, every_ms=GRID["every_ms"], focus_ms=FOCUS["every_ms"])


@live_view.route("/api/admin/live/file/<code>/<slot>")
def admin_live_file(code, slot):
    """Chỉ dùng khi lưu cục bộ (không có Supabase)."""
    if not (ss.CODE_RE.match(code) and SLOT_RE.match(slot)):
        abort(404)
    if not ss.sig_ok(f"_live/{code}/{slot}"):
        abort(403)
    p = _dir(code, f"{slot}.jpg")
    if not os.path.isfile(p):
        abort(404)
    return send_file(p, mimetype="image/jpeg", max_age=0)
