"""Mai mua sắm — xem chi tiết sản phẩm ngay trong ô chat (khách không phải rời Mai sang web người bán).

Khi khách bấm "Xem chi tiết" một lựa chọn Mai vừa so sánh, máy chủ đọc trang sản phẩm công khai đó (chỉ URL Mai đã lấy từ kết quả tìm
kiếm và lưu trong cuộc trò chuyện, không nhận URL tuỳ ý từ trình duyệt) và rút: ảnh, video, giá, tình trạng còn hàng, đánh giá, mô tả
ngắn, link đặt mua. Nguồn: thẻ Open Graph / product:*, JSON-LD schema.org Product, thẻ <video>/<iframe> YouTube.
Đồng thời kiểm tra trang có cho nhúng không (X-Frame-Options / CSP frame-ancestors) để mở trang đặt hàng trong khung ngay
trong cửa sổ Mai ("app trong app"); trang cấm nhúng thì mở tab mới.
Chặn đọc địa chỉ nội bộ (SSRF): chỉ http/https cổng 80/443, mọi IP phân giải phải là IP công khai, tự theo chuyển hướng tối đa 5 lần.
"""
import html as _html
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

MAXB = 1_500_000
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
MAX_IMG = 8
MAX_MODELS = 12
PRICE_RE = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d{4,9})\s*(?:đ|₫|vnđ|vnd|d\b)", re.I)


class FetchError(Exception):
    pass


def _check_host(host, port):
    if port not in (80, 443):
        raise FetchError("Chỉ đọc được link http/https thông thường")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise FetchError("Không tìm thấy trang")
    for ai in infos:
        if not ipaddress.ip_address(ai[4][0].split("%")[0]).is_global:
            raise FetchError("Link này không được phép đọc")


class _NoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url, want="html"):
    """→ (html, headers, url cuối). Tự theo chuyển hướng, kiểm tra từng chặng. want="json" để đọc API JSON công khai."""
    op = urllib.request.build_opener(_NoRedir)
    for _ in range(6):
        pu = urllib.parse.urlparse(url)
        if pu.scheme not in ("http", "https") or not pu.hostname:
            raise FetchError("Link không hợp lệ")
        _check_host(pu.hostname, pu.port or (443 if pu.scheme == "https" else 80))
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.6",
                                                   "Accept": "application/json" if want == "json" else "text/html,*/*;q=0.5"})
        try:
            r = op.open(req, timeout=8)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                continue
            raise FetchError("Trang trả về lỗi %s" % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise FetchError("Không mở được trang (%s)" % type(e).__name__)
        data = r.read(MAXB)
        ct = r.headers.get("Content-Type", "")
        if want == "json":
            if "json" not in ct.lower() and not data.lstrip()[:1] in (b"{", b"["):
                raise FetchError("Không phải dữ liệu JSON")
        elif "html" not in ct.lower() and not data.lstrip()[:20].lower().startswith((b"<!doctype", b"<html")):
            raise FetchError("Không phải trang web")
        m = re.search(r"charset=([\w-]+)", ct, re.I)
        try:
            text = data.decode(m.group(1) if m else "utf-8", "replace")
        except LookupError:
            text = data.decode("utf-8", "replace")
        return text, r.headers, r.geturl()
    raise FetchError("Link chuyển hướng quá nhiều lần")


class _P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.metas, self.title, self.ld = {}, [], "", []
        self.videos, self.iframes, self.imgs = [], [], []
        self.cards, self._a = [], []  # ô sản phẩm trong trang danh mục: <a href> có ảnh + tên + giá
        self._t = self._ld = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            k = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if k and a.get("content"):
                self.metas.append((k, a["content"]))
                self.meta.setdefault(k, a["content"])
        elif tag == "title":
            self._t = True
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._ld = True
            self.ld.append("")
        elif tag in ("video", "source") and a.get("src"):
            self.videos.append(a["src"])
        elif tag == "iframe" and a.get("src"):
            self.iframes.append(a["src"])
        elif tag == "img" and len(self.imgs) < 60:
            src = a.get("data-src") or a.get("data-original") or a.get("data-lazy-src") or a.get("src") or ""
            if src and not src.startswith("data:"):
                self.imgs.append((src, a.get("alt", ""), a.get("width", ""), a.get("class", "")))
        if tag == "img" and self._a:
            src = a.get("data-src") or a.get("data-original") or a.get("data-lazy-src") or a.get("src") or ""
            cur = self._a[-1]
            if src and not src.startswith("data:") and not cur["img"]:
                cur["img"], cur["alt"] = src, a.get("alt", "")
        if tag == "a" and len(self.cards) < 200:
            self._a.append({"href": a.get("href", ""), "img": "", "alt": "", "text": "", "title": a.get("title", "")})

    def handle_endtag(self, tag):
        if tag == "a" and self._a:
            c = self._a.pop()
            if c["img"] and c["href"]:
                self.cards.append(c)
            if self._a:  # chữ của thẻ con thuộc cả thẻ cha
                self._a[-1]["text"] += " " + c["text"]
        if tag == "title":
            self._t = False
        elif tag == "script":
            self._ld = False

    def handle_data(self, d):
        if self._a and len(self._a[-1]["text"]) < 400 and not self._ld:
            self._a[-1]["text"] += d
        if self._t and len(self.title) < 300:
            self.title += d
        if self._ld and self.ld and len(self.ld[-1]) < 400_000:
            self.ld[-1] += d


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _is_type(o, name):
    t = o.get("@type")
    return name in (t if isinstance(t, list) else [t])


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    s = re.sub(r"[^\d.,]", "", s)
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):  # 1.250.000 / 1,250,000
        s = re.sub(r"[.,]", "", s)
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _abs(base, u):
    u = _html.unescape(str(u or "")).strip()
    if not u or u.startswith(("data:", "javascript:")):
        return ""
    u = urllib.parse.urljoin(base, u)
    return u if u.startswith("https://") else ""  # trang của khách chạy https: chỉ nhận ảnh/video https


