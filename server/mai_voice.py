"""Hỏi Mai bằng giọng nói: dự phòng chuyển giọng nói → chữ trên máy chủ.

Trang chat Mai xanh24.com/guest (web/app; kiosk chưa dùng vì màn không có micro) chọn cách nghe rẻ nhất trước:
  1. Trình duyệt có Web Speech API (Chrome, Edge, Safari) — miễn phí, trình duyệt tự gửi âm thanh tới Google/Apple.
  2. Còn lại (WebView trong Zalo/Facebook, Firefox): ghi âm ngắn (≤ 20 giây) rồi gửi
     lên POST /api/public/mai/stt → máy chủ chuyển tiếp tới dịch vụ Whisper, trả về chữ. Âm thanh không lưu lại.

Dịch vụ dự phòng (bước 3) chỉ bật khi có khoá:
  GROQ_API_KEY   → Groq whisper-large-v3 (~0,11 USD / giờ âm thanh, tính tối thiểu 10 giây mỗi lần) — mặc định;
                   câu nghe ra đáng ngờ thì hỏi thêm whisper-large-v3-turbo (~0,04 USD / giờ) rồi mới quyết, xem hear()
  OPENAI_API_KEY → OpenAI gpt-4o-mini-transcribe (~0,003 USD / phút) — dùng khi không có khoá Groq
  MAI_STT=0 tắt hẳn; MAI_STT_MODEL đổi model; MAI_STT_DAILY giới hạn số lượt mỗi ngày (mặc định 3000).
Mỗi lượt được ghi vào bảng chi phí AI (chức năng mai_voice) và tôn trọng "dừng khi hết ngân sách".
"""
import json
import os
import re
import secrets
import threading
import time
import unicodedata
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
# Câu hỏi Mai: model nghe chính, rồi model nghe lại khi câu đáng ngờ. (tên, USD mỗi giây)
# large-v3 báo được đoạn chỉ có tiếng ồn (no_speech_prob), bản turbo thì không.
ASK_MODELS = {"groq": [("whisper-large-v3", 0.111 / 3600), ("whisper-large-v3-turbo", 0.04 / 3600)],
              "openai": [("gpt-4o-mini-transcribe", 0.003 / 60)]}
# Chỉ dùng khi rà video quảng cáo. KHÔNG gửi kèm câu hỏi Mai: gặp tiếng ồn, Whisper chép lại chính danh sách này thành câu hỏi (26/12/2026).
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


