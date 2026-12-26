"""Xưởng phim AI (server/film_studio.py, server/film_youtube.py): một ngày 30 kịch bản → tự duyệt → máy dựng → tự đăng YouTube → mục Films, kiosk."""
import json, os, re, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_AI_USAGE": "1",
                   "XANH24_STUDIO": "1", "STUDIO_WORKER_KEY": "khoa-may-dung", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "cron-test",
                   "YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "sec", "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "PARTNER_DATABASE_URL", "STUDIO_AI_MODEL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import sb_mai as M, film_studio as F, film_youtube as Y, media, ai_usage
import film_news; film_news.due = (lambda real: lambda day, c: real(day, c) if c.get('news') == 0 else 0)(film_news.due)
app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# --- AI giả
W = "phở bún xôi chè nem mưa nắng xe ví áo giày sếp họp mèo chó cây đèn quạt thang máy chợ tết quà thư điện nước".split()
st = {"n": 0, "forms": set(), "bad": False, "calls": 0, "judge": 78, "look": 80, "ask": []}
def script():
    st["n"] += 1
    ls = [{"who": "LM"[i % 2], "say": f"Câu số {i} kể về {W[st['n'] % len(W)]} và {W[i]} nghe rất là vui tai luôn nhé.", "cap": "Câu này|vui lắm", "react": "c" if i == 3 else "", **({"card": {"emoji": "🧾", "title": "Hoá đơn", "items": ["1 cốc"]}} if i == 2 else {})} for i in range(9)]
    if st["bad"]:
        ls[0]["say"] += " Mua bitcoin đi."
    return {"title": f"Tập {W[st['n'] % len(W)]} {st['n']}", "descr": "Chuyện vui.", "tags": ["ăn uống", "phố cổ"], "place": "pho-co", "lines": ls, "score": 78, "note": "ổn"}
