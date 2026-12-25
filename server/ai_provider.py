"""Nhiều engine AI cho Mai và các việc AI khác: Anthropic (Claude), Google Gemini, Groq — tự chuyển engine khi một bên lỗi.

Giang 16/12/2026 (tài liệu "Xanh24 Go! + Túi Xu Go!", chương 5): không phụ thuộc một nhà cung cấp; hôm 15/12 tài khoản Anthropic
hết tiền làm Mai ngừng trả lời. Lớp này nhận đúng định dạng yêu cầu Claude Messages API mà code cũ đang dùng (sb_mai._claude),
gửi tới engine được chọn, và trả lời theo định dạng Claude (content/usage/model/stop_reason), nên mọi chỗ gọi cũ không phải sửa.

Tên model:
  claude-haiku-5-5, claude-sonnet-5-5 …   → Anthropic (ANTHROPIC_API_KEY)
  gemini/gemini-3.5-flash-lite …          → Google Gemini, API tương thích OpenAI (GEMINI_API_KEY, lấy ở aistudio.google.com/apikey)
  groq/openai/gpt-oss-120b …              → Groq, API tương thích OpenAI (GROQ_API_KEY, lấy ở console.groq.com/keys)

Chọn model cho từng việc ở /admin #/aicost (settings.ai_models). Thứ tự dự phòng: settings.ai_fallback (danh sách model);
để trống thì dùng FALLBACK_DEFAULT, bỏ qua engine chưa có khoá. Việc cần công cụ riêng của Claude (tìm web, đọc PDF, xem ảnh)
chỉ chạy trên Anthropic. Mọi lần gọi (kể cả lần lỗi rồi chuyển engine) được ghi vào ai_usage.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

ENGINES = {
    "anthropic": {"name": "Anthropic Claude", "env": ("ANTHROPIC_API_KEY", "GO_AI_KEY"),
                  "get_key": "platform.claude.com → API keys"},
    "gemini": {"name": "Google Gemini", "env": ("GEMINI_API_KEY", "GOOGLE_AI_KEY"),
               "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "get_key": "aistudio.google.com/apikey → Create API key (bật thanh toán để dữ liệu khách không bị dùng huấn luyện)"},
    "groq": {"name": "Groq", "env": ("GROQ_API_KEY",), "url": "https://api.groq.com/openai/v1/chat/completions",
             "get_key": "console.groq.com/keys → Create API Key"},
}

# Model tuỳ chọn ngoài Claude (giá USD / 1 triệu token vào, ra — ghi trong ai_usage.PRICES)
EXTRA_MODELS = [
    ("gemini/gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite — Google ($0.30 / $2.50)"),
    ("gemini/gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite — Google ($0.25 / $1.50)"),
    ("gemini/gemini-3.8-flash", "Gemini 3.8 Flash — Google, mạnh hơn ($1.50 / $7.50)"),
    ("groq/openai/gpt-oss-120b", "GPT-OSS 120B trên Groq — rất nhanh ($0.15 / $0.60)"),
    ("groq/openai/gpt-oss-20b", "GPT-OSS 20B trên Groq — rẻ, tiếng Việt kém hơn ($0.075 / $0.30)"),
]
FALLBACK_DEFAULT = ["claude-haiku-5-5", "gemini/gemini-3.5-flash-lite", "groq/openai/gpt-oss-120b"]


class ProviderError(Exception):
    """Lỗi từ một engine. retry=False khi lỗi do yêu cầu (engine khác cũng sẽ lỗi như vậy)."""

    def __init__(self, msg, engine="", retry=True, credit=False):
        super().__init__(msg)
        self.engine, self.retry, self.credit = engine, retry, credit


def engine_of(model):
    m = str(model or "")
    if m.startswith("gemini/"):
        return "gemini"
    if m.startswith("groq/"):
        return "groq"
    return "anthropic"


def api_model(model):
    """Tên model gửi lên engine (bỏ tiền tố engine)."""
    m = str(model or "")
    return m.split("/", 1)[1] if engine_of(m) != "anthropic" else m


def key_of(engine):
    for k in ENGINES.get(engine, {}).get("env", ()):
        v = (os.environ.get(k) or "").strip()
        if v:
            return v
    return ""


def any_key():
    return any(key_of(e) for e in ENGINES)


def status():
    """Engine nào đã có khoá (cho trang Chi phí AI). Không bao giờ trả khoá ra ngoài."""
    return [{"id": e, "name": v["name"], "ready": bool(key_of(e)), "env": v["env"][0], "get_key": v["get_key"]}
            for e, v in ENGINES.items()]


def needs_claude(body):
    """Yêu cầu dùng công cụ / nội dung chỉ Claude xử lý được (tìm web, PDF, ảnh, thinking)."""
    if body.get("tools") or (body.get("thinking") or {}).get("type", "disabled") != "disabled":
        return True
    for m in body.get("messages") or []:
        c = m.get("content")
        if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") not in ("text", None) for b in c):
            return True
    return False


# ------------------------------------------------------------------ chọn model theo độ khó
_HARD = re.compile(r"\b(so sanh|lich trinh|ke hoach|len plan|phan tich|tai sao|vi sao|giai thich|chi tiet|tu van ky|danh gia|"
                   r"compare|itinerary|plan|why|explain|analy[sz]e)\b")


def is_hard(question, hist=None, card=None):
    """Câu "khó" → dùng model mạnh hơn (settings.ai_models.chat_hard): lịch trình, so sánh, giải thích, nhiều lượt, câu dài."""
    import sb_mai
    n = sb_mai.norm(question)
    return bool(card) or len(hist or []) >= 2 or len(str(question or "")) > 160 or bool(_HARD.search(n))


# ------------------------------------------------------------------ chuyển định dạng Claude ⇄ OpenAI
def _text_of(content):
    if isinstance(content, str):
        return content
    return "\n\n".join(str(b.get("text") or "") for b in content or [] if isinstance(b, dict) and b.get("type", "text") == "text")


def to_openai(body, model):
    sysmsg = _text_of(body.get("system") or "")
    msgs = ([{"role": "system", "content": sysmsg}] if sysmsg else [])
    msgs += [{"role": m.get("role") or "user", "content": _text_of(m.get("content"))} for m in body.get("messages") or []]
    out = {"model": api_model(model), "messages": msgs, "max_tokens": int(body.get("max_tokens") or 1024)}
    if "temperature" in body:
        out["temperature"] = body["temperature"]
    if "json" in sysmsg.lower():  # Mai luôn yêu cầu "Trả lời CHỈ một đối tượng JSON"
        out["response_format"] = {"type": "json_object"}
    eff = os.environ.get("AI_REASONING_EFFORT", "low")
    if eff and eff != "off":
        out["reasoning_effort"] = eff  # Gemini 3.x và GPT-OSS đều suy nghĩ; "low" để nhanh, ít token
    return out


def from_openai(j, model):
    ch = (j.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    text = msg.get("content") or ""
    if isinstance(text, list):
        text = "".join(str(p.get("text") or "") for p in text if isinstance(p, dict))
    u = j.get("usage") or {}
    cached = int(((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)
    fr = ch.get("finish_reason")
    return {"model": model, "content": [{"type": "text", "text": text}],
            "stop_reason": {"length": "max_tokens", "content_filter": "refusal"}.get(fr, "end_turn"),
            "usage": {"input_tokens": max(0, int(u.get("prompt_tokens") or 0) - cached), "output_tokens": int(u.get("completion_tokens") or 0),
                      "cache_read_input_tokens": cached}, "_engine": engine_of(model)}


# ------------------------------------------------------------------ gọi từng engine
def _post(url, data, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _is_credit(msg):
    m = str(msg or "").lower()
    return "credit balance" in m or "purchase credits" in m


def call_anthropic(body, timeout):
    key = key_of("anthropic")
    if not key:
        raise ProviderError("Chưa cấu hình ANTHROPIC_API_KEY", "anthropic")
    url = os.environ.get("GO_AI_URL", "https://api.anthropic.com/v1/messages")
    hdr = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    use_fb = os.environ.get("MAI_AI_FALLBACKS", "1") != "0"
    for attempt in range(2):
        b, h = dict(body), dict(hdr)
        if use_fb:  # model dự phòng phía Anthropic khi model chính từ chối (refusal)
            b["fallbacks"] = "default"
            h["anthropic-beta"] = "server-side-fallback-2026-07-01"
        try:
            return _post(url, b, h, timeout)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:400]
            if e.code == 400 and use_fb and "fallback" in msg.lower() and attempt == 0:
                use_fb = False
                continue
            if e.code in (401, 403):
                raise ProviderError("Khoá ANTHROPIC_API_KEY không hợp lệ hoặc không có quyền", "anthropic")
            if _is_credit(msg):
                raise ProviderError("Tài khoản Anthropic hết tiền (credit), cần nạp thêm ở console.anthropic.com → Billing",
                                    "anthropic", credit=True)
            raise ProviderError(f"Dịch vụ AI lỗi {e.code}: {msg[:200]}", "anthropic")
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"Không gọi được Anthropic ({type(e).__name__})", "anthropic")
    raise ProviderError("Không gọi được Anthropic", "anthropic")


def call_openai_compat(engine, body, model, timeout):
    key = key_of(engine)
    if not key:
        raise ProviderError(f"Chưa cấu hình {ENGINES[engine]['env'][0]}", engine)
    data = to_openai(body, model)
    hdr = {"Authorization": "Bearer " + key, "content-type": "application/json", "User-Agent": "Xanh24/1.0"}
    for attempt in range(2):
        try:
            return from_openai(_post(ENGINES[engine]["url"], data, hdr, timeout), model)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:400]
            if e.code == 400 and attempt == 0 and ("reasoning" in msg.lower() or "response_format" in msg.lower()):
                data.pop("reasoning_effort", None)  # model không nhận tham số này → thử lại một lần không có nó
                if "response_format" in msg.lower():
                    data.pop("response_format", None)
                continue
            if e.code in (401, 403):
                raise ProviderError(f"Khoá {ENGINES[engine]['env'][0]} không hợp lệ", engine)
            raise ProviderError(f"{ENGINES[engine]['name']} lỗi {e.code}: {msg[:200]}", engine)
        except Exception as e:
            raise ProviderError(f"Không gọi được {ENGINES[engine]['name']} ({type(e).__name__})", engine)
    raise ProviderError(f"Không gọi được {ENGINES[engine]['name']}", engine)


def call_one(body, model, timeout):
    eng = engine_of(model)
    if eng == "anthropic":
        return call_anthropic(dict(body, model=model), timeout)
    return call_openai_compat(eng, body, model, timeout)


# ------------------------------------------------------------------ chuỗi dự phòng
def fallback_chain(primary, body):
    """[primary, …dự phòng] — bỏ model trùng, engine chưa có khoá, engine không làm được việc cần Claude."""
    import ai_usage
    order = [primary] + [m for m in (ai_usage.fallback_order() or FALLBACK_DEFAULT)]
    claude_only = needs_claude(body)
    out = []
    for m in order:
        if not m or m in out:
            continue
        eng = engine_of(m)
        if claude_only and eng != "anthropic":
            continue
        if m != primary and not key_of(eng):
            continue
        out.append(m)
    if claude_only:  # việc cần Claude: chỉ thử model chính (giữ nguyên hành vi cũ)
        out = out[:1]
    return out


def call(body, feature="", timeout=110):
    """Gọi AI với tự chuyển engine. Trả lời dạng Claude Messages API. Lỗi hết mọi engine → ProviderError (lỗi cuối)."""
    import ai_usage
    body = {k: v for k, v in body.items() if k != "_feature"}
    primary = body.get("model") or "claude-haiku-5-5"
    chain = fallback_chain(primary, body)
    start = time.time()
    deadline = start + timeout * float(os.environ.get("AI_FALLBACK_TIME", "1.6"))
    last = None
    for i, m in enumerate(chain):
        t = timeout if i == 0 else max(6.0, deadline - time.time())
        if i and time.time() > deadline - 4:
            break
        try:
            j = call_one(body, m, t)
        except ProviderError as e:
            last = e
            nxt = chain[i + 1] if i + 1 < len(chain) else ""
            print(f"[ai_provider] {feature or '-'}: {m} lỗi: {e}" + (f" → chuyển sang {nxt}" if nxt else ""), flush=True)
            if e.credit:
                ai_usage.credit_low(str(e))
            ai_usage.record(feature, m, {}, ok=False, note=(str(e)[:150] + (f" → {nxt}" if nxt else "")))
            if not e.retry:
                break
            continue
        j["model"] = m if engine_of(m) != "anthropic" else (j.get("model") or m)
        if i:
            j["_fallback_from"] = primary
        ai_usage.record(feature, j["model"], j.get("usage"), note=(f"dự phòng cho {primary}" if i else ""))
        if engine_of(m) == "anthropic":
            ai_usage.credit_ok()
        return j
    raise last or ProviderError("Chưa cấu hình khoá AI nào (ANTHROPIC_API_KEY / GEMINI_API_KEY / GROQ_API_KEY)")


# ------------------------------------------------------------------ embedding (cho kho hỏi–đáp theo nghĩa)
EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768


def embed(text, timeout=6):
    """Vector nghĩa của câu (Gemini Embedding, 768 chiều). None khi chưa có GEMINI_API_KEY hoặc lỗi."""
    key = key_of("gemini")
    if not key or os.environ.get("QA_EMBED", "1") == "0":
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{EMBED_MODEL}:embedContent"
    data = {"content": {"parts": [{"text": str(text or "")[:500]}]}, "taskType": "SEMANTIC_SIMILARITY",
            "outputDimensionality": EMBED_DIM}
    try:
        j = _post(url, data, {"x-goog-api-key": key, "content-type": "application/json", "User-Agent": "Xanh24/1.0"}, timeout)
        v = ((j.get("embedding") or {}).get("values")) or []
    except Exception as e:
        print(f"  (embedding lỗi: {type(e).__name__}: {str(e)[:120]})")
        return None
    if len(v) < 32:
        return None
    try:
        import ai_usage
        ai_usage.record("mai_embed", "gemini/" + EMBED_MODEL, {"input_tokens": max(1, len(str(text)) // 3)})
    except Exception:
        pass
    return v
