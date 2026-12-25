"""Mai chăm sóc người thân + kết nối người dùng (server/mai_care.py): đồng ý trước khi báo tin, hỏi thăm qua Mai, báo khẩn, báo khi không phản hồi, kết bạn, phòng trò chuyện."""
import email, glob, json, os, sys, tempfile
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "XANH24_CARE": "1", "GO_MAIL_MODE": "outbox", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "s" * 32, "MAI_TONE": "0",
                   "XANH24_PUBLIC_URL": "https://www.xanh24.com"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "MAI_CHAT"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import mai_care as K
import mai_elder as E
import sb_mai as M
import x24_guest as G

app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

calls = []
def fake(body, timeout=110):
    calls.append(json.dumps(body, ensure_ascii=False))
    return {"model": "x", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps({"kind": "general", "intent": "chuyện", "text": "Dạ, Mai nghe đây ạ.", "ids": []}, ensure_ascii=False)}]}
M._claude = fake

def reg(name, phone, mail, full):
    j = c.post("/api/cms/register", json={"username": name, "phone": phone, "email": mail, "password": "Matkhau2026"}).get_json()
    db.ex("UPDATE cms_accounts SET full_name=? WHERE username=?", (full, name))
    return j["token"], db.q("SELECT id FROM cms_accounts WHERE username=?", (name,), one=True)["id"]
def call(tok, path, body=None, m=None):
    h = {"Authorization": "Bearer " + tok} if tok else {}
    r = c.open("/api/public/care" + path, method=m or ("GET" if body is None else "POST"), json=body, headers=h)
    return r.status_code, r.get_json()
def ask(tok, text, chat={}):
    h = {"Authorization": "Bearer " + tok} if tok else {}
    if tok not in chat:
        chat[tok] = c.post("/api/public/guest/start", json={}, headers=h).get_json()
    return c.post(f"/api/public/guest/{chat[tok]['token']}/ask", json={"q": text}, headers=h).get_json()
def mails():
    out = []
    for f in sorted(glob.glob(os.path.join(tmp, "go-mail-outbox", "*.eml"))):
        m = email.message_from_file(open(f)); out.append((m["To"], str(email.header.make_header(email.header.decode_header(m["Subject"])))))
    return out
code = lambda u: u.split("=")[-1]

lan, lan_id = reg("lan", "0912000001", "lan@example.com", "Nguyễn Lan")
nam, nam_id = reg("nam", "0912000002", "nam@example.com", "Trần Nam")
la, la_id = reg("nguoila", "0912000003", "la@example.com", "Người Lạ")
for f in glob.glob(os.path.join(tmp, "go-mail-outbox", "*.eml")):
    os.remove(f)

print("1. Gợi ý và câu kích hoạt")
s = c.post("/api/public/guest/start", json={}).get_json()
check(K.SUGGEST[0] in s["suggested"][:2], "ô chat có câu gợi ý nhờ Mai chăm sóc, ngay sau câu theo giờ")
r = ask(None, K.SUGGEST[0])
check(r["kind"] == "care" and r["care"] == "setup" and not calls, "chạm gợi ý → thẻ thiết lập, không tốn AI")
for t in ("Tôi muốn Mai chăm sóc mẹ tôi", "Lập tài khoản cho bà ngoại", "Nhờ Mai bầu bạn với bố giúp em", "bật chế độ chăm sóc người thân"):
    check((K.handle(t, None) or {}).get("care") == "setup", f"“{t}” → thiết lập")
for t in ("Nhờ Mai tư vấn cách chăm sóc bố bị liệt", "chế độ chăm sóc da mùa đông", "Mẹ tôi tiểu đường ăn uống thế nào", "Hôm nay thời tiết thế nào", "nhắc tôi uống nước", "Mai ơi bố tôi thích quà gì"):
    check(K.handle(t, None) is None, f"“{t}” không bị hiểu nhầm")
check(K.handle("Làm sao kết bạn trên Xanh24", None)["care"] == "connect", "hỏi kết bạn → mở mã QR")
check(ask(lan, "Mẹ tôi 78 tuổi hay quên, tôi chăm thế nào?").get("care") == "offer", "đang hỏi chuyện chăm mẹ → Mai mời bật tính năng")

