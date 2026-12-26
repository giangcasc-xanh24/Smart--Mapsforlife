"""Mục Games (tab Tiện ích): danh sách, trang chơi, khung cách ly, lưu tiến độ, đếm giờ chơi, trừ Xu. Kho game và quy trình làm game: server/game_studio.py.

Game chạy trong iframe sandbox không cùng nguồn gốc, CSP cấm gọi mạng: mã AI viết không đọc được đăng nhập, không trừ được Xu. Trang chứa (web/games/choi.html)
hỏi người chơi rồi mới gọi /spend; giá lấy ở máy chủ, có khoá chống trừ hai lần, có trần Xu mỗi ngày.
Xu tặng (quà chào mừng) chỉ để mời Mai nên không dùng ở đây: trừ Xu thưởng trước rồi Xu mua.
Người dưới 18 tuổi (theo ngày sinh trong hồ sơ): mỗi game 60 phút, tất cả 180 phút một ngày (Nghị định 147/2024/NĐ-CP).
Game chưa ra mắt chỉ mở được bằng link có mã ký từ trang quản trị (Game test), không trừ Xu thật.
"""
import hashlib
import hmac
import os
import re
import secrets
import time

from flask import Blueprint, Response, jsonify, make_response, request, send_from_directory

import game_studio as S
import tui_xu
from db import ex, now, q

gplay = Blueprint("game_play", __name__)
SLUG = re.compile(r"[a-z0-9-]{2,60}")
TEST_LEVELS, U18_GAME, U18_DAY, REST = 5, 60 * 60, 180 * 60, 60 * 60
PING_MAX = 90        # giây tối đa một lần báo: trang báo 30 giây một lần


def token(slug, days=14):
    from auth import secret
    e = int(time.time()) // 86400 + days
    return f"{e}.{hmac.new(secret().encode(), f'game:{slug}:{e}'.encode(), hashlib.sha256).hexdigest()[:24]}"


