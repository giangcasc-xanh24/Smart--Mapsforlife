"""Kho hỏi–đáp của Mai: câu đã trả lời bằng AI được lưu lại và dùng ngay cho câu hỏi CÙNG NGHĨA (không cần giống từng chữ),
không gọi AI lần nữa → trả lời gần như tức thì và không tốn tiền.

Giang 16/12/2026: "lưu trữ lại câu hỏi và câu trả lời để sử dụng cho các trường hợp tương tự để giảm thời gian tương tác và chi phí".

Cách khớp:
- Có GEMINI_API_KEY: so vector nghĩa (Gemini Embedding, 768 chiều) — giống nhau ≥ ngưỡng (mặc định 0.93, chỉnh ở /admin #/aicost).
- Chưa có: so chữ (bộ ba ký tự) với ngưỡng cao hơn (0.9) — chỉ bắt câu gần trùng.
- Luôn kiểm tra thêm: các con số phải giống nhau (tầng 5 ≠ tầng 6), không lệch phủ định ("có" / "không có").

Không bao giờ lưu / dùng lại: câu có lịch sử trò chuyện, dữ liệu sống (thời tiết, sự kiện, phim / giờ chiếu, giá, khuyến mãi,
"hôm nay / tối nay / cuối tuần"), chuyện riêng của tài khoản (ví, Xu, đơn hàng, đăng ký), mua sắm, quảng cáo, và câu trả lời có thẻ
sự kiện / phim / quảng cáo / lịch trình. Câu trả lời trên web được lưu ở dạng gọi "anh/chị" rồi đổi lại cách gọi theo người hỏi.

Phạm vi: mỗi toà nhà một kho riêng (kiosk + trang Khách của toà nhà), "_chung" cho Mai trên web/app. Thời hạn theo loại câu:
kiến thức chung 30 ngày, thông tin toà nhà 7 ngày, địa điểm / quán 3 ngày. Admin sửa kiến thức của một toà nhà → kho của toà nhà đó
tự xoá. Admin xem / xoá từng câu ở /admin #/aicost.

Bảng mai_qa_cache chỉ được tạo khi XANH24_QA_CACHE=1 (SQL: server/migrations_main/0014_mai_qa_cache.sql). Chưa bật thì mọi thứ
chạy như cũ.
"""
import base64
import json
import math
import os
import re
import threading
import time
from array import array

from flask import Blueprint, jsonify, request

from auth import audit, require
from db import connect, ex, now, q

