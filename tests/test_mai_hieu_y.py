"""Mai hiểu đúng ý khách: thời tiết / tên "Mai" / chữ "mua" / "quảng cáo" chỉ xuất hiện làm nền thì không để lối tắt trả lời thay AI.
Câu mẫu lấy theo lỗi thật ngày 22/12 ("Trời lạnh thế này, tối nên nấu món gì…" → Mai đọc bản tin thời tiết ngày mai)."""
import json, os, sys, tempfile
from datetime import date, datetime, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "XANH24_XU": "1", "ANTHROPIC_API_KEY": "test"})
sys.path.insert(0, os.path.join(ROOT, "server"))
import app as A
import mai_actions, mai_general as MG, sb_mai, x24_weather as W
app = A.create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

want_w="""Thế ngày mai ngày mai lại bao nhiêu độ
thời tiết đang như thế nào Mai mua bao nhiêu độ C
thời tiết đang thế nào
Thời tiết hải phòng ngày mai thế nào
Tuần sau thời tiết hà nội thế nào
Tối nay thời tiết thế nào
lạnh thế này thì trên Sapa đang như thế nào nhỉ
ok rồi bây giờ Cho hỏi là thời tiết hôm nay Hà Nội như thế nào
Mai ơi trời có lạnh không
mai có mưa không
Mai trời thế nào
ngày mai mưa không Mai ơi
tối nay có lạnh không em
có cần mang ô không
chiều nay có nên mang ô không
nóng quá
hôm nay lạnh nhỉ
troi mua khong
mai mua khong""".split("\n")
want_bg="""Trời lạnh thế này, tối nên nấu món gì cho bữa tối Mai ơi
thời tiết thế này đi cùng bạn gái nghỉ dưỡng là hết sảy nhỉ
mưa thế này đi đâu chơi được Mai
Trời nóng quá uống gì cho mát
hôm nay trời lạnh mặc gì đi làm
trời mưa có nên đi chạy bộ không
chiều nay mưa không, có nên cho con đi bơi không
Lạnh thế này ăn lẩu gì ngon
trời lạnh thế này ngồi nhà một mình chán ghê""".split("\n")
want_no="""Mai giúp mình tìm mua đồ
Mai tìm mua cho mình thỏi son
Tìm mua áo mưa
Mai ơi mua giúp anh cái ví da
Tối mai anh muốn đi xem phim
sáng mai tôi mua xôi ở đâu cho tiện
Mai liệu sáng kẹt xe không?
Mai mua cho anh đôi giày""".split("\n")

for x in want_w:
    check(W.is_weather(x), f"đúng là hỏi thời tiết: {x}")
for x in want_bg:
    check(W.background(x) and not W.is_weather(x), f"thời tiết chỉ là bối cảnh: {x}")
for x in want_no:
    check(not W.is_weather(x), f"không dính thời tiết: {x}")
D = date(2026, 12, 22)
check(W._when(W._ask("tối nay lạnh không Mai ơi"), D)[0] == 0 and W._when(W._ask("trời tối Mai ơi"), D)[0] == 0, "gọi tên Mai không bị hiểu là ngày mai")
check(W._when(W._ask("tối mai trời thế nào"), D)[0] == 1 and W._when(W._ask("ngày mai lạnh không"), D)[0] == 1, "tối mai / ngày mai vẫn là ngày mai")

# cả luồng web: thời tiết thật vào ngữ cảnh, AI trả lời đúng việc
W.get = lambda la, ln, name=None, lang="vi": {"place": name, "now": {"t": 16, "desc": "Có mây", "hum": 80, "feel": 15, "code": 2}, "aqi": None, "parts": {},
    "days": [{"d": "Thứ 3", "dm": "22/12", "date": "2026-12-22", "lo": 15, "hi": 18, "p": 6, "uv": 1, "desc": "Mưa phùn nhẹ"}] * 7}
sent, replies = [], []
def fake(body, timeout=25):
    sent.append(body)
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(replies.pop(0) if replies else {}, ensure_ascii=False)}]}
sb_mai._claude = fake; sb_mai.chat_on = lambda: True
st = c.post("/api/public/guest/start", json={}).get_json()["token"]
def ask(q):
    return c.post(f"/api/public/guest/{st}/ask", json={"q": q, "geo": [21.03, 105.78]}).get_json()
