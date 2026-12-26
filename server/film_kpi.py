"""KPI của xưởng phim X24 Comedy (Giang 24/12/2026): đo mỗi ngày, tự đặt mục tiêu cao hơn hôm trước 20%, và ép tổ AI làm bù khi trễ.

Hai kiểu mục tiêu, vì không phải số nào cũng tăng 20% mãi được:
  - Số không có trần (lượt xem, người đăng ký, lượt bấm về web): hôm nay ≥ hôm trước × 1,2.
  - Số có trần (điểm chất lượng trên 100, tỷ lệ xem hết): mỗi ngày lấp 20% khoảng còn thiếu tới mức đích.
  - Sản lượng (kịch bản, video) theo đúng kế hoạch ngày trong Cài đặt.
Mỗi ngày là một dòng film_meta "kpi:<ngày>" (JSON), không cần bảng mới. Điểm kịch bản do giám khảo AI độc lập chấm (không biết ai viết),
điểm hình do AI xem 6 khung hình của video đã dựng, SEO và tiến độ do máy đếm, lượt xem lấy từ YouTube.
"""
import json
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, redirect

from auth import require
from db import ex, now, q

fkpi = Blueprint("film_kpi", __name__)
ICT = timezone(timedelta(hours=7))

PILLARS = [
    ("tien_do", "Tiến độ", "Viết, duyệt, dựng, đăng đủ kế hoạch trong ngày"),
    ("kich_ban", "Kịch bản", "Độ hài, câu mở, lời thoại, độ thông minh do giám khảo AI chấm"),
    ("hinh_anh", "Hình ảnh và kỹ thuật", "AI xem khung hình đã dựng, máy đo tiếng, hình"),
    ("nhan_dien", "Nhận diện X24 Comedy", "Biển hiệu, Linh, Mai, màu sắc giống nhau ở mọi tập"),
    ("nguoi_xem", "Người xem", "Lượt xem, xem hết, thích, đăng ký"),
    ("seo", "SEO", "Tiêu đề, mô tả, từ khoá, lượt tới từ tìm kiếm"),
    ("doanh_thu", "Sức hút doanh thu", "Kéo khách về xanh24.com và Mai"),
    ("hoc_hoi", "Xu hướng và rút kinh nghiệm", "Bám chuyện đang được quan tâm, hài drama, bài học mới"),
]
# khoá, trụ cột, tên, đơn vị, kiểu (plan | cap | up | step), đích hoặc trần, mức khởi điểm
KPIS = [
    ("written", "tien_do", "Kịch bản viết xong", "", "plan", 0, 0),
    ("approved", "tien_do", "Kịch bản được duyệt", "", "plan", 0, 0),
    ("rendered", "tien_do", "Video dựng xong", "", "plan", 0, 0),
    ("posted", "tien_do", "Video công chiếu trên YouTube", "", "plan", 0, 0),
    ("joke", "kich_ban", "Độ hài", "/100", "cap", 92, 65),
    ("hook", "kich_ban", "Câu mở giữ người xem", "/100", "cap", 92, 65),
    ("talk", "kich_ban", "Lời thoại", "/100", "cap", 92, 65),
    ("smart", "kich_ban", "Độ thông minh, cú lật", "/100", "cap", 92, 65),
    ("look", "hinh_anh", "Chất lượng hình", "/100", "cap", 92, 70),
    ("clean", "hinh_anh", "Dựng không lỗi", "%", "cap", 100, 90),
    ("brand", "nhan_dien", "Đúng nhận diện", "/100", "cap", 98, 80),
    ("views", "nguoi_xem", "Lượt xem thêm trong ngày", "", "up", 0, 100),
    ("keep", "nguoi_xem", "Tỷ lệ xem trung bình mỗi video", "%", "cap", 90, 60),
    ("likes", "nguoi_xem", "Tỷ lệ thích trên lượt xem", "%", "cap", 6, 1),
    ("comments", "nguoi_xem", "Bình luận mới", "", "up", 0, 3),
    ("answered", "nguoi_xem", "Bình luận được Mai trả lời", "%", "cap", 100, 90),
    ("subs", "nguoi_xem", "Người đăng ký mới", "", "up", 0, 2),
    ("seo", "seo", "Điểm SEO của video", "/100", "cap", 100, 80),
    ("search", "seo", "Lượt xem từ tìm kiếm YouTube", "", "up", 0, 10),
    ("visits", "doanh_thu", "Khách từ YouTube sang xanh24.com", "", "up", 0, 5),
    ("mai", "doanh_thu", "Bấm Hỏi Mai từ trang Films", "", "up", 0, 3),
    ("drama", "hoc_hoi", "Kịch bản hài drama", "", "step", 0, 4),
    ("trend", "hoc_hoi", "Kịch bản theo xu hướng", "", "step", 8, 3),
    ("lessons", "hoc_hoi", "Bài học mới áp dụng", "", "plan", 2, 2),
]
GOAL = {"subs": 100000, "from": "2026-12-24", "by": "2027-01-24", "steps": [500, 1000, 10000, 100000]}   # nút bạc YouTube trong một tháng (Giang 24/12)
LATE = ("keep", "search", "subs")   # YouTube trả số liệu chậm 2–3 ngày, được bổ sung sau
WRITE = {   # KPI thấp → lệnh cụ thể đưa vào đề bài của tổ biên kịch
    "joke": "Miếng hài còn nhạt: mỗi tập cần ít nhất ba điểm cười cách nhau không quá 12 giây, câu chốt không ai đoán trước.",
    "hook": "Câu mở còn yếu: câu đầu phải là xung đột, bí mật hoặc lời khẳng định vô lý, dưới 9 từ, không chào hỏi, không dẫn nhập.",
    "talk": "Lời thoại còn viết như văn: mỗi câu dưới 14 từ, có khẩu ngữ tự nhiên, Linh và Mai phải khác giọng tới mức che tên vẫn biết ai nói.",
    "smart": "Kịch bản còn dễ đoán: gài một chi tiết nhỏ ở đầu rồi dùng nó để lật ở cuối.",
    "look": "Hình còn đơn điệu: đổi bối cảnh ít nhất một lần trong tập và dùng 2-3 card minh hoạ ngắn, chữ ít.",
    "brand": "Nhận diện còn mờ: Linh háu ăn lanh mồm, Mai lễ phép thật thà, cả hai phải xuất hiện trong nửa đầu tập.",
    "keep": "Người xem bỏ giữa chừng: viết ngắn hơn 15%, cứ 5 giây có một thông tin mới, câu cuối nối ngược về câu đầu để xem lại.",
    "views": "Ít lượt xem: chọn tình huống nhiều người cùng gặp, tiêu đề nói thẳng tình huống đó.",
    "likes": "Ít người thích: kết bằng điều khiến người xem thấy chính mình trong đó.",
    "comments": "Ít người bình luận: để tập phim kết ở một câu mà ai cũng muốn cãi hoặc kể chuyện của mình, không xin bình luận.",
    "seo": "SEO còn thiếu: tiêu đề 25-60 ký tự chứa một từ khoá riêng của tập, mô tả từ 120 ký tự, đủ 8 từ khoá riêng.",
    "search": "Ít người tìm thấy: đưa tên món, tên việc, tên nơi chung mà người ta hay gõ tìm vào tiêu đề và từ khoá.",
    "visits": "Ít người sang xanh24.com: để Mai giải quyết được một việc thật trong chuyện, không đọc quảng cáo.",
    "mai": "Ít người hỏi Mai: để Linh hỏi Mai một câu mà người xem cũng muốn hỏi.",
    "drama": "Cần thêm hài drama: hiểu lầm, bí mật bị lộ, lật kèo giữa các nhân vật.",
}


