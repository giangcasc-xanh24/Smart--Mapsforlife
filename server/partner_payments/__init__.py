"""Đăng ký cổng thanh toán. Thêm cổng mới = thêm lớp Gateway + một dòng ở `gateways()`."""
import hashlib
import hmac
import os
import re
import time

from .base import Gateway, GatewayError, Notification, PaymentLink, PaymentRequest  # noqa: F401
from .momo import MoMo
from .sepay import SepayVA
from .vietqr import VietQR
from .vnpay import VNPay
from .vnpayqr import VnpayQR


def gateways(settings=None, env=None, vnpayqr=None):
    """{tên: Gateway} chỉ gồm cổng đã cấu hình. `settings` = dict partner.settings (tài khoản ngân hàng cho VietQR);
    `vnpayqr` = cài đặt "vnpay_qr" của CSDL chính (mã QR điểm thu VNPAY + bật/tắt). VNPAY-QR đứng đầu khi bật.
    SePay VA (có SEPAY_API_TOKEN) đứng trước VietQR: cùng là chuyển khoản BIDV nhưng mỗi đơn một VA khớp tiền, tự xác nhận."""
    s = settings or {}
    all_ = [VnpayQR(vnpayqr), SepayVA(env), VNPay(env), MoMo(env),
            VietQR(s.get("bank_name", ""), s.get("account_number", ""), s.get("account_holder", ""), s.get("bank_bin", ""))]
    return {g.name: g for g in all_ if g.enabled()}


ORDER_CODE_RE = re.compile(r"X24[A-HJ-NP-Z2-9]{6}")


def webhook_authorized(headers, raw_body: bytes, key: str, hmac_secret: str = "", now=None) -> bool:
    """Webhook SePay/Casso: chấp nhận `Authorization: Apikey <BANK_WEBHOOK_KEY>` hoặc chữ ký HMAC-SHA256 của SePay
    (`X-SePay-Signature: sha256=<hex>` trên chuỗi "<X-SePay-Timestamp>.<body gốc>", lệch giờ ≤ 300 giây) khi có SEPAY_WEBHOOK_SECRET."""
    given = str(headers.get("Authorization", "") or "").removeprefix("Apikey ").strip()
    if key and given and hmac.compare_digest(given, key):
        return True
    sig = str(headers.get("X-SePay-Signature", "") or "").strip()
    ts = str(headers.get("X-SePay-Timestamp", "") or "").strip()
    if hmac_secret and sig.startswith("sha256=") and ts.isdigit():
        if abs((now if now is not None else time.time()) - int(ts)) > 300:
            return False
        exp = hmac.new(hmac_secret.encode(), ts.encode() + b"." + (raw_body or b""), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig[7:].lower(), exp)
    return False


def parse_bank_webhook(data: dict, headers, key: str, raw_body: bytes = b"", hmac_secret: str = ""):
    """Webhook ngân hàng/đối tác (SePay, Casso...): cần xác thực (xem webhook_authorized).
    Trả Notification(provider='bank_webhook') hoặc None. Chỉ tính tiền VÀO tài khoản.
    Mã đơn tìm ở `code` (SePay VA theo đơn: = mã đơn SePay) rồi tới nội dung chuyển khoản; `code` gốc giữ ở Notification.code."""
    if not webhook_authorized(headers, raw_body, key, hmac_secret):
        return None
    return parse_bank_payload(data)


def parse_bank_payload(data: dict):
    """Phần phân tích nội dung (đã xác thực). None = không phải tiền vào có mã đơn."""
    if str(data.get("transferType", "in")).lower() not in ("in", "credit"):
        return None
    full = re.sub(r"[^A-Z0-9]", "", str(data.get("code") or "").upper())
    content = str(data.get("content") or data.get("description") or data.get("transferContent") or "").upper().replace(" ", "")
    if re.match(r"XU[A-HJ-NP-Z2-9]{7}", full):  # đơn nạp Xu (tui_xu), không phải đơn quảng cáo
        return None
    m = ORDER_CODE_RE.search(full) or ORDER_CODE_RE.search(content)
    if not m:
        return None
    try:
        amount = int(float(data.get("transferAmount") if data.get("transferAmount") is not None else data.get("amount")))
    except (TypeError, ValueError):
        return None
    tid = str(data.get("id") or data.get("referenceCode") or data.get("transactionId") or "")
    return Notification("bank_webhook", m.group(0), amount, True, provider_txn_id=tid, code=full if full.startswith(m.group(0)) else "",
                        raw={k: data[k] for k in list(data)[:20]})
