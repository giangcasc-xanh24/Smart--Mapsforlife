"""Mai nói lại câu soạn sẵn cho tự nhiên.

Các lối tắt (thời tiết, tìm quanh đây, chỉ đường, menu nước) lấy số liệu thật rồi ghép vào một mẫu câu cố định nên nghe như bot. Ở đây AI chỉ
VIẾT LẠI LỜI từ chính dữ kiện đó, theo đúng câu khách vừa hỏi. Không thêm được số liệu mới: có con số lạ, thiếu tên nơi gần nhất, lỗi hoặc
chậm quá thì dùng câu mẫu như cũ. Thẻ đồ hoạ, nút bấm giữ nguyên. Túi Xu, giá gói quảng cáo KHÔNG qua đây (tiền phải đúng từng chữ).
Tắt: MAI_TONE=0. Thời gian chờ tối đa: MAI_TONE_TIMEOUT (giây, mặc định 4)."""
import os
import re

SYSTEM = """Bạn là Mai, cô trợ lý riêng người Hà Nội của khách trên xanh24.com. Hệ thống đã tìm xong dữ kiện và sẽ hiện một THẺ đầy đủ ngay dưới
lời Mai. Bạn viết lời Mai nói với khách.
- Trả lời đúng điều khách hỏi ngay câu đầu, như đang nhắn tin với người quen. Hỏi "có lạnh không" thì nói lạnh hay không trước.
- Chỉ chọn 1–2 dữ kiện đáng nói nhất, phần còn lại khách xem trên thẻ. Không đọc bản tin, không liệt kê hết số.
- Có thể thêm một lời quan tâm hoặc gợi ý nhỏ hợp tình huống. Không hỏi thêm cho có.
- CHỈ dùng dữ kiện được đưa: không thêm số, tên nơi, giờ, giá nào khác; không đổi ý dữ kiện. Số viết bằng chữ số đúng như dữ kiện.
- Dữ kiện nhắc khách bấm hay chọn gì thì vẫn mời khách làm việc đó.
- 1–3 câu, dưới 45 từ. Không mở đầu giống các câu Mai vừa nói. Không markdown, emoji, đường link. Không nói đã uống hay đã nhận quà.
Chỉ viết lời của Mai, không giải thích."""


def on():
    return os.environ.get("MAI_TONE", "1") != "0"


def _nums(s):
    return set(re.findall(r"\d+", s))


def ok(text, facts, question="", must=""):
    """Lời viết lại dùng được không: đủ ngắn, không có con số ngoài dữ kiện, vẫn nêu nơi gần nhất."""
    return bool(8 <= len(text) <= 420 and _nums(text) <= _nums(facts + " " + question) and "http" not in text and not re.search(r"[{}<>*#]", text)
                and (not must or must.lower() in text.lower()))


def fits(res):
    """Loại câu nên nói lại: có số liệu / thẻ đi kèm. Câu hỏi lại, câu báo lỗi, ví, quảng cáo, địa chỉ nhà (keep) giữ nguyên."""
    return bool(res and res.get("text") and not res.get("need_geo") and not res.get("keep") and not res.get("handoff") and not res.get("wallet") and not res.get("go_ad")
                and (res.get("weather") or res.get("spots") or res.get("drinks") or res.get("cards")))


def say(question, res, lang="vi", hist=None, person=None):
    """Trả bản sao của res với lời tự nhiên hơn (thêm "toned": True), hoặc chính res nếu không viết lại được."""
    if not on() or not fits(res):
        return res
    try:
        import mai_person
        import sb_mai
        if not sb_mai.chat_on():
            return res
        facts = res["text"]
        must = str((res.get("spots") or [{}])[0].get("name") or "") if not res.get("weather") else ""
        if must and must not in facts:
            must = ""
        last = "\n".join("- " + str(h.get("a") or "")[:120] for h in (hist or [])[-3:])
        body = {"_feature": "mai_tone", "model": sb_mai._chat_model(False), "max_tokens": 800, "output_config": {"effort": "low"},
                "system": [{"type": "text", "text": SYSTEM + mai_person.ctx(person, lang)}],
                "messages": [{"role": "user", "content": f"(lang={lang}) KHÁCH VỪA HỎI: {str(question)[:300]}\n\nDỮ KIỆN: {facts}"
                                                         + (f"\n\nCÁC CÂU MAI VỪA NÓI:\n{last}" if last else "")}]}
        j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_TONE_TIMEOUT", "4")))
        if j.get("stop_reason") not in (None, "end_turn", "stop"):
            return res
        t = re.sub(r"\s+", " ", "".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")).strip().strip('"“”')
        if not ok(t, facts, str(question), must):
            print("  (mai tone: bỏ bản viết lại, dùng câu mẫu)")
            return res
        return dict(res, text=t, toned=True)
    except Exception as e:
        print(f"  (mai tone: {type(e).__name__}: {e})")
        return res
