"""App "Xanh24 Go! Cho ông bà" (Android, gọi "Mai ơi"): gắn máy không cần đăng nhập, gia hạn, gỡ máy, tự cập nhật (Giang 25/12/2026).

Máy của ông bà hiện mã QR (kèm 6 số). Con cháu quét bằng điện thoại đã đăng nhập, chọn người thân đã lập tài khoản trong mục
Người thân & bạn bè (server/mai_care.py). Người thân chưa đồng ý thì đọc và bấm ĐỒNG Ý ngay trên máy của mình rồi Mai mới bắt đầu.
Máy giữ một khoá riêng (key) và đổi khoá lấy mã đăng nhập 14 ngày, nên không ai phải gõ mật khẩu và gỡ máy là mã hết tác dụng.

  POST   /api/public/mai-app/pair            {kind, model, v}       → {key, code, url, qr, ttl}      máy xin gắn
  POST   /api/public/mai-app/hello           {key, v, vc}           → {status, ...}                  máy hỏi trạng thái / gia hạn / bản mới
           status: waiting (chờ quét) | consent (đã quét, chờ bấm đồng ý) | active (kèm token) | gone (hết hạn hoặc bị gỡ → xin mã mới)
  POST   /api/public/mai-app/agree           {key, agree}           → như hello
  GET    /api/public/mai-app/claim/<mã>      (đăng nhập)            → máy nào, gắn được cho ai
  POST   /api/public/mai-app/claim/<mã>      (đăng nhập) {care}     care = id người thân, 0 = tài khoản của chính mình
  DELETE /api/public/mai-app/devices/<id>    (đăng nhập)            gỡ máy
  POST   /api/public/mai-app/ring            {key}                  có người nhà đang gọi tới không (máy hỏi 8 giây một lần nên trả lời thật nhẹ)
  POST   /api/public/mai-app/sos             {key}                  nút báo khẩn: báo ngay cho người thân (Mai không tự gọi điện)

Điện thoại, máy tính bảng và đồng hồ dùng chung một app (go-mai) và chung các đường này. Kiến thức và trí nhớ của Mai vẫn là một kho chung: trang /mai-oi/ hỏi đúng
API /api/public/guest/*. Bảng x24_mai_devices chỉ tạo khi XANH24_MAI_APP=1 (SQL: server/migrations_main/0025_mai_app.sql).
"""
import hashlib
import os
import re
import secrets
import time

from flask import Blueprint, jsonify, make_response, request, send_from_directory

import mai_call
import mai_care as K
from db import connect, ex, now, q

ma = Blueprint("mai_app", __name__)
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "mai")
KINDS = {"phone": "Điện thoại", "tablet": "Máy tính bảng", "watch": "Đồng hồ"}
PAIR_TTL = 600         # mã trên máy sống 10 phút
AGREE_TTL = 86400      # đã quét, chờ người thân bấm đồng ý
TOKEN_DAYS = 14        # máy tự đổi mã mới khi mở và mỗi 6 giờ
MAX_DEVICES = 6        # mỗi tài khoản

SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_mai_devices(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hash TEXT NOT NULL UNIQUE, link TEXT NOT NULL, code TEXT NOT NULL,
  status TEXT DEFAULT 'waiting', kind TEXT DEFAULT 'phone', model TEXT DEFAULT '', ver TEXT DEFAULT '',
  uid INTEGER DEFAULT 0, by_uid INTEGER DEFAULT 0, care_id INTEGER DEFAULT 0,
  created_at INTEGER, expires_at INTEGER, last_seen INTEGER
);
CREATE INDEX IF NOT EXISTS x24_mai_devices_u ON x24_mai_devices(uid, status);
CREATE INDEX IF NOT EXISTS x24_mai_devices_l ON x24_mai_devices(link)
"""


def enabled():
    return os.environ.get("XANH24_MAI_APP", "").strip() == "1" and K.enabled()


def init_mai_app(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        from film_comments import secure
        secure(conn, ("x24_mai_devices",))
        conn.commit()
    finally:
        conn.close()
    log("  (App Xanh24 Go! Cho ông bà: đã bật)")
    return True


@ma.errorhandler(K.Bad)
def _bad(e):
    return jsonify(ok=False, error=str(e)), e.code


def _on():
    if not enabled():
        raise K.Bad("Chưa bật app Xanh24 Go! Cho ông bà", 404)


def _h(s):
    return hashlib.sha256(str(s or "")[:120].encode()).hexdigest()


def _user():
    _on()
    return K._uid()


def _ip_limit(key, n, per=60):
    import x24_guest
    K._limit(f"app-{key}|{x24_guest._ip()}", n, per)


# ------------------------------------------------------------------ phía máy của ông bà
@ma.route("/api/public/mai-app/pair", methods=["POST"])
def pair():
    _on()
    _ip_limit("pair", 20, 600)
    d = K._body()
    kind = d.get("kind") if d.get("kind") in KINDS else "phone"
    t = now()
    ex("DELETE FROM x24_mai_devices WHERE status IN ('waiting','consent') AND expires_at<?", (t - 3600,))
    key, link = secrets.token_urlsafe(32), secrets.token_urlsafe(18)
    for _ in range(20):  # mã 6 số không trùng với mã đang chờ khác
        code = f"{secrets.randbelow(900000) + 100000}"
        if not q("SELECT 1 FROM x24_mai_devices WHERE code=? AND status='waiting' AND expires_at>?", (code, t), one=True):
            break
    else:
        raise K.Bad("Đang có nhiều máy chờ gắn, thử lại sau ít phút", 503)
    ex("INSERT INTO x24_mai_devices(hash,link,code,kind,model,ver,created_at,expires_at,last_seen) VALUES(?,?,?,?,?,?,?,?,?)",
       (_h(key), _h(link), code, kind, K._line(d.get("model"), 60), K._line(d.get("v"), 20), t, t + PAIR_TTL, t))
    url = f"{K._base()}/guest/?tab=kn&may={link}"
    return jsonify(ok=True, key=key, code=code, url=url, qr=K._qr(url), ttl=PAIR_TTL)


def _token(dv):
    import jwt
    from auth import secret
    t = int(time.time())
    return jwt.encode({"sub": str(dv["uid"]), "cms": True, "mai": dv["id"], "iat": t, "exp": t + TOKEN_DAYS * 86400}, secret(), algorithm="HS256")


def token_ok(claims):
    """x24_events_auto.account_id gọi: mã của máy đã gỡ thì không dùng được nữa."""
    if not claims.get("mai"):
        return True
    return bool(enabled() and q("SELECT 1 FROM x24_mai_devices WHERE id=? AND uid=? AND status='active'", (int(claims["mai"]), int(claims["sub"])), one=True))


def _update(vc):
    """Bản mới hơn bản trên máy. Máy theo bản chính thức (đưa lên ở /admin → Đội màn hình); chưa có bản chính thức nào,
    hoặc máy đang chạy bản thử mới hơn bản chính thức (tải ở /tien-ich), thì theo tiếp các bản thử để không bị đứng lại."""
    try:
        import device_v1 as D
        if vc <= 0 or not D.enabled():
            return None
        s = D.latest_release("stable", 0, "go-mai")
        r = D.latest_release("stable" if s and vc <= s["version_code"] else "pilot", vc, "go-mai")
        url = D.release_url(r) if r else None
        return {"version_code": r["version_code"], "version_name": r["version_name"], "sha256": r["sha256"], "size": r["size"], "url": url} if url else None
    except Exception as e:
        print(f"  (mai app update: {type(e).__name__}: {e})")
        return None


def _people(rows, uid):
    """Người để gọi nhanh trên máy: con cháu đang nhận tin, số liên lạc khẩn cấp họ đã khai, rồi bạn bè trên Xanh24.
    Có uid thì gọi được qua mạng (server/mai_call.py), không cần SIM; phone rỗng thì chỉ gọi qua mạng."""
    net = {u: name for u, name, _ in mai_call.contacts(uid)} if mai_call.enabled() else {}
    out = []
    for r in rows:
        a = K._acc(r["carer_id"])
        for name, phone, u in [(K._nm(r["carer_id"]), a["phone"] if a else "", r["carer_id"])] + [(c["name"], c["phone"], 0) for c in K._js(r["contacts"], [])]:
            u = u if u in net else 0
            if (phone or u) and not any((phone and x["phone"] == phone) or (u and x.get("uid") == u) for x in out):
                out.append({"name": name, "phone": phone or "", **({"uid": u} if u else {})})
    out = out[:6]
    for u, name in net.items():
        if len(out) < 10 and not any(x.get("uid") == u for x in out):
            out.append({"name": name, "phone": "", "uid": u})
    return out


def _state(dv, vc=0):
    t = now()
    if not dv or dv["status"] == "off" or (dv["status"] != "active" and (dv["expires_at"] or 0) < t):
        return {"ok": True, "status": "gone"}
    if dv["status"] == "waiting":
        return {"ok": True, "status": "waiting", "left": dv["expires_at"] - t}
    if not K._acc(dv["uid"]):
        return {"ok": True, "status": "gone"}
    care = q("SELECT * FROM x24_care WHERE id=?", (dv["care_id"],), one=True) if dv["care_id"] else None
    if dv["status"] == "consent":
        if not care or care["status"] == "ended":
            return {"ok": True, "status": "gone"}
        return {"ok": True, "status": "consent", "name": K._nm(dv["uid"]), "by": K._nm(dv["by_uid"]), "pron": care["pron"], "silent_hours": care["silent_hours"]}
    mine = K.cared(dv["uid"])
    out = {"ok": True, "status": "active", "id": dv["id"], "name": K._nm(dv["uid"]), "pron": mine[0]["pron"] if mine else "", "token": _token(dv), "people": _people(mine, dv["uid"])}
    up = _update(vc)
    if up:
        out["update"] = up
    return out


def _dev():
    _on()
    _ip_limit("hello", 60)
    return q("SELECT * FROM x24_mai_devices WHERE hash=?", (_h(K._body().get("key")),), one=True)


@ma.route("/api/public/mai-app/hello", methods=["POST"])
def hello():
    """Máy đang bật khác với ông bà có phản hồi: chỗ này không tính vào "lần cuối thấy" của phần chăm sóc."""
    dv = _dev()
    d = K._body()
    try:
        vc = int(d.get("vc") or 0)
    except (TypeError, ValueError):
        vc = 0
    if dv:
        ex("UPDATE x24_mai_devices SET last_seen=?, ver=? WHERE id=?", (now(), K._line(d.get("v"), 20) or dv["ver"], dv["id"]))
    return jsonify(**_state(dv, vc))


@ma.route("/api/public/mai-app/agree", methods=["POST"])
def agree():
    dv = _dev()
    if not dv or dv["status"] != "consent" or dv["expires_at"] < now():
        return jsonify(**_state(dv))
    care = q("SELECT * FROM x24_care WHERE id=? AND status<>'ended'", (dv["care_id"],), one=True)
    if K._body().get("agree") is not True or not care:
        ex("UPDATE x24_mai_devices SET status='off' WHERE id=?", (dv["id"],))
        if care:
            K._note(dv["by_uid"], "info", f"{K._nm(dv['uid'])} chưa bấm đồng ý trên máy. Bạn gọi hỏi thăm và giải thích thêm nhé.", care["id"], dv["uid"])
        return jsonify(ok=True, status="gone")
    if _set(dv["id"], "consent", "active", "") and care["status"] == "invited":
        K._start(care)
    return jsonify(**_state(q("SELECT * FROM x24_mai_devices WHERE id=?", (dv["id"],), one=True)))


@ma.route("/api/public/mai-app/ring", methods=["POST"])
def ring():
    """Không tính là ông bà có phản hồi: máy tự hỏi, không phải người."""
    _on()
    _ip_limit("ring", 120)
    dv = q("SELECT uid FROM x24_mai_devices WHERE hash=? AND status='active'", (_h(K._body().get("key")),), one=True)
    return jsonify(ok=True, call=mai_call.incoming(dv["uid"]) if dv else None)


@ma.route("/api/public/mai-app/sos", methods=["POST"])
def sos():
    """Ông bà tự bấm nút báo khẩn: báo cả khi đang tắt phần báo tin, vì đây là lời gọi của chính họ."""
    dv = _dev()
    if not dv or dv["status"] != "active":
        raise K.Bad("Máy chưa gắn với tài khoản nào", 403)
    rows, name = K.cared(dv["uid"]), K._nm(dv["uid"])
    acc = K._acc(dv["uid"]) or {"phone": ""}
    for r in rows:
        if q("SELECT 1 FROM x24_care_notes WHERE care_id=? AND kind='emergency' AND text LIKE ? AND created_at>?", (r["id"], "%nút báo khẩn%", now() - 60), one=True):
            continue  # bấm liền mấy lần
        cs = K._js(r["contacts"], [])
        text = (f"{name} vừa bấm nút báo khẩn trên {_label(dv).lower()} lúc {K._when(now())}.\nHãy GỌI ĐIỆN cho {name} ngay" + (f": {acc['phone']}" if acc["phone"] else "")
                + ". Không gọi được thì gọi người ở gần hoặc 115." + ("\nLiên lạc khẩn cấp: " + "; ".join(f"{c['name']} {c['phone']}" for c in cs) if cs else ""))
        K._note(r["carer_id"], "emergency", text, r["id"], dv["uid"], [(K._acc(r["carer_id"]) or {"email": ""})["email"]] + [c.get("email") for c in cs])
    K.seen(dv["uid"])
    for r in rows:
        try:
            K.flush(r["carer_id"], 5)
        except Exception as e:
            print(f"  (mai app sos: {type(e).__name__}: {e})")
    return jsonify(ok=True, told=[K._nm(r["carer_id"]) for r in rows], people=_people(rows, dv["uid"]))


def _set(did, old, new, more, args=()):
    c = connect()
    try:
        n = c.execute(f"UPDATE x24_mai_devices SET status=?{more} WHERE id=? AND status=?", (new, *args, did, old)).rowcount
        c.commit()
    finally:
        c.close()
    return n == 1


# ------------------------------------------------------------------ phía con cháu (đã đăng nhập)
def _wait(code):
    code = re.sub(r"\s", "", str(code or ""))[:60]
    dv = q(f"SELECT * FROM x24_mai_devices WHERE {'code' if re.fullmatch(r'[0-9]{6}', code) else 'link'}=? AND status='waiting' AND expires_at>? ORDER BY id DESC",
           (code if re.fullmatch(r"[0-9]{6}", code) else _h(code), now()), one=True)
    if not dv:
        raise K.Bad("Mã này đã dùng hoặc hết hạn. Xem mã mới trên máy rồi thử lại nhé.", 410)
    return dv


@ma.route("/api/public/mai-app/claim/<code>", methods=["GET", "POST"])
def claim(code):
    uid = _user()
    if request.headers.get("Authorization") and _device_token():
        raise K.Bad("Mở mục này trên điện thoại của người thân nhé", 403)
    K._limit(f"claim|{uid}", 20, 600)
    dv = _wait(code)
    made = [r for r in K.caring(uid) if r["made"]]
    if request.method == "GET":
        return jsonify(ok=True, device=_label(dv), code=dv["code"], me=K._nm(uid),
                       people=[{"id": r["id"], "name": K._nm(r["elder_id"]), "rel": r["rel"], "ready": r["status"] == "active"} for r in made])
    cid = K._body().get("care")
    if not isinstance(cid, int):
        raise K.Bad("Chọn người dùng máy này nhé")
    r = next((x for x in made if x["id"] == cid), None)
    if cid and not r:
        raise K.Bad("Người này tự có tài khoản riêng, cần đăng nhập trên máy của họ", 403)
    owner = r["elder_id"] if r else uid
    if len(devices(owner)) >= MAX_DEVICES:
        raise K.Bad(f"Mỗi người gắn được nhiều nhất {MAX_DEVICES} máy, bạn gỡ bớt máy cũ nhé", 409)
    wait = bool(r and r["status"] != "active")
    if not _set(dv["id"], "waiting", "consent" if wait else "active", ", uid=?, by_uid=?, care_id=?, expires_at=?", (owner, uid, cid, now() + AGREE_TTL)):
        raise K.Bad("Mã này vừa được dùng", 410)
    if r and not wait:
        K._note(owner, "info", f"{K._nm(uid)} vừa gắn thêm một máy cho Mai ({_label(dv)}).", cid, uid)
    return jsonify(ok=True, wait=wait, name=K._nm(owner))


def _device_token():
    """Lời gọi này đến từ chính máy của ông bà (không phải điện thoại con cháu)?"""
    try:
        import jwt
        from auth import secret
        return bool(jwt.decode(request.headers["Authorization"][7:], secret(), algorithms=["HS256"]).get("mai"))
    except Exception:
        return False


def _label(dv):
    return KINDS.get(dv["kind"], "Máy") + (f" {dv['model']}" if dv["model"] else "")


def devices(uid):
    """Máy đang gắn với một tài khoản, cho mục Người thân & bạn bè."""
    if not enabled():
        return []
    return [{"id": r["id"], "name": _label(r), "ver": r["ver"], "seen": r["last_seen"]}
            for r in q("SELECT * FROM x24_mai_devices WHERE uid=? AND status='active' ORDER BY id", (uid,))]


@ma.route("/api/public/mai-app/devices/<int:did>", methods=["DELETE"])
def remove(did):
    uid = _user()
    r = q("SELECT * FROM x24_mai_devices WHERE id=? AND status='active'", (did,), one=True)
    if not r or not (r["uid"] == uid or any(c["made"] and c["elder_id"] == r["uid"] for c in K.caring(uid))):
        raise K.Bad("Không tìm thấy máy này", 404)
    ex("UPDATE x24_mai_devices SET status='off' WHERE id=?", (did,))
    return jsonify(ok=True)


# ------------------------------------------------------------------ trang trong app
@ma.route("/mai-oi")
@ma.route("/mai-oi/")
def page():
    import x24_guest
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        r = make_response(f.read().replace("</head>", f'<meta name="x24-build" content="{x24_guest.build()}">\n</head>', 1))
    r.headers["Cache-Control"] = "no-cache"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


@ma.route("/mai-oi/<any('mai.js','mai.css'):name>")
def asset(name):
    r = send_from_directory(WEB, name)
    r.headers["Cache-Control"] = "no-cache"
    return r
