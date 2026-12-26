"""Địa chỉ nhà của người dùng (Giang 25/12/2026): nói hoặc gõ một lần, lưu vào TÀI KHOẢN nên app, web và bản đồ dùng chung; sau đó "chỉ đường về nhà" là đi luôn.

  GET / PUT / DELETE /api/public/home   (đăng nhập)   PUT {address, lat, lng}  toạ độ có thể thiếu: máy chủ tự tìm theo địa chỉ
Trong trò chuyện (act): "nhập địa chỉ nhà", "nhà tôi ở số 5 phố ...", "đây là nhà tôi" (ghim đúng chỗ đang đứng), "chỉ đường về nhà", "xoá địa chỉ nhà".
Chỉ chủ tài khoản đọc được qua API; không tự gắn địa chỉ vào hồ sơ gửi AI. Bảng x24_homes tự tạo (SQL: server/migrations_main/0026_home.sql).
"""
import os
import re

from flask import Blueprint, jsonify, request

from db import connect, ex, now, q

hm = Blueprint("mai_home", __name__)
SCHEMA = "CREATE TABLE IF NOT EXISTS x24_homes(uid INTEGER PRIMARY KEY, address TEXT DEFAULT '', lat DOUBLE PRECISION, lng DOUBLE PRECISION, exact INTEGER DEFAULT 0, updated_at INTEGER)"
ASK = "số nhà, tên phố, phường"  # có trong câu Mai hỏi địa chỉ: lượt sau là câu trả lời

_ME = r"(toi|minh|em|anh|chi|ba|ong|bac|co|chu|cu|chau|con|nha minh)"
_NHA = rf"nha( rieng| cua)*( {_ME})?"
GO_RE = re.compile(rf"\b((chi|dan|tim|xem|mo|hoi)( \w+)? (duong|loi)( di| ve| toi| den)*|duong( di)? ve|(dua|dan|cho) {_ME}( di)? ve|(goi|dat|bat)( \w+)? (xe|grab|taxi)( \w+)?( ve| toi| den)|(lam sao|cach|the nao)( de)?( di)? ve|{_ME} (muon|can)( di)? ve) {_NHA}( voi| nhe| a| di| ngay| giup \w+| cho {_ME})*$")
EDIT_RE = re.compile(rf"\b(nhap|them|sua|doi|luu|ghi|cai|khai|dien|cap nhat|thay)( \w+){{0,3}} (du lieu|thong tin|vi tri)( \w+)? {_NHA}( vao| nhe| a| di| giup \w+| cho {_ME})*$|\b(nhap|them|sua|doi|luu|ghi|cai|dat|khai|dien|cap nhat|thay)( \w+){{0,3}} dia chi( \w+)? nha\b|\b(nhap|them|sua|doi|luu|ghi|cai|khai|dien|cap nhat|thay)( \w+){{0,2}} dia chi( rieng| cua {_ME})?$|\bdia chi nha( rieng)?( cua)?( {_ME})?$")
HERE_RE = re.compile(rf"\b(day|cho nay|o day|vi tri nay)( chinh)? la {_NHA}( nhe| a| day)*$|\b(luu|ghim|lay) (cho|vi tri) (nay|dang dung|hien tai)( \w+)? la(m)? {_NHA}\b|\bdang o {_NHA}.*(luu|ghim)")
WHAT_RE = re.compile(rf"\b{_NHA} o dau\b|dia chi nha( rieng)?( cua)?( {_ME})? (la gi|la|o dau|the nao|dau)$|\bnho dia chi nha\b.*khong$")
SAVED_RE = re.compile(rf"\b(luu|nho|ghi)( \w+){{0,3}} dia chi( \w+)? nha\b.* (chua|khong|roi a)$")
FIX_RE = re.compile(r"^(?:em |mai )?(?:sửa|viết|ghi)(?: lại)?(?: là| cho)?\s+(.+?)[\s,]*(?:phải )?(?:viết |ghi )?(?:liền(?: nhau)?|không có dấu phẩy|bỏ dấu phẩy)(?: vào)?(?: nhé| ạ| đi)*[.!]*$", re.I)
DEL_RE = re.compile(r"\b(xoa|bo|quen)( \w+)? dia chi( \w+)? nha\b")
SAY_RE = re.compile(r"(?:địa chỉ (?:của )?nhà(?: riêng)?|địa chỉ(?: nhà)?(?: của)? (?:tôi|mình|bác|ông|bà|em|anh|chị|cụ|cô|chú)|nhà(?: riêng)?(?: của)? (?:tôi|mình|bác|ông|bà|em|anh|chị|cụ|cô|chú|cháu))(?: của)?(?: (?:tôi|mình|bác|ông|bà|em|anh|chị|cụ|cô|chú))?\s*(?:là|ở|:)+\s*(?:ở |tại )?(.+)$", re.I)
PLACE_RE = re.compile(r"\d|\b(phố|đường|ngõ|ngách|hẻm|phường|toà|tòa|chung cư|khu đô thị|thôn|xóm|xã|làng|tổ dân phố|pho|duong|ngo|ngach|phuong)\b", re.I)
VAGUE_RE = re.compile(r"^(gần|xa|cạnh|ngay|cách|trên|dưới|trong|bên)\b|\d+ (người|tầng|năm|con|phòng|cháu|km|cây)\b|\b(nào|gì|không|sao|đâu|bao nhiêu|nhưng|mà|vì)\b", re.I)
SAD_RE = re.compile(r"\b(buon|nho|khoc|met|co don|benh vien|o vien|xuat vien)\b")
CLAIM_RE = re.compile(r"\b(đã|vừa) (?:\w+ )?(lưu|ghi|nhập|cập nhật|thêm|điền|ghim|sửa|đổi)\b[^.!?]{0,30}\b(địa chỉ|vị trí)\b", re.I)  # AI tự nói "đã lưu địa chỉ"
LOGIN = "Anh/chị đăng nhập để Mai lưu địa chỉ nhà nhé."
DROP_RE = re.compile(r"\b(thoi|khong|de sau|huy|chua|sao|gi|nao)\b")


