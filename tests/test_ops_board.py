"""Kiểm soát công việc (server/ops_board.py): PR GitHub + việc tay thành bảng theo phòng, theo bước; ghi luồng luân chuyển."""
import os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_OPS": "1"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "PARTNER_DATABASE_URL", "GITHUB_RENDER_TOKEN"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import ops_board as O

ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

NOW = int(time.time())
iso = lambda days: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - int(days * 86400)))
def pr(n, title, body="", state="open", draft=False, merged=None, age=1):
    return {"number": n, "title": title, "body": body, "state": state, "draft": draft, "created_at": iso(age + 1),
            "merged_at": iso(merged) if merged is not None else None, "updated_at": iso(merged if merged is not None else age)}
PRS = [pr(1, "Sửa nút", "Phòng: 8\n\nMô tả"), pr(2, "Việc khác", f"https://claude.ai/code/project/x?thread={O.T}{O.DEPTS[3][4]}", draft=True),
       pr(3, "Xưởng game: 50 màn", state="closed", merged=1), pr(4, "Kiosk mới", state="closed", merged=6), pr(5, "Phim cũ", state="closed", merged=40),
       pr(6, "Mai bỏ", state="closed"), pr(7, "Không rõ gì"), pr(8, "Sổ Xu", "**Phòng:** 6")]
calls, fail = [], [False]
def fetch():
    calls.append(1)
    if fail[0]:
        raise OSError("khoá-bí-mật")
    return PRS
O._fetch = fetch

app = create_app(); c = app.test_client()
H = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
U = "/api/admin/ops"
get = lambda extra="": c.get(U + extra, headers=H).json
by = lambda d, n: next((x for x in d["items"] if x["pr"] == n), None)

# --- quyền
check(c.get(U).status_code == 401 and c.post(U + "/tasks", json={}).status_code == 401, "chưa đăng nhập: từ chối")
from auth import issue_token, hash_password
for role in ("S1", "CW"):
    uid = db.ex("INSERT INTO users(username,password_hash,role,active,created_at) VALUES(?,?,?,1,?)", ("u" + role, hash_password("Admin@2026x"), role, NOW))
    h = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "u" + role, "password": "Admin@2026x"}).json["token"]}
    check(c.get(U, headers=h).status_code == 403 and c.post(U + "/tasks", json={"title": "a", "dept": 1}, headers=h).status_code == 403, f"vai trò {role}: không xem, không thêm được")

# --- PR
d = get()
check(len(d["depts"]) == 14 and {x["n"] for x in d["depts"]} == set(range(1, 15)), "đủ 14 phòng")
check(by(d, 1)["dept"] == 8 and not by(d, 1)["guess"] and by(d, 8)["dept"] == 6, "phòng lấy từ dòng 'Phòng: N'")
check(by(d, 2)["dept"] == 4 and not by(d, 2)["guess"], "phòng lấy từ link thread")
check(by(d, 3)["dept"] == 1 and by(d, 3)["guess"] and by(d, 7)["dept"] == 0, "đoán theo tiêu đề, không đoán được thì để trống")
check([by(d, n)["stage"] for n in (1, 2, 3, 4)] == ["review", "doing", "live", "done"], "bước đi theo trạng thái PR")
check(by(d, 1)["waits"] and not by(d, 2)["waits"], "PR đang mở thì chờ duyệt, PR nháp thì không")
check(by(d, 5) is None and by(d, 6) is None, "PR gộp quá 14 ngày và PR đóng không gộp thì ẩn")
get(); check(len(calls) == 1, "trong 3 phút chỉ hỏi GitHub một lần")

# --- việc tay
post = lambda b: c.post(U + "/tasks", json=b, headers=H)
put = lambda i, b: c.put(f"{U}/tasks/{i}", json=b, headers=H)
for bad in ({"dept": 3}, {"title": "a", "dept": 15}, {"title": "a", "dept": "x"}, {"title": "a", "dept": 3, "stage": "zzz"}, {"title": "a", "dept": 3, "due": "31/12"}):
    check(post(bad).status_code == 400, f"dữ liệu sai bị từ chối: {bad}")
r = post({"title": "Ký hợp đồng", "dept": 10, "helpers": [9, 10, 99, "6"], "waits": True, "due": "2026-12-31"})
tid = r.json["id"]
x = next(x for x in get()["items"] if x["id"] == tid)
check(r.status_code == 200 and x["helpers"] == [9, 6] and x["stage"] == "new" and x["waits"], "thêm việc, bỏ phòng phối hợp sai hoặc trùng")
check(put(tid, {"dept": 9, "stage": "gate"}).status_code == 200, "chuyển việc sang phòng khác")
m = next(m for m in get()["moves"] if m["title"] == "Ký hợp đồng" and m["from_dept"])
check((m["from_dept"], m["to_dept"], m["from_stage"], m["to_stage"]) == (10, 9, "new", "gate"), "luồng luân chuyển ghi đúng phòng và bước")
put(tid, {"note": "chỉ sửa ghi chú"})
n = db.q("SELECT COUNT(*) AS n FROM ops_moves WHERE task_id=?", (tid,), one=True)["n"]
x = next(x for x in get()["items"] if x["id"] == tid)
check(n == 2 and x["title"] == "Ký hợp đồng" and x["due"] == "2026-12-31", "sửa ghi chú không tạo dòng luân chuyển, trường khác giữ nguyên")
check(put(9999, {"title": "a"}).status_code == 404, "sửa việc không có: 404")

# --- việc gắn PR
t2 = post({"title": "Rà an ninh", "dept": 8, "pr": 1}).json["id"]
g1 = [x for x in get()["items"] if x["pr"] == 1]
check(len(g1) == 1 and g1[0]["id"] == t2 and g1[0]["stage"] == "review" and g1[0]["waits"] and g1[0]["url"], "việc gắn PR hiện một lần, đi theo PR")
put(tid, {"stage": "drop"}); check(all(x["id"] != tid for x in get()["items"]), "bỏ việc thì không còn trên bảng")

# --- GitHub lỗi, chưa bật
fail[0] = True
gh = db.get_setting(O.K_GH, {}); gh["try_at"] = 0; db.set_setting(O.K_GH, gh)
d = get(); check(d["github"]["error"].startswith("OSError") and "khoá" not in d["github"]["error"] and by(d, 3), "GitHub lỗi: giữ danh sách cũ, báo loại lỗi, không lộ nội dung")
k = len(calls); get("?fresh=1"); check(len(calls) == k, "bấm Cập nhật liên tục không hỏi dồn GitHub")
os.environ["XANH24_OPS"] = ""
d = get(); check(not d["enabled"] and by(d, 1) and not any(x["id"] for x in d["items"]) and post({"title": "a", "dept": 1}).status_code == 409, "chưa bật: vẫn xem được PR, không thêm được việc")
print(f"OK: {ok} kiểm tra")
