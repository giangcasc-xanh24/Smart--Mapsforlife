"""Bảng kê lập hoá đơn GTGT mỗi ngày: tiền vào qua SePay của hôm trước → tệp Excel gửi email kế toán sau 0 giờ.

Lịch: Vercel Schedules gọi /api/public/xu/invoice/cron 30 phút một lần từ 0:20 tới 3:50. Ngày nào gửi rồi thì thôi (khoá trong xu_ops,
account_id = 0), lỗi thì lượt sau gửi lại; từ 3 giờ sáng mà SePay vẫn lỗi thì gửi bảng lập từ đơn của hệ thống kèm cảnh báo.

Cách ghi nội dung (Giang chốt 26/12/2026):
- đơn nạp Xu, hoặc số tiền đúng bằng một gói nạp Xu đang bán → "Dịch vụ tiện ích trên nền tảng Xanh24 Go! mã đơn …";
- đơn quảng cáo (mã X24…) → "Dịch vụ quảng cáo trên màn hình Xanh24 Go! mã đơn …";
- số tiền khác → "Dịch vụ chụp ảnh KTS" (máy chụp ảnh photobooth dùng chung cổng SePay).
Người mua luôn là khách lẻ. Hệ thống không tự phát hành hoá đơn. Email có hai tệp:
- hoa-don-misa-<ngày>.xlsx: đúng mẫu nhập hoá đơn của MISA mà Giang gửi (server/xu_data/misa-hoa-don.xlsx), kế toán nhập thẳng vào MISA;
- doi-chieu-<ngày>.xlsx: mã giao dịch, nội dung chuyển khoản, ghi chú và tổng cộng để đối chiếu với SePay.
"""
import io
import json
import os
import re
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, Response, jsonify, request

import tui_xu as X
from auth import audit, require
from db import now, q

xinv = Blueprint("xinv", __name__)
ICT = timezone(timedelta(hours=7))
MAIL_TO = "quantri2@synera.com.vn"
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xu_data", "misa-hoa-don.xlsx")
BUYER = "Bán lẻ cho người tiêu dùng"   # chữ trong mẫu MISA của công ty
FIRST_DAY = "2026-12-26"   # ngày đầu tiên gửi tự động: không gửi bù những ngày trước khi có tính năng
LOOKBACK = 3               # máy chủ / email hỏng vài đêm thì các ngày đó vẫn được gửi bù
XU_TEXT, AD_TEXT, PHOTO_TEXT = "Dịch vụ tiện ích trên nền tảng Xanh24 Go!", "Dịch vụ quảng cáo trên màn hình Xanh24 Go!", "Dịch vụ chụp ảnh KTS"
GROUPS = {"xu": XU_TEXT, "ad": AD_TEXT, "photo": PHOTO_TEXT}


def mail_to():
    return os.environ.get("XANH24_INVOICE_MAIL", "").strip() or MAIL_TO


def vat_rate(day):
    """8% tới hết 31/12/2026 (Nghị quyết 204/2025/QH15), từ 01/01/2027 là 10%."""
    return 8 if day <= "2026-12-31" else 10


def split_vat(total, rate):
    """Giá bán đã gồm thuế → (tiền trước thuế, tiền thuế), làm tròn tới đồng, cộng lại đúng số đã thu."""
    net = (total * 200 + 100 + rate) // (2 * (100 + rate))
    return net, total - net


def sepay_in(day):
    """Mọi giao dịch tiền vào của ngày trong SePay, cũ trước. Lỗi → ném GatewayError."""
    from partner_payments.base import GatewayError
    from partner_payments.sepay import SepayVA
    gw = SepayVA()
    if not gw.enabled():
        raise GatewayError("chưa đặt SEPAY_API_TOKEN")
    out = []
    for page in range(1, 101):
        j = gw._call("GET", "/transactions?" + urllib.parse.urlencode({
            "transfer_type": "in", "transaction_date_from": day + " 00:00:00", "transaction_date_to": day + " 23:59:59",
            "transaction_date_sort": "asc", "per_page": 100, "page": page}))
        if not isinstance(j.get("data"), list):
            raise GatewayError("SePay trả danh sách giao dịch không đúng dạng")
        out += [t for t in j["data"] if str(t.get("transaction_date") or "")[:10] == day and int(float(t.get("amount_in") or 0)) > 0]
        if not ((j.get("meta") or {}).get("pagination") or {}).get("has_more"):
            return out
        time.sleep(0.4)  # SePay cho 3 lượt mỗi giây
    raise GatewayError("quá 10.000 giao dịch trong ngày")


