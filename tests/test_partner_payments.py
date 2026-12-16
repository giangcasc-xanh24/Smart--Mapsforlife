"""Cổng thanh toán: chữ ký VNPay/MoMo, VietQR (CRC16), webhook ngân hàng, và logic ghi nhận (settle) bằng con trỏ giả."""
import hashlib, hmac, json, os, sys
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
import partner_payments as pp
from partner_payments import vnpay, momo, vietqr
from partner_payments.base import GatewayError, PaymentRequest


def check(cond, msg):
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    print("  ✓", msg)

REQ = PaymentRequest("X24ABC234AAAA1111", "X24ABC234", 2500000, "d", "https://x.vn/return", "https://x.vn/ipn", "1.2.3.4")

# --- VNPay
env = {"VNPAY_TMN_CODE": "DEMOV210", "VNPAY_HASH_SECRET": "SECRET"}
vp = pp.VNPay(env)
check(vp.enabled() and not pp.VNPay({}).enabled(), "VNPay bật khi đủ TMN_CODE + HASH_SECRET")
link = vp.create_payment(REQ, now=datetime(2026, 12, 3, 10, 0, 0, tzinfo=vnpay.ICT))
q = dict(parse_qsl(urlsplit(link.pay_url).query))
check(link.pay_url.startswith(vnpay.SANDBOX_URL), "mặc định dùng sandbox")
check(q["vnp_Amount"] == "250000000" and q["vnp_BankCode"] == "VNPAYQR", "số tiền ×100, mặc định QR động VNPAYQR")
check(q["vnp_CreateDate"] == "20261203100000" and q["vnp_ExpireDate"] == "20261203103000", "ngày tạo/hết hạn theo giờ VN")
n = vp.parse_notification(dict(q, vnp_ResponseCode="00"))
check(n is None, "thêm trường sau khi ký → chữ ký sai bị từ chối")
ipn = {"vnp_TmnCode": "DEMOV210", "vnp_Amount": "250000000", "vnp_TxnRef": REQ.txn_ref, "vnp_ResponseCode": "00",
       "vnp_TransactionStatus": "00", "vnp_TransactionNo": "14000001", "vnp_PayDate": "20261203101010"}
ipn["vnp_SecureHash"] = vnpay.sign(ipn, "SECRET")
n = vp.parse_notification(dict(ipn))
check(n and n.success and n.amount_vnd == 2500000 and n.txn_ref == REQ.txn_ref and n.provider_txn_id == "14000001", "IPN hợp lệ được phân tích đúng")
check(vp.parse_notification(dict(ipn, vnp_Amount="100")) is None, "đổi số tiền → từ chối")
check(vp.parse_notification({k: v for k, v in ipn.items() if k != "vnp_SecureHash"}) is None, "thiếu chữ ký → từ chối")
bad = dict(ipn, vnp_ResponseCode="24"); bad["vnp_SecureHash"] = vnpay.sign(bad, "SECRET")
check(vp.parse_notification(bad).success is False, "khách huỷ (mã 24) → success=False")
raw = "&".join(f"{k}={v}" for k, v in sorted((k, v) for k, v in ipn.items() if k != "vnp_SecureHash"))
check(vnpay.sign(ipn, "SECRET") == hmac.new(b"SECRET", raw.encode(), hashlib.sha512).hexdigest(), "HMAC-SHA512 trên chuỗi tham số đã sắp xếp")

# --- MoMo
menv = {"MOMO_PARTNER_CODE": "MOMO", "MOMO_ACCESS_KEY": "AK", "MOMO_SECRET_KEY": "SK"}
sent = {}
class Resp:
    def __init__(s, d): s.d = d
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s): return json.dumps(s.d).encode()
def fake_ok(rq, timeout=0):
    sent.update(json.loads(rq.data)); sent["_url"] = rq.full_url
    return Resp({"resultCode": 0, "payUrl": "https://test-payment.momo.vn/pay?t=1", "qrCodeUrl": "momo://qr", "deeplink": "momo://x"})