print("2. Lập tài khoản, phải đồng ý")
check(call(None, "", {"name": "Bà Tư"})[0] == 401, "chưa đăng nhập thì không lập được")
base = {"name": "Phạm Thị Hoa", "year": "1948", "gender": "female", "rel": "mẹ", "pron": "bà", "silent_hours": 24, "note": "Thích cải lương, đau khớp gối", "contacts": [{"name": "Cô Tám", "phone": "0988111222", "email": "tam@example.com"}]}
check(call(lan, "", dict(base, contacts=[{"name": "A", "phone": "12"}]))[0] == 400, "số khẩn cấp sai thì báo lỗi")
check(call(lan, "", dict(base, phone="0912 000 002"))[0] == 409, "số đã có tài khoản thì không lập trùng")
st, j = call(lan, "", base)
cid, k = j["id"], code(j["url"])
check(st == 201 and "/guest/?cs=" in j["url"] and len(j["qr"]) > 20, "có link và mã QR cho máy của mẹ")
check(k not in json.dumps([dict(x) for x in db.q("SELECT * FROM x24_links")]), "CSDL chỉ giữ mã băm của link")
me = call(lan, "/state")[1]["caring"][0]
check(me["status"] == "invited" and me["sum"] is None and "chưa mở mã" in me["status_text"], "chưa đồng ý: không có số liệu nào")
r = ask(lan, "Mẹ tôi hôm nay thế nào rồi Mai?")
check(r["kind"] == "care" and "đồng ý" in r["text"], "hỏi thăm lúc chưa đồng ý: Mai nói thật")
g = call(None, "/link/" + k)[1]
check(g["by"] == "Nguyễn Lan" and g["silent_hours"] == 24 and db.q("SELECT status FROM x24_care WHERE id=?", (cid,), one=True)["status"] == "invited", "mở link chỉ xem, chưa bắt đầu")
check(call(None, "/link/" + k, {})[0] == 400, "không bấm đồng ý thì không vào")
hoa = call(None, "/link/" + k, {"agree": True})[1]["token"]
check(call(None, "/link/" + k, {"agree": True})[0] == 410 and call(None, "/link/" + k)[0] == 410, "link dùng một lần")
hoa_id = db.q("SELECT elder_id FROM x24_care WHERE id=?", (cid,), one=True)["elder_id"]
sh = call(hoa, "/state")[1]
check(sh["cared"][0]["name"] == "Nguyễn Lan" and sh["cared"][0]["share"] and "note" not in sh["cared"][0], "mẹ thấy ai đang nhận tin")
check(c.get("/api/cms/me", headers={"Authorization": "Bearer " + hoa}).status_code == 200, "máy của mẹ đăng nhập được")
check("đã đồng ý" in call(lan, "/state")[1]["notes"][0]["text"], "con nhận tin mẹ đã đồng ý")

print("3. Trò chuyện, hỏi thăm qua Mai")
calls.clear()
r = ask(hoa, "Hôm nay bị đau lưng, mất ngủ cả đêm")
check(r.get("eld") == "bà" and "cải lương" in calls[-1] and "Nguyễn Lan" in calls[-1], "Mai gọi đúng 'bà', biết lời dặn của con")
check("CHƯA có tính năng kết bạn" not in calls[-1], "Mai biết đã có tính năng kết nối")
ask(hoa, "Hàng xóm kể chuyện bí mật nhà ông Năm")
calls.clear()
r = ask(lan, "Mẹ tôi hôm nay thế nào?")
check(not calls and "đau lưng" in r["text"] and "mất ngủ" in r["text"] and "2 lượt" in r["text"], "con hỏi thăm → ý chính, từ số liệu thật")
check("bí mật" not in json.dumps(call(lan, "/state")[1], ensure_ascii=False) + r["text"], "không lộ nguyên văn")
for t in ("Kiểm tra xem mẹ mình thế nào", "Mai kiểm tra giúp tình hình mẹ", "Mẹ có sao không Mai", "Bà Hoa sao rồi", "cập nhật tình trạng của mẹ tôi", "xem thử mẹ hiện giờ ra sao"):
    a = K.handle(t, lan_id)
    check(a and a["kind"] == "care" and "đau lưng" in a["text"], f"“{t}” → tình hình thật của mẹ")
