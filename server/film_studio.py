"""Xưởng phim AI Xanh24 (X24 Comedy): AI biên kịch → chấm điểm → duyệt (tay / tự động) → máy dựng phim → web, YouTube, kiosk → tự rút kinh nghiệm. KPI hằng ngày: server/film_kpi.py.

Giang 24/12/2026: thử nghiệm 30 kịch bản và 30 video MỖI NGÀY, tự đăng lên kênh YouTube @xanh24smart; Linh luôn là hình ảnh người thật;
chưa dùng AI làm phim trả phí (fal.ai). Toàn bộ công cụ quản lý ở /admin → Xưởng phim AI; video đã đăng YouTube hiện ở mục Films của xanh24.com.

Mỗi ngày (giờ Hà Nội) đi qua các bước, mỗi lần cron chạy làm MỘT việc nhỏ để không vượt giới hạn thời gian của máy chủ:
  bài học → xu hướng → tập kế tiếp của bộ phim → nghĩ ý tưởng (20 ý/lượt) → biên tập viên AI chấm điểm → viết trọn kịch bản cho các ý tốt nhất.
YouTube hạn chế kiếm tiền với kênh đăng hàng loạt video na ná nhau, nên mỗi tập được giao một kiểu kể (FORMS) và một bối cảnh khác nhau,
ý trùng bị loại, kịch bản có cảnh báo không bao giờ được duyệt tự động.

Dựng phim không chạy được trên Vercel (lâu, cần ffmpeg + trình duyệt) nên do tools/film/render.py chạy trên GitHub Actions: lấy kịch bản đã duyệt
qua /api/public/studio/worker/*, dựng xong tải thẳng video lên kho và báo lại. Khoá: STUDIO_WORKER_KEY (hoặc CRON_SECRET).
YouTube: server/film_youtube.py. Bảng film_* chỉ tạo khi XANH24_STUDIO=1 (SQL: server/migrations_main/0018_film_studio.sql).
"""
import hmac
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Response, g, jsonify, request, send_from_directory

from auth import audit, require
from db import connect, ex, get_setting, now, q, set_setting

studio = Blueprint("film_studio", __name__)
ICT = timezone(timedelta(hours=7))

SCHEMA = """
CREATE TABLE IF NOT EXISTS film_series(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  premise TEXT DEFAULT '',
  arc TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'active',
  created_at INTEGER, updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS film_scripts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL DEFAULT 'x24',
  format TEXT NOT NULL DEFAULT 'short',
  series_id INTEGER, ep_no INTEGER DEFAULT 0,
  title TEXT NOT NULL,
  logline TEXT DEFAULT '',
  hook TEXT DEFAULT '',
  feature TEXT DEFAULT '',
  body TEXT DEFAULT '{}',
  score INTEGER DEFAULT 0,
  notes TEXT DEFAULT '',
  flags TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'idea',
  feedback TEXT DEFAULT '',
  tries INTEGER DEFAULT 0,
  claimed_at INTEGER DEFAULT 0,
  error TEXT DEFAULT '',
  created_at INTEGER, updated_at INTEGER, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_scripts_s ON film_scripts(status, day);
CREATE TABLE IF NOT EXISTS film_videos(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  script_id INTEGER, series_id INTEGER, ep_no INTEGER DEFAULT 0,
  channel TEXT NOT NULL DEFAULT 'x24',
  title TEXT NOT NULL,
  descr TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',
  files TEXT DEFAULT '{}',
  dur REAL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'review',
  feedback TEXT DEFAULT '',
  kiosk TEXT NOT NULL DEFAULT 'auto',
  yt_id TEXT DEFAULT '', yt_at INTEGER DEFAULT 0, yt_state TEXT DEFAULT '', yt_error TEXT DEFAULT '',
  tiktok_url TEXT DEFAULT '',
  views INTEGER DEFAULT 0, yt_views INTEGER DEFAULT 0, yt_likes INTEGER DEFAULT 0,
  published_at INTEGER DEFAULT 0, created_at INTEGER, updated_at INTEGER, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_videos_s ON film_videos(status, published_at);
CREATE TABLE IF NOT EXISTS film_lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT DEFAULT '',
  text TEXT NOT NULL,
  why TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'proposed',
  created_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS film_meta(k TEXT PRIMARY KEY, v TEXT DEFAULT '', at INTEGER DEFAULT 0)
"""

DEFAULTS = {
    "on": True,              # AI biên kịch chạy hằng ngày
    "ideas": 45,             # số ý tưởng mỗi ngày
    "develop": 26,           # số ý tưởng hay nhất được viết trọn kịch bản
    "linh": 4,               # trong đó mấy kịch bản Linh là trung tâm (đăng cả TikTok Linh cá sấu)
    "long": 0,               # mấy tập dài (màn ngang) X24 Comedy
    "series_eps": 4,         # mỗi ngày mấy tập của bộ phim nhiều tập
    "news": 6,               # mỗi ngày mấy tập "Tám chuyện xã hội" từ tin thật (film_news.py), nằm trong số kịch bản ở trên; 0 = tắt
    "ai_budget": 70,         # USD/tháng tối đa cho AI biên kịch, tách khỏi phần của Mai
    "auto_script": True, "min_script": 65,    # tự duyệt kịch bản từ điểm này
    "auto_video": True, "min_video": 65,      # tự duyệt video (theo điểm kịch bản)
    "auto_lessons": True,    # tự áp dụng bài học AI rút ra
    "youtube": True,         # tự đăng YouTube sau khi duyệt (chỉ chạy khi đã nối kênh)
    "yt_per_day": 30, "yt_from": 6, "yt_to": 23,   # số video công chiếu mỗi ngày, rải đều từ giờ này tới giờ kia (giờ Hà Nội)
    "tiktok": True, "tt_per_day": 4,          # gửi bản nháp vào hộp thư TikTok (film_tiktok.py); TikTok chỉ cho 5 bản chờ mỗi 24 giờ
    "auto_look": True, "min_look": 65,        # AI xem khung hình trước khi tự đăng
    "kpi_growth": 20, "drama_max": 12,        # % tăng mục tiêu mỗi ngày; số kịch bản hài drama tối đa mỗi ngày
    "cm_on": True, "cm_auto": True, "cm_per_day": 80,   # Mai trả lời bình luận YouTube (film_comments.py)
    "cm_site": True, "cm_sync": True, "cm_sync_per_day": 20,   # bình luận trên xanh24.com/films, đưa lên YouTube (film_social.py)
    "kiosk": True, "kiosk_n": 3, "kiosk_gap": 5, "kiosk_min_views": 0,   # màn chờ kiosk: mấy phim luân phiên, cách nhau mấy phút
}
SCRIPT_ST = ("idea", "draft", "approved", "rendering", "rendered", "rejected", "failed")
VIDEO_ST = ("review", "published", "rejected", "hidden")
STALE = 100 * 60          # máy dựng giữ kịch bản quá lâu (chết giữa chừng) → cho máy khác nhận lại
MAX_TRIES = 3
LED_LEAD = 8              # giây dư cho màn LED tải phim và để mã QR đứng lại sau khi hết tập
MAX_MORE = 10             # mỗi ngày viết bù tối đa mấy kịch bản
IS_DRAMA = '%"genre": "drama"%'

FEATURES = [
    ("chi-duong", "Chỉ đường đi bộ, xe máy, ô tô trên bản đồ, mở bằng điện thoại hoặc màn hình kiosk"),
    ("an-uong", "Tìm quán ăn, quán cà phê gần chỗ khách đứng"),
    ("su-kien", "Gợi ý sự kiện, lịch chiếu phim, chỗ chơi cuối tuần ở Hà Nội"),
    ("thoi-tiet", "Xem thời tiết, chất lượng không khí trước khi ra ngoài"),
    ("toa-nha", "Lễ tân ảo ở màn hình trong toà nhà: tìm công ty, tầng, quầy, chỗ gửi xe"),
    ("quet-qr", "Quét mã QR ở kiosk để mang cuộc trò chuyện với Mai về điện thoại"),
    ("du-lich", "Tư vấn lịch trình du lịch, di tích, lễ hội"),
    ("mua-sam", "Tìm và so sánh món đồ định mua"),
    ("quang-cao", "Chủ quán tự đặt quảng cáo lên màn hình Xanh24 Go! gần cửa hàng"),
    ("khong", "Không nhắc tính năng nào, chỉ kể chuyện vui"),
]

WORLD = """Bạn là tổ biên kịch hài của Xanh24 (xanh24.com), viết cho kênh YouTube "X24 Comedy" và TikTok "Linh cá sấu". Khán giả: người trẻ ở Hà Nội và các thành phố Việt Nam.

NHÂN VẬT CỐ ĐỊNH
- L = Linh, biệt danh "Linh cá sấu": cô gái trẻ (nhân vật ảo), áo phông Xanh24 (xanh lá hoặc trắng), háu ăn, lanh mồm, hay tự rước hoạ. Biệt danh vì "đồ ăn vào tay Linh là không ai lấy lại được". Linh KHÔNG phải con cá sấu.
- M = Mai: trợ lý ảo 3D của Xanh24, đứng trong màn hình kiosk. Điềm tĩnh, lễ phép, thật thà tới mức gây cười. Mai là người "đỡ" câu, thỉnh thoảng cho Linh một cú chốt.
- N = một người thứ ba CHỈ CÓ GIỌNG (bà trà đá, anh xe ôm, mẹ Linh, sếp…), ghi rõ role.

GIỌNG HÀI
- Hài quan sát đời thường kiểu Mỹ: tình huống ai cũng gặp, mở bằng xung đột ngay câu đầu, đặt-đặt-lật, gọi lại miếng cũ ở câu cuối. Câu ngắn, như nói chuyện, dễ đọc thành tiếng.
- Mỗi tập phải khác hẳn tập khác về tình huống, cấu trúc và cú chốt. Cấm công thức lặp "Linh gặp rắc rối, Mai xuất hiện quảng cáo".
- Bốn lỗi hay mắc nhất của kênh, phải tránh: (1) câu cuối giải thích hộ khán giả hoặc than phiền, thay vì gọi lại đúng chi tiết đã gài ở đầu; (2) Mai nói một câu rồi biến mất, trong khi Mai phải có cú chốt thật thà ở nửa sau; (3) tên tập lộ trước cú lật; (4) kể lại chuyện hôm qua, thay vì để chuyện xảy ra ngay lúc này.
- Vai trò của Mai lộ ra qua hành động trong chuyện, không đọc quảng cáo. Nhắc xanh24.com nhiều nhất một lần.

LUẬT CỨNG
- Không chính trị, tôn giáo, sắc tộc, giới tính, ngoại hình, khuyết tật, tình dục, rượu bia, cờ bạc, bạo lực. Không chê vùng miền.
- Không nhắc tên người thật, nghệ sĩ, thương hiệu khác. Không lấy lại miếng hài, lời bài hát của người khác.
- Không hứa kiếm tiền, giảm giá, tặng quà. Không khuyên y tế, tài chính, pháp luật. Không bịa số liệu, địa chỉ, giá, sự kiện có thật.
- Mai chỉ làm được các việc sau, không bịa thêm: """ + "; ".join(f"{k} ({v})" for k, v in FEATURES if k != "khong") + "."

