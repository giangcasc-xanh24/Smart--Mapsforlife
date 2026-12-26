"""Mai mở nhạc theo yêu cầu (server/mai_music.py) và kể tin thời sự (server/mai_news.py): hiểu câu nói, lọc video, hạn mức, tự nạp mới, đối chiếu tin, bảng, cron."""
import re
import json, os, sys, tempfile, time
from email.utils import formatdate
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_SB": "1", "XANH24_MAI": "1",
                   "XANH24_GUEST": "1", "XANH24_CARE": "1", "ANTHROPIC_API_KEY": "test", "CRON_SECRET": "s" * 32, "MAI_TONE": "0", "XANH24_MOVIES": "0", "YOUTUBE_API_KEY": "yt"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "MAI_CHAT", "XANH24_MUSIC", "XANH24_NEWS"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db; db.UPLOAD_DIR = os.path.join(tmp, "uploads")
from app import create_app
import film_news, film_youtube, mai_music as K, mai_news as N, mai_general as MG, sb_mai as M, x24_guest as G

app = create_app(); c = app.test_client()
G._rate_ok = lambda *a, **k: True
K._hour = lambda: 10
ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

print("1. Hiểu câu nhờ mở nhạc")
for s, want in {"Mở bài Tình anh bán chiếu cho tôi nghe": "Tình anh bán chiếu", "mo bai da co hoai lang": "Da co hoai lang", "buồn quá, mở bài Diễm xưa đi cháu": "Diễm xưa",
                "bác muốn nghe bài Lòng mẹ": "Lòng mẹ", "mở bài Mẹ yêu con": "Mẹ yêu con", "mở bài Nhạc rừng": "Nhạc rừng", "bật nhạc Chế Linh nhé": "Chế Linh", "tôi muốn nghe Út Trà Ôn": "Út Trà Ôn",
                "cho bác nghe cải lương Lan và Điệp với": "Cải lương Lan và Điệp", "nghe bài Người đi ngoài phố nha con": "Người đi ngoài phố"}.items():
    check((K.wants(s) or {}).get("q") == want, f"«{s}» → {want}")
for s, want in {"Mai ơi mở nhạc bolero xưa đi": "bolero", "bolero": "bolero", "nghe quan họ": "quan-ho", "Mở nhạc dễ ngủ": "em-diu", "ngâm thơ cho bà nghe": "ngam-tho", "Mở bài hát về mẹ": "me-que",
                "Mở vọng cổ 20 phút rồi tắt": "vong-co", "Mở cải lương xưa": "cai-luong", "Mở nhạc cách mạng": "cach-mang"}.items():
    w = K.wants(s)
    check(w and w["topic"] == want and not w["q"], f"«{s}» → dòng {want}")
for s, want in {"Mở nhạc trẻ": "nhac-tre", "nhạc remix": "remix", "Bật nhạc trẻ remix sôi động đi": "remix", "mở vinahouse": "remix", "Mở nhạc lofi chill": "lofi", "mở rap việt": "rap", "mo nhac tre": "nhac-tre", "mở nhạc 8x 9x": "8x-9x",
                "Mở nhạc Hàn": "han", "nghe nhạc Âu Mỹ": "au-my", "mở nhạc buồn": "ballad", "Mở nhạc trẻ mới": "nhac-tre"}.items():
    w = K.wants(s); check(w and w["topic"] == want and not w["q"], f"«{s}» → dòng {want}")
for s, want in {"mở nhạc Sơn Tùng": "Sơn Tùng", "mở bài Lạc trôi remix": "Lạc trôi remix", "nghe Phan Mạnh Quỳnh": "Phan Mạnh Quỳnh", "mở bolero remix": "Bolero remix"}.items():
    check(K.wants(s)["q"] == want, f"«{s}» → {want}")
