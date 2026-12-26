"""Túi Xu Go!: sổ cái, hai số dư, cảm ơn Mai, đổi/dùng voucher, nạp Xu (tắt mặc định), đối soát; QR VNPAY điểm thu.
Các ca kiểm thử bắt buộc của tài liệu (mục 19): nạp trùng webhook, tặng khi thiếu Xu, đổi voucher 2 lần, dùng voucher 2 lần."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_XU": "1", "XANH24_PUBLIC_URL": "https://www.xanh24.com", "CRON_SECRET": "cron-test-key"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import tui_xu as X
from partner_payments import vnpayqr as VQ
from partner_payments.vietqr import crc16, tlv

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

ADMIN = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
def user(name, phone, birth="1990-05-01"):
    r = c.post("/api/cms/register", json={"username": name, "password": "Khach@2026x", "email": f"{name}@example.com", "phone": phone}).json
    H = {"Authorization": "Bearer " + r["token"]}
    return H, r["user"]["id"] if "user" in r else c.get("/api/cms/me", headers=H).json["user"]["id"]
check(c.get("/api/admin/xu/overview", headers=ADMIN).json["cfg"]["welcome_xu"] == 1000, "mặc định tặng 1.000 Xu Go! chào mừng cho tài khoản mới")
c.put("/api/admin/xu/config", headers=ADMIN, json={"welcome_xu": 0})  # các ca cũ bên dưới: tài khoản không có Xu chào mừng
UA, ida = user("anh01", "0912000001")
UB, idb = user("binh01", "0912000002")
r_dup = c.post("/api/cms/register", json={"username": "anh02", "password": "Khach@2026x", "email": "anh02@example.com", "phone": "+84 912 000 001"})
check(r_dup.status_code == 409 and "điện thoại" in r_dup.json["error"], "đăng ký mới bằng SĐT đã có tài khoản (kể cả viết +84) → chặn")
r_dup = c.post("/api/cms/register", json={"username": "anh03", "password": "Khach@2026x", "email": "ANH01@example.com", "phone": "0912000003"})
check(r_dup.status_code == 409 and "Email" in r_dup.json["error"], "đăng ký mới bằng email đã có (khác hoa thường) → chặn")
UA2, ida2 = user("anh02", "0912000009")
with app.app_context():   # tài khoản cũ trùng SĐT (có từ trước khi chặn) vẫn phải xử lý đúng
    db.ex("UPDATE cms_accounts SET phone='0912000001' WHERE id=?", (ida2,))
check(c.put("/api/cms/profile", headers=UB, json={"email": "binh01@example.com", "phone": "0912000001"}).status_code == 409,
      "sửa hồ sơ sang SĐT của tài khoản khác → chặn")

M = [f"a{i}00000{i}" for i in range(6)]
with app.app_context():
    def chat(uid, msgs):
        import secrets
        tok = secrets.token_urlsafe(12)
        db.ex("INSERT INTO x24_guest_chats(token,building,lang,msgs,account_id,source,kiosk_open,created_at,updated_at) VALUES(?,?,?,?,?,'web',0,?,?)",
              (tok, "_chung", "vi", json.dumps(msgs), uid, db.now(), db.now()))
        return tok
    T = db.now()
    TA = chat(ida, [{"q": "Phim gì hay?", "a": "Tối nay có ...", "k": "answer", "id": M[i], "t": T} for i in range(6)]
              + [{"q": "Hỏi lạ", "a": "Hiện tôi chưa có dữ liệu", "k": "unknown", "id": "deadbeef", "t": T},
                 {"q": "Cũ", "a": "Câu cũ", "k": "answer", "id": "c0ffee01", "t": T - 3 * 86400}])
    TB = chat(idb, [{"q": "Chào", "a": "Chào bạn", "k": "general", "id": f"b{i}b{i}b{i}b{i}", "t": T} for i in range(1, 4)])

me = c.get("/api/xu/me", headers=UA).json
check(me["ok"] and me["xu_mua"] == 0 and me["xu_thuong"] == 0 and "KHÔNG phải tiền" in me["terms"] and "100đ = 1 Xu Go!" in me["terms"],
      "ví mới: 0 Xu Go!, điều khoản: không phải tiền, tỷ giá 100đ = 1 Xu Go!")
check([(g["code"], g["xu_cost"]) for g in me["gifts"]] == [("nuoc_loc", 0), ("tra_da", 50), ("ca_phe", 100)],
      "mời Mai: Nước lọc miễn phí, Trà đá 50, Cà phê 100 Xu Go! (bánh quy, trà sữa để tắt)")
check(me["voucher_catalog"] == [] and me["thirst"]["after_min"] == 10 and me["thirst"]["every_min"] == 30,
      "Voucher Xanh24 có sẵn nhưng tắt; Mai khát nước sau 10 phút, tối đa 1 lần/30 phút")
check(c.get("/api/xu/me").status_code == 401, "chưa đăng nhập không xem được ví")

# --- mời Mai cốc nước (chương 3)
g1 = c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[0], "gift": "nuoc_loc", "idem": "gift-a-0001", "board": True}).json
check(g1["ok"] and g1["reward"] == 0 and g1["xu_thuong"] == 0 and g1["line"], "mời nước lọc (miễn phí) → Mai cảm ơn, không kèm Xu (chống bấm kiếm Xu)")
rep = c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[0], "gift": "nuoc_loc", "idem": "gift-a-0001"}).json
check(rep.get("replay") and rep["xu_thuong"] == 0, "gửi trùng cùng mã chống lặp → trả kết quả cũ")
r = c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[0], "gift": "tra_da", "idem": "gift-a-0002"})
check(r.status_code == 409, "mỗi câu trả lời chỉ mời một lần")
check(c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": "deadbeef", "gift": "nuoc_loc", "idem": "gift-a-0003"}).status_code == 409,
      "Mai chưa giúp được (chưa có dữ liệu) → không mời")
check(c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": "c0ffee01", "gift": "nuoc_loc", "idem": "gift-a-0004"}).status_code == 409,
      "câu trả lời quá 48 giờ → không mời")
check(c.post("/api/xu/gift", headers=UB, json={"token": TA, "mid": M[1], "gift": "nuoc_loc", "idem": "gift-b-0001"}).status_code == 404,
      "không mời trong cuộc trò chuyện của người khác")
check(c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[1], "gift": "tra_da", "idem": "gift-a-0005"}).status_code == 409,
      "TEST: mời trà đá khi thiếu Xu mua → báo không đủ Xu")

# --- cộng bù (luồng 5)
check(c.post("/api/admin/xu/adjust", headers=ADMIN, json={"account_id": ida, "bucket": "mua", "amount": 300, "reason": "ngắn"}).status_code == 400,
      "cộng bù phải ghi rõ lý do")
r = c.post("/api/admin/xu/adjust", headers=ADMIN, json={"account_id": ida, "bucket": "mua", "amount": 300, "reason": "Nạp thành công nhưng chưa cộng Xu (lỗi hệ thống)"}).json
check(r["ok"] and r["xu_mua"] == 300, "admin cộng bù 300 Xu mua có lý do")
g2 = c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[1], "gift": "tra_da", "idem": "gift-a-2000"}).json
check(g2["ok"] and g2["xu_mua"] == 250 and g2["reward"] == 10 and g2["xu_thuong"] == 10,
      "mời trà đá: trừ 50 Xu mua, Mai tặng lại 10 Xu Go! thưởng (vòng 2 chiều)")
c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[2], "gift": "ca_phe", "idem": "gift-a-2001"})
c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[3], "gift": "tra_da", "idem": "gift-a-2002"})
g5 = c.post("/api/xu/gift", headers=UA, json={"token": TA, "mid": M[4], "gift": "tra_da", "idem": "gift-a-2003"}).json
check(g5["ok"] and g5["reward"] == 0 and g5["xu_thuong"] == 30 and g5["xu_mua"] == 50, "Mai tặng lại tối đa 3 lần/ngày: lần thứ 4 vẫn mời được nhưng không thêm Xu")
me = c.get("/api/xu/me", headers=UA).json
check(me["last_gift"] and me["last_gift"]["name"] == "Trà đá" and me["last_gift"]["paid"], "Mai nhớ lần được mời gần nhất (để hôm sau nhắc lại)")
gp = c.get(f"/api/public/guest/{TA}", headers=UA).json
check(gp["xu"]["on"] and set(gp["xu"]["thanked"]) == set(M[:5]), "trang điện thoại biết câu nào đã được mời")
b = c.get("/api/public/xu/board").json["items"]
check(len(b) == 1 and b[0]["gift"] == "Nước lọc + Tim" and "xu" not in json.dumps(b).lower().replace("nước lọc", ""),
      "Bạn thân của Mai: chỉ người đồng ý hiện tên, không có số Xu")

# --- kiếm Xu dùng chung giới hạn theo số điện thoại
with app.app_context():
    got = X.earn(ida2, "mai_thanks", "x:1")
check(got == 0, "tài khoản khác cùng số điện thoại dùng chung lượt kiếm Xu trong ngày")
with app.app_context():
    check(X.earn(ida, "profile_complete", "p") == 20 and X.earn(ida2, "profile_complete", "p") == 0, "thưởng hoàn thiện hồ sơ chỉ một lần cho mỗi số điện thoại")

# --- voucher (luồng 3, 4)
check(c.post("/api/admin/xu/vouchers", headers=ADMIN, json={"code": "cafe10", "name": "Giảm 10.000đ đồ uống", "value_vnd": 10000, "xu_cost": 60,
                                                            "small": True, "per_user_month": 2}).json["ok"], "admin tạo voucher nhỏ 60 Xu")
c.post("/api/admin/xu/vouchers", headers=ADMIN, json={"code": "big200", "name": "Voucher 200k", "value_vnd": 200000, "xu_cost": 500, "small": False})
v = c.post("/api/xu/redeem", headers=UA, json={"code": "cafe10", "idem": "redeem-a-01"}).json
check(v["ok"] and v["voucher"]["spent_thuong"] == 50 and v["voucher"]["spent_mua"] == 10 and v["xu_thuong"] == 0 and v["xu_mua"] == 40,
      "đổi voucher: trừ hết Xu thưởng trước (50), phần còn lại trừ Xu mua (10)")
check(c.post("/api/xu/redeem", headers=UA, json={"code": "cafe10", "idem": "redeem-a-01"}).json.get("replay"),
      "TEST đổi voucher 2 lần (gửi trùng): chỉ một voucher, không trừ thêm")
check(c.post("/api/xu/redeem", headers=UA, json={"code": "cafe10", "idem": "redeem-a-02"}).status_code == 409,
      "đang có voucher này chưa dùng → không đổi tiếp (không cộng dồn)")
check(c.post("/api/xu/redeem", headers=UA, json={"code": "big200", "idem": "redeem-a-03"}).status_code == 409, "voucher lớn không dùng Xu thưởng, thiếu Xu mua → từ chối")
code = v["voucher"]["code"]
r1 = c.post(f"/api/admin/xu/voucher/{code}/lock", headers=ADMIN, json={"order_ref": "DH1", "order_amount": 50000})
r2 = c.post(f"/api/admin/xu/voucher/{code}/lock", headers=ADMIN, json={"order_ref": "DH2", "order_amount": 50000})
check(r1.status_code == 200 and r2.status_code == 409, "khoá voucher cho đơn DH1; đơn DH2 không giữ được cùng voucher")
check(c.post(f"/api/admin/xu/voucher/{code}/unlock", headers=ADMIN, json={"order_ref": "DH1"}).json["status"] == "ACTIVE", "đơn huỷ → voucher mở lại ACTIVE")
c.post(f"/api/admin/xu/voucher/{code}/lock", headers=ADMIN, json={"order_ref": "DH3", "order_amount": 50000})
check(c.post(f"/api/admin/xu/voucher/{code}/use", headers=ADMIN, json={"order_ref": "DH3"}).json["status"] == "USED", "thanh toán thành công → USED")
check(c.post(f"/api/admin/xu/voucher/{code}/use", headers=ADMIN, json={"order_ref": "DH3"}).status_code == 409 and
      c.post(f"/api/admin/xu/voucher/{code}/lock", headers=ADMIN, json={"order_ref": "DH4", "order_amount": 50000}).status_code == 409,
      "TEST dùng voucher 2 lần → từ chối")

# --- nạp Xu (luồng 1): tắt mặc định
check(c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 20000, "idem": "top-b-0001"}).status_code == 404, "nạp Xu đang tắt (Giai đoạn 1)")
check(c.put("/api/admin/xu/config", headers=ADMIN, json={"topup_on": True, "packs": []}).status_code == 400, "không mở nạp khi chưa có gói")
check(c.put("/api/admin/xu/config", headers=ADMIN, json={"topup_on": True, "packs": [20000, 50000], "vnd_per_xu": 100}).status_code == 400,
      "không mở nạp khi chưa có tài khoản ngân hàng / VNPAY nhận tiền")
with app.app_context():  # mô phỏng: đã mở nạp rồi kênh nhận tiền bị tắt
    db.set_setting("xu", dict(X.cfg(), topup_on=True, packs=[20000, 50000], vnd_per_xu=100))
r = c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 20000, "idem": "top-b-0001"})
check(r.status_code == 409 and "ngày sinh" in r.json["error"], "nạp lần đầu cần ngày sinh (giới hạn dưới 18 tuổi)")
c.put("/api/cms/profile", headers=UB, json={"full_name": "Lê Bình", "gender": "male", "birth_date": "2012-01-01", "email": "binh01@example.com", "phone": "0912000002"})
r = c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 20000, "idem": "top-b-0001"})
check(r.status_code == 409 and "phụ huynh" in r.json["error"], "dưới 18 tuổi: lần nạp đầu cần phụ huynh xác nhận")
c.put(f"/api/admin/xu/wallets/{idb}", headers=ADMIN, json={"parent_ok": True})
r = c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 20000, "idem": "top-b-0001"})
check(r.status_code == 503, "chưa có QR điểm thu VNPAY → chưa nạp được")
merchant = tlv("00", VQ.VNPAY_AID) + tlv("01", "0100000001")
body = tlv("00", "01") + tlv("01", "11") + tlv("26", merchant) + tlv("52", "5499") + tlv("53", "704") + tlv("58", "VN") + tlv("59", "SHOP") + \
    tlv("60", "HANOI") + tlv("62", tlv("03", "SHOP TEST 1") + tlv("07", "TID00001")) + "6304"
STATIC = body + crc16(body)
with app.app_context():
    db.set_setting("vnpay_qr", {"payload": STATIC, "on": True})
t1 = c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 20000, "idem": "top-b-0001"}).json
check(t1["ok"] and t1["xu_amount"] == 200 and X.TOPUP_CODE_RE.fullmatch(t1["code"]) and t1["qr"]["m"], "tạo đơn nạp PENDING mã XU… + QR VNPAY điền sẵn số tiền")
check(c.post("/api/xu/topup", headers=UB, json={"amount_vnd": 50000, "idem": "top-b-0002"}).status_code == 409, "dưới 18 tuổi: tối đa 50.000đ/tháng")
with app.app_context():
    check(X.settle_topup(t1["code"], 19000, "VNP1", "test") == "bad_amount", "tiền về sai số tiền → không cộng Xu")
    check(X.settle_topup(t1["code"], 20000, "VNP1", "test") == "ok", "tiền về đúng → PAID + cộng Xu")
    check(X.settle_topup(t1["code"], 20000, "VNP1", "test") == "duplicate" and X.settle_topup(t1["code"], 20000, "VNP2", "test") == "duplicate",
          "TEST nạp trùng webhook → không cộng Xu lần 2")
check(c.get("/api/xu/me", headers=UB).json["xu_mua"] == 200, "số dư Xu mua = 200 sau một lần nạp")
for i in (1, 2):
    c.post("/api/xu/gift", headers=UB, json={"token": TB, "mid": f"b{i}b{i}b{i}b{i}", "gift": "tra_da", "idem": f"gift-b-u18{i}"})
r = c.post("/api/xu/gift", headers=UB, json={"token": TB, "mid": "b3b3b3b3", "gift": "tra_da", "idem": "gift-b-u183"})
check(r.status_code == 409 and "nước lọc" in r.json["error"], "dưới 18 tuổi: tối đa 2 cốc trả phí/ngày, sau đó chỉ mời nước lọc")
check(c.post("/api/xu/gift", headers=UB, json={"token": TB, "mid": "b3b3b3b3", "gift": "nuoc_loc", "idem": "gift-b-u184"}).json["ok"],
      "dưới 18 tuổi: vẫn mời nước lọc miễn phí")

# --- đối soát cuối ngày
check(c.get("/api/public/xu/cron").status_code == 401, "cron cần khoá")
rc = c.get("/api/public/xu/cron", headers={"Authorization": "Bearer cron-test-key"}).json
check(rc["ok"] and rc["recon"]["new_alerts"] == 0 and rc["recon"]["topups_paid_vnd"] == 20000, "đối soát: sổ cái khớp số dư, tiền nạp PAID khớp")
with app.app_context():
    db.ex("UPDATE xu_wallets SET xu_mua=xu_mua+5 WHERE account_id=?", (idb,))
rc = c.post("/api/admin/xu/recon", headers=ADMIN).json
ov = c.get("/api/admin/xu/overview", headers=ADMIN).json
check(rc["recon"]["new_alerts"] == 1 and any(a["kind"] == "balance_mismatch" for a in ov["alerts"]), "số dư bị sửa ngoài sổ cái → cảnh báo, không tự sửa")
with app.app_context():
    check(db.q("SELECT xu_mua FROM xu_wallets WHERE account_id=?", (idb,), one=True)["xu_mua"] == 205 - 100, "đối soát không tự sửa số dư")
check(c.get("/api/admin/xu/overview", headers=UA).status_code in (401, 403), "người dùng thường không vào được trang quản trị Túi Xu")

# --- QR VNPAY điểm thu
dyn = VQ.build_dynamic(STATIC, 150000, "X24ABCDEF")
items = dict(VQ.parse_tlv(dyn[:-8]))
add = dict(VQ.parse_tlv(items["62"]))
check(crc16(dyn[:-4]) == dyn[-4:] and items["01"] == "12" and items["54"] == "150000" and add["01"] == "X24ABCDEF" and add["07"] == "TID00001",
      "QR động: đúng CRC, có số tiền, mã đơn, giữ nguyên điểm thu")
try:
    VQ.check_payload(STATIC[:-1] + ("0" if STATIC[-1] != "0" else "1")); bad = False
except ValueError:
    bad = True
check(bad, "mã QR dán sai (CRC lệch) bị từ chối")
rows = [["BÁO CÁO CHI TIẾT GIAO DỊCH"], [], ["STT", "Thời gian GD", "Mã giao dịch", "Mã điểm thu", "Điểm thu", "Số hóa đơn", "Số tiền sau KM", "Thông tin đặt hàng", "Trạng thái"],
        [1, "2026-12-15 10:00:00", "1101", "CG5", "SHOP TEST 1", "X24ABCDEF", 150000, "", "Thành công"],
        [2, "2026-12-15 10:05:00", "1102", "CG5", "SHOP TEST 1", "", 20000, "nap XUABCDEFG", "Thất bại"]]
rep = VQ.parse_report(rows)
check(len(rep) == 2 and rep[0]["ok"] and "X24ABCDEF" in rep[0]["texts"] and not rep[1]["ok"], "đọc báo cáo giao dịch VNPAY (xlsx) theo tên cột")

# --- Xu Go! tặng chào mừng (chỉ dùng mời Mai) + công cụ tài chính
c.put("/api/admin/xu/config", headers=ADMIN, json={"welcome_xu": 1000})
r = c.post("/api/cms/register", json={"username": "cuong01", "password": "Khach@2026x", "email": "cuong01@example.com", "phone": "0912000009"})
check(r.status_code == 201 and r.json["xu_welcome"] == 1000, "đăng ký mới → tặng 1.000 Xu Go! (Xu tặng)")
UC = {"Authorization": "Bearer " + r.json["token"]}; idc = r.json["user"]["id"]
mc = c.get("/api/xu/me", headers=UC).json
check(mc["xu_qua"] == 1000 and mc["xu_mua"] == 0 and mc["xu_thuong"] == 0 and mc["history"][0]["bucket"] == "qua",
      "ví mới có 1.000 Xu tặng, Xu mua / Xu thưởng = 0, sổ cái ghi loại Xu tặng")
with app.app_context():
    check(X.welcome(idc) == 0, "Xu chào mừng chỉ tặng một lần cho mỗi tài khoản")
    TC = chat(idc, [{"q": "Chào", "a": "Chào bạn", "k": "general", "id": f"c{i}c{i}c{i}c{i}", "t": db.now()} for i in range(1, 4)])
g1 = c.post("/api/xu/gift", headers=UC, json={"token": TC, "mid": "c1c1c1c1", "gift": "ca_phe", "idem": "gift-c-0001"}).json
check(g1["ok"] and g1["xu_qua"] == 900 and g1["reward"] == 0 and g1["xu_thuong"] == 0,
      "mời Mai cà phê bằng Xu tặng: trừ 100 Xu tặng, Mai không tặng lại Xu (Xu tặng không đổi thành Xu khác)")
c.post("/api/admin/xu/adjust", headers=ADMIN, json={"account_id": idc, "bucket": "mua", "amount": 100, "reason": "Kiểm thử Xu mua cho tài khoản C"})
c.post("/api/admin/xu/adjust", headers=ADMIN, json={"account_id": idc, "bucket": "qua", "amount": -880, "reason": "Kiểm thử trừ bớt Xu tặng"})
g2 = c.post("/api/xu/gift", headers=UC, json={"token": TC, "mid": "c2c2c2c2", "gift": "tra_da", "idem": "gift-c-0002"}).json
check(g2["ok"] and g2["xu_qua"] == 0 and g2["xu_mua"] == 70 and g2["reward"] == 10,
      "thiếu Xu tặng: trừ 20 Xu tặng + 30 Xu mua, có phần trả bằng Xu mua nên Mai tặng lại Xu thưởng")
check(c.post("/api/xu/redeem", headers=UC, json={"code": "big200", "idem": "redeem-c-01"}).status_code == 409, "Xu tặng không dùng đổi voucher")
ov = c.get("/api/admin/xu/overview", headers=ADMIN).json
check(ov["stats"]["xu_qua"] == 0 and ov["stats"]["welcome_missing"] == 3 and ov["finance"]["flows"]["qua"]["welcome"]["plus"] == 1000
      and ov["finance"]["flows"]["qua"]["gift"]["minus"] == 120, "tổng quan tài chính: Xu tặng phát hành / đã mời Mai, tài khoản cũ chưa nhận")
bf = c.post("/api/admin/xu/welcome/backfill", headers=ADMIN).json
check(bf["ok"] and bf["accounts"] == 3 and bf["xu"] == 3000 and c.post("/api/admin/xu/welcome/backfill", headers=ADMIN).json["accounts"] == 0,
      "tặng bù Xu chào mừng cho tài khoản cũ: một lần, bấm lại không tặng thêm")
check(c.get("/api/xu/me", headers=UA).json["xu_qua"] == 1000, "tài khoản cũ nhận 1.000 Xu tặng")
# nạp Xu qua QR chuyển khoản (VietQR) khi chưa có VNPAY
with app.app_context():
    db.set_setting("vnpay_qr", {"payload": STATIC, "on": False})
check(c.put("/api/admin/xu/config", headers=ADMIN, json={"bank": {"bank_name": "XYZ", "account_no": "123456789"}}).status_code == 400,
      "tài khoản nhận tiền: ngân hàng không rõ → báo lỗi")
cf = c.put("/api/admin/xu/config", headers=ADMIN, json={"bank": {"bank_name": "BIDV", "account_no": "1234 5678 90", "holder": "cong ty xanh24"},
                                                         "packs": [2000, 20000, 50000]}).json
check(cf["ok"] and cf["cfg"]["bank"]["bin"] == "970418" and cf["cfg"]["bank"]["account_no"] == "1234567890" and 2000 in cf["cfg"]["packs"],
      "lưu tài khoản nhận tiền BIDV (tự tra mã BIN), gói thử 2.000đ")
c.put("/api/cms/profile", headers=UC, json={"full_name": "Trần Cường", "gender": "male", "birth_date": "1991-01-01", "email": "cuong01@example.com", "phone": "0912000009"})
check(c.get("/api/xu/me", headers=UC).json["topup"]["on"], "người dùng thấy nút nạp Xu")
t = c.post("/api/xu/topup", headers=UC, json={"amount_vnd": 20000, "idem": "top-c-0001"}).json
check(t["ok"] and t["provider"] == "bank" and t["bank"]["account_no"] == "1234567890" and t["transfer_content"] == t["code"] and t["qr"]["m"],
      "tạo đơn nạp: QR chuyển khoản VietQR có số tiền + nội dung = mã đơn")
tg = c.get(f"/api/xu/topup/{t['code']}", headers=UC).json
check(tg["status"] == "PENDING" and tg["qr"]["m"] == t["qr"]["m"], "mở lại đơn đang chờ vẫn thấy QR")
check(t["dl"] == {"ba": "1234567890@bidv", "am": "20000", "tn": t["code"], "bn": "CONG TY XANH24"} and tg["dl"] == t["dl"],
      "Thanh toán ngay: deeplink app ngân hàng dùng mã NH (bidv), số tiền, nội dung = mã đơn")
r = c.post(f"/api/admin/xu/topups/{t['code']}/paid", headers=ADMIN, json={"txn": "FT26350001", "amount_vnd": 20000}).json
check(r["ok"] and c.get("/api/xu/me", headers=UC).json["xu_mua"] == 270, "admin xác nhận đã nhận tiền → +200 Xu mua")
m = c.post("/api/admin/xu/topups/manual", headers=ADMIN, json={"account": "cuong01", "amount_vnd": 10000, "txn": "PT-0001", "channel": "cash"}).json
check(m["ok"] and m["xu_amount"] == 100 and c.get("/api/xu/me", headers=UC).json["xu_mua"] == 370, "nạp hộ tại quầy (tiền mặt, có số phiếu thu) → +100 Xu mua")
check(c.post("/api/admin/xu/topups/manual", headers=ADMIN, json={"account": "cuong01", "amount_vnd": 10000, "txn": "PT-0001"}).status_code == 409,
      "số phiếu / mã GD đã dùng → không nạp lần 2")
L = c.get("/api/admin/xu/ledger?q=cuong01", headers=ADMIN).json
check(L["ok"] and L["totals"]["qua"]["plus"] == 1000 and L["totals"]["mua"]["plus"] == 400 and {"welcome", "topup", "gift", "adjust"} <= {x["kind"] for x in L["items"]},
      "sổ cái: lọc theo tài khoản, cộng / trừ theo loại Xu")
csv_r = c.get("/api/admin/xu/ledger?bucket=qua&format=csv", headers=ADMIN)
check(csv_r.status_code == 200 and "text/csv" in csv_r.content_type and "Xu tặng" in csv_r.get_data(as_text=True), "tải sổ cái CSV (mở bằng Excel)")
rc = c.post("/api/admin/xu/recon", headers=ADMIN).json
check(rc["recon"]["new_alerts"] == 0, "đối soát gồm cả Xu tặng: khớp sổ cái")

# Ví khách: SĐT / email dùng chung cho nhiều tài khoản → admin phải chọn, không lặng lẽ mở tài khoản cũ nhất
r = c.get("/api/admin/xu/account?q=0912000001", headers=ADMIN).json
check(r["ok"] and "account" not in r and {m["username"] for m in r["matches"]} == {"anh01", "anh02"} and all("xu_mua" in m for m in r["matches"]),
      "Ví khách: SĐT trùng 2 tài khoản → liệt kê cả 2 kèm số dư để chọn")
r = c.get("/api/admin/xu/account?q=anh02", headers=ADMIN).json
check(r["account"]["id"] == ida2 and [t["username"] for t in r["twins"]] == ["anh01"], "mở theo tên đăng nhập: đúng ví + cảnh báo tài khoản trùng SĐT")
check(c.get(f"/api/admin/xu/account?q={ida}", headers=ADMIN).json["account"]["username"] == "anh01", "mở theo mã tài khoản")
check(c.get("/api/admin/xu/account?q=ANH01@example.com", headers=ADMIN).json["account"]["username"] == "anh01", "email không phân biệt hoa thường")
amb = c.get("/api/admin/xu/ledger?q=0912000001", headers=ADMIN)
check(amb.status_code == 409 and "anh02" in amb.json["error"], "sổ cái / nạp hộ: SĐT trùng → báo chọn tên đăng nhập, không ghi nhầm ví")
check(c.post("/api/admin/xu/topups/manual", headers=ADMIN, json={"account": "0912000001", "amount_vnd": 10000, "txn": "PT-AMB1"}).status_code == 409,
      "nạp hộ bằng SĐT trùng → từ chối")
with app.app_context():
    db.ex("INSERT INTO cms_accounts(username,password_hash,role,active,created_at) VALUES('bientap01','x','CONTENT',1,?)", (db.now(),))
    adm_id = db.q("SELECT id FROM cms_accounts WHERE username='bientap01'", one=True)["id"]
if True:
    r = c.get(f"/api/admin/xu/account?q={adm_id}", headers=ADMIN).json
    check(r["welcomed"] is False and r["welcome_xu"] == 1000, "Ví khách: tài khoản chưa nhận Xu chào mừng (lượt tặng bù chung bỏ qua tài khoản không phải USER)")
    w1 = c.post(f"/api/admin/xu/welcome/{adm_id}", headers=ADMIN)
    check(w1.status_code == 200 and w1.json["xu"] == 1000, "nút Tặng Xu chào mừng cho từng khách")
    check(c.post(f"/api/admin/xu/welcome/{adm_id}", headers=ADMIN).status_code == 409, "mỗi tài khoản chỉ nhận một lần")

g = open(os.path.join(ROOT, "web", "guest", "index.html"), encoding="utf-8").read()
check("thirstCheck" in g and "/api/xu/gift" in g and "Không sao đâu, Mai vẫn vui" in g and "popup" not in g.split("thirstView")[1][:600],
      "trang Mai: Mai khát nước mời 1 câu trong khung chat (không popup), bỏ qua thì Mai vẫn vui")
check("maiDrink" in g and all(os.path.exists(os.path.join(ROOT, "web", "sb", "media", f)) for f in ("mai-thirst.mp4", "mai-tra-da.mp4", "mai-ca-phe.mp4", "tra-da.webp")),
      "trang Mai: video khát nước + uống trà đá/cà phê (có tiếng), ảnh động ly trà đá")
u = open(os.path.join(ROOT, "web", "user", "user.js"), encoding="utf-8").read()
check("xuView" in u and "/api/xu/redeem" in u, "trang cá nhân: Túi Xu, đổi voucher")
adm = open(os.path.join(ROOT, "frontend", "src", "features", "admin", "controller", "admin.js"), encoding="utf-8").read()
check("/api/admin/xu/welcome/" in adm and "r.matches" in adm, "quản trị: chọn tài khoản khi trùng SĐT/email, nút tặng Xu chào mừng từng khách")
check("PAGES.xu" in adm and "['xu', 'Quản lý tài chính'" in adm and "/api/admin/xu/ledger" in adm, "quản trị (bản React): mục Quản lý tài chính trong menu, có sổ cái")
# khách tự huỷ đơn chưa chuyển tiền
check(c.post(f"/api/xu/topup/{t['code']}/cancel", headers=UC, json={}).status_code == 409, "đơn đã trả thì không huỷ được")
tx_ = [c.post("/api/xu/topup", headers=UC, json={"amount_vnd": 2000, "idem": f"top-c-x{i}"}).json for i in range(3)]
check(c.post("/api/xu/topup", headers=UC, json={"amount_vnd": 2000, "idem": "top-c-x9"}).status_code == 409, "đang có 3 đơn chờ → chưa tạo thêm được")
check(c.post(f"/api/xu/topup/{tx_[0]['code']}/cancel", headers=UA, json={}).status_code == 409 and c.post(f"/api/xu/topup/{tx_[0]['code']}/cancel", json={}).status_code == 401,
      "người khác / chưa đăng nhập không huỷ được đơn của mình")
check(all(c.post(f"/api/xu/topup/{x['code']}/cancel", headers=UC, json={}).json["ok"] for x in tx_) and c.get(f"/api/xu/topup/{tx_[0]['code']}", headers=UC).json["status"] == "CANCELLED",
      "khách tự huỷ đơn đang chờ")
t9 = c.post("/api/xu/topup", headers=UC, json={"amount_vnd": 2000, "idem": "top-c-x9"}).json
check(t9["ok"], "huỷ xong thì tạo được đơn mới")
with app.app_context():
    mua0 = db.q("SELECT xu_mua FROM xu_wallets WHERE account_id=(SELECT account_id FROM xu_topups WHERE code=?)", (t9["code"],), one=True)["xu_mua"]
    check(X.settle_topup(tx_[1]["code"], 2000, "SP-LATE", "test") == "ok" and X.settle_topup(tx_[1]["code"], 2000, "SP-LATE", "test") == "duplicate",
          "khách huỷ rồi vẫn chuyển theo QR đã lưu: tiền về thật thì vẫn cộng Xu, một lần")
    check(db.q("SELECT xu_mua FROM xu_wallets WHERE account_id=(SELECT account_id FROM xu_topups WHERE code=?)", (t9["code"],), one=True)["xu_mua"] == mua0 + 20, "số dư khớp")
check(c.post(f"/api/admin/xu/topups/{t9['code']}/cancel", headers=ADMIN, json={"note": "x"}).json["ok"], "admin vẫn huỷ được")
with app.app_context():
    check(X.settle_topup(t9["code"], 2000, "SP-ADM", "test") == "bad_status", "đơn admin huỷ thì không tự cộng")
# đơn nạp có số tài khoản riêng của SePay (giả lập, không gọi mạng)
import io, urllib.error, urllib.request
sp, sp_down, real_open = [], [False], urllib.request.urlopen
def fake_sepay(rq, timeout=0):
    u = getattr(rq, "full_url", rq)
    if "userapi.sepay.vn" not in u:
        return real_open(rq, timeout=timeout)
    if sp_down[0]:
        raise urllib.error.URLError("down")
    b = json.loads(rq.data) if rq.data else None
    sp.append((rq.get_method(), u, b))
    if u.endswith("/bank-accounts"):
        d = {"data": [{"id": "ba1", "account_number": "8603081688", "bank_short_name": "BIDV"}]}
    elif rq.get_method() == "POST":
        d = {"data": {"id": "o" + b["order_code"], "va_number": f"V5A0008{len(sp):06d}", "amount": b["amount"], "bank_name": "BIDV", "expired_at": "2099-01-01 10:00:00"}}
    else:
        d = {}
    return io.BytesIO(json.dumps(d).encode())
urllib.request.urlopen = fake_sepay
os.environ.update(SEPAY_API_TOKEN="TOK", SEPAY_ACCOUNT_NUMBER="8603081688")
with app.app_context():
    s0 = db.get_setting("xu", {}); v0 = db.get_setting("vnpay_qr", {})
    db.set_setting("vnpay_qr", {**(v0 or {}), "on": False})
    db.set_setting("xu", {**s0, "bank": {"bin": "970418", "bank_name": "BIDV", "account_no": "8603081688", "holder": "SYNERA"}})
new = lambda i: c.post("/api/xu/topup", headers=UC, json={"amount_vnd": 2000, "idem": i}).json
get = lambda k, qs="": c.get(f"/api/xu/topup/{k}{qs}", headers=UC).json
posts = lambda: [x for x in sp if x[0] == "POST"]
v1 = new("top-va-1")
check(v1["auto"] and v1["bank"]["account_no"].startswith("V5A0008") and v1["dl"]["ba"] == v1["bank"]["account_no"] + "@bidv" and posts()[-1][2]["amount"] == 2000
      and posts()[-1][2]["order_code"].startswith(v1["code"]), "đơn nạp có số tài khoản riêng, đúng số tiền; mở app ngân hàng cũng điền số này")
check(get(v1["code"])["bank"] == v1["bank"] and "qr" not in get(v1["code"], "?st=1") and len(posts()) == 1, "mở lại đơn dùng đúng số cũ, không xin số mới")
import partner_payments as pp
code1 = posts()[-1][2]["order_code"]
check(pp.parse_bank_payload({"transferType": "in", "code": "XUX24ABCDEFGH", "transferAmount": 2000, "id": 1}) is None, "mã nạp Xu không bị hiểu thành đơn quảng cáo")
with app.app_context():
    check(X.topup_code_of_va(v1["bank"]["account_no"]) == v1["code"] and X.topup_code_of_va("V5A0008999999") == "" and X.topup_code_of_va("") == "", "tìm đơn theo số tài khoản riêng")
    check(X.TOPUP_CODE_RE.search(code1).group(0) == v1["code"] and X.settle_topup(v1["code"], 2000, "SP-VA1", "test") == "ok", "tiền về theo mã SePay thì cộng Xu")
check(get(v1["code"], "?st=1")["status"] == "PAID", "trang hỏi trạng thái thấy đã cộng")
v2 = new("top-va-2")
c.post(f"/api/xu/topup/{v2['code']}/cancel", headers=UC, json={})
check(sp[-1][0] == "DELETE" and v2["code"] in sp[-1][1], "huỷ đơn thì đóng luôn số tài khoản riêng")
v3 = new("top-va-3")
with app.app_context():
    db.ex("UPDATE xu_topups SET va=? WHERE code=?", (json.dumps({"va": "V5A0008OLD", "exp": "2020-01-01 00:00:00"}), v3["code"]))
check(get(v3["code"])["bank"]["account_no"] not in ("V5A0008OLD", v3["bank"]["account_no"]), "số hết hạn thì mở lại đơn được số mới")
check(c.post(f"/api/admin/xu/topups/{v3['code']}/paid", headers=ADMIN, json={"txn": "FT-VA3", "amount_vnd": 2000}).json["ok"] and sp[-1][0] == "DELETE", "admin xác nhận tay thì đóng số riêng, không trả hai lần")
sp_down[0] = True
v4 = new("top-va-4")
check(v4["ok"] and not v4["auto"] and v4["bank"]["account_no"] == "8603081688", "SePay lỗi: vẫn có QR chuyển khoản thường")
sp_down[0] = False; X._VA_DOWN[0] = 0
with app.app_context():
    db.set_setting("xu", {**s0, "bank": {"bin": "970418", "bank_name": "BIDV", "account_no": "999", "holder": "KHAC"}})
check(get(v4["code"])["bank"]["account_no"] == "999", "tài khoản nhận khác tài khoản SePay: không dùng số riêng")
urllib.request.urlopen = real_open
with app.app_context():
    db.set_setting("xu", s0); db.set_setting("vnpay_qr", v0)
print(f"\n{ok} kiểm tra đạt")