BANNED = re.compile(r"\b(đảng|chính phủ|thủ tướng|chủ tịch nước|biểu tình|cộng sản|tôn giáo|công giáo|hồi giáo|đồng tính|bê đê|sex|tình dục|khoả thân|"
                    r"ma tuý|ma túy|cờ bạc|cá độ|casino|bitcoin|tiền ảo|tự tử|giết|chữa khỏi|cam kết lợi nhuận|thu nhập thụ động|"
                    r"facebook|google|grab|shopee|lazada|tiki|chatgpt|siri|alexa|tedx?|đm|vãi|địt|đĩ)\b", re.I)
# mô tả đúng hình người xem thấy (ảnh gốc của Linh, tools/film/stage/linh), để lời thoại không nói về thứ không có trong khung hình
PLACES = {"san-khau": "Linh áo trắng trên sân khấu đèn màu, nói thẳng với khán giả", "pho-co": "Linh áo trắng giữa ánh đèn màu mờ phía sau: quán xá, phố xá, tụ tập bạn bè", "van-phong": "Linh áo xanh ở văn phòng Xanh24, đang nghe điện thoại: hợp chuyện gọi điện, công sở, gọi về nhà",
          "hanh-lang": "Linh áo xanh ở hành lang toà nhà, có cây xanh, ngoảnh lại nói chuyện: gặp người quen, buôn chuyện, hàng xóm, chung cư",
          "san-truong": "Linh áo xanh cầm máy tính bảng giữa sân trường: sinh viên, đi học, thi cử, ký túc xá, công nghệ", "bien": "Linh áo xanh ở bãi biển ban ngày: du lịch, nghỉ lễ, đi chơi", "hoang-hon": "bãi biển lúc chiều muộn, nắng vàng", "dem": "Linh áo trắng, đèn đêm phía sau"}
# Kiểu kể: giao lần lượt cho từng tập để cả ngày không ra một khuôn
FORMS = ["Độc thoại sân khấu: Linh kể một chuyện hôm qua, Mai chen đúng lúc", "Hỏi nhanh đáp gọn: Linh hỏi dồn, Mai trả lời một câu mỗi lần, câu sau vô lý hơn câu trước",
         "Hiểu lầm: hai người nói về hai chuyện khác nhau tới câu chốt mới lộ", "Đếm ngược hoặc danh sách ba điều, điều cuối lật ngược hai điều đầu",
         "Gọi điện: người thứ ba (N) ở đầu dây bên kia làm mọi chuyện rối thêm", "Linh thử thách Mai, Mai thắng theo cách không ai ngờ",
         "Bản tin giả nghiêm túc: Linh dẫn chương trình về một chuyện vặt trong đời", "Phiên toà: Linh tự bào chữa cho một tội rất nhỏ, Mai đưa bằng chứng",
         "Hướng dẫn từng bước, bước nào Linh cũng làm sai", "Nhật ký theo giờ: sáng, trưa, chiều, tối, mỗi mốc tệ hơn mốc trước",
         "Mai mở đầu trước, kể chuyện về Linh, Linh cãi lại", "Tranh luận: Linh và Mai chọn hai phe về một chuyện đời thường, cuối cùng đổi phe cho nhau",
         "Lộn ngược thời gian: mở bằng hậu quả, rồi lần về câu nói gây ra tất cả"]
# Hài drama: mâu thuẫn thật như phim, giải quyết bằng một cú lật buồn cười
DRAMA = ["Bí mật bị lộ: một tin nhắn hoặc hoá đơn làm cả nhóm nghi ngờ nhau, sự thật nhỏ tới mức buồn cười", "Đối đầu: hai bên đều có lý, càng cãi càng lộ là cùng một phe",
         "Bị phản bội: Linh tin một người, người đó giấu chuyện, hoá ra giấu vì lý do ngọt ngào và ngớ ngẩn", "Phút cuối: đồng hồ đếm ngược, mỗi câu một tin xấu hơn, cú lật ở giây cuối",
         "Đổi vai: người đang mắng phát hiện chính mình là thủ phạm", "Lời thú nhận: Linh dồn hết can đảm nói ra một chuyện, Mai đã biết từ đầu"]
REACT = {"", "c", "C", "V", "CV", "D"}


# ------------------------------------------------------------------ tiện ích
def enabled():
    return os.environ.get("XANH24_STUDIO", "").strip() == "1"


