"""Cổng đối tác Go!: màn toà nhà chỉ nhận quảng cáo doanh nghiệp; bằng chứng phát = ảnh chụp màn hình đúng quảng cáo của khách."""
import os, sys, tempfile, time
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import go_venue, screen_shots

app = create_app()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

APP_HTML = os.path.join(ROOT, "web", "go", "app.html")

# màn toà nhà lấy từ hồ sơ toà nhà
bs = go_venue.building_screens()
check("OP-01" in bs and bs["OP-01"]["building"] == "ocean-park", "OP-01 là màn toà nhà Ocean Park")
check(not any(c.startswith("CG-") for c in bs), "màn công viên không bị coi là màn toà nhà")

# loại mẫu đọc từ app.html
types = go_venue.builtin_types(APP_HTML)
check(len(types) > 200 and types.get(1) == "me", "đọc được loại mẫu dựng sẵn (mẫu 1 Tỏ tình = cá nhân)")
biz = next(t for t, k in types.items() if k == "biz")
check(go_venue.is_personal(1, APP_HTML) and not go_venue.is_personal(biz, APP_HTML), "phân biệt mẫu cá nhân / doanh nghiệp")
check(go_venue.is_personal(50003, APP_HTML, "tinh") and not go_venue.is_personal(50003, APP_HTML, "food"), "mẫu động theo tag")

# luật nội dung
check(go_venue.venue_problem(["CG-01", "CG-02"], True, False) is None, "mẫu cá nhân vẫn đặt được màn công viên")
bad = go_venue.venue_problem(["CG-01", "OP-01"], True, False)
check(bad and "Ocean Park" in bad, "mẫu cá nhân bị chặn ở màn toà nhà, báo rõ toà nhà")
check(go_venue.venue_problem(["OP-01"], False, False) is None, "mẫu doanh nghiệp đặt được màn toà nhà")
check(go_venue.venue_problem(["OP-01"], True, True) is None, "ảnh/thiết kế riêng (duyệt tay) đặt được màn toà nhà")

# bằng chứng phát: chỉ ảnh lúc quảng cáo của chiến dịch đang hiển thị, đúng màn, trong khoảng ngày
VN = timezone(timedelta(hours=7))
now = int(time.time())
jpg = b"\xff\xd8\xff\xe0" + b"0" * 100
screen_shots.save_shot("OP-01", jpg, now - 600, 41)       # quảng cáo của chiến dịch
screen_shots.save_shot("OP-01", jpg, now - 300, 99)       # quảng cáo khác
screen_shots.save_shot("CG-01", jpg, now - 200, 42)       # chiến dịch, màn khác
screen_shots.save_shot("CG-09", jpg, now - 100, 41)       # màn không thuộc chiến dịch
today = datetime.now(VN).date()
items = screen_shots.campaign_shots(["OP-01", "CG-01"], [41, 42], today - timedelta(days=2), today)
check(len(items) == 2 and {i["device"] for i in items} == {"OP-01", "CG-01"}, "chỉ lấy ảnh đúng quảng cáo và đúng màn của chiến dịch")
check(items[0]["at"] > items[1]["at"] and all(i["url"] for i in items), "mới nhất trước, có link xem ảnh")
c = app.test_client()
check(c.get(items[0]["url"]).status_code == 200, "link ảnh mở được không cần đăng nhập quản trị (có chữ ký)")
check(screen_shots.campaign_shots(["OP-01"], [41], today + timedelta(days=1), today + timedelta(days=3)) == [], "chiến dịch chưa chạy: không có ảnh")
check(screen_shots.campaign_shots(["OP-01"], [], today, today) == [], "chưa lên lịch (không có quảng cáo): không có ảnh")
print(f"OK {ok} checks")
