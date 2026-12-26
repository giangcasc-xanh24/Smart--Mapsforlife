"""Xưởng game AI Xanh24 (Giang 26/12/2026): mỗi ngày 50 kịch bản game → chấm điểm kỹ → chọn 5 → AI lập trình 5 ván đầu → máy chơi thử → Game test.
Anh Giang duyệt thì game được làm sâu tới 50 ván, máy chơi lại từ đầu, rồi anh bấm Ra mắt là có trong mục Games (tab Tiện ích).

Mỗi lần cron chạy làm MỘT việc: bài học → nghĩ ý tưởng (10 kịch bản/lượt) → giám khảo chấm 8 mặt → vòng chung kết chọn 5 → lập trình / sửa lỗi / soi hình / làm sâu.
Game nào cũng chạy trên khung chung web/games/kit.js và kho hình 3D web/games/art, nên nhẹ, cùng phong cách, và game không tự gọi mạng hay tự trừ Xu được.
Máy chơi thử (tools/games/worker.js trên GitHub Actions) để bot chơi hết các ván: có lỗi, kẹt hoặc thua thì trả về cho AI sửa, tối đa MAX_FIX lần.

Phần người chơi (trang Games, lưu tiến độ, trừ Xu, giới hạn giờ chơi): server/game_play.py. KPI: server/game_kpi.py.
Bảng game_* chỉ tạo khi XANH24_GAMES=1 (SQL: server/migrations_main/0030_games.sql).
"""
import hmac
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import IS_PG, connect, ex, get_setting, now, q, set_setting

gstudio = Blueprint("game_studio", __name__)
ICT = timezone(timedelta(hours=7))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web", "games")

SCHEMA = """
CREATE TABLE IF NOT EXISTS game_scripts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL,
  pitch TEXT DEFAULT '',
  mech TEXT DEFAULT '',
  aud TEXT DEFAULT '',
  body TEXT DEFAULT '{}',
  scores TEXT DEFAULT '{}',
  score REAL DEFAULT 0,
  notes TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'idea',
  by_who TEXT DEFAULT 'AI',
  created_at INTEGER, updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS game_scripts_d ON game_scripts(day, status);
CREATE TABLE IF NOT EXISTS games(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  script_id INTEGER,
  slug TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  how TEXT DEFAULT '',
  aud TEXT DEFAULT '',
  code TEXT DEFAULT '',
  good TEXT DEFAULT '',
  levels INTEGER DEFAULT 5,
  status TEXT NOT NULL DEFAULT 'build',
  tries INTEGER DEFAULT 0,
  claimed_at INTEGER DEFAULT 0,
  qc TEXT DEFAULT '{}',
  shots TEXT DEFAULT '{}',
  prices TEXT DEFAULT '{}',
  feedback TEXT DEFAULT '',
  error TEXT DEFAULT '',
  built_at INTEGER DEFAULT 0, deep_at INTEGER DEFAULT 0, live_at INTEGER DEFAULT 0,
  created_at INTEGER, updated_at INTEGER, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS games_s ON games(status, updated_at);
CREATE TABLE IF NOT EXISTS game_plays(
  game_id INTEGER NOT NULL,
  who TEXT NOT NULL,
  day TEXT NOT NULL,
  sec INTEGER DEFAULT 0,
  begins INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, loses INTEGER DEFAULT 0,
  at INTEGER DEFAULT 0,
  PRIMARY KEY(game_id, who, day)
);
CREATE INDEX IF NOT EXISTS game_plays_d ON game_plays(day, who);
CREATE TABLE IF NOT EXISTS game_saves(
  account_id INTEGER NOT NULL,
  game_id INTEGER NOT NULL,
  data TEXT DEFAULT '{}',
  at INTEGER DEFAULT 0,
  PRIMARY KEY(account_id, game_id)
);
CREATE TABLE IF NOT EXISTS game_lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT DEFAULT '',
  text TEXT NOT NULL,
  why TEXT DEFAULT '',
  kpi TEXT DEFAULT '',
  base REAL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active',
  created_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS game_meta(k TEXT PRIMARY KEY, v TEXT DEFAULT '', at INTEGER DEFAULT 0)
"""
TABLES = ("game_scripts", "games", "game_plays", "game_saves", "game_lessons", "game_meta")

DEEP_LV = 50          # số ván sau khi anh Giang duyệt, "giai đoạn đầu" theo lời anh dặn 26/12/2026
GROW_LV = 20          # số ván thêm mỗi tuần
CAP_LV = 300          # không thêm nữa sau mốc này
GROW_DAYS = 7

DEFAULTS = {
    "on": True,           # AI chạy hằng ngày
    "ideas": 50,          # kịch bản mỗi ngày
    "pick": 5,            # số game chọn làm mỗi ngày
    "per_week": 3,        # số game hoàn thiện mỗi tuần
    "ai_budget": 90,      # USD/tháng tối đa cho xưởng game, tách khỏi Mai và xưởng phim
    "min_look": 72,       # điểm hình tối thiểu để vào Game test; chuẩn từng ngày còn cao hơn, xem look_bar()
    "min_smooth": 70,     # điểm mượt tối thiểu, đo trên máy yếu giả lập
    "xu_on": True,        # game đã ra mắt được bán vật phẩm bằng Xu
    "xu_cap": 500, "xu_cap_u18": 100,         # trần Xu một người tiêu trong game mỗi ngày
    "growth": 100,        # % mục tiêu tốt hơn hôm trước
    "floor": 50,          # % tối thiểu phải tốt hơn hôm trước (anh Giang 26/12/2026), siết riêng cho đồ hoạ và độ mượt
}
LIMITS = {"ideas": (10, 100), "pick": (0, 10), "per_week": (1, 14), "ai_budget": (0, 5000), "min_look": (40, 95), "min_smooth": (0, 95), "floor": (0, 100), "xu_cap": (0, 20000), "xu_cap_u18": (0, 2000), "growth": (10, 100)}

# Tám mặt chấm điểm theo đúng yêu cầu của anh Giang và trọng số
CRIT = [("idea", "Ý tưởng", 15, "mới, dễ hiểu trong 5 giây, gần đời sống người Việt"), ("grow", "Hướng phát triển", 5, "mở rộng được tới hàng chục ván, sự kiện, vật phẩm mới"),
        ("logic", "Logic", 10, "luật chặt, ván nào cũng có lời giải, không cầu may"), ("diff", "Độ khó", 10, "ván 1 ai cũng qua, khó dần đều, thua là muốn thử lại"),
        ("art", "Đồ hoạ", 20, "lên hình đẹp với kho đồ 3D bóng tròn sẵn có, mỗi màn có điểm nhấn"), ("light", "Nhẹ, mượt", 10, "chạy mượt trên điện thoại rẻ tiền, ít vật thể, tải nhanh"),
        ("hook", "Cuốn hút, chơi lâu", 20, "vòng chơi 1 đến 3 phút, luôn còn một mục tiêu gần, muốn chơi thêm ván nữa"), ("xu", "Muốn tiêu Xu", 10, "có lúc vật phẩm thật sự giúp ích, người chơi thấy đáng tiền; không ép, không may rủi")]
CK = [c[0] for c in CRIT]

AUD = {"van-phong": "Giới văn phòng, chơi 2 đến 3 phút lúc nghỉ trưa hoặc chờ họp", "the-thao": "Dân tập thể thao, chạy bộ, tập gym, đạp xe", "cong-vien": "Người hay ra công viên, đi dạo, dắt chó, đưa con đi chơi",
       "nguoi-gia": "Người cao tuổi: chữ to, nút to, không vội, ký ức quen thuộc", "nguoi-tre": "Người trẻ nhiều thời gian rảnh, thích thử thách và khoe thành tích"}
MECH = {"xep-bo": "xếp, gom bộ giống nhau", "go-duong": "gỡ rối, mở đường", "chay-ne": "chạy và né", "co-dan-gian": "cờ, trò dân gian theo lượt", "phuc-vu": "phục vụ khách theo đơn, quản lý thời gian",
        "ghep-tranh": "ghép, xoay mảnh", "noi-diem": "nối điểm, vẽ một nét", "nem-ngam": "ngắm, ném, căn lực", "xep-thap": "xếp chồng giữ thăng bằng", "nhip-dieu": "chạm theo nhịp", "tri-nho": "lật thẻ, nhớ vị trí",
        "tim-do": "tìm đồ vật, tìm điểm khác", "phan-loai": "phân loại nhanh", "ghep-so": "ghép số, tính nhẩm", "ghep-chu": "ghép chữ, đố chữ tiếng Việt", "trong-cham": "trồng, chăm, thu hoạch", "hung-do": "hứng, đỡ đồ rơi",
        "do-nuoc": "rót, chia màu", "day-hop": "đẩy hộp, sokoban", "ban-bong": "bắn bóng, phá bóng", "thoat-me-cung": "mê cung", "gop-doi": "gộp hai thành một, nâng cấp"}

BANNED = re.compile(r"\b(đảng|chính phủ|thủ tướng|chủ tịch nước|biểu tình|tôn giáo|sex|tình dục|khoả thân|ma tuý|ma túy|cờ bạc|cá độ|cá cược|casino|xóc đĩa|tài xỉu|bầu cua|lô đề|xổ số|poker|slot|baccarat|bài lá|tiến lên|"
                    r"rương|gacha|quay thưởng|vòng quay|giết|bắn người|súng|máu|rượu|bia|thuốc lá|bitcoin|đổi thưởng|rút tiền|facebook|google|grab|shopee|tiktok|pokemon|mario|angry birds|candy crush|đm|vãi|địt)\b", re.I)
# Mã game chỉ được gọi khung X24Kit; mọi cửa ra ngoài đều bị chặn ở đây, thêm một lớp nữa ở CSP của khung cách ly
BAD_CODE = re.compile(r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|eval|Function|Worker|SharedWorker|localStorage|sessionStorage|indexedDB|cookie|postMessage|opener|parent|top\.|location|navigator|innerHTML|outerHTML|"
                      r"insertAdjacentHTML|document|window|globalThis|self|constructor|__proto__|import|require|getImageData|toDataURL|setInterval|alert|confirm|prompt)\b")
MAX_CODE, MAX_FIX, STALE, WORK_TRIES = 48000, 5, 40 * 60, 3
# Vật phẩm dùng một lần, và trang bị (từ 40 Xu) mua một lần dùng mãi
PRICE = {"don-nha": {"bua": 15, "tron": 10, "gio": 10, "tiep": 20, "dong_ho": 60, "den_ke": 40}, "go-ket": {"cau": 15, "goi": 10, "tim": 10, "tiep": 20, "bo_dam": 60, "dong_ho_ga": 40, "ghi_tau": 50},
         "chay-bo": {"khien": 15, "nam": 10, "nuoc": 10, "tiep": 20, "giay_bay": 60, "ao_giap": 80, "tui_nam": 50}, "o-an-quan": {"goi": 10, "lui": 10, "so_tay": 50, "nghi_lai": 60}, "tra-da": {"mat": 10, "nhanh": 15, "tiep": 20}}


# ------------------------------------------------------------------ tiện ích
def enabled():
    return os.environ.get("XANH24_GAMES", "").strip() == "1"