for t in ("Mẹ vợ tôi thế nào", "Bố trí bàn thế nào", "Kiểm tra huyết áp cho mẹ thế nào là đúng"):
    check(K.handle(t, lan_id) is None, f"“{t}” không phải hỏi thăm mẹ")
r = K.handle("Lập tài khoản cho mẹ", lan_id)
check(r["care"] == "tab" and "đã lập" in r["text"], "đã lập rồi thì Mai nói đã lập, không mời lập lại")
calls.clear()
ask(lan, "Theo Mai thì mẹ dạo này ăn uống có đủ chất không, có nên lo không")
check("NGƯỜI THÂN HỌ ĐÃ NHỜ MAI CHĂM" in calls[-1] and "đau lưng" in calls[-1], "câu tự do nhắc tới mẹ → AI được xem số liệu thật")
calls.clear()
ask(nam, "Theo Mai thì mẹ dạo này ăn uống có đủ chất không, có nên lo không")
check("NGƯỜI THÂN HỌ ĐÃ NHỜ MAI CHĂM" not in calls[-1] and "đau lưng" not in calls[-1], "người khác hỏi thì AI không có số liệu")
check(not K.carer_state({"mode": ""}, lan_id, "Gợi ý ba món ngon tối nay")["mode"], "câu không nhắc tới mẹ thì không đưa số liệu")
check(ask(nam, "Mẹ tôi hôm nay thế nào?")["kind"] != "care", "người khác hỏi không ra gì")
check(K.handle("mẹ tôi tiểu đường ăn uống thế nào", lan_id) is None, "câu nhờ tư vấn vẫn để AI trả lời")
r = ask(lan, "Nhắn mẹ là tối nay con về ăn cơm")
check("tối nay con về ăn cơm" in r["text"] and call(hoa, "/state")[1]["notes"][0]["text"] == "tối nay con về ăn cơm", "con nhắn qua Mai → mẹ thấy")
ask(lan, "Nhắc mẹ uống thuốc huyết áp nhé")
check(call(hoa, "/state")[1]["notes"][0]["text"].startswith("nhớ uống thuốc"), "con nhờ nhắc")
r = ask(lan, "nhắn mẹ làm món cá kho")
check(call(hoa, "/state")[1]["notes"][0]["text"] == "làm món cá kho", "không cắt nhầm chữ 'làm'")
r = ask(hoa, "Nhắn con Lan là mẹ khoẻ rồi")
check(r.get("care_flush") and "mẹ khoẻ rồi" in call(lan, "/state")[1]["notes"][0]["text"], "mẹ nhờ nhắn lại con")

print("4. Báo khẩn")
r = ask(hoa, "Tôi đau ngực dữ dội, khó thở quá")
check(r["tel"][0]["num"] == "115" and r["care_flush"], "mẹ thấy nút 115 ngay")
n = call(lan, "/state")[1]["notes"][0]
check(n["kind"] == "emergency" and "0988111222" in n["text"], "con nhận tin khẩn kèm số liên lạc")
call(hoa, "/flush", {})
ms = mails()
check(("tam@example.com", "KHẨN: Mai báo tin về người thân") in ms and ("lan@example.com", "KHẨN: Mai báo tin về người thân") in ms, "thư khẩn tới con và liên lạc khẩn cấp")
n0 = len(ms); call(hoa, "/flush", {}); ask(hoa, "vẫn đau ngực dữ dội khó thở"); call(hoa, "/flush", {})
check(len(mails()) == n0, "không gửi trùng trong 10 phút")
db.ex("DELETE FROM x24_care_notes WHERE kind='emergency'")
ask(hoa, "Tôi không muốn sống nữa")
x = db.q("SELECT * FROM x24_care_notes WHERE kind='emergency'", one=True)
check(json.loads(x["mails"]) == ["lan@example.com"], "chuyện muốn chết chỉ báo con, không báo hàng xóm")

