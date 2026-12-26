"""Xưởng game AI + mục Games: 50 kịch bản → chấm → chọn 5 → lập trình → máy chơi thử → duyệt → 50 ván → ra mắt; tiêu Xu; giờ chơi người dưới 18; KPI hôm sau hơn hôm trước 100%."""
import json, os, re, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_GAMES": "1", "XANH24_XU": "1", "XANH24_AI_USAGE": "1",
                   "STUDIO_WORKER_KEY": "worker-test-key", "CRON_SECRET": "cron-test-key", "ANTHROPIC_API_KEY": "x"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "GITHUB_RENDER_TOKEN"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import game_kpi as K, game_play as GP, game_studio as S, mai_platform, media, sb_mai, tui_xu as X

app = create_app(); c = app.test_client()
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)
def one(sql, *a):
    with app.app_context():
        r = db.q(sql, a, one=True)
        return dict(r) if r else None
def run(sql, *a):
    with app.app_context():
        db.ex(sql, a)

ADMIN = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026x"}).json["token"]}
W = {"Authorization": "Bearer worker-test-key"}
def user(name, phone):
    r = c.post("/api/cms/register", json={"username": name, "password": "Khach@2026x", "email": f"{name}@example.com", "phone": phone}).json
    H = {"Authorization": "Bearer " + r["token"]}
    return H, c.get("/api/cms/me", headers=H).json["user"]["id"]

# ---- ngày đầu
r = c.get("/api/admin/games/scripts", headers=ADMIN).json
check(len(r["items"]) == 50 and [x["title"] for x in r["items"] if x["status"] == "picked"] == ["Nhà Nhỏ Ngăn Nắp", "Quán Trà Đá Cô Ba", "Gỡ Rối Phố Cổ", "Ô Ăn Quan Ghế Đá", "Chạy Bộ Hồ Gươm"], "ngày đầu có 50 kịch bản, 5 game được chọn đúng là 5 điểm cao nhất")
check(all(len(x["scores"]) == 8 and x["mech"] in S.MECH and x["aud"] in S.AUD for x in r["items"]) and min(x["score"] for x in r["items"][:5]) > max(x["score"] for x in r["items"][5:]), "mỗi kịch bản đủ 8 mặt điểm")
check(sum(w for _, _, w, _ in S.CRIT) == 100, "trọng số cộng đúng 100")
with app.app_context():
    check(S.seed() == 0, "nạp ngày đầu chỉ một lần")
t = c.get("/api/admin/games/list?tab=test", headers=ADMIN).json["items"]
check(len(t) == 5 and all(len(x["shots"]) == 4 and len(x["qc"]["levels"]) == 5 and "?t=" in x["url"] for x in t), "5 game nằm ở Game test, có ảnh, kết quả máy chơi và link thử")
check(all(c.get(u).status_code == 200 for x in t for u in x["shots"].values()), "ảnh game mở được")
check(c.get("/api/admin/games").status_code == 401 and c.get("/api/games").json["items"] == [], "người ngoài không vào được quản trị; chưa ra mắt thì mục Games trống")

# ---- khung chơi, link thử
u = next(x for x in t if x["slug"] == "don-nha")
q_ = u["url"].split("?")[1]
check(c.get("/games/don-nha").status_code == 404 and c.get("/games/khung/don-nha").status_code == 404 and c.get("/games/ma/don-nha.js").status_code == 404 and c.get("/games/khung/don-nha?t=20000.abc").status_code == 404, "game chưa ra mắt: không có mã ký thì không mở được")
check(c.get("/games/khung/go-ket?" + q_).status_code == 404, "mã ký của game này không mở được game khác")
f = c.get("/games/khung/don-nha?" + q_)
csp = f.headers["Content-Security-Policy"]
check(f.status_code == 200 and "sandbox allow-scripts;" in csp and "connect-src 'none'" in csp and "allow-same-origin" not in csp, "khung game cách ly, không gọi mạng được")
check(re.search(r'/games/kit.js\?v=[0-9a-f]{10}"', f.text), "khung và hình có dấu phiên bản, máy người chơi không dùng bản cũ")
check(b"X24Kit.start(" in c.get(re.search(r'src="(/games/ma/[^"]+)"', f.text)[1]).data, "khung nạp đúng mã game")
check(c.get("/games/kit.js").status_code == 200 and c.get("/games/art/baloo2.woff2").headers["Access-Control-Allow-Origin"] == "*", "tệp khung và phông chữ mở được từ khung cách ly")
g = c.get("/api/games/don-nha?" + q_).json
check(g["test"] and g["levels"] == 5 and g["prices"]["bua"] == 15 and c.post("/api/games/don-nha/spend?" + q_, json={"item": "bua"}).json == {"ok": True, "test": True, "price": 15}, "bản thử: 5 ván, dùng vật phẩm không trừ Xu")

