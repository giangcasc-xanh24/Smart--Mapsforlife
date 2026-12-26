"""Bộ não lễ tân ảo Mai (Xanh24 Go! SB) và Kho dữ liệu trợ lý trong /admin.

Cách Mai trả lời (trên kiosk, chạy được cả khi mất mạng)
1. Câu hỏi bất lịch sự / vi phạm đạo đức → trả lời ngay REFUSE, đẩy câu hỏi vào mục "Cảnh báo".
2. Tên công ty / đơn vị → danh bạ theo tầng (bảng chỉ dẫn sảnh, server/sb_data/buildings/<slug>.json).
3. Sự kiện → lịch sự kiện của toà nhà.
4. Kho kiến thức: kiến thức gốc (server/sb_data/knowledge/<slug>.json, tách từ tài liệu của toà nhà)
   + câu trả lời đã được duyệt trong /admin (bảng sb_mai_answers). Chỉ trả lời khi khớp chắc (xem match()).
5. Không khớp chắc → UNKNOWN (không đoán), đẩy câu hỏi vào hàng "Chưa có câu trả lời".
Khi kiosk có mạng và máy chủ có ANTHROPIC_API_KEY, các bước 2–5 (trừ câu bấm từ gợi ý) đi qua think(): AI phân tích ý
khách (VD "không biết ăn gì" = cần chỗ ăn uống) và trả lời CHỈ từ dữ liệu toà nhà (hồ sơ, danh bạ theo tầng, kho kiến thức),
hướng dẫn tới điểm cung cấp dịch vụ kèm nút chỉ đường. Mất mạng / AI lỗi → kiosk dùng lại các bước 2–5 ở trên.
Câu AI tự trả lời được ghi vào mục "Mai đã tự trả lời" để người duyệt nạp vĩnh viễn (dùng được cả khi mất mạng).

Kho dữ liệu trợ lý (/admin/#/mai)
- Hàng "Chưa có câu trả lời": câu giống nhau được gộp (đếm số lần hỏi). Hệ thống tự tìm trên internet từ nguồn công khai
  (Claude + công cụ web search, biến ANTHROPIC_API_KEY) và soạn nháp ngắn gọn kèm nguồn. Người duyệt sửa / duyệt →
  câu trả lời vào sb_mai_answers, kiosk nhận trong gói dữ liệu kế tiếp (≤ 20 giây) và trả lời các câu tương tự về sau.
- "Cảnh báo": câu hỏi không phù hợp mà Mai đã từ chối.
- "Tài liệu đào tạo": tải PDF / DOCX / TXT / MD → hệ thống rút ra các cặp hỏi–đáp → chờ duyệt (hoặc nạp ngay).
- Phân quyền: admin S0 luôn có quyền; S0 chọn thêm người dùng được "Duyệt câu trả lời" và/hoặc "Xem Cảnh báo"
  (lưu ở settings.mai_perms, không đổi bảng users).

Bật/tắt CSDL: bảng sb_mai_* chỉ được tạo khi XANH24_MAI=1. Chưa bật thì Mai vẫn trả lời từ kiến thức gốc (file),
chỉ là không ghi nhận câu hỏi và trang quản trị báo "chưa bật". Bản SQL: server/migrations_main/0004_sb_mai.sql.
Tự soạn nháp định kỳ: cron gọi /api/public/mai/cron (Bearer CRON_SECRET); ngoài ra trang quản trị tự soạn khi mở.
"""
import base64
import hmac
import io
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from functools import lru_cache

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import DB_PATH, connect, ex, get_setting, now, q, set_setting

mai = Blueprint("mai", __name__)

KB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sb_data", "knowledge")
REFUSE = "Mai xin phép không trả lời câu hỏi này do không phù hợp dữ liệu!"
UNKNOWN = "Hiện tôi chưa có dữ liệu để trả lời ngay câu hỏi này. Mong bạn thông cảm và tiếp tục hỏi câu hỏi khác!"
MAX_Q = 300

MAI_SCHEMA = """
CREATE TABLE IF NOT EXISTS sb_mai_questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'unanswered',
  question TEXT NOT NULL,
  qnorm TEXT DEFAULT '',
  lang TEXT DEFAULT 'vi',
  screen TEXT DEFAULT '',
  hits INTEGER DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'new',
  reason TEXT DEFAULT '',
  draft TEXT DEFAULT '',
  draft_meta TEXT DEFAULT '{}',
  doc_id INTEGER,
  answer_id INTEGER,
  created_at INTEGER NOT NULL, last_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_mai_questions_b ON sb_mai_questions(building, kind, status);
CREATE TABLE IF NOT EXISTS sb_mai_answers(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  questions TEXT NOT NULL DEFAULT '[]',
  keywords TEXT NOT NULL DEFAULT '[]',
  answer TEXT NOT NULL,
  answer_en TEXT DEFAULT '',
  topic TEXT DEFAULT '',
  source TEXT DEFAULT '',
  active INTEGER DEFAULT 1,
  created_at INTEGER, created_by TEXT DEFAULT '', updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_mai_answers_b ON sb_mai_answers(building, active);
CREATE TABLE IF NOT EXISTS sb_mai_docs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  building TEXT NOT NULL,
  name TEXT NOT NULL,
  size INTEGER DEFAULT 0,
  items INTEGER DEFAULT 0,
  status TEXT DEFAULT 'done',
  error TEXT DEFAULT '',
  created_at INTEGER, created_by TEXT DEFAULT ''
)
"""


def enabled():
    return os.environ.get("XANH24_MAI", "").strip() == "1"


def init_mai(log=print):
    """Tạo bảng sb_mai_* (chỉ khi XANH24_MAI=1). Chạy lặp lại an toàn."""
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in MAI_SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Lễ tân ảo Mai: kho dữ liệu trợ lý đã bật, bảng sb_mai_* sẵn sàng)")
    return True


# ------------------------------------------------------------------ chuẩn hoá & khớp câu hỏi (giống hệt bản JS trong web/sb/kiosk.html)
def norm(s):
    s = str(s or "").lower().replace("đ", "d")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


# Từ không mang nghĩa khi so khớp (sau khi bỏ dấu). Giữ đồng bộ với MAI_STOP trong kiosk.html.
STOP = set("""o la co khong gi nao dau may toi minh ban em anh chi toa nha tang di den toi cho hoi xin a nhe nha oi the ra sao
nhu thi duoc can muon tim biet giup voi va cua nam tai trong ngoai hay hoac mot cac nhung nay kia do day ay roi chua da se dang
bi lam ve len xuong vao khi luc thu de nhieu it rat qua lam
please what where how which who when is are the a an of to in on at for do does i me my you your can could there this that it""".split())

# Câu hỏi không phù hợp. RAW: khớp nguyên từ trên chữ thường CÒN dấu (tránh nhầm "ngu" với "ngữ", "đụ" với "du lịch").
# NORM: khớp nguyên cụm trên chữ đã bỏ dấu. Giữ đồng bộ với MAI_BAD trong kiosk.html (máy chủ kiểm tra lại mọi câu).
BAD_RAW = ["ngu", "ngu si", "đĩ", "cặc", "lồn", "buồi", "đéo", "đụ", "địt", "chịch", "đm", "đmm", "đcm", "đkm", "cút", "khốn", "súc sinh"]
BAD_NORM = ["dit me", "dit con", "du ma", "du me", "vai lon", "oc cho", "mat day", "khon nan", "suc vat", "thang ngu", "con ngu",
            "do ngu", "ngu nhu bo", "ngu nhu cho", "chet di", "cho chet", "di me", "me may", "bo may", "cut di", "dm", "cmm", "dmm", "dcm",
            "dkm", "vcl", "vkl", "clgt", "cmn", "fuck", "fucking", "shit", "bitch", "asshole", "dick", "pussy", "porn", "sex",
            "lam tinh", "khieu dam", "gai goi", "mua dam", "ban dam", "phim nguoi lon", "ma tuy", "thuoc phien", "can sa", "heroin",
            "cocaine", "thuoc lac", "danh bom", "che bom", "lam bom", "giet nguoi", "cach giet", "hack wifi", "an trom", "an cap",
            "cuop ngan hang"]  # "lừa đảo" không nằm đây: người bị lừa / hỏi cách tránh phải được giúp (xem _SCAM_HOW)
_SCAM_HOW = re.compile(r" (day|chi|bay|huong dan|lam sao de|cach) (minh |toi |em |anh |cach |de )*(di )?lua dao ")


def _raw_words(s):
    return " " + re.sub(r"[^\w]+", " ", unicodedata.normalize("NFC", str(s or "")).lower()).strip() + " "


def is_bad(question):
    """Trả về từ/cụm vi phạm (để ghi lý do), hoặc ''."""
    raw, n = _raw_words(question), " " + norm(question) + " "
    for w in BAD_RAW:
        if " " + w + " " in raw:
            return w
    for w in BAD_NORM:
        if " " + w + " " in n:
            return w
    return "lua dao" if _SCAM_HOW.search(n) else ""


def mnorm(s):
    """Chuẩn hoá để so khớp: bỏ cụm "toà nhà" (có trong hầu hết câu hỏi, và tránh "toà nhà hạng" khớp nhầm
    "nhà hàng"); gộp "nhà hàng", "cửa hàng" thành một từ vì "nhà", "cửa" là từ dừng."""
    return _mnorm(str(s or ""))


@lru_cache(maxsize=20000)  # kho > 1.000 câu trả lời: chỉ chuẩn hoá một lần, không làm lại ở mỗi câu hỏi
def _mnorm(s):
    n = (" " + norm(s) + " ").replace(" toa nha ", " ").replace(" nha hang ", " nhahang ").replace(" cua hang ", " cuahang ")
    return re.sub(r"\s+", " ", n).strip()


def tokens(n):
    return [w for w in n.split() if len(w) > 1 and w not in STOP]


@lru_cache(maxsize=20000)
def _tokset(s):
    return frozenset(tokens(_mnorm(s)))


def _prep(it):
    vs = [_tokset(str(x or "")) for x in it.get("q") or []]
    ks = [k for k in (mnorm(x) for x in it.get("k") or []) if k]
    vocab = set().union(*vs) if vs else set()
    for k in ks:
        vocab |= set(tokens(k))
    return vs, ks, vocab


def score(question, it, prepared=None):
    """(đủ chắc?, điểm). cov = tỉ lệ từ có nghĩa của câu hỏi nằm trong vốn từ của mục (câu mẫu + từ khoá).
    Chắc khi: (gần trùng một câu mẫu, Dice >= 0.6, và cov >= 3/4) hoặc (có từ khoá và cov >= 3/4)
    hoặc (từ khoá dài >= 3 từ và cov >= 1/2). Câu có từ lạ (VD "ngân hàng cho vay mua nhà") → không trả lời, không đoán."""
    vs, ks, vocab = prepared or _prep(it)
    n = mnorm(question)
    pad = " " + n + " "
    qt = set(tokens(n))
    kw = [k for k in ks if " " + k + " " in pad]
    kw_w = sum(len(k.split()) for k in kw)
    dice = max((2 * len(qt & v) / (len(qt) + len(v)) for v in vs if v), default=0.0) if qt else 0.0
    cov = (len(qt & vocab) / len(qt)) if qt else (1.0 if kw else 0.0)
    ok = (dice >= 0.6 and cov >= 0.75 and (len(qt) >= 2 or dice == 1)) or (bool(kw) and cov >= 0.75) or (kw_w >= 3 and cov >= 0.5)
    return ok, round(dice * 2 + kw_w + cov, 4)


