"""Câu gợi ý của Mai theo giờ trên máy người dùng và theo thói quen của chính họ (Giang 24/12/2026).

Thói quen chỉ là NHÓM việc hay nhờ (dòng nhạc, tin, thời tiết, phim, ăn uống, sự kiện) đếm từ các cuộc trò chuyện của chính tài khoản đó;
không lấy lại nguyên câu đã hỏi, không đụng tới câu về sức khoẻ, nỗi buồn, chăm sóc người thân. Khách chưa đăng nhập: chỉ tính trong cuộc trò chuyện đang mở.
Truyện ma không tự gợi ý cho người cao tuổi, trừ khi chính họ hay nghe.
"""
import json
import re
import time

from db import now, q

ICT_MIN = 420
_mem = {}  # uid → (lúc đọc, [câu]) nhớ tạm 10 phút

# khung giờ: (từ giờ, mã)
SLOTS = [(5, "sang"), (9, "ngay"), (11, "trua"), (14, "chieu"), (17, "toi"), (22, "khuya")]
NEWS, WEATHER = "Đọc tin thời sự hôm nay cho tôi nghe", "Hôm nay thời tiết thế nào?"
FILM, EVENT, COMEDY = "Tối nay xem phim gì, rạp nào chiếu?", "Cuối tuần này Hà Nội có sự kiện gì?", "Cho mình xem phim hài X24 Comedy"
MOVIE = "Gợi ý phim hay hôm nay cho mình"
NIGHT, GHOST, CALM = "Mở truyện đêm khuya", "Mở truyện ma Đình Soạn", "Mở nhạc êm dễ ngủ"
BY_SLOT = {"sang": [NEWS, WEATHER, "Gợi ý quán ăn sáng ngon gần đây", "Mở nhạc trẻ"], "ngay": ["Gợi ý chỗ cà phê yên tĩnh", "Mở nhạc lofi chill", NEWS],
           "trua": ["Trưa nay ăn gì ngon gần đây?", CALM, NEWS], "chieu": ["Gợi ý chỗ cà phê yên tĩnh", "Mở nhạc trẻ", EVENT],
           "toi": [MOVIE, FILM, "Tối nay ăn gì ngon gần đây?", COMEDY, "Mở nhạc bolero xưa cho tôi nghe", "Mở nhạc remix"], "khuya": [NIGHT, MOVIE, GHOST, CALM, "Mở nhạc lofi chill"]}
ELDER = {"sang": [NEWS, WEATHER, "Mở nhạc dưỡng sinh"], "ngay": ["Mở cải lương xưa", "Mở dân ca ba miền", NEWS], "trua": [CALM, "Mở nhạc sáo trúc", NEWS],
         "chieu": ["Mở cải lương xưa", "Mở nhạc bolero xưa cho tôi nghe", "Mở quan họ Bắc Ninh"], "toi": [NEWS, MOVIE, "Mở cải lương xưa", "Mở nhạc bolero xưa cho tôi nghe"], "khuya": [NIGHT, CALM, "Mở ngâm thơ"]}
HELLO = {"sang": "Chào buổi sáng, bạn muốn nghe tin mới hay xem thời tiết hôm nay không?", "ngay": "Bạn cần Mai tìm chỗ nào, hay mở chút nhạc nhẹ để làm việc?", "trua": "Đến giờ trưa rồi, để Mai gợi ý chỗ ăn ngon hay mở nhạc êm cho bạn nghỉ nhé.",
         "chieu": "Buổi chiều rồi, bạn muốn tìm quán cà phê hay nghe nhạc một lát không?", "toi": "Buổi tối rồi, bạn muốn xem phim, nghe nhạc hay tìm chỗ ăn ngon?", "khuya": "Khuya rồi, bạn muốn nghe truyện đêm khuya hay nhạc êm dễ ngủ không?"}
_KINDS = [(re.compile(p, re.I), s, n) for p, s, n in [
    (r"x24 comedy", COMEDY, "xem phim hài"), (r"gợi ý phim|phim .*(?:hay|hot)\b(?!.*rạp)|mở phim", MOVIE, "xem phim"), (r"\bphim\b|rạp", FILM, "tìm phim"), (r"thời tiết|có mưa|nhiệt độ", WEATHER, "xem thời tiết"), (r"sự kiện|lễ hội|hoà nhạc|triển lãm", EVENT, "tìm sự kiện"),
    (r"cà phê|cafe", "Gợi ý chỗ cà phê yên tĩnh", "tìm quán cà phê"), (r"ăn (?:gì|sáng|trưa|tối)|quán ăn|món|phở|bún|foodtour", "Gợi ý món ngon gần đây", "tìm món ngon")]]


def offset(raw):
    """Số phút lệch UTC máy người dùng báo (header X-Tz). Sai hoặc thiếu → giờ Việt Nam."""
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return ICT_MIN
    return v if -720 <= v <= 840 else ICT_MIN


