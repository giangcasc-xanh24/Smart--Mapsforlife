"""Mai gọi xe giúp (Giang 26/12/2026): chỉ đường xong Mai hỏi "đúng đường chưa ạ, có muốn gọi xe không", khách xác nhận thì Mai đưa lộ trình sang Grab,
khách chỉ việc xem giá rồi bấm đặt trong Grab. Mai KHÔNG tự đặt, không biết giá: Grab chưa mở việc đó cho bên ngoài.

  act(...)    câu nói về gọi xe, hoặc câu trả lời ngay sau khi Mai hỏi → {"ride": {to, from?, grab, go?}, ...}; None nếu không phải chuyện gọi xe
  offer(out)  gắn thẻ hỏi xác nhận vào câu trả lời chỉ đường (out["way"] do mai_actions, mai_home đặt)
Trang dựng link và thẻ: web/js/x24-ride.js. Tắt: tắt Grab trong /admin (settings ride.grab).
"""
import re

WHERE = "tên địa điểm hoặc số nhà, tên phố muốn tới"  # có trong câu Mai hỏi điểm đến: lượt sau là câu trả lời
_FILL = r"(?:luon|giup|ho|cho|toi|minh|em|anh|chi|ba|ong|bac|co|chu|cu|chau|con|mot|1|chuyen|cuoc|chiec|mai|ngay|duoc|lai|di)"
RIDE_RE = re.compile(rf"\b(?:goi|dat|bat|book)(?: {_FILL})* (?:grab(?:bike|car)?|taxi|xe(?: om| may| o to)?)\b|\b(?:muon|can)(?: di| goi)? (?:grab|taxi)\b")
NOT_RE = re.compile(r"\bxe (buyt|bus|khach|cap cuu|cuu|tai|dap|lua|ba gac|cau|rac|hoa|cua|bi|hong|lan)\b|\bgrab ?(food|mart|express|pay)\b|\b(do an|giao hang|ship|ve xe|sua xe|xanh sm|gojek|cap cuu|cuu thuong|115)\b|"
                    r"\b(bao nhieu|la gi|the nao|nhu nao|lam sao|tai sao|vi sao|co nen|hom qua|hom truoc|luc nay|khong goi|dung goi|khong dat|dung dat|khong can|khong muon)\b|\b(da|vua) (goi|dat|bat)\b|\bbe( bike| car)?$")
_YES = {"dung", "chuan", "ok", "oke", "okay", "vang", "u", "uh", "co", "duoc", "goi", "dat", "chot", "phai", "yes"}
_SOFT = {"roi", "da", "luon", "di", "nhe", "nha", "a", "mai", "giup", "ho", "cho", "toi", "minh", "em", "anh", "chi", "ba", "ong", "bac", "co", "chu", "cu", "chau", "con", "xe", "grab", "taxi",
         "duong", "dia", "cho", "lo", "trinh", "ngay", "y", "dong", "xac", "nhan", "hay", "mo", "nay", "do", "day", "voi", "the"}
BAD_RE = re.compile(r"\b(chua dung|khong dung|khong phai|sai|nham|doi (diem den|dia chi|cho))\b")
SELF_RE = re.compile(r"^(da |a |u )?(thoi|khong|khoi)( (can|muon|goi|dat|xe|grab|nua|dau|a|nhe|cam|on|mai|phai))*$|\btu (di|lai)\b")
THERE_RE = re.compile(rf"^(do|day|cho (do|nay|day)|dia chi (do|nay)|noi do|duong nay|don( .*)?|{_FILL})$")
TAIL_RE = re.compile(r"(?:\s+(?:nhé|nha|ạ|đi|giúp|hộ|với|luôn|ngay|bây giờ|được không|không|(?:cho|giúp|hộ) (?:tôi|mình|em|anh|chị|bà|ông|bác|cô|chú|cụ)))+$", re.I)


def _norm(s):
    import mai_home
    return mai_home._norm(s)


def grab():
    """Cấu hình Grab trong /admin, None nếu đã tắt."""
    from app import all_settings
    g = (all_settings().get("ride") or {}).get("grab") or {}
    return {"app": g["app_url"], "one": g.get("onelink") or ""} if g.get("enabled") and g.get("app_url") else None