def _F():
    import film_studio
    return film_studio


def bounds(day):
    a = datetime.fromisoformat(day).replace(tzinfo=ICT)
    return int(a.timestamp()), int((a + timedelta(days=1)).timestamp())


def day_add(day, n):
    return (datetime.fromisoformat(day) + timedelta(days=n)).date().isoformat()


def rec(day):
    F = _F()
    return F._jl(F.meta("kpi:" + day), {})


def save(day, r):
    _F().set_meta("kpi:" + day, json.dumps(r, ensure_ascii=False))


def bump(key, day=None):
    """Bộ đếm trong ngày (khách từ YouTube, bấm Hỏi Mai, việc ép tiến độ…). Cộng ngay trong SQL để hai lượt cùng lúc không đè nhau."""
    F = _F()
    ex("INSERT INTO film_meta(k,v,at) VALUES(?,'1',?) ON CONFLICT(k) DO UPDATE SET v=CAST(CAST(film_meta.v AS INTEGER)+1 AS TEXT), at=excluded.at", (f"n:{key}:{day or F.day_of()}", now()))


def count(key, day):
    F = _F()
    return F._int(F.meta(f"n:{key}:{day}", "0"), 0, 1 << 40)


def _avg(xs):
    xs = [x for x in xs if isinstance(x, (int, float)) and x > 0]
    return round(sum(xs) / len(xs), 1) if xs else None


