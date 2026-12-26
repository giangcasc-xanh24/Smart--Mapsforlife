"""Bảng kê lập hoá đơn mỗi đêm: phân loại tiền vào SePay, thuế, tệp Excel, gửi email đúng một lần, SePay lỗi thì gửi lại."""
import email, email.policy, io, json, os, sys, tempfile, urllib.error, urllib.parse
from datetime import datetime
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "CRON_SECRET": "cron-test-key", "GO_MAIL_MODE": "outbox", "SEPAY_API_TOKEN": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "XANH24_INVOICE_MAIL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import openpyxl
import db
from app import create_app
import xu_invoice as V
from partner_payments.sepay import SepayVA

app = create_app(); c = app.test_client(); ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

DAY = "2026-12-26"
def tx(i, t, amount, content="", va="", code=None, day=DAY):
    return {"id": f"u{i}", "transaction_date": f"{day} {t}", "account_number": "8603081688", "va": va, "transfer_type": "in", "amount_in": amount,
            "amount_out": 0, "transaction_content": content, "reference_number": f"FT{i}", "code": code}
TX = [tx(1, "07:40:12", 20000, "XUR559RTR chuyen tien", "V5A0008AAA1", "XUR559RTRAB12"), tx(2, "09:00:00", 50000, "NGUYEN VAN A", "V5A0008BBB2"),
      tx(3, "10:00:00", 70000, "XUAN NGUYEN chup anh"), tx(4, "11:00:00", 1000000, "", "V5A0008ADS1", "X24FN5FPRZZ"),
      tx(5, "12:00:00", 100000, "=HYPERLINK(1)"), tx(6, "00:00:03", 70000, "", day="2026-12-27")]
down, calls = False, []
def fake(self, method, path, payload=None, timeout=20):
    from partner_payments.base import GatewayError
    if down:
        raise GatewayError("SePay HTTP 500")
    a = {k: v[0] for k, v in urllib.parse.parse_qs(path.split("?")[1]).items()}; calls.append(a)
    items = [t for t in TX if a["transaction_date_from"] <= t["transaction_date"] <= a["transaction_date_to"]]
    p, n = int(a["page"]), 3
    return {"status": "success", "data": items[(p - 1) * n:p * n], "meta": {"pagination": {"has_more": p * n < len(items)}}}
