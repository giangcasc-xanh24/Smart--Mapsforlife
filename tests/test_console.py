"""Trung tâm điều hành toà nhà: đăng nhập ba vai trò, lượt khách, máy quét USB, barrier, giao hàng, báo cáo PDF."""
import os, re, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_CONSOLE": "1", "XANH24_SB": "1", "XANH24_MAI": "1", "XANH24_GUEST": "1", "XANH24_CHECKIN": "1",
                   "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL_PARTNER"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import console as CS, sb as SB

app = create_app(); c = app.test_client(); A = "/api/console/"
n_ok = 0
def check(cond, msg):
    global n_ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    n_ok += 1; print("  ✓", msg)
def sql(s, a=()):
    with app.app_context(): return db.q(s, a)
def run(s, a=()):
    with app.app_context(): return db.ex(s, a)
def login(who, pw): return c.post(A + "login", json={"login": who, "password": pw})
def hd(tok): return {"Authorization": "Bearer " + tok}

# --- tài khoản và phân quyền
r = login("admin", "Admin@2026x"); AD = hd(r.json["token"])
check(r.status_code == 200 and c.get(A + "me", headers=AD).json["admin"], "quản trị Xanh24 đăng nhập được, có danh sách toà nhà")
UN = [u["name"] for u in c.get(A + "directory", headers=AD).json["items"]]; U1, U2 = UN[0], UN[1]
def mk(role, name, email, by=AD, **kw):
    r = c.post(A + "users", headers=by, json={"role": role, "name": name, "email": email, **kw}); assert r.status_code < 300, r.json
    return r.json["password"]
pb = mk("bql", "Ban Quản Lý", "bql@example.com", phone="0901000001"); t0 = login("bql@example.com", pb).json["token"]
check(c.get(A + "me", headers=hd(t0)).json["must_change"], "mật khẩu tạm buộc đổi")
check(c.post(A + "password", headers=hd(t0), json={"old": "sai", "new": "Matkhau2026"}).status_code == 403, "đổi mật khẩu cần đúng mật khẩu cũ")
B = hd(c.post(A + "password", headers=hd(t0), json={"old": pb, "new": "Matkhau2026"}).json["token"])
check(c.get(A + "me", headers=hd(t0)).status_code == 401, "phiên cũ hết hiệu lực sau khi đổi mật khẩu")
L = hd(login("letan@example.com", mk("letan", "Lễ Tân", "letan@example.com", by=B)).json["token"])
T1 = hd(login("t1@example.com", mk("tenant", "Công ty 1", "t1@example.com", by=B, unit=U1)).json["token"])
T2 = hd(login("t2@example.com", mk("tenant", "Công ty 2", "t2@example.com", by=B, unit=U2)).json["token"])
check(login("0901000001", "Matkhau2026").status_code == 200, "đăng nhập bằng số điện thoại")
check(c.get(A + "overview", headers=L).status_code == 403 and c.get(A + "users", headers=L).status_code == 403, "lễ tân không vào Tổng quan, Phân quyền")
check(c.get(A + "live", headers=T1).status_code == 403 and c.get(A + "directory", headers=T1).status_code == 403, "doanh nghiệp thuê không xem được dữ liệu toà nhà")
check(c.get(A + "visits").status_code == 401, "chưa đăng nhập thì không đọc được gì")
check(c.get("/api/admin/sb/ocean-park", headers=B).status_code in (401, 403), "mã đăng nhập của Ban quản lý không dùng được ở trang quản trị Xanh24")
check(c.get(A + "me", headers={**B, "X-Building": "dong-do"}).json["building"]["slug"] == "ocean-park", "Ban quản lý không tự đổi sang toà nhà khác")

# --- máy quét USB
def visit(h=L, **kw):
    r = c.post(A + "visits", headers=h, json={"name": "Trần Minh Anh", "phone": "0912345678", "unit": U1, "purpose": "meet", **kw}); assert r.status_code < 300, r.json
    return r.json