# ------------------------------------------------------------------ đo
def seo_score(title, descr, own_tags):
    """Chấm SEO bằng luật cố định, không hỏi AI: (điểm, chỗ thiếu)."""
    F = _F()
    miss, s = [], 0
    n = len(title)
    for ok, pts, why in (
        (20 <= n <= 65, 20, "tiêu đề nên dài 20–65 ký tự"),
        (any(len(F._words(title) & F._words(t)) for t in own_tags), 20, "tiêu đề chưa có từ khoá riêng của tập"),
        (title.upper() != title and title.count("!") < 3, 10, "tiêu đề viết hoa hoặc nhiều dấu !"),
        (len(descr) >= 120, 20, "mô tả dưới 120 ký tự"),
        (len({t.lower() for t in own_tags}) >= 6, 20, "chưa đủ 6 từ khoá riêng"),
        (bool(F._words(descr[:120]) & F._words(" ".join(own_tags))), 10, "câu đầu mô tả chưa có từ khoá")):
        s += pts if ok else 0
        if not ok:
            miss.append(why)
    return s, miss


def measure(day):
    F = _F()
    a, b = bounds(day)
    m = {}
    sc = q("SELECT status, body FROM film_scripts WHERE day=? AND status<>'idea'", (day,))
    m["written"] = len(sc)
    m["approved"] = sum(1 for r in sc if r["status"] in ("approved", "rendering", "rendered"))
    bodies = [F._jl(r["body"], {}) for r in sc]
    for k in ("joke", "hook", "talk", "smart"):
        m[k] = _avg([(x.get("qc") or {}).get(k) for x in bodies])
    m["drama"] = sum(1 for x in bodies if x.get("genre") == "drama")
    m["trend"] = sum(1 for x in bodies if x.get("trend"))
    vids = q("SELECT files FROM film_videos WHERE created_at>=? AND created_at<? AND script_id IS NOT NULL", (a, b))
    qcs = [F._jl(v["files"], {}).get("qc") or {} for v in vids]
    m["rendered"] = len(vids)
    m["look"], m["brand"] = _avg([x.get("look") for x in qcs]), _avg([x.get("brand") for x in qcs])
    bad = count("render_fail", day)
    m["clean"] = round(100 * len(vids) / (len(vids) + bad), 1) if len(vids) + bad else None
    m["posted"] = q("SELECT COUNT(*) n FROM film_videos WHERE yt_id<>'' AND yt_at>=? AND yt_at<?", (a, b), one=True)["n"]
    pub = q("SELECT title, descr, tags FROM film_videos WHERE published_at>=? AND published_at<? AND status='published'", (a, b))
    m["seo"] = _avg([seo_score(v["title"], v["descr"] or "", F._jl(v["tags"], []))[0] for v in pub])
    t = q("SELECT COALESCE(SUM(views),0) w, COALESCE(SUM(yt_views),0) y, COALESCE(SUM(yt_likes),0) l FROM film_videos", one=True)
    total = int(t["w"] or 0) + int(t["y"] or 0)
    m["likes"] = round(100 * int(t["l"] or 0) / int(t["y"]), 2) if int(t["y"] or 0) >= 100 else None
    import film_comments
    m.update(film_comments.metrics(a, b))
    m["visits"], m["mai"] = count("yt_visit", day), count("mai", day)
    m["lessons"] = q("SELECT COUNT(*) n FROM film_lessons WHERE day=? AND status='active'", (day,), one=True)["n"]
    return m, total