def init_studio(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        import film_comments
        import film_social
        for stmt in (SCHEMA + ";" + film_comments.SCHEMA + ";" + film_social.SCHEMA).split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        film_comments.secure(conn, ("film_comments",) + film_social.TABLES)
        conn.commit()
    finally:
        conn.close()
    log("  (Xưởng phim AI: bảng film_* sẵn sàng)")
    return True


def cfg():
    c = dict(DEFAULTS)
    c.update({k: v for k, v in (get_setting("film_studio", {}) or {}).items() if k in DEFAULTS})
    return c


def _jl(s, d):
    try:
        v = json.loads(s) if isinstance(s, str) else s
        return v if isinstance(v, type(d)) else d
    except Exception:
        return d


def _dj(o):
    return json.dumps(o, ensure_ascii=False)


def _s(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _int(v, lo, hi, d=0):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError, OverflowError):
        return d


def day_of(t=None):
    return datetime.fromtimestamp(t or time.time(), ICT).date().isoformat()


def meta(k, d=""):
    r = q("SELECT v FROM film_meta WHERE k=?", (k,), one=True)
    return r["v"] if r else d


def set_meta(k, v):
    ex("INSERT INTO film_meta(k,v,at) VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, at=excluded.at", (k, str(v), now()))


def _rowcount(sql, args):
    """UPDATE có điều kiện: trả số dòng đổi, dùng để hai máy không cùng nhận một việc."""
    from db import get_db
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.rowcount


def _lock(name, sec):
    t = now()
    ex("INSERT INTO film_meta(k,v,at) VALUES(?,'',0) ON CONFLICT(k) DO NOTHING", ("lock:" + name,))
    return _rowcount("UPDATE film_meta SET at=? WHERE k=? AND at<?", (t + sec, "lock:" + name, t)) == 1


def _unlock(name):
    ex("UPDATE film_meta SET at=0 WHERE k=?", ("lock:" + name,))


def _words(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP}


STOP = {"linh", "mai", "ca", "sau", "va", "cua", "la", "o", "di", "mot", "co", "khi", "cho", "thi", "ma", "tap", "voi", "nhung", "cac", "bi", "hoi"}


def similar(a, b):
    a, b = _words(a), _words(b)
    return len(a & b) / len(a | b) if a and b else 0.0


class NoClaude(RuntimeError):
    """Claude hết tiền hoặc lỗi, engine dự phòng viết hài kém hẳn (đo thật 26/12/2026): thà chờ còn hơn viết, chấm bằng bản nhẹ."""


def _ai(system, user, max_tokens, timeout=170, backup=False):
    import ai_usage
    import sb_mai
    if ai_spent() >= cfg()["ai_budget"]:
        raise RuntimeError("Đã dùng hết ngân sách AI biên kịch của tháng này (xem Cài đặt)")
    model = ai_usage.model_for("film", os.environ.get("STUDIO_AI_MODEL", "claude-sonnet-5-6"))
    j = sb_mai._claude({"_feature": "film_studio", "model": model, "max_tokens": max_tokens, "system": system,
                        "messages": [{"role": "user", "content": user}]}, timeout=timeout)
    if j.get("_fallback_from") and not backup:
        set_meta("ai_wait", now() + 1800)   # nửa giờ hỏi lại một lần
        raise NoClaude("Tài khoản Claude hết tiền hoặc đang lỗi, tổ biên kịch tạm nghỉ")
    set_meta("ai_wait", 0) if meta("ai_wait", "0") != "0" else None
    out = sb_mai._json_from("".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text"))
    if not isinstance(out, dict):
        raise ValueError("AI không trả về đúng định dạng")
    return out


def ai_spent():
    """USD AI biên kịch đã tiêu trong tháng (bảng ai_usage). Chưa bật thống kê chi phí thì trả 0."""
    import ai_usage
    if not ai_usage.enabled():
        return 0.0
    r = q("SELECT COALESCE(SUM(usd),0) s FROM ai_usage WHERE feature='film_studio' AND at>=?", (int(datetime.now(ICT).replace(day=1, hour=0, minute=0, second=0).timestamp()),), one=True)
    return float(r["s"] or 0)


MAX_LESSONS = 14          # bài học AI dùng cùng lúc; nhiều hơn thì đề bài loãng, bài cũ nhất nghỉ


def lessons_text(samples=False):
    """Phần ghép vào mọi đề bài: KPI đang thiếu, lời anh Giang dặn (luôn đủ), bài học AI mới nhất, và tập hay nhất để học nhịp."""
    import film_kpi
    own = q("SELECT text FROM film_lessons WHERE status='active' AND updated_by NOT IN ('AI','youtube') ORDER BY id DESC LIMIT 30")
    ai = q("SELECT text FROM film_lessons WHERE status='active' AND updated_by IN ('AI','youtube') ORDER BY id DESC LIMIT ?", (MAX_LESSONS,))
    out = film_kpi.directive()
    if own or ai:
        out += "\n\nBÀI HỌC RÚT RA TỪ CÁC TẬP TRƯỚC (bắt buộc áp dụng)\n" + "\n".join("- " + r["text"] for r in list(own) + list(ai))
    return out + (best_samples() if samples else "")


def best_samples(n=2):
    """Tập điểm cao nhất 14 ngày qua, làm mốc phải vượt."""
    rows = q("SELECT title, body, score FROM film_scripts WHERE status IN ('approved','rendering','rendered') AND flags='[]' AND format='short' AND score>=68 AND created_at>? ORDER BY score DESC, id DESC LIMIT ?", (now() - 14 * 86400, n))
    if not rows:
        return ""
    return "\n\nTẬP HAY NHẤT GẦN ĐÂY (học nhịp và cách gài, KHÔNG chép tình huống, câu chữ; tập mới phải hay hơn)\n" + "\n\n".join(
        f"{r['title']} ({r['score']} điểm)\n" + "\n".join(f"{x['who']}: {x['say']}" for x in _jl(r["body"], {}).get("lines") or []) for r in rows)


def bar(day):
    """Điểm phải đạt hôm nay: hơn trung bình ngày gần nhất một điểm, không dưới mức duyệt, không quá 78 (giám khảo hiếm khi cho cao hơn)."""
    c, k = cfg(), meta("bar:" + day)
    if not k:
        r = q("SELECT AVG(score) a FROM film_scripts WHERE day=(SELECT MAX(day) FROM film_scripts WHERE day<? AND status<>'idea') AND status NOT IN ('idea','rejected')", (day,), one=True)
        k = round(float(r["a"] or 0)) + 1
        set_meta("bar:" + day, k)
    return max(c["min_script"], min(78, _int(k, 0, 100)))


def _recent_titles(n=150):
    return [r["title"] + (": " + r["logline"] if r["logline"] else "") for r in
            q("SELECT title, logline FROM film_scripts WHERE status<>'idea' OR score>0 ORDER BY id DESC LIMIT ?", (n,))]


# ------------------------------------------------------------------ kiểm tra kịch bản
_NU = re.compile(r"^(mẹ|má|bà|cô|chị|dì|thím|mợ|vợ|nữ|bé gái|con gái|em gái|bạn gái|bạn thân|hoa hậu)\b|\b(cô gái|nữ|chị|mẹ|bà)\b", re.I)


def sex_of(x):
    """Giọng của nhân vật thứ ba: nam hay nu. AI ghi rõ thì theo, kịch bản cũ thì đoán theo vai."""
    if x.get("sex") in ("nam", "nu"):
        return x["sex"]
    return "nu" if _NU.search(unicodedata.normalize("NFC", re.split(r"\s+(?:của|với)\s+", str(x.get("role") or ""))[0])) else "nam"


def clean_body(d, fmt="short"):
    """Chuẩn hoá kịch bản AI/người viết về đúng khuôn máy dựng hiểu. Trả (body, cảnh báo)."""
    flags, lines = [], []
    place = d.get("place") if d.get("place") in PLACES else "san-khau"
    for x in (d.get("lines") if isinstance(d.get("lines"), list) else [])[:40]:
        if not isinstance(x, dict):
            continue
        who = str(x.get("who") or "").strip().upper()[:1]
        say = _s(x.get("say"), 260)
        if who not in ("L", "M", "N") or not say:
            continue
        ln = {"who": who, "say": say, "cap": _s(x.get("cap"), 260) or say, "react": x.get("react") if x.get("react") in REACT else ""}
        if x.get("place") in PLACES and x["place"] != place:
            ln["place"] = x["place"]
        if who == "N":
            ln["role"] = _s(x.get("role"), 30) or "Người lạ"
            ln["sex"] = sex_of(dict(x, role=ln["role"]))
        c = x.get("card")
        if isinstance(c, dict) and _s(c.get("title"), 40):
            ln["card"] = {"emoji": _s(c.get("emoji"), 8), "title": _s(c.get("title"), 40), "items": [_s(i, 34) for i in (c.get("items") if isinstance(c.get("items"), list) else [])[:3] if _s(i, 34)]}
        lines.append(ln)
    chars = sum(len(x["say"]) for x in lines)
    lo, hi = (260, 1000) if fmt == "short" else (800, 3200)
    if len(lines) < 5:
        flags.append("Quá ít lời thoại")
    if chars < lo:
        flags.append("Ngắn quá")
    if chars > hi:
        flags.append("Dài quá so với định dạng")
    if not {"L", "M"} <= {x["who"] for x in lines}:
        flags.append("Thiếu Linh hoặc Mai")
    text = " ".join([str(d.get("title") or ""), str(d.get("descr") or "")] + [x["say"] + " " + x["cap"] for x in lines]
                    + [" ".join([x["card"]["title"]] + x["card"]["items"]) for x in lines if "card" in x])
    bad = sorted({m.group(0).lower() for m in BANNED.finditer(unicodedata.normalize("NFC", text))})
    if bad:
        flags.append("Từ cần xem lại: " + ", ".join(bad))
    body = {"place": place, "lines": lines,
            "descr": str(d.get("descr") or "").strip()[:900],
            "tags": [_s(re.sub(r"[#,<>]", " ", str(t)), 40) for t in (d.get("tags") if isinstance(d.get("tags"), list) else [])[:8] if str(t).strip()]}
    if d.get("genre") == "drama":
        body["genre"] = "drama"
    if _s(d.get("trend"), 80):
        body["trend"] = _s(d.get("trend"), 80)
    return body, flags


JUDGE_BY = "Giám khảo AI"
SCRIPT_FMT = """Trả về DUY NHẤT một JSON:
{"title":"tên tập ≤60 ký tự, gây tò mò, có từ khoá người ta hay tìm (tên món, tên chỗ, tình huống), không giật tít sai","descr":"mô tả 2-3 câu cho YouTube, câu đầu nói rõ tập này về chuyện gì","tags":["6-8 từ khoá riêng của tập, không dấu #"],
"place":"bối cảnh chính, một mã trong: """ + "; ".join(f"{k} ({v})" for k, v in PLACES.items()) + """",
"lines":[{"who":"L|M|N","role":"chỉ với N","sex":"chỉ với N: nam|nu, đúng giới của vai; cùng một vai thì giữ nguyên cả tập","say":"lời để máy đọc: viết số, viết tắt thành chữ; xanh24.com viết là 'Xanh hai tư chấm com'","cap":"phụ đề, ngắt dòng bằng | mỗi đoạn ≤30 ký tự","react":"tiếng sau câu: '' không, c cười nhỏ, C cười to, V vỗ tay, CV cả hai, D tiếng dồn kịch tính (chỉ dùng cho hài drama, ngay sau câu gây sốc, tối đa 2 lần)","place":"chỉ ghi khi câu này chuyển sang bối cảnh khác","card":{"emoji":"một biểu tượng","title":"≤24 ký tự","items":["≤3 dòng ngắn"]}}]}
HÌNH: người xem thấy Linh (người thật) nói trước máy quay hoặc Mai trong màn hình, không thấy hành động nào khác. Vì vậy mọi miếng hài phải nằm trong LỜI và trong card; đừng viết chuyện phải nhìn thấy mới hiểu.
card là bảng minh hoạ hiện cạnh người nói (hoá đơn, tin nhắn, danh sách, biển báo), dùng 1-3 câu trong tập, chỗ nào hình làm câu vui hơn; bỏ khoá card ở các câu khác. Card không nhắc lại nguyên lời thoại."""


# ------------------------------------------------------------------ các bước hằng ngày
def step_ideas(day, have, target):
    n = min(20, target - have)
    c = cfg()
    recent = _recent_titles()
    now_t = datetime.now(ICT)
    import film_comments
    import film_kpi
    tr, dn = film_kpi.trends(day), film_kpi.drama_target(day)
    nd = max(1, round(n * dn / max(1, c["develop"]) * 1.4)) if dn else 0
    out = _ai(WORLD + lessons_text(),
              f"Hôm nay {now_t:%d/%m/%Y}. Nghĩ {n} ý tưởng tập phim ngắn MỚI cho hôm nay, trải đều nhiều chủ đề (đi lại, ăn uống, công sở, gia đình, "
              f"hàng xóm, thời tiết, mua sắm, hẹn hò trong sáng, du lịch, dịp lễ sắp tới…) và nhiều kiểu hài khác nhau.\n"
              f"Khoảng {round(n * c['linh'] / max(1, c['develop']))} ý cho channel \"linh\" (Linh là trung tâm, 20-35 giây, đăng cả TikTok), còn lại \"x24\".\n"
              f"" + ("Có 1-2 ý format \"long\" (sân khấu X24 Comedy 90-150 giây), còn lại \"short\" (30-50 giây)." if c["long"] else "Tất cả format \"short\" (30-50 giây).") + f"\n"
              + (f"Ít nhất {nd} ý genre \"drama\": hài drama, có mâu thuẫn căng như phim truyền hình rồi lật bằng một sự thật buồn cười. Còn lại \"hai\".\n" if nd else "")
              + ("Chuyện đang được quan tâm hôm nay, lấy cho khoảng một phần ba số ý, ghi đúng tên chủ đề vào khoá trend (ý khác để trống):\n" + "\n".join(f"- {x['topic']}: {x['angle']}" for x in tr) + "\n" if tr else "")
              + ("Khán giả bình luận xin xem (chỉ là gợi ý chủ đề, chọn 2-3 ý hợp với kênh):\n" + "\n".join("- " + x for x in film_comments.ideas()) + "\n" if film_comments.ideas(1) else "")
              + f"KHÔNG lặp hoặc na ná các tập đã có:\n" + "\n".join("- " + t[:140] for t in recent) +
              '\n\nTrả về DUY NHẤT JSON: {"ideas":[{"title":"","logline":"tình huống + cú lật, 1-2 câu","hook":"câu mở đầu trong 2 giây đầu","feature":"một trong: '
              + ", ".join(k for k, _ in FEATURES) + '","channel":"x24|linh","format":"short|long","genre":"hai|drama","trend":""}]}', 9000)
    olds = [(r["title"] + " " + r["logline"]) for r in q("SELECT title, logline FROM film_scripts ORDER BY id DESC LIMIT 600")]
    added = 0
    for it in (out.get("ideas") if isinstance(out.get("ideas"), list) else [])[:n + 5]:
        if not isinstance(it, dict):
            continue
        t, l = _s(it.get("title"), 90), _s(it.get("logline"), 400)
        if len(t) < 4 or len(l) < 15 or BANNED.search(t + " " + l) or any(similar(t + " " + l, o) > .55 for o in olds):
            continue
        olds.append(t + " " + l)
        ch = "linh" if it.get("channel") == "linh" else "x24"
        ex("INSERT INTO film_scripts(day,channel,format,title,logline,hook,feature,body,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,'idea',?,?)",
           (day, ch, "long" if it.get("format") == "long" and ch == "x24" else "short", t, l, _s(it.get("hook"), 200),
            it.get("feature") if it.get("feature") in dict(FEATURES) else "khong",
            _dj({**({"genre": "drama"} if it.get("genre") == "drama" else {}), **({"trend": _s(it.get("trend"), 80)} if tr and _s(it.get("trend"), 80) else {})}), now(), now()))
        added += 1
    return {"step": "ideas", "added": added}


def step_score(rows):
    out = _ai("Bạn là biên tập viên khó tính của một kênh hài triệu người xem ở Việt Nam. Bạn không viết ý tưởng, chỉ chấm. Đa số ý tưởng chỉ đáng 40-65 điểm. "
              "Chấm theo: buồn cười thật (40), hai giây đầu giữ được người xem (20), khác các ý còn lại (20), lộ vai trò trợ lý Mai một cách tự nhiên (10), "
              "an toàn thương hiệu và chính sách YouTube (10)." + lessons_text(),
              "Chấm từng ý:\n" + "\n".join(f"[{r['id']}] {r['title']}: {r['logline']} | Mở: {r['hook']}" for r in rows) +
              '\n\nTrả về DUY NHẤT JSON: {"scores":[{"id":số,"score":0-100,"note":"lý do ≤12 từ"}]}', 5000)
    got = {}
    for s in out.get("scores") if isinstance(out.get("scores"), list) else []:
        if isinstance(s, dict):
            got[_int(s.get("id"), 0, 1 << 40)] = (_int(s.get("score"), 1, 100, 1), _s(s.get("note"), 160))
    for r in rows:
        sc, nt = got.get(r["id"], (1, "Chưa chấm được"))
        ex("UPDATE film_scripts SET score=?, notes=?, updated_at=? WHERE id=?", (sc, nt, now(), r["id"]))
    return {"step": "score", "n": len(got)}


def _series_ctx(sid, ep):
    s = q("SELECT * FROM film_series WHERE id=?", (sid,), one=True)
    if not s:
        return ""
    arc = _jl(s["arc"], [])
    prev = q("SELECT ep_no,title,logline,body FROM film_scripts WHERE series_id=? AND ep_no<? AND status NOT IN ('rejected','idea') ORDER BY ep_no DESC LIMIT 3", (sid, ep))
    out = [f"Đây là tập {ep}/{len(arc)} của bộ phim \"{s['title']}\". Bối cảnh chung: {s['premise']}",
           "Dàn ý cả bộ:"] + [f"  Tập {i + 1}: {a.get('title')} — {a.get('plot')}" for i, a in enumerate(arc)]
    for p in reversed(prev):
        ls = _jl(p["body"], {}).get("lines") or []
        out.append(f"Tập {p['ep_no']} đã viết ({p['title']}), lời thoại: " + " / ".join(f"{x['who']}: {x['say']}" for x in ls)[:1400])
    out.append("Câu đầu nhắc lại tập trước thật ngắn để người mới vẫn hiểu. " + ("Câu cuối để ngỏ, khiến người xem muốn xem tập sau." if ep < len(arc) else "Đây là tập cuối: khép lại câu chuyện trọn vẹn."))
    return "\n".join(out)


def write_script(r, feedback="", by="Anh Giang (chủ kênh)"):
    """Viết trọn kịch bản → tổng biên tập AI sửa → giám khảo AI độc lập chấm. Viết lại theo giám khảo mà điểm không hơn thì giữ bản cũ."""
    old = _jl(r["body"], {})
    keep = {k: old[k] for k in ("genre", "trend", "news") if old.get(k)}
    import film_news
    news = keep.get("news") if keep.get("genre") == "tam" else None
    world = WORLD + (film_news.RULES if news else "") + lessons_text(samples=True)
    size = "90-150 giây, 16-26 câu thoại, tổng 1100-2200 ký tự lời đọc" if r["format"] == "long" else \
           ("20-35 giây, 6-10 câu thoại, tổng 300-520 ký tự lời đọc" if r["channel"] == "linh" else "30-50 giây, 8-13 câu thoại, tổng 420-760 ký tự lời đọc")
    ask = (f"Viết trọn kịch bản tập phim.\nTên tạm: {r['title']}\nÝ tưởng: {r['logline']}\nCâu mở: {r['hook']}\n"
           f"Tính năng Mai nên lộ ra tự nhiên: {dict(FEATURES).get(r['feature'], '') or 'không cần'}\nKênh: "
           + ("Linh cá sấu (YouTube và TikTok), Linh nói phần lớn, Mai chen 1-3 câu" if r["channel"] == "linh" else "X24 Comedy")
           + f"\nThời lượng: {size}.\n"
           + (_series_ctx(r["series_id"], r["ep_no"]) + "\n" if r["series_id"] else film_news.brief(news) if news else
              f"Thể loại: hài drama. Kiểu kể của tập này, bắt buộc theo: {DRAMA[r['id'] % len(DRAMA)]}\n" if keep.get("genre") else f"Kiểu kể của tập này, bắt buộc theo: {FORMS[r['id'] % len(FORMS)]}\n")
           + (f"Tập này bám chuyện đang được quan tâm: {keep['trend']}\n" if keep.get("trend") else "")
           + (f"{by} đã xem bản trước và yêu cầu sửa: {feedback}\nBản trước: {r['body'][:5000]}\n" if feedback else "") + "\n" + SCRIPT_FMT)
    d = _ai(world, ask, 7000)
    body, flags = clean_body(d, r["format"])
    if news:
        flags += film_news.verify(_s(d.get("title"), 90), body, news)
    # viết lại theo lời giám khảo thì bản này đã là bản biên tập, gọi thêm lượt nữa chỉ tốn tiền
    d2 = dict(d, score=0) if by == JUDGE_BY and not flags else _ai(world + "\n\nBây giờ bạn là tổng biên tập khó tính. Cắt câu thừa, làm cú chốt bất ngờ hơn, sửa câu khó đọc thành tiếng, bỏ chỗ giống quảng cáo, sửa mọi vi phạm luật cứng.",
             "Kịch bản nháp:\n" + _dj(dict(body, title=_s(d.get("title"), 90))) + ("\nLỗi máy phát hiện, phải sửa: " + "; ".join(flags) if flags else "")
             + f"\nThời lượng đích: {size}.\n\nViết bản cuối. " + SCRIPT_FMT + '\nThêm vào JSON hai khoá: "score": 0-100 (chấm bản cuối thật khắt khe, 80 trở lên là đáng đăng), "note": "điểm mạnh và điểm yếu, ≤30 từ".', 7000)
    b2, f2 = clean_body(d2, r["format"])
    if len(b2["lines"]) >= 5 and len(f2) <= len(flags):
        body, flags, d = b2, f2, dict(d, **{k: v for k, v in d2.items() if v})
    if news and body is b2:
        flags = flags + film_news.verify(_s(d2.get("title") or d.get("title"), 90), body, news)
    title, score, note = _s(d.get("title"), 90) or r["title"], _int(d2.get("score"), 1, 100, r["score"] or 1), _s(d2.get("note"), 300)
    body.update(keep)
    try:
        import film_kpi
        body["qc"], score = film_kpi.judge(title, body)
        note = body["qc"].pop("note")
    except Exception as e:  # giám khảo lỗi thì tạm dùng điểm của tổng biên tập, không bỏ phí kịch bản đã viết
        print(f"  (Xưởng phim: giám khảo {type(e).__name__}: {e})")
    if by == JUDGE_BY:
        body["fixed"] = 1
        if score <= (r["score"] or 0) or flags:
            ex("UPDATE film_scripts SET body=?, updated_at=? WHERE id=?", (_dj(dict(old, fixed=1)), now(), r["id"]))
            return r["title"]
    ex("UPDATE film_scripts SET title=?, body=?, flags=?, score=?, notes=?, status='draft', error='', updated_at=? WHERE id=?",
       (title, _dj(body), _dj(flags), score, note, now(), r["id"]))
    auto_approve()
    return title


def step_series(day, c):
    """Mỗi lúc một bộ phim đang chạy; viết đủ số tập của ngày. Trả None khi hôm nay đã đủ."""
    if c["series_eps"] <= 0:
        return None
    n = q("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND series_id IS NOT NULL", (day,), one=True)["n"]
    if n >= c["series_eps"]:
        return None
    for s in q("SELECT * FROM film_series WHERE status='active' ORDER BY id"):
        arc = _jl(s["arc"], [])
        last = q("SELECT COALESCE(MAX(ep_no),0) m FROM film_scripts WHERE series_id=?", (s["id"],), one=True)["m"]
        if last >= len(arc):
            ex("UPDATE film_series SET status='done', updated_at=? WHERE id=?", (now(), s["id"]))
            continue
        a = arc[last]
        ex("INSERT INTO film_scripts(day,channel,format,series_id,ep_no,title,logline,hook,feature,body,score,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,'idea',?,?)",
           (day, "x24", "short", s["id"], last + 1, _s(a.get("title"), 90) or f"Tập {last + 1}", _s(a.get("plot"), 400), "", a.get("feature") if a.get("feature") in dict(FEATURES) else "khong", _dj({"genre": "drama"} if a.get("genre") == "drama" else {}), 100, now(), now()))
        return {"step": "series_ep", "series": s["title"], "ep": last + 1}
    olds = [f"{r['title']}: {r['premise']}" for r in q("SELECT title, premise FROM film_series ORDER BY id DESC LIMIT 20")]
    out = _ai(WORLD + lessons_text(), "Nghĩ một BỘ PHIM HÀI DRAMA nhiều tập (bí mật, hiểu lầm, đối đầu, lật kèo như phim truyền hình, nhưng nguyên nhân luôn nhỏ và buồn cười) có cốt truyện xuyên suốt (8 tập, mỗi tập 30-50 giây), có mục tiêu lớn, vật cản tăng dần, nhân vật thay đổi, "
              "mỗi tập vẫn vui khi xem riêng. Không giống các bộ đã có:\n" + "\n".join("- " + o[:200] for o in olds) +
              '\n\nTrả về DUY NHẤT JSON: {"title":"tên bộ","premise":"bối cảnh 2-3 câu","episodes":[{"title":"","plot":"1-2 câu","feature":"mã tính năng hoặc khong"}]}', 4000)
    eps = [{"title": _s(e.get("title"), 90), "plot": _s(e.get("plot"), 400), "feature": e.get("feature"), "genre": "drama"} for e in
           (out.get("episodes") if isinstance(out.get("episodes"), list) else []) if isinstance(e, dict) and _s(e.get("plot"), 400)][:12]
    if len(eps) < 3 or not _s(out.get("title"), 90):
        raise ValueError("Dàn ý bộ phim chưa dùng được")
    ex("INSERT INTO film_series(title,premise,arc,status,created_at,updated_at) VALUES(?,?,?,'active',?,?)",
       (_s(out["title"], 90), _s(out.get("premise"), 700), _dj(eps), now(), now()))
    return {"step": "series_new", "title": out["title"]}


def pick_develop(day, c):
    """Ý tưởng kế tiếp cần viết trọn: tập của bộ phim trước, rồi điểm cao nhất, giữ đúng tỉ lệ kênh Linh / tập dài."""
    r = q("SELECT * FROM film_scripts WHERE day=? AND status='idea' AND series_id IS NOT NULL AND tries<? ORDER BY ep_no LIMIT 1", (day, MAX_TRIES), one=True)
    if r:
        return r
    import film_kpi
    import film_news
    r = q("SELECT * FROM film_scripts WHERE status='idea' AND body LIKE ? AND tries<? ORDER BY id LIMIT 1", (film_news.IS_TAM, MAX_TRIES), one=True) if c["news"] else None   # tin nóng viết trước
    if r:
        return r
    done = q("SELECT channel, format, status, score, body FROM film_scripts WHERE day=? AND status<>'idea' AND series_id IS NULL", (day,))
    # viết bù cho bản bị loại, dựng lỗi, hoặc đã viết lại mà vẫn dưới chuẩn (chỉ khi đang tự duyệt; duyệt tay thì chờ anh Giang)
    lost = sum(1 for x in done if x["status"] in ("rejected", "failed") or (c["auto_script"] and x["status"] == "draft" and x["score"] < c["min_script"] and '"fixed"' in x["body"]))
    if len(done) >= c["develop"] + min(lost, MAX_MORE):
        return None
    if len(done) >= c["develop"]:
        film_kpi.bump("push_more")
        return q("SELECT * FROM film_scripts WHERE day=? AND status='idea' AND series_id IS NULL AND score>0 AND tries<? ORDER BY score DESC, id LIMIT 1", (day, MAX_TRIES), one=True)
    linh = sum(1 for x in done if x["channel"] == "linh")
    long = sum(1 for x in done if x["format"] == "long")
    left = c["develop"] - len(done)
    base = "SELECT * FROM film_scripts WHERE day=? AND status='idea' AND series_id IS NULL AND score>0 AND tries<?"
    eps = q("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND series_id IS NOT NULL AND body LIKE ?", (day, IS_DRAMA), one=True)["n"]
    drama = film_kpi.drama_target(day) - eps - sum(1 for x in done if '"genre": "drama"' in x["body"])
    for cond, need, arg in ((" AND channel='linh'", c["linh"] - linh, ()), (" AND format='long'", c["long"] - long, ()), (" AND body LIKE ?", drama, (IS_DRAMA,))):
        if need >= left or (need > 0 and len(done) % 3 == 2):
            r = q(base + cond + " ORDER BY score DESC, id LIMIT 1", (day, MAX_TRIES, *arg), one=True)
            if r:
                return r
    cond = ("" if linh < c["linh"] else " AND channel<>'linh'") + ("" if long < c["long"] else " AND format<>'long'")
    if drama <= 0:   # đủ phần hài drama của hôm nay thì nhường chỗ cho thể loại khác, để số này tăng dần chứ không tràn
        r = q(base + cond + " AND body NOT LIKE ? ORDER BY score DESC, id LIMIT 1", (day, MAX_TRIES, IS_DRAMA), one=True)
        if r:
            return r
    return q(base + cond + " ORDER BY score DESC, id LIMIT 1", (day, MAX_TRIES), one=True)


def step_lessons(day):
    """Một lần mỗi ngày: so tập được xem nhiều / ít, các bản bị anh Giang loại kèm lý do → bài học cho các ngày sau."""
    vids = q("SELECT v.*, s.logline, s.hook, s.feature FROM film_videos v LEFT JOIN film_scripts s ON s.id=v.script_id WHERE v.status='published' AND v.published_at<? "
             "ORDER BY v.published_at DESC LIMIT 60", (now() - 2 * 86400,))
    rej = q("SELECT title, logline, feedback FROM film_scripts WHERE feedback<>'' ORDER BY updated_at DESC LIMIT 25")
    rejv = q("SELECT title, feedback FROM film_videos WHERE feedback<>'' ORDER BY updated_at DESC LIMIT 25")
    yd = day_of(time.time() - 86400)
    seen = q("SELECT title, score, notes FROM film_scripts WHERE day=? AND status<>'idea' AND notes<>'' ORDER BY score DESC LIMIT 40", (yd,))
    look = [(v["title"], (_jl(v["files"], {}).get("qc") or {}).get("note")) for v in q("SELECT title, files FROM film_videos WHERE created_at>? ORDER BY id DESC LIMIT 60", (now() - 86400,))]
    look = [x for x in look if x[1]][:15]
    if len(vids) + len(rej) + len(rejv) + len(seen) < 3:
        return {"step": "lessons", "skip": "chưa đủ dữ liệu"}
    def line(v):
        days = max(1, (now() - v["published_at"]) / 86400)
        n = (v["views"] or 0) + (v["yt_views"] or 0)
        k = (_jl(v["files"], {}).get("qc") or {}).get("keep")
        return n / days, (f"[xem trung bình {k}% video] " if k else "") + f"{v['title']} ({v['dur']:.0f} giây): {n} lượt xem sau {days:.0f} ngày, {v['yt_likes'] or 0} thích. {v['logline'] or ''} Mở: {v['hook'] or ''}"
    ls = [x[1] for x in sorted((line(v) for v in vids), key=lambda x: -x[0])]
    act = q("SELECT id, text, updated_by FROM film_lessons WHERE status='active' ORDER BY id")
    days = q("SELECT day, AVG(score) a FROM film_scripts WHERE day<>'' AND day<? AND status<>'idea' GROUP BY day ORDER BY day DESC LIMIT 7", (day,))
    out = _ai("Bạn là trưởng nhóm biên kịch của kênh hài, mỗi sáng họp rút kinh nghiệm để hôm nay viết hay hơn hôm qua. Lỗi mà giám khảo nhắc lại từ hai kịch bản trở lên là bằng chứng đủ để rút bài học. "
              "Số lượt xem còn ít thì đừng suy diễn từ lượt xem.",
              "Điểm trung bình các ngày gần đây: " + ", ".join(f"{r['day'][5:]}: {float(r['a'] or 0):.0f}" for r in days) +
              "\n\nTập đã đăng, xếp theo lượt xem mỗi ngày giảm dần:\n" + "\n".join("- " + x for x in ls) +
              "\n\nBị anh Giang loại hoặc yêu cầu sửa:\n" + "\n".join(f"- {r['title']}: {r['feedback']}" for r in list(rej) + list(rejv)) +
              "\n\nGiám khảo AI nhận xét kịch bản hôm qua (điểm cao tới thấp):\n" + "\n".join(f"- {r['score']} điểm, {r['title']}: {r['notes']}" for r in seen) +
              "\n\nLỗi hình nhìn thấy trong video hôm qua:\n" + "\n".join(f"- {a}: {b}" for a, b in look) +
              "\n\nBài học đang dùng:\n" + "\n".join(f"[{r['id']}] {r['text']}" + ("" if r["updated_by"] in ("AI", "youtube") else " (anh Giang dặn, không được bỏ)") for r in act) +
              '\n\nGom các lỗi lặp lại, chọn 2 đến 4 lỗi kéo điểm xuống nhiều nhất và biến mỗi lỗi thành một quy tắc viết làm theo được ngay, kèm ví dụ ngắn nếu cần. Bài đang dùng mà lỗi vẫn lặp lại thì viết lại cho cụ thể hơn và ghi số bài cũ vào "drop". '
              'Trả về DUY NHẤT JSON: {"lessons":[{"text":"quy tắc, ≤40 từ","why":"bằng chứng: lỗi này gặp ở mấy kịch bản, ≤25 từ"}],"drop":[số]}', 4000)
    st, n, texts = "active" if cfg()["auto_lessons"] else "proposed", 0, [r["text"] for r in act]
    drop = {_int(x, 0, 1 << 40) for x in (out.get("drop") if isinstance(out.get("drop"), list) else [])}
    for x in (out.get("lessons") if isinstance(out.get("lessons"), list) else [])[:4]:
        t = _s(x.get("text"), 400) if isinstance(x, dict) else ""
        if len(t) > 10 and not any(similar(t, a) > .6 for a in texts):
            ex("INSERT INTO film_lessons(day,text,why,status,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,'AI')", (day, t, _s(x.get("why"), 300), st, now(), now()))
            texts.append(t)
            n += 1
    if n and st == "active":   # chỉ bài của AI mới được thay; lời anh Giang dặn thì giữ mãi
        old = [r["id"] for r in q("SELECT id FROM film_lessons WHERE status='active' AND updated_by='AI' ORDER BY id DESC")]
        for i in set(old[MAX_LESSONS:]) | (drop & set(old)):
            ex("UPDATE film_lessons SET status='off', updated_at=? WHERE id=?", (now(), i))
    return {"step": "lessons", "added": n}


def auto_approve():
    c = cfg()
    if c["auto_script"]:   # đạt mốc của ngày thì duyệt; dưới mốc thì viết lại một lần đã, xong mới lấy theo mức duyệt tối thiểu
        for r in q("SELECT id FROM film_scripts WHERE status='draft' AND score>=? AND flags='[]' AND feedback='' AND (score>=? OR body LIKE ? OR day<?)", (c["min_script"], bar(day_of()), '%"fixed"%', day_of())):
            ex("UPDATE film_scripts SET status='approved', tries=0, decided_by='tự động', updated_at=? WHERE id=? AND status='draft'", (now(), r["id"]))
    if c["auto_video"]:
        for r in q("SELECT v.id, v.files, v.created_at FROM film_videos v JOIN film_scripts s ON s.id=v.script_id WHERE v.status='review' AND v.feedback='' AND (s.score>=? OR s.decided_by NOT IN ('','tự động')) AND s.flags='[]'", (c["min_video"],)):
            f = _jl(r["files"], {})
            if c["auto_look"] and f.get("sheet"):   # chờ AI xem hình; quá 6 giờ chưa xem được thì đăng theo điểm kịch bản
                lk = (f.get("qc") or {}).get("look")
                if lk is None and now() - r["created_at"] < 6 * 3600:
                    continue
                if lk is not None and lk < c["min_look"]:
                    if not f["qc"].get("held"):
                        import film_kpi
                        f["qc"]["held"] = 1
                        ex("UPDATE film_videos SET files=? WHERE id=?", (_dj(f), r["id"]))
                        film_kpi.bump("look_hold")
                    continue
            publish(r["id"], "tự động")


def publish(vid, actor):
    ex("UPDATE film_videos SET status='published', published_at=CASE WHEN published_at>0 THEN published_at ELSE ? END, decided_by=?, updated_at=? WHERE id=?", (now(), actor, now(), vid))


def write_step():
    """Một việc của tổ biên kịch. Trả dict mô tả, hoặc None nếu hôm nay đã xong."""
    c, day = cfg(), day_of()
    if ai_spent() >= c["ai_budget"]:  # hết tiền tháng này: nghỉ, không tính là lỗi và không trừ lượt thử của ý tưởng
        return None
    if _int(meta("ai_wait", "0"), 0, 1 << 40) > now():   # Claude đang hết tiền: chờ, không viết bằng engine dự phòng
        return None
    if meta("ai_wait", "0") != "0":   # hỏi thử một câu rất ngắn trước, để lượt hỏng không trừ vào số lần thử của ý tưởng
        _ai("Trả lời đúng một dòng JSON.", 'Trả về {"ok":1}', 30, 40)
    if meta("lessons_day") != day:
        k = _int(meta("lessons_try:" + day, "0"), 0, 99) + 1
        set_meta("lessons_try:" + day, k)
        if k >= 3:   # ba lần không rút được bài nào thì thôi, không chặn việc viết
            set_meta("lessons_day", day)
        d = step_lessons(day)
        if d.get("added") or d.get("skip"):
            set_meta("lessons_day", day)
        return d
    if meta("trend_day") != day:
        import film_kpi
        set_meta("trend_day", day)
        return film_kpi.step_trend(day)
    import film_news
    k = film_news.due(day, c)
    if k:
        return film_news.step(day, k)
    s = step_series(day, c)
    if s:
        return s
    n = q("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND series_id IS NULL", (day,), one=True)["n"]
    rounds = _int(meta("ideas_rounds:" + day, "0"), 0, 99)
    if n < c["ideas"] and rounds < c["ideas"] // 20 + 3:  # có trần số lượt: AI cứ lặp ý thì dừng, không gọi mãi
        set_meta("ideas_rounds:" + day, rounds + 1)
        return step_ideas(day, n, c["ideas"])
    rows = q("SELECT id,title,logline,hook FROM film_scripts WHERE day=? AND status='idea' AND score=0 ORDER BY id LIMIT 40", (day,))
    if rows:
        return step_score(rows)
    if c["auto_script"]:   # dưới chuẩn thì trả về viết lại đúng một lần theo lời giám khảo
        r = q("SELECT * FROM film_scripts WHERE day=? AND status='draft' AND feedback='' AND score<? AND body NOT LIKE ? ORDER BY score DESC LIMIT 1", (day, bar(day), '%"fixed"%'), one=True)
        if r:
            import film_kpi
            ex("UPDATE film_scripts SET body=? WHERE id=?", (_dj(dict(_jl(r["body"], {}), fixed=1)), r["id"]))
            film_kpi.bump("push_fix")
            return {"step": "fix", "title": write_script(r, r["notes"] or "Cú chốt chưa đủ bất ngờ", JUDGE_BY)}
    r = pick_develop(day, c)
    if r:
        ex("UPDATE film_scripts SET tries=tries+1 WHERE id=?", (r["id"],))
        return {"step": "write", "title": write_script(r)}
    return None


def progress():
    c, day = cfg(), day_of()
    one = lambda sql, a=(): q(sql, a, one=True)["n"]
    return {"day": day, "ideas": one("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND series_id IS NULL", (day,)), "ideas_target": c["ideas"],
            "scored": one("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND series_id IS NULL AND score>0", (day,)),
            "written": one("SELECT COUNT(*) n FROM film_scripts WHERE day=? AND status<>'idea'", (day,)), "written_target": c["develop"] + c["series_eps"],
            "last": _jl(meta("last_step", "{}"), {}), "worker_at": _int(meta("worker_at", "0"), 0, 1 << 40)}


def tick():
    import film_youtube
    out, t0 = [], time.time()
    auto_approve()
    try:
        y = film_youtube.step()
        if y:
            out.append(y)
    except Exception as e:
        print(f"  (Xưởng phim: YouTube {type(e).__name__}: {e})")
        out.append({"step": "youtube", "error": str(e)[:200]})
    try:
        import film_tiktok
        y = film_tiktok.step()
        if y:
            out.append(y)
    except Exception as e:
        print(f"  (Xưởng phim: TikTok {type(e).__name__}: {e})")
        out.append({"step": "tiktok", "error": str(e)[:200]})
    import film_kpi
    try:
        w = film_kpi.step_look()
        if w:
            out.append(w)
    except Exception as e:
        print(f"  (Xưởng phim: xem hình {type(e).__name__}: {e})")
        out.append({"step": "look", "error": str(e)[:200]})
    if cfg()["on"]:
        try:
            for i in range(6):   # đúng nhịp: một việc mỗi lượt; trễ KPI: làm liền tới khi gần hết giờ của máy chủ
                w = write_step()
                if not w:
                    break
                out.append(w)
                if i:
                    film_kpi.bump("push_steps")
                if time.time() - t0 > 90 or not film_kpi.behind():
                    break
        except Exception as e:
            print(f"  (Xưởng phim: biên kịch {type(e).__name__}: {e})")
            out.append({"step": "write", "error": str(e)[:200]})
    kick_render()
    if out:
        set_meta("last_step", _dj(dict(out[-1], at=now())))
    try:
        film_kpi.refresh()
    except Exception as e:
        print(f"  (Xưởng phim: KPI {type(e).__name__}: {e})")
    return out


# ------------------------------------------------------------------ cron + máy dựng phim
@studio.route("/api/public/studio/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Sai mã"), 403
    if not enabled():
        return jsonify(ok=True, enabled=False)
    if not _lock("tick", 420):
        return jsonify(ok=True, busy=True)
    try:
        return jsonify(ok=True, done=tick())
    finally:
        _unlock("tick")


def worker_ok():
    from cron_auth import _clean, cron_ok
    want = _clean(os.environ.get("STUDIO_WORKER_KEY"))
    got = _clean(request.headers.get("Authorization"))
    return bool(want and got and hmac.compare_digest(want.encode(), got.encode())) or cron_ok()


def _worker(fn):
    def w(*a, **k):
        if not worker_ok():
            return jsonify(error="Sai mã"), 403
        if not enabled():
            return jsonify(error="Chưa bật XANH24_STUDIO"), 409
        return fn(*a, **k)
    w.__name__ = fn.__name__
    return w


STAGE = 4   # bản dựng mới nhất: 2 = tiếng cười thật (24/12/2026), 3 = Linh dựng từ ảnh gốc, 4 = môi, nụ cười tự nhiên và thêm bối cảnh (27/12/2026). Khớp sound.VERSION của máy dựng; 0 = dựng lại hỏng, giữ bản cũ
OLD_STAGE = f"(yt_id='' AND yt_state='' AND script_id IS NOT NULL AND files LIKE '%\"v\"%' AND files NOT LIKE '%\"sv\": {STAGE}%' AND files NOT LIKE '%\"sv\": 0%')"
WAITING = "status='approved' OR (status='rendering' AND claimed_at<?)"


def kick_render():
    """Có kịch bản đã duyệt thì gọi máy dựng ngay. Lịch hẹn giờ của GitHub có hôm bỏ nhiều tiếng liền (24/12/2026), nên không chỉ trông vào nó.
    Cần GITHUB_RENDER_TOKEN: fine-grained token, chỉ kho mã này, quyền Actions: Read and write. Chưa có thì vẫn chạy theo lịch cũ."""
    tok = (os.environ.get("GITHUB_RENDER_TOKEN") or "").strip()
    if not tok or now() - _int(meta("kick_at", "0"), 0, 1 << 40) < 600 or not q("SELECT id FROM film_scripts WHERE " + WAITING + " LIMIT 1", (now() - STALE,), one=True):
        return False
    set_meta("kick_at", now())
    repo = (os.environ.get("VERCEL_GIT_REPO_OWNER") or "giangcasc-xanh24") + "/" + (os.environ.get("VERCEL_GIT_REPO_SLUG") or "Smart--Mapsforlife")
    try:
        _github(f"https://api.github.com/repos/{repo}/actions/workflows/film-render.yml/dispatches", tok)
        set_meta("kick_err", "")
        return True
    except Exception as e:   # chỉ ghi mã lỗi, không ghi khoá
        set_meta("kick_err", f"{type(e).__name__} {getattr(e, 'code', '')}".strip())
        return False


def _github(url, tok):
    import urllib.request
    h = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "xanh24-studio"}
    urllib.request.urlopen(urllib.request.Request(url, b'{"ref":"main"}', h, method="POST"), timeout=8).read()


@studio.route("/api/public/studio/worker/count", methods=["POST"])
@_worker
def worker_count():
    """Máy dựng hỏi trước khi cài công cụ: hết việc thì tắt ngay, đỡ tốn giờ máy."""
    set_meta("worker_at", now())
    return jsonify(n=q("SELECT COUNT(*) n FROM film_scripts WHERE " + WAITING, (now() - STALE,), one=True)["n"] + len(redo_list()))


def redo_list():
    """Tập dựng bằng sân khấu cũ mà chưa lên YouTube: dựng lại rồi mới đăng. Hỏng 3 lần thì giữ bản cũ."""
    return [v for v in q("SELECT * FROM film_videos WHERE " + OLD_STAGE + " AND status IN ('published','review') ORDER BY id")
            if now() - _int(_jl(v["files"], {}).get("redo_at"), 0, 1 << 40) > STALE]


def _job(r, **more):
    import film_news
    b = _jl(r["body"], {})
    s = q("SELECT title FROM film_series WHERE id=?", (r["series_id"],), one=True) if r["series_id"] else None
    nw = b.get("news") if b.get("genre") == "tam" else None
    lines = [dict(x, sex=sex_of(x)) if x.get("who") == "N" else x for x in b.get("lines") or []]
    return {"show": film_news.SHOW if nw else "", "id": r["id"], "title": r["title"], "channel": r["channel"], "format": r["format"], "series": s["title"] if s else "", "ep": r["ep_no"] or 0,
            "place": b.get("place") or "san-khau", "lines": film_news.dress(lines, nw) if nw else lines, **more}


def _redo_done(d):
    v = q("SELECT * FROM film_videos WHERE id=? AND " + OLD_STAGE, (_int(d["redo"], 0, 1 << 40),), one=True)
    if not v:
        return jsonify(ok=True)
    old, new = _jl(v["files"], {}), clean_files(d.get("files"))
    if d.get("error") or not new.get("v"):
        if _int(old.get("redo_n"), 0, 99) >= MAX_TRIES:
            old["sv"] = 0
    else:
        old.update(new, sv=_int(d.get("sv"), 1, 99, 1))
        old.pop("redo_n", None)
        if v["status"] == "review":
            old["qc"] = {k: x for k, x in (old.get("qc") or {}).items() if k not in ("look", "look_tries", "held", "brand", "note")}   # hình mới thì AI đạo diễn hình xem lại
    ex("UPDATE film_videos SET files=?, dur=?, updated_at=? WHERE id=? AND yt_id=''", (_dj(old), float(d.get("dur") or 0) or v["dur"], now(), v["id"]))
    return jsonify(ok=True)


@studio.route("/api/public/studio/worker/next", methods=["POST"])
@_worker
def worker_next():
    import film_news
    set_meta("worker_at", now())
    ex("UPDATE film_scripts SET status='failed', error='Dựng quá số lần cho phép' WHERE status='rendering' AND claimed_at<? AND tries>=?", (now() - STALE, MAX_TRIES))
    for r in q("SELECT * FROM film_scripts WHERE " + WAITING + " ORDER BY CASE WHEN body LIKE ? THEN 0 WHEN series_id IS NULL THEN 2 ELSE 1 END, score DESC, id LIMIT 5", (now() - STALE, film_news.IS_TAM)):
        if _rowcount("UPDATE film_scripts SET status='rendering', claimed_at=?, tries=tries+1 WHERE id=? AND status=? AND claimed_at=?", (now(), r["id"], r["status"], r["claimed_at"])) == 1:
            return jsonify(job=_job(r))
    for v in redo_list():
        r, f = q("SELECT * FROM film_scripts WHERE id=?", (v["script_id"],), one=True), _jl(v["files"], {})
        f.update(redo_at=now(), redo_n=_int(f.get("redo_n"), 0, 99) + 1, **({} if r else {"sv": 0}))
        if _rowcount("UPDATE film_videos SET files=? WHERE id=? AND files=?", (_dj(f), v["id"], v["files"])) == 1 and r:
            return jsonify(job=_job(r, redo=v["id"]))
    return jsonify(job=None)


@studio.route("/api/public/studio/worker/ticket", methods=["POST"])
@_worker
def worker_ticket():
    from media import direct_upload_ticket
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(direct_upload_ticket(str(d.get("filename") or ""), d.get("size")))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except RuntimeError as e:
        return jsonify(error=str(e)), 503


MEDIA = re.compile(r"^/(media|uploads)/[\w/.-]+$")


def clean_files(f):
    return {k: f[k] for k in ("v", "h", "poster", "sheet") if isinstance(f, dict) and isinstance(f.get(k), str) and MEDIA.match(f[k]) and ".." not in f[k]}


@studio.route("/api/public/studio/worker/done", methods=["POST"])
@_worker
def worker_done():
    d = request.get_json(silent=True) or {}
    if d.get("redo"):
        return _redo_done(d)
    r = q("SELECT * FROM film_scripts WHERE id=?", (_int(d.get("id"), 0, 1 << 40),), one=True)
    if not r:
        return jsonify(error="Không có kịch bản"), 404
    if d.get("error"):
        import film_kpi
        film_kpi.bump("render_fail")
        ex("UPDATE film_scripts SET status=?, error=?, updated_at=? WHERE id=? AND status='rendering'",
           ("failed" if r["tries"] >= MAX_TRIES else "approved", _s(d["error"], 500), now(), r["id"]))
        return jsonify(ok=True)
    files = clean_files(d.get("files"))
    if not files.get("v"):
        return jsonify(error="Thiếu video dọc"), 400
    files["sv"] = _int(d.get("sv"), 1, 99, 1)
    if _rowcount("UPDATE film_scripts SET status='rendered', error='', updated_at=? WHERE id=? AND status='rendering'", (now(), r["id"])) != 1:
        return jsonify(error="Kịch bản không còn ở bước dựng"), 409
    b = _jl(r["body"], {})
    if isinstance(d.get("qc"), dict):
        files["qc"] = {k: round(float(v), 1) for k, v in d["qc"].items() if k in ("lufs", "black", "silence") and isinstance(v, (int, float))}
    vid = ex("INSERT INTO film_videos(script_id,series_id,ep_no,channel,title,descr,tags,files,dur,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,'review',?,?)",
             (r["id"], r["series_id"], r["ep_no"], r["channel"], r["title"], b.get("descr") or r["logline"], _dj(b.get("tags") or []), _dj(files), float(d.get("dur") or 0), now(), now()))
    auto_approve()
    _notify(r["title"])
    return jsonify(ok=True, video=vid)


def _notify(title):
    """Email "có video chờ duyệt", tối đa một thư mỗi 20 giờ, tới danh sách email của báo cáo KPI."""
    try:
        import mai_kpi
        emails = mai_kpi.cfg()["emails"]
        n = q("SELECT COUNT(*) n FROM film_videos WHERE status='review'", one=True)["n"]
        if not emails or not n or not _lock("mail", 20 * 3600):
            return
        import go_mail
        for to in emails:
            go_mail.deliver(to, f"[Xanh24] {n} video đang chờ anh duyệt", f"Xưởng phim vừa dựng xong \"{title}\". Hiện có {n} video chờ duyệt.\n\nXem và duyệt: {go_mail.public_url().rstrip('/')}/admin/#/film/video")
    except Exception as e:
        print(f"  (Xưởng phim: email {type(e).__name__}: {e})")


# ------------------------------------------------------------------ trang phim ngắn + kiosk
def _live_yt(v):
    return v["yt_id"] if v["yt_id"] and (v["yt_at"] or 0) <= now() else ""


def _pub(v, series):
    f = _jl(v["files"], {})
    return {"id": v["id"], "title": v["title"], "descr": v["descr"], "v": f.get("v") or "", "h": f.get("h") or "", "poster": f.get("poster") or "", "dur": round(v["dur"] or 0),
            "yt": _live_yt(v), "views": (v["views"] or 0) + (v["yt_views"] or 0), "likes": v["yt_likes"] or 0, "series": series.get(v["series_id"], ""), "series_id": v["series_id"], "ep": v["ep_no"] or 0, "channel": v["channel"]}


def _series_names():
    return {r["id"]: r["title"] for r in q("SELECT id,title FROM film_series")}


@studio.route("/api/public/films")
def films_public():
    if not enabled():
        return jsonify(items=[], series=[])
    n, off = _int(request.args.get("limit"), 1, 40, 20), _int(request.args.get("offset"), 0, 100000, 0)
    sid, first = _int(request.args.get("series"), 0, 1 << 40), _int(request.args.get("v"), 0, 1 << 40)
    names = _series_names()
    mix = request.args.get("mix") == "1" and not sid      # trang Films: đề xuất riêng cho từng người, không lưu đệm chung
    ids = lambda k: [int(x) for x in (request.args.get(k) or "").split(".")[:200] if x.isdigit() and len(x) < 12]
    show = "tam" if request.args.get("show") == "tam" else ""
    import film_social
    left = False
    if mix:
        rows, left = film_social.recommend(film_social._who(), n, have=ids("have") + ([first] if first else []), seen=ids("seen"), fin=ids("fin"), show=show)
    elif sid:
        rows = q("SELECT * FROM film_videos WHERE status='published' AND series_id=? ORDER BY ep_no, id LIMIT ? OFFSET ?", (sid, n, off))
    else:
        rows = q("SELECT * FROM film_videos WHERE status='published' ORDER BY " + ("views+yt_views DESC, " if request.args.get("sort") == "top" else "") + "published_at DESC, id DESC LIMIT ? OFFSET ?", (n, off))
    items = [_pub(v, names) for v in rows]
    if first and not off and not (mix and first in ids("have")):
        v = q("SELECT * FROM film_videos WHERE id=? AND status='published'", (first,), one=True)
        if v:
            items = [_pub(v, names)] + [x for x in items if x["id"] != first]
    n_ = film_social.counts([x["id"] for x in items])
    for x in items:
        x["cms"] = n_[x["id"]][1]
        x["likes"] += n_[x["id"]][0]
        x["src"] = []
    if items:       # tập "Tám chuyện xã hội" dẫn về bài báo gốc
        for r in q("SELECT v.id, s.body FROM film_videos v JOIN film_scripts s ON s.id=v.script_id WHERE s.body LIKE ? AND v.id IN (" + ",".join("?" * len(items)) + ")", ('%"genre": "tam"%', *[x["id"] for x in items])):
            next(x for x in items if x["id"] == r["id"])["src"] = (_jl(r["body"], {}).get("news") or {}).get("src") or []
    used = {r["series_id"] for r in q("SELECT DISTINCT series_id FROM film_videos WHERE status='published' AND series_id IS NOT NULL")}
    res = jsonify(items=items, series=[{"id": k, "title": t} for k, t in names.items() if k in used], more=left if mix else len(rows) == n,
                  tam=bool(q("SELECT 1 x FROM film_videos v JOIN film_scripts s ON s.id=v.script_id WHERE v.status='published' AND s.body LIKE ? LIMIT 1", ('%"genre": "tam"%',), one=True)),
                  cm=cfg()["cm_site"], channel=meta("yt_channel_id"))
    res.headers["Cache-Control"] = "private, no-store" if mix else "public, max-age=60"
    return res


@studio.route("/api/public/films/<int:vid>/view", methods=["POST"])
def film_view(vid):
    """Đếm lượt xem trên xanh24.com. Chống bấm lặp bằng cookie (một người một tập / 6 giờ); đây là số tham khảo để xếp hạng, không phải số tính tiền."""
    if not enabled():
        return jsonify(ok=False)
    seen = [x for x in (request.cookies.get("x24f") or "").split(".") if x.isdigit()][-40:]
    if str(vid) not in seen:
        ex("UPDATE film_videos SET views=views+1 WHERE id=? AND status='published'", (vid,))
    res = jsonify(ok=True)
    res.set_cookie("x24f", ".".join((seen + [str(vid)])[-40:]), max_age=6 * 3600, samesite="Lax", secure=request.is_secure, httponly=True)
    return res


def kiosk_items():
    """Phim cho màn chờ kiosk, chiếu trọn tập: tập ghim tay trước, rồi tập nhiều người xem nhất 60 ngày qua."""
    if not enabled():
        return []
    try:
        c = cfg()
        if not c["kiosk"]:
            return []
        rows = q("SELECT * FROM film_videos WHERE status='published' AND kiosk<>'off' AND (kiosk='on' OR (published_at>? AND views+yt_views>=?)) "
                 "ORDER BY CASE WHEN kiosk='on' THEN 0 ELSE 1 END, views+yt_views DESC, published_at DESC LIMIT 20", (now() - 60 * 86400, c["kiosk_min_views"]))
        import go_qr
        base = (os.environ.get("XANH24_PUBLIC_URL") or "https://www.xanh24.com").rstrip("/")
        out = []
        for v in rows:
            f = _jl(v["files"], {})
            if not (f.get("v") or f.get("h")):
                continue
            out.append({"id": v["id"], "title": v["title"], "descr": _s(v["descr"], 150), "dur": round(v["dur"] or 0), "v": f.get("v") or f["h"], "h": f.get("h") or "",
                        "poster": f.get("poster") or "", "qr": go_qr.encode(f"{base}/films?v={v['id']}")})
        return out[:c["kiosk_n"]]
    except Exception as e:
        print(f"  (Xưởng phim: kiosk {type(e).__name__}: {e})")
        return []


def kiosk_gap():
    """Số phút giữa hai lần chiếu phim trên màn chờ."""
    return cfg()["kiosk_gap"]


def led_item(base):
    """Mục phim trong danh sách phát của màn LED (app phát danh sách, không mở trang kiosk): một trang tự phát trọn tập kèm mã QR.
    Mỗi lúc chỉ một tập để phim không dồn liền nhau, đổi tập theo giờ. id 0 không phải quảng cáo nên không tính lượt phát."""
    items = [x for x in kiosk_items() if x["dur"]]
    if not items:
        return None
    x = items[now() // (kiosk_gap() * 60) % len(items)]
    return {"id": 0, "kind": "url", "title": "X24 Comedy: " + x["title"], "url": f"{base}/films/man-hinh?v={x['id']}", "html": "",
            "duration_sec": min(x["dur"] + LED_LEAD, 600), "start_at": None, "end_at": None, "priority": 0, "campaign_id": None, "offline": False, "sound": False, "rev": f"film{x['id']}"}


@studio.route("/films/man-hinh")
def films_screen():
    """Trang chiếu một tập trên màn LED, mở từ led_item."""
    vid = _int(request.args.get("v"), 0, 1 << 40)
    x = next((x for x in kiosk_items() if x["id"] == vid), None)
    if not x:
        return "Không có phim này", 404
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "phim", "man-hinh.html"), encoding="utf-8") as fh:
        html = fh.read().replace("/*FILM*/null", _dj(x).replace("<", "\\u003c"))
    res = Response(html, mimetype="text/html")
    res.headers["Cache-Control"] = "no-cache"
    res.headers["X-Robots-Tag"] = "noindex"
    return res


