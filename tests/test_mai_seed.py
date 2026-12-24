"""Tài liệu đào tạo Mai nạp sẵn từ server/mai_docs/*.json vào Dữ liệu chung (mai_seed)."""
import json, os, shutil, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["XANH24_DATA_DIR"] = tmp
os.environ["XANH24_DB"] = os.path.join(tmp, "t.db")
os.environ["XANH24_ADMIN_PASSWORD"] = "Admin@2026x"
os.environ["XANH24_MAI"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import media; media.UPLOAD_DIR = db.UPLOAD_DIR
from app import create_app
import sb_mai as M
import mai_seed as S
from db import q, ex

app = create_app()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

files = S.files()
check(len(files) >= 2, "có các tệp tài liệu nạp sẵn")
for p in files:
    d, _ = S.load(p)
    its = d.get("items") or []
    check(d.get("doc") and len(its) >= 20, f"{os.path.basename(p)}: có tên tài liệu và >= 20 cặp hỏi–đáp")
    check(all(i.get("q") and i.get("a") and i.get("k") and len(i["a"]) <= 800 for i in its), f"{os.path.basename(p)}: mỗi cặp có câu hỏi, từ khoá, trả lời <= 800 ký tự")
    qs = [M.norm(i["q"]) for i in its]
    check(len(set(qs)) == len(qs), f"{os.path.basename(p)}: không trùng câu hỏi")

def docs():
    return {r["name"]: r for r in q("SELECT * FROM sb_mai_docs WHERE created_by='Xanh24' AND name<>'Huấn Luyện AI Xanh24.pdf'")}

with app.app_context():
    # create_app đã nạp khi khởi động
    names = {S.load(p)[0]["doc"] for p in files}
    d0 = docs()
    check(names <= set(d0), "khởi động máy chủ → mỗi tệp thành một tài liệu trong Tài liệu đào tạo")
    check(all(r["building"] == M.GENERAL and r["status"] == "approved" for r in d0.values()), "gắn Dữ liệu chung, đã duyệt")
    total = sum(r["items"] for r in d0.values())
    n_ans = q("SELECT COUNT(*) AS n FROM sb_mai_answers WHERE building=? AND source LIKE 'tài liệu: %' AND created_by='Xanh24'", (M.GENERAL,), one=True)["n"]
    check(n_ans >= total, f"các câu trả lời vào kho chung ({n_ans})")

    items = M.learned(M.GENERAL)
    for qs, want in {"Quán Nhậu Tự Do ở đâu": "Hồng Tiến", "pizza 4p's ở đâu": "Tràng Tiền", "Vua chả cá ở đâu": "Trần Thái Tông",
                     "Việt Nam có mấy vùng văn hóa": "7 vùng", "Thăng Long thời Lý có bao nhiêu phường": "61 phường",
                     "sử thi Tây Nguyên là gì": "Đăm Săn"}.items():
        hit = M.match(qs, items)
        check(hit and want in hit["a"], f"Mai trả lời «{qs}» (có «{want}»)")

    # mỗi câu hỏi mẫu / cách hỏi khác trong tệp đều về đúng mục của nó giữa toàn bộ Dữ liệu chung
    by_q = {M.norm(it["q"][0]): it for it in items if it.get("q")}
    miss = []
    for p in files:
        for i in S.load(p)[0]["items"]:
            own = by_q.get(M.norm(i["q"]))
            for v in [i["q"]] + (i.get("v") or []):
                if (M.match(v, items) or {}).get("id") != (own or {}).get("id"):
                    miss.append(v)
    check(not miss, f"mọi câu mẫu khớp đúng mục trong cả kho chung ({miss[:12]})")

    # chạy lại: không nạp trùng
    check(S.seed(log=lambda m: None) == 0 and len(docs()) == len(d0), "khởi động lại không nạp trùng")

    # tệp đổi nội dung → thay bộ cũ
    tdir = tempfile.mkdtemp(); old_dir = S.DIR
    for p in files:
        shutil.copy(p, tdir)
    S.DIR = tdir
    p0 = os.path.join(tdir, os.path.basename(files[0]))
    d, _ = S.load(p0)
    d["items"] = d["items"][:5]
    json.dump(d, open(p0, "w", encoding="utf-8"), ensure_ascii=False)
    check(S.seed(log=lambda m: None) == 5, "tệp sửa → nạp lại bộ mới")
    r = docs()[d["doc"]]
    check(r["items"] == 5 and q("SELECT COUNT(*) AS n FROM sb_mai_questions WHERE doc_id=?", (r["id"],), one=True)["n"] == 5, "bộ cũ đã được thay, không còn câu thừa")

    # quản trị xoá tài liệu → không nạp lại
    ex("DELETE FROM sb_mai_docs WHERE id=?", (r["id"],))
    check(S.seed(log=lambda m: None) == 0 and d["doc"] not in docs(), "đã xoá trong quản trị → không tự nạp lại")

    # người đã tải lên tài liệu cùng tên → bỏ qua
    S.DIR = tempfile.mkdtemp()
    json.dump({"doc": "Mới.pdf", "also": ["Gốc.pdf"], "items": [{"q": "Câu hỏi thử?", "a": "Trả lời thử.", "k": ["thử"]}]},
              open(os.path.join(S.DIR, "moi.json"), "w", encoding="utf-8"), ensure_ascii=False)
    ex("INSERT INTO sb_mai_docs(building,name,size,items,status,error,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
       (M.GENERAL, "Gốc.pdf", 1, 1, "approved", "", 0, "admin"))
    check(S.seed(log=lambda m: None) == 0 and "Mới.pdf" not in docs(), "tài liệu gốc đã được tải lên → không nạp trùng")
    S.DIR = old_dir

print(f"OK {ok} kiểm tra")