def targets(day, prev_m):
    """Mục tiêu của một ngày, tính từ kết quả ngày gần nhất có số."""
    F = _F()
    c = F.cfg()
    g, plan = c["kpi_growth"] / 100, c["develop"] + c["series_eps"]
    out = {}
    for k, _, _, _, kind, cap, base in KPIS:
        y = prev_m.get(k)
        if kind == "plan":
            out[k] = c["yt_per_day"] if k == "posted" else cap if k == "lessons" else plan
        elif kind == "cap":
            out[k] = round(max(base, y + (cap - y) * g if y is not None and y < cap else y or 0), 1)
        else:
            v = max(base, y * (1 + g)) if y else base
            v = int(-(-v // 1)) if kind == "up" or kind == "step" else v
            top = c["drama_max"] if k == "drama" else cap
            out[k] = min(v, top) if kind == "step" else v
    return out


def prev_metrics(day, back=7):
    """Kết quả gần nhất trước ngày này, từng KPI một (số YouTube về chậm thì lấy của ngày trước nữa)."""
    out, r = {}, None
    for i in range(1, back + 1):
        r = rec(day_add(day, -i))
        for k, v in (r.get("m") or {}).items():
            if v is not None:
                out.setdefault(k, v)
    return out


def goal(day, subs):
    """Mốc nút bạc: còn mấy ngày, mỗi ngày cần thêm bao nhiêu người, theo tốc độ 7 ngày gần nhất thì tới hạn được bao nhiêu."""
    left = (datetime.fromisoformat(GOAL["by"]) - datetime.fromisoformat(day)).days
    if subs is None:
        return dict(GOAL, left=left)
    got = [x for x in ((rec(day_add(day, -i)).get("m") or {}).get("subs") for i in range(1, 8)) if x is not None]
    speed = round(sum(got) / len(got), 1) if got else None
    return dict(GOAL, left=left, now=subs, need=-(-max(0, GOAL["subs"] - subs) // max(1, left)), speed=speed, forecast=None if speed is None else int(subs + speed * max(0, left)),
                next=next((s for s in GOAL["steps"] if s > subs), None))


def pace(day):
    """Phần kế hoạch đáng lẽ đã xong lúc này: viết và duyệt xong trước 12 giờ, dựng xong trước 18 giờ, đăng theo khung giờ YouTube."""
    F = _F()
    a, b = bounds(day)
    if now() >= b:
        return {}
    h, c = (now() - a) / 3600, F.cfg()
    f = lambda x: round(max(0.0, min(1.0, x)), 3)
    w, day_part = f((h - 1) / 11), f(h / 24)
    return {"written": w, "approved": w, "drama": w, "trend": w, "views": day_part, "visits": day_part, "mai": day_part, "comments": day_part, "rendered": f((h - 2) / 16), "posted": f((h - c["yt_from"]) / max(1, c["yt_to"] - c["yt_from"]))}


def grade(m, t, p=None):
    """Điểm 0–100 từng KPI, từng trụ cột, tổng. KPI chưa có số thì không tính. p = nhịp trong ngày (chỉ cho hôm nay)."""
    ks = {}
    for k, *_ in KPIS:
        v, tg = m.get(k), t.get(k)
        if p and k in p:
            tg = tg * p[k] if tg else tg
            if not tg:
                continue
        if v is None or not tg or p and k == "lessons" and not v:
            continue
        ks[k] = round(min(100, 100 * v / tg))
    ps = {}
    for pk, *_ in PILLARS:
        xs = [ks[k[0]] for k in KPIS if k[1] == pk and k[0] in ks]
        if xs:
            ps[pk] = round(sum(xs) / len(xs))
    return {"kpi": ks, "pillar": ps, "total": round(sum(ps.values()) / len(ps)) if ps else None}


def refresh(day=None):
    """Đo lại hôm nay; lần đầu của ngày mới thì chốt sổ hôm qua. Gọi ở mỗi lượt cron và khi mở trang KPI."""
    F = _F()
    today = day or F.day_of()
    y = day_add(today, -1)
    if not rec(y).get("final") and (rec(y) or q("SELECT 1 x FROM film_scripts WHERE day=? LIMIT 1", (y,), one=True)):
        _one(y, True)
    return _one(today, False)


def _one(day, final):
    r = rec(day)
    m, total = measure(day)
    old = r.get("m") or {}
    for k in LATE:
        m[k] = old.get(k)
    before = [x["total_views"] for x in (rec(day_add(day, -i)) for i in range(1, 8)) if "total_views" in x]
    import film_youtube
    ch = film_youtube.channel_stats()
    if not final and ch.get("at"):
        r["subs_total"] = ch["subs"]
    if m["subs"] is None and "subs_total" in r:   # chưa có Analytics thì lấy số đăng ký của kênh trừ hôm trước
        b4 = [x["subs_total"] for x in (rec(day_add(day, -i)) for i in range(1, 8)) if "subs_total" in x]
        m["subs"] = max(0, r["subs_total"] - b4[0]) if b4 else None
    m["views"] = max(0, total - (before[0] if before else 0))
    r["t"] = targets(day, prev_metrics(day))
    r.update(m=m, total_views=total, s=grade(m, r["t"], None if final else pace(day)), at=now())
    if final:
        r["final"] = 1
    save(day, r)
    return r


def add_late(day, vals):
    """Số liệu YouTube Analytics về chậm: ghép vào ngày cũ rồi chấm lại."""
    r = rec(day)
    if r:
        r["m"].update(vals)
        r["s"] = grade(r["m"], r["t"], None if r.get("final") else pace(day))
        save(day, r)


# ------------------------------------------------------------------ ép tiến độ
def behind():
    """Đang trễ nhịp viết hoặc duyệt? → tổ biên kịch làm liền nhiều việc trong một lượt."""
    F = _F()
    day = F.day_of()
    p, c = pace(day), F.cfg()
    plan = c["develop"] + c["series_eps"]
    r = q("SELECT COALESCE(SUM(CASE WHEN status<>'idea' THEN 1 ELSE 0 END),0) w, COALESCE(SUM(CASE WHEN status IN ('approved','rendering','rendered') THEN 1 ELSE 0 END),0) a FROM film_scripts WHERE day=?", (day,), one=True)
    return min(r["w"], r["a"]) < plan * p.get("written", 1)


def weak(n=3):
    """KPI thấp nhất của ngày gần nhất có số, chỉ những cái tổ biên kịch sửa được. Tính theo mục tiêu HÔM NAY nên luôn có việc để cải thiện."""
    F = _F()
    day = F.day_of()
    pm = prev_metrics(day)
    if not pm:
        return []
    s = grade(pm, targets(day, pm))["kpi"]
    return [k for k in sorted((k for k in s if k in WRITE and s[k] < 100), key=lambda k: s[k])][:n]


def directive():
    """Đoạn "KPI phải kéo lên hôm nay", ghép vào đề bài của mọi lượt AI viết."""
    try:
        w = weak()
    except Exception as e:
        print(f"  (KPI phim: {type(e).__name__}: {e})")
        return ""
    return "\n\nKPI ĐANG THIẾU, TẬP HÔM NAY PHẢI KÉO LÊN\n" + "\n".join("- " + WRITE[k] for k in w) if w else ""


def drama_target(day):
    return targets(day, prev_metrics(day))["drama"]


# ------------------------------------------------------------------ giám khảo kịch bản, soi hình
JUDGE = """Bạn là giám khảo độc lập của một liên hoan hài ngắn ở Việt Nam. Bạn không quen người viết, không biết bản nháp trước, chỉ chấm kịch bản trước mặt như một khán giả khó tính đang lướt điện thoại.
Mốc điểm: 50 = nhạt, lướt qua; 65 = đáng đăng; 75 = tốt, muốn gửi bạn bè; 85 = xuất sắc, hiếm; trên 90 gần như không bao giờ.
Chấm riêng từng mặt, không cho các mặt bằng điểm nhau theo thói quen:
joke = buồn cười thật; hook = câu đầu có giữ được người đang lướt không; talk = lời thoại tự nhiên, đúng giọng từng nhân vật; smart = cú lật thông minh, gài và gọi lại chi tiết; brand = đúng Linh háu ăn lanh mồm, Mai lễ phép thật thà, vai trợ lý lộ ra tự nhiên, không giống quảng cáo."""


def judge(title, body):
    """Chấm một kịch bản hoàn chỉnh. Trả {joke,hook,talk,smart,brand,note} và điểm tổng."""
    F = _F()
    txt = "\n".join(f"{ {'L': 'LINH', 'M': 'MAI'}.get(x['who']) or x.get('role') or 'NGƯỜI KHÁC'}: {x['say']}" + (f" [bảng hiện: {x['card']['title']} — {'; '.join(x['card']['items'])}]" if x.get("card") else "") for x in body["lines"])
    d = F._ai(JUDGE, f"Tên tập: {title}\n{txt}\n\nTrả về DUY NHẤT JSON: " + '{"joke":0,"hook":0,"talk":0,"smart":0,"brand":0,"note":"điểm yếu lớn nhất và cách sửa cụ thể, ≤40 từ"}', 700, 60)
    qc = {k: F._int(d.get(k), 1, 100, 0) for k in ("joke", "hook", "talk", "smart", "brand")}
    if not all(qc.values()):
        raise ValueError("Giám khảo AI chấm thiếu")
    qc["note"] = F._s(d.get("note"), 300)
    return qc, round(.32 * qc["joke"] + .22 * qc["hook"] + .2 * qc["talk"] + .18 * qc["smart"] + .08 * qc["brand"])


def step_look():
    """AI đạo diễn hình xem 6 khung của mỗi video vừa dựng (tối đa 4 video một lượt), chấm hình và nhận diện."""
    import base64
    import urllib.request
    from media import media_signed_url
    F = _F()
    todo = []
    for v in q("SELECT id, title, files FROM film_videos WHERE status='review' AND created_at>? ORDER BY id LIMIT 60", (now() - 3 * 86400,)):
        f = F._jl(v["files"], {})
        if f.get("sheet") and "look" not in (f.get("qc") or {}) and (f.get("qc") or {}).get("look_tries", 0) < 3:
            todo.append((v, f))
    if not todo:
        return None
    todo, content = todo[:4], []
    for v, f in todo:   # ghi lượt thử trước: ảnh hỏng thì không kẹt mãi
        f["qc"] = dict(f.get("qc") or {}, look_tries=(f.get("qc") or {}).get("look_tries", 0) + 1)
        ex("UPDATE film_videos SET files=? WHERE id=?", (F._dj(f), v["id"]))
    for v, f in todo:
        with urllib.request.urlopen(media_signed_url(f["sheet"].replace("/media/", "", 1)), timeout=40) as r:
            content += [{"type": "text", "text": f"VIDEO [{v['id']}] {v['title']}"},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(r.read(4 << 20)).decode()}}]
    content.append({"type": "text", "text": 'Mỗi ảnh là 6 khung theo thứ tự thời gian của một video dọc. Chấm từng video. Trả về DUY NHẤT JSON: '
                    '{"videos":[{"id":0,"pic":0,"text":0,"brand":0,"note":"lỗi rõ nhất nhìn thấy được, ≤25 từ, không có thì để trống"}]}'})
    d = F._ai("Bạn là đạo diễn hình ảnh khó tính của kênh X24 Comedy. Chấm 0-100, 70 = đăng được, 85 = đẹp. pic = bố cục, ánh sáng, mặt nhân vật rõ, không méo, không bị che, các khung có thay đổi. "
              "text = phụ đề, bảng minh hoạ đọc được trên điện thoại, không đè lên mặt, không tràn khung. brand = thấy rõ dấu hiệu X24 COMEDY, Linh là cô gái người thật, áo phông xanh lá hoặc trắng (không phải hoạt hình), "
              "Mai là trợ lý 3D, khung cuối có tên chương trình và xanh24.com. Chỉ nói lỗi thật sự nhìn thấy.", content, 1200, 120, backup=True)
    got = {F._int(x.get("id"), 0, 1 << 40): x for x in (d.get("videos") if isinstance(d.get("videos"), list) else []) if isinstance(x, dict)}
    n = 0
    for v, f in todo:
        x = got.get(v["id"])
        if not x or not F._int(x.get("pic"), 0, 100):
            continue
        pic, text = F._int(x.get("pic"), 1, 100), F._int(x.get("text"), 1, 100, 1)
        f["qc"].update(look=round(.6 * pic + .4 * text), brand=F._int(x.get("brand"), 1, 100, 1), note=F._s(x.get("note"), 200))
        ex("UPDATE film_videos SET files=? WHERE id=?", (F._dj(f), v["id"]))
        n += 1
    F.auto_approve()
    return {"step": "look", "n": n}


# ------------------------------------------------------------------ xu hướng
def trends(day):
    F = _F()
    return F._jl(F.meta("trend:" + day), [])


def step_trend(day):
    """Mỗi ngày một lần: tìm chuyện người Việt đang quan tâm + tiêu đề video hài đang nhiều người xem → 8 chủ đề an toàn cho tổ biên kịch.
    Chỉ lấy chủ đề đời thường; không lấy miếng hài, câu chữ của kênh khác."""
    import film_youtube
    import sb_mai
    import ai_usage
    F = _F()
    if F.ai_spent() >= F.cfg()["ai_budget"]:
        return None
    try:
        tops = film_youtube.hot_titles()
    except Exception as e:
        print(f"  (Xưởng phim: xu hướng YouTube {type(e).__name__}: {e})")
        tops = []
    today = datetime.now(ICT)
    msgs = [{"role": "user", "content": f"Hôm nay {today:%d/%m/%Y}. Tìm trên mạng xem tuần này người trẻ ở Hà Nội và Việt Nam đang bàn chuyện đời thường gì (thời tiết, dịp lễ, giá cả, công sở, ăn uống, du lịch, thói quen mới, trào lưu nói chuyện)."
             + ("\nTiêu đề video ngắn hài nhiều người xem mấy ngày qua, chỉ để đoán khán giả đang thích chủ đề nào, không được chép:\n" + "\n".join("- " + t for t in tops[:30]) if tops else "")
             + '\n\nChọn 8 chủ đề hợp để làm hài sạch. Loại: chính trị, tai nạn, thiên tai, bệnh tật, án mạng, đời tư nghệ sĩ, tôn giáo, thương hiệu. Không nêu tên người thật.\n'
               'Trả về DUY NHẤT JSON: {"trends":[{"topic":"chủ đề, ≤10 từ","why":"vì sao đang được quan tâm, ≤15 từ","angle":"góc hài cho Linh và Mai, ≤25 từ"}]}'}]
    body = {"_feature": "film_studio", "model": ai_usage.model_for("film", "claude-sonnet-5-6"), "max_tokens": 4000, "system": "Bạn là người săn xu hướng cho kênh hài ngắn X24 Comedy ở Việt Nam.", "messages": msgs,
            "tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": 4}]}
    text = ""
    for _ in range(4):
        try:
            j = sb_mai._claude(body, timeout=110)
        except sb_mai.AIError as e:   # model không nhận bản công cụ mới → bản cơ bản
            if "web_search_20260318" not in str(e) or body["tools"][0]["type"] != "web_search_20260318":
                raise
            body["tools"] = [dict(body["tools"][0], type="web_search_20250305")]
            j = sb_mai._claude(body, timeout=110)
        text = "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")
        if j.get("stop_reason") != "pause_turn":
            break
        body["messages"] = body["messages"] + [{"role": "assistant", "content": j["content"]}]
    d = sb_mai._json_from(text)
    out = []
    for x in (d.get("trends") if isinstance(d, dict) and isinstance(d.get("trends"), list) else [])[:10]:
        if isinstance(x, dict) and F._s(x.get("topic"), 80) and not F.BANNED.search(" ".join(str(x.get(k) or "") for k in ("topic", "angle"))):
            out.append({k: F._s(x.get(k), 200) for k in ("topic", "why", "angle")})
    F.set_meta("trend:" + day, F._dj(out[:8]))
    return {"step": "trend", "n": len(out[:8])}


