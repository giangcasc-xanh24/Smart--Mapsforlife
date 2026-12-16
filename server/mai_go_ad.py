"""Mai tư vấn đăng quảng cáo Xanh24 Go! ngay trong ô chat (không cần AI).

Khi khách nói muốn đăng / chạy quảng cáo, hoặc đang kể chuyện khai trương, giảm giá, sự kiện, tuyển người…, Mai trả một thẻ:
- mục tiêu đoán từ câu hỏi + lịch sử (khai trương, khuyến mãi, sự kiện, tuyển dụng, ra món mới, lời chúc),
- vài màn hình đang có (điểm công cộng CG-* + Nền tảng web Xanh24 Go!),
- 3 gói từ nhỏ tới lớn tính đúng giá như trang đối tác (go_logic.price), gói giữa được "Mai khuyên" (đang giảm 50%),
- nút "Đặt quảng cáo ngay" mở trang tạo chiến dịch với mẫu + số màn + số ngày + khung giờ chọn sẵn.
"""
import re
import urllib.parse

import go_logic as gl

# ý muốn quảng cáo rõ ràng (câu đã bỏ dấu, có khoảng trắng hai đầu)
AD_RE = re.compile(r" (dang|chay|lam|dat|mua|tao|len|dua|phat) (\w+ )?(quang cao|qc|chien dich|banner) "
                   r"| quang cao (len|tren|o|tai|qua|bang) (\w+ )?(man hinh|xanh24|go) "
                   r"| (man hinh|xanh24 go|go) (\w+ )?quang cao "
                   r"| quang cao (cho|nha hang|quan|cua hang|shop|tiem|spa|cong ty|doanh nghiep|khai truong|su kien) "
                   r"| (goi|gia|bang gia|chi phi) (\w+ )?quang cao | quang cao (gia|het|mat|ton) (bao nhieu|the nao) "
                   r"| advertis(e|ing) | (run|post|book) (an )?ads? ")

# mục tiêu → (nhãn, từ khoá không dấu, tên mẫu trên trang tạo chiến dịch, lời khuyên nội dung)
GOALS = [
    ("khai_truong", "Khai trương", (" khai truong", " grand opening", " mo cua hang", " mo quan", " mo nha hang", " mo tiem",
                                    " mo shop", " mo chi nhanh", " mo them", " opening"),
     "Khai trương", "Nêu rõ ngày giờ khai trương, ưu đãi tuần đầu (VD giảm 20%, tặng đồ uống) và địa chỉ; phát trước ngày mở 2–3 hôm."),
    ("giam_gia", "Khuyến mãi, giảm giá", (" giam gia", " khuyen mai", " sale", " uu dai", " dong gia", " xa hang", " voucher",
                                          " mua 1 tang 1", " black friday"),
     "Sale cuối tuần", "Số % giảm thật to, hạn cuối rõ ràng, thêm mã QR để khách lưu ưu đãi."),
    ("su_kien", "Sự kiện", (" su kien", " workshop", " hoi thao", " live music", " dem nhac", " ra mat", " le hoi", " event"),
     "Sự kiện tối", "Tên sự kiện, ngày giờ, địa điểm và cách đăng ký; nên chạy cả khung tối khi mọi người tan làm."),
    ("tuyen_dung", "Tuyển dụng", (" tuyen dung", " tuyen nguoi", " tuyen nhan vien", " can nguoi", " tuyen phuc vu", " viec lam",
                                  " hiring"),
     "Tuyển dụng", "Vị trí, mức lương, ca làm và số điện thoại / QR ứng tuyển; màn ở sảnh văn phòng hợp tuyển nhân viên trẻ."),
    ("mon_moi", "Ra món mới, sản phẩm mới", (" mon moi", " san pham moi", " menu moi", " ra mat mon", " bo suu tap moi",
                                             " hang moi ve"),
     "Cà phê", "Ảnh món thật đẹp, giá và một lý do để thử ngay (tặng size, giảm giá tuần đầu)."),
]
BIZ_RE = re.compile(r" (nha hang|quan an|quan|cua hang|shop|tiem|spa|salon|cong ty|doanh nghiep|kinh doanh|chi nhanh|thuong hieu|"
                    r"san pham|dich vu|ban hang|khach hang) ")

# 3 gói: (mã, tên, số màn, giây, khung giờ, số ngày, mô tả ngắn)
PACKS = [
    ("thu", "Gói thử", 1, 15, ("chieu",), 1, "1 màn hình, 1 khung giờ trong 1 ngày để thử hiệu quả"),
    ("vang", "Gói nổi bật", 3, 15, ("sang", "toi"), 3, "3 màn hình, khung sáng + tối, liền 3 ngày"),
    ("tuan", "Gói tuần lễ vàng", 5, 30, ("sang", "trua", "toi"), 7, "5 màn hình, video 30 giây, 3 khung giờ, cả tuần"),
]
SLOT_VI = {"som": "sáng sớm", "sang": "sáng", "trua": "trưa", "chieu": "chiều", "toi": "tối"}


