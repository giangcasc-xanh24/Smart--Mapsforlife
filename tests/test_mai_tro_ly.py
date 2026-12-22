"""Mai trợ lý cá nhân (rà soát 22/12): luôn giúp dạy học / soạn văn bản (không lúc giúp lúc từ chối), nhận văn bản dài khách dán,
văn bản dài không bị hiểu nhầm là lệnh chỉ đường, giữ xuống dòng trong email, nhớ thói quen tạm thời (không đọc lại lịch sử mỗi câu),
trang chat đọc câu trả lời theo từng đoạn và im khi khách rời trang."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai
import mai_general as MG
import mai_actions
import mai_shop

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

sent, reply = [], {"text": '{"kind":"general","text":"Dạ được ạ."}'}
def fake(body, timeout=25):
    sent.append(body)
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": reply["text"]}]}
sb_mai._claude = fake
sb_mai.chat_on = lambda: True

check("B8." in MG.SYSTEM and "tiếng Anh" in MG.SYSTEM and "email" in MG.SYSTEM and "lỡ từ chối" in MG.SYSTEM,
      "câu lệnh: Mai luôn giúp dạy học, soạn văn bản; lần từ chối cũ trong lịch sử không làm Mai từ chối tiếp")
check("không áp dụng khi khách đang nhờ soạn" in MG.SYSTEM, "nhờ soạn email về kinh doanh không bị chen thẻ quảng cáo")

r = c.post("/api/cms/register", json={"username": "tong", "password": "Khach@2026x", "full_name": "NGUYEN GIANG", "email": "g@example.com",
                                      "phone": "0941000001", "gender": "male"}).json
H = {"Authorization": "Bearer " + r["token"]}
uid = r["user"]["id"]
st = c.post("/api/public/guest/start", json={}, headers=H).get_json()["token"]

called = []
real_act = mai_actions.act
mai_actions.act = lambda *a, **k: called.append(a[0]) or real_act(*a, **k)
long_q = ("Tôi thống nhất với hướng giải quyết của UBND phường về việc hủy bỏ quyết định để đảm bảo đúng quy định pháp luật, "
          "đề nghị ghi nhận rõ trong biên bản làm việc và chuyển tới các phòng ban liên quan. ") * 8
reply["text"] = json.dumps({"kind": "general", "text": "Dạ anh Giang, Mai tóm tắt:\n- Ý 1\n- Ý 2"}, ensure_ascii=False)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": long_q}, headers=H).get_json()
check(j.get("ok") and len(long_q) > 1000, "nhận văn bản dài khách dán (trước đây quá 300 ký tự bị báo 'Câu hỏi không hợp lệ')")
check(not called, "văn bản dài không chạy bước 'chỉ đường / tìm quanh đây' (trước đây trả 'Bạn muốn Mai chỉ đường tới đâu?')")
check(long_q.strip()[:900] in sent[-1]["messages"][-1]["content"], "AI nhận đủ văn bản, không bị cắt ở 300 ký tự")
check("\n- Ý 1\n- Ý 2" in j["text"], "giữ xuống dòng trong câu trả lời (email, biên bản, tóm tắt)")

j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Quán phở gần đây"}, headers=H).get_json()
check(called, "câu lệnh ngắn vẫn chạy bước tìm quanh đây như cũ")
mai_actions.act = real_act

# nhớ thói quen: không đọc lại lịch sử mỗi câu hỏi
n = {"q": 0}
real_prefs = mai_shop._prefs
mai_shop._prefs = lambda *a, **k: n.__setitem__("q", n["q"] + 1) or real_prefs(*a, **k)
mai_shop.prefs_forget(uid)
for qq in ("Chào Mai", "Mai dạy anh tiếng Anh nhé", "Câu chào buổi sáng là gì"):
    c.post(f"/api/public/guest/{st}/ask", json={"q": qq}, headers=H)
check(n["q"] == 1, "3 câu hỏi liền chỉ tổng hợp thói quen 1 lần (trước đây mỗi câu đọc lại tới 20 cuộc trò chuyện)")
reply["text"] = json.dumps({"kind": "general", "text": "Dạ.", "learn": ["đang học tiếng Anh"]}, ensure_ascii=False)
c.post(f"/api/public/guest/{st}/ask", json={"q": "Anh đang học tiếng Anh"}, headers=H)
c.post(f"/api/public/guest/{st}/ask", json={"q": "Tiếp nhé"}, headers=H)
check(n["q"] == 2 and "đang học tiếng Anh" in sent[-1]["system"][-1]["text"], "Mai vừa ghi nhớ điều mới → câu sau dùng ngay")
mai_shop._prefs = real_prefs

sp = open(os.path.join(ROOT, "web/js/mai-speak.js"), encoding="utf-8").read()
check("function split(" in sp and "part(i + 1);" in sp, "đọc theo từng đoạn: câu đầu phát ngay, đoạn sau tải trước")
check('addEventListener("visibilitychange"' in sp and "document.hidden) leave()" in sp and '"pagehide"' in sp, "rời trang / chuyển app: Mai im ngay")
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check('<textarea id="qI"' in g and 'maxlength="3000"' in g, "ô chat web nhận văn bản dài, nhiều dòng")
home, hjs = (open(os.path.join(ROOT, "web", *p), encoding="utf-8").read() for p in (("home", "index.html"), ("js", "x24-home.js")))
check('id="askI" maxlength="3000"' in home and "x24_long_q" in hjs and "x24_long_q" in g, "ô hỏi ở trang chủ cũng nhận văn bản dài")
import re as _re
hidden = [m.group(0) for m in _re.finditer(r"[^{}]*\{[^{}]*display:none[^{}]*\}", g) if ".scq" in m.group(0).split("{")[0]]
check('class="scq" href="/scan/"' in g and not hidden, "nút Quét QR màn hình luôn hiện, kể cả đang trò chuyện trên điện thoại (Giang 22/12)")
print(f"OK {ok} kiểm tra")
