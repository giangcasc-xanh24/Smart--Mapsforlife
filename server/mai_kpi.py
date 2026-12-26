"""KPI của Mai + báo cáo kinh doanh hằng ngày + bài học đưa ngược vào "não" Mai.

Giang 16/12/2026: "tạo ra bộ KPI để liên tục thúc ép bộ não Mai học, tìm kiếm thông tin, phát triển cảm xúc khi chăm sóc khách
hàng, học các phương pháp sale hiệu quả nhất … hiệu quả kinh tế tạo ra từ kết quả kinh doanh cao hơn. Hàng ngày Mai cần lập báo
cáo kinh doanh, các vấn đề cần rút kinh nghiệm, tự động gửi về trang quản trị để review, sửa đổi, quản lý."

Vòng lặp mỗi ngày:
1. Đo (collect): đọc dữ liệu thật của ngày (giờ Hà Nội) — các câu hỏi trong x24_guest_chats (web + phần kiosk khách mang sang điện
   thoại), câu chưa trả lời (sb_mai_questions), kiến thức mới (sb_mai_answers), 👍/👎 và lượt bấm thẻ bán hàng của khách, mời Mai
   nước (xu_gifts), nạp Xu (xu_topups), đơn quảng cáo Go! tạo từ Mai (partner.orders note "· Mai"), chi phí AI (ai_usage).
2. Chấm điểm 15 KPI chia 5 trụ cột (Học hỏi, Chăm sóc, Gần gũi, Bán hàng, Hiệu quả kinh tế) so với mục tiêu (sửa ở /admin).
3. AI đọc số liệu + các đoạn chat tiêu biểu (câu chưa trả lời, bị chê, có chào bán) rồi viết báo cáo: tóm tắt, điểm tốt, vấn đề cần
   rút kinh nghiệm, BÀI HỌC đề xuất (quy tắc ứng xử / bán hàng / chăm sóc) và KIẾN THỨC đề xuất (hỏi–đáp).
4. Quản trị viên xem, sửa, duyệt ở /admin #/maikpi. Bài học đã duyệt được nạp vào prompt của Mai (web và/hoặc kiosk) từ câu hỏi
   kế tiếp; kiến thức đã duyệt vào kho "Dữ liệu chung" như câu trả lời đã duyệt.

Báo cáo của hôm qua tự lập khi: cron /api/public/mai/kpi/cron (hoặc /api/public/mai/cron đang có) chạy, hoặc khi mở trang quản trị.
Email báo "báo cáo đã sẵn sàng" gửi tới danh sách trong cài đặt KPI.

Bảng mai_reports, mai_lessons chỉ được tạo khi XANH24_MAI_KPI=1 (SQL: server/migrations_main/0015_mai_kpi.sql). Chưa bật thì Mai
chạy như cũ; trang quản trị vẫn xem được số liệu trực tiếp của hôm nay.
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import connect, ex, get_setting, now, q, set_setting

kpi = Blueprint("mai_kpi", __name__)
ICT = timezone(timedelta(hours=7))

SCHEMA = """
CREATE TABLE IF NOT EXISTS mai_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL UNIQUE,
  metrics TEXT DEFAULT '{}',
  score INTEGER DEFAULT 0,
  summary TEXT DEFAULT '',
  body TEXT DEFAULT '{}',
  status TEXT DEFAULT 'draft',
  note TEXT DEFAULT '',
  model TEXT DEFAULT '',
  usd REAL DEFAULT 0,
  created_at INTEGER, updated_at INTEGER, reviewed_by TEXT DEFAULT '', reviewed_at INTEGER
);
CREATE TABLE IF NOT EXISTS mai_lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'rule',
  scope TEXT NOT NULL DEFAULT 'all',
  text TEXT DEFAULT '',
  why TEXT DEFAULT '',
  q TEXT DEFAULT '',
  a TEXT DEFAULT '',
  keywords TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'proposed',
  answer_id INTEGER,
  created_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS mai_lessons_s ON mai_lessons(status, scope)
