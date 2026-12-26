"""Dữ liệu chung cho Mai (web/app + mọi toà nhà), dọn tài liệu trùng, theo dõi chi phí AI + ngân sách + cảnh báo."""
import io, json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_SB"] = "1"
os.environ["XANH24_MAI"] = "1"
os.environ["XANH24_AI_USAGE"] = "1"
os.environ["GO_MAIL_MODE"] = "outbox"
os.environ["ANTHROPIC_API_KEY"] = "test-key"
for k in ("MAI_CHAT_MODEL", "MAI_AI_MODEL", "ANTHROPIC_ADMIN_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M
import mai_general as MG
import ai_usage as U

app = create_app(); c = app.test_client()
# bài kiểm tra này dựng Dữ liệu chung từ đầu: bỏ bộ hỏi–đáp mẫu hn_places tự nạp khi khởi động
db.ex("DELETE FROM sb_mai_questions WHERE building='_chung'"); db.ex("DELETE FROM sb_mai_answers WHERE building='_chung'")
db.ex("DELETE FROM sb_mai_docs WHERE building='_chung'")
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}

# ------------------------------------------------------------------ giá & ghi nhận
check(abs(U.cost("claude-opus-5-5", {"input_tokens": 1_000_000, "output_tokens": 1_000_000}) - 24.0) < 1e-9, "giá Opus 5.5: $4 vào + $20 ra / 1 triệu token")
check(abs(U.cost("claude-haiku-5-5", {"input_tokens": 100_000}) - 0.01) < 1e-9 and abs(U.cost("claude-haiku-5-5", {"input_tokens": 1_000_000}) - 0.50) < 1e-9,
      "giá Haiku 5.5 $0.10 / 1 triệu token vào, lời nhắc trên 100.000 token giá gấp 5")
check(abs(U.cost("claude-opus-5-5", {"cache_read_input_tokens": 1_000_000, "server_tool_use": {"web_search_requests": 3}}) - 0.23) < 1e-9,
      "đọc cache $0.20/triệu + tìm web $10/1000 lượt")
check(U.price_of("claude-opus-5-5-xyz") == U.PRICES["claude-opus-5-5"] and U.price_of("claude-opus-5") == U.PRICES["claude-opus-5"],
      "khớp model dài nhất trước (opus-5-5 ≠ opus-5)")

# gọi Claude thật qua sb_mai._claude (giả lập mạng) → tự ghi ai_usage theo _feature
import urllib.request
sent = []
class FakeResp:
    def __init__(self, data): self.data = data
    def read(self): return json.dumps(self.data).encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False
def fake_urlopen(req, timeout=0):
    body = json.loads(req.data.decode())
    sent.append(body)
    return FakeResp({"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": "{}"}],
                     "usage": {"input_tokens": 2000, "output_tokens": 100, "cache_read_input_tokens": 10000, "cache_creation_input_tokens": 0}})
urllib.request.urlopen = fake_urlopen
M._claude({"_feature": "mai_web", "model": "claude-opus-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "x"}]})
check("_feature" not in sent[-1], "khoá _feature không gửi lên Anthropic")
r = db.q("SELECT * FROM ai_usage ORDER BY id DESC LIMIT 1", one=True)
check(r and r["feature"] == "mai_web" and r["input_tokens"] == 2000 and r["cache_read"] == 10000 and abs(r["usd"] - (2000 * 4 + 100 * 20 + 10000 * 0.2) / 1e6) < 1e-9,
      "mỗi lần gọi AI ghi chức năng, token, chi phí ước tính")

# ------------------------------------------------------------------ ngân sách + cảnh báo + dừng khi hết
r = c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 1, "warn": [50, 80, 100], "emails": ["bql@example.com"], "hard_stop": True,
                                                    "models": {"chat": "claude-haiku-5-5", "doc": "khong-co"}})
check(r.json["ok"] and r.json["models"] == {"chat": "claude-haiku-5-5"}, "lưu ngân sách + model (bỏ model không hợp lệ)")
check(M._chat_model() == "claude-haiku-5-5" and M._model() == "claude-opus-5-5", "đổi model trò chuyện trong /admin không cần triển khai lại")
U.record("mai_kiosk", "claude-opus-5-5", {"input_tokens": 150_000})  # $0.60 → 60%
st = db.get_setting("ai_budget_state", {})
mails = os.listdir(os.path.join(tmp, "go-mail-outbox")) if os.path.isdir(os.path.join(tmp, "go-mail-outbox")) else []
check(st.get("sent") == [50] and len(mails) == 1, "vượt 50% → gửi một email cảnh báo")
U.record("mai_kiosk", "claude-opus-5-5", {"input_tokens": 10_000})
check(len(os.listdir(os.path.join(tmp, "go-mail-outbox"))) == 1, "không gửi lặp cùng mốc")
check(not U.blocked(), "chưa chạm 100% → vẫn gọi AI")
U.record("mai_kiosk", "claude-opus-5-5", {"input_tokens": 120_000})
check(db.get_setting("ai_budget_state", {}).get("sent") == [50, 80, 100] and len(os.listdir(os.path.join(tmp, "go-mail-outbox"))) == 2,
      "nhảy qua 80% và 100% cùng lúc → một email, ghi nhận cả hai mốc")