# ---- AI giả
import datetime as D, random
AI, calls = {}, []
GOOD = "```js\n(function(){X24Kit.start({id:'x',name:'Y',scene:'phong',sprites:['i/gau'],how:'Bấm nhé',levels:[{},{},{},{},{}],steps:[{ic:'i/gau',t:'Bấm'}],play:function(){return{guide:function(){return null}}}});})();\n```"
def fake(body, timeout=110):
    u = body["messages"][0]["content"]; txt = u if isinstance(u, str) else " ".join(x.get("text", "") for x in u)
    calls.append(txt[:60])
    if "kịch bản game MỚI" in txt:
        n = AI["n"] = AI.get("n", 0) + 1; ms = list(S.MECH); au = list(S.AUD)
        W_ = "gió mưa nắng sương trăng sao mây lá hoa cỏ sông núi biển đồi suối cát đá tre trúc mai lan cúc sen đào mận lê táo cam quýt bưởi ổi xoài mít dừa cau trầu lúa ngô khoai".split()
        gs = [{"title": f"{W_[(n * 10 + i) % len(W_)]} {W_[(n * 3 + i * 7) % len(W_)]} số {n * 10 + i}".capitalize(), "pitch": " ".join(random.Random(n * 10 + i).sample(W_, 12)), "mech": ms[(n * 10 + i) % len(ms)], "aud": au[i % 5], "loop": "a", "grow": "b", "xu": "c"} for i in range(10)]
        gs[0]["title"] = "Tài xỉu vui" if n == 1 else gs[0]["title"]
        o = {"games": gs}
    elif "Chấm từng game" in txt:
        o = {"games": [dict({k: 60 + int(i) % 30 for k in S.CK}, id=int(i), note="n") for i in re.findall(r"^\[(\d+)\]", txt, re.M)]}
    elif "Xếp hạng tất cả" in txt:
        o = {"rank": [{"id": int(i), "why": "hay"} for i in reversed(re.findall(r"^\[(\d+)\]", txt, re.M))]}
    elif '"broken":[]' in txt:
        AI["imgs"] = sum(1 for x in u if x["type"] == "image")
        o = dict({k: AI.get("look", 80) for k, *_ in S.LOOK}, broken=AI.get("broken", []), flaws=["Hai món dưới cùng chạm mép"])
    elif '"lessons"' in txt:
        AI["les"] = txt
        o = {"lessons": [{"kpi": "hook", "text": "Ván một phải thắng được trong một phút", "why": "x"}]}
    else:
        o = AI["code"].pop(0) if AI.get("code") else GOOD
    return {"content": [{"type": "text", "text": o if isinstance(o, str) else json.dumps(o, ensure_ascii=False)}], "stop_reason": "end_turn"}
sb_mai._claude = fake
TODAY = "2027-01-04"          # thứ Hai
S.day_of = lambda t=None: D.datetime.fromtimestamp(t, S.ICT).date().isoformat() if t else TODAY
def steps(n=60, stop=None):
    out = []
    with app.app_context():
        for _ in range(n):
            w = S.work_step()
            if not w: break
            out.append(w)
            if stop and w["step"] == stop: break
    return out
AI["look"] = 80
s = steps(5)
b5 = [x["qc"] for x in c.get("/api/admin/games/list?tab=test", headers=ADMIN).json["items"]]
check([x["step"] for x in s] == ["base"] * 5 and all(x["look"] == 80 and x["neat"] == 80 and len(x["parts"]) == 6 and x["smooth"] >= 80 for x in b5), "5 game đầu được chấm bù 6 mặt hình và có điểm mượt, làm mốc cho ngày sau")
s = steps(stop="final")
check([x["step"] for x in s][0] == "lessons" and s[-1]["step"] == "final" and len(s[-1]["picked"]) == 5, "một ngày: bài học, nghĩ, chấm, chung kết, chọn 5")
n = one("SELECT COUNT(*) n, SUM(CASE WHEN score>0 THEN 1 ELSE 0 END) s FROM game_scripts WHERE day=?", TODAY)
check(n["n"] >= 50 and n["s"] == n["n"], f"đủ 50 kịch bản và chấm hết ({n['n']})")
check(not one("SELECT 1 x FROM game_scripts WHERE title LIKE 'Tài xỉu%'"), "kịch bản dính cờ bạc bị bỏ")
with app.app_context():
    pk = db.q("SELECT mech, aud FROM game_scripts WHERE day=? AND status='picked'", (TODAY,))
check(len({r["mech"] for r in pk}) == 5, "5 game chọn không trùng kiểu chơi")

