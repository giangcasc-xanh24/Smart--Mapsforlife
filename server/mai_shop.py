"""Mai tư vấn mua sắm (trợ lý riêng trên web): tự tìm, lọc, so sánh sản phẩm THẬT rồi hiện ngay trong ô chat.

Luồng:
1. mai_general.think() hỏi thêm khi thiếu thông tin (loại hàng, ngân sách, cỡ, màu, tặng ai…) bằng nút chọn.
   Đủ thông tin → trả "shop": {"stage": "search", ...} và một phiếu tìm (job) có chữ ký.
2. Trang gọi POST /api/public/guest/<token>/shop với phiếu đó → search(): Claude + công cụ tìm kiếm web tìm 3–5 nơi bán thật,
   có giá, rồi so sánh và chọn một món hợp nhất.
3. Mọi đường link phải là trang có thật trong kết quả tìm kiếm (không bịa). Số điện thoại chỉ giữ khi thấy trong trích dẫn.
4. Bước cuối: Mai chưa mua hộ (chưa có Shopee Affiliate) → mời khách tự đặt tại link / số điện thoại nơi bán.

Mai "học" sở thích từ chính lịch sử trò chuyện của chủ tài khoản (bảng x24_guest_chats, không cần bảng mới): các điều khách
tự nói ra (m["learn"]), các lần tìm mua (m["shop"]) và chủ đề hay hỏi → prefs_ctx() đưa vào câu lệnh của Mai mỗi lượt.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.parse

from db import now, q

JOB_TTL = 3600
DAY_LIMIT = int(os.environ.get("MAI_SHOP_DAY_LIMIT", "30"))  # số lần tìm mua mỗi tài khoản mỗi ngày (chi phí tìm kiếm web)

SHOP_SYSTEM = """Bạn là bộ phận tìm hàng của Mai, trợ lý mua sắm riêng của một khách ở Việt Nam (Hà Nội). Dùng công cụ tìm kiếm web để
tìm NƠI BÁN THẬT đang bán sản phẩm khách cần, có giá: sàn TMĐT (Shopee, Lazada, Tiki, TikTok Shop), cửa hàng chính hãng, chuỗi bán lẻ
(Thế Giới Di Động, FPT Shop, Điện Máy Xanh, CellphoneS, Hasaki, Guardian, Fahasa…), cửa hàng uy tín ở Hà Nội.

Cách làm:
1. Tìm 2–3 lần với từ khoá tiếng Việt khác nhau (thêm "giá", tên dòng sản phẩm, "chính hãng"). Khách mua bằng MẮT: luôn ưu tiên
   TRANG MỘT SẢN PHẨM CỤ THỂ (đường link có /products/, /p/, mã sản phẩm, .html của đúng món) có ảnh và giá, trong ngân sách, hợp
   giới tính / tuổi / sở thích đã biết. Trang danh mục / bộ sưu tập (nhiều món) chỉ dùng khi không có trang sản phẩm, tối đa 1 trang.
2. Chọn 4–6 lựa chọn KHÁC NHAU về kiểu dáng, màu sắc, chất liệu, tầm giá hoặc nơi bán (để khách có nhiều mẫu mà chọn), lọc bỏ hàng
   nghi giả, trang không rõ nguồn, giá vô lý, trang tuyển dụng / tin tức / bài viết.
3. So sánh ngắn: điểm mạnh, điểm yếu, ai hợp. Chọn MỘT món Mai khuyên nhất và nói vì sao.

Quy tắc bắt buộc:
- "url" phải là đúng địa chỉ một trang xuất hiện trong kết quả tìm kiếm. Không tự ghép, không đoán đường link.
- "price_vnd" là số (đồng) đúng như trang ghi; không thấy giá thì để null. Giá luôn là tham khảo.
- "phone" chỉ điền khi số điện thoại / hotline hiện trên trang tìm được; không thấy thì "".
- "rating" chỉ điền khi trang có đánh giá (VD "4,8★ · 2,1k đã bán"); không thì "".
- Không bịa khuyến mại, tình trạng còn hàng, bảo hành.
- Không tìm thuốc kê đơn, vũ khí, chất cấm, hàng giả, sản phẩm người lớn: trả items rỗng.

