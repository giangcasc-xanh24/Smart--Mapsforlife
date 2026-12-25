"""Gọi thoại, gọi video giữa hai người đã kết bạn hoặc đang được Mai chăm sóc giúp (Giang 25/12/2026).

Tiếng và hình đi thẳng giữa hai máy bằng WebRTC, mã hoá đầu cuối, không qua máy chủ Xanh24, không ghi âm, Mai không nghe.
Máy chủ chỉ đổ chuông, giữ trạng thái và chuyển lời chào nối máy (offer/answer/ICE) qua các lượt hỏi ngắn, vì chạy trên Vercel không giữ kết nối lâu.
Trang gọi: web/js/x24-call.js. App Android dùng lại được cùng API hoặc nhúng luôn tệp đó: docs/GOI_THOAI_VIDEO.md.

Mạng di động hay chặn nối thẳng: đặt CF_TURN_KEY_ID + CF_TURN_API_TOKEN (Cloudflare Realtime TURN) thì cuộc gọi đi vòng qua máy chuyển tiếp khi cần.
Tắt: XANH24_CALL=0. Bảng tạo cùng mục Mai chăm sóc người thân (XANH24_CARE=1).
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import urllib.request

from flask import Blueprint, jsonify, request

import x24_push
from db import connect, ex, now, q

call_bp = Blueprint("mai_call", __name__)
RING = 45          # giây đổ chuông rồi tính là cuộc gọi nhỡ
RING_GONE = 15     # máy gọi đi không còn hỏi nữa (đóng trang, mất mạng) thì thôi đổ chuông
DEAD = 90          # đang nói chuyện mà một máy im quá lâu thì đóng
PUSH_EVERY = 7     # nhắc lại thông báo trên máy đang khoá, để giống chuông điện thoại
MAX_SIG = 400
SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_calls(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  caller INTEGER NOT NULL, callee INTEGER NOT NULL, video INTEGER DEFAULT 0,
  status TEXT DEFAULT 'ringing', reason TEXT DEFAULT '', ka TEXT DEFAULT '', kb TEXT DEFAULT '',
  a_seen INTEGER, b_seen INTEGER, ring_at INTEGER, created_at INTEGER, answered_at INTEGER, ended_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_calls_b ON x24_calls(callee, status);
CREATE INDEX IF NOT EXISTS x24_calls_a ON x24_calls(caller, status);
CREATE TABLE IF NOT EXISTS x24_call_sig(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  call_id INTEGER NOT NULL, uid INTEGER NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, created_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_call_sig_c ON x24_call_sig(call_id, id)
"""
TABLES = tuple(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA))


def _K():
    import mai_care
    return mai_care


def enabled():
    return _K().enabled() and os.environ.get("XANH24_CALL", "1").strip() != "0"


@call_bp.errorhandler(Exception)
def _err(e):
    if isinstance(e, _K().Bad):
        return jsonify(ok=False, error=str(e)), e.code
    raise e


def _set(sql, args):
    """UPDATE có điều kiện; True khi chính lượt này đổi được (hai máy bấm cùng lúc chỉ một máy thắng)."""
    c = connect()
    try:
        n = c.execute(sql, args).rowcount
        c.commit()
        return n == 1
    finally:
        c.close()


def can_call(a, b):
    return a != b and (_K().are_friends(a, b) or bool(q("SELECT 1 FROM x24_care WHERE status='active' AND ((carer_id=? AND elder_id=?) OR (carer_id=? AND elder_id=?))", (a, b, b, a), one=True)))


def _kind(r):
    return "Cuộc gọi video" if r["video"] else "Cuộc gọi thoại"


def _dk(r):
    """Mã chỉ dùng để từ chối đúng cuộc gọi này, đi kèm thông báo đẩy: bấm Từ chối ngay trên thông báo mà không cần mở trang."""
    from auth import secret
    return hmac.new(secret().encode(), f"call-decline|{r['id']}|{r['callee']}".encode(), hashlib.sha256).hexdigest()[:32]


