"""Mai hỏi "đúng đường chưa ạ, có muốn gọi xe không" rồi đưa lộ trình sang Grab (server/mai_ride.py, web/js/x24-ride.js)."""
import json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GUEST": "1", "XANH24_MAI": "1", "XANH24_CARE": "1", "ANTHROPIC_API_KEY": "test", "MAI_TONE": "0"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import geocode, mai_actions, mai_home, mai_ride as R, sb_mai, x24_guest as G

app = create_app(); c = app.test_client(); G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

def fake(settings, text, **k):
    n = mai_home._norm(text)
    if "ba trieu" in n:
        return [{"name": "38 Phố Bà Triệu", "address": "38 Phố Bà Triệu, Cửa Nam, Hà Nội", "lat": 21.0185, "lng": 105.851}]
    if "trang tien" in n:
        return [{"name": "24 Phố Tràng Tiền", "address": "24 Phố Tràng Tiền, Hà Nội", "lat": 21.0245, "lng": 105.856}]
    return []
geocode.search = fake
mai_actions.geocode = lambda *a, **k: []
AI = []
def noai(body, **k):
    AI.append(1); raise sb_mai.AIError("tắt trong bài thử")
sb_mai._claude = noai

j = c.post("/api/cms/register", json={"username": "ongnoi", "phone": "0912000016", "email": "ongnoi@example.com", "password": "Matkhau2026"}).get_json()
H = {"Authorization": "Bearer " + j["token"]}
GEO = [21.04, 105.83]
def new(h=None):
    t = c.post("/api/public/guest/start", json={}, headers=h or {}).get_json()["token"]
    return lambda q, **k: c.post(f"/api/public/guest/{t}/ask", json={"q": q, "geo": GEO, **k}, headers=h or {}).get_json()

print("1. Chỉ đường xong là hỏi, xác nhận là đưa sang Grab")
with app.app_context():
    uid = db.q("SELECT id FROM cms_accounts WHERE username='ongnoi'", one=True)["id"]
    mai_home._put(uid, "Số 9 Ngõ Ngô Sĩ Liên, Văn Miếu, Hà Nội", 21.0275, 105.838, True)
a = new(H)
r = a("Chỉ đường về nhà")
check(r["ride"]["to"]["name"] == "Nhà mình" and "Đúng đường chưa" in r["text"] and "Grab" in r["text"] and not r["ride"].get("go") and "way" not in r, "chỉ đường về nhà: hỏi đúng đường chưa, có muốn gọi xe không")
r = a("Mai gọi luôn Grab cho anh")
check(r["ride"].get("go") and r["ride"]["to"]["lat"] == 21.0275 and r["ride"]["grab"]["app"].startswith("grab://"), "câu trong ảnh của Giang: đưa luôn lộ trình vừa xem sang Grab")
check("đã đặt xe" not in r["text"] and "bấm đặt xe trong Grab" in r["text"], "không nhận là đã đặt xe")
for yes in ("Đúng rồi", "ừ đúng rồi, gọi đi", "Vâng", "ok gọi xe giúp anh", "đúng đường rồi em"):
    a = new(H); a("chỉ đường tới 38 Bà Triệu"); r = a(yes)
    check(r.get("ride", {}).get("go") and "Bà Triệu" in r["ride"]["to"]["name"], f"'{yes}' là xác nhận")
for no in ("không", "không cần đâu, anh tự đi", "thôi"):
    a = new(H); a("chỉ đường tới 38 Bà Triệu"); r = a(no)
    check(not r.get("ride"), f"'{no}': không mở Grab")
a = new(H); a("chỉ đường tới 38 Bà Triệu"); r = a("Chưa đúng chỗ, đổi điểm đến giúp tôi")
check(R.WHERE in r["text"] and not r.get("ride"), "chưa đúng: hỏi lại điểm đến")
r = a("24 Tràng Tiền"); check("Tràng Tiền" in r["ride"]["to"]["name"] and not r["ride"].get("go"), "nói điểm mới: cho xem lộ trình mới, hỏi lại rồi mới gọi")