# ---- lập trình, lỗi, sửa
check(S.lint("X24Kit.start({}); fetch('x')") and S.lint("X24Kit.start({}); a.innerHTML=1") and S.lint("X24Kit.start({sprites:['i/khong_co']})") and S.lint("X24Kit.start({how:'Quay thưởng nhé'})"), "mã gọi mạng, đụng trang, thiếu hình, lời cấm đều bị chặn")
with app.app_context():
    bad = {s_: S.lint(S._read(s_ + ".js")) for s_ in S.PRICE if s_ != "tra-da"}      # Trà Đá đã bị anh Giang loại vì không có hướng dẫn
check(not any(bad.values()), f"4 game làm tay còn dùng đạt bộ kiểm tra mã {bad}")
check("hướng dẫn" in " ".join(S.lint(S._read("tra-da.js"))) and "hướng dẫn" not in " ".join(S.lint(S.code_of(GOOD))), "game thiếu hướng dẫn hai ván đầu bị trả lại")
check(S.clean_prices([{"id": "a1"}, {"id": "b1"}], {"id": "tiep"}, [{"id": "ao"}, {"id": "a1"}, {"id": "mu"}]) == {"a1": 15, "b1": 10, "tiep": 20, "ao": 60, "mu": 40}, "trang bị mua một lần có giá riêng, không đè giá vật phẩm")
src = {s_: S._read(s_ + ".js") for s_ in S.PRICE if s_ != "tra-da"}
check(all(set(re.findall(r"(?:\{|cont: \{) ?id: '([a-z_]+)'", src[k])) - {"tiep"} == set(S.PRICE[k]) - {"tiep"} for k in src), "món nào bán trong game cũng có giá trên máy chủ")
AI["code"] = ["```js\nX24Kit.start({}); window.open('x')\n```"]
s = steps(1)
g1 = one("SELECT * FROM games WHERE title=?", s[0]["game"])
check(s[0]["step"] == "build" and g1["status"] == "fix" and "window" in g1["error"], "mã có lỗi → chuyển sang sửa")
s = steps(1)
check(s[0]["step"] == "fix" and one("SELECT status s FROM games WHERE id=?", g1["id"])["s"] == "check", "AI sửa xong → chờ máy chơi thử")
s = steps()
check(one("SELECT COUNT(*) n FROM games WHERE status='check'")["n"] == 5 and all(x["step"] == "build" for x in s), "đủ 5 game chờ máy chơi thử")

# ---- máy chơi thử
check(c.post("/api/public/games-studio/worker/next").status_code == 403 and c.post("/api/public/games-studio/worker/count", headers=W).json["n"] == 5, "máy chơi thử phải có khoá")
j = c.post("/api/public/games-studio/worker/next", headers=W).json["job"]
j2 = c.post("/api/public/games-studio/worker/next", headers=W).json["job"]
check(j["id"] != j2["id"] and "X24Kit.start(" in j["code"] and j["levels"] == 5, "hai máy không nhận trùng một game")
LV = lambda n, lose=0: [{"n": i + 1, "win": i + 1 != lose, "stars": 3, "sec": 20, "fps": 50} for i in range(n)]
INFO = lambda n: {"levels": n, "how": "Bấm nhé", "boosters": [{"id": "goi_y"}, {"id": "x"}], "cont": {"id": "tiep"}}
r = c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j["id"], "levels": LV(5, 4), "errors": [], "info": INFO(5), "shots": {}}).json
check(r["status"] == "fix" and "ván 4" in one("SELECT error e FROM games WHERE id=?", j["id"])["e"], "bot thua ván 4 → trả về sửa")
SH = {"home": "/media/2027/01/a.jpg", "v1": "/media/2027/01/b.jpg", "la": "/media/x.jpg", "v3": "https://xau.com/a.jpg"}
r = c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j2["id"], "levels": LV(5), "errors": [], "info": INFO(5), "shots": SH}).json
g2 = one("SELECT * FROM games WHERE id=?", j2["id"])
check(r["status"] == "look" and set(json.loads(g2["shots"])) == {"home", "v1"} and json.loads(g2["prices"]) == {"goi_y": 15, "tiep": 20}, "đạt → chờ soi hình; ảnh lạ bị bỏ; máy chủ tự đặt giá")
import io, urllib.request
urllib.request.urlopen = lambda *a, **k: io.BytesIO(b"jpg")
AI["look"] = 55
s = steps(1)
check(s[0]["look"] == 55 and one("SELECT status s FROM games WHERE id=?", j2["id"])["s"] == "fix", "hình dưới chuẩn → trả lại sửa, nói rõ mặt yếu và lỗi")
AI["look"] = 82
steps(6)
for _ in range(9):
    j = c.post("/api/public/games-studio/worker/next", headers=W).json["job"]
    if not j: break
    c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j["id"], "levels": LV(5), "errors": [], "info": INFO(5), "shots": SH})
