"""Mai đọc câu trả lời: giọng nữ miền Bắc từ dịch vụ đọc văn bản (TTS) trên máy chủ, có lưu đệm.

POST /api/public/mai/tts {text, lang} → âm thanh MP3. GET /api/public/mai/tts → {server, voice}.
Trang chat Mai (xanh24.com/guest) và kiosk toà nhà gọi đây trước; máy chủ chưa bật thì trang tự dùng giọng miễn phí
có sẵn (giọng của trình duyệt / Android), nghe máy móc hơn.

Dịch vụ (đặt một trong ba trên Vercel; có nhiều khoá thì ưu tiên Azure > Google > FPT):
  AZURE_SPEECH_KEY (+ AZURE_SPEECH_REGION, mặc định southeastasia) → Microsoft vi-VN-HoaiMyNeural (nữ miền Bắc).
      Miễn phí 0,5 triệu ký tự/tháng với gói F0; sau đó ~16 USD / 1 triệu ký tự.
  GOOGLE_TTS_KEY → Google Cloud vi-VN-Chirp3-HD-Aoede (giọng HD tự nhiên). Miễn phí 1 triệu ký tự/tháng; sau đó 30 USD / 1 triệu.
  FPT_TTS_KEY → giọng FPT, tự nhận loại khoá:
    · khoá FPT AI Factory (bắt đầu bằng "sk-", tạo ở Serverless Inference → API Keys) → mkp-api.fptcloud.com/v1/audio/speech,
      model FPT.TTS-pro, giọng std_banmai (nữ miền Bắc; khác: fci_phuongan, fci_vietkhoa, fci_xuantoan, std_quanganh).
      16,5 USD / 1 triệu ký tự, trả mp3 ngay.
    · khoá console.fpt.ai cũ (không có "sk-"; FPT ngừng phục vụ khách cá nhân từ 6/7/2026) → api.fpt.ai/hmi/tts/v5 giọng banmai,
      trả link mp3 trên S3 cần chờ vài giây → máy chủ chờ, tải về.
    Chỉ có giọng tiếng Việt: câu tiếng Anh trả 503 để trang tự dùng giọng tiếng Anh của trình duyệt / Android.
    MAI_TTS_SPEED tốc độ (-3..3, mặc định 0). Âm thanh lưu đệm như hai dịch vụ kia.
  MAI_TTS_VOICE đổi giọng (VD vi-VN-HoaiMyNeural, vi-VN-Chirp3-HD-Kore, vi-VN-Neural2-A), MAI_TTS_RATE tốc độ (VD -5%),
  MAI_TTS=0 tắt, MAI_TTS_DAILY giới hạn số lần tổng hợp mới mỗi ngày (mặc định 3000; câu đã lưu đệm không tính).

Câu trả lời giống nhau (câu chào, câu hỏi thường gặp) chỉ tổng hợp một lần: âm thanh lưu theo mã băm của
(giọng, tốc độ, chữ) trong bộ nhớ, thư mục dữ liệu và bảng media_files (Postgres) → lần sau không tốn tiền.
Mỗi lần tổng hợp mới được ghi vào trang Chi phí AI (chức năng mai_tts, tính theo giá niêm yết, chưa trừ phần miễn phí).
"""
import base64
import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

from flask import Blueprint, Response, jsonify, request

import ai_usage
import db
from db import load_media, store_media

mt = Blueprint("mai_tts", __name__)

MAX_CHARS = 1200
VOICES = {  # nhà cung cấp → (giọng tiếng Việt, giọng tiếng Anh, USD / ký tự)
    "azure": ("vi-VN-HoaiMyNeural", "en-US-AvaNeural", 16 / 1e6),
    "google": ("vi-VN-Chirp3-HD-Aoede", "en-US-Chirp3-HD-Aoede", 30 / 1e6),
    "fpt": ("banmai", "", 13 / 1e6),  # console.fpt.ai: 500.000đ / 1,5 triệu ký tự
    "fptai": ("std_banmai", "", 16.5 / 1e6),  # FPT AI Factory, model FPT.TTS-pro
}
# Vai phụ trong phim X24 Comedy cần giọng khác Mai. Thử lần lượt, giọng nào nhà cung cấp không nhận thì nghỉ một giờ rồi mới thử lại.
CAST = {
    "azure": {"nam": ("vi-VN-NamMinhNeural",), "nu": ("vi-VN-HoaiMyNeural",)},
    "google": {"nam": ("vi-VN-Chirp3-HD-Charon",), "nu": ("vi-VN-Chirp3-HD-Kore",)},
    "fpt": {"nam": ("leminh", "giahuy"), "nu": ("thuminh", "lannhi")},
    "fptai": {"nam": ("std_quanganh", "fci_xuantoan", "fci_vietkhoa"), "nu": ("fci_phuongan", "std_banmai")},
}
_cast_bad = {}  # giọng → lúc được thử lại
# Khoá tạo ở neo.fpt.ai (FPT AI Factory hiện nay) dùng token-api.fpt.ai; khoá AI Marketplace cũ dùng mkp-api.fptcloud.com.
# Thử lần lượt, cổng nào nhận khoá thì nhớ lại dùng tiếp. FPT_TTS_URL đặt cứng một địa chỉ nếu cần.
FPTAI_URLS = ("https://token-api.fpt.ai/v1/audio/speech", "https://mkp-api.fptcloud.com/v1/audio/speech")
FPTAI_URL = FPTAI_URLS[0]
_fptai_ok = {}
FPTAI_MODEL = "FPT.TTS-pro"
FPT_URL = "https://api.fpt.ai/hmi/tts/v5"
FPT_WAIT = 25  # giây chờ tối đa link mp3 của FPT sẵn sàng
_mem = OrderedDict()
_lock = threading.Lock()
_rate = {}
_day = {"d": "", "n": 0}
_down = {}  # khoá bị nhà cung cấp từ chối (401/403) → lúc được thử lại; trong lúc đó trang dùng ngay giọng dự phòng, khỏi chờ
DOWN_FOR = 600


