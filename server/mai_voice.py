"""Hỏi Mai bằng giọng nói: dự phòng chuyển giọng nói → chữ trên máy chủ.

Trang chat Mai xanh24.com/guest (web/app; kiosk chưa dùng vì màn không có micro) chọn cách nghe rẻ nhất trước:
  1. Trình duyệt có Web Speech API (Chrome, Edge, Safari) — miễn phí, trình duyệt tự gửi âm thanh tới Google/Apple.
  2. Còn lại (WebView trong Zalo/Facebook, Firefox): ghi âm ngắn (≤ 20 giây) rồi gửi
     lên POST /api/public/mai/stt → máy chủ chuyển tiếp tới dịch vụ Whisper, trả về chữ. Âm thanh không lưu lại.

Dịch vụ dự phòng (bước 3) chỉ bật khi có khoá:
  GROQ_API_KEY   → Groq whisper-large-v3-turbo (~0,04 USD / giờ âm thanh, tính tối thiểu 10 giây mỗi lần) — mặc định
  OPENAI_API_KEY → OpenAI gpt-4o-mini-transcribe (~0,003 USD / phút) — dùng khi không có khoá Groq
  MAI_STT=0 tắt hẳn; MAI_STT_MODEL đổi model; MAI_STT_DAILY giới hạn số lượt mỗi ngày (mặc định 3000).
Mỗi lượt được ghi vào bảng chi phí AI (chức năng mai_voice) và tôn trọng "dừng khi hết ngân sách".
"""
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request

from flask import Blueprint, jsonify, request

import ai_usage

mv = Blueprint("mai_voice", __name__)

MAX_BYTES = 1_500_000          # ~20 giây webm/opus thừa sức; dưới giới hạn 4,5 MB của Vercel
MAX_SEC = 25
PROVIDERS = {
    # tên: (biến khoá, URL, model mặc định, USD mỗi giây, số giây tính tối thiểu)
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1/audio/transcriptions", "whisper-large-v3-turbo", 0.04 / 3600, 10),
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1/audio/transcriptions", "gpt-4o-mini-transcribe", 0.003 / 60, 1),
}
# Gợi ý từ vựng giúp Whisper viết đúng tên riêng hay gặp khi hỏi Mai
HINT = {"vi": "Xin chào Mai. Xanh24, Xanh24 Go!, Ocean Park, VIMC, Hà Nội, phố cổ, Hồ Gươm, sự kiện, lịch chiếu phim, tầng, thang máy.",
        "en": "Hello Mai. Xanh24, Xanh24 Go!, Ocean Park, VIMC, Hanoi, Old Quarter, Hoan Kiem, events, cinema, floor, lift."}

_rate = {}
_day = {"d": "", "n": 0}
_lock = threading.Lock()


def provider():
    """(tên, khoá) của dịch vụ đang dùng, hoặc (None, None) khi chưa bật."""
    if os.environ.get("MAI_STT", "").strip() == "0":
        return None, None
    for name in ("groq", "openai"):
        k = os.environ.get(PROVIDERS[name][0], "").strip()
        if k:
            return name, k
    return None, None


def _ip():
    return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()


def _rate_ok(key, limit, per=60):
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
    lim = int(os.environ.get("MAI_STT_DAILY", "3000") or 3000)
    d = time.strftime("%Y-%m-%d", time.gmtime())
    with _lock:
        if _day["d"] != d:
            _day.update(d=d, n=0)
        if _day["n"] >= lim:
            return False
        _day["n"] += 1
    return True