steps(9)
check(one("SELECT COUNT(*) n FROM games WHERE status='test' AND code<>''")["n"] == 5, "5 game mới vào Game test sau khi máy chơi qua và soi hình")
run("UPDATE games SET status='check', qc=?, error='x' WHERE id=?", json.dumps({"fix": 5}), j2["id"])
c.post("/api/public/games-studio/worker/next", headers=W)
c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j2["id"], "levels": LV(5, 2), "errors": [], "info": INFO(5), "shots": {}})
steps(1)
check(one("SELECT status s FROM games WHERE id=?", j2["id"])["s"] == "failed", "sửa quá 5 lần không đạt → bỏ")

# ---- duyệt → làm sâu → ra mắt
hand = next(x for x in t if x["slug"] == "tra-da")
put = lambda i, **b: c.put(f"/api/admin/games/{i}", headers=ADMIN, json=b)
check(put(hand["id"], action="launch").status_code == 409, "chưa làm xong thì không ra mắt được")
check(put(hand["id"], action="approve").json["item"]["status"] == "deepcheck", "duyệt game làm tay → máy chơi đủ 50 ván")
j = c.post("/api/public/games-studio/worker/next", headers=W).json["job"]
check(j["slug"] == "tra-da" and j["levels"] == 50 and "Cô Ba" in j["code"], "máy nhận đúng mã 50 ván")
c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j["id"], "levels": LV(50), "errors": [], "info": INFO(50), "shots": {}})
check(one("SELECT status s, how h FROM games WHERE id=?", j["id"])["s"] == "ready", "qua 50 ván → chờ ra mắt")
ai = one("SELECT * FROM games WHERE status='test' AND code<>'' LIMIT 1")
put(ai["id"], action="approve", feedback="thêm mưa")
check(steps(1)[0]["step"] == "deep" and one("SELECT status s, levels l, good g FROM games WHERE id=?", ai["id"]) == {"s": "deepcheck", "l": 50, "g": ai["code"]}, "game AI duyệt xong được viết tiếp thành 50 ván, bản cũ được giữ")
run("UPDATE games SET status='fix', qc=? WHERE id=?", json.dumps({"fix": 5}), ai["id"]); steps(1)
r = one("SELECT status s, levels l, code c FROM games WHERE id=?", ai["id"])
check(r == {"s": "test", "l": 5, "c": ai["code"]}, "làm sâu hỏng → quay về bản 5 ván đang tốt")
check(not any(x[0] == "K20" for x in (lambda: [k for k in mai_platform.CATALOG if k[3] is None])()), "Mai chỉ nhắc Games khi có game")
check(put(hand["id"], action="launch").json["item"]["status"] == "live" and [x["slug"] for x in c.get("/api/games").json["items"]] == ["tra-da"] and c.get("/games/tra-da").status_code == 200, "ra mắt → có trong mục Games")
with app.app_context():
    check(any(x[0] == "K20" for x in mai_platform.CATALOG if x[3] and x[3]()), "có game thì Mai biết mục Games")

# ---- Xu
UA, ida = user("anh01", "0912000001")
sp = lambda H, idem, item="mat", price=10, **k: c.post("/api/games/tra-da/spend", headers=H, json={"item": item, "level": 1, "idem": idem, "price": price, **k})
check(c.post("/api/games/tra-da/spend", json={"item": "mat", "price": 10, "idem": "aaaaaaaaaa"}).status_code == 401, "chưa đăng nhập không trừ được")
wal = lambda: one("SELECT xu_mua m, xu_thuong t, xu_qua q FROM xu_wallets WHERE account_id=?", ida)
q0 = wal()["q"]
r = sp(UA, "a1a1a1a1a1")
check(q0 == 1000 and r.status_code == 409 and r.json["code"] == "xu" and wal()["q"] == 1000, "Xu tặng không dùng cho game")
with app.app_context():
    X.run_op(ida, "nap-test-1", "adjust", lambda conn, op: (X._apply(conn, ida, 700, 15, "adjust", op_id=op), {"ok": 1})[1])