def add_col(conn, table, col, typ):
    if IS_PG:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {typ}")
    elif col not in {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")


def init_games(log=print):
    if not enabled():
        return False
    import film_comments
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        for col, typ in (("kpi", "TEXT DEFAULT ''"), ("base", "REAL DEFAULT 0")):       # bảng tạo trước 26/12/2026 chưa có hai cột này
            add_col(conn, "game_lessons", col, typ)
        film_comments.secure(conn, TABLES)
        conn.commit()
    finally:
        conn.close()
    log("  (Xưởng game AI: bảng game_* sẵn sàng)")
    return True


def seed(log=print):
    """Ngày đầu: 50 kịch bản và 5 game làm tay để anh Giang có cái duyệt ngay. Chỉ nạp một lần."""
    if not enabled():
        return 0
    with open(os.path.join(ROOT, "server", "game_seed.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    if meta("seed") or q("SELECT 1 x FROM game_scripts LIMIT 1", one=True):
        renew_hand(d, log)
        return 0
    set_meta("seed", 1)
    set_meta("hand_rev", d["rev"])
    day, t = day_of(), now()
    for x in d["scripts"]:
        s = dict(zip(CK, x["s"]))
        sid = ex("INSERT INTO game_scripts(day,title,pitch,mech,aud,body,scores,score,notes,status,by_who,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,'Claude',?,?)",
                 (day, x["title"], x["pitch"], x["mech"], x["aud"], _dj({k: x.get(k) or "" for k in ("loop", "grow", "xu")}), _dj(s), total(s), x.get("note") or "", "picked" if x.get("slug") else "scored", t, t))
        if x.get("slug"):
            gm = d["games"][x["slug"]]
            ex("INSERT INTO games(script_id,slug,title,how,aud,levels,status,qc,shots,prices,built_at,created_at,updated_at) VALUES(?,?,?,?,?,5,'test',?,?,?,?,?,?)",
               (sid, x["slug"], x["title"], gm["how"], x["aud"], _dj(gm["qc"]), _dj(hand_shots(x["slug"], d["renew"].get(x["slug"], 0))), _dj(PRICE[x["slug"]]), t, t, t))
    for k in ("lessons_day", "final_day"):
        set_meta(k, day)
    log(f"  (Xưởng game: nạp {len(d['scripts'])} kịch bản, {len(d['games'])} game của ngày đầu)")
    return len(d["scripts"])


def hand_shots(slug, rev=0):
    """Ảnh chụp trong repo; bản làm lại mang tên mới (…-r2-v1) để trình duyệt không hiện ảnh cũ đã lưu."""
    return {k: f"/games/anh/{slug}-{f'r{rev}-' if rev else ''}{k}.webp" for k in ("home", "v1", "v3", "v5")}


def renew_hand(d, log=print):
    """Game làm tay vừa được làm lại trong repo: đưa bản mới lên đúng một lần, bỏ bản AI sửa dở. Game anh Giang đã duyệt thì máy chơi lại đủ 50 ván, game chờ duyệt thì về lại Game test.
    Không đụng tới game đang mở cho khách, đã ẩn, đã loại, hay bản AI đang làm sâu sau khi anh Giang duyệt.
    Trừ game nằm trong "swap": anh Giang duyệt kèm lời dặn và bản trong repo đã làm đúng lời dặn đó, nên thay luôn bản AI và chơi lại đủ 50 ván."""
    had = _int(meta("hand_rev"), 0, 9999)
    if had >= d["rev"]:
        return 0
    set_meta("hand_rev", d["rev"])
    n = 0
    for slug, rev in d["renew"].items():
        if rev <= had:
            continue
        r = q("SELECT * FROM games WHERE slug=?", (slug,), one=True)
        if not r or r["status"] in ("live", "hidden", "rejected") or r["code"] and r["status"] in ("deep", "deepcheck", "ready") and slug not in d["swap"]:
            continue
        deep = r["levels"] > 5 or r["status"] == "deep"
        ex("UPDATE games SET code='', good='', levels=?, status=?, how=?, qc=?, shots=?, prices=?, error='', tries=0, claimed_at=0, built_at=?, updated_at=? WHERE id=?",
           (DEEP_LV if deep else 5, "deepcheck" if deep else "test", d["games"][slug]["how"], _dj(d["games"][slug]["qc"]), _dj(hand_shots(slug, rev)), _dj(PRICE[slug]), now(), now(), r["id"]))
        ex("DELETE FROM game_meta WHERE k=?", (f"best:{r['id']}",))
        n += 1
    log(f"  (Xưởng game: đưa {n} game làm tay bản mới lên)")
    return n


def cfg():
    c = dict(DEFAULTS)
    c.update({k: v for k, v in (get_setting("game_studio", {}) or {}).items() if k in DEFAULTS})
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


def day_add(day, n):
    return (datetime.fromisoformat(day) + timedelta(days=n)).date().isoformat()


def meta(k, d=""):
    r = q("SELECT v FROM game_meta WHERE k=?", (k,), one=True)
    return r["v"] if r else d


def set_meta(k, v):
    ex("INSERT INTO game_meta(k,v,at) VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, at=excluded.at", (k, str(v), now()))


def _rowcount(sql, args):
    from db import get_db
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.rowcount


def _lock(name, sec):
    t = now()
    ex("INSERT INTO game_meta(k,v,at) VALUES(?,'',0) ON CONFLICT(k) DO NOTHING", ("lock:" + name,))
    return _rowcount("UPDATE game_meta SET at=? WHERE k=? AND at<?", (t + sec, "lock:" + name, t)) == 1


def _unlock(name):
    ex("UPDATE game_meta SET at=0 WHERE k=?", ("lock:" + name,))


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))


def similar(a, b):
    a, b = set(re.findall(r"[a-z0-9]+", fold(a))), set(re.findall(r"[a-z0-9]+", fold(b)))
    return len(a & b) / len(a | b) if a and b else 0.0


def total(s):
    """Điểm chung 0–100 theo trọng số của CRIT."""
    return round(sum(_int(s.get(k), 0, 100) * w for k, _, w, _ in CRIT) / 100, 1)


def ai_spent():
    """USD xưởng game đã dùng trong tháng. Chưa bật thống kê chi phí thì không đo được, trả 0."""
    import ai_usage
    if not ai_usage.enabled():
        return 0.0
    r = q("SELECT COALESCE(SUM(usd),0) s FROM ai_usage WHERE feature='game_studio' AND at>=?", (int(datetime.now(ICT).replace(day=1, hour=0, minute=0, second=0).timestamp()),), one=True)
    return float(r["s"] or 0)


def _ai_text(system, user, max_tokens, timeout=170):
    import ai_usage
    import sb_mai
    if ai_spent() >= cfg()["ai_budget"]:
        raise RuntimeError("Đã dùng hết ngân sách AI xưởng game của tháng này (xem Cài đặt)")
    j = sb_mai._claude({"_feature": "game_studio", "model": ai_usage.model_for("game", os.environ.get("GAMES_AI_MODEL", "claude-sonnet-5-6")), "max_tokens": max_tokens,
                        "system": system, "messages": [{"role": "user", "content": user}]}, timeout=timeout)
    if j.get("stop_reason") == "max_tokens":
        raise ValueError("AI viết dài quá mức cho phép")
    return "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")


def _ai(system, user, max_tokens, timeout=170):
    import sb_mai
    out = sb_mai._json_from(_ai_text(system, user, max_tokens, timeout))
    if not isinstance(out, dict):
        raise ValueError("AI không trả về đúng định dạng")
    return out


def _list(d, k, n):
    return [x for x in (d.get(k) if isinstance(d.get(k), list) else []) if isinstance(x, dict)][:n]


def active_lessons(n=24):
    """Lời anh Giang trước, rồi bài học về đồ hoạ và độ mượt, rồi các bài mới nhất."""
    import game_kpi
    rows = q("SELECT * FROM game_lessons WHERE status='active' ORDER BY id DESC LIMIT 80")
    return sorted(rows, key=lambda r: (r["updated_by"] == "AI", r["kpi"] not in game_kpi.ART_KEYS))[:n]


def lessons_text():
    import game_kpi
    rows = active_lessons()
    return game_kpi.directive() + ("\n\nBÀI HỌC TỪ CÁC NGÀY TRƯỚC (bắt buộc áp dụng, giám khảo sẽ soi từng bài)\n" + "\n".join("- " + r["text"] for r in rows) if rows else "")


# ------------------------------------------------------------------ nghĩ và chấm kịch bản
WORLD = """Bạn là trưởng nhóm thiết kế game của Xanh24 (xanh24.com), làm game giải trí nhẹ chạy ngay trên web và app Android, cầm dọc một tay, cho người Việt.
Người chơi: """ + "; ".join(f"{k} = {v}" for k, v in AUD.items()) + """.
Phong cách hình: đồ chơi 3D bóng tròn, màu tươi, ánh sáng ấm, bối cảnh Việt Nam đời thường (phố cổ, công viên, quán trà đá, văn phòng, nhà nhỏ).
Mỗi ván 1 đến 3 phút, tự chạy trên canvas 720 rộng, thao tác bằng chạm, kéo hoặc vuốt.
Kiếm Xu: vật phẩm trợ giúp giá cố định, ghi giá rõ, dùng được ngay, và lời mời chơi tiếp khi suýt thắng. Người không trả Xu vẫn qua được mọi ván.
ANH GIANG DẶN, game nào cũng phải có, thiếu là loại:
- Ý tưởng phải có một nét riêng chưa game nào có, gắn với đời sống Việt Nam. Na ná game đang phổ biến là bị trả lại.
- Hai ván đầu cầm tay chỉ việc: người chưa từng chơi, kể cả người già, hiểu ngay phải làm gì và vì sao được điểm.
- Có bất ngờ nhỏ gây cười trong lúc chơi, như chú chó chạy ngang đường, tàu hoả hú còi đi qua.
- Tiêu Xu vào đâu phải thấy ngay: vật phẩm dùng trong ván, và trang bị mua một lần dùng mãi.
- Đồ hoạ gọn gàng, nét, cao cấp. Khó hiểu hoặc xấu là người chơi bỏ ngay.
LUẬT CỨNG: không cờ bạc, không bài lá, không rương hay vòng quay may rủi, không đổi thưởng ra tiền. Không bạo lực máu me, rượu bia, thuốc lá, chính trị, tôn giáo. Không lấy tên, nhân vật, hình của game hoặc thương hiệu khác. Mọi lứa tuổi 00+."""