def _norm(s):
    import mai_actions
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", mai_actions._norm(s))).strip()


def _key(s):
    return _norm(s).replace("y", "i")  # Lý / Lí, Mỹ / Mĩ


def enabled():
    return os.environ.get("XANH24_GUEST", "").strip() == "1" and os.environ.get("XANH24_HOME", "1").strip() != "0"


def init_home(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        conn.execute(SCHEMA)
        from film_comments import secure
        secure(conn, ("x24_homes",))
        conn.commit()
    finally:
        conn.close()
    return True


# ------------------------------------------------------------------ đọc, ghi
def get(uid):
    r = q("SELECT * FROM x24_homes WHERE uid=?", (uid,), one=True) if uid else None
    return dict(r) if r else None


def pub(r):
    return {"address": r["address"], "lat": r["lat"], "lng": r["lng"], "exact": bool(r["exact"])} if r else None


def _put(uid, address, lat, lng, exact):
    ex("INSERT INTO x24_homes(uid,address,lat,lng,exact,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET address=excluded.address, lat=excluded.lat, "
       "lng=excluded.lng, exact=excluded.exact, updated_at=excluded.updated_at", (uid, address, lat, lng, 1 if exact else 0, now()))
    return get(uid)


def _settings():
    from app import all_settings
    return all_settings()


def find(address):
    """(lat, lng, đúng số nhà?) hoặc None. Máy tìm hay đoán bừa một chỗ tên na ná, nên tên phố / tên chỗ tìm ra phải có trong địa chỉ người dùng nói."""
    import mai_place
    r = (mai_place.find(address) or [None])[0]
    return (r["lat"], r["lng"], bool(r["exact"] and r["num"] and not re.search(r"\b(tang|can|phong|chung cu)\b", _norm(address)))) if r else None


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r"</?\w+>|[<>{}\[\]\"“”]", " ", str(s or ""))).strip(" .,;:!?")[:160]


