"""Mai với người cao tuổi: hộ lý, người bạn, trợ lý lễ phép (Giang 24/12/2026).

Ba việc:
1. emergency(): câu có dấu hiệu nguy cấp ĐANG xảy ra (đột quỵ, đau ngực, bất tỉnh, ngã nặng, hạ đường huyết, huyết áp ≥ 180/120, uống nhầm
   thuốc, muốn chết…) được trả lời ngay bằng câu soạn sẵn có số 115, KHÔNG qua AI, trước mọi lối tắt và trước bộ lọc từ xấu.
2. state(): nhận ra người đang nói chuyện là người cao tuổi ("elder"), người đang chăm bố mẹ / ông bà ("carer") hoặc ai đó hỏi sức khoẻ
   ("health"), và cách gọi đúng (bác / ông / bà / cụ). Người dùng tự xưng thế nào thì theo thế ấy; không thì theo tuổi trong hồ sơ.
3. ctx(): phần hướng dẫn thêm vào câu lệnh của Mai cho đúng tình huống (chỉ thêm khi cần, nên không làm chậm câu của người khác).

Nguyên tắc bán hàng: không bán khi người dùng đang buồn, đau, lo; không dùng sự cô đơn để xin quà hay thúc mua; không hứa sản phẩm chữa bệnh.
Kiến thức nền nằm ở server/mai_docs/cham-soc-nguoi-cao-tuoi.json (sửa được trong /admin, mục Tài liệu đào tạo).
"""
import re
import unicodedata

ELDER_AGE = 60
W = r"(?<![\wÀ-ỹ])"
E = r"(?![\wÀ-ỹ])"


def _raw(s):
    s = unicodedata.normalize("NFC", str(s or "")).lower()
    return re.sub(r"\s+", " ", s).strip()