def scan(s, mode="auto", h=L): return c.post(A + "scan", headers=h, json={"qr": s, "mode": mode}).json
def settle(vid): run("UPDATE cs_visits SET in_at=in_at-60 WHERE id=? AND in_at IS NOT NULL", (vid,))
j = visit(); v = j["visit"]; tok = j["pass_url"].rsplit("/", 1)[1]
check(v["status"] == "issued" and re.fullmatch(r"\d+-\d{10}-\d{16}", tok), "đăng ký là có mã; mã chỉ gồm chữ số nên bộ gõ tiếng Việt không làm sai")
check("0912345678" not in str(v), "số điện thoại được che")
r = scan(j["pass_url"]); check(r["ok"] and r["action"] == "in", "quét lần 1: ghi vào")
r = c.get(A + "live", headers=L).json
check(r["counts"]["inside"] == 1 and any(e["type"] == "visit.in" for e in r["events"]), "dữ liệu hiện ngay ở màn trực tiếp")
r = scan(j["pass_url"]); check(r["ok"] and r["again"] and r["action"] == "in", "quét dính hai lần liền không thành ghi ra")
settle(v["id"]); r = scan(tok); check(r["ok"] and r["action"] == "out", "quét lần 2: ghi ra")
settle(v["id"]); run("UPDATE cs_visits SET out_at=out_at-60 WHERE id=?", (v["id"],))
r = scan(tok); check(not r["ok"] and r["reason"], "mã đã dùng xong không vào lại được")
check(not scan(tok[:-1] + ("0" if tok[-1] != "0" else "1"))["ok"] and not scan("https://example.com/abc")["ok"], "mã giả, mã lạ bị từ chối")
r = c.post(A + f"visits/{v['id']}/out", headers=L, json={}); check(r.status_code == 409 and r.json["code"] == "stale", "bấm ghi ra lần nữa: báo tải lại, không lỗi máy chủ")
j = visit(); scan(j["pass_url"]); run("UPDATE cs_visits SET in_at=in_at-23 WHERE id=?", (j["visit"]["id"],)); r = scan(j["pass_url"]); check(r["ok"] and r["again"] and r["visit"]["status"] == "inside", "tự động: quét lại sau 23 giây không bị ghi ra")
r = scan(j["pass_url"], "out"); check(r["ok"] and r["action"] == "out" and not r.get("again"), "chế độ Chỉ ra: khách ra ngay vẫn ghi được")
j = visit(); r = scan(j["pass_url"], h={**AD, "X-Building": "dong-do"}); check(not r["ok"] and "VIMC Tower" in r["reason"] and "visit" not in r, "quản trị chọn nhầm toà nhà: báo đúng tên toà nhà của mã")
k = visit()["visit"]; check(scan(k["code"])["action"] == "in", "gõ mã K-XXXX cũng ghi được")
j = visit(); check(not scan(j["pass_url"], "out")["ok"] and scan(j["pass_url"], "in")["ok"], "chế độ Chỉ ra không ghi vào")
check(c.post(A + "scan", headers=T1, json={"qr": tok}).status_code == 403, "doanh nghiệp thuê không dùng được máy quét")
check(c.get("/pass/" + tok).status_code == 200 and c.get("/api/public/pass/" + tok).json["qr"] is None, "trang mã QR: lượt đã xong thì không còn mã")
p = c.get("/api/public/pass/" + j["pass_url"].rsplit("/", 1)[1]).json
import x24_checkin as XC
with app.app_context(): check(XC.scan_lookup("ocean-park", j["pass_url"])["unit"] == U1 and XC.scan_lookup("ocean-park", tok) == {}, "kiosk đọc mã ra vào chỉ để chỉ đường, mã đã xong thì báo không thấy")
check(p["qr"] and "0912345678" not in str(p), "trang mã QR của khách không lộ số điện thoại")

# --- duyệt khách, doanh nghiệp chỉ thấy khách của mình
c.put(A + "config", headers=B, json={"approval": True})
j = visit(); vid = j["visit"]["id"]; check(j["visit"]["status"] == "pending" and not scan(j["pass_url"])["ok"], "bật duyệt: khách chờ duyệt chưa vào được")
check(c.post(A + f"visits/{vid}/approve", headers=T2, json={}).status_code == 404, "doanh nghiệp khác không duyệt được")
check(vid not in [x["id"] for x in c.get(A + "visits?scope=today", headers=T2).json["items"]], "doanh nghiệp khác không thấy khách này")
check(c.post(A + f"visits/{vid}/approve", headers=T1, json={}).status_code == 200 and scan(j["pass_url"])["action"] == "in", "doanh nghiệp duyệt xong là quét vào được")
j = visit(); c.post(A + f"visits/{j['visit']['id']}/reject", headers=T1, json={"reason": "Bận họp"}); check("Bận họp" in str(c.get("/api/public/pass/" + j["pass_url"].rsplit("/", 1)[1]).json), "khách thấy lý do từ chối")
r = c.post(A + "visits", headers=T1, json={"name": "Khách Mời", "unit": U2}).json; check(r["visit"]["unit"] == U1 and r["visit"]["status"] == "issued", "doanh nghiệp chỉ mời khách tới chỗ mình, không cần tự duyệt")
c.post(A + f"visits/{r['visit']['id']}/revoke", headers=T1, json={}); check(not scan(r["pass_url"])["ok"], "mã thu hồi không dùng được")
c.put(A + "config", headers=B, json={"approval": False})
r = c.post(A + f"visits/{vid}/reveal", headers=B, json={}).json; check(r["phone"] == "0912345678" and any("số điện thoại" in e["title"].lower() for e in c.get(A + "log", headers=B).json["items"]), "xem số điện thoại được ghi nhật ký")
run("UPDATE cs_visits SET in_at=in_at-90000, created_at=created_at-90000, valid_from=valid_from-90000, expires_at=expires_at-90000 WHERE id=?", (vid,))
with app.app_context(): CS.sweep("ocean-park", force=True)
x = sql("SELECT * FROM cs_visits WHERE id=?", (vid,))[0]; check(x["status"] == "out" and x["auto_closed"], "quên quét ra: cuối ngày tự đóng và đánh dấu")