check(K.artist_of("nghe phan mạnh quỳnh")[1] == "nhạc trẻ" and K.artist_of("nghe mạnh quỳnh")[1] == "bolero", "không lẫn Phan Mạnh Quỳnh với Mạnh Quỳnh")
check(not [s for s in ("mo rap chieu phim", "rạp nào gần đây", "nhạc trẻ là gì", "remix ảnh giúp tôi", "tôi đang buồn quá", "quán chill ở Hà Nội", "chỗ nào chill") if K.wants(s)], "không bắt nhầm rạp phim, quán chill")
check(K.DAILY["cron"] >= len(K.TOPICS) and sum(K.DAILY.values()) <= 92, "đủ lượt làm mới mọi dòng nhạc mỗi ngày, không vượt hạn mức YouTube")
check(K._sung([{"t": "Remix beat cực căng", "ch": "x"}], "remix") and not K._sung([{"t": "Lạc trôi (beat)", "ch": "x"}], "Lạc trôi") and not K.playable({"snippet": {"title": "Nonstop bay phòng kẹo ke"}, "status": {"embeddable": True, "privacyStatus": "public"}, "contentDetails": {"duration": "PT5M"}}), "remix giữ được, bỏ nhạc đệm và tiêu đề cổ vũ chất cấm")
check(K.wants("Mở vọng cổ 20 phút rồi tắt")["mins"] == 20 and K.wants("mở bolero nửa tiếng")["mins"] == 30, "hiểu giờ hẹn trong câu")
no = ["Cải lương là gì?", "ở đâu có đêm nhạc bolero", "tôi nghe nói cải lương sắp hết", "mở cửa lúc mấy giờ", "mở bài văn tả mẹ", "viết bài hát tặng vợ", "nghe nhạc có tốt không", "bác bị nặng tai nghe không rõ",
      "quán cà phê nhạc Trịnh", "mở bản đồ", "nghe con nói này", "vé cải lương bao nhiêu", "con tôi hay nghe điện thoại", "Hồi trước tôi hay nghe cải lương với ông nhà tôi", "tôi thích cải lương lắm", "Hôm nay có tin gì mới",
      "tôi nghe bài này thấy buồn", "Ai sáng tác bài Kiếp nghèo", "phát hiện ung thư sớm thế nào", "Đăng quảng cáo lên màn hình Xanh24 Go!", "chỉ đường tới nhà hát chèo", "đừng mở nhạc nữa", "Cuối tuần này Hà Nội có sự kiện gì?"] + MG.SUGGESTED
check(not [s for s in no if K.wants(s)], f"không bắt nhầm câu hỏi khác ({[s for s in no if K.wants(s)]})")
R = K._raw
for s, want in {"to lên": "up", "cho to lên một chút": "up", "nhỏ lại chút": "down", "to quá": "down", "bài khác đi": "next", "mở bài khác": "next", "tắt nhạc đi cháu": "stop", "thôi không nghe nữa": "stop", "nghe tiếp": "play",
                "tạm dừng": "pause", "hẹn giờ 20 phút": "timer", "nghe thêm nửa tiếng": "timer", "âm lượng 40": "vol"}.items():
    check((K.command(R(s), True) or {}).get("cmd") == want, f"đang nghe, «{s}» → {want}")
for s in ("Em bật video phun màn hình", "bật video full màn hình", "phủ màn hình", "mở phun mặt hình lên", "toàn màn hình"):
    check((K.command(R(s), True) or {}).get("cmd") == "full", f"đang xem, «{s}» → toàn màn hình")
check(not any((K.command(R(s), True) or {}).get("cmd") == "full" for s in ("phun thuốc muỗi", "màn hình bị vỡ", "phun nước màn hình ngoài trời ở đâu")), "không bắt nhầm chuyện phun và màn hình")
check(K.command(R("to lên"), False) is None and K.command(R("bài khác"), False) is None and K.command(R("tắt nhạc"), False), "không mở nhạc thì câu cụt để Mai trả lời như thường")
check(not any(K.command(R(s), True) for s in ("mẹ tôi ốm", "bao giờ mới dừng thuốc", "tôi đau chân quá", "bớt đau rồi", "chân bác to quá không đi được")), "đang nghe nhạc vẫn không bắt nhầm chuyện sức khoẻ")

for s, want in {"mở truyện ma Đình Soạn": "truyen-ma", "mo truyen ma dinh soan": "truyen-ma", "kể chuyện ma cho tôi nghe": "truyen-ma", "Mở truyện đêm khuya": "dem-khuya", "đọc truyện cho bác nghe": "dem-khuya", "mở truyện khác": "dem-khuya"}.items():
    w = K.wants(s); check(w and w["topic"] == want and not w["q"] and w["tale"], f"«{s}» → {want}")
