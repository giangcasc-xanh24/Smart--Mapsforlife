"""Giao diện chung cho cổng thanh toán. Không phụ thuộc Flask/DB/hosting: chỉ nhận dict và trả dict.

Mỗi cổng (VNPay, MoMo, VietQR) cài đặt `Gateway`. Khoá bí mật CHỈ đọc từ biến môi trường, không lưu repo/DB.
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional


class GatewayError(Exception):
    """Lỗi gọi/cấu hình cổng; thông điệp an toàn để ghi log (không chứa khoá)."""


@dataclass
class PaymentRequest:
    txn_ref: str            # mã giao dịch duy nhất mỗi lần thử (dùng đối soát)
    order_code: str         # mã đơn (X24xxxxxx), dùng làm nội dung chuyển khoản
    amount_vnd: int
    description: str
    return_url: str
    ipn_url: str
    client_ip: str = "127.0.0.1"
    expires_minutes: int = 30


@dataclass
class PaymentLink:
    provider: str
    txn_ref: str
    pay_url: str = ""       # trang thanh toán của cổng (VNPay: có QR động theo số tiền)
    qr_url: str = ""        # ảnh/URL QR nếu có
    qr_payload: str = ""    # chuỗi EMVCo để tự vẽ QR
    deeplink: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Notification:
    """Kết quả đã XÁC THỰC chữ ký của một IPN/return."""
    provider: str
    txn_ref: str
    amount_vnd: int
    success: bool
    provider_txn_id: str = ""
    code: str = ""
    raw: dict = field(default_factory=dict)


class Gateway:
    name = ""
    label = ""

    def enabled(self) -> bool:
        raise NotImplementedError

    def create_payment(self, req: PaymentRequest) -> PaymentLink:
        raise NotImplementedError

    def parse_notification(self, data: dict) -> Optional[Notification]:
        """Trả Notification nếu chữ ký hợp lệ; None nếu sai chữ ký/thiếu trường."""
        raise NotImplementedError


def http_json(url, payload, timeout=30, opener=None):
    """POST JSON, trả dict. `opener` để test thay thế."""
    data = json.dumps(payload).encode()
    rq = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json; charset=UTF-8"}, method="POST")
    try:
        with (opener or urllib.request.urlopen)(rq, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise GatewayError(f"HTTP {e.code} từ {url.split('/')[2]}")
    except (urllib.error.URLError, ValueError, TimeoutError) as e:
        raise GatewayError(f"Không gọi được {url.split('/')[2]}: {type(e).__name__}")