def _xu_code(text):
    """Mã đơn nạp Xu CÓ THẬT trong nội dung chuyển khoản (tên người như XUAN NGUYEN viết liền cũng giống mã XU…)."""
    for m in re.finditer(r"(?=(" + X.TOPUP_CODE_RE.pattern + "))", text):
        if q("SELECT 1 FROM xu_topups WHERE code=?", (m.group(1),), one=True):
            return m.group(1)
    return ""


def _ad_orders(a, b, by_hand):
    """Đơn quảng cáo đã trả tiền trong khoảng [a, b). by_hand: chỉ lấy đơn không do SePay báo."""
    from modules.partner import _connect, _dsn
    dsn = _dsn()
    if not dsn:
        return []
    with _connect(dsn) as c, c.cursor() as cur:
        cur.execute("SELECT o.code, o.amount_vnd, o.paid_at FROM partner.orders o WHERE o.paid_at>=%s AND o.paid_at<%s AND o.amount_vnd>0" + (
            " AND NOT EXISTS (SELECT 1 FROM partner.payments p WHERE p.order_id=o.id AND p.provider IN ('sepay_va','bank_webhook') AND p.status='succeeded')"
            if by_hand else "") + " ORDER BY o.paid_at", (datetime.fromtimestamp(a, ICT), datetime.fromtimestamp(b, ICT)))
        return [(r[0], int(r[1]), r[2].astimezone(ICT)) for r in cur.fetchall()]


def _row(kind, code, amount, at, **kw):
    return dict({"kind": kind, "code": code, "amount": amount, "at": at, "ref": "", "account": "", "content": "", "note": ""}, **kw)


def rows(day, sepay=True):
    """Các dòng cần lập hoá đơn của một ngày. sepay=False: chỉ từ đơn của hệ thống (khi SePay lỗi), không có tiền chụp ảnh."""
    from partner_payments import ORDER_CODE_RE
    packs = {int(x) for x in X.cfg().get("packs") or []}
    out = []
    for t in sepay_in(day) if sepay else []:
        amount = int(float(t["amount_in"]))
        text = re.sub(r"\s", "", f"{t.get('code') or ''} {t.get('transaction_content') or ''}".upper())
        code = _xu_code(text) or X.topup_code_of_va(t.get("va"))
        kind, note = "xu", ""
        if not code:
            ad = ORDER_CODE_RE.search(text)
            if ad:
                kind, code = "ad", ad.group(0)
            elif amount in packs:
                note = "Đúng giá gói nạp Xu nhưng không có mã đơn Xu: kiểm tra có phải tiền chụp ảnh không"
            else:
                kind = "photo"
        out.append(_row(kind, code or "", amount, str(t["transaction_date"])[:19], ref=str(t.get("reference_number") or ""),
                        account=str(t.get("va") or t.get("account_number") or ""), content=str(t.get("transaction_content") or ""), note=note))
    seen = {r["code"] for r in out if r["code"]}
    a = int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=ICT).timestamp())
    note = "Xác nhận tay, SePay không ghi nhận" if sepay else "Lấy từ đơn của hệ thống"
    for r in q("SELECT code, amount_vnd, paid_at, provider_txn_id FROM xu_topups WHERE status='PAID' AND paid_at>=? AND paid_at<? AND amount_vnd>0", (a, a + 86400)):
        # đơn SePay báo sát nửa đêm: ngày tính theo giao dịch của SePay, không lấy lại ở đây kẻo tính hai lần
        if r["code"] not in seen and not (sepay and str(r["provider_txn_id"] or "").startswith("bank_webhook:")):
            out.append(_row("xu", r["code"], int(r["amount_vnd"]), datetime.fromtimestamp(r["paid_at"], ICT).strftime("%Y-%m-%d %H:%M:%S"),
                            ref=str(r["provider_txn_id"] or ""), note=note))
    for code, amount, at in _ad_orders(a, a + 86400, sepay):
        if code not in seen:
            out.append(_row("ad", code, amount, at.strftime("%Y-%m-%d %H:%M:%S"), note=note))
    out.sort(key=lambda r: r["at"])
    rate = vat_rate(day)
    for r in out:
        r["name"] = PHOTO_TEXT if r["kind"] == "photo" else GROUPS[r["kind"]] + (f" mã đơn {r['code']}" if r["code"] else "")
        r["net"], r["vat"] = split_vat(r["amount"], rate)
    return out


