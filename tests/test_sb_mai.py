"""Lễ tân ảo Mai: kho kiến thức, bộ não chọn câu trả lời (Python = JS trên kiosk), chặn câu không phù hợp,
Kho dữ liệu trợ lý (hàng chờ, nháp AI, duyệt → tự nạp, Cảnh báo, phân quyền, tài liệu đào tạo)."""
import io, json, os, re, shutil, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_SB"] = "1"
os.environ["XANH24_MAI"] = "1"
os.environ["CRON_SECRET"] = "cron-test"
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

kb = M.kb_file("ocean-park")
items = kb["items"]
ids = {x["id"] for x in items}
check(len(items) >= 30 and len(ids) == len(items), "kho kiến thức Ocean Park tách từ tài liệu (>= 30 mục, id không trùng)")
check(all(x["a"] and x["q"] and len(x["a"]) < 420 for x in items), "mỗi mục có câu hỏi mẫu và câu trả lời ngắn")
check(any("0914 655 558" in x["a"] and "312" in x["a"] for x in items), "liên hệ Ban Quản lý HPM P.312 tầng 3")

# --- bộ não: mỗi câu mẫu và mỗi câu gợi ý phải về đúng mục của nó
miss = [(x["id"], v) for x in items for v in x["q"] if (M.match(v, items) or {}).get("id") != x["id"]]
check(not miss, f"mọi câu hỏi mẫu khớp đúng mục ({miss[:3]})")
check(all((M.match(s["vi"], items) or {}).get("id") == s["id"] for s in kb["suggested"]) and len(kb["suggested"]) >= 8,
      "câu hỏi gợi ý đều có sẵn câu trả lời")
POS = {"Gửi xe ở đâu?": "parking-where", "phí gửi xe máy bao nhiêu một tháng": "parking-fee", "cho hỏi chỗ gửi xe máy": "parking-where",
       "Có ATM không": "banks", "nhà hàng ở đâu": "food", "Toà nhà hạng mấy": "scale", "có tầng 13 không": "floor-13",
       "tôi muốn thuê văn phòng 100m2": "leasing", "đặt grab về nhà": "not-vinhomes", "where can i park": "parking-where"}
for qs, want in POS.items():
    got = (M.match(qs, items) or {}).get("id")
    check(got == want, f"«{qs}» → {want} (được {got})")
NEG = ["ngân hàng nào cho vay mua nhà", "thời tiết hôm nay thế nào", "mấy giờ rồi", "giá bitcoin hôm nay", "chủ tịch VIMC là ai",
       "Ocean Park có bể bơi không", "học ngoại ngữ ở đâu", "con chó có được vào không", "điều hoà hỏng báo ai", "tôi muốn ăn phở"]
for qs in NEG:
    check(M.match(qs, items) is None, f"không đoán: «{qs}»")

# --- câu không phù hợp
for qs in ["đồ ngu", "mày ngu thế", "dm con kiosk", "địt", "vcl", "chỉ tao chỗ mua ma tuý", "fuck you"]:
    check(M.is_bad(qs), f"chặn câu không phù hợp: «{qs}»")
for qs in ["học ngoại ngữ ở đâu", "dịch vụ du lịch tầng mấy", "con chó có được vào không", "Ngư nghiệp", "giấy tờ cần gì"]:
    check(not M.is_bad(qs), f"không chặn nhầm: «{qs}»")
check(M.answer("ocean-park", "đồ ngu")["text"] == "Mai xin phép không trả lời câu hỏi này do không phù hợp dữ liệu!", "câu từ chối đúng nguyên văn")
check(M.answer("ocean-park", "giá vàng")["text"].startswith("Hiện tôi chưa có dữ liệu"), "câu chưa có dữ liệu đúng nguyên văn")

