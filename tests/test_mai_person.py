"""Mai trợ lý riêng: đọc hồ sơ chủ tài khoản MỖI câu (không quên tên), xưng hô theo giới tính, tư vấn mua sắm có thẻ + link tìm nơi bán,
menu nước không cảm ơn khi khách chỉ hỏi menu, thẻ nạp Xu chọn gói + tạo QR ngay trong ô chat."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai
import mai_person as P
import mai_general as MG

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

sent, reply = [], {"text": '{"kind":"general","text":"Chào anh/chị, Mai đây. Anh/chị cần gì cứ hỏi nhé."}'}
def fake(body, timeout=25):
    sent.append(body)
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": reply["text"]}]}
sb_mai._claude = fake
sb_mai.chat_on = lambda: True

r = c.post("/api/cms/register", json={"username": "tong", "password": "Khach@2026x", "full_name": "NGUYEN GIANG", "email": "g@example.com",
                                      "phone": "0941000001", "gender": "male", "birth_date": "1990-05-01"}).json
H = {"Authorization": "Bearer " + r["token"]}
uid = r["user"]["id"]
with app.app_context():
    p = P.profile(uid)
check(p["call"] == "anh Giang" and p["pronoun"] == "anh" and p["age"] >= 30, "hồ sơ: tên gọi 'anh Giang' (tên viết hoa → Giang), tuổi từ ngày sinh")
check(P.personalize("Anh/chị chọn nhé, anh/chị ơi", p) == "Anh Giang chọn nhé, anh ơi", "câu soạn sẵn: lần đầu gọi tên, sau đó 'anh'")
r2 = c.post("/api/cms/register", json={"username": "lan", "password": "Khach@2026x", "full_name": "Trần Thị Lan", "email": "l@example.com",
                                       "phone": "0941000002", "gender": "female"}).json
with app.app_context():
    check(P.profile(r2["user"]["id"])["call"] == "chị Lan", "nữ → 'chị Lan'")
    check(P.profile(None) is None and P.personalize("anh/chị", None) == "anh/chị", "khách chưa đăng nhập: giữ 'anh/chị'")

st = c.post("/api/public/guest/start", json={}, headers=H).get_json()["token"]
for i, qq in enumerate(("Chào Mai", "Hôm nay mình buồn quá", "Kể chuyện vui đi", "Cảm ơn nhé")):
    j = c.post(f"/api/public/guest/{st}/ask", json={"q": qq}, headers=H).get_json()
    dyn = sent[-1]["system"][-1]["text"]
    check("CHỦ TÀI KHOẢN" in dyn and '"anh Giang"' in dyn and "nam" in dyn, f"câu {i + 1}: câu lệnh luôn kèm hồ sơ chủ tài khoản (không quên tên)")
check(j["text"].startswith("Chào anh Giang") and "anh/chị" not in j["text"], "AI lỡ viết 'anh/chị' vẫn được đổi thành 'anh Giang'")
check("A1." in MG.SYSTEM and "C1." in MG.SYSTEM and "B6." in MG.SYSTEM, "câu lệnh Mai chia mục rõ: người dùng, trả lời, mua sắm, việc trang tự làm")

# tư vấn mua sắm
reply["text"] = json.dumps({"kind": "shop", "text": "Anh Giang tham khảo vài gợi ý quà nhé.", "products": [
    {"emoji": "⌚", "name": "Đồng hồ thông minh", "why": "Theo dõi sức khoẻ, hợp người bận rộn", "q": "đồng hồ thông minh nữ"},
    {"emoji": "💐", "name": "Hoa tươi", "why": "Lãng mạn", "q": "hoa sinh nhật giao tận nơi"},
    {"emoji": "x", "name": "Link bậy", "why": "https://spam.example", "q": "x"}]}, ensure_ascii=False)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Gợi ý quà sinh nhật cho vợ"}, headers=H).get_json()
pr = j.get("products") or []
check(len(pr) == 2 and pr[0]["url"].startswith("https://www.google.com/search?") and "tbm=shop" in pr[0]["url"], "tư vấn mua: thẻ sản phẩm + link tìm nơi bán Google (bỏ mục chứa link lạ)")
check(j["k"] == "answer" and "products" in c.get(f"/api/public/guest/{st}", headers=H).get_json()["msgs"][-1], "lưu thẻ sản phẩm vào lịch sử")

# menu nước: hỏi menu thì không cảm ơn; mời thật thì cảm ơn
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Menu nước đâu"}, headers=H).get_json()
check(j.get("drinks") and "cảm ơn" not in j["text"].lower() and "Anh Giang" in j["text"], "“Menu nước đâu” → đưa menu, không cảm ơn, gọi tên")
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Mời Mai cà phê nhé"}, headers=H).get_json()
check(j.get("drinks") and "cảm ơn anh Giang" in j["text"], "“Mời Mai cà phê” → cảm ơn anh Giang + menu")

g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("function pcard(" in g and 'target="_blank"' in g and "products: j.products" in g, "trang Mai: thẻ sản phẩm mở trang bán ở tab mới")
check("data-wpk" in g and "function wTop(" in g and "/api/xu/topup" in g and "qrSvg" in g, "thẻ nạp Xu: bấm chọn gói, Nạp ngay tạo QR trong ô chat")
check("o.busy = true; o.err = \"\"; maiDrink(code)" in g, "mời nước: phát video uống ngay lúc bấm (điện thoại cho phép có tiếng)")
print(f"OK {ok} kiểm tra")