Văn phong "compare" / "best_why": tiếng Việt, xưng "Mai", gọi khách như dòng KHÁCH chỉ định, ngắn (mỗi trường ≤ 2 câu), không markdown,
không link.

Trả lời cuối cùng CHỈ là một đối tượng JSON:
{"items": [{"name": "tên sản phẩm ≤ 70 ký tự", "shop": "nơi bán ≤ 40 ký tự", "url": "https://…", "price_vnd": 890000,
  "rating": "", "phone": "", "pros": ["≤ 50 ký tự"], "cons": ["≤ 50 ký tự"]}],
 "best": 0, "best_why": "…", "compare": "…", "tip": "một lưu ý khi mua, ≤ 120 ký tự", "learn": ["sở thích bền của khách lộ ra, nếu có"]}"""


# ---------- phiếu tìm có chữ ký (khách không tự tạo phiếu tìm tuỳ ý được → không bị lạm dụng chi phí tìm kiếm) ----------
def _sig(raw):
    from auth import secret
    return hmac.new(str(secret()).encode(), ("shop|" + raw).encode(), hashlib.sha256).hexdigest()[:32]


def job(spec, chat_token):
    raw = base64.urlsafe_b64encode(json.dumps({"s": spec, "c": chat_token, "e": now() + JOB_TTL}, ensure_ascii=False).encode()).decode()
    return raw + "." + _sig(raw)


def read_job(tok, chat_token):
    try:
        raw, sig = str(tok or "").rsplit(".", 1)
        if not hmac.compare_digest(sig, _sig(raw)):
            return None
        d = json.loads(base64.urlsafe_b64decode(raw.encode()).decode())
    except (ValueError, TypeError):
        return None
    if d.get("c") != chat_token or int(d.get("e") or 0) < now():
        return None
    return d.get("s") if isinstance(d.get("s"), dict) else None


def spec(raw):
    """Phiếu tìm do AI hội thoại đề xuất → làm sạch. None nếu chưa đủ để tìm."""
    if not isinstance(raw, dict) or raw.get("stage") != "search":
        return None
    query = re.sub(r"\s+", " ", str(raw.get("query") or "")).strip()[:80]
    if len(query) < 3 or re.search(r"https?://|www\.", query):
        return None
    b = raw.get("budget_vnd")
    budget = None
    if isinstance(b, (list, tuple)) and len(b) == 2:
        try:
            lo, hi = int(b[0] or 0), int(b[1] or 0)
            if 0 <= lo and (hi == 0 or hi >= lo) and hi <= 2_000_000_000:
                budget = [lo, hi]
        except (TypeError, ValueError):
            budget = None
    return {"query": query, "need": re.sub(r"\s+", " ", str(raw.get("need") or "")).strip()[:160], "budget_vnd": budget}


# ---------- sở thích, thói quen học từ lịch sử ----------
LEARN_BAD = re.compile(r"bệnh|thuốc|mang thai|tôn giáo|đảng|chính trị|lương|nợ|vay|mật khẩu|số tài khoản|cmnd|cccd|địa chỉ nhà|"
                       r"huyết áp|tiểu đường|đái tháo|ung thư|đột quỵ|tai biến|trí nhớ|hay quên|trầm cảm|cô đơn|(sống|ở) một mình|tiết kiệm|lương hưu", re.I)


def learn(raw):
    out = []
    for x in raw if isinstance(raw, list) else []:
        s = re.sub(r"\s+", " ", str(x or "")).strip()[:80]
        if len(s) >= 4 and not LEARN_BAD.search(s) and not re.search(r"https?://|\d{8,}", s) and s not in out:
            out.append(s)
    return out[:3]


_pf_mem = {}


def prefs(uid, days=120):
    """Như _prefs, nhớ tạm 5 phút theo tài khoản: trước đây mỗi câu hỏi đọc và giải mã lại tới 20 cuộc trò chuyện (mỗi cuộc tới
    80 tin, có cả kết quả mua sắm), nên càng dùng lâu Mai càng trả lời chậm."""
    if not uid:
        return None
    c = _pf_mem.get(uid)
    if c and time.time() - c[0] < 300:
        return c[1]
    v = _prefs(uid, days)
    if len(_pf_mem) > 2000:
        _pf_mem.clear()
    _pf_mem[uid] = (time.time(), v)
    return v


def prefs_forget(uid):
    """Có điều mới đáng nhớ (Mai vừa ghi nhớ, vừa tìm mua xong) → bỏ bản nhớ tạm, lần hỏi sau đọc lại."""
    _pf_mem.pop(uid, None)


def _prefs(uid, days=120):
    """Tổng hợp từ các cuộc trò chuyện của tài khoản: điều khách tự nói, lần tìm mua gần đây, chủ đề hay hỏi."""
    since = now() - days * 86400
    notes, shops, topics = [], [], []
    for r in q("SELECT msgs FROM x24_guest_chats WHERE account_id=? AND updated_at>? ORDER BY updated_at DESC LIMIT 20", (uid, since)):
        try:
            msgs = json.loads(r["msgs"] or "[]")
        except ValueError:
            continue
        for m in reversed(msgs):
            if not isinstance(m, dict) or int(m.get("t") or 0) < since:
                continue
            for n in m.get("learn") or []:
                if isinstance(n, str) and n not in notes:
                    notes.append(n)
            sh = m.get("shop") if isinstance(m.get("shop"), dict) else None
            if sh and sh.get("query"):
                best = (sh.get("items") or [{}])[int(sh.get("best") or 0)] if sh.get("items") else {}
                shops.append({"query": sh["query"], "t": int(m.get("t") or 0), "best": (best or {}).get("name") or "",
                              "price": (best or {}).get("price_vnd")})
            it = str(m.get("it") or "").strip()
            if it and it not in topics:
                topics.append(it)
    if not (notes or shops or topics):
        return None
    return {"notes": notes[:10], "shops": shops[:5], "topics": topics[:8]}


def _vnd(v):
    try:
        return f"{int(v):,}".replace(",", ".") + "đ"
    except (TypeError, ValueError):
        return ""


def prefs_ctx(p):
    if not p:
        return ""
    parts = []
    if p.get("notes"):
        parts.append("điều chủ tài khoản đã kể: " + "; ".join(p["notes"]))
    if p.get("shops"):
        parts.append("đã nhờ Mai tìm mua: " + "; ".join(
            s["query"] + (f" (Mai gợi ý {s['best']}{' ~' + _vnd(s['price']) if s.get('price') else ''})" if s.get("best") else "")
            for s in p["shops"]))
    if p.get("topics"):
        parts.append("hay hỏi về: " + ", ".join(p["topics"]))
    return "\nTHÓI QUEN & SỞ THÍCH (Mai tự ghi nhớ từ các lần trò chuyện trước): " + " | ".join(parts) + "."


def used_today(uid):
    if not uid:
        return 0
    start = now() - 86400
    n = 0
    for r in q("SELECT msgs FROM x24_guest_chats WHERE account_id=? AND updated_at>?", (uid, start)):
        try:
            n += sum(1 for m in json.loads(r["msgs"] or "[]") if isinstance(m, dict) and isinstance(m.get("shop"), dict)
                     and int(m["shop"].get("at") or 0) > start)
        except ValueError:
            pass
    return n


# ---------- tìm kiếm ----------
def _norm_url(u):
    try:
        p = urllib.parse.urlsplit(str(u or "").strip())
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith(("utm_", "gclid", "fbclid"))]
    return urllib.parse.urlunsplit(("https", p.netloc.lower().removeprefix("www."), p.path.rstrip("/") or "/", urllib.parse.urlencode(qs), ""))


def _host(u):
    return urllib.parse.urlsplit(u).netloc if u else ""


def _collect(content, found, cited):
    """URL trong kết quả tìm kiếm + đoạn trích dẫn (để kiểm số điện thoại)."""
    for blk in content or []:
        t = blk.get("type")
        if t == "web_search_tool_result" and isinstance(blk.get("content"), list):
            for x in blk["content"]:
                if isinstance(x, dict) and x.get("url"):
                    found[_norm_url(x["url"])] = {"url": x["url"], "title": str(x.get("title") or "")[:120]}
        if t == "text":
            for c in blk.get("citations") or []:
                if isinstance(c, dict):
                    if c.get("url"):
                        found.setdefault(_norm_url(c["url"]), {"url": c["url"], "title": str(c.get("title") or "")[:120]})
                    cited.append(str(c.get("cited_text") or ""))


def _phone_ok(phone, cited):
    d = re.sub(r"\D", "", phone or "")
    if not re.fullmatch(r"(0|84)\d{8,10}|1[89]00\d{4,6}", d):
        return ""
    for t in cited:
        if d in re.sub(r"\D", "", t):
            return phone.strip()[:20]
    return ""


def clean(out, found, cited, budget=None):
    """Giữ lựa chọn có đường link thật (đúng trang trong kết quả tìm kiếm); bỏ phần bịa."""
    items, best_old = [], out.get("best")
    raw = out.get("items") if isinstance(out.get("items"), list) else []
    keep_idx = {}
    for i, it in enumerate(raw):
        if not isinstance(it, dict):
            continue
        name = re.sub(r"\s+", " ", str(it.get("name") or "")).strip()[:70]
        nu = _norm_url(it.get("url"))
        if len(name) < 3 or not nu:
            continue
        if nu in found:
            url = found[nu]["url"]
        else:  # AI chép sai chút: chỉ nhận khi cùng trang (bỏ tham số) với một kết quả tìm kiếm
            same = [v["url"] for k, v in found.items() if k.split("?")[0] == nu.split("?")[0]]
            if not same:
                continue
            url = same[0]
        try:
            price = int(it.get("price_vnd")) if it.get("price_vnd") not in (None, "") else None
        except (TypeError, ValueError):
            price = None
        if price is not None and not (1000 <= price <= 2_000_000_000):
            price = None
        lst = lambda k, n: [re.sub(r"\s+", " ", str(x)).strip()[:60] for x in (it.get(k) or []) if str(x).strip()][:n] \
            if isinstance(it.get(k), list) else []
        keep_idx[i] = len(items)
        items.append({"name": name, "shop": (re.sub(r"\s+", " ", str(it.get("shop") or "")).strip()[:40] or _host(url).removeprefix("www.")),
                      "url": url, "host": _host(url).removeprefix("www."), "price_vnd": price,
                      "rating": re.sub(r"\s+", " ", str(it.get("rating") or "")).strip()[:40],
                      "phone": _phone_ok(str(it.get("phone") or ""), cited), "pros": lst("pros", 2), "cons": lst("cons", 1)})
        if len(items) >= 6:
            break
    try:
        best = keep_idx.get(int(best_old), 0)
    except (TypeError, ValueError):
        best = 0
    if budget and budget[1]:  # quá ngân sách 15% trở lên: không chọn làm "Mai khuyên"
        ok = [i for i, x in enumerate(items) if x["price_vnd"] is None or x["price_vnd"] <= budget[1] * 1.15]
        if ok and best not in ok:
            best = ok[0]
    txt = lambda k, n: re.sub(r"\s+", " ", str(out.get(k) or "")).strip()[:n]
    return {"items": items, "best": best if items else None, "best_why": txt("best_why", 300), "compare": txt("compare", 300),
            "tip": txt("tip", 160), "learn": learn(out.get("learn"))}


def closing(person, has_phone, lang="vi"):
    """Câu chốt theo đúng ý chủ dự án: chưa mua hộ, mời khách tự đặt tại nơi bán."""
    if lang == "en":
        return "Mai can't place orders for you yet, so please order directly from the seller via the link" + \
            (" or phone number" if has_phone else "") + " below."
    call = (person or {}).get("call") or "anh/chị"
    return f"Hiện Mai chưa kích hoạt tính năng mua hộ, nên {call} vui lòng đặt hàng trực tiếp tại link" + \
        ("/số điện thoại" if has_phone else "") + " của nơi bán bên dưới nhé."


def enrich(items, workers=6, budget=18.0):
    """Mở song song trang của từng lựa chọn để lấy ảnh thật, video, giá, các mẫu khác (trang danh mục) → hiện ngay trong ô chat.
    Lựa chọn có ảnh lên trước. Trả lại thứ tự mới (danh sách chỉ số cũ) để giữ đúng món "Mai khuyên"."""
    import concurrent.futures as cf
    import shop_page
    if not items:
        return []
    ex = cf.ThreadPoolExecutor(max_workers=min(workers, len(items)))
    futs = {ex.submit(shop_page.detail, it["url"]): i for i, it in enumerate(items)}
    try:
        for f in cf.as_completed(futs, timeout=budget):
            i = futs[f]
            try:
                d = f.result()
            except Exception as e:
                d = {"error": f"Không mở được trang ({type(e).__name__})", "buy_url": items[i]["url"], "images": [], "models": []}
            items[i]["detail"] = d
    except cf.TimeoutError:
        pass
    ex.shutdown(wait=False, cancel_futures=True)
    for it in items:
        d = it.get("detail") or {}
        imgs = d.get("images") or []
        if imgs:
            it["img"] = imgs[0]
        if not it.get("price_vnd") and d.get("price_vnd"):
            it["price_vnd"] = d["price_vnd"]
        if len(d.get("models") or []) >= 2:
            it["models"] = len(d["models"])
    order = sorted(range(len(items)), key=lambda i: (0 if items[i].get("img") else 1, i))
    return order


_cache = {}


TOOL_NEW, TOOL_BASIC = "web_search_20260318", "web_search_20250305"


def _tool_errors(content):
    """Mã lỗi công cụ tìm kiếm báo về (max_uses_exceeded, too_many_requests, unavailable…): vẫn là HTTP 200 nên phải tự đọc."""
    return [str(b["content"].get("error_code") or b["content"].get("type")) for b in content or []
            if str(b.get("type") or "").endswith("_tool_result") and isinstance(b.get("content"), dict) and "error" in str(b["content"].get("type") or "")]


def _run(body, sp):
    """Một lượt tìm trọn vẹn: gọi AI kèm công cụ tìm kiếm (nối tiếp khi pause_turn) → danh sách đã kiểm đường link."""
    import sb_mai
    timeout = float(os.environ.get("MAI_SHOP_TIMEOUT", "120"))
    msgs, found, cited, text, j, errs = body["messages"], {}, [], "", None, []
    for _ in range(4):
        try:
            j = sb_mai._claude(body, timeout=timeout)
        except sb_mai.AIError as e:  # model không nhận bản công cụ mới → dùng bản cơ bản
            if TOOL_NEW not in str(e) or body["tools"][0]["type"] != TOOL_NEW:
                raise
            body = dict(body, tools=[dict(body["tools"][0], type=TOOL_BASIC)])
            j = sb_mai._claude(body, timeout=timeout)
        content = j.get("content") or []
        _collect(content, found, cited)
        errs += _tool_errors(content)
        text = "".join(blk.get("text") or "" for blk in content if blk.get("type") == "text")
        if j.get("stop_reason") != "pause_turn":
            break
        msgs = msgs + [{"role": "assistant", "content": content}]
        body = dict(body, messages=msgs)
    if j and j.get("stop_reason") == "refusal":
        return {"items": [], "best": None, "best_why": "", "compare": "", "tip": "", "learn": [], "refused": True}
    out = sb_mai._json_from(text) or {}
    res = clean(out, found, cited, sp.get("budget_vnd"))
    if errs or not res["items"]:
        print(f"  (mai shop: {len(found)} trang tìm thấy, AI đề xuất {len(out.get('items') or [])}, giữ {len(res['items'])}, "
              f"dừng={(j or {}).get('stop_reason')}, lỗi công cụ={','.join(errs) or 'không'})")
    return res


def search(sp, person=None, pf=None, lang="vi"):
    """Tìm và so sánh. Trả dict {query, items[], best, text, tip, learn, at}. Lỗi AI → sb_mai.AIError."""
    import mai_person
    import sb_mai
    import ai_usage
    key = (sp["query"].lower(), json.dumps(sp.get("budget_vnd")), sp.get("need", "").lower(), (person or {}).get("gender"))
    c = _cache.get(key)
    if c and time.time() - c[0] < 6 * 3600:
        res = dict(c[1])
    else:
        b = sp.get("budget_vnd")
        bud = ""
        if b:
            bud = f"từ {_vnd(b[0])} đến {_vnd(b[1])}" if b[0] and b[1] else (f"dưới {_vnd(b[1])}" if b[1] else f"từ {_vnd(b[0])}")
        who = mai_person.ctx(person, "vi").strip() if person else "KHÁCH: chưa đăng nhập, gọi \"anh/chị\"."
        user = (f"Khách cần: {sp['need'] or sp['query']}\nTừ khoá gợi ý: {sp['query']}\nNgân sách: {bud or 'chưa nói'}\n{who}"
                f"{prefs_ctx(pf)}\nNgày: {time.strftime('%d/%m/%Y')}")
        msgs = [{"role": "user", "content": user}]
        body = {"_feature": "mai_shop", "model": ai_usage.model_for("shop", sb_mai._chat_model()), "max_tokens": 6000,
                "output_config": {"effort": os.environ.get("MAI_SHOP_EFFORT", "low")}, "system": SHOP_SYSTEM, "messages": msgs,
                # Không gửi user_location: công cụ tìm kiếm báo "Country code VN is not supported" (lỗi 400). Từ khoá tiếng Việt
                # + câu lệnh "ở Việt Nam" đủ để ra nơi bán trong nước.
                "tools": [{"type": TOOL_NEW, "name": "web_search", "max_uses": int(os.environ.get("MAI_SHOP_SEARCHES", "4"))}]}
        t0 = time.time()
        res = _run(body, sp)
        if not res["items"] and not res.get("refused") and time.time() - t0 < float(os.environ.get("MAI_SHOP_RETRY_WITHIN", "75")):
            # Công cụ tìm kiếm đôi khi trả rỗng / hết lượt giữa chừng → tìm lại MỘT lần bằng công cụ bản cơ bản, từ khoá ngắn hơn
            again = dict(body, tools=[dict(body["tools"][0], type=TOOL_BASIC)], messages=[{"role": "user", "content": user + (
                "\nLần tìm trước không ra trang nào dùng được. Lần này bắt đầu bằng từ khoá NGẮN 2–4 chữ (tên món hàng + nam / nữ), bỏ bớt tính từ, "
                "rồi mới thêm \"giá\" hoặc tên cửa hàng. Có trang bán đúng món thì đưa vào, kể cả chỉ được 1–3 lựa chọn.")}])
            try:
                res = _run(again, sp)
            except sb_mai.AIError as e:
                print(f"  (mai shop tìm lại: {e})")
            print(f"  (mai shop: lần đầu trống, tìm lại được {len(res['items'])} lựa chọn, {time.time() - t0:.0f} giây)")
        if res["items"] and os.environ.get("MAI_SHOP_PREVIEW", "1") != "0":
            try:
                order = enrich(res["items"])
                if order:
                    best_item = res["items"][res["best"]] if res["best"] is not None else None
                    res["items"] = [res["items"][i] for i in order]
                    if best_item is not None and not best_item.get("img"):  # "Mai khuyên" phải là món khách nhìn thấy được
                        nb = next((i for i, x in enumerate(res["items"]) if x.get("img")), res["items"].index(best_item))
                        if res["items"][nb] is not best_item:
                            res["best_why"] = ""
                        res["best"] = nb
                    elif best_item is not None:
                        res["best"] = res["items"].index(best_item)
            except Exception as e:
                print(f"  (mai shop enrich: {type(e).__name__}: {e})")
        if res["items"]:
            if len(_cache) > 500:
                _cache.clear()
            _cache[key] = (time.time(), res)
    call = (person or {}).get("call") or "anh/chị"
    if res.get("refused"):
        text = f"Mai xin lỗi, sản phẩm này Mai không hỗ trợ tìm mua được ạ."
    elif not res["items"]:
        text = (f"Mai đã tìm nhưng chưa thấy nơi bán đáng tin, có giá rõ ràng cho “{sp['query']}”. "
                f"{call[:1].upper() + call[1:]} nói thêm hãng, mẫu hoặc mức giá để Mai tìm lại nhé.")
    else:
        best = res["items"][res["best"]]
        head = res["compare"] or f"Mai đã tìm và so sánh {len(res['items'])} lựa chọn cho {call}."
        pick = f"Mai khuyên chọn {best['name']}" + (f" ({_vnd(best['price_vnd'])} tại {best['shop']})" if best["price_vnd"] else f" tại {best['shop']}")
        pick += (": " + res["best_why"].rstrip(".") + ".") if res["best_why"] else "."
        text = f"{head} {pick} {closing(person, any(x['phone'] for x in res['items']), lang)}"
    return dict(res, query=sp["query"], need=sp.get("need") or "", text=mai_person.personalize(text, person) if person else text, at=now())
