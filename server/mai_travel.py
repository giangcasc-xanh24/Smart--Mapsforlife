"""Mai tư vấn du lịch: khách hỏi về một điểm đến (Sa Pa, Đà Lạt, Hạ Long…) → Mai trò chuyện như người bạn đã hiểu nơi đó.

Khách không phải chờ: nơi chưa có bản tin → Mai trả lời ngay bằng thời tiết thật + hiểu biết chung, trang gọi tiếp một phiếu có chữ ký
(job) để tìm bản tin + ảnh rồi gắn vào thẻ. (Trước 22/12/2026 khách phải chờ 30–45 giây.)
Một câu trả lời gồm:
  - thời tiết thật lúc này (Open-Meteo, server/x24_weather.py) + câu nhận xét;
  - "bản tin điểm đến" tìm trên mạng (Claude + web_search): mùa đẹp, điều đặc biệt thời điểm này, điểm chơi, món ngon,
    phương tiện từ Hà Nội (thời gian, giá tham khảo), bài viết gần đây (chỉ giữ link có thật trong kết quả tìm kiếm).
    Lưu trong settings theo từng điểm đến TRAVEL_TTL giây (mặc định 3 ngày) để không tìm lại mỗi câu hỏi;
  - ảnh có giấy phép tự do (Wikimedia Commons / Openverse, chép về kho ảnh của mình, ghi công tác giả);
  - tour / ưu đãi của đối tác đang chạy nhắc tới nơi đó (server/mai_offers.py) để upsell;
  - lời trò chuyện ấm áp do AI viết dựa trên đúng các dữ liệu trên (model rẻ, có dự phòng Gemini/Groq).
AI lỗi → vẫn trả lời bằng thời tiết + bản tin đã có. Env: XANH24_TRAVEL=0 tắt; TRAVEL_TTL; MAI_TRAVEL_SEARCHES (mặc định 3).
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from db import get_setting, set_setting

VN_TZ = timezone(timedelta(hours=7))
TRAVEL_RE = re.compile(
    r" (du lich|di choi|choi gi|co gi (choi|hay|dep|an|vui|thu vi|noi tieng)|an gi|mon gi|dac san|mua nao|thoi diem nao|luc nao dep|"
    r"nen di|co nen di|muon di|dinh di|sap di|bang gi|di (xe|tau|may bay|xe khach|limousine|o to|xe may)|bao xa|may tieng|phuot|"
    r"nghi duong|check in|san may|ngam|tham quan|trai nghiem|lich trinh|kinh nghiem|review|homestay|khach san|resort|tour|"
    r"len (do|day|kia) (choi|di)|cuoi tuan (nay )?(di|nen|o dau)) ")
HOME = ("ha noi",)  # nơi khách đang ở: câu "Hà Nội có gì chơi" đi theo luồng địa điểm Hà Nội sẵn có
POPULAR = ["Sa Pa", "Hạ Long", "Ninh Bình", "Đà Lạt", "Mộc Châu", "Hà Giang", "Tam Đảo", "Phú Quốc", "Đà Nẵng", "Hội An", "Cát Bà", "Nha Trang"]
_gen_lock = threading.Lock()
_mem = {}


def enabled():
    return os.environ.get("XANH24_TRAVEL", "1") != "0"


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def _key(label):
    return "travel:" + re.sub(r"[^a-z0-9]+", "-", _norm(label).strip())


def _dest(n):
    import x24_weather
    for keys, label, la, ln in x24_weather.CITIES:
        hit = [k for k in keys if f" {k} " in n]
        if hit:
            if any(f" {h} " in f" {keys[0]} " for h in HOME):
                return None, None
            return (label, la, ln), hit[0]
    return None, None


def dest_in(question):
    """Điểm đến du lịch nhắc trong câu (bảng địa danh dựng sẵn) → (tên, lat, lng) hoặc None."""
    return _dest(_norm(question))[0]


def detect(question, hist=None):
    """Câu hỏi về một điểm du lịch (không cần AI): có tên điểm đến + ý đi chơi / thời tiết ở đó.
    Hỏi tiếp chỗ ở / tour / lịch trình mà không nhắc lại tên ("khách sạn nào ổn?") → lấy điểm đến của câu trước (khi bật mai_stay)."""
    if not enabled():
        return None
    n = _norm(question)
    d, k = _dest(n)
    if not d:
        try:
            import mai_stay
            if mai_stay.enabled() and mai_stay.wants(question) and hist:
                for h in reversed(list(hist)[-2:]):
                    hd = _dest(_norm((h or {}).get("q") if isinstance(h, dict) else ""))[0]
                    if hd:
                        return hd
        except Exception as e:
            print(f"  (mai travel follow-up: {type(e).__name__}: {e})")
        return None
    import x24_weather
    go = re.search(rf" (di|ra|len|vao|toi|den|ve) {re.escape(k)} ", n)  # "đi Hạ Long…", "lên Sa Pa…"
    return d if (go or TRAVEL_RE.search(n) or x24_weather.is_weather(question)) else None


# ------------------------------------------------------------------ bản tin điểm đến (tìm web, lưu vài ngày)
BRIEF_SYSTEM = """Bạn là biên tập viên du lịch của Xanh24 Go! (Hà Nội). Dùng công cụ tìm kiếm để lấy thông tin MỚI và đúng về điểm đến,
ưu tiên bài viết, tin tức du lịch tiếng Việt trong vài tháng gần đây (báo lớn, trang du lịch chính thống).
Chỉ trả lời MỘT khối JSON, không giải thích:
{"best_time": "mùa / tháng đẹp nhất và vì sao, 1 câu",
 "now": "điều đặc biệt ở đó đúng thời điểm này trong năm (mùa gì, lễ hội, cảnh gì đang đẹp), 1–2 câu, gợi cảm xúc muốn đi",
 "highlights": ["điểm chơi / trải nghiệm nổi bật, mỗi mục ≤ 12 từ", "...tối đa 5"],
 "food": ["món ngon nên thử, ≤ 8 từ", "...tối đa 4"],
 "transport": [{"mode": "phương tiện (xe giường nằm, limousine, tàu hoả, máy bay, ô tô tự lái...)", "from": "Hà Nội",
                "time": "thời gian đi", "price": "giá tham khảo một chiều", "note": "điểm đón / lưu ý ngắn"}],
 "tips": ["kinh nghiệm thực tế người đi về hay chia sẻ, ≤ 20 từ", "...tối đa 3"],
 "recent": [{"title": "tiêu đề bài viết", "url": "đường link đúng như trong kết quả tìm kiếm", "source": "tên báo/trang", "date": "dd/mm/yyyy nếu có"}],
 "image_query": "từ khoá tiếng Anh để tìm ảnh phong cảnh đẹp nhất của nơi này, vd 'Sapa rice terraces'"}