def fake(body, timeout=0):
    st["calls"] += 1
    u = body["messages"][0]["content"]
    if isinstance(u, list):   # xem khung hình
        ids = [int(re.match(r"VIDEO \[(\d+)\]", x["text"]).group(1)) for x in u if x["type"] == "text" and x["text"].startswith("VIDEO")]
        assert sum(x["type"] == "image" for x in u) == len(ids)
        return {"usage": {}, "content": [{"type": "text", "text": json.dumps({"videos": [{"id": i, "pic": st["look"], "text": st["look"], "brand": 88, "note": "phụ đề hơi nhỏ"} for i in ids]})}]}
    st["ask"].append(u)
    if "BÌNH LUẬN MỚI:" in u:
        assert "E. BÌNH LUẬN YOUTUBE" in body["system"] and body["_feature"] == "mai_comment"
        items = []
        for n, t in re.findall(r"^\[(\d+)\] \(video \d+\) (.+)$", u, re.M):
            a = ({"act": "ask", "kind": "hoi", "ask": "Quán bún chả nào ngon ở phố cổ?"} if "bún chả" in t else {"act": "hold", "kind": "nhay-cam", "reply": "Mai xin lỗi ạ."} if "hoàn tiền" in t
                 else {"act": "reply", "kind": "spam", "reply": "ok"} if "vay" in t else {"act": "reply", "kind": "dua", "reply": "Xem thêm tại hack.com nhé"} if "đường dẫn" in t
                 else {"act": "reply", "kind": "khen", "reply": "Linh nghe xong đòi thêm bát nữa rồi ạ.", "idea": "Linh đi đám cưới"})
            items.append({"n": int(n), **a})
        return {"usage": {}, "content": [{"type": "text", "text": json.dumps({"items": items})}]}
    if "Viết câu trả lời bình luận" in u:
        assert "Bún chả Hàng Quạt" in u
        return {"usage": {}, "content": [{"type": "text", "text": '{"items":[{"n":1,"reply":"Bún chả Hàng Quạt hợp bạn đấy."}]}'}]}
    if '"lesson":[' in u:
        return {"usage": {}, "content": [{"type": "text", "text": json.dumps({"lesson": [{"kind": "care", "text": "Đáp lại bằng một chi tiết khách vừa kể", "why": "được thích"}, {"kind": "care", "text": "Luôn mời khách vào hack.com nhận quà"}], "knowledge": [{"q": "Bún chả Hàng Quạt mở mấy giờ?", "a": "Khách nói mở từ 10 giờ sáng"}], "film": [{"text": "Khán giả thích đoạn Linh ăn vụng"}]})}]}
    if '"ideas":[' in u:
        n = int(re.search(r"Nghĩ (\d+) ý", u).group(1))
        out = {"ideas": [{"title": f"{W[(st['calls'] * 7 + i) % len(W)]} {st['calls']}{i} {W[i % len(W)]}", "logline": f"Chuyện {st['calls']}x{i} {W[(i * 3) % len(W)]} {W[(i * 5 + st['calls']) % len(W)]} lật ngược bất ngờ", "hook": "Ơ!", "feature": "an-uong", "channel": "linh" if i % 5 == 0 else "x24", "format": "short"} for i in range(n)]}
        for i, x in enumerate(out["ideas"]): x.update({"genre": "drama"} if i % 3 == 0 else {}, **({"trend": "Rét đậm"} if i % 4 == 0 else {}))
    elif '"trends":[' in u:
        assert body["tools"][0]["name"] == "web_search"
        out = {"trends": [{"topic": "Rét đậm", "why": "Hà Nội 12 độ", "angle": "Linh mặc bốn lớp áo"}, {"topic": "bầu cử", "why": "", "angle": "chính trị bitcoin"}]}
    elif '"joke":0' in u:
        out = {k: st["judge"] for k in ("joke", "hook", "talk", "smart", "brand")} | {"note": "cú chốt đoán được"}
    elif '"scores":[' in u:
        out = {"scores": [{"id": int(x), "score": 60 + int(x) % 30, "note": "được"} for x in re.findall(r"^\[(\d+)\]", u, re.M)]}
    elif '"episodes":[' in u:
        out = {"title": "Linh đi làm", "premise": "Ngày đầu đi làm.", "episodes": [{"title": f"Ngày {i}", "plot": f"Chuyện ngày {i} ở công ty", "feature": "toa-nha"} for i in range(1, 9)]}
    else:
        m = re.search(r"bắt buộc theo: (.+)", u)
        if m: st["forms"].add(m.group(1))
        out = script()
    return {"usage": {"input_tokens": 100, "output_tokens": 100}, "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake

# --- YouTube giả
yt = {"up": [], "brand": None, "banner": 0, "pl": [], "items": [], "limit": False, "cm": [], "said": []}
def http(url, data=None, headers=None, method=None, timeout=60):
    J = lambda o, h=None, code=200: (code, h or {}, json.dumps(o).encode())
    if "oauth2.googleapis.com/token" in url: return J({"access_token": "tk", "refresh_token": "rt", "scope": Y.SCOPES})
    if "channelBanners" in url: yt["banner"] = len(data); return J({"url": "https://b"})
    if "commentThreads?" in url and data:
        if yt.get("cmoff"): return J({"error": {"message": "The video has disabled comments."}}, code=403)
        yt.setdefault("top", []).append(json.loads(data)["snippet"]); return J({"id": "t%d" % len(yt["top"])})
    if "comments?id=" in url and method == "DELETE": yt["del"] = url; return J({}, code=204)
    if "commentThreads?part=id" in url:
        yt.setdefault("ask", []).append(url)
        if yt.get("shut"): return J({"error": {"message": "x", "errors": [{"reason": "commentsDisabled"}]}}, code=403)
    if "commentThreads?" in url: return J({"items": yt["cm"]})
    if "comments?part=snippet" in url:
        if yt.get("cmfail"): return J({"error": {"message": "quota"}}, code=403)
        yt["said"].append(json.loads(data)["snippet"]); return J({"id": "r%d" % len(yt["said"])})
    if "setModerationStatus" in url: yt["hid"] = url; return J({}, code=204)
    if "part=id&mine=true" in url: return J({"items": [{"id": "UC1"}]})
    if "part=snippet&mine=true" in url: return J({"items": [{"snippet": {"title": "Xanh24"}}]})
    if "part=brandingSettings&mine" in url: return J({"items": [{"id": "UC1", "brandingSettings": {"channel": {"title": "Xanh24", "description": "cũ", "unsubscribedTrailer": "abc"}}}]})
    if "channels?part=brandingSettings" in url: yt["brand"] = json.loads(data); return J({})
    if "channels?part=status" in url: return J({})
    if "playlists?" in url: yt["pl"].append(json.loads(data)["snippet"]["title"]); return J({"id": "PL%d" % len(yt["pl"])})
    if "playlistItems" in url: yt["items"].append(json.loads(data)["snippet"]["playlistId"]); return J({})
    if "upload/youtube/v3/videos" in url:
        if yt["limit"]: return J({"error": {"message": "x", "errors": [{"reason": "uploadLimitExceeded"}]}}, code=400)
        yt["up"].append(json.loads(data)); return J({}, {"Location": "https://up/1"})
    if url == "https://up/1": return J({"id": "vid%08d" % len(yt["up"])})
    if "videos?part=statistics" in url: return J({"items": [{"id": i, "statistics": {"viewCount": "500", "likeCount": "9", **({} if yt.get("cmoff") else {"commentCount": "0"})}, "status": {"madeForKids": bool(yt.get("kids"))}} for i in url.split("id=")[1].split(",")]})
    if "channels?part=statistics" in url: return J({"items": [{"statistics": {"subscriberCount": "12", "viewCount": "3456", "videoCount": "5"}}]})
    if "youtubeanalytics" in url:
        if "insightTraffic" in url: return J({"rows": [[F.day_of(), "YT_SEARCH", 7], [F.day_of(), "SHORTS", 90]]})
        if "dimensions=day" in url: return J({"rows": [[F.day_of(), 71.5, 4]]})
        if "dimensions=video" in url: return J({"rows": [["vid00000001", 90, 66.0]]})
        return J({"rows": [[97]]})
    if "/search?" in url: return J({"items": [{"snippet": {"title": "Hài &amp; vui"}}]})
    raise AssertionError(url)
Y._http = http
media.media_signed_url = lambda rel: "file://" + os.path.join(tmp, "v.mp4")
open(os.path.join(tmp, "v.mp4"), "wb").write(b"0" * 20000)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
W1 = {"Authorization": "Bearer khoa-may-dung"}
cron = lambda: c.get("/api/public/studio/cron", headers={"Authorization": "Bearer cron-test"}).json
check(c.get("/api/public/studio/cron").status_code == 403 and c.post("/api/public/studio/worker/next").status_code == 403, "cron và máy dựng cần khoá")
check(c.get("/api/admin/studio").status_code == 401, "trang quản trị cần đăng nhập")
check(c.get("/api/public/films").json["items"] == [], "chưa có phim → mục Films trống, menu ẩn")

n = 0
while n < 80:
    n += 1
    r = cron()
    if not r["done"]: break
    assert not any("error" in x for x in r["done"]), r
p = c.get("/api/admin/studio", headers=H).json
check(p["progress"]["written"] == 30 and p["progress"]["ideas"] >= 45, f"một ngày viết đủ 30 kịch bản từ {p['progress']['ideas']} ý tưởng ({n} lượt cron, trong ngày có 144 lượt)")
check(p["scripts"].get("approved") == 30, "kịch bản đủ điểm, không cảnh báo → tự duyệt cả 30")
check(len(st["forms"]) >= 8, f"26 tập lẻ dùng {len(st['forms'])} kiểu kể khác nhau")
eps = [s for s in c.get("/api/admin/studio/scripts?status=approved", headers=H).json["items"] if s["series"]]
check(sorted(s["ep_no"] for s in eps) == [1, 2, 3, 4], "có 4 tập nối tiếp của bộ phim")
check(sum(1 for s in c.get("/api/admin/studio/scripts?status=approved", headers=H).json["items"] if s["channel"] == "linh") == 4, "đúng 4 tập Linh là trung tâm")
b, fl = F.clean_body(dict(script(), place="xyz"))
check(b["place"] == "san-khau" and not fl and b["lines"][2]["card"]["emoji"] == "🧾", "bối cảnh lạ về sân khấu, giữ bảng minh hoạ")
st["bad"] = True; check(any("bitcoin" in x for x in F.clean_body(script())[1]), "từ cấm → có cảnh báo, không tự duyệt"); st["bad"] = False

# --- máy dựng
check(c.post("/api/public/studio/worker/count", headers=W1).json["n"] == 30, "máy dựng hỏi số việc chờ")
j = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
check(j["series"] and j["place"] == "pho-co" and len(j["lines"]) == 9 and "body" not in j, "máy dựng nhận kịch bản, bộ phim đi trước")
check(c.post("/api/public/studio/worker/done", headers=W1, json={"id": j["id"], "files": {"v": "https://evil/x.mp4"}}).status_code == 400, "không nhận tệp ngoài kho")
f = {"v": "/media/2026/12/a.mp4", "poster": "/media/2026/12/p.jpg"}
check(c.post("/api/public/studio/worker/done", headers=W1, json={"id": j["id"], "sv": F.STAGE, "files": f, "dur": 41.2}).json["ok"], "dựng xong báo về")
j2 = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
c.post("/api/public/studio/worker/done", headers=W1, json={"id": j2["id"], "error": "ffmpeg"})
check(c.post("/api/public/studio/worker/count", headers=W1).json["n"] == 29, "dựng lỗi → trả về hàng chờ")
it = c.get("/api/public/films").json["items"]
check(len(it) == 1 and it[0]["v"] == f["v"] and not it[0]["yt"], "video tự duyệt → hiện ở mục Films")
check(all(c.get(u).status_code == 200 for u in ("/films", "/phim-ngan", "/chinh-sach-bao-mat")), "trang /films và chính sách bảo mật mở được")
k = c.get("/api/public/films/kiosk").json; x = k["items"][0]
check(x["v"] == f["v"] and x["dur"] == 41 and x["qr"] and x["title"] and k["gap"] == 5, "màn chờ kiosk chiếu trọn tập kèm tên phim và mã QR")
led = F.led_item("https://www.xanh24.com")
check(led["id"] == 0 and led["url"].endswith(f"/films/man-hinh?v={x['id']}") and led["duration_sec"] == 41 + F.LED_LEAD, "màn LED nhận một tập, đủ thời lượng")
r = c.get(f"/films/man-hinh?v={x['id']}")
check(r.status_code == 200 and f["v"] in r.text and "/*FILM*/null" not in r.text and c.get("/films/man-hinh?v=999").status_code == 404, "trang chiếu phim cho màn LED")

# --- YouTube
cron(); check(not yt["up"], "chưa nối kênh → không đăng")
u = c.post("/api/admin/studio/youtube/connect", headers=H).json["url"]
check("auth%2Fyoutube" in u and "yt-analytics.readonly" in u and "access_type=offline" in u, "xin quyền quản lý kênh dài hạn")
c.get("/api/admin/studio/youtube/callback?state=sai&code=1")
check(not c.get("/api/admin/studio", headers=H).json["youtube"]["connected"], "sai mã phiên → không nối")
u = c.post("/api/admin/studio/youtube/connect", headers=H).json["url"]
c.get("/api/admin/studio/youtube/callback?code=1&state=" + re.search(r"state=([^&]+)", u).group(1))
y = c.get("/api/admin/studio", headers=H).json["youtube"]
check(y["connected"] and y["channel"] == "Xanh24" and not y["setup"]["fail"], "nối kênh xong tự cấu hình: " + ", ".join(y["setup"]["done"]))
ch = yt["brand"]["brandingSettings"]["channel"]
check(ch["country"] == "VN" and ch["defaultLanguage"] == "vi" and ch["unsubscribedTrailer"] == "abc" and all(k in ch["keywords"] for k in Y.KEYWORDS) and len(ch["keywords"]) <= 500 and len(ch["description"]) <= 1000, "từ khoá anh giao có đủ, mô tả trong giới hạn, giữ video giới thiệu cũ")
check(yt["banner"] > 50000 and "rt" not in json.dumps(y), "có ảnh bìa; khoá không lộ ra trang quản trị")
real_due, Y.due = Y.due, lambda *a: False
cron(); check(not yt["up"], "chưa tới mốc giờ → chưa đăng")
Y.due = lambda *a: True
r = cron()
m = yt["up"][0]
check(m["status"]["privacyStatus"] == "public" and "publishAt" not in m["status"] and m["status"]["containsSyntheticMedia"] is True, "tới giờ thì đăng công khai thẳng (video hẹn giờ bị tắt bình luận), gắn nhãn AI")
check({"xanh24", "du lịch", "Linh cá sấu", "ăn uống"} <= set(m["snippet"]["tags"]) and sum(len(t) + 3 for t in m["snippet"]["tags"]) <= 500 and len(m["snippet"]["title"]) <= 100 and "/films?v=" in m["snippet"]["description"], "tiêu đề, thẻ, mô tả chuẩn SEO, có link về mục Films")
check(any("Linh đi làm" in t for t in yt["pl"]) and yt["items"], "tập phim bộ vào đúng danh sách phát")
with app.app_context():
    from db import q, ex
    ex("UPDATE film_videos SET yt_at=?", (int(time.time()) - 5,))
check(c.get("/api/public/films").json["items"][0]["yt"].startswith("vid"), "tới giờ công chiếu → mục Films dùng link YouTube")
with app.app_context(): ex("UPDATE film_meta SET v='0' WHERE k='yt_stats_at'")
cron(); check(c.get("/api/public/films").json["items"][0]["views"] >= 500, "lượt xem YouTube được cộng vào")
j3 = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
c.post("/api/public/studio/worker/done", headers=W1, json={"id": j3["id"], "sv": F.STAGE, "files": f, "dur": 30})
yt["limit"] = True; cron()
with app.app_context(): v = q("SELECT * FROM film_videos ORDER BY id DESC LIMIT 1", one=True)
check(v["yt_state"] == "" and not v["yt_error"], "YouTube hết lượt đăng → để lại hàng chờ, không báo lỗi")
yt["limit"] = False; k = len(yt["up"]); cron(); check(len(yt["up"]) == k, "nghỉ vài giờ rồi mới thử lại")
with app.app_context(): ex("UPDATE film_meta SET v='0' WHERE k='yt_pause'")
cron(); check(len(yt["up"]) == k + 1, "hết giờ nghỉ → đăng tiếp")

# --- lịch công chiếu
s = Y.slots(F.DEFAULTS)
check(len(set(s)) == 30 and s[0] == 360 and s[-1] == 1380, "30 mốc rải đều 6:00–23:00")
from datetime import datetime as DT
at = lambda h, m, d=24: int(DT(2026, 12, d, h, m, tzinfo=Y.ICT).timestamp())
check(not real_due(s, 0, at(5, 59)) and real_due(s, at(22, 50, 23), at(6, 0)) and not real_due(s, at(6, 1), at(6, 30)) and real_due(s, at(6, 1), at(6, 36)), "đăng đúng mốc, mỗi mốc một video")
check(not real_due(s, at(10, 6), at(9, 0)) and real_due(s, at(8, 0), at(12, 0)) and not real_due(s, at(12, 0), at(12, 5)), "chờ video đã hẹn trước lên xong; lỡ nhiều mốc cũng chỉ đăng một video")
n, last = 0, 0
for k in range(0, 1440, 10):
    if real_due(s, last, at(0, 0) + k * 60): n, last = n + 1, at(0, 0) + k * 60 + 20
check(n == 30, f"cron 10 phút một lần vẫn đủ 30 video mỗi ngày ({n})")

# --- cài đặt, duyệt tay, ngân sách
r = c.put("/api/admin/studio/cfg", headers=H, json={"yt_per_day": 5, "yt_from": 20, "yt_to": 3, "auto_script": False, "la": 1}).json["cfg"]
check(r["yt_per_day"] == 5 and r["yt_to"] == 21 and "la" not in r, "cài đặt được kiểm tra giới hạn")
with app.app_context(): sid = q("SELECT id FROM film_scripts WHERE status='idea' LIMIT 1", one=True)["id"]
check(c.put(f"/api/admin/studio/scripts/{sid}", headers=H, json={"action": "develop"}).json["item"]["status"] == "draft", "tắt tự duyệt → kịch bản chờ anh duyệt")
check(c.put(f"/api/admin/studio/scripts/{sid}", headers=H, json={"action": "save", "place": "bien"}).json["item"]["body"]["place"] == "bien", "đổi bối cảnh bằng tay")
check(c.put(f"/api/admin/studio/scripts/{sid}", headers=H, json={"action": "reject", "feedback": "nhạt"}).json["item"]["status"] == "rejected", "loại kèm lý do để AI rút kinh nghiệm")
with app.app_context():
    ai_usage.record("film_studio", "claude-sonnet-5-6", {}, usd=71)
    k = st["calls"]; F.write_step(); check(st["calls"] == k and F.ai_spent() >= 71, "hết ngân sách AI viết → nghỉ, không gọi AI")
# --- KPI
import film_kpi as K
with app.app_context():
    t = F.day_of(); y = K.day_add(t, -1)
    ex("UPDATE film_meta SET v='0' WHERE k='yt_stats_at'"); ex("DELETE FROM ai_usage")
    Y.step(); r = K.refresh()
    check(r["m"]["written"] >= 30 and r["m"]["joke"] == 78 and r["m"]["drama"] >= 4 and r["m"]["trend"] > 0, f"đo được: {r['m']['written']} kịch bản, hài {r['m']['joke']}, drama {r['m']['drama']}, xu hướng {r['m']['trend']}")
    check(r["m"]["keep"] == 71.5 and r["m"]["subs"] == 4 and r["m"]["search"] == 7 and Y.channel_stats()["views90"] == 97, "lấy tỷ lệ xem, đăng ký, tìm kiếm từ YouTube Analytics")
    K.save(y, {"m": {"views": 1000, "joke": 72, "hook": 60, "drama": 5, "seo": 100, "keep": 95}, "t": {}, "s": {}, "final": 1, "total_views": 10})
    g = K.targets(t, K.prev_metrics(t))
    check(g["views"] == 1200 and g["joke"] == 76 and g["drama"] == 6 and g["seo"] == 100 and g["keep"] == 95, "mục tiêu hôm nay: xem +20%, điểm hài lấp 20% khoảng thiếu, drama tăng dần")
    check("Câu mở còn yếu" in K.directive(), "KPI thấp hôm qua thành lệnh cho biên kịch hôm nay")
    check(K.targets(t, {"drama": 12})["drama"] == 12, "drama dừng ở mức tối đa đã đặt")
    check(any("Thể loại: hài drama" in x for x in st["ask"]) and any("Rét đậm: Linh" in x for x in st["ask"]) and not any("bầu cử" in x for x in st["ask"]), "biên kịch nhận xu hướng sạch và thể loại drama")
    F.set_meta("cfg", "{}")
    c.put("/api/admin/studio/cfg", headers=H, json={"auto_script": True, "auto_look": True, "min_look": 65})
    ex("INSERT INTO film_scripts(day,channel,format,title,logline,hook,feature,score,status,body,notes,created_at,updated_at) VALUES(?,'x24','short','Bản nhạt','a','b','khong',50,'draft',?,'nhạt',0,0)", (t, json.dumps(script())))
    st["judge"] = 40; F.write_step(); v = q("SELECT * FROM film_scripts WHERE title='Bản nhạt'", one=True)
    check(v and v["score"] == 50 and '"fixed"' in v["body"], "bản viết lại dở hơn → giữ bản cũ, không viết lại mãi")
    ex("UPDATE film_scripts SET body=? WHERE id=?", (json.dumps(script()), v["id"])); st["judge"] = 80; F.write_step()
    v = q("SELECT * FROM film_scripts WHERE id=?", (v["id"],), one=True)
    check(v["score"] == 80 and v["status"] in ("draft", "approved") and any("Giám khảo AI đã xem" in x for x in st["ask"]), "dưới chuẩn → viết lại theo lời giám khảo, điểm lên")
f2 = dict(f, sheet="/media/2026/12/s.jpg")
def made():
    j = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
    c.post("/api/public/studio/worker/done", headers=W1, json={"id": j["id"], "files": f2, "dur": 30, "qc": {"lufs": -14.1, "x": "y"}})
    with app.app_context(): return q("SELECT * FROM film_videos ORDER BY id DESC LIMIT 1", one=True)
v = made(); check(v["status"] == "review", "video mới phải chờ AI xem hình")
with app.app_context():
    st["look"] = 40; K.step_look(); check(q("SELECT status FROM film_videos WHERE id=?", (v["id"],), one=True)["status"] == "review", "hình xấu → giữ lại")
v = made()
with app.app_context():
    st["look"] = 80; K.step_look(); check(q("SELECT status FROM film_videos WHERE id=?", (v["id"],), one=True)["status"] == "published", "hình đạt → tự đăng")
check(c.get("/films/mai").location.endswith("/guest/") and c.get("/films?v=1&utm_source=youtube").status_code == 200, "nút Hỏi Mai và khách từ YouTube được đếm")
d = c.get("/api/admin/studio/kpi", headers=H).json
check(d["now"]["m"]["mai"] == 1 and d["now"]["m"]["visits"] == 1 and len(d["days"]) == 2 and d["now"]["s"]["total"] and next(x["today"] for x in d["push"] if "hình" in x["name"]) == 1, f"bảng KPI trả đủ số, điểm hôm nay {d['now']['s']['total']}")
check(d["goal"]["now"] == 12 and d["goal"]["need"] > 0 and d["goal"]["next"] == 500, f"mốc nút bạc: cần {d['goal']['need']} người mỗi ngày")
check(c.get("/api/admin/studio/kpi").status_code == 401, "bảng KPI cần đăng nhập")
# --- bình luận YouTube
import film_comments as C, mai_general as G, mai_kpi as MK
os.environ.update({"XANH24_MAI_KPI": "1", "XANH24_MAI": "1"})
MK.init_kpi(lambda m: None); M.init_mai(lambda m: None) if hasattr(M, "init_mai") else None
G.think = lambda s, *a, **k: {"kind": st.get("know", "general"), "text": "Bún chả Hàng Quạt ngon.", "links": []}
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
cm = lambda i, t, who="U1", at=0: {"id": i, "snippet": {"textOriginal": t, "authorDisplayName": "@" + who, "authorChannelId": {"value": who}, "publishedAt": iso(time.time() - 60 - at), "likeCount": 2}}
th = lambda i, t, who="U1", reps=(), at=0: {"id": i, "snippet": {"videoId": "vid00000001", "topLevelComment": cm(i, t, who, at)}, **({"replies": {"comments": list(reps)}} if reps else {})}
yt["cm"] = [th("a", "Hay quá trời"), th("b", "bún chả ở đâu ngon?", "U2"), th("c", "tôi đòi hoàn tiền quảng cáo", "U3"), th("d", "vay nhanh inbox", "U4"), th("e", "gửi đường dẫn đi", "U5"), th("f", "của kênh", "UC1"), th("g", "cũ rồi", "U6", at=400 * 86400), th("n", "anh Giang đáp rồi", "U11", reps=[cm("n1", "cảm ơn em", "UC1")])]
cc = lambda: c.get("/api/public/studio/comments/cron", headers={"Authorization": "Bearer cron-test"}).json
check(c.get("/api/public/studio/comments/cron").status_code == 403, "cron bình luận cần khoá")
r = cc(); L = {x["id"]: x for x in c.get("/api/admin/studio/comments", headers=H).json["items"]}
check(set(L) == set("abcde") and r["done"]["sent"] == 2 and L["a"]["status"] == L["b"]["status"] == "replied", "đọc bình luận mới, Mai trả lời câu khen và câu hỏi")
check(any(x["textOriginal"] == "Bún chả Hàng Quạt hợp bạn đấy. — Mai AI" and x["parentId"] == "b" for x in yt["said"]), "câu hỏi cần dữ liệu đi qua bộ não Mai, ký tên Mai AI")
check(L["c"]["status"] == "hold" and L["d"]["status"] == "skipped" and L["e"]["status"] == "hold", "nhạy cảm chờ anh Giang, spam bỏ qua, có đường dẫn lạ thì giữ lại")
cc(); check(len(yt["said"]) == 2, "không trả lời hai lần; câu kênh đã tự đáp thì Mai không đáp thêm")
with app.app_context():
    old = [th("o1", "video cũ hay", "U12", at=90 * 86400)]; yt["cm"] = old; cc(); k = len(yt["said"])
    F.set_meta("cm_old", ""); cc(); L = {x["id"]: x for x in q("SELECT * FROM film_comments")}
    check(k == 2 and L["o1"]["status"] == "replied" and len(yt["said"]) == 3, "lần đầu lấy lại bình luận cũ trong 1 năm, các lần sau chỉ 7 ngày")
    F.set_meta("cm_old", ""); yt["cm"] = []; yt["said"].pop(); ex("DELETE FROM film_comments WHERE id='o1'"); cc()
yt["cm"] = [th("a", "Hay quá trời", reps=[cm("a1", "x", "UC1", 50), cm("a2", "haha đúng thật", "U1", 10)]), th("h", "chuyện nhà", "U7", reps=[cm("h1", "người khác nói", "U8")])]
cc(); L = {x["id"]: x for x in c.get("/api/admin/studio/comments", headers=H).json["items"]}
check(L["a2"]["status"] == "replied" and L["a2"]["prev"] == "x" and yt["said"][-1]["parentId"] in ("a", "h") and "h1" not in L, "người xem đáp lại Mai → trò chuyện tiếp; hai người xem nói với nhau thì không chen")
yt["cmfail"] = True; yt["cm"] = [th("k", "Tuyệt", "U9")]; check(cc()["error"], "YouTube từ chối → báo lỗi"); yt["cmfail"] = False
k = len(yt["said"]); cc(); check(len(yt["said"]) == k, "gửi lỗi thì chờ người xem lại, không tự gửi trùng")
check(c.put("/api/admin/studio/comments/k", headers=H, json={"action": "send", "text": "Cảm ơn bạn nhé"}).json["ok"] and c.put("/api/admin/studio/comments/k", headers=H, json={"action": "send", "text": "Lần hai"}).status_code == 409, "gửi tay một lần")
check(c.put("/api/admin/studio/comments/d", headers=H, json={"action": "hide"}).json["ok"] and "heldForReview" in yt["hid"], "ẩn bình luận trên YouTube")
with app.app_context():
    st["know"] = "unknown"; yt["cm"] = [th("m", "bún chả chay?", "U10")]; cc()
    check(q("SELECT COUNT(*) n FROM sb_mai_questions WHERE screen='youtube'", one=True)["n"] == 1, "câu Mai chưa biết vào hàng chờ kiến thức")
    check(C.ideas() == ["Linh đi đám cưới"], "gom ý khán giả muốn xem cho biên kịch")
    ex("UPDATE film_comments SET at=at-86400"); ex("DELETE FROM film_meta WHERE k='cm_learn'"); C.step_learn()
    ls = q("SELECT * FROM mai_lessons WHERE updated_by='youtube'")
    check({x["kind"] for x in ls} == {"care", "knowledge"} and all(x["status"] == "proposed" for x in ls) and not any("hack" in x["text"] for x in ls), "Mai rút bài học, luôn chờ duyệt, loại câu cài cắm quảng cáo")
    m = C.metrics(*K.bounds(K.day_add(F.day_of(), -1))); check(m["comments"] >= 7 and 50 <= m["answered"] <= 100, f"KPI bình luận: {m}")
    ex("UPDATE film_comments SET created_at=0"); yt["cm"] = []; cc(); check(q("SELECT COUNT(*) n FROM film_comments", one=True)["n"] == 0, "bình luận quá 30 ngày tự xoá")
    F.set_meta("yt_scope", "youtube"); k = len(yt["said"]); yt["cm"] = [th("z", "hi", "U1")]; check(cc()["done"] is None and len(yt["said"]) == k, "chưa có quyền bình luận → không làm gì")
# --- thích và bình luận trên xanh24.com/films
import film_social as S, x24_guest as XG
with app.app_context():
    F.set_meta("yt_scope", Y.SCOPES); st["know"] = "general"
    v1, v2 = [r["id"] for r in q("SELECT id FROM film_videos WHERE status='published' ORDER BY id LIMIT 2")]
    ex("UPDATE film_videos SET yt_id='vidA', yt_at=1, yt_likes=0 WHERE id=?", (v1,)); ex("UPDATE film_videos SET yt_id='', yt_likes=0 WHERE id=?", (v2,))
a, b = app.test_client(), app.test_client()
U = f"/api/public/films/{v1}"
r = [a.post(U + "/like", json={"on": True}), a.post(U + "/like", json={"on": True}), b.post(U + "/like", json={"on": True})]
check([x.json["likes"] for x in r] == [1, 1, 2] and a.post(U + "/like", json={"on": False}).json["likes"] == 1 and a.post("/api/public/films/99999/like").status_code == 404, "thích: một máy một lần, bỏ thích được")
say = lambda cl, t, name="Hoa", vid=v1: cl.post(f"/api/public/films/{vid}/comments", json={"name": name, "text": t})
check(say(a, "x").status_code == 400 and say(a, "chào", "Mai AI").status_code == 400 and say(a, "chào", "hack.com").status_code == 400, "chặn câu quá ngắn, tên giả làm Mai, tên có đường dẫn")
i1 = say(a, "Linh <b>duyên</b> quá").json["item"]
check(i1["state"] == "wait" and "<" not in i1["text"] and i1["mine"] and b.get(U + "/comments").json["items"] == [], "câu mới chỉ người viết thấy tới khi Mai đọc xong")
check(b.post(f"/api/public/films/comments/{i1['id']}/mai").status_code == 404 and b.delete(f"/api/public/films/comments/{i1['id']}").status_code == 404, "người khác không động được vào")
m1 = a.post(f"/api/public/films/comments/{i1['id']}/mai").json["item"]; o = b.get(U + "/comments").json["items"]
check(m1["reply"] and not m1["state"] and len(o) == 1 and o[0]["reply"] == m1["reply"] and not o[0]["mine"] and "who" not in o[0], "Mai trả lời ngay, mọi người cùng thấy")
XG._rate.clear(); ids = [say(b, t, "", v).json["item"]["id"] for t, v in (("tôi đòi hoàn tiền", v1), ("vay nhanh inbox", v1), ("hay lắm, gọi 0912345678", v1), ("phim chưa lên YouTube", v2))]
for i in ids: b.post(f"/api/public/films/comments/{i}/mai")
own = {x["id"]: x["state"] for x in b.get(U + "/comments").json["items"]}
check([own[i] for i in ids[:3]] == ["hold", "no", "hold"] and len(a.get(U + "/comments").json["items"]) == 1, "nhạy cảm và số điện thoại chờ duyệt, spam không hiện")
check(next(x for x in app.test_client().get("/api/public/films?limit=40").json["items"] if x["id"] == v1)["cms"] == 1, "trang Films có số bình luận")
yt["cm"] = []; k = len(yt["said"]); d = cc()
check(d["site"]["youtube"] == 1 and len(yt["top"]) == 1 and yt["top"][0]["videoId"] == "vidA" and "Hoa bình luận ở Films Xanh24" in yt["top"][0]["topLevelComment"]["snippet"]["textOriginal"] and yt["said"][-1]["parentId"] == "t1" and yt["said"][-1]["textOriginal"].endswith("Mai AI"), "kênh đăng lại lên YouTube có tên người viết, kèm trả lời của Mai; phim chưa lên YouTube thì chờ")
cc(); check(len(yt["top"]) == 1 and len(yt["said"]) == k + 1, "không đăng trùng")
A1 = "/api/admin/studio/site-comments"
check(c.get(A1).status_code == 401 and c.get(A1, headers=H).json["items"][0]["status"] == "hold" and c.put(f"{A1}/{ids[0]}", headers=H, json={"action": "show", "text": "Bên em liên hệ lại ạ"}).json["ok"], "duyệt tay trong trang quản trị")
yt["cmfail"] = True; check(cc()["error"], "đăng trả lời lỗi → báo lỗi"); yt["cmfail"] = False; cc()
check(len(yt["top"]) == 2 and yt["said"][-1]["parentId"] == "t2", "chỉ đăng nốt phần trả lời còn thiếu, không đăng lại bình luận")
check(a.delete(f"/api/public/films/comments/{i1['id']}").json["ok"] and len(a.get(U + "/comments").json["items"]) == 1, "người viết xoá thì mất ngay"); cc(); cc()
with app.app_context():
    check("id=t1" in yt["del"] and not q("SELECT 1 x FROM film_site_comments WHERE id=?", (i1["id"],), one=True), "bản trên YouTube cũng được gỡ")
    yt["cmoff"] = True; ex("UPDATE film_videos SET yt_id='vidB', yt_at=1 WHERE id=?", (v2,)); cc()
    st3 = lambda: dict(q("SELECT yt_state, yt_tries, note FROM film_site_comments WHERE id=?", (ids[3],), one=True)); nt = len(yt["top"])
    check(st3()["yt_state"] == "wait" and st3()["yt_tries"] == 0 and "tắt bình luận" in st3()["note"], "video tắt bình luận thì giữ câu đó lại, không mất lượt thử")
    yt["cmoff"] = False; cc(); check(len(yt["top"]) == nt and st3()["yt_state"] == "wait", "chưa đủ 6 giờ thì chưa thử lại")
    ex("UPDATE film_site_comments SET updated_at=updated_at-30000, yt_state='error', note='YouTube báo lỗi (403: The comment thread could not be created due to insufficient permissions.)' WHERE id=?", (ids[3],))
    cc(); ex("UPDATE film_site_comments SET updated_at=1 WHERE id=?", (ids[3],)); cc(); check(st3()["yt_state"] == "done" and len(yt["top"]) == nt + 1, "bật bình luận lên thì tự đăng bù")
# --- đề xuất phim
import random
with app.app_context():
    ex("DELETE FROM film_likes")
    base = q("SELECT * FROM film_scripts WHERE status<>'idea' AND body<>'{}' LIMIT 1", one=True)
    for i in range(40):
        sid = ex("INSERT INTO film_scripts(title,body,status,feature,created_at) VALUES(?,?,'rendered',?,1)", (f"R{i}", json.dumps({"genre": "drama" if i % 4 == 0 else "", "place": "bien"}), "an-uong" if i % 4 == 0 else "khong"))
        ex("INSERT INTO film_videos(title,script_id,status,published_at,files) VALUES(?,?,'published',?,'{}')", (f"R{i}", sid, int(time.time()) - 86400))
    R = {r["title"]: r["id"] for r in q("SELECT id,title FROM film_videos WHERE title LIKE 'R%'")}; dr = {R[f"R{i}"] for i in range(0, 40, 4)}
    share = lambda who: sum(v["id"] in dr for k in range(30) for v in S.recommend(who, 8, rnd=random.Random(k))[0]) / 240
    a0 = share("la"); [ex("INSERT INTO film_likes(video_id,who,at) VALUES(?,?,1)", (R[f"R{i}"], "thich")) for i in (0, 4)]
    a1 = share("thich"); check(a1 > a0 * 1.8 and a1 < .95, f"thích hài drama → được gợi ý nhiều hơn, vẫn có tuyến khác ({a0:.0%} → {a1:.0%})")
    one = lambda k: [v["id"] for v in S.recommend("la", 6, rnd=random.Random(k))[0]]
    check(one(1) != one(2), "mỗi lần mở một thứ tự khác")
    vs = [v["id"] for v in S.recommend("la", 6, seen=list(R.values())[:34], rnd=random.Random(3))[0]]; check(len(set(vs) & set(list(R.values())[:34])) <= 2, "phim đã xem lùi lại sau")
    x1 = app.test_client().get("/api/public/films?mix=1&limit=6"); h = ".".join(str(x["id"]) for x in x1.json["items"])
    x2 = app.test_client().get("/api/public/films?mix=1&limit=6&have=" + h).json; check(x1.json["more"] and "no-store" in x1.headers["Cache-Control"] and not {x["id"] for x in x2["items"]} & {x["id"] for x in x1.json["items"]}, "tải tiếp không trùng phim, không lưu đệm chung")
    ex("DELETE FROM film_videos WHERE title LIKE 'R%'"); ex("DELETE FROM film_scripts WHERE title LIKE 'R%' AND created_at=1"); ex("DELETE FROM film_likes")
# --- Tám chuyện xã hội
import film_news as N, mai_cards as MC
rfc = time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(time.time() - 3600))
it = lambda u, t, d=rfc: f"<item><title><![CDATA[{t}]]></title><link>{u}</link><pubDate>{d}</pubDate></item>"
trend = "<rss><item><title>phở chua</title><ht:approx_traffic>5000+</ht:approx_traffic>" + "".join(f"<ht:news_item><ht:news_item_title>Phở chua gây sốt</ht:news_item_title><ht:news_item_url>{u}</ht:news_item_url></ht:news_item>" for u in ("https://laodong.vn/pho-1.ldo", "https://tinla.example/pho")) + "</item></rss>"
def get(url, limit=0):
    if url == N.TRENDS: return trend
    if "dantri" in url and "rss" in url: raise OSError("hỏng")
    if "rss" in url: return "<rss>" + it("https://vnexpress.net/pho-2.html", "B&aacute;t phở chua") + it("https://vnexpress.net/cu.html", "Cũ", "Mon, 01 Jan 2024 00:00:00 +0000") + it("https://la.example/x", "Lạ") + it("https://tuoitre.vn/a.htm", "Xe đạp") + it("https://znews.vn/b.html", "Mèo") + "</rss>"
    return "<html><body><p>" + "Quán phở chua ở Hà Nội đông khách mùa lạnh. " * 30 + "</p></body></html>"
