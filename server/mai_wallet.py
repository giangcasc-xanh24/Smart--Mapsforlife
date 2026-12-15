"""Mai trợ lý tài chính: đọc Túi Xu "Xanh24 Go!" của CHÍNH khách đang đăng nhập và trả lời bằng thẻ đồ hoạ (không gọi AI).

- Số dư 3 loại Xu + lịch sử gần đây chỉ lấy từ tài khoản đang đăng nhập (uid do máy chủ xác định, không nhận từ câu hỏi).
- Hướng dẫn từng bước (nạp Xu, mời Mai, đổi voucher), gói nạp, khuyến mại nạp và chính sách thưởng đọc từ cài đặt admin
  (tui_xu.cfg / danh mục quà / voucher), không bịa số.
- Trả dict cho x24_guest: kind="wallet", text (câu Mai nói), wallet (dữ liệu thẻ), links, choices.
"""
import re

INTENTS = (
    ("history", re.compile(r" lich su (xu|vi|tui xu|giao dich|nap)| (giao dich|bien dong) (xu|vi|gan day)| xu (di dau|bi tru|tru vao dau)"
                           r"| (da )?(tieu|dung|tru|xai) (bao nhieu|het|may) xu ")),
    ("topup", re.compile(r" nap (xu|tien|them|vi|tui)| mua (them )?xu | goi nap| khuyen mai nap| uu dai nap| nap .{0,20}(the nao|o dau|bang gi|duoc khong) ")),
    ("voucher", re.compile(r" doi (voucher|xu|qua)| voucher (xanh24 )?(la gi|doi|dung|cua (minh|toi|em))| dung voucher| xu doi (duoc )?(gi|voucher)")),
    ("earn", re.compile(r" (kiem|nhan|duoc|co them|tich) (them )?xu| xu thuong| chinh sach (thuong|xu)| thuong xu| cach (co|kiem|nhan|tich) xu"
                        r"| khuyen mai (xu|cua xanh24)| xu (go )?la gi| tui xu la gi| xu tang la gi| (cac|may) loai xu| xu dung (de )?(lam )?gi ")),
    ("balance", re.compile(r" (con|co) (bao nhieu|may|nhieu) xu| so du| bao nhieu xu| (vi|tui xu|xu|tai khoan xu) (cua )?(minh|toi|em|tao|anh|chi) "
                           r"| kiem tra (vi|xu|tui xu|so du)| xem (vi|xu|tui xu|so du)| vi xu | tui xu ")),
)


def intent(nq):
    for name, rx in INTENTS:
        if rx.search(nq):
            return name
    return None


def _n(v):
    return f"{int(v or 0):,}".replace(",", ".")


KIND = {"welcome": ("🎁", "Quà chào mừng"), "earn": ("⭐", "Mai tặng Xu thưởng"), "gift": ("🧊", "Mời Mai"), "redeem": ("🎟️", "Đổi voucher"),
        "topup": ("💳", "Nạp Xu"), "adjust": ("🛠️", "Xanh24 điều chỉnh"), "refund": ("↩️", "Hoàn Xu"), "expire": ("⌛", "Hết hạn")}
BUCKET = {"qua": "Xu tặng", "thuong": "Xu thưởng", "mua": "Xu mua"}


def _recent(hist, n=5):
    out = []
    for h in hist[:n]:
        ic, lb = KIND.get(h["kind"], ("•", h["kind"]))
        out.append({"icon": ic, "label": lb, "bucket": BUCKET.get(h["bucket"], h["bucket"]), "amount": int(h["amount"]), "t": int(h["created_at"] or 0),
                    "note": str(h.get("reason") or "")[:60]})
    return out


