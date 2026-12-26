"""Thanh toán ngay: danh sách app ngân hàng / ví (VietQR deeplink) có dự phòng khi mạng lỗi; tham số deeplink đúng; lưu ảnh QR vào thư viện Ảnh."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import bank_apps as B

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

class Resp:
    def __init__(self, body): self.b = body
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False

calls = []
def fake_ok(req, timeout=0):
    calls.append(req.full_url)
    return Resp(json.dumps({"apps": [
        {"appId": "mb", "appName": "MB Bank", "bankName": "Ngân hàng Quân đội", "appLogo": "https://cdn.example/mb.png", "monthlyInstall": 900},
        {"appId": "bidv", "appName": "BIDV SmartBanking", "bankName": "BIDV", "appLogo": "http://insecure/x.png", "monthlyInstall": 1500},
        {"appId": "bad id!", "appName": "x"}]}).encode())
def fake_fail(req, timeout=0):
    raise OSError("offline")

B.urllib.request.urlopen = fake_fail
r = c.get("/api/public/bank-apps?os=ios").json
check(r["ok"] and r["base"] == "https://dl.vietqr.io/pay" and any(a["id"] == "bidv" for a in r["apps"]) and len(r["apps"]) >= 10,
      "mạng lỗi → vẫn có danh sách app dự phòng")
B.urllib.request.urlopen = fake_ok
r = c.get("/api/public/bank-apps?os=android").json
check(calls[-1].endswith("/v2/android-app-deeplinks") and [a["id"] for a in r["apps"] if not a.get("url")] == ["bidv", "mb"],
      "lấy danh sách Android từ VietQR, xếp app phổ biến trước, bỏ appId lạ")
check(r["apps"][0]["logo"] == "" and r["apps"][1]["logo"].startswith("https://"), "chỉ nhận logo https")
w = {a["id"]: a for a in r["apps"] if a.get("url")}
check(r["apps"][0]["auto"] and not w["momo"]["auto"] and w["momo"]["url"].startswith("intent://#Intent;scheme=momo;package=com.mservice.momotransfer;"), "app tự điền đứng đầu, có ví MoMo / Zalopay / Viettel Money")
check([a["url"] for a in c.get("/api/public/bank-apps?os=ios").json["apps"] if a.get("url")] == ["momo://", "zalopay://"], "iPhone mở ví bằng địa chỉ riêng của ví")
n = len(calls); c.get("/api/public/bank-apps?os=android")
check(len(calls) == n, "cache 24 giờ, không gọi lại")
B._mem.clear(); c.get("/api/public/bank-apps?os=android")
check(len(calls) == n, "khởi động lại vẫn dùng bản đã lưu")

check(B.pay_fields("970418", "1234 5678", 50000, "XU1ABC", "CONG TY") == {"ba": "12345678@bidv", "am": "50000", "tn": "XU1ABC", "bn": "CONG TY"},
      "tham số deeplink: STK@mã ngân hàng (không dùng BIN)")
check(B.pay_fields("970418", "1", 1, "x", "Công ty Đồng Tâm")["bn"] == "CONG TY DONG TAM", "tên người nhận bỏ dấu")
check(B.pay_fields("999999", "123", 1, "x") is None, "ngân hàng chưa biết mã → không tự điền")
check(B.deeplink("bidv", {"ba": "1@bidv", "am": "2000", "tn": "XU 1"}) == "https://dl.vietqr.io/pay?app=bidv&ba=1%40bidv&am=2000&tn=XU+1", "ghép deeplink")

js = open(os.path.join(ROOT, "web/js/x24-pay.js"), encoding="utf-8").read()
check("navigator.share({ files: [f] })" in js and "canShare" in js and "Lưu vào Ảnh" in js, "iPhone: lưu ảnh qua bảng chia sẻ (Lưu hình ảnh) hoặc nhấn giữ")
check("fileFrom(url, name)" in js and "toDataURL" in js, "tạo ảnh đồng bộ để iOS cho mở bảng chia sẻ")
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
u = open(os.path.join(ROOT, "web/user/user.js"), encoding="utf-8").read()
ui = open(os.path.join(ROOT, "web/user/index.html"), encoding="utf-8").read()
check("/js/x24-pay.js" in g and "data-wpn" in g and "X24Pay.payNow" in g, "ô chat Mai: nút Thanh toán ngay")
check("/js/x24-pay.js" in ui and "xu-topup-pay" in u and "X24Pay.payNow" in u, "trang Túi Xu: nút Thanh toán ngay")
go = open(os.path.join(ROOT, "web/go/app.html"), encoding="utf-8").read()
check("/js/x24-pay.js" in go and all(k in go for k in ('data-p="payNow"', 'data-p="saveQr"', 'data-p="askFamily"')), "thanh toán quảng cáo: tải ảnh QR, mở app ngân hàng, nhờ người thân trả hộ")
check("function watch(" in js and "visibilitychange" in js and all("X24Pay.watch(" in x for x in (g, u, go)) and all("X24Pay.paid(" in x for x in (g, u)),
      "tiền về: hỏi lại ngay khi khách quay lại từ app ngân hàng, báo bằng bảng nằm trên cùng")
top = open(os.path.join(ROOT, "web/js/x24-topbar.js"), encoding="utf-8").read()
check("X24Pay.resume()" in top and "x24_pay_wait" in top and "x24_pay_wait" in js and all("X24Pay.wait(" in x for x in (g, u, go)),
      "máy tải lại trang lúc khách ở app ngân hàng: trang nào mở ra cũng báo đã nhận tiền")
print(f"OK {ok}")
