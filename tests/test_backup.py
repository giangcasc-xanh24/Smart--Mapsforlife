"""Sao lưu mỗi đêm: mã hoá, gửi email một lần mỗi ngày, báo khi lỗi; khôi phục sang CSDL trống ra đúng dữ liệu và cấu trúc.
Phần Postgres chạy khi có hai CSDL TRỐNG: TEST_BACKUP_PG_A, TEST_BACKUP_PG_B. Không có thì chỉ thử phần còn lại."""
import email, email.policy, glob, io, json, os, subprocess, sys, tempfile, zipfile
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, B = os.environ.get("TEST_BACKUP_PG_A", ""), os.environ.get("TEST_BACKUP_PG_B", "")
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "CRON_SECRET": "cron-test-key", "GO_MAIL_MODE": "outbox", "XANH24_XU": "1", "XANH24_PG_SCHEMA": "app"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_PARTNER", "XANH24_BACKUP_KEY", "XANH24_BACKUP_MAIL"):
    os.environ.pop(k, None)
if A:
    import psycopg
    with psycopg.connect(A, autocommit=True) as c:
        for f in sorted(glob.glob(ROOT + "/server/migrations_partner/*.sql")):
            c.execute(open(f, encoding="utf-8").read())
    os.environ.update({"DATABASE_URL": A, "DATABASE_URL_PARTNER": A})
sys.path.insert(0, os.path.join(ROOT, "server"))
import backup, db, screen_watch
from app import create_app
app = create_app(); c = app.test_client(); n = 0
def check(cond, msg):
    global n
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    n += 1; print("  ✓", msg)

KEY = "mat-khau-sao-luu-dai"
URL, H = "/api/public/backup/cron", {"Authorization": "Bearer cron-test-key"}
blob = backup.encrypt(b"so xu", KEY)
check(b"so xu" not in blob and backup.decrypt(blob, KEY) == b"so xu", "mã hoá rồi mở lại được bằng đúng mật khẩu")
for pw, data in (("sai-mat-khau-sao-luu", blob), (KEY, blob[:-1] + bytes([blob[-1] ^ 1]))):
    try:
        backup.decrypt(data, pw); bad = False
    except Exception:
        bad = True
    check(bad, "sai mật khẩu hoặc tệp bị sửa thì không mở được")
check(c.get(URL).status_code == 401, "người ngoài không gọi được")
check(c.get(URL, headers=H).get_json() == {"ok": True, "skipped": True}, "chưa đặt mật khẩu thì không làm gì")
os.environ["XANH24_BACKUP_KEY"] = "ngan"
check(c.get(URL, headers=H).get_json().get("skipped"), "mật khẩu quá ngắn coi như chưa đặt")
os.environ["XANH24_BACKUP_KEY"] = KEY
said = []
screen_watch.alert = lambda code, text, **k: said.append(text)
s = json.load(open(os.path.join(ROOT, "vercel.json")))["schedules"]["db-backup"]
check(s["path"] == URL and s["schedule"] == "10,40 1-3 * * *", "có lịch chạy trong vercel.json")
with app.app_context():
    real, backup._sources = backup._sources, lambda: []
    backup.run(datetime(2026, 12, 27, 1, 10, tzinfo=backup.ICT)); early = len(said)
    r = backup.run(datetime(2026, 12, 27, 3, 40, tzinfo=backup.ICT))
    check(not r["ok"] and early == 0 and len(said) == 1 and "chưa sao lưu" in said[0], "lỗi thì chỉ báo Telegram ở lượt cuối trong đêm")
    backup._sources = real
