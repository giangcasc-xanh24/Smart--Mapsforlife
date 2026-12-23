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
app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# --- AI giả
W = "phở bún xôi chè nem mưa nắng xe ví áo giày sếp họp mèo chó cây đèn quạt thang máy chợ tết quà thư điện nước".split()
st = {"n": 0, "forms": set(), "bad": False, "calls": 0}
def script():
    st["n"] += 1
    ls = [{"who": "LM"[i % 2], "say": f"Câu số {i} kể về {W[st['n'] % len(W)]} và {W[i]} nghe rất là vui tai luôn nhé.", "cap": "Câu này|vui lắm", "react": "c" if i == 3 else "", **({"card": {"emoji": "🧾", "title": "Hoá đơn", "items": ["1 cốc"]}} if i == 2 else {})} for i in range(9)]
    if st["bad"]:
        ls[0]["say"] += " Mua bitcoin đi."
    return {"title": f"Tập {W[st['n'] % len(W)]} {st['n']}", "descr": "Chuyện vui.", "tags": ["ăn uống", "phố cổ"], "place": "pho-co", "lines": ls, "clip": [2, 5], "score": 78, "note": "ổn"}
def fake(body, timeout=0):
    st["calls"] += 1
    u = body["messages"][0]["content"]
    if '"ideas":[' in u:
        n = int(re.search(r"Nghĩ (\d+) ý", u).group(1))
        out = {"ideas": [{"title": f"{W[(st['calls'] * 7 + i) % len(W)]} {st['calls']}{i} {W[i % len(W)]}", "logline": f"Chuyện {st['calls']}x{i} {W[(i * 3) % len(W)]} {W[(i * 5 + st['calls']) % len(W)]} lật ngược bất ngờ", "hook": "Ơ!", "feature": "an-uong", "channel": "linh" if i % 5 == 0 else "x24", "format": "short"} for i in range(n)]}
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
yt = {"up": [], "brand": None, "banner": 0, "pl": [], "items": [], "limit": False}
def http(url, data=None, headers=None, method=None, timeout=60):
    J = lambda o, h=None, code=200: (code, h or {}, json.dumps(o).encode())
    if "oauth2.googleapis.com/token" in url: return J({"access_token": "tk", "refresh_token": "rt"})
    if "channelBanners" in url: yt["banner"] = len(data); return J({"url": "https://b"})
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
    if "videos?part=statistics" in url: return J({"items": [{"id": i, "statistics": {"viewCount": "500", "likeCount": "9"}} for i in url.split("id=")[1].split(",")]})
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
f = {"v": "/media/2026/12/a.mp4", "kv": "/media/2026/12/k.mp4", "poster": "/media/2026/12/p.jpg"}
check(c.post("/api/public/studio/worker/done", headers=W1, json={"id": j["id"], "files": f, "dur": 41.2}).json["ok"], "dựng xong báo về")
j2 = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
c.post("/api/public/studio/worker/done", headers=W1, json={"id": j2["id"], "error": "ffmpeg"})
check(c.post("/api/public/studio/worker/count", headers=W1).json["n"] == 29, "dựng lỗi → trả về hàng chờ")
it = c.get("/api/public/films").json["items"]
check(len(it) == 1 and it[0]["v"] == f["v"] and not it[0]["yt"], "video tự duyệt → hiện ở mục Films")
check(all(c.get(u).status_code == 200 for u in ("/films", "/phim-ngan", "/chinh-sach-bao-mat")), "trang /films và chính sách bảo mật mở được")
check([x["qr"] for x in c.get("/api/public/films/kiosk").json["items"]], "màn chờ kiosk có đoạn trích kèm mã QR")

