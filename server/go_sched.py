"""Xếp lịch, định giá động và đấu thầu "phát ngay" cho Xanh24 Go! (logic thuần, không CSDL).

Mô hình:
- Mỗi màn hình có quỹ quảng cáo CAP_SEC giây / giờ. Một chiến dịch thường chiếm PLAYS_PER_HOUR lượt × thời lượng mỗi giờ trong khung đã chọn.
  Độ kín (occ) của một khung = tổng giây đã đặt / (quỹ × số giờ). Kín >= 100% thì hết chỗ.
- Giá = giá niêm yết gl.price() × trung bình (hệ số giờ vàng × hệ số độ kín) của các khung (ngày × khung giờ) đã chọn.
  Giờ vàng: 5–7h và 17–22h. Khung càng kín giá càng cao để người đặt sớm được giá tốt, người đặt sát giờ trả cao hơn.
- Nội dung phải duyệt (ảnh/chữ tự viết) cần REVIEW_LEAD_H giờ; lời chúc mẫu duyệt tự động chỉ cần AUTO_LEAD_MIN phút.
  Khung bắt đầu trước mốc đó thì khách không đặt được (hiện "đã khoá").
- "Phát ngay": cửa sổ NOW_WINDOW_SEC chen vào lịch sẵn có. Mỗi cửa sổ/màn hình nhận tối đa NOW_CAP_PER_WINDOW chiến dịch;
  ai trả giá cao (bậc thầu) được xếp trước, nếu cửa sổ đã đầy thì bị đẩy sang cửa sổ kế tiếp.
"""
from datetime import datetime, time, timedelta

import go_logic as gl

ICT = gl.ICT
# (từ giờ, đến giờ, nhãn)
SLOTS = gl.SLOTS
LABEL = {"som": "Sáng sớm", "sang": "Sáng", "trua": "Trưa", "chieu": "Chiều", "toi": "Tối"}
GOLD_HOURS = tuple(range(5, 7)) + tuple(range(17, 22))
CAP_SEC = 1800               # quỹ quảng cáo mỗi giờ / màn hình (giây)
PLAYS_PER_HOUR = 6           # lượt phát mỗi giờ của một chiến dịch thường
REVIEW_LEAD_H = 4            # duyệt nội dung tự viết / ảnh của khách
AUTO_LEAD_MIN = 15           # lời chúc mẫu (duyệt tự động)
MIN_REMAIN_MIN = 30          # khung còn dưới mức này thì không bán

BID_TIERS = {0: ("Chuẩn", 0.0, 3, 90), 1: ("Ưu tiên", 0.4, 6, 93), 2: ("Đầu hàng", 1.0, 10, 97)}  # bậc: (nhãn, +giá, lượt ước tính, priority)
NOW_WINDOW_SEC = 300
NOW_CAP_PER_WINDOW = 3
NOW_MAX_SHIFT = 12           # đẩy tối đa 12 cửa sổ (1 giờ)


def hour_mult(h):
    return 1.6 if 17 <= h < 22 else 1.5 if 5 <= h < 7 else 1.0


def slot_mult(key):
    a, b = SLOTS[key]
    return sum(hour_mult(h) for h in range(a, b)) / (b - a)


def occ_mult(occ):
    """Hệ số theo độ kín 0..1. Càng kín càng đắt."""
    if occ >= 1:
        return None
    return 1.0 if occ < .4 else 1.15 if occ < .7 else 1.35 if occ < .9 else 1.6


def occ_state(occ):
    return "full" if occ >= 1 else "tight" if occ >= .7 else "ok"


def lead(pre):
    """Thời gian chờ duyệt tối thiểu trước khi lên sóng."""
    return timedelta(minutes=AUTO_LEAD_MIN) if pre else timedelta(hours=REVIEW_LEAD_H)


def plays_per_slot(key, dur=None):
    """Số lượt phát / ngày / màn hình trong một khung."""
    a, b = SLOTS[key]
    return (b - a) * PLAYS_PER_HOUR


def secs_per_hour(dur):
    return PLAYS_PER_HOUR * dur


def window(day, key):
    a, b = SLOTS[key]
    return (datetime.combine(day, time(a), tzinfo=ICT), datetime.combine(day, time(b), tzinfo=ICT))