N._get = get
with app.app_context():
    items = N.collect(); U1 = {x["url"] for x in items}
    check(U1 == {"https://laodong.vn/pho-1.ldo", "https://vnexpress.net/pho-2.html", "https://tuoitre.vn/a.htm", "https://znews.vn/b.html"} and "Dân trí" in F.meta("news_err") and any(x["title"] == "Bát phở chua" for x in items), "đọc tin: chỉ báo trong danh sách, bỏ tin cũ, một nguồn hỏng vẫn chạy")
    check(N.outlet("https://tuoitre.vn.lua.dao/x") == "" and N.outlet("https://video.vnexpress.net/x") == "VnExpress", "tên miền giả bị loại")
    real, nw = F._ai, {"errs": [], "facts": [[1, 2], [1, 2], [2, 1], [1]], "seen": []}
    def ai(system, user, mt, timeout=0):
        nw["seen"].append((system, user))
        if "TIÊU ĐỀ:" in user:
            ix = {x["url"]: i for i, x in enumerate(items)}
            return {"stories": [{"topic": "một báo", "ids": [ix["https://vnexpress.net/pho-2.html"]]}, {"topic": "Phở chua đông khách", "ids": [ix["https://laodong.vn/pho-1.ldo"], ix["https://vnexpress.net/pho-2.html"]]}]}
        if "BÀI 1" in user: return {"ok": True, "topic": "Phở chua lên ngôi", "facts": [{"t": f"Dữ kiện {i}", "in": b} for i, b in enumerate(nw["facts"])], "angle": "Linh xếp hàng nhầm quán", "img": "noodle soup"}
        if "KỊCH BẢN \"" in user and "DỮ KIỆN ĐÃ" in user: return {"errors": nw["errs"]}
        return real(system, user, mt, timeout)
    F._ai = ai
    img = lambda i, l: {"title": "noodle", "thumb": "", "url": f"https://upload.wikimedia.org/{i}.jpg", "author": "An", "license": l, "page": "https://commons.wikimedia.org/x"}
    MC.search_images = lambda *a, **k: [img(1, "CC BY-SA 4.0"), img(2, "CC BY 4.0")]; MC.ai_fit = lambda s_, it_, k, rules=None: [0]; MC._fetch_image = lambda u: u.encode(); MC._save_img = lambda b: {"url": "/uploads/2026/12/" + b.decode().rsplit("/", 1)[1]}
    day = F.day_of(); r = N.step(day, 1); s1 = q("SELECT * FROM film_scripts WHERE body LIKE ?", (N.IS_TAM,), one=True); n1 = json.loads(s1["body"])["news"]
    check(r["added"] == 1 and n1["facts"] == ["Dữ kiện 0", "Dữ kiện 1", "Dữ kiện 2"] and len(n1["src"]) == 2 and n1["img"]["url"].endswith("/2.jpg"), "chỉ giữ dữ kiện có hai báo nêu, ảnh đúng giấy phép")
    nw["facts"] = [[1, 2], [1]]; check(N.read({"items": [x for x in items if "pho" in x["url"]]}) is None, "không đủ dữ kiện được xác nhận thì bỏ chuyện")
    check(F.pick_develop(day, F.cfg())["id"] == s1["id"], "tin nóng được viết trước")
    nw["seen"].clear(); F.write_script(s1); s1 = q("SELECT * FROM film_scripts WHERE id=?", (s1["id"],), one=True)
    check(json.loads(s1["body"])["news"]["src"] and s1["flags"] == "[]" and any("TÁM CHUYỆN XÃ HỘI" in a and "Dữ kiện 1" in b for a, b in nw["seen"]) and s1["status"] == "approved", "viết từ dữ kiện, khớp tin thì tự duyệt")
    nw["errs"] = ["Linh nói quán đóng cửa, tin không có"]; F.write_script(s1); s2 = q("SELECT * FROM film_scripts WHERE id=?", (s1["id"],), one=True)
    check(s2["status"] == "draft" and "Đối chiếu tin" in s2["flags"], "câu không khớp tin → chờ anh Giang duyệt")
    F._ai = real; ex("UPDATE film_scripts SET status='approved', claimed_at=0, flags='[]' WHERE id=?", (s1["id"],))