def _kid(key):
    return hashlib.sha256((key or "").encode()).hexdigest()[:16]


def _key_down(key):
    return time.time() < _down.get(_kid(key), 0)


def provider():
    if os.environ.get("MAI_TTS", "").strip() == "0":
        return None, None
    if os.environ.get("AZURE_SPEECH_KEY", "").strip():
        return "azure", os.environ["AZURE_SPEECH_KEY"].strip()
    if os.environ.get("GOOGLE_TTS_KEY", "").strip():
        return "google", os.environ["GOOGLE_TTS_KEY"].strip()
    if os.environ.get("FPT_TTS_KEY", "").strip():
        k = os.environ["FPT_TTS_KEY"].strip()
        return ("fptai" if k.startswith("sk-") else "fpt"), k
    return None, None


def voice_for(name, lang):
    vi, en, _ = VOICES[name]
    if lang == "en":
        return en
    v = os.environ.get("MAI_TTS_VOICE", "").strip()
    if v and name == "fpt" and "-" in v:  # tên giọng Azure/Google (vi-VN-...) không dùng được cho FPT
        v = ""
    if v and name == "fptai" and ("-" in v or "_" not in v):  # FPT.TTS-pro dùng tên dạng std_banmai / fci_phuongan
        v = "std_" + v if v == "banmai" else ""
    return v or vi


# ------------------------------------------------------------------ làm sạch chữ trước khi đọc
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_URL = re.compile(r"https?://\S+|www\.\S+")


