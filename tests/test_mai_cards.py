"""Thẻ foodtour của Mai (Giang 13/12/2026): hỏi chung về ăn uống → hiện thẻ có ảnh để chọn, chọn xong Mai mới lên lịch chi tiết.
Ảnh chỉ từ nguồn hợp lệ (tự tải lên / Wikimedia Commons giấy phép tự do), lưu trong kho của mình, luôn ghi công."""
import io, json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_SB": "1", "XANH24_MAI": "1", "XANH24_GUEST": "1", "ANTHROPIC_API_KEY": "test"})
os.environ.pop("MAI_CHAT", None)
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M
import mai_cards as K
from PIL import Image

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# --- nhận diện câu hỏi
for qq in ["Tư vấn foodtour hà nội", "Đi Hà Nội nên ăn gì?", "Gợi ý món ngon Hà Nội", "food tour hanoi", "Khám phá ẩm thực Hà Nội"]:
    check(K.wants_cards(qq), f"hiện thẻ cho: {qq}")
for qq in ["Phở Bát Đàn ở đâu?", "Trưa nay ăn gì gần đây?", "Gửi xe ở đâu?", "Cuối tuần có sự kiện gì?", "Quán chay gần tòa nhà?"]:
    check(not K.wants_cards(qq), f"không hiện thẻ cho: {qq}")
check(K.license_ok("CC BY-SA 4.0") and K.license_ok("CC0") and K.license_ok("Public domain") and K.license_ok("CC BY 2.0"),
      "nhận giấy phép tự do CC0 / PD / CC BY / CC BY-SA")
check(not K.license_ok("CC BY-NC-SA 4.0") and not K.license_ok("CC BY-ND 3.0") and not K.license_ok("Fair use") and not K.license_ok(""),
      "loại giấy phép phi thương mại / không phái sinh / fair use / không rõ")

# --- khách web hỏi foodtour → thẻ, không gọi AI
calls = []
img_calls = []
IMG_OK = {"v": [0]}
def fake(body, timeout=110):
    if body.get("_feature") == "mai_cards_img":
        img_calls.append(body)
        if IMG_OK["v"] is None:
            raise M.AIError("Chưa cấu hình ANTHROPIC_API_KEY trên máy chủ")
        return {"model": "claude-haiku-5-5", "content": [{"type": "text", "text": json.dumps({"ok": IMG_OK["v"]})}]}
    calls.append(body)
    out = {"kind": "answer", "intent": "lịch trình", "text": "7:00 · Phở Bát Đàn: gọi tái lăn\n8:30 · Xôi Yến\n9:15 · Café Giảng",
           "events": [], "films": [], "places": []}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake
s = c.post("/api/public/guest/start", json={}).json
tok = s["token"]
r = c.post(f"/api/public/guest/{tok}/ask", json={"q": "Tư vấn foodtour hà nội"}).json
check(r["ok"] and len(r["cards"]) >= 3 and not calls, "hỏi foodtour → trả thẻ ngay, không tốn lượt gọi AI")
cd = r["cards"][0]
check(cd["title"] and cd["stops"] and cd["pick"].startswith("Chọn hành trình: ") and "img_query" not in cd,
      "thẻ có tiêu đề, điểm dừng, nút chọn; không lộ dữ liệu nội bộ")
hist = c.get(f"/api/public/guest/{tok}").json["msgs"]
check(hist[-1].get("cards") and hist[-1]["cards"][0]["id"] == cd["id"], "thẻ được lưu trong lịch sử trò chuyện")

# --- chọn thẻ → AI lên lịch chi tiết theo đúng thẻ
r = c.post(f"/api/public/guest/{tok}/ask", json={"q": cd["pick"]}).json
dyn = calls[-1]["system"][2]["text"]
check(len(calls) == 1 and "KHÁCH VỪA CHỌN HÀNH TRÌNH" in dyn and cd["stops"][0]["name"] in dyn, "chọn thẻ → gọi AI một lần với các điểm dừng của thẻ")
check(r["tour"]["id"] == cd["id"] and "\n" in r["text"], "trả lời kèm ảnh/tiêu đề hành trình, giữ xuống dòng giữa các điểm")
check(not K.picked("Chọn hành trình: không có thẻ này"), "tên thẻ lạ → không coi là chọn thẻ")