check(K.wants("nghe truyện Chí Phèo")["q"] == "Chí Phèo" and K.wants("mở truyện ma Đình Soạn Quỷ nhập tràng")["q"].endswith("Quỷ nhập tràng"), "gọi đúng tên truyện")
check(not [s for s in ("truyện ma là gì", "viết truyện ma", "kể chuyện về Bác Hồ", "mua sách truyện ở đâu", "đọc truyện có tốt không", "tôi thích đọc truyện", "kể chuyện vui đi", "kể chuyện ngày xưa cho bác nghe", "soạn thư mời") if K.wants(s)], "không bắt nhầm nhờ viết, nhờ kể chuyện khác")
import mai_suggest as S
opens = {s for d in (S.BY_SLOT, S.ELDER) for l in d.values() for s in l if s.startswith("Mở ")} | {f"Mở {x[1]}" for x in K.TOPICS}
check(not [s for s in opens if not (K.wants(s) or {}).get("topic") or K.wants(s)["q"]], f"mọi câu gợi ý mở nhạc, mở truyện đều bấm được ({[s for s in opens if not (K.wants(s) or {}).get('topic') or K.wants(s)['q']]})")

print("2. Tìm trên YouTube")
hits = []
def vid(i, **k):
    v = {"id": i, "snippet": {"title": "Bài &amp; ca " + i, "channelTitle": "Kênh", "liveBroadcastContent": "none"}, "status": {"embeddable": True, "privacyStatus": "public"}, "contentDetails": {"duration": "PT5M10S"}}
    for a, b in k.items():
        x, y = a.split("__"); v[x][y] = b
    return v
BAD = [vid("nhung", status__embeddable=False), vid("ngan", contentDetails__duration="PT45S"), vid("chan", contentDetails__regionRestriction={"blocked": ["VN"]}), vid("live", snippet__liveBroadcastContent="live"),
       vid("treem", status__madeForKids=True), vid("xau", snippet__title="Nhạc quốc hận"), vid("tuoi", contentDetails__contentRating={"ytRating": "ytAgeRestricted"})]
mode = {"code": 200}
def http(url, data=None, headers=None, method=None, timeout=60):
    hits.append(url)
    if mode["code"] != 200:
        return mode["code"], {}, json.dumps({"error": {"message": "quotaExceeded"}}).encode()
    p = "m" if "publishedAfter" in url or "m0" in url else "k"
    good = [vid(f"{p}{n}") for n in range(8)]
    if "/search?" in url:
        return 200, {}, json.dumps({"items": [{"id": {"videoId": v["id"]}} for v in BAD + good]}).encode()
    return 200, {}, json.dumps({"items": BAD + good}).encode()
film_youtube._http = http
with app.app_context():
    r = K.handle("Mở bài Tình anh bán chiếu", False)
    ids = [x["id"] for x in r["music"]["items"]]
    check(ids == ["k0", "k1", "k2", "k3", "k4"], "bỏ video cấm nhúng, quá ngắn, chặn ở Việt Nam, trực tiếp, trẻ em, không hợp, giới hạn tuổi")
    check(r["music"]["items"][0]["t"] == "Bài & ca k0" and r["music"]["mins"] == 30 and r["music"]["vol"] == 50 and "Tình anh bán chiếu" in r["text"], "có tên bài, hẹn 30 phút, tiếng vừa phải")
    kr = [{"t": t, "ch": "Kênh"} for t in ("Tình Anh Bán Chiếu Karaoke Vọng Cổ", "TÌNH ANH BÁN CHIẾU - DÂY KÉP THẤP [Beat hay]", "Tập hát bài 26", "Út Trà Ôn - Tình anh bán chiếu", "The Beatles")]
    check([x["t"] for x in K._sung(kr, "Tình anh bán chiếu")] == [kr[3]["t"], kr[4]["t"]] and K._sung(kr, "karaoke Tình anh bán chiếu") == kr and "-karaoke" in hits[-2], "khách muốn nghe hát thì bỏ bản karaoke, trừ khi chính họ xin")
    n = len(hits); K.handle("mở bài tình anh bán chiếu đi", False); K.handle("Mở bài Tình Anh Bán Chiếu", False)
    check(len(hits) == n, "bài đã tìm thì không tốn lượt YouTube nữa")
    K._hour = lambda: 23
    r = K.handle("Mở bolero", False); K._hour = lambda: 10
    check(r["music"]["vol"] == 30 and r["music"]["mins"] == 20 and "Khuya" in r["text"], "khuya thì tiếng nhỏ, hẹn 20 phút")
    check(K.handle("Mở nhạc cho tôi nghe")["choices"] and K.handle("Mở nhạc cho tôi nghe", pf={"notes": ["thích nghe cải lương"]})["music"]["name"] == "cải lương", "chưa rõ dòng nhạc thì hỏi; đã biết sở thích thì mở luôn")
    db.ex("UPDATE x24_music_quota SET n=? WHERE who='ask'", (K.DAILY["ask"],))
    r = K.handle("Mở bài Hạ trắng")
    check(r["music"]["items"] == [] and r["music"]["url"].startswith("https://www.youtube.com/results") and r["choices"], "hết lượt tìm trong ngày: đưa link YouTube, không báo lỗi")
    mode["code"] = 403; db.ex("DELETE FROM x24_music_quota")
    r = K.handle("Mở cải lương Tô Ánh Nguyệt")
    check(r["music"]["items"] and r["music"]["name"] == "cải lương", "YouTube lỗi: mở dòng nhạc đã có sẵn trong kho")
    mode["code"] = 200