Q = "Trời lạnh thế này, tối nên nấu món gì cho bữa tối Mai ơi"
replies[:] = [{"kind": "general", "text": "Tối nay lạnh, mình nấu lẩu gà lá é hoặc cá kho tộ nhé.", "choices": ["Lẩu gà", "Cá kho"]}]
j = ask(Q)
check("lẩu gà" in j["text"] and not j.get("weather") and len(sent) == 1, "câu của anh Giang: AI gợi ý món, không trả bản tin thời tiết")
check("16°C" in sent[-1]["system"][-1]["text"] and "BỐI CẢNH" in sent[-1]["system"][-1]["text"], "AI biết nhiệt độ thật tại chỗ khách để gợi ý hợp trời")
replies[:] = [{"kind": "weather", "place": "", "text": ""}, {"kind": "general", "text": "Trời này ăn lẩu là hợp nhất ạ."}]
j = ask("Lạnh thế này ăn lẩu gì ngon")
check("lẩu" in j["text"] and not j.get("weather") and len(sent) == 3, "AI lỡ xếp nhầm thành thời tiết → được nhắc lại, khách vẫn nhận đúng câu")
# câu thứ hai của anh Giang: than rét + việc khác (mua sắm, đồ dùng…), kể cả việc không có trong danh sách từ khoá
for x in ("Tôi muốn tìm mua mũ lông. Rét quá", "mua mu len, ret qua", "Hôm nay rét quá, có khăn len không", "Nóng quá muốn sắm quạt",
          "trời rét quá shop nào bán mũ", "Lạnh quá, bật đèn sưởi thế nào", "Rét quá, giá áo khoác"):
    check(W.background(x) and not W.is_weather(x), f"than trời kèm việc khác: {x}")
for x in ("Rét quá Mai ơi", "Hôm nay rét quá nhỉ", "Mưa to quá", "Trời hôm nay nóng quá em ạ", "tôi muốn hỏi hôm nay lạnh không", "Sa Pa lạnh quá nhỉ"):
    check(W.is_weather(x), f"chỉ than / hỏi về trời: {x}")
n = len(sent)
replies[:] = [{"kind": "shop", "text": "Rét thế này mũ lông là hợp lý. Anh/chị muốn tầm giá nào ạ?", "shop": {"stage": "ask"},
               "choices": [{"emoji": "🧢", "label": "Dưới 200k", "ask": "Mũ lông dưới 200k"}, {"emoji": "✨", "label": "200–500k", "ask": "Mũ lông 200–500k"}]}]
j = ask("Tôi muốn tìm mua mũ lông. Rét quá")
check("mũ lông" in j["text"] and not j.get("weather") and j["choices"][0]["label"] == "Dưới 200k" and len(sent) == n + 1
      and "THỜI TIẾT THẬT" in sent[-1]["system"][-1]["text"], "tìm mua mũ lông: Mai tư vấn mua, không đọc thời tiết")
n = len(sent)
j = ask("tối nay có lạnh không em")
check(j.get("weather") and all(b["_feature"] == "mai_tone" for b in sent[n:]), "hỏi thời tiết thật: số liệu lấy thẳng, AI chỉ viết lại lời")

# các lối tắt khác bắt nhầm (câu thật trong lịch sử)
N = mai_actions._norm
check(not mai_actions.wants_drink(N("Kể mà Mai là người thật thì mình mời mai đi ăn phở")), "rủ Mai đi ăn phở: trò chuyện, không bật menu nước")
check(not mai_actions.wants_drink(N("Tính năng quét mã qr ở đâu"), [{"q": "x", "a": "Anh mời Mai trà đá bằng Xu Go! nhé"}]), "hỏi quét QR sau khi nói chuyện mời nước: không bật menu nước")
check(mai_actions.wants_drink(N("Mời Mai cà phê")) and mai_actions.wants_drink(N("Menu để chọn đâu"), [{"q": "x", "a": "mời Mai bằng Xu Go!"}]), "mời nước thật vẫn ra menu")
email = [{"q": "Soạn email gửi báo cáo công việc", "a": "Anh cho Mai nội dung nhé"}, {"q": "Tên người nhận: anh Bình", "a": "Dạ"}]
check(MG.is_task("Kết quả gói thầu trạm màn hình led quảng cáo tại công viên đã hoàn thiện và nộp thành công.", email), "gửi thêm nội dung cho email đang soạn: không bật thẻ quảng cáo")
check(not MG.is_task("thời tiết hôm nay thế nào", email), "đang soạn mà hỏi câu ngắn khác: vẫn xử lý bình thường")
print(f"OK {ok} kiểm tra")
