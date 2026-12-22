"""Rà soát quảng cáo tải lên (server/ad_review.py): che logo AI, rà nội dung, tự duyệt. AI được giả lập: "thấy" logo bằng cách tìm điểm ảnh
trắng tinh trong chính ảnh được gửi đi, nên toạ độ, phóng to, che thử và rà lại đều chạy thật.
Luồng đối tác chạy thêm khi có TEST_PARTNER_PG_URL (CSDL đã chạy server/migrations_partner/*.sql)."""
import base64, io, json, os, subprocess, sys, tempfile, uuid
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
PG = os.environ.get("TEST_PARTNER_PG_URL", "").strip()
os.environ.update(XANH24_DATA_DIR=tmp, XANH24_DB=os.path.join(tmp, "t.db"), XANH24_ADMIN_PASSWORD="Admin@2026x", XANH24_AD_REVIEW="1", CRON_SECRET="cr0n")
os.environ.pop("DATABASE_URL_PARTNER", None)
if PG:
    os.environ["DATABASE_URL_PARTNER"] = PG
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import numpy as np
from PIL import Image, ImageDraw
from app import create_app
import ad_marks, ad_review as ar, auth, db

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# ---- AI giả
calls, flags, title = [], [], {"ok": True, "why": ""}
blind = {"left": False, "err": ""}
def white(im):
    a = np.asarray(im.convert("RGB")).min(2) > 246
    ys, xs = np.where(a)
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) > 12 else None
def fake(content, schema, effort="medium", timeout=90, key="ads"):
    calls.append((sorted(schema["properties"]), " ".join(x["text"] for x in content if x["type"] == "text")))
    if blind["err"]:
        raise ar.ReviewError(blind["err"])
    if schema is ar.TITLE_SCHEMA:
        return dict(title)
    out = {"_model": "gia-lap"}
    if "logos" in schema["properties"]:
        out["logos"] = []
        for i, x in enumerate([x for x in content if x["type"] == "image"], 1):
            im = Image.open(io.BytesIO(base64.b64decode(x["source"]["data"])))
            b = white(im)
            if blind["left"] and "đã được che" in calls[-1][1]:
                b = [5, 5, 40, 40]
            if b:
                out["logos"].append({"frame": i, "tool": "Gemini", "x1": b[0], "y1": b[1], "x2": b[2], "y2": b[3]})
    if "flags" in schema["properties"]:
        out.update(summary="Quảng cáo thử", flags=list(flags), decision="human" if flags else "publish")
    return out
ar.ask = fake
heard = ["heard", "xin chào"]
ar.listen = lambda path, dur: tuple(heard)

