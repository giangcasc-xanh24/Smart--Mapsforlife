"""Mai trả lời nhanh và ổn định (rà soát 22/12): kho kiến thức + bản đồ giữ trong bộ nhớ nhưng luôn mới, JSON AI hỏng vẫn lấy được câu trả lời,
việc dạy / soạn không bị lối tắt bắt nhầm, điểm du lịch mới trả lời trước rồi mới tìm ảnh, khoá giọng đọc hỏng thì chuyển giọng ngay,
tệp tĩnh nằm trên CDN, máy chủ thức dậy không phải tạo lại bảng."""
import json, os, sys, tempfile, time, urllib.error, io
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test", "FPT_TTS_KEY": "sk-hong"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "AZURE_SPEECH_KEY", "GOOGLE_TTS_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import app as A
import sb_mai, mai_actions, mai_travel as T, mai_tts, x24_weather
import mai_general as MG

app = A.create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# ---- kho kiến thức trong bộ nhớ
reads = []
real_q = sb_mai.q
sb_mai.q = lambda sql, *a, **k: reads.append(sql) or real_q(sql, *a, **k)
aid = sb_mai.save_answer(sb_mai.GENERAL, ["Chùa Trấn Quốc ở đâu"], ["tran quoc"], "Chùa Trấn Quốc ở hồ Tây.")
sb_mai.learned(sb_mai.GENERAL); reads.clear()
for _ in range(5):
    sb_mai.general_ctx("chùa Trấn Quốc")
check(not any("SELECT *" in s for s in reads), "kho không đổi → không đọc lại cả kho ở mỗi câu hỏi")
db.ex("UPDATE sb_mai_answers SET answer='Chùa Trấn Quốc, đường Thanh Niên.', updated_at=? WHERE id=?", (db.now(), aid))
check("Thanh Niên" in sb_mai.learned(sb_mai.GENERAL)[-1]["a"], "sửa câu trả lời → Mai dùng bản mới ngay")
db.ex("UPDATE sb_mai_answers SET active=0 WHERE id=?", (aid,))
check(not any(x["id"] == f"L{aid}" for x in sb_mai.learned(sb_mai.GENERAL)), "tắt câu trả lời → Mai không dùng nữa")
sb_mai.q = real_q

t0 = db.now()
db.ex("INSERT INTO pois(code,category,name,address,description,status,images,created_at,updated_at) VALUES('zz1','an-uong','Quán Bún Zíchzắc','1 Hàng Bè','bún','published','[]',?,?)", (t0, t0))
check("Zíchzắc" in MG.places_ctx("bún zíchzắc", [])[0], "địa điểm mới có ngay")
n = []
rq = MG.q
MG.q = lambda s, *a, **k: n.append(s) or rq(s, *a, **k)
MG.places_ctx("bún", []); MG.places_ctx("cà phê", [])
check(len(n) == 2 and all("COUNT(*)" in s for s in n), "bản đồ không đổi → chỉ hỏi một dòng, không tải cả bảng")
MG.q = rq
db.ex("UPDATE pois SET status='hidden', updated_at=? WHERE code='zz1'", (t0,))
check("Zíchzắc" not in MG.places_ctx("bún zíchzắc", [])[0], "ẩn địa điểm → Mai không gợi ý nữa")

# ---- nhận ra việc dạy / soạn
for s in ("Mai biết dạy tiếng Anh không?", "Dạy tôi tiếng Trung", "viết giúp anh email mời họp", "Dịch đoạn này sang tiếng Anh", "tóm tắt văn bản", "giải bài tập toán lớp 5",
          "Soạn thư mời khách đi Sa Pa", "sửa lỗi ngữ pháp giúp em", "teach me Vietnamese", "x " * 120):
    check(MG.is_task(s), f"việc dạy / soạn: {s[:40]}")
for s in ("Quán phở gần đây", "Trung tâm tiếng Anh ở đâu", "Chỉ đường tới Hồ Gươm", "Sa Pa có gì chơi", "tối nay xem phim gì", "thời tiết hôm nay", "dịch vụ quảng cáo Xanh24",
          "Ví của mình còn bao nhiêu Xu?", "Việt Nam có món gì ngon", "Mở quán cà phê thì quảng cáo thế nào"):
    check(not MG.is_task(s), f"không phải việc soạn: {s}")
check(not mai_actions.DIR_RE.search(mai_actions._norm("Tôi là công dân, tôi muốn hỏi thủ tục")), "“công dân, tôi…” không bị hiểu là dẫn đường")
check(mai_actions.DIR_RE.search(mai_actions._norm("dẫn tôi đến Hồ Gươm")) and mai_actions.DIR_RE.search(mai_actions._norm("dẫn đến Hồ Gươm")), "“dẫn tôi đến…” vẫn là dẫn đường")

# ---- JSON AI hỏng vẫn ra câu trả lời
check(MG._parse('{"kind":"general","text":"Dòng 1\nDòng 2"}')["text"] == "Dòng 1\nDòng 2", "xuống dòng chưa mã hoá")
check(MG._parse('{"kind":"general","text":"Bài học dài bị cắt giữa ch')["text"].startswith("Bài học dài"), "câu dài bị cắt giữa chừng")
check(MG._parse("Dạ được ạ, Mai dạy anh ba câu chào nhé.")["kind"] == "general", "AI viết thẳng lời văn")
check(MG._parse("") == {} and MG._parse("```json\n") == {}, "rỗng → không bịa")

