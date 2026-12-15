"""VNPAY-QR theo điểm thu (mã QR in sẵn của VNPAY cấp cho từng quầy, VD điểm thu SYNERA05).

Mã in sẵn là QR TĨNH: khách quét xong phải tự gõ số tiền, và không có gì cho biết khoản tiền thuộc đơn nào.
Mô-đun này lấy chính dữ liệu của mã tĩnh đó (chuẩn EMVCo, AID VNPAY A000000775) rồi tạo QR ĐỘNG cho từng đơn:
- điền sẵn số tiền (tag 54), đổi tag 01 từ 11 (tĩnh) sang 12 (động);
- ghi mã đơn vào "số hoá đơn" (62.01) và "mục đích giao dịch" (62.08) để đối soát;
- giữ nguyên mã đơn vị (MID), điểm thu (TID), ngân hàng nhận: tiền vẫn về VNPAY rồi về tài khoản công ty theo hợp đồng.

Không gọi mạng, không cần khoá bí mật. Việc XÁC NHẬN tiền về làm bằng một trong hai cách:
1. Admin tải file "Danh sách giao dịch" (xlsx) xuất từ cổng VNPAY lên /admin → `parse_report` + tự khớp mã đơn / số tiền.
2. Khi VNPAY cấp IPN cho điểm thu (mã kết nối + khoá bí mật) thì nhận báo có tự động (chưa bật, chờ VNPAY).

Dữ liệu mã tĩnh lưu trong cài đặt CSDL (không để trong repo). Trước khi bật cho khách, phải quét thử 1 lần
bằng app ngân hàng thật để chắc VNPAY chấp nhận QR có số tiền điền sẵn.
"""
import re
from datetime import datetime

from .base import Gateway, PaymentLink, PaymentRequest
from .vietqr import crc16, tlv

VNPAY_AID = "A000000775"


def parse_tlv(s: str):
    """Tách chuỗi EMVCo thành danh sách (tag, giá trị). Lỗi định dạng → ValueError."""
    out, i = [], 0
    while i < len(s):
        if i + 4 > len(s):
            raise ValueError("Chuỗi QR bị cắt cụt")
        tag, n = s[i:i + 2], s[i + 2:i + 4]
        if not (tag.isdigit() and n.isdigit()):
            raise ValueError("Chuỗi QR không đúng chuẩn EMVCo")
        n = int(n)
        val = s[i + 4:i + 4 + n]
        if len(val) != n:
            raise ValueError("Chuỗi QR bị cắt cụt")
        out.append((tag, val))
        i += 4 + n
    return out


def check_payload(payload: str):
    """Kiểm tra mã tĩnh VNPAY: đúng CRC, có AID VNPAY. Trả dict thông tin hiển thị (không gồm toàn bộ chuỗi)."""
    p = (payload or "").strip()
    if len(p) < 30 or len(p) > 400:
        raise ValueError("Chuỗi QR không hợp lệ")
    if p[-8:-4] != "6304" or crc16(p[:-4]) != p[-4:].upper():
        raise ValueError("Sai mã kiểm tra (CRC): hãy dán đúng toàn bộ chuỗi đọc được từ mã QR")
    items = dict(parse_tlv(p[:-8]))
    acc = None
    for tag in [f"{k:02d}" for k in range(26, 52)]:
        if tag in items:
            sub = dict(parse_tlv(items[tag]))
            if sub.get("00") == VNPAY_AID:
                acc = (tag, sub)
                break
    if not acc:
        raise ValueError("Đây không phải mã QR thanh toán của VNPAY")
    add = dict(parse_tlv(items.get("62", ""))) if items.get("62") else {}
    return {"merchant_id": acc[1].get("01", ""), "name": items.get("59", ""), "city": items.get("60", ""),
            "store": add.get("03", "").strip(), "terminal": add.get("07", "").strip(), "mcc": items.get("52", "")}


def clean_text(s, n=25):
    return re.sub(r"[^0-9A-Za-z .\-]", "", str(s or ""))[:n].strip()


