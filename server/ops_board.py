"""Kiểm soát công việc: trang /admin → "Kiểm soát công việc" (#/ops), Phòng 14 giữ.

Giang 27/12/2026: "lập 1 tab kiểm soát công việc, trong đó là sơ đồ mô hình hoá các phòng, luồng luân chuyển, việc đang triển
khai tại các phòng nào".

Việc trên bảng đến từ hai nguồn:
1. PR trên GitHub (tự động, chỉ đọc). Trạng thái PR cho biết việc đang ở bước nào: nháp = đang làm, đang mở = chờ Giang duyệt,
   đã gộp trong WATCH_DAYS ngày = đang theo dõi, cũ hơn = xong. Phòng lấy từ dòng "Phòng: N" trong mô tả PR, không có thì theo
   thread của phòng, không có nữa thì đoán theo tiêu đề (guess=true, trang ghi rõ là đoán).
2. Bảng ops_tasks: việc không có PR (hợp đồng, đối tác, chờ Giang...). Mỗi lần đổi phòng hoặc đổi bước ghi một dòng ops_moves,
   đó là "luồng luân chuyển". Việc có gắn số PR thì bước đi theo PR, không hiện hai lần.

Bảng chỉ được tạo khi XANH24_OPS=1 (SQL: server/migrations_main/0031_ops_board.sql). Chưa bật thì trang vẫn hiện việc từ GitHub.
GitHub được hỏi nhiều nhất GH_TTL giây một lần, kết quả nhớ ở settings; hỏi lỗi thì dùng bản cũ và báo trên trang.
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from auth import audit, require
from db import connect, ex, get_setting, now, q, set_setting

ops = Blueprint("ops_board", __name__)
REPO = "giangcasc-xanh24/Smart--Mapsforlife"
GH_TTL, WATCH_DAYS, DONE_DAYS = 180, 3, 14
K_GH = "ops_github"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ops_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  note TEXT DEFAULT '',
  dept INTEGER NOT NULL,
  helpers TEXT DEFAULT '[]',
  stage TEXT NOT NULL DEFAULT 'new',
  prio INTEGER DEFAULT 2,
  waits INTEGER DEFAULT 0,
  due TEXT DEFAULT '',
  pr INTEGER DEFAULT 0,
  created_at INTEGER, updated_at INTEGER, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ops_tasks_s ON ops_tasks(stage, dept);
CREATE TABLE IF NOT EXISTS ops_moves(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL,
  from_dept INTEGER DEFAULT 0, to_dept INTEGER DEFAULT 0,
  from_stage TEXT DEFAULT '', to_stage TEXT DEFAULT '',
  by_who TEXT DEFAULT '', at INTEGER
);
CREATE INDEX IF NOT EXISTS ops_moves_a ON ops_moves(at)
"""

# n, tên ngắn, nhóm, việc chính, thread của phòng (để nhận ra PR của phòng đó)
T = "cmsg_01QM8SiXr9LqMwtVf8n6L8BC"
DEPTS = [
    (1, "Games", "product", "Xưởng game AI, mục Games", "9NV6XgRrgaYhxghxqAQstm"),
    (2, "Films", "product", "Sản xuất X24 Comedy", "Xh5QpQ5nJEV53uk6FRTKDj"),
    (3, "R&D Mai", "product", "Kiến thức, công cụ, giọng nói, kỹ năng của Mai", "2FcrpGEact8ohSVXyiqu9F"),
    (4, "Social Marketing", "market", "SEO, mạng xã hội, chiến dịch, thị trường", "F5B4GMKEgqq8MvEUwddLNb"),
    (5, "Kỹ thuật – IT", "base", "Xây web, app, kiosk, API", "Dthjq8R6yG9c4oTxhjqmS5"),
    (6, "Kế toán – Tài chính", "control", "Sổ cái, quỹ Xu, đối soát, hoá đơn, chi phí AI", "Hkd274529HiXxKjcnYNzrd"),
    (7, "Quản trị – Vận hành", "base", "Máy chủ, cảnh báo, vá sự cố, đo KPI", "DzSKFvjyJ5mWq9w9h3QvNj"),
    (8, "An ninh mạng", "control", "Chuẩn an ninh, rà lỗ hổng, dữ liệu cá nhân", "1F6s9BCrtknH4ng2BW5Gt8"),
    (9, "Pháp chế", "control", "Chính sách, hợp đồng, theo dõi luật", "P4LHuwZLNu3zoeL85shVMV"),
    (10, "Sale", "market", "Đối tác, voucher, hoa hồng, kịch bản bán hàng", "J38RgB83BK6kwc8kunnkpA"),
    (11, "Thiết kế – Trải nghiệm", "base", "Thương hiệu, chuẩn giao diện", "JQDEHKXVSwWYAq32cVvEHW"),
    (12, "Dự án – Thiết bị B2B", "product", "Kiosk, LED, CMS Signage, thầu, điểm đặt máy", "RyLS6ZdR7pL3aPDYyVWMwc"),
    (13, "CSKH – Kiểm thử", "market", "Thử trước và sau khi ra bản, góp ý của khách", "75nseUrDYUK3nfwpjR511m"),
    (14, "Điều hành – Chiến lược", "head", "Lộ trình, giao việc, gỡ chồng chéo", "Y4D7LwKZbDg9bUxveDEhrn"),
]
NUMS = {d[0] for d in DEPTS}
THREADS = {T + d[4]: d[0] for d in DEPTS}
GROUPS = [("product", "Sản phẩm kiếm tiền"), ("market", "Thị trường & khách hàng"), ("base", "Nền tảng"), ("control", "Kiểm soát")]
STAGES = [("new", "Nhận việc"), ("plan", "Kế hoạch"), ("gate", "Hỏi ý kiến"), ("doing", "Đang làm"), ("test", "Kiểm thử"),
          ("review", "Chờ duyệt"), ("live", "Theo dõi"), ("done", "Xong")]
