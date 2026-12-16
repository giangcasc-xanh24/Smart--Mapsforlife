"""Bộ não Mai: nhiều engine AI (Anthropic, Gemini, Groq) tự chuyển khi lỗi + kho hỏi–đáp dùng lại câu cùng nghĩa."""
import io, json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_SB"] = "1"
os.environ["XANH24_MAI"] = "1"
os.environ["XANH24_AI_USAGE"] = "1"
os.environ["XANH24_QA_CACHE"] = "1"
os.environ["GO_MAIL_MODE"] = "outbox"
os.environ["ANTHROPIC_API_KEY"] = "test-key"
for k in ("MAI_CHAT_MODEL", "MAI_AI_MODEL", "ANTHROPIC_ADMIN_KEY", "GEMINI_API_KEY", "GOOGLE_AI_KEY", "GROQ_API_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M
import mai_general as MG
import ai_usage as U
import ai_provider as P
import mai_qa as QA
import urllib.request, urllib.error

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}


class FakeResp:
    def __init__(self, data): self.data = data
    def read(self): return json.dumps(self.data).encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False


def http_err(req, code, msg):
    return urllib.error.HTTPError(req.full_url, code, "err", {}, io.BytesIO(json.dumps({"error": {"message": msg}}).encode()))


sent = []
mode = {"anthropic": "ok", "gemini": "ok", "groq": "ok", "embed": {}}
REPLY = {"text": json.dumps({"kind": "general", "intent": "hỏi phong tục", "text": "Tết Nguyên Đán là dịp sum họp gia đình, anh/chị nhé."}, ensure_ascii=False)}


def fake(req, timeout=0):
    url = req.full_url
    body = json.loads(req.data.decode())
    hdr = {k.lower(): v for k, v in req.header_items()}
    sent.append((url, body, hdr))
    if ":embedContent" in url:
        t = body["content"]["parts"][0]["text"]
        v = mode["embed"].get(t)
        if v is None:
            raise http_err(req, 500, "no vector")
        return FakeResp({"embedding": {"values": v}})
    if "anthropic.com" in url:
        if mode["anthropic"] == "credit":
            raise http_err(req, 400, "Your credit balance is too low to access the Anthropic API.")
        if mode["anthropic"] == "down":
            raise http_err(req, 529, "overloaded")
        return FakeResp({"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": REPLY["text"]}],
                         "usage": {"input_tokens": 3000, "output_tokens": 120}})
    eng = "gemini" if "googleapis" in url else "groq"
    if mode[eng] == "down":
        raise http_err(req, 503, "unavailable")
    if mode[eng] == "noreason" and "reasoning_effort" in body:
        raise http_err(req, 400, "Unknown parameter: reasoning_effort")
    return FakeResp({"model": body["model"], "choices": [{"message": {"content": REPLY["text"]}, "finish_reason": "stop"}],
                     "usage": {"prompt_tokens": 2000, "completion_tokens": 100, "prompt_tokens_details": {"cached_tokens": 500}}})


urllib.request.urlopen = fake

# ------------------------------------------------------------------ giá + chọn engine
check(P.engine_of("gemini/gemini-3.5-flash-lite") == "gemini" and P.engine_of("groq/openai/gpt-oss-120b") == "groq"
      and P.engine_of("claude-haiku-5-5") == "anthropic", "nhận engine theo tiền tố model")
check(P.api_model("groq/openai/gpt-oss-120b") == "openai/gpt-oss-120b", "bỏ tiền tố engine khi gửi lên")
check(abs(U.cost("gemini/gemini-3.5-flash-lite", {"input_tokens": 1_000_000, "output_tokens": 1_000_000}) - 2.80) < 1e-9, "giá Gemini 3.5 Flash-Lite")
check(abs(U.cost("groq/openai/gpt-oss-120b", {"input_tokens": 1_000_000}) - 0.15) < 1e-9, "giá GPT-OSS 120B trên Groq")
check("gemini/gemini-3.5-flash-lite" in dict(U.MODELS) and "chat_hard" in U.MODEL_KEYS, "chọn được Gemini/Groq + model riêng cho câu khó")
check(P.is_hard("So sánh hai quán phở") and P.is_hard("x", [{}, {}]) and not P.is_hard("Nhà vệ sinh ở đâu?"), "nhận ra câu khó")