def slot(t, off):
    h = int((t + off * 60) // 3600 % 24)
    return next((c for a, c in reversed(SLOTS) if h >= a), "khuya")


def _asked(uid):
    """[(lúc hỏi, câu hỏi, đang nói chuyện với người cao tuổi)] của tài khoản trong 60 ngày."""
    c = _mem.get(uid)
    if c and time.time() - c[0] < 600:
        return c[1]
    out = []
    for r in q("SELECT msgs FROM x24_guest_chats WHERE account_id=? AND updated_at>? ORDER BY updated_at DESC LIMIT 15", (uid, now() - 60 * 86400)):
        out += _msgs(r["msgs"])
    if len(_mem) > 2000:
        _mem.clear()
    _mem[uid] = (time.time(), out[:300])
    return _mem[uid][1]


def _msgs(raw):
    try:
        ms = json.loads(raw or "[]") if isinstance(raw, str) else raw or []
    except ValueError:
        return []
    return [(int(m.get("t") or 0), str(m["q"])[:200], bool(m.get("eld"))) for m in ms if isinstance(m, dict) and m.get("q") and m.get("src") == "web" and not (m.get("quiet") or m.get("care") or m.get("tel"))]


def _what(question):
    """(câu gợi ý, cách gọi) của nhóm việc trong câu hỏi, None khi không thuộc nhóm nào."""
    import mai_music
    import mai_news
    w = mai_music.wants(question) if mai_music.enabled() else None
    if w:
        if w["art"]:
            return f"Mở nhạc {w['art'][0]}", f"nghe {w['art'][0]}"
        if w["topic"]:
            n = mai_music.name_of(w["topic"])
            return f"Mở {n}", f"nghe {n}"
        return None
    if mai_news.enabled() and mai_news.wants(question):
        return NEWS, "nghe tin thời sự"
    return next(((s, n) for p, s, n in _KINDS if p.search(question)), None)


def habits(asked, here, off):
    """Việc hay nhờ, nhiều nhất trước: cùng khung giờ tính 2 điểm, khung khác 1 điểm, từ 3 điểm mới coi là thói quen."""
    pts = {}
    for t, text, _ in asked:
        w = _what(text)
        if w:
            p = pts.setdefault(w[0], [0, w[1], 0])
            same = slot(t, off) == here
            p[0] += 2 if same else 1
            p[2] += same
    return sorted(((n, s, name, same) for s, (n, name, same) in pts.items() if n >= 3), key=lambda x: (-bool(x[3]), -x[0]))[:3]


def build(base, uid=None, msgs=None, tz=None, t=None, person=None):
    """{"suggested": [...], "hello": câu mời theo giờ hoặc theo thói quen}."""
    import mai_care
    import mai_music
    import mai_news
    t, off = t or now(), offset(tz)
    here = slot(t, off)
    asked = (_asked(uid) if uid else []) + [x for x in _msgs(msgs)[-40:]]
    asked = list(dict.fromkeys(asked))
    elder = bool((person or {}).get("elder")) or sum(1 for x in asked[:30] if x[2]) >= 2
    hb = habits(asked, here, off)
    mine = [s for _, s, _, _ in hb][:2]
    now_ = (ELDER if elder else BY_SLOT)[here]
    out = mine + now_
    out = out[:1] + (mai_care.SUGGEST if mai_care.enabled() else []) + out[1:] + base  # điện thoại chỉ thấy câu đầu: dành cho giờ này, thói quen này
    music, news = mai_music.enabled(), mai_news.enabled()
    import mai_films
    if not mai_films.enabled():
        out = [s for s in out if s != MOVIE]
    elif uid and MOVIE in out:  # thể loại đã nhớ → mời đúng thể loại
        fav = mai_films.favourite(uid)
        if fav:
            out[out.index(MOVIE)] = f"Gợi ý phim {mai_films._NAME[fav]} hay hôm nay"
    out = [s for s in dict.fromkeys(out) if (music or not s.startswith("Mở ")) and (news or s != NEWS)]
    hello = HELLO[here]
    if hb and hb[0][3]:
        hello = f"Giờ này bạn hay {hb[0][2]}, Mai giúp bạn luôn nhé? Bấm câu đầu tiên bên dưới là được." if out and out[0] == hb[0][1] else f"Giờ này bạn hay {hb[0][2]}, Mai giúp bạn luôn nhé?"
    elif not music and here in ("ngay", "trua", "chieu", "toi", "khuya"):
        hello = ""
    pro = (person or {}).get("pronoun") or "bạn"
    hello = re.sub(r"\bbạn\b", pro, re.sub(r"^Bạn\b", pro.capitalize(), hello))
    return {"suggested": out[:12], "hello": hello}