"""

PILLARS = [
    ("learn", "Học hỏi & tìm thông tin", "Trả lời được nhiều hơn, học nhanh câu chưa biết"),
    ("care", "Cảm xúc & chăm sóc", "Khách hài lòng, thấy được quan tâm, muốn nói chuyện tiếp"),
    ("close", "Gần gũi khách", "Khách quay lại, Mai nhớ và hiểu từng người"),
    ("sale", "Bán hàng", "Gợi ý đúng lúc, khách bấm xem và đặt"),
    ("biz", "Hiệu quả kinh tế", "Doanh thu cao hơn, chi phí AI mỗi cuộc trò chuyện thấp hơn"),
]
# key, trụ cột, tên, đơn vị (%, n, vnd, usd, x), mục tiêu mặc định, cao hơn là tốt?, cách tính
KPIS = [
    ("answer_rate", "learn", "Tỉ lệ trả lời được", "%", 92, True, "Câu Mai trả lời được / tổng câu hỏi (trừ câu 'chưa có dữ liệu', từ chối, lỗi)"),
    ("unanswered_new", "learn", "Câu mới chưa trả lời được", "n", 5, False, "Câu hỏi mới vào hàng chờ 'Chưa có câu trả lời' trong ngày (web + kiosk)"),
    ("learned", "learn", "Kiến thức mới học được", "n", 5, True, "Câu trả lời mới được duyệt vào kho + câu chờ đã có lời đáp trong ngày"),
    ("like_rate", "care", "Tỉ lệ khách hài lòng (👍)", "%", 85, True, "👍 / (👍 + 👎) dưới câu trả lời; tính khi có ít nhất 3 lượt chấm"),
    ("gifts", "care", "Lượt khách mời Mai nước", "n", 3, True, "Khách dùng Xu mời Mai cốc nước (dấu hiệu khách quý Mai)"),
    ("depth", "care", "Số câu mỗi cuộc trò chuyện", "x", 4, True, "Trung bình số câu hỏi trong một cuộc trò chuyện có hoạt động trong ngày"),
    ("returning", "close", "Khách quay lại", "%", 30, True, "Tài khoản trò chuyện hôm nay đã từng trò chuyện với Mai trước đó"),
    ("member_share", "close", "Cuộc trò chuyện có tài khoản", "%", 50, True, "Cuộc trò chuyện gắn tài khoản (Mai biết tên, sở thích) / tổng"),
    ("notes", "close", "Điều Mai ghi nhớ về khách", "n", 5, True, "Số ghi chú sở thích / thói quen Mai rút ra từ lời khách"),
    ("offer_rate", "sale", "Tỉ lệ câu có gợi ý bán hàng", "%", 12, True, "Câu trả lời kèm thẻ quảng cáo Go!, so sánh hàng, foodtour/tour, bản tin du lịch có tour đối tác"),
    ("offer_ctr", "sale", "Tỉ lệ khách bấm thẻ bán hàng", "%", 15, True, "Lượt bấm thẻ / số thẻ đã hiện"),
    ("mai_orders", "sale", "Đơn quảng cáo Go! tạo từ Mai", "n", 1, True, "Chiến dịch Xanh24 Go! khách tạo sau khi bấm 'Đặt quảng cáo ngay' trong ô chat"),
    ("revenue_vnd", "biz", "Doanh thu qua Mai", "vnd", 500000, True, "Đơn Go! từ Mai đã thanh toán + tiền nạp Xu Go! trong ngày"),
    ("cost_per_conv", "biz", "Chi phí AI mỗi cuộc trò chuyện", "usd", 0.01, False, "Chi phí AI của Mai (web + kiosk) / số cuộc trò chuyện"),
    ("cache_rate", "biz", "Câu trả lời lại từ kho (không tốn AI)", "%", 20, True, "Lượt dùng lại kho hỏi–đáp / tổng lượt Mai trả lời"),
]
KPI_KEYS = {k[0] for k in KPIS}
LESSON_KINDS = {"care": "Chăm sóc & cảm xúc", "sale": "Bán hàng", "learn": "Tìm thông tin", "close": "Gần gũi", "rule": "Quy tắc chung",
                "knowledge": "Kiến thức (hỏi–đáp)"}
SCOPES = {"all": "Web + kiosk", "web": "Mai trên web/app", "kiosk": "Mai trên màn hình toà nhà"}
OFFER_KEYS = ("go_ad", "products", "shop", "tour", "cards", "travel", "stay")
CLICK_KINDS = ("go_ad", "shop", "tour", "stay", "link")
MAI_FEATURES = ("mai_web", "mai_kiosk", "mai_shop", "mai_embed", "mai_tts", "mai_voice")
MAX_LESSONS_IN_PROMPT = 20


def enabled():
    return os.environ.get("XANH24_MAI_KPI", "").strip() == "1"


def init_kpi(log=print):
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
    log("  (KPI Mai: bảng mai_reports, mai_lessons sẵn sàng)")
    return True


# ------------------------------------------------------------------ cài đặt
def cfg():
    c = get_setting("mai_kpi_cfg", {}) or {}
    t = {k[0]: k[4] for k in KPIS}
    for k, v in (c.get("targets") or {}).items():
        if k in t:
            try:
                t[k] = float(v)
            except (TypeError, ValueError):
                pass
    return {"targets": t, "emails": [e for e in (c.get("emails") or []) if isinstance(e, str) and "@" in e][:5],
            "ai": c.get("ai", True) is not False, "auto_lessons": bool(c.get("auto_lessons", False))}


# ------------------------------------------------------------------ ngày (giờ Hà Nội)
def today():
    return datetime.now(ICT).strftime("%Y-%m-%d")


def yesterday():
    return (datetime.now(ICT) - timedelta(days=1)).strftime("%Y-%m-%d")


def day_range(day):
    d = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=ICT)
    return int(d.timestamp()), int((d + timedelta(days=1)).timestamp())


def _valid_day(day):
    try:
        datetime.strptime(str(day or ""), "%Y-%m-%d")
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------ đo
def _safe(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"  (KPI Mai: {getattr(fn, '__name__', 'đo')} lỗi {type(e).__name__}: {e})")
        return default


def _jl(s, default):
    try:
        v = json.loads(s or "")
        return v if isinstance(v, type(default)) else default
    except (TypeError, ValueError):
        return default


def _chats(a, b):
    """Các câu hỏi trong khoảng [a, b) từ x24_guest_chats → (exchanges, convs). Mỗi exchange giữ đủ để chấm KPI + làm mẫu cho AI."""
    import x24_guest
    if not x24_guest.enabled():
        return [], []
    rows = q("SELECT id, token, building, account_id, source, msgs, created_at FROM x24_guest_chats WHERE updated_at>=? ORDER BY id DESC LIMIT 5000", (a,))
    exs, convs = [], []
    for r in rows:
        msgs = _jl(r["msgs"], [])
        mine = [m for m in msgs if isinstance(m, dict) and a <= int(m.get("t") or 0) < b]
        if not mine:
            continue
        earlier = any(isinstance(m, dict) and int(m.get("t") or 0) < a for m in msgs)
        convs.append({"id": r["id"], "account": r["account_id"], "n": len(mine), "src": r["source"], "earlier": earlier,
                      "building": r["building"]})
        for m in mine:
            exs.append({"chat": r["id"], "token": r["token"], "account": r["account_id"], "building": r["building"],
                        "src": m.get("src") or "web", "q": str(m.get("q") or ""), "a": str(m.get("a") or ""),
                        "k": str(m.get("k") or ""), "t": int(m.get("t") or 0), "fb": m.get("fb"), "clk": m.get("clk") or [],
                        "out": [x for x in (m.get("out") or []) if isinstance(x, dict) and x.get("h")],
                        "offer": [k for k in OFFER_KEYS if m.get(k)], "learn": m.get("learn") or [], "it": m.get("it") or ""})
    return exs, convs


def _returning(accounts, a):
    accounts = [x for x in accounts if x]
    if not accounts:
        return 0
    n = 0
    for acc in accounts[:500]:
        r = q("SELECT 1 FROM x24_guest_chats WHERE account_id=? AND created_at<? LIMIT 1", (acc, a), one=True)
        n += 1 if r else 0
    return n


def _questions(a, b):
    import sb_mai
    if not sb_mai.enabled():
        return {"new": 0, "closed": 0, "top": []}
    new = q("SELECT COUNT(*) AS n FROM sb_mai_questions WHERE kind='unanswered' AND created_at>=? AND created_at<?", (a, b), one=True)["n"]
    closed = q("SELECT COUNT(*) AS n FROM sb_mai_questions WHERE kind IN ('unanswered','ai') AND status IN ('approved','covered') "
               "AND updated_at>=? AND updated_at<?", (a, b), one=True)["n"]
    added = q("SELECT COUNT(*) AS n FROM sb_mai_answers WHERE created_at>=? AND created_at<?", (a, b), one=True)["n"]
    top = [dict(question=r["question"], hits=r["hits"], building=r["building"]) for r in
           q("SELECT question, hits, building FROM sb_mai_questions WHERE kind='unanswered' AND status IN ('new','drafted') AND last_at>=? "
             "ORDER BY hits DESC, last_at DESC LIMIT 12", (a,))]
    return {"new": new, "closed": closed, "added": added, "top": top}


def _usage(a, b):
    import ai_usage
    if not ai_usage.enabled():
        return {"usd": 0.0, "calls": 0, "cache_hits": 0, "kiosk_calls": 0, "web_calls": 0, "on": False}
    ph = ",".join("?" * len(MAI_FEATURES))
    r = q(f"SELECT COALESCE(SUM(usd),0) AS usd, COUNT(*) AS n FROM ai_usage WHERE at>=? AND at<? AND feature IN ({ph})", (a, b, *MAI_FEATURES), one=True)
    per = {x["feature"]: x["n"] for x in q("SELECT feature, COUNT(*) AS n FROM ai_usage WHERE at>=? AND at<? AND feature IN ('mai_web','mai_kiosk','mai_cache') "
                                             "GROUP BY feature", (a, b))}
    return {"usd": float(r["usd"] or 0), "calls": int(r["n"] or 0), "cache_hits": per.get("mai_cache", 0), "kiosk_calls": per.get("mai_kiosk", 0),
            "web_calls": per.get("mai_web", 0), "on": True}


def _xu(a, b):
    import tui_xu
    if not tui_xu.enabled():
        return {"gifts": 0, "gift_xu": 0, "topup_vnd": 0, "topups": 0}
    gf = q("SELECT COUNT(*) AS n, COALESCE(SUM(xu_cost),0) AS x FROM xu_gifts WHERE created_at>=? AND created_at<?", (a, b), one=True)
    tp = q("SELECT COUNT(*) AS n, COALESCE(SUM(amount_vnd),0) AS v FROM xu_topups WHERE status='PAID' AND paid_at>=? AND paid_at<?", (a, b), one=True)
    return {"gifts": int(gf["n"] or 0), "gift_xu": int(gf["x"] or 0), "topup_vnd": int(tp["v"] or 0), "topups": int(tp["n"] or 0)}


def _orders(a, b):
    """Đơn quảng cáo Xanh24 Go! tạo từ ô chat Mai (note '· Mai', xem go_routes) — CSDL đối tác (schema partner)."""
    try:
        from modules.partner import _connect, _dsn
    except Exception:
        return {"created": 0, "paid": 0, "paid_vnd": 0, "all_created": 0, "on": False}
    dsn = _dsn()
    if not dsn:
        return {"created": 0, "paid": 0, "paid_vnd": 0, "all_created": 0, "on": False}
    ta, tb = datetime.fromtimestamp(a, ICT), datetime.fromtimestamp(b, ICT)
    with _connect(dsn) as c, c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FILTER (WHERE note LIKE %s), COUNT(*) FROM partner.orders WHERE created_at>=%s AND created_at<%s",
                    ("%· Mai%", ta, tb))
        created, all_created = cur.fetchone()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(amount_vnd),0) FROM partner.orders WHERE note LIKE %s AND paid_at>=%s AND paid_at<%s",
                    ("%· Mai%", ta, tb))
        paid, paid_vnd = cur.fetchone()
    return {"created": int(created or 0), "paid": int(paid or 0), "paid_vnd": int(paid_vnd or 0), "all_created": int(all_created or 0), "on": True}


def collect(day):
    """Số liệu thô + giá trị 15 KPI của một ngày (giờ Hà Nội)."""
    a, b = day_range(day)
    exs, convs = _safe(lambda: _chats(a, b), ([], []))
    qs = _safe(lambda: _questions(a, b), {"new": 0, "closed": 0, "added": 0, "top": []})
    us = _safe(lambda: _usage(a, b), {"usd": 0.0, "calls": 0, "cache_hits": 0, "kiosk_calls": 0, "web_calls": 0, "on": False})
    xu = _safe(lambda: _xu(a, b), {"gifts": 0, "gift_xu": 0, "topup_vnd": 0, "topups": 0})
    od = _safe(lambda: _orders(a, b), {"created": 0, "paid": 0, "paid_vnd": 0, "all_created": 0, "on": False})
    accounts = sorted({c["account"] for c in convs if c["account"]})
    ret = _safe(lambda: _returning(accounts, a), 0)
    n = len(exs)
    bad = sum(1 for e in exs if e["k"] in ("unknown", "refused", "error"))
    up = sum(1 for e in exs if e["fb"] == 1)
    down = sum(1 for e in exs if e["fb"] == -1)
    offers = sum(len(e["offer"]) for e in exs)
    offered = sum(1 for e in exs if e["offer"])
    clicks = sum(len([c for c in e["clk"] if c in CLICK_KINDS and c != "link"]) for e in exs)
    outs = {}
    for e in exs:
        for x in e["out"]:
            outs[x["h"]] = outs.get(x["h"], 0) + int(x.get("n") or 0)
    nconv = len(convs)
    # kiosk: câu hỏi trực tiếp trên màn hình (không mang sang điện thoại) chỉ thấy qua lượt gọi AI + câu chưa trả lời
    answered_total = n + us["kiosk_calls"]
    raw = {"questions": n, "questions_web": sum(1 for e in exs if e["src"] != "kiosk"), "kiosk_ai_calls": us["kiosk_calls"],
           "conversations": nconv, "accounts": len(accounts), "returning_accounts": ret, "bad": bad,
           "unknown": sum(1 for e in exs if e["k"] == "unknown"), "refused": sum(1 for e in exs if e["k"] == "refused"),
           "errors": sum(1 for e in exs if e["k"] == "error"), "fb_up": up, "fb_down": down, "offers": offers, "offered": offered,
           "offer_clicks": clicks, "go_ad_shown": sum(1 for e in exs if "go_ad" in e["offer"]),
           "go_ad_clicks": sum(1 for e in exs if "go_ad" in e["clk"]), "link_clicks": sum(1 for e in exs if "link" in e["clk"]),
           "notes": sum(len(e["learn"]) for e in exs), "unanswered_new": qs["new"], "unanswered_closed": qs["closed"],
           "answers_added": qs.get("added", 0), "ai_usd": round(us["usd"], 4), "ai_calls": us["calls"], "cache_hits": us["cache_hits"],
           "gifts": xu["gifts"], "gift_xu": xu["gift_xu"], "topup_vnd": xu["topup_vnd"], "topups": xu["topups"],
           "mai_orders": od["created"], "mai_orders_paid": od["paid"], "mai_orders_vnd": od["paid_vnd"], "go_orders_all": od["all_created"],
           "usage_on": us["on"], "orders_on": od["on"], "out_clicks": sum(outs.values()),
           "out_hosts": sorted(([h, n] for h, n in outs.items()), key=lambda x: (-x[1], x[0]))[:12]}
    val = {
        "answer_rate": round((n - bad) / n * 100, 1) if n else None,
        "unanswered_new": qs["new"],
        "learned": qs.get("added", 0) + qs["closed"],
        "like_rate": round(up / (up + down) * 100, 1) if up + down >= 3 else None,
        "gifts": xu["gifts"],
        "depth": round(n / nconv, 2) if nconv else None,
        "returning": round(ret / len(accounts) * 100, 1) if accounts else None,
        "member_share": round(sum(1 for c in convs if c["account"]) / nconv * 100, 1) if nconv else None,
        "notes": raw["notes"],
        "offer_rate": round(offered / n * 100, 1) if n else None,
        "offer_ctr": round(clicks / offers * 100, 1) if offers else None,
        "mai_orders": od["created"] if od["on"] else None,
        "revenue_vnd": od["paid_vnd"] + xu["topup_vnd"],
        "cost_per_conv": round(us["usd"] / max(1, nconv + us["kiosk_calls"]), 5) if us["on"] and (nconv or us["kiosk_calls"]) else None,
        "cache_rate": round(us["cache_hits"] / max(1, answered_total + us["cache_hits"]) * 100, 1) if us["on"] and (answered_total or us["cache_hits"]) else None,
    }
    return {"day": day, "raw": raw, "kpi": val, "top_unanswered": qs["top"]}, exs, convs


def score(metrics, targets=None):
    """Điểm 0–100 cho từng KPI, từng trụ cột và tổng. KPI chưa có số liệu (None) không tính."""
    targets = targets or cfg()["targets"]
    per, pil = {}, {}
    for key, p, _, _, _, higher, _ in KPIS:
        v, t = (metrics.get("kpi") or {}).get(key), targets.get(key)
        if v is None or not t and higher:
            continue
        if higher:
            s = min(1.0, float(v) / float(t))
        else:
            s = 1.0 if float(v) <= float(t) else (float(t) / float(v) if float(v) else 1.0)
        per[key] = round(max(0.0, s) * 100)
        pil.setdefault(p, []).append(per[key])
    pillars = {p: round(sum(v) / len(v)) for p, v in pil.items()}
    total = round(sum(pillars.values()) / len(pillars)) if pillars else 0
    return {"kpi": per, "pillars": pillars, "total": total}


# ------------------------------------------------------------------ AI viết báo cáo
REPORT_SYSTEM = """Bạn là trưởng nhóm huấn luyện của Mai — trợ lý AI chăm sóc khách hàng và bán hàng của Xanh24 (web/app xanh24.com và màn
hình kiosk ở sảnh toà nhà; dịch vụ: tư vấn sự kiện, ăn uống, địa điểm, du lịch Hà Nội; quảng cáo màn hình Xanh24 Go!; Túi Xu Go!; mua sắm).
Sứ mệnh cốt lõi của Mai với mọi điểm đến: tìm bài viết, ảnh, mùa đẹp; trò chuyện ấm áp, chia sẻ trải nghiệm; tư vấn đi lại, tour; rồi gợi ý
sản phẩm của đối tác đúng lúc, không ép.