@studio.route("/api/public/films/kiosk")
def films_kiosk():
    res = jsonify(items=kiosk_items(), gap=kiosk_gap())
    res.headers["Cache-Control"] = "public, max-age=300"
    return res


@studio.route("/films")
@studio.route("/phim-ngan")
@studio.route("/phim-ngan/")
def films_page():
    if enabled() and ("youtu" in (request.referrer or "") or request.args.get("utm_source") == "youtube"):
        try:
            import film_kpi
            film_kpi.bump("yt_visit")
        except Exception as e:
            print(f"  (KPI phim: {type(e).__name__}: {e})")
    res = send_from_directory(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "phim"), "index.html", conditional=False)
    res.headers["Cache-Control"] = "no-cache"
    return res


# ------------------------------------------------------------------ quản trị
def _off():
    return jsonify(enabled=False)


def _script_pub(r, names, full=False):
    d = {k: r[k] for k in ("id", "day", "channel", "format", "series_id", "ep_no", "title", "logline", "hook", "feature", "score", "notes", "status", "feedback", "error", "updated_at", "decided_by")}
    b = _jl(r["body"], {})
    d.update({k: b.get(k) or "" for k in ("genre", "trend")}, qc=b.get("qc") or {}, src=(b.get("news") or {}).get("src") or [])
    d["flags"], d["series"] = _jl(r["flags"], []), names.get(r["series_id"], "")
    if full:
        d["body"] = _jl(r["body"], {})
    return d