# ------------------------------------------------------------------ chỉ có Anthropic: như cũ
j = M._claude({"_feature": "mai_web", "model": "claude-haiku-5-5", "max_tokens": 100, "system": "Trả lời JSON", "messages": [{"role": "user", "content": "x"}]})
check(j["model"] == "claude-haiku-5-5" and "anthropic.com" in sent[-1][0] and "_feature" not in sent[-1][1], "chỉ có khoá Anthropic → gọi Claude như cũ")
mode["anthropic"] = "credit"
try:
    M._claude({"_feature": "mai_web", "model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "x"}]}); check(False, "phải lỗi")
except M.AIError as e:
    check("hết tiền" in str(e), "chưa có engine dự phòng → vẫn báo hết tiền như cũ")

# ------------------------------------------------------------------ thêm Gemini + Groq → tự chuyển
os.environ["GEMINI_API_KEY"] = "g-key"
os.environ["GROQ_API_KEY"] = "q-key"
sent.clear()
j = M._claude({"_feature": "mai_web", "model": "claude-haiku-5-5", "max_tokens": 300,
               "system": [{"type": "text", "text": "Bạn là Mai. Trả lời CHỈ một đối tượng JSON"}, {"type": "text", "text": "DỮ LIỆU: abc", "cache_control": {"type": "ephemeral"}}],
               "output_config": {"effort": "low"}, "messages": [{"role": "user", "content": "chào"}]})
check(j["model"] == "gemini/gemini-3.5-flash-lite" and j["_fallback_from"] == "claude-haiku-5-5", "Anthropic hết tiền → tự chuyển sang Gemini")
g = sent[-1]
check("generativelanguage.googleapis.com/v1beta/openai/chat/completions" in g[0] and g[2]["authorization"] == "Bearer g-key", "Gemini qua API tương thích OpenAI, khoá Bearer")
check(g[1]["model"] == "gemini-3.5-flash-lite" and g[1]["messages"][0]["role"] == "system" and "DỮ LIỆU: abc" in g[1]["messages"][0]["content"]
      and g[1]["response_format"] == {"type": "json_object"} and "output_config" not in g[1], "đổi định dạng: system gộp, yêu cầu JSON, bỏ tham số riêng của Claude")
check(j["content"][0]["text"] == REPLY["text"] and j["usage"]["input_tokens"] == 1500 and j["usage"]["cache_read_input_tokens"] == 500,
      "trả lời về đúng định dạng Claude (chỗ gọi cũ không phải sửa)")
rows = db.q("SELECT feature, model, ok, note FROM ai_usage ORDER BY id DESC LIMIT 2")
check(rows[0]["model"] == "gemini/gemini-3.5-flash-lite" and rows[0]["ok"] == 1 and "dự phòng" in rows[0]["note"]
      and rows[1]["ok"] == 0 and "gemini" in rows[1]["note"], "ghi cả lần lỗi và lần dự phòng vào chi phí AI")
check(c.get("/api/admin/ai/usage", headers=H).json["credit"].get("since"), "vẫn hiện cảnh báo Anthropic hết tiền")
mode["gemini"] = "down"
j = M._claude({"_feature": "mai_kiosk", "model": "claude-haiku-5-5", "max_tokens": 100, "messages": [{"role": "user", "content": "x"}]})
check(j["model"] == "groq/openai/gpt-oss-120b" and "api.groq.com" in sent[-1][0], "Gemini cũng lỗi → sang Groq")
mode["groq"] = "down"
try:
    M._claude({"_feature": "mai_kiosk", "model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "x"}]}); check(False, "phải lỗi")
except M.AIError as e:
    check("Groq" in str(e), "mọi engine đều lỗi → báo lỗi cuối")
mode.update(anthropic="ok", gemini="noreason", groq="ok")
j = M._claude({"_feature": "mai_web", "model": "gemini/gemini-3.8-flash", "max_tokens": 50, "messages": [{"role": "user", "content": "x"}]})
check(j["model"] == "gemini/gemini-3.8-flash" and "reasoning_effort" not in sent[-1][1], "model không nhận reasoning_effort → tự thử lại không có nó")
mode["gemini"] = "ok"
# việc cần Claude (tìm web) không chuyển sang engine khác
mode["anthropic"] = "down"
n = len(sent)
try:
    M._claude({"_feature": "mai_shop", "model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "x"}],
               "tools": [{"type": "web_search_20260318", "name": "web_search"}]}); check(False, "phải lỗi")
except M.AIError:
    check(all("anthropic.com" in s[0] for s in sent[n:]), "việc cần tìm web chỉ chạy trên Claude")
mode["anthropic"] = "ok"
# thứ tự dự phòng chọn trong /admin
r = c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 0, "fallback": ["groq/openai/gpt-oss-20b", "khong-co", "groq/openai/gpt-oss-20b"],
                                                    "models": {"chat": "gemini/gemini-3.1-flash-lite", "chat_hard": "claude-sonnet-5-5"}})
check(r.json["fallback"] == ["groq/openai/gpt-oss-20b"], "lưu thứ tự dự phòng (bỏ model lạ, trùng)")
check(M._chat_model() == "gemini/gemini-3.1-flash-lite" and M._chat_model(True) == "claude-sonnet-5-5", "câu thường dùng model rẻ, câu khó dùng model mạnh")
mode["gemini"] = "down"
j = M._claude({"_feature": "mai_web", "model": M._chat_model(), "max_tokens": 50, "messages": [{"role": "user", "content": "x"}]})
check(j["model"] == "groq/openai/gpt-oss-20b", "dự phòng theo thứ tự đã chọn")
mode["gemini"] = "ok"
d = c.get("/api/admin/ai/usage", headers=H).json
check({e["id"]: e["ready"] for e in d["engines"]} == {"anthropic": True, "gemini": True, "groq": True} and "GEMINI_API_KEY" in json.dumps(d["engines"])
      and "g-key" not in json.dumps(d), "trang Chi phí AI: engine nào có khoá (không lộ khoá)")
c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 0, "fallback": [], "models": {"chat": "claude-haiku-5-5"}})