# --- YouTube
cron(); check(not yt["up"], "chưa nối kênh → không đăng")
u = c.post("/api/admin/studio/youtube/connect", headers=H).json["url"]
check("auth%2Fyoutube&" in u and "access_type=offline" in u, "xin quyền quản lý kênh dài hạn")
c.get("/api/admin/studio/youtube/callback?state=sai&code=1")
check(not c.get("/api/admin/studio", headers=H).json["youtube"]["connected"], "sai mã phiên → không nối")
u = c.post("/api/admin/studio/youtube/connect", headers=H).json["url"]
c.get("/api/admin/studio/youtube/callback?code=1&state=" + re.search(r"state=([^&]+)", u).group(1))
y = c.get("/api/admin/studio", headers=H).json["youtube"]
check(y["connected"] and y["channel"] == "Xanh24" and not y["setup"]["fail"], "nối kênh xong tự cấu hình: " + ", ".join(y["setup"]["done"]))
ch = yt["brand"]["brandingSettings"]["channel"]
check(ch["country"] == "VN" and ch["defaultLanguage"] == "vi" and ch["unsubscribedTrailer"] == "abc" and all(k in ch["keywords"] for k in Y.KEYWORDS) and len(ch["keywords"]) <= 500 and len(ch["description"]) <= 1000, "từ khoá anh giao có đủ, mô tả trong giới hạn, giữ video giới thiệu cũ")
check(yt["banner"] > 50000 and "rt" not in json.dumps(y), "có ảnh bìa; khoá không lộ ra trang quản trị")
r = cron()
m = yt["up"][0]
check(m["status"]["privacyStatus"] == "private" and m["status"]["publishAt"] and m["status"]["containsSyntheticMedia"] is True, "đăng theo lịch, gắn nhãn AI")
check({"xanh24", "du lịch", "Linh cá sấu", "ăn uống"} <= set(m["snippet"]["tags"]) and sum(len(t) + 3 for t in m["snippet"]["tags"]) <= 500 and len(m["snippet"]["title"]) <= 100 and "/films?v=" in m["snippet"]["description"], "tiêu đề, thẻ, mô tả chuẩn SEO, có link về mục Films")
check(any("Linh đi làm" in t for t in yt["pl"]) and yt["items"], "tập phim bộ vào đúng danh sách phát")
with app.app_context():
    from db import q, ex
    ex("UPDATE film_videos SET yt_at=?", (int(time.time()) - 5,))
check(c.get("/api/public/films").json["items"][0]["yt"].startswith("vid"), "tới giờ công chiếu → mục Films dùng link YouTube")
with app.app_context(): ex("UPDATE film_meta SET v='0' WHERE k='yt_stats_at'")
cron(); check(c.get("/api/public/films").json["items"][0]["views"] >= 500, "lượt xem YouTube được cộng vào")
j3 = c.post("/api/public/studio/worker/next", headers=W1).json["job"]
c.post("/api/public/studio/worker/done", headers=W1, json={"id": j3["id"], "files": f, "dur": 30})
yt["limit"] = True; cron()
with app.app_context(): v = q("SELECT * FROM film_videos ORDER BY id DESC LIMIT 1", one=True)
check(v["yt_state"] == "" and not v["yt_error"], "YouTube hết lượt đăng → để lại hàng chờ, không báo lỗi")
yt["limit"] = False; k = len(yt["up"]); cron(); check(len(yt["up"]) == k, "nghỉ vài giờ rồi mới thử lại")
with app.app_context(): ex("UPDATE film_meta SET v='0' WHERE k='yt_pause'")
cron(); check(len(yt["up"]) == k + 1, "hết giờ nghỉ → đăng tiếp")

# --- lịch công chiếu
s = Y.slots(F.DEFAULTS)
check(len(set(s)) == 30 and s[0] == 360 and s[-1] == 1380, "30 mốc rải đều 6:00–23:00")
t0, tk = 1798000000, set()
for _ in range(60): tk.add(Y.next_slot(s, tk, t0))
check(len(tk) == 60 and None not in tk and min(tk) > t0 + 1200, "60 video không trùng giờ")
for _ in range(80): tk.add(Y.next_slot(s, tk, t0))
check(None in tk, "kín 3 ngày → chờ, không xếp quá xa")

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
sql = open(os.path.join(ROOT, "server/migrations_main/0018_film_studio.sql"), encoding="utf-8").read()
cols = lambda t: set(re.findall(r"(\w+) (?:TEXT|INTEGER|BIGINT|BIGSERIAL|REAL|DOUBLE)", t))
check(cols(F.SCHEMA) == cols(sql), "tệp SQL khớp bảng trong mã")
print(f"OK {ok} kiểm tra")
