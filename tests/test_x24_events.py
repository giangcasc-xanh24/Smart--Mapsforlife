"""Sự kiện chung xanh24.com/events (check-in, phân quyền BQL, gói kiosk) + Mai dùng quảng cáo đang phát và địa điểm gần toà nhà."""
import json, os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_SB": "1", "XANH24_MAI": "1", "XANH24_EVENTS": "1", "XANH24_DEVICE_V1": "1", "ANTHROPIC_API_KEY": "test"})
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M
import x24_events as X

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
t0 = int(time.time())

# --- sự kiện
r = c.post("/api/admin/x24-events", headers=H, json={"title": "Hội thảo logistics 2027", "starts_at": t0 + 3600, "ends_at": t0 + 7200,
                                                      "building": "ocean-park", "place": "Hội trường tầng 3", "checkin": True})
check(r.json.get("ok"), "S0 tạo sự kiện của toà nhà có check-in")
eid = r.json["id"]
r = c.post("/api/admin/x24-events", headers=H, json={"title": "Lễ hội đèn Hồ Gươm", "starts_at": "2099-01-01T19:00", "address": "Hồ Hoàn Kiếm"})
check(r.json.get("ok"), "S0 tạo sự kiện chung (giờ nhập theo giờ Việt Nam)")
gid = r.json["id"]
check(X.q("SELECT starts_at FROM x24_events WHERE id=?", (gid,), one=True)["starts_at"] == 4070952000, "giờ Việt Nam đổi đúng sang giờ Unix")
check(c.post("/api/admin/x24-events", headers=H, json={"title": "x", "starts_at": t0}).status_code == 400, "thiếu tên → báo lỗi")
lst = c.get("/api/public/x24-events").json["items"]
check({e["id"] for e in lst} == {eid, gid}, "trang xanh24.com/events liệt kê sự kiện chung + toà nhà")
check(c.get("/events/").status_code == 200 and b"/api/public/x24-events" in c.get(f"/events/{eid}").data, "trang /events và /events/<id> mở được")
bd = c.get("/api/public/sb/ocean-park/bundle?screen=OP-01").json
evs = {e.get("event_id"): e for e in bd["events"] if e.get("event_id")}
check(eid in evs and gid in evs and evs[eid]["source"] == "building" and evs[gid]["source"] == "xanh24", "kiosk toà nhà nhận sự kiện chung + của toà nhà")
check(evs[eid]["checkin"] and evs[eid]["checkin_qr"] and not evs[gid].get("checkin_qr"), "sự kiện có check-in kèm QR cho màn chờ")

# check-in
r = c.post(f"/api/public/x24-events/{eid}/checkin", json={"name": "Nguyễn Văn A", "phone": "+84 912 345 678", "src": "kiosk", "screen": "OP-01"})
check(r.json.get("ok") and r.json["code"].startswith(f"CI{eid}-"), "khách check-in trên kiosk, nhận mã")
r2 = c.post(f"/api/public/x24-events/{eid}/checkin", json={"name": "Nguyễn Văn A", "phone": "0912345678"})
check(r2.json.get("again") and r2.json["code"] == r.json["code"], "check-in lại cùng SĐT → trả mã cũ, không trùng")
check(c.post(f"/api/public/x24-events/{eid}/checkin", json={"name": "B", "phone": "123"}).status_code == 400, "SĐT sai → báo lỗi")
check(c.post(f"/api/public/x24-events/{gid}/checkin", json={"name": "Bé Ba", "phone": "0987654321"}).status_code == 404, "sự kiện không bật check-in → từ chối")
cis = c.get(f"/api/admin/x24-events/{eid}/checkins", headers=H).json["items"]
check(len(cis) == 1 and cis[0]["phone"] == "0912345678" and cis[0]["source"] == "kiosk", "BQL xem danh sách check-in")
csv = c.get(f"/api/admin/x24-events/{eid}/checkins?format=csv", headers=H)
check(csv.status_code == 200 and "Nguyễn Văn A" in csv.data.decode("utf-8-sig"), "tải danh sách check-in CSV")