# ------------------------------------------------------------------ kho hỏi–đáp: chặn dữ liệu sống
for qq in ["Thời tiết hôm nay thế nào?", "Cuối tuần này có sự kiện gì?", "Tối nay rạp nào chiếu phim hay?", "Giá vé bao nhiêu?",
           "Ví của mình còn bao nhiêu Xu?", "Mua giày ở đâu?", "Đăng quảng cáo thế nào?"]:
    check(QA.is_live(qq), f"không lưu / dùng lại: {qq}")
for qq in ["Tết Nguyên Đán là gì?", "Vì sao gọi là phở?", "Nhà vệ sinh ở tầng mấy?", "Gia đình đi chơi đâu?"]:
    check(not QA.is_live(qq), f"được lưu: {qq}")
check(QA.storable({"kind": "general", "text": "abc"}) and not QA.storable({"kind": "answer", "text": "abc", "links": [{"kind": "event"}]})
      and not QA.storable({"kind": "answer", "text": "abc", "go_ad": {"goal": "x"}}) and not QA.storable({"kind": "unknown", "text": "x"}),
      "chỉ lưu câu trả lời tĩnh (không thẻ sự kiện, quảng cáo, không 'chưa có dữ liệu')")
p = {"call": "anh Giang", "pronoun": "anh", "name": "Giang", "full_name": "Nguyễn Giang", "gender": "male", "age": None}
check(QA.depersonalize("Anh Giang ơi, Tết là dịp sum họp. Anh nên về quê, tiếng Anh gọi là Lunar New Year.", p)
      == "Anh/chị ơi, Tết là dịp sum họp. Anh/chị nên về quê, tiếng Anh gọi là Lunar New Year.", "bỏ cách gọi riêng, giữ 'tiếng Anh'")
