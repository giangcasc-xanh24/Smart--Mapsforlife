"""SePay VA động khớp tiền, chạy đủ luồng trên Postgres THẬT (máy dev/CI): tạo VA, dùng lại VA, webhook Apikey/HMAC,
idempotent, chuyển khoản thường, huỷ đơn → huỷ VA. SePay được giả lập (không gọi mạng).
Chạy: TEST_PARTNER_PG_URL=postgresql://user@host:port/db python3 tests/test_sepay_va_pg.py
(CSDL đã chạy server/migrations_partner/*.sql). Không có biến này → bỏ qua."""
import os, sys, tempfile, json, time, hmac, hashlib, urllib.request
PG = os.environ.get("TEST_PARTNER_PG_URL", "").strip()
if not PG:
    print("SKIP: chưa đặt TEST_PARTNER_PG_URL"); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update(XANH24_DATA_DIR=tmp, XANH24_DB=os.path.join(tmp, "t.db"), XANH24_ADMIN_PASSWORD="Admin@2026x",
                  DATABASE_URL_PARTNER=PG, XANH24_XU="1", SEPAY_API_TOKEN="TOK",
                  SEPAY_ACCOUNT_NUMBER="8603081688", BANK_WEBHOOK_KEY="K", SEPAY_WEBHOOK_SECRET="HS")
sys.path.insert(0, os.path.join(ROOT, "server"))
calls = []
class R:
    def __init__(s, d): s.d = d
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s): return (json.dumps(s.d) if s.d is not None else "").encode()
real = urllib.request.urlopen
def fake(rq, timeout=0):
    u = rq.full_url if hasattr(rq, "full_url") else rq
    if "userapi.sepay.vn" not in u: return real(rq, timeout=timeout)
    calls.append((rq.get_method(), u, json.loads(rq.data) if rq.data else None, rq.get_header("Authorization")))
    if u.endswith("/bank-accounts"):
        return R({"data": [{"id": "uuid-ba", "account_number": "8603081688", "bank_short_name": "BIDV"}, {"id": "x", "account_number": "1", "bank_short_name": "ACB"}]})
    if rq.get_method() == "POST":
        b = json.loads(rq.data)
        return R({"status": "success", "data": {"id": "ord-" + b["order_code"], "order_code": b["order_code"], "va_number": "V5A0008" + str(len(calls)).zfill(6),
                  "va_holder_name": "SYNERA GROUP", "amount": b["amount"], "status": "Pending", "bank_name": "BIDV",
                  "expired_at": "2099-01-01 10:00:00", "qr_code_url": "https://qr.sepay.vn/img?x=1"}})
    if rq.get_method() == "DELETE": return R(None)
urllib.request.urlopen = fake
from app import create_app
import db
import psycopg as psycopg2
def check(c, m):
    if not c: print("FAIL:", m); sys.exit(1)
    print("  ✓", m)
_pre = psycopg2.connect(PG); _pre.autocommit = True
with _pre.cursor() as k:  # dọn dữ liệu thử của lần chạy trước (chỉ tài khoản email sepay…@example.com)
    k.execute("SELECT account_id FROM partner.profiles WHERE email LIKE 'sepay%%@example.com'")
    old_ids = [r[0] for r in k.fetchall()]
    if old_ids:
        k.execute("DELETE FROM partner.payments WHERE order_id IN (SELECT id FROM partner.orders WHERE partner_account_id = ANY(%s))", (old_ids,))
        k.execute("DELETE FROM partner.orders WHERE partner_account_id = ANY(%s)", (old_ids,))
        k.execute("DELETE FROM partner.profiles WHERE account_id = ANY(%s)", (old_ids,))
_pre.close()
app = create_app(); c = app.test_client()
u = "sepay" + str(int(time.time()))
r = c.post("/api/public/partner/register", json={"username": u, "password": "Matkhau@2026ok", "company_name": "Cty", "tax_id": "0123456789",
       "contact_name": "Nguyen Van A", "phone": "09" + str(int(time.time() * 1000))[-8:], "email": u + "@example.com", "source": "t"})