qa = Blueprint("mai_qa", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS mai_qa_cache(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scope TEXT NOT NULL,
  lang TEXT DEFAULT 'vi',
  question TEXT DEFAULT '',
  qnorm TEXT DEFAULT '',
  emb TEXT DEFAULT '',
  answer TEXT DEFAULT '',
  kind TEXT DEFAULT '',
  topic TEXT DEFAULT '',
  model TEXT DEFAULT '',
  usd REAL DEFAULT 0,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  hits INTEGER DEFAULT 0,
  last_hit INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS mai_qa_cache_scope ON mai_qa_cache(scope, lang)
"""

GENERAL = "_chung"
TTL = {"general": 30 * 86400, "building": 7 * 86400, "place": 3 * 86400}
TOPIC_NAMES = {"general": "Kiến thức chung", "building": "Thông tin toà nhà", "place": "Địa điểm / quán"}
LEX_SIM = 0.90
MAX_ROWS = 3000  # mỗi phạm vi + ngôn ngữ

# Dữ liệu sống / chuyện riêng: không lưu, không dùng lại (so trên chữ đã bỏ dấu, nguyên cụm)
_LIVE_PHRASES = ["the nay", "troi lanh", "troi ret", "troi nong", "troi mua", "troi nang", "hom nay", "toi nay", "sang nay", "chieu nay", "dem nay", "ngay mai", "hom qua", "cuoi tuan", "tuan nay", "tuan sau",
                 "thang nay", "bay gio", "luc nay", "hien gio", "dang mo", "con mo", "sap toi", "dien ra", "su kien", "le hoi",
                 "suat chieu", "lich chieu", "bao nhieu tien", "ty gia", "khuyen mai", "giam gia", "tui xu", "so du", "tai khoan",
                 "don hang", "cua toi", "cua minh", "lich su giao dich", "lich su dat", "lich su mua", "dang ky", "dat cho", "dat ban", "dat lich", "qua tang", "tang qua",
                 "quang cao", "khai truong", "thoi tiet", "nhiet do", "how much", "my account", "this weekend", "gia ve", "gia bao",
                 "gia ca", "gia tien", "bang gia", "muc gia", "gia the nao", "gia vang", "vi cua", "vi xu", "trong vi", "vi toi",
                 "vi minh", "con bao", "troi nong", "troi lanh", "do am", "chung khoan", "tin tuc", "hien tai",
                 "linh ca sau", "tap moi", "co gi moi", "tinh nang moi", "bao nhieu man hinh", "may man hinh"]
_LIVE_WORDS = {"mua", "phim", "rap", "sale", "voucher", "xu", "nap", "weather", "rain", "today", "tonight",
               "tomorrow", "weekend", "now", "event", "events", "festival", "concert", "movie", "movies", "film", "cinema", "showtime",
               "price", "discount", "promotion", "wallet", "balance", "order", "booking", "buy", "gift", "advert", "concert",
               "workshop", "trien", "concerts", "news", "comedy", "x24", "films", "clip", "video"}
_NEG = {"khong", "chua", "cam", "not", "no", "dont", "cannot", "without"}


def enabled():
    return os.environ.get("XANH24_QA_CACHE", "").strip() == "1"


def init_qa(log=print):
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
    log("  (Kho hỏi–đáp Mai: bảng mai_qa_cache sẵn sàng)")
    return True


def on():
    if not enabled():
        return False
    import ai_usage
    return bool(ai_usage.budget().get("qa_cache", True))


def _norm(s):
    import sb_mai
    return sb_mai.mnorm(s)


_NOW = ("hom nay", "toi nay", "sang nay", "chieu nay", "trua nay", "dem nay", "ngay mai", "toi mai", "sang mai", "chieu mai", "cuoi tuan",
        "tuan nay", "tuan sau", "bay gio", "luc nay", "hien gio", "tonight", "today", "tomorrow", "this weekend")


def is_now(question):
    """Câu hỏi gắn với thời điểm đang hỏi ("tối nay có gì chơi"): câu soạn sẵn không biết hôm nay là ngày nào nên không được trả lời thay."""
    n = " " + _norm(question) + " "
    return any(" " + p + " " in n for p in _NOW)


def is_live(question):
    """Câu hỏi về dữ liệu thay đổi theo thời gian hoặc chuyện riêng → không lưu, không dùng lại."""
    import mai_platform
    if mai_platform.fresh(question):
        return True
    n = " " + _norm(question) + " "
    if any(" " + p + " " in n for p in _LIVE_PHRASES):
        return True
    return any(w in _LIVE_WORDS for w in n.split())


def _nums(n):
    return sorted(re.findall(r"\d+", n))


def _neg(n):
    return bool(set(n.split()) & _NEG)


def _tri(n):
    s = " " + n + " "
    out = {}
    for i in range(len(s) - 2):
        g = s[i:i + 3]
        out[g] = out.get(g, 0) + 1
    return out


# tiếng đệm / xưng hô không đổi nghĩa câu hỏi (so chữ bỏ qua; "không" giữ lại vì đổi nghĩa)
_FILL = set("vay a ah ak nhe nha nhi oi ha day ay the nao cho toi minh em hoi xin voi giup ban mai please hi hello".split())


def _core(n):
    return " ".join(w for w in n.split() if w not in _FILL) or n


def lex_sim(a, b):
    ta, tb = _tri(_core(a)), _tri(_core(b))
    if not ta or not tb:
        return 0.0
    dot = sum(v * tb.get(k, 0) for k, v in ta.items())
    return dot / math.sqrt(sum(v * v for v in ta.values()) * sum(v * v for v in tb.values()))


# vector nghĩa lưu gọn: chuẩn hoá về độ dài 1 rồi lượng tử 8 bit (base64, ~1 KB / câu)
def pack(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return base64.b64encode(array("b", [max(-127, min(127, int(round(x / n * 127)))) for x in v]).tobytes()).decode()


def unpack(s):
    if not s:
        return None
    try:
        a = array("b")
        a.frombytes(base64.b64decode(s))
        n = math.sqrt(sum(x * x for x in a)) or 1.0
        return [x / n for x in a]
    except Exception:
        return None


def cos(u, v):
    if not u or not v or len(u) != len(v):
        return 0.0
    return sum(x * y for x, y in zip(u, v))


_vmemo = {}


def _qvec(question):
    """Vector nghĩa (đã chuẩn hoá). Nhớ tạm theo câu để bước tra và bước lưu chỉ gọi Gemini một lần."""
    k = str(question)[:500]
    if k in _vmemo:
        return _vmemo[k]
    import ai_provider
    v = ai_provider.embed(question, timeout=float(os.environ.get("QA_EMBED_TIMEOUT", "3")))
    v = unpack(pack(v)) if v else None
    if v:
        if len(_vmemo) > 500:
            _vmemo.clear()
        _vmemo[k] = v
    return v


# ------------------------------------------------------------------ bộ nhớ trong tiến trình (đọc lại CSDL tối đa mỗi 60 giây)
_mem = {}
_lock = threading.Lock()


def _rows(scope, lang, force=False):
    k = (scope, lang)
    with _lock:
        c = _mem.get(k)
    if c and not force and time.time() - c[0] < 60:
        return c[1]
    try:
        rs = q("SELECT id, question, qnorm, emb, answer, topic, model, usd, expires_at FROM mai_qa_cache "
               "WHERE scope=? AND lang=? AND expires_at>? ORDER BY id DESC LIMIT ?", (scope, lang, now(), MAX_ROWS))
    except Exception as e:
        print(f"  (kho hỏi–đáp: không đọc được: {type(e).__name__}: {e})")
        rs = []
    items = [{"id": r["id"], "question": r["question"], "qnorm": r["qnorm"], "vec": unpack(r["emb"]), "answer": r["answer"],
              "topic": r["topic"], "model": r["model"], "usd": r["usd"] or 0, "exp": r["expires_at"]} for r in rs]
    with _lock:
        _mem[k] = (time.time(), items)
    return items


def _forget(scope=None):
    with _lock:
        for k in list(_mem):
            if scope is None or k[0] == scope:
                _mem.pop(k, None)


def _examining():
    import mai_exam
    return mai_exam.active()


def lookup(scope, question, lang="vi", hist=None):
    """Câu trả lời đã lưu cho câu cùng nghĩa, hoặc None. Trả (answer_dict, info) với info = {id, sim, how}."""
    if not on() or hist or is_live(question) or _examining():
        return None
    n = _norm(question)
    if len(n) < 3:
        return None
    rows = _rows(scope, lang)
    if not rows:
        return None
    nums, neg = _nums(n), _neg(n)
    t = now()
    best, bs, how = None, 0.0, ""
    for r in rows:  # trùng chữ sau chuẩn hoá: dùng ngay, không cần vector
        if r["qnorm"] == n and r["exp"] > t:
            best, bs, how = r, 1.0, "exact"
            break
    if not best:
        import ai_usage
        thr = float(ai_usage.budget().get("qa_sim") or 0.93)
        cands = [r for r in rows if r["exp"] > t and _nums(r["qnorm"]) == nums and _neg(r["qnorm"]) == neg]
        qv = _qvec(question) if any(r["vec"] for r in cands) else None
        for r in cands:
            if qv and r["vec"]:
                s, h, need = cos(qv, r["vec"]), "embed", thr
            else:
                s, h, need = lex_sim(n, r["qnorm"]), "lex", LEX_SIM
            if s >= need and s > bs:
                best, bs, how = r, s, h
    if not best:
        return None
    try:
        ans = json.loads(best["answer"])
    except Exception:
        return None
    try:
        ex("UPDATE mai_qa_cache SET hits=hits+1, last_hit=? WHERE id=?", (t, best["id"]))
        import ai_usage
        ai_usage.record("mai_cache", "qa-cache", {}, note=f"saved={best['usd']:.6f} sim={bs:.3f} {how} #{best['id']}", usd=0)
    except Exception as e:
        print(f"  (kho hỏi–đáp: không ghi lượt dùng: {type(e).__name__})")
    return ans, {"id": best["id"], "sim": round(bs, 3), "how": how}


def topic_of(res, scope):
    if res.get("places") or any((l or {}).get("kind") == "place" for l in res.get("links") or []):
        return "place"
    if scope != GENERAL and (res.get("units") or res.get("ids")):
        return "building"
    return "general" if res.get("kind") == "general" else ("building" if scope != GENERAL else "general")


def storable(res):
    """Chỉ câu trả lời "tĩnh": không thẻ sự kiện/phim/quảng cáo/lịch trình, không mua sắm, không ghi nhớ về người dùng."""
    if not isinstance(res, dict) or res.get("kind") not in ("answer", "general") or len(str(res.get("text") or "")) < 2:
        return False
    if any(res.get(k) for k in ("films", "ads", "cards", "tour", "shop_spec", "go_ad", "learn", "wallet", "weather", "cached")):
        return False
    if any((l or {}).get("kind") in ("event", "film", "x24") for l in res.get("links") or []):
        return False
    return True


def depersonalize(text, person):
    """Đổi cách gọi riêng ("anh Giang", "anh") về "anh/chị" để dùng lại cho người khác. None nếu không làm được chắc chắn."""
    if not person:
        return text
    call, pron = str(person.get("call") or ""), str(person.get("pronoun") or "")
    name = str(person.get("name") or "")
    t = text
    if call:
        t = re.sub(re.escape(call), lambda m: "Anh/chị" if m.group(0)[:1].isupper() else "anh/chị", t, flags=re.I)
    if pron and pron not in ("anh/chị",):
        t = re.sub(r"(?<![\wÀ-ỹ/])" + re.escape(pron) + r"(?![\wÀ-ỹ/])", "anh/chị", t)  # chữ thường giữa câu
        t = re.sub(r"(^|[.!?]\s+)" + re.escape(pron[:1].upper() + pron[1:]) + r"(?![\wÀ-ỹ/])",
                   lambda m: m.group(1) + "Anh/chị", t)
    for w in {name, str(person.get("full_name") or "")}:
        if w and len(w) >= 2 and re.search(r"(?<![\wÀ-ỹ])" + re.escape(w) + r"(?![\wÀ-ỹ])", t, re.I):
            return None  # vẫn còn tên riêng → không lưu
    return t


def store(scope, question, lang, res, model="", usd=0.0, person=None, hist=None):
    """Lưu câu AI vừa trả lời (nếu hợp lệ). Trả id hoặc None."""
    if not on() or hist or is_live(question) or _examining() or not storable(res):
        return None
    n = _norm(question)
    if len(n) < 3:
        return None
    res = {k: v for k, v in res.items() if k not in ("cached", "model", "qa")}
    if person:
        if lang != "vi":
            return None  # tiếng Anh gọi theo tên, không đổi về dạng chung được
        t = depersonalize(res.get("text") or "", person)
        if t is None:
            return None
        res["text"] = t
    topic = topic_of(res, scope)
    t = now()
    v = _qvec(question)
    emb = pack(v) if v else ""  # v đã chuẩn hoá, pack lại không đổi giá trị
    try:
        ex("DELETE FROM mai_qa_cache WHERE scope=? AND lang=? AND qnorm=?", (scope, lang, n))
        ex("INSERT INTO mai_qa_cache(scope,lang,question,qnorm,emb,answer,kind,topic,model,usd,created_at,expires_at) "
           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
           (scope, lang, str(question)[:300], n[:300], emb, json.dumps(res, ensure_ascii=False)[:20000], res.get("kind") or "",
            topic, str(model or "")[:60], round(float(usd or 0), 6), t, t + TTL[topic]))
        r = q("SELECT id FROM mai_qa_cache WHERE scope=? AND lang=? AND qnorm=? ORDER BY id DESC LIMIT 1", (scope, lang, n), one=True)
    except Exception as e:
        print(f"  (kho hỏi–đáp: không lưu được: {type(e).__name__}: {e})")
        return None
    _forget(scope)
    return r["id"] if r else None


def invalidate(scope=None):
    """Kiến thức của một phạm vi vừa đổi (admin duyệt / sửa / xoá câu trả lời, tài liệu) → bỏ các câu đã lưu của phạm vi đó.
    "Dữ liệu chung" dùng cho mọi toà nhà nên đổi nó (hoặc scope=None) thì bỏ hết."""
    if not enabled():
        return 0
    try:
        if scope is None or scope == GENERAL:
            ex("DELETE FROM mai_qa_cache")
        else:
            ex("DELETE FROM mai_qa_cache WHERE scope=?", (scope,))
    except Exception as e:
        print(f"  (kho hỏi–đáp: không xoá được: {type(e).__name__})")
    _forget(None if scope in (None, GENERAL) else scope)
    return 1


_PLATFORM = re.compile(r"\b(xanh ?24|x24|app|ung dung|tinh nang|kiosk|man hinh|chua co|khong co|chua ho tro|khong ho tro|chua thay|khong thay|chua biet|"
                       r"khong biet|chua the|khong the|chua lam duoc|khong lam duoc|chua giup duoc|khong giup duoc)\b")


def invalidate_platform():
    """Danh mục tính năng của Xanh24 vừa đổi → chỉ bỏ các câu nhắc tới nền tảng hoặc nói "chưa có / không làm được".
    Kiến thức chung (cách nấu ăn, dạy học, phong tục…) giữ lại. Trước đây xoá cả kho nên kho luôn trống."""
    if not enabled():
        return 0
    n = 0
    try:
        for r in q("SELECT id, question, answer FROM mai_qa_cache"):
            try:
                text = str(json.loads(r["answer"] or "{}").get("text") or "")
            except (ValueError, AttributeError):
                text = "xanh24"  # không đọc được thì bỏ cho chắc
            if _PLATFORM.search(_norm(f"{r['question']} . {text}")):
                ex("DELETE FROM mai_qa_cache WHERE id=?", (r["id"],))
                n += 1
    except Exception as e:
        print(f"  (kho hỏi–đáp: không dọn được: {type(e).__name__})")
    _forget(None)
    return n


def stats(since):
    """Lượt dùng lại / lượt gọi AI của Mai và tiền tiết kiệm từ [since]."""
    import ai_usage
    if not ai_usage.enabled():
        return {}
    try:
        hits = q("SELECT note FROM ai_usage WHERE feature='mai_cache' AND at>=?", (since,))
        calls = q("SELECT COUNT(*) AS n FROM ai_usage WHERE feature IN ('mai_web','mai_kiosk') AND ok=1 AND at>=?", (since,), one=True)
    except Exception:
        return {}
    saved = 0.0
    for h in hits:
        m = re.search(r"saved=([\d.]+)", h["note"] or "")
        saved += float(m.group(1)) if m else 0.0
    n, c = len(hits), int(calls["n"] or 0)
    return {"hits": n, "ai_calls": c, "rate": round(n / (n + c) * 100, 1) if n + c else 0.0, "saved": round(saved, 4)}


# ------------------------------------------------------------------ quản trị
@qa.route("/api/admin/ai/qa")
@require("users.manage")
def admin_list():
    if not enabled():
        return jsonify(enabled=False, items=[])
    scope = request.args.get("scope") or ""
    sql = ("SELECT id, scope, lang, question, answer, topic, model, usd, created_at, expires_at, hits, last_hit FROM mai_qa_cache "
           "WHERE expires_at>?")
    args = [now()]
    if scope:
        sql += " AND scope=?"
        args.append(scope)
    sql += " ORDER BY hits DESC, id DESC LIMIT 300"
    items = []
    for r in q(sql, tuple(args)):
        try:
            a = json.loads(r["answer"] or "{}")
        except Exception:
            a = {}
        items.append({"id": r["id"], "scope": r["scope"], "lang": r["lang"], "question": r["question"], "text": a.get("text") or "",
                      "topic": TOPIC_NAMES.get(r["topic"], r["topic"]), "model": r["model"], "usd": r["usd"], "created_at": r["created_at"],
                      "expires_at": r["expires_at"], "hits": r["hits"], "last_hit": r["last_hit"]})
    tot = q("SELECT COUNT(*) AS n, COALESCE(SUM(hits),0) AS h FROM mai_qa_cache WHERE expires_at>?", (now(),), one=True)
    return jsonify(enabled=True, on=on(), items=items, total=int(tot["n"] or 0), hits=int(tot["h"] or 0),
                   embed=bool(__import__("ai_provider").key_of("gemini")))


@qa.route("/api/admin/ai/qa/<int:qid>", methods=["DELETE"])
@require("users.manage")
def admin_delete(qid):
    if not enabled():
        return jsonify(error="Chưa bật kho hỏi–đáp (XANH24_QA_CACHE=1)"), 503
    r = q("SELECT scope, question FROM mai_qa_cache WHERE id=?", (qid,), one=True)
    ex("DELETE FROM mai_qa_cache WHERE id=?", (qid,))
    _forget()
    audit("ai.qa.delete", "mai_qa_cache", qid, {"question": r["question"] if r else ""})
    return jsonify(ok=True)


@qa.route("/api/admin/ai/qa", methods=["DELETE"])
@require("users.manage")
def admin_clear():
    if not enabled():
        return jsonify(error="Chưa bật kho hỏi–đáp (XANH24_QA_CACHE=1)"), 503
    scope = request.args.get("scope") or ""
    if scope:
        ex("DELETE FROM mai_qa_cache WHERE scope=?", (scope,))
    else:
        ex("DELETE FROM mai_qa_cache")
    _forget()
    audit("ai.qa.clear", "mai_qa_cache", scope or "*", {})
    return jsonify(ok=True)
