"""Mai nói lại câu soạn sẵn (server/mai_tone.py): lời tự nhiên nhưng không thêm số liệu; AI lỗi / bịa số → câu mẫu; ví và giá không qua AI."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "XANH24_XU": "1", "ANTHROPIC_API_KEY": "test"})
sys.path.insert(0, os.path.join(ROOT, "server"))
import app as A
import mai_general as MG, mai_tone as T, sb_mai, x24_weather as W
from db import q
app = A.create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

W.get = lambda la, ln, name=None, lang="vi": {"place": name, "now": {"t": 15, "desc": "Ít mây", "hum": 69, "feel": 15, "code": 2}, "aqi": None, "parts": {},
    "days": [{"d": "Thứ 3", "dm": "22/12", "date": "2026-12-22", "lo": 11, "hi": 18, "p": 0, "uv": 1, "desc": "Nhiều mây"}] * 7}
sent, say = [], {}
def fake(body, timeout=25):
    sent.append((body, timeout))
    if isinstance(say["t"], Exception):
        raise say["t"]
    return {"model": "fake", "stop_reason": say.get("stop", "end_turn"), "content": [{"type": "text", "text": say["t"]}]}
sb_mai._claude = fake; sb_mai.chat_on = lambda: True
st = c.post("/api/public/guest/start", json={}).get_json()["token"]
def ask(x):
    return c.post(f"/api/public/guest/{st}/ask", json={"q": x, "geo": [21.03, 105.78]}).get_json()
last = lambda: json.loads(q("SELECT msgs FROM x24_guest_chats WHERE token=?", (st,), one=True)["msgs"])[-1]

say["t"] = "Lạnh đấy ạ, đang 15°C, tối còn xuống 11°C cơ. Mặc thêm áo khoác nhé."
j = ask("Hôm nay có lạnh không")
check(j["text"] == say["t"] and j["weather"]["now"]["t"] == 15 and last()["by"] == "mau+ai" and "by" not in j, "thời tiết: lời AI viết lại, thẻ số liệu giữ nguyên")
b, t = sent[-1]
check("Hôm nay có lạnh không" in b["messages"][0]["content"] and "11–18°C" in b["messages"][0]["content"] and b["_feature"] == "mai_tone" and t <= 5, "AI nhận câu hỏi + dữ kiện thật, chờ tối đa vài giây")
say["t"] = "Lạnh lắm ạ, tối nay chỉ còn 5°C thôi."
j = ask("Tối nay lạnh không")
check("11–18°C" in j["text"] and last()["by"] == "mau", "AI bịa nhiệt độ (5°C) → dùng câu mẫu")
check("Lạnh đấy ạ" in sent[-1][0]["messages"][0]["content"], "AI biết câu Mai vừa nói để không lặp cách mở đầu")
say["t"] = sb_mai.AIError("quá tải")
check("11–18°C" in ask("Trời hôm nay thế nào")["text"], "AI lỗi / chậm → câu mẫu, khách vẫn có câu trả lời")
say["t"], say["stop"] = "Lạnh đấy ạ, đang", "max_tokens"
check("11–18°C" in ask("Hôm nay lạnh không em")["text"], "câu bị cắt dở → câu mẫu"); say.pop("stop")

n = len(sent); say["t"] = "không được gọi"
ask("Ví của mình còn bao nhiêu Xu?")
check(len(sent) == n, "Túi Xu: số tiền giữ đúng từng chữ, không qua AI")
check(not T.fits({"text": "x", "go_ad": {"a": 1}, "spots": [1]}) and not T.fits({"text": "Bạn muốn đi đâu?"}) and not T.fits({"text": "x", "need_geo": 1, "spots": []}), "giá quảng cáo, câu hỏi lại, xin vị trí: giữ câu soạn sẵn")
sp = {"kind": "answer", "text": "Mai tìm được 3 quán ăn gần bạn. Gần nhất là Phở Thìn (200 m).", "spots": [{"name": "Phở Thìn"}]}
say["t"] = "Có quán ngay gần đây thôi, đi bộ 200 m."
check(T.say("quán phở gần đây", sp) is sp, "bỏ mất tên nơi gần nhất → câu mẫu")
say["t"] = "Gần nhất là Phở Thìn, đi bộ chừng 200 m thôi. Bấm “Chỉ đường” là tới ạ."
check(T.say("quán phở gần đây", sp)["text"] == say["t"] and sp["text"].startswith("Mai tìm được"), "tìm quanh đây: lời tự nhiên, vẫn đúng tên và khoảng cách")
os.environ["MAI_TONE"] = "0"
check(T.say("quán phở gần đây", sp) is sp, "MAI_TONE=0 tắt được")
os.environ.pop("MAI_TONE")
check("KHÔNG như tổng đài" in MG.SYSTEM and "không lặp cách mở đầu" in MG.SYSTEM, "câu lệnh chung: văn phong trò chuyện, không lặp khuôn")
print(f"OK {ok} kiểm tra")