print("5. Không thấy phản hồi")
noon = int(datetime(2026, 12, 30, 12, 0, tzinfo=K.ICT).timestamp())
seen = lambda t: db.ex("UPDATE x24_care SET last_seen=?, alert_n=0, alert_at=0 WHERE id=?", (t, cid))
seen(noon - 23 * 3600); check(K.check_silent(noon) == 0, "23 giờ: chưa báo")
seen(noon - 25 * 3600); check(K.check_silent(noon + 11 * 3600) == 0, "23 giờ đêm: không báo")
check(K.check_silent(noon) == 1 and K.check_silent(noon + 900) == 0, "25 giờ: báo một lần")
x = db.q("SELECT * FROM x24_care_notes WHERE kind='silent' ORDER BY id DESC LIMIT 1", one=True)
check("25 giờ" in x["text"] and json.loads(x["mails"]) == ["lan@example.com"], "lần đầu báo con")
check(K.check_silent(noon + 20 * 3600) == 1 and "tam@example.com" in db.q("SELECT mails FROM x24_care_notes WHERE kind='silent' ORDER BY id DESC LIMIT 1", one=True)["mails"], "lần hai báo cả liên lạc khẩn cấp")
check(K.check_silent(noon + 44 * 3600) == 1 and K.check_silent(noon + 68 * 3600) == 0, "nhiều nhất 3 lần")
call(hoa, "/ping", {"feel": "ok"})
check(db.q("SELECT alert_n FROM x24_care WHERE id=?", (cid,), one=True)["alert_n"] == 0 and "bấm báo là khoẻ" in ask(lan, "mẹ sao rồi")["text"], "bấm 'khoẻ' → tính lại từ đầu")
check(c.get("/api/public/care/cron").status_code == 401 and c.get("/api/public/care/cron", headers={"Authorization": "Bearer " + "s" * 32}).status_code == 200, "lịch chạy cần khoá")

print("6. Quyền của người được chăm")
check(call(lan, f"/{cid}/share", {"on": False})[0] == 404 and call(nam, f"/{cid}", {"note": "x"}, "PUT")[0] == 404, "chỉ mẹ tắt được, người ngoài không sửa được")
call(hoa, f"/{cid}/share", {"on": False}); d0 = db.q("SELECT COUNT(*) n FROM x24_care_notes WHERE kind='emergency'", one=True)["n"]
ask(hoa, "Tôi bị ngã đập đầu không dậy được")
check(db.q("SELECT COUNT(*) n FROM x24_care_notes WHERE kind='emergency'", one=True)["n"] == d0 and call(lan, "/state")[1]["caring"][0]["sum"] is None, "tắt rồi: không báo, không số liệu")
call(hoa, f"/{cid}/share", {"on": True})
j = call(lan, f"/{cid}/link", {})[1]
call(None, "/link/" + code(j["url"]), {"agree": True})
check("Có máy mới" in call(hoa, "/state")[1]["notes"][0]["text"], "máy mới đăng nhập → mẹ được báo")
check(call(nam, f"/{cid}/link", {})[0] == 404, "người ngoài không lấy được mã đăng nhập")

print("7. Kết bạn")
j = call(lan, "/friends/qr", {})[1]; k = code(j["url"])
check(call(None, "/friends/link/" + k)[0] == 401 and call(lan, "/friends/link/" + k)[1]["me"], "cần đăng nhập; mã của mình")
check(call(nam, "/friends/link/" + k)[1]["name"] == "Nguyễn Lan" and not K.are_friends(lan_id, nam_id), "quét chỉ xem tên")
call(nam, "/friends/link/" + k, {}); check(K.are_friends(lan_id, nam_id), "bấm kết bạn → thành bạn")
a, b = call(la, "/friends/ask", {"phone": "+84 912 000 001"}), call(la, "/friends/ask", {"phone": "0999999999"})
check(a == b, "nhập số: trả lời như nhau, không lộ ai có tài khoản")
check(any(f["ask"] and f["name"] == "Người Lạ" for f in call(lan, "/state")[1]["friends"]) and not call(la, "/state")[1]["friends"], "bên kia thấy lời mời")
check(call(la, f"/friends/{lan_id}", {"act": "accept"})[0] == 409 and not K.are_friends(la_id, lan_id), "người mời không tự đồng ý hộ")
call(lan, f"/friends/{la_id}", {"act": "block"}); call(la, "/friends/ask", {"phone": "0912000001"})
check(K._fr(la_id, lan_id)["status"] == "block" and call(la, "/friends/link/" + k, {})[0] == 403 and call(la, f"/friends/{lan_id}", {"act": "remove"})[0] == 404, "chặn rồi không mời lại, không tự gỡ được")

