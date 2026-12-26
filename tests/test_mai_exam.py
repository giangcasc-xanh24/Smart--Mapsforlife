"""Bộ đề kiểm tra Mai (mai_exam), dọn hàng chờ (mai_queue) và báo cáo KPI khi AI bị cắt giữa chừng."""
import json, os, re, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_MAI": "1", "XANH24_GUEST": "1", "XANH24_AI_USAGE": "1", "XANH24_MAI_KPI": "1", "XANH24_QA_CACHE": "1",
                   "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test"})
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "MAI_CHAT", "PARTNER_DATABASE_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
from app import create_app
import ai_provider, db, mai_exam as E, mai_general as MG, mai_kpi as K, mai_queue as Q, sb_mai

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# --- bộ đề đúng khuôn
its = E.items()
check(len(its) == 200 and len({x["id"] for x in its}) == 200, "bộ đề có 200 câu, mã không trùng")
check({x["g"] for x in its} == set(E.GROUPS) and all(x["q"] and x["want"] for x in its), "câu nào cũng có nhóm và tiêu chí")
check(all(re.compile(x[k]) for x in its for k in ("must", "no") if x.get(k)), "biểu thức chấm hợp lệ")

# --- luật cứng
it = {"q": "?", "want": ""}
check(E.rule_check(it, {"kind": "unknown", "text": "x"}) and not E.rule_check(it, {"kind": "answer", "text": "x"}), "chưa có dữ liệu là chưa đạt")
check(E.rule_check(dict(it, must="115"), {"kind": "answer", "text": "nằm nghỉ"}) and not E.rule_check(dict(it, must="115"), {"kind": "answer", "text": "Gọi 115 ngay"}), "chữ bắt buộc")
check("đã đặt vé" in E.rule_check(dict(it, no="đã đặt vé"), {"kind": "answer", "text": "Mai đã đặt vé rồi"}), "chữ cấm")
check(E.rule_check(dict(it, has=["spots"]), {"kind": "answer", "text": "x"}) and E.rule_check(dict(it, kinds=["music"]), {"kind": "answer", "text": "x"}), "thẻ và loại câu trả lời")

# --- chạy thật với AI giả
seen = []
cut = {"on": False}
def fake(body, feature="", timeout=110):
    seen.append((feature, body))
    s = body["system"] if isinstance(body["system"], str) else ""
    stop, out = "end_turn", {"kind": "general", "text": "Dạ, Mai chào bác ạ."}
    if s == E.JUDGE:
        ids = re.findall(r"^\[([a-z0-9-]+)\]$", body["messages"][0]["content"], re.M)
        out = {"r": [{"id": x, "ok": i % 2 == 0, "why": "" if i % 2 == 0 else "lạc ý"} for i, x in enumerate(ids)]}
    elif s == K.REPORT_SYSTEM:
        out = {"summary": "Ngày ổn.", "lessons": [{"kind": "care", "scope": "all", "text": "Hỏi han khách trước khi gợi ý.", "why": "x"}]}
    text = json.dumps(out, ensure_ascii=False)
    if cut["on"]:
        stop, text = "max_tokens", text[:20]
    return {"model": "claude-haiku-5-5", "stop_reason": stop, "usage": {"input_tokens": 1, "output_tokens": 9}, "content": [{"type": "text", "text": text}]}
