"""Logic thuần (không CSDL) của Xanh24 Go!: tính giá, khung giờ, kiểm tra/làm sạch nội dung chiến dịch.

Nguyên tắc: máy chủ KHÔNG tin giá hay nội dung từ trình duyệt. Giá tính lại ở đây; nội dung chỉ nhận các trường trong danh sách trắng,
giới hạn độ dài, chặn số điện thoại/link/email (nơi công cộng). Lời chúc mẫu (mode='pre') chỉ cho đổi tên; chữ tự viết (mode='custom')
luôn phải qua duyệt của người.
"""
import re
from datetime import date, datetime, time, timedelta
from urllib.parse import urlparse

import partner_logic as pl

ICT = pl.ICT
SLOTS = {"som": (5, 7), "sang": (7, 9), "trua": (11, 13), "chieu": (17, 19), "toi": (19, 22)}
DURS = (15, 30, 60)
MAX_SCREENS = 60  # 21 màn Công viên Cầu Giấy + màn các toà nhà Smart Building
MAX_DAYS = 14
NOW_PRICE = 500_000          # đồng / slot 30 giây / màn hình
NOW_WINDOW_SEC = 300         # "phát ngay": lên sóng trong 5 phút tới
FONTS = {"dam", "mem", "bay", "neo"}

# Số điện thoại, link, email trong nội dung công cộng
_URL = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|vn|net|org|io|me|co|info|xyz|app)\b|\bt\.me/|\bzalo\b|\bfb\.com\b)", re.I)
_MAIL = re.compile(r"[^\s@]+@[^\s@]+")


_PHONE = re.compile(r"(?:\+?84|0)\d{8,10}|\d{10,}")


def has_contact(text):
    t = str(text or "")
    if _URL.search(t) or _MAIL.search(t):
        return True
    return bool(_PHONE.search(re.sub(r"[\s.\-()]", "", t)))


def price(n_screens, now, dur, n_slots, days):
    """(tổng chưa giảm, phải trả, có ưu đãi). Khớp với hàm pricing() ở giao diện."""
    if now:
        tot = NOW_PRICE * n_screens
        return tot, tot, False
    base = 99000 if n_screens <= 1 else 249000 if n_screens <= 3 else 399000 if n_screens <= 5 else 399000 + (n_screens - 5) * 70000
    dm = {15: 1, 30: 1.3, 60: 1.8}[dur]
    sm = 1 + .1 * (max(1, n_slots) - 1)
    dy = 1 if days == 1 else days * .7
    tot = int(base * dm * sm * dy / 1000 + .5) * 1000
    promo = n_screens == 3
    fin = int(tot * .5 / 1000 + .5) * 1000 if promo else tot
    return tot, fin, promo


def windows(start_day, days, slot_keys, now_dt):
    """Các khung phát (bắt đầu, kết thúc) theo giờ Việt Nam, bỏ khung đã kết thúc."""
    out = []
    for d in range(days):
        day = start_day + timedelta(days=d)
        for k in slot_keys:
            h0, h1 = SLOTS[k]
            s = datetime.combine(day, time(h0), tzinfo=ICT)
            e = datetime.combine(day, time(h1), tzinfo=ICT)
            if e > now_dt:
                out.append((s, e))
    return sorted(out)