def _pt(s):
    """Một đầu lộ trình. "Nhà mình" thì ô điểm đến trong Grab phải là địa chỉ thật."""
    p = {k: s.get(k) for k in ("name", "address", "lat", "lng")}
    if s.get("approx"):
        p["approx"] = s["approx"]
    return p


def _out(text, **k):
    return dict({"kind": "answer", "links": [], "text": text, "keep": True}, **k)


def _ask(to, g, frm=None, others=()):
    addr = f", {to['address']}" if to.get("address") and to["address"] != to["name"] else ""
    addr = addr.replace(f", {to['name']}, ", ", ", 1)
    ride = {"to": _pt(to), "grab": g}
    if frm:
        ride["from"] = _pt(frm)
    return _out(f"Lộ trình {'từ ' + frm['name'] + ' ' if frm else ''}tới {to['name']}{addr}. Anh/chị xem đúng đường chưa ạ? Đúng thì Mai đưa sang Grab, anh/chị chỉ việc xác nhận đặt xe.",
                ride=ride, spots=[to, *others], go=True)


def _go(ride):
    near = " Bản đồ chưa có đúng số nhà này, anh/chị xem kỹ điểm đến giúp Mai." if ride["to"].get("approx") else ""
    return _out(f"Dạ, Mai đưa lộ trình tới {ride['to']['name']} sang Grab đây ạ.{near} Anh/chị xem lại điểm đón, giá tiền rồi bấm đặt xe trong Grab nhé. Grab chưa tự mở thì bấm nút Mở Grab.",
                ride=dict(ride, go=True))


def _find(text, geo, seen=()):
    """Điểm khách nói → thẻ địa điểm. Vừa hiện trong ô chat thì lấy đúng chỗ đó, không tìm lại."""
    import mai_actions
    n = _norm(text)
    for s in seen:
        if len(n) > 2 and (n == _norm(s["name"]) or n in _norm(s["name"]) or n == _norm(s.get("address"))):
            return [s], ""
    q = f"chỉ đường tới {text}"
    r = mai_actions._directions(q, mai_actions._norm(q), geo, "vi") or {}
    return [s for s in r.get("spots") or [] if s.get("lat") is not None], r.get("text") or ""


def _clean(s):
    s = re.sub(r"\s+(?:vào )?lúc\s.*$", "", str(s or "").strip(" .,!?"), flags=re.I)
    return TAIL_RE.sub("", " " + s).strip(" .,!?")


def _dest(text):
    """(điểm đi, điểm đến) trong câu gọi xe; chuỗi rỗng nếu không nói."""
    m = re.search(r"\btừ\s+(.+?)\s+(?:đi tới|đi đến|tới|đến|về|ra|sang|đi)\s+(.+)$", text, re.I)
    if m:
        a, b = _clean(m.group(1)), _clean(m.group(2))
        return ("" if re.search(r"^(cho )?(day|nay|toi|minh|vi tri)", _norm(a)) else a), b
    m = re.search(r"(?:\b(?:xe|grab\w*|taxi)\b.*?)\s(?:đi tới|đi đến|đi về|đi ra|tới|đến|về|ra|vào|sang|đi)\s+(.+)$", text, re.I)
    return "", _clean(m.group(1)) if m else ""


def _home(uid, geo):
    import mai_home
    r = mai_home.get(uid) if uid and mai_home.enabled() else None
    return mai_home._spot(r, geo) if r and r["lat"] is not None else None


