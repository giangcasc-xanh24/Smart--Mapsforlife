"""Sự kiện chung của Xanh24 (xanh24.com/events): một nguồn dữ liệu cho mọi kiosk.

- Sự kiện chung (building = ''): hiện ở trang xanh24.com/events và trên MỌI kiosk (kiosk công cộng, kiosk toà nhà).
- Sự kiện của toà nhà (building = slug): Ban quản lý (người dùng được S0 giao toà nhà) tự nhập; hiện trên kiosk của toà nhà
  đó (danh sách + màn chờ kèm QR check-in) và trên xanh24.com/events.
- Check-in: khách quét QR trên màn chờ (mở xanh24.com/events/<id>) hoặc bấm Check-in ngay trên kiosk, nhập tên + SĐT.
  BQL xem / tải danh sách check-in trong /admin → Sự kiện.

Phân quyền: S0 quản lý tất cả. S0 giao cho người dùng khác (settings.event_perms = {username: ["*" | slug, ...]}):
"*" = được đăng sự kiện chung; slug = được đăng sự kiện của toà nhà đó.

Bảng x24_events, x24_event_checkins chỉ được tạo khi XANH24_EVENTS=1 (bản SQL: server/migrations_main/0005_x24_events.sql).
Chưa bật: trang /events báo "chưa có sự kiện", kiosk vẫn chạy như cũ.
"""
import csv
import io
import json
import os
import re
import threading
import time

from flask import Blueprint, Response, g, jsonify, request, send_from_directory

from auth import audit, require
from db import connect, ex, get_setting, now, q, set_setting

xev = Blueprint("xev", __name__)
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "events")

SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  summary TEXT DEFAULT '',
  body TEXT DEFAULT '',
  place TEXT DEFAULT '',
  address TEXT DEFAULT '',
  lat REAL, lng REAL,
  building TEXT DEFAULT '',
  image_url TEXT DEFAULT '',
  url TEXT DEFAULT '',
  organizer TEXT DEFAULT '',
  starts_at INTEGER NOT NULL,
  ends_at INTEGER,
  checkin INTEGER DEFAULT 0,
  status TEXT DEFAULT 'published',
  created_by TEXT DEFAULT '',
  created_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS x24_events_t ON x24_events(status, starts_at);
