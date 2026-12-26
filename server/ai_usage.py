"""Theo dõi chi phí AI (Anthropic / Claude) và cảnh báo ngân sách — trang /admin #/aicost.

Mỗi lần máy chủ gọi Claude (Mai web/app, Mai kiosk, soạn nháp, đọc tài liệu, thu thập sự kiện, lịch chiếu phim, đọc poster)
được ghi một dòng vào bảng ai_usage: chức năng, model, token vào/ra, token đọc/ghi bộ nhớ đệm (prompt caching), số lượt tìm web,
và chi phí ước tính (USD) theo bảng giá niêm yết. Từ đó trang quản trị hiện chi phí theo ngày / chức năng / model,
so với ngân sách tháng, và gửi email cảnh báo khi vượt các mốc (mặc định 50%, 80%, 100%).

Ngân sách (settings.ai_budget): monthly_usd, warn (danh sách %), emails, hard_stop (vượt 100% thì tạm dừng gọi AI:
kiosk dùng bộ não tại máy, web báo Mai tạm nghỉ), kb_first (Mai web trả lời thẳng từ kho khi khớp chắc, không gọi AI).
Model theo chức năng (settings.ai_models): {"chat": "claude-haiku-5-5", ...} — đổi được trong /admin không cần triển khai lại.

Số liệu chính thức của Anthropic (đúng với hoá đơn, trễ vài giờ): đặt ANTHROPIC_ADMIN_KEY (khoá Admin sk-ant-admin… tạo ở
platform.claude.com → Settings → Admin keys) thì trang quản trị đọc thêm Usage & Cost Analytics API.

Bảng ai_usage chỉ được tạo khi XANH24_AI_USAGE=1 (SQL: server/migrations_main/0009_ai_usage.sql). Chưa bật thì mọi lệnh ghi
bị bỏ qua, AI vẫn chạy bình thường.
"""
import calendar
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import connect, ex, get_setting, now, q, set_setting