# Chuẩn hình rút từ các game mẫu anh Giang gửi 26/12/2026. Chỉ học cách làm, không lấy hình, nhân vật hay tên của họ.
ART = """CHUẨN HÌNH VÀ CHUYỂN ĐỘNG CỦA XANH24 (ưu tiên số một, hơn cả luật chơi phức tạp)
- Sân chơi là chỗ nổi nhất: cảnh nền dịu, đồ chơi màu tươi, tương phản cao, mỗi món nhìn ra ngay trong nửa giây.
- Mọi món thẳng hàng theo lưới, khoảng cách đều nhau, lề hai bên bằng nhau, không món nào chạm mép, đè lên nhau hay lơ lửng thiếu bóng đổ.
- Hình khối to, bo tròn; một cỡ đồ cho một loại; tối đa 5 đến 7 màu chính trong một ván, cùng màu là cùng nghĩa.
- Có vùng rõ ràng từ trên xuống: chỉ số, mục tiêu, sân chơi, khay hoặc chỗ chờ, vật phẩm. Vùng nào cũng có nền panel bo tròn riêng.
- Chữ ngắn, to, viền đậm, không đè lên đồ chơi; số lượng còn lại luôn thấy được.
- Không gì được nhảy cóc: mọi thay đổi vị trí, kích thước, độ mờ đều qua G.tween 0,15 đến 0,45 giây, 'back' khi đặt xuống, 'out' khi bay đi; nhiều món thì trễ nhau 0,03 đến 0,06 giây.
- Bấm là thấy phản hồi trong khung hình kế tiếp: món nhún nhẹ, tiếng, rồi mới di chuyển. Ăn điểm có burst, liên hoàn có say, bí thì rung nhẹ.
- Vào ván các món hiện lần lượt; lúc không ai bấm vẫn có một thứ chuyển động rất nhẹ.
- Nhẹ: dưới 120 lần vẽ ảnh mỗi khung, không tạo mảng hay đối tượng mới trong draw(), không vẽ lại đường viền phức tạp mỗi khung."""
LOOK = [("comp", "Bố cục", 20, "thẳng hàng, lề đều, có khoảng thở, không trống trải, không chồng chéo"), ("light", "Chất liệu, ánh sáng", 15, "khối 3D bóng tròn, bóng đổ đúng chỗ, ánh sáng cùng hướng"),
        ("read", "Đồ vật nổi rõ", 20, "tách khỏi nền, nhận ra trong nửa giây"), ("ui", "Chữ và nút", 15, "chỉnh tề, đủ to, không đè, không tràn"), ("unity", "Đồng bộ", 10, "màu, cỡ và phong cách như cùng một người vẽ"),
        ("clear", "Nhìn là biết chơi", 20, "thấy ngay mục tiêu và chỗ bấm")]
NEAT = ("comp", "ui", "unity")      # ba mặt nói lên độ chỉn chu
CODE_ART = "\n\n" + ART


def _assets():
    out = {}
    for k in ("i", "c", "v", "s", "f"):
        p = os.path.join(WEB, "art", k)
        out[k] = sorted(f[:-5] for f in os.listdir(p) if f.endswith(".webp")) if os.path.isdir(p) else []
    return out


def _scenes():
    """Cảnh nền chơi được; ảnh bìa và ảnh lẻ thì không kể."""
    return [x for x in _assets()["s"] if not x.endswith("_bia") and x != "quay"]


def step_ideas(day, n):
    names = [r["title"] + ": " + r["pitch"] for r in q("SELECT title, pitch FROM game_scripts ORDER BY id DESC LIMIT 160")]
    today = q("SELECT mech, aud FROM game_scripts WHERE day=?", (day,))
    few = lambda d, k: sorted(d, key=lambda x: (sum(1 for r in today if r[k] == x), hash((x, day)) % 97))
    ms, au = few(MECH, "mech")[:10], few(AUD, "aud")
    d = _ai(WORLD + lessons_text(),
            f"Nghĩ {min(10, n)} kịch bản game MỚI. Dùng lần lượt các kiểu chơi: " + "; ".join(f"{m} ({MECH[m]})" for m in ms) + ". Ưu tiên nhóm người chơi: " + ", ".join(au[:3]) + " rồi tới các nhóm khác."
            "\nKho hình có sẵn để lên hình ngay: đồ vật " + ", ".join(_assets()["i"]) + "; nhân vật " + ", ".join(x for x in _assets()["c"] if "_vui" not in x and "_buon" not in x) + "; xe " + ", ".join(sorted({x.rsplit("_", 1)[0] for x in _assets()["v"]})) + "; con vật chạy, bay " + ", ".join(_assets()["f"]) + "; cảnh " + ", ".join(_scenes()) +
            ".\nKhông được giống các kịch bản đã có:\n" + "\n".join("- " + x for x in names[:120]) +
            '\n\nTrả về DUY NHẤT JSON: {"games":[{"title":"tên game tiếng Việt, 2 đến 5 từ","pitch":"chơi thế nào, vui ở đâu, ≤35 từ","mech":"mã kiểu chơi","aud":"mã nhóm người chơi",'
            '"loop":"một ván diễn ra thế nào, thắng thua ra sao, ≤45 từ","grow":"ván khó dần, mỗi vài chục ván thêm luật mới cần mẹo, chơi được tới 300 ván, ≤35 từ","xu":"2 đến 3 vật phẩm và lúc nào người chơi muốn dùng, ≤35 từ"}]}', 16000)
    k = 0
    for x in _list(d, "games", 12):
        t, p = _s(x.get("title"), 60), _s(x.get("pitch"), 260)
        if len(t) < 4 or len(p) < 20 or k >= n or x.get("mech") not in MECH or x.get("aud") not in AUD or BANNED.search(" ".join(str(v) for v in x.values())):
            continue
        if any(similar(t + ": " + p, o) > .5 or fold(t) == fold(o.split(":")[0]) for o in names):
            continue
        names.append(t + ": " + p)
        ex("INSERT INTO game_scripts(day,title,pitch,mech,aud,body,status,created_at,updated_at) VALUES(?,?,?,?,?,?,'idea',?,?)",
           (day, t, p, x["mech"], x["aud"], _dj({b: _s(x.get(b), 360) for b in ("loop", "grow", "xu")}), now(), now()))
        k += 1
    return {"step": "ideas", "added": k}


JUDGE = """Bạn là giám khảo game độc lập, khó tính, đã xem hàng nghìn game nhẹ. Bạn không biết ai viết kịch bản.
Mốc điểm: 50 = nhàm, đã thấy nhiều; 65 = chơi được; 75 = tốt, sẽ mở lại ngày mai; 85 = xuất sắc, hiếm; trên 90 gần như không bao giờ. Dùng hết thang điểm, không cho các mặt bằng nhau theo thói quen.
Chấm riêng từng mặt: """ + "; ".join(f"{k} = {n}: {d}" for k, n, _, d in CRIT) + "."


def _brief(r):
    b = _jl(r["body"], {})
    return f"[{r['id']}] {r['title']} ({MECH.get(r['mech'], '')}; {AUD.get(r['aud'], '').split(',')[0]}). {r['pitch']} Vòng chơi: {b.get('loop')} Mở rộng: {b.get('grow')} Xu: {b.get('xu')}"


def step_score(rows):
    d = _ai(JUDGE, "\n".join(_brief(r) for r in rows) + '\n\nChấm từng game. Trả về DUY NHẤT JSON: {"games":[{"id":0,' + ",".join(f'"{k}":0' for k in CK) + ',"note":"điểm yếu lớn nhất, ≤20 từ"}]}', 9000)
    got, n = {_int(x.get("id"), 0, 1 << 40): x for x in _list(d, "games", 60)}, 0
    for r in rows:
        x = got.get(r["id"])
        s = {k: _int((x or {}).get(k), 1, 100, 0) for k in CK}
        if not x or not all(s.values()):
            continue
        ex("UPDATE game_scripts SET scores=?, score=?, notes=?, status='scored', updated_at=? WHERE id=?", (_dj(s), total(s), _s(x.get("note"), 200), now(), r["id"]))
        n += 1
    if not n:
        raise ValueError("Giám khảo AI chấm thiếu")
    return {"step": "score", "n": n}


def step_final(day):
    """Vòng chung kết: 12 kịch bản điểm cao nhất đấu trực tiếp, chọn 5, không trùng kiểu chơi, phủ nhiều nhóm người chơi."""
    c = cfg()
    top = q("SELECT * FROM game_scripts WHERE day=? AND status='scored' ORDER BY score DESC, id LIMIT 12", (day,))
    order = [r["id"] for r in top]
    if len(top) > c["pick"]:
        try:
            d = _ai(JUDGE + "\nĐây là vòng chung kết. So trực tiếp các game với nhau, tưởng tượng một người Việt mở mục Games và phải chọn.",
                    "\n".join(_brief(r) + f" Điểm vòng một: {r['score']}." for r in top) + '\n\nXếp hạng tất cả. Trả về DUY NHẤT JSON: {"rank":[{"id":0,"why":"vì sao đứng đây, ≤18 từ"}]}', 1500)
            rk = [(_int(x.get("id"), 0, 1 << 40), _s(x.get("why"), 200)) for x in _list(d, "rank", 12)]
            why = {i: w for i, w in rk if i in order}
            pos = {i: k for k, i in enumerate(dict.fromkeys([i for i, _ in rk if i in order]))}
            first = {r["id"]: k for k, r in enumerate(top)}
            order = sorted(order, key=lambda i: first[i] + pos.get(i, 12))   # hai vòng nặng ngang nhau
            for i, w in why.items():
                ex("UPDATE game_scripts SET notes=? WHERE id=?", (w, i))
        except Exception as e:
            print(f"  (Xưởng game: chung kết {type(e).__name__}: {e})")   # vẫn chọn theo điểm vòng một
    by, pick = {r["id"]: r for r in top}, []
    for strict in (True, False):
        for i in order:
            r = by[i]
            if len(pick) >= c["pick"] or r in pick or strict and (any(p["mech"] == r["mech"] for p in pick) or sum(p["aud"] == r["aud"] for p in pick) > 1):
                continue
            pick.append(r)
    for r in pick:
        ex("UPDATE game_scripts SET status='picked', updated_at=? WHERE id=?", (now(), r["id"]))
        ex("INSERT INTO games(script_id,slug,title,how,aud,status,created_at,updated_at) VALUES(?,?,?,?,?,'build',?,?)", (r["id"], new_slug(r["title"]), r["title"], r["pitch"], r["aud"], now(), now()))
    return {"step": "final", "picked": [r["title"] for r in pick]}


def new_slug(t):
    base = re.sub(r"[^a-z0-9]+", "-", fold(t)).strip("-")[:40] or "game"
    s, n = base, 2
    while q("SELECT 1 x FROM games WHERE slug=?", (s,), one=True) or os.path.exists(os.path.join(WEB, s + ".js")):
        s, n = f"{base}-{n}", n + 1
    return s


