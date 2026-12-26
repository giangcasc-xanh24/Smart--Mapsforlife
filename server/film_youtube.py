"""Nối kênh YouTube với xưởng phim: đăng nhập OAuth một lần ở /admin, tự cấu hình kênh chuẩn SEO, tự đăng video đã duyệt rải đều trong ngày, lấy lượt xem về.

Cần YOUTUBE_CLIENT_ID và YOUTUBE_CLIENT_SECRET (Google Cloud → OAuth client loại Web, redirect <trang web>/api/admin/studio/youtube/callback).
Refresh token lưu trong film_meta (không nằm trong settings nên không lộ qua API cấu hình). Video gắn nhãn nội dung tạo bằng AI
(containsSyntheticMedia) vì Linh giống người thật. Mỗi lần chạy làm một việc: đăng một video, hoặc cập nhật lượt xem.
Từ khoá đặt ở thẻ (tags) và từ khoá kênh, không nhồi vào mô tả: chính sách YouTube coi mô tả chép danh sách từ khoá là spam.
"""
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, redirect, request, session

from auth import audit, require
from db import ex, now, q

fyt = Blueprint("film_youtube", __name__)
ICT = timezone(timedelta(hours=7))
SCOPES = "https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/youtube.force-ssl"  # force-ssl: đọc và trả lời bình luận; đăng video, sửa thông tin kênh, danh sách phát, đọc lượt xem
MAX_BYTES = 200 * 1024 * 1024
API = "https://www.googleapis.com/youtube/v3/"
BANNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "assets", "youtube", "banner.jpg")
# Từ khoá anh Giang giao 24/12/2026
KEYWORDS = ["xanh24", "xanh24 go!", "du lịch", "hài hước", "Linh cá sấu", "trợ lý Mai", "Synera group"]
CHANNEL_KEYWORDS = KEYWORDS + ["x24 comedy", "hài ngắn", "du lịch Hà Nội", "phim hài", "trợ lý ảo"]
CHANNEL_DESCR = """Linh cá sấu và trợ lý Mai kể chuyện hài hước về đời thường, ăn uống và du lịch ở Hà Nội. Tập mới mỗi ngày.

X24 Comedy là sân khấu hài ngắn của Xanh24: Linh cá sấu háu ăn và lanh mồm, Mai là trợ lý ảo điềm tĩnh, thật thà tới mức gây cười. Có tập lẻ xem nhanh trong một phút, có bộ phim nhiều tập để theo dõi.

Ngoài đời, trợ lý Mai của Xanh24 Go! chỉ đường, tìm quán ăn, gợi ý sự kiện và lịch trình du lịch, trên điện thoại và trên màn hình kiosk.

Xem đủ các tập: https://www.xanh24.com/films
Hỏi Mai: https://www.xanh24.com

Linh cá sấu và Mai là nhân vật ảo do Xanh24 (Synera Group) sáng tạo, hình ảnh và giọng nói có dùng AI."""


def _keys():
    return os.environ.get("YOUTUBE_CLIENT_ID", "").strip(), os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()


def _base():
    return (os.environ.get("XANH24_PUBLIC_URL") or "https://www.xanh24.com").strip().rstrip("/")


def _redirect_uri():
    return _base() + "/api/admin/studio/youtube/callback"