check(U.blocked(), "chạm 100% + bật dừng → chặn gọi AI")
try:
    M._claude({"_feature": "mai_web", "model": "claude-opus-5-5", "messages": []}); check(False, "phải chặn")
except M.AIError as e:
    check("ngân sách" in str(e), "AI báo hết ngân sách (kiosk dùng bộ não tại máy, web báo Mai tạm nghỉ)")
d = c.get("/api/admin/ai/usage", headers=H).json
check(d["enabled"] and d["blocked"] and d["month"]["calls"] == 4 and d["month"]["usd"] > 1 and {x["key"] for x in d["by_feature"]} == {"mai_web", "mai_kiosk"},
      "trang Chi phí AI: tổng tháng, theo chức năng")
check(d["by_day"] and d["forecast"] > 0 and d["recent"][0]["feature"] == "mai_kiosk", "theo ngày, dự báo cuối tháng, các lần gọi gần nhất")
check(c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 100, "warn": [50], "hard_stop": True}).json["ok"] and not U.blocked(),
      "nâng ngân sách → mở lại AI")
check(db.get_setting("ai_budget_state", {}).get("sent") == [], "nâng ngân sách → các mốc đã gửi được tính lại")
from auth import hash_password
db.ex("INSERT INTO users(username,password_hash,role,full_name,active,created_at) VALUES(?,?,?,?,1,?)", ("s1x", hash_password("Pw@2026xyz"), "S1", "s1x", int(time.time())))
H1 = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "s1x", "password": "Pw@2026xyz"}).json["token"]}
check(c.get("/api/admin/ai/usage", headers=H1).status_code == 403, "chỉ admin quản lý người dùng xem chi phí AI")

# số liệu chính thức (Usage & Cost Analytics API)
check(c.get("/api/admin/ai/official", headers=H).json == {"configured": False}, "chưa có khoá Admin → báo chưa cấu hình")
os.environ["ANTHROPIC_ADMIN_KEY"] = "sk-ant-admin-test"
seen = []
def fake_admin(req, timeout=0):
    seen.append((req.full_url, dict(req.header_items())))
    page = "page=p2" in req.full_url
    return FakeResp({"data": [{"starting_at": "2026-12-0%dT00:00:00Z" % (2 if page else 1), "group": {"model": "claude-opus-5-5"},
                               "cost": {"amount": "12345.000000", "currency": "USD", "requests": 9}}],
                     "has_more": not page, "next_page": None if page else "p2", "data_refreshed_at": "2026-12-12T10:00:00Z"})
urllib.request.urlopen = fake_admin
o = c.get("/api/admin/ai/official", headers=H).json
check(o["total"] == 246.9 and len(o["by_day"]) == 2 and o["by_model"][0]["model"] == "claude-opus-5-5" and o["refreshed_at"],
      "đọc chi phí chính thức theo ngày/model, đổi cent → USD, đọc hết các trang")
check("analytics/cost" in seen[0][0] and "group_by%5B%5D=model" in seen[0][0] and
      any(k.lower() == "anthropic-beta" and "analytics-usage-cost" in v for k, v in seen[0][1].items()), "gọi đúng endpoint + beta header")
urllib.request.urlopen = fake_urlopen

# ------------------------------------------------------------------ tài khoản Anthropic hết tiền (credit)
import urllib.error
def fake_nocredit(req, timeout=0):
    raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(json.dumps({"type": "error", "error": {
        "type": "invalid_request_error", "message": "Your credit balance is too low to access the Anthropic API. "
        "Please go to Plans & Billing to upgrade or purchase credits."}}).encode()))
c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 100, "warn": [50], "emails": ["bql@example.com"]})
n0 = len(os.listdir(os.path.join(tmp, "go-mail-outbox")))
urllib.request.urlopen = fake_nocredit
for _ in range(2):
    try:
        M._claude({"_feature": "mai_web", "model": "claude-opus-5-5", "messages": []}); check(False, "phải báo lỗi")
    except M.AIError as e:
        err = str(e)