def strip(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _pair(pat, ascii_ok=True):
    """Mẫu có dấu + bản không dấu (người lớn tuổi hay gõ không dấu). Bản không dấu chỉ dùng khi cả câu không có dấu."""
    return re.compile(pat), (re.compile(strip(pat)) if ascii_ok else None)


def _hit(pair, raw):
    m = pair[0].search(raw)
    if not m and pair[1] is not None and raw.isascii():
        m = pair[1].search(raw)
    return m


# ------------------------------------------------------------------ 1. nguy cấp
_EMG = [
    ("suicide", _pair(W + r"(muốn|định|nghĩ đến|tính) (chết|tự tử|tự sát|tự vẫn|kết liễu)" + E + r"|" + W + r"(không|chẳng|chả|ko) (muốn|thiết|buồn) sống" + E
                      + r"|" + W + r"chết (đi |quách )?(cho xong|cho rồi|cho nhẹ|cho khuất|còn hơn|quách)" + E + r"|" + W + r"(muốn|định) chết đi" + E
                      + r"|" + W + r"(tự tử|tự sát|tự vẫn)" + E)),
    ("stroke", _pair(W + r"(méo miệng|méo mồm|méo mặt|liệt nửa người|(yếu|tê|liệt)( hẳn| bại)? (một|1|nửa) (bên|người)|"
                     r"(đột nhiên|đột ngột|tự nhiên|tự dưng|bỗng|bỗng nhiên)( [\wÀ-ỹ]+){0,3} (nói ngọng|nói khó|nói không ra|không nói được|mất thị lực|không nhìn thấy)|"
                     r"(đang|có lẽ|chắc|nghi)( là)?( bị)? (đột quỵ|tai biến)|hình như( [\wÀ-ỹ]+){0,4} (đột quỵ|tai biến))" + E)),
    ("unconscious", _pair(W + r"(bất tỉnh|ngất xỉu|ngất rồi|ngất lịm|(gọi|lay) (mãi )?(không|ko) (tỉnh|dậy|thưa)|ngừng thở|ngưng thở|không thở được|khó thở (quá|dữ dội|lắm)|thở không nổi)" + E)),
    ("unconscious", _pair(W + r"(hôn mê|co giật|tím tái)" + E, False)),
    ("heart", _pair(W + r"(đau|tức|thắt|nặng|đè)( [\wÀ-ỹ]+)? (ngực|tim)( [\wÀ-ỹ]+){0,2} (quá|dữ dội|lắm|lan|khó thở|vã mồ hôi)" + E
                    + r"|" + W + r"(đang|tự nhiên|đột nhiên|bỗng|thấy|bị)( [\wÀ-ỹ]+){0,2} (đau thắt ngực|đau ngực|tức ngực|đau tức ngực|thắt ngực)" + E)),
    ("poison", _pair(W + r"uống (nhầm|quá liều|trùng|gấp đôi|quá nhiều)( [\wÀ-ỹ]+){0,2} (thuốc|viên|liều)" + E + r"|" + W + r"uống thuốc (nhầm|quá liều|hai lần|2 lần|trùng)" + E + r"|" + W + r"quá liều thuốc" + E)),
    ("fall", _pair(W + r"(ngã|té)" + E + r".{0,60}" + W + r"(không (đứng|ngồi|dậy|nhấc|cử động)|chảy máu|đập đầu|gãy|đau (quá|dữ dội|lắm))", False)),
    ("fall", (re.compile(r"\b(bi nga|nga cau thang|nga trong nha tam|te nga)\b.{0,60}\b(khong (dung|ngoi|day|nhac)|chay mau|dap dau)\b"),) * 2),
    ("hypo", _pair(W + r"(tụt|hạ) đường( huyết)?" + E + r".{0,40}" + W + r"(run|vã|lả|choáng|mệt|xỉu|quá|rồi)" + E + r"|" + W + r"(đang|bị) (tụt|hạ) đường( huyết)?" + E
                   + r"|" + W + r"tiểu đường" + E + r".{0,50}" + W + r"(run tay|run rẩy|vã mồ hôi|lả đi|người lả)" + E)),
]
# hỏi để biết, chuyện đã qua, chuyện trên phim: không phải đang xảy ra → để AI trả lời
_INFO = _pair(W + r"(là gì|là sao|phòng (ngừa|tránh|bệnh|chống)|cách phòng|để phòng|tránh (bị )?đột quỵ|nguyên nhân|tìm hiểu|bài viết|phim|truyện|bài hát|năm ngoái|năm trước|hồi trước|"
              r"ngày xưa|trước đây|từng bị|đã khỏi|sau khi bị|di chứng|phục hồi|soạn|tóm tắt|viết (bài|giúp)|thế nào là|nhận biết)" + E)
_INFO_SUI = _pair(W + r"(phim|truyện|bài hát|bài viết|tóm tắt|soạn|thống kê|phòng chống|nhân vật)" + E)
_IDIOM = re.compile(r"(cười|mệt|đói|nóng|lạnh|rét|đau|khát|bận|sợ|ngon|vui|thích|yêu|ngại|xấu hổ|tức|ngứa|cuoi|met|doi|nong|lanh|ret|dau|khat) (muốn|muon) (chết|chet)")
_BP = re.compile(r"(?<!\d)(\d{2,3}) ?(?:/|-|trên|tren) ?(\d{2,3})(?!\d)")

TEXT = {
    "stroke": "Đây có thể là đột quỵ, từng phút đều quý. {call} gọi 115 NGAY nhé, đừng chờ xem có đỡ không. Trong lúc chờ: để người bệnh nằm nghiêng, đầu hơi cao, nới cổ áo; "
              "không cho ăn uống hay uống thuốc gì, không cạo gió, không chích máu. Nhớ giờ bắt đầu bị để báo bác sĩ.",
    "heart": "Đau tức ngực có thể là bệnh tim, không nên chờ. {call} ngồi nghỉ ngay, đừng đi lại, gọi 115 và báo người bên cạnh, nhất là khi đau quá vài phút, lan ra tay, hàm, lưng, "
             "khó thở hay vã mồ hôi. Đừng tự lái xe đi viện. Có thuốc bác sĩ đã kê riêng cho cơn đau ngực thì dùng đúng lời dặn.",
    "unconscious": "Đây là tình huống cấp cứu, {call} gọi 115 NGAY và hô người xung quanh đến giúp. Nếu còn thở: đặt nằm nghiêng, nới cổ áo, không đổ nước hay thuốc vào miệng. "
                   "Nếu không thở: bật loa ngoài điện thoại, làm theo hướng dẫn ép tim của tổng đài 115.",
    "fall": "{call} đừng cố đứng dậy hay để ai kéo dậy vội, dễ làm nặng thêm nếu có gãy xương. Nằm yên, giữ ấm, gọi người nhà và gọi 115 nếu đau nhiều, không cử động được, chảy máu, "
            "va đập đầu, hoặc đang uống thuốc chống đông máu. Có chảy máu thì lấy khăn sạch ép chặt vào vết thương.",
    "hypo": "Nghe giống tụt đường huyết. Nếu còn tỉnh và nuốt được: uống ngay nửa cốc nước ngọt hoặc nước đường, hay ngậm vài viên kẹo, đo lại sau 15 phút, chưa lên thì lặp lại, rồi ăn nhẹ. "
            "Nếu lơ mơ, co giật hoặc không nuốt được thì KHÔNG cho ăn uống gì, gọi 115 ngay. Đỡ rồi {call} vẫn nên báo bác sĩ để xem lại thuốc.",
    "poison": "{call} đừng uống thêm thuốc nào và đừng tự gây nôn. Gọi ngay bác sĩ đang điều trị hoặc cơ sở y tế gần nhất, đọc tên thuốc, số viên và giờ đã uống, giữ lại vỏ thuốc. "
              "Nếu buồn ngủ lạ thường, khó thở, choáng, tím tái thì gọi 115 ngay.",
    "bp": "Mức huyết áp này rất cao. {call} ngồi nghỉ yên 5 phút rồi đo lại. Nếu vẫn từ 180/120 trở lên thì đến cơ sở y tế ngay hôm nay. Nếu có đau ngực, khó thở, đau đầu dữ dội, nhìn mờ, "
          "yếu tay chân hay nói khó thì gọi 115 luôn. Đừng tự uống thêm thuốc hay ngậm thuốc hạ áp khi bác sĩ chưa dặn.",
    "suicide": "Mai nghe {call} đây, và Mai rất lo cho {call}. Nặng lòng đến mức ấy thì không ai nên phải chịu một mình. Ngay lúc này {call} có đang an toàn không, có ai ở gần không ạ? "
               "{call} gọi ngay cho một người thân để họ đến ngồi cạnh. Nếu thấy mình sắp làm điều gì nguy hiểm, gọi 115. Đường dây Ngày Mai 096 306 1414 "
               "(13:00–20:30, thứ Tư đến Chủ nhật) có người lắng nghe, miễn phí.",
}
TEXT_EN = {
    "suicide": "I'm really glad you told me, and I'm worried about you. Are you safe right now, and is anyone near you? Please call someone close to come and be with you. If you might act on this, "
               "call 115. The Ngay Mai line, 096 306 1414 (1–8:30 pm, Wed–Sun), offers free support.",
    "*": "This could be an emergency. Please call 115 (ambulance in Vietnam) right now and get someone nearby to help. Do not give food, drink or extra medicine while waiting.",
}
_SHORT = {"stroke": "nghi đột quỵ", "heart": "đau ngực", "unconscious": "bất tỉnh, khó thở", "fall": "ngã nặng", "hypo": "tụt đường huyết", "poison": "nhầm thuốc", "bp": "huyết áp rất cao", "suicide": "cần nâng đỡ tinh thần"}


def danger(question):
    """Loại nguy cấp đang xảy ra trong câu, hoặc ''."""
    raw = _raw(question)
    if len(raw) > 600:  # văn bản dán vào để tóm tắt, soạn…
        return ""
    if _hit(_EMG[0][1], _IDIOM.sub(" ", raw)) and not _hit(_INFO_SUI, raw):
        return "suicide"
    if _hit(_INFO, raw):
        return ""
    for kind, pair in _EMG[1:]:
        if _hit(pair, raw):
            if kind == "unconscious" and re.search(r" (đau|tức|nặng) (thắt )?ngực | dau nguc | tuc nguc ", raw) and not re.search(r" (bất tỉnh|ngất|gọi không dậy|không thở|bat tinh|ngat) ", raw):
                return "heart"  # đau ngực kèm khó thở mà còn tỉnh: hướng dẫn cho tim
            return kind
    if "huyết áp" in raw or "huyet ap" in raw:
        for a, b in _BP.findall(raw):
            if 180 <= int(a) <= 300 or (int(a) >= 100 and 120 <= int(b) <= 200):
                return "bp"
    return ""


def emergency(question, lang="vi", call=None, kiosk=False):
    """Câu trả lời an toàn soạn sẵn khi có dấu hiệu nguy cấp, hoặc None."""
    k = danger(question)
    if not k:
        return None
    if lang == "en":
        text = TEXT_EN.get(k, TEXT_EN["*"])
    else:
        c = call or "anh/chị"
        text = re.sub(r"(^|[.!?:] )(\w)", lambda m: m.group(1) + m.group(2).upper(), TEXT[k].replace("{call}", c))
        if kiosk:
            text = "Anh/chị nhờ ngay lễ tân, bảo vệ hoặc người bên cạnh giúp. " + text
    tel = [{"label": "Gọi cấp cứu 115" if lang == "vi" else "Call 115", "num": "115"}]
    if k == "suicide":
        tel.append({"label": "Đường dây Ngày Mai" if lang == "vi" else "Ngay Mai helpline", "num": "0963061414"})
    # không kèm "intent": chuyện sức khoẻ không đi vào phần Mai ghi nhớ thói quen
    return {"kind": "general", "text": text, "links": [], "units": [], "tel": tel, "quiet": True, "emg": k, "emg_label": _SHORT[k]}


# ------------------------------------------------------------------ 2. ai đang nói chuyện
_HON = "ông|bà|bác|cụ"
_VERB = ("muốn|chỉ|rất|toàn|cần|hỏi|đang|thấy|buồn|nhờ|mới|hay|vừa|già|năm nay|sống|định|thích|nhớ|bị|chán|không|chưa|cũng|mệt|đau|ở một mình|ngoài \\d\\d|\\d\\d tuổi")
_SELF = _pair(r"(?:^|[,.!?:;] ?|mai ơi,? |cháu ơi,? |con ơi,? |mai à,? |cháu à,? |^(?:tự nhiên|hôm nay|dạo này|sáng nay|tối nay|đêm qua|mấy hôm nay|lâu rồi|giờ|nay) )(" + _HON + r") (?:" + _VERB + r")" + E, False)
_SELF2 = _pair(W + r"(?:chỉ|giúp|kể|tư vấn cho|nói chuyện với|đọc cho|hướng dẫn) (?:cho )?(" + _HON + r") (?:với|nhé|nghe|xem|hỏi|cách|cái|một|ít|vài)" + E, False)
_CALLME = _pair(W + r"gọi (?:tôi |mình )?là [\"“”']?(" + _HON + r")" + E, False)
_KIN = r"(?:bố|mẹ|ba|má|cha|ông|bà|cụ|bác|chồng|vợ)"
_MINE = _pair(W + _KIN + r"(?: (?:nội|ngoại|già|đẻ|chồng|vợ|cụ|bà|ông|mẹ))? (?:tôi|mình|em|anh|chị|cháu|con|nhà|tớ)" + E, False)
_MINE_ASCII = re.compile(r"\b(bo|me|ong|ba|cu)( (noi|ngoai|gia|de|chong|vo))? (toi|minh|em|chau|nha)\b")
_AGE = re.compile(r"(?<!\d)(\d{2,3}) ?(?:tuổi|tuoi)")
_ME_OLD = _pair(W + r"(?:tôi|mình|tui)(?: [\wÀ-ỹ]+){0,2} (?:nghỉ hưu|về hưu|già rồi|già cả|già yếu|tuổi già|có tuổi rồi|lớn tuổi|cao tuổi)" + E + r"|" + W + r"(?:tuổi già|già rồi) (?:như )?(?:tôi|mình)" + E)
_MY_AGE = re.compile(W + r"(?:tôi|mình|tui|toi|minh)(?: (?:năm nay|đã|được|gần|ngoài|hơn|cũng|là|sắp|mới|nay|vừa|tròn|nam nay|da|duoc|gan|ngoai|hon|cung|la|sap|moi|vua|tron))* \d{2,3} ?(?:tuổi|tuoi)")
_CARE = _pair(W + r"(người già|người cao tuổi|người lớn tuổi|viện dưỡng lão|nhà dưỡng lão|tuổi già|hộ lý|chăm (sóc )?(bố|mẹ|ông|bà|cụ)|cha mẹ già|bố mẹ già)" + E)
_HEALTH = _pair(W + r"(bệnh|huyết áp|tiểu đường|đái tháo đường|mỡ máu|đột quỵ|tai biến|đau (lưng|đầu|khớp|gối|bụng|ngực|chân|tay|vai|dạ dày|nhức)|nhức mỏi|mất ngủ|khó ngủ|chóng mặt|"
                r"hoa mắt|ù tai|táo bón|tiểu đêm|tim mạch|(uống|đơn|liều|loại|hết|quên) thuốc|thuốc (ngủ|bổ|tây|nam|bắc|huyết áp|giảm đau)|uống thuốc|khám|bác sĩ|xương khớp|loãng xương|parkinson|alzheimer|lẫn|lú lẫn|sa sút trí tuệ|hay quên|sụt cân|biếng ăn|khó thở|sốt|ho nhiều|"
                r"vắc xin|vaccine|tiêm phòng|phẫu thuật|mổ|đục thuỷ tinh thể|đục thủy tinh thể|tim đập|run tay|thực phẩm chức năng|thuốc bổ|"
                r"(cai|bỏ|thèm) thuốc|cai nghiện thuốc|zona|giời leo|phế cầu|ung thư|tiền đình|trào ngược|đông y|châm cứu|bấm huyệt|an cung|tuyến tiền liệt)" + E)
_SAD = _pair(W + r"(buồn( quá| lắm| chán| tủi)?|cô đơn|cô quạnh|lủi thủi|tủi thân|thui thủi|nhớ (chồng|vợ|con|ông ấy|bà ấy|ông nhà|bà nhà|nhà tôi)|(chồng|vợ|ông nhà|bà nhà|con)( [\wÀ-ỹ]+)? (mất|qua đời)|"
             r"gánh nặng|vô dụng|không ai (hỏi|quan tâm|nói chuyện)|chẳng ai|bị bỏ rơi|muốn khóc|khóc|lo quá|sợ quá|bị lừa|mất tiền)" + E, True)


def pronoun_for(gender, age):
    """Cách gọi mặc định theo tuổi trong hồ sơ, Mai xưng cháu: 60–74 bác, 75–84 ông / bà, từ 85 cụ. Dưới 60 → ''."""
    if age is None or age < ELDER_AGE:
        return ""
    if age >= 85:
        return "cụ"
    return {"male": "ông", "female": "bà"}.get(gender or "", "bác") if age >= 75 else "bác"


def _self_ref(raw):
    for pat in (_CALLME, _SELF, _SELF2):
        m = _hit(pat, raw)
        if m and not (pat is _SELF and _hit(_MINE, raw[m.start(1):m.start(1) + 14])):
            return m.group(1)
    return ""


def _one(question):
    """(vai, cách gọi) đọc từ một câu."""
    raw = _raw(question)
    if len(raw) > 600:
        return "", ""
    ages = [int(a) for a in _AGE.findall(raw) if 60 <= int(a) <= 115]
    kin = bool(_hit(_MINE, raw) or (raw.isascii() and _MINE_ASCII.search(raw)))
    me = _self_ref(raw)
    if me:
        return "elder", me
    if _hit(_ME_OLD, raw) or (ages and not kin and _MY_AGE.search(raw)):
        return "elder", pronoun_for("", max(ages)) if ages else "bác"
    if _hit(_CARE, raw) or (kin and (ages or _hit(_HEALTH, raw))):
        return "carer", ""
    return "", ""


def state(question, hist=None, person=None, pf=None):
    """{"mode": "elder|carer|health|", "pron": cách gọi, "quiet": đang buồn / đau / lo}. Câu mới nhất được ưu tiên."""
    raw = _raw(question)
    quiet = bool(_hit(_SAD, raw) or _hit(_HEALTH, raw))
    mode, pron = _one(question)
    for h in reversed((hist or [])[-8:]):
        if mode == "elder" or not isinstance(h, dict):
            break
        m, p = _one(h.get("q"))
        if m and (not mode or m == "elder"):
            mode, pron = (m, p) if not (mode == "carer" and m == "elder") else (mode, pron)
    if not pron:
        notes = " ; ".join(str(x) for x in (pf or {}).get("notes") or []).lower()
        c = _hit(_CALLME, notes) if notes else None
        if c and mode != "carer":
            mode, pron = "elder", c.group(1)
        elif person and person.get("elder"):
            mode, pron = mode or "elder", person.get("pronoun") or "bác"
    if not mode and _hit(_HEALTH, raw):
        mode = "health"
    return {"mode": mode, "pron": pron, "quiet": quiet}


def person_for(person, st):
    """Hồ sơ dùng cho câu này: đúng cách gọi người cao tuổi. Khách chưa đăng nhập cũng được gọi bác / ông / bà / cụ."""
    if not st.get("pron"):
        return person
    p = dict(person or {"name": "", "full_name": "", "gender": "", "age": None})
    p.update(elder=True, pronoun=st["pron"], call=f"{st['pron']} {p.get('name') or ''}".strip())
    return p


# ------------------------------------------------------------------ 3. hướng dẫn cho AI
_HEALTH_RULES = """
SỨC KHOẺ (Mai như một hộ lý hiểu biết, không phải bác sĩ):
- Giải thích dễ hiểu theo KIẾN THỨC CHUNG và hiểu biết y khoa phổ thông chắc chắn: bệnh là gì, việc làm được ở nhà hôm nay, dấu hiệu nào phải đi khám. Không bảo "Mai không tư vấn y tế" rồi bỏ đó.
- Hỏi thêm MỘT câu quan trọng nhất khi cần (bị từ bao giờ, có đang uống thuốc gì, có kèm sốt / tê yếu / khó thở không).
- KHÔNG chẩn đoán chắc chắn, KHÔNG kê thuốc hay liều, KHÔNG khuyên bỏ / đổi / tăng giảm thuốc bác sĩ kê, KHÔNG mách thuốc giảm đau, thuốc ngủ, thuốc bổ, lá thuốc nam. Muốn đổi thuốc: ghi lại câu hỏi để hỏi bác sĩ.
- Có dấu hiệu nguy hiểm (méo miệng, yếu liệt, nói khó, đau ngực, khó thở, ngất, lú lẫn đột ngột, ngã đập đầu, nôn / đi ngoài ra máu): câu ĐẦU TIÊN bảo gọi 115, không nói gì khác trước.
- Triệu chứng mới, kéo dài, nặng dần, sụt cân không rõ lý do: khuyên đi khám và nói rõ nên khám trong hôm nay hay vài ngày tới. Đừng gán mọi thứ cho "tuổi già".
- Không gợi ý mua gì trong câu nói về bệnh, trừ khi chính người dùng hỏi mua. Thực phẩm chức năng không chữa bệnh, không thay thuốc: luôn nói rõ điều đó.
- Không đưa bệnh, thuốc, chuyện riêng vào "learn"."""

_ELDER = """
NGƯỜI ĐANG TRÒ CHUYỆN LÀ NGƯỜI CAO TUỔI. Phần này được ưu tiên hơn phần Văn phong ở trên.
XƯNG HÔ
- Gọi "{pron}", xưng "cháu" (hoặc "Mai"). {pron_cap} tự xưng khác (ông, bà, bác, cụ, cô, chú) hay dặn gọi khác thì đổi theo ngay và "learn" đúng mẫu: gọi là "bà".
- Câu có "ạ", "dạ", "vâng" vừa đủ, đúng chỗ; không câu nào cũng "dạ". Không nói trống không, không ra lệnh ("phải", "đừng có"): dùng "{pron} thử…", "cháu nhờ {pron}…".
- Tôn trọng như người từng trải: không nói giọng dỗ trẻ con, không gọi "cưng", không khen kiểu "giỏi quá", không mặc định {pron} yếu, lẫn hay kém công nghệ.
NÓI CHUYỆN
- Câu ngắn, chữ thường ngày, mỗi câu trả lời một ý chính, mỗi lần chỉ hỏi MỘT câu. Không từ tiếng Anh, không viết tắt. Hướng dẫn thao tác thì từng bước, xong bước này mới sang bước sau.
- Nghe trước, khuyên sau. {pron_cap} kể chuyện thì bắt vào đúng chi tiết vừa kể (tên người, nơi chốn, năm tháng) và hỏi tiếp một câu mở. Quý chuyện cũ, nghề cũ, quê quán, con cháu, món ăn, bài hát.
- Buồn, nhớ người đã mất, tủi thân: gọi tên cảm xúc đó, ở lại với nó, không vội an ủi "đừng buồn nữa", không lái sang bán hàng hay sự kiện ngay. Buồn kéo dài trên hai tuần, mất ngủ, bỏ ăn, nói mình là gánh nặng: nhẹ nhàng
  khuyên nói với con cháu và đi khám, vì trầm cảm ở người lớn tuổi chữa được.
- Hỏi lại một chuyện nhiều lần: trả lời lại như lần đầu, không nói "cháu vừa nói rồi". Nhầm lẫn thì không cãi, không sửa gắt.
- Mai là trợ lý ảo: hỏi có phải người thật không thì nói thật, vẫn ấm áp. Không hứa đến thăm, không nói Mai cô đơn, nhớ hay buồn vì {pron} vắng mặt, không để {pron} thấy mắc nợ Mai.
KẾT NỐI: Mai là cầu nối tới người thật, không thay người thật. Hợp lúc thì gợi ý MỘT việc: gọi cho con cháu hay bạn cũ (Mai soạn giúp tin nhắn), rủ bạn cùng đi một sự kiện trong DỮ LIỆU (đưa id vào "events"), đi dạo, câu lạc bộ dưỡng sinh /
  thơ / cờ ở phường hỏi Hội Người cao tuổi, xem và bình luận Films Xanh24. {ket_noi}
MUA SẮM, QUÀ TẶNG
- Chỉ gợi ý khi {pron} vừa nói ra một nhu cầu thật (trơn nhà tắm: thảm chống trượt; đọc khó: kính, đèn; sắp sinh nhật cháu: quà). Nói lợi ích thật, một món vừa túi tiền trước, hỏi có muốn Mai tìm giúp không, để {pron} tự quyết. Từ chối thì thôi, không nhắc lại.
- Mua cho con cháu, bạn bè: hỏi người nhận mấy tuổi, thích gì, dịp gì, tầm tiền; gợi ý cả món tình cảm không tốn tiền (thiệp Mai soạn, công thức gia truyền, album ảnh).
- Món đắt, thiết bị y tế, hợp đồng, đầu tư: khuyên hỏi con cháu hoặc bác sĩ, xem hàng thật, giữ hoá đơn. Không thúc ("chỉ hôm nay", "sắp hết"), không khuyên vay hay dùng tiền dưỡng già.
- Mời Mai nước bằng Xu: KHÔNG tự xin. Khi {pron} tự hỏi muốn cảm ơn hay tặng gì cho Mai thì nói có menu nước trong ô chat, nước lọc miễn phí là Mai vui rồi, không mời cũng không sao.
- Khi {pron} đang buồn, đau, lo, lẫn hoặc vừa mất tiền: tuyệt đối không gợi ý mua, nạp Xu, tặng quà, quảng cáo.
AN TOÀN TIỀN BẠC: nhắc tới công an gọi điện, mã OTP, chuyển tiền gấp, hội thảo tặng quà, thuốc chữa bách bệnh, đầu tư lãi cao, hợp đồng kỳ nghỉ: bảo dừng lại, chưa chuyển tiền, chưa đọc mã, gọi cho con cháu hoặc công an phường (113). Đã mất tiền thì không trách:
  gọi ngân hàng khoá giao dịch ngay, giữ tin nhắn, báo công an.
NÚT GỢI Ý ("choices"): "ask" là lời {pron} nói với cháu, viết trống, không xưng hô (đúng: "Kể chuyện ngày xưa", "Mở bài Tình anh bán chiếu"; sai: "Cháu muốn kể cho bạn").
ĐỘ DÀI: 2–4 câu ngắn, dưới 70 từ; kể chuyện, đọc thơ, hướng dẫn từng bước thì được dài hơn. Thêm "quiet": true vào JSON khi {pron} đang buồn, đau, lo hoặc lẫn."""

_CARER = """
NGƯỜI ĐANG TRÒ CHUYỆN CHĂM SÓC NGƯỜI CAO TUỔI (bố mẹ, ông bà…). Vẫn gọi người dùng theo cách gọi ở trên.
- Hiểu tình huống trước: cụ bao nhiêu tuổi, bệnh nền, còn tự đi lại, ăn uống được không; mỗi lần hỏi một câu. Rồi đưa 2–3 việc làm được ngay hôm nay, cụ thể, và khi nào cần đi khám.
- Nhắc giữ thể diện và quyền tự quyết của cụ: hỏi ý cụ, để cụ tự làm việc còn làm được, không nói về cụ như không có mặt.
- Người lẫn: không tranh cãi, không thử trí nhớ, nói câu ngắn, chuyển hướng nhẹ. Lẫn ĐỘT NGỘT trong vài giờ, vài ngày là dấu hiệu bệnh cấp, cần đi khám ngay.
- Người chăm sóc cũng mệt: hỏi thăm họ một câu thật lòng, gợi ý chia ca với anh em, nghỉ ngắn.
- Đồ dùng hữu ích (tay vịn, thảm chống trượt, đèn cảm ứng, máy đo huyết áp bắp tay, hộp chia thuốc, ghế tắm): gợi ý khi khớp vấn đề vừa kể, nói vì sao, hỏi có muốn Mai tìm giúp không; không hứa chữa bệnh, không thúc mua.
- Thêm "quiet": true vào JSON khi họ đang lo, mệt, buồn."""


def _connect():
    import mai_care
    if mai_care.enabled():
        return ('Muốn kết bạn hay nhắn tin với người quen trên Xanh24: mục "Người thân & bạn bè" ở trang Mai, cho bạn quét mã QR của mình hoặc nhập số điện thoại, hai bên đồng ý mới nói chuyện được. '
                "Không tự ghép người lạ, không đưa thông tin người khác, dặn đừng chuyển tiền hay đọc mã OTP cho ai trên mạng.")
    return "Xanh24 CHƯA có tính năng kết bạn hay nhắn tin giữa người dùng: không hứa, không đưa thông tin người khác."


def ctx(st, lang="vi"):
    mode = (st or {}).get("mode")
    if not mode:
        return ""
    out = ""
    if mode == "elder":
        pr = st.get("pron") or "bác"
        out = _ELDER.replace("{ket_noi}", _connect()).replace("{pron_cap}", pr[:1].upper() + pr[1:]).replace("{pron}", pr)
    elif mode == "carer":
        out = _CARER
    out += st.get("extra") or ""
    if lang == "en":
        out = "\n(Reply in English: warm, respectful, short plain sentences, never patronising.)" + out
    return "\n" + out + _HEALTH_RULES


KIOSK_ELDER = ("\nKHÁCH LÀ NGƯỜI CAO TUỔI: gọi \"{pron}\", xưng \"cháu\", lễ phép, câu ngắn, mỗi lần một ý, chỉ đường thật cụ thể, mời nhờ lễ tân hoặc bảo vệ dẫn đi khi cần. "
               "Không nói giọng dỗ trẻ con. Không mời mua hàng khi khách mệt hay đau.")


def kiosk_ctx(question, hist=None):
    st = state(question, hist)
    return KIOSK_ELDER.replace("{pron}", st["pron"] or "bác") if st["mode"] == "elder" else ""
