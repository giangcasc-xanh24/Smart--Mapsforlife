"""Hỏi Mai bằng giọng nói: dự phòng nhận dạng trên máy chủ (/api/public/mai/stt) + nút micro trên các trang chat Mai."""
import io, json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_AI_USAGE": "1"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "MAI_STT", "MAI_STT_MODEL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_voice as V
import ai_usage

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 4000  # đầu tệp webm giả
def post(**kw):
    data = {"audio": (io.BytesIO(kw.pop("audio", AUDIO)), "q.webm", "audio/webm;codecs=opus"), "lang": kw.pop("lang", "vi"), "sec": kw.pop("sec", "3.2")}
    return c.post("/api/public/mai/stt", data=data, content_type="multipart/form-data", headers={"X-Forwarded-For": kw.pop("ip", "1.2.3.4")})

# --- chưa có khoá: máy chủ báo không có dự phòng, trang ẩn nút (nếu trình duyệt cũng không nghe được)
r = c.get("/api/public/mai/stt")
check(r.status_code == 200 and r.json["server"] is False, "chưa có khoá Groq/OpenAI → server=false")
check(post().status_code == 503, "chưa có khoá → POST trả 503")

# --- có khoá Groq
os.environ["GROQ_API_KEY"] = "gsk_test"
check(c.get("/api/public/mai/stt").json["server"] is True, "có GROQ_API_KEY → server=true")
sent = []
class Resp:
    def __init__(self, body): self.body = body
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False
def fake_open(req, timeout=20):
    sent.append(req)
    return Resp(json.dumps({"text": "  Gửi xe   ở đâu? "}, ensure_ascii=False).encode())
real = V.transcribe
V.transcribe = lambda data, ctype, lang="vi", name=None, key=None: real(data, ctype, lang, name, key, opener=fake_open)

r = post()
check(r.status_code == 200 and r.json == {"ok": True, "text": "Gửi xe ở đâu?"}, "ghi âm → chữ (đã gọn khoảng trắng)")
req = sent[-1]
body = req.data
check(req.full_url == "https://api.groq.com/openai/v1/audio/transcriptions" and req.headers["Authorization"] == "Bearer gsk_test", "gọi đúng Groq với khoá")
check(b'name="model"\r\n\r\nwhisper-large-v3-turbo' in body and b'name="language"\r\n\r\nvi' in body, "gửi model whisper-large-v3-turbo, tiếng Việt")
check(b'filename="q.webm"' in body and b"Content-Type: audio/webm" in body and AUDIO in body, "gửi nguyên tệp âm thanh webm")
check("Ocean Park".encode() in body, "gửi gợi ý từ vựng (tên riêng)")

post(lang="en")
check(b'name="language"\r\n\r\nen' in sent[-1].data, "kiosk tiếng Anh → language=en")

# --- ghi chi phí (tính theo giây âm thanh, tối thiểu 10 giây với Groq)
rows = db.q("SELECT * FROM ai_usage WHERE feature='mai_voice' ORDER BY id")
check(len(rows) >= 2 and rows[0]["model"] == "whisper-large-v3-turbo", "mỗi lượt ghi vào bảng chi phí AI (mai_voice)")
check(abs(rows[0]["usd"] - 10 * 0.04 / 3600) < 1e-6, "chi phí ~0,00011 USD/lượt (tối thiểu 10 giây)")
check("mai_voice" in ai_usage.FEATURES, "trang chi phí có tên chức năng Hỏi Mai bằng giọng nói")

# --- chặn lạm dụng
check(post(audio=b"x" * 100).status_code == 400, "đoạn ghi quá ngắn → 400")
check(post(audio=b"x" * (V.MAX_BYTES + 10)).status_code == 413, "đoạn ghi quá lớn → 413")
codes = [post(ip="9.9.9.9").status_code for _ in range(14)]
check(codes[:12] == [200] * 12 and codes[-1] == 429, "quá 12 lượt/phút mỗi IP → 429")

# --- Whisper bịa câu khi chỉ có tiếng ồn → coi như không nghe thấy
check(V.clean("Hãy subscribe cho kênh Ghiền Mì Gõ để không bỏ lỡ") == "" and V.clean("Thang máy ở đâu") == "Thang máy ở đâu", "lọc câu bịa của Whisper")

# --- dịch vụ lỗi
def bad_open(req, timeout=20):
    import urllib.error
    raise urllib.error.HTTPError(req.full_url, 401, "bad key", {}, io.BytesIO(b'{"error":"invalid"}'))
V.transcribe = lambda data, ctype, lang="vi", name=None, key=None: real(data, ctype, lang, name, key, opener=bad_open)
r = post(ip="5.5.5.5")
check(r.status_code == 502 and "gõ" in r.json["error"], "dịch vụ lỗi → 502, lời nhắn tiếng Việt")

# --- OpenAI khi không có Groq; MAI_STT=0 tắt hẳn
os.environ.pop("GROQ_API_KEY"); os.environ["OPENAI_API_KEY"] = "sk-test"
check(V.provider()[0] == "openai", "không có Groq → dùng OpenAI")
os.environ["MAI_STT"] = "0"
check(c.get("/api/public/mai/stt").json["server"] is False, "MAI_STT=0 tắt dự phòng")
os.environ.pop("MAI_STT")

# --- hết ngân sách (dừng cứng) → không nhận
ai_usage.blocked = lambda: True
check(c.get("/api/public/mai/stt").json["server"] is False and post(ip="6.6.6.6").status_code == 503, "hết ngân sách AI → tạm dừng nghe")

# --- trang có nút micro
js = c.get("/js/mai-voice.js")
check(js.status_code == 200 and b"MaiVoice" in js.data, "/js/mai-voice.js phục vụ được")
g = open(os.path.join(ROOT, "web", "guest", "index.html"), encoding="utf-8").read()
k = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
check('src="/js/mai-voice.js"' in g and 'id="qM"' in g and "MaiVoice.attach" in g, "xanh24.com/guest có nút micro")
check('src="/js/mai-voice.js"' in k and 'id="askM"' in k and "MaiVoice.attach" in k and "MaiVoice.cancel" in k, "kiosk toà nhà có nút micro, hết phiên thì dừng nghe")

print(f"OK {ok} kiểm tra")
