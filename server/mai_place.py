"""Tìm đúng một địa chỉ người dùng NÓI ra (Giang 25/12/2026: "chỉ đường đến tòa nhà ba mươi tám Bà Triệu" mà Mai không tìm ra).

Máy nghe có lúc viết số bằng chữ, người nói hay thêm "tòa nhà", đọc liền tên phường; máy tìm địa chỉ thì chỉ hiểu "38 Bà Triệu" và hay đoán
bừa một chỗ tên na ná, có khi ở tỉnh khác. Ở đây: digits() đổi số đọc bằng lời thành chữ số, find() bỏ phần thừa, thử vài cách ghi, rồi chỉ
nhận chỗ ĐÚNG tên phố (ưu tiên đúng số nhà, đúng phường, trong Hà Nội). Dùng chung cho chỉ đường (mai_actions) và địa chỉ nhà (mai_home).
"""
import re
import unicodedata

U = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9}
TENS_UNIT = {k: v for k, v in U.items() if k not in ("không", "năm")}  # "ba mươi năm" là 30 năm; số 35 đọc là "ba mươi lăm"
SLASH = ("xuyệt", "xẹt", "sẹt", "xoẹt", "xuyệc", "trên", "/")
KEYS = ("số", "ngõ", "ngách", "hẻm", "kiệt")  # sau các chữ này chắc chắn là số
AT = ("ở", "tới", "đến", "tại", "là", "nhà", "phố", "đường")  # sau các chữ này: chỉ đổi khi số có từ hai tiếng trở lên
NAMES = ("hai bà trưng", "ba đình", "ba la", "ba vì", "ba tháng hai", "ba trại", "ba hàng", "tư đình", "năm cửa ô", "tám mái", "bảy mẫu", "một cột")  # tên riêng bắt đầu bằng chữ số
NOT_NAMES = ("ba đình thôn", "ba đình ngang")  # "hai mươi ba Đình Thôn"
LEAD = re.compile(r"^(?:(?:cái |chỗ |khu )?(?:tòa nhà|toà nhà|địa chỉ|nhà số|số nhà|căn nhà|ngôi nhà|cửa hàng|văn phòng|công ty|nhà)\s+(?:ở\s+|là\s+)?)+(?=(?:số\s+)?\d|(?:số|ngõ|ngách|hẻm|phố|đường)\s)", re.I)
AREA = re.compile(r"[\s,]+(?=(?:phường|quận|huyện|xã|thị xã|thành phố|tp\.?|hà nội|việt nam)(?:[\s,]|$))", re.I)
HANOI = (20.55, 21.40, 105.25, 106.05)  # lat, lng
DISTRICTS = ("hoan kiem", "ba dinh", "dong da", "hai ba trung", "cau giai", "thanh xuan", "hoang mai", "long bien", "tai ho", "ha dong", "nam tu liem", "bac tu liem")
GENERIC = {"toa", "nha", "so", "cai", "cho", "khu", "o", "tai", "ha", "noi", "cua", "va", "thanh", "tp"}
_NUM = r"\d+[a-z]?(?:/\d+[a-z]?)*"


def _low(s):
    return unicodedata.normalize("NFC", str(s or "")).lower()


def key(s):
    """Không dấu, bỏ dấu câu, y/i như nhau (Lý / Lí), bỏ chữ phố, đường. Giữ dấu / trong số nhà."""
    import sb_mai
    s = sb_mai.norm(re.sub(r"(?<=\w)/(?=\d)", "zqz", str(s or "")))
    s = re.sub(r"[^\w\s]", " ", s).replace("y", "i").replace("zqz", "/")
    s = re.sub(r"\b(ngach|hem) (?=\d+[a-z]?/)", "ngo ", s)  # ngách 120/5 cũng ghi là ngõ 120/5
    return " ".join(w for w in s.split() if w not in ("pho", "duong"))


# ------------------------------------------------------------------ số đọc bằng lời → chữ số
def _named(w, i):
    t = " ".join(w[i:i + 3])
    return any(t == n or t.startswith(n + " ") for n in NAMES) and t not in NOT_NAMES


