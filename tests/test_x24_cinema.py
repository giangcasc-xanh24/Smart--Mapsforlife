"""Lịch chiếu phim Hà Nội (server/x24_cinema.py): đọc API / trang rạp, lưu phim + rạp + suất, hiện trên /events, kiosk, Mai.
Không gọi mạng thật: trang rạp và AI giả lập."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_EVENTS": "1", "XANH24_EVENTS_AUTO": "1", "XANH24_CINEMA": "1", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai as M
import x24_cinema as C
import x24_events_auto as A

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
A.geocode_addr = lambda addr, place: (21.0155, 105.8190) if "Láng Hạ" in (addr or "") else ((21.0290, 105.8525) if addr else (None, None))
T = int(time.time())
D0 = C.day0(T)
today, tomorrow = C.day_str(T), C.day_str(D0 + 86400)
hm = lambda ts: time.strftime("%H:%M", time.gmtime(ts + 7 * 3600))
later = [max(T + 3600, D0 + 20 * 3600), max(T + 7200, D0 + 22 * 3600)]  # còn trong hôm nay (hoặc sát nửa đêm)
later = [x for x in later if x < D0 + 86400] or [D0 + 86400 + 19 * 3600]

# --- nguồn mặc định: 6 hệ thống rạp, chung bảng nguồn với bộ thu thập sự kiện
a = c.get("/api/admin/x24-events/auto", headers=H).json
cins = [s for s in a["sources"] if s["kind"] == "cinema"]
check(len(cins) == 6 and {C.cfg_of(s)["chain"] for s in cins} == set(C.CHAINS) and all(s["interval_min"] == 360 for s in cins),
      "6 nguồn lịch chiếu (CGV, Lotte, BHD, Galaxy, Beta, Chiếu phim Quốc gia) trong bảng nguồn sự kiện, quét mỗi 6 giờ")
check(a["cinema"] == {"films": 0, "cinemas": 0, "shows": 0}, "admin: thống kê lịch chiếu")

# --- chuẩn hoá
check(C.film_key("AVATAR: LỬA VÀ TRO TÀN (T13) - 2D Phụ đề") == C.film_key("Avatar: Lửa Và Tro Tàn"), "gộp tên phim giữa các rạp (bỏ độ tuổi, 2D, phụ đề)")
check(C.film_key("Thứ Sáu Ngày 13") != C.film_key("Thứ Sáu Ngày"), "không xoá số 13 trong tên phim")
check(C.to_ts(today, "19:30") == D0 + 19 * 3600 + 1800 and C.to_ts(today.replace("-", ""), "19h30") == D0 + 70200
      and C.to_ts("", f"{today}T19:30:00+07:00") == D0 + 70200 and C.to_ts("31/02/2026", "10:00") is None, "đọc ngày giờ chiếu nhiều dạng (giờ Việt Nam)")

# --- JSON bất kỳ: kiểu Lotte (dòng phẳng) và kiểu Galaxy (movie/cinema lồng nhau)
lotte = {"PlaySeqs": {"Items": [{"CinemaNameVN": "Lotte Tây Hồ", "MovieNameVN": "Avatar: Lửa Và Tro Tàn", "FilmNameVN": "2D", "PlayDt": today,
                                 "StartTime": hm(t), "ViewGradeCode": "T13"} for t in later]}}
r1 = C.json_rows(lotte)
check(len(r1) == len(later) and r1[0]["film"].startswith("Avatar") and r1[0]["cinema"] == "Lotte Tây Hồ" and r1[0]["ts"] == later[0] and "2D" in r1[0]["fmt"],
      "JSON dạng Lotte: tên phim, rạp, ngày + giờ, định dạng")
gal = {"data": [{"cinema": {"name": "Galaxy Tràng Thi", "address": "10B Tràng Thi, Hoàn Kiếm"},
                 "movie": {"name": "Zootopia 2", "imagePortrait": "https://cdn.example/zoo.jpg", "duration": 108, "age": "P"},
                 "showTime": time.strftime("%Y-%m-%dT%H:%M:00", time.gmtime(later[0] + 7 * 3600)), "version": "2D Lồng tiếng"}]}
r2 = C.json_rows(gal)
check(len(r2) == 1 and r2[0]["film"] == "Zootopia 2" and r2[0]["cinema"] == "Galaxy Tràng Thi" and r2[0]["poster"].endswith("zoo.jpg") and r2[0]["ts"] == later[0],
      "JSON dạng Galaxy: movie / cinema lồng nhau, poster")
check(C.json_rows({"cinemas": [{"name": "Galaxy Tràng Thi", "openTime": "09:00"}]}) == [], "không nhầm danh sách rạp (giờ mở cửa) thành suất chiếu")
page = ('<script type="application/ld+json">{"@type":"ScreeningEvent","workPresented":{"@type":"Movie","name":"Mai"},'
        f'"location":{{"@type":"MovieTheater","name":"Beta Mỹ Đình"}},"startDate":"{today}T{hm(later[0])}:00+07:00"}}</script>')
r3 = C.ld_rows(page)
check(len(r3) == 1 and r3[0]["film"] == "Mai" and r3[0]["cinema"] == "Beta Mỹ Đình", "schema.org ScreeningEvent trong trang")
ai = {"films": [{"k": "f1", "title": "Avatar: Lửa Và Tro Tàn", "poster": "https://cdn.example/avatar.jpg", "minutes": 195, "age": "T13", "genre": "Khoa học viễn tưởng"}],
      "cinemas": [{"k": "c1", "name": "CGV Vincom Bà Triệu", "address": "191 Bà Triệu, Hai Bà Trưng", "area": "Hai Bà Trưng"}],
      "shows": [["f1", "c1", today, [hm(t) for t in later], "2D Phụ đề"], ["f9", "c1", today, ["10:00"], ""]]}
r4 = C.rows_from_ai(ai, T)
check(len(r4) == len(later) and r4[0]["cinema"] == "CGV Vincom Bà Triệu" and r4[0]["minutes"] == 195, "đọc kết quả AI gọn (phim | rạp | ngày | giờ), bỏ phim không khai báo")

# --- thu thập qua bộ thu thập sự kiện (giả lập trang rạp + AI)
pages = {}
def fake_http(url, method="GET", headers=None, form=None, timeout=20):
    if "lottecinemavn" in url:
        p = json.loads(form["paramList"])
        if p["MethodName"] == "GetTicketingPageTOBE":
            return json.dumps({"Cinemas": {"Items": [{"DivisionCode": 1, "DetailDivisionCode": "0002", "CinemaID": 5001, "CinemaNameVN": "Lotte Tây Hồ"},
                                                     {"DivisionCode": 1, "DetailDivisionCode": "0001", "CinemaID": 1001, "CinemaNameVN": "Lotte Nam Sài Gòn"}]}}), "application/json"
        assert p["cinemaID"] == "1|0002|5001", p
        return json.dumps(lotte if p["playDate"] == today else {}), "application/json"
    if url in pages:
        return pages[url], "text/html"
    raise A.urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
_real_http = C.http
C.http = fake_http
ai_calls = []
def fake_claude(body, timeout=110):
    ai_calls.append(body)
    if body["model"] == C._ai_model():
        if "CGV" not in body["messages"][0]["content"]:
            return {"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"films": [], "cinemas": [], "shows": []}'}]}
        return {"model": body["model"], "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(ai, ensure_ascii=False)}]}
    sysm = body["system"][1]["text"] if len(body["system"]) > 1 else ""
    films = "Avatar" in sysm
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
        {"kind": "answer", "intent": "muốn xem phim", "text": "Mai gợi ý phim Avatar ở CGV Vincom Bà Triệu." if films else "Mai chưa có lịch chiếu.",
         "units": [], "ads": [], "places": [], "films": [m for m in __import__("re").findall(r"\[(F\d+)\]", sysm)][:1], "ids": []}, ensure_ascii=False)}]}
M._claude = fake_claude
src = {s["kind"] + ":" + C.cfg_of(s)["chain"]: s for s in (dict(x) for x in cins)}
cgv = src["cinema:CGV"]; lot = src["cinema:Lotte Cinema"]; bhd = src["cinema:BHD Star"]
pages["https://www.cgv.vn/default/movies/now-showing.html"] = "<html><body>" + "<p>Lịch chiếu CGV Vincom Bà Triệu hôm nay: Avatar 20:00 22:00</p>" * 10 + "</body></html>"
with app.app_context():
    rc = A.crawl_source(dict(cgv, list_url=cgv["list_url"], link_re=cgv["link_re"]), time.time() + 60)
    rl = A.crawl_source(lot, time.time() + 60)
    rb = A.crawl_source(bhd, time.time() + 60)
check(rc.get("cinema") and rc["shows"] == len(later) and ai_calls and ai_calls[-1]["model"] == "claude-haiku-5-5", "trang chữ thường → AI nhẹ (Haiku) đọc lịch chiếu CGV")
check(rl.get("cinema") and rl["shows"] == len(later) and rl["films"] == 1, "Lotte: lấy rạp ở Hà Nội từ API rồi lịch từng rạp (bỏ rạp TP.HCM)")
check("403" in rb.get("error", ""), "trang chặn (403) → báo lỗi ở nguồn, không vượt chặn")
n_ai = len(ai_calls)
gsrc = dict(src["cinema:Galaxy Cinema"]); pages[C.cfg_of(gsrc)["req"][0]["url"]] = json.dumps(gal)
with app.app_context():
    rg = A.crawl_source(gsrc, time.time() + 60)
check(rg["shows"] == 1 and len(ai_calls) == n_ai, "API JSON (Galaxy) đọc thẳng, không tốn lượt AI")

# --- sửa sau lần chạy thật (12/12): trang danh sách chỉ có tên phim → vào trang từng phim; một link lỗi không bỏ cả nguồn
bsrc = dict(bhd, link_re=json.dumps({"chain": "BHD Star", "book": "https://bhdstar.vn/", "req": [{"url": "https://bhdstar.vn/lich-chieu/"}, {"url": "https://bhdstar.vn/hong/"}]}))
pages["https://bhdstar.vn/lich-chieu/"] = "<html><body>" + "".join(f'<p><a href="/phim/phim-so-{i}/">Phim số {i}</a> đang chiếu tại BHD Star</p>' for i in range(8)) + '<a href="/tin-tuc/abc">tin</a></body></html>'
for i in range(8):
    pages[f"https://bhdstar.vn/phim/phim-so-{i}/"] = ('<script type="application/ld+json">{"@type":"ScreeningEvent","workPresented":{"@type":"Movie","name":"Phim số %d"},'
                                                    '"location":{"@type":"MovieTheater","name":"BHD Star Discovery"},"startDate":"%sT%s:00+07:00"}</script>' % (i, C.day_str(later[0]), hm(later[0])))
with app.app_context():
    rb2 = A.crawl_source(bsrc, time.time() + 60)
    e2 = db.q("SELECT last_error FROM x24_event_sources WHERE id=?", (bhd["id"],), one=True)["last_error"]
check(rb2.get("shows") == 6 and "vào 6/8 trang phim" in rb2["note"] and "bhdstar.vn/hong/" in rb2["note"] and not e2,
      "danh sách chỉ có tên phim → vào 6 trang phim lấy giờ chiếu; link lỗi chỉ ghi chú, không bỏ cả nguồn")
pages["https://betacinemas.vn/lich-chieu.htm"] = "<html><body>" + "x" * 50 + "</body></html>"
beta = dict(src["cinema:Beta Cinemas"])
with app.app_context():
    A.crawl_source(beta, time.time() + 60)
    e3 = db.q("SELECT last_error FROM x24_event_sources WHERE id=?", (beta["id"],), one=True)["last_error"]
check("gần như trống" in e3 and "JavaScript" in e3, "trang trống ghi rõ lý do vào lỗi nguồn (để sửa cấu hình)")
_lotte_ok = C.http
def lotte_other(url, method="GET", headers=None, form=None, timeout=20):
    return json.dumps({"Cinemas": {"Items": [{"CinemaCode": 9, "CinemaNameKR": "Lotte Gò Vấp"}]}, "ResultCode": 0}), "application/json"
C.http = lotte_other
with app.app_context():
    rl2 = A.crawl_source(lot, time.time() + 60)
C.http = _lotte_ok
check("Lotte Gò Vấp" in rl2["error"] and "GetCinemaItems" in rl2["error"] and "khoá" in rl2["error"],
      "Lotte không thấy rạp Hà Nội: lỗi ghi rạp thấy được + cấu trúc dữ liệu để sửa lần sau")
# cấu hình cũ (lần chạy đầu) được sửa một lần: Galaxy thêm trang phim đang chiếu, Beta thêm trang chủ, Chiếu phim QG đọc trang chủ
_cn = db.connect()
_cn.execute("DELETE FROM settings WHERE key='cinema_src_v2'")
for _n, _u, _c in C.DEFAULT_CINEMA_SOURCES:
    _cn.execute("UPDATE x24_event_sources SET link_re=? WHERE kind='cinema' AND name=?", (json.dumps(_c, ensure_ascii=False), _n))
_cn.commit(); C._migrate(_cn)
_cfg = {r["name"]: json.loads(r["link_re"]) for r in _cn.execute("SELECT name, link_re FROM x24_event_sources WHERE kind='cinema'").fetchall()}
_cn.close()
check(len(_cfg["Galaxy Cinema (lịch chiếu)"]["req"]) == 2 and _cfg["Trung tâm Chiếu phim Quốc gia (lịch chiếu)"]["req"][0]["url"] == "https://chieuphimquocgia.com.vn/"
      and _cfg["CGV Cinemas (lịch chiếu)"] == C.DEFAULT_CINEMA_SOURCES[0][2], "sửa cấu hình nguồn rạp một lần (chỉ nguồn còn mặc định)")

# --- kết nối thật (máy chủ thử trong máy): giữ cookie qua chuyển hướng (Galaxy báo vòng lặp 302 khi thiếu cookie)
import http.server, threading
class _H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/robots.txt":
            self.send_response(404); self.end_headers(); return
        if "seen=1" not in (self.headers.get("Cookie") or ""):
            self.send_response(302); self.send_header("Set-Cookie", "seen=1; Path=/"); self.send_header("Location", self.path); self.end_headers(); return
        b = json.dumps(gal).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
_srv = http.server.HTTPServer(("127.0.0.1", 0), _H); threading.Thread(target=_srv.serve_forever, daemon=True).start()
C.http = _real_http
C._jar = None
_txt, _ct = C.http(f"http://127.0.0.1:{_srv.server_port}/api/sessions")
C.http = fake_http
check(json.loads(_txt)["data"][0]["movie"]["name"] == "Zootopia 2", "giữ cookie qua chuyển hướng 302 (không còn lỗi vòng lặp)")
_srv.shutdown()

# --- đọc ra: một thẻ phim cho cả CGV và Lotte, rạp gần nhất trước
with app.app_context():
    L = C.listing(lat=21.0155, lng=105.8190)
av = next(f for f in L if f["title"].startswith("Avatar"))
check(av["n_cinemas"] == 2 and av["poster"].endswith("avatar.jpg") and av["age"] == "T13" and av["minutes"] == 195,
      "một thẻ phim Avatar gộp suất của CGV + Lotte, có poster, độ tuổi, thời lượng")
r = c.get(f"/api/public/x24-cinema?date={later[0] and C.day_str(later[0])}&lat=21.0155&lng=105.8190").json
check(r["enabled"] and r["items"] and r["days"][0]["label"] == "Hôm nay" and set(r["chains"]) == set(C.CHAINS), "API danh sách phim theo ngày")
fd = c.get(f"/api/public/x24-cinema/film/{av['id']}").json
check(len(fd["days"]) == 3 and any(d["cinemas"] for d in fd["days"]) and fd["film"]["title"].startswith("Avatar"), "API một phim: lịch 3 ngày theo rạp")
pg = c.get(f"/events/phim/{av['id']}")
check(pg.status_code == 200 and b"Avatar" in pg.data and b"og:image" in pg.data and c.get("/events/phim").status_code == 200, "trang /events/phim và trang từng phim (thẻ chia sẻ)")

# --- rạp đổi lịch: suất không còn trong lần quét sau bị xoá; suất đã qua tự dọn
lotte["PlaySeqs"]["Items"] = lotte["PlaySeqs"]["Items"][:1]
with app.app_context():
    A.crawl_source(lot, time.time() + 60)
    n_lot = db.q("SELECT COUNT(*) AS n FROM x24_showtimes WHERE source_id=?", (lot["id"],), one=True)["n"]
check(n_lot == 1, "lần quét sau: suất rạp đã bỏ thì xoá")
with app.app_context():
    db.ex("INSERT INTO x24_showtimes(film_id,cinema_id,starts_at,fmt,source_id,seen_at) VALUES(?,?,?,?,?,?)", (av["id"], 1, T - 7200, "", 0, T))
    C.cleanup()
    old = db.q("SELECT COUNT(*) AS n FROM x24_showtimes WHERE starts_at<?", (T - 1800,), one=True)["n"]
check(old == 0, "suất đã chiếu xong tự xoá")

# --- kiosk: gói dữ liệu có phim + QR, slide xen kẽ sự kiện, Mai tư vấn phim
b = c.get("/api/public/sb/ocean-park/bundle?screen=OP-01").json
check(b.get("films") and all(f.get("qr") for f in b["films"]) and len(b["films"][0]["cinemas"]) <= 3, "gói dữ liệu kiosk: phim hôm nay, 3 rạp gần toà nhà, QR")
k = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
check("function fmHtml" in k and "feedSlides().length" in k and "function filmOpen" in k and "data-film" in k and "filmsLive()" in k,
      "kiosk: slide phim ở màn chờ, danh sách phim trong mục Sự kiện, chạm mở giờ chiếu + QR")
check(C.asks_film("Tối nay có phim gì hay không?") and C.asks_film("rạp CGV gần đây") and not C.asks_film("phòng gym ở tầng mấy"), "nhận ra câu hỏi về phim / rạp")
os.environ["XANH24_MAI"] = "1"
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Tối nay đi xem phim gì gần đây?", "screen": "OP-01"}).json
check(r.get("ok") and "Avatar" in r["text"] and r["films"] and r["films"][0]["qr"], "Mai: có lịch chiếu gần toà nhà, gợi ý phim kèm thẻ phim + QR")
sysm = ai_calls[-1]["system"][1]["text"]
check("PHIM CHIẾU RẠP HÔM NAY" in sysm and "km)" in sysm, "Mai nhận phim + rạp gần toà nhà + giờ chiếu")
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Phòng gym ở tầng mấy?", "screen": "OP-01"}).json
check("PHIM CHIẾU RẠP" not in ai_calls[-1]["system"][1]["text"], "câu hỏi khác không kèm lịch chiếu (giữ ngữ cảnh gọn)")

# --- admin: lưu nguồn lịch chiếu với cấu hình JSON
r = c.post("/api/admin/x24-events/auto/sources", headers=H, json={"name": "Rạp thử", "kind": "cinema", "list_url": "https://example.vn/", "link_re": "{không phải json"})
check(r.status_code == 400 and "JSON" in r.json["error"], "cấu hình lịch chiếu sai JSON → báo lỗi")
r = c.post("/api/admin/x24-events/auto/sources", headers=H, json={"name": "Rạp thử", "kind": "cinema", "list_url": "https://example.vn/",
                                                                    "link_re": json.dumps({"chain": "Rạp thử", "req": [{"url": "https://example.vn/lich/{date}"}]}), "interval_min": 360})
check(r.status_code == 200, "thêm nguồn lịch chiếu mới với link theo ngày {date}")
fe = open(os.path.join(ROOT, "frontend", "src", "features", "admin", "controller", "admin.js"), encoding="utf-8").read()
check("opt('cinema', 'Lịch chiếu phim'" in fe and "a.cinema" in fe, "admin React: loại nguồn Lịch chiếu phim + thống kê")
ev = open(os.path.join(ROOT, "web", "events", "index.html"), encoding="utf-8").read()
check("function filmDetail" in ev and "/api/public/x24-cinema" in ev and "Phim chiếu rạp hôm nay" in ev, "trang /events: hàng phim hôm nay + trang lịch chiếu")

# --- tắt XANH24_CINEMA: không tạo gì, kiosk / API vẫn chạy
os.environ["XANH24_CINEMA"] = "0"
check(c.get("/api/public/x24-cinema").json == {"enabled": False, "items": [], "chains": C.CHAINS, "days": c.get("/api/public/x24-cinema").json["days"]}
      and c.get("/api/public/sb/ocean-park/bundle").json["films"] == [], "chưa bật: API rỗng, kiosk không có phim")
print(f"OK {ok} kiểm tra")