check(QA.depersonalize("Giang thử phở nhé", p) is None, "còn tên riêng → không lưu")

# ------------------------------------------------------------------ Mai web: hỏi → lưu → câu cùng nghĩa trả lời ngay
os.environ.pop("GEMINI_API_KEY")  # chưa có Gemini: khớp gần trùng chữ
sent.clear()
REPLY["text"] = json.dumps({"kind": "general", "intent": "hỏi về Tết", "text": "Anh Giang ơi, Tết Nguyên Đán là dịp sum họp gia đình ạ."}, ensure_ascii=False)
res = MG.think("Tết Nguyên Đán là gì?", "vi", None, p)
check(res["kind"] == "general" and len(sent) == 1, "lần đầu gọi AI")
row = db.q("SELECT * FROM mai_qa_cache", one=True)
check(row and row["scope"] == "_chung" and "Anh/chị ơi" in row["answer"] and "Giang" not in row["answer"] and row["topic"] == "general"
      and row["expires_at"] - row["created_at"] == 30 * 86400 and row["usd"] > 0, "lưu câu trả lời dạng chung, hạn 30 ngày, nhớ chi phí gốc")
MG._cache.clear()
res = MG.think("tết nguyên đán là gì vậy", "vi", None, {"call": "chị Lan", "pronoun": "chị", "name": "Lan", "full_name": "Lan", "gender": "female", "age": None})
check(res.get("cached") and res["qa"]["how"] in ("exact", "lex") and len(sent) == 1, "câu gần giống → trả lời ngay, không gọi AI")
import x24_guest
out = x24_guest._ask_general("Tết Nguyên Đán là gì?", "vi", None, None, None)
check("Giang" not in out["text"], "khách khác không thấy tên người hỏi trước")
check(not MG.think("Tết Trung Thu là gì?", "vi").get("cached") and len(sent) == 2, "câu khác nghĩa → hỏi AI")
n = len(sent)
MG.think("Tết Nguyên Đán là gì?", "vi", [{"q": "chào", "a": "chào anh"}])
check(len(sent) == n + 1, "có lịch sử trò chuyện → không dùng kho")
st = c.get("/api/admin/ai/usage", headers=H).json["qa"]
check(st["enabled"] and st["month"]["hits"] >= 2 and st["month"]["saved"] > 0 and st["month"]["rate"] > 0 and not st["embed"],
      "trang Chi phí AI: số lượt dùng lại, tỉ lệ, tiền tiết kiệm")

# ------------------------------------------------------------------ theo nghĩa (Gemini Embedding)
os.environ["GEMINI_API_KEY"] = "g-key"
vec = lambda *xs: list(xs) + [0.0] * (768 - len(xs))
mode["embed"].update({"Hồ Gươm có từ khi nào?": vec(1, 0.1), "Hồ Hoàn Kiếm có lịch sử bao lâu rồi?": vec(1, 0.12),
                      "Cầu Thê Húc màu gì?": vec(0, 1)})
REPLY["text"] = json.dumps({"kind": "general", "intent": "lịch sử hồ", "text": "Hồ Gươm gắn với truyền thuyết vua Lê trả gươm."}, ensure_ascii=False)
MG.think("Hồ Gươm có từ khi nào?", "vi")
row = db.q("SELECT emb FROM mai_qa_cache WHERE question=?", ("Hồ Gươm có từ khi nào?",), one=True)
check(row and len(row["emb"]) > 100, "lưu vector nghĩa (8 bit)")
n = len([s for s in sent if "chat/completions" in s[0] or "anthropic" in s[0]])
res = MG.think("Hồ Hoàn Kiếm có lịch sử bao lâu rồi?", "vi")
check(res.get("cached") and res["qa"]["how"] == "embed" and res["qa"]["sim"] >= 0.93
      and len([s for s in sent if "chat/completions" in s[0] or "anthropic" in s[0]]) == n, "khác chữ nhưng cùng nghĩa → dùng lại (theo vector)")