# ------------------------------------------------------------------ AI lập trình
def _read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def _coder():
    a, kit = _assets(), _read("kit.js")
    return (WORLD + CODE_ART + "\n\nBạn cũng là lập trình viên game JavaScript giỏi. Mỗi game là MỘT tệp gọi X24Kit.start({...}) đúng một lần, chạy trên khung sau.\n" + kit[:kit.index("*/") + 2] +
            """
ĐỐI TƯỢNG G: W=720, H, oy, top, bot, t (giây từ đầu ván), n (số ván), rnd() ngẫu nhiên theo ván, int(a,b), pickOf(mảng), shuffle(mảng);
img(tên, x, y, rộng, {rot,alpha,dark,flip,base}), scene(tên?, khoá, paint(c)) vẽ kèm phần đứng yên như kệ, bàn, lưới lên nền một lần cho nhẹ, shadow(x,y,rộng), panel(x,y,w,h,màu,bo), text(chữ, x, y, cỡ, màu, viền);
tween(obj, {thuộc tính: đích}, giây, 'out'|'io'|'back'|'in'|'lin', xong, trễ), wait(giây, xong), busy(); burst(x,y,màu,số), say(x,y,chữ,{size,col}), own('id trang bị') true nếu đã mua; cached(khoá, x, y, w, h, fn(c,w,h)) vẽ một lần rồi dùng lại, cho kệ, khung, bàn; snd('tap'|'pick'|'drop'|'pop'|'coin'|'bump'|'go'|'jump'|'tick'|'wrong'|'bell'|'bark'|'flap'|'horn'), shake(n);
hud([{ic:'i/tim', v:'3', warn:false}]) gọi mỗi update, warn: true khi sắp thua để khung chuyển sang nhạc thúc giục; win(1..3 sao), lose('lý do ngắn'), toast(chữ).
KHO HÌNH (chỉ dùng đúng các tên này, khai trong sprites): đồ vật i/{""" + ",".join(a["i"]) + "}; nhân vật c/{" + ",".join(a["c"]) + "}; xe v/{" + ",".join(a["v"]) + "} (đuôi 0 đầu xe sang phải, 1 lên trên, 2 sang trái, 3 xuống dưới; nhìn từ trên xuống, vẽ rộng G.size(tên).width / 448 * 3.4 ô cho đúng tỷ lệ, xe thường dài 2 ô, xe buýt và xe tải 3 ô); con vật f/{" + ",".join(a["f"]) + "}: dải 6 khung hình nhìn sang phải, vẽ G.frame('f/cho', khung 0–5, 6, 1, x, y, rộng, {base,flip}); cảnh nền 720×1600: " + ", ".join(_scenes()) + """.
YÊU CẦU
0. Đọc kỹ chuẩn hình và chuyển động ở trên: đồ hoạ chỉn chu và chuyển động mượt được chấm nặng nhất, không đạt là bị trả lại.
1. Đúng 5 ván đầu, khó dần: ván 1 ai cũng qua trong một phút; ván 5 phải nghĩ. Mỗi ván thêm một điều mới.
2. Đề sinh bằng G.rnd và luôn có lời giải (xếp ngược từ lời giải, hoặc tự giải thử trước khi giao).
3. Mọi thứ nằm giữa G.top và G.bot, chỗ bấm to từ 80 đơn vị. Chữ từ 26 trở lên, tiếng Việt có dấu, ngắn. Nền lưới hoặc mặt bàn vẽ bằng G.panel để đồ vật nổi rõ trên cảnh.
4. Có nhịp phản hồi: tween khi di chuyển, burst + snd khi ăn điểm, say khi liên hoàn, shake khi hỏng. Đồ vật có bóng đổ.
5. 2 đến 3 boosters giúp ích thật (id chữ thường không dấu, icon lấy từ kho i/), và cont mời chơi tiếp khi thua nếu hợp. Không vật phẩm may rủi.
   shop 2 đến 3 trang bị mua một lần dùng mãi, có ích ở mọi ván, trong game hỏi G.own(id). Không có trang bị vẫn thắng được.
   steps 2 đến 3 bước "Cách chơi", mỗi bước một câu dưới 16 từ và một hình đúng nghĩa. guide() bắt buộc: ở ván 1 và 2 luôn chỉ đúng nước nên đi lúc này, kèm một câu nói rõ vì sao; trả về null khi đang diễn hình.
6. bot() phải tự thắng được cả 5 ván ở mức chơi bình thường: mỗi lần gọi đi một nước hợp lệ tốt nhất, bỏ qua khi G.busy().
6b. Ván mới có luật phụ (khoá, hẹn giờ, đếm lượt, thế cờ lạ...) thì khai levels[n-1].note = 'câu ngắn nói luật', khung tự hiện lúc vào ván. Không khai note khi không có luật mới.
7. Chỉ dùng X24Kit, Math, Date.now và ngữ cảnh canvas c. Cấm document, window, mạng, lưu trữ, hẹn giờ. Không vòng lặp vô hạn. Dưới 14 KB, viết gọn, không chú thích thừa.
VÍ DỤ MẪU ĐẠT CHUẨN
```js
""" + _read("go-ket.js") + "```")


def code_of(txt):
    m = re.search(r"```(?:js|javascript)?\s*\n(.*?)```", txt, re.S)
    code = (m.group(1) if m else txt).strip()
    if "X24Kit.start(" not in code:
        raise ValueError("AI chưa trả về mã game")
    return code


def lint(code):
    """Lỗi chặn ngay trước khi đưa máy chơi thử. Chuỗi và chú thích cũng bị soi, thà chặn nhầm."""
    e = []
    if len(code.encode()) > MAX_CODE:
        e.append(f"mã dài {len(code.encode()) // 1024} KB, tối đa {MAX_CODE // 1024} KB")
    if code.count("X24Kit.start(") != 1:
        e.append("phải gọi X24Kit.start đúng một lần")
    e += [f"không được dùng {x}" for x in sorted(set(BAD_CODE.findall(code)))[:6]]
    e += ["từ bị cấm: " + x for x in sorted({m.group(0).lower() for t in re.findall(r"'[^'\n]*'|\"[^\"\n]*\"|`[^`]*`", code) for m in BANNED.finditer(t)})[:4]]
    a = _assets()
    have = {f"{k}/{n}" for k in a for n in a[k]}
    e += [f"không có hình {x}" for x in sorted({m for m in re.findall(r"['\"]([icvsf]/[a-z0-9_]+)['\"]", code) if m not in have and not m.endswith("_")})[:8]]
    if "X24Kit.start(" in code and not (re.search(r"\bguide\b\s*[:(]", code) and re.search(r"\bsteps\b\s*:", code)):
        e.append("thiếu hướng dẫn: phải khai steps và hàm guide() chỉ nước đi trong hai ván đầu")
    return e


def step_build(r):
    s = q("SELECT * FROM game_scripts WHERE id=?", (r["script_id"],), one=True)
    ex("UPDATE games SET tries=tries+1, updated_at=? WHERE id=?", (now(), r["id"]))
    code = code_of(_ai_text(_coder() + lessons_text(), f"Lập trình game này. id: '{r['slug']}', name: '{r['title']}'. Không khai title.\n" + _brief(s) + (f"\nAnh Giang dặn: {r['feedback']}" if r["feedback"] else "") + "\n\nTrả về duy nhất một khối mã ```js.", 30000, 270))
    return _save_code(r, code, "build")


def _save_code(r, code, step):
    err = lint(code)
    ex("UPDATE games SET code=?, status=?, error=?, claimed_at=0, updated_at=? WHERE id=?",
       (code, "fix" if err else "check" if r["levels"] <= 5 else "deepcheck", "; ".join(err)[:900], now(), r["id"]))
    return {"step": step, "game": r["title"], "lint": err}


def step_fix(r):
    """Trả lỗi máy tìm được cho AI sửa. Quá số lần: bản 5 ván thì bỏ; bản làm sâu thì quay lại bản 5 ván đang tốt, chờ anh Giang xem."""
    n = _int(_jl(r["qc"], {}).get("fix"), 0, 99)
    if n >= MAX_FIX:
        return give_up(r)
    qc = dict(_jl(r["qc"], {}), fix=n + 1)
    ex("UPDATE games SET qc=?, updated_at=? WHERE id=?", (_dj(qc), now(), r["id"]))
    code = code_of(_ai_text(_coder() + lessons_text(), f"Game '{r['title']}' (id '{r['slug']}') chưa đạt. Máy chơi thử báo:\n{r['error']}\n" + (f"Anh Giang dặn: {r['feedback']}\n" if r["feedback"] else "") +
                            f"\nMã hiện tại:\n```js\n{r['code']}\n```\nTìm nguyên nhân gốc rồi sửa, giữ phần đang tốt. Trả về TOÀN BỘ mã mới trong một khối ```js.", 38000, 270))
    return _save_code(r, code, "fix")


def give_up(r):
    best = _jl(meta(f"best:{r['id']}"), {})
    if best.get("levels") == r["levels"] and _int(best.get("look"), 0, 100) >= cfg()["min_look"]:     # chỉ hỏng vì cố làm đẹp thêm: dùng bản đã chạy tốt trước đó
        done = "test" if r["levels"] <= 5 else "ready"
        ex("UPDATE games SET code=?, qc=?, shots=?, status=?, error='', tries=0, updated_at=? WHERE id=?", (best["code"], _dj(best["qc"]), best["shots"], done, now(), r["id"]))
        ex("DELETE FROM game_meta WHERE k=?", (f"best:{r['id']}",))
        _stamp(r, done)
        return {"step": "look", "game": r["title"], "look": best["look"]}
    if r["good"]:
        ex("UPDATE games SET code=good, levels=5, status='test', error=?, updated_at=? WHERE id=?", ("Làm sâu chưa đạt sau nhiều lần sửa, đã giữ lại bản 5 ván: " + r["error"][:400], now(), r["id"]))
    else:
        ex("UPDATE games SET status='failed', updated_at=? WHERE id=?", (now(), r["id"]))
    return {"step": "give_up", "game": r["title"]}


def look_bar():
    """Chuẩn hình của hôm nay: ít nhất phải hơn hôm trước mức tối thiểu (mặc định 50%), không dưới min_look, không đòi quá 90."""
    import game_kpi
    y, c = game_kpi.prev_metrics(day_of()).get("look"), cfg()
    return max(c["min_look"], min(90, round(100 - (100 - y) / (1 + c["floor"] / 100)))) if y else c["min_look"]


def _shot(u):
    """Ảnh chụp ở kho media, hoặc ảnh có sẵn trong repo của 5 game đầu."""
    import base64
    import urllib.request
    m = re.fullmatch(r"/games/anh/([a-z0-9-]+\.webp)", u)
    if m:
        with open(os.path.join(ROOT, "web", "games", "anh", m.group(1)), "rb") as fh:
            raw, typ = fh.read(), "image/webp"
    else:
        from media import media_signed_url
        with urllib.request.urlopen(media_signed_url(u.replace("/media/", "", 1)), timeout=40) as f:
            raw, typ = f.read(4 << 20), "image/jpeg"
    return {"type": "image", "source": {"type": "base64", "media_type": typ, "data": base64.b64encode(raw).decode()}}


def judge_look(r):
    """AI soi ảnh theo 6 mặt, có một ảnh mốc cố định để điểm các ngày so được với nhau, và soi từng bài học về hình có được làm theo không."""
    import game_kpi
    shots, content = _jl(r["shots"], {}), []
    if not shots:
        raise ValueError("chưa có ảnh chụp")
    if r["slug"] != "don-nha":
        content += [{"type": "text", "text": "ẢNH MỐC, đúng 80 điểm ở mọi mặt, chỉ để so, không chấm:"}, _shot("/games/anh/moc-80.webp"), {"type": "text", "text": "ẢNH CẦN CHẤM:"}]
    for k, u in list(shots.items())[:4]:
        content += [{"type": "text", "text": {"home": "Màn mở đầu"}.get(k, "Ván " + k[1:])}, _shot(u)]
    les = [x for x in active_lessons() if x["kpi"] in game_kpi.ART_KEYS or x["updated_by"] != "AI"][:12]
    content.append({"type": "text", "text": f"Game '{r['title']}': {r['how']}\nChấm 6 mặt, 0 đến 100:\n" + "\n".join(f"- {k} = {n}: {d}" for k, n, _, d in LOOK) +
                    ("\n\nBài học phải theo:\n" + "\n".join(f"[{i}] {x['text']}" for i, x in enumerate(les, 1)) + "\nbroken = số của các bài nhìn ảnh thấy rõ là KHÔNG làm theo; không thấy được qua ảnh thì đừng ghi." if les else "") +
                    '\n\nTrả về DUY NHẤT JSON: {' + ",".join(f'"{k}":0' for k, *_ in LOOK) + ',"broken":[],"flaws":["lỗi nhìn thấy được, ở đâu, sửa thế nào, ≤25 từ"]}. Tối đa 5 lỗi, nặng trước; không có lỗi thì để trống.'})
    d = _ai("Bạn là giám đốc mỹ thuật khó tính của xưởng game nhẹ, chấm theo ảnh thật, không nể. Mốc: 50 = cẩu thả, 65 = tạm, 75 = gọn đẹp, 85 = ngang game thương mại hay, 95 = hiếm có.\n\n" + ART, content, 1400, 90)
    p = {k: _int(d.get(k), 1, 100, 1) for k, *_ in LOOK}
    bad = sorted({i for i in (_int(x, 0, 99) for x in (d.get("broken") if isinstance(d.get("broken"), list) else [])) if 1 <= i <= len(les)})
    flaws = [_s(x, 220) for x in (d.get("flaws") if isinstance(d.get("flaws"), list) else [])[:5] if _s(x, 220)]
    return {"look": round(sum(p[k] * w for k, _, w, _ in LOOK) / sum(x[2] for x in LOOK)), "neat": round(sum(p[k] for k in NEAT) / len(NEAT)), "parts": p, "look_note": " ".join(f.rstrip(".") + "." for f in flaws)[:900],
            "kept": round(100 * (1 - len(bad) / len(les))) if les else None, "broken": [les[i - 1]["text"] for i in bad]}