Quy tắc: không bịa link, số liệu giá phải là khoảng tham khảo có trong nguồn; tối đa 3 phương tiện, 3 bài viết.
Không có thông tin thì để mảng rỗng."""


def _clip(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _clean_brief(d, found):
    import mai_shop
    d = d if isinstance(d, dict) else {}
    lst = lambda k, n, m: [_clip(x, m) for x in (d.get(k) or []) if isinstance(x, str) and _clip(x, m)][:n]
    tr = []
    for t in d.get("transport") or []:
        if isinstance(t, dict) and _clip(t.get("mode"), 60):
            tr.append({k: _clip(t.get(k), 80) for k in ("mode", "from", "time", "price", "note")})
    rec = []
    for r in d.get("recent") or []:
        if not isinstance(r, dict):
            continue
        u = mai_shop._norm_url(r.get("url"))
        if u and u in found:  # chỉ giữ link có thật trong kết quả tìm kiếm
            rec.append({"title": _clip(r.get("title") or found[u]["title"], 120), "url": found[u]["url"], "source": _clip(r.get("source"), 40),
                        "date": _clip(r.get("date"), 12)})
    return {"best_time": _clip(d.get("best_time"), 240), "now": _clip(d.get("now"), 360), "highlights": lst("highlights", 5, 80),
            "food": lst("food", 4, 60), "transport": tr[:3], "tips": lst("tips", 3, 160), "recent": rec[:3],
            "image_query": _clip(d.get("image_query"), 60)}


def _search_brief(label):
    """Gọi AI có tìm web. Lỗi → sb_mai.AIError."""
    import ai_usage
    import mai_shop
    import sb_mai
    today = datetime.now(VN_TZ).strftime("%d/%m/%Y")
    msgs = [{"role": "user", "content": f"Điểm đến: {label} (Việt Nam). Hôm nay: {today}. Viết bản tin cho khách ở Hà Nội đang muốn đi chơi."}]
    body = {"_feature": "mai_travel_brief", "model": ai_usage.model_for("shop", sb_mai._chat_model()), "max_tokens": 4000,
            "output_config": {"effort": "low"}, "system": BRIEF_SYSTEM, "messages": msgs,
            "tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": int(os.environ.get("MAI_TRAVEL_SEARCHES", "3"))}]}
    found, cited, text = {}, [], ""
    for _ in range(4):
        try:
            j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_TRAVEL_TIMEOUT", "90")))
        except sb_mai.AIError as e:  # model không nhận bản công cụ mới → dùng bản cơ bản
            if "web_search_20260318" not in str(e) or body["tools"][0]["type"] != "web_search_20260318":
                raise
            body = dict(body, tools=[dict(body["tools"][0], type="web_search_20250305")])
            j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_TRAVEL_TIMEOUT", "90")))
        content = j.get("content") or []
        mai_shop._collect(content, found, cited)
        text = "".join(b.get("text") or "" for b in content if b.get("type") == "text")
        if j.get("stop_reason") != "pause_turn":
            break
        msgs = msgs + [{"role": "assistant", "content": content}]
        body = dict(body, messages=msgs)
    return _clean_brief(sb_mai._json_from(text) or {}, found)


def _image(label, query):
    """Ảnh phong cảnh có giấy phép tự do, chép về kho ảnh của mình. Lỗi / không có → None."""
    import mai_cards
    for qq in dict.fromkeys([q for q in (query, f"{label} Vietnam landscape", label) if q]):
        try:
            items = mai_cards.search_images(qq, limit=8)
        except Exception as e:
            print(f"  (mai travel: tìm ảnh {qq!r} lỗi: {type(e).__name__}: {e})")
            continue
        if not items:
            continue
        ok = mai_cards.ai_fit(label, items, k=6, rules=(
            f"Bạn chọn ảnh bìa cho bài gợi ý du lịch {label} (Việt Nam). Ảnh đạt: phong cảnh, thiên nhiên, kiến trúc, con người sinh hoạt "
            f"đặc trưng đúng {label}; ảnh thật, đẹp, sáng. Loại: bản đồ, logo, ảnh có chữ lớn, áp phích, ảnh mờ tối, nơi khác. "
            'Chỉ trả lời JSON: {"ok":[chỉ số ảnh đạt, ảnh đẹp nhất đứng đầu]}. Không có ảnh đạt thì {"ok":[]}.'))
        order = ok if ok is not None else list(range(len(items)))  # không gọi được AI duyệt ảnh → lấy theo thứ tự nguồn
        for i in order[:2]:
            it = items[i]
            try:
                saved = mai_cards._save_img(mai_cards._fetch_image(it["url"]))
            except Exception as e:
                print(f"  (mai travel: chép ảnh lỗi: {type(e).__name__}: {e})")
                continue
            return {"url": saved["url"], "thumb": saved.get("thumb") or saved["url"],
                    "credit": {k: it.get(k) or "" for k in ("title", "author", "license", "license_url", "page", "source")}}
    return None


def brief(label, make=True):
    """Bản tin điểm đến đã lưu (còn hạn) hoặc tìm mới. make=False → chỉ đọc. Không có → None."""
    key = _key(label)
    ttl = int(os.environ.get("TRAVEL_TTL", str(3 * 86400)))
    m = _mem.get(key)
    if m and time.time() - m["at"] < ttl:
        return m
    try:
        raw = get_setting(key)
        d = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        d = None
    if isinstance(d, dict) and time.time() - (d.get("at") or 0) < ttl:
        _mem[key] = d
        return d
    if not make:
        return d if isinstance(d, dict) else None
    import sb_mai
    if not sb_mai.ai_key():
        return d if isinstance(d, dict) else None
    with _gen_lock:  # hai khách hỏi cùng lúc: chỉ tìm một lần
        m = _mem.get(key)
        if m and time.time() - m["at"] < ttl:
            return m
        try:
            nb = _search_brief(label)
        except Exception as e:
            print(f"  (mai travel: bản tin {label} lỗi: {type(e).__name__}: {e})")
            return d if isinstance(d, dict) else None
        old_img = (d or {}).get("image") if isinstance(d, dict) else None
        nb["image"] = old_img or _image(label, nb.get("image_query"))
        nb["place"], nb["at"] = label, int(time.time())
        try:
            set_setting(key, json.dumps(nb, ensure_ascii=False))
        except Exception as e:
            print(f"  (mai travel: lưu bản tin lỗi: {type(e).__name__}: {e})")
        if len(_mem) > 200:
            _mem.clear()
        _mem[key] = nb
        return nb


def job(label, scope):
    """Phiếu tìm bản tin có chữ ký (khách không tự tạo được → không lạm dụng chi phí tìm web)."""
    import mai_shop
    return mai_shop.job({"travel": label}, scope)


def read_job(tok, scope):
    import mai_shop
    d = mai_shop.read_job(tok, scope)
    label = (d or {}).get("travel")
    return label if isinstance(label, str) and label.strip() else None


def fresh(b):
    return bool(b) and time.time() - (b.get("at") or 0) < int(os.environ.get("TRAVEL_TTL", str(3 * 86400)))


def card(label, b, lang="vi"):
    """Thẻ điểm đến cho trang Khách / kiosk."""
    b = b or {}
    img = b.get("image") or {}
    return {"place": label, "image": img.get("url") or "", "thumb": img.get("thumb") or "", "credit": img.get("credit") or None,
            "best_time": b.get("best_time") or "", "now": b.get("now") or "", "highlights": b.get("highlights") or [],
            "food": b.get("food") or [], "transport": b.get("transport") or [], "recent": b.get("recent") or []}


# ------------------------------------------------------------------ lời trò chuyện
TALK_SYSTEM = """Bạn là Mai, trợ lý du lịch thân thiện của Xanh24 Go! ở Hà Nội. Khách đang hỏi về một điểm đến.
Viết như một người bạn từng đi nhiều, ấm áp, tự nhiên, xưng "Mai", gọi khách đúng như HỒ SƠ KHÁCH (không có thì "anh/chị").
Nhiệm vụ, theo thứ tự, 4–7 câu, không gạch đầu dòng, không markdown:
1. Đáp đúng điều khách hỏi trước (vd hỏi lạnh không thì nói nhiệt độ thật).
2. Gợi cảm xúc: điều đặc biệt ở đó lúc này / cuối tuần này (cảnh, mùa, trải nghiệm), chia sẻ cảm nhận mà khách du lịch hay kể
   ("nhiều bạn đi về kể…"). KHÔNG bịa chuyện bản thân Mai đã đi.