print("3. Tự nạp mới")
check(c.get("/api/public/music/cron").status_code == 401 and c.get("/api/public/news/cron").status_code == 401, "cron cần khoá")
H = {"Authorization": "Bearer " + "s" * 32}
with app.app_context():
    db.ex("DELETE FROM x24_music"); db.ex("DELETE FROM x24_music_quota")
runs = [c.get("/api/public/music/cron", headers=H).get_json() for _ in range(19)]
with app.app_context():
    left = {t[0] for t in K.TOPICS} - {r["key"] for r in db.q("SELECT key FROM x24_music WHERE topic=1")}
    check(not left and all(r["ok"] for r in runs), f"19 giờ là làm mới đủ {len(K.TOPICS)} dòng nhạc ({left})")
    check(len(K.TOPICS) <= K.DAILY["cron"], "số dòng nhạc nằm trong hạn mức cron mỗi ngày")
    db.ex("UPDATE x24_music SET tried_at=? WHERE key='bolero'", (int(time.time()) - 86400,)); db.ex("DELETE FROM x24_music_quota")
c.get("/api/public/music/cron", headers=H)
with app.app_context():
    it, _ = K._load("bolero")
    check({x["id"] for x in it} >= {"k0", "m0"} and "publishedAfter" in " ".join(hits[-4:]), "ngày hôm sau thêm bài mới đăng, giữ bài kinh điển")
    it[0]["at"] -= 31 * 86400; K._save("bolero", "", it, 1)
    check(len(K._load("bolero")[0]) == len(it) - 1, "dữ liệu YouTube quá 29 ngày tự bỏ")