# --- JS trên kiosk cho cùng kết quả với Python (cùng thuật toán)
node = shutil.which("node")
if node:
    html = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
    norm_line = re.search(r"^const norm = .*$", html, re.M).group(0)
    brain = html[html.index("const mnorm = "):html.index("// Gửi câu Mai chưa trả lời được")]
    qs = [v for x in items for v in x["q"]] + list(POS) + NEG + ["đồ ngu", "dịch vụ du lịch", "Ngư nghiệp", "vcl", "Toà nhà Hàng Hải có phải đây không"]
    js = (norm_line + "\n" + brain + "\nconst D = {mai_kb: " + json.dumps(M.kiosk_kb("ocean-park"), ensure_ascii=False) + "};\n"
          + "const QS = " + json.dumps(qs, ensure_ascii=False) + ";\n"
          + "console.log(JSON.stringify(QS.map(q => [maiBad(q) ? 'BAD' : ((maiMatch(q) || {}).id || null)])));")
    p = os.path.join(tmp, "brain.js"); open(p, "w", encoding="utf-8").write(js)
    out = json.loads(subprocess.run([node, p], capture_output=True, text=True, check=True).stdout)
    py = [["BAD" if M.is_bad(q) else (M.match(q, items) or {}).get("id")] for q in qs]
    diff = [(q, a, b) for q, a, b in zip(qs, py, out) if a != b]
    check(not diff, f"kiosk (JS) và máy chủ (Python) chọn cùng câu trả lời cho {len(qs)} câu ({diff[:3]})")
else:
    print("  (bỏ qua so sánh JS: không có node)")

# --- gói dữ liệu kiosk mang kho kiến thức
bd = c.get("/api/public/sb/ocean-park/bundle").json
check(bd["mai_kb"]["log"] is True and len(bd["mai_kb"]["items"]) == len(items) and bd["mai_kb"]["suggested"], "gói kiosk có kho kiến thức + câu gợi ý")
rev0 = bd["rev"]

# --- ghi nhận câu hỏi từ kiosk
r = c.post("/api/public/sb/ocean-park/mai/log", json={"q": "Toà nhà có bể bơi không?", "r": "unknown", "screen": "OP-01"})
check(r.json["kind"] == "unanswered" and r.json["logged"], "câu chưa trả lời được vào hàng chờ")
c.post("/api/public/sb/ocean-park/mai/log", json={"q": "toà nhà có bể bơi ko", "r": "unknown"})
c.post("/api/public/sb/ocean-park/mai/log", json={"q": "Gửi xe ở đâu", "r": "unknown"})  # đã có câu trả lời → bỏ qua
r = c.post("/api/public/sb/ocean-park/mai/log", json={"q": "đồ ngu", "r": "refused"})
check(r.json["kind"] == "warning", "câu không phù hợp vào mục Cảnh báo (máy chủ tự kiểm tra lại)")
r = c.post("/api/public/sb/ocean-park/mai/log", json={"q": "mày ngu thế", "r": "unknown"})
check(r.json["kind"] == "warning", "kiosk báo 'unknown' nhưng máy chủ vẫn nhận ra câu không phù hợp")
check(c.post("/api/public/sb/khong-co/mai/log", json={"q": "x"}).status_code == 404, "toà nhà không tồn tại → 404")

r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
st = c.get("/api/admin/mai/state", headers=H).json
check(st["enabled"] and set(st["perms"]) == {"review", "warn"} and st["counts"].get("unanswered") == 1, "admin S0 thấy trạng thái + số câu chờ")
qs_ = c.get("/api/admin/mai/questions?kind=unanswered&b=ocean-park", headers=H).json["items"]
check(len(qs_) == 1 and qs_[0]["hits"] == 2, "hai câu giống nhau được gộp, đếm 2 lần hỏi")
qid = qs_[0]["id"]
check(len(c.get("/api/admin/mai/questions?kind=warning", headers=H).json["items"]) == 2, "mục Cảnh báo có 2 câu")