def _steps(kind, m, c):
    """Quy trình từng bước (biểu tượng + tiêu đề + mô tả ngắn) cho thẻ hướng dẫn."""
    if kind == "topup":
        rate = int((m.get("topup") or {}).get("vnd_per_xu") or c.get("vnd_per_xu") or 100)
        return [{"icon": "👤", "title": "Mở Túi Xu", "sub": "Trang Cá nhân → Túi Xu"},
                {"icon": "📦", "title": "Chọn gói nạp", "sub": f"{_n(rate)}đ = 1 Xu Go!"},
                {"icon": "📱", "title": "Quét QR chuyển khoản", "sub": "Số tiền và mã đơn XU… đã điền sẵn, giữ nguyên nội dung"},
                {"icon": "✅", "title": "Nhận Xu mua", "sub": "Cộng vào ví khi Xanh24 nhận được tiền"}]
    if kind == "voucher":
        return [{"icon": "👤", "title": "Mở Túi Xu", "sub": "Trang Cá nhân → Túi Xu → Đổi voucher"},
                {"icon": "🎟️", "title": "Chọn voucher", "sub": "Voucher nhỏ trừ Xu thưởng trước, rồi Xu mua"},
                {"icon": "🏷️", "title": "Nhận mã", "sub": "Mã voucher hiện trong mục Voucher của tôi"},
                {"icon": "🛍️", "title": "Dùng trên Xanh24", "sub": "Đọc mã tại quầy / khi đặt hàng, trước khi hết hạn"}]
    if kind == "gift":
        return [{"icon": "💬", "title": "Trò chuyện với Mai", "sub": "Hoặc gõ: Mời Mai trà đá"},
                {"icon": "🧊", "title": "Chọn món trong menu", "sub": "Nước lọc miễn phí, món khác trừ Xu"},
                {"icon": "🎬", "title": "Mai uống và cảm ơn", "sub": "Trừ Xu tặng trước, rồi tới Xu mua"}]
    return []


def _policy(m, c):
    """Chính sách: 3 loại Xu dùng vào đâu + các cách nhận Xu thưởng (số lấy từ cài đặt)."""
    types = [{"icon": "🎁", "name": "Xu tặng", "sub": "Quà của Xanh24, chỉ dùng để mời Mai cốc nước"},
             {"icon": "⭐", "name": "Xu thưởng", "sub": "Nhận khi tham gia hoạt động, dùng đổi voucher nhỏ" + (" hoặc mời Mai" if c.get("gift_thuong") else "")},
             {"icon": "💳", "name": "Xu mua", "sub": "Nạp bằng tiền, dùng mời Mai, đổi voucher, mua trên Xanh24"}]
    earn = [{"label": e["label"], "xu": e["xu"], "left": e["left"], "once": e["once"]} for e in (m.get("earn") or [])]
    return types, earn


def _base(c, m):
    tp = m.get("topup") or {}
    rate = int(tp.get("vnd_per_xu") or c.get("vnd_per_xu") or 100)
    promo = tp.get("promo")
    packs = []
    for v in tp.get("packs") or []:
        xu = int(v) // rate
        bonus = 0
        if promo and int(v) >= int(promo.get("min_vnd") or 0):
            bonus = xu * int(promo["bonus_pct"]) // 100
        packs.append({"vnd": int(v), "xu": xu, "bonus": bonus})
    return {"topup_on": bool(tp.get("on")), "rate": rate, "packs": packs, "promo": promo}


def _pick_pack(packs, need_xu):
    for p in packs:
        if p["xu"] + p["bonus"] >= need_xu:
            return p
    return packs[-1] if packs else None