def _num(w, i):
    """Đọc một số từ vị trí i. Trả (chuỗi chữ số, vị trí kế) hoặc None. Dừng trước tên riêng (Hai Bà Trưng) và sau dấu phẩy."""
    n = len(w)

    def ok(j, table):
        return j < n and w[j] in table and not _named(w, j)

    def tens(j):  # hai chữ số: "ba mươi tám", "mười lăm"
        if j < n and w[j] == "mười":
            j, v = j + 1, 10
        elif ok(j, U) and j + 1 < n and w[j + 1] in ("mươi", "mười") and U[w[j]]:
            j, v = j + 2, U[w[j]] * 10
        else:
            return None
        return (v + TENS_UNIT[w[j]], j + 1) if ok(j, TENS_UNIT) else (v, j)

    if ok(i, U) and i + 1 < n and w[i + 1] == "trăm":
        v, j = U[w[i]] * 100, i + 2
        if j < n and w[j] in ("linh", "lẻ", "lẽ") and ok(j + 1, U):
            return str(v + U[w[j + 1]]), j + 2
        t = tens(j)
        if t:
            return str(v + t[0]), t[1]
        return (str(v + TENS_UNIT[w[j]] * 10), j + 1) if ok(j, TENS_UNIT) else (str(v), j)  # "một trăm hai" = 120
    t = tens(i)
    if t:
        return str(t[0]), t[1]
    j, s = i, ""
    while ok(j, U) and len(s) < 4 and not (j + 1 < n and w[j + 1] in ("mươi", "trăm") and s):  # đọc rời: "ba tám", "một hai ba"
        s += str(U[w[j]])
        j += 1
    return (s, j) if s else None


def digits(text, start=False):
    """"số ba mươi tám Bà Triệu" → "số 38 Bà Triệu", "ngõ một trăm hai mươi xuyệt năm" → "ngõ 120/5". Chữ không phải số giữ nguyên.
    start: cả câu là một địa chỉ, nên số đứng đầu cũng được đổi."""
    raw = re.findall(r"[^\s,.;:!?/]+|[,.;:!?/]|\s+", unicodedata.normalize("NFC", str(text or "")))
    idx = [k for k, t in enumerate(raw) if not t.isspace()]
    w = [raw[k].lower() for k in idx]
    out, i = [], 0  # (chữ, dính liền chữ trước?)
    while i < len(w):
        prev = w[i - 1] if i else ""
        lead = start and (i == 0 or all(x in ("tòa", "toà", "nhà", "địa", "chỉ", "căn", "ngôi", "ở") for x in w[:i]))
        r = _num(w, i) if (lead or prev in KEYS or prev in AT) else None
        if r and prev not in KEYS and (r[1] - i < 2 or (r[1] < len(w) and w[r[1]] in ("tuổi", "người", "tầng", "phút", "cây", "km", "ngày", "tháng", "năm", "giờ", "con"))):
            r = None
        if not r:
            out.append((raw[idx[i]], i > 0 and idx[i] == idx[i - 1] + 1))
            i += 1
            continue
        s, j = r
        while j + 1 < len(w) and w[j] in SLASH:
            m = _num(w, j + 1) or ((w[j + 1], j + 2) if w[j + 1].isdigit() else None)
            if not m:
                break
            s, j = s + "/" + m[0], m[1]
        if j < len(w) and re.fullmatch(r"[a-h]", w[j]):  # "ba mươi tám a"
            s, j = s + raw[idx[j]].upper(), j + 1
        out.append((s, False))
        i = j
    return "".join(("" if glue or not k else " ") + t for k, (t, glue) in enumerate(out)).strip()