def speakable(text, lang="vi"):
    """Bỏ phần không nên đọc (link, emoji, ký hiệu markdown), đọc số điện thoại từng cụm cho rõ."""
    t = html.unescape(str(text or ""))
    t = re.sub(r"<[^>]+>", " ", t)
    t = _URL.sub(" ", t)
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"[*_`#>|]+", " ", t)
    t = re.sub(r"^\s*[-•·]\s*", "", t, flags=re.M)               # gạch đầu dòng
    t = re.sub(r"\s*\n+\s*", ". ", t)                              # xuống dòng → ngắt câu
    t = re.sub(r"\b(0\d{2,3})[ .]?(\d{3,4})[ .]?(\d{3,4})\b", r"\1 \2 \3", t)  # 0243 xxx xxx
    if lang != "en":  # giá tiền / Xu đọc thành chữ: 135.000₫ → "một trăm ba mươi lăm ngàn đồng"
        import vi_number
        t = vi_number.spoken_money(t)
    t = t.replace("Xanh24", "Xanh hai tư" if lang != "en" else "Xanh twenty-four")
    if lang != "en":  # "Xanh24 Go!": giọng Việt đọc "Go" thành "gô"; viết theo âm tiếng Anh /ɡoʊ/
        t = re.sub(r"\bGo\b", "Gâu", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    t = re.sub(r"(\.\s*){2,}", ". ", t)
    return t[:MAX_CHARS]


# ------------------------------------------------------------------ tổng hợp
def _synth_azure(key, text, voice, lang):
    region = (os.environ.get("AZURE_SPEECH_REGION") or "southeastasia").strip()
    rate = (os.environ.get("MAI_TTS_RATE") or "-4%").strip()
    loc = "en-US" if lang == "en" else "vi-VN"
    ssml = (f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='{loc}'>"
            f"<voice name='{html.escape(voice, quote=True)}'><prosody rate='{html.escape(rate, quote=True)}'>"
            f"{html.escape(text, quote=False)}</prosody></voice></speak>")
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode("utf-8"),
                                 method="POST", headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                                                         "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
                                                         "User-Agent": "Xanh24-Mai/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def _synth_google(key, text, voice, lang):
    body = {"input": {"text": text}, "voice": {"languageCode": "en-US" if lang == "en" else "vi-VN", "name": voice},
            "audioConfig": {"audioEncoding": "MP3"}}
    if "Chirp3" not in voice:  # giọng Chirp 3 HD tự chỉnh nhịp; giọng khác đọc chậm lại chút cho dịu
        body["audioConfig"]["speakingRate"] = 0.95
    req = urllib.request.Request("https://texttospeech.googleapis.com/v1/text:synthesize", data=json.dumps(body).encode(),
                                 method="POST", headers={"X-Goog-Api-Key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read().decode() or "{}")
    return base64.b64decode(j.get("audioContent") or "")


def _fpt_speed():
    try:
        return str(max(-3, min(3, int(os.environ.get("MAI_TTS_SPEED", "0") or 0))))
    except ValueError:
        return "0"


def _synth_fpt(key, text, voice, lang, sleep=time.sleep):
    if len(text) < 3:
        text = text + " ."  # FPT cần ít nhất 3 ký tự
    req = urllib.request.Request(FPT_URL, data=text.encode("utf-8"), method="POST",
                                 headers={"api_key": key, "voice": voice, "speed": _fpt_speed(), "format": "mp3",
                                          "Cache-Control": "no-cache", "Content-Type": "text/plain; charset=utf-8",
                                          "User-Agent": "Xanh24-Mai/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read().decode("utf-8", "replace") or "{}")
    link = str(j.get("async") or "")
    if j.get("error") not in (0, "0") or not link.startswith("https://"):
        raise RuntimeError(f"fpt error {j.get('error')}: {str(j.get('message') or '')[:120]}")
    # File mp3 chưa có ngay (5 giây – 2 phút tuỳ độ dài): thử lại tới khi có, tối đa FPT_WAIT giây.
    t0, delay = time.time(), 0.6
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "Xanh24-Mai/1.0"}), timeout=15) as r:
                data = r.read()
            if data and len(data) >= 200:
                return data
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404):
                raise
        if time.time() - t0 + delay > FPT_WAIT:
            raise TimeoutError("fpt audio not ready")
        sleep(delay)
        delay = min(2.0, delay * 1.4)


def _synth_fptai(key, text, voice, lang):
    if len(text) < 3:
        text = text + " ."
    body = {"model": FPTAI_MODEL, "input": text, "voice": voice, "response_format": "mp3",
            "speed": round(1 + 0.1 * int(_fpt_speed()), 2)}
    fixed = os.environ.get("FPT_TTS_URL", "").strip()
    urls = [fixed] if fixed else sorted(FPTAI_URLS, key=lambda u: u != _fptai_ok.get(key))
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for i, url in enumerate(urls):
        req = urllib.request.Request(url, data=payload, method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": "Xanh24-Mai/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype = (r.headers.get("Content-Type") or "").lower() if getattr(r, "headers", None) else ""
                data = r.read()
            _fptai_ok[key] = url
            break
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404) and i < len(urls) - 1:  # cổng này không nhận khoá → thử cổng kia
                try:
                    why = e.read().decode("utf-8", "replace")[:160]
                except Exception:
                    why = ""
                print(f"  (mai tts: {url} → HTTP {e.code} {why}, thử cổng khác)")
                continue
            raise
    if "json" in ctype or data[:1] == b"{":  # phòng khi trả JSON (link / lỗi) thay vì âm thanh
        j = json.loads(data.decode("utf-8", "replace") or "{}")
        link = str(j.get("url") or j.get("audio_url") or j.get("async") or "")
        if not link.startswith("https://"):
            raise RuntimeError(f"fpt ai factory: {str(j)[:160]}")
        with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "Xanh24-Mai/1.0"}), timeout=20) as r:
            data = r.read()
    return data


SYNTH = {"azure": _synth_azure, "google": _synth_google, "fpt": _synth_fpt, "fptai": _synth_fptai}


def _cache_path(h):
    return os.path.join(db.UPLOAD_DIR, "tts", h[:2], h + ".mp3")


def cache_get(h):
    with _lock:
        if h in _mem:
            _mem.move_to_end(h)
            return _mem[h]
    data = None
    p = _cache_path(h)
    if os.path.isfile(p):
        with open(p, "rb") as f:
            data = f.read()
    else:
        try:
            r = load_media(f"tts/{h}.mp3")
            data = bytes(r[1]) if r else None
        except Exception:
            data = None
    if data:
        _mem_put(h, data)
    return data


def _mem_put(h, data):
    with _lock:
        _mem[h] = data
        while len(_mem) > 300:
            _mem.popitem(last=False)