# --- admin: sửa thẻ, ảnh tự tải lên, ảnh Commons (giả lập)
tk = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]
H = {"Authorization": "Bearer " + tk}
d = c.get("/api/admin/mai/cards", headers=H).json
check(d["default"] and len(d["items"]) == len(K.DEFAULT_CARDS), "chưa lưu → hiện bộ thẻ mẫu")
items = d["items"]; items[0]["title"] = "Sáng phở phố cổ"; items[1]["active"] = False
items.append({"title": "Thẻ thử", "stops": [{"name": "Quán A", "note": "x"}], "image": "https://evil.example/x.jpg"})
r = c.put("/api/admin/mai/cards", json={"items": items}, headers=H).json
check(r["ok"] and r["items"][-1]["id"] and r["items"][-1]["image"] == "", "lưu thẻ; ảnh ngoài kho bị bỏ (chỉ nhận /uploads/)")
check(c.put("/api/admin/mai/cards", json={"items": [{"title": ""}]}, headers=H).status_code == 400, "thẻ thiếu tiêu đề bị từ chối")
offer = K.offer("nên ăn gì ở Hà Nội")
check(all(x["id"] != items[1]["id"] for x in offer["cards"]) and offer["cards"][0]["title"] == "Sáng phở phố cổ", "thẻ tắt không hiện, sửa tiêu đề có hiệu lực")

buf = io.BytesIO(); Image.new("RGB", (900, 600), (200, 120, 60)).save(buf, "JPEG"); jpg = buf.getvalue()
cid = r["items"][0]["id"]
up = c.post(f"/api/admin/mai/cards/{cid}/image", data={"file": (io.BytesIO(jpg), "pho.jpg")}, headers=H, content_type="multipart/form-data").json
check(up["ok"] and up["card"]["image"].startswith("/uploads/mai-cards/") and up["card"]["credit"]["license"] == "Ảnh của Xanh24",
      "tự tải ảnh lên → lưu trong kho, ghi công Xanh24")
check(c.get(up["card"]["image"]).status_code == 200, "ảnh phục vụ được từ kho của mình")

class R:
    def __init__(s, b): s.b = b
    def read(s, n=-1): return s.b
    def __enter__(s): return s
    def __exit__(s, *a): return False
fetched = []
def fake_open(req, timeout=0):
    url = req.full_url
    fetched.append(url)
    if "commons.wikimedia.org" in url:
        pages = {"1": {"index": 1, "title": "File:Pho NC.jpg", "imageinfo": [{"mime": "image/jpeg", "width": 2000, "url": "https://upload.wikimedia.org/a.jpg",
                       "thumburl": "https://upload.wikimedia.org/a_1200.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:A",
                       "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 2.0"}, "Artist": {"value": "X"}}}]},
                 "2": {"index": 2, "title": "File:Pho.jpg", "imageinfo": [{"mime": "image/jpeg", "width": 2000, "url": "https://upload.wikimedia.org/b.jpg",
                       "thumburl": "https://upload.wikimedia.org/b_1200.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:B",
                       "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "<a href='x'>Nguyễn Văn A</a>"},
                                       "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"}}}]}}
        return R(json.dumps({"query": {"pages": pages}}).encode())
    if "upload.wikimedia.org" in url:
        return R(jpg)
    raise AssertionError("không được tải từ " + url)