check(r.status_code in (200, 201), f"đăng ký {r.status_code} {r.get_data(as_text=True)[:200]}")
r = c.post("/api/cms/login", json={"username": u, "password": "Matkhau@2026ok", "section": "user"})
tok = r.get_json().get("token"); H = {"Authorization": "Bearer " + tok}
acc = db.q("SELECT id FROM cms_accounts WHERE username=?", (u,), one=True)["id"]
pg = psycopg2.connect(PG); pg.autocommit = True; cur = pg.cursor()
def mk(code):
    cur.execute("DELETE FROM partner.payments WHERE order_id IN (SELECT id FROM partner.orders WHERE code=%s)", (code,))
    cur.execute("DELETE FROM partner.orders WHERE code=%s", (code,))
    cur.execute("INSERT INTO partner.orders(partner_account_id, package_id, status, amount_vnd, code) VALUES (%s,1,'pending_payment',1000000,%s) RETURNING id", (acc, code))
    return str(cur.fetchone()[0])
oid = mk("X24SEPAY2")
ms = [m["name"] for m in c.get("/api/partner/payment-methods", headers=H).get_json()["items"]]
check("sepay_va" in ms, f"có sepay_va trong phương thức: {ms}")
r = c.post(f"/api/partner/orders/{oid}/pay", headers=H, json={"method": "sepay_va"}); j = r.get_json()
check(r.status_code == 200 and j["account_number"].startswith("V5A0008") and j["amount_vnd"] == 1000000 and j["qr"]["m"], f"tạo VA: {r.status_code} {str(j)[:150]}")
post = [x for x in calls if x[0] == "POST"][0]
check(post[1] == "https://userapi.sepay.vn/v2/bank-accounts/uuid-ba/orders" and post[2]["amount"] == 1000000 and post[2]["order_code"].startswith("X24SEPAY2") and post[3] == "Bearer TOK", "gọi SePay đúng tài khoản, đúng số tiền, mã đơn")
n_post = len([x for x in calls if x[0] == "POST"])
j2 = c.post(f"/api/partner/orders/{oid}/pay", headers=H, json={"method": "sepay_va"}).get_json()
check(j2["account_number"] == j["account_number"] and len([x for x in calls if x[0] == "POST"]) == n_post, "bấm lại → dùng lại VA cũ, không tạo mới")
code = post[2]["order_code"]
hook = {"id": 555001, "gateway": "BIDV", "transactionDate": "2026-12-16 18:00:00", "accountNumber": "8603081688", "subAccount": j["account_number"],
        "code": code, "content": "chuyen tien", "transferType": "in", "transferAmount": 1000000, "referenceCode": "FT1"}