def answer(uid, kind, lang="vi"):
    import tui_xu
    if not tui_xu.enabled():
        return None
    c = tui_xu.cfg()
    login = not uid
    if login:
        m = {"topup": {"on": bool(c.get("topup_on")) and bool(tui_xu.pay_channel(c)[0]), "packs": c.get("packs"), "vnd_per_xu": c.get("vnd_per_xu"),
                       "promo": tui_xu.promo_now(c)}, "earn": [{"label": r.get("label", k), "xu": int(r.get("xu") or 0), "left": None, "once": bool(r.get("once"))}
                                                           for k, r in (c.get("earn") or {}).items() if int(r.get("xu") or 0) > 0], "gifts": tui_xu.gift_catalog()}
        if not m["topup"]["on"]:
            m["topup"]["packs"] = []
    else:
        m = tui_xu.me(uid)
    b = _base(c, m)
    w = {"view": kind, "login": login, **b}
    links = [{"kind": "open", "label": "Mở Túi Xu", "url": "/dashboard/user#xu"}]
    ch = []
    if not login:
        bal = {"qua": m["xu_qua"], "thuong": m["xu_thuong"], "mua": m["xu_mua"]}
        w["bal"] = bal
        w["total"] = sum(bal.values())
        w["recent"] = _recent(m.get("history") or [])
        w["pending"] = [{"code": t["code"], "vnd": t["amount_vnd"], "xu": t["xu_amount"]} for t in (m.get("topups") or []) if t["status"] == "PENDING"][:3]
        w["vouchers"] = [{"name": v["name"], "code": v["code"], "until": v["expires_at"]} for v in (m.get("vouchers") or []) if v["status"] == "ACTIVE"][:3]
    gifts = [g for g in (m.get("gifts") or []) if g["xu_cost"]]
    cheapest = min((g["xu_cost"] for g in gifts), default=0)

    if kind in ("balance", "history"):
        if login:
            return {"kind": "wallet", "text": "Anh/chị đăng nhập tài khoản Xanh24 để Mai xem Túi Xu giúp nhé. Mỗi tài khoản mới được tặng "
                    f"{_n(c.get('welcome_xu'))} Xu tặng để mời Mai cốc nước.", "wallet": dict(w, view="login"), "links": links}
        bal = w["bal"]
        if kind == "history":
            w["view"] = "history"
            w["recent"] = _recent(m.get("history") or [], 8)
            txt = (f"Đây là {len(w['recent'])} giao dịch Xu gần nhất của anh/chị." if w["recent"] else "Túi Xu của anh/chị chưa có giao dịch nào.") + \
                  f" Hiện có tổng {_n(w['total'])} Xu."
        else:
            parts = [f"{_n(bal['qua'])} Xu tặng", f"{_n(bal['thuong'])} Xu thưởng", f"{_n(bal['mua'])} Xu mua"]
            txt = f"Túi Xu của anh/chị đang có {_n(w['total'])} Xu: " + ", ".join(parts) + "."
            if bal["qua"] and cheapest:
                g0 = next(g for g in gifts if g["xu_cost"] == cheapest)
                txt += f" Riêng Xu tặng đủ mời Mai khoảng {bal['qua'] // cheapest} cốc {g0['name'].split(' +')[0].lower()} đó ạ."
            if w["pending"]:
                txt += f" Có {len(w['pending'])} đơn nạp đang chờ tiền về."
        ch = [{"emoji": "🧊", "label": "Mời Mai cốc nước", "ask": "Cho Mai xem menu nước"},
              {"emoji": "⭐", "label": "Cách nhận thêm Xu", "ask": "Làm sao để nhận thêm Xu thưởng?"},
              {"emoji": "🧾", "label": "Lịch sử Xu", "ask": "Xem lịch sử Xu của mình"} if kind == "balance" else
              {"emoji": "👛", "label": "Số dư hiện tại", "ask": "Ví của mình còn bao nhiêu Xu?"}]
        if b["topup_on"]:
            ch.append({"emoji": "💳", "label": "Nạp thêm Xu", "ask": "Mình muốn nạp thêm Xu"})
        return {"kind": "wallet", "text": txt, "wallet": w, "links": links, "choices": ch}

    if kind == "topup":
        w["steps"] = _steps("topup", m, c)
        if not b["topup_on"]:
            txt = ("Hiện Xanh24 chưa mở nạp Xu bằng tiền. Anh/chị vẫn nhận Xu thưởng miễn phí khi tham gia hoạt động, "
                   "Mai liệt kê các cách nhận bên dưới nhé.")
            w["view"] = "earn"
            w["types"], w["earn"] = _policy(m, c)
            w.pop("steps", None)
            return {"kind": "wallet", "text": txt, "wallet": w, "links": links,
                    "choices": [{"emoji": "👛", "label": "Số dư của mình", "ask": "Ví của mình còn bao nhiêu Xu?"},
                                {"emoji": "🧊", "label": "Mời Mai cốc nước", "ask": "Cho Mai xem menu nước"}]}
        txt = f"Nạp Xu rất nhanh ạ: {_n(b['rate'])}đ = 1 Xu Go!, chọn gói rồi quét QR chuyển khoản là xong."
        if b["promo"]:
            pr = b["promo"]
            txt += f" Đang có khuyến mại{(' “' + pr['title'] + '”') if pr['title'] else ''}: tặng thêm {pr['bonus_pct']}% Xu thưởng" + \
                   (f" cho đơn từ {_n(pr['min_vnd'])}đ" if pr["min_vnd"] else "") + (f", đến hết {pr['until'][8:10]}/{pr['until'][5:7]}" if pr["until"] else "") + "."
        if not login and gifts:
            # tư vấn gói: đủ mời Mai cà phê mỗi ngày trong 1 tuần (giá món đắt nhất đang bán)
            top = max(g["xu_cost"] for g in gifts)
            p = _pick_pack(b["packs"], top * 7)
            if p:
                w["suggest"] = p["vnd"]
                txt += f" Nếu anh/chị hay mời Mai, gói {_n(p['vnd'])}đ ({_n(p['xu'] + p['bonus'])} Xu) đủ khoảng {(p['xu'] + p['bonus']) // top} cốc."
        if login:
            txt += " Anh/chị đăng nhập để nạp vào đúng Túi Xu của mình nhé."
        return {"kind": "wallet", "text": txt, "wallet": w, "links": [{"kind": "open", "label": "Nạp Xu ngay", "url": "/dashboard/user#xu"}],
                "choices": [{"emoji": "⭐", "label": "Chính sách thưởng", "ask": "Chính sách thưởng Xu thế nào?"},
                            {"emoji": "👛", "label": "Số dư của mình", "ask": "Ví của mình còn bao nhiêu Xu?"}]}

    if kind == "voucher":
        w["steps"] = _steps("voucher", m, c)
        cat = [{"name": v["name"], "xu": v["xu_cost"], "vnd": v["value_vnd"]} for v in tui_xu.voucher_catalog()
               if v.get("active", 1) and (v.get("stock") is None or v["stock"] > 0)]
        w["catalog"] = cat[:4]
        if cat:
            txt = "Đổi Xu lấy Voucher Xanh24 theo 4 bước bên dưới ạ. " + "; ".join(f"{v['name']}: {_n(v['xu'])} Xu" for v in cat[:3]) + "."
        else:
            txt = "Voucher Xanh24 sắp mở đổi, Mai sẽ báo anh/chị ngay khi có nơi nhận voucher. Quy trình sẽ như bên dưới ạ."
        if not login and cat:
            have = w["bal"]["thuong"] + w["bal"]["mua"]
            ok = [v for v in cat if v["xu"] <= have]
            txt += f" Với {_n(have)} Xu thưởng + Xu mua hiện có, anh/chị " + (f"đổi được {ok[-1]['name']}." if ok else "chưa đủ đổi voucher nào (Xu tặng chỉ dùng mời Mai).")
        return {"kind": "wallet", "text": txt, "wallet": w, "links": links,
                "choices": [{"emoji": "⭐", "label": "Cách nhận thêm Xu", "ask": "Làm sao để nhận thêm Xu thưởng?"},
                            {"emoji": "👛", "label": "Số dư của mình", "ask": "Ví của mình còn bao nhiêu Xu?"}]}

    # earn / chính sách
    w["view"] = "earn"
    w["types"], w["earn"] = _policy(m, c)
    txt = "Túi Xu “Xanh24 Go!” có 3 loại Xu, Mai tóm tắt bên dưới. Xu thưởng nhận miễn phí khi tham gia hoạt động"
    txt += f", tối đa {_n(c.get('earn_day_cap'))} Xu thưởng mỗi ngày." if c.get("earn_day_cap") else "."
    if b["promo"] and b["topup_on"]:
        txt += f" Đang có khuyến mại nạp Xu: tặng thêm {b['promo']['bonus_pct']}% Xu thưởng."
    ch = [{"emoji": "👛", "label": "Số dư của mình", "ask": "Ví của mình còn bao nhiêu Xu?"},
          {"emoji": "🎟️", "label": "Đổi voucher", "ask": "Đổi Xu lấy voucher thế nào?"}]
    if b["topup_on"]:
        ch.append({"emoji": "💳", "label": "Nạp thêm Xu", "ask": "Mình muốn nạp thêm Xu"})
    return {"kind": "wallet", "text": txt, "wallet": w, "links": links, "choices": ch}


def act(question, nq, uid, lang="vi"):
    k = intent(nq)
    if not k:
        return None
    return answer(uid, k, lang)