aiu = Blueprint("ai_usage", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_usage(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at INTEGER NOT NULL,
  feature TEXT DEFAULT '',
  model TEXT DEFAULT '',
  input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0,
  cache_read INTEGER DEFAULT 0,
  cache_write INTEGER DEFAULT 0,
  web_searches INTEGER DEFAULT 0,
  usd REAL DEFAULT 0,
  ok INTEGER DEFAULT 1,
  note TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ai_usage_at ON ai_usage(at)
"""

FEATURES = {
    "mai_web": "Mai trên web/app (xanh24.com/guest)",
    "mai_tone": "Mai nói lại câu soạn sẵn cho tự nhiên (thời tiết, quanh đây…)",
    "mai_travel": "Mai tư vấn du lịch (điểm đến)",
    "mai_travel_brief": "Bản tin điểm đến du lịch (tìm web, lưu 3 ngày)",
    "mai_stay_plan": "Mai lên lịch trình du lịch (khách sạn + tour)",
    "mai_kiosk": "Mai trên màn hình toà nhà",
    "mai_news": "Mai đọc báo, kể lại tin thời sự (mỗi giờ)",
    "mai_draft": "Soạn nháp câu chưa trả lời (tìm web)",
    "mai_doc": "Đọc tài liệu đào tạo",
    "events": "Thu thập sự kiện tự động",
    "cinema": "Lịch chiếu phim",
    "campus_news": "Tin của trường trên kiosk trường học",
    "mai_cards_img": "Duyệt ảnh thẻ foodtour",
    "go_design": "Đọc thiết kế poster (Go!)",
    "ad_review": "Rà quảng cáo tải lên (logo AI + nội dung)",
    "mai_voice": "Hỏi Mai bằng giọng nói (dự phòng Whisper)",
    "mai_tts": "Mai đọc câu trả lời (giọng nữ miền Bắc)",
    "mai_shop": "Mai tìm & so sánh hàng cho khách (tìm web)",
    "malls": "Viết bài trung tâm thương mại (7 ngày/lần)",
    "poi_enrich": "Viết bài địa điểm bản đồ (6 tiếng/lần)",
    "mai_cache": "Kho hỏi–đáp: trả lời lại câu tương tự (không gọi AI)",
    "mai_embed": "Kho hỏi–đáp: tính nghĩa câu hỏi (Gemini Embedding)",
    "mai_kpi": "Báo cáo KPI hằng ngày của Mai",
    "mai_exam": "Chấm bộ đề kiểm tra Mai",
    "mai_comment": "Mai trả lời bình luận YouTube",
    "film_studio": "Xưởng phim AI: nghĩ ý tưởng, viết kịch bản",
    "game_studio": "Xưởng game AI: kịch bản, chấm điểm, lập trình",
    "": "Khác",
}

# USD / 1 triệu token: (vào, ra, đọc cache, ghi cache 5 phút). Bảng giá niêm yết Anthropic 11/2026; sửa ở đây khi giá đổi.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20, 10.0),
    "claude-opus-5-6": (4.0, 20.0, 0.20, 5.0),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10, 2.5),
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25),
    "claude-opus-4-8": (5.0, 25.0, 0.50, 6.25),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30, 3.75),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-haiku-4-5": (1.0, 5.0, 0.10, 1.25),
    # Engine khác (server/ai_provider.py), giá bậc trả phí 12/2026; Gemini có bậc miễn phí nhưng vẫn tính theo giá trả phí cho an toàn
    "gemini/gemini-3.5-flash-lite": (0.30, 2.50, 0.03, 0.0),
    "gemini/gemini-3.1-flash-lite": (0.25, 1.50, 0.025, 0.0),
    "gemini/gemini-3.8-flash": (1.50, 7.50, 0.15, 0.0),
    "gemini/gemini-embedding-001": (0.15, 0.0, 0.0, 0.0),
    "gemini/": (1.50, 7.50, 0.15, 0.0),
    "groq/openai/gpt-oss-120b": (0.15, 0.60, 0.075, 0.0),
    "groq/openai/gpt-oss-20b": (0.075, 0.30, 0.0375, 0.0),
    "groq/": (0.80, 4.00, 0.40, 0.0),
    "qa-cache": (0.0, 0.0, 0.0, 0.0),
}
WEB_SEARCH_USD = 10.0 / 1000
MODELS = [("claude-haiku-5-5", "Haiku 5.5 — rẻ nhất ($0.10 / $0.50)"), ("claude-sonnet-5-5", "Sonnet 5.5 — cân bằng ($2 / $10)"),
          ("claude-opus-5-5", "Opus 5.5 — mạnh ($4 / $20)"),
          ("claude-sonnet-5-6", "Sonnet 5.6 — cân bằng, mới ($2 / $10)"), ("claude-opus-5-6", "Opus 5.6 — mới nhất, mạnh nhất ($4 / $20)")]
try:
    from ai_provider import EXTRA_MODELS as _EXTRA
    MODELS = MODELS + list(_EXTRA)
except Exception:  # pragma: no cover
    pass
MODEL_KEYS = {"chat": "Mai trả lời (web + kiosk)", "chat_hard": "Mai câu khó (lịch trình, so sánh, giải thích, nhiều lượt)", "doc": "Đọc tài liệu & soạn nháp", "events": "Thu thập sự kiện", "images": "Duyệt ảnh thẻ foodtour",
              "shop": "Mai tìm & so sánh hàng (có tìm web)", "kpi": "Báo cáo KPI hằng ngày của Mai", "film": "Xưởng phim AI: viết kịch bản", "game": "Xưởng game AI: kịch bản và lập trình", "news": "Mai kể tin thời sự",
              "ads": "Rà quảng cáo tải lên (logo AI + nội dung)"}


def enabled():
    return os.environ.get("XANH24_AI_USAGE", "").strip() == "1"


def init_usage(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Chi phí AI: bảng ai_usage sẵn sàng)")
    return True


def price_of(model):
    m = str(model or "")
    for k in sorted(PRICES, key=len, reverse=True):  # "claude-opus-5-5" trước "claude-opus-5"
        if m.startswith(k):
            return PRICES[k]
    return PRICES["claude-opus-5-5"]


def cost(model, usage):
    u = usage or {}
    pi, po, pr, pw = price_of(model)
    tok = lambda k: int(u.get(k) or 0)
    web = int(((u.get("server_tool_use") or {}).get("web_search_requests")) or 0)
    if str(model or "").startswith("claude-haiku-5-5") and tok("input_tokens") + tok("cache_read_input_tokens") + tok("cache_creation_input_tokens") > 100_000:
        pi, po, pr, pw = pi * 5, po * 5, pr * 5, pw * 5  # Haiku 5.5: lời nhắc trên 100.000 token tính giá gấp 5
    return (tok("input_tokens") * pi + tok("output_tokens") * po + tok("cache_read_input_tokens") * pr
            + tok("cache_creation_input_tokens") * pw) / 1e6 + web * WEB_SEARCH_USD


# ------------------------------------------------------------------ cài đặt (đọc lại tối đa mỗi 30 giây)
_cfg = {"t": 0, "budget": {}, "models": {}}
_lock = threading.Lock()

DEFAULT_BUDGET = {"monthly_usd": 0, "warn": [50, 80, 100], "emails": [], "hard_stop": False, "kb_first": False,
                  "qa_cache": True, "qa_sim": 0.93}


def _load(force=False):
    if force or time.time() - _cfg["t"] > 30:
        try:
            b = get_setting("ai_budget", {}) or {}
            m = get_setting("ai_models", {}) or {}
            fb = get_setting("ai_fallback", []) or []
        except Exception:
            b, m, fb = {}, {}, []
        with _lock:
            _cfg.update(t=time.time(), budget=dict(DEFAULT_BUDGET, **(b if isinstance(b, dict) else {})),
                        models=m if isinstance(m, dict) else {}, fallback=[x for x in fb if x in dict(MODELS)] if isinstance(fb, list) else [])
    return _cfg


def budget():
    return dict(_load()["budget"])


def model_for(key, default):
    """Model cho một nhóm chức năng: cài trong /admin (settings.ai_models) > mặc định truyền vào (biến môi trường)."""
    m = (_load()["models"] or {}).get(key)
    return m if m in dict(MODELS) else default


def fallback_order():
    """Thứ tự model dự phòng khi model chính lỗi (settings.ai_fallback). [] = mặc định ai_provider.FALLBACK_DEFAULT."""
    return list(_load().get("fallback") or [])


# ------------------------------------------------------------------ ghi nhận + ngân sách
def _month_start(t=None):
    tm = time.gmtime(int(t or time.time()) + 7 * 3600)  # giờ Hà Nội
    return calendar.timegm((tm.tm_year, tm.tm_mon, 1, 0, 0, 0)) - 7 * 3600


def _day_start(t=None):
    t = int(t or time.time())
    return t - (t + 7 * 3600) % 86400


def _month_key(t=None):
    return time.strftime("%Y-%m", time.gmtime(int(t or time.time()) + 7 * 3600))


_spent = {"t": 0, "usd": 0.0}


def spent_month(force=False):
    if not enabled():
        return 0.0
    if force or time.time() - _spent["t"] > 30:
        try:
            r = q("SELECT COALESCE(SUM(usd),0) AS s FROM ai_usage WHERE at>=?", (_month_start(),), one=True)
            _spent.update(t=time.time(), usd=float(r["s"] or 0))
        except Exception as e:
            print(f"  (chi phí AI: không đọc được ai_usage: {type(e).__name__})")
            _spent["t"] = time.time()
    return _spent["usd"]


def blocked():
    """True khi đã bật "dừng khi hết ngân sách" và chi phí tháng này đã chạm ngân sách."""
    b = budget()
    lim = float(b.get("monthly_usd") or 0)
    return bool(enabled() and b.get("hard_stop") and lim > 0 and spent_month() >= lim)


def record(feature, model, usage, ok=True, note="", usd=None):
    """Ghi một lần gọi AI. Không bao giờ ném lỗi ra ngoài (AI vẫn chạy khi ghi lỗi).
    [usd] cho dịch vụ không tính theo token (VD nhận dạng giọng nói tính theo giây âm thanh)."""
    if not enabled():
        return None
    try:
        u = usage or {}
        usd = cost(model, u) if usd is None else float(usd)
        web = int(((u.get("server_tool_use") or {}).get("web_search_requests")) or 0)
        ex("INSERT INTO ai_usage(at,feature,model,input_tokens,output_tokens,cache_read,cache_write,web_searches,usd,ok,note) "
           "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
           (now(), str(feature or "")[:40], str(model or "")[:60], int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0),
            int(u.get("cache_read_input_tokens") or 0), int(u.get("cache_creation_input_tokens") or 0), web, round(usd, 6),
            1 if ok else 0, str(note or "")[:200]))
        _spent["usd"] += usd
        check_alerts()
        return usd
    except Exception as e:
        print(f"  (chi phí AI: không ghi được: {type(e).__name__}: {e})")
        return None


def check_alerts():
    """Gửi email khi chi phí tháng vượt các mốc % ngân sách (mỗi mốc một lần mỗi tháng)."""
    b = budget()
    lim = float(b.get("monthly_usd") or 0)
    if lim <= 0:
        return []
    spent = spent_month()
    pct = spent / lim * 100
    mk = _month_key()
    st = get_setting("ai_budget_state", {}) or {}
    if st.get("month") != mk:
        st = {"month": mk, "sent": []}
    due = [p for p in sorted(int(x) for x in b.get("warn") or [] if str(x).isdigit()) if pct >= p and p not in st["sent"]]
    if not due:
        return []
    p = due[-1]
    st["sent"] = sorted(set(st["sent"]) | set(due))
    set_setting("ai_budget_state", st)
    msg = (f"Chi phí AI (Claude) tháng {mk} đã đạt ${spent:,.2f}, tức {pct:.0f}% ngân sách ${lim:,.2f}."
           + (" Đã bật dừng khi hết ngân sách: Mai tạm trả lời bằng kho có sẵn, không gọi AI đến hết tháng."
              if b.get("hard_stop") and pct >= 100 else ""))
    print(f"[ai_usage] CẢNH BÁO NGÂN SÁCH {p}%: {msg}", flush=True)
    sent_to = []
    for to in b.get("emails") or []:
        try:
            import go_mail
            go_mail.deliver(to, f"[Xanh24] Chi phí AI đã đạt {p}% ngân sách tháng",
                            msg + "\n\nXem chi tiết: " + go_mail.public_url().rstrip("/") + "/admin/#/aicost")
            sent_to.append(to)
        except Exception as e:
            print(f"  (chi phí AI: không gửi được email cảnh báo tới {to}: {type(e).__name__})")
    try:
        ex("INSERT INTO audit(user_id,username,action,entity,entity_id,detail,ip,at) VALUES(?,?,?,?,?,?,?,?)",
           (None, "system", "ai.budget.alert", "settings", "ai_budget",
            json.dumps({"pct": p, "spent": round(spent, 2), "limit": lim, "emails": sent_to}, ensure_ascii=False), "", now()))
    except Exception:
        pass
    return due


# ------------------------------------------------------------------ tài khoản Anthropic hết tiền (credit)
_credit = {"low": None, "mail": 0.0}
CREDIT_MAIL_EVERY = 6 * 3600


def is_credit_error(msg):
    """Anthropic trả 400 "Your credit balance is too low..." khi tài khoản API hết tiền nạp trước."""
    m = str(msg or "").lower()
    return "credit balance" in m or "purchase credits" in m


def credit_low(msg=""):
    """Ghi nhận tài khoản Anthropic hết tiền: hiện cảnh báo đỏ trên trang Chi phí AI, gửi email (tối đa 6 giờ một lần)."""
    t = now()
    try:
        st = get_setting("ai_credit", {}) or {}
        first = not st.get("since")
        st = {"since": st.get("since") or t, "last": t, "mailed": st.get("mailed") or 0}
        if t - float(st["mailed"] or 0) >= CREDIT_MAIL_EVERY and t - _credit["mail"] >= CREDIT_MAIL_EVERY:
            st["mailed"] = t
            _credit["mail"] = t
            text = ("Tài khoản Anthropic (Claude API) của Xanh24 đã hết tiền nạp trước. Mai trên web đang không trả lời được bằng AI "
                    "(chỉ trả lời từ kho dữ liệu có sẵn), đọc tài liệu và thu thập sự kiện cũng dừng.\n\n"
                    "Cách mở lại: vào https://console.anthropic.com/settings/billing → Buy credits (nạp tiền), "
                    "có thể bật Auto-reload để không bị dừng lần sau. Không cần đổi gì trên Vercel.")
            print(f"[ai_usage] HẾT TIỀN ANTHROPIC: {str(msg)[:160]}", flush=True)
            for to in budget().get("emails") or []:
                try:
                    import go_mail
                    go_mail.deliver(to, "[Xanh24] Tài khoản Claude API hết tiền — Mai đang ngừng trả lời", text
                                    + "\n\nXem: " + go_mail.public_url().rstrip("/") + "/admin/#/aicost")
                except Exception as e:
                    print(f"  (chi phí AI: không gửi được email hết tiền tới {to}: {type(e).__name__})")
        set_setting("ai_credit", st)
        _credit["low"] = True
        if first:
            try:
                ex("INSERT INTO audit(user_id,username,action,entity,entity_id,detail,ip,at) VALUES(?,?,?,?,?,?,?,?)",
                   (None, "system", "ai.credit.low", "settings", "ai_credit", json.dumps({"msg": str(msg)[:200]}), "", t))
            except Exception:
                pass
    except Exception as e:
        print(f"  (chi phí AI: không ghi được trạng thái hết tiền: {type(e).__name__}: {e})")


def credit_ok():
    """Gọi AI thành công → xoá cảnh báo hết tiền (nếu có). Chỉ đọc CSDL một lần mỗi tiến trình."""
    if _credit["low"] is False:
        return
    try:
        if _credit["low"] is None:
            _credit["low"] = bool((get_setting("ai_credit", {}) or {}).get("since"))
        if _credit["low"]:
            set_setting("ai_credit", {})
            _credit["low"] = False
    except Exception:
        pass


# ------------------------------------------------------------------ số liệu chính thức từ Anthropic (Admin API)
def admin_key():
    return (os.environ.get("ANTHROPIC_ADMIN_KEY") or "").strip()


def official_cost(days=31):
    """Chi phí theo ngày & model từ Usage and Cost Analytics API (USD). Cần ANTHROPIC_ADMIN_KEY."""
    key = admin_key()
    if not key:
        return {"configured": False}
    t = int(time.time())
    end = t - t % 3600
    start = end - min(31, max(1, int(days))) * 86400
    start -= start % 86400
    iso = lambda x: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x))
    params = [("starting_at", iso(start)), ("ending_at", iso(end)), ("time_bucket_width", "1d"), ("group_by[]", "model"),
              ("order_by", "time"), ("limit", "100")]
    rows, page, refreshed = [], None, None
    for _ in range(10):
        p = params + ([("page", page)] if page else [])
        req = urllib.request.Request("https://api.anthropic.com/v1/organizations/analytics/cost?" + urllib.parse.urlencode(p),
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                              "anthropic-beta": "analytics-usage-cost-2026-08-24", "User-Agent": "Xanh24Admin/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                j = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            return {"configured": True, "error": f"Anthropic trả lỗi {e.code}: {msg}"}
        except Exception as e:
            return {"configured": True, "error": f"Không gọi được Anthropic ({type(e).__name__})"}
        refreshed = j.get("data_refreshed_at") or refreshed
        for x in j.get("data") or []:
            c = x.get("cost") or {}
            rows.append({"day": (x.get("starting_at") or "")[:10], "model": (x.get("group") or {}).get("model") or "khác",
                         "usd": round(float(c.get("amount") or 0) / 100, 4), "requests": int(c.get("requests") or 0)})
        if not j.get("has_more") or not j.get("next_page"):
            break
        page = j["next_page"]
    by_day, by_model = {}, {}
    for r in rows:
        by_day[r["day"]] = by_day.get(r["day"], 0) + r["usd"]
        by_model[r["model"]] = by_model.get(r["model"], 0) + r["usd"]
    return {"configured": True, "refreshed_at": refreshed, "total": round(sum(by_day.values()), 4),
            "by_day": [{"day": k, "usd": round(v, 4)} for k, v in sorted(by_day.items())],
            "by_model": sorted(({"model": k, "usd": round(v, 4)} for k, v in by_model.items()), key=lambda x: -x["usd"])}


# ------------------------------------------------------------------ API quản trị
@aiu.route("/api/admin/ai/usage")
@require("users.manage")
def admin_usage():
    _load(force=True)
    b = budget()
    out = {"enabled": enabled(), "budget": b, "models": _cfg["models"], "model_choices": MODELS, "model_keys": MODEL_KEYS,
           "features": FEATURES, "admin_key": bool(admin_key()), "credit": get_setting("ai_credit", {}) or {},
           "defaults": {"chat": os.environ.get("MAI_CHAT_MODEL") or os.environ.get("MAI_AI_MODEL") or "claude-opus-5-5",
                        "doc": os.environ.get("MAI_AI_MODEL") or "claude-opus-5-5",
                        "events": os.environ.get("EVENTS_AI_MODEL") or os.environ.get("MAI_AI_MODEL") or "claude-opus-5-5",
                        "images": os.environ.get("MAI_IMG_MODEL") or "claude-haiku-5-5",
                        "ads": os.environ.get("AD_REVIEW_MODEL") or "claude-opus-5-6",
                        "game": os.environ.get("GAMES_AI_MODEL") or "claude-sonnet-5-6",
                        "film": os.environ.get("STUDIO_AI_MODEL") or "claude-sonnet-5-6",
                        "news": os.environ.get("NEWS_AI_MODEL") or "claude-haiku-5-5",
                        "shop": "giống Mai trả lời", "chat_hard": "giống Mai trả lời"}}
    try:
        import ai_provider
        import mai_qa
        out.update(engines=ai_provider.status(), fallback=_cfg.get("fallback") or [], fallback_default=ai_provider.FALLBACK_DEFAULT,
                   qa={"enabled": mai_qa.enabled(), "on": bool(b.get("qa_cache", True)), "sim": float(b.get("qa_sim") or 0.93),
                       "embed": bool(ai_provider.key_of("gemini"))})
    except Exception as e:
        print(f"  (chi phí AI: {type(e).__name__}: {e})")
    if not enabled():
        return jsonify(out)
    days = max(1, min(90, int(request.args.get("days") or 30)))
    t, ms, ds = now(), _month_start(), _day_start()
    since = min(ms, ds - (days - 1) * 86400)
    rows = q("SELECT at, feature, model, input_tokens, output_tokens, cache_read, cache_write, web_searches, usd, ok "
             "FROM ai_usage WHERE at>=? ORDER BY at", (since,))

    def agg(rs):
        return {"calls": len(rs), "usd": round(sum(r["usd"] or 0 for r in rs), 4), "in": sum(r["input_tokens"] or 0 for r in rs),
                "out": sum(r["output_tokens"] or 0 for r in rs), "cache_read": sum(r["cache_read"] or 0 for r in rs),
                "cache_write": sum(r["cache_write"] or 0 for r in rs), "web": sum(r["web_searches"] or 0 for r in rs),
                "errors": sum(1 for r in rs if not r["ok"])}

    month = [r for r in rows if r["at"] >= ms]
    today = [r for r in rows if r["at"] >= ds]
    window = [r for r in rows if r["at"] >= ds - (days - 1) * 86400]
    by_day = {}
    for r in window:
        k = time.strftime("%Y-%m-%d", time.gmtime(r["at"] + 7 * 3600))
        by_day.setdefault(k, []).append(r)
    group = lambda rs, key: sorted(({"key": k, **agg([r for r in rs if (r[key] or "") == k])} for k in {(r[key] or "") for r in rs}),
                                   key=lambda x: -x["usd"])
    m_usd = sum(r["usd"] or 0 for r in month)
    day_of_month = max(1, (t - ms) // 86400 + 1)
    out.update(month=agg(month), today=agg(today), window=agg(window), days=days,
               by_day=[{"day": k, **agg(v)} for k, v in sorted(by_day.items())],
               by_feature=group(month, "feature"), by_model=group(month, "model"),
               forecast=round(m_usd / day_of_month * 30, 2),
               per_answer=round(sum(r["usd"] or 0 for r in month if r["feature"] in ("mai_web", "mai_kiosk"))
                                / max(1, sum(1 for r in month if r["feature"] in ("mai_web", "mai_kiosk"))), 5),
               recent=[{"at": r["at"], "feature": r["feature"], "model": r["model"], "in": r["input_tokens"], "out": r["output_tokens"],
                        "cache_read": r["cache_read"], "usd": round(r["usd"] or 0, 5), "ok": r["ok"]} for r in rows[-40:][::-1]],
               blocked=blocked(), state=get_setting("ai_budget_state", {}) or {})
    try:
        import mai_qa
        out["qa"].update(month=mai_qa.stats(ms), today=mai_qa.stats(ds))
    except Exception as e:
        print(f"  (chi phí AI: thống kê kho hỏi–đáp: {type(e).__name__}: {e})")
    return jsonify(out)


@aiu.route("/api/admin/ai/official")
@require("users.manage")
def admin_official():
    return jsonify(official_cost(int(request.args.get("days") or 31)))


@aiu.route("/api/admin/ai/budget", methods=["PUT"])
@require("users.manage")
def admin_budget():
    d = request.get_json(silent=True) or {}
    try:
        lim = max(0.0, min(100000.0, float(d.get("monthly_usd") or 0)))
    except (TypeError, ValueError):
        return jsonify(error="Ngân sách không hợp lệ"), 400
    warn = sorted({int(x) for x in (d.get("warn") or []) if str(x).strip().isdigit() and 1 <= int(x) <= 200})
    emails = [e.strip() for e in (d.get("emails") or []) if isinstance(e, str) and "@" in e and len(e) < 120][:5]
    old_b = budget()
    try:
        sim = float(d.get("qa_sim", old_b.get("qa_sim") or 0.93))
    except (TypeError, ValueError):
        sim = 0.93
    b = {"monthly_usd": lim, "warn": warn or [50, 80, 100], "emails": emails, "hard_stop": bool(d.get("hard_stop")),
         "kb_first": bool(d.get("kb_first")), "qa_cache": bool(d.get("qa_cache", old_b.get("qa_cache", True))),
         "qa_sim": round(max(0.85, min(0.99, sim)), 3)}
    set_setting("ai_budget", b)
    if "fallback" in d:
        fb = []
        for m in d.get("fallback") or []:
            if m in dict(MODELS) and m not in fb:
                fb.append(m)
        set_setting("ai_fallback", fb[:5])
    if "models" in d:
        models = {k: v for k, v in (d.get("models") or {}).items() if k in MODEL_KEYS and v in dict(MODELS)}
        set_setting("ai_models", models)
    else:
        models = get_setting("ai_models", {}) or {}
    old = get_setting("ai_budget_state", {}) or {}
    if old.get("month") == _month_key():  # đổi ngân sách: tính lại các mốc đã gửi theo ngân sách mới
        spent = spent_month(force=True)
        old["sent"] = [p for p in old.get("sent") or [] if lim > 0 and spent / lim * 100 >= p]
        set_setting("ai_budget_state", old)
    _load(force=True)
    audit("ai.budget", "settings", "ai_budget", dict(b, models=models, fallback=_cfg.get("fallback")))
    return jsonify(ok=True, budget=b, models=models, fallback=_cfg.get("fallback"))
