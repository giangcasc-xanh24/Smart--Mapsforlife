"""Nút thích và bình luận ngay trên trang Films (xanh24.com/films) (Giang 24/12/2026).

Người xem không cần đăng nhập: mỗi máy có một mã ngẫu nhiên trong cookie, bảng chỉ giữ mã băm.
Bình luận → Mai phân loại và trả lời bằng đúng bộ não ở film_comments.think → đạt thì hiện công khai, câu nhạy cảm chờ anh Giang, câu tục và spam không hiện.
Rồi kênh YouTube đăng lại bình luận đó dưới đúng video, ghi rõ tên người viết và là ý từ Films Xanh24, kèm trả lời của Mai. YouTube không có cách nào
đăng hộ dưới tên người xem khi họ chưa đăng nhập Google. Đăng một cặp tốn 100 trong 10.000 đơn vị API mỗi ngày nên có trần cm_sync_per_day.
Người viết xoá thì bình luận mất ở cả hai nơi. film_comments.fetch bỏ qua lời của chính kênh nên không bị vòng lặp.
"""
import hashlib
import re
import secrets
import urllib.parse

from flask import Blueprint, jsonify, request

from auth import audit, require
from db import ex, now, q

fsoc = Blueprint("film_social", __name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS film_likes(
  video_id INTEGER NOT NULL,
  who TEXT NOT NULL,
  at INTEGER DEFAULT 0,
  PRIMARY KEY(video_id, who)
);
CREATE TABLE IF NOT EXISTS film_site_comments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL,
  who TEXT NOT NULL,
  name TEXT DEFAULT '',
  text TEXT DEFAULT '',
  kind TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'new',
  reply TEXT DEFAULT '', replied_at INTEGER DEFAULT 0,
  idea TEXT DEFAULT '',
  note TEXT DEFAULT '',
  tries INTEGER DEFAULT 0,
  yt_state TEXT DEFAULT '', yt_thread TEXT DEFAULT '', yt_reply TEXT DEFAULT '', yt_at INTEGER DEFAULT 0, yt_tries INTEGER DEFAULT 0,
  created_at INTEGER, updated_at INTEGER, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_site_comments_v ON film_site_comments(video_id, status);
CREATE INDEX IF NOT EXISTS film_site_comments_s ON film_site_comments(status, created_at)
"""
TABLES = ("film_likes", "film_site_comments")
# status: new → thinking → shown | hold | skipped; hidden = anh Giang ẩn; deleted = người viết xoá, còn chờ gỡ trên YouTube
# yt_state: wait → posting → half (đã có bình luận, thiếu trả lời) → done | off | error
STATUS = ("new", "thinking", "shown", "hold", "skipped", "hidden", "deleted")
COOKIE, PER_DAY, AI_PER_DAY, BATCH, WAIT_DAYS = "x24v", 15, 150, 8, 7
FAKE = re.compile(r"\b(mai|xanh ?24|x24|admin|quản trị|linh cá sấu|synera)\b", re.I)     # không cho đặt tên giả làm Mai hoặc Xanh24


def _F():
    import film_studio
    return film_studio


def _C():
    import film_comments
    return film_comments


def _who():
    c = request.cookies.get(COOKIE) or ""
    return hashlib.sha256(("films:" + c).encode()).hexdigest()[:32] if re.fullmatch(r"[0-9a-f]{32}", c) else ""


def _with_who(make):
    """Chạy make(who); máy chưa có mã thì cấp mã mới."""
    who, new = _who(), ""
    if not who:
        new = secrets.token_hex(16)
        who = hashlib.sha256(("films:" + new).encode()).hexdigest()[:32]
    res = make(who)
    if new and not isinstance(res, tuple):
        res.set_cookie(COOKIE, new, max_age=365 * 86400, samesite="Lax", secure=request.is_secure, httponly=True)
    return res


def _rate(kind, n, per):
    import x24_guest
    return x24_guest._rate_ok(f"film-{kind}:{x24_guest._ip()}", n, per)


def _video(vid):
    F = _F()
    return q("SELECT * FROM film_videos WHERE id=? AND status='published'", (vid,), one=True) if F.enabled() else None


def counts(ids):
    """Số thích và số bình luận đang hiện của các phim: {id: (thích, bình luận)}."""
    if not ids:
        return {}
    m = ",".join("?" * len(ids))
    a = {r["video_id"]: r["n"] for r in q(f"SELECT video_id, COUNT(*) n FROM film_likes WHERE video_id IN ({m}) GROUP BY video_id", tuple(ids))}
    b = {r["video_id"]: r["n"] for r in q(f"SELECT video_id, COUNT(*) n FROM film_site_comments WHERE status='shown' AND video_id IN ({m}) GROUP BY video_id", tuple(ids))}
    return {i: (a.get(i, 0), b.get(i, 0)) for i in ids}


def ideas():
    return [r["idea"] for r in q("SELECT idea FROM film_site_comments WHERE idea<>'' AND status='shown' AND created_at>? ORDER BY created_at DESC LIMIT 20", (now() - 7 * 86400,))]


# ------------------------------------------------------------------ đề xuất phim
def _traits(v):
    """Đặc điểm của một phim để so với phim người xem đã thích: bộ phim, thể loại, kênh, tính năng, bối cảnh, từ khoá."""
    F = _F()
    b = F._jl(v["body"], {})
    out = {("kieu", b.get("genre") or "hai"): 1.0, ("kenh", v["channel"]): .3}
    if v["series_id"]:
        out[("bo", v["series_id"])] = 1.6
    if v["feature"] and v["feature"] != "khong":
        out[("viec", v["feature"])] = .8
    if b.get("place"):
        out[("canh", b["place"])] = .3
    for w in F._words(" ".join(str(t) for t in F._jl(v["tags"], [])[:8])):
        out[("tu", w)] = .35
    return out


def recommend(who, n, have=(), seen=(), fin=(), show="", rnd=None):
    """n phim kế tiếp: ngẫu nhiên có trọng số. Phim giống phim đã thích hoặc đã xem hết lên trước, phim mới và phim nhiều người thích được cộng điểm,
    phim đã xem thì lùi lại, và cứ 4 phim có 1 phim chọn hoàn toàn ngẫu nhiên để người xem gặp tuyến mới. have = phim trang đã tải, không trả lại."""
    import math
    import random
    F, rnd, t = _F(), rnd or random.Random(), now()
    rows = [v for v in q("SELECT v.*, s.body, s.feature FROM film_videos v LEFT JOIN film_scripts s ON s.id=v.script_id WHERE v.status='published' ORDER BY v.published_at DESC, v.id DESC LIMIT 500")]
    if show:
        rows = [v for v in rows if F._jl(v["body"], {}).get("genre") == show]
    tr = {v["id"]: _traits(v) for v in rows}
    liked = {r["video_id"] for r in q("SELECT video_id FROM film_likes WHERE who=? ORDER BY at DESC LIMIT 100", (who,))} if who else set()
    taste = {}
    for i, w in [(i, 1.0) for i in liked] + [(i, .35) for i in fin if i not in liked]:
        for k, x in (tr.get(i) or {}).items():
            taste[k] = taste.get(k, 0) + w * x
    top = max(taste.values(), default=0)
    lk = counts([v["id"] for v in rows])
    seen, have = set(seen), set(have)

    def base(v):
        age = max(0, t - (v["published_at"] or 0)) / 86400
        news = F._jl(v["body"], {}).get("genre") == "tam"      # chuyện thời sự nguội nhanh hơn chuyện hài thường
        s = 1.2 * math.exp(-age / (2 if news else 10)) - (1.5 if news and age > 7 else 0)
        s += .12 * math.log1p((v["views"] or 0) + (v["yt_views"] or 0)) + .25 * math.log1p(lk[v["id"]][0] + (v["yt_likes"] or 0))
        if top:
            mine = tr[v["id"]]
            s += 2.2 * sum(x * taste.get(k, 0) / top for k, x in mine.items()) / sum(mine.values())
        return s - (2.5 if v["id"] in seen or v["id"] in liked else 0) + rnd.random() * 1.4
    pool = sorted(((base(v), v) for v in rows if v["id"] not in have), key=lambda x: -x[0])
    out = []
    while pool and len(out) < n:
        if len(out) % 4 == 3:
            fresh = [i for i, (_, v) in enumerate(pool) if v["id"] not in seen and v["id"] not in liked]
            i = rnd.choice(fresh) if fresh else 0
        else:       # tránh hai phim liền nhau cùng một bộ
            i = next((i for i, (_, v) in enumerate(pool[:12]) if not out or not v["series_id"] or v["series_id"] != out[-1]["series_id"]), 0)
        out.append(pool.pop(i)[1])
    return out, bool(pool)


# ------------------------------------------------------------------ Mai trả lời
def answer(rows):
    """Mai đọc và trả lời các bình luận đang 'new'. Mỗi câu chỉ một lượt máy chủ được giữ."""
    F, C = _F(), _C()
    t = now()
    rows = [r for r in rows if F._rowcount("UPDATE film_site_comments SET status='thinking', tries=tries+1, updated_at=? WHERE id=? AND status='new'", (t, r["id"])) == 1]
    if not rows:
        return 0
    try:
        res = C.think([{"id": r["id"], "yt_id": r["video_id"], "prev": "", "text": r["text"]} for r in rows])
    except Exception as e:
        for r in rows:
            last = r["tries"] + 1 >= 3
            ex("UPDATE film_site_comments SET status=?, note=? WHERE id=? AND status='thinking'", ("hold" if last else "new", "Mai chưa trả lời được, anh xem giúp" if last else str(e)[:200], r["id"]))
        raise
    auto, n = F.cfg()["cm_auto"], 0
    for r in rows:
        o = res.get(r["id"])
        if not o:     # để lượt sau; quá 3 lần thì chờ người xem
            ex("UPDATE film_site_comments SET status=? WHERE id=? AND status='thinking'", ("hold" if r["tries"] + 1 >= 3 else "new", r["id"]))
            continue
        text, bad = C.safe_reply(o["reply"])
        st, note = {"skip": "skipped", "hold": "hold"}.get(o["act"], "shown"), o["note"]
        if st == "shown" and C.CONTACT.search(r["text"] + " " + r["name"]):
            st, note = "hold", "Bình luận có đường dẫn hoặc số liên hệ"
        if st == "shown" and (bad or not auto):
            st, note = "hold", note or (f"Giữ lại vì {bad}" if bad else "Chờ anh duyệt")
        idea = "" if st != "shown" or F.BANNED.search(o["idea"]) or C.CONTACT.search(o["idea"]) else o["idea"]
        n += F._rowcount("UPDATE film_site_comments SET status=?, kind=?, reply=?, replied_at=?, idea=?, note=?, yt_state=?, updated_at=? WHERE id=? AND status='thinking'",
                         (st, o["kind"], "" if st == "skipped" else text, now() if st == "shown" else 0, idea, note, "wait" if st == "shown" else "", now(), r["id"]))
    return n


def _ai_left():
    import film_kpi
    return AI_PER_DAY - q("SELECT COUNT(*) n FROM film_site_comments WHERE tries>0 AND updated_at>=?", (film_kpi.bounds(_F().day_of())[0],), one=True)["n"]


# ------------------------------------------------------------------ đưa lên YouTube
OFF = "Video này đang tắt bình luận trên YouTube"
OFF_RE = re.compile(r"disabled|tắt bình luận|could not be created due to insufficient permissions", re.I)   # YouTube trả lời câu thứ ba khi video tắt bình luận


def _gone(e):
    return bool(re.search(r"404|not ?found|could not be found", str(e), re.I))


def _remove(tok, r):
    """Gỡ bình luận đã đưa lên YouTube (xoá cả trả lời của Mai bên dưới)."""
    import film_youtube as Y
    try:
        Y._call(tok, "DELETE", "comments?" + urllib.parse.urlencode({"id": r["yt_thread"]}))
    except RuntimeError as e:
        if not _gone(e):
            raise
    ex("UPDATE film_site_comments SET yt_thread='', yt_reply='', yt_state='off' WHERE id=?", (r["id"],))


def sync(c):
    import film_kpi
    import film_youtube as Y
    F, C = _F(), _C()
    if not Y.status()["connected"] or not C.granted():
        return 0
    t = now()
    # máy chủ chết giữa chừng: không biết đã đăng chưa nên không đăng lại, tránh trùng
    ex("UPDATE film_site_comments SET yt_state='error', note='Lần đăng lên YouTube bị ngắt giữa chừng' WHERE yt_state='posting' AND updated_at<?", (t - 900,))
    # trước 25/12/2026 câu bị YouTube từ chối cũng bị ghi nhầm là "ngắt giữa chừng": chưa có mã bình luận thì xếp hàng lại
    ex("UPDATE film_site_comments SET yt_state='wait', yt_tries=0, note='' WHERE yt_state='error' AND yt_thread='' AND note='Lần đăng lên YouTube bị ngắt giữa chừng' AND updated_at<1798174800")
    ex("UPDATE film_site_comments SET yt_state='off' WHERE yt_state='wait' AND created_at<?", (t - WAIT_DAYS * 86400,))
    # video tắt bình luận: giữ câu đó, 6 giờ thử lại một lần, anh Giang bật lên là tự đăng bù
    ex("UPDATE film_site_comments SET yt_state='wait', yt_tries=0, note=? WHERE yt_state='error' AND yt_thread='' AND note LIKE ?", (OFF, "%could not be created due to insufficient permissions%"))
    gone = q("SELECT * FROM film_site_comments WHERE status IN ('deleted','hidden') AND yt_thread<>'' AND yt_state<>'posting' LIMIT 20")
    rows = []
    if c["cm_sync"]:
        left = c["cm_sync_per_day"] - q("SELECT COUNT(*) n FROM film_site_comments WHERE yt_at>=?", (film_kpi.bounds(F.day_of())[0],), one=True)["n"]
        rows = q("SELECT s.*, v.yt_id FROM film_site_comments s JOIN film_videos v ON v.id=s.video_id WHERE s.status='shown' AND v.status='published' AND v.yt_id<>'' AND v.yt_at<=? "
                 "AND (s.yt_state='half' AND s.yt_tries<4 OR s.yt_state='wait' AND ?>0 AND (s.note<>? OR s.updated_at<?)) ORDER BY s.created_at LIMIT ?", (t, left, OFF, t - 6 * 3600, max(1, min(BATCH, left)))) if left > 0 else []
    if not gone and not rows:
        return 0
    tok, n = Y._token(), 0
    for r in gone:
        _remove(tok, r)
    for r in rows:
        if F._rowcount("UPDATE film_site_comments SET yt_state='posting', yt_tries=yt_tries+1, updated_at=? WHERE id=? AND status='shown' AND yt_state=?", (now(), r["id"], r["yt_state"])) != 1:
            continue
        th = r["yt_thread"]
        try:
            if not th:
                j = Y._call(tok, "POST", "commentThreads?part=snippet", {"snippet": {"videoId": r["yt_id"], "topLevelComment": {"snippet": {"textOriginal": Y._clean(f"{r['name']} bình luận ở Films Xanh24: {r['text']}", 900)}}}})
                th = j.get("id") or ""
                ex("UPDATE film_site_comments SET yt_thread=?, yt_at=? WHERE id=?", (th, now(), r["id"]))
            j = Y._call(tok, "POST", "comments?part=snippet", {"snippet": {"parentId": th, "textOriginal": r["reply"] + C.SIGN}})
            ex("UPDATE film_site_comments SET yt_state='done', note='', yt_reply=? WHERE id=?", (j.get("id") or "", r["id"]))
            n += 1
        except RuntimeError as e:
            off = OFF_RE.search(str(e)) and not th
            st = "wait" if off else "half" if th else "wait" if r["yt_tries"] < 3 else "error"
            ex("UPDATE film_site_comments SET yt_state=?, yt_tries=?, note=? WHERE id=?", (st, 0 if off else r["yt_tries"] + 1, OFF if off else str(e)[:200], r["id"]))
            if off:
                Y.comments_off(r["yt_id"])
            if not off:
                raise       # hết hạn mức hoặc mất quyền: dừng, lượt sau làm tiếp
    return n


def step():
    """Chạy cùng cron bình luận 10 phút một lần: trả lời nốt câu còn sót, rồi đưa lên YouTube."""
    F = _F()
    c, t = F.cfg(), now()
    ex("UPDATE film_site_comments SET status='new' WHERE status='thinking' AND updated_at<? AND tries<3", (t - 300,))
    ex("UPDATE film_site_comments SET status='hold' WHERE status='thinking' AND updated_at<?", (t - 300,))
    ex("DELETE FROM film_site_comments WHERE (status='deleted' AND yt_thread='' AND yt_state<>'posting') OR (status='skipped' AND created_at<?)", (t - 30 * 86400,))
    n, err = 0, None
    if c["cm_site"]:
        rows = q("SELECT * FROM film_site_comments WHERE status='new' AND tries<3 AND created_at<? ORDER BY created_at LIMIT ?", (t - 60, min(BATCH, _ai_left()))) if _ai_left() > 0 else []
        try:
            n = answer(rows)
        except Exception as e:
            err = e
    up = sync(c)
    if err:
        raise err
    return {"answered": n, "youtube": up} if n or up else None


# ------------------------------------------------------------------ API công khai
def _out(r, who):
    mine = r["who"] == who
    return {"id": r["id"], "name": r["name"], "text": r["text"], "at": r["created_at"], "reply": r["reply"] if r["status"] == "shown" else "", "mine": mine,
            "state": {"shown": "", "new": "wait", "thinking": "wait", "hold": "hold"}.get(r["status"], "no")}


@fsoc.route("/api/public/films/<int:vid>/like", methods=["POST"])
def like(vid):
    if not _video(vid):
        return jsonify(error="Không có phim này"), 404
    if not _rate("like", 60, 60):
        return jsonify(error="Bạn bấm hơi nhanh, thử lại sau một phút"), 429
    on = (request.get_json(silent=True) or {}).get("on") is not False

    def make(who):
        if on:
            ex("INSERT INTO film_likes(video_id,who,at) VALUES(?,?,?) ON CONFLICT(video_id,who) DO NOTHING", (vid, who, now()))
        else:
            ex("DELETE FROM film_likes WHERE video_id=? AND who=?", (vid, who))
        return jsonify(ok=True, on=on, likes=likes(vid))
    return _with_who(make)


def likes(vid):
    v = q("SELECT yt_likes FROM film_videos WHERE id=?", (vid,), one=True)
    return counts([vid])[vid][0] + ((v and v["yt_likes"]) or 0)


@fsoc.route("/api/public/films/<int:vid>/comments")
def comments(vid):
    v = _video(vid)
    if not v:
        return jsonify(error="Không có phim này"), 404
    who = _who()
    rows = q("SELECT * FROM film_site_comments WHERE video_id=? AND (status='shown' OR (who=? AND status IN ('new','thinking','hold','skipped'))) ORDER BY created_at DESC, id DESC LIMIT 100", (vid, who or "-"))
    res = jsonify(items=[_out(r, who) for r in rows], on=_F().cfg()["cm_site"], yt=_F()._live_yt(v))
    res.headers["Cache-Control"] = "no-store"
    return res


@fsoc.route("/api/public/films/<int:vid>/comments", methods=["POST"])
def comment_add(vid):
    F, C = _F(), _C()
    if not _video(vid):
        return jsonify(error="Không có phim này"), 404
    if not F.cfg()["cm_site"]:
        return jsonify(error="Phần bình luận đang tạm đóng"), 403
    d = request.get_json(silent=True) or {}
    clean = lambda s: re.sub(r"\s+", " ", re.sub(r"[<>\x00-\x1f\u200b-\u200f\u202a-\u202e]", " ", str(s or ""))).strip()
    name, text = clean(d.get("name")) or "Khách", clean(d.get("text"))
    if not 2 <= len(text) <= 500:
        return jsonify(error="Bình luận cần từ 2 tới 500 ký tự"), 400
    if len(name) > 30 or FAKE.search(name) or F.BANNED.search(name) or C.CONTACT.search(name):
        return jsonify(error="Bạn chọn tên khác nhé, tối đa 30 ký tự"), 400
    if not _rate("cm", 6, 600):
        return jsonify(error="Bạn gửi hơi nhanh, nghỉ vài phút rồi viết tiếp nhé"), 429

    def make(who):
        if q("SELECT COUNT(*) n FROM film_site_comments WHERE who=? AND created_at>?", (who, now() - 86400), one=True)["n"] >= PER_DAY:
            return jsonify(error="Hôm nay bạn đã viết nhiều rồi, mai viết tiếp nhé"), 429
        if q("SELECT 1 x FROM film_site_comments WHERE who=? AND video_id=? AND text=? AND status<>'deleted'", (who, vid, text), one=True):
            return jsonify(error="Bạn đã gửi câu này rồi"), 409
        ex("INSERT INTO film_site_comments(video_id,who,name,text,created_at,updated_at) VALUES(?,?,?,?,?,?)", (vid, who, name, text, now(), now()))
        r = q("SELECT * FROM film_site_comments WHERE who=? AND video_id=? ORDER BY id DESC LIMIT 1", (who, vid), one=True)
        return jsonify(ok=True, item=_out(r, who))
    return _with_who(make)


def _mine(cid):
    who = _who()
    return q("SELECT * FROM film_site_comments WHERE id=? AND who=? AND status<>'deleted'", (cid, who), one=True) if who and _F().enabled() else None


@fsoc.route("/api/public/films/comments/<int:cid>/mai", methods=["POST"])
def comment_mai(cid):
    """Trang gọi ngay sau khi gửi để Mai trả lời trong vài giây; trang đóng sớm thì cron làm nốt."""
    r = _mine(cid)
    if not r:
        return jsonify(error="Không có bình luận này"), 404
    if r["status"] == "new" and r["tries"] < 3 and _F().cfg()["cm_site"] and _ai_left() > 0:
        try:
            answer([r])
        except Exception as e:
            print(f"  (Bình luận Films: {type(e).__name__}: {e})")
    r = _mine(cid)
    return jsonify(item=_out(r, r["who"])) if r else (jsonify(error="Không có bình luận này"), 404)


@fsoc.route("/api/public/films/comments/<int:cid>", methods=["DELETE"])
def comment_del(cid):
    r = _mine(cid)
    if not r:
        return jsonify(error="Không có bình luận này"), 404
    # xoá nội dung ngay; dòng trống còn lại để cron gỡ bản trên YouTube rồi mới mất hẳn
    ex("UPDATE film_site_comments SET status='deleted', name='', text='', reply='', idea='', note='', updated_at=? WHERE id=?", (now(), cid))
    return jsonify(ok=True)


# ------------------------------------------------------------------ quản trị
@fsoc.route("/api/admin/studio/site-comments")
@require("users.manage")
def admin_list():
    if not _F().enabled():
        return jsonify(enabled=False)
    rows = q("SELECT s.*, v.title video, v.yt_id FROM film_site_comments s LEFT JOIN film_videos v ON v.id=s.video_id WHERE s.status<>'deleted' ORDER BY CASE WHEN s.status='hold' THEN 0 ELSE 1 END, s.created_at DESC LIMIT 200")
    return jsonify(enabled=True, items=[{k: r[k] for k in ("id", "video_id", "video", "yt_id", "name", "text", "kind", "status", "reply", "note", "yt_state", "yt_thread", "created_at", "decided_by")} for r in rows])


@fsoc.route("/api/admin/studio/site-comments/<int:cid>", methods=["PUT"])
@require("users.manage")
def admin_set(cid):
    r = q("SELECT * FROM film_site_comments WHERE id=? AND status<>'deleted'", (cid,), one=True) if _F().enabled() else None
    if not r:
        return jsonify(error="Không có bình luận này"), 404
    d = request.get_json(silent=True) or {}
    if d.get("action") == "show" and r["status"] != "shown":
        text = re.sub(r"\s+", " ", str(d.get("text") or "")).strip()
        if not 2 <= len(text) <= 800:
            return jsonify(error="Câu trả lời cần từ 2 tới 800 ký tự"), 400
        ex("UPDATE film_site_comments SET status='shown', reply=?, replied_at=?, yt_state=CASE WHEN yt_state IN ('','off') THEN 'wait' ELSE yt_state END, note='', decided_by='admin', updated_at=? WHERE id=?", (text, now(), now(), cid))
    elif d.get("action") == "hide":
        ex("UPDATE film_site_comments SET status='hidden', decided_by='admin', updated_at=? WHERE id=?", (now(), cid))
    else:
        return jsonify(error="Không làm được việc này"), 400
    audit("studio.site_comment." + d["action"], "film_site_comments", cid, r["text"][:120])
    return jsonify(ok=True)
