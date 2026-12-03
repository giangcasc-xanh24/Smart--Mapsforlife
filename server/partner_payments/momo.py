"""MoMo (captureWallet, API v2): tạo link/QR, nhận IPN, chữ ký HMAC-SHA256.

Biến môi trường: MOMO_PARTNER_CODE, MOMO_ACCESS_KEY, MOMO_SECRET_KEY, MOMO_ENDPOINT (mặc định sandbox).
"""
import hashlib
import hmac
import os

from .base import Gateway, GatewayError, Notification, PaymentLink, PaymentRequest, http_json

SANDBOX = "https://test-payment.momo.vn"
CREATE_FIELDS = ["accessKey", "amount", "extraData", "ipnUrl", "orderId", "orderInfo", "partnerCode", "redirectUrl", "requestId", "requestType"]
IPN_FIELDS = ["accessKey", "amount", "extraData", "message", "orderId", "orderInfo", "orderType", "partnerCode", "payType",
              "requestId", "responseTime", "resultCode", "transId"]


def sign(fields, values: dict, secret: str) -> str:
    raw = "&".join(f"{k}={'' if values.get(k) is None else values.get(k)}" for k in fields)
    return hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()


class MoMo(Gateway):
    name = "momo"
    label = "Ví MoMo"

    def __init__(self, env=None, opener=None):
        e = env if env is not None else os.environ
        self.partner = e.get("MOMO_PARTNER_CODE", "").strip()
        self.access = e.get("MOMO_ACCESS_KEY", "").strip()
        self.secret = e.get("MOMO_SECRET_KEY", "").strip()
        self.base = (e.get("MOMO_ENDPOINT", "").strip() or SANDBOX).rstrip("/")
        self.opener = opener

    def enabled(self):
        return bool(self.partner and self.access and self.secret)

    def create_payment(self, req: PaymentRequest):
        v = {"accessKey": self.access, "amount": str(req.amount_vnd), "extraData": "", "ipnUrl": req.ipn_url,
             "orderId": req.txn_ref, "orderInfo": f"Thanh toan don {req.order_code}", "partnerCode": self.partner,
             "redirectUrl": req.return_url, "requestId": req.txn_ref, "requestType": "captureWallet"}
        payload = {k: v[k] for k in v if k != "accessKey"}
        payload.update(partnerName="Xanh24", storeId="Xanh24", lang="vi", autoCapture=True,
                       signature=sign(CREATE_FIELDS, v, self.secret))
        res = http_json(f"{self.base}/v2/gateway/api/create", payload, opener=self.opener)
        if res.get("resultCode") != 0 or not res.get("payUrl"):
            raise GatewayError(f"MoMo từ chối tạo giao dịch (resultCode={res.get('resultCode')})")
        return PaymentLink("momo", req.txn_ref, pay_url=res["payUrl"], qr_url=res.get("qrCodeUrl", ""), deeplink=res.get("deeplink", ""))

    def parse_notification(self, data):
        got = str(data.get("signature") or "")
        v = dict(data, accessKey=self.access)
        if not self.secret or not got or not hmac.compare_digest(got.lower(), sign(IPN_FIELDS, v, self.secret)):
            return None
        try:
            amount = int(data.get("amount"))
        except (TypeError, ValueError):
            return None
        return Notification("momo", str(data.get("orderId") or ""), amount, str(data.get("resultCode")) == "0",
                            provider_txn_id=str(data.get("transId") or ""), code=str(data.get("resultCode")),
                            raw={k: x for k, x in data.items() if k != "signature"})