check(c.post("/api/public/partner/webhook/bank", json=hook).status_code == 401, "webhook không xác thực → 401")
r = c.post("/api/public/partner/webhook/bank", json=hook, headers={"Authorization": "Apikey K"})
check(r.status_code == 200 and r.get_json() == {"success": True}, f"webhook hợp lệ → 200 success true: {r.get_data(as_text=True)}")
cur.execute("SELECT status FROM partner.orders WHERE id=%s", (oid,)); check(cur.fetchone()[0] == "in_review", "đơn chuyển sang chờ duyệt")
cur.execute("SELECT provider, status, provider_txn_id FROM partner.payments WHERE order_id=%s", (oid,)); rows = cur.fetchall()
check(rows == [("sepay_va", "succeeded", code)], f"đúng một dòng thanh toán sepay_va succeeded: {rows}")
r = c.post("/api/public/partner/webhook/bank", json=hook, headers={"Authorization": "Apikey K"})
check(r.get_json() == {"success": True}, "gửi lại cùng webhook → vẫn success, không cộng hai lần")
cur.execute("SELECT count(*) FROM partner.payments WHERE order_id=%s", (oid,)); check(cur.fetchone()[0] == 1, "vẫn một dòng thanh toán")
# HMAC
raw = json.dumps(dict(hook, id=555002, transferType="out")).encode(); ts = str(int(time.time()))
sig = "sha256=" + hmac.new(b"HS", ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
r = c.post("/api/public/partner/webhook/bank", data=raw, content_type="application/json", headers={"X-SePay-Signature": sig, "X-SePay-Timestamp": ts})
check(r.status_code == 200 and r.get_json() == {"success": True}, "HMAC hợp lệ, tiền ra → bỏ qua nhưng trả success")
r = c.post("/api/public/partner/webhook/bank", data=raw, content_type="application/json", headers={"X-SePay-Signature": sig[:-2] + "00", "X-SePay-Timestamp": ts})
check(r.status_code == 401, "HMAC sai → 401")
# VietQR thường (mã trong nội dung) vẫn chạy
oid2 = mk("X24SEPAY3")
r = c.post("/api/public/partner/webhook/bank", json={"id": 777, "transferType": "in", "transferAmount": 1000000, "content": "TT X24SEPAY3", "code": None}, headers={"Authorization": "Apikey K"})
cur.execute("SELECT status FROM partner.orders WHERE id=%s", (oid2,)); check(r.get_json() == {"success": True} and cur.fetchone()[0] == "in_review", "chuyển khoản thường có mã trong nội dung vẫn tự xác nhận")
# Huỷ đơn → huỷ VA
oid3 = mk("X24SEPAY4")
c.post(f"/api/partner/orders/{oid3}/pay", headers=H, json={"method": "sepay_va"})
r = c.post(f"/api/partner/orders/{oid3}/cancel", headers=H, json={})
dl = [x for x in calls if x[0] == "DELETE"]
check(r.status_code == 200 and dl and dl[-1][1].startswith("https://userapi.sepay.vn/v2/bank-accounts/uuid-ba/orders/ord-X24SEPAY4"), f"huỷ đơn → huỷ đơn SePay: {dl}")
cur.execute("SELECT status FROM partner.payments WHERE order_id=%s", (oid3,)); check(cur.fetchone()[0] == "failed", "dòng VA chờ chuyển failed")
# không có mã → bỏ qua
r = c.post("/api/public/partner/webhook/bank", json={"id": 9, "transferType": "in", "transferAmount": 5, "content": "abc"}, headers={"Authorization": "Apikey K"})
check(r.status_code == 200 and r.get_json() == {"success": True}, "giao dịch không có mã → success (SePay không gửi lại)")
# nạp Xu: số tài khoản riêng của đơn → webhook SePay → cộng Xu một lần
import tui_xu
with app.app_context():
    db.set_setting("xu", dict(tui_xu.cfg(), topup_on=True, packs=[20000], vnd_per_xu=100, bank={"bin": "970418", "bank_name": "BIDV", "account_no": "8603081688", "holder": "S"}))
    db.ex("UPDATE cms_accounts SET birth_date='1990-01-01' WHERE id=?", (acc,))
for i, by_va in enumerate((False, True)):
    t = c.post("/api/xu/topup", headers=H, json={"amount_vnd": 20000, "idem": f"xu-va-{i}-{u}"}).get_json()
    sent = [x for x in calls if x[0] == "POST"][-1][2]
    check(t["auto"] and sent["order_code"].startswith(t["code"]), "đơn nạp Xu có số tài khoản riêng")
    hk = {"id": 880000 + i, "transferType": "in", "transferAmount": 20000, "content": "chuyen tien" if by_va else t["code"], "code": None if by_va else sent["order_code"], "subAccount": t["bank"]["account_no"]}
    for _ in range(2):
        r = c.post("/api/public/partner/webhook/bank", json=hk, headers={"Authorization": "Apikey K"})
        check(r.get_json() == {"success": True}, "webhook nạp Xu → success")
    check(c.get(f"/api/xu/topup/{t['code']}?st=1", headers=H).get_json()["status"] == "PAID", "tự cộng Xu " + ("(mất nội dung, tìm theo số tài khoản riêng)" if by_va else "(theo mã đơn)"))
check(c.get("/api/xu/me", headers=H).get_json()["xu_mua"] == 400, "gửi trùng không cộng hai lần")
print("OK")
