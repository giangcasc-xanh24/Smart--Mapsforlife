"""Cho máy tìm kiếm (Google, Bing, Cốc Cốc): /robots.txt, /sitemap.xml và các thẻ dùng chung cho trang công khai.

Thêm một trang công khai mới thì khai vào PAGES. Trang có thẻ noindex (như /guest, /partner) không được đưa vào đây.
"""
import html as H

from flask import Blueprint, Response

from db import q
from x24_events import event_url, public_base

seo = Blueprint("seo", __name__)

PAGES = ("/", "/kham-pha", "/events", "/events/phim", "/giai-tri", "/films", "/games", "/tien-ich", "/ban-do", "/lien-he", "/chinh-sach-bao-mat")

# Không chặn /api/public và /cms/*.js: các trang công khai cần chúng để vẽ nội dung, chặn thì Google thấy trang trống.
PRIVATE = ("/admin", "/api/admin/", "/api/auth/", "/console", "/dashboard/", "/download")

SHARE_IMG = "/assets/home/hero-mai-16x9.jpg"


def head(path, title, desc, img=""):
    """Địa chỉ chuẩn + thẻ chia sẻ Facebook/Zalo. Ảnh phải là địa chỉ đầy đủ, nếu không Facebook bỏ qua."""
    img = img or SHARE_IMG
    if img.startswith("/"):
        img = public_base() + img
    url = public_base() + path
    e = H.escape
    return (f'<link rel="canonical" href="{e(url)}">\n<meta property="og:type" content="website"><meta property="og:site_name" content="Xanh24 Go!">'
            f'<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">'
            f'<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(img)}">')


def links(items):
    """Danh sách liên kết có sẵn trong HTML gốc (trang tự vẽ lại bằng JavaScript ngay sau đó)."""
    return "<ul>" + "".join(f'<li><a href="{H.escape(u)}">{H.escape(t)}</a></li>' for u, t in items) + "</ul>"


@seo.route("/robots.txt")
def robots():
    txt = "User-agent: *\n" + "".join(f"Disallow: {p}\n" for p in PRIVATE) + f"\nSitemap: {public_base()}/sitemap.xml\n"
    return Response(txt, mimetype="text/plain", headers={"Cache-Control": "public, max-age=3600"})


def _day(ts):
    from datetime import datetime, timedelta, timezone
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=7))).strftime("%Y-%m-%d")


def entries():
    """[(địa chỉ, ngày sửa hoặc "")]. Chỉ lấy sự kiện chung còn diễn ra; sự kiện riêng của toà nhà không đưa lên Google."""
    import x24_cinema
    import x24_events
    out = [(public_base() + p, "") for p in PAGES]
    evs = x24_events.upcoming("", limit=2000)
    edited = {r["id"]: r["updated_at"] for r in q("SELECT id, updated_at FROM x24_events WHERE status='published'")} if evs else {}
    out += [(event_url(e["id"]), _day(edited[e["id"]]) if edited.get(e["id"]) else "") for e in evs]
    out += [(f"{public_base()}/events/phim/{f['id']}", "") for f in x24_cinema.listing(days=x24_cinema.DAYS)]
    return out


@seo.route("/sitemap.xml")
def sitemap():
    rows = "".join(f"<url><loc>{H.escape(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>\n" for u, d in entries())
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "</urlset>\n"
    return Response(xml, mimetype="application/xml", headers={"Cache-Control": "public, max-age=3600"})