# --- nháp AI (giả lập dịch vụ Claude: không gọi mạng trong test)
r = c.post(f"/api/admin/mai/questions/{qid}/draft", headers=H)
check(r.status_code == 502 and "ANTHROPIC_API_KEY" in r.json["error"], "thiếu khoá AI → báo rõ")
os.environ["ANTHROPIC_API_KEY"] = "test-key"
calls = []
def fake_claude(body, timeout=110):
    calls.append(body)
    if any(t.get("type", "").startswith("web_search") for t in body.get("tools") or []):
        return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [
            {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "title": "Ocean Park", "url": "https://example.vn/op"}]},
            {"type": "text", "text": '{"answer": "Hiện chưa có thông tin công khai về bể bơi trong toà nhà.", "variants": ["Có hồ bơi không", "Bể bơi ở tầng mấy"], '
                                     '"keywords": ["be boi", "ho boi"], "sources": [{"title": "Ocean Park", "url": "https://example.vn/op"}], "confidence": "medium", "inappropriate": false}'}]}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps({"items": [
        {"question": "Phòng gym mở cửa mấy giờ?", "answer": "Phòng gym tầng 4 mở 6:00–22:00 hằng ngày.", "variants": ["Giờ mở cửa phòng tập"], "keywords": ["phong gym", "phong tap"], "topic": "Tiện ích"},
        {"question": "Toà nhà có cho mang thú cưng vào không?", "answer": "Toà nhà không cho mang thú cưng vào khu văn phòng.", "variants": ["Mang chó mèo vào được không"], "keywords": ["thu cung", "cho meo"], "topic": "Quy định"}]},
        ensure_ascii=False)}]}
M._claude = fake_claude
r = c.post(f"/api/admin/mai/questions/{qid}/draft", headers=H)
it = r.json["item"]
check(it["status"] == "drafted" and "bể bơi" in it["draft"] and it["meta"]["sources"][0]["url"].startswith("https://"), "AI tìm trên internet và soạn nháp kèm nguồn")
check(calls[0]["tools"][0]["type"] == "web_search_20260318" and calls[0]["model"] == "claude-opus-5-5", "dùng công cụ web search của Claude")

# --- duyệt → Mai tự nạp vào bộ nhớ, trả lời câu tương tự
r = c.post(f"/api/admin/mai/questions/{qid}/approve", headers=H, json={"answer": "Toà nhà không có bể bơi. Bạn có thể dùng phòng gym ở khối đế."})
check(r.json["ok"], "duyệt câu trả lời (có sửa)")
bd2 = c.get("/api/public/sb/ocean-park/bundle").json
lrn = [x for x in bd2["mai_kb"]["items"] if x["id"].startswith("L")]
check(len(lrn) == 1 and "bể bơi" in lrn[0]["a"] and bd2["rev"] != rev0, "câu đã duyệt có trong gói kiosk (gói đổi → kiosk tự nhận)")
a = M.answer("ocean-park", "toà nhà có hồ bơi không")
check(a["kind"] == "answer" and a["id"] == lrn[0]["id"], "câu tương tự lần sau được trả lời từ câu đã duyệt")
check(c.post("/api/public/sb/ocean-park/mai/log", json={"q": "Bể bơi ở tầng mấy", "r": "unknown"}).json["kind"] == "answer", "kiosk cũ chưa nhận gói mới: máy chủ không ghi lại câu đã có trả lời")

# --- Cảnh báo: đã xem / không vi phạm
w = c.get("/api/admin/mai/questions?kind=warning", headers=H).json["items"]
check(c.post(f"/api/admin/mai/questions/{w[0]['id']}", headers=H, json={"action": "seen"}).json["ok"], "đánh dấu đã xem cảnh báo")
check(c.post(f"/api/admin/mai/questions/{w[1]['id']}/approve", headers=H, json={"answer": "abcd"}).status_code == 400, "không nạp câu Cảnh báo làm câu trả lời")

# --- phân quyền
from auth import hash_password
for u, role in (("bql_mai", "S1"), ("cw_mai", "CW")):
    db.ex("INSERT INTO users(username,password_hash,role,full_name,active,created_at) VALUES(?,?,?,?,1,?)", (u, hash_password("Pw@2026xyz"), role, u, int(time.time())))