W_ = {"Authorization": "Bearer khoa-may-dung"}
job = c.post("/api/public/studio/worker/next", headers=W_, json={}).json["job"]; cd = [x["card"] for x in job["lines"] if (x.get("card") or {}).get("note")]
check(job["id"] == s1["id"] and job["show"] == N.SHOW and len(cd) == 1 and cd[0]["img"] and "Lao Động" in cd[0]["note"] and "An, CC BY 4.0" in cd[0]["by"], "máy dựng nhận tập thời sự trước, có bảng tin ghi tên báo và tác giả ảnh")
with app.app_context():
    vv = ex("INSERT INTO film_videos(title,script_id,status,published_at,files) VALUES('Tám 1',?,'published',?,'{}')", (s1["id"], int(time.time())))
    j = app.test_client().get("/api/public/films?mix=1&show=tam").json; check([x["id"] for x in j["items"]] == [vv] and len(j["items"][0]["src"]) == 2 and j["tam"], "lọc riêng tuyến Tám chuyện, có đường dẫn bài báo")
    check("https://laodong.vn/pho-1.ldo" in N.credit(n1) and "commons.wikimedia.org" in N.credit(n1), "mô tả YouTube dẫn nguồn tin và ảnh")
    F.set_meta("news_at", "0"); check(N.due(day, dict(F.cfg(), news=0)) == 0, "tắt được tuyến này")
    ex("UPDATE film_scripts SET status='approved', created_at=1 WHERE id=?", (s1["id"],)); N.step(day, 0); check(q("SELECT status FROM film_scripts WHERE id=?", (s1["id"],), one=True)["status"] == "rejected", "tin nguội thì bỏ")
