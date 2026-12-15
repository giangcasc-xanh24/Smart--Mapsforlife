"""Đánh giá địa điểm của người dùng Xanh24 (Giang chọn 13/12/2026): chấm 1–5 sao + nhận xét, chỉ tài khoản đã đăng nhập.

- Mỗi tài khoản một đánh giá cho mỗi địa điểm (gửi lại = sửa). Hiện ngay; quản trị ẩn / hiện lại được.
- Điểm trung bình + số lượt đánh giá đi kèm danh sách và chi tiết địa điểm (rating: {avg, n}).
- Tên người đánh giá hiện rút gọn ("Giang N."), không lộ email / số điện thoại.
Bảng poi_reviews chỉ được tạo khi XANH24_REVIEWS=1 (SQL: server/migrations_main/0010_poi_reviews.sql). Chưa bật thì
API trả enabled=false và giao diện ẩn phần đánh giá.
"""
import os
import re
import threading
import time

from flask import Blueprint, jsonify, request

from auth import audit, require
from cms import authenticate, error
from db import connect, ex, now, q

rv = Blueprint("poi_reviews", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS poi_reviews(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  poi_id INTEGER NOT NULL,
  account_id INTEGER NOT NULL,
  stars INTEGER NOT NULL,
  comment TEXT DEFAULT '',
  status TEXT DEFAULT 'published',
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  UNIQUE(poi_id, account_id)
);
CREATE INDEX IF NOT EXISTS poi_reviews_poi ON poi_reviews(poi_id, status)
"""
MAX_COMMENT = 1000
PAGE = 20


def enabled():
    return os.environ.get("XANH24_REVIEWS", "").strip() == "1"


def init_reviews(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
    finally:
        conn.close()
    log("  (Đánh giá địa điểm: bảng poi_reviews sẵn sàng)")
    return True


# ------------------------------------------------------------------ điểm trung bình (đệm 60 giây trong mỗi máy chủ)
_cache = {"t": 0, "map": {}}
_lock = threading.Lock()


def _drop_cache():
    with _lock:
        _cache["t"] = 0


def ratings():
    """{poi_id: {"avg": 4.3, "n": 12}} cho mọi địa điểm có đánh giá đang hiện."""
    if not enabled():
        return {}
    if time.time() - _cache["t"] > 60:
        try:
            m = {int(r["poi_id"]): {"avg": round(float(r["s"]) / r["n"], 1), "n": int(r["n"])}
                 for r in q("SELECT poi_id, COUNT(*) n, SUM(stars) s FROM poi_reviews WHERE status='published' GROUP BY poi_id")}
        except Exception as e:  # noqa
            print(f"  (poi_reviews: đọc điểm lỗi {type(e).__name__}: {e})")
            m = {}
        with _lock:
            _cache.update(t=time.time(), map=m)
    return _cache["map"]


def rating_of(poi_id):
    return ratings().get(int(poi_id))


def short_name(full_name, username=""):
    """"Nguyễn Văn Giang" → "Giang N." (tên gọi + chữ cái đầu của họ)."""
    parts = [p for p in re.split(r"\s+", str(full_name or "").strip()) if p]
    if not parts:
        u = str(username or "").strip()
        return (u[:2] + "***") if u else "Người dùng Xanh24"
    if len(parts) == 1:
        return parts[0][:30]
    return f"{parts[-1][:30]} {parts[0][0].upper()}."


def clean_comment(text):
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(text or ""))
    t = re.sub(r"\n{3,}", "\n\n", t.replace("\r\n", "\n")).strip()
    return t[:MAX_COMMENT]


def _visible_poi(pid):
    return q("SELECT id FROM pois p WHERE p.id=? AND p.status='published' AND NOT EXISTS "
             "(SELECT 1 FROM cms_pins cp WHERE cp.poi_id=p.id AND "
             "(cp.active=0 OR cp.approved_at IS NULL OR cp.expires_at IS NULL OR cp.expires_at<=?))", (pid, now()), one=True)


def _item(r, me=None):
    return {"id": r["id"], "stars": r["stars"], "comment": r["comment"] or "", "name": short_name(r["full_name"], r["username"]),
            "created_at": r["created_at"], "updated_at": r["updated_at"], "mine": bool(me and r["account_id"] == me)}


def summary(pid, me=None, page=0):
    rows = q("SELECT stars, COUNT(*) n FROM poi_reviews WHERE poi_id=? AND status='published' GROUP BY stars", (pid,))
    dist = {str(s): 0 for s in range(1, 6)}
    for r in rows:
        dist[str(int(r["stars"]))] = int(r["n"])
    n = sum(dist.values())
    avg = round(sum(int(k) * v for k, v in dist.items()) / n, 1) if n else None
    items = [_item(r, me) for r in q(
        "SELECT r.*, a.full_name, a.username FROM poi_reviews r JOIN cms_accounts a ON a.id=r.account_id "
        "WHERE r.poi_id=? AND r.status='published' ORDER BY (r.comment<>'') DESC, r.updated_at DESC LIMIT ? OFFSET ?",
        (pid, PAGE, page * PAGE))]
    mine = None
    if me:
        r = q("SELECT r.*, a.full_name, a.username FROM poi_reviews r JOIN cms_accounts a ON a.id=r.account_id "
              "WHERE r.poi_id=? AND r.account_id=?", (pid, me), one=True)
        if r:
            mine = dict(_item(r, me), status=r["status"])
    return {"enabled": True, "avg": avg, "n": n, "dist": dist, "items": items, "mine": mine,
            "more": n > (page + 1) * PAGE}


# ------------------------------------------------------------------ API công khai / người dùng
@rv.route("/api/public/pois/<int:pid>/reviews")
def public_reviews(pid):
    if not enabled():
        return jsonify(enabled=False, avg=None, n=0, items=[], mine=None)
    if not _visible_poi(pid):
        return error("Không tìm thấy địa điểm", 404)
    import x24_events_auto
    me = x24_events_auto.account_id()
    page = min(max(int(request.args.get("page") or 0), 0), 50)
    return jsonify(summary(pid, me, page))


@rv.route("/api/user/reviews/<int:pid>", methods=["POST", "PUT", "DELETE"])
@authenticate
def my_review(pid):
    if not enabled():
        return error("Chức năng đánh giá chưa bật", 404)
    import x24_events_auto
    me = x24_events_auto.account_id()  # chỉ tài khoản Xanh24 (cms_accounts); quản trị viên bảng users không đánh giá thay khách
    if not me:
        return error("Hãy đăng nhập bằng tài khoản người dùng Xanh24", 403)
    if request.method == "DELETE":
        ex("DELETE FROM poi_reviews WHERE poi_id=? AND account_id=?", (pid, me))
        _drop_cache()
        return jsonify(summary(pid, me))
    if not _visible_poi(pid):
        return error("Địa điểm không còn hiển thị", 404)
    d = request.get_json(silent=True) or {}
    try:
        stars = int(d.get("stars"))
    except (TypeError, ValueError):
        stars = 0
    if not 1 <= stars <= 5:
        return error("Hãy chọn từ 1 đến 5 sao")
    comment = clean_comment(d.get("comment"))
    if re.search(r"https?://|www\.", comment, re.I):
        return error("Nhận xét không được chứa đường link")
    old = q("SELECT id, status FROM poi_reviews WHERE poi_id=? AND account_id=?", (pid, me), one=True)
    t = now()
    if old:
        # nhận xét đã bị quản trị ẩn thì sửa vẫn giữ ẩn
        ex("UPDATE poi_reviews SET stars=?, comment=?, updated_at=? WHERE id=?", (stars, comment, t, old["id"]))
    else:
        ex("INSERT INTO poi_reviews(poi_id,account_id,stars,comment,status,created_at,updated_at) VALUES(?,?,?,?,'published',?,?)",
           (pid, me, stars, comment, t, t))
    _drop_cache()
    return jsonify(summary(pid, me))


# ------------------------------------------------------------------ quản trị
@rv.route("/api/admin/reviews")
@require()
def admin_list():
    if not enabled():
        return jsonify(enabled=False, items=[])
    st = request.args.get("status") or ""
    sql = ("SELECT r.*, a.full_name, a.username, a.email, p.name poi_name FROM poi_reviews r "
           "JOIN cms_accounts a ON a.id=r.account_id JOIN pois p ON p.id=r.poi_id")
    args = []
    if st in ("published", "hidden"):
        sql += " WHERE r.status=?"
        args.append(st)
    sql += " ORDER BY r.updated_at DESC LIMIT 300"
    items = [{"id": r["id"], "poi_id": r["poi_id"], "poi_name": r["poi_name"], "stars": r["stars"], "comment": r["comment"],
              "status": r["status"], "name": r["full_name"] or r["username"], "email": r["email"] or "",
              "updated_at": r["updated_at"]} for r in q(sql, args)]
    return jsonify(enabled=True, items=items)


@rv.route("/api/admin/reviews/<int:rid>", methods=["POST", "DELETE"])
@require()
def admin_set(rid):
    if not enabled():
        return error("Chức năng đánh giá chưa bật", 404)
    r = q("SELECT * FROM poi_reviews WHERE id=?", (rid,), one=True)
    if not r:
        return error("Không tìm thấy đánh giá", 404)
    if request.method == "DELETE":
        ex("DELETE FROM poi_reviews WHERE id=?", (rid,))
        audit("review.delete", "poi_reviews", rid, {"poi_id": r["poi_id"]})
    else:
        st = (request.get_json(silent=True) or {}).get("status")
        if st not in ("published", "hidden"):
            return error("Trạng thái không hợp lệ")
        ex("UPDATE poi_reviews SET status=? WHERE id=?", (st, rid))
        audit("review." + ("hide" if st == "hidden" else "show"), "poi_reviews", rid, {"poi_id": r["poi_id"]})
    _drop_cache()
    return jsonify(ok=True)