mm = pp.MoMo(menv, opener=fake_ok)
l = mm.create_payment(REQ)
check(sent["_url"] == "https://test-payment.momo.vn/v2/gateway/api/create" and sent["requestType"] == "captureWallet", "gọi /v2/gateway/api/create captureWallet")
exp_raw = ("accessKey=AK&amount=2500000&extraData=&ipnUrl=https://x.vn/ipn&orderId=X24ABC234AAAA1111&orderInfo=Thanh toan don X24ABC234"
           "&partnerCode=MOMO&redirectUrl=https://x.vn/return&requestId=X24ABC234AAAA1111&requestType=captureWallet")
check(sent["signature"] == hmac.new(b"SK", exp_raw.encode(), hashlib.sha256).hexdigest(), "chữ ký tạo giao dịch đúng thứ tự trường a→z")
check("accessKey" not in sent and l.pay_url and l.qr_url, "không gửi accessKey trong body; trả payUrl + QR")
try:
    pp.MoMo(menv, opener=lambda rq, timeout=0: Resp({"resultCode": 1006})).create_payment(REQ); check(False, "phải lỗi")
except GatewayError:
    check(True, "MoMo từ chối → GatewayError")
mi = {"partnerCode": "MOMO", "orderId": REQ.txn_ref, "requestId": REQ.txn_ref, "amount": 2500000, "orderInfo": "x", "orderType": "momo_wallet",
      "transId": 777, "resultCode": 0, "message": "Successful.", "payType": "qr", "responseTime": 1700000000000, "extraData": ""}
mi["signature"] = momo.sign(momo.IPN_FIELDS, dict(mi, accessKey="AK"), "SK")
n = mm.parse_notification(dict(mi))
check(n and n.success and n.provider_txn_id == "777" and n.amount_vnd == 2500000, "IPN MoMo hợp lệ")
check(mm.parse_notification(dict(mi, amount=1)) is None, "IPN MoMo đổi số tiền → từ chối")

# --- VietQR
check(vietqr.crc16("123456789") == "29B1", "CRC16-CCITT đúng vector chuẩn")
pl = vietqr.build_payload("970418", "8603041688", 2500000, "X24ABC234")
check(pl[-8:-4] == "6304" and pl[-4:] == vietqr.crc16(pl[:-4]), "chuỗi VietQR có CRC cuối hợp lệ")
check("QRIBFTTA" in pl and "5407" + "2500000" in pl and "0809X24ABC234" in pl, "chứa dịch vụ, số tiền 2.500.000 và nội dung = mã đơn")
check(vietqr.resolve_bin("BIDV - CN Thành Đô") == "970418", "suy ra BIN BIDV từ tên ngân hàng")
vq = pp.VietQR("BIDV - CN Thành Đô", "8603041688", "Cong ty Synera")
lk = vq.create_payment(REQ)
check(lk.qr_payload == pl and "970418-8603041688" in lk.qr_url and "amount=2500000" in lk.qr_url, "VietQR trả payload + ảnh QR theo số tiền")
check(not pp.VietQR("", "", "").enabled(), "VietQR tắt khi chưa có tài khoản")
gw = pp.gateways({"bank_name": "BIDV - CN", "account_number": "1", "account_holder": "A"}, env={})
check(list(gw) == ["vietqr"], "registry chỉ gồm cổng đã cấu hình")

# --- webhook ngân hàng
body = {"id": 9001, "transferType": "in", "transferAmount": 2500000, "content": "CK x24abc234 thanh toan"}
n = pp.parse_bank_webhook(body, {"Authorization": "Apikey K"}, "K")
check(n and n.txn_ref == "X24ABC234" and n.amount_vnd == 2500000 and n.provider_txn_id == "9001", "tách mã đơn từ nội dung chuyển khoản")
check(pp.parse_bank_webhook(body, {"Authorization": "Apikey bad"}, "K") is None and pp.parse_bank_webhook(body, {}, "") is None, "sai/thiếu khoá webhook → từ chối")
check(pp.parse_bank_webhook(dict(body, transferType="out"), {"Authorization": "Apikey K"}, "K") is None, "tiền ra không tính")
check(pp.parse_bank_webhook(dict(body, content="khong co ma"), {"Authorization": "Apikey K"}, "K") is None, "nội dung không có mã đơn → bỏ qua")