def windows(first, days, keys, earliest):
    """Các khung (bắt đầu, kết thúc) còn bán được: kết thúc sau `earliest` ít nhất MIN_REMAIN_MIN. Bắt đầu cắt theo `earliest`."""
    out = []
    for d in range(days):
        day = first + timedelta(days=d)
        for k in keys:
            if k not in SLOTS:
                continue
            s, e = window(day, k)
            if e - max(s, earliest) >= timedelta(minutes=MIN_REMAIN_MIN):
                out.append((day, k, max(s, earliest), e))
    return sorted(out, key=lambda x: x[2])


def occupancy(booked, screens, day, key):
    """Độ kín lớn nhất trong các màn hình đã chọn. `booked`: {(device, yyyy-mm-dd, key): giây mỗi giờ đã đặt}."""
    a, b = SLOTS[key]
    worst = 0.0
    for s in screens:
        worst = max(worst, booked.get((s, day.isoformat(), key), 0) / CAP_SEC)
    return min(worst, 1.0) if worst < 1 else 1.0


def quote(n_screens, screens, first, days, keys, dur, earliest, pre, booked):
    """Báo giá kèm chi tiết từng khung. Trả về dict hoặc (None, lỗi)."""
    wins = windows(first, days, keys, earliest)
    if not wins:
        return None, "Các khung giờ đã chọn đã qua hoặc không kịp duyệt, hãy chọn ngày/khung khác"
    detail, fs, plays = [], [], 0
    for day, k, s, e in wins:
        occ = occupancy(booked, screens, day, k)
        om = occ_mult(occ + secs_per_hour(dur) / CAP_SEC if occ < 1 else occ)
        if om is None:
            return None, f"Khung {LABEL[k].lower()} ngày {day.strftime('%d/%m')} đã kín, hãy chọn khung khác"
        f = slot_mult(k) * om
        hrs = (e - s).total_seconds() / 3600
        p = round(hrs * PLAYS_PER_HOUR) * n_screens
        plays += p
        fs.append(f)
        detail.append({"day": day.isoformat(), "key": k, "label": LABEL[k], "occ": round(occ, 2), "factor": round(f, 2), "plays": p})
    base_tot, _, _ = gl.price(n_screens, False, dur, len(keys), days)
    avg = sum(fs) / len(fs)
    total = int(base_tot * avg / 1000 + .5) * 1000
    promo = n_screens == 3
    fin = int(total * .5 / 1000 + .5) * 1000 if promo else total
    return {"base": base_tot, "factor": round(avg, 2), "total": total, "amount": fin, "promo": promo, "plays": plays,
            "slots": detail, "earliest": earliest.isoformat()}, None


def now_price(n_screens, bid, occ_now):
    """Giá "phát ngay": giá nền × (1 + bậc thầu) × hệ số độ kín giờ hiện tại × hệ số giờ vàng."""
    om = occ_mult(occ_now) or 1.6
    return int(gl.NOW_PRICE * n_screens * (1 + BID_TIERS[bid][1]) * om / 1000 + .5) * 1000


def expand_booked(rows, dur_of=None):
    """rows: [(device, day(date), key, dur_sec)] → {(device, iso, key): giây/giờ}."""
    out = {}
    for dev, day, key, dur in rows:
        k = (dev, day.isoformat(), key)
        out[k] = out.get(k, 0) + secs_per_hour(dur)
    return out


def now_window_start(now_dt):
    t = int(now_dt.timestamp())
    return datetime.fromtimestamp(t - t % NOW_WINDOW_SEC, tz=now_dt.tzinfo)


def allocate_now(taken, bid, base_idx=0):
    """Chọn cửa sổ cho một chiến dịch phát ngay.
    taken: {chỉ số cửa sổ: {mã chiến dịch: bậc thầu}} (các chiến dịch đang giữ cửa sổ trên các màn hình đã chọn).
    Trả về (idx, mã chiến dịch bị đẩy hoặc None). Cửa sổ còn chỗ → vào luôn. Đầy → nếu bậc thầu mới cao hơn chiến dịch thấp nhất
    thì chiếm chỗ và chiến dịch đó bị đẩy sang cửa sổ sau; không thì xét cửa sổ kế tiếp. None = hết chỗ trong NOW_MAX_SHIFT cửa sổ."""
    for i in range(base_idx, base_idx + NOW_MAX_SHIFT):
        cur = taken.get(i, {})
        if len(cur) < NOW_CAP_PER_WINDOW:
            return i, None
        victim = min(cur, key=lambda c: (cur[c], -c))
        if bid > cur[victim]:
            return i, victim
    return None, None
