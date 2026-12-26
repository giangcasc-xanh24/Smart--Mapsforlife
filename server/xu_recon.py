"""Đối soát tài chính mỗi đêm: sổ Xu, đơn nạp Xu, đơn quảng cáo và tiền vào SePay. Lệch thì ghi cảnh báo và gửi email kế toán.

Lịch: Vercel Schedules gọi /api/public/xu/cron vài lượt từ 1:05 tới 3:35 (giờ Việt Nam). Mỗi lượt:
1. đóng voucher hết hạn, đóng đơn nạp treo quá 24 giờ (tiền về muộn vẫn được cộng, xem tui_xu.settle_topup);
2. so sổ cái với số dư và đơn nạp (tui_xu.recon);
3. so từng giao dịch tiền vào SePay của những ngày chưa so với đơn của hệ thống, theo cả hai chiều. SePay lỗi thì lượt sau so lại;
4. có cảnh báo mới thì gửi MỘT email gom tất cả. Email hỏng thì lượt sau gửi lại.
Chỉ cảnh báo, không bao giờ tự sửa số dư hay trạng thái đã trả tiền.
"""
import re
from datetime import datetime, timedelta

import tui_xu as X
import xu_invoice as V
from db import get_setting, now, q, set_setting

FIRST_DAY = "2026-12-26"   # ngày đầu tiên có tiền thật qua SePay
LOOKBACK = 3
LABELS = {"balance_mismatch": "Số dư lệch sổ cái", "topup_mismatch": "Đơn nạp lệch số Xu đã cộng", "topup_unpaid_credit": "Cộng Xu khi chưa có tiền",
          "topup_orphan": "Dòng nạp Xu không có đơn", "voucher_stuck": "Voucher bị khoá quá lâu", "sepay_unsettled": "Tiền đã về nhưng đơn chưa ghi nhận",
          "sepay_amount": "Số tiền về khác số tiền đơn", "sepay_double": "Một đơn nhận tiền nhiều lần", "sepay_unknown": "Tiền về không rõ đơn",
          "sepay_missing": "Đơn đã ghi nhận nhưng không thấy tiền trong SePay", "manual_paid": "Đơn xác nhận tay, cần so sao kê ngân hàng",
          "sepay_down": "Không đọc được SePay"}


def _ad_order(code):
    """(số tiền, đã trả) của đơn quảng cáo, None nếu không có đơn."""
    from modules.partner import _connect, _dsn
    dsn = _dsn()
    if not dsn:
        return None
    with _connect(dsn) as c, c.cursor() as cur:
        cur.execute("SELECT amount_vnd, paid_at FROM partner.orders WHERE code=%s", (code,))
        r = cur.fetchone()
    return (int(r[0]), r[1] is not None) if r else None


def _order(kind, code):
    if kind == "ad":
        return _ad_order(code)
    r = q("SELECT amount_vnd, status FROM xu_topups WHERE code=?", (code,), one=True)
    return (int(r["amount_vnd"]), r["status"] == "PAID") if r else None


def _identify(t):
    """(loại, mã đơn) của một giao dịch SePay, cùng cách nhận mã với bảng kê hoá đơn."""
    from partner_payments import ORDER_CODE_RE
    text = re.sub(r"\s", "", f"{t.get('code') or ''} {t.get('transaction_content') or ''}".upper())
    code = V._xu_code(text) or X.topup_code_of_va(t.get("va"))
    if code:
        return "xu", code
    ad = ORDER_CODE_RE.search(text)
    return ("ad", ad.group(0)) if ad else ("", "")


def check_sepay(day, sepay_in=V.sepay_in):
    """So tiền vào SePay của một ngày với đơn. SePay lỗi → ném GatewayError. Trả tóm tắt."""
    prev, nxt = ((datetime.strptime(day, "%Y-%m-%d") + timedelta(days=d)).strftime("%Y-%m-%d") for d in (-1, 1))
    txs = sepay_in(day)
    # đơn trả sát nửa đêm: SePay ghi ngày này, hệ thống ghi nhận ngày kia
    around = {_identify(t)[1] for d in (prev, nxt) for t in sepay_in(d)}
    packs = {int(x) for x in X.cfg().get("packs") or []}
    new, matched, got = 0, 0, {}
    for t in txs:
        amount, ref = int(float(t["amount_in"])), str(t.get("reference_number") or t.get("id") or "")
        kind, code = _identify(t)
        o = _order(kind, code) if code else None
        where = f"{V.vnd(amount)} lúc {str(t.get('transaction_date') or '')[:16]}, mã giao dịch {ref}"
        if not o:
            if code or amount in packs:  # tiền khác mệnh giá gói là tiền máy chụp ảnh dùng chung cổng, không phải lệch
                new += X._alert(day, "sepay_unknown", ref, f"{where}: " + (f"có mã {code} nhưng không có đơn này" if code else "đúng giá một gói Xu nhưng không có mã đơn"))
            continue
        got.setdefault(code, []).append(where)
        if len(got[code]) > 1:
            new += X._alert(day, "sepay_double", code, f"Đơn {code} nhận {len(got[code])} lần tiền: " + "; ".join(got[code]))
        elif amount != o[0]:
            new += X._alert(day, "sepay_amount", code, f"Đơn {code} giá {V.vnd(o[0])}, tiền về {where}")
        elif not o[1]:
            new += X._alert(day, "sepay_unsettled", code, f"Đơn {code} chưa được ghi nhận dù đã có {where}")
        else:
            matched += 1
    a = int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=X.ICT).timestamp())
    seen = set(got) | around
    hand = []
    for r in q("SELECT code, amount_vnd, provider_txn_id FROM xu_topups WHERE status='PAID' AND paid_at>=? AND paid_at<?", (a, a + 86400)):
        if r["code"] in seen:
            continue
        if str(r["provider_txn_id"] or "").startswith("bank_webhook:"):
            new += X._alert(day, "sepay_missing", r["code"], f"Đơn {r['code']} ({V.vnd(int(r['amount_vnd']))}) đã cộng Xu theo báo của SePay nhưng không có trong danh sách giao dịch SePay")
        else:
            hand.append((r["code"], int(r["amount_vnd"])))
    hand += [(code, amount) for code, amount, _ in V._ad_orders(a, a + 86400, True) if code not in seen]
    for code, amount in hand:
        new += X._alert(day, "manual_paid", code, f"Đơn {code} ({V.vnd(amount)}) xác nhận tay, SePay không ghi nhận: so với sao kê ngân hàng")
    return {"n": len(txs), "vnd": sum(int(float(t["amount_in"])) for t in txs), "matched": matched, "hand": len(hand), "new": new}