# --- SePay VA động khớp tiền (BIDV)
from partner_payments import sepay
seen = []
def sp_fake(rq, timeout=0):
    seen.append((rq.get_method(), rq.full_url, json.loads(rq.data) if rq.data else None, rq.get_header("Authorization")))
    if rq.full_url.endswith("/bank-accounts"):
        return Resp({"data": [{"id": "ba-1", "account_number": "8603081688", "bank_short_name": "BIDV"},
                              {"id": "ba-2", "account_number": "999", "bank_short_name": "ACB"}]})
    b = json.loads(rq.data)
    return Resp({"status": "success", "data": {"id": "o-1", "order_code": b["order_code"], "va_number": "V5A0008ABC123", "amount": b["amount"],
                 "bank_name": "BIDV", "va_holder_name": "SYNERA", "expired_at": "2026-12-17 10:00:00", "qr_code_url": "https://qr.sepay.vn/x.png"}})
check(not pp.SepayVA({}).enabled() and "sepay_va" not in pp.gateways({}, env={}), "SePay tắt khi chưa có SEPAY_API_TOKEN")
sv = pp.SepayVA({"SEPAY_API_TOKEN": "T", "SEPAY_ACCOUNT_NUMBER": "8603 081 688"}, opener=sp_fake)
lk = sv.create_payment(REQ)
check(seen[0][1] == "https://userapi.sepay.vn/v2/bank-accounts" and seen[1][1] == "https://userapi.sepay.vn/v2/bank-accounts/ba-1/orders",
      "tự tìm UUID tài khoản BIDV theo số tài khoản rồi tạo đơn")
check(seen[1][2] == {"amount": 2500000, "order_code": "X24ABC234AAAA1111", "duration": 86400, "with_qrcode": "0"} and seen[1][3] == "Bearer T",
      "gửi đúng số tiền (VA khớp tiền), mã đơn, thời hạn 24 giờ, token Bearer")
check(lk.extra["va_number"] == "V5A0008ABC123" and "0113V5A0008ABC123" in lk.qr_payload and "54072500000" in lk.qr_payload,
      "trả VA + chuỗi VietQR tới VA đúng số tiền")
try:
    pp.SepayVA({"SEPAY_API_TOKEN": "T", "SEPAY_BANK_ACCOUNT_ID": "b"}, opener=lambda rq, timeout=0: Resp({"data": {"va_number": "V1", "amount": 1}})).create_payment(REQ)
    check(False, "phải lỗi")
except GatewayError:
    check(True, "SePay trả VA sai số tiền → GatewayError")
gw = pp.gateways({"bank_name": "BIDV", "account_number": "1"}, env={"SEPAY_API_TOKEN": "T"})
check(list(gw) == ["sepay_va", "vietqr"], "SePay VA đứng trước VietQR khi bật")
hook = {"id": 42, "gateway": "BIDV", "code": "X24ABC234AAAA1111", "content": "chuyen tien", "transferType": "in", "transferAmount": 2500000}
n = pp.parse_bank_webhook(hook, {"Authorization": "Apikey K"}, "K")
check(n and n.txn_ref == "X24ABC234" and n.code == "X24ABC234AAAA1111" and n.provider_txn_id == "42", "webhook SePay: lấy mã từ trường code")
raw_b = json.dumps(hook).encode()
sig = "sha256=" + hmac.new(b"S", b"1700000000." + raw_b, hashlib.sha256).hexdigest()
hh = {"X-SePay-Signature": sig, "X-SePay-Timestamp": "1700000000"}
check(pp.webhook_authorized(hh, raw_b, "", "S", now=1700000100), "chữ ký HMAC SePay hợp lệ")
check(not pp.webhook_authorized(hh, raw_b + b" ", "", "S", now=1700000100), "sửa body → chữ ký sai")
check(not pp.webhook_authorized(hh, raw_b, "", "S", now=1700000400), "lệch giờ > 300 giây → từ chối")
check(not pp.webhook_authorized(hh, raw_b, "", "", now=1700000100), "chưa đặt SEPAY_WEBHOOK_SECRET → không nhận HMAC")

# --- ghi nhận thanh toán: đảm bảo idempotent và khoá dòng (kiểm tra SQL thật cần Postgres; xem docs/PARTNER_PORTAL.md)
src = open(os.path.join(ROOT, "server", "partner_pay_routes.py"), encoding="utf-8").read()
check("ON CONFLICT (provider, provider_txn_id) DO NOTHING" in src and "FOR UPDATE" in src, "ghi nhận idempotent theo (provider, provider_txn_id) và khoá dòng")
print("OK")