# phân quyền BQL
from auth import hash_password
db.ex("INSERT INTO users(username,password_hash,role,full_name,active,created_at) VALUES(?,?,?,?,1,?)", ("bql_op", hash_password("Pw@2026xyz"), "CW", "BQL OP", t0))
H1 = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "bql_op", "password": "Pw@2026xyz"}).json["token"]}
check(c.get("/api/admin/x24-events", headers=H1).status_code == 403, "chưa được giao → không quản lý sự kiện")
check(c.put("/api/admin/x24-events/perms", headers=H, json={"perms": {"bql_op": ["ocean-park", "khong-co"]}}).json["perms"] == {"bql_op": ["ocean-park"]}, "S0 giao toà nhà cho BQL")
check(c.get("/api/auth/me", headers=H1).json["user"]["event_scopes"] == ["ocean-park"], "tài khoản BQL biết quyền sự kiện (hiện menu)")
mine = c.get("/api/admin/x24-events", headers=H1).json["items"]
check([e["id"] for e in mine] == [eid], "BQL chỉ thấy sự kiện của toà nhà mình")
check(c.post("/api/admin/x24-events", headers=H1, json={"title": "Sự kiện chung giả", "starts_at": t0 + 99}).status_code == 403, "BQL không đăng được sự kiện chung")
check(c.put(f"/api/admin/x24-events/{gid}", headers=H1, json={"title": "Sửa trộm", "starts_at": t0 + 99}).status_code == 403, "BQL không sửa được sự kiện chung")
r = c.put(f"/api/admin/x24-events/{eid}", headers=H1, json={"title": "Hội thảo logistics 2027 (đổi giờ)", "starts_at": t0 + 1800, "building": "ocean-park", "checkin": True})
check(r.json.get("ok"), "BQL sửa sự kiện toà nhà mình")
check(c.delete(f"/api/admin/x24-events/{gid}", headers=H).json["ok"] and gid not in {e["id"] for e in c.get("/api/public/x24-events").json["items"]}, "xoá sự kiện → biến mất khỏi trang")