print("3b. Gợi ý theo giờ, theo thói quen")
import mai_general as MG0
at = lambda h, d=1: 1798045200 - 1798045200 % 86400 + d * 86400 + (h - 7) * 3600  # h giờ Việt Nam
with app.app_context():
    def tip(h, qs=(), tz="420", person=None):
        ms = [{"q": x, "a": "", "src": "web", "t": a, **k} for x, a, k in qs]
        return S.build(MG0.SUGGESTED, None, json.dumps(ms), tz, at(h), person)
    n = tip(23)
    check(S.GHOST in n["suggested"] and n["suggested"][0] == S.NIGHT and "Khuya" in n["hello"], "23 giờ: truyện đêm khuya, truyện ma")
    check(tip(7)["suggested"][0] == S.NEWS and tip(7)["suggested"][2] == S.WEATHER and S.FILM in tip(19)["suggested"][:3], "sáng: tin, thời tiết; tối: phim")
    check(S.slot(at(7), -480) == "chieu" and S.slot(at(7), 420) == "sang" and tip(7, tz="-480")["hello"] == S.HELLO["chieu"] and S.offset("abc") == S.offset("9999") == 420, "tính theo múi giờ của máy: 7 giờ sáng Việt Nam là buổi chiều ở California")
    e = tip(23, person={"elder": True})["suggested"]
    check(tip(10, person={"elder": True, "pronoun": "bác"})["hello"].startswith("Bác cần"), "lời mời gọi đúng ngôi")
    check(S.GHOST not in e and S.NIGHT in e, "người cao tuổi: không tự mời truyện ma")
    hb = tip(20, [("mở nhạc remix", at(20, 0), {}), ("Mở nhạc remix sôi động", at(21, -1), {}), ("Tôi mất ngủ, thuốc nào tốt", at(20, 0), {"quiet": 1})])
    check(hb["suggested"][0] == "Mở nhạc remix" and "hay nghe nhạc remix" in hb["hello"], f"hay nghe remix buổi tối → gợi ý trước ({hb['hello']})")
    check("remix" not in tip(20, [("mở nhạc remix", at(20, 0), {})])["hello"], "mới nhờ một lần chưa coi là thói quen")
    hg = tip(23, [("mở truyện ma Đình Soạn", at(23, -d), {}) for d in range(2)], person={"elder": True})["suggested"]
    check(hg[0] == "Mở truyện ma Đình Soạn", "người cao tuổi tự hay nghe truyện ma thì vẫn gợi ý")
    ha = tip(15, [("nghe nhạc Sơn Tùng", at(15, 0), {}), ("mở bài Lạc trôi Sơn Tùng", at(15, 0) + 60, {})])["suggested"]
    check(ha[0] == "Mở nhạc Sơn Tùng", "nhớ cả ca sĩ hay nghe")
    os.environ["XANH24_MUSIC"] = "0"
    check(not [x for x in tip(23)["suggested"] if x.startswith("Mở ")] and not tip(23)["hello"], "tắt nhạc thì không gợi ý mở nhạc")
    os.environ.pop("XANH24_MUSIC")
g = c.get("/api/public/guest/suggest", headers={"X-Tz": "420"}).get_json()
check(g["ok"] and g["suggested"] and "hello" in g, "trang hỏi được gợi ý khi chưa có cuộc trò chuyện")

print("4. Tin thời sự")
def rss(host, n, cat):
    return "<rss><channel>" + "".join(f"<item><title><![CDATA[Tin {cat} số {i} của {host}]]></title><link>https://{host}/bai-{cat}-{i}.html</link><pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S', time.gmtime(time.time() + 7 * 3600 - 600 * (i + 1)))} +07:00</pubDate>"
        f"<description><![CDATA[<img src='x'>Quốc hội vừa họp tại Hà Nội và thông qua việc tăng lương hưu thêm {i + 5}% cho người nghỉ hưu trong cả nước từ tháng tới.<ul><li>Bài liên quan bí mật</li></ul>]]></description></item>" for i in range(n)) + "</channel></rss>"
feeds = {f[2]: rss("nhandan.vn" if "nhandan" in f[2] else "www.vietnamplus.vn", 2, f[0] + str(k)) for k, f in enumerate(N.FEEDS)}
def get(url, limit=0):
    if "thegioi-209" in url:
        raise OSError("mạng")
    return feeds[url]