def save(uid, address, geo=None):
    """geo = đã chỉ đúng chỗ trên bản đồ hoặc đang đứng ở nhà."""
    if geo:
        if len(address) < 5:  # trống, hoặc chỉ nghe được một chữ như "Số"
            import geocode
            r = geocode.reverse(_settings(), geo[0], geo[1]) or {}
            address = r.get("address") or "Vị trí đã ghim"
        return _put(uid, address, round(geo[0], 6), round(geo[1], 6), True)
    f, old = find(address), get(uid)
    if old and old["exact"] and old["lat"] is not None and f and not f[2]:
        from geoutil import haversine_m
        if haversine_m(old["lat"], old["lng"], f[0], f[1]) < 800:  # đã ghim đúng chỗ, giờ nói lại địa chỉ ấy: giữ chỗ ghim, chỉ sửa chữ
            return _put(uid, address, old["lat"], old["lng"], True)
    if old and old["exact"] and old["lat"] is not None and not f and len(old["address"] or "") < 5:  # đã ghim đúng chỗ mà chưa có chữ: giờ mới nói địa chỉ
        return _put(uid, address, old["lat"], old["lng"], True)
    return _put(uid, address, *(f or (None, None, False)))


def heard(uid, address, question, hist=None, geo=None):
    """AI nghe ra địa chỉ nhà trong câu nói tự nhiên. Chỉ lưu khi các từ có thật trong lời người dùng (AI không được tự điền)."""
    address = _clean(address)
    import mai_place
    address = mai_place.digits(address, True)
    said = set(_key(mai_place.digits(" . ".join([str(question or "")] + [str(h.get("q") or "") for h in (hist or [])[-4:]]))).split())
    words = [w for w in _key(address).split() if w not in ("ha", "noi", "viet", "nam", "so", "phuong", "pho", "duong")]
    if not enabled():
        return None
    if len(address) < 5 or not words or not PLACE_RE.search(address) or sum(w in said for w in words) < .7 * len(words) or any(w[0].isdigit() and w not in said for w in words):
        return _out(f"Mai chưa nghe rõ địa chỉ nhà nên chưa lưu. Anh/chị nói lại {ASK}, hoặc gõ vào ô bên dưới nhé.", home=True)
    return _saved(save(uid, address), False, geo)


def honest(out, question, uid):
    """AI không tự lưu được gì: lời "đã lưu địa chỉ" chỉ được nói khi máy chủ lưu thật (act, heard). Trả câu thay thế, hoặc None nếu lời AI không sai."""
    text = str(out.get("text") or "")
    if not enabled() or out.get("keep") or out.get("home") or not CLAIM_RE.search(text) or not re.search(r"\bnha\b", _norm(f"{question} {text}")):
        return None
    if not uid:
        return _out(LOGIN)
    r = get(uid)
    return _out(f"Địa chỉ nhà Mai đang lưu là {r['address']}. Muốn đổi, anh/chị nói {ASK} mới nhé." if r else f"Mai chưa lưu được địa chỉ nhà. Anh/chị nói lại {ASK}, hoặc gõ vào ô bên dưới nhé.", home=True)


def _geo(lat, lng):
    try:
        g = (float(lat), float(lng))
    except (TypeError, ValueError):
        return None
    return g if 8 <= g[0] <= 24 and 102 <= g[1] <= 110 else None