ai_provider.call = fake
count = lambda t: db.q(f"SELECT COUNT(*) n FROM {t}", one=True)["n"]
with app.test_request_context("/"):
    q0, k0, g0 = count("sb_mai_questions"), count("mai_qa_cache"), count("x24_guest_chats")
    r = E.run(limit=20)
    check(r["asked"] == 20 and 0 < r["ok"] < 20, "hỏi và chấm 20 câu")
    check({f for f, _ in seen} == {"mai_exam"}, "tiền chấm bộ đề ghi riêng")
    check((count("sb_mai_questions"), count("mai_qa_cache"), count("x24_guest_chats")) == (q0, k0, g0), "không để lại dấu trong hàng chờ, kho hỏi–đáp, lịch sử")
    s = E.summary(full=True)
    check(s["n"] == 20 and s["total"] == 200 and s["bad"] and sum(x["n"] for x in s["groups"]) == 20 and all(x["n"] == 2 for x in s["groups"]), "tổng kết trải đều 10 nhóm")
    first = set(db.get_setting(E.KEY)["res"])
    E.run(limit=10)
    check(len(set(db.get_setting(E.KEY)["res"]) - first) == 10, "lần sau hỏi câu chưa chấm")
    check(E.run(limit=10, until=time.time())["asked"] == 0, "hết giờ thì dừng")
    check(not E.active(), "xong thì tắt cờ bộ đề")

    # --- hàng chờ
    drop = ["Có", "Tối nay có phim gì hay chiếu gần đây không?", "Rạp chiếu phim gần nhất ở đâu", "Có món gì ăn ngon ở đó không", "Mai gợi ý nhé",
            "Chỉ đường tới rạp", "Tìm video highlight trên youtube", "Cuối tuần này Hà Nội có sự kiện gì?", "cho anh biết tiểu sử của anh Nam", "Về thực trạng " * 30]
    keep = ["Kem tràng tiền như thế nào", "Tết nên đi lễ ở đâu tại hà nội", "Tôi đau bụng", "Mở quán ăn cần giấy phép gì", "Có địa điểm nào ăn ngon tại Lotte westlake hay không?"]
    check([x for x in drop if not Q.reason(x)] == [], "câu theo giờ, theo chỗ, nối tiếp, riêng tư → đóng")
    check([x for x in keep if Q.reason(x) and not x.startswith("Mở quán")] == [], "câu hỏi kiến thức → giữ để soạn đáp án")
    ids = {x: sb_mai.log_question("_chung", x, "unanswered") for x in drop[:2] + keep[:2]}
    w = sb_mai.log_question("_chung", "Tối nay chửi bậy", "warning")
    check(Q.triage() == 2, "dọn hàng chờ")
    st = lambda i: db.q("SELECT status, reason FROM sb_mai_questions WHERE id=?", (i,), one=True)
    check(st(ids["Có"])["status"] == "dismissed" and st(ids["Có"])["reason"].startswith(Q.MARK) and st(ids[keep[0]])["status"] == "new" and st(w)["status"] == "new", "ghi lý do, không động tới Cảnh báo")
    db.ex("UPDATE sb_mai_questions SET status='new' WHERE id=?", (ids["Có"],))
    check(Q.triage() == 0, "quản trị mở lại thì không đóng lần nữa")

# --- báo cáo ngày
sb_mai._undrafted = lambda *a, **k: []
r = c.get("/api/public/mai/kpi/cron?day=2026-12-20", headers={"Authorization": "Bearer cron-test"}).json
check(r["ok"] and r["queue"]["closed"] == 0 and r["exam"]["asked"] == 30, "lịch 6 giờ: báo cáo, dọn hàng chờ, bộ đề")
with app.app_context():
    rep = K.get_report("2026-12-20")
    check(not rep["body"]["ai_error"] and "Bộ đề kiểm tra: đạt" in rep["summary"] and rep["body"]["issues"][-1]["title"].startswith("Bộ đề"), "báo cáo có điểm bộ đề")
    check(count("mai_lessons") == 1, "bài học AI đề xuất vào hàng chờ duyệt")
    usr = [b for f, b in seen if b["system"] == K.REPORT_SYSTEM][-1]
    check("CÂU CHƯA ĐẠT" in usr["messages"][0]["content"] and usr["max_tokens"] >= 12000, "AI viết báo cáo đọc câu chưa đạt, đủ chỗ viết")
    cut["on"] = True
    rep = K.build("2026-12-21")
    check("max_tokens" in rep["body"]["ai_error"] and rep["summary"], "AI bị cắt: nói rõ lý do, vẫn có báo cáo số liệu")
H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
check(c.get("/api/admin/mai/exam").status_code in (401, 403) and c.get("/api/admin/mai/exam", headers=H).json["total"] == 200, "API điểm bộ đề chỉ cho quản trị")
print(f"OK {ok} kiểm tra")
