"""Nối kênh TikTok của Xanh24 với xưởng phim (Giang 24/12/2026): đăng nhập một lần ở /admin, máy gửi video đã duyệt vào hộp thư TikTok của kênh.

TikTok chỉ cho máy gửi BẢN NHÁP (Content Posting API, quyền video.upload): chủ kênh nhận thông báo trong ứng dụng, dán lời giới thiệu rồi bấm Đăng.
Đăng thẳng công khai (video.publish) cần TikTok kiểm duyệt ứng dụng, mà quy định của họ không nhận công cụ chỉ đăng cho tài khoản của chính mình:
https://developers.tiktok.com/docs/en/content-sharing-guidelines. Cũng vì TikTok, mỗi 24 giờ chỉ được 5 bản nháp đang chờ.

Cần TIKTOK_CLIENT_KEY và TIKTOK_CLIENT_SECRET (developers.tiktok.com → Manage apps → Sandbox, sản phẩm Login Kit + Content Posting API,
redirect <trang web>/api/admin/studio/tiktok/callback). Khoá đăng nhập nằm trong film_meta, không lộ qua API cấu hình.
"""
import json
import os
import re
import secrets
import urllib.parse

from flask import Blueprint, Response, abort, jsonify, redirect, request, session

from auth import audit, require
from db import ex, now, q

ftt = Blueprint("film_tiktok", __name__)
API = "https://open.tiktokapis.com/v2/"
SCOPES = "user.info.basic,video.upload"
CHUNK = 32 * 1024 * 1024        # TikTok nhận mảnh 5-64 MB, mảnh cuối được tới 128 MB; tệp dưới 64 MB gửi một lần
MAX_PENDING, DAY, FRESH = 5, 86400, 3 * 86400
DONE = ("PUBLISH_COMPLETE", "FAILED")


def _F():
    import film_studio
    return film_studio


def _http(*a, **k):
    import film_youtube
    return film_youtube._http(*a, **k)


def _keys():
    return os.environ.get("TIKTOK_CLIENT_KEY", "").strip(), os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()


def _redirect_uri():
    import film_youtube
    return film_youtube._base() + "/api/admin/studio/tiktok/callback"


def _err(code, body):
    """Mã lỗi TikTok trả về, không kèm nội dung khác."""
    try:
        d = json.loads(body)
        e = d.get("error")
        return str(e.get("code") if isinstance(e, dict) else e or code)[:80]
    except Exception:
        return str(code)


