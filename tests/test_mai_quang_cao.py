"""Mai tư vấn đăng quảng cáo Xanh24 Go! ngay trong ô chat + chỉnh cỡ chữ (server/mai_go_ad.py, web/guest, web/go/app.html)."""
import json, os, re, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import go_logic
import mai_go_ad as G
import sb_mai

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

calls = []
chat = {"text": "{}"}
def fake(body, timeout=25):
    calls.append(body)
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": chat["text"]}]}
sb_mai._claude = fake
sb_mai.chat_on = lambda: True
N = lambda s: " " + sb_mai.norm(s) + " "

# 1) nhận ý muốn đăng quảng cáo (câu Giang bấm bị "chưa có dữ liệu")
for qx in ("Đăng quảng cáo lên màn hình Xanh24 Go!", "Làm sao đưa quảng cáo lên màn hình Xanh24 Go!?", "Mình muốn chạy quảng cáo cho quán",
           "Giá quảng cáo bao nhiêu?", "quảng cáo cho nhà hàng mới", "I want to advertise my shop"):
    check(G.wants_ad(N(qx)), f"nhận ý quảng cáo: {qx}")
for qx in ("Mình chuẩn bị khai trương nhà hàng. Mai tư vấn xem cần làm gì", "Quảng cáo là gì?", "Có nhà thuốc nào gần đây?",
           "Mua giày sneaker trắng"):
    check(not G.wants_ad(N(qx)), f"không nhầm: {qx}")

# 2) đoán mục tiêu từ câu hỏi / câu trước
check(G.goal_of([N("Đăng quảng cáo"), N("Mình chuẩn bị khai trương nhà hàng")]) == "khai_truong", "mục tiêu khai trương lấy từ câu trước")
check(G.goal_of([N("chạy quảng cáo giảm giá 30% cuối tuần")]) == "giam_gia", "mục tiêu giảm giá")
check(G.goal_of([N("quảng cáo tuyển nhân viên phục vụ")]) == "tuyen_dung", "mục tiêu tuyển dụng")
check(G.goal_of([N("đăng quảng cáo")]) is None, "chưa rõ mục tiêu → None")

with app.app_context():
    for i in range(1, 6):
        if not db.q("SELECT 1 FROM devices WHERE code=?", (f"CG-{i:02d}",), one=True):
            db.ex("INSERT INTO devices (code,name,address,active,last_seen) VALUES (?,?,?,1,?)", (f"CG-{i:02d}", f"Trạm {i}", f"{i} Cầu Giấy", db.now()))
    db.ex("UPDATE devices SET last_seen=?, active=1 WHERE code='WEB' OR code LIKE 'CG-%'", (db.now(),))
    NDEV = db.q("SELECT COUNT(*) AS n FROM devices WHERE active=1 AND (code LIKE 'CG-%' OR code='WEB')", one=True)["n"]
    print("  (màn hình mẫu:", NDEV, ")")
    cd = G.card("khai_truong")
    ps = cd["packs"]
    check(len(ps) == 3 and [p["key"] for p in ps] == ["thu", "vang", "tuan"], "3 gói: thử / Mai khuyên / tuần lễ vàng")
    check(ps[0]["pay"] == go_logic.price(1, False, 15, 1, 1)[1] == 99000, "gói thử 99.000đ đúng bảng giá")
    t, f, pr = go_logic.price(3, False, 15, 2, 3)
    check(ps[1]["best"] and ps[1]["promo"] and ps[1]["pay"] == f and ps[1]["total"] == t and f * 2 - t <= 1000, "gói giữa = Mai khuyên, giảm 50% đúng giá máy chủ")
    check(ps[2]["pay"] == go_logic.price(5, False, 30, 3, 7)[1], "gói tuần tính đúng giá")
    check(all(p["url"].startswith("/partner/?") and "from=mai" in p["url"] for p in ps), "nút đặt mở trang đối tác (cùng trang web)")
    check("mau=Kh" in ps[1]["url"] and "n=3" in ps[1]["url"] and "days=3" in ps[1]["url"] and "slots=sang%2Ctoi" in ps[1]["url"],
          "link gói chọn sẵn mẫu Khai trương, 3 màn, 3 ngày, khung sáng + tối")
    check("screen=CG-01" in ps[0]["url"], "chọn sẵn màn công cộng đầu tiên")
    check(cd["screens"][0]["code"] == "WEB" and cd["n_screens"] == NDEV and len(cd["screens"]) == 3, "liệt kê màn: nền tảng web trước + tổng số màn")
    check(cd["label"] == "Khai trương" and "ưu đãi" in cd["tip"], "lời khuyên nội dung theo mục tiêu")

