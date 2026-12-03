"""VNPay (pay v2.1.0): chuyển hướng sang cổng; IPN server-to-server; chữ ký HMAC-SHA512.

Mã QR động theo số tiền: chọn vnp_BankCode=VNPAYQR thì trang VNPay hiển thị ngay QR cho đúng số tiền đơn;
tiền VNPay đối soát và chuyển về tài khoản ngân hàng đã đăng ký với VNPay (BIDV) theo hợp đồng.
Biến môi trường: VNPAY_TMN_CODE, VNPAY_HASH_SECRET, VNPAY_URL (mặc định sandbox).
"""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from .base import Gateway, Notification, PaymentLink, PaymentRequest

SANDBOX_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
ICT = timezone(timedelta(hours=7))


def sign(params: dict, secret: str) -> str:
    items = sorted((k, str(v)) for k, v in params.items()
                   if k.startswith("vnp_") and k not in ("vnp_SecureHash", "vnp_SecureHashType") and str(v) != "")
    raw = "&".join(f"{k}={quote_plus(v)}" for k, v in items)
    return hmac.new(secret.encode(), raw.encode(), hashlib.sha512).hexdigest()


class VNPay(Gateway):
    name = "vnpay"
    label = "VNPay (QR động / thẻ / app ngân hàng)"

    def __init__(self, env=None):
        e = env if env is not None else os.environ
        self.tmn = e.get("VNPAY_TMN_CODE", "").strip()
        self.secret = e.get("VNPAY_HASH_SECRET", "").strip()
        self.url = e.get("VNPAY_URL", "").strip() or SANDBOX_URL
        self.bank_code = e.get("VNPAY_BANK_CODE", "VNPAYQR").strip()  # rỗng = để khách chọn phương thức

    def enabled(self):
        return bool(self.tmn and self.secret)

    def create_payment(self, req: PaymentRequest, now=None):
        now = (now or datetime.now(ICT)).astimezone(ICT)
        p = {
            "vnp_Version": "2.1.0", "vnp_Command": "pay", "vnp_TmnCode": self.tmn,
            "vnp_Amount": req.amount_vnd * 100, "vnp_CurrCode": "VND", "vnp_TxnRef": req.txn_ref,
            "vnp_OrderInfo": f"Thanh toan don {req.order_code}", "vnp_OrderType": "other", "vnp_Locale": "vn",
            "vnp_ReturnUrl": req.return_url, "vnp_IpAddr": req.client_ip,
            "vnp_CreateDate": now.strftime("%Y%m%d%H%M%S"),
            "vnp_ExpireDate": (now + timedelta(minutes=req.expires_minutes)).strftime("%Y%m%d%H%M%S"),
        }
        if self.bank_code:
            p["vnp_BankCode"] = self.bank_code
        items = sorted((k, str(v)) for k, v in p.items())
        query = "&".join(f"{k}={quote_plus(v)}" for k, v in items)
        return PaymentLink("vnpay", req.txn_ref, pay_url=f"{self.url}?{query}&vnp_SecureHash={sign(p, self.secret)}")

    def parse_notification(self, data):
        got = str(data.get("vnp_SecureHash") or "")
        if not self.secret or not got or not hmac.compare_digest(got.lower(), sign(data, self.secret)):
            return None
        try:
            amount = int(data.get("vnp_Amount")) // 100
        except (TypeError, ValueError):
            return None
        ok = data.get("vnp_ResponseCode") == "00" and data.get("vnp_TransactionStatus", "00") == "00"
        return Notification("vnpay", str(data.get("vnp_TxnRef") or ""), amount, ok,
                            provider_txn_id=str(data.get("vnp_TransactionNo") or ""), code=str(data.get("vnp_ResponseCode") or ""),
                            raw={k: v for k, v in data.items() if k.startswith("vnp_") and k != "vnp_SecureHash"})

    @staticmethod
    def ipn_reply(code, message):
        return {"RspCode": code, "Message": message}