Mỗi ngày bạn nhận SỐ LIỆU KPI (giá trị, mục tiêu, điểm 0–100) và MẪU HỘI THOẠI trong ngày. Hãy viết BÁO CÁO KINH DOANH NGÀY cho ban quản trị
và rút BÀI HỌC để Mai tốt hơn ngay từ ngày mai về 5 mặt: học hỏi & tìm thông tin, cảm xúc & chăm sóc, gần gũi khách, bán hàng, hiệu quả
kinh tế.

Nguyên tắc:
- Chỉ dựa trên số liệu và hội thoại được đưa; không bịa con số, không bịa sự việc. Ít dữ liệu thì nói rõ là ít dữ liệu.
- Bài học là QUY TẮC CỤ THỂ, làm được ngay, viết như lời dặn trực tiếp cho Mai (≤ 220 ký tự), có lý do gắn với một ví dụ trong ngày.
  VD: "Khi khách than mệt hoặc buồn, hỏi han một câu trước rồi mới gợi ý hoạt động; không chào bán trong câu đó."
  Không lặp lại bài học đã có trong BÀI HỌC ĐANG ÁP DỤNG. Không đề xuất trái các quy tắc an toàn (không bịa giá, giờ, địa chỉ, sự kiện).
- Kiến thức đề xuất: chỉ cho câu khách hỏi mà Mai chưa trả lời được và là kiến thức chung ổn định bạn chắc chắn đúng (không phải giá,
  giờ mở cửa, sự kiện, thông tin toà nhà). Không chắc thì bỏ qua — quản trị viên sẽ kiểm tra trước khi duyệt.