print("8. Trò chuyện riêng / có Mai")
check(call(la, "/rooms", {"uids": [lan_id]})[0] == 403, "không phải bạn thì không mở được")
rid = call(lan, "/rooms", {"uids": [nam_id], "mai": False})[1]["id"]
check(call(nam, "/rooms", {"uids": [lan_id], "mai": False})[1]["id"] == rid, "hai người chỉ có một phòng riêng")
calls.clear()
m = call(lan, f"/rooms/{rid}/msg", {"text": "Mai ơi, gửi mã OTP cho mình với"})[1]
check(m["mai"] is False and call(lan, f"/rooms/{rid}/mai", {"id": m["id"]})[0] == 403 and not calls, "phòng riêng không bao giờ qua AI")
v = call(nam, f"/rooms/{rid}")[1]["msgs"][0]
check(v["warn"] and not call(lan, f"/rooms/{rid}")[1]["msgs"][0]["warn"], "nhắc cẩn thận khi có OTP, chuyển tiền")
check(call(la, f"/rooms/{rid}")[0] == 404 and call(la, f"/rooms/{rid}/msg", {"text": "hi"})[0] == 404, "người ngoài không đọc, không gửi được")
gid = call(lan, "/rooms", {"uids": [nam_id, hoa_id], "mai": True, "name": "Gia đình"})[1]["id"]
check(call(hoa, "/state")[1]["rooms"][0]["name"] == "Gia đình", "phòng chung có Mai")
m = call(nam, f"/rooms/{gid}/msg", {"text": "Mai ơi, cuối tuần nhà mình ăn gì?"})[1]
call(nam, f"/rooms/{gid}/mai", {"id": m["id"]}); call(nam, f"/rooms/{gid}/mai", {"id": m["id"]})
ms = [x for x in call(lan, f"/rooms/{gid}")[1]["msgs"] if x["mai"]]
check(len(ms) == 2 and len(calls) == 1 and "đau lưng" not in calls[0], "gọi Mai → trả lời một lần, không lộ sức khoẻ của ai")
check(call(nam, f"/friends/{lan_id}", {"act": "remove"})[0] == 200 and call(nam, f"/rooms/{rid}/msg", {"text": "a"})[0] == 404, "bỏ kết bạn → đóng phòng riêng")

print("9. Nhờ chăm người đã có tài khoản; dừng")
K._befriend(lan_id, nam_id)
check(call(lan, "/friend", {"uid": la_id})[0] == 403, "phải là bạn")
fc = call(lan, "/friend", {"uid": nam_id, "rel": "bố", "pron": "bác"})[1]["id"]
check(call(nam, "/state")[1]["asks"][0]["name"] == "Nguyễn Lan" and call(lan, f"/{fc}/link", {})[0] == 400, "chờ người kia đồng ý, không lấy được link đăng nhập tài khoản của họ")
call(nam, f"/{fc}/consent", {"agree": False}); check(len(call(lan, "/state")[1]["caring"]) == 1, "từ chối → không theo dõi")
call(hoa, f"/{cid}", {}, "DELETE"); check(not call(lan, "/state")[1]["caring"] and not K.cared(hoa_id), "mẹ dừng hẳn được")