print("2. Gọi xe thẳng, không qua chỉ đường")
a = new(H)
r = a("gọi grab về nhà"); check(r["ride"]["to"]["name"] == "Nhà mình" and not r["ride"].get("go") and "đúng đường chưa" in r["text"], "gọi Grab về nhà: hỏi trước khi mở Grab")
r = new()("đặt xe tới 38 Bà Triệu giúp mình nhé"); check("Bà Triệu" in r["ride"]["to"]["name"], "đặt xe tới một địa chỉ")
r = new()("gọi taxi từ 24 Tràng Tiền đến 38 Bà Triệu"); check("Tràng Tiền" in r["ride"]["from"]["name"] and "Bà Triệu" in r["ride"]["to"]["name"], "nói cả điểm đón")
r = new()("gọi xe giúp tôi"); check(R.WHERE in r["text"] and not r.get("ride"), "chưa nói đi đâu: hỏi")
check(new(H)("gọi xe")["choices"][0]["ask"] == "Gọi Grab về nhà", "đã lưu địa chỉ nhà: có nút Về nhà")
r = new()("gọi grab về nhà"); check(not r.get("ride") and mai_home.ASK in r["text"], "chưa biết nhà ở đâu: hỏi địa chỉ, không đoán")
r = new()("gọi grab tới xyz không có thật"); check(not r.get("ride"), "không tìm ra thì nói thật, không mở Grab")
two = [{"name": "Phở A", "address": "", "lat": 21.03, "lng": 105.84}, {"name": "Phở B", "address": "", "lat": 21.031, "lng": 105.841}]
with app.app_context():
    r = R.act("gọi Grab cho anh", [{"q": "phở gần đây", "a": "x", "spots": two}], None, GEO); check([x["label"] for x in r["choices"]] == ["Phở A", "Phở B"], "đang có nhiều quán: hỏi đi quán nào")
    r = R.act("Gọi Grab tới Phở B", [{"q": "phở gần đây", "a": "x", "spots": two}], None, GEO); check(r["ride"]["to"]["lat"] == 21.031, "chọn quán: đúng quán đó, không tìm lại")

    print("3. Không bắt nhầm")
    for s in ("gọi xe cấp cứu", "gọi xe cứu thương giúp tôi", "đặt vé xe khách đi Sa Pa", "bắt xe buýt số mấy tới Bờ Hồ", "đặt xe khách đi Mộc Châu", "gọi điện cho con trai", "gọi thợ sửa xe", "grab là gì",
              "đi grab hết bao nhiêu tiền", "đặt đồ ăn grab", "gọi Xanh SM giúp tôi", "đừng gọi xe nữa", "xe tôi bị hỏng", "đúng rồi", "vâng"):
        check(R.act(s, [], uid, GEO) is None, f"'{s}': không phải việc gọi xe của Mai")
    ride = {"to": two[0], "grab": {"app": "grab://x"}}
    for s in ("trời hôm nay thế nào", "đúng là hôm nay lạnh thật", "có quán cà phê nào gần đó không", "gọi cho con gái"):
        check(R.act(s, [{"q": "", "a": "", "ride": ride}], uid, GEO) is None, f"đang hỏi lộ trình mà nói '{s}': để Mai trả lời như thường")
    g0 = R.grab; R.grab = lambda: None
    check(R.act("gọi grab về nhà", [], uid, GEO) is None and "ride" not in R.offer({"text": "a", "way": True, "spots": two}), "tắt Grab trong /admin: không hỏi gọi xe")
    R.grab = g0
r = new(H)("gọi grab về nhà", lock=1); check(not r.get("ride"), "máy đang khoá: không lộ địa chỉ nhà, không mở Grab")

print("4. Link mở Grab")
js = "global.window=global;global.document={createElement:()=>({}),head:{appendChild(){}}};require(process.argv[1]);const c={app:'grab://open?screenType=BOOKING&dropOffLatitude={lat}&dropOffLongitude={lng}&dropOffKeywords={name}',one:'https://grab.onelink.me/1?af_dp={deeplink}'},t={name:'Nhà mình',address:'Số 9 Ngõ A & B',lat:21.0275,lng:105.838};" \
     "const d=u=>new URL(u).searchParams.get('af_dp');const n=Date.now();console.log(JSON.stringify([d(X24Ride.link(c,t,{lat:21.04,lng:105.83})),d(X24Ride.link(c,t,null)),X24Ride.start({},{geo:[1,2],at:n-600000}),X24Ride.start({},{geo:[1,2],at:n})]))"
l = json.loads(subprocess.run(["node", "-e", js, os.path.join(ROOT, "web/js/x24-ride.js")], capture_output=True, text=True, check=True).stdout)
from urllib.parse import parse_qs, urlparse
p = {k: v[0] for k, v in parse_qs(urlparse(l[0]).query).items()}
check(p["dropOffLatitude"] == "21.027500" and p["dropOffKeywords"] == "Số 9 Ngõ A & B" and p["pickUpLatitude"] == "21.040000" and p["pickUpLongitude"] == "105.830000", "đủ điểm đón, điểm đến; 'Nhà mình' gửi địa chỉ thật")
check("pickUp" not in l[1] and l[2] is None and l[3], "vị trí cũ quá 3 phút: không gửi điểm đón sai, để Grab tự lấy")
print(f"OK {ok}")