def _txt(s, n):
    s = re.sub(r"<[^>]+>", " ", _html.unescape(str(s or "")))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "…"


def _yt(u):
    m = re.search(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/)([\w-]{11})", u or "")
    return m.group(1) if m else ""


def frameable(headers):
    """Trang có cho nhúng vào khung (iframe) trên trang khác không."""
    if (headers.get("X-Frame-Options") or "").strip():
        return False
    csp = headers.get("Content-Security-Policy") or ""
    m = re.search(r"frame-ancestors([^;]*)", csp, re.I)
    if m:
        v = m.group(1).strip()
        return v == "*" or "https:" in v.split()
    return True


def parse(text, base, headers=None):
    p = _P()
    try:
        p.feed(text)
    except Exception:
        pass
    meta = p.meta
    prod, offer, rating = None, None, None
    prods = []
    for blob in p.ld:
        try:
            o = json.loads(blob.strip().rstrip(";"))
        except ValueError:
            continue
        for d in _walk(o):
            if _is_type(d, "Product"):
                prods.append(d)
                if not prod:
                    prod = d
    models = _models_ld(prods, base) if len(prods) > 1 else []
    if len(models) < 2:
        models = _models_cards(p.cards, base)
    if len(models) >= 2 and len(prods) > 1:
        prod = None  # trang danh mục: không coi sản phẩm đầu là sản phẩm của trang
    if prod:
        off = prod.get("offers")
        offs = off if isinstance(off, list) else [off] if off else []
        for o in offs:
            if isinstance(o, dict):
                if _is_type(o, "AggregateOffer") and (o.get("lowPrice") or o.get("price")):
                    offer = dict(o, price=o.get("lowPrice") or o.get("price"))
                    break
                if o.get("price") or o.get("priceSpecification"):
                    offer = o
                    break
        ar = prod.get("aggregateRating")
        if isinstance(ar, dict):
            rating = ar
    images = []

    def add_img(u):
        u = _abs(base, u if isinstance(u, str) else (u or {}).get("url") or (u or {}).get("contentUrl") or "")
        if u and u not in images and not re.search(r"(logo|icon|sprite|avatar|placeholder|blank)\b", u, re.I):
            images.append(u)
    if prod:
        im = prod.get("image")
        for u in (im if isinstance(im, list) else [im]):
            add_img(u)
    for k, v in p.metas:
        if k in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "image"):
            add_img(v)
    if len(images) < 3:  # ảnh trong trang (bỏ ảnh nhỏ / icon)
        for src, alt, w, cls in p.imgs:
            if w.isdigit() and int(w) < 200:
                continue
            if re.search(r"product|gallery|main|zoom|slide|item", cls + " " + src, re.I):
                add_img(src)
            if len(images) >= MAX_IMG:
                break
    videos = []
    for u in [meta.get("og:video:secure_url"), meta.get("og:video:url"), meta.get("og:video")] + p.videos + p.iframes:
        if not u:
            continue
        yt = _yt(u)
        if yt:
            v = {"yt": yt}
        else:
            a = _abs(base, u)
            v = {"src": a} if a and re.search(r"\.(mp4|webm|m3u8)(\?|$)", a, re.I) else None
        if v and v not in videos:
            videos.append(v)
    if prod and isinstance(prod.get("video"), (dict, list)):
        for vv in (prod["video"] if isinstance(prod["video"], list) else [prod["video"]]):
            if isinstance(vv, dict):
                u = vv.get("contentUrl") or vv.get("embedUrl") or ""
                v = {"yt": _yt(u)} if _yt(u) else ({"src": _abs(base, u)} if _abs(base, u) else None)
                if v and v not in videos:
                    videos.append(v)
    price = cur = None
    if offer:
        ps = offer.get("priceSpecification")
        ps = ps[0] if isinstance(ps, list) and ps else ps
        ps = ps if isinstance(ps, dict) else {}
        price = _num(offer.get("price") if offer.get("price") is not None else ps.get("price"))
        cur = offer.get("priceCurrency") or ps.get("priceCurrency")
    if price is None:
        price = _num(meta.get("product:price:amount") or meta.get("og:price:amount") or meta.get("price"))
        cur = meta.get("product:price:currency") or meta.get("og:price:currency") or meta.get("pricecurrency")
    if cur and str(cur).upper() not in ("VND", "VNĐ", "đ"):
        price = None  # chỉ hiện giá tiền Việt
    if price is not None and not (1000 <= price <= 2e9):
        price = None
    avail = str((offer or {}).get("availability") or meta.get("product:availability") or meta.get("og:availability") or "")
    stock = None
    if re.search(r"InStock|in stock|instock|còn hàng|LimitedAvailability|PreOrder", avail, re.I):
        stock = True
    elif re.search(r"OutOfStock|out of stock|oos|hết hàng|SoldOut|Discontinued", avail, re.I):
        stock = False
    rv = None
    if rating:
        val, cnt = _num(rating.get("ratingValue")), _num(rating.get("reviewCount") or rating.get("ratingCount"))
        best = _num(rating.get("bestRating")) or 5
        if val and 0 < val <= best:
            rv = {"value": round(val * 5 / best, 1), "count": int(cnt or 0)}
    name = _txt((prod or {}).get("name") or meta.get("og:title") or p.title, 140)
    desc = _txt((prod or {}).get("description") or meta.get("og:description") or meta.get("description"), 320)
    buy = _abs(base, (offer or {}).get("url") or "") or (base if base.startswith("https://") else "")
    brand = (prod or {}).get("brand")
    brand = brand.get("name") if isinstance(brand, dict) else brand
    return {"name": name, "desc": desc, "images": images[:MAX_IMG], "videos": videos[:2], "price_vnd": int(price) if price else None,
            "in_stock": stock, "rating": rv, "brand": _txt(brand, 60) if isinstance(brand, str) else "",
            "buy_url": buy, "frame": bool(headers is not None and frameable(headers) and buy.startswith("https://")),
            "site": _txt(meta.get("og:site_name"), 60), "models": models}