# ------------------------------------------------------------------ tìm trên bản đồ
def split(text):
    """"tòa nhà 38 Bà Triệu, phường Cửa Nam" → (số nhà, tên phố / ngõ, khu vực, chữ để tìm)."""
    t = re.sub(r"\s+", " ", digits(text, True)).strip(" ,.")
    t = LEAD.sub("", t)
    head = re.split(r"\s*,\s*", AREA.split(t, 1)[0])
    area = key(t[len(AREA.split(t, 1)[0]):] + " " + " ".join(head[1:]))
    street = re.sub(r"^số\s+", "", head[0], flags=re.I)
    if re.fullmatch(_NUM, _low(street)) and len(head) > 1:  # "số 38, Bà Triệu"
        street, area = f"{street} {head[1]}", key(t[len(AREA.split(t, 1)[0]):] + " " + " ".join(head[2:]))
    k = key(street)
    m = re.match(rf"({_NUM})\s+(.+)$", k)
    num, rest = (m.group(1), m.group(2)) if m else ("", k)
    for d in DISTRICTS:  # "Bà Triệu Hà Đông": tên quận cũ đọc liền sau tên phố
        if rest.endswith(" " + d) and len(rest) > len(d) + 2 and not re.fullmatch(r"(ngo|ngach|hem) [\d/]+", rest[:-len(d) - 1]):
            rest, area = rest[:-len(d) - 1], d + " " + area
            break
    if "/" in num and not rest.startswith(("ngo ", "ngach ", "hem ")):  # 120/5 Hoàng Quốc Việt = nhà 5 ngõ 120
        a, b = num.split("/", 1)
        return num, rest, re.sub(r"\b(ha noi|viet nam|phuong|quan|xa|huien|thanh|tp)\b", " ", area).split(), street, f"ngo {a} {rest}"
    return num, rest, re.sub(r"\b(ha noi|viet nam|phuong|quan|xa|huien|thanh|tp)\b", " ", area).split(), street, ""


def _parts(it):
    """Mỗi kết quả có tên và phần đầu địa chỉ: tách (số nhà, tên phố, chữ gốc)."""
    out = []
    for x in [str(it.get("name") or "")] + str(it.get("address") or "").split(",")[:1]:
        k = re.sub(r"^(so|truoc so) ", "", key(x))
        m = re.match(rf"({_NUM}) (.+)$", k)
        out.append((m.group(1), m.group(2), x.strip()) if m else ("", k, x.strip()))
    return out


def _n(s):
    m = re.match(r"\d+", s or "")
    return int(m.group()) if m else None


def match(items, num, street, area, alt="", ward=lambda lat, lng: None, near=None):
    """Chấm từng kết quả của máy tìm: 4 đúng số nhà, 3 đúng ngõ, 2 cùng phố và số gần đó, 1 đúng phố, 0 chỉ có phố cùng tên với ngõ. Sai tên phố thì bỏ. Trả danh sách tốt nhất trước."""
    from geoutil import haversine_m
    if near and ward(*near):  # đang ở Hà Nội thì chỉ nhận chỗ trong Hà Nội; đang ở tỉnh khác thì nhận chỗ quanh đó
        near = None
    up = street[4:] if re.match(r"ngo (?!\d)\w+ \w", street) else ""  # "ngõ Ngô Sĩ Liên" bản đồ không có: lấy tạm phố Ngô Sĩ Liên (mức 0)
    out = []
    for pos, it in enumerate(items):
        lat, lng = float(it["lat"]), float(it["lng"])
        slug = ward(lat, lng)
        # bản đồ ranh giới của Xanh24 chưa đủ mọi phường (thiếu Văn Miếu - Quốc Tử Giám…): tin chữ "Hà Nội" cuối địa chỉ nếu toạ độ cũng nằm trong Hà Nội
        hanoi = key(str(it.get("address") or "").split(",")[-1]) == "ha noi" and HANOI[0] <= lat <= HANOI[1] and HANOI[2] <= lng <= HANOI[3]
        inside = bool(slug) or (hanoi and not near) or bool(near and haversine_m(near[0], near[1], lat, lng) < 30000)
        hay = key(f"{it.get('name')} {it.get('address')} {str(slug or '').replace('-', ' ')}")
        known = " " + re.sub(r"\bha noi\b", " ", hay) + " "
        best = None
        for n, s, raw in _parts(it):
            if len(s) < 3:
                continue
            if up and s == up:
                c = (0, 0, re.sub(rf"^{_NUM}\s+", "", raw))
                best = best or c
                continue
            if s != street and s != alt:
                tail = street[len(s):].split() if street.startswith(s + " ") else None  # đọc liền tên phường: "38 Bà Triệu Cửa Nam"
                if not tail or f" {' '.join(tail)} " not in known.replace(f" {s} ", " | ", 1):
                    continue
            d = abs(_n(n) - _n(num)) if _n(n) is not None and _n(num) is not None else None
            lv = 4 if num and n == num else 3 if alt and s == alt else 2 if d is not None and d <= 20 and not alt else 1
            c = (lv, -(d or 0) if lv == 2 else -1 if n and num and lv == 1 else 0, raw)  # chỉ đúng phố: lấy tên phố, đừng lấy một số nhà xa lắc
            if best is None or c[:2] > best[:2]:
                best = c
        if best:
            hit = sum(w in hay.split() for w in area) / len(area) if area else 0
            out.append(((inside, best[0], round(hit, 2), best[1], -pos), dict(it, level=best[0], label=best[2], inside=inside, ward=slug)))
    out.sort(key=lambda x: x[0], reverse=True)
    return [x for _, x in out]