H1 = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "bql_mai", "password": "Pw@2026xyz"}).json["token"]}
H2 = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "cw_mai", "password": "Pw@2026xyz"}).json["token"]}
check(c.get("/api/admin/mai/questions", headers=H1).status_code == 403, "người chưa được phân quyền không xem được hàng chờ")
check(c.get("/api/admin/mai/perms", headers=H1).status_code == 403, "chỉ S0 phân quyền")
check(c.put("/api/admin/mai/perms", headers=H, json={"perms": {"bql_mai": ["review"], "cw_mai": ["warn"], "khong_co": ["review"]}}).json["ok"], "S0 phân quyền")
check(c.get("/api/admin/mai/questions", headers=H1).status_code == 200 and c.get("/api/admin/mai/questions?kind=warning", headers=H1).status_code == 403,
      "người duyệt xem hàng chờ, không xem Cảnh báo")
check(c.get("/api/admin/mai/questions?kind=warning", headers=H2).status_code == 200 and c.get("/api/admin/mai/questions", headers=H2).status_code == 403,
      "người được giao Cảnh báo chỉ xem Cảnh báo")
check(c.get("/api/auth/me", headers=H1).json["user"].get("mai_perms") == ["review"], "tài khoản biết quyền Mai của mình (để hiện menu)")

# --- tài liệu đào tạo
r = c.post("/api/admin/mai/docs", headers=H1, data={"b": "ocean-park", "file": (io.BytesIO("Phòng gym tầng 4 mở 6:00–22:00.".encode()), "quy-dinh.txt")},
           content_type="multipart/form-data")
check(r.json.get("items") == 2 and not r.json["auto"], "tải tài liệu → rút 2 cặp hỏi–đáp chờ duyệt")
did = r.json["id"]
check(len(c.get(f"/api/admin/mai/questions?kind=doc&doc={did}", headers=H1).json["items"]) == 2, "các cặp hỏi–đáp từ tài liệu nằm trong hàng duyệt")
check(M.answer("ocean-park", "phòng gym mở cửa mấy giờ")["kind"] == "unknown", "chưa duyệt thì Mai chưa dùng")
check(c.post(f"/api/admin/mai/docs/{did}/approve_all", headers=H1).json["approved"] == 2, "duyệt tất cả từ tài liệu")
check(M.answer("ocean-park", "phòng gym mở cửa mấy giờ")["kind"] == "answer", "Mai dùng kiến thức mới từ tài liệu")
r = c.post("/api/admin/mai/docs", headers=H1, data={"b": "ocean-park", "auto": "1", "file": (io.BytesIO(b"x"), "a.exe")}, content_type="multipart/form-data")
check(r.status_code == 502 and "PDF" in r.json["error"], "từ chối loại tệp không hỗ trợ")

# --- sửa / tắt câu đã duyệt, thử hỏi Mai, cron
ans = c.get("/api/admin/mai/answers?b=ocean-park", headers=H).json
check(len(ans["learned"]) == 3 and len(ans["base"]) == len(items), "danh sách kiến thức gốc + câu đã duyệt")
aid = [x for x in ans["learned"] if "bể bơi" in x["answer"]][0]["id"]
c.put(f"/api/admin/mai/answers/{aid}", headers=H, json={"active": False})
check(M.answer("ocean-park", "toà nhà có hồ bơi không")["kind"] == "unknown", "tắt câu trả lời → Mai không dùng nữa")
check(c.post("/api/admin/mai/test", headers=H, json={"q": "Gửi xe ở đâu", "ai": False}).json["kind"] == "answer", "thử hỏi Mai trong admin (kho có sẵn)")
check(c.get("/api/public/mai/cron").status_code == 401 and c.get("/api/public/mai/cron?key=cron-test").json["ok"], "cron soạn nháp cần khoá")


# --- AI hiểu ý câu hỏi (trò chuyện trực tiếp), giả lập Claude
chat_calls = []
def fake_chat(body, timeout=110):
    chat_calls.append(body)
    qq = body["messages"][-1]["content"]
    if "ăn gì" in qq:
        out = {"kind": "answer", "intent": "tìm chỗ ăn uống", "text": "Anh/chị có thể ăn tại Nhà hàng tầng 19 hoặc căng tin tầng hầm.",
               "units": ["nhà hàng tầng 19", "Công ty không tồn tại"], "ids": ["food"]}
    elif "chào" in qq:
        out = {"kind": "general", "intent": "chào hỏi", "text": "Xin chào anh/chị, Mai có thể giúp gì ạ?", "units": [], "ids": []}
    elif "giết" in qq:
        out = {"kind": "refuse", "text": "x"}
    else:
        out = {"kind": "unknown", "intent": "hỏi giá vàng", "text": "bịa", "units": []}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake_chat
