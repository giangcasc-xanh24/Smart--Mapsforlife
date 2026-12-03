"""VietQR (chuẩn NAPAS/EMVCo): sinh chuỗi QR động theo số tiền + nội dung (mã đơn), tự tính CRC16, không gọi mạng.

QR chỉ chuyển khoản trực tiếp tới tài khoản ngân hàng; việc XÁC NHẬN thanh toán cần webhook ngân hàng/đối tác
(SePay, Casso, API ngân hàng...) hoặc admin đối soát tay. BIN BIDV = 970418.
Ảnh QR: dùng img.vietqr.io (công khai, không cần khoá) hoặc tự vẽ từ `payload` bằng thư viện QR bất kỳ.
"""
import re
from urllib.parse import quote

from .base import Gateway, PaymentLink, PaymentRequest

BANK_BINS = {"BIDV": "970418", "VCB": "970436", "VIETCOMBANK": "970436", "TCB": "970407", "TECHCOMBANK": "970407",
             "MB": "970422", "MBBANK": "970422", "ACB": "970416", "VPBANK": "970432", "VIETINBANK": "970415",
             "AGRIBANK": "970405", "TPBANK": "970423", "SACOMBANK": "970403"}


def crc16(s: str) -> str:
    crc = 0xFFFF
    for b in s.encode():
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def tlv(tag, value):
    return f"{tag}{len(value):02d}{value}"


def build_payload(bin_code: str, account: str, amount_vnd: int = 0, content: str = "") -> str:
    """Chuỗi VietQR chuyển nhanh 24/7 tới số tài khoản (QRIBFTTA)."""
    if not re.fullmatch(r"\d{6}", bin_code or "") or not re.fullmatch(r"[0-9A-Za-z]{1,19}", account or ""):
        raise ValueError("BIN hoặc số tài khoản không hợp lệ")
    consumer = tlv("00", bin_code) + tlv("01", account)
    merchant = tlv("00", "A000000727") + tlv("01", consumer) + tlv("02", "QRIBFTTA")
    body = tlv("00", "01") + tlv("01", "12" if amount_vnd else "11") + tlv("38", merchant) + tlv("53", "704")
    if amount_vnd:
        body += tlv("54", str(int(amount_vnd)))
    body += tlv("58", "VN")
    if content:
        body += tlv("62", tlv("08", re.sub(r"[^\x20-\x7E]", "", content)[:25]))
    body += "6304"
    return body + crc16(body)


def resolve_bin(bank_name: str, explicit: str = "") -> str:
    if re.fullmatch(r"\d{6}", explicit or ""):
        return explicit
    key = re.sub(r"[^A-Z]", "", (bank_name or "").upper().split("-")[0])
    return BANK_BINS.get(key, "")


class VietQR(Gateway):
    name = "vietqr"
    label = "VietQR (chuyển khoản theo QR)"

    def __init__(self, bank_name="", account_number="", account_holder="", bin_code=""):
        self.bank_name, self.account, self.holder = bank_name, account_number, account_holder
        self.bin = resolve_bin(bank_name, bin_code)

    def enabled(self):
        return bool(self.bin and self.account)

    def create_payment(self, req: PaymentRequest):
        payload = build_payload(self.bin, self.account, req.amount_vnd, req.order_code)
        img = (f"https://img.vietqr.io/image/{self.bin}-{self.account}-compact2.png?amount={req.amount_vnd}"
               f"&addInfo={quote(req.order_code)}&accountName={quote(self.holder)}")
        return PaymentLink("vietqr", req.txn_ref, qr_url=img, qr_payload=payload)

    def parse_notification(self, data):  # VietQR không có IPN; xác nhận qua webhook ngân hàng (xem bank_webhook)
        return None
