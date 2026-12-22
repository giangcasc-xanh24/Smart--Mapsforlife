"""Mai mua sắm: hỏi thêm khi thiếu thông tin → tìm, lọc, so sánh nơi bán THẬT (link phải có trong kết quả tìm kiếm, số điện thoại phải
có trong trích dẫn) → câu chốt "chưa mua hộ, đặt tại link/số điện thoại"; ghi nhớ sở thích từ lịch sử; mời quảng cáo Xanh24 Go!."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai
import mai_shop as S
import mai_general as MG

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

sent = []
chat = {"text": "{}"}
SEARCH = {"type": "web_search_tool_result", "tool_use_id": "s1", "content": [
    {"type": "web_search_result", "url": "https://www.thegioididong.com/dong-ho-thong-minh/samsung-galaxy-fit3?utm_source=x", "title": "Galaxy Fit3"},
    {"type": "web_search_result", "url": "https://shopee.vn/Giay-sneaker-trang-nam-i.123.456", "title": "Sneaker trắng"},
    {"type": "web_search_result", "url": "https://bitis.com.vn/products/hunter-street", "title": "Biti's Hunter Street"}]}
CITE = {"type": "text", "text": "", "citations": [{"type": "web_search_result_location", "url": "https://bitis.com.vn/products/hunter-street",
                                                   "title": "Biti's", "cited_text": "Hotline: 1800 6222 · Giá 899.000đ"}]}
shop_out = {"items": [
    {"name": "Biti's Hunter Street trắng", "shop": "Biti's chính hãng", "url": "https://bitis.com.vn/products/hunter-street/", "price_vnd": 899000,
     "rating": "4,8★", "phone": "1800 6222", "pros": ["Êm, nhẹ", "Hàng Việt"], "cons": ["Ít màu"]},
    {"name": "Sneaker trắng basic", "shop": "Shopee", "url": "https://shopee.vn/Giay-sneaker-trang-nam-i.123.456", "price_vnd": 350000,
     "phone": "0912345678", "pros": ["Rẻ"]},
    {"name": "Giày bịa", "shop": "Shop ma", "url": "https://fake-shop.example/giay", "price_vnd": 100000},
    {"name": "Đắt quá", "shop": "TGDĐ", "url": "https://thegioididong.com/dong-ho-thong-minh/samsung-galaxy-fit3", "price_vnd": 5000000}],
    "best": 3, "best_why": "Bền và êm", "compare": "Mai so sánh 3 mẫu cho anh Giang.", "tip": "Nên thử size trước khi mua.",
    "learn": ["đi giày size 42", "đang dùng thuốc huyết áp"]}


def fake(body, timeout=25):
    sent.append(body)
    if body.get("_feature") == "mai_shop":
        return {"model": "fake", "stop_reason": "end_turn", "usage": {"server_tool_use": {"web_search_requests": 2}},
                "content": [{"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "sneaker trắng"}}, SEARCH, CITE,
                            {"type": "text", "text": json.dumps(shop_out, ensure_ascii=False)}]}
    return {"model": "fake", "stop_reason": "end_turn", "content": [{"type": "text", "text": chat["text"]}]}
sb_mai._claude = fake
sb_mai.chat_on = lambda: True

r = c.post("/api/cms/register", json={"username": "tong", "password": "Khach@2026x", "full_name": "NGUYEN GIANG", "email": "g@example.com",
                                      "phone": "0941000001", "gender": "male", "birth_date": "1990-05-01"}).json
H = {"Authorization": "Bearer " + r["token"]}
uid = r["user"]["id"]
st = c.post("/api/public/guest/start", json={}, headers=H).get_json()["token"]

# 1) thiếu thông tin → hỏi lại bằng nút, chưa tìm
chat["text"] = json.dumps({"kind": "shop", "intent": "mua giày", "text": "Anh Giang định mua tầm bao nhiêu ạ?", "shop": {"stage": "ask"},
                           "choices": [{"emoji": "💸", "label": "Dưới 500k", "ask": "Dưới 500 nghìn"}, {"emoji": "💰", "label": "Dưới 1 triệu", "ask": "Dưới 1 triệu"}],
                           "learn": ["đi giày size 42"]}, ensure_ascii=False)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Mua giày sneaker trắng size 42"}, headers=H).get_json()
check(not j.get("shop_job") and len(j.get("choices") or []) == 2 and "learn" not in j, "thiếu ngân sách → Mai hỏi lại kèm nút, chưa tìm")

# 2) đủ thông tin → phiếu tìm có chữ ký
chat["text"] = json.dumps({"kind": "shop", "intent": "mua giày", "text": "Mai tìm và so sánh giúp anh Giang nhé.",
                           "shop": {"stage": "search", "query": "giày sneaker trắng nam size 42", "need": "đi làm, đi chơi", "budget_vnd": [0, 1000000]}},
                          ensure_ascii=False)
j = c.post(f"/api/public/guest/{st}/ask", json={"q": "Dưới 1 triệu"}, headers=H).get_json()
job, mid = j.get("shop_job"), j.get("mid")
check(job and mid and j.get("shop_q") == "giày sneaker trắng nam size 42", "đủ thông tin → phiếu tìm hàng")
check(c.post(f"/api/public/guest/{st}/shop", json={"job": job[:-2] + "xx", "mid": mid}, headers=H).status_code == 400, "phiếu bị sửa → từ chối")
st2 = c.post("/api/public/guest/start", json={}, headers=H).get_json()["token"]
check(c.post(f"/api/public/guest/{st2}/shop", json={"job": job, "mid": mid}, headers=H).status_code == 400, "phiếu của cuộc trò chuyện khác → từ chối")

# 3) tìm, lọc, so sánh (phần mở trang lấy ảnh sẵn được kiểm ở test_mai_shop_anh.py)
os.environ["MAI_SHOP_PREVIEW"] = "0"
j = c.post(f"/api/public/guest/{st}/shop", json={"job": job, "mid": mid}, headers=H).get_json()
sh = j["shop"]; names = [x["name"] for x in sh["items"]]
body = [b for b in sent if b.get("_feature") == "mai_shop"][-1]
check(body["tools"][0]["type"] == "web_search_20260318" and "giày sneaker trắng nam size 42" in body["messages"][0]["content"]
      and "anh Giang" in body["messages"][0]["content"], "tìm trên web với từ khoá, ngân sách, hồ sơ chủ tài khoản")
check("Giày bịa" not in names and len(names) == 3, "bỏ lựa chọn có link không nằm trong kết quả tìm kiếm")
check(sh["items"][0]["url"] == "https://bitis.com.vn/products/hunter-street" and sh["items"][2]["url"].startswith("https://www.thegioididong.com/"),
      "link lấy đúng trang trong kết quả tìm kiếm (không dùng bản AI chép)")
check(sh["items"][0]["phone"] == "1800 6222" and sh["items"][1]["phone"] == "", "số điện thoại chỉ giữ khi có trong trích dẫn")
check(sh["best"] == 0, "món vượt ngân sách không được chọn làm 'Mai khuyên'")
check("Hiện Mai chưa kích hoạt tính năng mua hộ, nên anh Giang vui lòng đặt hàng trực tiếp tại link/số điện thoại" in j["text"]
      and "Biti's Hunter Street" in j["text"], "câu chốt đúng ý: chưa mua hộ, mời đặt tại link/số điện thoại + gọi tên")
check("learn" not in sh, "ghi nhớ không lộ trong kết quả trả về")
msgs = c.get(f"/api/public/guest/{st}", headers=H).get_json()["msgs"]
m = [x for x in msgs if x.get("id") == mid][0]
check(m.get("shop") and "đặt hàng trực tiếp" in m["a"] and m.get("learn") == ["đi giày size 42"], "lưu kết quả vào lịch sử; bỏ ghi nhớ nhạy cảm (thuốc)")
n = len([b for b in sent if b.get("_feature") == "mai_shop"])
j2 = c.post(f"/api/public/guest/{st}/shop", json={"job": job, "mid": mid}, headers=H).get_json()
check(j2["shop"]["items"] and len([b for b in sent if b.get("_feature") == "mai_shop"]) == n, "bấm lại / mở lại trang không tìm lại (không tốn phí)")

# 3b) xem chi tiết sản phẩm ngay trong ô chat (ảnh, video, giá, còn hàng, đánh giá, đặt mua trong khung)
import shop_page as SP
PAGE = """<html><head><title>Biti's Hunter</title><meta property="og:title" content="Giày Biti's Hunter Street trắng">
<meta property="og:image" content="https://cdn.bitis.com.vn/hunter-1.jpg"><meta property="og:site_name" content="Biti's">
<meta property="og:video" content="https://www.youtube.com/watch?v=dQw4w9WgXcQ">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"BreadcrumbList"},{"@type":"Product","name":"Biti's Hunter Street",
"image":["https://cdn.bitis.com.vn/hunter-1.jpg","/img/hunter-2.jpg","http://insecure.example/x.jpg"],"description":"<p>Đế êm, nhẹ, phù hợp đi làm &amp; đi chơi.</p>",
"brand":{"@type":"Brand","name":"Biti's"},"aggregateRating":{"ratingValue":"9","bestRating":"10","reviewCount":"128"},
"offers":{"@type":"Offer","price":"899000","priceCurrency":"VND","availability":"https://schema.org/InStock","url":"https://bitis.com.vn/checkout?p=1"}}]}</script>
</head><body><img src="/logo.png" width="80"></body></html>"""
d = SP.parse(PAGE, "https://bitis.com.vn/products/hunter-street", {})
check(d["images"] == ["https://cdn.bitis.com.vn/hunter-1.jpg", "https://bitis.com.vn/img/hunter-2.jpg"] and d["videos"] == [{"yt": "dQw4w9WgXcQ"}],
      "đọc trang bán: ảnh (chỉ https, bỏ logo), video YouTube")
check(d["price_vnd"] == 899000 and d["in_stock"] is True and d["rating"] == {"value": 4.5, "count": 128} and d["brand"] == "Biti's"
      and d["desc"] == "Đế êm, nhẹ, phù hợp đi làm & đi chơi." and d["buy_url"] == "https://bitis.com.vn/checkout?p=1" and d["frame"],
      "đọc trang bán: giá VNĐ, còn hàng, đánh giá quy về 5 sao, mô tả sạch, link đặt mua, cho nhúng khung")
check(not SP.frameable({"X-Frame-Options": "SAMEORIGIN"}) and not SP.frameable({"Content-Security-Policy": "frame-ancestors 'self'"})
      and SP.frameable({"Content-Security-Policy": "default-src *"}), "trang cấm nhúng khung → mở tab mới")
d2 = SP.parse('<meta property="product:price:amount" content="1.250.000"><meta property="product:price:currency" content="VND"><meta property="og:image" content="https://a.vn/1.jpg">', "https://a.vn/p", {})
check(d2["price_vnd"] == 1250000, "giá từ thẻ product:price (1.250.000)")
check(SP.parse('<meta property="product:price:amount" content="19.99"><meta property="product:price:currency" content="USD">', "https://a.vn/p")["price_vnd"] is None,
      "giá ngoại tệ không hiện")
for bad in ("http://127.0.0.1/x", "http://localhost:5000/", "file:///etc/passwd", "http://169.254.169.254/latest"):
    check("error" in SP.detail(bad), f"chặn đọc địa chỉ nội bộ: {bad}")
seen = []
real_fetch = SP.fetch
def _ff(u, want="html"):
    if want == "json":
        raise SP.FetchError("không phải Shopify")
    seen.append(u)
    return PAGE, {"X-Frame-Options": "DENY"}, u
SP.fetch = _ff
r1 = c.post(f"/api/public/guest/{st}/shop/item", json={"mid": mid, "i": 0}, headers=H).get_json()
check(r1["ok"] and r1["detail"]["price_vnd"] == 899000 and not r1["detail"]["frame"] and seen == ["https://bitis.com.vn/products/hunter-street"],
      "bấm Xem chi tiết → máy chủ đọc đúng link đã lưu, trả ảnh/giá; trang cấm khung thì không nhúng")
c.post(f"/api/public/guest/{st}/shop/item", json={"mid": mid, "i": 0}, headers=H)
check(len(seen) == 1, "xem lại không đọc lại trang (lưu cùng tin nhắn)")
check(c.post(f"/api/public/guest/{st}/shop/item", json={"mid": mid, "i": 9}, headers=H).status_code == 404
      and c.post(f"/api/public/guest/{st}/shop/item", json={"mid": mid, "i": 0, "url": "http://127.0.0.1"}, headers=H).get_json()["detail"]["buy_url"].startswith("https://bitis"),
      "không nhận link tuỳ ý từ trình duyệt")
mm = [x for x in c.get(f"/api/public/guest/{st}", headers=H).get_json()["msgs"] if x.get("id") == mid][0]
check(mm["shop"]["items"][0]["detail"]["images"], "chi tiết lưu vào lịch sử trò chuyện")
SP.fetch = lambda u: (_ for _ in ()).throw(SP.FetchError("Trang trả về lỗi 403"))
r3 = c.post(f"/api/public/guest/{st}/shop/item", json={"mid": mid, "i": 1}, headers=H).get_json()
check(r3["ok"] and r3["detail"]["error"] and r3["detail"]["buy_url"] == "https://shopee.vn/Giay-sneaker-trang-nam-i.123.456", "trang chặn → báo lỗi, vẫn có nút đặt mua")
SP.fetch = real_fetch
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("function sdet(" in g and "data-shpick" in g and "data-shno" in g and "Chưa ưng, tư vấn tiếp" in g and "youtube-nocookie" in g and 'className = "shw"' in g,
      "ô chat: Xem chi tiết → ảnh, video, giá; Chọn mẫu này / Chưa ưng, tư vấn tiếp / Đặt mua trong khung")
check("C4b." in MG.SYSTEM and "chưa kích hoạt tính năng mua hộ" in MG.SYSTEM, "Mai: khách chọn mẫu → chốt; chưa ưng → hỏi lại / tìm tiếp")

# 4) ghi nhớ thói quen → câu lệnh lần sau
with app.app_context():
    pf = S.prefs(uid)
check(pf and "đi giày size 42" in pf["notes"] and pf["shops"][0]["query"] == "giày sneaker trắng nam size 42" and "mua giày" in pf["topics"],
      "sở thích tổng hợp từ lịch sử: điều đã kể, lần tìm mua, chủ đề hay hỏi")
chat["text"] = json.dumps({"kind": "general", "text": "Chào anh Giang."}, ensure_ascii=False)
c.post(f"/api/public/guest/{st2}/ask", json={"q": "Chào Mai"}, headers=H)
dyn = [b for b in sent if b.get("_feature") == "mai_web"][-1]["system"][-1]["text"]
check("THÓI QUEN & SỞ THÍCH" in dyn and "đi giày size 42" in dyn and "Biti's Hunter Street" in dyn, "cuộc trò chuyện mới: Mai nhớ sở thích và lần mua trước")

# 5) không có link hợp lệ → nói thật, không bịa
shop_out["items"] = [{"name": "Bịa", "url": "https://nowhere.example/x", "price_vnd": 1}]
with app.app_context():
    res = S.search({"query": "máy pha cà phê", "need": "", "budget_vnd": None}, None, None)
check(not res["items"] and "chưa thấy nơi bán đáng tin" in res["text"], "không tìm thấy nơi bán thật → nói thẳng, không đưa link bịa")

# 6) câu lệnh: hỏi thêm, Xanh24 Go! trước tiên, ghi nhớ; không còn link Google
check("C2." in MG.SYSTEM and "F. TƯ VẤN KINH DOANH + XANH24 GO!" in MG.SYSTEM and "G. GHI NHỚ" in MG.SYSTEM and not hasattr(MG, "_buy_url"), "câu lệnh Mai: hỏi thêm, mời Xanh24 Go!, ghi nhớ")
check(S.spec({"stage": "search", "query": "x"}) is None and S.spec({"stage": "ask"}) is None
      and S.spec({"stage": "search", "query": "tai nghe", "budget_vnd": [500000, 100]}) == {"query": "tai nghe", "need": "", "budget_vnd": None},
      "phiếu tìm làm sạch: từ khoá quá ngắn / ngân sách sai bị bỏ")
check(S.learn(["thích màu trắng", "lương 30 triệu", "https://x.y", "thích màu trắng"]) == ["thích màu trắng"], "ghi nhớ: bỏ tiền bạc riêng, link, trùng")
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("function shopRun(" in g and "j.shop_job" in g and "Mai khuyên" in g and 'href="tel:' in g and "Mai chưa mua hộ" in g,
      "trang Mai: thẻ đang tìm → bảng so sánh, nút Đặt tại nơi bán, Gọi")
check("user_location" not in json.dumps(body["tools"]), "không gửi vị trí VN (công cụ tìm kiếm báo lỗi 400 'Country code VN is not supported')")

# 7) model không nhận công cụ tìm kiếm bản mới → tự dùng bản cơ bản
calls = []
def fake2(body, timeout=25):
    calls.append(body["tools"][0]["type"])
    if body["tools"][0]["type"] == "web_search_20260318":
        raise sb_mai.AIError("Dịch vụ AI lỗi 400: tools.0.web_search_20260318: not supported")
    return fake(body, timeout)
sb_mai._claude = fake2
shop_out["items"] = [{"name": "Biti's Hunter Street", "shop": "Biti's", "url": "https://bitis.com.vn/products/hunter-street", "price_vnd": 899000}]
with app.app_context():
    res = S.search({"query": "giày thể thao trắng", "need": "", "budget_vnd": None}, None, None)
check(calls == ["web_search_20260318", "web_search_20250305"] and res["items"], "công cụ bản mới bị từ chối → thử lại bằng bản cơ bản")
# lần tìm đầu trống (công cụ báo lỗi) → tự tìm lại một lần bằng công cụ cơ bản
runs = []
def fake3(body, timeout=25):
    runs.append(body)
    if len(runs) == 1 or fake3.dead:
        return {"model": "fake", "stop_reason": "end_turn", "content": [
            {"type": "web_search_tool_result", "tool_use_id": "s1", "content": {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"}},
            {"type": "text", "text": '{"items": [], "compare": "Lượt tìm kiếm đã hết"}'}]}
    return fake(body, timeout)
fake3.dead = False
sb_mai._claude = fake3
with app.app_context():
    res = S.search({"query": "mũ nam lông giữ ấm che tai", "need": "", "budget_vnd": [0, 1000000]}, None, None)
check(len(runs) == 2 and res["items"] and [b["tools"][0]["type"] for b in runs] == ["web_search_20260318", "web_search_20250305"]
      and "từ khoá NGẮN" in runs[1]["messages"][0]["content"], "lần đầu trống → tìm lại bằng từ khoá ngắn, khách vẫn có hàng để chọn")
runs.clear(); fake3.dead = True
with app.app_context():
    res = S.search({"query": "món không có thật", "need": "", "budget_vnd": None}, None, None)
check(len(runs) == 2 and not res["items"] and "chưa thấy nơi bán" in res["text"], "hai lần đều trống → nói thật, không tìm mãi")
sb_mai._claude = fake
check(".wl .wqr svg{width:120px;height:120px;display:block;stroke:none}" in g and "function wDownload(" in g and "data-wdl" in g,
      "mã QR trong ô chat không bị nét viền làm đặc; có nút Tải ảnh QR")
u = open(os.path.join(ROOT, "web/user/user.js"), encoding="utf-8").read()
check("function qrDownload(" in u and "xu-topup-dl" in u, "trang Túi Xu: có nút Tải ảnh QR")
print(f"OK {ok} kiểm tra")