def _push(r, kind="ring"):
    K = _K()
    name = K._nm(r["caller"])
    d = {"g": f"call-{r['id']}", "ttl": RING, "u": f"{K.TAB_URL}&call={r['id']}"}
    if kind == "ring":
        d.update(t=name, b=("Đang gọi video cho bạn" if r["video"] else "Đang gọi cho bạn") + ". Chạm để nghe máy.", hot=True, call=r["id"], video=bool(r["video"]), dk=_dk(r))
    elif kind == "missed":
        rid = K.duo_room(r["caller"], r["callee"])
        d.update(t=name, b=f"{_kind(r)} nhỡ. Chạm để gọi lại.", ttl=86400, u=f"{K.TAB_URL}&room={rid}", room=rid, endcall=r["id"])
    else:
        d.update(t=name, b="Cuộc gọi đã kết thúc.", stop=True, endcall=r["id"])
    x24_push.send([(r["callee"], d)])


def _dur(s):
    m, s = divmod(max(0, int(s)), 60)
    return (f"{m} phút" + (f" {s} giây" if s else "")) if m else f"{s} giây"


def _finish(r, reason):
    """Đóng cuộc gọi một lần duy nhất, ghi một dòng vào cuộc trò chuyện riêng của hai người."""
    t = now()
    if not _set("UPDATE x24_calls SET status='ended', reason=?, ended_at=? WHERE id=? AND status=?", (reason, t, r["id"], r["status"])):
        return
    K = _K()
    was = r["status"]
    ex("DELETE FROM x24_call_sig WHERE call_id=?", (r["id"],))
    missed = was == "ringing" and reason != "declined"
    text = f"{_kind(r)}, {_dur(t - (r['answered_at'] or t))}" if was == "active" else f"{_kind(r)} nhỡ" if missed else f"{_kind(r)}: chưa nghe máy được"
    rid = K.duo_room(r["caller"], r["callee"])
    prev = q("SELECT MAX(id) AS m FROM x24_room_msgs WHERE room_id=?", (rid,), one=True)["m"] or 0
    mid = ex("INSERT INTO x24_room_msgs(room_id,uid,text,created_at) VALUES(?,?,?,?)", (rid, r["caller"], text, t))
    ex("UPDATE x24_rooms SET updated_at=? WHERE id=?", (t, rid))
    if not missed:  # người nghe đã biết cuộc gọi này, không tính là tin chưa đọc
        ex("UPDATE x24_room_members SET last_read=? WHERE room_id=? AND uid=? AND COALESCE(last_read,0)>=?", (mid, rid, r["callee"], prev))
    if was == "ringing":
        _push(r, "missed" if missed else "stop")


def _live(r):
    """Cập nhật cuộc gọi đã quá giờ hoặc mất một đầu máy, trả dòng mới nhất."""
    if not r or r["status"] == "ended":
        return r
    t = now()
    if r["status"] == "ringing" and (t - r["created_at"] > RING or t - (r["a_seen"] or 0) > RING_GONE):
        _finish(r, "missed")
    elif r["status"] == "active" and min(r["a_seen"] or 0, r["b_seen"] or 0) < t - DEAD:
        _finish(r, "lost")
    else:
        return r
    return q("SELECT * FROM x24_calls WHERE id=?", (r["id"],), one=True)


def _busy(uid):
    return next((r for r in map(_live, q("SELECT * FROM x24_calls WHERE (caller=? OR callee=?) AND status<>'ended' ORDER BY id DESC", (uid, uid))) if r["status"] != "ended"), None)


def incoming(uid):
    """Cuộc gọi đang đổ chuông tới người này, cho /api/public/care/unread."""
    if not enabled():
        return None
    r = q("SELECT * FROM x24_calls WHERE callee=? AND status='ringing' ORDER BY id DESC LIMIT 1", (uid,), one=True)
    r = _live(r) if r else None
    return {"id": r["id"], "name": _K()._nm(r["caller"]), "video": bool(r["video"])} if r and r["status"] == "ringing" else None


def sweep():
    """Lịch 15 phút: đóng cuộc gọi bỏ dở khi cả hai máy đã tắt, dọn nhật ký cũ."""
    for r in q("SELECT * FROM x24_calls WHERE status<>'ended' LIMIT 100"):
        _live(r)
    ex("DELETE FROM x24_call_sig WHERE created_at<?", (now() - 86400,))
    ex("DELETE FROM x24_calls WHERE status='ended' AND created_at<?", (now() - 90 * 86400,))


