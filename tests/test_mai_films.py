"""Mai gợi ý phim mỗi ngày (server/mai_films.py), lệnh toàn màn hình / dừng / bật tiếp / độ sáng (server/mai_music.py)."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "s" * 32, "MAI_TONE": "0", "YOUTUBE_API_KEY": "yt"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "MAI_CHAT", "XANH24_MUSIC", "XANH24_NEWS", "XANH24_MOVIES"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_films as F, mai_music as K, mai_suggest as SG, sb_mai as M, x24_guest as G

app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)
def cmd(s, playing=True, scr=2, hist=None):
    return ((K.handle(s, playing, None, "vi", hist, scr) or {}).get("music") or {}).get("cmd")

print("1. Lệnh cho trình phát và màn hình")
for s, want in {"phóng toàn màn hình": "full", "Mai ơi phóng to toàn màn hình video nhạc đang bật": "full", "xem toàn màn hình đi": "full", "phóng to video lên": "full", "thu nhỏ lại": "small", "thoát toàn màn hình": "small",
                "dừng nhạc": "pause", "Mai dừng nhạc lại đi": "pause", "tắt nhạc": "stop", "tắt phim đi": "stop", "bật tiếp": "play", "bật lại nhạc đi": "play", "phim khác": "next"}.items():
    check(cmd(s) == want, f"«{s}» → {want}")
for s, to in {"giảm độ sáng màn hình": "dim", "Mai ơi giảm độ sáng màn hình đi": "dim", "màn hình sáng quá": "dim", "chói mắt quá": "dim", "tối bớt đi": "dim", "tăng độ sáng": "lit", "tối hẳn màn hình": "dark", "độ sáng bình thường": "auto", "để độ sáng 30%": "level"}.items():
    r = K.handle(s, False, None, "vi", None, 2)
    check(r and r["music"]["cmd"] == "bright" and r["music"]["to"] == to, f"«{s}» không cần mở nhạc → {to}")
check(all(not cmd(s, p) for s in ("trời tối quá", "phòng tối quá", "sáng nay ăn gì", "giảm độ sáng tivi samsung thế nào", "tối nay xem phim gì") for p in (True, False)), "câu nói chuyện thường không thành lệnh màn hình")
check("trình duyệt không cho" in K.handle("giảm độ sáng", False, None, "vi", None, 1)["text"] and "music" not in K.handle("giảm độ sáng", False), "trình duyệt và bản cũ được nói thật")
for s in ("tắt màn hình", "Tắt màn hình đi", "Mai ơi tắt mặt hình đi", "Ok. Tắt màn hình đi", "khoá máy", "khóa máy lại đi", "tắt máy đi", "khoá màn hình điện thoại giúp anh", "tắt hẳn màn hình đi em"):
    check(all(cmd(s, p, 3) == "lock" and cmd(s, p, 4) == "lock" for p in (True, False)), f"«{s}» → khoá máy thật")
    check(cmd(s, False, 2) == "bright" and "chưa tắt hẳn được" in K.handle(s, False, None, "vi", None, 2)["text"], "   app cũ: chỉ làm tối và nói thật")
check("Tiếp tục" in K.handle("tắt màn hình", scr=4)["text"] and all("nút nguồn" in K.handle("tắt màn hình", scr=x)["text"] and "music" not in K.handle("tắt màn hình", scr=x) for x in (0, 1)), "chưa có quyền thì xin phép; trình duyệt và bản cũ được chỉ nút nguồn")
said = [{"q": "a", "a": "Dạ, anh có muốn Mai tắt màn hình không ạ?"}]
check(all(cmd(s, p, 3, said) == "lock" for s in ("Ok. Tắt đi", "Tắt luôn đi", "ừ tắt đi em") for p in (True, False)), "«Ok. Tắt đi» ngay sau câu nói về tắt màn hình thì tắt màn hình")
check(cmd("tắt đi", True, 3) == "stop" and not cmd("tắt đi", False, 3), "không có câu trước đó thì «tắt đi» vẫn là tắt nhạc")
check(all(cmd(s, p, 3) != "lock" for s in ("tắt máy lạnh đi", "tắt máy bơm", "khoá cửa đi", "mua máy tính ở đâu", "cách khoá màn hình iphone", "sao màn hình tự tắt", "đừng tắt màn hình", "tắt nhạc", "khoá tài khoản", "khoá máy giặt") for p in (True, False)), "câu khác không khoá máy")
off = [{"q": "tắt nhạc", "a": K.handle("tắt nhạc", True)["text"]}]
check(cmd("bật tiếp đi", False, hist=off) == "play" and not cmd("bật lại nhạc", False), "vừa tắt thì bật lại được; chưa mở gì thì không hứa suông")

print("2. Nạp phim mỗi ngày")
def iso(days): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400))
LIST = {"iqiyi": [("a1", "[Vietsub] Mộng Hoa Lục Tập 12 | Phim Cổ Trang Ngôn Tình Hay | iQIYI Vietnam", "PT45M", 900000, 3, 0), ("a2", "[Vietsub] Mộng Hoa Lục Tập 13 | Phim Cổ Trang", "PT45M", 1500000, 2, 0),
                  ("a3", "Đặc Nhiệm Rồng Xanh | Phim Hành Động Thuyết Minh Full HD", "PT1H32M", 4000000, 200, 0), ("a4", "Mộng Hoa Lục TRAILER chính thức", "PT25M", 99000000, 1, 0), ("a5", "Clip cổ trang ngắn", "PT4M", 5, 1, 0)],
        "vtv": [("v1", "Nhà Mình Đi Thôi - Tập 5 | Phim Truyền Hình VTV", "PT30M", 300000, 1, 0), ("v2", "Phim Kinh Dị Nhà Hoang Tập 1", "PT40M", 2000000, 30, 0), ("v3", "Chỉ trẻ em - Tập 1", "PT40M", 9, 30, 1)]}
VID = {x[0]: x for l in LIST.values() for x in l}
calls = []
def api(path, params):
    calls.append(path)
    if path == "channels":
        ref = params.get("forHandle") or params.get("id")
        w = next(x[1] for x in F.CHANNELS if x[0] == ref)
        name = {"iqiyi": "iQIYI Vietnam", "vtv": "VTV Giải Trí"}.get(w, "Kênh lạ")
        return {"items": [{"snippet": {"title": name}, "statistics": {"subscriberCount": "5000000"}, "contentDetails": {"relatedPlaylists": {"uploads": w}}}]}
    if path == "playlistItems":
        return {"items": [{"contentDetails": {"videoId": x[0]}} for x in LIST[params["playlistId"]]]}
    return {"items": [{"id": i, "snippet": {"title": VID[i][1], "publishedAt": iso(VID[i][4]), "channelTitle": "k", "liveBroadcastContent": "none"}, "contentDetails": {"duration": VID[i][2]},
                       "status": {"embeddable": True, "privacyStatus": "public", "madeForKids": bool(VID[i][5])}, "statistics": {"viewCount": str(VID[i][3])}} for i in params["id"].split(",") if i in VID]}
K._api = api
ai = []
def claude(body, **k):
    ai.append(body); n = len(body["messages"][0]["content"].splitlines())
    items = [{"i": i, "g": ["gia-dinh", "viet", "bia-dat"] if "Nhà Mình" in l else []} for i, l in enumerate(body["messages"][0]["content"].splitlines())]
    return {"content": [{"type": "text", "text": json.dumps({"items": items})}], "usage": {}}
M._claude = claude
with app.app_context():
    done = F.refresh()
    ids = {r["id"] for r in db.q("SELECT id FROM x24_movies")}
    check({"a1", "a2", "a3", "v1", "v2"} <= ids and not ids & {"a4", "a5"}, f"giữ phim, bỏ trailer và clip ngắn; kênh sai tên bị bỏ ({done})")
    n = len(calls); check(F.refresh() == {} and len(calls) == n, "mỗi ngày chỉ nạp một lần")
    st = {r["series"]: r for r in F._stock()}
    check("Mộng Hoa Lục" in st and st["Mộng Hoa Lục"]["id"] == "a2" and "co-trang" in st["Mộng Hoa Lục"]["g"], "gộp các tập thành một phim, nhận thể loại từ tên")
    check(st["Nhà Mình Đi Thôi"]["g"] == ["gia-dinh", "viet"], "AI bổ sung thể loại, mã lạ bị bỏ")
    db.ex("UPDATE x24_movies SET at=? WHERE id='v2'", (int(time.time()) - 30 * 86400,)); F.refresh(True)
    check(all(r["at"] > time.time() - 60 for r in db.q("SELECT at FROM x24_movies")), "dữ liệu YouTube không giữ quá 30 ngày")

print("3. Gợi ý, mở phim, nhớ sở thích")
def say(s, uid=None, hist=None):
    with app.app_context():
        return F.handle(s, uid, hist)
r = say("gợi ý phim cổ trang hay")
check(r["music"]["wait"] and r["music"]["items"][0]["id"] == "a2" and "1. Mộng Hoa Lục (1,5 triệu lượt xem)" in r["text"] and len(r["music"]["items"]) == 1, "đúng thể loại, chờ khách chạm chứ không tự phát")
r = say("hôm nay có phim gì hay"); check(len(r["music"]["items"]) >= 3, "phim đang nhiều người xem")
h = [{"q": "hôm nay có phim gì hay", "a": r["text"]}]
first = r["music"]["items"][1]["id"]; p = say("mở phim số 2", None, h)
check(p["music"]["items"][0]["id"] == first and "wait" not in p["music"], "mở phim số 2 trong danh sách vừa đọc")
check(say("mở phim Mộng Hoa Lục")["music"]["items"][0]["id"] == "a2" and say("mo phim dac nhiem rong xanh")["music"]["items"][0]["id"] == "a3", "mở theo tên, không cần dấu")
check("chưa tìm được phim Thái Lan" in say("gợi ý phim thái hay")["text"], "thể loại chưa có thì nói thật")
check(all(say(s) is None for s in ("phim gì đang chiếu rạp", "lịch chiếu phim hôm nay", "đặt vé xem phim", "phim Mai do ai đạo diễn", "X24 Comedy có phim gì mới", "mở nhạc phim Tây Du Ký", "hôm nay trời đẹp quá", "viết kịch bản phim hài")), "rạp, vé, X24 Comedy, hỏi kiến thức: để phần khác trả lời")
say("tôi thích xem phim hành động", 7)
with app.app_context():
    check(F.favourite(7) == "hanh-dong" and F.top((), F.taste(7), 1)[0]["id"] == "a3", "nhớ thể loại, lần sau đưa lên đầu")
    check(F._NAME[F.favourite(7)] in say("phim gì hay", 7)["text"], "nói rõ vì sao chọn")
say("tôi không thích phim kinh dị", 7)
with app.app_context():
    check(F.taste(7)["kinh-di"] < 0 and all("kinh-di" not in x["g"] for x in F.top((), F.taste(7), 9)), "không gợi ý thể loại đã chê")
say("đừng nhớ sở thích phim của tôi nữa", 7)
with app.app_context():
    check(not F.taste(7), "bảo quên là xoá")
j = c.get("/api/public/movies/today").get_json(); check(j["items"] and j["genres"] and not j["mine"], "trang Giải trí đọc được danh sách")
check(c.post("/api/public/movies/opened", json={"id": "a2"}).get_json()["ok"] is False, "khách chưa đăng nhập không bị ghi sở thích")
print(f"OK {ok} kiểm tra")