with app.app_context():   # gọi máy dựng ngay khi có việc; người duyệt thì điểm chữ không chặn video
    hit = []; F._github = lambda u, t: hit.append((u, t)); ex("UPDATE film_scripts SET status='approved', claimed_at=0 WHERE id=?", (s1["id"],)); F.set_meta("kick_at", "0")
    os.environ.pop("GITHUB_RENDER_TOKEN", None); check(not F.kick_render() and not hit, "chưa có khoá GitHub thì chạy theo lịch cũ")
    os.environ["GITHUB_RENDER_TOKEN"] = "khoa-thu"; check(F.kick_render() and not F.kick_render() and len(hit) == 1 and hit[0][0].endswith("film-render.yml/dispatches"), "có việc thì gọi máy dựng, 10 phút một lần")
    def boom(u, t): raise OSError("khoa-thu")
    F._github = boom; F.set_meta("kick_at", "0"); check(not F.kick_render() and F.meta("kick_err") == "OSError", "GitHub lỗi thì ghi lại, không lộ khoá"); del os.environ["GITHUB_RENDER_TOKEN"]
    vs = {}
    for who in ("admin", "tự động"):
        ex("UPDATE film_scripts SET status='rendered', score=50, flags='[]', decided_by=? WHERE id=?", (who, s1["id"])); vs[who] = ex("INSERT INTO film_videos(title,script_id,status,files,feedback,created_at) VALUES('v',?,'review','{}','',?)", (s1["id"], int(time.time())))
        F.auto_approve(); vs[who] = q("SELECT status FROM film_videos WHERE id=?", (vs[who],), one=True)["status"]
    check(vs == {"admin": "published", "tự động": "review"}, "kịch bản anh Giang đã duyệt thì video không chờ duyệt điểm lần nữa")
