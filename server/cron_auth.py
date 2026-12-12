"""Kiểm tra quyền gọi các đường cron (cron-job.org...).

Chấp nhận bất kỳ mã nào trong CRON_SECRET hoặc GO_CRON_TOKEN (trước đây mỗi đường chỉ so với
một biến, nên khi đặt cả hai biến khác nhau thì một trong hai job luôn bị 401).
Mã có thể gửi qua: header "Authorization: Bearer <mã>" (không phân biệt hoa thường, bỏ dấu
nháy/khoảng trắng thừa), header "X-Cron-Key: <mã>", hoặc tham số ?key=<mã>.
"""
import hmac
import os

from flask import request


def _clean(s):
    s = (s or "").strip().strip('"').strip("'").strip()
    if s[:7].lower() == "bearer ":
        s = s[7:]
    elif s[:6].lower() == "bearer":
        s = s[6:]
    return s.strip().strip('"').strip("'").strip()


def tokens():
    return [t for t in {_clean(os.environ.get("CRON_SECRET")), _clean(os.environ.get("GO_CRON_TOKEN"))} if t]


def cron_ok():
    want = tokens()
    if not want:
        return False
    got = [_clean(request.headers.get("Authorization")), _clean(request.headers.get("X-Cron-Key")),
           _clean(request.args.get("key"))]
    return any(g and hmac.compare_digest(w.encode(), g.encode()) for g in got for w in want)