check("hết tiền" in err and "console.anthropic.com" in err, "Anthropic báo hết credit → lỗi rõ ràng, chỉ chỗ nạp tiền")
check(len(os.listdir(os.path.join(tmp, "go-mail-outbox"))) == n0 + 1, "hết credit → gửi một email (không gửi lặp mỗi câu hỏi)")
d = c.get("/api/admin/ai/usage", headers=H).json
check(d["credit"].get("since"), "trang Chi phí AI hiện cảnh báo hết tiền")
urllib.request.urlopen = fake_urlopen
M._claude({"_feature": "mai_web", "model": "claude-opus-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "x"}]})
check(not c.get("/api/admin/ai/usage", headers=H).json["credit"], "nạp tiền xong, lần gọi AI thành công đầu tiên tự tắt cảnh báo")

# ------------------------------------------------------------------ Dữ liệu chung cho Mai
check(c.get("/api/admin/mai/state", headers=H).json["buildings"][0]["slug"] == "_chung", "ô chọn toà nhà có mục Dữ liệu chung")
calls = []
def fake_doc(body, timeout=110):
    calls.append(body)
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps({"items": [
        {"question": "Ăn phở ngon ở đâu tại Hà Nội?", "answer": "Phở Gia Truyền Bát Đàn ở số 49 Bát Đàn, Hoàn Kiếm, mở 6–11 giờ sáng.",
         "variants": ["Quán phở nổi tiếng"], "keywords": ["pho", "bat dan"], "topic": "Ẩm thực"},
        {"question": "Bún chả Obama ở đâu?", "answer": "Bún Chả Hương Liên ở 24 Lê Văn Hưu, Hai Bà Trưng.",
         "variants": ["Quán bún chả Obama ăn"], "keywords": ["bun cha", "huong lien"], "topic": "Ẩm thực"}]}, ensure_ascii=False)}]}
M._claude = fake_doc
# tài liệu nạp nhầm vào toà nhà (như trên prod) → chuyển sang Dữ liệu chung
pdf = "%PDF-1.4 cam nang am thuc".encode()
r = c.post("/api/admin/mai/docs", headers=H, data={"b": "ocean-park", "auto": "1", "file": (io.BytesIO(pdf), "am_thuc.pdf")}, content_type="multipart/form-data")
check(r.json.get("items") == 2 and r.json["auto"], "nạp tài liệu ẩm thực")
did = r.json["id"]
r2 = c.post("/api/admin/mai/docs", headers=H, data={"b": "ocean-park", "auto": "1", "file": (io.BytesIO(pdf), "am_thuc.pdf")}, content_type="multipart/form-data")
check(r2.status_code == 409 and r2.json["duplicate"] == did and len(calls) == 1, "nạp lại đúng tệp đó → chặn trùng, không tốn lượt AI")
check(not M.learned("_chung") and MG.think.__module__, "trước khi chuyển: Dữ liệu chung chưa có gì")
r = c.post(f"/api/admin/mai/docs/{did}/scope", headers=H, json={"b": "_chung"})
check(r.json["ok"] and r.json["answers"] == 2, "chuyển tài liệu + 2 câu trả lời sang Dữ liệu chung")
check(len(M.learned("_chung")) == 2 and not M.learned("ocean-park"), "câu trả lời giờ thuộc Dữ liệu chung")
check(c.post(f"/api/admin/mai/docs/{did}/scope", headers=H, json={"b": "khong-co"}).status_code == 400, "phạm vi lạ → 400")
check(M.match("bún chả Obama ở đâu", M.items_for("ocean-park"))["a"].startswith("Bún Chả Hương Liên"), "Mai ở toà nhà cũng dùng dữ liệu chung (cả khi mất mạng)")
bd = c.get("/api/public/sb/ocean-park/bundle").json
check(any("Hương Liên" in x["a"] for x in bd["mai_kb"]["items"]), "gói dữ liệu kiosk có kiến thức chung")

# Mai web đưa kiến thức chung vào phần được cache
web = []
def fake_web(body, timeout=110):
    web.append(body)
    return {"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
        {"kind": "answer", "intent": "tìm món ăn", "text": "Anh/chị thử Phở Bát Đàn ở 49 Bát Đàn hoặc Bún Chả Hương Liên ở 24 Lê Văn Hưu ạ."}, ensure_ascii=False)}]}