def step_look(r):
    """Dưới chuẩn hình của hôm nay thì trả lại sửa, tối đa hai lần (ba lần nếu hôm trước hụt). Luôn giữ bản đẹp nhất. Vẫn dưới mức tối thiểu thì loại, không đưa anh Giang duyệt."""
    import game_kpi
    qc, c = _jl(r["qc"], {}), cfg()
    qc["look_n"] = _int(qc.get("look_n"), 0, 99) + 1
    ex("UPDATE games SET qc=?, updated_at=? WHERE id=?", (_dj(qc), now(), r["id"]))
    done, key, code = "test" if r["levels"] <= 5 else "ready", f"best:{r['id']}", r["code"]
    try:
        new = judge_look(r)
        qc.update(new, look_err=0)
    except Exception:
        qc["look_err"] = _int(qc.get("look_err"), 0, 9) + 1
        ex("UPDATE games SET qc=? WHERE id=?", (_dj(qc), r["id"]))
        if qc["look_err"] < 3:
            raise
        new = None      # ba lần không xem được ảnh thì để anh Giang tự nhìn
    look, n = new and new["look"], _int(qc.get("look_fix"), 0, 9)
    bar = look_bar()
    # game làm tay (mã nằm trong repo): hình do người làm và anh Giang xem trực tiếp, điểm AI chỉ để tham khảo, không giao AI viết lại cả game
    if new and code and (look < bar or qc["broken"]) and n < (3 if game_kpi.strict() else 2) and _int(qc.get("fix"), 0, 99) < MAX_FIX:
        best = _jl(meta(key), {})
        if look > _int(best.get("look"), 0, 100):
            set_meta(key, _dj({"look": look, "code": code, "shots": r["shots"], "qc": qc, "levels": r["levels"]}))
        weak = sorted(LOOK, key=lambda x: qc["parts"][x[0]])[:3]
        err = f"Hình đạt {look} điểm, chuẩn hôm nay {bar}. Yếu nhất: " + "; ".join(f"{x[1]} {qc['parts'][x[0]]} ({x[3]})" for x in weak) + f". Lỗi: {qc['look_note']}" + (" Chưa làm theo bài học: " + " | ".join(qc["broken"]) if qc["broken"] else "")
        ex("UPDATE games SET qc=?, status='fix', error=?, updated_at=? WHERE id=?", (_dj(dict(qc, look_fix=n + 1)), err[:1900], now(), r["id"]))
        return {"step": "look", "game": r["title"], "look": look, "bar": bar}
    best = _jl(meta(key), {})
    if new and best.get("levels") == r["levels"] and _int(best.get("look"), 0, 100) > look:       # sửa xong lại xấu hơn: lấy bản đẹp nhất
        code, look = best["code"], best["look"]
        qc = dict(best["qc"], fix=qc.get("fix", 0), look_fix=n)
        ex("UPDATE games SET shots=? WHERE id=?", (best["shots"], r["id"]))
    if look is not None and look < c["min_look"] and code and not r["good"]:
        done = "failed"
    ex("UPDATE games SET code=?, qc=?, status=?, error=?, tries=0, updated_at=? WHERE id=?", (code, _dj(qc), done, f"Hình chỉ đạt {look} điểm sau {n} lần sửa, mức tối thiểu {c['min_look']}" if done == "failed" else "", now(), r["id"]))
    ex("DELETE FROM game_meta WHERE k=?", (key,))
    _stamp(r, done)
    return {"step": "look", "game": r["title"], "look": look, "bar": bar}


def unseen():
    """Game đã vào Game test hoặc đã ra mắt mà chưa được chấm theo 6 mặt (5 game đầu): chấm một lần để ngày sau có mốc mà vượt."""
    for r in q("SELECT * FROM games WHERE status IN ('test','ready','live') ORDER BY id DESC LIMIT 40"):
        qc = _jl(r["qc"], {})
        if not qc.get("parts") and _int(qc.get("base_n"), 0, 9) < 2:
            return r


def step_base(r):
    import game_kpi
    qc = _jl(r["qc"], {})
    qc["base_n"] = _int(qc.get("base_n"), 0, 9) + 1
    if "smooth" not in qc and r["slug"] in PRICE:
        with open(os.path.join(ROOT, "server", "game_seed.json"), encoding="utf-8") as fh:
            qc.update({k: v for k, v in json.load(fh)["games"][r["slug"]]["qc"].items() if k in ("smooth", "weak")})
    ex("UPDATE games SET qc=? WHERE id=?", (_dj(qc), r["id"]))
    d = judge_look(r)
    ex("UPDATE games SET qc=? WHERE id=? AND code=?", (_dj(dict(qc, **d)), r["id"], r["code"]))
    if r["built_at"]:
        game_kpi.redo(day_of(r["built_at"]))
    return {"step": "base", "game": r["title"], "look": d["look"]}


def _stamp(r, st):
    ex(f"UPDATE games SET {'built_at' if st == 'test' else 'deep_at'}=? WHERE id=?", (now(), r["id"])) if st in ("test", "ready") else None


def step_deep(r):
    """Bản đã duyệt: phát triển lên 50 ván (giai đoạn đầu theo lời anh Giang), giữ nguyên 5 ván đầu, mỗi vài chục ván thêm luật mới cần mẹo. Từ sau đó tự thêm 20 ván mỗi tuần tới 300, xem due_growth()."""
    ex("UPDATE games SET tries=tries+1, updated_at=? WHERE id=?", (now(), r["id"]))
    st = q("SELECT COALESCE(SUM(begins),0) b, COALESCE(SUM(wins),0) w, COALESCE(SUM(loses),0) l FROM game_plays WHERE game_id=?", (r["id"],), one=True)
    code = code_of(_ai_text(_coder().replace("Dưới 14 KB", "Dưới 40 KB").replace("Đúng 5 ván đầu", f"Đủ {DEEP_LV} ván, mảng levels dài sẵn {CAP_LV} phần tử dùng công thức để sau này mở thêm không phải viết lại") + lessons_text(),
                            f"Game '{r['title']}' (id '{r['slug']}') đã được duyệt. Phát triển sâu: levels[] dài {CAP_LV} phần tử sinh bằng công thức theo chỉ số i (không viết tay từng ván), đủ khó dần; giữ nguyên 5 ván đầu. "
                            f"Cứ khoảng 10–15 ván thêm một luật mới bắt người chơi phải nghĩ trước (khoá, hẹn giờ, đếm lượt, thế cờ lạ, cần thắng cách biệt...), khai note cho ván đó; xen ván dễ thở sau ván khó. "
                            f"bot() phải thắng cả {DEEP_LV} ván đầu.\nLượt chơi thử tới nay: {st['b']} lượt, thắng {st['w']}, thua {st['l']}.\n" + (f"Anh Giang dặn: {r['feedback']}\n" if r["feedback"] else "") +
                            f"\nMã hiện tại:\n```js\n{r['code']}\n```\nTrả về TOÀN BỘ mã mới trong một khối ```js.", 38000, 300))
    r = dict(r, levels=DEEP_LV)
    ex("UPDATE games SET levels=?, tries=0, qc=? WHERE id=?", (DEEP_LV, _dj(dict(_jl(r["qc"], {}), fix=0, look_n=0, look_fix=0, look_err=0)), r["id"]))
    return _save_code(r, code, "deep")


def due_growth():
    """Game đang mở hoặc chờ ra mắt mà chưa đủ 300 ván: dưới 50 ván thì mở thêm ngay (duyệt từ trước 27/12/2026), từ 50 trở lên thì mỗi 7 ngày thêm 20 ván.
    Trạng thái game không đổi: khách vẫn chơi bình thường trong lúc máy thử ván mới. Trả về (game, mã cần thử, thử từ ván, tới ván)."""
    held = {r["k"][10:] for r in q("SELECT k FROM game_meta WHERE k LIKE 'lock:grow:%' AND at>=?", (now(),))}
    for r in q("SELECT * FROM games WHERE status IN ('ready','live') AND levels<? ORDER BY levels, id", (CAP_LV,)):
        i = str(r["id"])
        if i in held or meta("grow_ask:" + i):
            continue
        new, at = meta("grow_code:" + i), _int(meta("grown:" + i), 0, 1 << 40)
        if not at and r["levels"] >= DEEP_LV:      # vừa đủ 50 ván: đếm 7 ngày từ hôm nay
            set_meta("grown:" + i, now())
            continue
        if new or r["levels"] < DEEP_LV or now() - at >= GROW_DAYS * 86400:
            return r, new or code_for(r), 1 if new else r["levels"] + 1, min(CAP_LV, DEEP_LV if r["levels"] < DEEP_LV else r["levels"] + GROW_LV)
    return None


def grow_done(r, d):
    """Máy thử xong các ván mới. Thắng hết thì mở cho khách. Chưa thắng hết thì khách vẫn chơi bản cũ; mã AI viết thì nhờ AI viết lại (tối đa 3 lần), mã làm tay thì hôm sau thử lại."""
    i, frm, to = str(r["id"]), _int(d.get("from"), 1, CAP_LV, 1), _int(d.get("to"), 1, CAP_LV)
    new = meta("grow_code:" + i)
    if to <= r["levels"] or frm > (1 if new else r["levels"] + 1):
        return "cũ"
    won = {_int(x.get("n"), 0, 999) for x in _list(d, "levels", CAP_LV) if x.get("win")}
    errs = [_s(e, 200) for e in (d.get("errors") if isinstance(d.get("errors"), list) else [])[:6]]
    have = _int((d.get("info") if isinstance(d.get("info"), dict) else {}).get("levels"), 0, 999)
    if have < to:
        errs.append(f"mã mới có {have} ván, cần {to}")
    lost = [n for n in range(frm, to + 1) if n not in won]
    if lost:
        errs.append("bot chưa thắng ván " + ", ".join(map(str, lost[:10])))
    ex("DELETE FROM game_meta WHERE k=?", ("grow_code:" + i,))
    if not errs:
        ex("UPDATE games SET levels=?, code=?, error='', updated_at=? WHERE id=?", (to, new or r["code"], now(), r["id"]))
        set_meta("grown:" + i, now())
        set_meta("grow_fail:" + i, 0)
        _unlock("grow:" + i)
        return "mở thêm"
    k = _int(meta("grow_fail:" + i), 0, 99) + 1
    ask = bool(r["code"]) and k <= 3
    set_meta("grow_fail:" + i, k if ask else 0)
    if ask:
        set_meta("grow_ask:" + i, _dj({"to": to, "why": "; ".join(errs)[:800]}))
    ex("UPDATE game_meta SET at=? WHERE k=?", (0 if ask else now() + (GROW_DAYS if r["code"] else 1) * 86400, "lock:grow:" + i))
    ex("UPDATE games SET error=? WHERE id=?", ((f"Ván {r['levels'] + 1} đến {to} chưa mở được, khách vẫn chơi {r['levels']} ván cũ: " + "; ".join(errs))[:600], r["id"]))
    return "chưa mở"