check(not MG.think("Cầu Thê Húc màu gì?", "vi").get("cached"), "khác nghĩa → hỏi AI")
check(db.q("SELECT COUNT(*) AS n FROM ai_usage WHERE feature='mai_embed'", one=True)["n"] >= 3, "ghi chi phí tính vector")

# ------------------------------------------------------------------ kiosk: theo toà nhà, số tầng phải khớp, kiến thức đổi → xoá
REPLY["text"] = json.dumps({"kind": "answer", "intent": "tìm nhà vệ sinh", "text": "Nhà vệ sinh ở cuối hành lang tầng 5 ạ.", "units": []}, ensure_ascii=False)
M._chat_cache.clear()
r1 = M.think("ocean-park", "Nhà vệ sinh tầng 5 ở đâu?")
r2 = M.think("ocean-park", "nhà vệ sinh tầng 5 ở đâu")
check(not r1.get("cached") and r2.get("cached"), "kiosk dùng lại câu đã trả lời")
check(not M.think("ocean-park", "Nhà vệ sinh tầng 6 ở đâu?").get("cached"), "khác số tầng → không dùng lại")
row = db.q("SELECT scope, topic FROM mai_qa_cache WHERE question=?", ("Nhà vệ sinh tầng 5 ở đâu?",), one=True)
check(row["scope"] == "ocean-park" and row["topic"] == "building", "kho riêng của toà nhà, hạn 7 ngày")
out, code = M.ask_core("ocean-park", "Nhà vệ sinh tầng 5 ở đâu?")
check(code == 200 and out["text"].startswith("Nhà vệ sinh") and not db.q("SELECT id FROM sb_mai_questions WHERE question=? AND kind='ai' AND hits>1",
      ("Nhà vệ sinh tầng 5 ở đâu?",)), "câu dùng lại không ghi thêm vào 'Mai đã tự trả lời'")
M.save_answer("ocean-park", ["Giờ mở cửa"], ["gio mo cua"], "8h–22h", actor="admin")
check(not db.q("SELECT id FROM mai_qa_cache WHERE scope='ocean-park'") and db.q("SELECT id FROM mai_qa_cache WHERE scope='_chung'"),
      "admin duyệt kiến thức mới của toà nhà → xoá kho của toà nhà đó")

# ------------------------------------------------------------------ quản trị
r = c.get("/api/admin/ai/qa", headers=H).json
check(r["enabled"] and r["total"] >= 2 and r["items"][0]["question"] and r["embed"], "admin xem câu đã lưu")
qid = r["items"][0]["id"]
check(c.delete(f"/api/admin/ai/qa/{qid}", headers=H).json["ok"] and not db.q("SELECT id FROM mai_qa_cache WHERE id=?", (qid,)), "admin xoá một câu")
c.put("/api/admin/ai/budget", headers=H, json={"monthly_usd": 0, "qa_cache": False, "qa_sim": 2})
b = U.budget()
check(b["qa_cache"] is False and b["qa_sim"] == 0.99 and not QA.on(), "tắt kho hỏi–đáp, ngưỡng bị kẹp ≤ 0.99")
check(QA.lookup("_chung", "Hồ Gươm có từ khi nào?") is None, "đã tắt → không dùng lại")
check(c.delete("/api/admin/ai/qa", headers=H).json["ok"] and not db.q("SELECT id FROM mai_qa_cache"), "xoá hết")
from auth import hash_password
db.ex("INSERT INTO users(username,password_hash,role,full_name,active,created_at) VALUES(?,?,?,?,1,?)", ("s1y", hash_password("Pw@2026xyz"), "S1", "s1y", int(time.time())))
H1 = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "s1y", "password": "Pw@2026xyz"}).json["token"]}
check(c.get("/api/admin/ai/qa", headers=H1).status_code == 403, "chỉ admin quản lý người dùng xem kho hỏi–đáp")

print(f"OK {ok} kiểm tra")