K.urllib.request.urlopen = fake_open
res = c.get("/api/admin/mai/cards/images?q=phở", headers=H).json["items"]
check(len(res) == 1 and res[0]["license"] == "CC BY-SA 4.0" and res[0]["author"] == "Nguyễn Văn A", "tìm ảnh Commons: bỏ ảnh NC, làm sạch tên tác giả")
cid2 = r["items"][2]["id"]
sv = c.post(f"/api/admin/mai/cards/{cid2}/image", json=res[0], headers=H).json
check(sv["ok"] and sv["card"]["image"].startswith("/uploads/mai-cards/") and sv["card"]["credit"]["page"].startswith("https://commons"),
      "chọn ảnh Commons → tải về kho của mình, lưu tác giả, giấy phép, nguồn")
bad = dict(res[0], url="https://evil.example/x.jpg")
check(c.post(f"/api/admin/mai/cards/{cid2}/image", json=bad, headers=H).status_code == 400, "không tải ảnh từ trang ngoài Commons")
check(c.post(f"/api/admin/mai/cards/{cid2}/image", json=dict(res[0], license="CC BY-NC 4.0"), headers=H).status_code == 400,
      "không nhận ảnh giấy phép phi thương mại")
au = c.post("/api/admin/mai/cards/autoimg", headers=H).json
left = [x for x in au["items"] if not x.get("image")]
check(au["ok"] and au["done"] >= 1 and not left, "tự tìm ảnh có giấy phép cho mọi thẻ chưa có ảnh")
ib = img_calls[-1]
check(ib["model"] == "claude-haiku-5-5" and ib["thinking"] == {"type": "disabled"} and ib["max_tokens"] >= 1000 and any(x.get("type") == "image" and x["source"]["type"] == "base64" for x in ib["messages"][0]["content"]),
      "AI (Haiku, rẻ) xem ảnh thu nhỏ trước khi gắn")
pub = K.offer("tư vấn foodtour")["cards"][0]
check(pub["image"] and pub["credit"]["license"], "thẻ cho khách có ảnh và ghi công")

# --- lỗi thật 13/12: User-Agent có chữ có dấu → http.client không gửi được (latin-1)
K.UA.encode("latin-1")
check(all(ord(ch) < 128 for ch in K.UA), "User-Agent chỉ có ký tự ASCII (lỗi UnicodeEncodeError trên bản thật)")
import urllib.request as _ur
_req = _ur.Request(K.COMMONS + "?" + K.urllib.parse.urlencode({"gsrsearch": "Phở bò Hà Nội"}), headers={"User-Agent": K.UA})
check(_req.full_url.isascii(), "từ khoá tiếng Việt được mã hoá trong URL")

# --- Openverse: nguồn thứ hai, dùng khi Commons lỗi / thiếu ảnh
def ov_open(req, timeout=0):
    url = req.full_url
    if "commons.wikimedia.org" in url:
        raise OSError("commons down")
    if "api.openverse.org" in url:
        res = [{"title": "Pho", "url": "https://live.staticflickr.com/1/pho.jpg", "thumbnail": "https://api.openverse.org/v1/images/x/thumb/",
                "creator": "Lan", "license": "by", "license_version": "2.0", "license_url": "https://creativecommons.org/licenses/by/2.0/",
                "foreign_landing_url": "https://www.flickr.com/photos/x/1", "width": 1600},
               {"title": "NC", "url": "https://live.staticflickr.com/1/nc.jpg", "creator": "B", "license": "by-nc", "license_version": "2.0", "width": 1600},
               {"title": "Lạ", "url": "https://evil.example/a.jpg", "creator": "C", "license": "cc0", "width": 1600}]
        return R(json.dumps({"results": res}).encode())
    if "staticflickr.com" in url:
        return R(jpg)
    raise AssertionError("không được tải từ " + url)
K.urllib.request.urlopen = ov_open
res2 = K.search_images("phở")
check(len(res2) == 1 and res2[0]["license"] == "CC BY 2.0" and res2[0]["source"] == "Openverse", "Commons lỗi → vẫn tìm được ảnh Openverse; loại NC và host lạ")
sv2 = c.post(f"/api/admin/mai/cards/{cid2}/image", json=res2[0], headers=H).json
check(sv2["ok"] and sv2["card"]["credit"]["author"] == "Lan", "lưu ảnh Openverse vào kho, ghi công tác giả")