def build_dynamic(payload: str, amount_vnd: int, bill: str, purpose: str = "") -> str:
    """Tạo QR động từ mã tĩnh: điền số tiền + mã đơn, tính lại CRC."""
    p = (payload or "").strip()
    check_payload(p)
    if int(amount_vnd) <= 0:
        raise ValueError("Số tiền phải lớn hơn 0")
    items = parse_tlv(p[:-8])
    add = dict(parse_tlv(dict(items).get("62", ""))) if dict(items).get("62") else {}
    bill = clean_text(bill)
    if bill:
        add["01"] = bill
    if purpose or bill:
        add["08"] = clean_text(purpose or bill)
    fields = [(t, v) for t, v in items if t not in ("01", "54", "62")]
    fields += [("01", "12"), ("54", str(int(amount_vnd))), ("62", "".join(tlv(k, add[k]) for k in sorted(add)))]
    fields.sort(key=lambda x: x[0])  # 00 đứng đầu, các tag tăng dần, 63 (CRC) cuối cùng
    body = "".join(tlv(t, v) for t, v in fields) + "6304"
    return body + crc16(body)


class VnpayQR(Gateway):
    name = "vnpayqr"
    label = "VNPAY-QR (quét bằng app ngân hàng / ví)"

    def __init__(self, cfg=None):
        c = cfg or {}
        self.payload = str(c.get("payload") or "").strip()
        self.on = bool(c.get("on"))
        try:
            self.info = check_payload(self.payload) if self.payload else None
        except ValueError:
            self.info = None

    def enabled(self):
        return bool(self.on and self.info)

    def create_payment(self, req: PaymentRequest):
        qr = build_dynamic(self.payload, req.amount_vnd, req.order_code)
        return PaymentLink("vnpayqr", req.txn_ref, qr_payload=qr, extra={"store": (self.info or {}).get("store", "")})

    def parse_notification(self, data):  # IPN của VNPAY-QR cần VNPAY cấp khoá cho điểm thu; chưa có
        return None


# ---------------------------------------------------------------- báo cáo giao dịch VNPAY (xlsx)
HEADER_KEYS = {
    "time": ("thời gian gd", "thời gian giao dịch"),
    "txn": ("mã giao dịch",),
    "terminal": ("mã điểm thu",),
    "store": ("điểm thu",),
    "bill": ("số hóa đơn", "số hoá đơn"),
    "order": ("mã đơn hàng",),
    "amount": ("số tiền sau km", "số tiền"),
    "detail": ("chi tiết sản phẩm",),
    "info": ("thông tin đặt hàng",),
    "note": ("ghi chú",),
    "extra": ("thông tin bổ sung",),
    "status": ("trạng thái",),
}


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def parse_report(rows):
    """`rows`: danh sách hàng (list giá trị) đọc từ sheet. Tìm dòng tiêu đề có "Mã giao dịch" rồi đọc các giao dịch.
    Trả list dict {txn, time, terminal, store, amount, ok, texts}. Bỏ dòng tổng / dòng trống."""
    head_i, cols = None, {}
    for i, r in enumerate(rows[:30]):
        names = [_norm(v) for v in r]
        if "mã giao dịch" in names:
            head_i = i
            for key, alts in HEADER_KEYS.items():
                for a in alts:
                    if a in names:
                        cols[key] = names.index(a)
                        break
            break
    if head_i is None or "txn" not in cols or "amount" not in cols:
        raise ValueError("Không thấy cột \"Mã giao dịch\" / \"Số tiền\": hãy tải file \"Danh sách giao dịch\" xuất từ cổng VNPAY")
    out = []
    for r in rows[head_i + 1:]:
        def get(k):
            j = cols.get(k)
            return r[j] if j is not None and j < len(r) else None
        txn = str(get("txn") or "").strip()
        if not txn or txn.startswith("="):
            continue
        try:
            amount = int(float(str(get("amount")).replace(",", "")))
        except (TypeError, ValueError):
            continue
        t = get("time")
        if isinstance(t, datetime):
            ts = t
        else:
            try:
                ts = datetime.strptime(str(t).strip()[:19], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                ts = None
        status = _norm(get("status"))
        texts = " ".join(str(get(k) or "") for k in ("bill", "order", "detail", "info", "note", "extra"))
        out.append({"txn": txn[:60], "time": ts, "terminal": str(get("terminal") or "").strip(), "store": str(get("store") or "").strip(),
                    "amount": amount, "ok": status in ("thành công", "thanh cong", "success", "00"), "texts": texts})
    return out


def read_xlsx(data: bytes):
    """Đọc file xlsx (bytes) → list hàng của sheet có tiêu đề "Mã giao dịch"."""
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if any("mã giao dịch" in [_norm(v) for v in r] for r in rows[:30]):
            return rows
    raise ValueError("File không có bảng giao dịch VNPAY")