def find(text, geo=None, limit=3):
    """Các chỗ khớp, tốt nhất trước: {name, address, lat, lng, exact, street}. exact: đúng số nhà (hoặc người dùng không nói số nhà)."""
    import app as A
    import geocode
    num, street, area, q, alt = split(text)
    if len(street) < 3:
        return []
    settings, seen, items = A.all_settings(), set(), []
    kw = {"lat": geo[0], "lng": geo[1]} if geo else {}

    def ask(t):
        for it in geocode.search(settings, t, **kw) if t else []:
            k = (it.get("name"), it.get("address"), it["lat"], it["lng"])
            if k not in seen:
                seen.add(k)
                items.append(it)

    def ranked():
        return match(items, num, street, area, alt, A.ward_for, geo)
    bare = re.sub(rf"^(?:{_NUM}),?\s+", "", q, flags=re.I)
    full = LEAD.sub("", digits(text, True))
    for t in dict.fromkeys((q, full, f"ngõ {num.split('/')[0]} {bare}" if alt else "", bare if re.match(r"(phố|đường|ngõ|ngách|hẻm)\b", bare, re.I) else f"phố {bare}")):
        ask(t)
        r = ranked()
        if r and r[0]["inside"] and r[0]["level"] >= (4 if num else 1) and (not area or not num or t != q or any(w in key(f"{r[0]['address']} {(r[0]['ward'] or '').replace('-', ' ')}").split() for w in area)):
            break
    r = [x for x in ranked() if x["inside"]] or []
    if not r:  # "năm Bà Triệu": số một tiếng đứng đầu, đổi thử khi để nguyên không ra
        first = _low(text).split()[:1]
        return find("số " + text, geo, limit) if not num and first and first[0] in U and not _named(_low(text).split(), 0) else []
    top, out, wards = r[0]["level"], [], set()
    for x in r:
        if x["level"] != top or x["ward"] in wards or len(out) >= (1 if top > 1 else limit):
            continue
        wards.add(x["ward"])
        rest = [p.strip() for p in str(x.get("address") or "").split(",")]
        name = x["label"]
        out.append({"name": name, "address": ", ".join([name] + [p for p in rest if p and p != name]), "lat": round(float(x["lat"]), 6), "lng": round(float(x["lng"]), 6),
                    "exact": top == 4 or (not num and top > 0), "num": num})
    return out


def named(text, items):
    """Tên một nơi (bệnh viện, hồ, chợ): chỉ nhận kết quả có đủ các chữ trong tên, tên gọn nhất trước."""
    words = [w for w in key(text).split() if w not in GENERIC]
    good = [it for it in items if words and all(w in key(it.get("name")).split() for w in words)]
    return sorted(good, key=lambda it: len(key(it.get("name")).split()))