def act(question, hist=None, uid=None, geo=None):
    text = re.sub(r"^\s*(mai ơi|mai à|mai)[\s,.:]+", "", str(question or ""), flags=re.I).strip()
    if not text or len(text) > 160:
        return None
    n, last = _norm(text), (hist or [{}])[-1]
    ride, words = last.get("ride") or {}, n.split()
    waiting = WHERE in str(last.get("a") or "")
    want = bool(RIDE_RE.search(n)) and not NOT_RE.search(n)
    if not (want or ride or waiting):
        return None
    g = grab()
    if not g:
        return None
    geo = tuple(geo) if geo and len(geo) == 2 else None
    ask = _out(f"Anh/chị muốn đi đâu ạ? Anh/chị nói {WHERE}, Mai đưa lộ trình sang Grab giúp.")
    if ride and not want:
        if BAD_RE.search(n) and len(words) <= 14:
            return dict(ask, text="Vâng, Mai đổi lại ngay. " + ask["text"])
        if SELF_RE.search(n) and len(words) <= 10:
            return None if ride.get("go") else _out("Vâng ạ. Khi nào đi, anh/chị bấm Chỉ đường, Mai dẫn từng chỗ rẽ nhé.", spots=[_again(ride["to"], geo)])
        if len(words) <= 12 and set(words) <= _YES | _SOFT and (set(words) & _YES or "dong y" in n or "xac nhan" in n) and not ride.get("go"):
            return _go(ride)
        return None
    seen = [s for h in reversed((hist or [])[-3:]) for s in h.get("spots") or []]
    frm, to = _dest(text) if want else ("", _clean(text))
    if waiting and not want:
        if "?" in text or len(words) > 14 or re.search(r"\b(khong|thoi|de sau|huy|la gi|the nao|bao nhieu|sao)\b", n):
            return None
        to = re.sub(r"^(?:dạ |vâng |à |cho (?:tôi|mình|em|anh|chị) )*(?:(?:đi|tới|đến|về|ra|sang)\s+)*", "", to, flags=re.I)
    tn = _norm(to)
    if re.fullmatch(r"(ve )?nha( rieng)?( cua)?( (toi|minh|em|anh|chi|ba|ong|bac|co|chu|cu))?", tn):
        h = _home(uid, geo)
        if h or not waiting:
            return _ask(h, g) if h else None  # chưa có địa chỉ nhà: mai_home hỏi
        return ask
    if not tn or THERE_RE.search(tn):
        if ride:  # Mai vừa cho xem lộ trình và hỏi rồi: "gọi luôn Grab cho anh" là xác nhận
            return _go({k: v for k, v in ride.items() if k != "go"})
        old = next((h["ride"] for h in reversed((hist or [])[-3:]) if h.get("ride")), None)
        if old:
            return _ask(_again(old["to"], geo), g, old.get("from"))
        if len(seen) == 1:
            return _ask(seen[0], g)
        if seen:
            return _out("Anh/chị muốn đi chỗ nào ạ? Chọn một nơi, Mai đưa lộ trình sang Grab.",
                        choices=[{"emoji": "🚕", "label": s["name"][:40], "ask": f"Gọi Grab tới {s['name']}"} for s in seen[:4]])
        return dict(ask, choices=[{"emoji": "🏠", "label": "Về nhà", "ask": "Gọi Grab về nhà"}]) if _home(uid, geo) else ask
    start = None
    if frm:
        l, _ = _find(frm, None, seen)
        if not l:
            return _out(f"Mai chưa tìm ra điểm đón “{frm}”. Anh/chị ghi rõ hơn số nhà, tên phố giúp Mai nhé.")
        start = l[0]
    l, why = _find(to, geo, seen)
    if not l:
        return None if waiting and not re.search(r"\d|\b(pho|duong|ngo|san bay|ben xe|ga|benh vien|cho|ho|toa nha)\b", tn) else _out(why or f"Mai chưa tìm ra “{to}” trên bản đồ. Anh/chị ghi rõ hơn giúp Mai nhé.")
    return _ask(l[0], g, start, l[1:3])


def _again(p, geo):
    import mai_actions
    c = mai_actions._card(p["name"], p.get("address"), p["lat"], p["lng"], geo)
    return dict(c, approx=p["approx"]) if p.get("approx") else c


def offer(out, lang="vi"):
    """Câu trả lời chỉ đường: thêm thẻ lộ trình và câu hỏi xác nhận."""
    way = out.pop("way", None)
    s = (out.get("spots") or [{}])[0]
    if not way or out.get("ride") or s.get("lat") is None:
        return out
    g = grab()
    if g:
        out["ride"] = {"to": _pt(s), "grab": g}
        out["text"] = out["text"].rstrip() + (" Is this the right place? I can also send the route to Grab for you." if lang == "en" else " Đúng đường chưa ạ? Muốn đi xe thì Mai gọi Grab giúp luôn.")
    return out


def memo(m):
    """Phần của một lượt cũ mà act() cần: lộ trình đã hỏi và các chỗ đã hiện."""
    k = {}
    if isinstance(m.get("ride"), dict) and (m["ride"].get("to") or {}).get("lat") is not None:
        k["ride"] = m["ride"]
    s = [x for x in m.get("spots") or [] if isinstance(x, dict) and x.get("lat") is not None and x.get("name")]
    if s:
        k["spots"] = s[:4]
    return k