print("10. Mời từ danh bạ")
db.ex("DELETE FROM x24_friends"); db.ex("DELETE FROM x24_care")
K._befriend(lan_id, hoa_id); db.ex("UPDATE cms_accounts SET phone='0912000009' WHERE id=?", (hoa_id,))
s, j = call(lan, "/friends/invite", {"tels": [["+84 912 000 002"], ["0988 777 666", "0912.000.003"], ["12"], ["0912000009"], ["0912000001"], "0977000111"]})
p = j["people"]
check(s == 200 and j["name"] == "Nguyễn Lan" and [sorted(x) for x in p] == [["url"], ["url"], ["bad"], ["friend"], ["url"], ["url"]], "mỗi người một link; không lộ số nào đã có tài khoản")
check(all(K._fr(lan_id, u)["status"] == "pending" for u in (nam_id, la_id)) and not K.are_friends(lan_id, nam_id) and [a["name"] for a in call(nam, "/state")[1]["friends"]] == ["Nguyễn Lan"], "người đã có tài khoản thấy lời mời, chưa đồng ý thì chưa là bạn")
check(not any(t in json.dumps([dict(r) for r in db.q("SELECT * FROM x24_links")]) for t in ("988777666", "977000111")), "không lưu số trong danh bạ")
moi, moi_id = reg("nguoimoi", "0977000111", "moi@example.com", "Lê Mới"); k = code(p[5]["url"])
check(call(None, "/friends/link/" + k)[1]["name"] == "Nguyễn Lan" and call(None, "/friends/link/" + k, {})[0] == 401, "chưa đăng nhập vẫn biết ai mời, phải đăng nhập mới kết bạn")
check(call(moi, "/friends/link/" + k, {})[1]["wait"] is False and K.are_friends(lan_id, moi_id), "người được mời đăng ký xong là thành bạn")
db.ex("DELETE FROM x24_friends"); check(call(la, "/friends/link/" + k, {})[0] == 410, "link riêng chỉ dùng một lần")
k = code(call(lan, "/friends/invite", {})[1]["url"])
check(call(la, "/friends/link/" + k, {})[1]["wait"] and not K.are_friends(la_id, lan_id) and call(lan, "/state")[1]["friends"][0]["ask"], "link chung: người lạ mở thì chủ link phải đồng ý")
check(call(nam, "/friends/link/" + k, {})[1]["wait"] and call(lan, f"/friends/{nam_id}", {"act": "accept"})[0] == 200 and K.are_friends(lan_id, nam_id), "link chung dùng được nhiều người, đồng ý là xong")
K._befriend(lan_id, la_id, "block"); call(la, "/friends/invite", {"tels": [["0912000001"]]}); check(K._fr(la_id, lan_id)["status"] == "block" and call(la, "/friends/link/" + k, {})[0] == 403, "đã chặn thì không mời lại được")
check(call(None, "/friends/invite", {})[0] == 401, "phải đăng nhập mới mời được")
for t in ("Mời bạn bè trong danh bạ", "Mai ơi mở danh bạ của tôi", "gửi lời mời kết bạn cho mọi người trong danh bạ", "mời Lan tham gia Xanh24", "rủ mấy bà bạn dùng xanh24 với", "giới thiệu Xanh24 cho bạn bè", "truy cập danh bạ điện thoại rồi mời giúp tôi"):
    check((K.handle(t, lan_id) or {}).get("care") == "invite", t)
for t in ("mời bạn đi ăn thế nào cho lịch sự", "giới thiệu cho tôi cách dùng xanh24", "danh bạ là gì", "tìm công ty ABC trong danh bạ toà nhà", "viết thư mời đám cưới", "giới thiệu xanh24 cho tôi"):
    check((K.handle(t, lan_id) or {}).get("care") != "invite", "không nhầm: " + t)

print("11. Tắt tính năng")
os.environ["XANH24_CARE"] = "0"
check(call(lan, "/state")[1] == {"ok": True, "on": False} and call(lan, "/friends/qr", {})[0] == 404 and K.handle(K.SUGGEST[0], lan_id) is None, "chưa bật thì không có gì thay đổi")
check("CHƯA có tính năng kết bạn" in E.ctx({"mode": "elder", "pron": "bác"}), "Mai không hứa tính năng chưa bật")
sql = open(os.path.join(ROOT, "server/migrations_main/0021_mai_care.sql"), encoding="utf-8").read()
check(all(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY" in sql for t in K.TABLES), "tệp SQL khoá đủ các bảng")
print(f"OK {ok} kiểm tra")