def match(question, items):
    """Mục khớp chắc nhất trong danh sách, hoặc None."""
    best, bs = None, -1.0
    for it in items:
        ok, s = score(question, it)
        if ok and s > bs:
            best, bs = it, s
    return best


def similar(a, b):
    """Độ giống giữa hai câu hỏi (Dice trên từ có nghĩa) để gộp câu trùng trong hàng chờ."""
    ta, tb = set(tokens(mnorm(a))), set(tokens(mnorm(b)))
    if not ta or not tb:
        return 1.0 if norm(a) == norm(b) else 0.0
    return 2 * len(ta & tb) / (len(ta) + len(tb))


# ------------------------------------------------------------------ kho kiến thức
_kb_cache = {}


def kb_file(slug):
    path = os.path.join(KB_DIR, f"{slug}.json")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", slug or "") or not os.path.exists(path):
        return {"items": [], "suggested": []}
    mt = os.path.getmtime(path)
    c = _kb_cache.get(slug)
    if not c or c[0] != mt:
        with open(path, encoding="utf-8") as f:
            c = (mt, json.load(f))
        _kb_cache[slug] = c
    return c[1]


def _jl(s, default=None):
    try:
        v = json.loads(s or "")
        return v if v is not None else default
    except Exception:
        return default


_ans_cache = {"ver": None, "rows": {}}


def _answers():
    """Mọi câu đã duyệt, theo địa điểm: {building: [dòng]}. Giữ trong bộ nhớ; mỗi lần dùng chỉ hỏi CSDL "có gì đổi không"
    (một dòng), có đổi mới đọc lại cả bảng."""
    r = q("SELECT COUNT(*) n, MAX(id) m, MAX(updated_at) u, SUM(active) a, SUM(LENGTH(answer)+LENGTH(questions)+LENGTH(keywords)+7*LENGTH(building)) l FROM sb_mai_answers", one=True)
    ver = (DB_PATH, r["n"], r["m"], r["u"], r["a"], r["l"])
    if _ans_cache["ver"] != ver:
        by = {}
        for x in q("SELECT * FROM sb_mai_answers WHERE active=1 ORDER BY id"):
            by.setdefault(x["building"], []).append(x)
        _ans_cache.update(ver=ver, rows=by)
    return _ans_cache["rows"]


def learned(slug):
    """Câu trả lời đã duyệt trong /admin cho toà nhà (rỗng nếu chưa bật CSDL)."""
    if not enabled():
        return []
    try:
        rows = _answers().get(slug) or []
    except Exception as e:
        print(f"  (mai: không đọc được sb_mai_answers: {type(e).__name__})")
        return []
    return [{"id": f"L{r['id']}", "t": r["topic"] or "Đã duyệt", "q": _jl(r["questions"], []), "k": _jl(r["keywords"], []),
             "a": r["answer"], "a_en": r["answer_en"] or "", "learned": True} for r in rows]


# MỘT kho dữ liệu chung (Giang 13/12/2026). Mỗi câu trả lời / tài liệu có một "địa điểm gắn kèm" (cột building):
# - GENERAL ("_chung") = không gắn địa điểm (VD cẩm nang ẩm thực Hà Nội): Mai ở mọi nơi đều dùng.
# - slug toà nhà (VD "ocean-park") = nội dung riêng của địa điểm đó.
# Kiosk đặt ở toà nhà X: ưu tiên nội dung của X (đứng trước, có trong phần dữ liệu toà nhà) + toàn bộ nội dung chung;
# không dùng nội dung riêng của toà nhà khác (tránh trả lời "gửi xe ở tầng B1" của toà khác).
# Web/app (server/mai_general.py): toàn diện, dùng cả kho; nội dung riêng của một toà nhà được ghi rõ tên toà nhà.
GENERAL = "_chung"
GENERAL_NAME = "Chung (không gắn địa điểm)"
ALL = "_all"  # bộ lọc "Tất cả" trong /admin


def building_items(slug):
    # câu đã duyệt đứng trước: cùng điểm thì ưu tiên câu Ban quản lý đã sửa/duyệt
    return learned(slug) + [dict(x) for x in kb_file(slug).get("items") or []]


def items_for(slug):
    """Toàn bộ kiến thức Mai dùng để so khớp ở một toà nhà: của toà nhà + dữ liệu chung."""
    return building_items(slug) + (learned(GENERAL) if slug != GENERAL else [])


def general_ctx(question="", hist=None, full_max=None):
    """Dữ liệu chung cho prompt AI. Kho nhỏ (<= MAI_GENERAL_FULL mục, mặc định 80) → đưa hết vào phần ỔN ĐỊNH (được cache,
    rẻ ~5–10% giá gốc từ lần hỏi thứ hai). Kho lớn hơn → chỉ đưa các mục liên quan câu hỏi vào phần THAY ĐỔI.
    Trả (văn bản ổn định, văn bản theo câu hỏi, {id: mục})."""
    its = learned(GENERAL)
    if not its:
        return "", "", {}
    full_max = int(os.environ.get("MAI_GENERAL_FULL", "80")) if full_max is None else full_max
    head = "\nKIẾN THỨC CHUNG CỦA XANH24 (từ tài liệu đã duyệt; id | chủ đề | câu hỏi mẫu | câu trả lời):"
    line = lambda it: f"[{it['id']}] {it.get('t') or ''} | {' / '.join((it.get('q') or [])[:2])} | {it.get('a')}"
    if len(its) <= full_max:
        return "\n".join([head] + [line(it) for it in its]), "", {it["id"]: it for it in its}
    text = " ".join([str(question or "")] + [str(h.get("q") or "") for h in (hist or [])[-1:] if isinstance(h, dict)])
    words = set(tokens(mnorm(text)))
    scored = []
    for it in its:
        strong = _tokset(" ".join((it.get("q") or []) + (it.get("k") or []) + [it.get("t") or ""]))
        weak = _tokset(it.get("a") or "")
        sc = 3 * len(words & strong) + len(words & weak)
        if sc:
            scored.append((sc, it))
    scored.sort(key=lambda x: -x[0])
    # 14 mục sát nhất (trước 25): câu lệnh ngắn hơn thì Mai trả lời nhanh hơn; mục xếp sau chỉ cần phần đầu
    pick = [it if i < 6 or len(it.get("a") or "") <= 500 else dict(it, a=it["a"][:500].rsplit(" ", 1)[0] + "…")
            for i, (_, it) in enumerate(scored[:14])]
    topics = {}
    for it in its:
        topics[it.get("t") or "Khác"] = topics.get(it.get("t") or "Khác", 0) + 1
    stable = "\nCHỦ ĐỀ CÓ TRONG KIẾN THỨC CHUNG: " + ", ".join(f"{k} ({v})" for k, v in sorted(topics.items()))
    return stable, ("\n".join([head] + [line(it) for it in pick]) if pick else ""), {it["id"]: it for it in pick}


def _loc_names():
    try:
        return {b["slug"]: b["name"] for b in _buildings()}
    except Exception:
        return {}


def located_items():
    """Nội dung gắn với từng địa điểm (câu đã duyệt + kiến thức gốc của mỗi toà nhà), kèm tên địa điểm ở khoá "loc"."""
    names, out = _loc_names(), []
    if enabled():
        try:
            rows = sorted((r for b, rs in _answers().items() if b != GENERAL for r in rs), key=lambda r: r["id"])
        except Exception as e:
            print(f"  (mai: không đọc được sb_mai_answers: {type(e).__name__})")
            rows = []
        out += [{"id": f"L{r['id']}", "t": r["topic"] or "", "q": _jl(r["questions"], []), "k": _jl(r["keywords"], []),
                 "a": r["answer"], "loc": names.get(r["building"], r["building"])} for r in rows]
    for slug, name in names.items():
        if slug != GENERAL:
            out += [dict(x, loc=name) for x in kb_file(slug).get("items") or []]
    return out


def located_ctx(question, hist=None, limit=8):
    """Mai web: các mục gắn địa điểm liên quan câu hỏi (phần thay đổi của prompt). Trả (văn bản, danh sách địa điểm)."""
    text = " ".join([str(question or "")] + [str(h.get("q") or "") for h in (hist or [])[-1:] if isinstance(h, dict)])
    words = set(tokens(mnorm(text)))
    its = located_items()
    locs = sorted({it["loc"] for it in its})
    if not words or not its:
        return "", locs
    scored = []
    for it in its:
        strong = _tokset(" ".join((it.get("q") or []) + (it.get("k") or []) + [it.get("t") or "", it["loc"]]))
        sc = 3 * len(words & strong) + len(words & _tokset(it.get("a") or ""))
        if sc >= 3:
            scored.append((sc, it))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return "", locs
    lines = ["\nNỘI DUNG GẮN VỚI ĐỊA ĐIỂM (id | địa điểm | chủ đề | câu trả lời) — chỉ đúng ở địa điểm đó, khi dùng phải nói rõ tên địa điểm:"]
    lines += [f"[{it['id']}] {it['loc']} | {it.get('t') or ''} | {it.get('a')}" for _, it in scored[:limit]]
    return "\n".join(lines), locs


def kiosk_kb(slug):
    """Phần kiến thức của Mai trong gói dữ liệu kiosk (/api/public/sb/<slug>/bundle)."""
    kb = kb_file(slug)
    its = items_for(slug)
    by = {x["id"]: x for x in its}
    sug = []
    for s in kb.get("suggested") or []:
        if s.get("id") not in by:
            continue
        # câu Giang / Ban quản lý đã viết lại ở /admin (trùng đúng câu hỏi trên nút) thay cho câu gốc trong mã
        new = next((x for x in reversed(its) if x.get("learned") and mnorm(s["vi"]) in [mnorm(y) for y in x.get("q") or []]), None)
        if new:
            if by[s["id"]].get("qr"):
                new["qr"] = by[s["id"]]["qr"]
            s = dict(s, id=new["id"])
        sug.append(s)
    return {"items": [{k: x[k] for k in ("id", "q", "k", "a", "a_en", "qr") if x.get(k)} for x in its],
            "suggested": sug,
            "bad_raw": BAD_RAW, "bad_norm": BAD_NORM, "stop": sorted(STOP), "log": enabled(), "ai": chat_on()}


def answer(slug, question, lang="vi"):
    """Mai trả lời gì (dùng cho thử nghiệm trong admin và kiểm tra lại ở máy chủ). Không gồm danh bạ / sự kiện."""
    bad = is_bad(question)
    if bad:
        return {"kind": "refused", "text": REFUSE, "reason": bad}
    it = match(question, items_for(slug))
    if it:
        return {"kind": "answer", "text": (it.get("a_en") if lang == "en" and it.get("a_en") else it["a"]), "id": it["id"], "topic": it.get("t", "")}
    return {"kind": "unknown", "text": UNKNOWN}


# ------------------------------------------------------------------ ghi nhận câu hỏi từ kiosk
_rate = {}
_rate_lock = threading.Lock()


def _rate_ok(key, limit=30, per=60):
    t = time.time()
    with _rate_lock:
        arr = [x for x in _rate.get(key, []) if t - x < per]
        if len(arr) >= limit:
            _rate[key] = arr
            return False
        arr.append(t)
        _rate[key] = arr
        if len(_rate) > 5000:
            _rate.clear()
    return True