def _site(host):
    """Tên miền chính (bỏ www., giữ 2 nhãn cuối; 3 nhãn với .com.vn / .net.vn …)."""
    h = (host or "").lower().removeprefix("www.")
    parts = h.split(".")
    n = 3 if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "edu", "gov", "co") else 2
    return ".".join(parts[-n:])


def same_site(a, b):
    try:
        return _site(urllib.parse.urlsplit(a).hostname) == _site(urllib.parse.urlsplit(b).hostname)
    except ValueError:
        return False


def _price_vnd(v, cur=None):
    if cur and str(cur).upper() not in ("VND", "VNĐ", "Đ"):
        return None
    n = _num(v)
    return int(n) if n and 1000 <= n <= 2e9 else None


def _models_ld(prods, base):
    out, seen = [], set()
    for d in prods:
        name = _txt(d.get("name"), 90)
        im = d.get("image")
        im = im[0] if isinstance(im, list) and im else im
        img = _abs(base, im if isinstance(im, str) else (im or {}).get("url") if isinstance(im, dict) else "")
        off = d.get("offers")
        off = off[0] if isinstance(off, list) and off else off
        off = off if isinstance(off, dict) else {}
        url = _abs(base, d.get("url") or off.get("url") or "")
        if not (name and img and url) or url in seen or not same_site(url, base):
            continue
        seen.add(url)
        out.append({"name": name, "img": img, "url": url,
                    "price_vnd": _price_vnd(off.get("price") or off.get("lowPrice"), off.get("priceCurrency"))})
        if len(out) >= MAX_MODELS:
            break
    return out