def _grant(**p):
    """Đổi mã hoặc gia hạn khoá. TikTok có thể trả khoá gia hạn MỚI, phải lưu lại ngay."""
    F, (key, sec) = _F(), _keys()
    code, _, body = _http(API + "oauth/token/", urllib.parse.urlencode({"client_key": key, "client_secret": sec, **p}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        j = json.loads(body)
    except ValueError:
        j = {}
    if code != 200 or not j.get("access_token") or not j.get("refresh_token"):
        raise RuntimeError(_err(code, body))
    F.set_meta("tt_refresh", j["refresh_token"])
    F.set_meta("tt_access", F._dj({"t": j["access_token"], "x": now() + F._int(j.get("expires_in"), 0, 1 << 30, 3600) - 600}))
    F.set_meta("tt_scope", j.get("scope") or "")
    return j["access_token"]


def _token():
    F = _F()
    a = F._jl(F.meta("tt_access"), {})
    if a.get("t") and a.get("x", 0) > now():
        return a["t"]
    try:
        return _grant(grant_type="refresh_token", refresh_token=F.meta("tt_refresh"))
    except RuntimeError as e:
        F.set_meta("tt_error", f"TikTok từ chối đăng nhập ({e}). Bấm Nối lại kênh.")
        raise


def _call(tok, path, body):
    code, _, b = _http(API + path, json.dumps(body).encode(), {"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8"}, "POST")
    try:
        j = json.loads(b)
    except ValueError:
        j = {}
    if code != 200 or (j.get("error") or {}).get("code") not in ("ok", None):
        raise RuntimeError(_err(code, b))
    return j.get("data") or {}


def sent():
    """{id video: {"p": mã gửi, "s": trạng thái, "at": lúc gửi}}; không cần thêm cột vào bảng film_videos."""
    F = _F()
    return {int(k): v for k, v in F._jl(F.meta("tt_sent"), {}).items()}


def _save(m):
    F = _F()
    F.set_meta("tt_sent", F._dj({str(k): m[k] for k in sorted(m, key=lambda k: m[k]["at"])[-400:]}))


def connected():
    return bool(all(_keys()) and _F().meta("tt_refresh"))


def status():
    F = _F()
    m = sent()
    return {"keys": bool(all(_keys())), "connected": connected(), "channel": F.meta("tt_channel"), "error": F.meta("tt_error"), "redirect": _redirect_uri(), "verify": F.meta("tt_verify"),
            "waiting": sum(1 for x in m.values() if x["s"] not in DONE), "posted": sum(1 for x in m.values() if x["s"] == "PUBLISH_COMPLETE"), "sent": {str(k): v["s"] for k, v in m.items()}}


def _video(v):
    from media import media_signed_url
    import urllib.request
    src = media_signed_url((_F()._jl(v["files"], {}).get("v") or "").replace("/media/", "", 1))
    if not src:
        raise RuntimeError("Không đọc được tệp video dọc trong kho")
    with urllib.request.urlopen(src, timeout=120) as r:
        data = r.read(200 * 1024 * 1024 + 1)
    if not 10000 < len(data) <= 200 * 1024 * 1024:
        raise RuntimeError("Tệp video quá lớn hoặc rỗng")
    return data


def chunks(size):
    """(cỡ mảnh, [(đầu, cuối)]): số mảnh = size // cỡ mảnh, phần lẻ dồn vào mảnh cuối, theo Media Transfer Guide."""
    if size <= 64 * 1024 * 1024:
        return size, [(0, size - 1)]
    n = size // CHUNK
    return CHUNK, [(i * CHUNK, size - 1 if i == n - 1 else (i + 1) * CHUNK - 1) for i in range(n)]


def send(v):
    """Gửi một video thành bản nháp trong hộp thư TikTok."""
    data, tok = _video(v), _token()
    part, cut = chunks(len(data))
    d = _call(tok, "post/publish/inbox/video/init/", {"source_info": {"source": "FILE_UPLOAD", "video_size": len(data), "chunk_size": part, "total_chunk_count": len(cut)}})
    url = d.get("upload_url") or ""
    if not re.match(r"https://[\w.-]+\.(tiktokapis|tiktok)\.com/", url) or not d.get("publish_id"):
        raise RuntimeError("TikTok trả địa chỉ tải lên lạ")
    m = sent()
    m[v["id"]] = {"p": d["publish_id"], "s": "PROCESSING_UPLOAD", "at": now()}   # ghi trước khi tải: đứt giữa chừng cũng không gửi trùng
    _save(m)
    for a, b in cut:
        code, _, body = _http(url, data[a:b + 1], {"Content-Type": "video/mp4", "Content-Range": f"bytes {a}-{b}/{len(data)}"}, "PUT", 240)
        if code not in (200, 201, 206):
            m[v["id"]]["s"] = "FAILED"
            _save(m)
            raise RuntimeError(f"Tải lên TikTok lỗi ({code})")
    return d["publish_id"]


def refresh():
    """Hỏi TikTok xem bản nháp nào đã được đăng."""
    m = sent()
    wait = [k for k, x in m.items() if x["s"] not in DONE and now() - x["at"] < 14 * DAY][-10:]
    if not wait:
        return 0
    tok, n = _token(), 0
    for k in wait:
        try:
            s = str(_call(tok, "post/publish/status/fetch/", {"publish_id": m[k]["p"]}).get("status") or "")[:40]
        except RuntimeError as e:
            print(f"  (Xưởng phim: trạng thái TikTok {e})")
            continue
        if s and s != m[k]["s"]:
            m[k]["s"] = s
            n += 1
    _save(m)
    return n


def pick():
    """Video hợp TikTok nhất chưa gửi: mới trong 3 ngày, chuyện thời sự trước, rồi Linh là trung tâm, rồi điểm cao."""
    m = sent()
    rows = q("SELECT v.*, s.body, s.score FROM film_videos v LEFT JOIN film_scripts s ON s.id=v.script_id WHERE v.status='published' AND v.tiktok_url='' AND v.published_at>? "
             "ORDER BY CASE WHEN s.body LIKE ? THEN 0 WHEN v.channel='linh' THEN 1 ELSE 2 END, s.score DESC, v.id LIMIT 200", (now() - FRESH, '%"genre": "tam"%'))
    return next((r for r in rows if r["id"] not in m and _F()._jl(r["files"], {}).get("v")), None)


def step():
    """Gọi từ cron của xưởng phim: cập nhật trạng thái, rồi gửi tối đa một video khi tới giờ."""
    F = _F()
    c = F.cfg()
    if not c["tiktok"] or not connected():
        return None
    if now() - F._int(F.meta("tt_check_at", "0"), 0, 1 << 40) > 1800:
        F.set_meta("tt_check_at", now())
        refresh()
    m, n = sent(), c["tt_per_day"]
    recent = [x for x in m.values() if now() - x["at"] < DAY and x["s"] != "FAILED"]
    import film_youtube
    span = max(1, c["yt_to"] - c["yt_from"]) * 3600 // max(1, n)
    from datetime import datetime
    h = datetime.fromtimestamp(now(), film_youtube.ICT).hour
    last = max([x["at"] for x in m.values()] or [0])
    if len(recent) >= min(n, MAX_PENDING) or not c["yt_from"] <= h < c["yt_to"] or now() - last < span or now() < F._int(F.meta("tt_pause", "0"), 0, 1 << 40):
        return None
    v = pick()
    if not v:
        return None
    try:
        send(v)
    except Exception as e:
        F.set_meta("tt_pause", now() + 3 * 3600)     # lỗi hay hết lượt: nghỉ 3 giờ, không gọi dồn
        F.set_meta("tt_error", why(e))
        raise
    F.set_meta("tt_error", "")
    return {"step": "tiktok", "title": v["title"]}


def why(e):
    s = str(e)
    if "too_many_pending" in s:
        return "Hộp thư TikTok đã đủ 5 bản nháp trong 24 giờ. Đăng bớt trong ứng dụng TikTok, máy tự gửi tiếp."
    return f"Chưa gửi được lên TikTok ({s[:160]})"


# ------------------------------------------------------------------ /admin
@ftt.route("/api/admin/studio/tiktok/connect", methods=["POST"])
@require("users.manage")
def connect_url():
    key, sec = _keys()
    if not (key and sec):
        return jsonify(error="Chưa có TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET trên máy chủ"), 409
    session["tt_state"] = st = secrets.token_urlsafe(24)
    return jsonify(url="https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(
        {"client_key": key, "scope": SCOPES, "response_type": "code", "redirect_uri": _redirect_uri(), "state": st, "disable_auto_auth": 1}))


@ftt.route("/api/admin/studio/tiktok/callback")
def callback():
    """TikTok trả về đây. Chỉ nhận khi trùng mã state vừa phát cho đúng phiên quản trị đã bấm nút (connect_url kiểm quyền)."""
    F = _F()
    st, back = session.pop("tt_state", ""), "/admin#/film/ket-noi"
    if not st or not secrets.compare_digest(st.encode(), (request.args.get("state") or "").encode()) or not F.enabled():
        return redirect(back)
    if request.args.get("error") or not request.args.get("code"):
        F.set_meta("tt_error", "Chưa nối được kênh: " + re.sub(r"[^\w .-]", "", request.args.get("error") or "TikTok không trả mã")[:80])
        return redirect(back)
    try:
        tok = _grant(grant_type="authorization_code", code=request.args["code"], redirect_uri=_redirect_uri())
        if "video.upload" not in F.meta("tt_scope"):
            F.set_meta("tt_refresh", "")
            raise RuntimeError("chưa cho phép tải video lên, bấm Nối lại và bật đủ quyền")
        code, _, body = _http(API + "user/info/?fields=open_id,display_name", headers={"Authorization": "Bearer " + tok})
        F.set_meta("tt_channel", ((json.loads(body).get("data") or {}).get("user") or {}).get("display_name") or "Kênh TikTok" if code == 200 else "Kênh TikTok")
        F.set_meta("tt_error", "")
        F.set_meta("tt_pause", "0")
        audit("studio.tiktok.connect", "film_meta", "tiktok", F.meta("tt_channel"))
    except Exception as e:
        F.set_meta("tt_error", f"Chưa nối được kênh: {str(e)[:200]}")
    return redirect(back)


@ftt.route("/api/admin/studio/tiktok", methods=["DELETE"])
@require("users.manage")
def disconnect():
    F = _F()
    a = F._jl(F.meta("tt_access"), {})
    if a.get("t"):
        try:
            _http(API + "oauth/revoke/", urllib.parse.urlencode({"client_key": _keys()[0], "client_secret": _keys()[1], "token": a["t"]}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
        except Exception as e:
            print(f"  (Xưởng phim: gỡ quyền TikTok {type(e).__name__})")
    for k in ("tt_refresh", "tt_access", "tt_channel", "tt_scope", "tt_error"):
        F.set_meta(k, "")
    audit("studio.tiktok.disconnect", "film_meta", "tiktok")
    return jsonify(ok=True)


@ftt.route("/api/admin/studio/tiktok/send/<int:vid>", methods=["POST"])
@require("users.manage")
def admin_send(vid):
    F = _F()
    v = q("SELECT * FROM film_videos WHERE id=? AND status='published'", (vid,), one=True)
    if not v:
        return jsonify(error="Video chưa được duyệt"), 404
    if not connected():
        return jsonify(error="Chưa nối kênh TikTok"), 409
    if sent().get(vid, {}).get("s") not in (None, "FAILED"):
        return jsonify(error="Video này đã gửi sang TikTok rồi"), 409
    try:
        send(v)
    except Exception as e:
        F.set_meta("tt_error", why(e))
        return jsonify(error=why(e)), 502
    F.set_meta("tt_error", "")
    audit("studio.tiktok.send", "film_videos", str(vid), v["title"])
    return jsonify(ok=True)


@ftt.route("/api/admin/studio/tiktok/verify", methods=["PUT"])
@require("users.manage")
def set_verify():
    """Mã xác minh trang web của TikTok: dán tên tệp hoặc nội dung tệp, máy chủ tự phát tệp đó ở gốc trang."""
    s = str((request.get_json(silent=True) or {}).get("code") or "").strip()
    s = re.sub(r"^tiktok-developers-site-verification=|\.txt$", "", s)
    s = re.sub(r"^tiktok", "", s)
    if s and not re.fullmatch(r"[A-Za-z0-9]{8,80}", s):
        return jsonify(error="Mã không đúng dạng"), 400
    _F().set_meta("tt_verify", s)
    audit("studio.tiktok.verify", "film_meta", "tt_verify")
    return jsonify(ok=True, verify=s)


@ftt.route("/tiktok<code>.txt")
def verify_file(code):
    want = _F().meta("tt_verify") if _F().enabled() else ""
    if not want or code != want:
        abort(404)
    return Response("tiktok-developers-site-verification=" + want, mimetype="text/plain")
