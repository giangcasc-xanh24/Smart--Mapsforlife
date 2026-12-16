"""Mai mua sắm: mỗi lựa chọn có ảnh thật, video, nhiều mẫu; link Đặt mua mở đúng trang sản phẩm (server/shop_page.py, mai_shop.enrich)."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
import shop_page as SP
import mai_shop as S

ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

PROD = """<meta property="og:title" content="Ví dài Marrie"><meta property="og:image" content="https://cdn.kat.vn/m1.jpg">
<script type="application/ld+json">{"@type":"Product","name":"Ví dài Marrie","image":["https://cdn.kat.vn/m1.jpg","https://cdn.kat.vn/m2.jpg"],
"offers":{"price":"850000","priceCurrency":"VND","url":"https://kat.vn/vi-dai-marrie.html"}}</script>"""
CATE = """<title>Ví nữ</title><a href="/logo"><img src="https://cdn.kat.vn/logo.png" alt="KAT logo"></a>
<div class="grid"><a href="/vi-dai-marrie.html" title="Ví dài Marrie màu mận"><img data-src="https://cdn.kat.vn/a1.jpg"></a><span>850.000đ</span>
<a href="/vi-ngan-lily.html"><img src="https://cdn.kat.vn/a2.jpg" alt="Ví ngắn Lily da bò thật"><p>Ví ngắn Lily</p><b>1.190.000 ₫</b></a>
<a href="/vi-cam-tay-rose.html"><img src="https://cdn.kat.vn/a3.jpg" alt="Ví cầm tay Rose"><b>990.000đ</b></a>
<a href="/blog/cach-chon-vi"><img src="https://cdn.kat.vn/b.jpg" alt="Cách chọn ví đẹp"></a>
<a href="https://shopee.vn/x"><img src="https://cdn.kat.vn/c.jpg" alt="Sản phẩm sàn khác"></a></div>"""
SHOPIFY = json.dumps({"products": [
    {"title": "Túi da bò Ella", "handle": "tui-ella", "images": [{"src": "https://cdn.shopify.com/e1.jpg"}], "variants": [{"price": "1450000"}]},
    {"title": "Túi da Mia", "handle": "tui-mia", "images": [{"src": "//cdn.shopify.com/m1.jpg"}], "variants": [{"price": "1290000.00"}]}]})
calls = []


def fake(u, want="html"):
    calls.append((u, want))
    if "zalora.vn" in u:  # trang bán đẩy máy chủ sang trang tuyển dụng (lỗi Giang gặp)
        return "<title>ZALORA SEA - Careers Page</title><meta property='og:image' content='https://careers.zalora.com/x.jpg'>", {}, \
            "https://careers.zalora.com/careers?locations[0]=Viet+Nam/tui-xach.html"
    if "hangdathat.com" in u:
        if want == "json":
            return SHOPIFY, {}, u
        return "<title>Túi xách da nữ</title>", {}, u
    if want == "json":
        raise SP.FetchError("không có")
    if "kat.vn/vi-nu" in u:
        return CATE, {}, u
    if "kat.vn" in u:
        return PROD, {"X-Frame-Options": "DENY"}, u
    raise SP.FetchError("Trang trả về lỗi 403")
SP.fetch = fake

# 1) trang bán chuyển hướng sang chỗ khác → không lấy nội dung đó, Đặt mua vẫn mở trang gốc
d = SP.detail("https://www.zalora.vn/tui-xach-nu-sieu-hot-chat-da-nsh13447889021.html")
check(d["buy_url"] == "https://www.zalora.vn/tui-xach-nu-sieu-hot-chat-da-nsh13447889021.html" and not d["images"] and "ZALORA" not in json.dumps(d),
      "bị chuyển sang trang tuyển dụng → bỏ, link mua giữ đúng trang sản phẩm")
check(SP.same_site("https://shop.abc.com.vn/x", "https://abc.com.vn/") and not SP.same_site("https://careers.zalora.com", "https://www.zalora.vn"),
      "so khớp đúng cửa hàng (tên miền chính)")

# 2) trang danh mục → nhiều mẫu có ảnh, tên, giá, link riêng từng mẫu
d = SP.detail("https://kat.vn/vi-nu")
ms = d["models"]
check([m["url"] for m in ms] == ["https://kat.vn/vi-dai-marrie.html", "https://kat.vn/vi-ngan-lily.html", "https://kat.vn/vi-cam-tay-rose.html"],
      "trang danh mục: lấy 3 mẫu, bỏ logo, bài viết, link sang sàn khác")
check(ms[1]["name"] == "Ví ngắn Lily da bò thật" and ms[1]["price_vnd"] == 1190000 and ms[2]["price_vnd"] == 990000 and ms[0]["img"] == "https://cdn.kat.vn/a1.jpg",
      "mỗi mẫu có ảnh (kể cả ảnh tải chậm data-src), tên, giá")
check(d["images"][:3] == [m["img"] for m in ms], "ảnh đại diện của trang danh mục = ảnh các mẫu")

# 3) cửa hàng Shopify / Haravan: lấy danh sách mẫu từ products.json
d = SP.detail("https://hangdathat.com/collections/tui-xach-da-nu")
check([m["name"] for m in d["models"]] == ["Túi da bò Ella", "Túi da Mia"] and d["models"][0]["url"] == "https://hangdathat.com/products/tui-ella"
      and d["models"][1]["img"] == "https://cdn.shopify.com/m1.jpg" and d["models"][1]["price_vnd"] == 1290000, "Shopify/Haravan: mẫu, ảnh, giá thật")

# 4) Mai lấy sẵn ảnh cho mọi lựa chọn, món có ảnh lên trước
items = [{"name": "Ví Zalora", "url": "https://www.zalora.vn/tui-xach-nu-sieu-hot-chat-da-nsh13447889021.html", "price_vnd": None},
         {"name": "Ví dài Marrie", "url": "https://kat.vn/vi-dai-marrie.html", "price_vnd": None},
         {"name": "Ví nữ KAT", "url": "https://kat.vn/vi-nu", "price_vnd": None}]
order = S.enrich(items)
check(order == [1, 2, 0], "món có ảnh xếp trước, món không xem được ảnh xuống cuối")
check(items[1]["img"] == "https://cdn.kat.vn/m1.jpg" and items[1]["price_vnd"] == 850000 and items[1]["detail"]["images"] == ["https://cdn.kat.vn/m1.jpg", "https://cdn.kat.vn/m2.jpg"],
      "lấy sẵn ảnh, giá từ trang sản phẩm")
check(items[2]["models"] == 3 and not items[0].get("img") and items[0]["detail"]["buy_url"].startswith("https://www.zalora.vn/"), "đếm mẫu ở trang danh mục; Zalora giữ link gốc")
check(S.enrich([]) == [], "không có lựa chọn thì thôi")

# 5) giao diện /guest
g = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf8").read()
check("data-shmp" in g and "function shModel(" in g and 'class="shm"' in g and "vuốt để xem" in g, "carousel nhiều mẫu, bấm Chọn để Mai tư vấn tiếp")
check("hn(d.buy_url) === hn(x.url) ? d.buy_url : x.url" in g, "Đặt mua chỉ mở trang cùng cửa hàng, không thì mở link gốc")
check('class="thumb"' in g and "👀 Xem ảnh, chi tiết" in g, "ảnh nhỏ ngay trong danh sách")
check("4–6 lựa chọn KHÁC NHAU" in S.SHOP_SYSTEM and "TRANG MỘT SẢN PHẨM CỤ THỂ" in S.SHOP_SYSTEM, "câu lệnh tìm hàng: trang sản phẩm có ảnh, nhiều mẫu")

print(f"\nOK {ok} kiểm tra")
