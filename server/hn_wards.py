"""126 đơn vị hành chính cấp xã của Hà Nội từ 01/7/2025 (Nghị quyết 1656/NQ-UBTVQH15): 51 phường, 75 xã.

Dùng cho bộ lọc khu vực của mục Sự kiện (xanh24.com/events) và để AI ghi đúng phường/xã nơi diễn ra sự kiện.
"""
import re
import unicodedata

PHUONG = ["Hoàn Kiếm", "Cửa Nam", "Ba Đình", "Ngọc Hà", "Giảng Võ", "Hai Bà Trưng", "Vĩnh Tuy", "Bạch Mai", "Đống Đa", "Kim Liên",
          "Văn Miếu - Quốc Tử Giám", "Láng", "Ô Chợ Dừa", "Hồng Hà", "Lĩnh Nam", "Hoàng Mai", "Vĩnh Hưng", "Tương Mai", "Định Công",
          "Hoàng Liệt", "Yên Sở", "Thanh Xuân", "Khương Đình", "Phương Liệt", "Cầu Giấy", "Nghĩa Đô", "Yên Hòa", "Tây Hồ", "Phú Thượng",
          "Tây Tựu", "Phú Diễn", "Xuân Đỉnh", "Đông Ngạc", "Thượng Cát", "Từ Liêm", "Xuân Phương", "Tây Mỗ", "Đại Mỗ", "Long Biên",
          "Bồ Đề", "Việt Hưng", "Phúc Lợi", "Hà Đông", "Dương Nội", "Yên Nghĩa", "Phú Lương", "Kiến Hưng", "Thanh Liệt", "Chương Mỹ",
          "Sơn Tây", "Tùng Thiện"]
XA = ["Thanh Trì", "Đại Thanh", "Nam Phù", "Ngọc Hồi", "Thượng Phúc", "Thường Tín", "Chương Dương", "Hồng Vân", "Phú Xuyên",
      "Phượng Dực", "Chuyên Mỹ", "Đại Xuyên", "Thanh Oai", "Bình Minh", "Tam Hưng", "Dân Hòa", "Vân Đình", "Ứng Thiên", "Hòa Xá",
      "Ứng Hòa", "Mỹ Đức", "Hồng Sơn", "Phúc Sơn", "Hương Sơn", "Phú Nghĩa", "Xuân Mai", "Trần Phú", "Hòa Phú", "Quảng Bị",
      "Minh Châu", "Quảng Oai", "Vật Lại", "Cổ Đô", "Bất Bạt", "Suối Hai", "Ba Vì", "Yên Bài", "Đoài Phương", "Phúc Thọ", "Phúc Lộc",
      "Hát Môn", "Thạch Thất", "Hạ Bằng", "Tây Phương", "Hòa Lạc", "Yên Xuân", "Quốc Oai", "Hưng Đạo", "Kiều Phú", "Phú Cát",
      "Hoài Đức", "Dương Hòa", "Sơn Đồng", "An Khánh", "Đan Phượng", "Ô Diên", "Liên Minh", "Gia Lâm", "Thuận An", "Bát Tràng",
      "Phù Đổng", "Thư Lâm", "Đông Anh", "Phúc Thịnh", "Thiên Lộc", "Vĩnh Thanh", "Mê Linh", "Yên Lãng", "Tiến Thắng", "Quang Minh",
      "Sóc Sơn", "Đa Phúc", "Nội Bài", "Trung Giã", "Kim Anh"]
UNITS = [f"Phường {n}" for n in PHUONG] + [f"Xã {n}" for n in XA]


def _n(s):
    s = unicodedata.normalize("NFD", str(s or "").lower()).replace("đ", "d")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_BY = {}
for _u in UNITS:
    _BY.setdefault(_n(_u), _u)
    _BY.setdefault(_n(_u.split(" ", 1)[1]), _u)  # "Văn Miếu - Quốc Tử Giám" không kèm chữ Phường (tên trùng giữa phường và xã: lấy phường)


def canon(name):
    """Tên AI / người nhập → đúng tên đơn vị trong UNITS, không khớp → ""."""
    return _BY.get(_n(name), "")


_IN_ADDR = sorted(((re.compile(r"\b(?:phuong|xa|p)\s+" + re.escape(_n(u.split(' ', 1)[1])) + r"\b"), u) for u in UNITS),
                  key=lambda x: -len(x[0].pattern))


def from_address(addr):
    """Địa chỉ có ghi rõ "phường X" / "xã Y" theo tên mới → đơn vị đó."""
    a = " " + _n(addr) + " "
    for rx, u in _IN_ADDR:
        if rx.search(a):
            return u
    return ""


def from_point(lat, lng):
    """Toạ độ nằm trong ranh giới phường/xã đã số hoá trên bản đồ Xanh24 (bảng wards) → tên đơn vị."""
    if lat is None or lng is None:
        return ""
    try:
        import json
        from db import q
        from geoutil import point_in_geom
        for r in q("SELECT name, geometry FROM wards WHERE published=1 AND geometry IS NOT NULL"):
            if point_in_geom(lng, lat, json.loads(r["geometry"])):
                return canon(r["name"])
    except Exception as e:  # noqa
        print(f"  (hn_wards: không tra được phường theo toạ độ: {type(e).__name__})")
    return ""