def totals(items):
    return {k: {"n": sum(r["kind"] == k for r in items), "amount": sum(r["amount"] for r in items if r["kind"] == k)} for k in GROUPS}


def vn_day(day):
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")


def vnd(n):
    return f"{n:,}".replace(",", ".") + "đ"


def _text(c, v):
    """Ghi chữ: nội dung chuyển khoản do khách gõ không bao giờ thành công thức."""
    c.value = v
    c.data_type = "s"


def misa_file(day, items):
    """Tệp nhập hoá đơn của MISA: tiêu đề cột ở dòng 9, mỗi dòng từ dòng 10 là một hoá đơn. Chỉ ghi giá trị, không ghi công thức."""
    from copy import copy

    import openpyxl
    from openpyxl.styles import PatternFill
    wb = openpyxl.load_workbook(TEMPLATE)
    ws = wb.worksheets[0]
    styles = [copy(ws.cell(10, i)._style) for i in range(1, 18)]
    for n, r in enumerate(items, 1):
        vals = {1: n, 2: vn_day(day), 6: BUYER, 7: MAIL_TO, 10: "Chuyển khoản", 11: vat_rate(day), 12: r["vat"], 13: r["name"],
                14: "Gói" if r["kind"] == "xu" else "Lần", 15: 1, 16: r["net"], 17: r["net"]}
        for i in range(1, 18):
            c = ws.cell(9 + n, i)
            c._style = copy(styles[i - 1])
            if isinstance(vals.get(i), str):
                _text(c, vals[i])
            else:
                c.value = vals.get(i)
            if r["note"]:
                c.fill = PatternFill("solid", fgColor="FFF2CC")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


COLS = [("STT", 6), ("Thời gian", 18), ("Tên hàng hoá, dịch vụ", 58), ("Người mua", 12), ("Đơn vị tính", 11), ("Số lượng", 9), ("Tiền trước thuế", 15),
        ("Thuế suất", 10), ("Tiền thuế GTGT", 15), ("Tổng thanh toán", 16), ("Mã đơn", 13), ("Mã giao dịch", 24), ("Tài khoản nhận", 22), ("Nội dung chuyển khoản", 48), ("Ghi chú", 44)]