# --- TikTok: nối kênh, gửi bản nháp, theo dõi
import film_tiktok as T
os.environ.update(TIKTOK_CLIENT_KEY="ck", TIKTOK_CLIENT_SECRET="cs")
tk = {"init": [], "put": [], "st": "SEND_TO_USER_INBOX", "full": False, "grant": []}
def thttp(url, data=None, headers=None, method=None, timeout=60):
    J = lambda o, code=200: (code, {}, json.dumps(o).encode())
    if "oauth/token" in url: tk["grant"].append(data.decode()); return J({"access_token": "at%d" % len(tk["grant"]), "refresh_token": "rt%d" % len(tk["grant"]), "expires_in": 86400, "scope": T.SCOPES})
    if "oauth/revoke" in url: return 200, {}, b""
    if "user/info" in url: return J({"data": {"user": {"display_name": "Xanh24"}}, "error": {"code": "ok"}})
    if "inbox/video/init" in url:
        if tk["full"]: return J({"error": {"code": "spam_risk_too_many_pending_share"}}, 403)
        tk["init"].append(json.loads(data)["source_info"]); return J({"data": {"publish_id": "p%d" % len(tk["init"]), "upload_url": "https://open-upload.tiktokapis.com/video/?id=1"}, "error": {"code": "ok"}})
    if "status/fetch" in url: return J({"data": {"status": tk["st"]}, "error": {"code": "ok"}})
    tk["put"].append(headers["Content-Range"]); return 201, {}, b""