# --- lỗi thật 13/12 (2): Openverse trả http:// hoặc máy chủ Flickr khác → ValueError "Chỉ nhận ảnh từ…"
check(K.url_ok(K._https("http://live.staticflickr.com/1/a.jpg")) and K.url_ok("https://farm4.staticflickr.com/1/a.jpg")
      and not K.url_ok("https://evil.example/a.jpg") and not K.url_ok("https://staticflickr.com.evil.example/a.jpg"),
      "chuẩn hoá http→https, nhận mọi máy chủ con *.staticflickr.com, vẫn chặn máy chủ lạ")
def ov_http(req, timeout=0):
    url = req.full_url
    if "commons.wikimedia.org" in url:
        return R(json.dumps({"query": {"pages": {}}}).encode())
    if "api.openverse.org/v1/images/?" in url:
        res = [{"title": "Pho", "url": "http://farm4.staticflickr.com/1/pho.jpg", "thumbnail": "https://api.openverse.org/v1/images/y/thumb/",
                "creator": "Mai", "license": "by-sa", "license_version": "2.0", "width": 1600},
               {"title": "Bun", "url": "https://img.example.org/bun.jpg", "thumbnail": "https://api.openverse.org/v1/images/z/thumb/",
                "creator": "Hoa", "license": "cc0", "width": 1600}]
        return R(json.dumps({"results": res}).encode())
    if "staticflickr.com" in url or "api.openverse.org/v1/images/" in url:
        check(url.startswith("https://"), "tải ảnh luôn qua https")
        return R(jpg)
    raise AssertionError("không được tải từ " + url)
K.urllib.request.urlopen = ov_http
res3 = K.search_images("pho bo")
check(len(res3) == 2 and res3[0]["url"].startswith("https://farm4.") and res3[1]["url"].endswith("/z/thumb/"),
      "ảnh Openverse http:// được dùng qua https; ảnh ở máy chủ lạ dùng ảnh thu nhỏ của Openverse")

# --- ảnh lạc đề (tượng thờ cho thẻ ăn khuya): AI loại, chỉ gắn ảnh đúng món
def commons2(req, timeout=0):
    url = req.full_url
    if "commons.wikimedia.org" in url:
        mk = lambda n, t: {"index": n, "title": f"File:{t}.jpg", "imageinfo": [{"mime": "image/jpeg", "width": 2000, "url": f"https://upload.wikimedia.org/{n}.jpg",
                           "thumburl": f"https://upload.wikimedia.org/thumb/{n}/1200px-{n}.jpg", "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{t}",
                           "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": t}}}]}
        return R(json.dumps({"query": {"pages": {"1": mk(1, "Phu Cam statue"), "2": mk(2, "Bun cha Hanoi")}}}).encode())
    if "api.openverse.org" in url:
        return R(json.dumps({"results": []}).encode())
    if "upload.wikimedia.org" in url:
        return R(jpg)
    raise AssertionError("không được tải từ " + url)
K.urllib.request.urlopen = commons2
cs = K.cards()
for x in cs:
    x["image"] = ""; x.pop("credit", None)
cs[0]["img_query"] = "bun cha"
IMG_OK["v"] = [1]
done, errs = K.autofill(cs[:1])
check(done == 1 and cs[0]["credit"]["author"] == "Bun cha Hanoi", "AI chọn ảnh đúng món, bỏ ảnh tượng đứng đầu kết quả")
cs[1]["img_query"] = "bun cha"
IMG_OK["v"] = []
done, errs = K.autofill(cs[1:2])
check(done == 0 and not cs[1].get("image") and "chưa ảnh nào đúng chủ đề" in errs[0], "không có ảnh đạt → để trống, báo tự chọn")
check(len(img_calls) and K.queries(K.cards()[1])[:2] == ["bun cha", "bun cha Hanoi"], "có từ khoá dự phòng cho thẻ mẫu")
IMG_OK["v"] = None
cs[2]["img_query"] = "bun cha"
done, errs = K.autofill(cs[2:3])
check(done == 1 and cs[2]["credit"]["author"] == "Bun cha Hanoi", "không gọi được AI → chỉ nhận ảnh có tên khớp từ khoá")
IMG_OK["v"] = [1, 0]
sg = c.get(f"/api/admin/mai/cards/images?card={cs[0]['id']}&q=bun cha", headers=H).json
check(sg["ai"] and sg["items"][0]["fit"] and sg["items"][0]["author"] == "Bun cha Hanoi" and "/500px-" in sg["items"][0]["thumb"],
      "cửa sổ chọn ảnh: ảnh AI thấy hợp chủ đề đứng đầu, có nhãn")
