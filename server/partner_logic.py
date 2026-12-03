"""Logic thuần (không CSDL) của cổng đối tác: mã đơn, hạn duyệt theo giờ làm việc, quy tắc chuyển trạng thái, kiểm tra đầu vào."""
import re
import secrets
from datetime import datetime, timedelta, timezone

ICT = timezone(timedelta(hours=7))                 # Asia/Ho_Chi_Minh, không có giờ mùa hè
WORK_START, WORK_END = 8, 17                       # 08:00–17:00, thứ Hai–thứ Sáu (giả định, có thể đổi)
REVIEW_SLA_HOURS = 4                               # quyết định của chủ dự án

# Trạng thái được phép chuyển. Hoàn tiền 100% chỉ khi chưa duyệt nội dung (paid / in_review).
TRANSITIONS = {
    "draft":           {"pending_payment", "cancelled"},
    "pending_payment": {"paid", "cancelled"},
    "paid":            {"in_review", "refunded"},
    "in_review":       {"approved", "refunded"},
    "approved":        {"scheduled"},
    "scheduled":       {"live"},
    "live":            {"completed"},
    "completed":       set(),
    "refunded":        set(),
    "cancelled":       set(),
}
REFUNDABLE = {"paid", "in_review"}
PARTNER_CANCELLABLE = {"draft", "pending_payment"}

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"   # bỏ ký tự dễ nhầm 0 O 1 I
USERNAME_RE = re.compile(r"[a-z0-9._-]{3,40}")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 .()-]{7,24}$")
TAX_ID_RE = re.compile(r"^[0-9]{10}(-[0-9]{3})?$")


def new_order_code():
    """Mã đơn dùng làm nội dung chuyển khoản, ví dụ X24K7M2QP."""
    return "X24" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))


def can_transition(frm, to):
    return to in TRANSITIONS.get(frm, set())


def _is_workday(d):
    return d.weekday() < 5


def _next_workday_start(d):
    d = (d + timedelta(days=1)).replace(hour=WORK_START, minute=0, second=0, microsecond=0)
    while not _is_workday(d):
        d += timedelta(days=1)
    return d


def add_working_hours(start, hours=REVIEW_SLA_HOURS):
    """Cộng `hours` giờ làm việc (08:00–17:00 thứ Hai–thứ Sáu, giờ Việt Nam) vào `start`. Trả về datetime có múi giờ."""
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    cur = start.astimezone(ICT)
    remaining = timedelta(hours=hours)
    while True:
        if not _is_workday(cur) or cur.hour >= WORK_END:
            cur = _next_workday_start(cur)
            continue
        if cur.hour < WORK_START:
            cur = cur.replace(hour=WORK_START, minute=0, second=0, microsecond=0)
        day_end = cur.replace(hour=WORK_END, minute=0, second=0, microsecond=0)
        room = day_end - cur
        if remaining <= room:
            return cur + remaining
        remaining -= room
        cur = _next_workday_start(cur)


def clean_registration(d):
    """Kiểm tra dữ liệu đăng ký đối tác. Trả về (giá trị đã chuẩn hoá, lỗi). Lỗi là None nếu hợp lệ."""
    v = {
        "username": str(d.get("username") or "").strip().lower(),
        "company_name": " ".join(str(d.get("company_name") or "").split()),
        "tax_id": str(d.get("tax_id") or "").strip(),
        "contact_name": " ".join(str(d.get("contact_name") or "").split()),
        "phone": str(d.get("phone") or "").strip(),
        "email": str(d.get("email") or "").strip().lower(),
        "source": re.sub(r"[^A-Za-z0-9_-]", "", str(d.get("source") or ""))[:40],
    }
    if not USERNAME_RE.fullmatch(v["username"]):
        return v, "Tên đăng nhập phải có 3–40 ký tự a-z, 0-9, . _ -"
    if not 2 <= len(v["company_name"]) <= 200:
        return v, "Cần tên doanh nghiệp hoặc cá nhân kinh doanh"
    if v["tax_id"] and not TAX_ID_RE.fullmatch(v["tax_id"]):
        return v, "Mã số thuế gồm 10 chữ số (hoặc 13 chữ số dạng 0123456789-001)"
    if not 2 <= len(v["contact_name"]) <= 150:
        return v, "Cần họ tên người liên hệ"
    if not PHONE_RE.fullmatch(v["phone"]) or not 9 <= len(re.sub(r"\D", "", v["phone"])) <= 15:
        return v, "Cần số điện thoại hợp lệ"
    if len(v["email"]) > 200 or not EMAIL_RE.fullmatch(v["email"]):
        return v, "Cần email hợp lệ"
    return v, None
