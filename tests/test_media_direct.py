"""Tải video/tệp lớn thẳng lên kho (tránh giới hạn 4,5 MB của Vercel) và phát qua /media/<…> chuyển hướng link ký."""
import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY", "XANH24_MEDIA_BUCKET"):
    os.environ.pop(k, None)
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

r = c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"})
H = {"Authorization": "Bearer " + r.json["token"]}
V = {"filename": "QC TOÀ NHÀ.mp4", "size": 9927611, "kind": "video"}

check(c.post("/api/admin/upload/sign", json=V).status_code == 401, "cần đăng nhập")
r = c.post("/api/admin/upload/sign", json=V, headers=H)
check(r.status_code == 503 and "SUPABASE" in r.json["error"], "báo rõ khi chưa cấu hình kho")

os.environ["SUPABASE_URL"] = "https://x.supabase.co"; os.environ["SUPABASE_SERVICE_KEY"] = "k"
calls = []
def fake(path, payload):
    calls.append((path, payload))
    if path.startswith("object/upload/sign/"):
        return {"url": "/object/upload/sign/" + path.split("object/upload/sign/")[1] + "?token=abc"}
    return {"signedURL": "/object/sign/" + path.split("object/sign/")[1] + "?token=read"}
media._sb_post = fake

r = c.post("/api/admin/upload/sign", json=V, headers=H)
check(r.status_code == 200 and r.json["url"].startswith("/media/") and r.json["url"].endswith(".mp4"), "cấp đường dẫn /media/… cho video")
check(r.json["upload_url"].startswith("https://x.supabase.co/storage/v1/object/upload/sign/kiosk-releases/media/") and "token=abc" in r.json["upload_url"],
      "link tải lên trỏ thẳng vào bucket, thư mục media/")
check(r.json["content_type"] == "video/mp4", "loại nội dung video/mp4")
rel = r.json["url"][len("/media/"):]
check(c.post("/api/admin/upload/sign", json={**V, "filename": "a.exe"}, headers=H).status_code == 400, "chặn đuôi tệp lạ")
check(c.post("/api/admin/upload/sign", json={**V, "size": 500 * 1024 * 1024}, headers=H).status_code == 400, "chặn tệp quá 200 MB")

g = c.get(r.json["url"])
check(g.status_code == 302 and g.headers["Location"].startswith("https://x.supabase.co/storage/v1/object/sign/kiosk-releases/media/" + rel),
      "/media/… chuyển hướng sang link ký")
g2 = c.get("/media-net/" + rel)
check(g2.status_code == 302 and "/kiosk-releases/media/" + rel in g2.headers["Location"], "/media-net/… (kiosk bỏ qua bản trên ổ) cũng chuyển sang link ký")
n = len(calls); c.get(r.json["url"])
check(len(calls) == n, "link ký được lưu đệm")
check(c.get("/media/../secret.mp4").status_code == 404 and c.get("/media/2026/12/zz.mp4").status_code == 404, "chặn đường dẫn lạ")
check(c.post("/api/admin/upload", data={}, headers=H).status_code == 400, "đường tải cũ (ảnh nhỏ) vẫn hoạt động")
import app as A
r = c.get("/admin")
et = r.headers.get("ETag") or ""
check(et.endswith("." + A.BUILD_TAG + '"') and "Last-Modified" not in r.headers, "ETag trang gắn mã bản triển khai")
check(c.get("/admin", headers={"If-None-Match": et}).status_code == 304, "cùng bản triển khai → 304")
check(c.get("/admin", headers={"If-None-Match": et.replace("." + A.BUILD_TAG, "")}).status_code == 200, "ETag của bản cũ → tải lại trang mới")
check(c.get("/admin", headers={"If-Modified-Since": "Wed, 09 Dec 2099 00:00:00 GMT"}).status_code == 200, "bỏ qua If-Modified-Since (mtime trên Vercel cố định)")
print(f"OK {ok} checks")