def ice():
    """Máy chủ giúp hai máy tìm thấy nhau. Có khoá Cloudflare thì thêm máy chuyển tiếp cho mạng chặn nối thẳng."""
    base = [{"urls": ["stun:stun.cloudflare.com:3478", "stun:stun.l.google.com:19302"]}]
    kid, tok = (re.sub(r"^bearer\s+|[\s\"']", "", os.environ.get(k, "").strip(), flags=re.I) for k in ("CF_TURN_KEY_ID", "CF_TURN_API_TOKEN"))
    is_id, is_tok = lambda s: bool(re.fullmatch(r"[0-9a-f]{32}", s, re.I)), lambda s: bool(re.fullmatch(r"k1\S{20,}|[0-9a-f]{64}", s, re.I))
    if is_tok(kid) and is_id(tok):
        kid, tok = tok, kid  # dán nhầm hai ô cho nhau
    if not (kid and tok):
        return base
    try:
        rq = urllib.request.Request(f"https://rtc.live.cloudflare.com/v1/turn/keys/{kid}/credentials/generate-ice-servers", data=b'{"ttl":14400}', method="POST",
                                    headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "xanh24"})
        with urllib.request.urlopen(rq, timeout=4) as r:
            v = json.loads(r.read(20000)).get("iceServers")
        v = v if isinstance(v, list) else [v] if isinstance(v, dict) else []
        return v or base
    except Exception as e:
        # chỉ ghi mã lỗi và độ dài, không ghi khoá: mã khoá (Turn Token ID) là 32 ký tự 0-9 a-f; khoá bí mật bắt đầu bằng k1, loại cũ là 64 ký tự 0-9 a-f
        print(f"  (mai call: TURN {type(e).__name__} {getattr(e, 'code', '')}; mã khoá dài {len(kid)}{'' if is_id(kid) else ' SAI DẠNG'}, token dài {len(tok)}{'' if is_tok(tok) else ' SAI DẠNG'})")
        return base


# ------------------------------------------------------------------ API
def _uid():
    if not enabled():
        raise _K().Bad("Chưa bật tính năng này", 404)
    return _K()._uid()


def _mine(cid, uid):
    r = q("SELECT * FROM x24_calls WHERE id=? AND (caller=? OR callee=?)", (cid, uid, uid), one=True)
    if not r:
        raise _K().Bad("Không tìm thấy cuộc gọi", 404)
    return r


def _side(r, uid, k):
    """'a' máy gọi, 'b' máy đã bấm nghe, '' máy khác của cùng tài khoản (chỉ xem trạng thái)."""
    key = r["ka"] if uid == r["caller"] else r["kb"]
    return ("a" if uid == r["caller"] else "b") if key and k and hmac.compare_digest(key, str(k)) else ""


@call_bp.route("/api/public/care/call", methods=["POST"])
def start():
    K, uid = _K(), _uid()
    K._limit(f"call|{uid}", 20, 600)
    d = K._body()
    to = K._fid(d.get("uid"))
    if not can_call(uid, to) or not K._acc(to):
        raise K.Bad("Chỉ gọi được cho người đã kết bạn", 403)
    old = _busy(uid)
    if old and old["callee"] == uid and old["caller"] == to and old["status"] == "ringing":
        return jsonify(ok=True, incoming=old["id"])  # hai người gọi cho nhau cùng lúc: nghe luôn cuộc đang tới
    if old:
        if old["caller"] != uid:
            raise K.Bad("Bạn đang có cuộc gọi khác", 409)
        _finish(old, "cancel")  # máy này vừa tải lại trang giữa chừng
    t, ka = now(), secrets.token_urlsafe(18)
    busy = _busy(to)
    cid = ex("INSERT INTO x24_calls(caller,callee,video,ka,a_seen,ring_at,created_at) VALUES(?,?,?,?,?,?,?)", (uid, to, 1 if d.get("video") else 0, ka, t, t, t))
    r = q("SELECT * FROM x24_calls WHERE id=?", (cid,), one=True)
    K.seen(uid)
    if busy:
        _finish(r, "busy")
        return jsonify(ok=True, id=cid, status="ended", reason="busy", name=K._nm(to))
    _push(r)
    return jsonify(ok=True, id=cid, k=ka, status="ringing", name=K._nm(to), video=bool(r["video"]), ice=ice(), ring=RING), 201