if A:
    with app.app_context():
        for i, t in enumerate(["tiếng Việt có dấu", "dòng\nmới\tvà tab \\ gạch", None, "", "\\N"]):
            db.ex("INSERT INTO xu_ledger(account_id,bucket,kind,amount,balance_before,balance_after,ref_type,ref_id,reason,op_id,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (i, "mua", "t", 10, 0, 10, "t", str(i), t, i, "a", 1))
        db.ex("INSERT INTO media_files(path,mime,data,size,created_at) VALUES('a','b',?,3,1)", (b"\x00\xff1",))
    r = c.get(URL, headers=H)
    check(r.status_code == 200 and r.get_json()["rows"] > 0, "sao lưu chạy được trên Postgres thật")
    check(c.get(URL, headers=H).get_json().get("done"), "mỗi ngày chỉ gửi một lần")
    box = glob.glob(tmp + "/go-mail-outbox/*.eml")
    m = email.message_from_string(open(box[0], encoding="utf-8").read(), policy=email.policy.default)
    att = next(m.iter_attachments())
    check(len(box) == 1 and att.get_filename().endswith(".x24bk"), "email có một tệp đính kèm đã mã hoá")
    f = os.path.join(tmp, "a.x24bk"); open(f, "wb").write(att.get_content())
    z = zipfile.ZipFile(io.BytesIO(backup.decrypt(open(f, "rb").read(), KEY)))
    man = json.loads(z.read("manifest.json"))
    check({t["schema"] for t in man["tables"]} == {"app", "partner"} and "app.media_files.copy" not in z.namelist(), "đủ hai schema, bỏ ảnh")
    tool = [sys.executable, ROOT + "/tools/khoi_phuc_sao_luu.py", f, "--vao"]
    p = subprocess.run(tool + [A], capture_output=True, text=True)
    check(p.returncode != 0 and "đã có bảng" in p.stderr, "không ghi đè vào CSDL đang có dữ liệu")
    p = subprocess.run(tool + [B], capture_output=True, text=True)
    check(p.returncode == 0, "khôi phục sang CSDL trống: " + p.stderr[-600:])
    with psycopg.connect(A) as x, psycopg.connect(B) as y:
        for t in man["tables"]:
            if t["rows"] is None or t["name"] == "settings":   # settings có thêm backup_last ghi sau khi xuất
                continue
            q = f'SELECT md5(coalesce(string_agg(t::text, chr(10) ORDER BY t::text), \'\')), count(*) FROM {t["schema"]}."{t["name"]}" t'
            a, b = x.execute(q).fetchone(), y.execute(q).fetchone()
            if a != b or a[1] != t["rows"]:
                check(False, f"{t['name']} khác nhau {a} {b}")
        check(True, "mọi bảng giống hệt bản gốc")
        q = "INSERT INTO app.xu_ledger(account_id,bucket,kind,amount,balance_before,balance_after,ref_type,ref_id,reason,op_id,actor,created_at) VALUES(9,'mua','t',1,0,1,'t','9','x',9,'a',1) RETURNING id"
        check(y.execute(q).fetchone()[0] == y.execute("SELECT max(id) FROM app.xu_ledger").fetchone()[0] == 6, "số thứ tự chạy tiếp, không trùng mã cũ")
    shape = lambda u: sorted(l for l in subprocess.run(["pg_dump", "-s", "-O", "-x", "-n", "app", "-n", "partner", u], capture_output=True, text=True, check=True).stdout.splitlines()
                             if l.strip() and not l.startswith(("--", "\\")))
    a, b = shape(A), shape(B)
    check(a == b, "cấu trúc giống hệt bản gốc: " + str([l for l in a if l not in b][:5] + [l for l in b if l not in a][:5]))
    env = dict(os.environ, DATABASE_URL=B, DATABASE_URL_PARTNER=B, XANH24_DATA_DIR=tempfile.mkdtemp())
    p = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,'server');from app import create_app;c=create_app().test_client();print(c.get('/api/public/bootstrap').status_code)"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    check(p.stdout.strip().endswith("200"), "ứng dụng chạy được trên CSDL vừa khôi phục " + p.stderr[-400:])
print(f"OK {n}")
