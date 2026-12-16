"""SePay — VA động khớp tiền BIDV ("VA theo đơn hàng"): mỗi lần khách bấm thanh toán một đơn, hệ thống xin SePay
một tài khoản ảo (VA) riêng với ĐÚNG số tiền của đơn và thời hạn. Khách chuyển sai số tiền thì BIDV từ chối;
VA hết hạn/huỷ thì không nhận tiền nữa. Tiền về tài khoản chuyên thu BIDV, SePay gọi webhook
`POST /api/public/partner/webhook/bank` với `code` = mã đơn SePay (= txn_ref của mình) → hệ thống tự xác nhận.

Biến môi trường (chỉ đọc từ env, không lưu repo/DB):
- SEPAY_API_TOKEN       : token tạo ở my.sepay.vn → API Access (bắt buộc để bật cổng)
- SEPAY_BANK_ACCOUNT_ID : UUID tài khoản ngân hàng trong SePay (không có thì tự tìm theo SEPAY_ACCOUNT_NUMBER,
                          hoặc tài khoản BIDV duy nhất, qua GET /v2/bank-accounts)
- SEPAY_ACCOUNT_NUMBER  : số tài khoản chuyên thu BIDV (vd 8603081688) để tự tìm UUID
- SEPAY_VA_TTL_MIN      : thời hạn mỗi VA, phút (mặc định 1440 = 24 giờ)
- SEPAY_API_URL         : mặc định https://userapi.sepay.vn/v2
Tài liệu: https://developer.sepay.vn/vi/sepay-api/v2/don-hang/bat-dau-nhanh
"""
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from .base import Gateway, GatewayError, PaymentLink, PaymentRequest
from .vietqr import build_payload

API_URL = "https://userapi.sepay.vn/v2"
BIDV_BIN = "970418"
_ACCOUNT_CACHE = {}


class SepayVA(Gateway):
    name = "sepay_va"
    label = "Chuyển khoản BIDV (QR riêng cho đơn, tự xác nhận)"

    def __init__(self, env=None, opener=None):
        e = env if env is not None else os.environ
        self.token = str(e.get("SEPAY_API_TOKEN", "")).strip()
        self.ba = str(e.get("SEPAY_BANK_ACCOUNT_ID", "")).strip()
        self.acct_no = re.sub(r"\D", "", str(e.get("SEPAY_ACCOUNT_NUMBER", "")))
        self.url = (str(e.get("SEPAY_API_URL", "")).strip() or API_URL).rstrip("/")
        try:
            self.ttl_min = max(15, min(60 * 24 * 30, int(e.get("SEPAY_VA_TTL_MIN") or 1440)))
        except (TypeError, ValueError):
            self.ttl_min = 1440
        self.opener = opener or urllib.request.urlopen

    def enabled(self):
        return bool(self.token)

    # ---- HTTP
    def _call(self, method, path, payload=None, timeout=20):
        data = json.dumps(payload).encode() if payload is not None else None
        rq = urllib.request.Request(self.url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self.opener(rq, timeout=timeout) as r:
                body = r.read().decode() or "{}"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                j = json.loads(e.read().decode() or "{}")
                detail = str(j.get("error_code") or j.get("message") or "")[:120]
            except Exception:
                pass
            raise GatewayError(f"SePay HTTP {e.code}" + (f": {detail}" if detail else ""))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GatewayError(f"Không gọi được SePay: {type(e).__name__}")
        try:
            return json.loads(body)
        except ValueError:
            raise GatewayError("SePay trả dữ liệu không phải JSON")

    def account_id(self):
        """UUID tài khoản ngân hàng: env, hoặc tìm một lần qua API rồi nhớ trong tiến trình."""
        if self.ba:
            return self.ba
        key = (self.token[-8:], self.acct_no)
        if key in _ACCOUNT_CACHE:
            return _ACCOUNT_CACHE[key]
        items = (self._call("GET", "/bank-accounts") or {}).get("data") or []
        if self.acct_no:
            pick = [a for a in items if re.sub(r"\D", "", str(a.get("account_number") or "")) == self.acct_no]
        else:
            pick = [a for a in items if str(a.get("bank_short_name") or a.get("bank_code") or "").upper() == "BIDV"
                    or str(a.get("bank_bin") or "") == BIDV_BIN]
        if len(pick) != 1 or not pick[0].get("id"):
            raise GatewayError("Không xác định được tài khoản BIDV trong SePay: đặt SEPAY_BANK_ACCOUNT_ID hoặc SEPAY_ACCOUNT_NUMBER")
        _ACCOUNT_CACHE[key] = str(pick[0]["id"])
        return _ACCOUNT_CACHE[key]

    # ---- Gateway
    def create_payment(self, req: PaymentRequest, now=None):
        """Tạo đơn SePay + VA khớp đúng số tiền. order_code = txn_ref (mã đơn X24… + đuôi riêng mỗi lần tạo)."""
        code = re.sub(r"[^A-Za-z0-9]", "", req.txn_ref).upper()
        if not 6 <= len(code) <= 50 or int(req.amount_vnd) <= 0:
            raise GatewayError("Mã giao dịch hoặc số tiền không hợp lệ cho SePay")
        ba = self.account_id()
        j = self._call("POST", f"/bank-accounts/{ba}/orders", {
            "amount": int(req.amount_vnd), "order_code": code, "duration": self.ttl_min * 60, "with_qrcode": "0"})
        d = (j or {}).get("data") or {}
        va = str(d.get("va_number") or "").strip()
        if not va or int(d.get("amount") or 0) != int(req.amount_vnd):
            raise GatewayError("SePay không trả VA đúng số tiền")
        now = now or datetime.now(timezone.utc)
        exp = str(d.get("expired_at") or "") or (now + timedelta(minutes=self.ttl_min)).isoformat()
        try:
            payload = build_payload(BIDV_BIN, va, int(req.amount_vnd), "")
        except ValueError:
            payload = ""
        qr_url = str(d.get("qr_code_url") or "")
        return PaymentLink("sepay_va", code, qr_url=qr_url if qr_url.startswith("https://") else "", qr_payload=payload, extra={
            "sepay_order_id": str(d.get("id") or ""), "va_number": va, "bank_name": str(d.get("bank_name") or "BIDV"),
            "account_holder": str(d.get("va_holder_name") or d.get("account_holder_name") or ""),
            "expired_at": exp, "ba": ba})

    def cancel(self, ba, order_id):
        """Huỷ đơn SePay (mọi VA chưa trả của đơn chuyển sang Cancelled). Best-effort: lỗi chỉ ghi log ở nơi gọi."""
        if not (ba and order_id):
            return False
        self._call("DELETE", f"/bank-accounts/{ba}/orders/{order_id}")
        return True

    def parse_notification(self, data):  # xác nhận đi qua webhook ngân hàng chung (parse_bank_webhook)
        return None