def _call(data, ctype, name, key, model, fields, timeout, opener):
    ext = "mp4" if "mp4" in ctype or "aac" in ctype else "ogg" if "ogg" in ctype else "wav" if "wav" in ctype else "webm"
    body, ct = _multipart({"model": model, "temperature": "0", **fields}, "file", "q." + ext, ctype.split(";")[0] or "audio/webm", data)
    req = urllib.request.Request(PROVIDERS[name][1], data=body, method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": ct, "User-Agent": "Xanh24-Mai/1.0"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def transcribe(data, ctype, lang="vi", name=None, key=None, opener=None):
    """Chép nguyên văn lời nói (rà lời trong video quảng cáo), trả về (chữ, model). Ném lỗi khi dịch vụ lỗi. Câu hỏi Mai thì dùng hear()."""
    if name is None:
        name, key = provider()
    if not name:
        raise RuntimeError("stt off")
    model = os.environ.get("MAI_STT_MODEL", "").strip() or PROVIDERS[name][2]
    j = _call(data, ctype, name, key, model, {"language": lang, "response_format": "json", "prompt": HINT.get(lang, HINT["vi"])},
              60, opener or urllib.request.urlopen)
    return " ".join(str(j.get("text") or "").split()), model


# Whisper đôi khi "bịa" câu khi đoạn ghi chỉ có tiếng ồn (thường gặp với tiếng Việt)
_JUNK = ("hãy subscribe", "đăng ký kênh", "cảm ơn các bạn đã theo dõi", "thanks for watching", "subtitles by", "ghiền mì gõ",
         "la la school", "xin chào mai. xanh24")
UNSURE = "chữ không đáng tin"
NO_SPEECH = 0.7     # từ mức này coi là không có tiếng người
MAX_WPS = 8         # nói nhanh nhất ~6-7 tiếng một giây; nhiều hơn là máy bịa
_VI_SYL = re.compile(r"(ngh|ng|nh|gh|gi|kh|ph|qu|th|tr|ch|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(ng|nh|ch|[cmnpt])?")


def clean(text):
    t = " ".join(str(text or "").split()).strip()
    lo = t.lower()
    if not t or any(j in lo for j in _JUNK):
        return ""
    t = re.sub(r"\bxanh[\s-]*(?:24|(?:hai|2)(?:\s+m[ươ]+i)?\s+(?:tư|bốn|4))(?!\w)", "Xanh24", t, flags=re.I)
    return t[:300]


def _plain(w):
    """Bỏ dấu tiếng Việt: chỉ bỏ dấu có thật trong tiếng Việt, chữ nước ngoài (æ, þ, ö…) giữ nguyên."""
    w = unicodedata.normalize("NFD", w.lower().replace("đ", "d"))
    return re.sub("[\u0300\u0301\u0302\u0303\u0306\u0309\u031b\u0323]", "", w)


def doubt(text, lang="vi"):
    """Câu tiếng Việt nghe ra có đáng ngờ không: 2 nhiều chữ cái nước ngoài, 1 lẫn vài chữ hoặc quá nửa số tiếng không phải tiếng Việt, 0 bình thường."""
    if lang != "vi":
        return 0
    words = [_plain(w) for w in re.findall(r"[^\W\d_]+", text)]
    alien = sum(1 for w in words if not re.fullmatch("[a-z]+", w))
    if alien:  # lẫn một tên riêng nước ngoài trong câu dài thì chỉ cần nghe lại
        return 2 if alien * 3 >= len(words) else 1
    odd = sum(1 for w in words if not _VI_SYL.fullmatch(w))
    return 1 if len(words) >= 3 and odd * 2 > len(words) else 0


def judge(j, sec, lang="vi"):
    """Kết quả của dịch vụ → (chữ, mức đáng ngờ 0/1/2). Chữ rỗng khi không có tiếng người; mức 2 không bao giờ được dùng làm câu hỏi."""
    segs = j.get("segments")
    text = j.get("text") or ""
    if isinstance(segs, list) and segs:
        segs = [x for x in segs if (x.get("no_speech_prob") or 0) < NO_SPEECH]
        text = " ".join(str(x.get("text") or "").strip() for x in segs)
    raw = " ".join(str(text).split())
    text = clean(raw)
    if not text:
        return "", 0
    sec = float(j.get("duration") or sec or 0)
    if sec and len(raw.split()) > MAX_WPS * (sec + 0.5):
        return text, 2
    if any((x.get("compression_ratio") or 0) > 2.4 or (x.get("avg_logprob") or 0) < -1 for x in segs or []):
        return text, 2
    return text, doubt(text, lang)


def _same(a, b):
    f = lambda t: re.findall(r"\w+", t.lower())
    return f(a) == f(b)


def hear(data, ctype, lang="vi", sec=0.0, name=None, key=None, opener=None):
    """Nghe một câu hỏi Mai. Trả về (chữ, [(model, USD mỗi giây)…] đã dùng, lý do bỏ). Chữ rỗng = không nghe ra, Mai mời nói lại
    thay vì trả lời một câu bịa. Câu đáng ngờ được model thứ hai nghe lại; tên nước ngoài (tên phim, ca sĩ) hai model nghe giống nhau thì nhận."""
    if name is None:
        name, key = provider()
    if not name:
        raise RuntimeError("stt off")
    models = list(ASK_MODELS[name])
    own = os.environ.get("MAI_STT_MODEL", "").strip()
    if own:
        models = [(own, dict(models).get(own, models[0][1]))] + [m for m in models if m[0] != own]
    used, first, err = [], None, None
    for model, rate in models[:2]:
        try:
            j = _call(data, ctype, name, key, model, {"language": lang, "response_format": "verbose_json" if "whisper" in model else "json"},
                      12, opener or urllib.request.urlopen)
        except Exception as e:  # quá lượt, lỗi mạng: model kia nghe thay
            err = err or e
            continue
        used.append((model, rate))
        text, lv = judge(j, sec, lang)
        if not lv and (text or first is None):
            return text, used, "" if text else "không có tiếng nói"
        if first and lv == 1 and first[1] == 1 and _same(first[0], text):
            return text, used, ""
        if first is None:
            first = (text, lv)
    if not used:
        raise err
    if len(used) == 1 and first[1] == 1:
        return first[0], used, ""  # không có model thứ hai để hỏi
    return "", used, UNSURE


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
    bill = max(sec or MAX_SEC / 2, PROVIDERS[name][4])
    feature = "mai_voice"
    try:
        text, used, why = hear(data, ctype, lang, sec, name, key)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:160]
        except Exception:
            pass
        print(f"  (mai stt: {name} HTTP {e.code} {detail})")
        ai_usage.record(feature, ASK_MODELS[name][0][0], {}, ok=False, note=f"HTTP {e.code}", usd=0)
        return jsonify(ok=False, error="Mai chưa nghe rõ, bạn thử lại hoặc gõ câu hỏi nhé"), 502
    except Exception as e:
        print(f"  (mai stt: {name} lỗi {type(e).__name__}: {e})")
        return jsonify(ok=False, error="Mai chưa nghe rõ, bạn thử lại hoặc gõ câu hỏi nhé"), 502
    for i, (model, rate) in enumerate(used):
        note = f"{name} {sec:.1f}s {len(data) // 1024}KB" + (" nghe lại" if i else "") + (f" · bỏ: {why}" if why and i == len(used) - 1 else "")
        ai_usage.record(feature, model, {}, ok=bool(text), note=note, usd=bill * rate)
    if why == UNSURE:  # có người nói nhưng chép ra chữ không tin được: mời nói lại, đừng im lặng
        return jsonify(ok=False, text="", error="Mai chưa nghe rõ, bạn nói lại giúp Mai nhé")
    return jsonify(ok=True, text=text)