@hm.route("/api/public/home", methods=["GET", "PUT", "DELETE"])
def home():
    import x24_guest as G
    if not enabled():
        return jsonify(ok=False, error="Chưa bật lưu địa chỉ nhà"), 404
    uid = G._account()
    if not uid:
        return jsonify(ok=False, error="Bạn đăng nhập để lưu địa chỉ nhà nhé"), 401
    if request.method == "DELETE":
        ex("DELETE FROM x24_homes WHERE uid=?", (uid,))
    elif request.method == "PUT":
        if not G._rate_ok(f"home|{uid}", limit=20):
            return jsonify(ok=False, error="Thao tác nhanh quá, bạn thử lại sau ít phút"), 429
        d = request.get_json(silent=True) or {}
        geo, address = _geo(d.get("lat"), d.get("lng")), _clean(d.get("address"))
        if not geo and len(address) < 5:
            return jsonify(ok=False, error="Bạn ghi rõ số nhà, tên phố, phường nhé"), 400
        save(uid, address, geo)
    r = jsonify(ok=True, home=pub(get(uid)))
    r.headers["Cache-Control"] = "no-store"
    return r


# ------------------------------------------------------------------ trò chuyện
def _out(text, **k):
    return dict({"kind": "answer", "links": [], "text": text, "keep": True}, **k)


def _saved(r, go, geo):
    if r["lat"] is None:
        return _out(f"Mai đã lưu địa chỉ nhà là {r['address']}, nhưng chưa tìm thấy chỗ này trên bản đồ. Lúc nào đang ở nhà, anh/chị nói: Đây là nhà tôi, Mai sẽ ghim đúng chỗ.", home=True)
    tail = "" if r["exact"] else " Bản đồ chưa có đúng số nhà này, Mai ghim tạm ở phố. Lúc nào đang ở nhà, anh/chị nói: Đây là nhà tôi, để Mai ghim lại cho đúng."
    if go:
        return _out(f"Mai đã lưu địa chỉ nhà là {r['address']}.{tail}", spots=[_spot(r, geo)], go=True, way=True)
    return _out(f"Mai đã lưu địa chỉ nhà là {r['address']}.{tail} Khi muốn về, anh/chị chỉ cần nói: Chỉ đường về nhà.", home=True)


def _spot(r, geo):
    import mai_actions
    if r["lat"] is None:
        return {"name": "Nhà mình", "address": r["address"], "kind": "", "lat": None, "lng": None, "dist": None,
                "x24": mai_actions.x24_find(r["address"]), "map": mai_actions.x24_find(r["address"]), "route": mai_actions.x24_find(r["address"])}
    return mai_actions._card("Nhà mình", r["address"], r["lat"], r["lng"], geo)