def _mail():
    """Gửi mọi cảnh báo chưa xử lý và chưa từng gửi. Trả số cảnh báo đã gửi. Email hỏng → ném lỗi."""
    last = int(get_setting("xu_recon_mailed", 0) or 0)
    al = q("SELECT id, day, kind, detail FROM xu_alerts WHERE resolved=0 AND id>? ORDER BY id", (last,))
    if not al:
        return 0
    import go_mail
    if not go_mail.ready():
        raise RuntimeError("chưa cấu hình email (GO_SMTP_*)")
    lines = [f"Đối soát đêm qua có {len(al)} điểm cần kiểm tra. Hệ thống chỉ báo, không tự sửa số."]
    lines += [f"{V.vn_day(r['day'])} · {LABELS.get(r['kind'], r['kind'])}: {r['detail']}" for r in al[:50]]
    if len(al) > 50:
        lines.append(f"Còn {len(al) - 50} điểm nữa trong trang quản trị.")
    text, html = go_mail.compose("Đối soát Xu và SePay: cần kiểm tra", lines,
                                 button=("Mở tab Đối soát", go_mail.public_url().rstrip("/") + "/admin/#/xu/doisoat"), footer="Email tự động của Xanh24 Go!")
    go_mail.deliver(V.mail_to(), f"Đối soát Xu và SePay: {len(al)} điểm cần kiểm tra", text, html)
    set_setting("xu_recon_mailed", max(int(r["id"]) for r in al))
    return len(al)


def run(at=None):
    at = at or datetime.now(X.ICT)
    out = {"expired": X.expire_vouchers(), "closed": X.close_stale_topups(), "recon": X.recon(), "sepay": {}, "errors": []}
    from partner_payments.base import GatewayError
    from partner_payments.sepay import SepayVA
    if SepayVA().enabled():
        done, cache = get_setting("xu_recon_sepay", {}) or {}, {}

        def sepay_in(d):
            if d not in cache:
                V.time.sleep(0.4)  # SePay cho 3 lượt mỗi giây
                cache[d] = V.sepay_in(d)
            return cache[d]
        for back in range(LOOKBACK, 0, -1):
            day = (at.date() - timedelta(days=back)).isoformat()
            if day < FIRST_DAY or day in done:
                continue
            try:
                done[day] = out["sepay"][day] = check_sepay(day, sepay_in)
            except GatewayError as e:
                print(f"[xu_recon] {day}: {e}", flush=True)
                out["errors"].append(f"SePay {day}: {e}"[:200])
                if at.hour >= 3:  # lượt cuối trong đêm vẫn lỗi: báo cho kế toán, đêm sau so lại
                    X._alert(day, "sepay_down", "", f"Chưa so được tiền vào ngày {V.vn_day(day)}: {e}")
        if out["sepay"]:
            set_setting("xu_recon_sepay", {k: done[k] for k in sorted(done)[-31:]})
    try:
        out["mailed"] = _mail()
    except Exception as e:
        print(f"[xu_recon] email: {type(e).__name__}: {e}", flush=True)
        out["errors"].append(f"Email: {type(e).__name__}: {e}"[:200])
    out["at"] = now()
    return out


def apply_limits_dec2026(log=print):
    """Chạy đúng một lần sau khi triển khai: hạn mức nạp 2 triệu/ngày, 5 triệu/tuần; ngân sách AI 200 USD/tháng chỉ cảnh báo, có email nhận.
    Sau đó quản trị đổi trong /admin thì giữ theo quản trị."""
    import ai_usage
    if X.enabled() and not get_setting("xu_limits_dec2026"):
        s = get_setting("xu", {}) or {}
        for k in ("topup_day_vnd", "topup_week_vnd"):
            if k in s:
                s[k] = min(int(s[k] or 0), X.DEFAULT_CFG[k])
        if s:
            set_setting("xu", s)
        set_setting("xu_limits_dec2026", now())
        log("  (Túi Xu: đã đặt hạn mức nạp 2 triệu/ngày, 5 triệu/tuần)")
    if ai_usage.enabled() and not get_setting("ai_budget_dec2026"):
        b = get_setting("ai_budget", {}) or {}
        if not float(b.get("monthly_usd") or 0):
            b.update(monthly_usd=200.0, hard_stop=False)  # tự dừng sẽ làm Mai im lặng khi xưởng phim, xưởng game tiêu hết phần chung
        b["emails"] = b.get("emails") or [V.mail_to()]
        set_setting("ai_budget", b)
        set_setting("ai_budget_dec2026", now())
        ai_usage._load(force=True)
        log("  (Chi phí AI: đã đặt ngân sách tháng và email cảnh báo)")