cid0 = K.cards()[0]["id"]
rm = c.delete(f"/api/admin/mai/cards/{cid0}/image", headers=H).json
check(rm["ok"] and not rm["card"]["image"] and not K.cards()[0].get("image"), "gỡ ảnh lạc đề khỏi thẻ")
IMG_OK["v"] = [0]

# --- từ khoá tiếng Việt cũ của bộ thẻ mẫu → tự đổi sang tên món tiếng Anh
cur = K.cards()
cur[-1]["img_query"] = "Tạ Hiện Hà Nội ban đêm"; cur[0]["img_query"] = "my own"
K.set_setting(K.KEY, cur)
nq = {x["id"]: x["img_query"] for x in K.cards()}
check(nq.get("dem-pho-co", "Hanoi street food night") == "Hanoi street food night" and nq[cur[0]["id"]] == "my own",
      "từ khoá mẫu cũ được thay, từ khoá người quản trị tự đặt giữ nguyên")

# --- kiosk toà nhà: thẻ cũng hiện trên kiosk; "quán ăn ở đâu" trên kiosk vẫn là hỏi chỗ ăn quanh toà nhà
check(K.wants_cards("Tư vấn foodtour Hà Nội", kiosk=True) and not K.wants_cards("Quán ăn ở đâu?", kiosk=True) and K.wants_cards("Quán ăn ở đâu?"),
      "kiosk chỉ hiện thẻ khi hỏi rõ về foodtour / ẩm thực Hà Nội")
M._chat_cache.clear(); n0 = len(calls)
kr = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Tư vấn foodtour Hà Nội"}).json
check(kr["ok"] and len(kr["cards"]) >= 3 and len(calls) == n0, "kiosk hỏi foodtour → thẻ, không gọi AI")
kr2 = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": kr["cards"][0]["pick"]}).json
check(kr2["ok"] and kr2["tour"]["id"] == kr["cards"][0]["id"] and "KHÁCH VỪA CHỌN" in json.dumps(calls[-1]["system"], ensure_ascii=False) and "\n" in kr2["text"],
      "kiosk chọn thẻ → AI lên lịch theo thẻ, kèm ảnh hành trình")
kh = open(os.path.join(ROOT, "web/sb/kiosk.html"), encoding="utf-8").read()
check("function tourCards" in kh and "data-ask=\"${esc(c.pick)}\"" in kh and "tourHero(r.tour)" in kh, "kiosk vẽ thẻ, nút chọn và ảnh hành trình")

# --- khách / người không có quyền
check(c.get("/api/admin/mai/cards").status_code == 401, "API quản trị thẻ cần đăng nhập")
html = open(os.path.join(ROOT, "web/guest/index.html"), encoding="utf-8").read()
check("data-pick" in html and "function tcard" in html and "Ảnh: " in html, "trang khách vẽ thẻ, nút chọn và dòng ghi công ảnh")
adm = open(os.path.join(ROOT, "frontend/src/features/admin/controller/admin.js"), encoding="utf-8").read()
check("'cards', 'Thẻ foodtour'" in adm and "/api/admin/mai/cards/autoimg" in adm, "admin có mục Thẻ foodtour")
print(f"OK {ok}")