@call_bp.route("/api/public/care/call/<int:cid>")
def get(cid):
    """Cả hai máy hỏi đều đặn: trạng thái + lời chào nối máy của bên kia. Chỉ máy có mã k mới nhận lời chào và được tính là còn trên đường dây."""
    K, uid = _K(), _uid()
    r = _live(_mine(cid, uid))
    side = _side(r, uid, request.args.get("k"))
    out = {"ok": True, "id": cid, "status": r["status"], "reason": r["reason"], "video": bool(r["video"]), "out": uid == r["caller"],
           "name": K._nm(r["callee"] if uid == r["caller"] else r["caller"]), "here": bool(side), "sig": []}
    if side and r["status"] != "ended":
        t = now()
        ex(f"UPDATE x24_calls SET {side}_seen=? WHERE id=?", (t, cid))
        if r["status"] == "ringing" and t - (r["ring_at"] or 0) >= PUSH_EVERY and _set("UPDATE x24_calls SET ring_at=? WHERE id=? AND ring_at=? AND status='ringing'", (t, cid, r["ring_at"])):
            _push(r)
        if r["status"] == "active":
            try:
                after = max(0, int(request.args.get("after") or 0))
            except ValueError:
                after = 0
            out["sig"] = [{"id": s["id"], "kind": s["kind"], "data": K._js(s["data"], {})} for s in q("SELECT * FROM x24_call_sig WHERE call_id=? AND id>? AND uid<>? ORDER BY id LIMIT 100", (cid, after, uid))]
    return jsonify(**out)


@call_bp.route("/api/public/care/call/<int:cid>/answer", methods=["POST"])
def answer(cid):
    K, uid = _K(), _uid()
    r = _live(_mine(cid, uid))
    if r["callee"] != uid:
        raise K.Bad("Không tìm thấy cuộc gọi", 404)
    kb, t = secrets.token_urlsafe(18), now()
    if r["status"] != "ringing" or not can_call(uid, r["caller"]) or not _set("UPDATE x24_calls SET status='active', kb=?, b_seen=?, a_seen=?, answered_at=? WHERE id=? AND status='ringing'", (kb, t, t, t, cid)):
        raise K.Bad("Cuộc gọi đã kết thúc hoặc đã nghe trên máy khác", 409)
    K.seen(uid)
    _push(r, "stop")
    return jsonify(ok=True, k=kb, ice=ice(), video=bool(r["video"]), name=K._nm(r["caller"]))


@call_bp.route("/api/public/care/call/<int:cid>/sig", methods=["POST"])
def sig(cid):
    K, uid = _K(), _uid()
    r, d = _mine(cid, uid), K._body()
    if r["status"] == "ended" or not _side(r, uid, d.get("k")):
        raise K.Bad("Cuộc gọi đã kết thúc", 409)
    items = [x for x in (d.get("items") if isinstance(d.get("items"), list) else [])[:40] if isinstance(x, dict) and x.get("kind") in ("offer", "answer", "ice", "restart")]
    have = q("SELECT COUNT(*) AS n FROM x24_call_sig WHERE call_id=?", (cid,), one=True)["n"]
    for x in items[:max(0, MAX_SIG - have)]:
        data = json.dumps(x.get("data") if isinstance(x.get("data"), dict) else {}, ensure_ascii=False)
        if len(data) <= 40000:
            ex("INSERT INTO x24_call_sig(call_id,uid,kind,data,created_at) VALUES(?,?,?,?,?)", (cid, uid, x["kind"], data, now()))
    return jsonify(ok=True)


@call_bp.route("/api/public/care/call/<int:cid>/end", methods=["POST"])
def end(cid):
    """Tắt máy, từ chối, hoặc thôi gọi. Bấm Từ chối trên thông báo thì gửi dk thay cho đăng nhập."""
    K = _K()
    d = K._body()
    if d.get("dk") and enabled():
        r = q("SELECT * FROM x24_calls WHERE id=?", (cid,), one=True)
        if r and hmac.compare_digest(_dk(r), str(d["dk"])) and r["status"] == "ringing":
            _finish(r, "declined")
        return jsonify(ok=True)
    uid = _uid()
    r = _mine(cid, uid)
    if r["status"] == "ringing":
        _finish(r, "cancel" if uid == r["caller"] else "declined")
    elif r["status"] == "active" and _side(r, uid, d.get("k")):
        _finish(r, "failed" if d.get("reason") == "failed" else "done")
    return jsonify(ok=True)