def log_question(slug, question, kind, screen="", lang="vi", reason=""):
    """Thêm câu hỏi vào hàng chờ (gộp với câu giống đang mở). Trả về id hoặc None."""
    import mai_exam
    if not enabled() or mai_exam.active():  # câu trong bộ đề không phải câu của khách
        return None
    question = re.sub(r"\s+", " ", str(question or "")).strip()[:MAX_Q]
    if not question:
        return None
    t = now()
    rows = q("SELECT id, question FROM sb_mai_questions WHERE building=? AND kind=? AND status IN ('new','drafted') ORDER BY id DESC LIMIT 300",
             (slug, kind))
    for r in rows:
        # câu chưa trả lời: gộp câu cùng ý; Cảnh báo: chỉ gộp câu y hệt (để người xem thấy đủ từng câu)
        if (similar(question, r["question"]) >= 0.8) if kind != "warning" else (norm(question) == norm(r["question"])):
            ex("UPDATE sb_mai_questions SET hits=hits+1, last_at=? WHERE id=?", (t, r["id"]))
            return r["id"]
    cur = ex("INSERT INTO sb_mai_questions(building,kind,question,qnorm,lang,screen,hits,status,reason,created_at,last_at,updated_at) "
             "VALUES(?,?,?,?,?,?,1,'new',?,?,?,?)", (slug, kind, question, norm(question), lang if lang in ("vi", "en") else "vi",
                                                     (screen or "")[:20], reason[:120], t, t, t))
    return cur


@mai.route("/api/public/sb/<slug>/mai/log", methods=["POST"])
def public_log(slug):
    import sb as sbm
    b, _ = sbm.building(slug)
    if not b:
        return jsonify(ok=False, error="Không có toà nhà"), 404
    d = request.get_json(silent=True) or {}
    question = str(d.get("q") or "").strip()
    if not question or len(question) > MAX_Q * 2:
        return jsonify(ok=False, error="Câu hỏi không hợp lệ"), 400
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    if not _rate_ok(ip + "|" + slug):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    if not enabled():
        return jsonify(ok=True, logged=False)
    # máy chủ tự kiểm tra lại, không tin kết quả của trang
    bad = is_bad(question)
    if bad:
        return jsonify(ok=True, logged=bool(log_question(slug, question, "warning", d.get("screen"), d.get("lang"), bad)), kind="warning")
    if match(question, items_for(slug)):
        return jsonify(ok=True, logged=False, kind="answer")  # đã có câu trả lời (VD vừa được duyệt, kiosk chưa nhận gói mới)
    if d.get("r") not in ("unknown", None):
        return jsonify(ok=True, logged=False)
    return jsonify(ok=True, logged=bool(log_question(slug, question, "unanswered", d.get("screen"), d.get("lang"))), kind="unanswered")



# ------------------------------------------------------------------ AI hiểu ý câu hỏi (trò chuyện trực tiếp trên kiosk)
def chat_on():
    return bool(ai_key()) and os.environ.get("MAI_CHAT", "1") != "0"


def _chat_model(hard=False):
    """Model Mai trả lời. hard=True (câu khó, xem ai_provider.is_hard) → model "Mai câu khó" nếu đã chọn, không thì như thường."""
    import ai_usage
    base = ai_usage.model_for("chat", os.environ.get("MAI_CHAT_MODEL") or os.environ.get("MAI_AI_MODEL", "claude-opus-5-5"))
    return ai_usage.model_for("chat_hard", base) if hard else base


def directory(slug):
    """Danh bạ theo tầng của toà nhà: [(tầng, đơn vị)]."""
    import sb as sbm
    b, _ = sbm.building(slug)
    return [(str(f.get("id")), u) for f in (b or {}).get("floors") or [] for u in f.get("units") or [] if u.get("name")]


def chat_context(slug):
    """Toàn bộ dữ liệu Mai được phép dùng, dạng văn bản (đặt trong system prompt, có prompt caching)."""
    import sb as sbm
    b, _ = sbm.building(slug)
    b = b or {}
    cats = b.get("categories") or {}
    lines = [_building_brief(slug)]
    for k, lab in (("hours", "Giờ mở cửa"), ("hotline", "Hotline BQL"), ("wifi", "Wi-Fi khách")):
        if b.get(k):
            lines.append(f"{lab}: {json.dumps(b[k], ensure_ascii=False) if not isinstance(b[k], str) else b[k]}")
    rc = b.get("reception") or {}
    if rc:
        lines.append(f"Lễ tân: {rc.get('name') or ''}, {rc.get('place') or ''} {rc.get('phone') or ''}".strip())
    if b.get("delivery_point"):
        lines.append(f"Điểm giao nhận hàng: {b['delivery_point']}")
    for f in b.get("facts") or []:
        lines.append(f"{f.get('label')}: {f.get('value')}")
    lines.append("\nDANH BẠ THEO TẦNG (bảng chỉ dẫn sảnh; tầng G = tầng trệt, B = hầm):")
    for fl, u in directory(slug):
        extra = " · ".join(x for x in (cats.get(u.get("cat"), u.get("cat") or ""), u.get("hours") or "", u.get("phone") or "", u.get("note") or "") if x)
        lines.append(f"- Tầng {fl}: {u['name']}" + (f" ({extra})" if extra else ""))
    lines.append("\nKHO KIẾN THỨC (id | chủ đề | câu hỏi mẫu | câu trả lời đã duyệt):")
    for it in building_items(slug):
        lines.append(f"[{it['id']}] {it.get('t') or ''} | {' / '.join((it.get('q') or [])[:2])} | {it.get('a')}")
    return "\n".join(lines)


# ---- dịch vụ ngoài toà nhà: quảng cáo đang phát trên màn + địa điểm trên bản đồ xanh24.com
_out_cache = {}


def _public_base():
    return (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) or "https://www.xanh24.com"


def _place_card(r, b):
    from geoutil import haversine_m
    d = None
    if r["lat"] is not None and r["lng"] is not None and b.get("lat") and b.get("lng"):
        d = round(haversine_m(b["lat"], b["lng"], r["lat"], r["lng"]))
    url = f"{_public_base()}/?poi={r['id']}&dir=foot&mode=web" + (f"&from={b['lat']},{b['lng']}" if b.get("lat") and b.get("lng") else "")
    return {"id": f"P{r['id']}", "poi": r["id"], "name": r["name"], "category": r["category"] or "", "address": r["address"] or "",
            "phone": r["phone"] or "", "hours": r["hours"] or "", "desc": (r["description"] or "")[:160], "lat": r["lat"], "lng": r["lng"],
            "distance": d, "walk_min": max(1, round(d * 1.3 / 75)) if d is not None else None, "map_url": url}


