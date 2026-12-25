"""Hồ sơ chủ tài khoản cho Mai (trợ lý riêng): tên gọi, giới tính, tuổi → xưng hô gần gũi và tư vấn hợp người.

Đọc lại từ cms_accounts ở MỖI câu hỏi (không dựa vào lịch sử trò chuyện) nên Mai không bao giờ "quên" tên chủ tài khoản.
Chỉ dùng cho tài khoản đang đăng nhập; khách vãng lai → None (Mai gọi "anh/chị").
"""
import re
from datetime import date

from db import q


def profile(uid):
    if not uid:
        return None
    r = q("SELECT username, full_name, gender, birth_date FROM cms_accounts WHERE id=? AND active=1", (uid,), one=True)
    if not r:
        return None
    full = re.sub(r"\s+", " ", str(r["full_name"] or "")).strip()
    name = full.split(" ")[-1] if full else str(r["username"] or "")
    name = name[:1].upper() + name[1:].lower() if name.isupper() or name.islower() else name  # "GIANG" → "Giang"
    gender = str(r["gender"] or "")
    age = None
    try:
        b = date.fromisoformat(str(r["birth_date"] or ""))
        t = date.today()
        age = t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    except ValueError:
        pass
    # tuổi chỉ dùng để chọn cách gọi khi rõ ràng là người nhỏ tuổi; mặc định lịch sự anh / chị
    pro = {"male": "anh", "female": "chị"}.get(gender, "bạn")
    if age is not None and age < 18:
        pro = "bạn"
    import mai_elder
    old = mai_elder.pronoun_for(gender, age)  # từ 60 tuổi: bác / ông / bà / cụ, Mai xưng cháu
    pro = old or pro
    return {"name": name, "full_name": full, "gender": gender, "age": age, "pronoun": pro, "call": f"{pro} {name}".strip(), "elder": bool(old)}


def ctx(p, lang="vi"):
    """Dòng đưa vào câu lệnh của AI (phần thay đổi theo câu hỏi). p["note"]: đang dùng ở đâu (app cho ông bà); p["go"]: đang ở trong app Xanh24 Go!."""
    return _who(p, lang) + str((p or {}).get("note") or "") + str((p or {}).get("go") or "")


def _who(p, lang):
    if not p or not p.get("call"):  # chưa đăng nhập
        return ("\nNGƯỜI DÙNG: khách chưa đăng nhập, gọi \"anh/chị\"." if lang == "vi" else "\nUSER: guest (not logged in).")
    g = {"male": "nam", "female": "nữ"}.get(p["gender"], "chưa cho biết")
    a = f", {p['age']} tuổi" if p["age"] is not None else ""
    if p.get("elder") and lang != "en":
        who = f"{p['full_name'] or p['name']}, " if p.get("name") else ""
        return (f"\nCHỦ TÀI KHOẢN (người đang trò chuyện): {who}người cao tuổi, giới tính {g}{a}. Gọi \"{p['call']}\" (nhiều nhất một lần trong câu trả lời), "
                f"còn lại là \"{p['pronoun']}\"; Mai xưng \"cháu\" hoặc \"Mai\", lễ phép. KHÔNG gọi \"anh\", \"chị\", \"anh/chị\" hay \"bạn\".")
    if lang == "en":
        return f"\nACCOUNT OWNER: {p['name']} (gender: {p['gender'] or 'not given'}{a}). Address them by name."
    return (f"\nCHỦ TÀI KHOẢN (người đang trò chuyện): {p['full_name'] or p['name']} — giới tính {g}{a}. "
            f"Khi gọi tên thì gọi \"{p['call']}\" (nhiều nhất một lần trong câu trả lời), còn lại là \"{p['pronoun']}\"; KHÔNG gọi \"anh/chị\" hay \"bạn\" chung chung.")


def personalize(text, p):
    """Câu trả lời soạn sẵn (không qua AI) dùng "anh/chị": đổi sang cách gọi chủ tài khoản. Lần đầu có tên, sau đó chỉ đại từ."""
    if not p or not p.get("call") or not text:
        return text
    first = [True]

    def rep(m):
        w = p["call"] if first[0] else p["pronoun"]
        first[0] = False
        return w[:1].upper() + w[1:] if m.group(0)[0].isupper() else w
    return re.sub(r"[Aa]nh/chị", rep, text)