# ------------------------------------------------------------------ trang
@fkpi.route("/films/mai")
def films_to_mai():
    """Nút Hỏi Mai ở trang Films: đếm rồi chuyển sang ô chat."""
    F = _F()
    if F.enabled():
        try:
            bump("mai")
        except Exception as e:
            print(f"  (KPI phim: {type(e).__name__}: {e})")
    r = redirect("/guest/")
    r.headers["Cache-Control"] = "no-store"
    return r


PUSH = [("push_steps", "Việc làm thêm trong lượt vì trễ nhịp"), ("push_fix", "Kịch bản dưới chuẩn được trả về viết lại"), ("push_more", "Kịch bản viết bù cho bản bị loại"),
        ("render_fail", "Lần dựng lỗi, tự dựng lại"), ("look_hold", "Video bị giữ lại vì hình chưa đạt")]


@fkpi.route("/api/admin/studio/kpi")
@require("users.manage")
def admin_kpi():
    F = _F()
    if not F.enabled():
        return jsonify(enabled=False)
    import film_youtube
    today = F.day_of()
    r = refresh()
    days = [dict(day=d, **{k: x.get(k) for k in ("m", "t", "s", "final", "total_views")}) for d, x in ((day_add(today, -i), rec(day_add(today, -i))) for i in range(29, -1, -1)) if x]
    return jsonify(enabled=True, today=today, now=r, pace=pace(today), days=days, growth=F.cfg()["kpi_growth"],
                   pillars=[{"key": k, "name": n, "desc": d} for k, n, d in PILLARS],
                   kpis=[{"key": k, "pillar": p, "name": n, "unit": u, "kind": kd, "late": k in LATE} for k, p, n, u, kd, _, _ in KPIS],
                   weak=[{"key": k, "do": WRITE[k]} for k in weak()], trends=trends(today),
                   push=[{"name": n, "today": count(k, today), "yesterday": count(k, day_add(today, -1))} for k, n in PUSH],
                   channel=film_youtube.channel_stats(), goal=goal(today, film_youtube.channel_stats().get("subs")), analytics=film_youtube.analytics_state())
