"""Dọn hàng chờ "Chưa có câu trả lời" của Mai (chạy mỗi sáng cùng báo cáo KPI).

Kho kiến thức chỉ hợp với câu có đáp án ổn định. Phần lớn câu trong hàng chờ lại là câu theo giờ, theo vị trí ("tối nay có phim gì",
"quán phở gần đây"), câu nối tiếp ("có", "ở đó có món gì") hoặc lời nói dở: duyệt một đáp án cố định cho chúng thì hôm sau Mai trả lời sai.
Các câu đó được đóng lại kèm lý do; quản trị viên bấm mở lại thì không bị đóng lần nữa. Mục Cảnh báo không động tới.
"""
import re

from db import ex, now, q

MARK = "tự dọn: "

_NEAR = re.compile(r"\b(gan day|quanh day|gan nhat|gan toi|chi duong|tim duong|duong den|duong toi|tu day|vi tri|goi xe|goi grab|goi taxi)\b")
_FOLLOW = re.compile(r"\b(o do|cho do|cai do|mau nay|mau kia|minh chon mau|goi y nhe|tim lai|cai nay|cai kia|ban da viet)\b")
_FIND = re.compile(r"^(mai )?(tim|dat|mo|bat|tat|xem)\b|\b(video|youtube|highlight|anh ve)\b")
_PERSON = re.compile(r"\b(tieu su|doi tu|so dien thoai|nha rieng)\b.*\b(anh|chi|ong|ba|co|chu)\b")
MAX_LEN = 200


def reason(question):
    """Vì sao câu này không nên có đáp án cố định trong kho ("" = nên soạn đáp án)."""
    import mai_qa
    import sb_mai
    n = sb_mai.norm(question)
    if len(n.split()) <= 1:
        return "câu quá ngắn, không rõ hỏi gì"
    if len(str(question)) > MAX_LEN:
        return "đoạn văn riêng của khách"
    if _PERSON.search(n):
        return "hỏi chuyện riêng của một người"
    if _FOLLOW.search(n):
        return "câu nối tiếp, chỉ hiểu được trong cuộc trò chuyện"
    if _NEAR.search(n):
        return "tuỳ vị trí khách, Mai tra bản đồ"
    if _FIND.search(n):
        return "khách nhờ làm một việc, không phải hỏi kiến thức"
    if mai_qa.is_live(question):
        return "thay đổi theo ngày, Mai tra dữ liệu mới"
    return ""


def triage():
    """Đóng các câu không hợp với kho kiến thức. Trả số câu đã đóng."""
    n = 0
    for r in q("SELECT id, question, reason FROM sb_mai_questions WHERE kind IN ('unanswered','ai') AND status IN ('new','drafted')"):
        if str(r["reason"] or "").startswith(MARK):
            continue  # người quản trị đã mở lại
        why = reason(r["question"])
        if why:
            ex("UPDATE sb_mai_questions SET status='dismissed', reason=?, updated_at=?, updated_by='Mai' WHERE id=?", ((MARK + why)[:120], now(), r["id"]))
            n += 1
    return n