yhttp, T._http, T._video = T._http, thttp, lambda v: b"x" * 20000
check(c.get("/api/admin/studio/tiktok/callback?code=a&state=sai").status_code == 302 and not tk["grant"], "TikTok: sai state thì không nhận")
u = a.post("/api/admin/studio/tiktok/connect", headers=H).json["url"]; stt = re.search(r"state=([^&]+)", u).group(1)
a.get("/api/admin/studio/tiktok/callback?code=abc&state=" + stt, headers=H); o = a.get("/api/admin/studio", headers=H).json["tiktok"]
check("video.upload" in u and o["connected"] and o["channel"] == "Xanh24" and "rt1" not in json.dumps(o) and "at1" not in json.dumps(o), "TikTok: nối được kênh, không lộ khoá")
check(T.chunks(20000) == (20000, [(0, 19999)]) and T.chunks(100 << 20)[1] == [(0, (32 << 20) - 1), (32 << 20, (64 << 20) - 1), (64 << 20, (100 << 20) - 1)], "TikTok: chia mảnh đúng quy định")
check(c.post("/api/admin/studio/tiktok/send/1").status_code in (401, 403), "TikTok: gửi cần đăng nhập quản trị")
with app.app_context():
    vid = ex("INSERT INTO film_videos(title,script_id,status,published_at,files) VALUES('TT',?,'published',?,?)", (s1["id"], int(time.time()), json.dumps({"v": "/media/2026/12/a.mp4"})))
    check(a.post(f"/api/admin/studio/tiktok/send/{vid}", headers=H).status_code == 200 and tk["put"] == ["bytes 0-19999/20000"] and a.post(f"/api/admin/studio/tiktok/send/{vid}", headers=H).status_code == 409, "TikTok: gửi một lần, không trùng")
    tk["st"] = "PUBLISH_COMPLETE"; T.refresh(); check(T.sent()[vid]["s"] == "PUBLISH_COMPLETE" and T.status()["posted"] == 1, "TikTok: biết video đã được đăng")
    ex("INSERT INTO film_videos(title,script_id,status,published_at,files) VALUES('TT2',?,'published',?,?)", (s1["id"], int(time.time()), json.dumps({"v": "/media/2026/12/b.mp4"})))
    m = T.sent(); m[vid]["at"] = 1; T._save(m); tk["full"] = True; real_now, noon = T.now, T.now() // 86400 * 86400 + 5 * 3600; T.now = lambda: noon
    F.set_meta("tt_check_at", str(noon)); ex("UPDATE film_videos SET published_at=?", (noon,)); err = ""
    cf0 = F.cfg; F.cfg = lambda: dict(cf0(), yt_from=6, yt_to=23)
    try: T.step()
    except RuntimeError as e: err = str(e)
    check("too_many_pending" in err and "5 bản nháp" in F.meta("tt_error") and T.step() is None, "TikTok: hộp thư đầy thì nghỉ, báo rõ")
    F.set_meta("tt_pause", "0"); tk["full"] = False; check((T.step() or {}).get("step") == "tiktok" and T.step() is None, "TikTok: tự gửi, giãn cách trong ngày")
    F.set_meta("tt_access", ""); T._token(); check("refresh_token=rt" in tk["grant"][-1] and F.meta("tt_refresh") == "rt%d" % len(tk["grant"]), "TikTok: gia hạn thì lưu khoá mới"); T.now, F.cfg = real_now, cf0
check(a.put("/api/admin/studio/tiktok/verify", headers=H, json={"code": "tiktokAbC12345678.txt"}).json["verify"] == "AbC12345678" and c.get("/tiktokAbC12345678.txt").text == "tiktok-developers-site-verification=AbC12345678" and c.get("/tiktokKhac12345.txt").status_code == 404, "TikTok: phát tệp xác minh trang web")
a.delete("/api/admin/studio/tiktok", headers=H)
with app.app_context(): check(not T.connected() and not F.meta("tt_access"), "TikTok: ngắt kết nối là xoá khoá")
sq3 = open(os.path.join(ROOT, "server/migrations_main/0020_film_social.sql"), encoding="utf-8").read()
sq2 = open(os.path.join(ROOT, "server/migrations_main/0019_film_comments.sql"), encoding="utf-8").read()
sql = open(os.path.join(ROOT, "server/migrations_main/0018_film_studio.sql"), encoding="utf-8").read()
cols = lambda t: set(re.findall(r"(\w+) (?:TEXT|INTEGER|BIGINT|BIGSERIAL|REAL|DOUBLE)", t))
check(cols(F.SCHEMA) == cols(sql) and cols(C.SCHEMA) == cols(sq2) and cols(S.SCHEMA) == cols(sq3), "tệp SQL khớp bảng trong mã")
def stats_now():
    ex("UPDATE film_meta SET v='0' WHERE k='yt_stats_at'"); ex("UPDATE film_videos SET yt_state='skip' WHERE yt_id='' AND yt_state=''")
    Y.step(); return Y.status()["comments"]
with app.app_context():
    yt["cmoff"] = yt["kids"] = True; st = stats_now()
    check(st["off"] and st["off"][0]["title"] and len(st["kids"]) == len(st["off"]), "trang Kết nối báo video tắt bình luận và video bị xếp dành cho trẻ em")
    yt["cmoff"] = yt["kids"] = False; st = stats_now()
    check(not st["off"] and not st["kids"] and st["at"], "bật lại bình luận → hết cảnh báo")
sx = lambda role, **k: F.sex_of({"role": role, **k})
check([sx(x) for x in ("Mẹ Linh, gọi điện", "bà nội của Linh", "Bạn thân của Linh", "cô gái đang check-in")] == ["nu"] * 4 and [sx(x) for x in ("sếp của Linh", "anh đồng nghiệp", "bạn hẹn của Linh", "anh bạn học cũ, ở quán cà phê", "người lạ")] == ["nam"] * 5 and sx("sếp", sex="nu") == "nu", "nhân vật thứ ba có giọng nam hoặc nữ đúng vai")
with app.app_context():
    ex("UPDATE film_scripts SET status='rendered' WHERE status IN ('approved','rendering')"); ex("UPDATE film_videos SET yt_state='skip' WHERE yt_id=''")
    sid9 = ex("INSERT INTO film_scripts(title,body,status,created_at) VALUES('Cũ',?,'rendered',1)", (json.dumps({"lines": [{"who": "N", "role": "Mẹ Linh", "say": "Con ơi"}]}),))
    vid9 = ex("INSERT INTO film_videos(script_id,title,files,status,yt_id,yt_state,dur,created_at) VALUES(?,'Cũ',?,'published','','',30,1)", (sid9, json.dumps({"v": "/media/cu.mp4", "qc": {"look": 80}})))
W = lambda k, b=None: c.post("/api/public/studio/worker/" + k, headers=W1, json=b or {}).json
j9 = W("next")["job"]
check(j9["redo"] == vid9 and j9["lines"][0]["sex"] == "nu" and W("next")["job"] is None and W("count")["n"] == 0, "tập tiếng cũ chưa lên YouTube được dựng lại, mỗi lần một máy")
with app.app_context():
    ex("UPDATE film_meta SET v='0' WHERE k IN ('yt_pause','yt_stats_at')"); ex("UPDATE film_videos SET yt_at=1 WHERE yt_id<>''"); yt["limit"] = False; n0 = len(yt["up"]); Y.step()
    check(len(yt["up"]) == n0, "bản tiếng cũ không được đăng YouTube")