def step_grow(r, ask):
    """AI viết tiếp ván mới cho game đang mở. Bản mới nằm riêng, máy chơi lại từ ván 1 đạt hết mới thay bản khách đang chơi."""
    i = str(r["id"])
    ex("DELETE FROM game_meta WHERE k=?", ("grow_ask:" + i,))       # lỗi giữa chừng thì lượt thử kế tiếp sẽ xin lại
    code = code_of(_ai_text(_coder().replace("Dưới 14 KB", "Dưới 40 KB").replace("Đúng 5 ván đầu", f"levels[] dài {CAP_LV} phần tử, sinh bằng công thức") + lessons_text(),
                            f"Game '{r['title']}' (id '{r['slug']}') đang mở cho khách với {r['levels']} ván. Cần mở tới ván {ask['to']} nhưng chưa được: {ask['why']}\nSửa cho levels[] dài {CAP_LV} phần tử, khó dần, có luật mới cần mẹo; "
                            f"GIỮ NGUYÊN {r['levels']} ván đang mở và tên các vật phẩm. bot() phải thắng mọi ván tới {ask['to']}.\nMã hiện tại:\n```js\n{r['code']}\n```\nTrả về TOÀN BỘ mã mới trong một khối ```js.", 38000, 300))
    bad = lint(code)
    if bad:
        ex("UPDATE game_meta SET at=? WHERE k=?", (now() + 86400, "lock:grow:" + i))
    else:
        set_meta("grow_code:" + i, code)
    return {"step": "grow", "game": r["title"], "ok": not bad}


def review_lessons(day):
    """Bài học gắn với một KPI mà sau hai ngày KPI đó không nhích lên là bài học vô dụng: bỏ, và bắt AI viết bài khác mạnh hơn."""
    import game_kpi
    m, out = game_kpi.prev_metrics(day), []
    for r in q("SELECT * FROM game_lessons WHERE status='active' AND updated_by='AI' AND kpi<>'' AND day<>'' AND day<=?", (day_add(day, -2),)):
        v = m.get(r["kpi"])
        if v is not None and r["base"] and v <= r["base"] and v < 95:
            ex("UPDATE game_lessons SET status='weak', updated_at=? WHERE id=?", (now(), r["id"]))
            out.append(r["text"])
    return out


def step_lessons(day):
    """Mỗi sáng bắt buộc rút kinh nghiệm: nhìn từng game hôm trước, từng KPI hụt mức tối thiểu phải có ít nhất một bài học mới, kiểm tra được bằng mắt hoặc bằng số."""
    import game_kpi
    game_kpi.refresh()
    dead, y = review_lessons(day), day_add(day, -1)
    miss, m = game_kpi.missed(y), game_kpi.prev_metrics(day)
    names = {k[0]: k[2] for k in game_kpi.KPIS}
    dec = q("SELECT title, status, feedback, error, qc FROM games WHERE updated_at>? AND (feedback<>'' OR built_at>? OR status IN ('failed','rejected','live')) ORDER BY updated_at DESC LIMIT 25", (now() - 14 * 86400, now() - 3 * 86400))
    pl = q("SELECT g.title, SUM(p.sec) s, COUNT(DISTINCT p.who) w, SUM(p.wins) wi, SUM(p.loses) lo FROM game_plays p JOIN games g ON g.id=p.game_id WHERE p.day>=? GROUP BY g.id, g.title", (day_add(day, -7),))
    old = q("SELECT title, score, notes FROM game_scripts WHERE day=? ORDER BY score DESC", (y,))
    act = [r["text"] for r in q("SELECT text FROM game_lessons WHERE status='active'")]

    def line(r):
        x = _jl(r["qc"], {})
        return (f"- {r['title']} [{r['status']}]" + (f" hình {x['look']}: " + ", ".join(f"{n} {x['parts'].get(k)}" for k, n, *_ in LOOK) if x.get("parts") else "") + (f"; mượt {x['smooth']}" if x.get("smooth") is not None else "") +
                (f"; phải sửa {x['fix']} lần" if x.get("fix") else "") + (f". Anh Giang nói: {r['feedback']}" if r["feedback"] else "") + (f". Lỗi hình: {x['look_note']}" if x.get("look_note") else "") + (f". Lỗi: {r['error'][:300]}" if r["error"] else ""))
    need = "\n".join(f"- {k} ({names[k]}): hôm trước {m.get(k)}. {game_kpi.DO.get(k, '')}" for k in miss)
    d = _ai("Bạn là trưởng ban rút kinh nghiệm của xưởng game nhẹ, cực kỳ nghiêm khắc. Đồ hoạ chỉn chu và chuyển động mượt là ưu tiên số một. Chỉ rút bài học có bằng chứng trong số liệu hoặc lời anh Giang (chủ xưởng). "
            "Bài học phải là một quy tắc có con số hoặc vị trí cụ thể để lập trình viên làm theo và giám khảo kiểm tra được, không nói chung chung như 'làm đẹp hơn'.",
            "Các game gần đây:\n" + "\n".join(line(r) for r in dec) + "\n\nNgười chơi 7 ngày qua:\n" + "\n".join(f"- {r['title']}: {r['w']} người, {round((r['s'] or 0) / 60)} phút, thắng {r['wi']}, thua {r['lo']}" for r in pl) +
            "\n\nKịch bản hôm trước, điểm cao tới thấp:\n" + "\n".join(f"- {r['score']}: {r['title']}. {r['notes']}" for r in (list(old[:8]) + list(old[8:][-8:]))) +
            (f"\n\nKPI KHÔNG ĐẠT MỨC TỐI THIỂU, mỗi KPI bắt buộc có ít nhất một bài học mới:\n{need}" if need else "") + ("\n\nBài học đã thử hai ngày mà không có tác dụng, phải thay bằng cách khác hẳn:\n" + "\n".join("- " + x for x in dead) if dead else "") +
            "\n\nBài học đang dùng:\n" + "\n".join("- " + a for a in act) + '\n\nTrả về DUY NHẤT JSON: {"lessons":[{"kpi":"mã KPI bài này kéo lên","text":"quy tắc cụ thể, ≤35 từ","why":"bằng chứng, ≤25 từ"}]}. Mã KPI: ' + ", ".join(f"{k} = {v}" for k, v in names.items()) +
            ". 2 đến 6 bài, ít nhất một nửa về đồ hoạ hoặc độ mượt, không lặp bài đang dùng.", 2500)
    n, got = 0, set()

    def add(k, t, why, by="AI"):
        ex("INSERT INTO game_lessons(day,text,why,kpi,base,status,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,'active',?,?,?)", (day, t, why, k, m.get(k) or 0, now(), now(), by))
        act.append(t)
        got.add(k)
    for x in _list(d, "lessons", 6):
        t, k = _s(x.get("text"), 400), _s(x.get("kpi"), 20)
        if len(t) > 10 and not any(similar(t, a) > .6 for a in act):
            add(k if k in names else "", t, _s(x.get("why"), 300))
            n += 1
    for k in miss:           # AI bỏ sót KPI hụt thì lấy quy tắc sẵn của xưởng, không để trống
        if k not in got and k in game_kpi.DO and not any(similar(game_kpi.DO[k], a) > .8 for a in act):
            add(k, game_kpi.DO[k], f"{names[k]} hôm trước chỉ {m.get(k)}, chưa đạt mức tối thiểu")
            n += 1
    for r in q("SELECT id FROM game_lessons WHERE status='active' AND updated_by='AI' ORDER BY id DESC LIMIT 100")[30:]:
        ex("UPDATE game_lessons SET status='old', updated_at=? WHERE id=?", (now(), r["id"]))
    return {"step": "lessons", "added": n, "dropped": len(dead), "missed": miss}


# ------------------------------------------------------------------ một nhịp
def work_step():
    """Một việc của xưởng, hoặc None nếu hôm nay đã xong. Game đang dở được ưu tiên để ngày nào cũng ra đủ số game."""
    import game_kpi
    c, day = cfg(), day_of()
    if ai_spent() >= c["ai_budget"]:
        return None
    one = lambda st, w="": q(f"SELECT * FROM games WHERE status=? {w} ORDER BY updated_at LIMIT 1", (st,), one=True)
    for st, fn in (("look", step_look), ("fix", step_fix)):
        r = one(st)
        if r:
            return fn(r)
    r = unseen()
    if r:
        return step_base(r)
    r = one("deep")
    if r:
        return step_deep(r) if r["tries"] < WORK_TRIES else give_up(dict(r, good=r["good"] or r["code"], error=r["error"] or "AI không viết được bản làm sâu"))
    r = one("build")
    if r:
        return step_build(r) if r["tries"] < WORK_TRIES else give_up(dict(r, error="AI không viết được mã"))
    for a in q("SELECT k, v FROM game_meta WHERE k LIKE 'grow_ask:%' ORDER BY at LIMIT 1"):
        r = q("SELECT * FROM games WHERE id=? AND status IN ('ready','live')", (int(a["k"][9:]),), one=True)
        if r and r["code"]:
            return step_grow(r, _jl(a["v"], {}))
        ex("DELETE FROM game_meta WHERE k=?", (a["k"],))
    if meta("lessons_day") != day:      # chưa rút kinh nghiệm thì chưa nghĩ game mới; lỗi AI thì thử lại, quá ba lần mới bỏ qua để không chặn cả ngày
        k = _int(meta("lessons_try:" + day, "0"), 0, 9) + 1
        set_meta("lessons_try:" + day, k)
        if k > 3:
            set_meta("lessons_day", day)
        else:
            out = step_lessons(day)
            set_meta("lessons_day", day)
            return out
    n = q("SELECT COUNT(*) n FROM game_scripts WHERE day=?", (day,), one=True)["n"]
    want, rounds = c["ideas"], _int(meta("ideas_n:" + day, "0"), 0, 99)
    done = n > 0 and meta("final_day") == day      # chưa có kịch bản nào thì chưa thể gọi là xong ngày
    if not done and n < want and rounds < want // 10 + 4:
        set_meta("ideas_n:" + day, rounds + 1)
        return step_ideas(day, want - n)
    if not n:
        return None
    rows = q("SELECT * FROM game_scripts WHERE day=? AND status='idea' ORDER BY id LIMIT 17", (day,))
    if rows and _int(meta("score_try:" + day, "0"), 0, 99) < want // 17 + 6:
        set_meta("score_try:" + day, _int(meta("score_try:" + day, "0"), 0, 99) + 1)
        return step_score(rows)
    if not done:
        more = _int(meta("more:" + day, "0"), 0, 9)
        if more < 2 and game_kpi.need_more(day):    # 5 kịch bản đầu bảng chưa hơn hôm trước đủ mức: nghĩ thêm 10, tối đa hai lượt
            set_meta("more:" + day, more + 1)
            return step_ideas(day, 10)
        set_meta("final_day", day)
        return step_final(day)
    return None