STAGE_KEYS = {s[0] for s in STAGES} | {"drop"}
DEPT_RE = re.compile(r"(?im)^[\s>*_-]*phòng[\s*_]*:[\s*_]*(\d{1,2})\b")
THREAD_RE = re.compile(r"[?&]thread=(cmsg_\w+)")
# Đoán theo tiêu đề, xét từ trên xuống: dòng cụ thể đứng trước, Mai và app đứng sau
GUESS = [(1, r"\bgames?\b|xưởng game"), (2, r"\bphim\b|\blinh\b|x24 comedy|youtube|tiktok"), (6, r"\bxu\b|sepay|hoá đơn|hóa đơn|thanh toán|vnpay"),
         (12, r"kiosk|\bled\b|màn hình led|đông đô|signage|toà nhà|tòa nhà"), (3, r"\bmai\b"), (5, r"\bapp\b|\bweb\b|trang|đăng nhập")]


def enabled():
    return os.environ.get("XANH24_OPS", "").strip() == "1"


def init_ops(log=print):
    if not enabled():
        return False
    from film_comments import secure
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        secure(conn, ("ops_tasks", "ops_moves"))
        conn.commit()
    finally:
        conn.close()
    log("  (Kiểm soát công việc: bảng ops_tasks, ops_moves sẵn sàng)")
    return True


# ------------------------------------------------------------------ GitHub
def _ts(s):
    try:
        return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    except (TypeError, ValueError):
        return 0


def dept_of(title, body):
    """(phòng, đoán?) của một PR. 0 = không nhận ra."""
    m = DEPT_RE.search(body or "")
    if m and int(m.group(1)) in NUMS:
        return int(m.group(1)), False
    for t in THREAD_RE.findall(body or ""):
        if t in THREADS:
            return THREADS[t], False
    for n, rx in GUESS:
        if re.search(rx, (title or "").lower()):
            return n, True
    return 0, True


def _fetch():
    h = {"Accept": "application/vnd.github+json", "User-Agent": "xanh24-ops"}
    tok = os.environ.get("GITHUB_RENDER_TOKEN", "").strip()
    if tok:
        h["Authorization"] = "Bearer " + tok
    url = f"https://api.github.com/repos/{REPO}/pulls?state=all&sort=updated&direction=desc&per_page=60"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


def _trim(p):
    n, guess = dept_of(p.get("title"), p.get("body"))
    return {"pr": p["number"], "title": p.get("title") or "", "url": f"https://github.com/{REPO}/pull/{int(p['number'])}", "dept": n, "guess": guess,
            "draft": bool(p.get("draft")), "open": p.get("state") == "open", "created": _ts(p.get("created_at")),
            "merged": _ts(p.get("merged_at")), "updated": _ts(p.get("updated_at"))}