def cache_put(h, data):
    _mem_put(h, data)
    try:
        p = _cache_path(h)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    except OSError:
        pass
    try:
        store_media(f"tts/{h}.mp3", data, "audio/mpeg")
    except Exception as e:
        print(f"  (mai tts: không lưu đệm được vào CSDL: {type(e).__name__})")


def _ip():
    return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()


def _rate_ok(key, limit=90, per=60):  # mỗi câu trả lời nay là vài đoạn ngắn
    t = time.time()
    with _lock:
        arr = [x for x in _rate.get(key, []) if t - x < per]
        if len(arr) >= limit:
            _rate[key] = arr
            return False
        _rate[key] = arr + [t]
        if len(_rate) > 5000:
            _rate.clear()
    return True


def _daily_ok():
    lim = int(os.environ.get("MAI_TTS_DAILY", "3000") or 3000)
    d = time.strftime("%Y-%m-%d", time.gmtime())
    with _lock:
        if _day["d"] != d:
            _day.update(d=d, n=0)
        if _day["n"] >= lim:
            return False
        _day["n"] += 1
    return True


def speak_cast(text, cast):
    """Như speak() nhưng bằng giọng nam / nữ của vai phụ."""
    last = LookupError("voice")
    for v in CAST.get(provider()[0], {}).get(cast, ()):
        if time.time() < _cast_bad.get(v, 0):
            continue
        try:
            return speak(text, "vi", v)
        except (PermissionError, ValueError):
            raise
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (400, 404, 422):   # không có giọng này
                _cast_bad[v] = time.time() + 3600
            last = e
    raise last


def speak(text, lang="vi", voice=""):
    """Trả (mp3 bytes, đã có sẵn trong đệm?) hoặc ném lỗi. Dùng cho API và để thử."""
    name, key = provider()
    if not name:
        raise RuntimeError("tts off")
    t = speakable(text, lang)
    if not t:
        raise ValueError("empty")
    voice = voice or voice_for(name, lang)
    if not voice:  # FPT chỉ có giọng tiếng Việt
        raise LookupError("lang")
    rate = os.environ.get("MAI_TTS_RATE", "") if name == "azure" else (_fpt_speed() if name in ("fpt", "fptai") else "")
    h = hashlib.sha256(f"{name}|{voice}|{rate}|{t}".encode()).hexdigest()[:40]
    hit = cache_get(h)
    if hit:
        return hit, True
    if _key_down(key):
        raise PermissionError("key")
    if ai_usage.blocked():
        raise PermissionError("budget")
    if not _daily_ok():
        raise PermissionError("daily")
    try:
        data = SYNTH[name](key, t, voice, lang)
    except Exception as e:
        if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403):
            _down[_kid(key)] = time.time() + DOWN_FOR
            print(f"  (mai tts: {name} từ chối khoá, HTTP {e.code}: kiểm tra khoá và số dư; thử lại sau {DOWN_FOR // 60} phút)")
        ai_usage.record("mai_tts", voice, {}, ok=False, note=f"{name} lỗi", usd=0)
        raise
    if not data or len(data) < 200:
        raise RuntimeError("no audio")
    cache_put(h, data)
    ai_usage.record("mai_tts", voice, {}, ok=True, note=f"{name} {len(t)} ký tự", usd=len(t) * VOICES[name][2])
    return data, False


@mt.route("/api/public/mai/tts", methods=["GET"])
def tts_config():
    name, _ = provider()
    return jsonify(ok=True, server=bool(name), voice=voice_for(name, "vi") if name else "")


@mt.route("/api/public/mai/tts", methods=["POST"])
def tts():
    j = request.get_json(silent=True) or {}
    lang = "en" if str(j.get("lang") or "vi")[:2].lower() == "en" else "vi"
    text = str(j.get("text") or "")
    if not provider()[0]:
        return jsonify(ok=False, error="off"), 503
    if not _rate_ok("tts|" + _ip()):
        return jsonify(ok=False, error="rate"), 429
    try:
        cast = j.get("cast") if j.get("cast") in ("nam", "nu") else ""
        data, cached = speak_cast(text, cast) if cast else speak(text, lang)
    except ValueError:
        return jsonify(ok=False, error="empty"), 400
    except LookupError:
        return jsonify(ok=False, error="lang"), 503
    except PermissionError as e:
        return jsonify(ok=False, error=str(e)), 503
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:160]
        except Exception:
            pass
        print(f"  (mai tts: HTTP {e.code} {detail})")
        return jsonify(ok=False, error="provider"), 502
    except Exception as e:
        print(f"  (mai tts: lỗi {type(e).__name__}: {e})")
        return jsonify(ok=False, error="provider"), 502
    resp = Response(data, mimetype="audio/mpeg")
    resp.headers["Cache-Control"] = "private, max-age=86400"
    resp.headers["X-Mai-Cache"] = "hit" if cached else "miss"
    return resp
