"""Logic thuần của cổng đối tác: hạn duyệt 4 giờ làm việc, mã đơn, quy tắc trạng thái, kiểm tra đăng ký."""
import os, sys
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
import partner_logic as pl


def check(cond, msg):
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    print("  ✓", msg)


def ict(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=pl.ICT)


def due(start):
    return pl.add_working_hours(start).astimezone(pl.ICT).strftime("%a %H:%M")

# 2026-12-07 là thứ Hai
check(due(ict(2026, 12, 7, 10)) == "Mon 14:00", "thứ Hai 10:00 → thứ Hai 14:00")
check(due(ict(2026, 12, 7, 15)) == "Tue 10:00", "thứ Hai 15:00 → thứ Ba 10:00 (2 giờ hôm nay + 2 giờ hôm sau)")
check(due(ict(2026, 12, 11, 16)) == "Mon 11:00", "thứ Sáu 16:00 → thứ Hai 11:00 (bỏ cuối tuần)")
check(due(ict(2026, 12, 12, 10)) == "Mon 12:00", "thứ Bảy 10:00 → thứ Hai 12:00")
check(due(ict(2026, 12, 7, 6)) == "Mon 12:00", "thứ Hai 06:00 (trước giờ làm) → 12:00")
check(due(ict(2026, 12, 7, 17)) == "Tue 12:00", "đúng 17:00 (hết giờ) → thứ Ba 12:00")
check(due(datetime(2026, 12, 7, 3, 0)) == "Mon 14:00", "datetime không múi giờ coi là UTC (03:00 UTC = 10:00 VN → 14:00)")

codes = {pl.new_order_code() for _ in range(200)}
check(all(c.startswith("X24") and len(c) == 9 for c in codes), "mã đơn dạng X24 + 6 ký tự")
check(not any(ch in c[3:] for c in codes for ch in "01OI"), "mã đơn không có ký tự dễ nhầm 0 1 O I")
check(len(codes) > 190, "mã đơn ngẫu nhiên, ít trùng")

check(pl.can_transition("draft", "pending_payment") and not pl.can_transition("draft", "paid"), "nháp chỉ sang chờ thanh toán")
check(pl.can_transition("pending_payment", "paid") and pl.can_transition("pending_payment", "cancelled"), "chờ thanh toán → đã trả hoặc huỷ")
check(pl.can_transition("in_review", "refunded") and not pl.can_transition("approved", "refunded"), "hoàn tiền được khi đang duyệt, không hoàn sau khi đã duyệt")
check(not pl.can_transition("refunded", "paid") and not pl.can_transition("cancelled", "draft"), "trạng thái cuối không đi tiếp")
check(pl.REFUNDABLE == {"paid", "in_review"} and pl.PARTNER_CANCELLABLE == {"draft", "pending_payment"}, "tập trạng thái hoàn/huỷ đúng chính sách")

ok = {"username": " Cong.Ty-A ", "company_name": "  Công ty   A ", "tax_id": "0123456789", "contact_name": "Nguyễn Văn A",
      "phone": "0912 345 678", "email": "A@Example.com", "source": "HK-01<script>"}
v, e = pl.clean_registration(ok)
check(e is None and v["username"] == "cong.ty-a" and v["company_name"] == "Công ty A" and v["email"] == "a@example.com", "đăng ký hợp lệ được chuẩn hoá")
check(v["source"] == "HK-01script", "mã nguồn QR bị lọc ký tự lạ")
for field, bad, frag in (("username", "a b", "Tên đăng nhập"), ("company_name", "", "doanh nghiệp"), ("tax_id", "123", "Mã số thuế"),
                         ("contact_name", "", "người liên hệ"), ("phone", "abc", "điện thoại"), ("email", "x@", "email")):
    _, e = pl.clean_registration({**ok, field: bad})
    check(e and frag in e, f"từ chối {field} sai")
_, e = pl.clean_registration({**ok, "tax_id": ""})
check(e is None, "mã số thuế để trống được phép (cá nhân kinh doanh)")
print("OK")