def github(force=False):
    """{items, at, error}. Lỗi thì giữ danh sách cũ; mốc try_at chặn hỏi dồn khi GitHub đang từ chối."""
    c = get_setting(K_GH, None)
    c = c if isinstance(c, dict) else {}
    wait = 20 if force else GH_TTL
    if now() - int(c.get("try_at") or 0) < wait:
        return c
    c = {"items": c.get("items") or [], "at": c.get("at") or 0, "try_at": now(), "error": ""}
    try:
        c["items"], c["at"] = [_trim(p) for p in _fetch()], now()
    except Exception as e:  # noqa  chỉ ghi loại lỗi, không ghi khoá
        c["error"] = f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
        print(f"  (ops: hỏi GitHub lỗi: {c['error']})")
    set_setting(K_GH, c)
    return c


def pr_stage(p, t=None):
    """Bước của việc theo PR; '' = PR đóng mà không gộp."""
    if p["open"]:
        return "doing" if p["draft"] else "review"
    if not p["merged"]:
        return ""
    return "live" if (t or now()) - p["merged"] < WATCH_DAYS * 86400 else "done"


# ------------------------------------------------------------------ ghép hai nguồn
def _helpers(v):
    try:
        v = json.loads(v) if isinstance(v, str) else v
    except ValueError:
        v = []
    out = []
    for x in v if isinstance(v, list) else []:
        if isinstance(x, (int, str)) and str(x).isdigit() and int(x) in NUMS and int(x) not in out:
            out.append(int(x))
    return out


def _task(r):
    return {"key": f"t{r['id']}", "id": r["id"], "title": r["title"], "note": r["note"] or "", "dept": r["dept"], "guess": False,
            "helpers": _helpers(r["helpers"]), "stage": r["stage"], "prio": r["prio"], "waits": bool(r["waits"]), "due": r["due"] or "",
            "pr": r["pr"] or 0, "url": "", "updated": r["updated_at"], "by": r["updated_by"] or ""}


def board(force=False):
    t, gh = now(), github(force)
    prs = {p["pr"]: p for p in gh.get("items") or []}
    items, moves, used = [], [], set()
    if enabled():
        names = {}
        for r in q("SELECT * FROM ops_tasks WHERE stage<>'drop' ORDER BY prio, updated_at DESC"):
            x = _task(r)
            names[x["id"]] = x["title"]
            p = prs.get(x["pr"])
            if p:
                used.add(p["pr"])
                x.update(url=p["url"], stage=pr_stage(p, t) or x["stage"], updated=max(x["updated"] or 0, p["updated"]))
                x["waits"] = x["waits"] or x["stage"] == "review"
            if x["stage"] == "done" and t - (x["updated"] or 0) > DONE_DAYS * 86400:
                continue
            items.append(x)
        for m in q("SELECT * FROM ops_moves ORDER BY id DESC LIMIT 40"):
            if m["task_id"] in names:
                moves.append({"title": names[m["task_id"]], "from_dept": m["from_dept"], "to_dept": m["to_dept"], "from_stage": m["from_stage"],
                              "to_stage": m["to_stage"], "by": m["by_who"], "at": m["at"], "url": ""})
    for p in prs.values():
        st = pr_stage(p, t)
        if not st:
            continue
        moves.append({"title": p["title"], "from_dept": p["dept"], "to_dept": p["dept"], "from_stage": "", "to_stage": "doing" if p["draft"] else "review",
                      "by": "GitHub", "at": p["created"], "url": p["url"]})
        if p["merged"]:
            moves.append({"title": p["title"], "from_dept": p["dept"], "to_dept": p["dept"], "from_stage": "review", "to_stage": "live", "by": "GitHub",
                          "at": p["merged"], "url": p["url"]})
        if p["pr"] in used or (st == "done" and t - p["merged"] > DONE_DAYS * 86400):
            continue
        items.append({"key": f"p{p['pr']}", "id": 0, "title": p["title"], "note": "", "dept": p["dept"], "guess": p["guess"], "helpers": [], "stage": st,
                      "prio": 2, "waits": st == "review", "due": "", "pr": p["pr"], "url": p["url"], "updated": p["merged"] or p["updated"], "by": "GitHub"})
    moves.sort(key=lambda m: -(m["at"] or 0))
    return {"enabled": enabled(), "items": items, "moves": moves[:30], "github": {"at": gh.get("at") or 0, "error": gh.get("error") or ""},
            "depts": [{"n": d[0], "name": d[1], "group": d[2], "job": d[3]} for d in DEPTS], "groups": [{"key": k, "name": v} for k, v in GROUPS],
            "stages": [{"key": k, "name": v} for k, v in STAGES], "server_time": t}