def _vnd(n):
    return f"{int(n):,}".replace(",", ".") + "đ"


def goal_of(texts):
    """Mục tiêu quảng cáo đoán từ câu hỏi (và các câu trước); None nếu chưa rõ."""
    for t in texts:
        for g in GOALS:
            if any(k + " " in t for k in g[2]):
                return g[0]
    return None


def wants_ad(nq):
    return bool(AD_RE.search(nq))


def _screens():
    try:
        from db import q, now
        rows = q("SELECT code,name,address,last_seen FROM devices WHERE active=1 AND (code LIKE 'CG-%' OR code='WEB') ORDER BY code") or []
    except Exception as e:
        print(f"  (mai go ad screens: {type(e).__name__}: {e})")
        return [], 0
    t = now()
    live = [r for r in rows if r["code"] == "WEB" or (r["last_seen"] and t - r["last_seen"] < 3600)]
    pick = sorted(live or rows, key=lambda r: (r["code"] != "WEB", r["code"]))
    top = [{"code": r["code"], "name": ("Nền tảng web Xanh24 Go!" if r["code"] == "WEB" else (r["name"] or r["code"]))[:60],
            "where": ("xanh24.com · mọi người dùng web/app" if r["code"] == "WEB" else (r["address"] or ""))[:70],
            "on": r["code"] == "WEB" or r in live} for r in pick[:3]]
    return top, len(rows)


def card(goal=None, lang="vi"):
    """Thẻ tư vấn quảng cáo cho trang /guest. Giá tính đúng như trang đối tác."""
    g = next((x for x in GOALS if x[0] == goal), None)
    top, total = _screens()
    first = next((s["code"] for s in top if s["code"].startswith("CG-")), "")
    packs = []
    for key, name, n, dur, slots, days, desc in PACKS:
        tot, pay, promo = gl.price(n, False, dur, len(slots), days)
        qs = {"from": "mai", "n": n, "days": days, "dur": dur, "slots": ",".join(slots)}
        if first:
            qs["screen"] = first
        if g:
            qs["mau"] = g[3]
        packs.append({"key": key, "name": name, "desc": desc, "screens": n, "dur": dur, "days": days,
                      "slots": [SLOT_VI[s] for s in slots], "total": tot, "pay": pay, "promo": promo,
                      "per_day": int(pay / days / 1000 + .5) * 1000, "best": key == "vang",
                      "url": "/partner/?" + urllib.parse.urlencode(qs)})
    out = {"goal": g[0] if g else "", "label": g[1] if g else "Quảng bá cửa hàng", "tip": g[4] if g else
           "Một câu thật ngắn nói bạn là ai, ưu đãi gì, ở đâu; thêm mã QR để khách lưu lại.",
           "screens": top, "n_screens": total, "packs": packs,
           "url": packs[1]["url"], "more": "/partner/"}
    return out


def answer(question_nq, hist=None, lang="vi"):
    name = "anh/chị"  # x24_guest đổi "anh/chị" thành cách gọi chủ tài khoản (mai_person.personalize)
    """Câu trả lời + thẻ khi khách muốn đăng quảng cáo (gọi trước AI)."""
    texts = [question_nq] + [" " + _n(h.get("q") or "") + " " for h in reversed(hist or [])]
    c = card(goal_of(texts), lang)
    p = c["packs"][1]
    if lang == "en":
        txt = (f"Great idea! Mai prepared 3 Xanh24 Go! packages for your {c['label'].lower()}. "
               f"Mai recommends the middle one: {p['screens']} screens for {p['days']} days, now 50% off at {_vnd(p['pay'])}.")
    else:
        lead = f"Mai lên sẵn kế hoạch quảng cáo {c['label'].lower()} trên màn hình Xanh24 Go! cho {name} rồi ạ." if c["goal"] else \
            f"Mai lên sẵn 3 gói quảng cáo trên màn hình Xanh24 Go! cho {name} rồi ạ."
        txt = (f"{lead} Mai khuyên {p['name'].replace('Gói ', 'gói ')}: {p['screens']} màn hình, khung {' và '.join(p['slots'])}, "
               f"liền {p['days']} ngày, đang giảm 50% chỉ còn {_vnd(p['pay'])} (khoảng {_vnd(p['per_day'])} mỗi ngày). "
               f"Anh/chị bấm “Đặt quảng cáo ngay”, Mai đã chọn sẵn mẫu và khung giờ.")
    return {"kind": "answer", "text": txt, "links": [], "go_ad": c, "intent": "đăng quảng cáo Xanh24 Go!"}


def _n(s):
    import sb_mai
    return sb_mai.norm(s)


def from_ai(raw):
    """AI đánh dấu {"go_ad": {"goal": "khai_truong"}} khi khách kể chuyện kinh doanh → máy chủ gắn thẻ (giá do máy chủ tính)."""
    if raw is True:
        return card(None)
    if not isinstance(raw, dict):
        return None
    goal = str(raw.get("goal") or "")
    return card(goal if any(g[0] == goal for g in GOALS) else None)