def _http(url, data=None, headers=None, method=None, timeout=60):
    """Trả (mã, header, thân). Lỗi HTTP không ném để đọc được lý do Google trả về."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers or {}, method=method), timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def _err(code, body):
    try:
        e = json.loads(body).get("error")
        return f"{code}: " + (str(e.get("message")) if isinstance(e, dict) else str(e))[:300]
    except Exception:
        return str(code)


def _token():
    import film_studio as F
    cid, sec = _keys()
    rt = F.meta("yt_refresh")
    if not (cid and sec and rt):
        return ""
    code, _, body = _http("https://oauth2.googleapis.com/token", urllib.parse.urlencode(
        {"client_id": cid, "client_secret": sec, "refresh_token": rt, "grant_type": "refresh_token"}).encode())
    if code != 200:
        F.set_meta("yt_error", "Google từ chối đăng nhập (" + _err(code, body) + "). Bấm Nối lại kênh.")
        raise RuntimeError("Không lấy được quyền YouTube")
    F.set_meta("yt_error", "")
    return json.loads(body)["access_token"]


def status():
    import film_studio as F
    cid, sec = _keys()
    return {"keys": bool(cid and sec), "connected": bool(cid and sec and F.meta("yt_refresh")), "channel": F.meta("yt_channel"), "error": F.meta("yt_error"), "note": F.meta("yt_note"), "comments": comments_state(),
            "setup": F._jl(F.meta("yt_setup"), {}), "descr": CHANNEL_DESCR, "keywords": CHANNEL_KEYWORDS, "redirect": _redirect_uri()}


def comments_state():
    """Các video đang tắt bình luận và video bị YouTube xếp là dành cho trẻ em (loại này YouTube tự khoá bình luận), theo lần đọc gần nhất."""
    import film_studio as F
    st = F._jl(F.meta("yt_cm"), {})
    t = {r["yt_id"]: r["title"] for r in q("SELECT yt_id, title FROM film_videos WHERE yt_id<>''")} if st.get("off") or st.get("kids") else {}
    pick = lambda k: [{"yt_id": i, "title": t[i]} for i in st.get(k) or [] if i in t]
    return {"off": pick("off"), "kids": pick("kids"), "at": st.get("at", 0)}


def comments_off(yid):
    """YouTube vừa từ chối một bình luận: bỏ video khỏi danh sách đã chắc là đang bật, lượt đọc sau hỏi lại."""
    import film_studio as F
    st = F._jl(F.meta("yt_cm"), {})
    if yid in (st.get("ok") or []):
        st["ok"].remove(yid)
        F.set_meta("yt_cm", json.dumps(st))


def _comments_on(tok, yid):
    """Video có đang bật bình luận không. YouTube trả 403 commentsDisabled khi tắt; lỗi khác thì chưa biết (None). Tốn 1 đơn vị hạn mức."""
    code, _, body = _http(API + "commentThreads?part=id&maxResults=1&videoId=" + yid, headers={"Authorization": "Bearer " + tok})
    return True if code == 200 else False if code == 403 and b"commentsDisabled" in body else None


def slots(c):
    """Giờ công chiếu trong ngày: yt_per_day mốc rải đều từ yt_from tới yt_to (phút tính từ 0 giờ)."""
    n, a, b = c["yt_per_day"], c["yt_from"] * 60, c["yt_to"] * 60
    return [round(a + (b - a) * i / max(1, n - 1)) for i in range(n)]


def due(mins, last, t=None):
    """Tới giờ đăng video tiếp theo chưa: hôm nay có mốc đã qua mà từ mốc đó chưa đăng video nào. Lỡ nhiều mốc thì chỉ đăng một video, không dồn cục.
    Không dùng hẹn giờ của YouTube (private + publishAt): video riêng tư không có bình luận, nên lên sóng rồi vẫn bị tắt (24/12/2026)."""
    d = datetime.fromtimestamp(t or now(), ICT)
    m = max((x for x in mins if x <= d.hour * 60 + d.minute), default=None)
    return m is not None and int(d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()) + m * 60 > last


def _call(tok, method, path, body=None):
    code, _, b = _http(API + path, json.dumps(body).encode() if body is not None else None,
                       {"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8"}, method)
    if code >= 300:
        raise RuntimeError("YouTube báo lỗi (" + _err(code, b) + ")")
    return json.loads(b) if b else {}


def _tags(own):
    """Thẻ của video: từ khoá riêng của tập trước, rồi từ khoá chung; tổng ≤ 480 ký tự (YouTube cho 500, thẻ có dấu cách tính thêm 2)."""
    out, n = [], 0
    for t in [_clean(x, 40).replace(",", " ").strip() for x in own][:8] + KEYWORDS:
        k = len(t) + (2 if " " in t else 0) + 1
        if t and t.lower() not in {x.lower() for x in out} and n + k <= 480:
            out.append(t)
            n += k
    return out


def _playlist(tok, key, title, descr):
    """Danh sách phát theo tên cố định, tạo khi chưa có. Mã lưu ở film_meta."""
    import film_studio as F
    pid = F.meta("yt_pl:" + key)
    if not pid:
        pid = _call(tok, "POST", "playlists?part=snippet,status", {"snippet": {"title": _clean(title, 140), "description": _clean(descr, 900), "defaultLanguage": "vi"}, "status": {"privacyStatus": "public"}})["id"]
        F.set_meta("yt_pl:" + key, pid)
    return pid


def setup_channel(tok):
    """Đặt mô tả, từ khoá, quốc gia, ngôn ngữ, ảnh bìa, danh sách phát. Giữ nguyên tên kênh, ảnh đại diện; bản cũ lưu ở yt_old_branding.
    Trả danh sách việc đã làm / chưa làm được."""
    import film_studio as F
    ch = (_call(tok, "GET", "channels?part=brandingSettings&mine=true").get("items") or [None])[0]
    if not ch:
        raise RuntimeError("Tài khoản này chưa có kênh YouTube")
    b = ch.get("brandingSettings") or {}
    if not F.meta("yt_old_branding"):
        F.set_meta("yt_old_branding", json.dumps(b, ensure_ascii=False))
    done, fail = [], []
    c = dict(b.get("channel") or {}, description=CHANNEL_DESCR, country="VN", defaultLanguage="vi",
             keywords=" ".join(f'"{k}"' if " " in k else k for k in CHANNEL_KEYWORDS))
    try:  # lệnh này đặt luôn ảnh bìa; brandingSettings.image bị bỏ qua khi gửi chung với channel
        with open(BANNER, "rb") as f:
            code, _, r = _http("https://youtube.googleapis.com/upload/youtube/v3/channelBanners/insert?uploadType=media", f.read(), {"Authorization": "Bearer " + tok, "Content-Type": "image/jpeg"}, "POST", 120)
        if code != 200:
            raise RuntimeError(_err(code, r))
        done.append("ảnh bìa")
    except Exception as e:
        fail.append(f"ảnh bìa ({e})")
    _call(tok, "PUT", "channels?part=brandingSettings", {"id": ch["id"], "brandingSettings": {"channel": c}})
    done += ["mô tả", "từ khoá", "quốc gia Việt Nam", "ngôn ngữ tiếng Việt"]
    for name, fn in (("khai báo không dành riêng cho trẻ em", lambda: _call(tok, "PUT", "channels?part=status", {"id": ch["id"], "status": {"selfDeclaredMadeForKids": False}})),
                     ("danh sách phát X24 Comedy", lambda: _playlist(tok, "x24", "X24 Comedy | Linh cá sấu và trợ lý Mai", "Các tập hài ngắn của Linh cá sấu và trợ lý ảo Mai, Xanh24.")),
                     ("danh sách phát Linh cá sấu", lambda: _playlist(tok, "linh", "Linh cá sấu | Chuyện hài mỗi ngày", "Linh cá sấu kể chuyện đời thường, ăn uống, du lịch."))):
        try:
            fn()
            done.append(name)
        except Exception as e:
            fail.append(f"{name} ({e})")
    F.set_meta("yt_setup", json.dumps({"at": now(), "done": done, "fail": fail}, ensure_ascii=False))
    return done, fail


def _clean(s, n):
    return re.sub(r"[<>]", "", str(s or ""))[:n]


class Later(Exception):
    """Chưa đăng được vì hết lượt, không phải lỗi của video: để lại hàng chờ, vài giờ sau thử tiếp."""


LIMITS = re.compile(r"uploadLimitExceeded|quotaExceeded|rateLimitExceeded|dailyLimitExceeded")


def _upload(v, tok):
    import film_studio as F
    from media import media_signed_url
    f, s = F._jl(v["files"], {}), q("SELECT format, body FROM film_scripts WHERE id=?", (v["script_id"],), one=True)
    rel = f.get("h") if (s and s["format"] == "long" and f.get("h")) else (f.get("v") or f.get("h"))
    src = media_signed_url((rel or "").replace("/media/", "", 1))
    if not src:
        raise RuntimeError("Không đọc được tệp video trong kho")
    with urllib.request.urlopen(src, timeout=120) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or len(data) < 10000:
        raise RuntimeError("Tệp video quá lớn hoặc rỗng")
    series = q("SELECT title FROM film_series WHERE id=?", (v["series_id"],), one=True) if v["series_id"] else None
    title, tail = _clean(v["title"], 90), f" | {_clean(series['title'], 40)} tập {v['ep_no']}" if series else " | Linh cá sấu"
    b = F._jl(s["body"], {}) if s else {}
    news = b.get("news") if b.get("genre") == "tam" else None
    if news:
        import film_news
        tail = " | " + film_news.SHOW
    title += tail if len(title + tail) <= 100 else ""
    descr = _clean(v["descr"], 3000) + (_clean(film_news.credit(news), 1500) if news else "") + (f"\n\nLinh cá sấu và trợ lý Mai của Xanh24 kể chuyện hài hước mỗi ngày.\nXem đủ các tập: {_base()}/films?v={v['id']}&utm_source=youtube\nHỏi trợ lý Mai: {_base()}"
                                        "\n\nLinh và Mai là nhân vật ảo do Xanh24 sáng tạo, có dùng AI.\n#Xanh24 #LinhCaSau #HaiHuoc")
    meta = {"snippet": {"title": title[:100], "description": descr, "tags": _tags(F._jl(v["tags"], [])), "categoryId": "23", "defaultLanguage": "vi", "defaultAudioLanguage": "vi"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    H = {"Authorization": "Bearer " + tok}
    code, hd, body = _http("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(),
                           {**H, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(data))})
    loc = hd.get("Location")
    if code != 200 or not loc:
        if LIMITS.search(body.decode("utf-8", "replace")):
            raise Later("YouTube tạm hết lượt đăng trong ngày (" + _err(code, body) + ")")
        raise RuntimeError("YouTube không nhận video (" + _err(code, body) + ")")
    code, _, body = _http(loc, data, {**H, "Content-Type": "video/mp4"}, "PUT", 240)
    if code not in (200, 201):
        raise RuntimeError("Tải lên YouTube lỗi (" + _err(code, body) + ")")
    return json.loads(body)["id"]


def step():
    """Gọi từ cron của xưởng phim. Trả mô tả việc đã làm, hoặc None."""
    import film_studio as F
    c = F.cfg()
    if not c["youtube"] or not status()["connected"]:
        return None
    # Đang tải dở mà máy chủ chết: không tự đăng lại (tránh trùng video), báo lỗi để người bấm Thử lại sau khi xem kênh
    ex("UPDATE film_videos SET yt_state='error', yt_error='Lần đăng trước bị ngắt giữa chừng. Kiểm tra YouTube Studio rồi bấm Thử lại.' WHERE yt_state='uploading' AND updated_at<?", (now() - 900,))
    last = q("SELECT MAX(yt_at) t FROM film_videos WHERE yt_id<>''", one=True)["t"] or 0
    v = None if F._int(F.meta("yt_pause", "0"), 0, 1 << 40) > now() or not due(slots(c), last) else q("SELECT v.*, s.body FROM film_videos v LEFT JOIN film_scripts s ON s.id=v.script_id WHERE v.status='published' AND v.yt_id='' AND v.yt_state='' "
      "AND v.id NOT IN (SELECT id FROM film_videos WHERE " + F.OLD_STAGE + ") "      # bản dựng cũ: chờ dựng lại
      "AND NOT EXISTS (SELECT 1 FROM film_videos p WHERE p.series_id=v.series_id AND p.ep_no<v.ep_no AND p.status='published' AND p.yt_id='' AND p.yt_state='') "      # phim nhiều tập: đúng thứ tự
      # YouTube chỉ nhận khoảng 10 video mỗi ngày: chuyện thời sự còn nóng trước, rồi tập điểm cao nhất; tập quá cũ tự lùi (mỗi 4 ngày chờ trừ 1 điểm)
      "ORDER BY CASE WHEN s.body LIKE ? AND v.published_at>? THEN 0 ELSE 1 END, COALESCE(s.score,100)-(?-v.published_at)/345600 DESC, v.published_at, v.id LIMIT 1", ('%"genre": "tam"%', now() - 3 * 86400, now()), one=True)
    if v and F._rowcount("UPDATE film_videos SET yt_state='uploading', updated_at=? WHERE id=? AND yt_state=''", (now(), v["id"])) == 1:
        try:
            tok = _token()
            yid, at = _upload(v, tok), now()
        except Later as e:
            ex("UPDATE film_videos SET yt_state='' WHERE id=?", (v["id"],))
            F.set_meta("yt_pause", now() + 3 * 3600)
            F.set_meta("yt_note", str(e)[:300])
            return {"step": "youtube", "wait": str(e)[:200]}
        except Exception as e:
            ex("UPDATE film_videos SET yt_state='error', yt_error=? WHERE id=?", (str(e)[:300], v["id"]))
            raise
        ex("UPDATE film_videos SET yt_id=?, yt_at=?, yt_state='done', yt_error='', updated_at=? WHERE id=?", (yid, at, now(), v["id"]))
        F.set_meta("yt_note", "")
        try:  # xếp vào danh sách phát; hỏng thì bỏ qua, video đã lên rồi
            s = q("SELECT title, premise FROM film_series WHERE id=?", (v["series_id"],), one=True) if v["series_id"] else None
            pid = _playlist(tok, f"s{v['series_id']}", s["title"] + " | X24 Comedy", s["premise"]) if s else \
                _playlist(tok, "tam", "Tám chuyện xã hội | X24 Comedy", "Linh cá sấu hóng hớt, Mai đính chính: chuyện có thật đang được bàn tán, kể theo kiểu hài.") if '"genre": "tam"' in (v["body"] or "") else F.meta("yt_pl:" + v["channel"])
            if pid:
                _call(tok, "POST", "playlistItems?part=snippet", {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": yid}}})
        except Exception as e:
            print(f"  (Xưởng phim: danh sách phát {type(e).__name__}: {e})")
        return {"step": "youtube", "title": v["title"], "at": at}
    if now() - F._int(F.meta("yt_stats_at", "0"), 0, 1 << 40) > 2 * 3600 or not F.meta("yt_cm"):
        F.set_meta("yt_stats_at", now())
        rows = q("SELECT id, yt_id FROM film_videos WHERE yt_id<>'' ORDER BY published_at DESC LIMIT 200")
        tok, n, off, kids, ok = _token() if rows else "", 0, [], [], []
        sure = set(F._jl(F.meta("yt_cm"), {}).get("ok") or [])      # đã hỏi thẳng và chắc là đang bật: không hỏi lại
        for i in range(0, len(rows), 50):
            ids = {r["yt_id"]: r["id"] for r in rows[i:i + 50]}
            code, _, body = _http("https://www.googleapis.com/youtube/v3/videos?part=statistics,status&maxResults=50&id=" + ",".join(ids), headers={"Authorization": "Bearer " + tok})
            if code != 200:
                raise RuntimeError("Không lấy được lượt xem (" + _err(code, body) + ")")
            for it in json.loads(body).get("items") or []:
                st = it.get("statistics") or {}
                ex("UPDATE film_videos SET yt_views=?, yt_likes=? WHERE id=?", (int(st.get("viewCount") or 0), int(st.get("likeCount") or 0), ids[it["id"]]))
                n += 1
                if (it.get("status") or {}).get("madeForKids"):
                    kids.append(it["id"])
                on = "commentCount" in st         # số bình luận chỉ là dấu hiệu, video mới thì hỏi thẳng cho chắc
                if on and it["id"] not in sure:
                    on = _comments_on(tok, it["id"])
                if on:
                    ok.append(it["id"])
                if on is False:
                    off.append(it["id"])
                elif on:                          # vừa được bật lại: các câu đang giữ được đăng bù ngay, không chờ 6 giờ
                    ex("UPDATE film_site_comments SET note='' WHERE yt_state='wait' AND note<>'' AND video_id=?", (ids[it["id"]],))
        F.set_meta("yt_cm", json.dumps({"off": off, "kids": kids, "ok": ok, "at": now()}))
        try:
            _channel(tok or _token())
        except Exception as e:
            print(f"  (Xưởng phim: thống kê kênh {type(e).__name__}: {e})")
        return {"step": "stats", "n": n} if rows else None
    return None


# ------------------------------------------------------------------ số liệu cho KPI
def analytics_state():
    """Đã được phép đọc YouTube Analytics (tỷ lệ xem, người đăng ký, lượt từ tìm kiếm) chưa."""
    import film_studio as F
    return {"granted": "yt-analytics" in F.meta("yt_scope"), "error": F.meta("yt_an_error"), "connected": bool(F.meta("yt_refresh"))}


def channel_stats():
    import film_studio as F
    return F._jl(F.meta("yt_stats"), {})


def _report(tok, **p):
    code, _, body = _http("https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode({"ids": "channel==MINE", **p}), headers={"Authorization": "Bearer " + tok})
    if code != 200:
        raise RuntimeError(_err(code, body))
    return json.loads(body).get("rows") or []


def _channel(tok):
    """Số đăng ký, lượt xem của kênh; nếu có quyền Analytics thì thêm tỷ lệ xem, đăng ký mới, lượt từ tìm kiếm của 5 ngày gần nhất."""
    import film_kpi
    import film_studio as F
    it = (_call(tok, "GET", "channels?part=statistics&mine=true").get("items") or [{}])[0].get("statistics") or {}
    st = {"subs": int(it.get("subscriberCount") or 0), "views": int(it.get("viewCount") or 0), "videos": int(it.get("videoCount") or 0), "at": now()}
    if analytics_state()["granted"]:
        try:
            t = F.day_of()
            a, z = film_kpi.day_add(t, -5), t
            day = {r[0]: {"keep": round(float(r[1] or 0), 1) or None, "subs": int(r[2] or 0)} for r in _report(tok, startDate=a, endDate=z, dimensions="day", metrics="averageViewPercentage,subscribersGained")}
            for r in _report(tok, startDate=a, endDate=z, dimensions="day,insightTrafficSourceType", metrics="views"):
                if r[0] in day:
                    day[r[0]]["search"] = day[r[0]].get("search", 0) + (int(r[2] or 0) if r[1] == "YT_SEARCH" else 0)
            for d, v in day.items():
                film_kpi.add_late(d, v)
            st["views90"] = sum(int(r[0] or 0) for r in _report(tok, startDate=film_kpi.day_add(t, -90), endDate=z, metrics="views"))
            ids = {r["yt_id"]: r for r in q("SELECT id, yt_id, files FROM film_videos WHERE yt_id<>'' ORDER BY id DESC LIMIT 200")}
            for r in _report(tok, startDate=film_kpi.day_add(t, -28), endDate=z, dimensions="video", metrics="views,averageViewPercentage", sort="-views", maxResults=200):
                v = ids.get(r[0])
                if v:   # để bước bài học biết tập nào giữ người xem
                    f = F._jl(v["files"], {})
                    f["qc"] = dict(f.get("qc") or {}, keep=round(float(r[2] or 0)))
                    ex("UPDATE film_videos SET files=? WHERE id=?", (F._dj(f), v["id"]))
            F.set_meta("yt_an_error", "")
        except Exception as e:
            F.set_meta("yt_an_error", str(e)[:300])
    F.set_meta("yt_stats", json.dumps(st))


def hot_titles():
    """Tiêu đề video ngắn tiếng Việt nhiều người xem 5 ngày qua, thể loại hài. Hai lượt tìm mỗi ngày (hạn mức 100)."""
    import film_studio as F
    if not F.meta("yt_refresh"):
        return []
    tok, out = _token(), []
    since = datetime.fromtimestamp(now() - 5 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for word in ("hài", "tình huống đời thường"):
        j = _call(tok, "GET", "search?" + urllib.parse.urlencode({"part": "snippet", "type": "video", "videoDuration": "short", "regionCode": "VN", "relevanceLanguage": "vi", "order": "viewCount", "maxResults": 25, "publishedAfter": since, "q": word}))
        out += [_clean((x.get("snippet") or {}).get("title"), 110) for x in j.get("items") or []]
    return [t for t in dict.fromkeys(out) if t]


@fyt.route("/api/admin/studio/youtube/connect", methods=["POST"])
@require("users.manage")
def connect_url():
    cid, sec = _keys()
    if not (cid and sec):
        return jsonify(error="Chưa có YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET trên máy chủ"), 409
    session["yt_state"] = st = secrets.token_urlsafe(24)
    return jsonify(url="https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(
        {"client_id": cid, "redirect_uri": _redirect_uri(), "response_type": "code", "scope": SCOPES, "access_type": "offline", "prompt": "consent", "state": st}))


@fyt.route("/api/admin/studio/youtube/callback")
def callback():
    """Google trả về đây. Chỉ nhận khi trùng mã state vừa phát cho đúng phiên quản trị đã bấm nút (connect_url kiểm quyền)."""
    import film_studio as F
    st = session.pop("yt_state", "")
    if not st or not secrets.compare_digest(st, request.args.get("state") or "") or not F.enabled():
        return redirect("/admin#/film/ket-noi")
    cid, sec = _keys()
    code, _, body = _http("https://oauth2.googleapis.com/token", urllib.parse.urlencode(
        {"code": request.args.get("code") or "", "client_id": cid, "client_secret": sec, "redirect_uri": _redirect_uri(), "grant_type": "authorization_code"}).encode())
    j = json.loads(body) if code == 200 else {}
    if not j.get("refresh_token"):
        F.set_meta("yt_error", "Chưa nối được kênh: " + (_err(code, body) if code != 200 else "Google không trả quyền dài hạn"))
        return redirect("/admin#/film/ket-noi")
    code, _, body = _http("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", headers={"Authorization": "Bearer " + j["access_token"]})
    it = (json.loads(body).get("items") or [{}])[0] if code == 200 else {}
    F.set_meta("yt_refresh", j["refresh_token"])
    F.set_meta("yt_scope", j.get("scope") or "")
    F.set_meta("yt_an_error", "")
    F.set_meta("yt_channel_id", it.get("id") or "")
    F.set_meta("yt_channel", (it.get("snippet") or {}).get("title") or "Kênh YouTube")
    F.set_meta("yt_error", "")
    audit("studio.youtube.connect", "film_meta", "youtube", F.meta("yt_channel"))
    try:  # anh Giang 24/12: nối xong thì cấu hình lại kênh theo chuẩn SEO
        setup_channel(j["access_token"])
    except Exception as e:
        F.set_meta("yt_error", f"Đã nối kênh nhưng chưa cấu hình được: {e}"[:300])
    return redirect("/admin#/film/ket-noi")


@fyt.route("/api/admin/studio/youtube/setup", methods=["POST"])
@require("users.manage")
def setup():
    try:
        tok = _token()
        if not tok:
            return jsonify(error="Chưa nối kênh YouTube"), 409
        done, fail = setup_channel(tok)
    except Exception as e:
        return jsonify(error=str(e)[:300]), 502
    audit("studio.youtube.setup", "film_meta", "youtube", ", ".join(done)[:200])
    return jsonify(ok=True, done=done, fail=fail)


@fyt.route("/api/admin/studio/youtube", methods=["DELETE"])
@require("users.manage")
def disconnect():
    import film_studio as F
    F.set_meta("yt_refresh", "")
    F.set_meta("yt_channel", "")
    audit("studio.youtube.disconnect", "film_meta", "youtube")
    return jsonify(ok=True)