# ------------------------------------------------------------------ API (chỉ Admin S0)
def _err(msg, code=400):
    return jsonify(error=msg), code


def _clean(d, old=None):
    """Kiểm dữ liệu gửi lên; trả (bản ghi, lỗi). old = bản ghi hiện có khi sửa, trường không gửi thì giữ nguyên."""
    o = old or {"title": "", "note": "", "dept": 0, "helpers": [], "stage": "new", "prio": 2, "waits": False, "due": "", "pr": 0}
    v = {k: d.get(k, o[k]) for k in ("title", "note", "dept", "helpers", "stage", "prio", "waits", "due", "pr")}
    v["title"], v["note"], v["due"] = str(v["title"] or "").strip()[:200], str(v["note"] or "").strip()[:2000], str(v["due"] or "").strip()
    if not v["title"]:
        return None, "Cần nhập tên việc"
    try:
        v["dept"], v["prio"], v["pr"] = int(v["dept"] or 0), int(v["prio"] or 2), int(v["pr"] or 0)
    except (TypeError, ValueError):
        return None, "Phòng, mức gấp và số PR phải là số"
    if v["dept"] not in NUMS:
        return None, "Chọn phòng chủ trì"
    if v["stage"] not in STAGE_KEYS:
        return None, "Bước không hợp lệ"
    if v["due"]:
        try:
            datetime.strptime(v["due"], "%Y-%m-%d")
        except ValueError:
            return None, "Hạn phải có dạng năm-tháng-ngày"
    v["prio"], v["pr"], v["waits"] = min(3, max(1, v["prio"])), min(10 ** 6, max(0, v["pr"])), bool(v["waits"])
    v["helpers"] = [n for n in _helpers(v["helpers"]) if n != v["dept"]]
    return v, ""


def _move(tid, old, v, who):
    if old and old["dept"] == v["dept"] and old["stage"] == v["stage"]:
        return
    ex("INSERT INTO ops_moves(task_id,from_dept,to_dept,from_stage,to_stage,by_who,at) VALUES(?,?,?,?,?,?,?)",
       (tid, old["dept"] if old else 0, v["dept"], old["stage"] if old else "", v["stage"], who, now()))


@ops.route("/api/admin/ops")
@require("users.manage")
def ops_get():
    return jsonify(board(request.args.get("fresh") == "1"))


@ops.route("/api/admin/ops/tasks", methods=["POST"])
@require("users.manage")
def ops_add():
    if not enabled():
        return _err("Chưa bật XANH24_OPS", 409)
    v, e = _clean(request.get_json(silent=True) or {})
    if e:
        return _err(e)
    who, t = g.user["username"], now()
    tid = ex("INSERT INTO ops_tasks(title,note,dept,helpers,stage,prio,waits,due,pr,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
             (v["title"], v["note"], v["dept"], json.dumps(v["helpers"]), v["stage"], v["prio"], int(v["waits"]), v["due"], v["pr"], t, t, who))
    _move(tid, None, v, who)
    audit("ops.add", "ops_task", tid, {"title": v["title"], "dept": v["dept"]})
    return jsonify(ok=True, id=tid)


@ops.route("/api/admin/ops/tasks/<int:tid>", methods=["PUT"])
@require("users.manage")
def ops_edit(tid):
    if not enabled():
        return _err("Chưa bật XANH24_OPS", 409)
    r = q("SELECT * FROM ops_tasks WHERE id=?", (tid,), one=True)
    if not r:
        return _err("Không tìm thấy việc này", 404)
    old = _task(r)
    v, e = _clean(request.get_json(silent=True) or {}, old)
    if e:
        return _err(e)
    who = g.user["username"]
    ex("UPDATE ops_tasks SET title=?,note=?,dept=?,helpers=?,stage=?,prio=?,waits=?,due=?,pr=?,updated_at=?,updated_by=? WHERE id=?",
       (v["title"], v["note"], v["dept"], json.dumps(v["helpers"]), v["stage"], v["prio"], int(v["waits"]), v["due"], v["pr"], now(), who, tid))
    _move(tid, old, v, who)
    audit("ops.edit", "ops_task", tid, {"title": v["title"], "dept": v["dept"], "stage": v["stage"]})
    return jsonify(ok=True)