- Văn phong báo cáo: tiếng Việt, ngắn gọn, thẳng thắn, như báo cáo cho giám đốc.

Trả lời CHỈ một đối tượng JSON:
{"summary": "tóm tắt 3–5 câu: kết quả chính, điểm KPI, xu hướng",
 "wins": ["điều làm tốt (≤ 4)"],
 "issues": [{"title": "vấn đề cần rút kinh nghiệm", "detail": "vì sao, ảnh hưởng gì", "example": "trích câu khách / câu Mai"}],
 "lessons": [{"kind": "care|sale|learn|close|rule", "scope": "all|web|kiosk", "text": "lời dặn cho Mai", "why": "lý do + ví dụ"}],
 "knowledge": [{"q": "câu hỏi", "a": "câu trả lời ≤ 400 ký tự", "keywords": ["từ khoá"]}],
 "focus": "1–2 việc ưu tiên cho ngày mai (cho cả đội vận hành, VD bổ sung dữ liệu gì, sửa mục tiêu nào)"}
Tối đa 5 issues, 6 lessons, 5 knowledge."""


def _fmt_val(unit, v):
    if v is None:
        return "chưa có số liệu"
    if unit == "%":
        return f"{v}%"
    if unit == "vnd":
        return f"{int(v):,}đ".replace(",", ".")
    if unit == "usd":
        return f"${v}"
    return str(v)


def _samples(exs, convs, limit=36):
    pick, seen = [], set()

    def add(lst, n, tag):
        for e in lst[:n]:
            k = (e["chat"], e["t"], e["q"])
            if k in seen:
                continue
            seen.add(k)
            pick.append((tag, e))

    add([e for e in exs if e["fb"] == -1], 8, "bị chê 👎")
    add([e for e in exs if e["k"] in ("unknown", "refused", "error")], 8, "chưa trả lời được")
    add([e for e in exs if e["offer"]], 6, "có chào bán")
    add([e for e in exs if e["fb"] == 1], 4, "được khen 👍")
    longest = sorted(convs, key=lambda c: -c["n"])[:2]
    for c in longest:
        add(sorted([e for e in exs if e["chat"] == c["id"]], key=lambda e: e["t"])[-6:], 6, f"cuộc trò chuyện dài #{c['id']}")
    rest = [e for e in exs if (e["chat"], e["t"], e["q"]) not in seen]
    add(rest[: max(0, limit - len(pick))], limit, "khác")
    out = []
    for tag, e in pick[:limit]:
        extra = []
        if e["offer"]:
            extra.append("thẻ: " + ",".join(e["offer"]))
        if e["clk"]:
            extra.append("khách bấm: " + ",".join(str(x) for x in e["clk"]))
        if e["fb"] in (1, -1):
            extra.append("👍" if e["fb"] == 1 else "👎")
        where = "kiosk" if e["src"] == "kiosk" else ("web" if e["building"] == "_web" or not e["building"] else f"web/{e['building']}")
        out.append(f"[{tag} · {where}{' · có tài khoản' if e['account'] else ''}{' · ' + '; '.join(extra) if extra else ''}]\n"
                   f"Khách: {e['q'][:300]}\nMai: {e['a'][:350]}")
    return "\n\n".join(out)


def active_lessons(scope=None):
    if not enabled():
        return []
    rows = q("SELECT id, kind, scope, text FROM mai_lessons WHERE status='approved' AND kind<>'knowledge' ORDER BY id DESC LIMIT 60")
    return [dict(r) for r in rows if scope is None or r["scope"] in ("all", scope)]


def _exam_txt():
    """Điểm bộ đề và các câu Mai trả lời chưa đạt (server/mai_exam.py), để bài học nhắm đúng chỗ yếu."""
    try:
        import mai_exam
        s = mai_exam.summary()
    except Exception as e:
        print(f"  (KPI Mai: bộ đề {type(e).__name__}: {e})")
        return ""
    if not s["n"]:
        return ""
    bad = "\n".join(f"- Hỏi: {x['q']}\n  Mai: {x['a'][:200]}\n  Chưa đạt vì: {x['why']}" for x in s["bad"][:8])
    return f"\n\nBỘ ĐỀ KIỂM TRA: đạt {s['score']}% trên {s['n']} câu đã chấm. CÂU CHƯA ĐẠT:\n{bad or '- (không có)'}"


def _ai_report(day, metrics, sc, exs, convs, prev):
    import sb_mai
    import ai_usage
    t = cfg()["targets"]
    lines = []
    for key, p, label, unit, _, higher, _ in KPIS:
        v = metrics["kpi"].get(key)
        pv = (prev or {}).get("kpi", {}).get(key) if prev else None
        lines.append(f"- {label}: {_fmt_val(unit, v)} (mục tiêu {'≥' if higher else '≤'} {_fmt_val(unit, t.get(key))}"
                     f"{', điểm ' + str(sc['kpi'][key]) if key in sc['kpi'] else ''}{', hôm trước ' + _fmt_val(unit, pv) if prev else ''})")
    r = metrics["raw"]
    raw = (f"Câu hỏi có ghi lại: {r['questions']} (kiosk gọi AI thêm {r['kiosk_ai_calls']} lượt) · cuộc trò chuyện {r['conversations']} · "
           f"tài khoản {r['accounts']} · chưa có dữ liệu {r['unknown']} · từ chối {r['refused']} · lỗi {r['errors']} · 👍 {r['fb_up']} 👎 {r['fb_down']} · "
           f"thẻ bán hàng hiện {r['offers']} bấm {r['offer_clicks']} · bấm sang nơi bán {r.get('out_clicks', 0)} · thẻ quảng cáo Go! hiện {r['go_ad_shown']} bấm {r['go_ad_clicks']} · "
           f"đơn Go! từ Mai {r['mai_orders']} (đã trả {r['mai_orders_paid']}, {r['mai_orders_vnd']:,}đ) · tổng đơn Go! trong ngày {r['go_orders_all']} · "
           f"nạp Xu {r['topups']} đơn {r['topup_vnd']:,}đ · mời Mai nước {r['gifts']} · chi phí AI Mai ${r['ai_usd']} · dùng lại kho {r['cache_hits']}")
    top = "\n".join(f"- {x['question']} ({x['hits']} lượt{', ' + x['building'] if x['building'] != '_chung' else ''})" for x in metrics.get("top_unanswered") or [])
    al = "\n".join(f"- [{LESSON_KINDS.get(x['kind'], x['kind'])} · {SCOPES.get(x['scope'], x['scope'])}] {x['text']}" for x in active_lessons()[:30])
    user = (f"NGÀY {day} (giờ Hà Nội)\nĐIỂM KPI TỔNG: {sc['total']}/100 · theo trụ cột: "
            + ", ".join(f"{name} {sc['pillars'].get(k, '—')}" for k, name, _ in PILLARS)
            + f"\n\nKPI:\n" + "\n".join(lines) + f"\n\nSỐ LIỆU THÔ: {raw}\n\nCÂU KHÁCH HỎI MÀ MAI CHƯA TRẢ LỜI ĐƯỢC (hàng chờ):\n{top or '- (không có)'}"
            + f"\n\nBÀI HỌC ĐANG ÁP DỤNG:\n{al or '- (chưa có)'}{_exam_txt()}\n\nMẪU HỘI THOẠI:\n{_samples(exs, convs) or '(không có hội thoại nào được ghi lại)'}")
    model = ai_usage.model_for("kpi", os.environ.get("MAI_KPI_MODEL") or ai_usage.model_for("doc", os.environ.get("MAI_AI_MODEL", "claude-opus-5-5")))
    # Phần suy nghĩ của AI cũng tính vào max_tokens: để 4000 thì 9/10 ngày đầu báo cáo bị cắt giữa chừng, JSON hỏng, Mai không có bài học nào.
    body = {"_feature": "mai_kpi", "model": model, "max_tokens": 16000, "output_config": {"effort": "low"}, "system": REPORT_SYSTEM,
            "messages": [{"role": "user", "content": user}]}
    j = sb_mai._claude(body, timeout=float(os.environ.get("MAI_KPI_TIMEOUT", "110")))
    out = sb_mai._json_from("".join(b.get("text") or "" for b in j.get("content") or [] if b.get("type") == "text")) or {}
    if not out.get("summary"):  # nói rõ vì sao hỏng để người xem báo cáo biết, không chỉ "không trả về báo cáo"
        raise ValueError(f"AI không trả về báo cáo đọc được (dừng vì {j.get('stop_reason') or '?'}, {(j.get('usage') or {}).get('output_tokens') or 0} token)")
    return out, j.get("model") or model, ai_usage.cost(j.get("model") or model, j.get("usage"))


def _rule_report(metrics, sc):
    """Báo cáo không cần AI (chưa có khoá / AI lỗi): nêu các KPI dưới mục tiêu."""
    t = cfg()["targets"]
    r = metrics["raw"]
    weak = [(k, label, unit) for k, _, label, unit, _, _, _ in KPIS if k in sc["kpi"] and sc["kpi"][k] < 70]
    issues = [{"title": f"{label} dưới mục tiêu", "detail": f"Đạt {_fmt_val(unit, metrics['kpi'].get(k))}, mục tiêu {_fmt_val(unit, t.get(k))}.", "example": ""}
              for k, label, unit in weak[:5]]
    summary = (f"Ngày có {r['questions']} câu hỏi được ghi lại trong {r['conversations']} cuộc trò chuyện, điểm KPI {sc['total']}/100. "
               f"Mai chưa trả lời được {r['unknown']} câu; khách 👍 {r['fb_up']}, 👎 {r['fb_down']}; doanh thu qua Mai "
               f"{_fmt_val('vnd', metrics['kpi'].get('revenue_vnd'))}. (Báo cáo tự động, chưa có phần phân tích của AI.)")
    return {"summary": summary, "wins": [], "issues": issues, "lessons": [], "knowledge": [], "focus": ""}


def _clean_report(out):
    s = lambda v, n: re.sub(r"\s+", " ", str(v or "")).strip()[:n]
    rep = {"summary": str(out.get("summary") or "").strip()[:1500], "wins": [s(x, 300) for x in (out.get("wins") or []) if s(x, 300)][:6],
           "issues": [], "focus": s(out.get("focus"), 600)}
    for it in (out.get("issues") or [])[:6]:
        if isinstance(it, dict) and s(it.get("title"), 160):
            rep["issues"].append({"title": s(it.get("title"), 160), "detail": s(it.get("detail"), 500), "example": s(it.get("example"), 400)})
    lessons = []
    for it in (out.get("lessons") or [])[:8]:
        if isinstance(it, dict) and len(s(it.get("text"), 260)) >= 8:
            lessons.append({"kind": it.get("kind") if it.get("kind") in LESSON_KINDS and it.get("kind") != "knowledge" else "rule",
                            "scope": it.get("scope") if it.get("scope") in SCOPES else "all", "text": s(it.get("text"), 260), "why": s(it.get("why"), 500)})
    know = []
    for it in (out.get("knowledge") or [])[:6]:
        if isinstance(it, dict) and len(s(it.get("q"), 200)) >= 4 and len(s(it.get("a"), 800)) >= 4:
            kw = [s(k, 40) for k in (it.get("keywords") or []) if s(k, 40)][:10] if isinstance(it.get("keywords"), list) else []
            know.append({"q": s(it.get("q"), 200), "a": s(it.get("a"), 800), "keywords": kw})
    return rep, lessons, know


def get_report(day):
    if not enabled():
        return None
    r = q("SELECT * FROM mai_reports WHERE day=?", (day,), one=True)
    if not r:
        return None
    d = dict(r)
    d["metrics"], d["body"] = _jl(d["metrics"], {}), _jl(d["body"], {})
    return d


_build_lock = threading.Lock()


def build(day, force=False, actor="system"):
    """Lập (hoặc lập lại) báo cáo một ngày. Trả dict báo cáo. Bài học / kiến thức đề xuất cũ của ngày đó (chưa duyệt) được thay."""
    if not enabled():
        raise RuntimeError("Chưa bật KPI Mai (XANH24_MAI_KPI=1)")
    with _build_lock:
        cur = get_report(day)
        if cur and not force:
            return cur
        metrics, exs, convs = collect(day)
        c = cfg()
        sc = score(metrics, c["targets"])
        prev_day = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
        prev = get_report(prev_day)
        prev = prev["metrics"] if prev else None
        model, usd, err = "", 0.0, ""
        import sb_mai
        if c["ai"] and sb_mai.chat_on():
            try:
                out, model, usd = _ai_report(day, metrics, sc, exs, convs, prev)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"[:300]
                print(f"  (KPI Mai: AI viết báo cáo lỗi {err})")
                out = _rule_report(metrics, sc)
        else:
            out = _rule_report(metrics, sc)
        rep, lessons, know = _clean_report(out)
        rep["score"], rep["ai_error"] = sc, err
        _add_exam(rep)
        metrics["score"] = sc
        t = now()
        if cur:
            ex("UPDATE mai_reports SET metrics=?, score=?, summary=?, body=?, status='draft', model=?, usd=?, updated_at=? WHERE day=?",
               (json.dumps(metrics, ensure_ascii=False), sc["total"], rep["summary"], json.dumps(rep, ensure_ascii=False), model, usd, t, day))
            ex("DELETE FROM mai_lessons WHERE day=? AND status='proposed'", (day,))
        else:
            ex("INSERT INTO mai_reports(day,metrics,score,summary,body,status,model,usd,created_at,updated_at) VALUES(?,?,?,?,?,'draft',?,?,?,?)",
               (day, json.dumps(metrics, ensure_ascii=False), sc["total"], rep["summary"], json.dumps(rep, ensure_ascii=False), model, usd, t, t))
        st = "approved" if c["auto_lessons"] else "proposed"
        for l in lessons:
            ex("INSERT INTO mai_lessons(day,kind,scope,text,why,status,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,?,?)",
               (day, l["kind"], l["scope"], l["text"], l["why"], st, t, t, actor))
        for k in know:  # kiến thức luôn chờ người duyệt (AI có thể nhầm)
            ex("INSERT INTO mai_lessons(day,kind,scope,text,q,a,keywords,status,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,'proposed',?,?,?)",
               (day, "knowledge", "all", k["q"], k["q"], k["a"], json.dumps(k["keywords"], ensure_ascii=False), t, t, actor))
        if st == "approved" and lessons:
            _changed()
        _notify(day, sc, rep)
        return get_report(day)


def _add_exam(rep):
    """Ghi điểm bộ đề vào báo cáo ngày (trang quản trị hiện sẵn phần tóm tắt và vấn đề)."""
    try:
        import mai_exam
        s = mai_exam.summary()
    except Exception as e:
        print(f"  (KPI Mai: bộ đề {type(e).__name__}: {e})")
        return
    if not s["n"]:
        return
    rep["exam"] = {"score": s["score"], "n": s["n"], "total": s["total"]}
    rep["summary"] = f"{rep['summary']} Bộ đề kiểm tra: đạt {s['score']}% trên {s['n']} câu đã chấm.".strip()
    if s["bad"]:
        rep["issues"].append({"title": f"Bộ đề: {len(s['bad'])} câu Mai trả lời chưa đạt",
                              "detail": "; ".join(f"“{x['q'][:70]}”: {x['why'][:90]}" for x in s["bad"][:3])[:500],
                              "example": f"Mai trả lời: {s['bad'][0]['a']}"[:400]})


def _notify(day, sc, rep):
    emails = cfg()["emails"]
    if not emails:
        return
    try:
        import go_mail
        url = go_mail.public_url().rstrip("/") + f"/admin/#/maikpi/{day}"
        text = (f"Báo cáo kinh doanh của Mai ngày {day} đã sẵn sàng. Điểm KPI: {sc['total']}/100.\n\n{rep['summary']}\n\n"
                f"Xem, sửa và duyệt bài học: {url}")
        for to in emails:
            try:
                go_mail.deliver(to, f"[Xanh24] Báo cáo Mai ngày {day} · KPI {sc['total']}/100", text)
            except Exception as e:
                print(f"  (KPI Mai: không gửi được email tới {to}: {type(e).__name__})")
    except Exception as e:
        print(f"  (KPI Mai: email {type(e).__name__}: {e})")


def run_daily():
    """Lập báo cáo hôm qua nếu chưa có (gọi từ cron, an toàn khi gọi nhiều lần)."""
    if not enabled():
        return None
    day = yesterday()
    if get_report(day):
        return None
    return build(day)


# ------------------------------------------------------------------ bài học → prompt của Mai
_lc = {"t": 0.0, "v": {}}


def _changed():
    _lc["t"] = 0.0
    try:  # câu đã lưu trong kho hỏi–đáp được trả lời theo cách cũ → bỏ để Mai trả lời theo bài học mới
        import mai_qa
        mai_qa.invalidate(None)
    except Exception as e:
        print(f"  (KPI Mai: kho hỏi–đáp {type(e).__name__}: {e})")


def lessons_ctx(where="web"):
    """Khối chữ chèn vào prompt hệ thống của Mai: bài học đã duyệt (mới nhất trước). where = web | kiosk."""
    if not enabled():
        return ""
    if time.time() - _lc["t"] > 300:
        try:
            _lc["v"] = {w: active_lessons(w)[:MAX_LESSONS_IN_PROMPT] for w in ("web", "kiosk")}
        except Exception as e:
            print(f"  (KPI Mai: đọc bài học lỗi {type(e).__name__}: {e})")
            _lc["v"] = {}
        _lc["t"] = time.time()
    items = _lc["v"].get(where) or []
    if not items:
        return ""
    return ("\n\nBÀI HỌC TỪ BÁO CÁO KPI HẰNG NGÀY (ban quản trị đã duyệt; luôn làm theo, nhưng không được trái các quy tắc ở trên về "
            "dữ liệu, an toàn và định dạng JSON):\n" + "\n".join(f"- {x['text']}" for x in items))


# ------------------------------------------------------------------ API
def _off():
    return jsonify(error="Chưa bật KPI Mai. Đặt biến XANH24_MAI_KPI=1 trên Vercel rồi triển khai lại.", enabled=False), 503


def _lesson_pub(r):
    d = dict(r)
    d["keywords"] = _jl(d.get("keywords"), [])
    return d


@kpi.route("/api/public/mai/kpi/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    if not enabled():
        return jsonify(ok=True, note="chưa bật XANH24_MAI_KPI")
    day = request.args.get("day") or yesterday()
    if not _valid_day(day):
        return jsonify(error="Ngày không hợp lệ"), 400
    t0 = time.time()
    r = build(day, force=request.args.get("force") == "1")
    done = {}
    for name, job in (("queue", lambda: _queue_job(t0)), ("exam", lambda: _exam_job(t0))):
        try:  # việc phụ hỏng không được làm mất báo cáo
            done[name] = job()
        except Exception as e:
            print(f"  (KPI Mai: {name} {type(e).__name__}: {e})")
    return jsonify(ok=True, day=day, score=r["score"], **done)


CRON_SECONDS = 270  # hàm trên Vercel dừng ở 300 giây


def _queue_job(t0):
    """Dọn hàng chờ, rồi soạn nháp có nguồn cho các câu còn lại (người duyệt vẫn là quản trị viên)."""
    import mai_queue
    import sb_mai
    out = {"closed": mai_queue.triage(), "drafted": 0}
    if not sb_mai.chat_on():
        return out
    for row in sb_mai._undrafted(2):
        if time.time() - t0 > 130:
            break
        try:
            sb_mai.draft_row(row)
            out["drafted"] += 1
        except sb_mai.AIError as e:
            print(f"  (KPI Mai: soạn nháp {e})")
            break
    return out


def _exam_job(t0):
    import mai_exam
    return mai_exam.run(until=t0 + CRON_SECONDS)


@kpi.route("/api/admin/mai/exam")
@require("users.manage")
def admin_exam():
    """Điểm bộ đề kiểm tra Mai: tổng, theo nhóm, từng câu chưa đạt."""
    import mai_exam
    return jsonify(mai_exam.summary(full=True))


@kpi.route("/api/admin/mai/kpi")
@require("users.manage")
def admin_overview():
    days = max(7, min(60, int(request.args.get("days") or 14)))
    c = cfg()
    meta = {"pillars": [{"key": k, "name": n, "desc": d} for k, n, d in PILLARS],
            "kpis": [{"key": k, "pillar": p, "label": l, "unit": u, "default": t, "higher": h, "how": how} for k, p, l, u, t, h, how in KPIS],
            "lesson_kinds": LESSON_KINDS, "scopes": SCOPES}
    live, _, _ = collect(today())
    live["score"] = score(live, c["targets"])
    out = {"enabled": enabled(), "cfg": c, "meta": meta, "today": live, "reports": [], "auto_error": ""}
    if not enabled():
        return jsonify(out)
    if not get_report(yesterday()):  # cron chưa chạy → lập ngay khi quản trị viên mở trang
        try:
            build(yesterday(), actor=g.user["username"])
        except Exception as e:
            out["auto_error"] = f"{type(e).__name__}: {e}"[:200]
    since = (datetime.now(ICT) - timedelta(days=days)).strftime("%Y-%m-%d")
    for r in q("SELECT day, score, summary, status, metrics, reviewed_by FROM mai_reports WHERE day>=? ORDER BY day DESC", (since,)):
        m = _jl(r["metrics"], {})
        out["reports"].append({"day": r["day"], "score": r["score"], "status": r["status"], "reviewed_by": r["reviewed_by"],
                               "summary": r["summary"][:300], "pillars": (m.get("score") or {}).get("pillars") or {}, "kpi": m.get("kpi") or {},
                               "raw": {k: (m.get("raw") or {}).get(k) for k in ("questions", "conversations", "revenue_vnd", "ai_usd", "fb_up", "fb_down")}})
    cnt = q("SELECT status, COUNT(*) AS n FROM mai_lessons GROUP BY status")
    out["lessons"] = {r["status"]: r["n"] for r in cnt}
    return jsonify(out)


@kpi.route("/api/admin/mai/kpi/report/<day>")
@require("users.manage")
def admin_report(day):
    if not enabled():
        return _off()
    if not _valid_day(day):
        return jsonify(error="Ngày không hợp lệ"), 400
    r = get_report(day)
    if not r:
        return jsonify(error="Chưa có báo cáo ngày này"), 404
    prev = get_report((datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d"))
    ls = [_lesson_pub(x) for x in q("SELECT * FROM mai_lessons WHERE day=? ORDER BY kind='knowledge', id", (day,))]
    return jsonify(report=r, prev=(prev or {}).get("metrics"), lessons=ls)


@kpi.route("/api/admin/mai/kpi/report/<day>/build", methods=["POST"])
@require("users.manage")
def admin_build(day):
    if not enabled():
        return _off()
    if not _valid_day(day) or day > today():
        return jsonify(error="Ngày không hợp lệ"), 400
    r = build(day, force=True, actor=g.user["username"])
    audit("mai.kpi.build", "mai_reports", day, {"score": r["score"]})
    return jsonify(ok=True, report=r)


@kpi.route("/api/admin/mai/kpi/report/<day>", methods=["PUT"])
@require("users.manage")
def admin_report_save(day):
    if not enabled():
        return _off()
    r = get_report(day) if _valid_day(day) else None
    if not r:
        return jsonify(error="Chưa có báo cáo ngày này"), 404
    d = request.get_json(silent=True) or {}
    body = r["body"]
    if "summary" in d:
        body["summary"] = str(d.get("summary") or "").strip()[:3000]
    if "focus" in d:
        body["focus"] = str(d.get("focus") or "").strip()[:1000]
    if isinstance(d.get("issues"), list):
        body["issues"] = [{"title": str(x.get("title") or "")[:160], "detail": str(x.get("detail") or "")[:500], "example": str(x.get("example") or "")[:400]}
                          for x in d["issues"] if isinstance(x, dict) and str(x.get("title") or "").strip()][:10]
    st = d.get("status") if d.get("status") in ("draft", "reviewed") else r["status"]
    t = now()
    ex("UPDATE mai_reports SET summary=?, body=?, note=?, status=?, updated_at=?, reviewed_by=?, reviewed_at=? WHERE day=?",
       (body.get("summary", ""), json.dumps(body, ensure_ascii=False), str(d.get("note", r["note"]) or "")[:2000], st, t,
        g.user["username"] if st == "reviewed" else r["reviewed_by"], t if st == "reviewed" else r["reviewed_at"], day))
    audit("mai.kpi.report", "mai_reports", day, {"status": st})
    return jsonify(ok=True, report=get_report(day))


@kpi.route("/api/admin/mai/kpi/lessons")
@require("users.manage")
def admin_lessons():
    if not enabled():
        return _off()
    st = request.args.get("status") or ""
    sql, args = "SELECT * FROM mai_lessons", ()
    if st in ("proposed", "approved", "rejected", "retired"):
        sql, args = sql + " WHERE status=?", (st,)
    rows = q(sql + " ORDER BY id DESC LIMIT 300", args)
    return jsonify(items=[_lesson_pub(r) for r in rows], prompt_web=lessons_ctx("web"), prompt_kiosk=lessons_ctx("kiosk"))


def _apply_knowledge(r, actor):
    import sb_mai
    if not sb_mai.enabled():
        raise ValueError("Chưa bật kho dữ liệu trợ lý (XANH24_MAI=1)")
    kw = _jl(r["keywords"], [])
    if not kw:
        stop = set("toi minh ban cho hoi muon can biet nao gi la co khong o dau the nay nhe a oi va voi cua".split())
        kw = [w for w in sb_mai.mnorm(r["q"]).split() if len(w) > 2 and w not in stop][:6]
    return sb_mai.save_answer(sb_mai.GENERAL, [r["q"]], kw, r["a"][:800], "", "Bài học KPI", f"Báo cáo KPI ngày {r['day']}", actor)


@kpi.route("/api/admin/mai/kpi/lessons", methods=["POST"])
@require("users.manage")
def admin_lesson_add():
    """Quản trị viên tự thêm một bài học (đã duyệt luôn) hoặc một câu kiến thức."""
    if not enabled():
        return _off()
    d = request.get_json(silent=True) or {}
    kind = d.get("kind") if d.get("kind") in LESSON_KINDS else "rule"
    scope = d.get("scope") if d.get("scope") in SCOPES else "all"
    text, qq, aa = str(d.get("text") or "").strip()[:260], str(d.get("q") or "").strip()[:200], str(d.get("a") or "").strip()[:800]
    if kind == "knowledge" and (len(qq) < 4 or len(aa) < 4):
        return jsonify(error="Nhập câu hỏi và câu trả lời"), 400
    if kind != "knowledge" and len(text) < 8:
        return jsonify(error="Nhập nội dung bài học"), 400
    t, u = now(), g.user["username"]
    lid = ex("INSERT INTO mai_lessons(day,kind,scope,text,why,q,a,status,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,'approved',?,?,?)",
             (today(), kind, scope, text or qq, str(d.get("why") or "")[:500], qq, aa, t, t, u))
    if lid is None:
        lid = q("SELECT id FROM mai_lessons ORDER BY id DESC LIMIT 1", one=True)["id"]
    if kind == "knowledge":
        try:
            aid = _apply_knowledge(q("SELECT * FROM mai_lessons WHERE id=?", (lid,), one=True), u)
            ex("UPDATE mai_lessons SET answer_id=? WHERE id=?", (aid, lid))
        except Exception as e:
            ex("UPDATE mai_lessons SET status='proposed' WHERE id=?", (lid,))
            return jsonify(error=str(e)), 400
    else:
        _changed()
    audit("mai.kpi.lesson.add", "mai_lessons", lid, {"kind": kind, "text": (text or qq)[:120]})
    return jsonify(ok=True, id=lid)


@kpi.route("/api/admin/mai/kpi/lessons/<int:lid>", methods=["PUT"])
@require("users.manage")
def admin_lesson_set(lid):
    """Sửa / duyệt / bỏ / ngừng áp dụng một bài học. Duyệt kiến thức → thêm vào kho Dữ liệu chung."""
    if not enabled():
        return _off()
    r = q("SELECT * FROM mai_lessons WHERE id=?", (lid,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy bài học"), 404
    d = request.get_json(silent=True) or {}
    upd = {}
    if "text" in d and len(str(d["text"] or "").strip()) >= 4:
        upd["text"] = str(d["text"]).strip()[:260]
    if d.get("kind") in LESSON_KINDS and (d["kind"] == "knowledge") == (r["kind"] == "knowledge"):
        upd["kind"] = d["kind"]
    if d.get("scope") in SCOPES:
        upd["scope"] = d["scope"]
    if "q" in d:
        upd["q"] = str(d["q"] or "").strip()[:200]
    if "a" in d:
        upd["a"] = str(d["a"] or "").strip()[:800]
    if isinstance(d.get("keywords"), list):
        upd["keywords"] = json.dumps([str(k).strip()[:40] for k in d["keywords"] if str(k).strip()][:10], ensure_ascii=False)
    st = d.get("status") if d.get("status") in ("proposed", "approved", "rejected", "retired") else None
    t, u = now(), g.user["username"]
    if upd:
        ex("UPDATE mai_lessons SET " + ", ".join(f"{k}=?" for k in upd) + ", updated_at=?, updated_by=? WHERE id=?", (*upd.values(), t, u, lid))
    r = q("SELECT * FROM mai_lessons WHERE id=?", (lid,), one=True)
    if st and st != r["status"]:
        if r["kind"] == "knowledge" and st == "approved":
            if len(r["q"] or "") < 4 or len(r["a"] or "") < 4:
                return jsonify(error="Kiến thức cần có câu hỏi và câu trả lời"), 400
            try:
                aid = _apply_knowledge(r, u)
            except Exception as e:
                return jsonify(error=str(e)), 400
            ex("UPDATE mai_lessons SET answer_id=? WHERE id=?", (aid, lid))
        elif r["kind"] == "knowledge" and r["status"] == "approved" and r["answer_id"]:
            import sb_mai
            ex("UPDATE sb_mai_answers SET active=0, updated_at=?, updated_by=? WHERE id=?", (t, u, r["answer_id"]))
            sb_mai._qa_changed(sb_mai.GENERAL)
        ex("UPDATE mai_lessons SET status=?, updated_at=?, updated_by=? WHERE id=?", (st, t, u, lid))
    if r["kind"] != "knowledge":
        _changed()
    audit("mai.kpi.lesson", "mai_lessons", lid, {"status": st or r["status"], **{k: v for k, v in upd.items() if k != "keywords"}})
    return jsonify(ok=True, lesson=_lesson_pub(q("SELECT * FROM mai_lessons WHERE id=?", (lid,), one=True)))


@kpi.route("/api/admin/mai/kpi/cfg", methods=["PUT"])
@require("users.manage")
def admin_cfg():
    d = request.get_json(silent=True) or {}
    c = get_setting("mai_kpi_cfg", {}) or {}
    if isinstance(d.get("targets"), dict):
        tg = {}
        for k, v in d["targets"].items():
            try:
                if k in KPI_KEYS and float(v) >= 0:
                    tg[k] = float(v)
            except (TypeError, ValueError):
                pass
        c["targets"] = tg
    if "emails" in d:
        em = d["emails"] if isinstance(d["emails"], list) else re.split(r"[,;\s]+", str(d["emails"] or ""))
        c["emails"] = [e.strip() for e in em if isinstance(e, str) and re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", e.strip())][:5]
    for k in ("ai", "auto_lessons"):
        if k in d:
            c[k] = bool(d[k])
    set_setting("mai_kpi_cfg", c)
    audit("mai.kpi.cfg", "settings", "mai_kpi_cfg", c)
    return jsonify(ok=True, cfg=cfg())
