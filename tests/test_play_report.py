"""Lịch phát & Báo cáo: tổng hợp nhật ký lượt phát (dv_plays), xuất CSV, lịch phát theo màn (màn toà nhà chỉ phát quảng cáo đặt riêng)."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_DEVICE_V1"] = "1"
os.environ["XANH24_SB"] = "1"
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

with app.app_context():
    t = db.now()
    if not db.q("SELECT 1 FROM devices WHERE code='HK-01'", one=True):
        db.ex("INSERT INTO devices(code,name,ward_slug,address,lat,lng,created_at) VALUES(?,?,?,?,?,?,?)", ("HK-01", "Màn UBND", "hoan-kiem", "", 21.03, 105.85, t))
    def ad(title, url, td, status="published", start=None, end=None):
        db.ex("INSERT INTO ads(title,media_type,media_url,duration_sec,priority,target_devices,target_wards,status,start_at,end_at,created_at,updated_at) "
              "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (title, "video", url, 10, 0, json.dumps(td), "[]", status, start, end, t, t))
        return db.q("SELECT MAX(id) AS i FROM ads", one=True)["i"]
    a1 = ad("QC toà nhà", "/media/2026/12/abc.mp4", ["OP-01"])
    a2 = ad("Chiến dịch quán cà phê", "https://xanh24.com/go/play/12", ["HK-01"], start=t + 86400)
    a3 = ad("Quảng cáo chung", "/uploads/x.mp4", [], status="pending")
    for i in range(5):
        db.ex("INSERT INTO dv_plays(device_uid,event_id,device_code,ad_id,campaign_id,started_at,duration_ms,offline,received_at) VALUES(?,?,?,?,?,?,?,?,?)",
              ("u1", f"e{i}", "OP-01", a1, None, t - (i + 1) * 3600, 10000, 1 if i == 0 else 0, t))
    db.ex("INSERT INTO dv_plays(device_uid,event_id,device_code,ad_id,campaign_id,started_at,duration_ms,offline,received_at) VALUES(?,?,?,?,?,?,?,?,?)",
          ("u2", "x1", "HK-01", a2, 12, t - 60, 8000, 0, t))

r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
check(c.get("/api/admin/plays").status_code == 401, "báo cáo cần đăng nhập")
d = c.get("/api/admin/plays", headers=H).json
check(d["enabled"] and d["total"] == 6 and d["total_ms"] == 58000, "đếm đủ 6 lượt, 58 giây hiển thị trong 7 ngày")
check(len(d["days"]) == 7 and sum(x["plays"] for x in d["days"]) == 6, "chia theo 7 ngày (giờ Việt Nam)")
check(d["by_device"][0]["code"] == "OP-01" and d["by_device"][0]["plays"] == 5, "tổng hợp theo màn")
check({x["title"]: x["kind"] for x in d["by_ad"]} == {"QC toà nhà": "internal", "Chiến dịch quán cà phê": "partner"}, "phân biệt quảng cáo nội bộ / đối tác")
check(d["log"][0]["device"] == "HK-01" and any(x["offline"] for x in d["log"]), "nhật ký mới nhất trước, đánh dấu lượt ghi khi mất mạng")
d = c.get("/api/admin/plays?device=HK-01", headers=H).json
check(d["total"] == 1, "lọc theo màn")
r = c.get("/api/admin/plays?format=csv&device=OP-01", headers=H)
txt = r.get_data(as_text=True)
check(r.status_code == 200 and "attachment" in r.headers["Content-Disposition"] and txt.startswith("﻿") and txt.count("\n") == 6 and "QC toà nhà" in txt,
      "xuất CSV có BOM cho Excel, đủ dòng")
s = c.get("/api/admin/schedule", headers=H).json
dv = {x["code"]: x for x in s["devices"]}
op = [i["title"] for i in dv["OP-01"]["items"]]
check(dv["OP-01"]["building"] and op == ["QC toà nhà"], "màn toà nhà chỉ có quảng cáo đặt riêng (không nhận quảng cáo chung)")
cg = {i["title"]: i for i in dv["HK-01"]["items"]}
check({"Chiến dịch quán cà phê", "Quảng cáo chung"} <= set(cg), "màn công cộng nhận cả quảng cáo đặt riêng và quảng cáo chung")
check(not cg["Chiến dịch quán cà phê"]["live"] and cg["Chiến dịch quán cà phê"]["kind"] == "partner", "chiến dịch chưa tới giờ: chưa phát")
check(cg["Quảng cáo chung"]["status"] == "pending" and not cg["Quảng cáo chung"]["live"], "quảng cáo chờ duyệt hiện nhưng không phát")
check(dv["OP-01"]["items"][0]["plays_24h"] == 5 and dv["OP-01"]["items"][0]["live"], "lượt 24h theo màn và quảng cáo")

# trang duyệt cũ /go/review chuyển sang tab mới trong /admin
if any(x.rule == "/go/review" for x in app.url_map.iter_rules()):  # module đối tác cần Postgres, có thể không bật khi thử
    r = c.get("/go/review")
    check(r.status_code == 302 and r.headers["Location"].endswith("/admin/#/plays/review"), "/go/review chuyển về /admin → Duyệt quảng cáo đối tác")
print(f"OK {ok} checks")