check(sp(UA, "b1b1b1b1b1").json["bal"] == 705 and wal() == {"m": 700, "t": 5, "q": 1000}, "trừ Xu thưởng trước")
check(sp(UA, "b1b1b1b1b1").json["replay"] and wal()["t"] == 5, "gửi trùng không trừ hai lần")
check(sp(UA, "c1c1c1c1c1", price=5).status_code == 409 and wal()["t"] == 5, "giá khách thấy khác giá máy chủ → không trừ")
check(sp(UA, "c2c2c2c2c2").json["bal"] == 695 and wal() == {"m": 695, "t": 0, "q": 1000}, "hết Xu thưởng thì sang Xu nạp")
check(sp(UA, "c3c3c3c3c3", keep=1).json["price"] == 0 and wal()["m"] == 695 and c.get("/api/games/tra-da", headers=UA).json["bought"] == ["mat"], "trang bị đã mua thì nhớ theo tài khoản, không thu tiền lần hai")
check(sp(UA, "d1d1d1d1d1", item="la").status_code == 400, "món không có giá thì không bán")
c.put("/api/admin/games/cfg", headers=ADMIN, json={"xu_cap": 25})
check(sp(UA, "e1e1e1e1e1").status_code == 429 and wal()["m"] == 695, "có trần Xu mỗi ngày")
c.put("/api/admin/games/cfg", headers=ADMIN, json={"xu_cap": 500})

# ---- lưu, giờ chơi
P = lambda p, H, **b: c.post("/api/games/tra-da/" + p, headers=H, json=b).json
check(P("save", UA, data={"lv": 4})["ok"] and c.get("/api/games/tra-da", headers=UA).json["save"] == {"lv": 4} and c.get("/api/games/tra-da", headers=UA).json["left"] is None, "tiến độ lưu theo tài khoản; người lớn không giới hạn giờ")
run("UPDATE cms_accounts SET birth_date='2014-05-01' WHERE id=?", ida)
P("ping", UA, sec=60, begins=1, wins=1)
check(P("ping", UA, sec=90)["left"] >= 3600 - 60 - 10, "khai quá thời gian đã trôi qua thì không tính")
run("UPDATE game_plays SET sec=3590, at=at-100 WHERE who=?", f"u{ida}")
check(P("ping", UA, sec=30)["left"] == 0 and c.get("/api/games/tra-da", headers=UA).json["left"] == 0, "dưới 18 tuổi: hết 60 phút một game là dừng")
check(c.get("/api/games/tra-da", headers=UA).json["cap"] == 100, "dưới 18 tuổi: trần Xu thấp hơn")
c.post("/api/games/tra-da/ping", json={"sec": 30, "begins": 1})
check(one("SELECT COUNT(*) n FROM game_plays WHERE who LIKE 'g%'")["n"] == 1, "khách chưa đăng nhập vẫn đếm được, chỉ lưu mã băm")

# ---- KPI
with app.app_context():
    check(sum(p[3] for p in K.PILLARS) == 100 and K.PILLARS[0][0] == "art" and K.PILLARS[0][3] == max(p[3] for p in K.PILLARS), "đồ hoạ và độ mượt là nhóm KPI nặng nhất, trọng số cộng đúng 100")
    b, e, art = K.better({"look": 70, "smooth": 70, "neat": 70, "players": 400}, {"look": 70, "smooth": 70, "neat": 70, "players": 100})
    check(art == 0 and b < 50, "hình đứng yên thì đông người chơi gấp 4 cũng không bù được")
    check(K.better({"look": 80}, {"look": 70})[2] == 50 and K.better({"smooth": 97}, {"smooth": 97})[2] == 100, "đúng +50% khi phần thiếu giảm một phần ba; từ 95 điểm coi như đạt trần")
    b, e, _ = K.better({"players": 40, "top": 90, "minutes": 200}, {"players": 20, "top": 80, "minutes": 100})
    check(b == 100 and e == {"top": 2.0, "players": 2.0, "minutes": 2.0}, "gấp đôi người chơi, điểm 80 lên 90 = tốt hơn đúng 100%")
    T = K.targets({"players": 20, "top": 80})
    check(T["players"] == 40 and T["top"] == 90 and T["ideas"] == 50 and T["made"] == 5, "mục tiêu ngày mai tự đặt theo kết quả hôm nay")
    db.ex("UPDATE xu_ledger SET created_at=? WHERE kind='game'", (K.bounds(TODAY)[0] + 60,))
    k1 = K.refresh()
    check(k1["m"]["players"] == 2 and k1["m"]["xu"] == 20 and k1["m"]["payers"] == 1, "KPI đếm người chơi và Xu thật")
    TODAY = "2027-01-05"
    k2 = K.refresh()
    check(K.rec("2027-01-04").get("final") == 1 and k2["t"]["xu"] == 40 and "KPI HÔM NAY" in K.directive(), "sang ngày mới: chốt sổ, Xu phải gấp đôi, KPI thấp thành lệnh cho AI")
    check(K.week("2027-01-04")["target"] == 3, "đếm game hoàn thiện theo tuần")
