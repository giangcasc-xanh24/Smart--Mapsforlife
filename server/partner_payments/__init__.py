"""Đăng ký cổng thanh toán. Thêm cổng mới = thêm lớp Gateway + một dòng ở `gateways()`."""
import hmac
import os
import re

from .base import Gateway, GatewayError, Notification, PaymentLink, PaymentRequest  # noqa: F401
from .momo import MoMo
from .vietqr import VietQR
from .vnpay import VNPay
from .vnpayqr import VnpayQR


def gateways(settings=None, env=None, vnpayqr=None):
    """{tên: Gateway} chỉ gồm cổng đã cấu hình. `settings` = dict partner.settings (tài khoản ngân hàng cho VietQR);
    `vnpayqr` = cài đặt "vnpay_qr" của CSDL chính (mã QR điểm thu VNPAY + bật/tắt). VNPAY-QR đứng đầu khi bật."""
    s = settings or {}
    all_ = [VnpayQR(vnpayqr), VNPay(env), MoMo(env),
            VietQR(s.get("bank_name", ""), s.get("account_number", ""), s.get("account_holder", ""), s.get("bank_bin", ""))]
    return {g.name: g for g in all_ if g.enabled()}


ORDER_CODE_RE = re.compile(r"X24[A-HJ-NP-Z2-9]{6}")


def parse_bank_webhook(data: dict, headers, key: str):
    """Webhook ngân hàng/đối tác (SePay, Casso...): cần header `Authorization: Apikey <BANK_WEBHOOK_KEY>`.
    Trả Notification(provider='bank_webhook') hoặc None. Chỉ tính tiền VÀO tài khoản."""
    given = str(headers.get("Authorization", "")).removeprefix("Apikey ").strip()
    if not key or not given or not hmac.compare_digest(given, key):
        return None
    content = str(data.get("content") or data.get("description") or data.get("transferContent") or "").upper().replace(" ", "")
    m = ORDER_CODE_RE.search(content)
    if not m or str(data.get("transferType", "in")).lower() not in ("in", "credit"):
        return None
    try:
        amount = int(float(data.get("transferAmount") if data.get("transferAmount") is not None else data.get("amount")))
    except (TypeError, ValueError):
        return None
    tid = str(data.get("id") or data.get("referenceCode") or data.get("transactionId") or "")
    return Notification("bank_webhook", m.group(0), amount, True, provider_txn_id=tid, raw={k: data[k] for k in list(data)[:20]})