def check_file(day, items, warn=""):
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bảng kê"
    ws["A1"] = f"ĐỐI CHIẾU TIỀN VÀO SEPAY NGÀY {vn_day(day)}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Tiền vào qua SePay, giá đã gồm thuế GTGT {vat_rate(day)}%. Lập lúc {datetime.now(ICT):%H:%M %d/%m/%Y}."
    if warn:
        ws["A3"] = warn
        ws["A3"].font = Font(bold=True, color="C00000")
    line = Side(style="thin", color="BFBFBF")
    box, head, money = Border(left=line, right=line, top=line, bottom=line), 5, {7, 9, 10}

    def put(r, vals, bold=False, fill=None):
        for i, v in enumerate(vals, 1):
            c = ws.cell(r, i)
            if isinstance(v, str):
                _text(c, v)
            else:
                c.value = v
            c.border, c.font = box, Font(bold=bold)
            c.alignment = Alignment(vertical="top", wrap_text=i in (3, 14, 15) or r == head)
            if i in money:
                c.number_format = "#,##0"
            if i == 8 and not isinstance(v, str):
                c.number_format = "0%"
            if fill:
                c.fill = fill
    put(head, [c[0] for c in COLS], True, PatternFill("solid", fgColor="DDEFE3"))
    clean = lambda s: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    for n, r in enumerate(items, 1):
        put(head + n, [n, datetime.strptime(r["at"], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M"), r["name"], "Khách lẻ", "Lần" if r["kind"] != "xu" else "Gói", 1,
                       r["net"], vat_rate(day) / 100, r["vat"], r["amount"], r["code"], clean(r["ref"]), clean(r["account"]), clean(r["content"]), r["note"]],
            fill=PatternFill("solid", fgColor="FFF2CC") if r["note"] else None)
    put(head + len(items) + 1, ["", "", "Cộng", "", "", len(items), sum(r["net"] for r in items), "", sum(r["vat"] for r in items), sum(r["amount"] for r in items)] + [""] * 5, True)
    for i, (_, w) in enumerate(COLS, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(head + 1, 1)
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    s = wb.create_sheet("Tổng hợp")
    s.append(["Dịch vụ", "Số đơn", "Tổng thanh toán"])
    for k, t in totals(items).items():
        s.append([GROUPS[k], t["n"], t["amount"]])
    s.append(["Cộng", len(items), sum(r["amount"] for r in items)])
    for c in list(s[1]) + list(s[s.max_row]):
        c.font = Font(bold=True)
    for r in range(2, s.max_row + 1):
        s.cell(r, 3).number_format = "#,##0"
    for col, w in (("A", 48), ("B", 10), ("C", 18)):
        s.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FILES = {"misa": ("hoa-don-misa", misa_file), "check": ("doi-chieu", check_file)}


def send(day, sepay=True):
    """Lập bảng và gửi email. Ném lỗi khi SePay hoặc email hỏng."""
    import go_mail
    if not go_mail.ready():
        raise RuntimeError("chưa cấu hình email (GO_SMTP_*)")
    items = rows(day, sepay)
    warn = "" if sepay else "CHÚ Ý: không đọc được SePay, bảng này chỉ có đơn nạp Xu và quảng cáo, THIẾU tiền chụp ảnh. Đối chiếu lại trên my.sepay.vn."
    checks = sum(bool(r["note"]) for r in items)
    lines = ([warn] if warn else []) + [f"Ngày {vn_day(day)} có {len(items)} giao dịch, tổng {vnd(sum(r['amount'] for r in items))} (đã gồm thuế GTGT {vat_rate(day)}%)."
                                         if items else f"Ngày {vn_day(day)} không có giao dịch nào."]
    lines += [f"{GROUPS[k]}: {t['n']} đơn, {vnd(t['amount'])}" for k, t in totals(items).items() if t["n"]]
    if checks:
        lines.append(f"{checks} dòng tô vàng cần kiểm tra, lý do ở cột Ghi chú.")
    if items:
        lines.append("Tệp hoa-don-misa đúng mẫu nhập của MISA, tệp doi-chieu có mã giao dịch và nội dung chuyển khoản. Hệ thống chưa tự phát hành hoá đơn.")
    text, html_body = go_mail.compose(f"Bảng kê lập hoá đơn ngày {vn_day(day)}", lines, footer="Email tự động của Xanh24 Go!")
    go_mail.deliver(mail_to(), f"Bảng kê lập hoá đơn ngày {vn_day(day)}: {len(items)} giao dịch", text, html_body,
                    files=[(f"hoa-don-misa-{day}.xlsx", misa_file(day, items)), (f"doi-chieu-{day}.xlsx", check_file(day, items, warn))] if items or warn else [])
    return {"day": day, "n": len(items), "amount": sum(r["amount"] for r in items), "sepay": sepay, "at": now()}


def sent(day):
    r = q("SELECT result FROM xu_ops WHERE account_id=0 AND idem_key=?", ("hoa-don:" + day,), one=True)
    return json.loads(r["result"]) if r and r["result"] else None


def send_once(day, sepay=True):
    """Gửi một lần cho mỗi ngày. Trả None nếu đã gửi hoặc một lượt khác đang gửi. Lỗi thì nhả khoá để lượt sau gửi lại."""
    key = "hoa-don:" + day
    with X.tx() as conn:  # lượt trước bị ngắt giữa chừng: khoá cũ quá 15 phút thì bỏ
        conn.execute("DELETE FROM xu_ops WHERE account_id=0 AND idem_key=? AND result='' AND created_at<?", (key, now() - 900))
    try:
        with X.tx() as conn:
            conn.execute("INSERT INTO xu_ops(account_id, idem_key, kind, result, created_at) VALUES(0,?,?,'',?)", (key, "invoice_mail", now()))
    except Exception as e:
        if X._is_dup(e):
            return None
        raise
    try:
        res = send(day, sepay)
    except Exception:
        with X.tx() as conn:
            conn.execute("DELETE FROM xu_ops WHERE account_id=0 AND idem_key=? AND result=''", (key,))
        raise
    with X.tx() as conn:
        conn.execute("UPDATE xu_ops SET result=? WHERE account_id=0 AND idem_key=?", (json.dumps(res), key))
    return res


def run(at=None):
    """Gửi mọi ngày còn thiếu tới hôm qua."""
    at = at or datetime.now(ICT)
    out = []
    for back in range(LOOKBACK, 0, -1):
        day = (at.date() - timedelta(days=back)).isoformat()
        if day < FIRST_DAY or sent(day):
            continue
        try:
            r = send_once(day)
        except Exception as e:
            print(f"[xu_invoice] {day}: {type(e).__name__}: {e}", flush=True)
            r = {"day": day, "error": f"{type(e).__name__}: {e}"[:200]}
            if at.hour >= 3 and type(e).__name__ == "GatewayError":
                try:
                    r = send_once(day, sepay=False)
                except Exception as e2:
                    print(f"[xu_invoice] {day} (không SePay): {type(e2).__name__}: {e2}", flush=True)
        if r:
            out.append(r)
    return out


@xinv.route("/api/public/xu/invoice/cron", methods=["GET", "POST"])
def api_cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(ok=False), 401
    if not X.enabled():
        return jsonify(ok=True, skipped=True)
    r = run()
    bad = any("error" in x for x in r)
    return jsonify(ok=not bad, days=r), 500 if bad else 200


def _day():
    try:
        d = date.fromisoformat(str(request.args.get("day") or ""))
    except ValueError:
        return None
    return d.isoformat() if d <= datetime.now(ICT).date() else None


@xinv.route("/api/admin/xu/invoice")
@require("users.manage")
def admin_file():
    bad = X._admin_guard()
    if bad:
        return bad
    day = _day()
    if not day:
        return jsonify(ok=False, error="Chọn ngày, không quá hôm nay"), 400
    name, make = FILES["check" if request.args.get("kind") == "check" else "misa"]
    try:
        data = make(day, rows(day))
    except Exception as e:
        return jsonify(ok=False, error=f"Chưa lập được bảng: {e}"[:200]), 502
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename={name}-{day}.xlsx", "Cache-Control": "no-store"})


@xinv.route("/api/admin/xu/invoice/send", methods=["POST"])
@require("users.manage")
def admin_send():
    """Gửi lại email của một ngày (không tính là lượt gửi tự động)."""
    bad = X._admin_guard()
    if bad:
        return bad
    day = _day()
    if not day:
        return jsonify(ok=False, error="Chọn ngày, không quá hôm nay"), 400
    try:
        r = send(day)
    except Exception as e:
        return jsonify(ok=False, error=f"Chưa gửi được: {e}"[:200]), 502
    audit("xu_invoice_mail", "xu_invoice", day, {"n": r["n"]})
    return jsonify(ok=True, to=mail_to(), **r)