3. Gợi ý cách đi phù hợp (phương tiện, thời gian, giá tham khảo) nếu DỮ LIỆU có.
4. Nếu DỮ LIỆU có ƯU ĐÃI ĐỐI TÁC: mời khách xem tour / ưu đãi bên dưới một cách tự nhiên, nêu tên 1 ưu đãi hợp nhất.
   Không có ưu đãi thì mời khách hỏi Mai lên lịch trình. Không bao giờ bịa tên tour, giá, khuyến mãi.
Chỉ dùng số liệu thời tiết, giá, giờ trong DỮ LIỆU. Kiến thức chung về nơi đó (cảnh đẹp, món ăn) được dùng.
Chỉ trả lời JSON: {"text": "lời Mai", "choices": [{"emoji": "1 emoji", "label": "≤ 26 ký tự", "ask": "câu khách sẽ hỏi tiếp"}]}
choices: 2–3 câu hỏi tiếp hấp dẫn (lịch trình 2 ngày, đi bằng gì, ăn gì, chỗ ở...). lang=en → viết tiếng Anh."""


KIOSK_NOTE = """
ĐANG NÓI TRÊN MÀN HÌNH CÔNG CỘNG TRONG TOÀ NHÀ: tối đa 3 câu, dưới 70 từ (vẫn đủ: thời tiết, điều hấp dẫn, mời xem tour nếu có);
gọi "anh/chị"; nhắc khách quét mã QR trên thẻ để xem chi tiết trên điện thoại."""


def _ctx(label, wa, b, offers, lang, stay_line=""):
    lines = [f"ĐIỂM ĐẾN: {label}", f"HÔM NAY: {datetime.now(VN_TZ).strftime('%A %d/%m/%Y')} (giờ Hà Nội)"]
    if wa and wa.get("text"):
        lines.append("THỜI TIẾT THẬT (Open-Meteo): " + wa["text"])
    if b:
        for k, t in (("now", "THỜI ĐIỂM NÀY"), ("best_time", "MÙA ĐẸP")):
            if b.get(k):
                lines.append(f"{t}: {b[k]}")
        for k, t in (("highlights", "ĐIỂM CHƠI"), ("food", "MÓN NGON"), ("tips", "KINH NGHIỆM")):
            if b.get(k):
                lines.append(f"{t}: " + "; ".join(b[k]))
        if b.get("transport"):
            lines.append("ĐI LẠI: " + "; ".join(" ".join(x for x in (t.get("mode"), "từ " + t["from"] if t.get("from") else "", t.get("time"),
                                                                     t.get("price"), t.get("note")) if x) for t in b["transport"]))
    else:
        lines.append("BẢN TIN ĐIỂM ĐẾN: đang tìm, sẽ hiện ở thẻ bên dưới sau ít giây. Lúc này dùng hiểu biết chung chắc chắn về nơi đó; "
                     "nêu phương tiện và thời gian đi ước chừng, không nêu giá.")
    if stay_line:
        lines.append(stay_line)
    if offers:
        lines.append("ƯU ĐÃI ĐỐI TÁC (hiện thành thẻ bên dưới): " + "; ".join(o["title"] + (f" ({o['sub']})" if o.get("sub") else "") for o in offers))
    else:
        lines.append("ƯU ĐÃI ĐỐI TÁC: chưa có")
    return "\n".join(lines)


def _talk(question, label, wa, b, offers, lang, hist, person, kiosk=False, stay_line=""):
    import ai_provider
    import mai_person
    import sb_mai
    msgs = []
    for h in (hist or [])[-3:]:
        if isinstance(h, dict) and h.get("q") and h.get("a"):
            msgs += [{"role": "user", "content": str(h["q"])[:300]}, {"role": "assistant", "content": str(h["a"])[:600]}]
    msgs.append({"role": "user", "content": f"(lang={lang}) {question}"})
    who = mai_person.ctx(person, lang) if person else ""
    body = {"_feature": "mai_kiosk" if kiosk else "mai_travel", "model": sb_mai._chat_model(ai_provider.is_hard(question, hist, None)), "max_tokens": 1200,
            "output_config": {"effort": "low"},
            "system": [{"type": "text", "text": TALK_SYSTEM + (KIOSK_NOTE if kiosk else "")},
                       {"type": "text", "text": "DỮ LIỆU:\n" + _ctx(label, wa, b, offers, lang, stay_line) + who}],
            "messages": msgs}
    j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_CHAT_TIMEOUT", "25")))
    out = sb_mai._json_from("".join(x.get("text") or "" for x in j.get("content") or [] if x.get("type") == "text")) or {}
    return out, j.get("model")


def answer(question, dest, lang="vi", hist=None, person=None, kiosk=False):
    """dest = (tên, lat, lng). Trả dict cùng khuôn câu trả lời của Mai (kind, text, links, weather, travel, offers, choices)."""
    import mai_general
    import mai_offers
    import x24_weather
    lang = "en" if lang == "en" else "vi"
    label = dest[0]
    wa = None
    try:
        wa = x24_weather.answer(question, lang, place=label, force=True)
    except Exception as e:
        print(f"  (mai travel weather: {type(e).__name__}: {e})")
    b = brief(label, make=False)  # chỉ đọc bản đã lưu (hết hạn vẫn dùng tạm), không bắt khách chờ tìm web
    offers = (wa or {}).get("offers")
    if offers is None:
        try:
            offers = mai_offers.for_place(label, lang)
        except Exception:
            offers = []
    res = {"kind": "answer", "intent": "du lịch " + label, "links": mai_offers.links(offers), "offers": offers,
           "travel": card(label, b, lang)}
    if not fresh(b):
        import sb_mai
        if sb_mai.ai_key():
            res["travel_need"] = label  # máy chủ ký thành phiếu, trang gọi tiếp để tìm bản tin + ảnh
    if wa and wa.get("weather"):
        res["weather"] = wa["weather"]
    st, stay_line = None, ""
    try:  # khách hỏi chỗ ở / tour / lịch trình → thẻ khách sạn (Agoda), tour (Viator), lịch trình (server/mai_stay.py)
        import mai_stay
        st = mai_stay.for_question(question, label, b, offers, lang, kiosk)
        if st:
            res["stay"] = st
            stay_line = mai_stay.ctx_line(st)
    except Exception as e:
        print(f"  (mai stay: {type(e).__name__}: {e})")
    out, model = {}, None
    try:
        out, model = _talk(question, label, wa, b, offers, lang, hist, person, kiosk, stay_line)
    except Exception as e:
        print(f"  (mai travel talk: {type(e).__name__}: {e})")
    text = re.sub(r"\s+", " ", str(out.get("text") or "")).strip()[:1000]
    if len(text) < 20:  # AI lỗi → ghép từ dữ liệu thật
        parts = [(wa or {}).get("text") or ""]
        if b and b.get("now"):
            parts.append(b["now"])
        if not offers:
            parts.append(f"Anh/chị muốn Mai lên lịch trình {label} cho cuối tuần này không?" if lang == "vi"
                         else f"Would you like Mai to plan a {label} trip for this weekend?")
        text = " ".join(p for p in parts if p).strip() or (f"Mai chưa lấy được thông tin {label} lúc này, anh/chị thử lại sau ít phút nhé."
                                                          if lang == "vi" else f"Mai can't get {label} info right now, please try again soon.")
    res["text"] = text
    res["choices"] = mai_general.choices(out.get("choices"), lang) or (wa or {}).get("choices") or []
    if not st:
        try:  # chưa hỏi chỗ ở / lịch trình → mời bằng nút (khi đã bật kết nối khách sạn, tour)
            import mai_stay
            extra = mai_stay.choices(label, lang)
            if extra:
                res["choices"] = (extra + [c for c in res["choices"] if c.get("ask") not in {x["ask"] for x in extra}])[:4]
        except Exception:
            pass
    if model:
        res["model"] = model
    return res


def prewarm(names=None, budget=150):
    """Cron: làm mới bản tin các điểm đến hay hỏi (trước khi hết hạn) để khách không phải chờ tìm web."""
    names = names or POPULAR[:int(os.environ.get("TRAVEL_PREWARM", "8"))]
    t0, done = time.time(), []
    ttl = int(os.environ.get("TRAVEL_TTL", str(3 * 86400)))
    for label in names:
        if time.time() - t0 > budget:
            break
        cur = brief(label, make=False)
        if cur and time.time() - (cur.get("at") or 0) < ttl * 0.7:
            continue
        _mem.pop(_key(label), None)
        try:
            set_setting(_key(label), json.dumps(dict(cur or {}, at=0), ensure_ascii=False))  # đánh dấu hết hạn để brief() tìm lại
        except Exception:
            pass
        if brief(label):
            done.append(label)
    return done
