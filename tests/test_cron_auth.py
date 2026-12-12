import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from flask import Flask
import cron_auth

app = Flask(__name__)
ok = 0
def check(c, m):
    global ok
    if not c: print("FAIL", m); sys.exit(1)
    ok += 1

def run(env, **kw):
    for k in ("CRON_SECRET", "GO_CRON_TOKEN"): os.environ.pop(k, None)
    os.environ.update(env)
    with app.test_request_context("/", **kw):
        return cron_auth.cron_ok()

both = {"CRON_SECRET": "aaa", "GO_CRON_TOKEN": "bbb"}
check(not run({}, headers={"Authorization": "Bearer x"}), "không có biến → từ chối")
check(run(both, headers={"Authorization": "Bearer aaa"}), "CRON_SECRET")
check(run(both, headers={"Authorization": "Bearer bbb"}), "GO_CRON_TOKEN cũng được")
check(run(both, headers={"Authorization": "bearer  aaa "}), "chữ thường + khoảng trắng")
check(run(both, headers={"Authorization": '"Bearer aaa"'}), "dán kèm dấu nháy")
check(run(both, headers={"Authorization": "aaa"}), "quên chữ Bearer")
check(run(both, headers={"X-Cron-Key": "bbb"}), "X-Cron-Key")
check(run(both, query_string={"key": "aaa"}), "?key=")
check(not run(both, headers={"Authorization": "Bearer ccc"}), "sai mã")
check(not run(both), "không gửi mã")
check(run({"CRON_SECRET": " aaa\n"}, headers={"Authorization": "Bearer aaa"}), "biến có xuống dòng thừa")
print(ok, "OK")