def act(question, hist=None, uid=None, geo=None):
    """Trả câu trả lời nếu là chuyện địa chỉ nhà, None nếu không phải."""
    if not enabled():
        return None
    text = re.sub(r"^\s*(mai ơi|mai à|mai)[\s,.:]+", "", str(question or ""), flags=re.I).strip()
    if not text or len(text) > 220:
        return None
    import mai_place
    nq, last = _norm(text), (hist or [{}])[-1]
    text = mai_place.digits(text, ASK in str(last.get("a") or ""))  # "số ba mươi tám Bà Triệu" → "số 38 Bà Triệu"
    asked = ASK in str(last.get("a") or "") or bool(re.search(r"địa chỉ nhà|số nhà", str(last.get("a") or "")) and re.match(r"(dạ |vâng |ừ )?(nhà |ở )*(số |ngõ )?\d", text, re.I))
    geo = _geo(*geo) if geo and len(geo) == 2 else None
    want = f"Mai chưa biết nhà mình ở đâu. Anh/chị nói {ASK}, Mai lưu lại để lần sau chỉ đường luôn."
    if HERE_RE.search(nq):
        if not uid:
            return _out(LOGIN)
        if not geo:
            return _out("Mai cần biết mình đang đứng ở đâu để ghim địa chỉ nhà.", need_geo=True)
        old = get(uid)
        r = save(uid, old["address"] if old else "", geo)
        return _out(f"Mai đã ghim nhà mình đúng chỗ đang đứng, {r['address']}. Khi muốn về, anh/chị chỉ cần nói: Chỉ đường về nhà.", home=True)
    fix = FIX_RE.search(text)
    if fix and uid:  # máy nghe thêm dấu phẩy: "Ngõ Ngô, Sĩ Liên" → "sửa lại ngõ Ngô Sĩ Liên viết liền"
        r = get(uid)
        words = re.findall(r"[\w/]+", fix.group(1))
        hit = re.search(r"\b" + r"[\s,.]+".join(map(re.escape, words)) + r"\b", r["address"], re.I) if r and len(words) > 1 else None
        if hit:
            address = r["address"][:hit.start()] + re.sub(r"[\s,.]+", " ", hit.group()) + r["address"][hit.end():]
            return _out(f"Mai đã sửa địa chỉ nhà thành {_put(uid, address, r['lat'], r['lng'], r['exact'])['address']}.", home=True)
    if DEL_RE.search(nq):
        if not uid:
            return _out("Anh/chị đăng nhập để Mai xoá địa chỉ nhà đã lưu nhé.")
        ex("DELETE FROM x24_homes WHERE uid=?", (uid,))
        return _out("Mai đã xoá địa chỉ nhà rồi ạ.")
    m = SAY_RE.search(text) or re.search(r"địa chỉ(?: của)?(?: nhà)?(?: riêng)?(?: (?:cho|của))?(?: (?:tôi|mình|bác|ông|bà|em|anh|chị|cụ|cô|chú))?(?: vào [\w ]{0,20})?[\s,:]+((?:số (?:nhà )?)?\d.+)$", text, re.I)
    said = _clean(m.group(1)) if m and not WHAT_RE.search(nq) else ""
    if said and (not PLACE_RE.search(said) or VAGUE_RE.search(said)):
        said = ""  # "nhà tôi ở quê", "nhà tôi ở gần đây"
    if not said and asked and PLACE_RE.search(text) and not VAGUE_RE.search(text) and not DROP_RE.search(nq) and not GO_RE.search(nq) and not EDIT_RE.search(nq) and "?" not in text and len(nq) >= 5:
        said = _clean(re.sub(r"^(dạ|vâng|ừ|à|là|ở|tại|nhà|địa chỉ)[\s,]+(là |ở |tại )*", "", text, flags=re.I))
    if said:
        go = bool(asked and GO_RE.search(_norm(last.get("q"))))
        if uid:
            return _saved(save(uid, said), go, geo)
        if not go and EDIT_RE.search(_norm(text[:m.start(1)] if m else text)):  # nhờ lưu mà chưa đăng nhập: nói thật, đừng để AI tự nhận là đã lưu
            return _out(LOGIN)
        f = find(said) if go else None
        return _out(f"Mai chỉ đường tới {said} nhé.", spots=[_spot({"address": said, "lat": f[0], "lng": f[1]}, geo)], go=True, way=True) if f else None
    if GO_RE.search(nq) and not SAD_RE.search(nq):
        r = get(uid)
        if not r:
            return _out(want if uid else f"Anh/chị nói {ASK}, Mai chỉ đường về nhé. Đăng nhập thì Mai nhớ luôn địa chỉ nhà cho lần sau.", home=bool(uid))
        return _out(f"Mai chỉ đường về nhà mình, {r['address']}.", spots=[_spot(r, geo)], go=True, way=True)
    if WHAT_RE.search(nq) or SAVED_RE.search(nq):
        r = get(uid)
        return _out(f"Nhà mình ở {r['address']}." if r else want, home=bool(uid))
    if EDIT_RE.search(nq):
        if not uid:
            return _out(LOGIN)
        return _out(f"Anh/chị nói {ASK} cho Mai nghe, hoặc gõ vào ô bên dưới.", home=True)
    return None