_NAME = re.compile(r"^[\w .&'’\-❤♥]{1,30}$", re.U)
_CSS = re.compile(r"^[#0-9A-Za-z(),.%\s/+\-]*$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def _txt(v, limit):
    s = str(v or "").replace("\r", "")
    s = "\n".join(" ".join(x.split()) for x in s.split("\n")).strip()
    return re.sub(r"[<>`]", "", s)[:limit]


def _css(v, limit=220):
    s = str(v or "").strip()
    if not s:
        return ""
    low = s.lower()
    if len(s) > limit or not _CSS.fullmatch(s) or "url" in low or "expression" in low or "javascript" in low:
        raise ValueError("Giá trị kiểu dáng không hợp lệ")
    return s


def _num(v, lo, hi, default=0.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if x != x:
        return default
    return max(lo, min(hi, x))


def clean_layer(l):
    if not isinstance(l, dict):
        raise ValueError("Lớp chữ không hợp lệ")
    k = str(l.get("k") or "")
    if not re.fullmatch(r"[a-z0-9]{1,8}", k):
        raise ValueError("Mã lớp chữ không hợp lệ")
    o = {"k": k, "x": _num(l.get("x"), 0, 100), "y": _num(l.get("y"), 0, 100), "w": _num(l.get("w"), 0, 100, 50),
         "h": _num(l.get("h"), 0, 120, 10), "size": _num(l.get("size"), .5, 40, 5),
         "font": l.get("font") if l.get("font") in ("script", "bold", "sans") else "sans",
         "align": l.get("align") if l.get("align") in ("left", "center", "right") else "center",
         "text": _txt(l.get("text"), 200), "color": _css(l.get("color"), 60) or "#ffffff"}
    if l.get("label"):
        o["label"] = _txt(l.get("label"), 40)
    for f in ("bg", "shadow", "bd", "ems", "accent"):
        if l.get(f):
            o[f] = _css(l.get(f))
    if l.get("radius") is True:
        o["radius"] = True
    elif l.get("radius"):
        o["radius"] = _num(l.get("radius"), 0, 60)
    if l.get("blur"):
        o["blur"] = _num(l.get("blur"), 0, 40)
    if l.get("upper"):
        o["upper"] = True
    if l.get("ls"):
        o["ls"] = _num(l.get("ls"), 0, 1)
    if l.get("fxt") == "gold":
        o["fxt"] = "gold"
    return o


SPEC_FONT = {"mont", "lora", "anton", "fira"}
SPEC_LAYOUT = {"top", "bottom", "mid", "topleft", "botleft", "ribbon", "frame"}
SPEC_MOTION = {"zin", "zout", "panl", "panr", "drift"}
SPEC_FIT = {"cover", "contain"}
SPEC_FX = {"hearts", "sparkle", "bokeh", "snow", "petal", "confetti", "none"}


def clean_spec(sp):
    """Cấu hình ảnh động (render.js) do trình duyệt của khách sinh ra. Chỉ nhận giá trị trong danh sách trắng; ảnh nguồn luôn là ảnh đã tải lên."""
    if not isinstance(sp, dict):
        return None
    foc = sp.get("focus")
    foc = [_num(foc[0], .1, .9, .5), _num(foc[1], .1, .9, .5)] if isinstance(foc, list) and len(foc) == 2 else [.5, .5]
    pick = lambda k, allowed, d: sp.get(k) if sp.get(k) in allowed else d
    return {"v": 1, "ratio": "9/16", "focus": foc, "motion": pick("motion", SPEC_MOTION, "zin"), "layout": pick("layout", SPEC_LAYOUT, "bottom"),
            "font": pick("font", SPEC_FONT, "mont"), "tone": "dark" if sp.get("tone") == "dark" else "light",
            "accent": sp["accent"] if _HEX.fullmatch(str(sp.get("accent") or "")) else "#ff4d8d", "fx": pick("fx", SPEC_FX, "sparkle"),
            "shine": bool(sp.get("shine")), "fit": pick("fit", SPEC_FIT, "cover"), "dur": int(_num(sp.get("dur"), 6, 14, 10)), "seed": int(_num(sp.get("seed"), 1, 999, 5))}


def clean_utpl(t):
    """Mẫu do khách tạo từ ảnh của họ (công cụ 'Ảnh của bạn')."""
    if not isinstance(t, dict):
        raise ValueError("Mẫu ảnh không hợp lệ")
    layers = t.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= 12:
        raise ValueError("Mẫu ảnh cần 1–12 lớp chữ")
    out = {"name": _txt(t.get("name"), 80) or "Ảnh của bạn", "brand": _txt(t.get("brand"), 40), "ratio": "9/16",
           "layers": [clean_layer(x) for x in layers]}
    if t.get("spec") is not None:
        out["spec"] = clean_spec(t.get("spec"))
        if not out["spec"]:
            raise ValueError("Cấu hình ảnh động không hợp lệ")
    return out


_QRURL = re.compile(r"^https?://[A-Za-z0-9][^\s<>\"'@\\]{3,180}$")


def clean_qr(v):
    """Link cho mã QR ở góc quảng cáo (trang chủ hoặc khuyến mãi). Trả về (url, lỗi). Rỗng = không gắn mã."""
    v = str(v or "").strip()
    if not v:
        return "", None
    if len(v) > 140:
        return None, "Link cho mã QR dài quá 140 ký tự. Hãy dùng link ngắn hơn (trang chủ hoặc link rút gọn)"
    p = urlparse(v)
    if not _QRURL.match(v) or "." not in (p.hostname or ""):
        return None, "Link cho mã QR cần bắt đầu bằng http:// hoặc https://"
    return v, None


def clean_content(d, mode, has_asset):
    """Làm sạch nội dung chiến dịch. Trả về (content, lỗi)."""
    try:
        tid = int(d.get("tid"))
    except (TypeError, ValueError):
        return None, "Chưa chọn mẫu"
    if not 0 < tid < 100000:
        return None, "Mẫu không hợp lệ"
    c = {"tid": tid, "mode": mode}
    for k in ("a", "b"):
        v = _txt(d.get(k), 30)
        if v and not _NAME.fullmatch(v):
            return None, "Tên chỉ gồm chữ, số và dấu cơ bản"
        c[k] = v
    if not c["a"]:
        return None, "Cần nhập tên"
    c["font"] = d.get("font") if d.get("font") in FONTS else "dam"
    c["color"] = d.get("color") if _HEX.fullmatch(str(d.get("color") or "")) else "#FFFFFF"
    c["size"] = int(_num(d.get("size"), 60, 160, 100))
    fx = str(d.get("fx") or "")
    c["fx"] = fx if re.fullmatch(r"[a-z]{2,12}", fx) else "none"
    c["blink"] = bool(d.get("blink"))
    if _HEX.fullmatch(str(d.get("pcol") or "")):
        c["pcol"] = d["pcol"]
    for k in ("music", "voice"):
        c[k] = bool(d.get(k))
    c["musicT"] = d.get("musicT") if d.get("musicT") in ("Lãng mạn", "Vui nhộn", "Sang trọng") else "Lãng mạn"
    c["voiceT"] = d.get("voiceT") if d.get("voiceT") in ("Nữ ấm", "Nam trầm", "Vui vẻ") else "Nữ ấm"
    if mode == "pre":
        if d.get("utpl") or d.get("asset"):
            return None, "Ảnh của bạn luôn cần được duyệt trước khi phát"
        for k in ("h", "sub"):
            if d.get(k) not in (None, ""):
                return None, "Lời chúc mẫu chỉ cho đổi tên; hãy chọn 'Tự viết lời chúc' để sửa chữ"
        if isinstance(d.get("lay"), dict) and any(str(v or "").strip() for v in d["lay"].values()):
            return None, "Lời chúc mẫu chỉ cho đổi tên; hãy chọn 'Tự viết lời chúc' để sửa chữ"
    else:
        for k in ("h", "sub"):
            if d.get(k) is not None:
                c[k] = _txt(d.get(k), 160)
        lay = d.get("lay")
        if isinstance(lay, dict):
            if len(lay) > 12:
                return None, "Quá nhiều ô chữ"
            c["lay"] = {}
            for k, v in lay.items():
                if not re.fullmatch(r"[a-z0-9]{1,8}", str(k)):
                    return None, "Ô chữ không hợp lệ"
                c["lay"][str(k)] = _txt(v, 200)
        if d.get("utpl"):
            try:
                c["utpl"] = clean_utpl(d["utpl"])
            except ValueError as e:
                return None, str(e)
            if not has_asset:
                return None, "Thiếu ảnh của mẫu"
    if d.get("qr"):
        q, e = clean_qr(d.get("qr"))
        if e:
            return None, e
        c["qr"] = q
    for v in [c.get("a"), c.get("b"), c.get("h"), c.get("sub")] + list((c.get("lay") or {}).values()) + [
            l.get("text") for l in (c.get("utpl") or {}).get("layers", [])] + [(c.get("utpl") or {}).get("brand")]:
        if v and has_contact(v):
            return None, "Nội dung có số điện thoại, link hoặc email. Nơi công cộng không cho phép, hãy bỏ phần đó"
    return c, None


def start_day(s, now_dt):
    """Ngày bắt đầu (ISO yyyy-mm-dd, giờ VN). Từ hôm nay đến 60 ngày tới."""
    try:
        d = date.fromisoformat(str(s))
    except ValueError:
        return None
    today = now_dt.astimezone(ICT).date()
    return d if today <= d <= today + timedelta(days=60) else None