# --- barrier
check(c.post(A + "gates", headers=B, json={"name": "Cổng vào", "direction": "in"}).status_code == 403, "barrier là gói nâng cấp, chưa mở thì không thêm cổng được")
r = c.put("/api/admin/sb/ocean-park", headers={"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}, json={"features": {"barrier": {"entitled": True}}, "infra": {"gate": True}})
c.post(A + "features", headers=B, json={"key": "barrier", "on": True})
r = c.post(A + "gates", headers=B, json={"name": "Cổng vào", "direction": "in"}); check(r.status_code < 300 and r.json["key"], "mở gói rồi thì thêm được cổng, khoá chỉ hiện một lần"); G1 = {"X-Gate-Key": r.json["key"]}
G2 = {"X-Gate-Key": c.post(A + "gates", headers=B, json={"name": "Cổng ra", "direction": "out"}).json["key"]}
check(c.post("/api/barrier/scan", json={"qr": tok}).status_code == 401, "barrier không có khoá thì bị từ chối")
j = visit(); q = j["pass_url"]; r = c.post("/api/barrier/scan", headers=G1, json={"qr": q, "scan_id": "a1"}).json; check(r["open"], "barrier mở chiều vào")
check(c.post("/api/barrier/scan", headers=G1, json={"qr": q, "scan_id": "a1"}).json["open"], "gửi lại cùng lần quét không bị tính hai lần")
check(not c.post("/api/barrier/scan", headers=G1, json={"qr": q, "scan_id": "a2"}).json["open"], "một mã một người: đang trong toà nhà thì không vào lần nữa")
run("UPDATE cs_visits SET expires_at=? WHERE id=?", (int(time.time()) - 5, j["visit"]["id"])); check(c.post("/api/barrier/scan", headers=G2, json={"qr": q, "scan_id": "b1"}).json["open"], "mã hết hạn vẫn ra được, không giữ khách lại")

# --- giao hàng, gọi lễ tân, bàn giao, thông báo
r = c.post(A + "deliveries", headers=L, json={"receiver": U1, "shipper_name": "GHTK", "order_code": "88273"}); check(r.status_code < 300, "lễ tân nhận hàng tại quầy")
d = c.get(A + "deliveries", headers=L).json["items"][0]; check(any(t["kind"] == "delivery" and t["id"] == d["id"] for t in c.get(A + "live", headers=L).json["tasks"]), "đơn hàng vào danh sách việc của lễ tân")
check(c.post(A + f"deliveries/{d['id']}/received", headers=L, json={}).status_code == 200 and not c.get(A + "deliveries", headers=L).json["items"][0]["open"], "ghi đã nhận")
check(c.post("/api/public/sb/ocean-park/call", json={"screen": "OP-01"}).status_code < 300, "khách bấm Gọi lễ tân ở kiosk")
t = next(t for t in c.get(A + "live", headers=L).json["tasks"] if t["kind"] == "call"); c.post(A + f"calls/{t['id']}/done", headers=L, json={}); check(not any(t["kind"] == "call" for t in c.get(A + "live", headers=L).json["tasks"]), "lễ tân nhận việc, cuộc gọi biến mất")
c.post(A + "handover", headers=L, json={"body": "Còn 2 kiện ở kệ A1"}); check(c.get(A + "live", headers=L).json["handover"][0]["body"].startswith("Còn 2"), "bàn giao ca hiện cho ca sau")
c.post(A + "notices", headers=B, json={"title": "Bảo trì thang máy", "body": "", "end_at": time.strftime("%Y-%m-%dT%H:%M:00+07:00", time.gmtime(time.time() + 7200 + 25200))})
check(c.get(A + "notices", headers=B).json["items"][0]["title"] == "Bảo trì thang máy" and "Bảo trì thang máy" in c.get("/api/public/sb/ocean-park/bundle").get_data(as_text=True), "thông báo của Ban quản lý lên kiosk")

# --- tổng quan, tìm kiếm, báo cáo
o = c.get(A + "overview", headers=B).json; check(o["visitors"]["today"] == sum(o["visitors"]["hours"]) > 0 and "kiosks" in o, "tổng quan: số khách khớp biểu đồ theo giờ")
check(c.get(A + "search?q=Minh Anh", headers=L).json["visits"], "tìm được khách theo tên")
r = c.get(A + "report.pdf", headers=B); check(r.status_code == 200 and r.data[:5] == b"%PDF-" and len(r.data) > 5000, "xuất báo cáo PDF"); open(os.path.join(tmp, "r.pdf"), "wb").write(r.data)
check(c.get(A + "report.pdf", headers=L).status_code == 403, "lễ tân không xuất được báo cáo")
for p in ("/console", "/console/checkin", "/console/front-desk", "/console/console.js", "/console/toa-nha.jpg"): check(c.get(p, follow_redirects=True).status_code == 200, "mở được " + p)
check(b"console.js" in c.get("/", headers={"Host": "console.xanh24.com"}).data and b"console.js" not in c.get("/").data, "console.xanh24.com mở thẳng trung tâm điều hành, trang chủ không đổi")

# --- chưa bật trên máy chủ: báo rõ, không lỗi 500
os.environ["XANH24_CONSOLE"] = ""; r = c.get(A + "me", headers=L); check(r.status_code == 503 and r.json["code"] == "off", "chưa bật thì báo rõ"); os.environ["XANH24_CONSOLE"] = "1"

# --- email thông tin đăng nhập
import email, glob, go_mail
from email import policy
def mails(): return [email.message_from_string(open(f, encoding="utf-8").read(), policy=policy.default) for f in glob.glob(os.path.join(os.environ["XANH24_DATA_DIR"], "go-mail-outbox", "*.eml"))]
def mail_to(a): return [m.get_body(("plain",)).get_content() for m in mails() if m["To"] == a]
os.environ["GO_MAIL_MODE"] = "outbox"
r = c.post(A + "users", headers=B, json={"role": "tenant", "unit": U1, "name": "Kim Thử", "email": "kim@example.com", "phone": "0901000009"}).json; t = mail_to("kim@example.com")
check(r["mail"] == "sent" and len(t) == 1 and all(x in t[0] for x in ("kim@example.com", "0901000009", r["password"], "Doanh nghiệp thuê", U1, "/console")), "tạo tài khoản: gửi email tên đăng nhập, mật khẩu, vai trò")
r2 = c.post(A + f"users/{r['id']}", headers=B, json={"action": "reset", "email": "kim2@example.com"}).json; t = mail_to("kim2@example.com")
check(r2["mail"] == "sent" and r2["password"] in t[0] and login("kim2@example.com", r2["password"]).status_code == 200 and login("kim2@example.com", r["password"]).status_code == 401, "gửi lại email: sửa được email, mật khẩu cũ hết hiệu lực")
check(c.post(A + f"users/{r['id']}", headers=B, json={"action": "reset", "email": "letan@example.com"}).status_code == 409, "không đổi sang email của tài khoản khác")
check(c.post(A + "users", headers=B, json={"role": "letan", "name": "Không Mail", "phone": "0901000010"}).json["mail"] == "no_email", "không có email thì báo rõ")
keep, go_mail.deliver = go_mail.deliver, lambda *a, **k: (_ for _ in ()).throw(OSError("x"))
r = c.post(A + "users", headers=B, json={"role": "letan", "name": "Lỗi Mail", "email": "loi@example.com"}); go_mail.deliver = keep
check(r.status_code == 201 and r.json["mail"] == "failed" and login("loi@example.com", r.json["password"]).status_code == 200, "gửi thư lỗi vẫn tạo được tài khoản và báo rõ")

# --- khoá tài khoản, dò mật khẩu
u = next(u for u in c.get(A + "users", headers=B).json["items"] if u["email"] == "letan@example.com"); c.post(A + f"users/{u['id']}", headers=B, json={"action": "lock"}); check(c.get(A + "live", headers=L).status_code == 401, "khoá tài khoản là mất quyền ngay")
codes = [login("t1@example.com", "sai" + str(i)).status_code for i in range(12)]; check(429 in codes, "nhập sai nhiều lần bị tạm khoá")
print(f"OK {n_ok} kiểm tra · PDF {tmp}/r.pdf")