M._claude = fake_web
res = MG.think("Tư vấn món ăn hà nội")
sysb = web[-1]["system"]
check(res["kind"] == "answer" and "Bát Đàn" in res["text"], "Mai web trả lời câu hỏi ẩm thực")
check("Phở Gia Truyền Bát Đàn" in sysb[1]["text"] and sysb[1].get("cache_control") and "Bây giờ:" not in sysb[1]["text"],
      "kiến thức chung nằm trong phần ỔN ĐỊNH có cache (không chứa giờ hiện tại)")
check("Bây giờ:" in sysb[2]["text"] and not sysb[2].get("cache_control") and web[-1]["_feature"] == "mai_web" and web[-1]["model"] == "claude-haiku-5-5",
      "phần thay đổi đặt sau; ghi chi phí là mai_web; dùng model chọn trong /admin")
n = len(web)
check(MG.think("Tư vấn món ăn hà nội").get("cached") and len(web) == n, "hỏi lại y hệt trong 30 phút → trả lời lại, không gọi AI")
# kho lớn → chỉ đưa mục liên quan
st_, dyn_, ids_ = M.general_ctx("bún chả", None, full_max=1)
check("CHỦ ĐỀ" in st_ and "Hương Liên" in dyn_ and "Bát Đàn" not in dyn_, "kho lớn: chỉ đưa các mục liên quan câu hỏi")
# trả lời thẳng từ kho (miễn phí) khi bật kb_first
c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 100, "kb_first": True})
n = len(web)
res = MG.think("Bún chả Obama ở đâu?")
check(res["model"] == "kho" and "Hương Liên" in res["text"] and len(web) == n, "bật 'trả lời từ kho trước': câu khớp chắc không gọi AI")
# thử hỏi trong /admin với Dữ liệu chung → Mai web
r = c.post("/api/admin/mai/test", headers=H, json={"b": "_chung", "q": "Bún chả Obama ở đâu?"}).json
check(r["ai"] and "Hương Liên" in r["text"], "Thử hỏi Mai với Dữ liệu chung dùng Mai web")
# Kiosk: kiến thức chung trong phần cache, kiến thức toà nhà không lặp
M._claude = lambda body, timeout=110: (web.append(body), {"model": "x", "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"kind":"unknown"}'}]})[1]
M.think("ocean-park", "ăn phở ở đâu")
check("Bát Đàn" in web[-1]["system"][1]["text"] and web[-1]["_feature"] == "mai_kiosk", "Mai kiosk thấy kiến thức chung")

# ------------------------------------------------------------------ dọn tài liệu trùng / lỗi
M._claude = lambda body, timeout=110: (_ for _ in ()).throw(M.AIError("Dịch vụ AI lỗi 400: credit balance is too low"))
for _ in range(3):
    c.post("/api/admin/mai/docs", headers=H, data={"b": "_chung", "file": (io.BytesIO(b"%PDF tam ly"), "tam_ly.pdf")}, content_type="multipart/form-data")
M._claude = fake_doc
r = c.post("/api/admin/mai/docs", headers=H, data={"b": "_chung", "auto": "1", "file": (io.BytesIO(b"%PDF tam ly"), "tam_ly.pdf")}, content_type="multipart/form-data")
check(r.json.get("ok"), "lỗi AI không chặn lần nạp lại sau đó")
lst = c.get("/api/admin/mai/docs?b=_chung", headers=H).json
names = [x["name"] for x in lst["items"]]
check(names.count("tam_ly.pdf") == 1 and lst["hidden"] == 3, "3 lần lỗi trước lần nạp thành công được ẩn khỏi danh sách")
tid = r.json["id"]
before = len(M.learned("_chung"))
r = c.delete(f"/api/admin/mai/docs/{tid}?answers=1", headers=H)
check(r.json["ok"] and r.json["answers_deleted"] == 2 and len(M.learned("_chung")) == before - 2, "xoá tài liệu kèm các câu rút từ nó")
check(c.delete(f"/api/admin/mai/docs/{tid}", headers=H).status_code == 404, "xoá lại → 404")

# Mai web chưa trả lời được → hàng chờ của Dữ liệu chung
os.environ["XANH24_GUEST"] = "1"
import x24_guest
M._claude = lambda body, timeout=110: {"model": "x", "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"kind":"unknown"}'}]}
x24_guest._ask_general("giá vé máy bay hôm nay bao nhiêu", "vi", [])  # câu có điểm đến (vd "đi Đà Nẵng") giờ đi luồng tư vấn du lịch
qs_ = c.get("/api/admin/mai/questions?kind=unanswered&b=_chung", headers=H).json["items"]
check(any("máy bay" in x["question"] for x in qs_), "câu Mai web chưa trả lời được vào hàng chờ của Dữ liệu chung")


# ------------------------------------------------------------------ một kho chung: kiosk ưu tiên địa điểm, web toàn diện
r = c.post("/api/admin/mai/answers", headers=H, json={"b": "ocean-park", "questions": ["Gửi xe ô tô ở đâu"], "keywords": ["gui xe o to"],
                                                       "answer": "Ô tô gửi ở hầm B1–B2 toà Ocean Park."})
r2 = c.post("/api/admin/mai/answers", headers=H, json={"b": "_all", "questions": ["Bánh mì ngon"], "answer": "Bánh Mì 25 ở 25 Hàng Cá."})
allk = c.get("/api/admin/mai/answers?b=_all", headers=H).json["learned"]
check({x["building"] for x in allk} >= {"ocean-park", "_chung"} and any(x["loc"] == "VIMC Tower" for x in allk),
      "bộ lọc Tất cả: một kho, mỗi câu ghi địa điểm gắn kèm; thêm câu khi lọc Tất cả → Chung")
check(any("Bánh Mì 25" in x["answer"] and x["building"] == "_chung" for x in allk), "câu thêm khi lọc Tất cả gắn vào Chung")
web = []
def fake_web2(body, timeout=110):
    web.append(body)
    return {"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"kind":"answer","text":"Ở Ocean Park, ô tô gửi ở hầm B1–B2."}'}]}
M._claude = fake_web2
c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 100, "kb_first": False})
MG.think("Toà Ocean Park gửi xe ô tô ở đâu?")
sysb = web[-1]["system"]
check("hầm B1–B2 toà Ocean Park" in sysb[2]["text"] and "VIMC Tower |" in sysb[2]["text"] and "VIMC Tower" in sysb[1]["text"],
      "Mai web toàn diện: thấy nội dung riêng của toà nhà, ghi rõ tên toà nhà")
MG.think("Tư vấn món ăn hà nội")
check("hầm B1" not in web[-1]["system"][2]["text"], "câu không liên quan thì không kéo nội dung toà nhà vào")
M.think("ocean-park", "gửi xe ô tô ở đâu")
k = web[-1]["system"][1]["text"]
check(k.index("hầm B1–B2 toà Ocean Park") < k.index("Bánh Mì 25"), "kiosk Ocean Park: nội dung của toà nhà đứng trước, sau đó nội dung chung")
db.ex("INSERT INTO sb_mai_answers(building,questions,keywords,answer,active,created_at) VALUES(?,?,?,?,1,?)",
      ("toa-khac", '["Gửi xe ở đâu"]', '["gui xe"]', "Gửi xe ở hầm B3 toà khác.", int(time.time())))
M.think("ocean-park", "gửi xe ở đâu")
check("hầm B3 toà khác" not in json.dumps(web[-1]["system"], ensure_ascii=False) and not any("B3" in x["a"] for x in M.items_for("ocean-park")),
      "kiosk không dùng nội dung riêng của toà nhà khác")
qid = db.q("SELECT id FROM sb_mai_questions WHERE building='_chung' AND kind='unanswered' LIMIT 1", one=True)["id"]
db.ex("UPDATE sb_mai_questions SET building='ocean-park' WHERE id=?", (qid,))
r = c.post(f"/api/admin/mai/questions/{qid}/approve", headers=H, json={"answer": "Vé máy bay xem trên trang hãng bay.", "loc": "_chung"})
check(db.q("SELECT building FROM sb_mai_answers WHERE id=?", (r.json["answer_id"],), one=True)["building"] == "_chung",
      "duyệt câu hỏi từ kiosk nhưng gắn vào Chung để mọi nơi dùng")

# AI lỗi (VD hết credit) → Mai web vẫn trả lời từ kho dữ liệu chung nếu có câu khớp
import x24_guest
def boom(*a, **k): raise M.AIError("Tài khoản Anthropic hết tiền")
MG.think = boom
o = x24_guest._ask_general("Bánh mì ngon", "vi", [])
check(o["kind"] == "answer" and "Bánh Mì 25" in o["text"], "AI lỗi → Mai web trả lời từ kho dữ liệu chung đã duyệt")
o = x24_guest._ask_general("Tuần này có tin mới gì về bóng đá không", "vi", [])
check(o["kind"] == "error" and "chưa trả lời được" in o["text"], "AI lỗi + kho không có → báo thử lại sau")

print(f"OK {ok} kiểm tra")
