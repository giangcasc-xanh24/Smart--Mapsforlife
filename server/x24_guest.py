"""Mục Khách trên xanh24.com (/guest): khách quét mã QR cạnh Mai trên kiosk để trò chuyện tiếp với Mai trên điện thoại.

- Kiosk mở Lễ tân ảo → POST /api/public/guest/handoff tạo một phiên (mã ngẫu nhiên khó đoán), kiosk hiện QR
  xanh24.com/guest/<mã> cạnh avatar Mai. Sau mỗi câu trả lời, kiosk gửi lại lịch sử (/api/public/guest/<mã>/sync).
- Điện thoại mở xanh24.com/guest/<mã>: thấy lại đoạn chat vừa rồi, hỏi tiếp (Mai AI, cùng dữ liệu toà nhà); lịch sử lưu ở
  x24_guest_chats. Phiên khách chưa đăng nhập: kiosk ngừng ghi khi hết phiên; mở lại được trong 7 ngày.
- Khách đăng nhập / đăng ký tài khoản Xanh24 → phiên gắn vào tài khoản (giữ mãi), cùng Sự kiện đã lưu và Xanh24 Go! ở /guest.

Bảng x24_guest_chats chỉ tạo khi XANH24_GUEST=1 (SQL: server/migrations_main/0007_x24_guest.sql).
"""
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

from flask import Blueprint, jsonify, make_response, request, send_from_directory

from db import connect, ex, now, q

xg = Blueprint("xg", __name__)
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "guest")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
ANON_TTL = 7 * 86400
MAX_MSGS = 80

SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_guest_chats(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token TEXT NOT NULL UNIQUE,
  building TEXT NOT NULL,
  screen TEXT DEFAULT '',
  lang TEXT DEFAULT 'vi',
  msgs TEXT DEFAULT '[]',
  account_id INTEGER,
  source TEXT DEFAULT 'kiosk',
  kiosk_open INTEGER DEFAULT 1,
  created_at INTEGER, updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_guest_chats_a ON x24_guest_chats(account_id, updated_at)
"""


def enabled():
    return os.environ.get("XANH24_GUEST", "").strip() == "1"


def init_guest(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Khách xanh24.com/guest: đã bật, bảng x24_guest_chats sẵn sàng)")
    return True


def public_base():
    return (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) or "https://www.xanh24.com"


_rate = {}
_lock = threading.Lock()


def _rate_ok(key, limit=20, per=60):
    t = time.time()
    with _lock:
        arr = [x for x in _rate.get(key, []) if t - x < per]
        if len(arr) >= limit:
            _rate[key] = arr
            return False
        _rate[key] = arr + [t]
        if len(_rate) > 5000:
            _rate.clear()
    return True


def _ip():
    return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()


def _clean_msgs(lst):
    out = []
    for m in (lst or [])[-MAX_MSGS:]:
        if not isinstance(m, dict):
            continue
        qq = re.sub(r"\s+", " ", str(m.get("q") or "")).strip()[:300]
        a = str(m.get("a") or "").strip()[:2000]
        if qq and a:
            out.append({"q": qq, "a": a, "units": [str(u)[:120] for u in (m.get("units") or [])][:6] if isinstance(m.get("units"), list) else [],
                        "t": int(m.get("t") or now()), "src": "kiosk" if m.get("src") == "kiosk" else "web"})
    return out


def _building(slug):
    import sb
    try:
        b, _ = sb.building(slug)
    except Exception:
        b = None
    return b


NOT_ME = "Mai nghe câu này chưa giống giọng chủ tài khoản nên chưa dám dùng thông tin riêng. Nếu đúng là anh/chị thì chạm nút Đúng là tôi bên dưới, nhập mã số bốn chữ số, Mai làm ngay ạ."

NOT_SURE = "Mai chưa kịp nhận ra giọng của câu này nên chưa dám dùng thông tin riêng. Nếu là chủ tài khoản, anh/chị nói lại một lần, hoặc chạm nút Đúng là tôi bên dưới rồi nhập mã số bốn chữ số ạ."
OLD_PAGE = "Mai chưa nhận ra giọng của câu này nên chưa dám dùng thông tin riêng. Khung chat này đang là bản cũ, anh/chị đóng app rồi mở lại giúp Mai, hoặc gõ câu hỏi thay cho nói ạ."


def _account():
    try:
        import x24_events_auto
        return x24_events_auto.account_id()
    except Exception:
        return None


def _row(token):
    if not TOKEN_RE.match(token or ""):
        return None
    return q("SELECT * FROM x24_guest_chats WHERE token=?", (token,), one=True)


def _can_read(r, uid):
    if r["account_id"]:
        return uid == r["account_id"]
    return (r["updated_at"] or 0) > now() - ANON_TTL


def general(r):
    """Phiên mở trên web/app (không qua QR kiosk): Mai dùng dữ liệu chung của Xanh24, không gắn toà nhà (Giang 12/12/2026)."""
    return r["source"] != "kiosk" or not r["building"] or _campus(r)


def _campus(r):
    """Quét QR từ kiosk trường học: điện thoại của sinh viên mở thẳng trợ lý riêng, không phải lễ tân toà nhà (server/sb_campus.py)."""
    import sb_campus
    return r["source"] == "kiosk" and sb_campus.is_campus_slug(r["building"])


def _name(r):
    if general(r):
        return "Xanh24"
    b = _building(r["building"]) or {}
    return b.get("display_name") or b.get("name") or r["building"]


def _pub(r, uid=None):
    out = _pub0(r, uid)
    try:  # Túi Xu Go!: nút "Cảm ơn Mai" dưới câu trả lời thật, ẩn khi đã cảm ơn (chỉ người đã đăng nhập, chủ cuộc trò chuyện)
        import tui_xu
        if tui_xu.enabled():
            out["xu"] = {"on": True, "thanked": tui_xu.thanked(r["token"]) if out.get("mine") else {}, "kinds": list(tui_xu.GIFT_KINDS)}
    except Exception as e:
        print(f"  (guest xu: {type(e).__name__}: {e})")
    return out


def _tips(uid, msgs):
    """Câu gợi ý theo giờ trên máy khách và theo thói quen."""
    import mai_general
    import mai_suggest
    try:
        import mai_person
        return mai_suggest.build(mai_general.SUGGESTED, uid, msgs, request.headers.get("X-Tz"), None, mai_person.profile(uid))
    except Exception as e:
        print(f"  (mai suggest: {type(e).__name__}: {e})")
        return {"suggested": mai_general.SUGGESTED, "hello": ""}


@xg.route("/api/public/guest/suggest")
def suggest():
    """Gợi ý cho ô chat: lúc mới mở trang, và làm mới khi sang khung giờ khác."""
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    uid, r = _account(), _row(str(request.args.get("t") or "")[:60])
    msgs = r["msgs"] if r and _can_read(r, uid) and general(r) and not _campus(r) else None
    return jsonify(ok=True, **_tips(uid, msgs))


def _pub0(r, uid=None):
    import sb
    import sb_mai
    if general(r):
        import mai_general
        try:
            msgs = json.loads(r["msgs"] or "[]")
        except ValueError:
            msgs = []
        lang = r["lang"] or "vi"
        hello = ""
        sug = mai_general.SUGGESTED_EN if lang == "en" else mai_general.SUGGESTED
        if _campus(r):
            import sb_campus
            sug = sb_campus.suggested(r["building"], lang) or sug
        else:
            if lang != "en":
                tips = _tips(uid if uid and r["account_id"] == uid else None, msgs)
                sug, hello = tips["suggested"], tips["hello"]
        return {"token": r["token"], "building": "", "building_name": "Xanh24", "mode": "general", "campus": _campus(r), "lang": lang, "msgs": msgs,
                "mine": bool(uid and r["account_id"] == uid), "claimed": bool(r["account_id"]), "mai": {},
                "suggested": sug, "hello": hello, "ai": sb_mai.chat_on(),
                "source": r["source"], "url": f"{public_base()}/guest/{r['token']}"}
    b = _building(r["building"]) or {}
    kb = sb_mai.kiosk_kb(r["building"]) if b else {}
    lang = r["lang"] or "vi"
    sug = [s.get("en") if lang == "en" and s.get("en") else s.get("vi") for s in (kb.get("suggested") or [])]
    sug = [x for x in sug if x][:6] + (["Quanh toà nhà có chỗ ăn trưa nào ngon?", "Hôm nay quanh đây có sự kiện gì?"] if lang == "vi"
                                       else ["Where can I have lunch nearby?", "Any events around here today?"])
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    return {"token": r["token"], "building": r["building"], "building_name": b.get("display_name") or b.get("name") or r["building"],
            "lang": lang, "msgs": msgs, "mine": bool(uid and r["account_id"] == uid), "claimed": bool(r["account_id"]),
            "mai": sb.mai_media(b) if b else {}, "suggested": sug, "mode": "building", "ai": sb_mai.chat_on(), "source": r["source"],
            # đang gắn với màn hình kiosk (khách vừa quét QR, phiên kiosk chưa đóng): chỉ lúc này Mai mới đóng vai lễ tân khi mở lại
            "live": bool(r["source"] == "kiosk" and r["kiosk_open"]), "updated_at": r["updated_at"],
            "url": f"{public_base()}/guest/{r['token']}"}


# ------------------------------------------------------------------ trang
def build():
    """Mã bản triển khai; trống khi chạy ngoài Vercel (trang không tự tải lại)."""
    return re.sub(r"[^A-Za-z0-9]", "", os.environ.get("VERCEL_DEPLOYMENT_ID") or os.environ.get("VERCEL_GIT_COMMIT_SHA") or "")[-16:]


@xg.route("/api/public/version/guest")
def guest_build():
    """Trang Mai hỏi khi khách quay lại: khác mã trong trang thì tải lại. Không chạm cơ sở dữ liệu; sw.js không lưu /api/public/version*."""
    return jsonify(build=build())


@xg.route("/guest")
@xg.route("/guest/")
@xg.route("/guest/<token>")
def guest_page(token=None):
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        r = make_response(f.read().replace("</head>", f'<meta name="x24-build" content="{build()}">\n</head>', 1))
    r.add_etag()
    r.make_conditional(request)
    r.headers["Cache-Control"] = "no-cache"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


@xg.route("/mai-nghe")
def lock_page():
    """Màn hỏi Mai lúc điện thoại đang khoá (app Android Xanh24 Go!): không gửi tài khoản, chỉ hỏi chuyện chung."""
    r = send_from_directory(os.path.join(os.path.dirname(WEB), "mai-nghe"), "index.html")
    r.headers["X-Robots-Tag"] = "noindex"
    r.headers["Cache-Control"] = "no-cache"
    return r


# ------------------------------------------------------------------ kiosk → phiên khách
@xg.route("/api/public/guest/handoff", methods=["POST"])
def handoff():
    """Kiosk tạo phiên khi khách mở Lễ tân ảo. Trả mã, link và ma trận QR để kiosk vẽ."""
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    if not _rate_ok("handoff|" + _ip(), limit=30):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    d = request.get_json(silent=True) or {}
    slug = str(d.get("b") or "")[:60]
    if not _building(slug):
        return jsonify(ok=False, error="Không có toà nhà"), 404
    token = secrets.token_urlsafe(16)
    t = now()
    ex("INSERT INTO x24_guest_chats(token,building,screen,lang,msgs,source,kiosk_open,created_at,updated_at) VALUES(?,?,?,?,?,'kiosk',1,?,?)",
       (token, slug, str(d.get("screen") or "")[:20], "en" if d.get("lang") == "en" else "vi",
        json.dumps([dict(m, src="kiosk") for m in _clean_msgs(d.get("msgs"))], ensure_ascii=False), t, t))
    url = f"{public_base()}/guest/{token}"
    try:
        import go_qr
        qr = go_qr.encode(url)
    except Exception:
        qr = None
    extra = {}
    try:  # quét chiều ngược: điện thoại có tài khoản → kiosk nhận ra khách (server/x24_checkin.py)
        import x24_checkin
        extra = x24_checkin.handoff_extra(token, slug)
    except Exception as e:
        print(f"  (guest handoff: {type(e).__name__}: {e})")
    return jsonify(ok=True, token=token, url=url, qr=qr, **extra)


@xg.route("/api/public/guest/<token>/sync", methods=["POST"])
def kiosk_sync(token):
    """Kiosk gửi lịch sử chat của phiên (cả câu trả lời tại máy, không qua AI). end=true: khách rời kiosk."""
    if not enabled():
        return jsonify(ok=False), 404
    r = _row(token)
    if not r or r["source"] != "kiosk" or not r["kiosk_open"]:
        return jsonify(ok=False, error="Phiên đã đóng"), 404
    if not _rate_ok("sync|" + _ip(), limit=60):
        return jsonify(ok=False), 429
    d = request.get_json(silent=True) or {}
    kmsgs = [dict(m, src="kiosk") for m in _clean_msgs(d.get("msgs"))]
    try:
        old = json.loads(r["msgs"] or "[]")
    except ValueError:
        old = []
    # giữ câu khách đã hỏi trên điện thoại, thay phần kiosk bằng bản mới nhất
    web = [m for m in old if m.get("src") == "web"]
    merged = sorted(kmsgs + web, key=lambda m: m.get("t") or 0)[-MAX_MSGS:]
    ex("UPDATE x24_guest_chats SET msgs=?, kiosk_open=?, updated_at=? WHERE id=?",
       (json.dumps(merged, ensure_ascii=False), 0 if d.get("end") else 1, now(), r["id"]))
    return jsonify(ok=True)


# ------------------------------------------------------------------ điện thoại / web
@xg.route("/api/public/guest/start", methods=["POST"])
def start():
    """Mở phiên trò chuyện mới với Mai trên web (không qua kiosk)."""
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    if not _rate_ok("start|" + _ip(), limit=10):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    d = request.get_json(silent=True) or {}
    uid = _account()
    token = secrets.token_urlsafe(16)
    t = now()
    ex("INSERT INTO x24_guest_chats(token,building,lang,msgs,account_id,source,kiosk_open,created_at,updated_at) VALUES(?,?,?,'[]',?,'web',0,?,?)",
       (token, "", "en" if d.get("lang") == "en" else "vi", uid, t, t))
    return jsonify(ok=True, **_pub(_row(token), uid))


@xg.route("/api/public/guest/<token>")
def get_chat(token):
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    r = _row(token)
    uid = _account()
    if not r:
        return jsonify(ok=False, error="Không tìm thấy cuộc trò chuyện"), 404
    if not _can_read(r, uid):
        if uid and r["account_id"] and r["source"] == "kiosk" and r["kiosk_open"]:
            return jsonify(ok=False, error="Màn hình này đang phục vụ một khách khác. Bạn chờ lượt sau rồi quét mã mới nhé.", code="busy"), 403
        return jsonify(ok=False, error="Cuộc trò chuyện này đã hết hạn hoặc thuộc tài khoản khác",
                       code="login" if r["account_id"] else "expired"), 403
    out = _pub(r, uid)
    try:  # thẻ "Chào Mai trên màn hình" / check-in toà nhà khi mở từ QR kiosk
        import x24_checkin
        out["kiosk"] = x24_checkin.state_for_phone(r, uid)
    except Exception as e:
        print(f"  (guest kiosk state: {type(e).__name__}: {e})")
    return jsonify(ok=True, **out)


@xg.route("/api/public/guest/<token>/ask", methods=["POST"])
def ask(token):
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    r = _row(token)
    uid = None if (request.get_json(silent=True) or {}).get("lock") else _account()  # máy đang khoá: coi như khách lạ
    if not r or not _can_read(r, uid):
        return jsonify(ok=False, error="Cuộc trò chuyện đã hết hạn"), 403
    if not _rate_ok("gask|" + _ip(), limit=15):
        return jsonify(ok=False, error="Bạn hỏi nhanh quá, thử lại sau ít phút"), 429
    d = request.get_json(silent=True) or {}
    import sb_mai
    import mai_general
    question = mai_general._tidy(d.get("q"), 20000)
    if not question:
        return jsonify(ok=False, error="Câu hỏi không hợp lệ"), 400
    if len(question) > mai_general.MAX_Q_WEB:
        return jsonify(ok=False, error=f"Đoạn này dài quá, Mai đọc được tối đa {mai_general.MAX_Q_WEB:,} ký tự mỗi lần. Bạn chia nhỏ ra giúp Mai nhé."
                       .replace(",", ".", 1)), 400
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    import mai_ride
    hist = [dict(mai_ride.memo(m), q=m["q"], a=m["a"]) for m in msgs[-mai_general.HIST_N:] if isinstance(m, dict) and m.get("q")]
    lang = r["lang"] or "vi"
    if general(r) or len(question) > sb_mai.MAX_Q:  # dán văn bản dài ở phiên toà nhà: việc soạn / tóm tắt, không phải câu hỏi về toà nhà
        if d.get("str"):  # máy của chủ nghe ra giọng người lạ: trả lời như với khách, không đọc hồ sơ và chuyện cũ
            hist = []
        geo = d.get("geo") if isinstance(d.get("geo"), (list, tuple)) and len(d.get("geo")) == 2 else None
        if not geo and _campus(r):
            import sb_campus
            geo = sb_campus.default_geo(r)
        out = _ask_general(question, lang, hist, geo, None if d.get("str") else uid, bool(d.get("mus")), bool(d.get("app")), d.get("scr") if d.get("scr") in (1, 2, 3, 4) else 0)
        if d.get("str") and uid and lang != "en" and not out.get("emg") and re.search("đăng nhập", out.get("text") or "", re.I) and "đăng nhập" not in question.lower():
            out = {"ok": True, "kind": "answer", "text": OLD_PAGE if not d.get("me") else NOT_SURE if d.get("str") == 2 else NOT_ME}  # họ đã đăng nhập rồi, chỉ là máy chưa nhận ra giọng
    elif sb_mai.chat_on():
        out, code = sb_mai.ask_core(r["building"], question, lang, hist, (r["screen"] or None))
        if code != 200:
            out = dict(sb_mai.answer(r["building"], question, lang), ok=True, ads=[], places=[], units=[])
    else:
        out = sb_mai.weather(r["building"], question, lang) or dict(sb_mai.answer(r["building"], question, lang), ok=True, ads=[], places=[], units=[])
    if d.get("lock"):
        import mai_music
        lt = mai_music.light(mai_music._raw(question), 3, hist)
        if lt and lt["music"]["cmd"] == "lock":  # trang /mai-nghe nói xong thì tự đóng và tắt màn hình
            out = dict(lt, text="Dạ, Mai cho máy nghỉ đây ạ.")
        elif lt:
            out = {"kind": "music", "text": "Máy đang khoá nên Mai chưa chỉnh được độ sáng. Bạn mở khoá rồi bảo lại Mai nhé.", "by": "mau"}
    if (out.get("music") or {}).get("items") and not d.get("mv"):  # trang mở từ trước khi có trình phát: đừng nói là đang mở nhạc
        out["text"] = "Dạ, trang này đang là bản cũ nên chưa phát được nhạc. Mình đóng trang rồi mở lại, sau đó bảo Mai mở nhạc lần nữa nhé ạ."
    if d.get("lock") and out.pop("ride", None):
        out["text"] = "Máy đang khoá nên Mai chưa mở Grab được. Bạn mở khoá rồi bảo lại Mai gọi xe nhé."
    m = {"q": question, "a": out.get("text") or "", "units": out.get("units") or [], "links": out.get("links") or [],
         "t": now(), "src": "web", "id": secrets.token_hex(4), "k": str(out.get("kind") or "")[:12]}  # id + loại câu: Túi Xu (cảm ơn Mai)
    for k in ("cards", "tour", "spots", "choices", "drinks", "drink", "wallet", "home", "products", "learn", "go_ad", "weather", "travel", "stay", "tel", "quiet", "eld", "care", "call", "music", "news", "ride"):
        if out.get(k):
            m[k] = out[k]
    if d.get("str") and uid:
        m["odd"] = out["odd"] = True  # trang hiện nút "Đúng là tôi", tải lại trang vẫn còn
    by = out.pop("by", None)
    if by:
        m["by"] = by  # câu đi qua lối tắt: "mau" = câu soạn sẵn, "mau+ai" = AI viết lại lời (để đếm tỷ lệ)
    out.pop("emg", None), out.pop("emg_label", None), out.pop("keep", None)
    if out.get("intent") and not out.get("quiet"):  # chuyện sức khoẻ, buồn đau không thành "thói quen"
        m["it"] = str(out["intent"])[:60]  # chủ đề khách hay hỏi → Mai ghi nhớ thói quen (mai_shop.prefs)
    need = out.pop("travel_need", None)
    if need:
        import mai_travel
        out["travel_job"] = mai_travel.job(need, token)
    sp = out.pop("shop_spec", None)
    out.pop("learn", None)
    if uid and m.get("learn"):
        try:
            import mai_shop
            mai_shop.prefs_forget(uid)
        except Exception:
            pass
    if sp:  # Mai đi tìm, lọc, so sánh hàng thật: trang gọi tiếp /shop với phiếu có chữ ký
        import mai_shop
        out["shop_job"] = mai_shop.job(sp, token)
        out["shop_q"] = m["shop_q"] = sp["query"]
    msgs.append(m)
    ex("UPDATE x24_guest_chats SET msgs=?, account_id=COALESCE(account_id, ?), updated_at=? WHERE id=?",
       (json.dumps(msgs[-MAX_MSGS:], ensure_ascii=False), uid, now(), r["id"]))
    if general(r) and not _campus(r) and lang != "en":
        out["suggested"] = _tips(uid, msgs)["suggested"]
    return jsonify(**out, mid=m["id"], k=m["k"])


NO_LOCK = ("Bạn (AI) KHÔNG tự tắt màn hình, khoá máy, chỉnh độ sáng, dừng nhạc được: những việc đó có lệnh riêng, câu đang hỏi KHÔNG khớp lệnh nào nên CHƯA có gì xảy ra. TUYỆT ĐỐI KHÔNG nói đã tắt, đang tắt; "
           "hãy mời họ nói đúng câu lệnh, ví dụ \"Tắt màn hình\", \"Dừng nhạc\". ")
IN_APP = ("\nNGƯỜI DÙNG ĐANG Ở TRONG APP \"Xanh24 Go! Cho ông bà\", đã đăng nhập sẵn. KHÔNG bảo họ mở xanh24.com, mở trình duyệt, đăng nhập hay sang trang khác: mọi thứ làm ngay trong app. "
          "Màn hình chính có các nút Ví Xu, Bản đồ, Xem thêm (Chỉ đường về nhà, Địa chỉ nhà, Nhắn chữ với Mai, Sự kiện, Phim hài, Trang cá nhân). "
          "Muốn lưu địa chỉ nhà thì họ chỉ cần nói: Nhập địa chỉ nhà. Muốn về nhà thì nói: Chỉ đường về nhà. " + NO_LOCK)


def _go_ver():
    """Đang mở trong app Android Xanh24 Go! (WebView tự ghi tên app) thì trả về (số chính, số phụ), không thì None."""
    m = re.search(r"Xanh24GoApp/(\d+)\.(\d+)", request.headers.get("User-Agent") or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def _in_go(ver):
    return (f"\nNGƯỜI DÙNG ĐANG Ở TRONG APP ANDROID \"Xanh24 Go!\" (bản {ver[0]}.{ver[1]}), đã cài xong. TUYỆT ĐỐI KHÔNG mời cài, tải app Xanh24 Go! hay bảo mở app; không nói \"trên web\", "
            "không chọn trang K20, K12. " + NO_LOCK + "Hỏi app có gì thì kể cách dùng ngay trong app. "
            + ("Độ sáng màn hình Mai chỉnh được thật: họ chỉ cần nói \"giảm độ sáng màn hình\", \"tăng độ sáng\", \"để độ sáng 30 phần trăm\". " if ver >= (0, 2)
               else "Bản này cũ, chưa chỉnh được độ sáng, chưa nghe nhạc khi sang app khác: mời họ CẬP NHẬT app (đóng app mở lại rồi bấm Cập nhật, hoặc tab Tiện ích). ")
            + ("Gọi \"Mai ơi\" được cả khi app đã đóng, màn hình tắt, " + ("app tự bật sẵn, tắt bằng nút dưới ô chat. " if ver >= (0, 6) else "sau khi bật nút Bật gọi Mai ơi dưới ô chat. ") + "App tự cập nhật lúc 3 giờ sáng. " if ver >= (0, 4) else "")
            + ("Mai tắt được màn hình (khoá máy) khi họ nói đúng câu \"Tắt màn hình\"; lần đầu máy hỏi quyền một lần." if ver >= (0, 5)
               else "Bản này chưa tắt được màn hình: mời bấm nút nguồn, hoặc CẬP NHẬT app để Mai tắt giúp."))


_APP_LINK = ("App Android Xanh24 Go!", "Cài ứng dụng Xanh24 Go!")
_APP_ASK = re.compile(r"\b(cài|tải|cách tải|cài đặt)\b.{0,20}\b(app|ứng dụng|xanh24 go)", re.I)


def _no_install(out):
    """Đang ở trong app rồi: bỏ nút mời cài app."""
    if out.get("links"):
        out["links"] = [x for x in out["links"] if not (isinstance(x, dict) and x.get("label") in _APP_LINK)]
    if out.get("choices"):
        out["choices"] = [x for x in out["choices"] if not _APP_ASK.search(f"{x.get('label')} {x.get('ask')}" if isinstance(x, dict) else str(x))]
    return out


def _ask_general(question, lang, hist, geo=None, uid=None, playing=False, in_app=False, scr=0):
    """Trợ lý riêng trên web: đọc hồ sơ chủ tài khoản MỖI câu (tên, giới tính, tuổi) để xưng hô và tư vấn hợp người."""
    import mai_person
    try:
        person = mai_person.profile(uid)
    except Exception as e:
        print(f"  (mai person: {type(e).__name__}: {e})")
        person = None
    pf = None
    if uid:
        try:  # thói quen, sở thích Mai ghi nhớ từ các lần trò chuyện trước của chính tài khoản này
            import mai_shop
            pf = mai_shop.prefs(uid)
        except Exception as e:
            print(f"  (mai prefs: {type(e).__name__}: {e})")
    import mai_elder
    care = mai_elder.state(question, hist, person, pf)
    import mai_care
    try:  # người thân nhờ Mai chăm: cách gọi đã chọn, lời dặn, số liệu thật
        care = mai_care.elder_state(care, uid, person)
        care = mai_care.carer_state(care, uid, question, hist)
        extra = mai_care.prompt(uid, care)
        if extra:
            care = dict(care, extra=extra)
    except Exception as e:
        print(f"  (mai care: {type(e).__name__}: {e})")
    person = mai_elder.person_for(person, care)
    if in_app and person and lang != "en":
        person = dict(person, note=IN_APP)
    go = None if in_app else _go_ver()
    if go:
        if go < (0, 2):
            scr = 0  # app bản cũ chưa có phần chỉnh độ sáng: mời cập nhật, đừng mời cài
        person = dict(person or {"name": "", "full_name": "", "gender": "", "age": None, "pronoun": "", "call": "", "elder": False}, go=_in_go(go))
    # nguy cấp đang xảy ra → câu an toàn + nút gọi 115 ngay, trước AI, lối tắt và bộ lọc từ xấu
    out = mai_elder.emergency(question, lang, (person or {}).get("pronoun"))
    if not out and lang != "en":
        try:  # gọi xe: hỏi xác nhận lộ trình rồi đưa sang Grab
            import mai_ride
            out = mai_ride.act(question, hist, uid, geo)
        except Exception as e:
            print(f"  (mai ride: {type(e).__name__}: {e})")
    if not out:
        try:
            out = mai_care.handle(question, uid, hist)
        except Exception as e:
            print(f"  (mai care: {type(e).__name__}: {e})")
    if not out and lang != "en":
        try:  # địa chỉ nhà đã lưu trong tài khoản: nhập bằng lời, "chỉ đường về nhà"
            import mai_home
            out = mai_home.act(question, hist, uid, geo)
        except Exception as e:
            print(f"  (mai home: {type(e).__name__}: {e})")
    if not out:
        out = _listen(question, lang, hist, pf, playing, uid, scr)
    out = dict(out, ok=True) if out else _ask_general0(question, lang, hist, geo, uid, person, pf, care)
    said = out.pop("home_say", "") if out else ""
    if said and uid:
        try:  # AI nghe ra địa chỉ nhà trong câu nói tự nhiên: lưu thật rồi mới nói là đã lưu
            import mai_home
            out = dict(mai_home.heard(uid, said, question, hist, geo) or out, ok=True)
        except Exception as e:
            print(f"  (mai home: {type(e).__name__}: {e})")
    elif out and lang != "en":
        try:
            import mai_home
            out = dict(mai_home.honest(out, question, uid) or out, ok=True)
        except Exception as e:
            print(f"  (mai home: {type(e).__name__}: {e})")
    try:
        if mai_care.observe(uid, question, care, out):
            out["care_flush"] = True  # trang gọi gửi thư báo ngay
        elif out and care["mode"] == "carer" and out.get("kind") != "care" and not out.get("emg") and mai_care.enabled() and not mai_care.caring(uid):
            out["care"] = "offer"
    except Exception as e:
        print(f"  (mai care: {type(e).__name__}: {e})")
    if out and out.get("way"):
        try:
            import mai_ride
            mai_ride.offer(out, lang)
        except Exception as e:
            print(f"  (mai ride: {type(e).__name__}: {e})")
    if out and out.get("text"):
        out["text"] = mai_person.personalize(out["text"], person)
    if out and go:
        _no_install(out)
    if out and care["mode"] == "elder":
        out["eld"] = care["pron"] or "bác"  # trang: chữ to hơn, lời mời nước gọi đúng ngôi
        if care["quiet"]:
            out["quiet"] = True
    return out


def _listen(question, lang, hist, pf, playing=False, uid=None, scr=0):
    """Mở nhạc theo yêu cầu, điều khiển nhạc đang mở, gợi ý phim, kể tin thời sự: Mai làm ngay, không gọi AI."""
    import mai_general
    try:
        if mai_general.is_task(question, hist):
            return None
        import mai_films
        import mai_music
        import mai_news
        return mai_music.handle(question, playing, pf, lang, hist, scr) or mai_films.handle(question, uid, hist, lang) or mai_news.handle(question, hist, lang)
    except Exception as e:
        print(f"  (mai listen: {type(e).__name__}: {e})")
        return None


def _nearby_only(done):
    """Câu trả lời khi tìm "gần đây" không ra mà AI không dùng được: câu ngắn + thẻ tìm quanh đây trên Google Maps."""
    return {"ok": True, "kind": "answer", "text": done.get("text") or "", "spots": done.get("spots") or [], "units": [], "links": []}


def _ask_general0(question, lang, hist, geo=None, uid=None, person=None, pf=None, care=None):
    import mai_general
    import sb_mai
    task = sb_mai.chat_on() and mai_general.is_task(question, hist)
    if sb_mai.chat_on() and not task:
        try:  # hỏi về một điểm du lịch (Sa Pa, Đà Lạt…) → Mai tư vấn: thời tiết thật, mùa đẹp, đi lại, ảnh, tour đối tác
            import mai_travel
            dest = mai_travel.detect(question, hist)
            if dest:
                return dict(mai_travel.answer(question, dest, lang, hist, person), ok=True, units=[])
        except Exception as e:
            print(f"  (mai travel: {type(e).__name__}: {e})")
    try:  # Mai tự làm được (tìm chỗ gần đây, chỉ đường, mở chức năng) → trả thẻ để chọn, không gọi AI
        import mai_actions
        # văn bản dán vào / nhờ soạn, dạy, dịch → để AI làm (mục B8), không dò lệnh chỉ đường, thời tiết… trong đó
        done = None if task else mai_actions.act(question, lang, geo, hist, uid)
    except Exception as e:
        print(f"  (mai actions: {type(e).__name__}: {e})")
        done = None
    near = None
    if done and done.get("handoff"):  # tìm "gần đây" không ra → AI gợi ý theo khu vực, giữ thẻ Google Maps của bước tìm
        near = done.get("near") or {}
        if not sb_mai.chat_on():
            return _nearby_only(done)
    elif done:
        import mai_tone  # số liệu thật giữ nguyên, lời do AI viết lại theo đúng câu hỏi cho bớt máy móc
        if not (done.get("spots") and (person or {}).get("note") == IN_APP):  # trong app, câu chỉ đường do app tự nói sau khi có đường đi: gọi AI chỉ làm người dùng đợi thêm 2 đến 4 giây
            done = mai_tone.say(question, done, lang, hist, person)
        done["by"] = "mau+ai" if done.pop("toned", None) else "mau"
        return dict(done, ok=True, units=[], links=done.get("links") or [])
    if not sb_mai.chat_on():
        return {"ok": True, "kind": "unknown", "text": "Mai đang tạm nghỉ, anh/chị quay lại sau ít phút nhé." if lang == "vi"
                else "Mai is taking a short break, please come back in a few minutes.", "units": [], "links": []}
    try:
        res = mai_general.think(question, lang, hist, person, pf, near, geo, care)
    except sb_mai.AIError as e:
        print(f"  (mai web: {e})")
        if near is not None:  # AI lỗi vẫn còn thẻ tìm quanh đây trên Google Maps
            return _nearby_only(done)
        try:  # AI không gọi được (hết tiền, lỗi mạng…) → vẫn trả lời từ kho dữ liệu chung đã duyệt nếu có câu khớp
            kb = sb_mai.answer(sb_mai.GENERAL, question, lang)
        except Exception:
            kb = {}
        if kb.get("kind") in ("answer", "refused"):
            return {"ok": True, "kind": kb["kind"], "text": kb["text"], "units": [], "links": []}
        return {"ok": True, "kind": "error", "text": "Mai chưa trả lời được lúc này, anh/chị thử lại sau ít phút nhé." if lang == "vi"
                else "Mai can't answer right now, please try again in a few minutes.", "units": [], "links": []}
    try:  # câu Mai web chưa trả lời được / từ chối → hàng chờ của "Dữ liệu chung" trong /admin để bổ sung kiến thức
        if res["kind"] == "unknown":
            sb_mai.log_question(sb_mai.GENERAL, question, "unanswered", "web", lang)
        elif res["kind"] == "refused":
            sb_mai.log_question(sb_mai.GENERAL, question, "warning", "web", lang, "AI đánh giá không phù hợp")
    except Exception as e:
        print(f"  (mai web log: {type(e).__name__}: {e})")
    if near is not None and res["kind"] in ("unknown", "refused"):  # AI không giúp được → vẫn trả câu + thẻ tìm quanh đây
        return _nearby_only(done)
    by = None
    if res.get("weather") or (res.get("cards") and not res.get("model")):  # AI nhận ra câu thời tiết / thẻ ăn uống chọn trước: lời vẫn là câu mẫu
        import mai_tone
        res = mai_tone.say(question, res, lang, hist, person)
        by = "mau+ai" if res.get("toned") else "mau"
    out = {"ok": True, "kind": res["kind"], "text": res["text"], "units": [], "links": res.get("links") or [], "intent": res.get("intent") or ""}
    for k in ("spots", "cards", "tour", "choices", "shop_spec", "learn", "home_say", "go_ad", "weather", "travel", "travel_need", "stay", "quiet"):  # thẻ quán Mai gợi ý / foodtour / hành trình / nút chọn tiếp / phiếu tìm hàng / điều Mai ghi nhớ
        if res.get(k):
            out[k] = res[k]
    if by:
        out["by"] = by
    if near is not None:  # + thẻ tìm tất cả quanh vị trí khách trên Google Maps
        out["spots"] = (out.get("spots") or []) + (done.get("spots") or [])
    return out


def _hosts(obj):
    """Tên miền của mọi đường link có trong một tin nhắn (chỉ các nơi này mới được tính là lượt bấm sang nơi bán)."""
    out = set()
    for u in re.findall(r'https?://[^\s"\\<>]+', json.dumps(obj, ensure_ascii=False)):
        try:
            h = (urllib.parse.urlsplit(u).hostname or "").lower()
        except ValueError:
            continue
        if h:
            out.add(h[4:] if h.startswith("www.") else h)
    return out


def _out_click(m, host):
    """Phòng Sale: đếm lượt khách bấm sang trang nơi bán theo tên miền, ghi ở msgs[i].out = [{h, n, t}] (không cần bảng mới)."""
    host = str(host or "").strip().lower()[:100]
    host = host[4:] if host.startswith("www.") else host
    if not host or host not in _hosts({k: v for k, v in m.items() if k != "q"}):
        return
    lst = [x for x in (m.get("out") or []) if isinstance(x, dict) and x.get("h")]
    it = next((x for x in lst if x["h"] == host), None)
    if it:
        it["n"] = min(20, int(it.get("n") or 0) + 1)
    elif len(lst) < 12:
        lst.append({"h": host, "n": 1, "t": now()})
    m["out"] = lst


@xg.route("/api/public/guest/<token>/fb", methods=["POST"])
def feedback(token):
    """Khách chấm câu trả lời của Mai (👍 / 👎) hoặc bấm thẻ bán hàng (quảng cáo Go!, so sánh hàng, foodtour, thẻ địa điểm / sự kiện).
    Ghi thẳng vào tin nhắn (msgs[i].fb / msgs[i].clk) để báo cáo KPI hằng ngày (server/mai_kpi.py) tính hài lòng và tỉ lệ bấm."""
    if not enabled():
        return jsonify(ok=False, error="Chưa bật mục Khách"), 404
    r = _row(token)
    if not r or not _can_read(r, _account()):
        return jsonify(ok=False, error="Cuộc trò chuyện đã hết hạn"), 403
    if not _rate_ok("gfb|" + _ip(), limit=60):
        return jsonify(ok=False, error="Thao tác nhanh quá"), 429
    d = request.get_json(silent=True) or {}
    mid = str(d.get("mid") or "")[:16]
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    m = next((x for x in msgs if isinstance(x, dict) and mid and x.get("id") == mid), None)
    if not m:
        return jsonify(ok=False, error="Không tìm thấy câu trả lời"), 404
    if "v" in d:
        try:
            v = int(d.get("v"))
        except (TypeError, ValueError):
            v = 0
        if v in (1, -1):
            m["fb"] = v
        else:
            m.pop("fb", None)
    clk = d.get("click")
    if clk in ("go_ad", "shop", "tour", "stay", "link"):
        m["clk"] = sorted(set((m.get("clk") or []) + [clk]))[:6]
    if d.get("out"):
        _out_click(m, d.get("out"))
    ex("UPDATE x24_guest_chats SET msgs=? WHERE id=?", (json.dumps(msgs, ensure_ascii=False), r["id"]))
    return jsonify(ok=True, fb=m.get("fb", 0), clk=m.get("clk") or [])


@xg.route("/api/public/guest/<token>/travel", methods=["POST"])
def travel(token):
    """Bản tin + ảnh cho điểm đến Mai vừa trả lời (phiếu do /ask ký): tìm ở bước riêng để câu trả lời không phải chờ."""
    if not enabled():
        return jsonify(ok=False), 404
    r = _row(token)
    if not r or not _can_read(r, _account()):
        return jsonify(ok=False, error="Cuộc trò chuyện đã hết hạn"), 403
    import mai_travel
    d = request.get_json(silent=True) or {}
    label = mai_travel.read_job(d.get("job"), token)
    mid = str(d.get("mid") or "")[:16]
    if not label or not mid:
        return jsonify(ok=False, error="Phiếu đã hết hạn"), 400
    if not _rate_ok("gtrv|" + _ip(), limit=8, per=600):
        return jsonify(ok=False, error="Mai đang tìm nhiều quá"), 429
    b = mai_travel.brief(label)
    if not b:
        return jsonify(ok=False, error="Mai chưa tìm được bản tin lúc này"), 503
    card = mai_travel.card(label, b, r["lang"] or "vi")
    r2 = q("SELECT msgs FROM x24_guest_chats WHERE id=?", (r["id"],), one=True)  # đọc lại: khách có thể đã hỏi tiếp
    try:
        cur = json.loads(r2["msgs"] or "[]")
    except (TypeError, ValueError):
        cur = []
    hit = [x for x in cur if isinstance(x, dict) and x.get("id") == mid]
    if hit:
        hit[0]["travel"] = card
        ex("UPDATE x24_guest_chats SET msgs=? WHERE id=?", (json.dumps(cur, ensure_ascii=False), r["id"]))
    return jsonify(ok=True, travel=card)


@xg.route("/api/public/guest/<token>/shop", methods=["POST"])
def shop(token):
    """Mai tìm, lọc, so sánh hàng thật trên mạng cho câu hỏi mua sắm vừa rồi (phiếu tìm do máy chủ ký ở bước /ask)."""
    if not enabled():
        return jsonify(ok=False), 404
    r = _row(token)
    uid = _account()
    if not r or not _can_read(r, uid):
        return jsonify(ok=False, error="Cuộc trò chuyện đã hết hạn"), 403
    import mai_shop
    import sb_mai
    d = request.get_json(silent=True) or {}
    sp = mai_shop.read_job(d.get("job"), token)
    mid = str(d.get("mid") or "")[:16]
    if not sp or not mid:
        return jsonify(ok=False, error="Phiếu tìm hàng đã hết hạn, anh/chị hỏi lại Mai nhé"), 400
    if not _rate_ok("gshop|" + (str(uid) if uid else _ip()), limit=6 if uid else 3, per=600):
        return jsonify(ok=False, error="Mai đang tìm nhiều quá, anh/chị đợi vài phút rồi hỏi lại nhé"), 429
    if uid and mai_shop.used_today(uid) >= mai_shop.DAY_LIMIT:
        return jsonify(ok=False, error="Hôm nay Mai đã tìm hàng nhiều lần cho anh/chị, mai Mai tìm tiếp nhé"), 429
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    m = next((x for x in msgs if isinstance(x, dict) and x.get("id") == mid), None)
    if not m:
        return jsonify(ok=False, error="Không tìm thấy câu hỏi"), 404
    if isinstance(m.get("shop"), dict):  # đã tìm rồi (bấm lại / mở lại trang)
        return jsonify(ok=True, shop=m["shop"], text=m["a"])
    import mai_person
    try:
        person = mai_person.profile(uid)
    except Exception:
        person = None
    try:
        pf = mai_shop.prefs(uid) if uid else None
    except Exception:
        pf = None
    try:
        res = mai_shop.search(sp, person, pf, r["lang"] or "vi")
    except sb_mai.AIError as e:
        print(f"  (mai shop: {e})")
        return jsonify(ok=False, error="Mai chưa tìm được lúc này, anh/chị thử lại sau ít phút nhé"), 503
    lr = res.pop("learn", None) or []
    if lr:
        m["learn"] = list(dict.fromkeys((m.get("learn") or []) + lr))[:5]
    m["shop"] = res
    m["a"] = (m["a"] + " " + res["text"]).strip()[:2000]
    if uid:
        mai_shop.prefs_forget(uid)
    r2 = q("SELECT msgs FROM x24_guest_chats WHERE id=?", (r["id"],), one=True)  # đọc lại: khách có thể đã hỏi tiếp trong lúc tìm
    try:
        cur = json.loads(r2["msgs"] or "[]")
    except (TypeError, ValueError):
        cur = msgs
    cur = [m if isinstance(x, dict) and x.get("id") == mid else x for x in cur]
    ex("UPDATE x24_guest_chats SET msgs=?, updated_at=? WHERE id=?", (json.dumps(cur[-MAX_MSGS:], ensure_ascii=False), now(), r["id"]))
    return jsonify(ok=True, shop=res, text=m["a"])


@xg.route("/api/public/guest/<token>/shop/item", methods=["POST"])
def shop_item(token):
    """Khách bấm "Xem chi tiết" một lựa chọn Mai đã so sánh: kéo ảnh, video, giá, tình trạng hàng, link đặt mua về ngay ô chat.
    Chỉ đọc URL đã lưu trong cuộc trò chuyện (Mai lấy từ kết quả tìm kiếm), không nhận URL từ trình duyệt. Kết quả lưu lại cùng tin nhắn."""
    if not enabled():
        return jsonify(ok=False), 404
    r = _row(token)
    uid = _account()
    if not r or not _can_read(r, uid):
        return jsonify(ok=False, error="Cuộc trò chuyện đã hết hạn"), 403
    d = request.get_json(silent=True) or {}
    mid = str(d.get("mid") or "")[:16]
    try:
        i = int(d.get("i"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Thiếu sản phẩm"), 400
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    m = next((x for x in msgs if isinstance(x, dict) and x.get("id") == mid), None)
    items = ((m or {}).get("shop") or {}).get("items") or []
    if not m or not (0 <= i < len(items)) or not isinstance(items[i], dict) or not items[i].get("url"):
        return jsonify(ok=False, error="Không tìm thấy sản phẩm"), 404
    it = items[i]
    if isinstance(it.get("detail"), dict):
        return jsonify(ok=True, detail=it["detail"])
    if not _rate_ok("gshopi|" + (str(uid) if uid else _ip()), limit=20 if uid else 8, per=600):
        return jsonify(ok=False, error="Anh/chị xem nhanh quá, đợi một chút rồi bấm lại nhé"), 429
    import shop_page
    det = shop_page.detail(it["url"])
    it["detail"] = det
    r2 = q("SELECT msgs FROM x24_guest_chats WHERE id=?", (r["id"],), one=True)  # đọc lại rồi chỉ gắn chi tiết vào đúng sản phẩm
    try:
        cur = json.loads(r2["msgs"] or "[]")
    except (TypeError, ValueError):
        cur = msgs
    for x in cur:
        if isinstance(x, dict) and x.get("id") == mid and isinstance(x.get("shop"), dict):
            xs = x["shop"].get("items") or []
            if i < len(xs) and isinstance(xs[i], dict) and xs[i].get("url") == it["url"]:
                xs[i]["detail"] = det
    ex("UPDATE x24_guest_chats SET msgs=?, updated_at=? WHERE id=?", (json.dumps(cur[-MAX_MSGS:], ensure_ascii=False), now(), r["id"]))
    return jsonify(ok=True, detail=det)


@xg.route("/api/public/guest/<token>/claim", methods=["POST"])
def claim(token):
    """Khách vừa đăng nhập: gắn phiên này vào tài khoản để giữ lịch sử."""
    if not enabled():
        return jsonify(ok=False), 404
    uid = _account()
    if not uid:
        return jsonify(ok=False, error="Chưa đăng nhập"), 401
    r = _row(token)
    if not r or (not r["account_id"] and not _can_read(r, uid)):
        return jsonify(ok=False, error="Không tìm thấy cuộc trò chuyện"), 404
    if r["account_id"] and r["account_id"] != uid:
        return jsonify(ok=False, error="Cuộc trò chuyện thuộc tài khoản khác"), 403
    ex("UPDATE x24_guest_chats SET account_id=? WHERE id=?", (uid, r["id"]))
    return jsonify(ok=True)


@xg.route("/api/public/guest/mine")
def mine():
    """Các cuộc trò chuyện với Mai của tài khoản đang đăng nhập."""
    if not enabled():
        return jsonify(items=[])
    uid = _account()
    if not uid:
        return jsonify(ok=False, error="Chưa đăng nhập"), 401
    out = []
    for r in q("SELECT * FROM x24_guest_chats WHERE account_id=? ORDER BY updated_at DESC LIMIT 50", (uid,)):
        try:
            msgs = json.loads(r["msgs"] or "[]")
        except ValueError:
            msgs = []
        out.append({"token": r["token"], "building_name": _name(r), "n": len(msgs),
                    "last": msgs[-1]["q"] if msgs else "", "updated_at": r["updated_at"]})
    return jsonify(ok=True, items=out)