def _video_pub(v, names):
    d = {k: v[k] for k in ("id", "script_id", "series_id", "ep_no", "channel", "title", "descr", "dur", "status", "feedback", "kiosk", "yt_id", "yt_at", "yt_state", "yt_error",
                           "tiktok_url", "views", "yt_views", "yt_likes", "published_at", "created_at", "decided_by")}
    d.update(files=_jl(v["files"], {}), tags=_jl(v["tags"], []), series=names.get(v["series_id"], ""))
    return d


@studio.route("/api/admin/studio")
@require("users.manage")
def admin_overview():
    if not enabled():
        return _off()
    import film_tiktok
    import film_youtube
    cnt = lambda t: {r["status"]: r["n"] for r in q(f"SELECT status, COUNT(*) n FROM {t} GROUP BY status")}
    return jsonify(enabled=True, cfg=cfg(), progress=progress(), scripts=cnt("film_scripts"), videos=cnt("film_videos"), features=FEATURES, spent=round(ai_spent(), 2), places=PLACES,
                   youtube=film_youtube.status(), tiktok=film_tiktok.status(), worker_key=bool(os.environ.get("STUDIO_WORKER_KEY") or os.environ.get("CRON_SECRET")),
                   kick=bool(os.environ.get("GITHUB_RENDER_TOKEN")), kick_err=meta("kick_err", ""),
                   lessons_pending=q("SELECT COUNT(*) n FROM film_lessons WHERE status='proposed'", one=True)["n"])