# 3) qua /ask: câu bấm "Đăng quảng cáo…" không còn ra "chưa có dữ liệu", không gọi AI
r = c.post("/api/cms/register", json={"username": "tong", "password": "Khach@2026x", "full_name": "NGUYEN GIANG", "email": "g@example.com",
                                      "phone": "0941000001", "gender": "male", "birth_date": "1990-05-01"}).json
H = {"Authorization": "Bearer " + r["token"]}
st = c.post("/api/public/guest/start", json={}, headers=H).get_json()["token"]
chat["text"] = json.dumps({"kind": "general", "intent": "khai trương nhà hàng",
                           "text": "Chúc mừng anh Giang! Anh nên chọn ngày đẹp, chuẩn bị ưu đãi tuần đầu và báo cho khách quanh khu vực trước 2–3 ngày.",
                           "go_ad": {"goal": "khai_truong"},
                           "choices": [{"emoji": "📺", "label": "Lên kế hoạch quảng cáo", "ask": "Đăng quảng cáo lên màn hình Xanh24 Go!"}]},
                          ensure_ascii=False)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Mình chuẩn bị khai trương nhà hàng. Mai tư vấn xem cần làm gì"}, headers=H).get_json()
check(j.get("go_ad") and j["go_ad"]["goal"] == "khai_truong" and len(j["go_ad"]["packs"]) == 3, "AI nhận chuyện khai trương → kèm thẻ kế hoạch quảng cáo")
sysp = calls[-1]["system"][0]["text"]
check("TƯ VẤN KINH DOANH + XANH24 GO!" in sysp and '"go_ad"' in sysp and "khai_truong" in sysp, "câu lệnh AI có mục tư vấn kinh doanh + go_ad")
n_calls = len(calls)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Đăng quảng cáo lên màn hình Xanh24 Go!"}, headers=H).get_json()
check(len(calls) == n_calls, "câu đăng quảng cáo: Mai tự trả lời, không gọi AI")
check(j["kind"] == "answer" and "chưa có dữ liệu" not in j["text"] and "khai trương" in j["text"], "không còn 'chưa có dữ liệu'; nhớ mục tiêu khai trương")
check("anh Giang" in j["text"] and "anh/chị" not in j["text"].lower(), "gọi đúng tên chủ tài khoản")
check("giảm 50%" in j["text"] and "Đặt quảng cáo ngay" in j["text"], "upsell gói Mai khuyên đang giảm 50%")
check(j["go_ad"]["packs"][1]["best"], "thẻ có gói Mai khuyên")
h = c.get(f"/api/public/guest/{st}", headers=H).get_json()
check(h["msgs"][-1].get("go_ad") and h["msgs"][-2].get("go_ad"), "thẻ được lưu trong lịch sử (mở lại vẫn thấy)")

# AI trả go_ad sai kiểu → bỏ qua, mục tiêu lạ → thẻ chung
check(G.from_ai("x") is None and G.from_ai({"goal": "bay"})["goal"] == "", "go_ad từ AI được làm sạch")

# 4) giao diện /guest: thẻ, mở trong cửa sổ Mai, cỡ chữ
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf8").read()
check("function gacard(" in g and "if (m.go_ad) h.push(" in g and "gacard(m.go_ad, " in g and "go_ad: j.go_ad || null" in g, "/guest vẽ thẻ kế hoạch quảng cáo")
check("🚀 Đặt quảng cáo ngay" in g and "data-gab" in g and "function gaOpen(" in g and "← Về Mai" in g, "đặt ngay mở trang tạo chiến dịch trong cửa sổ Mai")
check(re.search(r"/\^\\/partner\\//", g) is not None, "chỉ mở link /partner/ (không mở link lạ)")
check('id="fz"' in g and 'data-fz="1.3"' in g and "mai_fz" in g and "#log{zoom:var(--fz,1)}" in g, "nút chỉnh cỡ chữ 3 mức, nhớ trên máy")
check("font-size:1.02rem" in g, "chữ mặc định to hơn")
a = open(os.path.join(ROOT, "web/go/app.html"), encoding="utf8").read()
check("MAI_PRE" in a and "maiApply();" in a and 'location.hash=MAI_PRE?"#/studio"' in a, "trang tạo chiến dịch nhận gói Mai chọn sẵn")

print(f"\nOK {ok} checks")
