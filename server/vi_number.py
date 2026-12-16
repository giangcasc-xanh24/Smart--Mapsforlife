"""Đọc số tiền / số Xu thành chữ tiếng Việt cho giọng nói của Mai.

"135.000₫" → "một trăm ba mươi lăm ngàn đồng", "2.000 Xu" → "hai ngàn Xu", "500k" → "năm trăm ngàn",
"1,5 triệu" → "một phẩy năm triệu", "105.000đ" → "một trăm linh năm ngàn đồng".
Số viết có dấu phân cách hàng nghìn (1.250.000) luôn đọc thành chữ; số không phân cách chỉ đọc thành chữ khi đi kèm đơn vị tiền / Xu
(để năm 2026, mã đơn, số điện thoại... giữ nguyên). Bản JavaScript cùng công thức: web/js/mai-speak.js (spokenMoney).
"""
import re

D = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
SCALE = ["", "ngàn", "triệu", "tỷ"]


def _three(n, full):
    """Đọc nhóm 3 chữ số (0–999). full: nhóm đứng sau nhóm khác → đọc cả "không trăm", "linh"."""
    h, t, u = n // 100, n // 10 % 10, n % 10
    w = []
    if h or full:
        w += [D[h], "trăm"]
    if t == 0:
        if u and (h or full):
            w.append("linh")
    elif t == 1:
        w.append("mười")
    else:
        w += [D[t], "mươi"]
    if u:
        if u == 1 and t >= 2:
            w.append("mốt")
        elif u == 5 and t >= 1:
            w.append("lăm")
        elif u == 4 and t >= 2:
            w.append("tư")
        else:
            w.append(D[u])
    return w


def words(n):
    """Số nguyên ≥ 0 → chữ."""
    n = int(n)
    if n == 0:
        return "không"
    if n >= 10 ** 12:  # nghìn tỷ trở lên: đọc phần tỷ rồi phần dưới
        hi, lo = divmod(n, 10 ** 9)
        return (words(hi) + " tỷ" + (" " + words_rest(lo) if lo else "")).strip()
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    out, started = [], False
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        out += _three(g, started)
        if SCALE[i]:
            out.append(SCALE[i])
        started = True
    return " ".join(out)


def words_rest(n):
    """Phần dưới tỷ khi đã đọc phần trên (đọc đủ "không trăm")."""
    groups = [n // 10 ** 6 % 1000, n // 1000 % 1000, n % 1000]
    out = []
    for g, sc in zip(groups, ["triệu", "ngàn", ""]):
        if g:
            out += _three(g, True) + ([sc] if sc else [])
    return " ".join(out)


def _decimal(intpart, frac):
    return words(intpart) + " phẩy " + (" ".join(D[int(c)] for c in frac) if len(frac) > 2 or frac.startswith("0") else words(int(frac)))


_SEP = r"\d{1,3}(?:\.\d{3})+|\d{1,3}(?:,\d{3})+(?![.,]\d)"
_UNIT = r"(?P<u>₫|đồng|vnđ|vnd|đ|k|nghìn|ngàn|triệu|tr|tỷ|tỉ|xu)"
_NUM = re.compile(r"(?<![\w.,])(?P<n>" + _SEP + r"|\d+(?:[.,]\d+)?)(?:\s*" + _UNIT + r"(?!\w))?(?!\w|[.,]\d)", re.I)


def _unit_word(u):
    u = (u or "").lower()
    if u in ("₫", "đ", "đồng", "vnđ", "vnd"):
        return "đồng"
    if u in ("k", "nghìn", "ngàn"):
        return "ngàn"
    if u in ("tr", "triệu"):
        return "triệu"
    if u in ("tỷ", "tỉ"):
        return "tỷ"
    if u == "xu":
        return "Xu"
    return ""


def spoken_money(text):
    """Thay số tiền / số Xu (và số có dấu phân cách hàng nghìn) trong câu bằng chữ."""
    def rep(m):
        raw, u = m.group("n"), m.group("u")
        sep = re.fullmatch(_SEP, raw)
        if not u and not sep:
            return m.group(0)
        if sep:
            say = words(int(re.sub(r"[.,]", "", raw)))
        elif re.search(r"[.,]", raw):  # 1,5 triệu / 2.5k
            a, b = re.split(r"[.,]", raw)
            if _unit_word(u) in ("đồng", "Xu"):  # 1.5đ: hiếm, đọc như số thường
                return m.group(0)
            say = _decimal(int(a), b)
        else:
            if len(raw) > 15:
                return m.group(0)
            say = words(int(raw))
        uw = _unit_word(u)
        return say + (" " + uw if uw else "")
    return _NUM.sub(rep, text)
