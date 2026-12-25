"""Nhờ người thân, bạn bè trả hộ (server/pay_ask.py): gửi đơn nạp Xu, đơn quảng cáo vào cuộc trò chuyện; người nhận mở là có QR lấy từ chính đơn đó.
Phần đơn quảng cáo cần Postgres đã chạy server/migrations_partner/*.sql: TEST_PARTNER_PG_URL=postgresql://user@host:port/db python3 tests/test_pay_ask.py"""
import os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PG = os.environ.get("TEST_PARTNER_PG_URL", "").strip()
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "XANH24_CARE": "1", "XANH24_XU": "1", "GO_MAIL_MODE": "outbox", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "SEPAY_API_TOKEN"):
    os.environ.pop(k, None)
if PG:
    os.environ["DATABASE_URL_PARTNER"] = PG
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_care as K
import tui_xu as X
import x24_guest as G

app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

run = str(int(time.time()))[-6:]
def reg(name, full, i):
    j = c.post("/api/cms/register", json={"username": name + run, "phone": f"09{run}0{i}", "email": f"{name}{run}@example.com", "password": "Matkhau2026"}).get_json()
    db.ex("UPDATE cms_accounts SET full_name=?, birth_date='1990-01-01' WHERE username=?", (full, name + run))
    return {"Authorization": "Bearer " + j["token"]}, db.q("SELECT id FROM cms_accounts WHERE username=?", (name + run,), one=True)["id"]
def call(h, path, body=None):
    r = c.open("/api/public/care" + path, method="GET" if body is None else "POST", json=body, headers=h)
    return r.status_code, r.get_json()

lan, lan_id = reg("lan", "Nguyễn Lan", 1)
nam, nam_id = reg("nam", "Trần Nam", 2)
la, la_id = reg("la", "Người Lạ", 3)
K._befriend(lan_id, nam_id)
db.set_setting("xu", dict(X.cfg(), topup_on=True, packs=[20000, 50000], vnd_per_xu=100, bank={"bank_name": "BIDV", "bin": "970418", "account_no": "1234567890", "holder": "CONG TY XANH24"}))

print("1. Đơn nạp Xu")
t = c.post("/api/xu/topup", headers=lan, json={"amount_vnd": 50000, "idem": "a" * 12}).get_json()
check(t["ok"], "Lan tạo đơn nạp")
j = call(lan, "/pay/to")[1]
check([f["name"] for f in j["friends"]] == ["Trần Nam"] and not j["groups"], "danh sách người nhận: chỉ bạn bè")
check(call({}, "/pay/to")[0] == 401, "chưa đăng nhập thì không xem được")
check(call(lan, "/pay", {"kind": "xu", "ref": t["code"], "uid": la_id})[0] == 403, "không gửi được cho người lạ")
check(call(nam, "/pay", {"kind": "xu", "ref": t["code"], "uid": lan_id})[0] == 404, "không gửi được đơn của người khác")
st, s = call(lan, "/pay", {"kind": "xu", "ref": t["code"], "uid": nam_id})
check(st == 201 and s["room"], "gửi cho Nam")
check(call(lan, "/pay", {"kind": "xu", "ref": t["code"], "uid": nam_id})[1].get("again"), "bấm hai lần không gửi trùng")
m = call(nam, f"/rooms/{s['room']}")[1]["msgs"][-1]
check(m["pay"] == {"kind": "xu", "code": t["code"], "amount": 50000, "status": "pending"} and "50.000đ" in m["text"], "Nam thấy thẻ nhờ trả hộ")
st, p = call(nam, f"/pay/{m['id']}", {})
check(st == 200 and p["owner"] == "Nguyễn Lan" and p["bank"]["account_no"] == "1234567890" and p["qr"]["m"] == t["qr"]["m"] and p["dl"]["tn"] == t["code"], "Nam mở ra đúng QR của đơn đó")
check(call(la, f"/pay/{m['id']}", {})[0] == 404, "người ngoài cuộc trò chuyện không mở được")
check("qr" not in call(nam, f"/pay/{m['id']}")[1], "hỏi trạng thái không kèm QR")
check(X.settle_topup(t["code"], 50000, "T" + t["code"], "test") == "ok", "tiền về, đơn được cộng Xu")
p = call(nam, f"/pay/{m['id']}", {})[1]
check(p["status"] == "paid" and "qr" not in p and "bank" not in p, "đã nhận tiền thì không hiện QR nữa, tránh trả hai lần")
check(call(lan, f"/rooms/{s['room']}?after={m['id']}")[1]["pays"][str(m["id"])] == "paid", "thẻ bên Lan tự đổi trạng thái")
check(call(lan, "/pay", {"kind": "xu", "ref": t["code"], "uid": nam_id})[0] == 409, "đơn đã trả thì không nhờ được nữa")
check(call(lan, "/pay", {"kind": "xu", "ref": "XUKHONGCO", "uid": nam_id})[0] == 404 and call(lan, "/pay", {"kind": "z", "ref": "1", "uid": nam_id})[0] == 404, "đơn không có thì báo rõ")