def bg(w, h):
    y, x = np.mgrid[0:h, 0:w]
    return Image.fromarray(np.stack([60 + x * 90 // w, 90 + y * 80 // h, 120 + 0 * x], 2).astype(np.uint8))
def pic(w=1600, h=2400, logo=True):
    im = bg(w, h)
    if logo:
        ImageDraw.Draw(im).polygon([(1450, 2200), (1465, 2235), (1500, 2250), (1465, 2265), (1450, 2300), (1435, 2265), (1400, 2250), (1435, 2235)], fill="white")
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()

def login(u, p):
    r = c.post("/api/auth/login", json={"username": u, "password": p}).get_json()
    return {"Authorization": "Bearer " + r["token"]}
S0 = login("admin", "Admin@2026x")
r = c.post("/api/admin/users", headers=S0, json={"username": "cw1", "password": "Matkhau@2026x", "full_name": "CW", "role": "CW"})
check(r.status_code in (200, 201), f"tạo co-worker {r.status_code} {r.get_data(as_text=True)[:120]}")
CW = login("cw1", "Matkhau@2026x")
def up(data, name, H):
    r = c.post("/api/admin/upload", headers=H, data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_data(as_text=True); return r.get_json()["url"]
def scan(url, H, **k): return c.post("/api/admin/ad-review/scan", headers=H, json={"url": url, **k})
def clean(url, H, **k): return c.post("/api/admin/ad-review/clean", headers=H, json={"url": url, **k})
def post(H, url, title="Quảng cáo quán phở", **k):
    return c.post("/api/admin/ads", headers=H, json={"title": title, "media_type": "image", "media_url": url, "duration_sec": 10, "priority": 0, "html": "", "target_devices": [], **k}).get_json()
def local(url): return os.path.join(db.UPLOAD_DIR, url[len("/uploads/"):])

# ---- ảnh: tìm, che, chỉ sửa trong ô
u0 = up(pic(), "a.png", S0)
r = scan(u0, S0).get_json()["review"]
check(r["logo"] == "found" and len(r["boxes"]) == 1, "tìm thấy một logo trong ảnh lớn (ảnh gửi AI đã thu nhỏ)")
b = r["boxes"][0]["box"]
check(b[0] * 1600 <= 1400 and b[1] * 2400 <= 2200 and (b[0] + b[2]) * 1600 >= 1500 and (b[1] + b[3]) * 2400 >= 2300 and b[2] * b[3] < .01, f"ô ôm trọn logo, không quá rộng: {b}")
check(r["verdict"] == "skip" and "RÀ NỘI DUNG" not in calls[0][1], "admin tự tải: không rà nội dung")
r1 = clean(u0, S0).get_json()["review"]
src, out = np.asarray(Image.open(local(u0)).convert("RGB")).astype(int), Image.open(local(r1["url"])).convert("RGB")
check(r1["logo"] == "covered" and r1["orig_url"] == u0 and r1["url"] != u0 and os.path.exists(local(u0)), "che ra tệp mới, bản gốc còn nguyên")
o = np.asarray(out).astype(int)
check(out.size == (1600, 2400) and abs(o[:2000] - src[:2000]).max() < 16, "phần ngoài vùng logo không đổi")
c.put("/api/admin/ad-review/settings", headers=S0, json={"label": False})
r2 = clean(u0, S0).get_json()["review"]
p2 = np.asarray(Image.open(local(r2["url"])).convert("RGB"))[2190:2310, 1390:1510]
check(p2.max() < 200, "tắt nhãn: logo trắng biến mất hẳn, nền liền")
c.put("/api/admin/ad-review/settings", headers=S0, json={"label": True})
r3 = scan(r1["url"], S0, content=True).get_json()["review"]
check(r3["orig_url"] == u0 and r3["verdict"] == "ok", "rà lại bản đã che vẫn nhớ bản gốc")

# ---- dấu Gemini, Meta AI bán trong suốt: gỡ theo mẫu, nền phía sau còn nguyên
import ad_marks
rng = np.random.default_rng(5)
tex = np.asarray(Image.fromarray(rng.integers(40, 190, (120, 90, 3), np.uint8)).resize((720, 960), Image.BICUBIC)).astype(float)
def stamp(name, s, x, y, k):
    a = ad_marks.template(s, name)[..., None] * k
    o = tex.copy(); h, w = a.shape[:2]
    o[y:y + h, x:x + w] = o[y:y + h, x:x + w] * (1 - a) + 255 * a
    return Image.fromarray(o.round().astype(np.uint8)), (w, h)
for name, tool, s, k in (("gemini", "Gemini", 1.0, .3), ("gemini", "", 1.25, .6), ("meta", "Meta AI", 1.3, 1.0)):
    im, (w, h) = stamp(name, s, 500, 800, k)
    bx = {"tool": tool, "box": [(500 - 20) / 720, (800 - 14) / 960, (w + 34) / 720, (h + 30) / 960], "t0": None, "t1": None}
    f = ar.snap_boxes([bx], [(None, im)])[0]
    o = np.asarray(ar.cover_image(im, [f])).astype(float)
    e, e0 = (np.abs(v[800:800 + h, 500:500 + w] - tex[800:800 + h, 500:500 + w]).mean() for v in (o, np.asarray(ar.cover_image(im, [bx])).astype(float)))
    check(f.get("mark") == name and abs(f["mx"] * 720 - 500) <= 1 and abs(f["my"] * 960 - 800) <= 1 and e < e0 / 2, f"{name} cỡ {s}, đậm {k}: khớp đúng chỗ, lệch nền {e:.1f} (làm mờ: {e0:.1f})")
f = ar.snap_boxes([bx], [(None, Image.fromarray(tex.astype(np.uint8)))])[0]
check(not f.get("mark") and f["fit"], "không giống mẫu nào → vẫn dùng cách làm mờ")
im, (w, h) = stamp("gemini", 1.0, 600, 860, .35)
vb = io.BytesIO(); im.save(vb, "PNG"); g0 = up(vb.getvalue(), "g.png", S0)
gb = {"tool": "Gemini", "box": [.8, .87, .12, .1], "t0": None, "t1": None}
r = clean(g0, S0, boxes=[gb]).get_json()["review"]
check(r["boxes"][0]["mark"] == "gemini", "admin khoanh tay quanh dấu quen cũng được gỡ theo mẫu")
ga = db.ex("INSERT INTO ads(title,media_type,media_url,html,duration_sec,priority,target_devices,target_wards,status,created_at,updated_at) VALUES('g','image',?,'',10,0,'[]','[]','published',1,1)", (r["url"],))
old_r = {"logo": "covered", "verdict": "skip", "flags": [], "summary": "", "sound": "none", "speech": "", "model": ""}
ar.save(r["url"], "image", {**old_r, "boxes": [gb]}, "t", orig=g0)
check(ar.todo() == [], "bản người khoanh tay từ trước: không tự làm lại")
ar.save(r["url"], "image", {**old_r, "boxes": [{**gb, "seen": [0]}]}, "t", orig=g0)
check(ar.todo() == [r["url"]], "bản máy làm mờ kiểu cũ: xếp hàng làm lại")
z = c.post("/api/admin/ad-review/sweep", headers=S0, json={}).get_json()["done"]; m = db.q("SELECT media_url FROM ads WHERE id=?", (ga,), one=True)["media_url"]
check(z["logo"] == "covered" and m == z["new"] != r["url"] and ar.latest(m)["orig_url"] == g0 and ar.todo() == [], "làm lại từ bản gốc, chỉ một lần")
db.ex("DELETE FROM ads WHERE id=?", (ga,))

# ---- ảnh sạch, tự duyệt của co-worker
n0 = scan(up(pic(logo=False), "b.png", CW), CW).get_json()["review"]
check(n0["logo"] == "none" and n0["verdict"] == "ok", "co-worker: rà cả nội dung, ảnh sạch đạt")
j = post(CW, n0["url"])
check(j["status"] == "published" and j["why"] == [], f"co-worker gửi nội dung đạt → phát luôn: {j}")
row = db.q("SELECT * FROM ads WHERE id=?", (j["id"],), one=True)
check(row["approved_by"] is None and db.q("SELECT COUNT(*) n FROM audit WHERE action='ads.auto_approve'", one=True)["n"] == 1, "nhật ký ghi rõ là tự duyệt")
j = post(S0, n0["url"])
check(j["status"] == "pending", "admin bấm “Lưu (chờ duyệt)” thì vẫn chờ duyệt")

w = up(pic(), "c.png", CW)
scan(w, CW)
j = post(CW, w)
check(j["status"] == "pending" and any("Logo AI" in x for x in j["why"]), "còn logo AI chưa che → chờ duyệt")
cov = clean(w, CW).get_json()["review"]
check(cov["verdict"] == "ok" and post(CW, cov["url"])["status"] == "published", "che xong thì được tự duyệt, giữ kết luận nội dung")
check(post(CW, up(pic(logo=False), "d.png", CW))["why"] == ["Tệp chưa được rà nội dung"], "tệp chưa rà → chờ duyệt")
check(post(CW, "https://vi-du.com/a.jpg")["status"] == "pending", "link ngoài → chờ duyệt")
check(scan("https://vi-du.com/a.jpg", CW).status_code == 422 and scan("/uploads/../t.db", CW).status_code == 422 and scan("http://169.254.169.254/a.png", CW).status_code == 422, "không bao giờ tải địa chỉ ngoài hay đường dẫn lạ")
check(post(CW, n0["url"], priority=80)["status"] == "pending", "ưu tiên cao trên mức quảng cáo trả tiền → chờ duyệt")
check(post(CW, "", media_type="html", html="<h1>x</h1>")["status"] == "pending", "HTML → chờ duyệt")
check(post(CW, n0["url"], html="<script>1</script>")["status"] == "pending", "ảnh kèm mã HTML → chờ duyệt")
title.update(ok=False, why="cam kết khỏi bệnh")
check("khỏi bệnh" in post(CW, n0["url"], "Chữa khỏi 100%")["why"][0], "tiêu đề vi phạm → chờ duyệt")
title.update(ok=True, why="")
flags.append({"code": "gambling", "why": "có hình bàn cược", "frame": 1})
f = scan(up(pic(logo=False), "e.png", CW), CW).get_json()["review"]
check(f["verdict"] == "hold" and "Cờ bạc" in post(CW, f["url"])["why"][0], "nội dung vướng → chờ duyệt kèm lý do")
flags.clear()
check(scan(f["url"], CW).get_json()["review"]["verdict"] == "ok", "rà lại dùng kết quả mới nhất")
blind["err"] = "AI hết tiền"
e = up(pic(logo=False), "g.png", CW)
check(scan(e, CW).status_code == 422 and post(CW, e)["status"] == "pending", "AI lỗi → chờ duyệt, không mất nội dung")
check(post(CW, n0["url"])["status"] == "pending", "AI lỗi ở bước tiêu đề → chờ duyệt")
blind["err"] = ""
blind["left"] = True
l = up(pic(), "h.png", CW); scan(l, CW)
lr = clean(l, CW).get_json()["review"]
check(lr["logo"] == "left" and post(CW, lr["url"])["status"] == "pending", "AI xem lại vẫn thấy logo → chờ duyệt")
blind["left"] = False

# ---- có người sửa trong lúc AI đang đọc tiêu đề
orig_title = ar.title_ok
def race(t):
    db.ex("UPDATE ads SET media_url='/uploads/khac.jpg' WHERE title='đua'"); return True, ""
ar.title_ok = race
check(post(CW, n0["url"], "đua")["status"] == "pending", "tệp bị đổi giữa chừng → không phát nhầm")
ar.title_ok = orig_title

# ---- admin tự khoanh, quyền
aid = post(S0, cov["url"], publish=True)["id"]
bx = [{"box": [.1, .1, .1, .05], "t0": None, "t1": None}]
m = clean(w, S0, boxes=bx, ad_id=aid, label=False).get_json()["review"]
check(db.q("SELECT media_url,status FROM ads WHERE id=?", (aid,), one=True)["media_url"] == m["url"], "khoanh tay trên bản gốc → thay đúng tệp của quảng cáo đang phát")
check(clean(u0, S0, boxes=bx, ad_id=aid).status_code == 422, "không thay nhầm sang tệp của quảng cáo khác")
check(clean(w, CW, boxes=bx, ad_id=aid).status_code == 403, "co-worker không thay được tệp đang phát")
for bad in ([{"box": [0, 0, 2, 1]}], [{"box": "x"}], [{"box": [.1, .1, .1, .1], "mark": "meta", "mx": "a", "my": 0}], []):
    check(clean(w, S0, boxes=bad).status_code == 422, f"vùng che sai bị từ chối: {str(bad)[:40]}")
check(c.put("/api/admin/ad-review/settings", headers=CW, json={"auto_staff": True}).status_code == 403, "co-worker không đổi được cài đặt")
check(c.get("/api/admin/ad-review").status_code == 401 and scan(w, {}).status_code == 401, "chưa đăng nhập → 401")
c.put("/api/admin/ad-review/settings", headers=S0, json={"auto_staff": False})
check(post(CW, n0["url"])["status"] == "pending", "tắt tự duyệt → chờ duyệt")
c.put("/api/admin/ad-review/settings", headers=S0, json={"auto_staff": True})
st = c.get("/api/admin/ad-review", headers=S0).get_json()
check(st["enabled"] and n0["url"] in st["items"], "trang quản trị đọc được kết quả của từng tệp")

# ---- video: logo trắng góc phải dưới, có tiếng
def ff(*a): subprocess.run([ar.ffmpeg_exe(), "-v", "error", "-y", *a], check=True)
def mkv(name, vf, sec=6, size="360x640"):
    p = os.path.join(tmp, name)
    ff("-f", "lavfi", "-i", f"color=0x305070:s={size}:r=24:d={sec}", "-f", "lavfi", "-i", f"sine=440:d={sec}", "-vf", vf, "-c:v", "libx264" if not name.endswith("webm") else "libvpx",
       "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-shortest", p) if not name.endswith("webm") else \
        ff("-f", "lavfi", "-i", f"color=0x305070:s={size}:r=24:d={sec}", "-f", "lavfi", "-i", f"sine=440:d={sec}", "-vf", vf, "-c:v", "libvpx", "-deadline", "realtime", "-shortest", p)
    with open(p, "rb") as f: return f.read()
box = "drawbox=310:590:24:24:white:fill"
v = up(mkv("a.mp4", box), "a.mp4", CW)
r = scan(v, CW).get_json()["review"]
check(r["kind"] == "video" and r["logo"] == "found" and r["boxes"][0]["t0"] is None and r["sound"] == "heard", "video: logo đứng yên → che suốt, đã nghe tiếng")
c.put("/api/admin/ad-review/settings", headers=S0, json={"label": False})
rv = clean(v, CW).get_json()["review"]
i = ar.probe(local(rv["url"]))
check(rv["logo"] == "covered" and i["audio"] and abs(i["dur"] - 6) < .3, "video đã che giữ tiếng và độ dài")
check(all(np.asarray(ar.frame_at(local(rv["url"]), t)).max() < 200 for t in (.1, 3, 5.7)), "không còn điểm trắng ở đầu, giữa, cuối video")
check(post(CW, rv["url"], media_type="video", html='{"sound": true}')["status"] == "published", "video đạt → phát luôn")
heard[0] = "unheard"
scan(rv["url"], CW)
check(post(CW, rv["url"], media_type="video", html='{"sound": true}')["status"] == "pending", "có tiếng mà không nghe được → chờ duyệt")
check(post(CW, rv["url"], media_type="video", html='{"sound": false}')["status"] == "published", "cùng video nhưng tắt tiếng → phát được")
heard[0] = "heard"
v2 = up(mkv("b.mp4", box + ":enable='lt(t,2)'"), "b.mp4", CW)
r = scan(v2, CW).get_json()["review"]
check(r["boxes"][0]["t0"] is None and 2 <= r["boxes"][0]["t1"] < 5, f"logo chỉ có ở đoạn đầu → chỉ che đoạn đó ({r['boxes'][0]['t1']} giây)")
v3 = up(mkv("c.webm", box, 3), "c.webm", CW)
scan(v3, CW)
r = clean(v3, CW).get_json()["review"]
check(r["url"].endswith(".mp4") and ar.probe(local(r["url"]))["audio"], "video WebM → che và xuất MP4 có tiếng")

# ---- mẫu Meta AI: gỡ chữ nửa trong suốt, trả lại nền
b = {"mark": "meta", "tool": "Meta AI", "box": [0, 0, 1, 1], "mx": 549 / 720, "my": 304 / 1280, "t0": None, "t1": None}
im = np.asarray(bg(720, 1280)).astype(np.float32)
al = ad_marks.template(1.0)
hh, ww = al.shape
bl = im.copy(); bl[304:304 + hh, 549:549 + ww] = im[304:304 + hh, 549:549 + ww] * (1 - al[..., None]) + 255 * al[..., None]
got = ad_marks.cover_still(bl.round().astype(np.uint8), b)
d0, d1 = (abs(x[304:304 + hh, 549:549 + ww].astype(float) - im[304:304 + hh, 549:549 + ww]).max() for x in (bl, got))
check(d0 > 60 and d1 < 14, f"chữ Meta AI được gỡ, nền trở lại gần nguyên bản (lệch {d0:.0f} → {d1:.0f}/255)")

# ---- ảnh nền trong suốt
t = bg(600, 600).convert("RGBA"); t.putalpha(Image.linear_gradient("L").resize((600, 600)))
k = ar.cover_image(t, [{"box": [.5, .5, .1, .1], "t0": None, "t1": None, "tool": ""}])
check(k.mode == "RGBA" and (np.asarray(k)[..., 3] == np.asarray(t)[..., 3]).all(), "ảnh nền trong suốt giữ nguyên độ trong")

# ---- cron và công tắc
check(c.get("/api/public/ad-review/cron").status_code == 401, "cron không có mã → 401")
HC = {"Authorization": "Bearer cr0n"}
check(c.get("/api/public/ad-review/cron", headers=HC).status_code == 200, "cron đúng mã → 200")

# ---- quét toàn bộ: tệp cũ, đang phát, đã dừng, do admin tải, chưa từng rà
db.ex("DELETE FROM ads"); db.ex("DELETE FROM ad_reviews")
def old(url, status, kind="image"):
    return db.ex("INSERT INTO ads(title,media_type,media_url,html,duration_sec,priority,target_devices,target_wards,status,created_at,updated_at) VALUES('cũ',?,?,'',10,0,'[]','[]',?,1,1)", (kind, url, status))
L, C = up(pic(), "o1.png", S0), up(pic(logo=False), "o2.png", S0)
a1, a2, a3 = old(L, "published"), old(L, "archived"), old(C, "published")
a4, a5 = old(up(mkv("z.mp4", box, 3), "z.mp4", S0), "pending", "video"), old("https://vi-du.com/x.jpg", "published")
bad_url = up(mkv("y.mp4", box, 3), "y.mp4", S0); open(local(bad_url), "wb").write(b"hong"); old(bad_url, "archived", "video")
sweep = lambda H, **k: c.post("/api/admin/ad-review/sweep", headers=H, json=k)
check(sweep(CW).status_code == 403, "co-worker không quét toàn bộ được")
check(sweep(S0, count=True).get_json()["left"] == 4 and c.get("/api/admin/ad-review", headers=S0).get_json()["todo"] == 4, "đếm đúng số tệp chưa quét, bỏ link ngoài")
one = sweep(S0).get_json()
check(one["left"] == 3, "mỗi lượt gọi quét một tệp")
r = c.get("/api/public/ad-review/cron", headers=HC).get_json()
check(len(r["swept"]) == 3, "lịch tự quét nốt phần còn lại")
get = lambda i: db.q("SELECT media_url,status FROM ads WHERE id=?", (i,), one=True)
check(get(a1)["media_url"] == get(a2)["media_url"] != L and get(a3)["media_url"] == C, "tệp có logo được thay ở mọi quảng cáo dùng nó, tệp sạch giữ nguyên")
check([get(i)["status"] for i in (a1, a2, a3, a4)] == ["published", "archived", "published", "pending"], "trạng thái phát/dừng/chờ không đổi")
check(get(a4)["media_url"].endswith(".mp4") and ar.latest(get(a4)["media_url"])["logo"] == "covered", "video đang chờ do admin tải cũng được che")
check(ar.latest(get(a1)["media_url"])["orig_url"] == L and os.path.exists(local(L)), "bản gốc vẫn giữ")
for _ in range(3): c.get("/api/public/ad-review/cron", headers=HC)
check(ar.fails(bad_url) == 3 and sweep(S0, count=True).get_json()["left"] == 0, "tệp hỏng chỉ thử 3 lần")
T = db.now() + 1
check(len(ar.todo(T)) == 4 and ar.latest(C)["verdict"] == "skip", "quét lại từ đầu tính cả tệp đã rà")
blind["left"] = True
X = up(pic(), "o3.png", S0); a6 = old(X, "published")
check(sweep(S0).get_json()["done"]["logo"] == "left" and get(a6)["media_url"] == X and ar.todo() == [], "che chưa sạch → không thay tệp đang phát, chờ khoanh tay")
blind["left"] = False
big = up(pic(), "o4.png", S0); Image.open(local(big)).resize((2000, 3000)).save(local(big), "JPEG")
check(Image.open(local(ar.clean_url(big, [{"box": [.86, .9, .1, .07], "t0": None, "t1": None, "tool": ""}], "t", True)["url"])).size == (2000, 3000), "ảnh lớn cho màn LED giữ nguyên kích thước")

if PG:
    import psycopg
    pg = psycopg.connect(PG); pg.autocommit = True; cur = pg.cursor()
    cur.execute("DELETE FROM partner.campaigns WHERE account_id=990001"); cur.execute("DELETE FROM partner.orders WHERE code LIKE 'X24ADR%%'")
    def camp(n, content, asset=None):
        acc = 990001
        if asset:
            cur.execute("INSERT INTO partner.assets(account_id,mime,width,height,data,status) VALUES(%s,'image/png',1600,2400,%s,'pending') RETURNING id", (acc, asset))
            content = {**content, "asset": str(cur.fetchone()[0])}
        cur.execute("INSERT INTO partner.orders(partner_account_id,package_id,status,amount_vnd,code,paid_at) VALUES(%s,1,'in_review',1000,%s,now()) RETURNING id", (acc, f"X24ADR{n}"))
        oid = cur.fetchone()[0]
        cur.execute("INSERT INTO partner.campaigns(account_id,order_id,name,kind,status,content,starts_on,ends_on,dur_sec,target_devices,slot_keys,mode) "
                    "VALUES(%s,%s,%s,'go','in_review',%s,current_date+1,current_date+2,10,%s,%s,'custom') RETURNING id", (acc, oid, f"Chiến dịch {n}", json.dumps(content), ["WEB"], ["sang"]))
        return cur.fetchone()[0], content.get("asset")
    def stt(cid):
        cur.execute("SELECT c.status, o.status FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id WHERE c.id=%s", (cid,)); return cur.fetchone()
    a, asset = camp(1, {"h": "Khai trương quán phở"}, pic())
    r = c.get("/api/public/ad-review/cron", headers=HC).get_json()
    print("   ", r)
    check(r["campaigns"][str(a)] == "approved" and stt(a)[0] in ("scheduled", "live"), f"đối tác đã trả tiền, nội dung đạt → tự duyệt và lên lịch {stt(a)}")
    cur.execute("SELECT data FROM partner.assets WHERE id=%s", (asset,))
    check(cur.fetchone()[0] != pic(), "ảnh của khách đã được che logo")
    cur.execute("SELECT count(*) FROM partner.assets WHERE account_id=990001 AND status='rejected'"); check(cur.fetchone()[0] >= 1, "bản gốc của khách được giữ")
    flags.append({"code": "scam", "why": "vay nóng", "frame": 0})
    b2, _ = camp(2, {"h": "Vay nóng 5 phút"})
    r = c.get("/api/public/ad-review/cron", headers=HC).get_json()
    check(r["campaigns"] == {str(b2): "hold"} and stt(b2) == ("in_review", "in_review"), "nội dung vướng → giữ nguyên chờ admin")
    n = len(calls); c.get("/api/public/ad-review/cron", headers=HC)
    check(len(calls) == n, "đã rà rồi thì không gọi AI lại")
    flags.clear(); blind["err"] = "lỗi"
    b3, _ = camp(3, {"h": "Chúc mừng sinh nhật"})
    for _ in range(4): c.get("/api/public/ad-review/cron", headers=HC)
    check(len(calls) == n + 3 and stt(b3)[0] == "in_review", "AI lỗi → thử tối đa 3 lượt rồi để người duyệt")
    blind["err"] = ""
    c.put("/api/admin/ad-review/settings", headers=S0, json={"auto_partner": False})
    b4, _ = camp(4, {"h": "Chúc mừng"})
    b5, s5 = camp(5, {"h": "Đang phát"}, pic())
    cur.execute("UPDATE partner.campaigns SET status='live' WHERE id=%s", (b5,)); cur.execute("UPDATE partner.orders SET status='live' WHERE code='X24ADR5'")
    r = c.get("/api/public/ad-review/cron", headers=HC).get_json()["campaigns"]
    check(r == {str(b4): "hold", str(b5): "covered"} and stt(b4)[0] == "in_review" and stt(b5) == ("live", "live"), f"tắt tự duyệt: vẫn rà nhưng không duyệt; chiến dịch đang phát chỉ che logo {r}")
    cur.execute("SELECT data FROM partner.assets WHERE id=%s", (s5,)); check(cur.fetchone()[0] != pic(), "ảnh chiến dịch đang phát đã che")
    pg.close()
else:
    print("  (bỏ qua luồng đối tác: chưa đặt TEST_PARTNER_PG_URL)")

os.environ["XANH24_AD_REVIEW"] = ""
j = post(CW, n0["url"])
check(j["status"] == "pending" and j["why"] == [] and scan(n0["url"], CW).status_code == 503 and c.get("/api/admin/ad-review", headers=S0).get_json()["enabled"] is False, "chưa bật biến môi trường → chạy như cũ")
print(f"OK {ok} kiểm tra")