sent, reply = [], {"text": ""}
def fake(body, timeout=25):
    sent.append(body)
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": reply["text"]}]}
sb_mai._claude = fake
reply["text"] = json.dumps({"kind": "unknown", "text": "Mai chưa có giá vé hôm nay. Anh cho Mai biết rạp nào để Mai tìm lịch chiếu nhé.", "choices": [{"label": "Rạp A", "ask": "a rạp"}, {"label": "Rạp B", "ask": "b rạp"}]}, ensure_ascii=False)
r = MG.think("giá vé vớ vẩn", "vi")
check(r["kind"] == "unknown" and "rạp nào" in r["text"] and len(r["choices"]) == 2, "chưa có dữ liệu: nói rõ thiếu gì + nút gợi ý, vẫn ghi hàng chờ")
reply["text"] = '{"kind":"unknown","text":""}'
check(MG.think("câu lạ hoắc", "vi")["text"] == sb_mai.UNKNOWN, "AI không nói gì → câu cố định của anh Giang")
reply["text"] = '{"kind":"general","text":"Dạ có ạ, mình bắt đầu nhé."}'
MG.think("Mai dạy tiếng Anh được không", "vi", [{"q": "dạy tiếng Anh", "a": sb_mai.UNKNOWN}, {"q": "chào", "a": "Chào anh"}])
check(all(sb_mai.UNKNOWN not in str(m["content"]) for m in sent[-1]["messages"]), "câu “chưa có dữ liệu” cũ không đưa lại cho AI để nó lặp theo")

# ---- web: điểm du lịch mới trả lời trước, ảnh tìm sau
x24_weather._http = lambda *a, **k: (_ for _ in ()).throw(OSError("no net"))
reply["text"] = json.dumps({"text": "Hà Giang mùa này đẹp lắm anh ạ, đi ba ngày hai đêm là vừa.", "choices": []}, ensure_ascii=False)
found = []
T._search_brief = lambda label: found.append(label) or {"now": "Mùa hoa", "highlights": ["Đồng Văn"], "image_query": ""}
T._image = lambda *a: {"url": "/uploads/x.jpg", "thumb": "", "credit": {}}
tok = c.post("/api/public/guest/start", json={}).get_json()["token"]
j = c.post(f"/api/public/guest/{tok}/ask", json={"q": "Hà Giang có gì chơi"}).get_json()
check(j["ok"] and not found and j["travel_job"] and "travel_need" not in j, "câu trả lời không chờ tìm web")
k = c.post(f"/api/public/guest/{tok}/travel", json={"job": j["travel_job"], "mid": j["mid"]}).get_json()
check(k["ok"] and k["travel"]["image"] == "/uploads/x.jpg" and found == ["Hà Giang"], "bước sau trả ảnh + bản tin")
m = c.get(f"/api/public/guest/{tok}").get_json()["msgs"][-1]
check(m["travel"]["image"] == "/uploads/x.jpg" and "travel_need" not in m, "mở lại trang vẫn thấy ảnh")
check(c.post(f"/api/public/guest/{tok}/travel", json={"job": "a.b", "mid": j["mid"]}).status_code == 400, "phiếu giả → 400")
check(c.post(f"/api/public/guest/{tok}/ask", json={"q": "a" * 3001}).status_code == 400, "quá 3.000 ký tự → báo rõ")

# ---- giọng đọc: khoá bị từ chối → không gọi lại liên tục
hits = []
def deny(req, timeout=0):
    hits.append(req.full_url); raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b"Invalid API Key"))
mai_tts.urllib.request.urlopen, keep = deny, mai_tts.urllib.request.urlopen
a = c.post("/api/public/mai/tts", json={"text": "Xin chào anh"}); h1 = len(hits)
b = c.post("/api/public/mai/tts", json={"text": "Câu thứ hai"})
mai_tts.urllib.request.urlopen = keep
check(a.status_code == 502 and h1 == 2 and b.status_code == 503 and len(hits) == 2, "FPT từ chối khoá → 10 phút sau mới thử lại, trang dùng ngay giọng dự phòng")

# ---- tệp tĩnh trên CDN; trang và API thì không
s = c.get("/js/mai-speak.js")
check("max-age" in s.headers.get("Vercel-CDN-Cache-Control", "") and "no-cache" not in s.headers["Cache-Control"] and "max-age=0" in s.headers["Cache-Control"], "js: CDN giữ, trình duyệt vẫn hỏi lại bản mới")
check(not s.headers.get("Set-Cookie") and "Cookie" not in s.headers.get("Vary", ""), "tệp tĩnh không gắn cookie (CDN mới giữ được)")
check(all("Vercel-CDN-Cache-Control" not in c.get(u).headers for u in ("/", "/guest/", "/api/health", "/admin")), "trang và API không bị giữ bản cũ")

# ---- máy chủ thức dậy
check(not A._boot_done(), "chạy thường (không phải Vercel + Postgres): luôn khởi tạo đầy đủ")
A.IS_PG, os.environ["VERCEL_DEPLOYMENT_ID"] = True, "dpl_1"
try:
    check(not A._boot_done(), "bản triển khai mới: khởi tạo đầy đủ lần đầu")
    db.ID_TABLES.add("bang_moi"); A._mark_boot(); db.ID_TABLES.discard("bang_moi")
    check(A._boot_done() and "bang_moi" in db.ID_TABLES, "máy sau của cùng bản: bỏ qua tạo bảng, vẫn nhớ các bảng có id tự tăng")
    os.environ["VERCEL_DEPLOYMENT_ID"] = "dpl_2"
    check(not A._boot_done(), "triển khai bản khác → khởi tạo lại")
finally:
    A.IS_PG = False; os.environ.pop("VERCEL_DEPLOYMENT_ID", None)
print(f"OK {ok} kiểm tra")
