"""Mai đọc câu trả lời: /api/public/mai/tts (giọng nữ miền Bắc trên máy chủ, lưu đệm, ghi chi phí) + nút loa trên trang."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_AI_USAGE": "1"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "GOOGLE_TTS_KEY", "MAI_TTS",
          "MAI_TTS_VOICE", "MAI_TTS_RATE", "FPT_TTS_KEY", "MAI_TTS_SPEED"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_tts as T
import ai_usage

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def post(text, lang="vi", ip="1.2.3.4"):
    return c.post("/api/public/mai/tts", json={"text": text, "lang": lang}, headers={"X-Forwarded-For": ip})

# --- chưa có khoá → trang dùng giọng miễn phí
check(c.get("/api/public/mai/tts").json["server"] is False and post("Xin chào").status_code == 503, "chưa có khoá → server=false, POST 503")

# --- làm sạch chữ trước khi đọc
s = T.speakable("**Gửi xe** ở tầng hầm B1 🚗\n- Mở cửa 7:00\nXem https://xanh24.com/sb nhé. Gọi 0243 123 4567")
check("**" not in s and "🚗" not in s and "http" not in s and "- Mở" not in s, "bỏ markdown, emoji, link, gạch đầu dòng")
check("Gửi xe ở tầng hầm B1. Mở cửa 7:00" in s and "0243 123 4567" in s, "xuống dòng thành ngắt câu, giữ số điện thoại theo cụm")
check(T.speakable("Chào mừng đến Xanh24") == "Chào mừng đến Xanh hai tư", "đọc tên Xanh24 cho đúng")
check(len(T.speakable("a " * 2000)) <= T.MAX_CHARS, "cắt câu quá dài")

# --- Azure HoaiMy
os.environ["AZURE_SPEECH_KEY"] = "az-test"
cfg = c.get("/api/public/mai/tts").json
check(cfg["server"] is True and cfg["voice"] == "vi-VN-HoaiMyNeural", "có AZURE_SPEECH_KEY → giọng vi-VN-HoaiMyNeural")
sent = []
MP3 = b"ID3" + b"\x00" * 600
class Resp:
    def __init__(self, b): self.b = b
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False
import urllib.request
def fake_open(req, timeout=20):
    sent.append(req)
    if "googleapis" in req.full_url:
        import base64
        return Resp(json.dumps({"audioContent": base64.b64encode(MP3).decode()}).encode())
    return Resp(MP3)
urllib.request.urlopen = fake_open

r = post("Bãi gửi xe ở tầng hầm B1 & B2, giá < 50k cạnh thang máy.")
check(r.status_code == 200 and r.mimetype == "audio/mpeg" and r.data == MP3 and r.headers["X-Mai-Cache"] == "miss", "trả âm thanh MP3")
req = sent[-1]; ssml = req.data.decode()
check(req.full_url == "https://southeastasia.tts.speech.microsoft.com/cognitiveservices/v1" and req.headers["Ocp-apim-subscription-key"] == "az-test", "gọi Azure vùng Đông Nam Á với khoá")
check("name='vi-VN-HoaiMyNeural'" in ssml and "xml:lang='vi-VN'" in ssml and "rate='-4%'" in ssml, "SSML giọng HoaiMy, tiếng Việt, đọc chậm lại chút")
check("B1 &amp; B2, giá &lt; năm mươi ngàn" in ssml, "ký tự đặc biệt được thoát trong SSML; 50k đọc thành chữ")

n = len(sent)
r2 = post("Bãi gửi xe ở tầng hầm B1 & B2, giá < 50k cạnh thang máy.")
check(r2.status_code == 200 and r2.data == MP3 and r2.headers["X-Mai-Cache"] == "hit" and len(sent) == n, "câu lặp lại lấy từ đệm, không gọi dịch vụ lần nữa")
T._mem.clear()
check(post("Bãi gửi xe ở tầng hầm B1 & B2, giá < 50k cạnh thang máy.").headers["X-Mai-Cache"] == "hit" and len(sent) == n, "đệm trên đĩa còn sau khi xoá bộ nhớ (khởi động lại)")

post("Where is the lift?", lang="en")
check("name='en-US-AvaNeural'" in sent[-1].data.decode(), "khách chọn tiếng Anh → giọng tiếng Anh")

rows = db.q("SELECT * FROM ai_usage WHERE feature='mai_tts' ORDER BY id")
check(len(rows) == 2 and rows[0]["model"] == "vi-VN-HoaiMyNeural" and rows[0]["usd"] > 0, "chỉ lần tổng hợp mới ghi chi phí (mai_tts)")
check("mai_tts" in ai_usage.FEATURES, "trang Chi phí AI có tên chức năng")

check(post("   🚗  ").status_code == 400, "chữ rỗng → 400")
codes = [post(f"câu {i}", ip="9.9.9.9").status_code for i in range(91)]
check(codes[-1] == 429, "quá 90 lượt/phút mỗi IP → 429")

# --- Google Chirp 3 HD khi không có Azure
os.environ.pop("AZURE_SPEECH_KEY"); os.environ["GOOGLE_TTS_KEY"] = "g-test"
r = post("Xin chào, Mai đây.")
req = sent[-1]; body = json.loads(req.data)
check(r.status_code == 200 and req.full_url.startswith("https://texttospeech.googleapis.com/v1/text:synthesize") and req.headers["X-goog-api-key"] == "g-test", "có GOOGLE_TTS_KEY → Google TTS")
check(body["voice"] == {"languageCode": "vi-VN", "name": "vi-VN-Chirp3-HD-Aoede"} and body["audioConfig"]["audioEncoding"] == "MP3", "giọng vi-VN-Chirp3-HD-Aoede, MP3")
os.environ["MAI_TTS_VOICE"] = "vi-VN-Neural2-A"
post("Giọng khác nhé"); check(json.loads(sent[-1].data)["voice"]["name"] == "vi-VN-Neural2-A", "MAI_TTS_VOICE đổi giọng")

# --- lỗi dịch vụ / hết ngân sách / tắt
def bad(req, timeout=20):
    import io, urllib.error
    raise urllib.error.HTTPError(req.full_url, 403, "no", {}, io.BytesIO(b"denied"))
urllib.request.urlopen = bad
check(post("Câu mới chưa có đệm", ip="5.5.5.5").status_code == 502, "dịch vụ lỗi → 502 (trang dùng giọng miễn phí)")
urllib.request.urlopen = fake_open
ai_usage.blocked = lambda: True
check(post("Một câu mới khác", ip="6.6.6.6").status_code == 503, "hết ngân sách AI → không tổng hợp câu mới")
check(post("Giọng khác nhé", ip="6.6.6.6").status_code == 200, "nhưng câu đã có đệm vẫn đọc được")
os.environ["MAI_TTS"] = "0"
check(c.get("/api/public/mai/tts").json["server"] is False, "MAI_TTS=0 tắt")

# --- FPT.AI (chỉ có FPT_TTS_KEY)
for k in ("MAI_TTS", "GOOGLE_TTS_KEY", "MAI_TTS_VOICE"):
    os.environ.pop(k, None)
ai_usage.blocked = lambda: False
os.environ["FPT_TTS_KEY"] = "fpt-test"
cfg = c.get("/api/public/mai/tts").json
check(cfg["server"] is True and cfg["voice"] == "banmai", "chỉ có FPT_TTS_KEY → giọng banmai (nữ miền Bắc)")
import io, urllib.error
fpt_calls = {"post": [], "get": 0}
S3 = "https://s3-ap-southeast-1.amazonaws.com/text2speech-v4/female.0.pro.abc.mp3"
def fpt_open(req, timeout=20):
    if req.full_url == T.FPT_URL:
        fpt_calls["post"].append(req)
        return Resp(json.dumps({"async": S3, "error": 0, "message": "ok", "request_id": "abc"}).encode())
    fpt_calls["get"] += 1
    if fpt_calls["get"] < 3:  # file chưa có trong 2 lần đầu
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b""))
    return Resp(MP3)
urllib.request.urlopen = fpt_open
waits = []
orig = T._synth_fpt
T.SYNTH["fpt"] = lambda *a: orig(*a, sleep=waits.append)
r = post("Thang máy ở bên trái sảnh chính.", ip="7.7.7.7")
req = fpt_calls["post"][-1]
check(r.status_code == 200 and r.data == MP3 and r.headers["X-Mai-Cache"] == "miss", "FPT: chờ link mp3 sẵn sàng rồi trả âm thanh")
check(req.headers["Api_key"] == "fpt-test" and req.headers["Voice"] == "banmai" and req.headers["Speed"] == "0"
      and req.data.decode() == "Thang máy ở bên trái sảnh chính", "FPT: gửi khoá, giọng, tốc độ, chữ trong thân")
check(fpt_calls["get"] == 3 and len(waits) == 2, "FPT: link 404 lúc đầu thì thử lại")
n = len(fpt_calls["post"])
check(post("Thang máy ở bên trái sảnh chính.", ip="7.7.7.7").headers["X-Mai-Cache"] == "hit" and len(fpt_calls["post"]) == n, "FPT: câu lặp lại lấy từ đệm, không trả link S3 cho trang")
check(post("Where is the lift?", lang="en", ip="7.7.7.7").status_code == 503 and len(fpt_calls["post"]) == n, "FPT không có giọng tiếng Anh → 503, trang dùng giọng máy")
os.environ["MAI_TTS_VOICE"] = "vi-VN-HoaiMyNeural"
check(T.voice_for("fpt", "vi") == "banmai", "tên giọng Azure không áp cho FPT")
os.environ["MAI_TTS_VOICE"] = "thuminh"; os.environ["MAI_TTS_SPEED"] = "-1"
fpt_calls["get"] = 5
post("Chào bạn, Mai đây.", ip="7.7.7.7")
check(fpt_calls["post"][-1].headers["Voice"] == "thuminh" and fpt_calls["post"][-1].headers["Speed"] == "-1", "MAI_TTS_VOICE=thuminh, MAI_TTS_SPEED=-1")
def fpt_err(req, timeout=20):
    return Resp(json.dumps({"error": 1, "message": "invalid api key"}).encode())
urllib.request.urlopen = fpt_err
check(post("Một câu FPT mới", ip="7.7.7.7").status_code == 502, "FPT báo lỗi (sai khoá) → 502")
os.environ["AZURE_SPEECH_KEY"] = "az"
check(T.provider()[0] == "azure", "có cả Azure và FPT → ưu tiên Azure")
os.environ.pop("AZURE_SPEECH_KEY"); os.environ.pop("MAI_TTS_VOICE")
urllib.request.urlopen = fake_open

# --- FPT AI Factory (khoá sk-...): mkp-api.fptcloud.com, model FPT.TTS-pro, trả mp3 ngay
os.environ["FPT_TTS_KEY"] = "sk-factory"; os.environ.pop("MAI_TTS_SPEED", None)
check(T.provider()[0] == "fptai" and c.get("/api/public/mai/tts").json["voice"] == "std_banmai", "khoá sk- → FPT AI Factory, giọng std_banmai")
sent.clear()
r = post("Quầy lễ tân ở tầng một.", ip="8.8.8.8")
req = sent[-1]; body = json.loads(req.data)
check(r.status_code == 200 and r.data == MP3 and req.full_url == T.FPTAI_URLS[0] and req.headers["Authorization"] == "Bearer sk-factory",
      "FPT AI Factory: gọi /v1/audio/speech với Bearer, nhận mp3")
check(body["model"] == "FPT.TTS-pro" and body["voice"] == "std_banmai" and body["input"] == "Quầy lễ tân ở tầng một"
      and body["response_format"] == "mp3" and body["speed"] == 1, "FPT AI Factory: model, giọng, chữ, mp3, tốc độ thường")
for v, want in (("banmai", "std_banmai"), ("thuminh", "std_banmai"), ("fci_phuongan", "fci_phuongan"), ("vi-VN-HoaiMyNeural", "std_banmai")):
    os.environ["MAI_TTS_VOICE"] = v
    check(T.voice_for("fptai", "vi") == want, f"MAI_TTS_VOICE={v} → {want}")
os.environ.pop("MAI_TTS_VOICE")
check(post("Where is reception?", lang="en", ip="8.8.8.8").status_code == 503, "FPT AI Factory: tiếng Anh → giọng máy")
urls_hit = []
def gw(req, timeout=20):
    urls_hit.append(req.full_url)
    if "token-api" in req.full_url:
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, io.BytesIO(b'{"message":"Access denied"}'))
    return Resp(MP3)
urllib.request.urlopen = gw; T._fptai_ok.clear()
check(post("Thử cổng thứ hai nhé", ip="8.8.8.8").status_code == 200 and urls_hit == list(T.FPTAI_URLS), "token-api từ chối khoá → thử mkp-api")
urls_hit.clear(); post("Lần sau dùng luôn cổng đúng", ip="8.8.8.8")
check(urls_hit == [T.FPTAI_URLS[1]], "nhớ cổng đã nhận khoá")
urllib.request.urlopen = fake_open
def mkp_401(req, timeout=20):
    raise urllib.error.HTTPError(req.full_url, 401, "no", {}, io.BytesIO(b'{"error":"invalid key"}'))
urllib.request.urlopen = mkp_401
check(post("Câu mới cho khoá sai", ip="8.8.8.8").status_code == 502, "FPT AI Factory sai khoá → 502, trang dùng giọng máy")
os.environ.pop("FPT_TTS_KEY")
urllib.request.urlopen = fake_open

# --- trang
js = c.get("/js/mai-speak.js")
check(js.status_code == 200 and b"MaiSpeak" in js.data and b"hoaimy" in js.data, "/js/mai-speak.js phục vụ được, ưu tiên giọng nữ Việt của trình duyệt")
g = open(os.path.join(ROOT, "web", "guest", "index.html"), encoding="utf-8").read()
k = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
check('src="/js/mai-speak.js"' in g and 'id="qS"' in g and "data-say" in g and "MaiSpeak.prime()" in g, "xanh24.com/guest: nút loa tự đọc + nút Nghe từng câu")
check('src="/js/mai-speak.js"' in k and "MaiSpeak.say(txt" in k and "MaiSpeak.stop()" in k, "kiosk đọc câu trả lời bằng giọng máy chủ, hết phiên thì dừng")

# ---- giọng nam / nữ cho vai phụ trong phim
real_speak, real_prov, asked = T.speak, T.provider, []
def cast_speak(text, lang="vi", voice=""):
    asked.append(voice)
    if voice == "std_quanganh": raise urllib.error.HTTPError("u", 400, "voice", {}, None)
    return MP3, False
T.speak, T.provider = cast_speak, lambda: ("fptai", "sk-x")
check(T.speak_cast("Chào Linh", "nam")[0] == MP3 and asked == ["std_quanganh", "fci_xuantoan"], "giọng nam đầu không có thì dùng giọng nam kế tiếp")
asked.clear(); T.speak_cast("Chào Linh", "nam"); check(asked == ["fci_xuantoan"], "giọng không có thì không hỏi lại ngay")
asked.clear(); c.post("/api/public/mai/tts", json={"text": "Con ơi", "cast": "nu"}, headers={"X-Forwarded-For": "8.8.4.4"}); check(asked == ["fci_phuongan"], "vai nữ dùng giọng khác Mai")
asked.clear(); c.post("/api/public/mai/tts", json={"text": "Con ơi", "cast": "std_abc"}, headers={"X-Forwarded-For": "8.8.4.5"}); check(asked == [""], "không cho gọi giọng tuỳ ý từ ngoài")
T.speak, T.provider = real_speak, real_prov
print(f"OK {ok} kiểm tra")