if PG:
    print("2. Đơn quảng cáo")
    import psycopg
    pg = psycopg.connect(PG); pg.autocommit = True; cur = pg.cursor()
    for k, v in (("bank_name", "BIDV - CN Thử"), ("account_number", "9999888877"), ("account_holder", "Công ty Thử")):
        cur.execute("INSERT INTO partner.settings(key,value) VALUES(%s,%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", (k, v))
    cur.execute("INSERT INTO partner.profiles(account_id,company_name,tax_id,contact_name,phone,email) VALUES(%s,'Cty','0123456789','A',%s,%s) ON CONFLICT DO NOTHING", (lan_id, "09" + run + "99", run + "@example.com"))
    cur.execute("INSERT INTO partner.orders(partner_account_id, package_id, status, amount_vnd, code) VALUES (%s,1,'pending_payment',1245000,%s) RETURNING id", (lan_id, "X24T" + run[-5:].replace("0", "A").replace("1", "B")))
    oid = str(cur.fetchone()[0])
    r = c.post(f"/api/partner/orders/{oid}/pay", headers=lan, json={"method": "vietqr"}).get_json()
    check(r["qr"]["m"] and r["account_number"] == "9999888877" and r["dl"]["ba"] == "9999888877@bidv" and r["dl"]["am"] == "1245000", "màn thanh toán quảng cáo có QR tự vẽ + tham số mở app ngân hàng")
    check(c.post(f"/api/partner/orders/{oid}/pay", headers=lan, json={"method": "x"}).status_code == 400, "phương thức lạ vẫn báo lỗi như cũ")
    check(call(nam, "/pay", {"kind": "ad", "ref": oid, "uid": lan_id})[0] == 404, "không gửi được đơn quảng cáo của người khác")
    st, s = call(lan, "/pay", {"kind": "ad", "ref": oid, "uid": nam_id})
    check(st == 201, "gửi đơn quảng cáo")
    p = call(nam, f"/pay/{s['id']}", {})[1]
    check(p["qr"] == r["qr"] and p["bank"]["account_no"] == "9999888877" and p["status"] == "pending", "Nam không có hồ sơ đối tác vẫn mở được QR để trả hộ")
    cur.execute("UPDATE partner.orders SET status='in_review' WHERE id=%s", (oid,))
    check(call(nam, f"/pay/{s['id']}")[1]["status"] == "paid", "tiền về thì báo đã nhận")
    cur.execute("UPDATE partner.orders SET status='cancelled' WHERE id=%s", (oid,))
    check(call(nam, f"/pay/{s['id']}", {})[1] .get("status") == "off", "đơn huỷ thì không hiện QR")
else:
    print("2. Đơn quảng cáo: bỏ qua (chưa đặt TEST_PARTNER_PG_URL)")
print(f"OK {ok}")
