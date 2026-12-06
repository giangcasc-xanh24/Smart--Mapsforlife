"""Route thanh toán tự động của Cổng đối tác (VNPay, MoMo, VietQR + webhook ngân hàng).

Được `modules/partner.py` gọi khi đã có DATABASE_URL_PARTNER. `h` là các hàm dùng chung (tx, rows, err, body, event, ...).
Nguyên tắc: CHỈ IPN/webhook đã xác thực chữ ký mới đổi trạng thái đơn; trang return chỉ để hiển thị cho khách.
"""
import json
import os
import uuid
from datetime import datetime, timezone

from flask import Response, g, jsonify, redirect, request

import partner_logic as pl
import partner_payments as pp
from partner_payments.base import GatewayError, PaymentRequest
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

    def settle(cur, n):
        """Ghi nhận một thông báo đã xác thực. Trả 'ok' | 'duplicate' | 'not_found' | 'bad_amount' | 'failed_recorded'."""
        raw = json.dumps(n.raw, default=str)
        if n.provider == "bank_webhook":
            cur.execute("SELECT id, status, amount_vnd FROM partner.orders WHERE code=%s FOR UPDATE", (n.txn_ref,))
            o = cur.fetchone()
            if not o:
                return "not_found"
            if o[2] != n.amount_vnd:
                return "bad_amount"
            if not n.provider_txn_id:
                return "not_found"
            cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status, raw) "
                        "VALUES (%s,'bank_webhook',%s,%s,'succeeded',%s::jsonb) ON CONFLICT (provider, provider_txn_id) DO NOTHING RETURNING id",
                        (o[0], n.provider_txn_id, n.amount_vnd, raw))
            if not cur.fetchone():
                return "duplicate"
            advance(cur, o[0], o[1], n.provider_txn_id, "chuyển khoản ngân hàng")
            return "ok"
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

    def gws(cur):
        return pp.gateways(h.settings_map(cur))

    @app.route("/api/partner/payment-methods", endpoint=f"mod_{KEY}_pay_methods")
    @h.partner_required
    def pay_methods():
        try:
            with h.tx() as cur:
                items = [{"name": x.name, "label": x.label} for x in gws(cur).values()]
        except Exception as e:
            return h.db_failure("pay_methods", e)
        return jsonify(items=items)

    @app.route("/api/partner/orders/<oid>/pay", methods=["POST"], endpoint=f"mod_{KEY}_order_pay")
    @h.partner_required
    def order_pay(oid):
        method = str(h.body().get("method") or "")
        try:
            with h.tx() as cur:
                order = h.own_order(cur, oid, lock=True)
                if not order:
                    return h.err("Không tìm thấy đơn", 404)
                if order["status"] != "pending_payment":
                    return h.err("Đơn không ở trạng thái chờ thanh toán", 409)
                gw = gws(cur).get(method)
                if not gw:
                    return h.err("Phương thức thanh toán chưa được bật", 400)
                if method != "vietqr":
                    cur.execute("SELECT count(*) FROM partner.payments WHERE order_id=%s AND status='pending'", (order["id"],))
                    if cur.fetchone()[0] >= 10:
                        return h.err("Quá nhiều lần thử thanh toán, vui lòng chọn chuyển khoản hoặc liên hệ quản trị", 429)
                txn = f"{order['code']}{uuid.uuid4().hex[:8].upper()}"
                root = base_url()
                link = gw.create_payment(PaymentRequest(
                    txn_ref=txn, order_code=order["code"], amount_vnd=order["amount_vnd"], description=f"Thanh toan don {order['code']}",
                    return_url=f"{root}/api/public/partner/pay/{method}/return", ipn_url=f"{root}/api/public/partner/pay/{method}/ipn",
                    client_ip=client_ip()))
                if method != "vietqr":
                    cur.execute("INSERT INTO partner.payments(order_id, provider, provider_txn_id, amount_vnd, status) VALUES (%s,%s,%s,%s,'pending')",
                                (order["id"], method, txn, order["amount_vnd"]))
        except GatewayError as e:
            h.log("order_pay", e)
            return h.err("Cổng thanh toán đang lỗi, vui lòng thử lại hoặc chọn chuyển khoản", 502)
        except Exception as e:
            return h.db_failure("order_pay", e)
        return jsonify(ok=True, provider=method, pay_url=link.pay_url, qr_url=link.qr_url, qr_payload=link.qr_payload,
                       deeplink=link.deeplink, amount_vnd=order["amount_vnd"], transfer_content=order["code"])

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
        n = pp.parse_bank_webhook(request.get_json(silent=True) or {}, request.headers, os.environ.get("BANK_WEBHOOK_KEY", "").strip())
        if not n:
            return jsonify(success=False), 401
        r = process(n)
        return jsonify(success=r in ("ok", "duplicate"), result=r), (200 if r != "error" else 500)