def _models_cards(cards, base):
    """Lưới sản phẩm ở trang danh mục: thẻ <a> dẫn tới trang khác cùng cửa hàng, có ảnh và tên."""
    out, seen = [], {base.split("#")[0].rstrip("/")}
    for c in cards:
        url = _abs(base, c["href"]).split("#")[0]
        img = _abs(base, c["img"])
        if not url or not img or url.rstrip("/") in seen or not same_site(url, base):
            continue
        path = urllib.parse.urlsplit(url).path
        if path.count("/") < 1 or len(path) < 6 or re.search(r"/(collections?|categor|danh-muc|cart|gio-hang|account|login|blog|tin-tuc|page)(/|$)", path, re.I) \
                and not re.search(r"/products?/", path, re.I):
            continue
        if re.search(r"(logo|icon|sprite|avatar|banner|placeholder)", img, re.I):
            continue
        text = _txt(c["text"], 300)
        name = _txt(c["title"] or c["alt"] or re.sub(PRICE_RE, "", text), 90)
        if len(name) < 6:
            continue
        m = PRICE_RE.search(text)
        seen.add(url.rstrip("/"))
        out.append({"name": name, "img": img, "url": url, "price_vnd": _price_vnd(m.group(1)) if m else None})
        if len(out) >= MAX_MODELS:
            break
    return out if len(out) >= 2 else []


def _shopify(url):
    """Cửa hàng Shopify / Haravan (rất nhiều shop Việt): /collections/<x>/products.json và /products/<x>.js trả ảnh, giá thật."""
    path = urllib.parse.urlsplit(url).path.rstrip("/")
    base = urllib.parse.urlsplit(url)._replace(query="", fragment="")
    try:
        if re.search(r"/collections/[^/]+$", path):
            txt, _, final = fetch(base._replace(path=path + "/products.json").geturl() + "?limit=12", want="json")
            out = []
            for pr in (json.loads(txt).get("products") or [])[:MAX_MODELS]:
                ims = [i.get("src") for i in pr.get("images") or [] if isinstance(i, dict)]
                v = (pr.get("variants") or [{}])[0]
                img = _abs(final, ims[0] if ims else "")
                if img and pr.get("handle"):
                    out.append({"name": _txt(pr.get("title"), 90), "img": img, "url": base._replace(path="/products/" + pr["handle"]).geturl(),
                                "price_vnd": _price_vnd(v.get("price"))})
            return {"models": out} if len(out) >= 2 else {}
        m = re.search(r"/products/[^/]+$", path)
        if m:
            txt, _, final = fetch(base._replace(path=path + ".js").geturl(), want="json")
            pr = json.loads(txt)
            ims = [_abs(final, u if isinstance(u, str) else (u or {}).get("src")) for u in pr.get("images") or []]
            pr_v = pr.get("price")
            price = int(pr_v / 100) if isinstance(pr_v, int) and pr_v > 100000 else _price_vnd(pr_v)
            return {"images": [u for u in ims if u][:MAX_IMG], "price_vnd": price if price and 1000 <= price <= 2e9 else None}
    except (FetchError, ValueError, AttributeError, TypeError):
        return {}
    return {}


def detail(url):
    """Đọc trang sản phẩm → chi tiết (hoặc {"error": ...} khi trang chặn / lỗi)."""
    try:
        text, headers, final = fetch(url)
    except FetchError as e:
        return {"error": str(e), "buy_url": url, "images": [], "models": []}
    # trang bán đẩy Mai sang chỗ khác (trang tuyển dụng, trang chủ, đăng nhập, trang của nước khác…): không lấy nội dung đó,
    # nút Đặt mua vẫn mở đúng trang sản phẩm gốc
    op, fp = urllib.parse.urlsplit(url).path.rstrip("/"), urllib.parse.urlsplit(final).path.rstrip("/")
    if not same_site(final, url) or (op and not fp) or re.search(r"/(careers?|login|signin|dang-nhap|404|not-found)(/|$|\?)", final, re.I):
        return {"error": "Trang bán chặn xem trước, anh/chị bấm Đặt mua để mở trang gốc.", "buy_url": url, "images": [], "models": [],
                "frame": False}
    d = parse(text, final, headers)
    if not same_site(d.get("buy_url") or "", url):
        d["buy_url"] = url
    if len(d["images"]) < 2 or len(d["models"]) < 2:
        extra = _shopify(final)
        for u in extra.get("images") or []:
            if u not in d["images"] and len(d["images"]) < MAX_IMG:
                d["images"].append(u)
        if not d["price_vnd"] and extra.get("price_vnd"):
            d["price_vnd"] = extra["price_vnd"]
        if len(d["models"]) < 2 and extra.get("models"):
            d["models"] = extra["models"]
    if not d["images"] and d["models"]:  # trang danh mục: ảnh đại diện là ảnh các mẫu
        d["images"] = [m["img"] for m in d["models"][:MAX_IMG]]
    if not d["images"] and not d["price_vnd"] and not d["desc"]:
        d["error"] = "Trang bán không cho Mai xem trước nội dung"
    return d