# ------------------------------------------------------------------ nhờ Mai gọi
_ASK = re.compile(r"^\s*(?:(?:dạ|ừ|ờ|này|alo|mai ơi|cháu ơi|em ơi|con ơi)[,.! ]+)*(?:(?:tôi|mình|bác|ông|bà|cụ|em|anh|chị|cháu|con) )?(?:(?:muốn|cần) )?(?:(?:nhờ|hãy|giúp|cho)(?: (?:tôi|mình|bác|ông|bà|cụ|em|anh|chị|cháu|con|mai))* )?(?:mai )?"
                  r"(?P<v>gọi video call|gọi video|video call|gọi hình|gọi có hình|gọi thấy mặt|gọi facetime|gọi thoại|gọi điện thoại|gọi điện|nối máy|kết nối cuộc gọi|gọi)(?: (?:cho|với|tới|đến|sang|đi))* (?P<who>.+?)"
                  r"(?: (?:giúp|hộ|giùm)(?: (?:tôi|mình|bác|ông|bà|cụ|em|anh|chị|với))?| (?:nhé|nha|đi|ngay|với|ạ|mai|cháu|bằng video|qua video|có hình|thấy mặt|qua xanh24|trên xanh24|bây giờ|luôn))*\s*[.!?]*\s*$", re.I)
_NOTP = re.compile(r"\b(115|113|114|cấp cứu|công an|cứu hoả|cứu hỏa|xe|taxi|grab|món|đồ ăn|hàng|ship|shipper|bác sĩ|bệnh viện|thợ|tổng đài|nhà hàng|khách sạn|ngân hàng|là gì|thế nào|bao nhiêu|như nào)\b", re.I)
_KID = re.compile(r"^(?:các )?(?:con|cháu|con trai|con gái|con cả|con út|cháu nội|cháu ngoại)(?: (?:tôi|mình|bác|ông|bà|cụ|của \w+))?$", re.I)


def contacts(uid):
    """[(uid, tên, cách gọi)] những người gọi được."""
    K, out = _K(), {}
    for r in K.caring(uid):
        if r["status"] == "active":
            out[r["elder_id"]] = (r["elder_id"], K._nm(r["elder_id"]), r["rel"])
    for r in K.cared(uid):
        out.setdefault(r["carer_id"], (r["carer_id"], K._nm(r["carer_id"]), "con"))
    for f in K.friends(uid):
        if not f["ask"]:
            out.setdefault(f["uid"], (f["uid"], f["name"], ""))
    return list(out.values())


def ask(question, uid):
    """ "Mai ơi gọi video cho Lan" → {"video", "to": [{uid, name}], "who"}; to rỗng: chưa có trong danh bạ. Không phải nhờ gọi → None."""
    s = re.sub(r"\s+", " ", str(question or "")).strip()
    m = _ASK.match(s) if enabled() and len(s) <= 120 else None
    if not m or _NOTP.search(m.group("who")):
        return None
    who = re.sub(r"^(?:cuộc gọi )?(?:cho|với|tới|đến) ", "", m.group("who").strip(), flags=re.I)
    video = bool(re.search(r"video|hình|thấy mặt|facetime", s, re.I))
    people = contacts(uid) if uid else []
    low = " " + re.sub(r"[^\w ]+", " ", who.lower()) + " "
    hit = [p for p in people if f" {p[1].lower()} " in low]
    hit = hit or [p for p in people if f" {p[1].split(' ')[-1].lower()} " in low]
    if not hit:
        rel = re.match(r"^ (bố|ba|mẹ|má|ông|bà|cụ|cô|chú|bác)(?: (?:nội|ngoại))?(?: (?:tôi|mình|em|anh|chị|cháu|con))? $", low)
        want = {"ba": "bố", "má": "mẹ"}.get(rel.group(1), rel.group(1)) if rel else "con" if _KID.match(low.strip()) else ""
        hit = [p for p in people if want and p[2] == want]
    if not hit and not video:
        return None  # "gọi cho chú thợ điện": không chắc là nhờ gọi qua Xanh24, để Mai trả lời như thường
    return {"video": video, "to": [{"uid": p[0], "name": p[1]} for p in hit[:4]], "who": who[:60]}