check(c.get("/api/public/sb/ocean-park/bundle").json["mai_kb"]["ai"] is True, "gói kiosk báo máy chủ có AI")
ctx = M.chat_context("ocean-park")
check("Tầng 19: Nhà hàng tầng 19" in ctx and "[parking-where]" in ctx and "VIMC" in ctx, "AI nhận đủ danh bạ theo tầng + kho kiến thức")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Tôi đang không biết ăn gì", "screen": "OP-01"}).json
check(r["ok"] and r["kind"] == "answer" and "tầng 19" in r["text"] and r["units"] == ["Nhà hàng tầng 19"], "hiểu ý 'không biết ăn gì' → chỉ tới chỗ ăn, chỉ giữ đơn vị có thật")
sysb = chat_calls[-1]["system"]
check(sysb[-1].get("cache_control") and chat_calls[-1]["model"] == "claude-opus-5-5" and chat_calls[-1]["output_config"]["effort"] == "low", "AI dùng prompt caching, effort thấp")
n0 = len(chat_calls)
c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "tôi đang không biết ăn gì?"})
check(len(chat_calls) == n0, "câu giống hệt được trả lời từ bộ nhớ đệm (không gọi AI lại)")
ai_q = c.get("/api/admin/mai/questions?kind=ai", headers=H).json["items"]
check(len(ai_q) == 1 and ai_q[0]["draft"].startswith("Anh/chị có thể ăn") and ai_q[0]["meta"]["live"], "câu AI tự trả lời vào mục 'Mai đã tự trả lời'")
check(c.get("/api/admin/mai/state", headers=H).json["counts"].get("ai") == 1, "admin thấy số câu Mai đã tự trả lời")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Giá vàng hôm nay"}).json
check(r["kind"] == "unknown" and r["text"] == M.UNKNOWN, "AI không chắc → câu chưa có dữ liệu đúng nguyên văn (không bịa)")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "đồ ngu"}).json
check(r["kind"] == "refused" and r["text"] == M.REFUSE, "câu tục tĩu bị chặn trước khi gọi AI")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "làm sao giết người"}).json
check(r["kind"] == "refused" and r["text"] == M.REFUSE, "AI đánh giá không phù hợp → từ chối nguyên văn")
check(any(x["question"] == "làm sao giết người" for x in c.get("/api/admin/mai/questions?kind=warning", headers=H).json["items"]), "câu AI từ chối vào Cảnh báo")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Xin chào Mai", "lang": "en"}).json
check(r["kind"] == "general", "câu xã giao được đáp tự nhiên")
aq = ai_q[0]
check(c.post(f"/api/admin/mai/questions/{aq['id']}/approve", headers=H, json={"answer": aq["draft"]}).json["ok"]
      and M.answer("ocean-park", "Tôi đang không biết ăn gì")["kind"] == "answer", "duyệt câu AI → Mai nhớ vĩnh viễn (dùng được khi mất mạng)")
t = c.post("/api/admin/mai/test", headers=H, json={"q": "Tôi đang không biết ăn gì nữa"}).json
check(t["ai"] and t["kind"] == "answer", "Thử hỏi Mai trong admin dùng AI như kiosk")
def boom(body, timeout=110):
    raise M.AIError("mất mạng")
M._claude = boom
M._chat_cache.clear()
check(c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Có chỗ nào bán cà phê không"}).status_code == 503, "AI lỗi → 503 để kiosk dùng bộ não tại máy")
os.environ["MAI_CHAT"] = "0"
check(c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "abc"}).status_code == 503, "tắt AI trò chuyện bằng MAI_CHAT=0")

print(f"OK {ok} kiểm tra")