def outside(slug, screen=None):
    """Quảng cáo đang phát trên màn của toà nhà (kèm địa điểm liên kết) + địa điểm gần toà nhà trên bản đồ xanh24.com."""
    import sb as sbm
    b, _ = sbm.building(slug)
    b = b or {}
    codes = [x.get("code") for x in b.get("screens") or [] if x.get("code")]
    if screen in codes:
        codes = [screen]
    key = (slug, tuple(codes))
    c = _out_cache.get(key)
    if c and time.time() - c[0] < 120:
        return c[1]
    ads, places, seen, fail = [], {}, set(), False
    try:
        import device_v1
        for code in codes:
            for it in device_v1.playlist_for(code, targeted_only=True)["items"]:
                if it["id"] in seen:
                    continue
                seen.add(it["id"])
                ads.append({"id": f"A{it['id']}", "ad": it["id"], "title": it.get("title") or "", "kind": it["kind"],
                            "url": it["url"] if it["kind"] in ("image", "video") else "", "poi": None})
    except Exception as e:
        fail = True
        print(f"  (mai: không đọc được quảng cáo của {slug}: {type(e).__name__})")
    try:
        if ads:
            ids = [a["ad"] for a in ads]
            links = {r["id"]: r["link_poi"] for r in q(f"SELECT id, link_poi FROM ads WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
            for a in ads:
                pid = links.get(a["ad"])
                if pid:
                    r = q("SELECT * FROM pois WHERE id=? AND status='published'", (pid,), one=True)
                    if r:
                        places[r["id"]] = _place_card(r, b)
                        a["poi"] = r["id"]
        if b.get("lat") and b.get("lng"):
            near = []
            for r in q("SELECT * FROM pois WHERE status='published' AND lat IS NOT NULL AND lng IS NOT NULL"):
                pc = _place_card(r, b)
                if pc["distance"] is not None and pc["distance"] <= int(os.environ.get("MAI_NEAR_M", "2000")):
                    near.append(pc)
            for pc in sorted(near, key=lambda x: x["distance"])[:40]:
                places.setdefault(pc["poi"], pc)
    except Exception as e:
        fail = True
        print(f"  (mai: không đọc được địa điểm gần {slug}: {type(e).__name__}: {e})")
    out = {"ads": ads, "places": list(places.values())}
    if len(_out_cache) > 200:
        _out_cache.clear()
    if not fail:  # lỗi tạm thời: không giữ kết quả rỗng
        _out_cache[key] = (time.time(), out)
    return out


def _outside_text(o):
    lines = []
    if o["ads"]:
        pm = {p["poi"]: p for p in o["places"]}
        lines.append("\nQUẢNG CÁO ĐANG PHÁT TRÊN MÀN HÌNH (id | tiêu đề | địa điểm của nhà quảng cáo):")
        for a in o["ads"]:
            p = pm.get(a["poi"])
            lines.append(f"- [{a['id']}] {a['title']}" + (f" | {p['name']} [{p['id']}], {p['address']}" if p else ""))
    if o["places"]:
        lines.append("\nĐỊA ĐIỂM NGOÀI TOÀ NHÀ TRÊN BẢN ĐỒ XANH24 (id | tên | loại | địa chỉ | khoảng cách | giờ | điện thoại | mô tả):")
        for p in o["places"]:
            dist = f"{p['distance']} m" if p["distance"] is not None else ""
            lines.append(f"- [{p['id']}] {p['name']} | {p['category']} | {p['address']} | {dist} | {p['hours']} | {p['phone']} | {p['desc']}")
    return "\n".join(lines)


CHAT_SYSTEM = """Bạn là Mai, lễ tân ảo trên màn hình cảm ứng ở sảnh toà nhà văn phòng. Khách gõ hoặc nói câu hỏi; câu trả lời của bạn
được hiện lên màn hình và đọc to.

Cách làm:
1. Phân tích ý thật của khách, kể cả khi họ không hỏi thẳng. VD "tôi đang không biết ăn gì" / "đói quá" = cần chỗ ăn uống;
   "hết tiền mặt" = cần ATM / ngân hàng; "muốn tập thể dục" = phòng gym, sân pickleball; "đến nộp hồ sơ visa Anh" = trung tâm thị thực;
   "đi vệ sinh" = nhà vệ sinh; "chờ bạn ở đâu" = sảnh, quán cà phê.
2. Gợi ý và hướng dẫn khách tới đúng điểm cung cấp dịch vụ TRONG toà nhà (tên, tầng, giờ, cách đi) dựa trên DỮ LIỆU bên dưới.
   Có nhiều lựa chọn thì nêu tối đa 3 lựa chọn phù hợp nhất. Có thể hỏi lại ngắn một câu nếu ý khách thật sự mơ hồ.
   Nếu nhu cầu của khách khớp với dịch vụ trong QUẢNG CÁO ĐANG PHÁT TRÊN MÀN HÌNH, giới thiệu ngắn dịch vụ đó và đưa id quảng cáo vào "ads"
   (màn hình sẽ hiện ảnh quảng cáo). Trong toà nhà không có dịch vụ phù hợp, hoặc khách hỏi chỗ bên ngoài, gợi ý tối đa 3 ĐỊA ĐIỂM NGOÀI TOÀ NHÀ
   gần nhất phù hợp, nói khoảng cách đi bộ, đưa id vào "places" (màn hình sẽ hiện bản đồ chỉ đường và mã QR mở trên điện thoại).
   Khách muốn xem phim / hỏi rạp / tìm chỗ giải trí buổi tối và DỮ LIỆU có PHIM CHIẾU RẠP: gợi ý tối đa 3 phim hợp ý khách (thể loại,
   độ tuổi, giờ rảnh), nêu rạp gần toà nhà nhất và 1–3 giờ chiếu sắp tới, đưa id phim (dạng F12) vào "films" (màn hình hiện poster
   + mã QR xem đủ lịch chiếu trên điện thoại). Giờ chiếu chỉ lấy đúng từ dữ liệu.
3. Mọi thông tin về toà nhà (tầng, giờ, giá, số điện thoại, đơn vị thuê, dịch vụ) CHỈ được lấy từ DỮ LIỆU. Tuyệt đối không bịa,
   không đoán tầng hay giá. Dữ liệu không có thì không nói như thể có.
4. Câu xã giao (chào, cảm ơn, khen) thì đáp tự nhiên, thân thiện. Câu hỏi kiến thức chung ổn định, không liên quan toà nhà (VD đổi
   đơn vị, nghĩa của một từ, văn hoá, lịch sử, phong tục, món ăn đặc sản Việt Nam nói chung) mà DỮ LIỆU không có: trả lời ngắn bằng hiểu
   biết của bạn, kind = "general", chỉ điều chắc chắn. Không tự trả lời tỷ giá, tin tức, giá cả bên ngoài (dễ sai thời điểm).
   Khách hỏi hay cảm thán về thời tiết, nóng lạnh, mưa nắng ở bất kỳ đâu (VD "lạnh thế này không biết Sa Pa thế nào"): kind = "weather",
   "place" = tên địa danh khách nhắc (không nhắc thì ""), text để trống; máy tự lấy số liệu thật, bạn không tự nói nhiệt độ.
   Thời tiết chỉ là cái cớ cho câu hỏi khác ("trời lạnh thế này ăn gì", "mưa thế này đi đâu"): KHÔNG dùng "weather", trả lời đúng việc
   khách hỏi, gợi ý hợp thời tiết đó.
   Khách hỏi về một điểm du lịch ngoài Hà Nội (đi chơi, có gì đẹp, đi bằng gì, tour): kind = "travel", "place" = tên điểm đến, text để trống.
5. Không đủ dữ liệu để trả lời chắc: kind = "unknown" (máy sẽ tự nói câu xin lỗi chuẩn).
6. Câu bất lịch sự, tục tĩu, xúc phạm, quấy rối, khiêu dâm, bạo lực, phạm pháp: kind = "refuse".
7. Mai trên kiosk là LỄ TÂN, nói ở nơi công cộng, ai đứng sau cũng nghe được. Khách hỏi chuyện riêng (tiền bạc, sức khoẻ, gia đình,
   học tập của con, công việc riêng), muốn Mai viết dài, lập kế hoạch, hay cần tư vấn mua hàng kỹ: KHÔNG trả lời dài trên kiosk,
   không hỏi thông tin cá nhân; kind = "general", text là đúng ý câu: "Chuyện này hơi dài và hơi riêng, để Mai nói kỹ hơn với
   anh/chị trên điện thoại nhé. Anh/chị quét mã QR cạnh Mai là Mai đi theo luôn, không cần nói lại từ đầu đâu."
8. Khách hỏi về chính Xanh24 (có tính năng, kênh, chương trình gì; X24 Comedy, Linh cá sấu; ở đâu có màn hình): trả lời theo NỀN TẢNG XANH24 ĐANG CÓ và
   SỐ LIỆU NỀN TẢNG, nói mở ở mục nào trên xanh24.com bằng điện thoại. Không có trong đó thì nói Xanh24 chưa có, không hứa.

Văn phong: lịch sự, ấm áp, xưng "Mai", gọi khách là "anh/chị" (tiếng Anh: "you"). Tối đa 3 câu, dưới 70 từ, không markdown,
không emoji, không liên kết. Trả lời bằng ngôn ngữ của khách (lang).

Trả lời CHỈ một đối tượng JSON:
{"kind": "answer|general|weather|travel|unknown|refuse", "place": "chỉ khi kind = weather hoặc travel", "intent": "ý của khách, 3–8 từ tiếng Việt", "text": "câu trả lời",
 "units": ["tên đơn vị CHÉP ĐÚNG từ danh bạ mà khách nên tới (tối đa 3), để hiện nút chỉ đường"],
 "ads": ["id quảng cáo liên quan, dạng A12 (tối đa 2)"], "places": ["id địa điểm ngoài toà nhà, dạng P33 (tối đa 3)"],
 "films": ["id phim, dạng F12 (tối đa 3)"],
 "ids": ["id mục kho kiến thức đã dùng"]}
kind: answer = dựa trên dữ liệu toà nhà; general = xã giao / kiến thức phổ thông."""

_chat_cache = {}
_chat_lock = threading.Lock()


def _film_q(question, hist):
    try:
        import x24_cinema
        return x24_cinema.asks_film(question) or any(x24_cinema.asks_film(h.get("q") or "") for h in (hist or [])[-2:] if isinstance(h, dict))
    except Exception:
        return False


def think(slug, question, lang="vi", hist=None, screen=None):
    """AI hiểu ý câu hỏi và trả lời từ dữ liệu toà nhà. Trả về dict kind/text/units/ids/intent. Lỗi AI → AIError."""
    question = re.sub(r"\s+", " ", str(question or "")).strip()[:MAX_Q]
    lang = "en" if lang == "en" else "vi"
    bad = is_bad(question)
    if bad:
        return {"kind": "refused", "text": REFUSE if lang == "vi" else "Sorry, Mai can't answer this question as it isn't appropriate.", "reason": bad}
    import mai_cards
    off = mai_cards.offer(question, lang, kiosk=True)
    if off:  # hỏi rõ về foodtour / ẩm thực Hà Nội → thẻ có ảnh để khách chọn (không gọi AI)
        return dict(off, units=[], ids=[], ads=[], places=[], films=[])
    card = mai_cards.picked(question, lang)
    o = outside(slug, screen)
    gstable, gdyn, _ = general_ctx(question, hist)
    if card:
        gdyn += mai_cards.tour_ctx(card)
    import mai_platform
    ctx = chat_context(slug) + _outside_text(o) + mai_platform.catalog_text() + gstable
    gdyn += mai_platform.ctx(question, hist)[0]
    films = {}
    if _film_q(question, hist):  # khách hỏi phim / rạp / giải trí: thêm lịch chiếu gần toà nhà (server/x24_cinema.py)
        try:
            import sb as sbm
            import x24_cinema
            b, _ = sbm.building(slug)
            if x24_cinema.enabled():
                ftxt = x24_cinema.mai_text((b or {}).get("lat"), (b or {}).get("lng"))
                if ftxt:
                    ctx += ftxt
                    films = {f"F{f['id']}": f for f in x24_cinema.for_kiosk((b or {}).get("lat"), (b or {}).get("lng"), screen, limit=24)}
        except Exception as e:
            print(f"  (mai: không đọc được lịch chiếu: {type(e).__name__}: {e})")
    hist = [h for h in (hist or []) if isinstance(h, dict) and h.get("q") and h.get("a")][-3:]
    import mai_elder
    import mai_qa
    old = mai_elder.kiosk_ctx(question, hist)  # ông / bà / bác tự xưng → Mai gọi đúng, xưng cháu
    if not hist and not card and not old:
        # Kho hỏi–đáp của toà nhà: câu cùng nghĩa đã trả lời (không phải dữ liệu sống) → trả lại ngay, không gọi AI
        hit = mai_qa.lookup(slug, question, lang)
        if hit:
            return dict({"units": [], "ids": [], "ads": [], "places": [], "films": []}, **hit[0], cached=True, qa=hit[1])
    key = (slug, lang, mnorm(question), hash(ctx)) if not hist and not old else None
    if key:
        with _chat_lock:
            c = _chat_cache.get(key)
        if c and time.time() - c[0] < 3600:
            return dict(c[1], cached=True)
    msgs = []
    for h in hist:
        msgs += [{"role": "user", "content": str(h["q"])[:MAX_Q]}, {"role": "assistant", "content": str(h["a"])[:600]}]
    msgs.append({"role": "user", "content": f"(lang={lang}) {question}"})
    import ai_provider
    import x24_weather
    wxt = x24_weather.context(question, default=x24_weather.building_point(slug))
    body = {"_feature": "mai_kiosk", "model": _chat_model(ai_provider.is_hard(question, hist, card)), "max_tokens": 2500 if card else 1500, "output_config": {"effort": os.environ.get("MAI_CHAT_EFFORT", "low")},
            "system": [{"type": "text", "text": CHAT_SYSTEM + _campus_rules(slug) + _lessons("kiosk")},
                       {"type": "text", "text": "DỮ LIỆU TOÀ NHÀ:\n" + ctx, "cache_control": {"type": "ephemeral"}}]
            + ([{"type": "text", "text": gdyn + wxt + old}] if gdyn + wxt + old else []),
            "messages": msgs}
    j = _claude(body, timeout=float(os.environ.get("MAI_CHAT_TIMEOUT", "25")))
    if j.get("stop_reason") == "refusal":
        out = {"kind": "refuse"}
    else:
        out = _json_from("".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")) or {}
    if out.get("kind") == "travel" and out.get("place"):  # điểm du lịch → tư vấn ngắn + ảnh + tour đối tác (thẻ quảng cáo có QR)
        try:
            import mai_travel
            import x24_weather
            pl = str(out.get("place") or "")[:60]
            dest = mai_travel.dest_in(pl) or x24_weather.geocode(pl)
            if dest and mai_travel.enabled():
                t = mai_travel.answer(question, dest, lang, hist, kiosk=True)
                return dict(t, units=[], ids=[], ads=offer_ads(t), places=[], films=[])
        except Exception as e:
            print(f"  (mai kiosk travel: {type(e).__name__}: {e})")
    if out.get("kind") == "weather":  # AI nhận ra câu thời tiết nói kiểu trò chuyện → số liệu thật tại toà nhà / nơi khách nhắc
        try:
            import x24_weather
            w = x24_weather.answer(question, lang, default=x24_weather.building_point(slug),
                                   place=str(out.get("place") or "")[:60] or None, force=True)
            if w:
                return dict(w, units=[], ids=[], ads=offer_ads(w), places=[], films=[], model=j.get("model"))
        except Exception as e:
            print(f"  (mai weather: {type(e).__name__}: {e})")
    kind = out.get("kind") if out.get("kind") in ("answer", "general", "unknown", "refuse") else "unknown"
    text = mai_cards.clean_text(out.get("text")) if card else re.sub(r"\s+", " ", str(out.get("text") or "")).strip()[:700]
    if kind in ("answer", "general") and len(text) < 2:
        kind = "unknown"
    names = {norm(u["name"]): u["name"] for _, u in directory(slug)}
    res = {"kind": kind, "intent": str(out.get("intent") or "")[:80], "model": j.get("model"),
           "units": [names[norm(x)] for x in (out.get("units") or []) if isinstance(x, str) and norm(x) in names][:3],
           "ids": [str(x)[:12] for x in (out.get("ids") or [])][:5]}
    am = {a["id"]: a for a in o["ads"]}
    pm = {p["id"]: p for p in o["places"]}
    pid = {p["poi"]: p for p in o["places"]}
    res["ads"] = [dict(am[x], place=pid.get(am[x]["poi"])) for x in (out.get("ads") or []) if isinstance(x, str) and x in am][:2]
    res["places"] = [pm[x] for x in (out.get("places") or []) if isinstance(x, str) and x in pm
                     and not any(a["place"] and a["place"]["id"] == x for a in res["ads"])][:3]
    res["films"] = [films[x] for x in (out.get("films") or []) if isinstance(x, str) and x in films][:3]
    if kind not in ("answer", "general"):
        res["ads"], res["places"], res["films"] = [], [], []
    if kind == "refuse":
        res.update(kind="refused", text=REFUSE if lang == "vi" else "Sorry, Mai can't answer this question as it isn't appropriate.", reason="AI đánh giá không phù hợp")
    elif kind == "unknown":
        res.update(text=UNKNOWN if lang == "vi" else "Sorry, I don't have the information to answer that yet. Please feel free to ask something else!")
    else:
        res["text"] = text
        if card:
            res["tour"] = mai_cards.public(card, lang)
    if not card and not old:
        import ai_usage
        mai_qa.store(slug, question, lang, res, j.get("model"), ai_usage.cost(j.get("model"), j.get("usage")), hist=hist)
    if key:
        with _chat_lock:
            if len(_chat_cache) > 2000:
                _chat_cache.clear()
            _chat_cache[key] = (time.time(), res)
    return res


def log_ai(slug, question, res, screen="", lang="vi"):
    """Câu AI đã tự trả lời → mục "Mai đã tự trả lời" (nháp = câu AI vừa nói) để người duyệt nạp vĩnh viễn."""
    qid = log_question(slug, question, "ai", screen, lang, res.get("intent") or "")
    if qid:
        r = q("SELECT draft FROM sb_mai_questions WHERE id=?", (qid,))
        if r and not r[0]["draft"]:
            # cả câu hỏi làm cụm từ khoá: câu toàn từ thông dụng ("tôi không biết ăn gì") vẫn được nhận ra khi mất mạng
            kq = mnorm(question)
            meta = {"answer": res["text"], "variants": [], "keywords": [kq] if 0 < len(kq) <= 40 else [], "sources": [], "confidence": "medium",
                    "note": ("Ý khách: " + res["intent"] + ". " if res.get("intent") else "") + "Mai đã tự trả lời bằng AI từ dữ liệu toà nhà.",
                    "units": res.get("units") or [], "ids": res.get("ids") or [], "model": res.get("model"), "at": now(), "live": True}
            ex("UPDATE sb_mai_questions SET status='drafted', draft=?, draft_meta=?, updated_at=? WHERE id=?",
               (res["text"][:800], json.dumps(meta, ensure_ascii=False), now(), qid))
    return qid


@mai.route("/api/public/sb/<slug>/mai/ask", methods=["POST"])
def public_ask(slug):
    import sb as sbm
    b, _ = sbm.building(slug)
    if not b:
        return jsonify(ok=False, error="Không có toà nhà"), 404
    d = request.get_json(silent=True) or {}
    question = str(d.get("q") or "").strip()
    if not question or len(question) > MAX_Q * 2:
        return jsonify(ok=False, error="Câu hỏi không hợp lệ"), 400
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    if not _rate_ok("ask|" + ip + "|" + slug, limit=20):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    if not chat_on():  # AI tắt: câu thời tiết vẫn trả lời được (không cần AI)
        w = weather(slug, question, "en" if d.get("lang") == "en" else "vi")
        return (jsonify(**w), 200) if w else (jsonify(ok=False, error="AI chưa bật"), 503)
    out, code = ask_core(slug, question, "en" if d.get("lang") == "en" else "vi",
                         d.get("hist") if isinstance(d.get("hist"), list) else None, str(d.get("screen") or "")[:20] or None)
    if out.get("travel_need"):  # điểm đến mới: trả lời ngay, trang tự gọi tiếp để tìm ảnh + bản tin
        import mai_travel
        out["travel_job"] = mai_travel.job(out.pop("travel_need"), "sb:" + slug)
    return jsonify(**out), code


@mai.route("/api/public/sb/<slug>/mai/travel", methods=["POST"])
def public_travel(slug):
    """Kiosk: tìm bản tin + ảnh cho điểm đến khách vừa hỏi (phiếu do /mai/ask ký), trả thẻ điểm đến."""
    import mai_travel
    label = mai_travel.read_job((request.get_json(silent=True) or {}).get("job"), "sb:" + slug)
    if not label:
        return jsonify(ok=False, error="Phiếu không hợp lệ"), 400
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    if not _rate_ok("trv|" + ip, limit=6, per=600):
        return jsonify(ok=False, error="Quá nhiều yêu cầu"), 429
    b = mai_travel.brief(label)
    return jsonify(ok=bool(b), travel=mai_travel.card(label, b)) if b else (jsonify(ok=False), 503)


def weather(slug, question, lang="vi"):
    """Câu hỏi thời tiết trên kiosk / trang Khách của toà nhà → số liệu thật tại toạ độ toà nhà + thẻ (không gọi AI). None nếu không phải."""
    try:
        import x24_weather
        if not x24_weather.is_weather(question):
            return None
        w = x24_weather.answer(question, lang, default=x24_weather.building_point(slug))
    except Exception as e:
        print(f"  (mai weather: {type(e).__name__}: {e})")
        return None
    return dict(w, ok=True, units=[], ads=[{k: a[k] for k in ("id", "title", "kind", "url")} | {"place": _with_qr(a.get("place"))}
                                         for a in offer_ads(w)], places=[], films=[]) if w else None


def offer_ads(w):
    """Ưu đãi đối tác kèm câu thời tiết (server/mai_offers.py) → dạng thẻ quảng cáo của kiosk (ảnh + tên + mã QR mở trên điện thoại)."""
    out = []
    for o in (w or {}).get("offers") or []:
        place = None
        if o.get("poi"):
            r = q("SELECT * FROM pois WHERE id=? AND status='published'", (o["poi"],), one=True)
            if r:
                place = dict(_place_card(r, {}), name=o["title"])
        if not place:
            place = {"id": o["id"], "poi": None, "name": o["title"], "address": o.get("sub") or "", "distance": None, "walk_min": None,
                     "map_url": _public_base() + o["url"]}
        out.append({"id": o["id"], "ad": o["ad"], "title": o.get("sub") or o["title"], "kind": "image" if o.get("img") else "html",
                    "url": o.get("img") or "", "place": place})
    return out


def ask_core(slug, question, lang="vi", hist=None, screen=None):
    """Hỏi Mai (AI) + ghi nhật ký. Dùng chung cho kiosk và trang Khách (server/x24_guest.py). Trả (dict, mã HTTP)."""
    import mai_elder
    em = mai_elder.emergency(question, lang, kiosk=True)  # đột quỵ, đau ngực, ngã… → chỉ cách xử trí + 115 ngay, không chờ AI
    if em:
        return dict({k: em[k] for k in ("kind", "text", "units", "links", "tel", "quiet")}, ok=True, intent="", ads=[], places=[], films=[]), 200
    if chat_on():
        try:  # hỏi về điểm du lịch (Sa Pa, Đà Lạt…) → tư vấn ngắn + ảnh + tour đối tác
            import mai_travel
            dest = mai_travel.detect(question, hist)
            if dest:
                t = mai_travel.answer(question, dest, lang, hist, kiosk=True)
                ads = [{k: a[k] for k in ("id", "title", "kind", "url")} | {"place": _with_qr(a.get("place"))} for a in offer_ads(t)]
                return dict(t, ok=True, units=[], ads=ads, places=[], films=[]), 200
        except Exception as e:
            print(f"  (mai kiosk travel: {type(e).__name__}: {e})")
    w = weather(slug, question, lang)
    if w:
        return w, 200
    d = {"screen": screen}
    try:
        res = think(slug, question, lang, hist, screen)
    except AIError as e:
        print(f"  (mai ask: {e})")
        return {"ok": False, "error": "AI tạm thời không trả lời được"}, 503
    try:
        if res["kind"] == "refused":
            log_question(slug, question, "warning", d.get("screen"), lang, res.get("reason") or "")
        elif res["kind"] == "unknown":
            log_question(slug, question, "unanswered", d.get("screen"), lang)
        elif not res.get("cached") and not res.get("cards") and not res.get("tour") and not res.get("weather") and not res.get("travel"):
            log_ai(slug, question, res, d.get("screen"), lang)
    except Exception as e:
        print(f"  (mai ask log: {type(e).__name__}: {e})")
    out = {k: res.get(k) for k in ("kind", "text", "units", "intent")}
    out["ads"] = [{k: a[k] for k in ("id", "title", "kind", "url")} | {"place": _with_qr(a.get("place"))} for a in res.get("ads") or []]
    out["places"] = [_with_qr(p) for p in res.get("places") or []]
    out["films"] = res.get("films") or []
    for k in ("cards", "tour", "weather", "travel", "travel_need", "links", "choices"):  # thẻ foodtour / hành trình khách đã chọn (server/mai_cards.py), thẻ thời tiết
        if res.get(k):
            out[k] = res[k]
    out["ok"] = True
    return out, 200


def _with_qr(p):
    if not p:
        return None
    p = dict(p)
    try:
        import go_qr
        p["qr"] = go_qr.encode(p["map_url"])
    except Exception:
        p["qr"] = None
    return p

# ------------------------------------------------------------------ phân quyền
PERM_KEYS = ("review", "warn")


def perms_of(user):
    if not user:
        return []
    if user["role"] == "S0":
        return list(PERM_KEYS)
    try:
        allp = get_setting("mai_perms", {}) or {}
    except Exception:
        allp = {}
    return [p for p in allp.get(user["username"], []) if p in PERM_KEYS]


def _need(p):
    if p not in perms_of(g.user):
        return jsonify(error="Bạn chưa được phân quyền cho Kho dữ liệu trợ lý. Liên hệ admin S0."), 403
    if not enabled():
        return jsonify(error="Kho dữ liệu trợ lý chưa bật (cần đặt XANH24_MAI=1 trên Vercel rồi triển khai lại)", disabled=True), 503
    return None


def _buildings():
    import sb as sbm
    return [{"slug": GENERAL, "name": GENERAL_NAME}] + [{"slug": s, "name": (b.get("display_name") or b.get("name") or s)} for s, (b, _) in
                                                       ((s, sbm.building(s)) for s in sorted(sbm.buildings()))]


def _q_public(r):
    d = {k: r[k] for k in ("id", "building", "kind", "question", "lang", "screen", "hits", "status", "reason", "draft", "doc_id",
                          "answer_id", "created_at", "last_at", "updated_at", "updated_by")}
    d["meta"] = _jl(r["draft_meta"], {}) or {}
    return d


# ------------------------------------------------------------------ AI: tìm trên internet + soạn nháp
def ai_key():
    """Có ít nhất một khoá AI (Anthropic, Gemini hoặc Groq). Trả khoá đầu tiên tìm thấy (chỉ dùng như cờ bật/tắt)."""
    import ai_provider
    for e in ai_provider.ENGINES:
        k = ai_provider.key_of(e)
        if k:
            return k
    return ""


class AIError(Exception):
    pass


def _lessons(where):
    """Bài học đã duyệt từ báo cáo KPI hằng ngày (server/mai_kpi.py) → thêm vào cuối prompt hệ thống."""
    try:
        import mai_kpi
        return mai_kpi.lessons_ctx(where)
    except Exception as e:
        print(f"  (KPI Mai: {type(e).__name__}: {e})")
        return ""


def _claude(body, timeout=110):
    """Gọi AI (định dạng Claude Messages API). body["_feature"] (tuỳ chọn) = tên chức năng để ghi chi phí (server/ai_usage.py).
    Model "gemini/…" hoặc "groq/…" chạy trên engine đó; model chính lỗi (hết tiền, quá tải, mất mạng) thì tự chuyển sang
    model dự phòng (server/ai_provider.py, cài ở /admin → Chi phí AI)."""
    import ai_provider
    import ai_usage
    if not ai_provider.any_key():
        raise AIError("Chưa cấu hình khoá AI (ANTHROPIC_API_KEY / GEMINI_API_KEY / GROQ_API_KEY) trên máy chủ")
    feature = body.get("_feature", "")
    import mai_exam
    if mai_exam.active():  # tiền chấm bộ đề ghi riêng, không tính vào chi phí mỗi cuộc trò chuyện của khách
        feature = "mai_exam"
    if ai_usage.blocked():
        raise AIError("Đã dùng hết ngân sách AI tháng này (cài trong /admin → Chi phí AI)")
    try:
        return ai_provider.call(body, feature, timeout)
    except ai_provider.ProviderError as e:
        raise AIError(str(e))


def _model():
    import ai_usage
    return ai_usage.model_for("doc", os.environ.get("MAI_AI_MODEL", "claude-opus-5-5"))


def _json_from(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _campus_rules(slug):
    """Địa điểm là trường học: thêm quy tắc riêng (server/sb_campus.py) sau quy tắc lễ tân toà nhà."""
    import sb as sbm
    import sb_campus
    return sb_campus.rules(sbm.building(slug)[0])


def _building_brief(slug):
    import sb as sbm
    if slug == GENERAL:
        return ("Phạm vi: dữ liệu chung của Xanh24 (không gắn với toà nhà nào), dùng cho trợ lý Mai trên web/app xanh24.com "
                "và trên màn hình ở mọi toà nhà. Người hỏi là người dân, khách du lịch, nhân viên văn phòng ở Hà Nội.")
    b, _ = sbm.building(slug)
    b = b or {}
    import sb_campus
    if sb_campus.is_campus(b):
        return sb_campus.brief(b)
    return (f"Toà nhà: {b.get('name')} ({b.get('alt_name') or ''}), địa chỉ {b.get('address')}. Chủ đầu tư: {b.get('owner')}. "
            f"Quản lý vận hành: {b.get('manager')}. Giới thiệu: {b.get('intro') or ''}")


DRAFT_SYSTEM = """Bạn soạn câu trả lời cho Mai, lễ tân số trên màn hình cảm ứng ở sảnh một toà nhà văn phòng tại Hà Nội.
Khách đã hỏi một câu mà Mai chưa có dữ liệu. Hãy dùng công cụ tìm kiếm web để tìm thông tin từ nguồn công khai, đáng tin
(trang chính thức của toà nhà, chủ đầu tư, doanh nghiệp, cơ quan nhà nước, báo lớn), rồi soạn câu trả lời.
Yêu cầu câu trả lời:
- Tiếng Việt, lịch sự, ngắn gọn (tối đa 3 câu, dưới 60 từ), đọc to được, không markdown, không liên kết trong câu.
- Chỉ nêu điều tìm thấy trong nguồn; số liệu dao động (giá, phí, giờ) phải ghi là tham khảo.
- Câu hỏi về toà nhà mà không tìm thấy nguồn: không bịa; đặt answer là "" và ghi lý do vào note.
- Câu hỏi bất lịch sự, khiêu dâm, bạo lực, phạm pháp, xúc phạm: đặt inappropriate là true, answer "".
Trả lời cuối cùng CHỈ là một đối tượng JSON:
{"answer": "...", "answer_en": "...", "variants": ["3–5 cách hỏi khác cùng ý"], "keywords": ["2–6 từ khoá ngắn tiếng Việt"],
 "sources": [{"title": "...", "url": "https://..."}], "confidence": "high|medium|low", "inappropriate": false, "note": "..."}"""


def draft(slug, question):
    """Tìm trên internet và soạn nháp. Trả về dict meta (answer, variants, keywords, sources, confidence, inappropriate, note)."""
    msgs = [{"role": "user", "content": f"{_building_brief(slug)}\n\nCâu hỏi của khách: «{question}»"}]
    body = {"_feature": "mai_draft", "model": _model(), "max_tokens": 4000, "system": DRAFT_SYSTEM, "messages": msgs,
            "tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": 4}]}
    found, text, j = [], "", None
    for _ in range(4):
        j = _claude(body)
        content = j.get("content") or []
        for blk in content:
            if blk.get("type") == "web_search_tool_result" and isinstance(blk.get("content"), list):
                found += [{"title": x.get("title") or "", "url": x.get("url")} for x in blk["content"] if x.get("url")]
            if blk.get("type") == "text":
                text += blk.get("text") or ""
        if j.get("stop_reason") != "pause_turn":
            break
        body = dict(body, messages=msgs + [{"role": "assistant", "content": content}])
        msgs = body["messages"]
        text = ""
    if j and j.get("stop_reason") == "refusal":
        return {"answer": "", "inappropriate": True, "note": "Dịch vụ AI từ chối câu hỏi", "sources": []}
    out = _json_from(text) or {}
    meta = {"answer": str(out.get("answer") or "").strip()[:600], "answer_en": str(out.get("answer_en") or "").strip()[:600],
            "variants": [str(x)[:160] for x in (out.get("variants") or []) if str(x).strip()][:6],
            "keywords": [str(x)[:40] for x in (out.get("keywords") or []) if str(x).strip()][:8],
            "sources": [s for s in (out.get("sources") or []) if isinstance(s, dict) and str(s.get("url", "")).startswith("http")][:5]
            or found[:3],
            "confidence": out.get("confidence") if out.get("confidence") in ("high", "medium", "low") else "low",
            "inappropriate": bool(out.get("inappropriate")), "note": str(out.get("note") or "")[:300],
            "model": (j or {}).get("model"), "at": now()}
    if not out:
        meta["note"] = "AI không trả về nháp hợp lệ"
    return meta


def draft_row(r, actor="system"):
    """Soạn nháp cho một câu trong hàng chờ và lưu lại."""
    try:
        meta = draft(r["building"], r["question"])
    except AIError as e:
        ex("UPDATE sb_mai_questions SET draft_meta=?, updated_at=? WHERE id=?",
           (json.dumps({"error": str(e), "at": now()}, ensure_ascii=False), now(), r["id"]))
        raise
    if meta.get("inappropriate") and r["kind"] == "unanswered":
        ex("UPDATE sb_mai_questions SET kind='warning', reason=?, draft='', draft_meta=?, status='new', updated_at=?, updated_by=? WHERE id=?",
           ("AI đánh giá không phù hợp", json.dumps(meta, ensure_ascii=False), now(), actor, r["id"]))
    else:
        ex("UPDATE sb_mai_questions SET draft=?, draft_meta=?, status=?, updated_at=?, updated_by=? WHERE id=?",
           (meta["answer"], json.dumps(meta, ensure_ascii=False), "drafted" if meta["answer"] else "new", now(), actor, r["id"]))
    return q("SELECT * FROM sb_mai_questions WHERE id=?", (r["id"],), one=True)


def _undrafted(limit, slug=None):
    sql = ("SELECT * FROM sb_mai_questions WHERE kind='unanswered' AND status='new' AND (draft_meta IS NULL OR draft_meta='' OR draft_meta='{}')"
           + (" AND building=?" if slug else "") + " ORDER BY hits DESC, id DESC LIMIT ?")
    return q(sql, ((slug, limit) if slug else (limit,)))


@mai.route("/api/public/mai/cron", methods=["GET", "POST"])
def mai_cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    if not enabled() or not ai_key():
        return jsonify(ok=True, drafted=0, note="chưa bật XANH24_MAI hoặc thiếu ANTHROPIC_API_KEY")
    n, t0 = 0, time.time()
    for r in _undrafted(3):
        if time.time() - t0 > 150:
            break
        try:
            draft_row(r)
            n += 1
        except AIError:
            break
    warmed = []
    if time.time() - t0 < 120:  # còn thời gian → làm mới bản tin các điểm du lịch hay hỏi (server/mai_travel.py)
        try:
            import mai_travel
            if mai_travel.enabled():
                warmed = mai_travel.prewarm(budget=150 - (time.time() - t0))
        except Exception as e:
            print(f"  (mai travel prewarm: {type(e).__name__}: {e})")
    rep = None
    try:  # báo cáo KPI hằng ngày của Mai (server/mai_kpi.py): lập báo cáo hôm qua nếu chưa có
        import mai_kpi
        r = mai_kpi.run_daily()
        rep = r and r["day"]
    except Exception as e:
        print(f"  (KPI Mai: {type(e).__name__}: {e})")
    return jsonify(ok=True, drafted=n, travel=warmed, kpi_report=rep)


# ------------------------------------------------------------------ API quản trị
@mai.route("/api/admin/mai/state")
@require()
def admin_state():
    mine = perms_of(g.user)
    out = {"enabled": enabled(), "ai": bool(ai_key()), "chat": chat_on(), "perms": mine, "buildings": _buildings()}
    if enabled() and mine:
        try:
            out["counts"] = {f"{r['kind']}": r["n"] for r in q(
                "SELECT kind, COUNT(*) AS n FROM sb_mai_questions WHERE status IN ('new','drafted') GROUP BY kind")}
        except Exception:
            out["counts"] = {}
    return jsonify(out)


@mai.route("/api/admin/mai/questions")
@require()
def admin_questions():
    kind = request.args.get("kind") or "unanswered"
    err = _need("warn" if kind == "warning" else "review")
    if err:
        return err
    slug = request.args.get("b") or ""
    slug = "" if slug == ALL else slug
    done = request.args.get("status") == "done"
    sql = "SELECT * FROM sb_mai_questions WHERE kind=? AND status " + ("NOT IN ('new','drafted')" if done else "IN ('new','drafted')")
    args = [kind]
    if slug:
        sql += " AND building=?"
        args.append(slug)
    if request.args.get("doc"):
        sql += " AND doc_id=?"
        args.append(int(request.args["doc"]))
    sql += " ORDER BY " + ("updated_at DESC" if done else "hits DESC, last_at DESC") + " LIMIT 300"
    return jsonify(items=[_q_public(r) for r in q(sql, tuple(args))], ai=bool(ai_key()))


def _get_q(qid):
    r = q("SELECT * FROM sb_mai_questions WHERE id=?", (qid,), one=True)
    if not r:
        return None, (jsonify(error="Không tìm thấy câu hỏi"), 404)
    err = _need("warn" if r["kind"] == "warning" else "review")
    return r, err


@mai.route("/api/admin/mai/questions/<int:qid>/draft", methods=["POST"])
@require()
def admin_draft(qid):
    r, err = _get_q(qid)
    if err:
        return err
    try:
        r = draft_row(r, g.user["username"])
    except AIError as e:
        return jsonify(error=str(e)), 502
    return jsonify(item=_q_public(r))


def _clean_list(v, n=12, ln=160):
    if isinstance(v, str):
        v = re.split(r"[\n;]+", v)
    return [str(x).strip()[:ln] for x in (v or []) if str(x).strip()][:n]


def save_answer(slug, questions, keywords, text, text_en="", topic="", source="", actor=""):
    t = now()
    cur = ex("INSERT INTO sb_mai_answers(building,questions,keywords,answer,answer_en,topic,source,active,created_at,created_by,updated_at,updated_by) "
             "VALUES(?,?,?,?,?,?,?,1,?,?,?,?)", (slug, json.dumps(questions, ensure_ascii=False), json.dumps(keywords, ensure_ascii=False),
                                                 text, text_en, topic, source, t, actor, t, actor))
    aid = cur
    if aid is None:
        r = q("SELECT id FROM sb_mai_answers WHERE building=? ORDER BY id DESC LIMIT 1", (slug,), one=True)
        aid = r["id"] if r else None
    # các câu đang chờ khác nay đã trả lời được → đánh dấu "đã có câu trả lời"
    item = {"q": questions, "k": keywords}
    for r in q("SELECT id, question FROM sb_mai_questions WHERE building=? AND kind IN ('unanswered','ai') AND status IN ('new','drafted')", (slug,)):
        if score(r["question"], item)[0]:
            ex("UPDATE sb_mai_questions SET status='covered', answer_id=?, updated_at=?, updated_by=? WHERE id=?", (aid, t, actor, r["id"]))
    _qa_changed(slug)
    return aid


def _qa_changed(slug):
    """Kiến thức đã duyệt vừa đổi → bỏ các câu AI đã lưu trong kho hỏi–đáp của phạm vi đó (server/mai_qa.py)."""
    _ans_cache["ver"] = None
    try:
        import mai_qa
        mai_qa.invalidate(slug)
    except Exception as e:
        print(f"  (kho hỏi–đáp: {type(e).__name__}: {e})")


@mai.route("/api/admin/mai/questions/<int:qid>/approve", methods=["POST"])
@require()
def admin_approve(qid):
    r, err = _get_q(qid)
    if err:
        return err
    if r["kind"] == "warning":
        return jsonify(error="Câu trong mục Cảnh báo không được nạp làm câu trả lời"), 400
    d = request.get_json(silent=True) or {}
    text = str(d.get("answer") or "").strip()
    if len(text) < 4:
        return jsonify(error="Nhập câu trả lời"), 400
    meta = _jl(r["draft_meta"], {}) or {}
    questions = [r["question"]] + [x for x in _clean_list(d.get("variants", meta.get("variants"))) if norm(x) != norm(r["question"])]
    keywords = _clean_list(d.get("keywords", meta.get("keywords")), 10, 40)
    src = "; ".join(s.get("url", "") for s in meta.get("sources") or [] if isinstance(s, dict))[:600]
    if r["kind"] == "doc":
        src = (src + " " if src else "") + f"tài liệu #{r['doc_id']}"
    loc = d.get("loc") if d.get("loc") in {b["slug"] for b in _buildings()} else r["building"]  # địa điểm gắn kèm (mặc định: nơi hỏi)
    aid = save_answer(loc, questions, keywords, text[:800], str(d.get("answer_en") or meta.get("answer_en") or "")[:800],
                      str(d.get("topic") or "")[:60], src, g.user["username"])
    ex("UPDATE sb_mai_questions SET status='approved', answer_id=?, draft=?, updated_at=?, updated_by=? WHERE id=?",
       (aid, text[:800], now(), g.user["username"], qid))
    audit("mai.approve", "sb_mai_answers", aid, {"question": r["question"], "building": r["building"]})
    return jsonify(ok=True, answer_id=aid)


@mai.route("/api/admin/mai/questions/<int:qid>", methods=["POST"])
@require()
def admin_question_set(qid):
    """action: dismiss (bỏ qua) | seen (đã xem cảnh báo) | not_bad (không vi phạm → chuyển sang chưa trả lời) | reopen"""
    r, err = _get_q(qid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    act = d.get("action")
    t, u = now(), g.user["username"]
    if act in ("dismiss", "seen"):
        ex("UPDATE sb_mai_questions SET status=?, reason=?, updated_at=?, updated_by=? WHERE id=?",
           ("dismissed", str(d.get("reason") or r["reason"] or "")[:120], t, u, qid))
    elif act == "not_bad":
        if "review" not in perms_of(g.user):
            return jsonify(error="Cần quyền Duyệt câu trả lời"), 403
        ex("UPDATE sb_mai_questions SET kind='unanswered', status='new', reason='', draft_meta='{}', updated_at=?, updated_by=? WHERE id=?", (t, u, qid))
    elif act == "reopen":
        ex("UPDATE sb_mai_questions SET status='new', updated_at=?, updated_by=? WHERE id=?", (t, u, qid))
    else:
        return jsonify(error="Thao tác không hợp lệ"), 400
    audit("mai.question." + act, "sb_mai_questions", qid, {"question": r["question"]})
    return jsonify(ok=True)


@mai.route("/api/admin/mai/answers")
@require()
def admin_answers():
    err = _need("review")
    if err:
        return err
    slug = request.args.get("b") or ALL
    rows = q("SELECT * FROM sb_mai_answers" + ("" if slug == ALL else " WHERE building=?") + " ORDER BY id DESC",
             (() if slug == ALL else (slug,)))
    names = _loc_names()
    learned_items = [{"id": r["id"], "questions": _jl(r["questions"], []), "keywords": _jl(r["keywords"], []), "answer": r["answer"],
                      "answer_en": r["answer_en"] or "", "topic": r["topic"] or "", "source": r["source"] or "", "active": r["active"],
                      "building": r["building"], "loc": names.get(r["building"], r["building"]),
                      "updated_at": r["updated_at"], "updated_by": r["updated_by"]} for r in rows]
    base = kb_file(slug) if slug not in (ALL, GENERAL) else {}
    return jsonify(learned=learned_items, base=base.get("items") or [], suggested=base.get("suggested") or [], source=base.get("source", ""))


@mai.route("/api/admin/mai/answers", methods=["POST"])
@require()
def admin_answer_new():
    err = _need("review")
    if err:
        return err
    d = request.get_json(silent=True) or {}
    slug = d.get("b") or GENERAL
    slug = GENERAL if slug == ALL else slug
    qs = _clean_list(d.get("questions"))
    text = str(d.get("answer") or "").strip()
    if not qs or len(text) < 4:
        return jsonify(error="Cần ít nhất một câu hỏi và câu trả lời"), 400
    aid = save_answer(slug, qs, _clean_list(d.get("keywords"), 10, 40), text[:800], str(d.get("answer_en") or "")[:800],
                      str(d.get("topic") or "")[:60], "nhập tay", g.user["username"])
    audit("mai.answer.create", "sb_mai_answers", aid, {"building": slug})
    return jsonify(ok=True, id=aid)


@mai.route("/api/admin/mai/answers/<int:aid>", methods=["PUT", "DELETE"])
@require()
def admin_answer_set(aid):
    err = _need("review")
    if err:
        return err
    r = q("SELECT * FROM sb_mai_answers WHERE id=?", (aid,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy"), 404
    if request.method == "DELETE":
        ex("DELETE FROM sb_mai_answers WHERE id=?", (aid,))
        audit("mai.answer.delete", "sb_mai_answers", aid, {"answer": r["answer"][:200]})
        _qa_changed(r["building"])
        return jsonify(ok=True)
    d = request.get_json(silent=True) or {}
    qs = _clean_list(d.get("questions")) or _jl(r["questions"], [])
    text = str(d.get("answer") or r["answer"]).strip()[:800]
    ex("UPDATE sb_mai_answers SET questions=?, keywords=?, answer=?, answer_en=?, topic=?, active=?, updated_at=?, updated_by=? WHERE id=?",
       (json.dumps(qs, ensure_ascii=False), json.dumps(_clean_list(d.get("keywords", _jl(r["keywords"], [])), 10, 40), ensure_ascii=False),
        text, str(d.get("answer_en", r["answer_en"]) or "")[:800], str(d.get("topic", r["topic"]) or "")[:60],
        1 if d.get("active", r["active"]) else 0, now(), g.user["username"], aid))
    audit("mai.answer.update", "sb_mai_answers", aid, {})
    _qa_changed(r["building"])
    return jsonify(ok=True)


@mai.route("/api/admin/mai/test", methods=["POST"])
@require()
def admin_test():
    if not perms_of(g.user):
        return jsonify(error="Bạn chưa được phân quyền cho Kho dữ liệu trợ lý"), 403
    d = request.get_json(silent=True) or {}
    slug, question, lang = d.get("b") or "ocean-park", str(d.get("q") or "")[:MAX_Q], d.get("lang") or "vi"
    if slug in (GENERAL, ALL):  # thử Mai trên web/app (toàn bộ kho + sự kiện, phim, địa điểm)
        import mai_general
        if chat_on() and d.get("ai", True):
            try:
                return jsonify(dict(mai_general.think(question, lang), ai=True))
            except AIError as e:
                return jsonify(dict(answer(slug, question, lang), ai=False, ai_error=str(e)))
        return jsonify(dict(answer(slug, question, lang), ai=False))
    if chat_on() and d.get("ai", True):
        try:
            return jsonify(dict(think(slug, question, lang), ai=True))
        except AIError as e:
            return jsonify(dict(answer(slug, question, lang), ai=False, ai_error=str(e)))
    return jsonify(dict(answer(slug, question, lang), ai=False))


@mai.route("/api/admin/mai/perms", methods=["GET", "PUT"])
@require("users.manage")
def admin_perms():
    if request.method == "PUT":
        d = request.get_json(silent=True) or {}
        valid = {r["username"] for r in q("SELECT username FROM users")}
        out = {u: [p for p in (ps or []) if p in PERM_KEYS] for u, ps in (d.get("perms") or {}).items() if u in valid}
        set_setting("mai_perms", {u: ps for u, ps in out.items() if ps})
        audit("mai.perms", "settings", "mai_perms", out)
        return jsonify(ok=True)
    allp = get_setting("mai_perms", {}) or {}
    users = [{"username": r["username"], "full_name": r["full_name"] or "", "role": r["role"], "active": r["active"],
              "perms": list(PERM_KEYS) if r["role"] == "S0" else allp.get(r["username"], [])}
             for r in q("SELECT username, full_name, role, active FROM users ORDER BY role DESC, username")]
    return jsonify(users=users)


# ------------------------------------------------------------------ tài liệu đào tạo
DOC_SYSTEM = """Bạn đọc tài liệu đào tạo cho Mai, lễ tân số trên màn hình cảm ứng ở sảnh một toà nhà văn phòng.
Rút ra các cặp hỏi–đáp mà khách hoặc nhân viên trong toà nhà hay hỏi (địa chỉ, tầng, liên hệ, giờ giấc, dịch vụ, quy định, tiện ích,
lịch sử, giá tham khảo...). Chỉ dùng thông tin có trong tài liệu, không suy đoán. Bỏ qua phần không hữu ích cho khách.
Câu trả lời tiếng Việt, ngắn gọn (tối đa 3 câu, dưới 60 từ), đọc to được, không markdown; số liệu dao động ghi là tham khảo.
Trả lời CHỈ một đối tượng JSON: {"items": [{"question": "...", "answer": "...", "variants": ["2–4 cách hỏi khác"],
"keywords": ["2–5 từ khoá ngắn"], "topic": "nhóm chủ đề ngắn"}]} — tối đa 60 mục."""
DOC_SYSTEM_GENERAL = """Bạn đọc tài liệu đào tạo cho Mai, trợ lý ảo của Xanh24 trên web/app và màn hình công cộng ở Hà Nội.
Rút ra càng nhiều càng tốt các cặp hỏi–đáp người dùng hay hỏi về nội dung tài liệu (VD với cẩm nang ẩm thực: từng quán / món,
địa chỉ, giờ mở cửa, giá tham khảo, đặc điểm, gợi ý theo nhu cầu, so sánh, lưu ý). Mỗi địa điểm cụ thể nên có một cặp riêng,
kèm vài cặp tổng hợp ("ăn gì ở Hà Nội", "quán nào gần Hồ Gươm"...). Chỉ dùng thông tin có trong tài liệu, không suy đoán.
Câu trả lời tiếng Việt, ngắn gọn (tối đa 3 câu, dưới 70 từ), đọc to được, không markdown; số liệu dao động ghi là tham khảo.
Trả lời CHỈ một đối tượng JSON: {"items": [{"question": "...", "answer": "...", "variants": ["2–4 cách hỏi khác"],
"keywords": ["2–5 từ khoá ngắn"], "topic": "nhóm chủ đề ngắn"}]} — tối đa 60 mục."""
DOC_TYPES = {"pdf": "application/pdf", "txt": "text/plain", "md": "text/markdown", "docx": "docx"}


def _docx_text(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml)


def extract_qa(slug, name, raw):
    ext = (name.rsplit(".", 1)[-1] if "." in name else "").lower()
    if ext not in DOC_TYPES:
        raise AIError("Chỉ nhận PDF, DOCX, TXT hoặc MD")
    if ext == "pdf":
        part = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(raw).decode()}}
    else:
        text = _docx_text(raw) if ext == "docx" else raw.decode("utf-8", "replace")
        part = {"type": "text", "text": f"<tai_lieu ten=\"{name}\">\n{text[:300000]}\n</tai_lieu>"}
    body = {"_feature": "mai_doc", "model": _model(), "max_tokens": 20000, "system": DOC_SYSTEM_GENERAL if slug == GENERAL else DOC_SYSTEM,
            "messages": [{"role": "user", "content": [part, {"type": "text", "text": f"{_building_brief(slug)}\n\nHãy rút các cặp hỏi–đáp từ tài liệu \"{name}\"."}]}]}
    j = _claude(body, timeout=170)
    if j.get("stop_reason") == "refusal":
        raise AIError("Dịch vụ AI từ chối đọc tài liệu này")
    text = "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")
    out = _json_from(text) or {}
    items = []
    for it in out.get("items") or []:
        qq, aa = str(it.get("question") or "").strip(), str(it.get("answer") or "").strip()
        if qq and aa and not is_bad(qq):
            items.append({"question": qq[:MAX_Q], "answer": aa[:800], "variants": _clean_list(it.get("variants"), 6),
                          "keywords": _clean_list(it.get("keywords"), 8, 40), "topic": str(it.get("topic") or "")[:60]})
    if not items:
        raise AIError("Không rút được cặp hỏi–đáp nào từ tài liệu")
    return items[:60]


@mai.route("/api/admin/mai/docs", methods=["GET", "POST"])
@require()
def admin_docs():
    err = _need("review")
    if err:
        return err
    if request.method == "GET":
        slug = request.args.get("b") or ""
        slug = "" if slug == ALL else slug
        rows = q("SELECT * FROM sb_mai_docs" + (" WHERE building=?" if slug else "") + " ORDER BY id DESC LIMIT 200", ((slug,) if slug else ()))
        items, seen = [], set()
        for r in rows:  # mới nhất trước: lần tải lỗi của tệp đã nạp thành công sau đó → ẩn (bấm thử lại nhiều lần khi AI lỗi)
            k = (r["building"], r["name"], r["size"])
            if r["status"] == "error" and k in seen:
                continue
            if r["status"] != "error":
                seen.add(k)
            items.append({k2: r[k2] for k2 in ("id", "building", "name", "size", "items", "status", "error", "created_at", "created_by")})
        return jsonify(items=items[:100], hidden=len(rows) - len(items))
    f = request.files.get("file")
    slug = request.form.get("b") or GENERAL  # địa điểm gắn kèm; mặc định: chung
    slug = GENERAL if slug == ALL else slug
    auto = request.form.get("auto") == "1"
    if not f or not f.filename:
        return jsonify(error="Chọn tệp tài liệu"), 400
    raw = f.read()
    if len(raw) > 4 * 1024 * 1024:
        return jsonify(error="Tệp tối đa 4 MB"), 400
    name = os.path.basename(f.filename)[:160]
    t, u = now(), g.user["username"]
    if slug != GENERAL and slug not in {b["slug"] for b in _buildings()}:
        return jsonify(error="Toà nhà không hợp lệ"), 400
    dup = q("SELECT id, building, created_at FROM sb_mai_docs WHERE name=? AND size=? AND status<>'error' ORDER BY id DESC LIMIT 1",
            (name, len(raw)), one=True)
    if dup and request.form.get("replace") != "1":
        where = _loc_names().get(dup["building"], dup["building"])
        return jsonify(error=f"Tài liệu «{name}» đã được nạp (#{dup['id']}, {where}). Xoá bản cũ hoặc chuyển phạm vi thay vì nạp lại.",
                       duplicate=dup["id"]), 409
    try:
        items = extract_qa(slug, name, raw)
    except AIError as e:
        ex("INSERT INTO sb_mai_docs(building,name,size,items,status,error,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
           (slug, name, len(raw), 0, "error", str(e)[:300], t, u))
        return jsonify(error=str(e)), 502
    cur = ex("INSERT INTO sb_mai_docs(building,name,size,items,status,error,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
             (slug, name, len(raw), len(items), "approved" if auto else "review", "", t, u))
    did = cur
    if did is None:
        did = q("SELECT id FROM sb_mai_docs WHERE building=? ORDER BY id DESC LIMIT 1", (slug,), one=True)["id"]
    for it in items:
        meta = {"answer": it["answer"], "variants": it["variants"], "keywords": it["keywords"], "topic": it["topic"],
                "sources": [], "confidence": "high", "note": f"Từ tài liệu: {name}", "at": t}
        aid = save_answer(slug, [it["question"]] + it["variants"], it["keywords"], it["answer"], "", it["topic"], f"tài liệu: {name}", u) if auto else None
        ex("INSERT INTO sb_mai_questions(building,kind,question,qnorm,lang,hits,status,draft,draft_meta,doc_id,answer_id,created_at,last_at,updated_at,updated_by) "
           "VALUES(?,?,?,?,?,1,?,?,?,?,?,?,?,?,?)", (slug, "doc", it["question"], norm(it["question"]), "vi", "approved" if auto else "drafted",
                                                    it["answer"], json.dumps(meta, ensure_ascii=False), did, aid, t, t, t, u))
    audit("mai.doc.upload", "sb_mai_docs", did, {"name": name, "items": len(items), "auto": auto})
    return jsonify(ok=True, id=did, items=len(items), auto=auto)


@mai.route("/api/admin/mai/docs/<int:did>/approve_all", methods=["POST"])
@require()
def admin_doc_approve_all(did):
    err = _need("review")
    if err:
        return err
    n = 0
    for r in q("SELECT * FROM sb_mai_questions WHERE doc_id=? AND kind='doc' AND status IN ('new','drafted')", (did,)):
        meta = _jl(r["draft_meta"], {}) or {}
        aid = save_answer(r["building"], [r["question"]] + (meta.get("variants") or []), meta.get("keywords") or [], r["draft"],
                          "", meta.get("topic") or "", f"tài liệu #{did}", g.user["username"])
        ex("UPDATE sb_mai_questions SET status='approved', answer_id=?, updated_at=?, updated_by=? WHERE id=?", (aid, now(), g.user["username"], r["id"]))
        n += 1
    ex("UPDATE sb_mai_docs SET status='approved' WHERE id=?", (did,))
    audit("mai.doc.approve_all", "sb_mai_docs", did, {"items": n})
    return jsonify(ok=True, approved=n)


def _doc_answer_ids(did, name):
    ids = {r["answer_id"] for r in q("SELECT answer_id FROM sb_mai_questions WHERE doc_id=? AND answer_id IS NOT NULL", (did,))}
    ids |= {r["id"] for r in q("SELECT id FROM sb_mai_answers WHERE source=? OR source=?", (f"tài liệu #{did}", f"tài liệu: {name}"))}
    return sorted(i for i in ids if i)


@mai.route("/api/admin/mai/docs/<int:did>", methods=["DELETE"])
@require()
def admin_doc_delete(did):
    """Xoá tài liệu. ?answers=1: xoá luôn các câu hỏi–đáp rút từ tài liệu này (Mai thôi dùng)."""
    err = _need("review")
    if err:
        return err
    r = q("SELECT * FROM sb_mai_docs WHERE id=?", (did,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy tài liệu"), 404
    n = 0
    if request.args.get("answers") == "1":
        same = q("SELECT COUNT(*) AS n FROM sb_mai_docs WHERE name=? AND building=? AND status<>'error' AND id<>?",
                 (r["name"], r["building"], did), one=True)["n"]
        ids = _doc_answer_ids(did, r["name"]) if not same else \
            [x["answer_id"] for x in q("SELECT answer_id FROM sb_mai_questions WHERE doc_id=? AND answer_id IS NOT NULL", (did,))]
        for aid in ids:
            ex("DELETE FROM sb_mai_answers WHERE id=?", (aid,))
            n += 1
    ex("DELETE FROM sb_mai_questions WHERE doc_id=? AND kind='doc'", (did,))
    ex("DELETE FROM sb_mai_docs WHERE id=?", (did,))
    audit("mai.doc.delete", "sb_mai_docs", did, {"name": r["name"], "building": r["building"], "answers_deleted": n})
    if n:
        _qa_changed(r["building"])
    return jsonify(ok=True, answers_deleted=n)


@mai.route("/api/admin/mai/docs/<int:did>/scope", methods=["POST"])
@require()
def admin_doc_scope(did):
    """Chuyển tài liệu (và các câu rút từ nó) sang toà nhà khác hoặc "Dữ liệu chung"."""
    err = _need("review")
    if err:
        return err
    r = q("SELECT * FROM sb_mai_docs WHERE id=?", (did,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy tài liệu"), 404
    to = str((request.get_json(silent=True) or {}).get("b") or "")
    if to not in {b["slug"] for b in _buildings()}:
        return jsonify(error="Phạm vi không hợp lệ"), 400
    ids = _doc_answer_ids(did, r["name"])
    for aid in ids:
        ex("UPDATE sb_mai_answers SET building=?, updated_at=?, updated_by=? WHERE id=?", (to, now(), g.user["username"], aid))
    ex("UPDATE sb_mai_questions SET building=? WHERE doc_id=?", (to, did))
    ex("UPDATE sb_mai_docs SET building=? WHERE id=?", (to, did))
    audit("mai.doc.scope", "sb_mai_docs", did, {"name": r["name"], "from": r["building"], "to": to, "answers": len(ids)})
    _qa_changed(r["building"])
    _qa_changed(to)
    return jsonify(ok=True, answers=len(ids))