r = c.get("/api/admin/games/kpi", headers=ADMIN).json
check(len(r["days"]) >= 2 and r["week"]["target"] == 3 and r["growth"] == 100, "trang KPI đủ số")
# ---- siết đồ hoạ, siết bài học
def mk(slug, qc=None, st="look", **k):
    v = dict(dict(slug=slug, title=slug, how="Bấm", code="X24Kit.start({})/*" + slug + "*/", status=st, levels=5, shots=json.dumps(SH), qc=json.dumps(qc or {}), built_at=0, created_at=1, updated_at=1), **k)
    with app.app_context():
        db.ex(f"INSERT INTO games({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values()))
        return db.q("SELECT id FROM games WHERE slug=?", (slug,), one=True)["id"]
G = lambda i: one("SELECT * FROM games WHERE id=?", i)
run("UPDATE games SET status='hidden' WHERE status NOT IN ('live','hidden','rejected')")
run("DELETE FROM game_meta WHERE k LIKE 'kpi:%'")
with app.app_context():
    S.set_meta("kpi:2027-01-04", json.dumps({"m": {"look": 82, "smooth": 80, "neat": 82}, "ok": 1, "final": 1}))
    check(S.look_bar() == 88, "hôm trước hình 82 điểm thì chuẩn hôm nay là 88 (hơn 50%)")
AI["look"] = 84; a = mk("dep-len")
r = steps(1)[0]
check(r["bar"] == 88 and G(a)["status"] == "fix" and "chuẩn hôm nay 88" in G(a)["error"] and "chạm mép" in G(a)["error"] and AI["imgs"] == 5, "84 điểm vẫn bị trả lại vì chưa hơn hôm trước đủ 50%; có gửi kèm ảnh mốc")
AI["look"] = 74; run("UPDATE games SET status='look', code='X24Kit.start({})/*moi*/' WHERE id=?", a)
steps(1); run("UPDATE games SET status='look', code='X24Kit.start({})/*moi2*/' WHERE id=?", a); steps(1)
check(G(a)["status"] == "test" and "dep-len" in G(a)["code"] and json.loads(G(a)["qc"])["look"] == 84, "sửa xong lại xấu hơn thì lấy lại bản đẹp nhất")
AI["look"] = 60; a = mk("xau")
for _ in range(3):
    steps(1); run("UPDATE games SET status='look' WHERE id=? AND status='fix'", a)
check(G(a)["status"] == "failed", "sửa hai lần vẫn dưới mức tối thiểu thì loại, không đưa anh Giang duyệt")
c.post("/api/admin/games/lessons", headers=ADMIN, json={"text": "Nút phải thật to, nằm thẳng hàng"})
AI["look"], AI["broken"] = 92, [1]; a = mk("quen-bai"); steps(1)
check(G(a)["status"] == "fix" and "Nút phải thật to" in G(a)["error"] and json.loads(G(a)["qc"])["kept"] < 100, "hình đẹp nhưng bỏ qua lời anh dặn thì vẫn bị trả lại")
AI["broken"] = []; run("UPDATE games SET status='hidden' WHERE id=?", a)
a = mk("giat", st="check"); j = c.post("/api/public/games-studio/worker/next", headers=W).json["job"]
done = lambda wk, lv: c.post("/api/public/games-studio/worker/done", headers=W, json={"id": j["id"], "levels": lv, "errors": [], "info": INFO(5), "shots": SH, "weak": wk}).json["status"]
check(done({"fps": 14, "jank": 90, "work": 30, "ref": 50}, LV(5)) == "fix" and "chưa mượt" in G(a)["error"], "giật trên máy yếu → trả về sửa")
run("UPDATE games SET status='check' WHERE id=?", a); c.post("/api/public/games-studio/worker/next", headers=W)
check(done({"fps": 14, "jank": 90, "work": 30, "ref": 14}, LV(5)) == "look" and json.loads(G(a)["qc"])["smooth"] >= 80, "máy chơi thử chậm thì quy về game mẫu, không oan cho game")
run("UPDATE games SET status='check' WHERE id=?", a); c.post("/api/public/games-studio/worker/next", headers=W)
check(done(None, [dict(x, fb=4) for x in LV(5)]) == "fix" and "cứng" in G(a)["error"], "ít chuyển động, ít phản hồi → trả về sửa")
run("UPDATE games SET status='hidden' WHERE id=?", a)
with app.app_context():
    db.ex("INSERT INTO game_lessons(day,text,why,kpi,base,status,created_at,updated_at,updated_by) VALUES('2027-01-02','Bài cũ vô dụng về hình','x','look',82,'active',1,1,'AI')")
    S.set_meta("kpi:2027-01-04", json.dumps({"m": {"look": 82, "smooth": 80, "neat": 82}, "each": {"look": 1.1, "smooth": 1.0, "neat": 1.2}, "ok": 0, "final": 1}))
    check(K.missed("2027-01-04") == ["look", "neat", "smooth"] and K.strict() and "TỐI THIỂU 50%" in K.directive() and "siết chặt" in K.directive(), "hôm trước dưới 50% → hôm nay vào chế độ siết")
    r = S.step_lessons(TODAY)
    ls = db.q("SELECT text, kpi FROM game_lessons WHERE status='active' AND day=?", (TODAY,))
    check(r["missed"] == ["look", "neat", "smooth"] and {"look", "neat", "smooth"} <= {x["kpi"] for x in ls} and "KHÔNG ĐẠT MỨC TỐI THIỂU" in AI["les"], "mỗi KPI hụt đều sinh ra một bài học, AI bỏ sót thì xưởng tự thêm")
    check(r["dropped"] == 1 and db.q("SELECT status s FROM game_lessons WHERE text LIKE 'Bài cũ%'", (), one=True)["s"] == "weak" and "Bài cũ" in AI["les"], "bài học hai ngày không kéo được KPI thì bị thay")
    check("Nút phải thật to" in S.lessons_text().split("BÀI HỌC")[1].split("\n")[1], "lời anh dặn luôn đứng đầu danh sách bài học")
    S.set_meta("lessons_day", ""); f0 = S._ai; S._ai = lambda *a, **k: 1 / 0
    for i in range(3):
        try: S.work_step(); check(False, "phải báo lỗi")
        except ZeroDivisionError: pass
    S._ai = f0
    check(S.meta("lessons_day") != TODAY and S.meta("lessons_try:" + TODAY) in ("3", 3), "chưa rút kinh nghiệm được thì thử lại, chưa nghĩ game mới")
with app.app_context():
    S.set_meta("final_day", "")
    S.ai_spent = lambda: 999
    check(S.work_step() is None, "hết ngân sách AI thì nghỉ, không lỗi")
check(c.get("/api/public/games-studio/cron").status_code == 403 and c.get("/api/public/games-studio/cron", headers={"Authorization": "Bearer cron-test-key"}).json["ok"], "cron cần khoá")
check(put(hand["id"], action="hide").json["item"]["status"] == "hidden" and c.get("/games/tra-da").status_code == 404, "ẩn thì khách không mở được nữa")

# ---- bản làm tay mới thay bản cũ đúng một lần
with app.app_context():
    d0 = json.load(open(os.path.join(S.ROOT, "server", "game_seed.json"), encoding="utf-8"))
    st = {"don-nha": ("deepcheck", 30, ""), "go-ket": ("check", 5, "AI viết dở"), "o-an-quan": ("rejected", 5, ""), "chay-bo": ("live", 30, "")}
    for k, (a_, l_, m_) in st.items():
        db.ex("UPDATE games SET status=?, levels=?, code=?, feedback='Hướng dẫn 2 ván đầu', error='lỗi cũ', shots='{}' WHERE slug=?", (a_, l_, m_, k))
    S.set_meta("hand_rev", 1); S.seed(log=lambda m: None)
    g_ = {k: db.q("SELECT * FROM games WHERE slug=?", (k,), one=True) for k in st}
    check([g_[k]["status"] for k in st] == ["deepcheck", "test", "rejected", "live"], "game đã duyệt thì chơi lại 50 ván, game chờ thì về Game test, game đã loại hoặc đang mở thì giữ nguyên")
    check(not g_["go-ket"]["code"] and not g_["go-ket"]["error"] and "ghi_tau" in g_["go-ket"]["prices"] and g_["go-ket"]["feedback"] and "go-ket-r4-v3" in g_["go-ket"]["shots"] and g_["chay-bo"]["shots"] == "{}", "bản mới có ảnh, giá trang bị, giữ lời anh dặn")
    db.ex("UPDATE games SET code='sau này' WHERE slug='go-ket'"); S.seed(log=lambda m: None)
    check(db.q("SELECT code c FROM games WHERE slug='go-ket'", (), one=True)["c"] == "sau này", "chỉ thay một lần")
    db.ex("UPDATE games SET code='' WHERE slug='go-ket'")
    db.ex("UPDATE games SET status='deep', levels=5, code='AI làm sâu dở', shots='{}' WHERE slug='chay-bo'"); db.ex("UPDATE games SET status='deep', code='AI làm sâu dở' WHERE slug='o-an-quan'"); S.set_meta("hand_rev", 2); S.seed(log=lambda m: None)
    a_, b_ = (db.q("SELECT * FROM games WHERE slug=?", (k,), one=True) for k in ("chay-bo", "o-an-quan"))
    check((a_["status"], a_["levels"], a_["code"]) == ("deepcheck", 50, "") and "chay-bo-r3-v1" in a_["shots"], "game duyệt kèm lời dặn, bản trong repo đã làm xong thì thay luôn và chơi lại 50 ván")
    check(b_["status"] == "deep" and b_["code"], "game khác đang làm sâu bằng AI thì giữ nguyên")
    db.ex("UPDATE games SET status='rejected', code='' WHERE slug='o-an-quan'"); check(all(os.path.exists(os.path.join(S.WEB, "anh", f"{g}-r{v}-{k}.webp")) for g, v in d0["renew"].items() for k in ("home", "v1", "v3", "v5")), "ảnh chụp của bản làm lại có đủ trong repo")
r_ = put(one("SELECT id FROM games WHERE slug='go-ket'")["id"], action="approve", feedback="Thêm bản đồ mới")
check(r_.json["item"]["status"] == "deep" and "X24Kit.start(" in one("SELECT code FROM games WHERE slug='go-ket'")["code"], "duyệt kèm lời dặn thì AI làm tiếp trên bản làm tay")

# ---- mở thêm ván mỗi tuần, khách không bị gián đoạn
W_ = lambda p, **b: c.post(f"/api/public/games-studio/worker/{p}", headers=W, json=b)
WON = lambda a, b, bad=(): [{"n": n, "win": n not in bad} for n in range(a, b + 1)]
run("UPDATE games SET status='rejected'"); run("DELETE FROM game_meta WHERE k LIKE 'grow%' OR k LIKE 'lock:grow%'")
gid = one("SELECT id FROM games WHERE slug='don-nha'")["id"]
G_ = lambda: one("SELECT status s, levels l, code c, error e FROM games WHERE id=?", gid)
run("UPDATE games SET status='live', live_at=1, levels=30, code='', error='' WHERE id=?", gid)
check(W_("count").json["n"] == 1, "tới hạn thêm ván thì máy chơi thử được gọi, dù không có game nào khác đang chờ")
j = W_("next").json["job"]
check(j and (j["from"], j["levels"], j["grow"]) == (31, 50, True) and G_()["s"] == "live" and c.get("/games/don-nha").status_code == 200, "game đang mở có 30 ván thì thử thêm ván 31 đến 50, khách vẫn chơi được")
check(W_("next").json["job"] is None, "đang thử thì không giao lần hai")
check(W_("done", id=gid, grow=True, **{"from": 31}, to=50, levels=WON(31, 50, (44,)), errors=[], info={"levels": 300}).json["status"] == "chưa mở" and G_()["l"] == 30 and "44" in G_()["e"] and W_("next").json["job"] is None, "còn ván chưa thắng thì không mở, hôm sau mới thử lại")
run("UPDATE game_meta SET at=1 WHERE k LIKE 'lock:grow%'"); W_("next")
W_("done", id=gid, grow=True, **{"from": 31}, to=50, levels=WON(31, 50), errors=[], info={"levels": 300})
check((G_()["s"], G_()["l"], G_()["e"]) == ("live", 50, "") and W_("next").json["job"] is None, "thắng hết thì mở đủ 50 ván, chưa tới 7 ngày thì chưa thêm")
week = lambda: run("UPDATE game_meta SET v='1000' WHERE k=?", f"grown:{gid}")
week(); j = W_("next").json["job"]; check((j["from"], j["levels"]) == (51, 70), "sau 7 ngày thêm 20 ván")
W_("done", id=gid, grow=True, **{"from": 51}, to=70, levels=WON(51, 70), errors=[], info={"levels": 300})
run("UPDATE games SET levels=290 WHERE id=?", gid); week(); j = W_("next").json["job"]; check(j["levels"] == 300, "tối đa 300 ván")
W_("done", id=gid, grow=True, **{"from": 291}, to=300, levels=WON(291, 300), errors=[], info={"levels": 300}); week()
check(G_()["l"] == 300 and W_("next").json["job"] is None, "đủ 300 ván thì dừng")
old = "X24Kit.start(/* bản đang mở */"
run("UPDATE games SET levels=50, code=? WHERE id=?", old, gid); week(); W_("next")
W_("done", id=gid, grow=True, **{"from": 51}, to=70, levels=[], errors=[], info={"levels": 50})
with app.app_context():
    S.ai_spent = lambda: 0
    r = next(x for x in (S.work_step() for _ in range(6)) if x["step"] == "grow")
check(r["step"] == "grow" and r["ok"] and G_()["c"] == old and G_()["s"] == "live", "mã AI chỉ có 50 ván thì AI viết tiếp, khách vẫn dùng bản cũ")
j = W_("next").json["job"]; check(j["from"] == 1 and j["levels"] == 70 and j["code"] != old, "bản viết tiếp phải được máy chơi lại từ ván 1")
W_("done", id=gid, grow=True, **{"from": 1}, to=70, levels=WON(1, 70), errors=[], info={"levels": 300})
check(G_()["l"] == 70 and G_()["c"] == j["code"], "đạt hết mới thay bản khách đang chơi")
print(f"OK {ok} mục")
