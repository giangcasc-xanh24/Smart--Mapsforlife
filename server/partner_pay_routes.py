"""Route thanh toán tự động của Cổng đối tác (VNPay, MoMo, VietQR, SePay VA BIDV + webhook ngân hàng).

Được `modules/partner.py` gọi khi đã có DATABASE_URL_PARTNER. `h` là các hàm dùng chung (tx, rows, err, body, event, ...).
Nguyên tắc: CHỈ IPN/webhook đã xác thực chữ ký mới đổi trạng thái đơn; trang return chỉ để hiển thị cho khách.
"""
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

from flask import Response, g, jsonify, redirect, request

import partner_logic as pl
import partner_payments as pp
from partner_payments.base import GatewayError, PaymentRequest
from partner_payments.sepay import BIDV_BIN
from partner_payments.vietqr import resolve_bin
from partner_payments.vnpay import VNPay


def register(app, ctx, h):
    KEY = "partner"

    def base_url():
        return (os.environ.get("XANH24_PUBLIC_URL", "").strip() or request.host_url).rstrip("/")

    def client_ip():
        return (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote_addr or "127.0.0.1")

    def advance(cur, oid, status, ref, via):
        """Đơn đã nhận tiền -> chờ duyệt (cùng logic confirm-payment thủ công)."""
        if status == "pending_payment":
            due = pl.add_working_hours(datetime.now(timezone.utc))
            cur.execute("UPDATE partner.orders SET status='in_review', paid_at=now(), review_due_at=%s, updated_at=now() WHERE id=%s", (due, oid))
            h.event(cur, oid, "pending_payment", "paid", f"gateway:{via}", f"Đã nhận tiền qua {via}, mã GD {ref}")
            h.event(cur, oid, "paid", "in_review", "system", "Chờ duyệt nội dung (hạn 4 giờ làm việc)")
            h.after_paid(cur, oid)
        else:  # thanh toán đến muộn (đơn đã huỷ/hoàn...) -> không tự đổi trạng thái, báo admin xử lý
            h.event(cur, oid, status, status, f"gateway:{via}", f"CẦN XỬ LÝ: nhận tiền ({ref}) khi đơn ở trạng thái {status}, hoàn tiền thủ công")

    def settle_by_code(cur, provider, code, amount, txn_id, raw, via):
        """Tiền về có ghi mã đơn (webhook ngân hàng, báo cáo VNPAY): khớp mã + đúng số tiền, mỗi mã GD chỉ dùng một lần."""
        cur.execute("SELECT id, status, amount_vnd FROM partner.orders WHERE code=%s FOR UPDATE", (code,))
        o = cur.fetchone()
        if not o:
            return "not_found"
        if o[2] != amount:
            return "bad_amount"
        if not txn_id:
            return "not_found"
        cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status, raw) "
                    "VALUES (%s,%s,%s,%s,'succeeded',%s::jsonb) ON CONFLICT (provider, provider_txn_id) DO NOTHING RETURNING id",
                    (o[0], provider, txn_id, amount, raw))
        if not cur.fetchone():
            return "duplicate"
        advance(cur, o[0], o[1], txn_id, via)
        return "ok"

    def settle(cur, n):
        """Ghi nhận một thông báo đã xác thực. Trả 'ok' | 'duplicate' | 'not_found' | 'bad_amount' | 'failed_recorded'."""
        raw = json.dumps(n.raw, default=str)
        if n.provider == "bank_webhook":
            return settle_by_code(cur, "bank_webhook", n.txn_ref, n.amount_vnd, n.provider_txn_id, raw, "chuyển khoản ngân hàng")
        cur.execute("SELECT id, order_id, amount_vnd, status FROM partner.payments WHERE provider=%s AND provider_txn_id=%s FOR UPDATE",
                    (n.provider, n.txn_ref))
        p = cur.fetchone()
        if not p:
            return "not_found"
        if p[3] == "succeeded":
            return "duplicate"
        if p[2] != n.amount_vnd:
            return "bad_amount"
        if not n.success:
            cur.execute("UPDATE partner.payments SET status='failed', raw=%s::jsonb, updated_at=now() WHERE id=%s", (raw, p[0]))
            return "failed_recorded"
        cur.execute("UPDATE partner.payments SET status='succeeded', raw=%s::jsonb, updated_at=now() WHERE id=%s", (raw, p[0]))
        cur.execute("SELECT status FROM partner.orders WHERE id=%s FOR UPDATE", (p[1],))
        advance(cur, p[1], cur.fetchone()[0], n.provider_txn_id or n.txn_ref, n.provider)
        return "ok"

    def qr_cfg():
        try:
            from db import get_setting
            return get_setting("vnpay_qr", {}) or {}
        except Exception as e:
            h.log("vnpay_qr_cfg", e)
            return {}

    def gws(cur):
        return pp.gateways(h.settings_map(cur), vnpayqr=qr_cfg())

    def sepay_pending(cur, order_id):
        """VA SePay gần nhất còn hạn ít nhất 5 phút của đơn (thông tin lưu ở partner.payments.raw.sepay)."""
        cur.execute("SELECT raw FROM partner.payments WHERE order_id=%s AND provider='sepay_va' AND status='pending' ORDER BY id DESC LIMIT 1",
                    (order_id,))
        r = cur.fetchone()
        info = ((r[0] if isinstance(r[0], dict) else json.loads(r[0] or "{}")) if r else {}).get("sepay") or {}
        try:
            exp = datetime.fromisoformat(str(info.get("expired_at") or "").replace("Z", "+00:00").replace(" ", "T"))
            if exp.tzinfo is None:  # SePay trả giờ Việt Nam không kèm múi giờ
                exp = exp.replace(tzinfo=timezone(timedelta(hours=7)))
        except ValueError:
            return None
        return info if info.get("va_number") and exp > datetime.now(timezone.utc) + timedelta(minutes=5) else None

    def sepay_out(order, info):
        out = dict(ok=True, provider="sepay_va", amount_vnd=order["amount_vnd"], transfer_content=order["code"],
                   qr_url=info.get("qr_url", ""), qr_payload=info.get("qr_payload", ""), pay_url="", deeplink="",
                   bank_name=info.get("bank_name", "BIDV"), account_number=info.get("va_number", ""),
                   account_holder=info.get("account_holder", ""), expires_at=info.get("expired_at", ""))
        return pay_extra(out, resolve_bin(out["bank_name"]) or BIDV_BIN, out["account_number"], out["account_holder"])

    def pay_extra(out, bin_, account, holder):
        """Cho trình duyệt tự vẽ / lưu ảnh QR và mở thẳng app ngân hàng, ví (bank_apps, web/js/x24-pay.js)."""
        import go_qr
        from bank_apps import pay_fields
        if out.get("qr_payload"):
            try:
                out["qr"] = {"m": go_qr.encode(out["qr_payload"], max_len=300)}
            except ValueError as e:  # vẫn trả đơn: khách còn ảnh QR và thông tin chuyển khoản
                h.log("pay_qr", e)
        out["dl"] = pay_fields(bin_, account, out["amount_vnd"], out["transfer_content"], holder)
        return out

    @app.route("/api/partner/payment-methods", endpoint=f"mod_{KEY}_pay_methods")
    @h.partner_required
    def pay_methods():
        try:
            with h.tx() as cur:
                items = [{"name": x.name, "label": x.label} for x in gws(cur).values()]
        except Exception as e:
            return h.db_failure("pay_methods", e)
        return jsonify(items=items)

    class PayErr(Exception):
        def __init__(self, msg, code):
            super().__init__(msg)
            self.code = code

    def start_pay(oid, method, owner=None):
        """Lấy cách trả tiền của một đơn đang chờ. owner: chủ đơn khi người mở không phải chủ đơn (người thân trả hộ)."""
        try:
            with h.tx() as cur:
                order = h.own_order(cur, oid, lock=True, owner=owner)
                if not order:
                    raise PayErr("Không tìm thấy đơn", 404)
                if order["status"] != "pending_payment":
                    raise PayErr("Đơn không ở trạng thái chờ thanh toán", 409)
                gw = gws(cur).get(method)
                if not gw:
                    raise PayErr("Phương thức thanh toán chưa được bật", 400)
                if method == "sepay_va":  # VA còn hạn của đơn này → dùng lại, không xin VA mới mỗi lần bấm
                    reuse = sepay_pending(cur, order["id"])
                    if reuse:
                        return sepay_out(order, reuse)
                if method != "vietqr":
                    cur.execute("SELECT count(*) FROM partner.payments WHERE order_id=%s AND status='pending'", (order["id"],))
                    if cur.fetchone()[0] >= 10:
                        raise PayErr("Quá nhiều lần thử thanh toán, vui lòng chọn chuyển khoản hoặc liên hệ quản trị", 429)
                txn = f"{order['code']}{uuid.uuid4().hex[:8].upper()}"
                root = base_url()
                link = gw.create_payment(PaymentRequest(
                    txn_ref=txn, order_code=order["code"], amount_vnd=order["amount_vnd"], description=f"Thanh toan don {order['code']}",
                    return_url=f"{root}/api/public/partner/pay/{method}/return", ipn_url=f"{root}/api/public/partner/pay/{method}/ipn",
                    client_ip=client_ip()))
                if method == "sepay_va":
                    info = dict(link.extra, qr_url=link.qr_url, qr_payload=link.qr_payload)
                    cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status, raw) "
                                "VALUES (%s,%s,%s,%s,'pending',%s::jsonb)", (order["id"], method, link.txn_ref, order["amount_vnd"],
                                                                            json.dumps({"sepay": info})))
                    return sepay_out(order, info)
                if method != "vietqr":
                    cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status) VALUES (%s,%s,%s,%s,'pending')",
                                (order["id"], method, txn, order["amount_vnd"]))
        except PayErr:
            raise
        except GatewayError as e:
            h.log("order_pay", e)
            raise PayErr("Cổng thanh toán đang lỗi, vui lòng thử lại hoặc chọn chuyển khoản", 502)
        out = dict(ok=True, provider=method, pay_url=link.pay_url, qr_url=link.qr_url, qr_payload=link.qr_payload,
                   deeplink=link.deeplink, amount_vnd=order["amount_vnd"], transfer_content=order["code"])
        if method == "vietqr":
            out.update(bank_name=gw.bank_name, account_number=gw.account, account_holder=gw.holder)
            pay_extra(out, gw.bin, gw.account, gw.holder)
        if method == "vnpayqr":  # trình duyệt tự vẽ QR từ ma trận (không gửi chuỗi QR ra dịch vụ ngoài)
            import go_qr
            out["qr"] = {"m": go_qr.encode(link.qr_payload, max_len=300)}
            out["store"] = link.extra.get("store", "")
        return out

    @app.route("/api/partner/orders/<oid>/pay", methods=["POST"], endpoint=f"mod_{KEY}_order_pay")
    @h.partner_required
    def order_pay(oid):
        try:
            return jsonify(**start_pay(oid, str(h.body().get("method") or "")))
        except PayErr as e:
            return h.err(str(e), e.code)
        except Exception as e:
            return h.db_failure("order_pay", e)

    def order_for_family(owner, oid, qr=True):
        """Đơn quảng cáo cho người thân trả hộ (pay_ask): chỉ chuyển khoản ngân hàng, không trả ghi chú hay nội dung chiến dịch."""
        with h.tx() as cur:
            order = h.own_order(cur, oid, owner=owner)
            names = list(gws(cur)) if order and qr else []
        if not order:
            return None
        st = "pending" if order["status"] == "pending_payment" else "off" if order["status"] in ("cancelled", "refunded") else "paid"
        out = {"code": order["code"], "amount_vnd": order["amount_vnd"], "status": st}
        if st == "pending":
            for m in [m for m in ("sepay_va", "vietqr") if m in names]:
                try:
                    r = start_pay(oid, m, owner)
                except PayErr as e:
                    if e.code == 409:  # vừa được trả hoặc huỷ
                        return order_for_family(owner, oid, False)
                    continue
                out.update({k: r.get(k) for k in ("transfer_content", "qr", "dl", "expires_at") if r.get(k)},
                           bank={"bank_name": r.get("bank_name", ""), "account_no": r.get("account_number", ""), "holder": r.get("account_holder", "")})
                break
        return out

    app.config["X24_ORDER_PAY"] = order_for_family

    def process(n):
        try:
            with h.tx() as cur:
                return settle(cur, n)
        except Exception as e:
            h.log("settle", e)
            return "error"

    @app.route("/api/public/partner/pay/vnpay/ipn", endpoint=f"mod_{KEY}_vnpay_ipn")
    def vnpay_ipn():
        n = VNPay().parse_notification(request.args.to_dict())
        if not n:
            return jsonify(VNPay.ipn_reply("97", "Invalid signature"))
        r = process(n)
        code = {"ok": ("00", "Confirm Success"), "failed_recorded": ("00", "Confirm Success"), "duplicate": ("02", "Order already confirmed"),
                "not_found": ("01", "Order not found"), "bad_amount": ("04", "Invalid amount")}.get(r, ("99", "Unknown error"))
        return jsonify(VNPay.ipn_reply(*code))

    @app.route("/api/public/partner/pay/momo/ipn", methods=["POST"], endpoint=f"mod_{KEY}_momo_ipn")
    def momo_ipn():
        n = pp.MoMo().parse_notification(request.get_json(silent=True) or {})
        if not n:
            return Response(status=400)
        return Response(status=204 if process(n) != "error" else 500)

    def back(method, ok):
        code = (request.args.get("vnp_TxnRef") or request.args.get("orderId") or "")[:9]
        return redirect(f"/partner/?pay={ok}&order={code}", 302)

    @app.route("/api/public/partner/pay/vnpay/return", endpoint=f"mod_{KEY}_vnpay_return")
    def vnpay_return():
        n = VNPay().parse_notification(request.args.to_dict())
        return back("vnpay", "unverified" if not n else ("ok" if n.success else "fail"))

    @app.route("/api/public/partner/pay/momo/return", endpoint=f"mod_{KEY}_momo_return")
    def momo_return():
        n = pp.MoMo().parse_notification(request.args.to_dict())
        return back("momo", "unverified" if not n else ("ok" if n.success else "fail"))

    @app.route("/api/public/partner/webhook/bank", methods=["POST"], endpoint=f"mod_{KEY}_bank_webhook")
    def bank_webhook():
        """SePay/Casso báo tiền vào. SePay coi là thành công CHỈ khi nhận HTTP 200 + đúng {"success": true};
        giao dịch không liên quan (tiền ra, không có mã) cũng trả như vậy để SePay không gửi lại mãi."""
        raw_body = request.get_data(cache=True) or b""
        if not pp.webhook_authorized(request.headers, raw_body, os.environ.get("BANK_WEBHOOK_KEY", "").strip(),
                                     os.environ.get("SEPAY_WEBHOOK_SECRET", "").strip()):
            return jsonify(success=False), 401
        data = request.get_json(silent=True) or {}
        n = pp.parse_bank_payload(data)
        r = "ignored"
        if n:
            r = None
            if n.code:  # VA theo đơn SePay: `code` = mã đã tạo VA → ghi nhận đúng dòng chờ của VA đó
                try:
                    with h.tx() as cur:
                        cur.execute("SELECT 1 FROM partner.payments WHERE provider='sepay_va' AND provider_txn_id=%s", (n.code,))
                        hit = cur.fetchone()
                except Exception as e:
                    h.log("bank_webhook_lookup", e)
                    hit = None
                    r = "error"
                if hit:
                    r = process(pp.Notification("sepay_va", n.code, n.amount_vnd, True, provider_txn_id=n.provider_txn_id or n.code, raw=n.raw))
            if r is None:
                r = process(n)
        else:
            r = topup_from_webhook(data)
        if r not in ("ok", "duplicate", "ignored"):
            h.log("bank_webhook", f"kết quả {r} cho giao dịch {str(data.get('id') or '')[:40]}")
        if r == "error":
            return jsonify(success=False), 500
        return jsonify(success=True)

    def topup_from_webhook(data):
        """Tiền vào có mã nạp Xu (XU…) → Túi Xu (cộng một lần). Không có mã nào → 'ignored'."""
        try:
            import tui_xu
        except Exception:
            return "ignored"
        if str(data.get("transferType", "in")).lower() not in ("in", "credit") or not tui_xu.enabled():
            return "ignored"
        text = (str(data.get("code") or "") + " " + str(data.get("content") or data.get("description") or "")).upper().replace(" ", "")
        m = tui_xu.TOPUP_CODE_RE.search(text)
        tid = str(data.get("id") or data.get("referenceCode") or "")
        if not tid:
            return "ignored"
        try:
            code = m.group(0) if m else tui_xu.topup_code_of_va(data.get("subAccount"))
            if not code:
                return "ignored"
            amount = int(float(data.get("transferAmount") if data.get("transferAmount") is not None else data.get("amount")))
            return tui_xu.settle_topup(code, amount, "bank_webhook:" + tid, "bank_webhook")
        except Exception as e:
            h.log("bank_webhook_topup", e)
            return "error"

    def sepay_cancel(order_id):
        """Đơn bị huỷ → huỷ các VA SePay còn chờ (best-effort) để khách không chuyển nhầm vào VA cũ."""
        from partner_payments.sepay import SepayVA
        gw = SepayVA()
        if not gw.enabled():
            return
        try:
            with h.tx() as cur:
                cur.execute("UPDATE partner.payments SET status='failed', updated_at=now() WHERE order_id=%s AND provider='sepay_va' "
                            "AND status='pending' RETURNING raw", (order_id,))
                rows = cur.fetchall()
        except Exception as e:
            h.log("sepay_cancel", e)
            return
        for (raw,) in rows:
            info = (raw if isinstance(raw, dict) else json.loads(raw or "{}")).get("sepay") or {}
            try:
                gw.cancel(info.get("ba"), info.get("sepay_order_id"))
            except Exception as e:
                h.log("sepay_cancel", e)

    app.config["X24_SEPAY_CANCEL"] = sepay_cancel

    # ---- đối soát VNPAY-QR: admin tải file "Danh sách giao dịch" xuất từ cổng VNPAY
    @app.route(f"/api/modules/{KEY}/admin/vnpay-import", methods=["POST"], endpoint=f"mod_{KEY}_vnpay_import")
    @ctx.require("users.manage")
    def vnpay_import():
        """Khớp từng giao dịch thành công với đơn chờ thanh toán:
        - có mã đơn X24xxxxxx trong số hoá đơn / mã đơn hàng / nội dung → khớp mã + đúng số tiền thì tự xác nhận;
        - có mã nạp Xu (XU…) → chuyển sang Túi Xu (cộng Xu một lần duy nhất);
        - không có mã: nếu đúng MỘT đơn chờ cùng số tiền đã mở QR VNPAY trước giờ giao dịch (≤ 24 giờ) → gợi ý, admin bấm xác nhận.
        Mỗi mã giao dịch VNPAY chỉ dùng một lần (tải lại cùng file không cộng hai lần)."""
        from partner_payments.vnpayqr import parse_report, read_xlsx
        f = request.files.get("file")
        if not f:
            return h.err("Chọn file .xlsx xuất từ cổng VNPAY")
        data = f.read(8_000_001)
        if len(data) > 8_000_000:
            return h.err("File quá lớn (tối đa 8 MB)", 413)
        try:
            items = parse_report(read_xlsx(data))
        except Exception as e:  # file sai mẫu / hỏng
            return h.err(str(e) if isinstance(e, ValueError) else "Không đọc được file xlsx")
        cfg = qr_cfg()
        term = str(cfg.get("terminal") or "").strip().lower()
        try:
            import tui_xu
        except Exception:
            tui_xu = None
        out, stats = [], {}
        for it in items[:3000]:
            res, code = "", ""
            if not it["ok"]:
                res = "not_success"
            elif term and term not in (it["terminal"] + " " + it["store"]).lower():
                res = "other_terminal"
            else:
                up = it["texts"].upper().replace(" ", "")
                m = pp.ORDER_CODE_RE.search(up)
                xm = tui_xu.TOPUP_CODE_RE.search(up) if tui_xu else None
                raw = json.dumps({"vnpay_report": {k: (str(v) if k == "time" else v) for k, v in it.items() if k != "texts"},
                                  "by": g.user["username"]}, default=str)
                if m:
                    code = m.group(0)
                    try:
                        with h.tx() as cur:
                            res = settle_by_code(cur, "vnpay_report", code, it["amount"], it["txn"], raw, "VNPAY-QR")
                    except Exception as e:
                        h.log("vnpay_import", e)
                        res = "error"
                elif xm and tui_xu and tui_xu.enabled():
                    code = xm.group(0)
                    res = tui_xu.settle_topup(code, it["amount"], "vnpay_report:" + it["txn"], g.user["username"])
                else:
                    res = "no_code"
                    if it["time"]:
                        try:
                            with h.tx() as cur:
                                cur.execute("SELECT DISTINCT o.id, o.code FROM partner.orders o JOIN partner.payments p ON p.order_id=o.id "
                                            "WHERE o.status='pending_payment' AND o.amount_vnd=%s AND p.provider='vnpayqr' "
                                            "AND p.created_at <= (%s::timestamp AT TIME ZONE 'Asia/Ho_Chi_Minh') + interval '5 minutes' "
                                            "AND p.created_at >= (%s::timestamp AT TIME ZONE 'Asia/Ho_Chi_Minh') - interval '24 hours'",
                                            (it["amount"], it["time"], it["time"]))
                                cand = cur.fetchall()
                                if len(cand) == 1:
                                    cur.execute("SELECT 1 FROM partner.payments WHERE provider='vnpay_report' AND provider_txn_id=%s", (it["txn"],))
                                    if not cur.fetchone():
                                        res, code = "suggest", cand[0][1]
                        except Exception as e:
                            h.log("vnpay_import_suggest", e)
            stats[res] = stats.get(res, 0) + 1
            if res not in ("other_terminal", "not_success"):
                out.append({"txn": it["txn"], "time": it["time"].strftime("%d/%m %H:%M") if it["time"] else "", "amount": it["amount"],
                            "store": it["store"], "code": code, "result": res})
        ctx.audit("partner.vnpay_import", "partner_payments", "", {"rows": len(items), "stats": stats})
        return jsonify(ok=True, rows=len(items), stats=stats, items=out[:500])

    # ---- cài đặt VNPAY-QR (lưu ở CSDL chính, khoá "vnpay_qr"; không có khoá bí mật)
    def qr_view(cfg):
        from partner_payments.vnpayqr import check_payload
        info = None
        if cfg.get("payload"):
            try:
                info = check_payload(cfg["payload"])
            except ValueError:
                info = None
        return {"configured": bool(info), "on": bool(cfg.get("on") and info), "terminal": cfg.get("terminal", ""),
                "info": info, "tested_at": cfg.get("tested_at", "")}

    @app.route(f"/api/modules/{KEY}/admin/vnpay-qr", methods=["GET", "PUT"], endpoint=f"mod_{KEY}_vnpay_qr")
    @ctx.require("users.manage")
    def vnpay_qr_settings():
        from db import set_setting
        from partner_payments.vnpayqr import check_payload
        cfg = dict(qr_cfg())
        if request.method == "PUT":
            d = h.body()
            if "payload" in d:
                p = "".join(str(d.get("payload") or "").split("\n")).strip()
                if p:
                    try:
                        check_payload(p)
                    except ValueError as e:
                        return h.err(str(e))
                cfg["payload"] = p
            if "terminal" in d:
                cfg["terminal"] = " ".join(str(d.get("terminal") or "").split())[:40]
            if "on" in d:
                cfg["on"] = bool(d.get("on"))
            if d.get("tested"):
                cfg["tested_at"] = datetime.now(timezone.utc).isoformat()
            set_setting("vnpay_qr", cfg)
            ctx.audit("partner.vnpay_qr_update", "settings", "vnpay_qr", {k: cfg.get(k) for k in ("on", "terminal")})
        return jsonify(**qr_view(cfg))

    @app.route(f"/api/modules/{KEY}/admin/vnpay-qr/test", methods=["POST"], endpoint=f"mod_{KEY}_vnpay_qr_test")
    @ctx.require("users.manage")
    def vnpay_qr_test():
        """QR thử (mặc định 2.000đ, mã TEST…) để quét bằng app ngân hàng thật trước khi bật cho khách."""
        import go_qr
        from partner_payments.vnpayqr import build_dynamic
        cfg = qr_cfg()
        if not cfg.get("payload"):
            return h.err("Chưa nhập mã QR điểm thu VNPAY")
        try:
            amount = max(1000, min(50000, int(h.body().get("amount") or 2000)))
        except (TypeError, ValueError):
            amount = 2000
        code = "TEST" + uuid.uuid4().hex[:5].upper()
        try:
            qr = build_dynamic(cfg["payload"], amount, code)
        except ValueError as e:
            return h.err(str(e))
        return jsonify(ok=True, amount_vnd=amount, code=code, qr={"m": go_qr.encode(qr, max_len=300)})