@studio.route("/api/admin/studio/cfg", methods=["PUT"])
@require("users.manage")
def admin_cfg():
    d, c = request.get_json(silent=True) or {}, cfg()
    lim = {"tt_per_day": (1, 5), "cm_per_day": (0, 120), "cm_sync_per_day": (0, 60), "min_look": (40, 100), "kpi_growth": (0, 100), "drama_max": (0, 40), "ai_budget": (0, 5000), "news": (0, 12), "yt_per_day": (1, 90), "yt_from": (0, 22), "yt_to": (1, 23), "ideas": (0, 200), "develop": (0, 100), "linh": (0, 100), "long": (0, 20), "series_eps": (0, 14), "min_script": (50, 100), "min_video": (50, 100), "kiosk_n": (0, 8), "kiosk_gap": (1, 120), "kiosk_min_views": (0, 10 ** 9)}
    for k in DEFAULTS:
        if k not in d:
            continue
        if isinstance(DEFAULTS[k], bool):
            c[k] = bool(d[k])
        elif k in lim:
            c[k] = _int(d[k], *lim[k], DEFAULTS[k])
    c["yt_to"] = max(c["yt_to"], c["yt_from"] + 1)
    set_setting("film_studio", c)
    audit("studio.cfg", "settings", "film_studio", _dj(c))
    auto_approve()
    return jsonify(ok=True, cfg=c)


