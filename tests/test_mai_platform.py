"""Mai biết chính nền tảng Xanh24: tính năng đang bật, tập phim mới, số màn hình (Giang 24/12/2026: Mai không biết X24 Comedy).
Có chốt chặn: thêm trang công khai mới mà không khai trong server/mai_platform.py thì test này báo lỗi."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GUEST": "1", "XANH24_MAI": "1",
                   "XANH24_STUDIO": "1", "XANH24_QA_CACHE": "1", "XANH24_XU": "1", "ANTHROPIC_API_KEY": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "XANH24_CONSOLE"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
import app as A
import mai_general as MG, mai_platform as P, mai_qa, sb_mai

app = A.create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

# ---- mọi trang công khai phải được khai để Mai biết
known = {u.split("#")[0].split("?")[0].rstrip("/") or "/" for _, _, u, _, _ in P.CATALOG} | P.NOT_LISTED
routes = {r.rule.rstrip("/") or "/" for r in app.url_map.iter_rules() if "GET" in r.methods and "<" not in r.rule and not r.rule.startswith(("/api", "/static")) and "." not in r.rule}
miss = sorted(routes - known)
check(not miss, f"trang nào cũng có trong danh mục của Mai (thiếu: {miss}; khai vào CATALOG hoặc NOT_LISTED trong server/mai_platform.py)")
check("X24 Comedy" in P.catalog_text() and "Quản trị toà nhà" not in P.catalog_text(), "chỉ kể tính năng đang bật")

# ---- tập phim mới
t = db.now()
def film(title, st="published", views=0):
    db.ex("INSERT INTO film_videos(title,descr,files,dur,status,views,published_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
          (title, "Linh và Mai đi phố cổ", json.dumps({"poster": "https://x/p.jpg"}), 40, st, views, t, t, t))
film("Hộp bánh quy dán tem", views=9); film("Bản nháp chưa duyệt", "review")
P._live.clear()
Q = "Mình nghe nói Xanh24 giờ có kênh film X24 comedy à"
txt, vids = P.ctx(Q)
check("Hộp bánh quy" in txt and "chưa duyệt" not in txt and list(vids) == ["V1"], "Mai thấy tập đã đăng, không lộ tập chờ duyệt")
film("Kẹt xe tại nhà"); P._live[db.DB_PATH] = (0, None)
check("Kẹt xe tại nhà" in P.ctx("Linh cá sấu có tập mới không")[0], "có tập mới là Mai biết, không cần nạp tay")
check("TẬP PHIM" not in P.ctx("Quán phở gần đây")[0], "câu không liên quan thì không đưa danh sách phim vào")

# ---- hỏi thật qua /guest (AI giả)
sent = []
def fake(body, timeout=0):
    sent.append(body)
    return {"model": "m", "content": [{"type": "text", "text": json.dumps({"kind": "answer", "text": "Có chứ, Mai còn đóng phim cùng Linh cá sấu đấy.", "videos": ["V1", "V2", "V99"], "pages": ["K1", "K11", "K404"]}, ensure_ascii=False)}]}
sb_mai._claude = fake
r = MG.think(Q)
sysm = "".join(b["text"] for b in sent[0]["system"])
check("NỀN TẢNG XANH24 ĐANG CÓ" in sysm and "TẬP PHIM X24 COMEDY" in sysm and "@xanh24smart" in sysm, "AI nhận danh mục + tập phim")
check([l["url"] for l in r["links"]] == ["/films?v=1", "/films"] and r["links"][0]["kind"] == "x24", "thẻ xem phim + nút mở Films; bỏ id bịa, tập chưa duyệt, tính năng đang tắt")
check(mai_qa.is_live(Q) and not mai_qa.storable(r), "câu về phim luôn trả lời mới, không lấy câu cũ")

# ---- hỏi màn hình ở đâu: dùng số liệu thật, không lấy câu soạn sẵn trong kho
import ai_usage
real = ai_usage.budget
ai_usage.budget = lambda *a, **k: dict(real(*a, **k), kb_first=True)
db.ex("INSERT INTO devices(code,name,active,created_at) VALUES('CG-77','Màn hình Điểm 77 — Công viên Thử',1,?)", (t,)); P._live[db.DB_PATH] = (0, None)
sent.clear(); MG.think("Ở đâu có màn hình Xanh24 Go!?")
check(sent and "Công viên Thử" in "".join(b["text"] for b in sent[0]["system"]), "hỏi màn hình ở đâu → AI nhận danh sách nơi đặt thật")
check(not P.fresh("Túi Xu là gì?") and not P.fresh("Màn hình điện thoại bị vỡ thì sửa thế nào"), "câu khác vẫn dùng kho như cũ")
ai_usage.budget = real

# ---- danh mục đổi → bỏ câu cũ
db.ex("INSERT INTO mai_qa_cache(scope,lang,question,qnorm,answer,kind,topic,created_at,expires_at) VALUES('_chung','vi','a','a','{}','answer','general',?,?)", (t, t + 9999))
check(P.sync() is False and db.q("SELECT COUNT(*) n FROM mai_qa_cache", one=True)["n"] == 1, "danh mục không đổi → giữ kho hỏi–đáp")
P.CATALOG.append(("K99", "Tính năng mới", "/moi", None, "thử"))
for qq, aa in (("xanh24 có trò chơi không", "Dạ có ạ"), ("có đặt vé tàu được không", "Mai chưa hỗ trợ việc này ạ"), ("cách luộc gà", "Luộc lửa nhỏ 30 phút")):
    db.ex("INSERT INTO mai_qa_cache(scope,lang,question,qnorm,answer,kind,topic,created_at,expires_at) VALUES('_chung','vi',?,?,?,'answer','general',?,?)", (qq, qq, json.dumps({"text": aa}, ensure_ascii=False), t, t + 9999))
check(P.sync() is True, "thêm tính năng → dọn kho hỏi–đáp")
left = [r["question"] for r in db.q("SELECT question FROM mai_qa_cache ORDER BY id")]
check(left == ["a", "cách luộc gà"], "chỉ bỏ câu nói về Xanh24 hoặc nói chưa làm được, giữ kiến thức chung")
print(f"OK {ok} kiểm tra")