def token_ok(slug, t):
    from auth import secret
    m = re.fullmatch(r"(\d{4,6})\.([0-9a-f]{24})", str(t or ""))
    return bool(m and int(m[1]) >= int(time.time()) // 86400 and hmac.compare_digest(hmac.new(secret().encode(), f"game:{slug}:{m[1]}".encode(), hashlib.sha256).hexdigest()[:24], m[2]))


def _game(slug):
    """(game, đang thử?) hoặc (None, False). Game chưa ra mắt cần mã ?t= của trang quản trị."""
    if not S.enabled() or not SLUG.fullmatch(slug or ""):
        return None, False
    r = q("SELECT * FROM games WHERE slug=?", (slug,), one=True)
    if not r:
        return None, False
    if token_ok(slug, request.args.get("t")):
        return r, True
    return (r, False) if r["status"] == "live" else (None, False)


def _who(uid=None):
    """Mã người chơi trong bảng game_plays: tài khoản, hoặc mã băm của cookie ngẫu nhiên. Trả (mã, cookie mới nếu phải đặt)."""
    if uid:
        return f"u{uid}", ""
    c = request.cookies.get("x24g") or ""
    new = "" if re.fullmatch(r"[\w-]{16,40}", c) else secrets.token_urlsafe(18)
    return "g" + hashlib.sha256((new or c).encode()).hexdigest()[:20], new


def _cookie(res, new):
    if new:
        res.set_cookie("x24g", new, max_age=365 * 86400, samesite="Lax", secure=request.is_secure, httponly=True)
    return res


def spent_of(slug):
    if not tui_xu.enabled():
        return 0
    return -int(q("SELECT COALESCE(SUM(amount),0) s FROM xu_ledger WHERE kind='game' AND ref_type='game' AND ref_id LIKE ?", (slug + ":%",), one=True)["s"] or 0)


def _day_spent(uid, conn=None):
    sql, a = "SELECT COALESCE(SUM(amount),0) s FROM xu_ledger WHERE account_id=? AND kind='game' AND created_at>=?", (uid, tui_xu._day_start())
    return -int((conn.execute(sql, a).fetchone() if conn else q(sql, a, one=True))["s"] or 0)


def _bought(uid, slug, conn=None):
    """Món đã trả Xu trong game này, đọc từ sổ cái: trang bị mua một lần không mất theo máy, không bị thu tiền hai lần."""
    if not uid:
        return []
    sql, a = "SELECT DISTINCT ref_id FROM xu_ledger WHERE account_id=? AND kind='game' AND ref_id LIKE ?", (uid, slug + ":%")
    return sorted(r["ref_id"].split(":", 1)[1] for r in (conn.execute(sql, a).fetchall() if conn else q(sql, a)))


def _u18(uid):
    a = tui_xu._age(uid) if uid else None
    return a is not None and a < 18


def _left(uid, who, gid):
    """Số giây còn được chơi hôm nay của người dưới 18 tuổi; None = không giới hạn."""
    if not _u18(uid):
        return None
    r = {x["game_id"]: x["sec"] for x in q("SELECT game_id, sec FROM game_plays WHERE who=? AND day=?", (who, S.day_of()))}
    return max(0, min(U18_GAME - (r.get(gid) or 0), U18_DAY - sum(r.values())))


def _bal(uid):
    if not uid or not tui_xu.enabled():
        return None
    w = q("SELECT xu_mua, xu_thuong FROM xu_wallets WHERE account_id=?", (uid,), one=True)
    return int(w["xu_mua"] + w["xu_thuong"]) if w else 0


def _uid():
    import x24_events_auto
    return x24_events_auto.account_id()


# ------------------------------------------------------------------ trang
def _page(name):
    res = send_from_directory(S.WEB, name, conditional=False)
    res.headers["Cache-Control"] = "no-store"
    return res


@gplay.route("/games")
@gplay.route("/games/")
def games_page():
    return _page("index.html")


@gplay.route("/games/<slug>")
def play_page(slug):
    if "." in slug:       # tệp tĩnh như /games/kit.js
        from app import static_files
        return static_files("games/" + slug)
    r, _ = _game(slug)
    return _page("choi.html") if r else (_page("index.html"), 404)


@gplay.route("/games/nhac/<path:p>")
def nhac(p):
    from app import static_files
    res = make_response(static_files("games/nhac/" + p))
    res.headers["Cache-Control"] = "public, max-age=604800"
    return res


@gplay.route("/games/art/<path:p>")
def art(p):
    """Hình và phông chữ cho khung cách ly (nguồn gốc rỗng nên phông chữ cần CORS)."""
    from app import static_files
    res = make_response(static_files("games/art/" + p))
    res.headers["Access-Control-Allow-Origin"] = "*"
    res.headers["Cache-Control"] = "public, max-age=86400"
    return res


_KV = []


def kit_ver():
    """Dấu phiên bản của khung và kho hình: đổi một trong hai là máy người chơi tải lại, không ghép game mới với hình cũ."""
    if not _KV:
        h = hashlib.sha256(S._read("kit.js").encode())
        for d, ds, fs in [x for k in ("art", "nhac") for x in sorted(os.walk(os.path.join(S.WEB, k)))]:
            for f in sorted(fs):
                h.update(f"{f}{os.path.getsize(os.path.join(d, f))}".encode())
        _KV.append(h.hexdigest()[:10])
    return _KV[0]


@gplay.route("/games/khung/<slug>")
def frame(slug):
    r, test = _game(slug)
    if not r:
        return "Không có game này", 404
    code = S.code_for(r)
    o = request.host_url.rstrip("/")
    o = "https://" + o[7:] if o.startswith("http://") and request.headers.get("X-Forwarded-Proto") == "https" else o
    v = hashlib.sha256(code.encode()).hexdigest()[:10]
    t = f"&t={request.args['t']}" if test else ""
    res = Response('<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Xanh24 Games</title>'
                   f'<body><script src="/games/kit.js?v={kit_ver()}"></script><script src="/games/ma/{slug}.js?v={v}{t}"></script></body></html>', mimetype="text/html")
    res.headers["Content-Security-Policy"] = (f"sandbox allow-scripts; default-src 'none'; script-src 'self' {o}; style-src 'unsafe-inline'; img-src 'self' {o} data:; font-src 'self' {o}; "
                                              "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'")
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Robots-Tag"] = "noindex"
    return res


@gplay.route("/games/ma/<slug>.js")
def code(slug):
    r, test = _game(slug)
    if not r:
        return "", 404
    res = Response(S.code_for(r), mimetype="text/javascript")
    res.headers["Cache-Control"] = "no-store" if test else "public, max-age=31536000, immutable"
    return res


# ------------------------------------------------------------------ API
@gplay.route("/api/games")
def api_list():
    if not S.enabled():
        return jsonify(ok=True, enabled=False, items=[])
    rows = q("SELECT g.id, g.slug, g.title, g.how, g.aud, g.levels, g.shots, g.live_at, COALESCE(p.n,0) n FROM games g LEFT JOIN (SELECT game_id, COUNT(DISTINCT who) n FROM game_plays WHERE day>=? GROUP BY game_id) p ON p.game_id=g.id "
             "WHERE g.status='live' ORDER BY n DESC, g.live_at DESC, g.id LIMIT 200", (S.day_add(S.day_of(), -7),))
    res = jsonify(ok=True, enabled=True, aud={k: v.split(",")[0].split(":")[0] for k, v in S.AUD.items()},
                  items=[{"slug": r["slug"], "title": r["title"], "how": r["how"], "aud": r["aud"], "levels": r["levels"], "shots": S._jl(r["shots"], {}), "new": r["live_at"] > now() - 7 * 86400, "players": r["n"]} for r in rows])
    res.headers["Cache-Control"] = "public, max-age=60"
    return res


@gplay.route("/api/games/<slug>")
def api_game(slug):
    r, test = _game(slug)
    if not r:
        return jsonify(ok=False, error="Không có game này"), 404
    uid = _uid()
    who, new = _who(uid)
    c, sv = S.cfg(), None
    if uid and not test:
        sv = q("SELECT data FROM game_saves WHERE account_id=? AND game_id=?", (uid, r["id"]), one=True)
    pay = test or (c["xu_on"] and tui_xu.enabled())
    return _cookie(jsonify(ok=True, id=r["id"], slug=slug, title=r["title"], how=r["how"], test=test, login=bool(uid), levels=min(r["levels"], TEST_LEVELS) if test and r["status"] not in ("ready", "live", "hidden") else r["levels"],
                           prices=S._jl(r["prices"], {}) if pay else {}, bal=1000 if test else _bal(uid), save=S._jl(sv["data"], {}) if sv else None, bought=[] if test or not pay else _bought(uid, slug), left=None if test else _left(uid, who, r["id"]), rest=REST,
                           cap=c["xu_cap_u18"] if _u18(uid) else c["xu_cap"]), new)


@gplay.route("/api/games/<slug>/save", methods=["POST"])
def api_save(slug):
    r, test = _game(slug)
    uid = _uid()
    d = (request.get_json(silent=True) or {}).get("data")
    if not r or test or not uid or not isinstance(d, dict):
        return jsonify(ok=False), 200
    s = S._dj(d)
    if len(s) > 20000:
        return jsonify(ok=False, error="Dữ liệu lưu quá lớn"), 413
    ex("INSERT INTO game_saves(account_id,game_id,data,at) VALUES(?,?,?,?) ON CONFLICT(account_id,game_id) DO UPDATE SET data=excluded.data, at=excluded.at", (uid, r["id"], s, now()))
    return jsonify(ok=True)


@gplay.route("/api/games/<slug>/ping", methods=["POST"])
def api_ping(slug):
    """Trang chơi báo 30 giây một lần: số giây thật sự chơi và kết quả các ván vừa xong."""
    r, test = _game(slug)
    if not r:
        return jsonify(ok=False), 404
    d, uid = request.get_json(silent=True) or {}, _uid()
    who, new = _who(uid)
    a = [S._int(d.get("sec"), 0, PING_MAX), S._int(d.get("begins"), 0, 30), S._int(d.get("wins"), 0, 30), S._int(d.get("loses"), 0, 30)]
    if test:          # lượt thử của anh Giang vẫn ghi để AI biết ván nào khó, nhưng không tính vào KPI người chơi
        who = "t" + who[1:]
    if any(a):
        last = q("SELECT at FROM game_plays WHERE game_id=? AND who=? AND day=?", (r["id"], who, S.day_of()), one=True)
        if last:
            a[0] = min(a[0], max(0, now() - last["at"]) + 5)       # không khai quá thời gian đã trôi qua
        ex("INSERT INTO game_plays(game_id,who,day,sec,begins,wins,loses,at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(game_id,who,day) DO UPDATE SET sec=game_plays.sec+excluded.sec, "
           "begins=game_plays.begins+excluded.begins, wins=game_plays.wins+excluded.wins, loses=game_plays.loses+excluded.loses, at=excluded.at", (r["id"], who, S.day_of(), *a, now()))
    return _cookie(jsonify(ok=True, left=None if test else _left(uid, who, r["id"])), new)


@gplay.route("/api/games/<slug>/spend", methods=["POST"])
def api_spend(slug):
    r, test = _game(slug)
    if not r:
        return jsonify(ok=False, error="Không có game này"), 404
    d = request.get_json(silent=True) or {}
    item = str(d.get("item") or "")
    price = S._jl(r["prices"], {}).get(item)
    if not isinstance(price, int) or price < 1:
        return jsonify(ok=False, error="Món này chưa bán"), 400
    if test:
        return jsonify(ok=True, test=True, price=price)
    c = S.cfg()
    if not c["xu_on"]:
        return jsonify(ok=False, error="Mục Games chưa mở bán vật phẩm"), 409
    if d.get("price") != price:        # giá vừa đổi: không trừ khác số khách đã đồng ý
        return jsonify(ok=False, error="Giá vừa thay đổi, bạn mở lại game giúp nhé", code="price"), 409
    uid, err = tui_xu._need()
    if err:
        return err
    cap = c["xu_cap_u18"] if _u18(uid) else c["xu_cap"]

    def body(conn, op_id):
        w = tui_xu._wallet(conn, uid)
        if d.get("keep") and item in _bought(uid, slug, conn):
            return {"ok": True, "price": 0, "bal": int(w["xu_mua"] + w["xu_thuong"])}
        if _day_spent(uid, conn) + price > cap:
            raise tui_xu.XuError(f"Hôm nay bạn đã dùng gần hết mức {cap} Xu cho Games. Mai chơi tiếp nhé, các ván vẫn miễn phí.", 429)
        t, m = tui_xu._split_cost(w, price, True)
        tui_xu._apply(conn, uid, -m, -t, "game", "game", f"{slug}:{item}", f"Games: {r['title']}", "user", op_id)
        return {"ok": True, "price": price, "bal": int(w["xu_mua"] + w["xu_thuong"]) - price}
    try:
        return jsonify(tui_xu.run_op(uid, "game:" + str(d.get("idem") or ""), "game", body) if len(str(d.get("idem") or "")) >= 8 else {"ok": False, "error": "Thiếu mã chống lặp"})
    except tui_xu.XuError as e:
        return jsonify(ok=False, error=str(e), code="xu" if "Không đủ" in str(e) else ""), e.status