SepayVA._call = fake
V.time.sleep = lambda s: None
T = lambda h, m=0, d=26: int(datetime(2026, 12, d, h, m, tzinfo=V.ICT).timestamp())
with app.app_context():
    for code, amt, st, txn, at, va in [("XUR559RTR", 20000, "PAID", "bank_webhook:u1", T(7, 40), ""), ("XUGHS3Z5W", 50000, "PAID", "bank_webhook:u2", T(9), '{"va": "V5A0008BBB2"}'),
                                       ("XUUE28SPR", 20000, "PAID", "FT-tay", T(7, 34), ""), ("XUWAAAAAA", 20000, "PENDING", None, None, ""),
                                       ("XUBBBBBBB", 20000, "PAID", "bank_webhook:u0", T(0, 0), "")]:
        db.ex("INSERT INTO xu_topups(code,account_id,amount_vnd,xu_amount,status,provider_txn_id,va,created_at,paid_at) VALUES(?,1,?,?,?,?,?,?,?)", (code, amt, amt // 100, st, txn, va, T(1), at))
    r = V.rows(DAY)
    by = {x["ref"]: x for x in r}
    check(len(r) == 6 and [x["at"] for x in r] == sorted(x["at"] for x in r), "đủ 5 giao dịch SePay của ngày (3 dòng mỗi trang) + 1 đơn xác nhận tay, không lấy ngày khác")
    check(by["FT1"]["name"] == "Dịch vụ tiện ích trên nền tảng Xanh24 Go! mã đơn XUR559RTR", "đơn nạp Xu ghi đúng nội dung và mã đơn")
    check(by["FT2"]["code"] == "XUGHS3Z5W" and not by["FT2"]["note"], "mất nội dung chuyển khoản vẫn ra mã đơn theo số tài khoản riêng")
    check(by["FT3"]["name"] == "Dịch vụ chụp ảnh KTS" and by["FT3"]["code"] == "", "mệnh giá khác là dịch vụ chụp ảnh KTS, tên XUAN NGUYEN không bị nhận nhầm là mã đơn")
    check(by["FT4"]["kind"] == "ad" and by["FT4"]["code"] == "X24FN5FPR", "đơn quảng cáo không bị ghi thành chụp ảnh")
    check(by["FT5"]["kind"] == "xu" and "kiểm tra" in by["FT5"]["note"], "đúng giá gói Xu mà không có mã đơn: ghi dịch vụ tiện ích, đánh dấu cần kiểm tra")
    check("Xác nhận tay" in by["FT-tay"]["note"] and "XUBBBBBBB" not in {x["code"] for x in r}, "đơn xác nhận tay có trong bảng; đơn SePay báo sát nửa đêm không bị tính lần hai")
    check(V.split_vat(20000, 8) == (18519, 1481) and V.split_vat(20000, 10) == (18182, 1818) and all(sum(V.split_vat(n, p)) == n for n in range(1000, 90000, 777) for p in (8, 10)), "tách thuế cộng lại đúng số đã thu")
    check(V.vat_rate("2026-12-31") == 8 and V.vat_rate("2027-01-01") == 10, "thuế 8% hết 31/12/2026, 10% từ 01/01/2027")

    ms = openpyxl.load_workbook(io.BytesIO(V.misa_file(DAY, r))); m = ms.worksheets[0]
    head = ["Số thứ tự hóa đơn (*)", "Ngày hóa đơn", "Tên đơn vị mua hàng", "Mã số thuế", "Địa chỉ", "Người mua hàng", "Email", "Số điện thoại", "Căn cước công dân",
            "Hình thức thanh toán (*)", "Thuế suất GTGT (%)", "Tiền thuế GTGT", "Tên hàng hóa/dịch vụ (*)", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]
    check(ms.sheetnames == ["Hóa đơn GTGT"] and [m.cell(9, i).value for i in range(1, 18)] == head, "tệp MISA giữ nguyên tên trang và 17 cột ở dòng 9 của mẫu")
    row = [m.cell(10 + r.index(by["FT1"]), i).value for i in range(1, 18)]
    check(row == [2, "26/12/2026", None, None, None, "Bán lẻ cho người tiêu dùng", "quantri2@synera.com.vn", None, None, "Chuyển khoản", 8, 1481,
                  "Dịch vụ tiện ích trên nền tảng Xanh24 Go! mã đơn XUR559RTR", "Gói", 1, 18519, 18519], "một dòng MISA đúng từng cột, thuế + thành tiền = 20.000đ")
    check(m.max_row == 15 and [m.cell(i, 1).value for i in range(10, 16)] == [1, 2, 3, 4, 5, 6] and all(m.cell(i, j).data_type != "f" for i in range(10, 16) for j in range(1, 18)),
          "mỗi giao dịch một số thứ tự hoá đơn, không còn dòng ví dụ, không có công thức")
    ws = openpyxl.load_workbook(io.BytesIO(V.check_file(DAY, r)))["Bảng kê"]
    check([ws.cell(5, i).value for i in (3, 4, 10)] == ["Tên hàng hoá, dịch vụ", "Người mua", "Tổng thanh toán"] and {ws.cell(i, 4).value for i in range(6, 12)} == {"Khách lẻ"}, "Excel có đủ cột, người mua là khách lẻ")
    check(ws.cell(12, 10).value == 1260000 and ws.cell(12, 7).value + ws.cell(12, 9).value == 1260000, "dòng cộng đúng tổng tiền")
    cell = [ws.cell(i, 14) for i in range(6, 12) if ws.cell(i, 14).value == "=HYPERLINK(1)"][0]
    check(cell.data_type == "s", "nội dung khách gõ không thành công thức Excel")
    check(openpyxl.load_workbook(io.BytesIO(V.check_file(DAY, [])))["Bảng kê"].cell(6, 10).value == 0, "ngày không có giao dịch vẫn lập được bảng")

box = Path(tmp) / "go-mail-outbox"
mails = lambda: sorted(box.glob("*.eml")) if box.exists() else []
class At(datetime):
    cur = None
    @classmethod
    def now(cls, tz=None):
        return cls.cur
def at(d, h, m):
    At.cur = datetime(2026, 12, d, h, m, tzinfo=V.ICT)
V.datetime = At
C = {"Authorization": "Bearer cron-test-key"}
cron = lambda: c.get("/api/public/xu/invoice/cron", headers=C)
at(27, 0, 20)
check(c.get("/api/public/xu/invoice/cron").status_code == 401, "không có khoá thì không chạy được lịch")
down = True
r = cron(); check(r.status_code == 500 and not mails(), "0:20 SePay lỗi: chưa gửi gì, báo lỗi")
down = False
r = cron(); m = mails()
check(r.status_code == 200 and r.json["days"][0]["n"] == 6 and len(m) == 1, "lượt sau gửi lại được, chỉ gửi từ ngày 26/12 trở đi")
msg = email.message_from_string(m[0].read_text(encoding="utf-8"), policy=email.policy.default)
att = list(msg.iter_attachments())
check(msg["To"] == "quantri2@synera.com.vn" and "26/12/2026" in msg["Subject"] and [a.get_filename() for a in att] == ["hoa-don-misa-2026-12-26.xlsx", "doi-chieu-2026-12-26.xlsx"]
      and openpyxl.load_workbook(io.BytesIO(att[0].get_content())).sheetnames == ["Hóa đơn GTGT"], "email tới đúng địa chỉ, đính kèm Excel mở được")
check("1.260.000đ" in msg.get_body(("plain",)).get_content(), "email ghi tổng tiền")
cron(); check(len(mails()) == 1, "chạy lại không gửi trùng")
with app.app_context():
    db.ex("INSERT INTO xu_ops(account_id,idem_key,kind,result,created_at) VALUES(0,'hoa-don:2026-12-27','invoice_mail','',?)", (db.now(),))
at(28, 0, 20); r = cron(); check(r.json["days"] == [] and len(mails()) == 1, "lượt khác đang gửi: không gửi chồng")
with app.app_context():
    db.ex("UPDATE xu_ops SET created_at=created_at-1000 WHERE idem_key='hoa-don:2026-12-27'")
cron(); check(len(mails()) == 2, "lượt trước bị ngắt giữa chừng: khoá cũ được bỏ, gửi lại")
down = True
at(29, 0, 50); cron(); check(len(mails()) == 2, "SePay còn lỗi trước 3 giờ: chờ")
at(29, 3, 20); r = cron(); t = [email.message_from_string(x.read_text(encoding="utf-8"), policy=email.policy.default) for x in mails()]
check(r.status_code == 200 and any("THIẾU tiền chụp ảnh" in x.get_body(("plain",)).get_content() for x in t), "từ 3 giờ SePay vẫn lỗi: gửi bảng từ đơn hệ thống kèm cảnh báo")
down = False

A = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
check(c.get("/api/admin/xu/invoice?day=" + DAY).status_code == 401 and c.post("/api/admin/xu/invoice/send?day=" + DAY).status_code == 401, "chưa đăng nhập thì không tải, không gửi được")
r = c.get("/api/admin/xu/invoice?day=" + DAY, headers=A); r2 = c.get("/api/admin/xu/invoice?kind=check&day=" + DAY, headers=A)
check(r.data[:2] == r2.data[:2] == b"PK" and "hoa-don-misa" in r.headers["Content-Disposition"] and "doi-chieu" in r2.headers["Content-Disposition"], "quản trị tải được Excel")
n = len(mails()); r = c.post("/api/admin/xu/invoice/send?day=" + DAY, headers=A); check(r.json["ok"] and r.json["to"] == "quantri2@synera.com.vn" and len(mails()) == n + 1, "quản trị gửi lại được email")
check(c.get("/api/admin/xu/invoice?day=2099-01-01", headers=A).status_code == 400, "ngày chưa tới thì báo lỗi")
s = json.load(open(os.path.join(ROOT, "vercel.json")))["schedules"]["xu-invoice"]
check(s["path"] == "/api/public/xu/invoice/cron" and s["timezone"] == "Asia/Ho_Chi_Minh" and s["schedule"].split()[1] == "0-3", "lịch chạy sau 0 giờ Việt Nam")
print("OK", ok)
