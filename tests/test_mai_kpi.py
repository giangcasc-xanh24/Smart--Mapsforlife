"""KPI + báo cáo hằng ngày của Mai (server/mai_kpi.py): đo từ dữ liệu thật, chấm điểm, AI viết báo cáo, duyệt bài học → prompt Mai."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_MAI": "1", "XANH24_GUEST": "1", "XANH24_AI_USAGE": "1", "XANH24_MAI_KPI": "1",
                   "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("MAI_CHAT", "SUPABASE_URL", "SUPABASE_SERVICE_KEY", "XANH24_QA_CACHE", "PARTNER_DATABASE_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai as M
import mai_kpi as K

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

calls = []
REPORT = {"summary": "Hôm qua Mai trả lời 3/4 câu, khách chê một câu về giá vé.", "wins": ["Khách khen gợi ý cà phê"],
          "issues": [{"title": "Chưa trả lời giờ mở cửa bảo tàng", "detail": "Thiếu dữ liệu", "example": "Bảo tàng mở mấy giờ?"}],
          "lessons": [{"kind": "care", "scope": "all", "text": "Khi khách than mệt, hỏi han một câu trước rồi mới gợi ý hoạt động.", "why": "VD câu 'chán quá'"},
                      {"kind": "sale", "scope": "web", "text": "Sau khi gợi ý quán, mời khách xem foodtour có hướng dẫn viên.", "why": "Khách bấm thẻ foodtour"},
                      {"kind": "bogus", "scope": "x", "text": "ngắn"}],
          "knowledge": [{"q": "Phở bò Hà Nội có gì đặc biệt?", "a": "Nước dùng ninh xương bò trong, bánh phở mềm, ăn kèm hành và rau thơm.", "keywords": ["pho bo"]}],
          "focus": "Bổ sung giờ mở cửa bảo tàng"}

def fake(body, timeout=110):
    calls.append(body)
    if body.get("_feature") == "mai_kpi":
        return {"model": "claude-haiku-5-5", "usage": {"input_tokens": 1000, "output_tokens": 300},
                "content": [{"type": "text", "text": json.dumps(REPORT, ensure_ascii=False)}]}
    qq = body["messages"][-1]["content"]
    out = {"kind": "unknown", "text": ""} if "bảo tàng" in qq.lower() else {"kind": "general", "intent": "chào", "text": "Chào anh/chị, Mai giúp gì ạ?"}
    if "khai trương" in qq:
        out = {"kind": "general", "text": "Chúc mừng anh/chị sắp khai trương!", "go_ad": {"goal": "khai_truong"}}
    return {"model": "claude-haiku-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake
import go_mail
sent = []
go_mail.deliver = lambda to, subj, text, *a, **k: sent.append((to, subj, text))

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}

# --- khách trò chuyện trên web
s = c.post("/api/public/guest/start", json={}).json
tok = s["token"]
mids = []
for qq in ("Xin chào Mai", "Bảo tàng Lịch sử mở mấy giờ?", "Tháng sau mình khai trương quán cà phê", "Cảm ơn Mai"):
    r = c.post(f"/api/public/guest/{tok}/ask", json={"q": qq}).json
    mids.append(r["mid"])
check(len(mids) == 4 and all(mids), "khách hỏi 4 câu, mỗi câu trả lời có mã")

# --- 👍 / 👎 và lượt bấm thẻ
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[0], "v": 1}).json["fb"] == 1, "khách bấm 👍")
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[3], "v": 1}).json["fb"] == 1, "khách bấm 👍 câu khác")
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[1], "v": -1}).json["fb"] == -1, "khách bấm 👎 câu chưa trả lời được")
r = c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[2], "click": "go_ad"}).json
check(r["clk"] == ["go_ad"], "ghi lượt bấm thẻ quảng cáo Go!")
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": "khong-co", "v": 1}).status_code == 404, "mã câu sai → 404")
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[0], "click": "<script>"}).json["clk"] == [], "loại bấm lạ bị bỏ qua")
# lượt bấm sang nơi bán: chỉ tính tên miền có thật trong tin nhắn đó
_ms = c.get(f"/api/public/guest/{tok}").json["msgs"]
_ms[0]["shop"] = {"items": [{"name": "Ví da", "url": "https://www.gento.vn/vi-da.html", "shop": "Gento"}]}
_ms[0]["q"] = "xem https://la.example/ giúp mình"
db.ex("UPDATE x24_guest_chats SET msgs=? WHERE token=?", (json.dumps(_ms, ensure_ascii=False), tok))
for h in ("gento.vn", "www.gento.vn", "la.example", "evil.example", "<script>"):
    c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[0], "out": h})
_ms = c.get(f"/api/public/guest/{tok}").json["msgs"]
check([(x["h"], x["n"]) for x in _ms[0]["out"]] == [("gento.vn", 2)], "đếm 2 lượt sang gento.vn, bỏ tên miền không có trong thẻ")
check(c.post(f"/api/public/guest/{tok}/fb", json={"mid": mids[1], "click": "stay"}).json["clk"] == ["stay"], "ghi lượt bấm thẻ khách sạn")
_ms = c.get(f"/api/public/guest/{tok}").json["msgs"]
_ms[1].pop("clk"), _ms[0].pop("shop")
db.ex("UPDATE x24_guest_chats SET msgs=? WHERE token=?", (json.dumps(_ms, ensure_ascii=False), tok))
msgs = c.get(f"/api/public/guest/{tok}").json["msgs"]
check(msgs[0]["fb"] == 1 and msgs[1]["fb"] == -1 and msgs[2]["clk"] == ["go_ad"], "điểm chấm lưu vào lịch sử trò chuyện")

# --- dời dữ liệu về hôm qua (giờ Hà Nội)
import ai_usage
for _ in range(4):
    ai_usage.record("mai_web", "claude-haiku-5-5", {"input_tokens": 1000, "output_tokens": 200})
ai_usage.record("mai_cache", "", {}, usd=0)
day = K.yesterday()
a, b = K.day_range(day)
for m in msgs:
    m["t"] = a + 3600
db.ex("UPDATE x24_guest_chats SET msgs=?, created_at=?, updated_at=? WHERE token=?", (json.dumps(msgs, ensure_ascii=False), a + 3500, a + 3700, tok))
db.ex("UPDATE sb_mai_questions SET created_at=?, last_at=?", (a + 3600, a + 3600))
db.ex("UPDATE ai_usage SET at=?", (a + 3600,))

met, exs, convs = K.collect(day)
k = met["kpi"]
check(met["raw"]["questions"] == 4 and met["raw"]["conversations"] == 1, "đếm đúng 4 câu hỏi trong 1 cuộc trò chuyện")
check(k["answer_rate"] == 75.0, "tỉ lệ trả lời được 3/4 = 75%")
check(k["like_rate"] == round(2 / 3 * 100, 1), "tỉ lệ hài lòng 👍 2 / (2+1)")
check(k["offer_rate"] == 25.0 and k["offer_ctr"] == 100.0, "1/4 câu có thẻ bán hàng, khách đã bấm thẻ")
check(met["raw"]["out_clicks"] == 2 and met["raw"]["out_hosts"] == [["gento.vn", 2]], "báo cáo có lượt bấm sang nơi bán theo từng nguồn")
check(k["unanswered_new"] == 1, "câu chưa trả lời được vào hàng chờ và được đếm")
check(k["depth"] == 4.0 and met["raw"]["ai_calls"] == 4 and k["cost_per_conv"] > 0 and k["cache_rate"] > 0, "độ sâu 4 câu / cuộc, chi phí AI mỗi cuộc, tỉ lệ dùng lại kho")
sc = K.score(met)
check(0 < sc["total"] <= 100 and sc["kpi"]["answer_rate"] == round(75 / 92 * 100), "chấm điểm so với mục tiêu")
check(set(sc["pillars"]) <= {"learn", "care", "close", "sale", "biz"} and "care" in sc["pillars"], "điểm theo 5 trụ cột")

# --- cron lập báo cáo hôm qua
check(c.get("/api/public/mai/kpi/cron").status_code == 401, "cron cần khoá")
r = c.get("/api/public/mai/kpi/cron?key=cron-test").json
check(r["ok"] and r["day"] == day, "cron lập báo cáo hôm qua")
kc = [x for x in calls if x.get("_feature") == "mai_kpi"]
check(len(kc) == 1 and "Bảo tàng" in kc[0]["messages"][0]["content"] and "ĐIỂM KPI" in kc[0]["messages"][0]["content"],
      "AI đọc số liệu KPI + mẫu hội thoại (có câu bị chê)")
c.get("/api/public/mai/kpi/cron?key=cron-test")
check(len([x for x in calls if x.get("_feature") == "mai_kpi"]) == 1, "gọi cron lần nữa không lập lại báo cáo")

d = c.get("/api/admin/mai/kpi", headers=H).json
check(d["enabled"] and d["reports"][0]["day"] == day and d["lessons"].get("proposed") == 3, "trang quản trị thấy báo cáo + 3 đề xuất (2 bài học, 1 kiến thức)")
check(len(d["meta"]["kpis"]) == 15 and len(d["meta"]["pillars"]) == 5, "trang quản trị có định nghĩa 15 KPI, 5 trụ cột")
rp = c.get(f"/api/admin/mai/kpi/report/{day}", headers=H).json
L = rp["lessons"]
check(rp["report"]["body"]["summary"].startswith("Hôm qua") and rp["report"]["body"]["issues"][0]["title"], "báo cáo có tóm tắt + vấn đề cần rút kinh nghiệm")
check([x["kind"] for x in L] == ["care", "sale", "knowledge"], "bài học lạ / quá ngắn bị loại, kiến thức xếp cuối")

# --- sửa báo cáo, đánh dấu đã xem
r = c.put(f"/api/admin/mai/kpi/report/{day}", headers=H, json={"summary": "Tóm tắt đã sửa", "status": "reviewed", "note": "OK"}).json
check(r["report"]["status"] == "reviewed" and r["report"]["body"]["summary"] == "Tóm tắt đã sửa" and r["report"]["reviewed_by"] == "admin", "quản trị viên sửa và đánh dấu đã xem")

# --- duyệt bài học → vào prompt Mai
check(K.lessons_ctx("web") == "", "chưa duyệt thì chưa có bài học nào trong prompt")
c.put(f"/api/admin/mai/kpi/lessons/{L[0]['id']}", headers=H, json={"status": "approved", "text": "Khi khách than mệt hoặc buồn, hỏi han một câu trước rồi mới gợi ý."})
c.put(f"/api/admin/mai/kpi/lessons/{L[1]['id']}", headers=H, json={"status": "approved"})
check("hỏi han một câu trước" in K.lessons_ctx("web") and "foodtour" in K.lessons_ctx("web"), "bài học đã duyệt (đã sửa chữ) vào prompt Mai web")
check("foodtour" not in K.lessons_ctx("kiosk") and "hỏi han" in K.lessons_ctx("kiosk"), "bài học chỉ cho web không vào kiosk")
calls.clear()
c.post(f"/api/public/guest/{tok}/ask", json={"q": "Chán quá"})
sysw = calls[-1]["system"][0]["text"]
check("BÀI HỌC TỪ BÁO CÁO KPI" in sysw and "hỏi han" in sysw, "câu hỏi kế tiếp: Mai web nhận bài học trong prompt hệ thống")
c.put(f"/api/admin/mai/kpi/lessons/{L[1]['id']}", headers=H, json={"status": "retired"})
check("foodtour" not in K.lessons_ctx("web"), "ngừng áp dụng → bài học rời prompt")

# --- duyệt kiến thức → kho Dữ liệu chung
r = c.put(f"/api/admin/mai/kpi/lessons/{L[2]['id']}", headers=H, json={"status": "approved"}).json
aid = r["lesson"]["answer_id"]
row = db.q("SELECT * FROM sb_mai_answers WHERE id=?", (aid,), one=True)
check(aid and row["building"] == "_chung" and "ninh xương" in row["answer"], "kiến thức đã duyệt vào kho Dữ liệu chung")
c.put(f"/api/admin/mai/kpi/lessons/{L[2]['id']}", headers=H, json={"status": "rejected"})
check(db.q("SELECT active FROM sb_mai_answers WHERE id=?", (aid,), one=True)["active"] == 0, "bỏ kiến thức đã duyệt → tắt câu trả lời trong kho")

# --- tự thêm bài học, cài mục tiêu, lập lại báo cáo
r = c.post("/api/admin/mai/kpi/lessons", headers=H, json={"kind": "sale", "scope": "kiosk", "text": "Ở sảnh toà nhà, giới thiệu quán trong toà trước quán ngoài."}).json
check(r["ok"] and "giới thiệu quán trong toà" in K.lessons_ctx("kiosk"), "quản trị viên tự thêm bài học, áp dụng ngay")
r = c.put("/api/admin/mai/kpi/cfg", headers=H, json={"targets": {"answer_rate": 75, "xx": 1}, "emails": "a@b.vn, sai"}).json
check(r["cfg"]["targets"]["answer_rate"] == 75 and r["cfg"]["emails"] == ["a@b.vn"], "cài mục tiêu KPI và email nhận báo cáo")
check(K.score(met)["kpi"]["answer_rate"] == 100, "mục tiêu mới → điểm tính lại")
r = c.post(f"/api/admin/mai/kpi/report/{day}/build", headers=H).json
L2 = c.get(f"/api/admin/mai/kpi/report/{day}", headers=H).json["lessons"]
check(sent and sent[-1][0] == "a@b.vn" and "/admin/#/maikpi/" in sent[-1][2], "email báo báo cáo đã sẵn sàng")
check(r["ok"] and r["report"]["status"] == "draft" and sum(1 for x in L2 if x["status"] == "approved") == 1, "lập lại báo cáo: giữ bài học đã duyệt, thay đề xuất cũ")

# --- AI lỗi → báo cáo theo quy tắc
def boom(body, timeout=110):
    raise M.AIError("hết tiền")
M._claude = boom
r = K.build(day, force=True)
check("chưa có phần phân tích của AI" in r["body"]["summary"] and r["body"]["ai_error"], "AI lỗi → vẫn có báo cáo số liệu")
check(c.get("/api/admin/mai/kpi").status_code == 401, "trang KPI cần đăng nhập quản trị")
print(f"OK {ok} kiểm tra")
