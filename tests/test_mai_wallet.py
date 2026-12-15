"""Mai trợ lý tài chính (server/mai_wallet.py): đọc Túi Xu của CHÍNH khách đăng nhập, hướng dẫn từng bước, tư vấn gói nạp / khuyến mại /
chính sách thưởng lấy từ cài đặt admin; khuyến mại nạp Xu cộng Xu thưởng khi tiền về và đối soát vẫn khớp."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_actions as A
import mai_wallet as W
import tui_xu as X

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

N = A._norm
for t, k in (("Ví của mình còn bao nhiêu xu", "balance"), ("Mình còn mấy xu?", "balance"), ("kiểm tra số dư", "balance"), ("túi xu của tôi", "balance"),
             ("Lịch sử xu của mình", "history"), ("đã tiêu bao nhiêu xu", "history"), ("nạp xu thế nào", "topup"), ("Mình muốn nạp thêm Xu", "topup"),
             ("có khuyến mại nạp không", "topup"), ("đổi voucher thế nào", "voucher"), ("làm sao để kiếm thêm xu", "earn"), ("Xu Go là gì", "earn"),
             ("chính sách thưởng xu", "earn")):
    check(W.intent(N(t)) == k, f"“{t}” → {k}")
for t in ("Tối nay xem phim gì?", "quán cà phê gần đây", "Cuối tuần có sự kiện gì", "Tặng cốc trà đá nhé"):
    check(W.intent(N(t)) is None or A.wants_drink(N(t)), f"không phải câu ví: “{t}”")

ADMIN = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
r = c.post("/api/cms/register", json={"username": "vi01", "password": "Khach@2026x", "email": "vi01@example.com", "phone": "0912345001"}).json
H = {"Authorization": "Bearer " + r["token"]}
uid = r["user"]["id"]
r2 = c.post("/api/cms/register", json={"username": "vi02", "password": "Khach@2026x", "email": "vi02@example.com", "phone": "0912345002"}).json
H2 = {"Authorization": "Bearer " + r2["token"]}
c.post("/api/admin/xu/adjust", headers=ADMIN, json={"account_id": uid, "bucket": "mua", "amount": 200, "reason": "Nạp thử tại quầy kiểm tra"})

# chưa đăng nhập: không lộ ví ai, mời đăng nhập
st = c.post("/api/public/guest/start", json={}).get_json()
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Ví của mình còn bao nhiêu xu"}).get_json()
check(j["kind"] == "wallet" and j["wallet"]["view"] == "login" and "bal" not in j["wallet"], "chưa đăng nhập: thẻ mời đăng nhập, không có số dư")

# đăng nhập: đọc đúng ví của chính mình
st = c.post("/api/public/guest/start", json={}, headers=H).get_json()
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Ví của mình còn bao nhiêu xu"}, headers=H).get_json()
w = j["wallet"]
check(w["bal"] == {"qua": 1000, "thuong": 0, "mua": 200} and w["total"] == 1200, "đọc số dư 3 loại Xu của chính khách")
check("1.200 Xu" in j["text"] and "không xem được" not in j["text"] and "đính chính" not in j["text"], "câu Mai nói đúng số, không nói không xem được")
check([x["label"] for x in w["recent"]][:2] == ["Xanh24 điều chỉnh", "Quà chào mừng"], "giao dịch gần đây mới nhất trước")
check(j["choices"] and len(j["choices"]) >= 2, "kèm nút chọn tiếp (mời Mai, nhận thêm Xu, lịch sử)")
st2 = c.post("/api/public/guest/start", json={}, headers=H2).get_json()
j2 = c.post(f"/api/public/guest/{st2['token']}/ask", json={"q": "Ví của mình còn bao nhiêu xu"}, headers=H2).get_json()
check(j2["wallet"]["bal"]["mua"] == 0, "khách khác chỉ thấy ví của họ")
check(c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Ví của mình còn bao nhiêu xu"}, headers=H2).status_code == 403,
      "không hỏi được trong cuộc trò chuyện của người khác")
chat = c.get(f"/api/public/guest/{st['token']}", headers=H).get_json()
check(chat["msgs"][-1].get("wallet", {}).get("bal"), "thẻ ví lưu vào lịch sử trò chuyện của chủ tài khoản")

j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Lịch sử xu của mình"}, headers=H).get_json()
check(j["wallet"]["view"] == "history" and len(j["wallet"]["recent"]) == 2, "lịch sử Xu")

# chưa mở nạp → Mai không mời nạp, chỉ cách nhận Xu thưởng
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "nạp xu thế nào"}, headers=H).get_json()
check(j["wallet"]["view"] == "earn" and "chưa mở nạp" in j["text"] and j["wallet"]["earn"], "chưa mở nạp: báo chưa mở + cách nhận Xu thưởng")

# admin mở nạp + khuyến mại 20% cho đơn từ 50.000đ
cfg = {"bank": {"bank_name": "BIDV", "account_no": "1234567890", "holder": "CONG TY TEST"}, "topup_on": True, "vnd_per_xu": 100,
       "packs": [20000, 50000, 100000], "promo": {"on": True, "title": "Mừng ra mắt", "bonus_pct": 20, "min_vnd": 50000, "until": "2099-12-31"}}
check(c.put("/api/admin/xu/config", headers=ADMIN, json=cfg).status_code == 200, "admin lưu khuyến mại nạp Xu")
check(c.put("/api/admin/xu/config", headers=ADMIN, json={"promo": {"on": True, "bonus_pct": 10, "until": "31/12"}}).status_code == 400, "hạn sai định dạng → từ chối")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "Mình muốn nạp thêm Xu"}, headers=H).get_json()
w = j["wallet"]
check(w["view"] == "topup" and len(w["steps"]) == 4 and [p["bonus"] for p in w["packs"]] == [0, 100, 200], "4 bước nạp + gói nạp kèm Xu thưởng khuyến mại")
check("Mừng ra mắt" in j["text"] and "20%" in j["text"] and w.get("suggest") == 100000, "Mai nêu khuyến mại từ cài đặt + gợi ý gói hợp nhu cầu")
check(j["links"][0]["url"] == "/dashboard/user#xu", "nút Nạp Xu ngay mở Túi Xu")

# khuyến mại thật sự được cộng khi tiền về, đối soát khớp
with app.app_context():
    db.ex("UPDATE cms_accounts SET birth_date='1990-01-01' WHERE id=?", (uid,))
t = c.post("/api/xu/topup", headers=H, json={"amount_vnd": 50000, "idem": "k-promo-1"}).get_json()
check(t.get("bonus_xu") == 100, "tạo đơn nạp 50.000đ: chốt 100 Xu thưởng khuyến mại")
c.put("/api/admin/xu/config", headers=ADMIN, json={"promo": {"on": False}})
check(c.post(f"/api/admin/xu/topups/{t['code']}/paid", headers=ADMIN, json={"txn": "FT-TEST-1", "amount_vnd": 50000}).status_code == 200, "kế toán xác nhận đã nhận tiền")
me = c.get("/api/xu/me", headers=H).get_json()
check(me["xu_mua"] == 700 and me["xu_thuong"] == 100, "tiền về: +500 Xu mua + 100 Xu thưởng (dù khuyến mại vừa tắt)")
rc = c.post("/api/admin/xu/recon", headers=ADMIN).get_json()
check(rc["recon"]["new_alerts"] == 0, "đối soát: đơn có Xu thưởng khuyến mại vẫn khớp")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "có khuyến mại nạp không"}, headers=H).get_json()
check("khuyến mại" not in j["text"].lower() or "Mừng ra mắt" not in j["text"], "tắt khuyến mại → Mai không còn nêu")

j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "đổi voucher thế nào"}, headers=H).get_json()
check(j["wallet"]["view"] == "voucher" and len(j["wallet"]["steps"]) == 4, "đổi voucher: 4 bước")
j = c.post(f"/api/public/guest/{st['token']}/ask", json={"q": "chính sách thưởng xu"}, headers=H).get_json()
check(len(j["wallet"]["types"]) == 3 and j["wallet"]["earn"][0]["xu"] > 0, "chính sách: 3 loại Xu + các cách nhận Xu thưởng (số từ cài đặt)")

import mai_general as MG
check("5c." in MG.SYSTEM if hasattr(MG, "SYSTEM") else "5c." in open(os.path.join(ROOT, "server/mai_general.py"), encoding="utf-8").read(),
      "AI không 'đính chính' câu trả lời cũ, không nói không xem được ví")
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("function wcard(" in g and "wallet: j.wallet" in g and "data-wlogin" in g, "trang Mai: vẽ thẻ Túi Xu")
print(f"OK {ok} kiểm tra")