CREATE TABLE IF NOT EXISTS x24_event_checkins(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  company TEXT DEFAULT '',
  screen TEXT DEFAULT '',
  source TEXT DEFAULT 'web',
  code TEXT DEFAULT '',
  created_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_event_checkins_e ON x24_event_checkins(event_id, phone)
"""


def enabled():
    return os.environ.get("XANH24_EVENTS", "").strip() == "1"


def init_events(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Sự kiện xanh24.com/events: đã bật, bảng x24_events sẵn sàng)")
    return True


def public_base():
    return (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) or "https://www.xanh24.com"


def event_url(eid, screen=None):
    return f"{public_base()}/events/{eid}" + (f"?s={screen}" if screen else "")


def _pub(r, full=False):
    d = {k: r[k] for k in ("id", "title", "summary", "place", "address", "lat", "lng", "building", "image_url", "url", "organizer",
                          "starts_at", "ends_at")}
    d["checkin"] = bool(r["checkin"])
    d["link"] = event_url(r["id"])
    if full:
        d["body"] = r["body"] or ""
    return d


def upcoming(building=None, t=None, limit=30, only_building=False):
    """Sự kiện đang / sắp diễn ra. building=None: tất cả; building=slug: sự kiện chung + của toà nhà đó."""
    if not enabled():
        return []
    t = now() if t is None else t
    sql = "SELECT * FROM x24_events WHERE status='published' AND COALESCE(ends_at, starts_at + 7200) > ?"
    args = [t]
    if building is not None:
        sql += " AND building=?" if only_building else " AND building IN ('', ?)"
        args.append(building)
    sql += " ORDER BY starts_at LIMIT ?"
    args.append(int(limit))
    try:
        return _uniq([_pub(r) for r in q(sql, tuple(args))])
    except Exception as e:
        print(f"  (events: không đọc được x24_events: {type(e).__name__})")
        return []


def _uniq(items):
    """Ẩn bản trùng (cùng link nguồn, hoặc cùng ngày + tên/địa điểm gần giống) khi hiển thị, kể cả khi lượt gộp chưa chạy."""
    try:
        from x24_events_auto import same_event
    except Exception:
        same_event = None
    out = []
    for e in items:
        u = (e.get("url") or "").split("?")[0].rstrip("/")
        if any((u and u == (o.get("url") or "").split("?")[0].rstrip("/") and abs((o["starts_at"] or 0) - (e["starts_at"] or 0)) < 86400)
               or (same_event and same_event(o, e)) for o in out):
            continue
        out.append(e)
    return out


def for_kiosk(slug, screen=None):
    """Sự kiện cho gói dữ liệu kiosk toà nhà (server/sb.py): kèm QR check-in cho sự kiện có check-in."""
    out = []
    evs = upcoming(slug, limit=20)
    bodies = {}
    if evs:  # nội dung đầy đủ (rút gọn) cho cửa sổ chi tiết khi khách chạm vào tin trên kiosk
        try:
            bodies = {r["id"]: (r["body"] or "")[:1500] for r in q(f"SELECT id, body FROM x24_events WHERE id IN ({','.join('?' * len(evs))})",
                                                                    tuple(e["id"] for e in evs))}
        except Exception:
            bodies = {}
    for e in evs:
        e = dict(e, source="building" if e["building"] == slug else "xanh24", event_id=e["id"], body=bodies.get(e["id"], ""))
        try:  # QR: mở thẳng trang chi tiết xanh24.com/events/<id>; save=1 → tự lưu tin trên điện thoại khi quét
            import go_qr
            e["qr"] = go_qr.encode(event_url(e["id"], screen) + ("&" if screen else "?") + "save=1")
        except Exception:
            e["qr"] = None
        if e["checkin"]:
            try:
                import go_qr
                e["checkin_qr"] = go_qr.encode(event_url(e["id"], screen))
            except Exception:
                e["checkin_qr"] = None
        out.append(e)
    return out


# ------------------------------------------------------------------ trang công khai + API
LOADING = '<div class="empty">Đang tải…</div>'  # chỗ trống trong web/events/index.html trước khi JavaScript vẽ
FREE_LIMIT = 12  # bằng FREE_LIMIT trong web/events/index.html


def _page():
    r = send_from_directory(WEB, "index.html")
    r.headers["Cache-Control"] = "no-cache"
    return r


def _list_page():
    """Trang danh sách: địa chỉ chuẩn, thẻ chia sẻ và liên kết tới các sự kiện đầu (đúng số khách chưa đăng nhập được xem)."""
    import seo
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        page = f.read()
    desc = "Sự kiện văn hoá, âm nhạc, triển lãm, hội chợ, thể thao sắp diễn ra tại Hà Nội."
    page = page.replace("<!--/SEO-->", "\n" + seo.head("/events", "Sự kiện Hà Nội · Xanh24", desc) + "<!--/SEO-->", 1)
    evs = upcoming("", limit=FREE_LIMIT)  # không gồm sự kiện riêng của toà nhà
    if evs:
        page = page.replace(LOADING, "<h1>Sự kiện Hà Nội</h1>" + seo.links([(f"/events/{e['id']}", e["title"]) for e in evs]), 1)
    return Response(page, mimetype="text/html", headers={"Cache-Control": "no-cache"})


def _seo(e):
    """Thẻ tiêu đề, mô tả, Open Graph và schema.org Event cho trang chi tiết (máy tìm kiếm, chia sẻ Facebook/Zalo)."""
    import html as H
    from datetime import datetime, timedelta, timezone
    vn = timezone(timedelta(hours=7))
    iso = lambda t: datetime.fromtimestamp(t, vn).isoformat() if t else None  # noqa: E731
    desc = (e.get("summary") or (e.get("body") or "")[:200]).strip()
    img = e.get("image_url") or ""
    if img.startswith("/"):
        img = public_base() + img
    url = event_url(e["id"])
    ld = {"@context": "https://schema.org", "@type": "Event", "name": e["title"], "startDate": iso(e["starts_at"]), "url": url,
          "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "eventStatus": "https://schema.org/EventScheduled",
          "description": desc}
    if e.get("ends_at"):
        ld["endDate"] = iso(e["ends_at"])
    if e.get("place") or e.get("address"):
        ld["location"] = {"@type": "Place", "name": e.get("place") or e.get("address"), "address": e.get("address") or "Hà Nội"}
        if e.get("lat") and e.get("lng"):
            ld["location"]["geo"] = {"@type": "GeoCoordinates", "latitude": e["lat"], "longitude": e["lng"]}
    if img:
        ld["image"] = [img]
    if e.get("organizer"):
        ld["organizer"] = {"@type": "Organization", "name": e["organizer"]}
    if e.get("is_free") or e.get("price_min") is not None:
        ld["offers"] = {"@type": "Offer", "price": 0 if e.get("is_free") else e["price_min"], "priceCurrency": "VND",
                        "url": e.get("source_url") or url}
    t = H.escape(f"{e['title']} · Sự kiện Hà Nội · Xanh24")
    d = H.escape(desc[:300])
    out = (f'<title>{t}</title>\n<meta name="description" content="{d}">\n<link rel="canonical" href="{H.escape(url)}">\n'
           f'<meta property="og:type" content="article"><meta property="og:title" content="{H.escape(e["title"])}">'
           f'<meta property="og:description" content="{d}"><meta property="og:url" content="{H.escape(url)}">'
           + (f'<meta property="og:image" content="{H.escape(img)}">' if img else "")
           + '\n<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return out


@xev.route("/events")
@xev.route("/events/")
@xev.route("/events/<int:eid>")
def events_page(eid=None):
    if eid and enabled():
        try:
            r = q("SELECT * FROM x24_events WHERE id=? AND status='published'", (eid,), one=True)
            if r:
                e = _attach([_pub(r, full=True)])[0]
                with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
                    page = f.read()
                page = re.sub(r"<!--SEO-->.*?<!--/SEO-->", lambda m: _seo(e), page, count=1, flags=re.S)
                return Response(page, mimetype="text/html", headers={"Cache-Control": "no-cache"})
            return _page(), 404  # tin đã gỡ: báo đúng mã 404 để Google bỏ khỏi kết quả
        except Exception as ex_:
            print(f"  (events: không dựng được thẻ SEO: {type(ex_).__name__})")
    return _page() if eid else _list_page()


@xev.route("/api/public/x24-events")
def api_list():
    b = request.args.get("b")
    items = upcoming(b if b else None, limit=min(int(request.args.get("limit") or 60), 200))
    items = _attach(items)
    if request.args.get("poi", "").isdigit():  # sự kiện tại một địa điểm du lịch / di tích
        pid = int(request.args["poi"])
        items = [e for e in items if (e.get("poi") or {}).get("id") == pid]
    import hn_wards
    return jsonify(items=items, enabled=enabled(), auto=_auto_on(), areas=hn_wards.UNITS)


@xev.route("/api/public/x24-events/<int:eid>")
def api_one(eid):
    if not enabled():
        return jsonify(error="Chưa có sự kiện"), 404
    r = q("SELECT * FROM x24_events WHERE id=? AND status='published'", (eid,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy sự kiện"), 404
    return jsonify(_attach([_pub(r, full=True)])[0])


@xev.route("/api/public/x24-events/<int:eid>.ics")
def api_ics(eid):
    """Tệp lịch (.ics): thêm sự kiện vào lịch điện thoại (Google Calendar, Lịch iPhone)."""
    from flask import Response
    if not enabled():
        return jsonify(error="Chưa có sự kiện"), 404
    r = q("SELECT * FROM x24_events WHERE id=? AND status='published'", (eid,), one=True)
    if not r:
        return jsonify(error="Không tìm thấy sự kiện"), 404
    ts = lambda t: time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(int(t)))  # noqa: E731
    esc_ = lambda v: str(v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")  # noqa: E731
    loc = ", ".join(x for x in (r["place"], r["address"]) if x)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Xanh24//Events//VI", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
             f"UID:x24-event-{eid}@xanh24.com", f"DTSTAMP:{ts(time.time())}", f"DTSTART:{ts(r['starts_at'])}",
             f"DTEND:{ts(r['ends_at'] or r['starts_at'] + 7200)}", f"SUMMARY:{esc_(r['title'])}", f"LOCATION:{esc_(loc)}",
             f"DESCRIPTION:{esc_((r['summary'] or '') + chr(10) + event_url(eid))}", f"URL:{event_url(eid)}",
             "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", f"DESCRIPTION:{esc_(r['title'])}", "END:VALARM",
             "END:VEVENT", "END:VCALENDAR"]
    return Response("\r\n".join(lines) + "\r\n", mimetype="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="xanh24-su-kien-{eid}.ics"'})


def _attach(items):
    """Nhóm, thẻ, khu vực, giá, nguồn (sự kiện thu thập tự động) — xem x24_events_auto.py."""
    try:
        import x24_events_auto
        return x24_events_auto.attach(items)
    except Exception as e:
        print(f"  (events: không gắn được meta: {type(e).__name__})")
        return items


def _auto_on():
    try:
        import x24_events_auto
        return x24_events_auto.enabled()
    except Exception:
        return False


_rate = {}
_lock = threading.Lock()


def _rate_ok(key, limit=8, per=60):
    t = time.time()
    with _lock:
        arr = [x for x in _rate.get(key, []) if t - x < per]
        if len(arr) >= limit:
            _rate[key] = arr
            return False
        _rate[key] = arr + [t]
        if len(_rate) > 5000:
            _rate.clear()
    return True


def _phone(s):
    p = re.sub(r"[^\d+]", "", str(s or ""))
    if p.startswith("+84"):
        p = "0" + p[3:]
    return p if re.fullmatch(r"0\d{8,10}", p) else ""


@xev.route("/api/public/x24-events/<int:eid>/checkin", methods=["POST"])
def api_checkin(eid):
    if not enabled():
        return jsonify(error="Chưa bật sự kiện"), 404
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    if not _rate_ok(ip):
        return jsonify(error="Bạn thao tác quá nhanh, thử lại sau 1 phút"), 429
    r = q("SELECT * FROM x24_events WHERE id=? AND status='published'", (eid,), one=True)
    if not r or not r["checkin"]:
        return jsonify(error="Sự kiện không nhận check-in"), 404
    if (r["ends_at"] or r["starts_at"] + 7200) < now():
        return jsonify(error="Sự kiện đã kết thúc"), 400
    d = request.get_json(silent=True) or {}
    name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()[:80]
    phone = _phone(d.get("phone"))
    if len(name) < 2:
        return jsonify(error="Nhập họ tên"), 400
    if not phone:
        return jsonify(error="Số điện thoại chưa đúng"), 400
    old = q("SELECT code FROM x24_event_checkins WHERE event_id=? AND phone=?", (eid, phone), one=True)
    if old:
        return jsonify(ok=True, code=old["code"], again=True)
    code = f"CI{eid}-{int(time.time() * 1000) % 100000:05d}"
    ex("INSERT INTO x24_event_checkins(event_id,name,phone,company,screen,source,code,created_at) VALUES(?,?,?,?,?,?,?,?)",
       (eid, name, phone, str(d.get("company") or "")[:120], str(d.get("screen") or "")[:20],
        "kiosk" if d.get("src") == "kiosk" else "web", code, now()))
    xu = 0
    try:  # Túi Xu Go!: người đã đăng nhập check-in sự kiện → Mai tặng Xu thưởng (giới hạn mỗi ngày theo số điện thoại)
        import tui_xu
        if tui_xu.enabled():
            import x24_events_auto
            uid = x24_events_auto.account_id()
            xu = tui_xu.earn_safe(uid, "event_checkin", eid) if uid else 0
    except Exception as e:
        print(f"  (event checkin xu: {type(e).__name__}: {e})")
    return jsonify(ok=True, code=code, xu=xu)


# ------------------------------------------------------------------ quản trị
def scopes_of(user):
    """Toà nhà người dùng được đăng sự kiện: ['*'] = tất cả (S0) hoặc danh sách slug / '*' (sự kiện chung)."""
    if not user:
        return []
    if user["role"] == "S0":
        return ["*", "@all"]
    try:
        allp = get_setting("event_perms", {}) or {}
    except Exception:
        allp = {}
    return [str(x) for x in allp.get(user["username"], []) if x]


def _can(user, building):
    s = scopes_of(user)
    return "@all" in s or (building == "" and "*" in s) or (building and building in s)


def _gate():
    if not scopes_of(g.user):
        return jsonify(error="Bạn chưa được phân quyền quản lý sự kiện"), 403
    if not enabled():
        return jsonify(error="Sự kiện chưa bật trên máy chủ (XANH24_EVENTS=1)", code="disabled"), 503
    return None


def _ts(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    try:
        from datetime import datetime, timedelta, timezone
        s = str(v).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=7)))  # nhập theo giờ Việt Nam
        return int(dt.timestamp())
    except Exception:
        return None


def _clean(d):
    title = str(d.get("title") or "").strip()[:160]
    st = _ts(d.get("starts_at"))
    if len(title) < 3:
        return None, "Nhập tên sự kiện"
    if not st:
        return None, "Nhập thời gian bắt đầu"
    en = _ts(d.get("ends_at"))
    if en and en <= st:
        return None, "Giờ kết thúc phải sau giờ bắt đầu"
    url = str(d.get("url") or "").strip()[:400]
    img = str(d.get("image_url") or "").strip()[:600]
    num = lambda v: float(v) if v not in (None, "") else None  # noqa: E731
    try:
        lat, lng = num(d.get("lat")), num(d.get("lng"))
    except Exception:
        lat = lng = None
    return {"title": title, "summary": str(d.get("summary") or "").strip()[:400], "body": str(d.get("body") or "").strip()[:4000],
            "place": str(d.get("place") or "").strip()[:160], "address": str(d.get("address") or "").strip()[:200],
            "lat": lat, "lng": lng, "building": str(d.get("building") or "").strip()[:40],
            "image_url": img if img.startswith(("https://", "/")) else "", "url": url if url.startswith("https://") else "",
            "organizer": str(d.get("organizer") or "").strip()[:120], "starts_at": st, "ends_at": en,
            "checkin": 1 if d.get("checkin") else 0,
            "status": d.get("status") if d.get("status") in ("published", "hidden") else "published"}, None


def _buildings():
    try:
        import sb_mai
        return sb_mai._buildings()
    except Exception:
        return []


@xev.route("/api/admin/x24-events/state")
@require()
def admin_state():
    s = scopes_of(g.user)
    bs = _buildings()
    if "@all" not in s:
        bs = [b for b in bs if b["slug"] in s]
    return jsonify(enabled=enabled(), scopes=s, buildings=bs, general="*" in s)


@xev.route("/api/admin/x24-events", methods=["GET", "POST"])
@require()
def admin_list():
    err = _gate()
    if err:
        return err
    if request.method == "POST":
        e, msg = _clean(request.get_json(silent=True) or {})
        if not e:
            return jsonify(error=msg), 400
        if not _can(g.user, e["building"]):
            return jsonify(error="Bạn không được đăng sự kiện cho mục này"), 403
        t = now()
        cols = list(e.keys())
        eid = ex(f"INSERT INTO x24_events({','.join(cols)},created_by,created_at,updated_at,updated_by) VALUES({','.join('?' * len(cols))},?,?,?,?)",
                 tuple(e.values()) + (g.user["username"], t, t, g.user["username"]))
        audit("event.create", "x24_events", eid, {"title": e["title"], "building": e["building"]})
        return jsonify(ok=True, id=eid)
    s = scopes_of(g.user)
    rows = q("SELECT e.*, (SELECT COUNT(*) FROM x24_event_checkins c WHERE c.event_id=e.id) AS n_checkin FROM x24_events e "
             "WHERE e.status != 'deleted' ORDER BY e.starts_at DESC LIMIT 300")
    out = []
    for r in rows:
        if not _can(g.user, r["building"] or ""):
            continue
        d = _pub(r, full=True)
        d.update(status=r["status"], n_checkin=r["n_checkin"], created_by=r["created_by"], updated_at=r["updated_at"])
        out.append(d)
    return jsonify(items=out, scopes=s)


def _own(eid):
    r = q("SELECT * FROM x24_events WHERE id=? AND status != 'deleted'", (eid,), one=True)
    if not r:
        return None, (jsonify(error="Không tìm thấy sự kiện"), 404)
    if not _can(g.user, r["building"] or ""):
        return None, (jsonify(error="Bạn không quản lý sự kiện này"), 403)
    return r, None


@xev.route("/api/admin/x24-events/<int:eid>", methods=["PUT", "DELETE"])
@require()
def admin_one(eid):
    err = _gate()
    if err:
        return err
    r, err = _own(eid)
    if err:
        return err
    if request.method == "DELETE":
        ex("UPDATE x24_events SET status='deleted', updated_at=?, updated_by=? WHERE id=?", (now(), g.user["username"], eid))
        audit("event.delete", "x24_events", eid, {"title": r["title"]})
        return jsonify(ok=True)
    e, msg = _clean(request.get_json(silent=True) or {})
    if not e:
        return jsonify(error=msg), 400
    if not _can(g.user, e["building"]):
        return jsonify(error="Bạn không được đăng sự kiện cho mục này"), 403
    ex(f"UPDATE x24_events SET {','.join(k + '=?' for k in e)}, updated_at=?, updated_by=? WHERE id=?",
       tuple(e.values()) + (now(), g.user["username"], eid))
    audit("event.update", "x24_events", eid, {"title": e["title"]})
    return jsonify(ok=True)


@xev.route("/api/admin/x24-events/<int:eid>/checkins")
@require()
def admin_checkins(eid):
    err = _gate()
    if err:
        return err
    r, err = _own(eid)
    if err:
        return err
    rows = [dict(x) for x in q("SELECT name, phone, company, screen, source, code, created_at FROM x24_event_checkins WHERE event_id=? "
                               "ORDER BY id", (eid,))]
    if request.args.get("format") == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Họ tên", "Điện thoại", "Công ty", "Mã check-in", "Nơi check-in", "Màn hình", "Thời gian"])
        for x in rows:
            w.writerow([x["name"], x["phone"], x["company"], x["code"], x["source"], x["screen"],
                        time.strftime("%d/%m/%Y %H:%M", time.gmtime(x["created_at"] + 7 * 3600))])
        return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=checkin-su-kien-{eid}.csv"})
    return jsonify(items=rows, event=_pub(r))


@xev.route("/api/admin/x24-events/perms", methods=["GET", "PUT"])
@require("users.manage")
def admin_perms():
    if request.method == "PUT":
        d = request.get_json(silent=True) or {}
        valid = {b["slug"] for b in _buildings()} | {"*"}
        perms = {}
        for u, lst in (d.get("perms") or {}).items():
            keep = [x for x in (lst or []) if x in valid]
            if keep and q("SELECT 1 FROM users WHERE username=?", (u,), one=True):
                perms[u] = keep
        set_setting("event_perms", perms)
        audit("event.perms", "settings", "event_perms", perms)
        return jsonify(ok=True, perms=perms)
    users = [{"username": r["username"], "full_name": r["full_name"], "role": r["role"]}
             for r in q("SELECT username, full_name, role FROM users WHERE active=1 AND role != 'S0' ORDER BY username")]
    return jsonify(perms=get_setting("event_perms", {}) or {}, users=users, buildings=_buildings())