@studio.route("/api/admin/studio/run", methods=["POST"])
@require("users.manage")
def admin_run():
    """Nút "Viết tiếp ngay": chạy một việc, trang quản trị gọi lặp lại tới khi hết."""
    if not enabled():
        return _off()
    if not _lock("tick", 420):
        return jsonify(ok=True, busy=True)
    try:
        w = write_step()
        if w:
            set_meta("last_step", _dj(dict(w, at=now())))
        return jsonify(ok=True, done=w, progress=progress())
    except Exception as e:
        return jsonify(error=f"AI chưa viết được: {e}"), 502
    finally:
        _unlock("tick")


@studio.route("/api/admin/studio/scripts")
@require("users.manage")
def admin_scripts():
    if not enabled():
        return _off()
    st, names = request.args.get("status") or "draft", _series_names()
    st = st if st in SCRIPT_ST else "draft"
    rows = q("SELECT * FROM film_scripts WHERE status=? ORDER BY " + ("day DESC, score DESC, id DESC" if st in ("idea", "draft") else "updated_at DESC, id DESC") + " LIMIT 150", (st,))
    return jsonify(enabled=True, items=[_script_pub(r, names, st != "idea") for r in rows])


@studio.route("/api/admin/studio/scripts/<int:sid>", methods=["PUT"])
@require("users.manage")
def admin_script_set(sid):
    r = q("SELECT * FROM film_scripts WHERE id=?", (sid,), one=True)
    if not r:
        return jsonify(error="Không có kịch bản"), 404
    d = request.get_json(silent=True) or {}
    act, who = d.get("action"), g.user["username"]
    if act == "save":
        if r["status"] not in ("draft", "approved", "failed", "rejected"):
            return jsonify(error="Kịch bản đang dựng hoặc đã dựng, không sửa được"), 409
        old = _jl(r["body"], {})
        body, flags = clean_body(dict(old, **{k: d[k] for k in ("lines", "place", "descr", "tags") if k in d}), r["format"])
        body.update({k: old[k] for k in ("qc", "fixed") if k in old})
        ex("UPDATE film_scripts SET title=?, body=?, flags=?, updated_at=? WHERE id=?", (_s(d.get("title"), 90) or r["title"], _dj(body), _dj(flags), now(), sid))
    elif act == "approve":
        if r["status"] not in ("draft", "failed", "rejected") or not _jl(r["body"], {}).get("lines"):
            return jsonify(error="Kịch bản chưa viết xong hoặc đã duyệt rồi"), 409
        ex("UPDATE film_scripts SET status='approved', tries=0, claimed_at=0, error='', decided_by=?, updated_at=? WHERE id=?", (who, now(), sid))
        kick_render()
    elif act == "reject":
        if r["status"] in ("rendering", "rendered"):
            return jsonify(error="Kịch bản đang dựng hoặc đã dựng"), 409
        ex("UPDATE film_scripts SET status='rejected', feedback=?, decided_by=?, updated_at=? WHERE id=?", (_s(d.get("feedback"), 600), who, now(), sid))
    elif act in ("develop", "rewrite"):
        fb = _s(d.get("feedback"), 600)
        if r["status"] not in ("idea", "draft", "failed", "rejected"):
            return jsonify(error="Kịch bản đang dựng hoặc đã dựng"), 409
        if act == "rewrite" and not fb:
            return jsonify(error="Anh ghi giúp muốn sửa gì"), 400
        if fb:
            ex("UPDATE film_scripts SET feedback=? WHERE id=?", (fb, sid))
        try:
            write_script(dict(r), fb)
        except Exception as e:
            return jsonify(error=f"AI chưa viết được: {e}"), 502
    else:
        return jsonify(error="Thao tác không hợp lệ"), 400
    audit("studio.script." + act, "film_scripts", str(sid), r["title"])
    return jsonify(ok=True, item=_script_pub(q("SELECT * FROM film_scripts WHERE id=?", (sid,), one=True), _series_names(), True))