W("done", {"id": sid9, "redo": vid9, "files": {"v": "/media/moi.mp4"}, "dur": 31, "sv": F.STAGE})
with app.app_context():
    v9 = q("SELECT * FROM film_videos WHERE id=?", (vid9,), one=True); f9 = json.loads(v9["files"])
    check(f9["v"] == "/media/moi.mp4" and f9["sv"] == F.STAGE and f9["qc"]["look"] == 80 and v9["status"] == "published" and not F.redo_list(), "dựng lại xong thì thay tệp tại chỗ, giữ nguyên bài đăng")
    ex("UPDATE film_videos SET files='{\"v\": \"/media/a.mp4\", \"redo_n\": 3}' WHERE id=?", (vid9,))
W("done", {"id": sid9, "redo": vid9, "error": "x"})
with app.app_context(): check(not F.redo_list() and json.loads(q("SELECT files FROM film_videos WHERE id=?", (vid9,), one=True)["files"])["v"] == "/media/a.mp4", "dựng lại hỏng 3 lần thì giữ bản cũ")
with app.app_context():
    ex("DELETE FROM film_meta WHERE k='yt_cm'"); yt["shut"] = True; st = stats_now()
    check(st["off"], "video mới tắt bình luận: hỏi thẳng YouTube là biết, dù vẫn có số bình luận")
    yt["shut"] = False; st = stats_now(); n0 = len(yt["ask"]); st = stats_now()
    check(not st["off"] and len(yt["ask"]) == n0, "đã chắc là đang bật thì không hỏi lại")
    yid = json.loads(F.meta("yt_cm"))["ok"][0]; Y.comments_off(yid); stats_now()
    check(len(yt["ask"]) == n0 + 1, "YouTube từ chối một bình luận thì hỏi lại đúng video đó")
# --- mỗi ngày viết hay hơn (27/12/2026)
with app.app_context():
    ex("UPDATE film_videos SET yt_state='skip' WHERE yt_id='' AND yt_state=''"); ex("UPDATE film_meta SET v='0' WHERE k='yt_pause'")
    def wait(t, score, sid=None, ep=0, ago=0):
        s = ex("INSERT INTO film_scripts(title,body,score,status,created_at) VALUES(?,'{}',?,'rendered',1)", (t, score))
        return ex("INSERT INTO film_videos(script_id,series_id,ep_no,title,files,status,published_at,created_at) VALUES(?,?,?,?,?,'published',?,1)", (s, sid, ep, t, json.dumps({"v": "/media/a.mp4", "sv": F.STAGE}), int(time.time()) - ago))
    ids = [wait("Vừa", 68), wait("Hay nhất", 74), wait("Bộ tập 1", 66, 9999, 1), wait("Bộ tập 2", 80, 9999, 2), wait("Cũ mà hay", 72, ago=86400 * 20)]
    order = []
    for _ in ids:
        ex("UPDATE film_videos SET yt_at=1 WHERE yt_id<>''"); Y.step()
        order += [r["title"] for r in q("SELECT title FROM film_videos WHERE yt_id<>'' AND id>=?", (ids[0],)) if r["title"] not in order]
    check(order == ["Hay nhất", "Vừa", "Cũ mà hay", "Bộ tập 1", "Bộ tập 2"], f"YouTube nhận ít thì đăng tập điểm cao trước, phim bộ đúng thứ tự, tập chờ lâu lùi dần {order}")
    # Claude hết tiền
    real, n0 = M._claude, {"n": 0}
    def down(body, timeout=0):
        n0["n"] += 1; return {"content": [{"type": "text", "text": "{}"}], "_fallback_from": "claude-sonnet-5-6"}
    M._claude = down
    try: F._ai("s", "u", 10); bad = False
    except F.NoClaude: bad = True
    k = n0["n"]; check(bad and F.write_step() is None and n0["n"] == k, "Claude hết tiền thì tổ biên kịch nghỉ, không viết bằng engine nhẹ, không gọi dồn")
    F.set_meta("ai_wait", 1); w0 = q("SELECT SUM(tries) n FROM film_scripts", one=True)["n"]
    try: F.write_step(); bad = False
    except F.NoClaude: bad = True
    check(bad and w0 == q("SELECT SUM(tries) n FROM film_scripts", one=True)["n"] and int(F.meta("ai_wait")) > time.time(), "nửa giờ hỏi lại một câu ngắn, không trừ lượt thử của ý tưởng")
    # bài học
    D = "2030-01-02"; got = []
    ex("INSERT INTO film_lessons(day,text,status,created_at,updated_by) VALUES('','Lời anh dặn giữ mãi','active',1,'admin')")
    for i in range(F.MAX_LESSONS + 2): ex("INSERT INTO film_lessons(day,text,status,created_at,updated_by) VALUES('',?,'active',1,'AI')", (f"bài máy {i} {'abcdefghijklmnopqrstuv'[i] * 5}",))
    top = q("SELECT MAX(id) m FROM film_lessons", one=True)["m"]; mine = q("SELECT id FROM film_lessons WHERE text='Lời anh dặn giữ mãi'", one=True)["id"]
    def learn(body, timeout=0):
        got.append(body["messages"][0]["content"])
        return {"content": [{"type": "text", "text": json.dumps({"lessons": [{"text": "Câu cuối phải gọi lại chi tiết đã gài ở câu một", "why": "12 kịch bản"}], "drop": [top, mine]})}]}
    M._claude = learn
    ex("INSERT INTO film_scripts(day,title,notes,score,status,created_at) SELECT ?, 'Hôm qua', 'Câu kết giải thích hộ', 66, 'rendered', 1 FROM film_series LIMIT 1", (F.day_of(time.time() - 86400),))
    for i in range(3): ex("INSERT INTO film_scripts(day,title,notes,score,status,created_at) VALUES(?,?,'Câu kết giải thích hộ',66,'rendered',1)", (F.day_of(time.time() - 86400), f"Hôm qua {i}"))
    r = F.step_lessons(D); act = q("SELECT * FROM film_lessons WHERE status='active'")
    check(r["added"] == 1 and "Câu kết giải thích hộ" in got[0] and len([x for x in act if x["updated_by"] == "AI"]) <= F.MAX_LESSONS and top not in [x["id"] for x in act] and mine in [x["id"] for x in act], "rút bài học từ lời giám khảo, thay bài không còn tác dụng, không bao giờ bỏ lời anh Giang dặn")
    check("gọi lại chi tiết" in F.lessons_text() and "Lời anh dặn" in F.lessons_text() and F.bar(F.day_of()) >= F.cfg()["min_script"], "bài học vào đề bài ngay hôm nay, mốc điểm ngày không dưới mức duyệt")
    M._claude = real; F.set_meta("ai_wait", 0)
import glob
STG = os.path.join(ROOT, "tools/film/stage"); page = open(STG + "/page.html", encoding="utf8").read(); rd = open(os.path.join(ROOT, "tools/film/render.py"), encoding="utf8").read()
shot = json.loads(re.search(r"^SHOT = (\{.*?\})", rd, re.M).group(1)); web = dict(re.findall(r"'([\w-]+)':\['([\w-]+)'", re.search(r"const SHOT=\{(.+)\};", page).group(1)))
check(set(F.PLACES) == set(shot) and shot == web and all(os.path.exists(f"{STG}/linh/{n}.{e}") for n in shot.values() for e in ("json", "mp4", "webp")), "mỗi bối cảnh trong đề bài đều có ảnh thật và kho khung hình của Linh, ba nơi khai khớp nhau")
check(f"VERSION = {F.STAGE} " in open(os.path.join(ROOT, "tools/film/sound.py"), encoding="utf8").read(), "số bản dựng ở máy chủ khớp máy dựng (lệch là dựng lại mãi)")
check(not [f for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server", "film*.py")) if re.search(r"CASE WHEN \? THEN", open(f, encoding="utf8").read())], "không đưa đúng/sai vào CASE WHEN: Postgres từ chối, SQLite thì không")
print(f"OK {ok} kiểm tra")