def tick():
    out, t0 = [], time.time()
    if cfg()["on"]:
        try:
            while True:
                w = work_step()
                if w:
                    out.append(w)
                if not w or time.time() - t0 > 25:     # bước nhanh thì làm liền bước sau, bước lập trình thì mỗi lượt một game
                    break
        except Exception as e:
            print(f"  (Xưởng game: {type(e).__name__}: {e})")
            out.append({"step": "work", "error": str(e)[:200]})
    kick()
    if out:
        set_meta("last_step", _dj(dict(out[-1], at=now())))
    try:
        import game_kpi
        game_kpi.refresh()
    except Exception as e:
        print(f"  (Xưởng game: KPI {type(e).__name__}: {e})")
    return out


# ------------------------------------------------------------------ cron + máy chơi thử
@gstudio.route("/api/public/games-studio/cron", methods=["GET", "POST"])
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


WAITING = "status IN ('check','deepcheck') AND claimed_at<?"


def kick():
    """Có game chờ chơi thử thì gọi máy GitHub ngay (dùng chung GITHUB_RENDER_TOKEN với xưởng phim). Chưa có khoá thì máy tự hỏi việc theo lịch."""
    import film_studio
    tok = (os.environ.get("GITHUB_RENDER_TOKEN") or "").strip()
    if not tok or now() - _int(meta("kick_at", "0"), 0, 1 << 40) < 600 or not q("SELECT id FROM games WHERE " + WAITING + " LIMIT 1", (now() - STALE,), one=True):
        return False
    set_meta("kick_at", now())
    repo = (os.environ.get("VERCEL_GIT_REPO_OWNER") or "giangcasc-xanh24") + "/" + (os.environ.get("VERCEL_GIT_REPO_SLUG") or "Smart--Mapsforlife")
    try:
        film_studio._github(f"https://api.github.com/repos/{repo}/actions/workflows/game-test.yml/dispatches", tok)
        set_meta("kick_err", "")
        return True
    except Exception as e:
        set_meta("kick_err", f"{type(e).__name__} {getattr(e, 'code', '')}".strip())
        return False


def _worker(fn):
    def w(*a, **k):
        from film_studio import worker_ok
        if not worker_ok():
            return jsonify(error="Sai mã"), 403
        if not enabled():
            return jsonify(error="Chưa bật XANH24_GAMES", n=0, job=None), 409
        return fn(*a, **k)
    w.__name__ = fn.__name__
    return w


@gstudio.route("/api/public/games-studio/worker/count", methods=["POST"])
@_worker
def worker_count():
    set_meta("worker_at", now())
    import game_play
    busy = q("SELECT COUNT(*) n FROM games WHERE status IN ('build','fix','look','deep','check','deepcheck')", (), one=True)["n"] if cfg()["on"] else 0      # AI đang viết: máy chơi thử nán lại đợi
    return jsonify(n=q("SELECT COUNT(*) n FROM games WHERE " + WAITING, (now() - STALE,), one=True)["n"] + (1 if due_growth() else 0), busy=busy, ver=game_play.kit_ver())


@gstudio.route("/api/public/games-studio/worker/next", methods=["POST"])
@_worker
def worker_next():
    set_meta("worker_at", now())
    for r in q("SELECT * FROM games WHERE " + WAITING + " ORDER BY updated_at LIMIT 5", (now() - STALE,)):
        if r["tries"] >= WORK_TRIES + 2:       # máy chơi thử chết giữa chừng nhiều lần: thường là game treo trình duyệt
            ex("UPDATE games SET status='fix', tries=0, claimed_at=0, error='Game làm treo trình duyệt khi máy chơi thử' WHERE id=?", (r["id"],))
            continue
        if _rowcount("UPDATE games SET claimed_at=?, tries=tries+1 WHERE id=? AND claimed_at=? AND status=?", (now(), r["id"], r["claimed_at"], r["status"])) == 1:
            return jsonify(job={"id": r["id"], "slug": r["slug"], "title": r["title"], "levels": r["levels"], "code": code_for(r)})
    w = due_growth()
    if w and _lock(f"grow:{w[0]['id']}", 3 * 3600):
        r, code, frm, to = w
        return jsonify(job={"id": r["id"], "slug": r["slug"], "title": r["title"], "levels": to, "from": frm, "grow": True, "code": code})
    return jsonify(job=None)


def code_for(r):
    """Mã đang dùng: bản AI viết nằm trong bảng, game làm tay nằm ở web/games/<slug>.js."""
    if r["code"]:
        return r["code"]
    p = os.path.join(WEB, r["slug"] + ".js")
    return _read(r["slug"] + ".js") if re.fullmatch(r"[a-z0-9-]+", r["slug"]) and os.path.isfile(p) else ""


def clean_prices(boosters, cont, shop=None):
    """Giá Xu máy chủ đặt cho vật phẩm AI khai: món thứ nhất 15, các món sau 10, chơi tiếp 20, trang bị dùng mãi 60, 50, 40. Sửa được ở trang quản trị."""
    ids = [_s(b.get("id"), 20) for b in boosters if isinstance(b, dict)][:3] if isinstance(boosters, list) else []
    out = {i: 15 if k == 0 else 10 for k, i in enumerate(ids) if re.fullmatch(r"[a-z0-9_]{2,20}", i)}
    if isinstance(cont, dict) and re.fullmatch(r"[a-z0-9_]{2,20}", _s(cont.get("id"), 20)):
        out[_s(cont.get("id"), 20)] = 20
    for k, b in enumerate([b for b in shop if isinstance(b, dict)][:3] if isinstance(shop, list) else []):
        if re.fullmatch(r"[a-z0-9_]{2,20}", _s(b.get("id"), 20)):
            out.setdefault(_s(b.get("id"), 20), (60, 50, 40)[k])
    return out


REF_FPS = 50      # don-nha đo 26/12/2026, CPU chậm 6 lần


def smooth_of(wk, lv):
    """Điểm mượt 0–100: nửa là khung hình mỗi giây trên máy yếu giả lập, phần còn lại là tỷ lệ khung bị giật và tốc độ lúc chơi thường."""
    f = [x["fps"] for x in lv if x.get("fps")]
    return round(50 * min(1, wk["fps"] / 58) + 25 * max(0, 1 - wk["jank"] / 25) + 25 * min(1, (sum(f) / len(f) if f else 0) / 50))


@gstudio.route("/api/public/games-studio/worker/done", methods=["POST"])
@_worker
def worker_done():
    from film_studio import MEDIA
    d = request.get_json(silent=True) or {}
    if d.get("grow"):
        r = q("SELECT * FROM games WHERE id=? AND status IN ('ready','live')", (_int(d.get("id"), 0, 1 << 40),), one=True)
        return jsonify(ok=True, status=grow_done(r, d)) if r else (jsonify(error="Game không còn ở bước thêm ván"), 409)
    r = q("SELECT * FROM games WHERE id=? AND status IN ('check','deepcheck')", (_int(d.get("id"), 0, 1 << 40),), one=True)
    if not r:
        return jsonify(error="Game không còn ở bước chơi thử"), 409
    lv = [{"n": _int(x.get("n"), 1, 99), "win": bool(x.get("win")), "stars": _int(x.get("stars"), 0, 3), "sec": _int(x.get("sec"), 0, 9999), "fps": _int(x.get("fps"), 0, 240), "fb": _int(x.get("fb"), 0, 99999), "why": _s(x.get("why"), 120)} for x in _list(d, "levels", 60)]
    errs = [_s(e, 300) for e in (d.get("errors") if isinstance(d.get("errors"), list) else [])[:10]]
    info = d.get("info") if isinstance(d.get("info"), dict) else {}
    if _int(info.get("levels"), 0, 999) < r["levels"]:
        errs.append(f"game mới khai {_int(info.get('levels'), 0, 999)} ván, cần {r['levels']}")
    if len({x["n"] for x in lv}) < r["levels"]:
        errs.append("máy chưa chơi đủ số ván")
    errs += [f"ván {x['n']}: bot thua hoặc kẹt" + (f" ({x['why']})" if x["why"] else "") for x in lv if not x["win"]][:8]
    slow = [x["n"] for x in lv if x["win"] and 0 < x["fps"] < 12]
    if len(slow) > len(lv) / 2:
        errs.append("game nặng, dưới 12 khung hình mỗi giây trên máy thử")
    wk, qs = d.get("weak") if isinstance(d.get("weak"), dict) else None, {}
    if wk and lv:
        f = REF_FPS / max(5, _int(wk.get("ref"), 0, 240, REF_FPS) or REF_FPS)       # máy chơi thử lúc nhanh lúc chậm: quy về tốc độ của game mẫu; máy quá chậm thì khung nào cũng trễ, số khung giật không còn nghĩa
        num = lambda k: max(0.0, float(wk.get(k) or 0)) if isinstance(wk.get(k), (int, float)) else 0.0
        wk = {"fps": min(60, round(_int(wk.get("fps"), 0, 240) * f)), "jank": 0.0 if f > 1.4 else round(min(100.0, num("jank")), 1), "work": round(min(999.0, num("work") / f), 1)}
        qs = {"weak": wk, "smooth": smooth_of(wk, lv)}
        if qs["smooth"] < cfg()["min_smooth"]:
            errs.append(f"chưa mượt: {qs['smooth']} điểm, cần {cfg()['min_smooth']}. Trên máy yếu giả lập chỉ {wk['fps']} khung hình mỗi giây, {wk['jank']}% khung bị giật, mỗi khung tính {wk['work']} ms. Giảm số lần vẽ ảnh, vẽ chữ viền và tạo đối tượng mới trong draw()")
    fb = [x["fb"] / x["sec"] for x in lv if x["win"] and x["sec"] >= 3 and x["fb"]]
    if fb and sum(fb) / len(fb) < .8:
        errs.append("chuyển động cứng: quá ít tween, burst, say. Mọi thay đổi vị trí phải qua G.tween, bấm là có phản hồi ngay")
    shots = {k: v for k, v in (d.get("shots") if isinstance(d.get("shots"), dict) else {}).items() if re.fullmatch(r"home|v\d{1,2}", str(k)) and MEDIA.match(str(v)) and ".." not in str(v)}
    qc = dict(_jl(r["qc"], {}), levels=lv, **qs)
    if "pass1" not in qc or r["levels"] <= 5 and not _int(qc.get("fix"), 0, 99):
        qc["pass1"] = int(not errs)
    pr = dict(clean_prices(info.get("boosters"), info.get("cont"), info.get("shop")), **_jl(r["prices"], {}))      # giá anh Giang đã sửa thì giữ
    st = "fix" if errs else "look" if shots else "test" if r["levels"] <= 5 else "ready"
    ex("UPDATE games SET status=?, error=?, qc=?, shots=?, prices=?, how=?, claimed_at=0, tries=0, updated_at=? WHERE id=?",
       (st, "; ".join(errs)[:1500], _dj(qc), _dj(shots or _jl(r["shots"], {})), _dj(pr), _s(info.get("how"), 200) or r["how"], now(), r["id"]))
    _stamp(r, st)
    return jsonify(ok=True, status=st)