film_news._get = get
x = N.parse(rss("nhandan.vn", 1, "a"), "xa-hoi")[0]
check("bí mật" not in x["lead"] and abs(time.time() - 600 - x["at"]) < 90, "bỏ danh sách bài liên quan, hiểu múi giờ +07:00")
check(not N.parse(rss("evil.vn", 1, "a"), "xa-hoi"), "chỉ nhận link của các báo đã chọn")
check(not N.parse(re.sub(r"<pubDate>.*?</pubDate>", "<pubDate>12/23/2026 11:32:00 PM</pubDate>", rss("nhandan.vn", 1, "a")), "xa-hoi"), "không đọc được ngày đăng thì không coi là tin mới")
src = ("Tăng lương hưu 8%", "Quốc hội họp sáng nay tại Hà Nội, thông qua nghị quyết tăng lương hưu 8% cho người nghỉ hưu từ ngày 1/7.")
check(N.faithful("Người nghỉ hưu sắp được tăng lương thêm 8 phần trăm, Quốc hội vừa thông qua ở Hà Nội.", *src) == "", "bản kể đúng dữ kiện thì nhận")
check(N.faithful("Lương hưu tăng 9 phần trăm.", *src) and N.faithful("Ông Nguyễn Văn A cho biết lương hưu tăng 8 phần trăm.", *src) and N.faithful("Lương hưu ở Huế tăng 8 phần trăm.", *src), "thêm con số, tên người, địa danh lạ thì bỏ")
check(N.faithful("Quốc hội họp sáng nay tại Hà Nội, thông qua nghị quyết tăng lương hưu 8% cho người nghỉ hưu.", *src) == "chép câu của báo", "chép câu của báo thì bỏ")
calls = []
def fake(body, timeout=110):
    calls.append(body)
    if body["_feature"] == "mai_news":
        n = body["messages"][0]["content"].count("\n\n[") + 1
        its = [{"i": i, "ok": i != 1, "say": f"Tin kể {len(calls)}{'abcdefghijklm'[i]}: lương hưu sắp được tăng thêm, bà con về hưu ai cũng mừng." if i != 2 else "Ông Trần Bịa nói lương hưu tăng 99 phần trăm trong năm nay."} for i in range(n)]
        for z in its: z["say"] = z["say"].replace(f"{len(calls)}", "")
        out = {"items": its}
    else:
        out = {"kind": "general", "intent": "chuyện", "text": "Dạ, Mai nghe đây ạ.", "ids": []}
    return {"model": "x", "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
M._claude = fake
j = c.get("/api/public/news/cron", headers=H).get_json()
check(j["ok"] and j["new"] == 22 and j["read"] == 22 and j["told"] == 18 and len(j["feeds_err"]) == 1, f"một nguồn hỏng không làm hỏng lượt; bỏ tin không hợp và tin AI bịa ({j})")
check(c.get("/api/public/news/cron", headers=H).get_json()["new"] == 0, "không nạp trùng tin")
seen = []
def down(url, limit=0):
    seen.append(url)
    if "nhandan" in url or "vietnamplus" in url:
        raise OSError("403")
    return rss(url.split("/")[2], 1, url.split("/")[-1])
film_news._get = down
with app.app_context():
    n, errs = N.collect()
    check(n == len(N.BACKUP) and len(errs) == len(N.FEEDS) and {r["src"] for r in N.q("SELECT src FROM x24_news WHERE url LIKE '%.rss-0.html'")} == {"Thanh Niên", "Tiền Phong", "Dân trí"}, f"hai báo chính không đọc được thì lấy báo dự phòng, đúng tên báo ({n}, {len(errs)})")
    N.ex("DELETE FROM x24_news WHERE url LIKE '%.rss-0.html'")
film_news._get = get
check({f[0] for f in N.BACKUP} == set(N.CATS) and all(N._host(f[2]) == f[1] for f in N.BACKUP), "chuyên mục nào cũng có báo dự phòng")
yes = ["Đọc tin thời sự hôm nay cho tôi nghe", "hôm nay có tin gì mới", "có tin gì không cháu", "Kể tin khác", "Có tin sức khoẻ nào mới", "Tin thế giới hôm nay", "tin về lương hưu", "đọc báo cho bác nghe", "co tin gi moi"]
check(all(N.wants(s) for s in yes), "hiểu câu hỏi thời sự")
no = ["tôi không tin", "nhắn tin cho con tôi", "báo giá quảng cáo", "thông tin toà nhà", "cháu có tin không", "đăng tin lên màn hình", "tin tức sự kiện", "Có nhà thuốc nào gần đây?", "thời tiết hôm nay"] + MG.SUGGESTED
check(not [s for s in no if N.wants(s)], f"không bắt nhầm ({[s for s in no if N.wants(s)]})")
with app.app_context():
    a = N.handle("Hôm nay có tin gì mới")
    check(len(a["news"]) == 3 and all(x["u"].startswith("https://") and x["s"] for x in a["news"]) and "Thứ ba:" in a["text"], "kể ba tin, kèm tên báo và link bài gốc")
    b = N.handle("Kể tin khác", [{"q": "x", "a": a["text"]}])
    check(not {x["u"] for x in a["news"]} & {x["u"] for x in b["news"]}, "tin khác: không lặp tin đã kể")
    check("chưa thấy tin" in N.handle("có tin về giá vàng không")["text"], "không có tin thì nói thật")
    check("chưa thấy tin" not in N.handle("có tin gì về lương hưu không")["text"], "tìm đúng chuyện khách hỏi")
    how = ("tổng hợp tin tức mới", "Tổng hợp tin tức mới nhất hôm nay giúp tôi", "tóm tắt tin tức hôm nay", "điểm qua tin nổi bật hôm nay", "liệt kê tin tức quan trọng", "tong hop tin tuc moi")
    check(all("chưa thấy tin" not in N.handle(s)["text"] for s in how if N.handle(s)) and all(N.handle(s) for s in how[:5]), "nhờ tổng hợp, tóm tắt thì kể ngay, không bảo là chưa thấy tin về chuyện đó")
    h = [{"q": "tổng hợp tin tức mới", "a": "x"}]
    check(all(N.handle(s, h) for s in ("kể tiếp đi", "Kể tiếp đi cháu", "tiếp đi", "đọc tiếp", "nghe nữa", "Kể cho bác nghe tiếp")) and N.handle("kể tiếp đi", h + [{"q": "kể tiếp đi", "a": "y"}]), "đang nghe tin, bảo kể tiếp thì kể tin khác")
    check(not N.handle("kể tiếp đi") and not N.handle("kể tiếp đi", [{"q": "kể chuyện vui đi", "a": "x"}]) and not N.handle("tiếp theo tôi nên làm gì", h), "đang nói chuyện khác thì không chen tin vào")
    x = N.ctx("chuyện đó bao giờ áp dụng", [{"q": "hôm nay có tin gì mới", "a": a["text"]}])
    check("chi tiết trong tin" in x and "KHÔNG khen chê" in x and N.ctx("chào Mai") == "" and "Chỉ nhắc một tin khi hợp" in N.ctx("chào cháu", None, True), "hỏi tiếp thì AI có chi tiết; người cao tuổi luôn có chuyện để kể")

with app.app_context():
    N.ex("INSERT INTO x24_news(url,src,cat,title,lead,status,pub_at,created_at) VALUES('https://nhandan.vn/cat','x','xa-hoi','Tin','Đoạn mở đầu của tin này.','new',?,?)", (int(time.time()), int(time.time())))
    M._claude = lambda body, timeout=110: {"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"items": [{"i": 0, "ok": tr'}]}
    j = c.get("/api/public/news/cron", headers=H).get_json()
    check(not j["ok"] and "max_tokens" in j["error"] and N.q("SELECT status FROM x24_news WHERE url='https://nhandan.vn/cat'")[0]["status"] == "new", "AI trả lời dở dang: báo lỗi, giữ tin để lượt sau kể")
    N.ex("DELETE FROM x24_news WHERE url='https://nhandan.vn/cat'")
M._claude = fake

import gzip, io, urllib.request, x24_events_auto as EA
class Resp(io.BytesIO):
    headers = {"Content-Type": "application/rss+xml; charset=utf-8"}
    def geturl(self): return "https://nhandan.vn/x.rss"
keep = EA._open, EA._robots_ok
EA._robots_ok = lambda *a, **k: True
raw = rss("nhandan.vn", 2, "nen")
EA._open = lambda req, timeout: Resp(gzip.compress(raw.encode()))
check(len(N.parse(EA.fetch("https://nhandan.vn/x.rss")[0], "xa-hoi")) == 2, "báo gửi trang nén gzip vẫn đọc được")
EA._open = lambda req, timeout: Resp(gzip.compress(b"a" * 9_000_000))
try:
    EA.fetch("https://nhandan.vn/x.rss", limit=1_000_000); check(False, "tệp nén bung ra quá lớn thì bỏ")
except ValueError:
    check(True, "tệp nén bung ra quá lớn thì bỏ")
EA._open, EA._robots_ok = keep

print("5. Trong ô chat")
js = open(os.path.join(ROOT, "web/js/mai-music.js"), encoding="utf-8").read()
check(all(json.dumps(x, ensure_ascii=False) in js for x in K.SUGGEST + N.SUGGEST), "gợi ý trên trang trùng gợi ý máy chủ")
t = c.post("/api/public/guest/start", json={}).get_json()
import mai_suggest as S
check(t["suggested"][1] == "Nhờ Mai chăm sóc bố mẹ, ông bà" and t["hello"] and 6 <= len(t["suggested"]) <= 12, "ô chat có gợi ý và lời mời theo giờ")
ask = lambda s, **k: c.post(f"/api/public/guest/{t['token']}/ask", json=dict({"mv": 1}, q=s, **k)).get_json()
n = len(calls)
r = ask("Ông muốn nghe bài Kiếp nghèo")
check(r["kind"] == "music" and r["music"]["items"] and "cho ông nghe" in r["text"] and r.get("eld") == "ông" and len(calls) == n, "gọi đúng ngôi người cao tuổi, không tốn AI")
for s in ("Nhạc đâu", "bật to lên nhé", "Không thấy phát nhạc", "sao không có tiếng", "chưa thấy nhạc"):
    x = ask(s); check("chưa có nhạc nào đang chạy" in x["text"] and not x.get("music") and len(calls) == n, f"nhạc chưa chạy, «{s}» → nói thật, không qua AI")
check(ask("Nhạc đâu", mus=1)["music"] == {"cmd": "play"}, "đang có trình phát mà hỏi nhạc đâu: chỉ chỗ và phát tiếp")
check(not K.lost("nhac dau", False, []) and not K.handle("không thấy tiếng", False, None, "vi", []), "chưa từng mở nhạc thì để Mai trả lời như thường")
check("bản cũ" in ask("Mở bài Kiếp nghèo", mv=0)["text"], "trang bản cũ chưa có trình phát: nhắc mở lại trang")
os.environ["VERCEL_DEPLOYMENT_ID"] = "dpl_A1b2"
g = c.get("/guest/")
check('name="x24-build" content="dplA1b2"' in g.get_data(as_text=True) and c.get("/api/public/version/guest").get_json() == {"build": "dplA1b2"}, "trang biết mình là bản nào để tự tải lại")
check(c.get("/guest/", headers={"If-None-Match": g.headers["ETag"]}).status_code == 304, "trang không đổi thì trả 304")
os.environ.pop("VERCEL_DEPLOYMENT_ID")
check(ask("nhỏ lại", mus=1)["music"] == {"cmd": "down"}, "đang nghe: nói nhỏ lại")
check(ask(N.SUGGEST[0])["news"], "bấm gợi ý đọc tin")
check(ask("Tôi đau ngực dữ dội, khó thở quá", mus=1).get("tel"), "đang nghe nhạc mà nguy cấp: vẫn ra số 115")
ask("Ông nhớ quê quá")
sysm = json.dumps(calls[-1], ensure_ascii=False)
check("MỞ NHẠC: Mai mở được" in sysm and "TIN THỜI SỰ" in sysm and "viết trống, không xưng hô" in sysm, "AI biết Mai mở được nhạc và có tin để trò chuyện")
m = c.get(f"/api/public/guest/{t['token']}").get_json()
check(any(x.get("music") for x in (m.get("msgs") or m.get("chat", {}).get("msgs"))), "mở lại cuộc trò chuyện vẫn thấy danh sách bài")
z = lambda q: (K.handle(q) or {}).get("music") or {}
check([z(q).get("q") for q in ("Mở bolero trên Zing MP3", "Mai ơi mở bài Hoa Nở Không Màu bằng zing mp3 nhé", "nghe Sơn Tùng trên Zing", "mở zing mp3", "mở nhạc zing mp3 bài Lạc Trôi")] == ["Bolero", "Hoa Nở Không Màu", "Sơn Tùng", "", "Lạc Trôi"], "mở nhạc bằng app Zing MP3: tách đúng tên bài, ca sĩ")
check(all(z(q).get("zing") and not z(q)["items"] for q in ("bật app zing lên", "mở ứng dụng zing mp3 giúp tôi")) and not z("zing mp3 là gì").get("zing") and not K.zing("Mở bài Nơi này có anh", "mở bài nơi này có anh"), "chỉ mở Zing khi khách nhờ, không lấy nhạc của Zing")
os.environ["XANH24_MUSIC"] = os.environ["XANH24_NEWS"] = "0"
check(ask("Mở nhạc bolero").get("kind") != "music" and ask("hôm nay có tin gì mới").get("kind") != "news", "tắt được bằng biến môi trường")
print(f"OK {ok} kiểm tra")