def _multipart(fields, file_field, filename, ctype, data):
    b = "----x24" + secrets.token_hex(12)
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    out.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
               f"Content-Type: {ctype}\r\n\r\n".encode())
    out.append(data)
    out.append(f"\r\n--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def transcribe(data, ctype, lang="vi", name=None, key=None, opener=urllib.request.urlopen, full=False):
    """Gửi âm thanh tới dịch vụ Whisper, trả về (chữ, model). Ném lỗi khi dịch vụ lỗi.
    full=True: trả nguyên văn, không cắt 300 ký tự và không bỏ câu rác (dùng khi rà lời nói trong video quảng cáo)."""
    if name is None:
        name, key = provider()
    if not name:
        raise RuntimeError("stt off")
    _, url, model, _, _ = PROVIDERS[name]
    model = os.environ.get("MAI_STT_MODEL", "").strip() or model
    ext = "mp4" if "mp4" in ctype or "aac" in ctype else "ogg" if "ogg" in ctype else "wav" if "wav" in ctype else "webm"
    fields = {"model": model, "language": lang, "response_format": "json", "temperature": "0", "prompt": HINT.get(lang, HINT["vi"])}
    body, ct = _multipart(fields, "file", "q." + ext, ctype.split(";")[0] or "audio/webm", data)
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": ct, "User-Agent": "Xanh24-Mai/1.0"})
    with opener(req, timeout=60 if full else 20) as r:
        j = json.loads(r.read().decode("utf-8") or "{}")
    if full:
        return " ".join(str(j.get("text") or "").split()), model
    return clean(j.get("text") or ""), model


# Whisper đôi khi "bịa" câu khi đoạn ghi chỉ có tiếng ồn (thường gặp với tiếng Việt)
_JUNK = ("hãy subscribe", "đăng ký kênh", "cảm ơn các bạn đã theo dõi", "thanks for watching", "subtitles by", "ghiền mì gõ",
         "la la school", "xin chào mai. xanh24")


def clean(text):
    t = " ".join(str(text or "").split()).strip()
    lo = t.lower()
    if not t or any(j in lo for j in _JUNK):
        return ""
    return t[:300]


@mv.route("/api/public/mai/stt", methods=["GET"])
def stt_config():
    name, _ = provider()
    return jsonify(ok=True, server=bool(name) and not ai_usage.blocked(), max_sec=20)


@mv.route("/api/public/mai/stt", methods=["POST"])
def stt():
    name, key = provider()
    if not name:
        return jsonify(ok=False, error="Máy chủ chưa bật nhận dạng giọng nói"), 503
    if ai_usage.blocked():
        return jsonify(ok=False, error="Mai tạm nghỉ nghe giọng nói, bạn gõ câu hỏi giúp Mai nhé"), 503
    if not _rate_ok("stt|" + _ip(), limit=12):
        return jsonify(ok=False, error="Bạn nói hơi nhanh, đợi một chút rồi thử lại nhé"), 429
    f = request.files.get("audio")
    data = f.read(MAX_BYTES + 1) if f else request.get_data(cache=False)[:MAX_BYTES + 1]
    if not data or len(data) < 800:
        return jsonify(ok=False, error="Mai chưa nghe thấy gì"), 400
    if len(data) > MAX_BYTES:
        return jsonify(ok=False, error="Đoạn ghi âm dài quá"), 413
    if not _daily_ok():
        return jsonify(ok=False, error="Hôm nay Mai đã nghe quá nhiều, bạn gõ câu hỏi giúp Mai nhé"), 429
    lang = "en" if (request.form.get("lang") or request.args.get("lang") or "vi")[:2].lower() == "en" else "vi"
    try:
        sec = min(MAX_SEC, max(0.0, float(request.form.get("sec") or request.args.get("sec") or 0)))
    except ValueError:
        sec = 0.0
    ctype = (f.mimetype if f else request.content_type) or "audio/webm"
    if not ctype.startswith("audio/") and not ctype.startswith("video/"):  # Safari ghi audio/mp4, một số máy video/webm
        ctype = "audio/webm"
    _, _, _, per_sec, min_sec = PROVIDERS[name]
    usd = max(sec or MAX_SEC / 2, min_sec) * per_sec
    feature = "mai_voice"
    try:
        text, model = transcribe(data, ctype, lang, name, key)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:160]
        except Exception:
            pass
        print(f"  (mai stt: {name} HTTP {e.code} {detail})")
        ai_usage.record(feature, PROVIDERS[name][2], {}, ok=False, note=f"HTTP {e.code}", usd=0)
        return jsonify(ok=False, error="Mai chưa nghe rõ, bạn thử lại hoặc gõ câu hỏi nhé"), 502
    except Exception as e:
        print(f"  (mai stt: {name} lỗi {type(e).__name__}: {e})")
        return jsonify(ok=False, error="Mai chưa nghe rõ, bạn thử lại hoặc gõ câu hỏi nhé"), 502
    ai_usage.record(feature, model, {}, ok=bool(text), note=f"{name} {sec:.1f}s {len(data) // 1024}KB", usd=usd)
    return jsonify(ok=True, text=text)