@gstudio.route("/api/public/games-studio/worker/ticket", methods=["POST"])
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


# ------------------------------------------------------------------ quản trị
GAME_ST = {"moi": ("build", "check", "fix", "look"), "test": ("test",), "sau": ("deep", "deepcheck", "ready"), "games": ("live", "hidden"), "bo": ("failed", "rejected")}


def progress():
    c, day = cfg(), day_of()
    one = lambda sql, a=(): q(sql, a, one=True)["n"]
    return {"day": day, "ideas": one("SELECT COUNT(*) n FROM game_scripts WHERE day=?", (day,)), "ideas_target": c["ideas"], "scored": one("SELECT COUNT(*) n FROM game_scripts WHERE day=? AND score>0", (day,)),
            "picked": one("SELECT COUNT(*) n FROM game_scripts WHERE day=? AND status='picked'", (day,)), "pick_target": c["pick"], "last": _jl(meta("last_step", "{}"), {}), "worker_at": _int(meta("worker_at", "0"), 0, 1 << 40)}


def _pub(r):
    import game_play
    d = {k: r[k] for k in ("id", "slug", "title", "how", "aud", "levels", "status", "feedback", "error", "live_at", "built_at", "deep_at", "updated_at", "decided_by")}
    s = q("SELECT score, scores, notes, pitch FROM game_scripts WHERE id=?", (r["script_id"],), one=True) if r["script_id"] else None
    p = q("SELECT COUNT(DISTINCT who) w, COALESCE(SUM(sec),0) s, COALESCE(SUM(begins),0) b, COALESCE(SUM(wins),0) wi, COALESCE(SUM(loses),0) lo FROM game_plays WHERE game_id=?", (r["id"],), one=True)
    d.update(qc=_jl(r["qc"], {}), shots=_jl(r["shots"], {}), prices=_jl(r["prices"], {}), score=s["score"] if s else None, scores=_jl(s["scores"], {}) if s else {}, note=s["notes"] if s else "",
             play={"who": p["w"], "min": round(p["s"] / 60), "begins": p["b"], "wins": p["wi"], "loses": p["lo"], "xu": game_play.spent_of(r["slug"])},
             hand=not r["code"], url=f"/games/{r['slug']}" + ("" if r["status"] == "live" else "?t=" + game_play.token(r["slug"])) if r["code"] or code_for(r) else "")
    return d


@gstudio.route("/api/admin/games")
@require("users.manage")
def admin_overview():
    if not enabled():
        return jsonify(enabled=False)
    import tui_xu
    cnt = {r["status"]: r["n"] for r in q("SELECT status, COUNT(*) n FROM games GROUP BY status")}
    return jsonify(enabled=True, cfg=cfg(), progress=progress(), games=cnt, spent=round(ai_spent(), 2), crit=[{"k": k, "name": n, "w": w, "desc": d} for k, n, w, d in CRIT], look=[[k, n] for k, n, *_ in LOOK], kpis={k[0]: k[2] for k in __import__("game_kpi").KPIS}, aud={k: v.split(",")[0].split(":")[0] for k, v in AUD.items()},
                   mech=MECH, worker_key=bool(os.environ.get("STUDIO_WORKER_KEY") or os.environ.get("CRON_SECRET")), kick=bool(os.environ.get("GITHUB_RENDER_TOKEN")), kick_err=meta("kick_err", ""), xu=tui_xu.enabled())


@gstudio.route("/api/admin/games/cfg", methods=["PUT"])
@require("users.manage")
def admin_cfg():
    d, c = request.get_json(silent=True) or {}, cfg()
    for k in DEFAULTS:
        if k in d:
            c[k] = bool(d[k]) if isinstance(DEFAULTS[k], bool) else _int(d[k], *LIMITS[k], DEFAULTS[k])
    set_setting("game_studio", c)
    audit("games.cfg", "settings", "game_studio", _dj(c))
    return jsonify(ok=True, cfg=c)


@gstudio.route("/api/admin/games/run", methods=["POST"])
@require("users.manage")
def admin_run():
    """Nút "Chạy tiếp ngay": một việc mỗi lần gọi, trang quản trị gọi lặp tới khi hết."""
    if not enabled():
        return jsonify(enabled=False)
    if not _lock("tick", 420):
        return jsonify(ok=True, busy=True)
    try:
        w = work_step()
        if w:
            set_meta("last_step", _dj(dict(w, at=now())))
        kick()
        return jsonify(ok=True, done=w, progress=progress())
    except Exception as e:
        return jsonify(error=f"AI chưa làm được: {e}"), 502
    finally:
        _unlock("tick")


@gstudio.route("/api/admin/games/scripts")
@require("users.manage")
def admin_scripts():
    if not enabled():
        return jsonify(enabled=False)
    days = [r["day"] for r in q("SELECT DISTINCT day FROM game_scripts ORDER BY day DESC LIMIT 60")]
    day = request.args.get("day") if request.args.get("day") in days else days[0] if days else day_of()
    rows = q("SELECT * FROM game_scripts WHERE day=? ORDER BY CASE WHEN status='picked' THEN 0 ELSE 1 END, score DESC, id", (day,))
    made = {r["script_id"]: r["status"] for r in q("SELECT script_id, status FROM games")}
    return jsonify(enabled=True, day=day, days=days, items=[dict({k: r[k] for k in ("id", "title", "pitch", "mech", "aud", "score", "notes", "status", "by_who")}, scores=_jl(r["scores"], {}), body=_jl(r["body"], {}), game=made.get(r["id"])) for r in rows])


@gstudio.route("/api/admin/games/scripts/<int:sid>/make", methods=["POST"])
@require("users.manage")
def admin_make(sid):
    """Anh Giang thích một kịch bản không lọt nhóm 5: cho làm luôn."""
    r = q("SELECT * FROM game_scripts WHERE id=?", (sid,), one=True)
    if not r:
        return jsonify(error="Không có kịch bản"), 404
    if q("SELECT 1 x FROM games WHERE script_id=?", (sid,), one=True):
        return jsonify(error="Kịch bản này đã được làm rồi"), 409
    ex("UPDATE game_scripts SET status='picked', updated_at=? WHERE id=?", (now(), sid))
    ex("INSERT INTO games(script_id,slug,title,how,aud,status,created_at,updated_at,decided_by) VALUES(?,?,?,?,?,'build',?,?,?)", (sid, new_slug(r["title"]), r["title"], r["pitch"], r["aud"], now(), now(), g.user["username"]))
    audit("games.make", "game_scripts", str(sid), r["title"])
    return jsonify(ok=True)


@gstudio.route("/api/admin/games/list")
@require("users.manage")
def admin_list():
    if not enabled():
        return jsonify(enabled=False)
    st = GAME_ST.get(request.args.get("tab") or "test", ("test",))
    return jsonify(enabled=True, items=[_pub(r) for r in q("SELECT * FROM games WHERE status IN (" + ",".join("?" * len(st)) + ") ORDER BY updated_at DESC, id LIMIT 80", st)])


@gstudio.route("/api/admin/games/<int:gid>", methods=["PUT"])
@require("users.manage")
def admin_set(gid):
    r = q("SELECT * FROM games WHERE id=?", (gid,), one=True)
    if not r:
        return jsonify(error="Không có game"), 404
    d = request.get_json(silent=True) or {}
    act, who, fb, qc = d.get("action"), g.user["username"], _s(d.get("feedback"), 800), _jl(r["qc"], {})
    up = lambda st, **k: ex("UPDATE games SET status=?, decided_by=?, updated_at=?" + "".join(f", {c}=?" for c in k) + " WHERE id=?", (st, who, now(), *k.values(), gid))
    clean = dict(qc, fix=0, look_n=0, look_fix=0)
    if act == "approve":            # duyệt bản test → làm sâu. Game làm tay đã có sẵn 50 ván nên chỉ cần máy chơi hết, trừ khi anh Giang có dặn thêm
        if r["status"] != "test":
            return jsonify(error="Game không ở mục Game test"), 409
        if r["code"] or fb and code_for(r):
            up("deep", code=code_for(r), good=code_for(r), feedback=fb, tries=0, error="", qc=_dj(clean))
        else:
            up("deepcheck", levels=DEEP_LV, feedback=fb, tries=0, claimed_at=0, error="", qc=_dj(clean))
        kick()
    elif act == "revise":
        if r["status"] not in ("test", "ready", "failed", "hidden", "rejected"):
            return jsonify(error="Game đang được làm, anh đợi xong bước này"), 409
        if not fb:
            return jsonify(error="Anh ghi giúp muốn sửa gì"), 400
        if r["code"]:
            up("fix", feedback=fb, tries=0, error="Anh Giang yêu cầu sửa: " + fb, qc=_dj(clean))
        elif code_for(r):           # bản làm tay: AI sửa trên mã có sẵn, từ đó mã nằm trong bảng
            up("fix", code=code_for(r), feedback=fb, tries=0, error="Anh Giang yêu cầu sửa: " + fb, qc=_dj(clean))
        else:
            up("build", feedback=fb, tries=0, error="", qc=_dj(clean))
    elif act == "reject":
        if r["status"] == "live":
            return jsonify(error="Game đang mở cho khách: hãy ẩn trước"), 409
        up("rejected", feedback=fb)
    elif act == "launch":
        if r["status"] not in ("ready", "hidden"):
            return jsonify(error="Game phải làm sâu xong và qua máy chơi thử mới ra mắt được"), 409
        up("live", live_at=r["live_at"] or now())
        import mai_platform
        mai_platform.sync(log=lambda m: None)
    elif act == "hide":
        if r["status"] != "live":
            return jsonify(error="Game chưa ra mắt"), 409
        up("hidden")
    elif act == "prices":
        old = _jl(r["prices"], {})
        new = {k: _int((d.get("prices") or {}).get(k), 1, 500, v) for k, v in old.items()}
        ex("UPDATE games SET prices=?, updated_at=? WHERE id=?", (_dj(new), now(), gid))
    else:
        return jsonify(error="Thao tác không hợp lệ"), 400
    audit("games." + act, "games", str(gid), r["title"])
    return jsonify(ok=True, item=_pub(q("SELECT * FROM games WHERE id=?", (gid,), one=True)))


@gstudio.route("/api/admin/games/lessons", methods=["GET", "POST"])
@require("users.manage")
def admin_lessons():
    if not enabled():
        return jsonify(enabled=False)
    if request.method == "POST":
        t = _s((request.get_json(silent=True) or {}).get("text"), 400)
        if len(t) < 8:
            return jsonify(error="Bài học ngắn quá"), 400
        ex("INSERT INTO game_lessons(day,text,why,status,created_at,updated_at,updated_by) VALUES(?,?,'Anh Giang dặn','active',?,?,?)", (day_of(), t, now(), now(), g.user["username"]))
        audit("games.lesson.add", "game_lessons", "", t[:200])
    return jsonify(enabled=True, items=[dict(r) for r in q("SELECT * FROM game_lessons WHERE status='active' ORDER BY id DESC LIMIT 100")])


@gstudio.route("/api/admin/games/lessons/<int:lid>", methods=["DELETE"])
@require("users.manage")
def admin_lesson_off(lid):
    ex("UPDATE game_lessons SET status='off', updated_at=?, updated_by=? WHERE id=?", (now(), g.user["username"], lid))
    audit("games.lesson.off", "game_lessons", str(lid), "")
    return jsonify(ok=True)