# --- Mai: quảng cáo đang phát + địa điểm gần toà nhà
import sb as SB
b, _ = SB.building("ocean-park")
pid = db.ex("INSERT INTO pois(code,ward_slug,category,name,address,phone,hours,description,lat,lng,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("T-CF1", "", "cafe", "Cà phê Gió", "5 Đào Duy Anh", "0900000001", "7:00–22:00", "Cà phê, bánh ngọt", b["lat"] + 0.002, b["lng"], "published", t0, t0))
far = db.ex("INSERT INTO pois(code,ward_slug,category,name,address,lat,lng,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("T-FAR", "", "cafe", "Quán xa tít", "Hà Đông", b["lat"] + 0.2, b["lng"], "published", t0, t0))
aid = db.ex("INSERT INTO ads(title,media_type,media_url,duration_sec,priority,target_devices,target_wards,link_poi,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("Cà phê Gió giảm 20%", "image", "/media/ads/gio.jpg", 10, 0, json.dumps(["OP-01"]), "[]", pid, "published", t0, t0))
with app.test_request_context():
    o = M.outside("ocean-park")
check([a["ad"] for a in o["ads"]] == [aid] and o["ads"][0]["poi"] == pid, "Mai thấy quảng cáo đang phát trên màn toà nhà + địa điểm liên kết")
check(any(p["poi"] == pid and p["distance"] < 400 for p in o["places"]) and not any(p["poi"] == far for p in o["places"]), "chỉ lấy địa điểm gần toà nhà (≤ 2 km)")
ctx = M.chat_context("ocean-park") + M._outside_text(o)
check(f"[A{aid}] Cà phê Gió giảm 20%" in ctx and f"[P{pid}] Cà phê Gió" in ctx, "AI nhận danh sách quảng cáo + địa điểm ngoài toà nhà")
def fake(body, timeout=110):
    out = {"kind": "answer", "intent": "uống cà phê", "text": "Gần toà nhà có Cà phê Gió, đi bộ khoảng 4 phút.",
           "ads": [f"A{aid}", "A999"], "places": [f"P{pid}", "P999"], "units": []}
    return {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake
r = c.post("/api/public/sb/ocean-park/mai/ask", json={"q": "Muốn uống cà phê", "screen": "OP-01"}).json
check(r["ok"] and len(r["ads"]) == 1 and r["ads"][0]["url"].endswith("/media/ads/gio.jpg") and r["ads"][0]["place"]["name"] == "Cà phê Gió", "Mai trả lời kèm ảnh quảng cáo liên quan (bỏ id không có thật)")
pl = r["ads"][0]["place"]
check(pl["qr"] and f"poi={pid}" in pl["map_url"] and "from=" in pl["map_url"] and pl["walk_min"] >= 1, "chỉ đường ra ngoài: link bản đồ xanh24.com từ toà nhà + QR")
check(r["places"] == [], "địa điểm đã có trong thẻ quảng cáo thì không lặp lại")

# --- slide sự kiện trên màn chờ kiosk: QR mở thẳng trang chi tiết, nhãn "Sắp diễn ra", tự gỡ sự kiện đã qua
_k = open(os.path.join(ROOT, "web", "sb", "kiosk.html"), encoding="utf-8").read()
check("function evHtml" in _k and "evSoon" in _k and "feedSlides().length" in _k and "@keyframes soon" in _k,
      "kiosk: slide sự kiện xen kẽ quảng cáo ở màn chờ, nhãn Sắp diễn ra nhấp nháy")
import x24_events as _X
with app.app_context():
    _fk = _X.for_kiosk("ocean-park", "OP-01")
check(_fk and all(e.get("qr") for e in _fk), "gói dữ liệu kiosk: mỗi sự kiện có QR tới trang chi tiết")
# --- ẩn tin trùng khi hiển thị (web + kiosk), tin trên kiosk có QR lưu + chi tiết, tệp lịch .ics
_n0 = int(time.time())
_dup = [db.ex("INSERT INTO x24_events(title,summary,body,place,url,starts_at,ends_at,status,building,checkin,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'published','',0,?,?)",
              (tt, "tóm tắt", "Đoạn một.\n\nĐoạn hai.", "RIFF", "https://www.eventbrite.com/e/a-night-of-disco-2005080056424", _n0 + 30 * 86400, _n0 + 30 * 86400 + 3600, _n0, _n0))
        for tt in ("Đêm disco và giao lưu sáng tạo Hà Nội – Bristol tại RIFF", "Đêm disco giao lưu sáng tạo Hà Nội Bristol, phố Trương Hán Siêu")]
_ids = [x["id"] for x in c.get("/api/public/x24-events?limit=200").json["items"]]
check(_dup[0] in _ids and _dup[1] not in _ids, "trang /events ẩn tin trùng (cùng link nguồn) dù chưa gộp")
with app.app_context():
    _fk2 = [e for e in _X.for_kiosk("ocean-park", "OP-01") if e["event_id"] in _dup]
check(len(_fk2) == 1 and "Đoạn hai" in _fk2[0]["body"], "kiosk: không trùng, có nội dung cho cửa sổ chi tiết")
check("function evOpen" in _k and "data-ev=" in _k and "evqr" in _k, "kiosk: mỗi tin có QR, chạm vào tin mở chi tiết")
_ics = c.get(f"/api/public/x24-events/{_dup[0]}.ics")
check(_ics.status_code == 200 and b"BEGIN:VEVENT" in _ics.data and b"DTSTART:" in _ics.data and "text/calendar" in _ics.content_type, "tệp lịch .ics để thêm vào lịch điện thoại")
_pg = open(os.path.join(ROOT, "web", "events", "index.html"), encoding="utf-8").read()
check('P.get("save") === "1"' in _pg and ".ics" in _pg, "trang chi tiết: quét QR (save=1) tự lưu tin, nút Thêm vào lịch")
print(f"OK {ok} kiểm tra")