@studio.route("/api/admin/studio/scripts/bulk", methods=["POST"])
@require("users.manage")
def admin_scripts_bulk():
    """Duyệt một lượt các kịch bản đã chọn (bỏ qua kịch bản có cảnh báo)."""
    ids = [_int(x, 0, 1 << 40) for x in ((request.get_json(silent=True) or {}).get("ids") or [])[:150]]
    n = sum(_rowcount("UPDATE film_scripts SET status='approved', tries=0, claimed_at=0, decided_by=?, updated_at=? WHERE id=? AND status='draft' AND flags='[]'",
                      (g.user["username"], now(), i)) for i in ids)
    kick_render()
    audit("studio.script.bulk", "film_scripts", ",".join(map(str, ids))[:200], str(n))
    return jsonify(ok=True, approved=n)


@studio.route("/api/admin/studio/videos")
@require("users.manage")
def admin_videos():
    if not enabled():
        return _off()
    st, names = request.args.get("status") or "review", _series_names()
    st = st if st in VIDEO_ST else "review"
    return jsonify(enabled=True, items=[_video_pub(v, names) for v in q("SELECT * FROM film_videos WHERE status=? ORDER BY published_at DESC, id DESC LIMIT 200", (st,))])


@studio.route("/api/admin/studio/videos", methods=["POST"])
@require("users.manage")
def admin_video_add():
    """Thêm video có sẵn (đã tải lên kho) vào mục phim ngắn, vẫn qua bước duyệt."""
    if not enabled():
        return jsonify(error="Chưa bật XANH24_STUDIO"), 409
    d = request.get_json(silent=True) or {}
    files, title = clean_files(d.get("files") or {}), _s(d.get("title"), 90)
    if not title or not (files.get("v") or files.get("h")):
        return jsonify(error="Cần tên và tệp video"), 400
    vid = ex("INSERT INTO film_videos(channel,title,descr,files,dur,status,created_at,updated_at) VALUES('x24',?,?,?,?,'review',?,?)",
             (title, str(d.get("descr") or "")[:900], _dj(files), float(d.get("dur") or 0), now(), now()))
    audit("studio.video.add", "film_videos", str(vid), title)
    return jsonify(ok=True, id=vid)


@studio.route("/api/admin/studio/videos/<int:vid>", methods=["PUT"])
@require("users.manage")
def admin_video_set(vid):
    v = q("SELECT * FROM film_videos WHERE id=?", (vid,), one=True)
    if not v:
        return jsonify(error="Không có video"), 404
    d = request.get_json(silent=True) or {}
    act, who = d.get("action"), g.user["username"]
    if act == "approve":
        publish(vid, who)
    elif act == "reject":
        if v["status"] == "published":
            return jsonify(error="Video đang công khai: hãy ẩn trước"), 409
        ex("UPDATE film_videos SET status='rejected', feedback=?, decided_by=?, updated_at=? WHERE id=?", (_s(d.get("feedback"), 600), who, now(), vid))
    elif act == "hide":
        ex("UPDATE film_videos SET status='hidden', updated_at=? WHERE id=?", (now(), vid))
    elif act == "yt_retry":
        if v["yt_id"]:
            return jsonify(error="Video đã có trên YouTube"), 409
        ex("UPDATE film_videos SET yt_state='', yt_error='' WHERE id=?", (vid,))
    elif act == "save":
        kiosk = d.get("kiosk", v["kiosk"])
        tt = _s(d.get("tiktok_url", v["tiktok_url"]), 300)
        yt = _s(d.get("yt", v["yt_id"]), 200)
        m = re.search(r"(?:shorts/|v=|youtu\.be/|embed/)([\w-]{11})", yt) or re.fullmatch(r"([\w-]{11})", yt)
        if tt and not re.match(r"https://([\w-]+\.)?tiktok\.com/", tt):
            return jsonify(error="Link TikTok không đúng"), 400
        if yt and not m:
            return jsonify(error="Link YouTube không đúng"), 400
        ytid = m.group(1) if m else ""
        ex("UPDATE film_videos SET title=?, descr=?, kiosk=?, tiktok_url=?, yt_id=?, yt_at=CASE WHEN yt_id=? THEN yt_at ELSE 0 END, updated_at=? WHERE id=?",
           (_s(d.get("title"), 90) or v["title"], str(d.get("descr", v["descr"]))[:900], kiosk if kiosk in ("auto", "on", "off") else "auto", tt, ytid, ytid, now(), vid))
    else:
        return jsonify(error="Thao tác không hợp lệ"), 400
    audit("studio.video." + act, "film_videos", str(vid), v["title"])
    return jsonify(ok=True, item=_video_pub(q("SELECT * FROM film_videos WHERE id=?", (vid,), one=True), _series_names()))


@studio.route("/api/admin/studio/series")
@require("users.manage")
def admin_series():
    if not enabled():
        return _off()
    out = []
    for s in q("SELECT * FROM film_series ORDER BY id DESC"):
        eps = {r["ep_no"]: r for r in q("SELECT id,ep_no,title,status FROM film_scripts WHERE series_id=? ORDER BY id", (s["id"],))}
        out.append({"id": s["id"], "title": s["title"], "premise": s["premise"], "status": s["status"],
                    "arc": [dict(a, script=dict(eps[i + 1]) if i + 1 in eps else None) for i, a in enumerate(_jl(s["arc"], []))]})
    return jsonify(enabled=True, items=out)


@studio.route("/api/admin/studio/series/<int:sid>", methods=["PUT"])
@require("users.manage")
def admin_series_set(sid):
    d = request.get_json(silent=True) or {}
    if d.get("status") not in ("active", "paused", "done"):
        return jsonify(error="Trạng thái không hợp lệ"), 400
    ex("UPDATE film_series SET status=?, updated_at=? WHERE id=?", (d["status"], now(), sid))
    audit("studio.series", "film_series", str(sid), d["status"])
    return jsonify(ok=True)


@studio.route("/api/admin/studio/lessons", methods=["GET", "POST"])
@require("users.manage")
def admin_lessons():
    if not enabled():
        return _off()
    if request.method == "POST":
        t = _s((request.get_json(silent=True) or {}).get("text"), 400)
        if len(t) < 8:
            return jsonify(error="Bài học ngắn quá"), 400
        ex("INSERT INTO film_lessons(day,text,why,status,created_at,updated_at,updated_by) VALUES(?,?,'Anh Giang dặn','active',?,?,?)", (day_of(), t, now(), now(), g.user["username"]))
        audit("studio.lesson.add", "film_lessons", "", t[:200])
    return jsonify(enabled=True, items=[dict(r) for r in q("SELECT * FROM film_lessons WHERE status<>'off' ORDER BY CASE WHEN status='proposed' THEN 0 ELSE 1 END, id DESC LIMIT 100")])


@studio.route("/api/admin/studio/lessons/<int:lid>", methods=["PUT"])
@require("users.manage")
def admin_lesson_set(lid):
    st = (request.get_json(silent=True) or {}).get("status")
    if st not in ("active", "off"):
        return jsonify(error="Trạng thái không hợp lệ"), 400
    ex("UPDATE film_lessons SET status=?, updated_at=?, updated_by=? WHERE id=?", (st, now(), g.user["username"], lid))
    audit("studio.lesson", "film_lessons", str(lid), st)
    return jsonify(ok=True)
