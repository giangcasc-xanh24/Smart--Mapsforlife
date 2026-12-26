"""Mai biết chính nền tảng của mình: xanh24.com đang có gì, mở ở đâu, số liệu lúc này.

Giang 24/12/2026: hỏi "Xanh24 có kênh film X24 Comedy à" mà Mai nói chưa thấy trong dữ liệu. Trước đó Mai chỉ biết đoạn mô tả viết tay
(mai_general.GO_TEXT) nên tính năng mới ra là Mai không hay. Mô-đun này cho Mai web và kiosk hai phần:
- DANH MỤC (CATALOG): mỗi trang / tính năng khách dùng được, chỉ nêu khi tính năng đang bật trên máy chủ này.
  Thêm trang công khai mới mà quên khai ở đây thì tests/test_mai_platform.py báo lỗi.
- SỐ LIỆU SỐNG đọc thẳng CSDL (nhớ 5 phút): tập phim X24 Comedy vừa đăng, màn hình, địa điểm, sự kiện, rạp. Có tập mới là Mai biết, không cần nạp tay.
Danh mục đổi (bản mới lên máy chủ) thì các câu Mai đã lưu trong kho hỏi–đáp được bỏ, để không lặp lại câu "Mai chưa thấy…".
"""
import hashlib
import re
import threading
import time

from db import get_setting, now, q, set_setting

_live, _lock = {}, threading.Lock()
LIVE_SEC = 300


def _on(mod):
    def f():
        try:
            return bool(__import__(mod).enabled())
        except Exception:
            return False
    return f


def _go_app():
    """App Android Xanh24 Go! chỉ giới thiệu khi đã có bản tải được."""
    try:
        import device_v1
        return bool(device_v1.enabled() and device_v1.public_release("go-app"))
    except Exception:
        return False


# (id, tên, đường dẫn mở, đang bật?, mô tả cho Mai). Chỉ ghi điều khách dùng được thật hôm nay, không ghi kế hoạch.
def _games_live():
    import game_studio
    return game_studio.enabled() and bool(q("SELECT 1 x FROM games WHERE status='live' LIMIT 1", one=True))


CATALOG = [
    ("K1", "Films Xanh24 · kênh hài X24 Comedy", "/films", _on("film_studio"),
     "Kênh phim hài ngắn của chính Xanh24, ra mắt 24/12/2026, ngày nào cũng có tập mới. Hai nhân vật: Linh cá sấu (cô gái háu ăn, lanh mồm, nhân vật ảo) và "
     "Mai (chính Mai, trợ lý thật thà). Chuyện đời thường, ăn uống, đi chơi ở Hà Nội, và tuyến Tám chuyện xã hội bàn vui về chuyện có thật trên báo. Xem miễn phí ở tab Giải trí trên xanh24.com, và trên YouTube kênh @xanh24smart."),
    ("K2", "Bản đồ Xanh24", "/ban-do", None,
     "Bản đồ Hà Nội: tìm địa điểm, quán ăn, y tế, di tích, điểm du lịch, màn hình Xanh24 Go!; chỉ đường đi bộ, xe máy, ô tô."),
    ("K18", "Khám phá", "/kham-pha", None,
     "Tab đầu tiên ở chân trang trên điện thoại: tìm và xem Địa điểm, Sự kiện, Ẩm thực ở Hà Nội trong một trang, xem quán và điểm đến gần mình, mở bản đồ."),
    ("K19", "Giải trí", "/giai-tri", None,
     "Tab Giải trí ở chân trang trên điện thoại: poster các tập phim hài X24 Comedy, bấm vào là xem. Trò chơi nằm ở mục Games trong tab Tiện ích."),
    ("K20", "Xanh24 Games", "/games", _games_live,
     "Mục Games trong tab Tiện ích: trò chơi nhẹ của chính Xanh24, chơi ngay trên web hoặc app, không cần tải, miễn phí, mọi lứa tuổi. Vật phẩm trợ giúp mua bằng Xu Go! (Xu thưởng hoặc Xu nạp, không dùng được Xu tặng), "
     "luôn hỏi trước khi trừ; không mua vẫn chơi được hết. Không đổi thưởng, không rút tiền. Người dưới 18 tuổi chơi tối đa 60 phút một game, 180 phút một ngày."),
    ("K3", "Sự kiện Hà Nội", "/events/", _on("x24_events"), "Sự kiện, lễ hội, trận bóng tâm điểm ở Hà Nội, cập nhật tự động; lưu, thích, thêm vào lịch."),
    ("K4", "Lịch chiếu phim", "/events/phim", _on("x24_cinema"), "Phim đang chiếu và giờ chiếu ở các rạp Hà Nội (khác với Films Xanh24 là phim hài ngắn của Xanh24)."),
    ("K5", "Trò chuyện với Mai", "/guest/", _on("x24_guest"),
     "Hỏi Mai miễn phí, không cần đăng nhập; gõ hoặc nói, nghe Mai đọc. Bật \"Mai ơi\" dưới ô chat thì chỉ cần gọi \"Mai ơi\" rồi hỏi, nói xong Mai tự gửi và nghe tiếp câu hỏi thêm. Mai chỉ đường, gọi xe (hỏi đúng lộ trình chưa rồi đưa điểm đón, điểm đến sang app Grab, khách tự xem giá và bấm đặt trong Grab; chỉ cần nói: Gọi Grab tới, kèm tên nơi đến), tìm quán quanh đây, thời tiết, tư vấn du lịch, tìm và so sánh hàng để mua, soạn văn bản, dạy học."),
    ("K14", "Mai chăm sóc người thân, kết bạn, trò chuyện, gọi thoại và gọi video", "/guest/?tab=kn", _on("mai_care"),
     "Mục Người thân & bạn bè ở trang Mai (cần đăng nhập). Lập tài khoản cho bố mẹ, ông bà; họ quét QR một lần và bấm đồng ý, Mai bầu bạn, để ý sức khoẻ; người thân hỏi Mai để biết ý chính, "
     "lưu số liên lạc khẩn cấp, được báo trong ứng dụng và qua email khi có dấu hiệu nguy cấp hoặc lâu không thấy phản hồi (Mai không tự gọi điện, nhắn SMS). "
     "Kết bạn bằng QR, số điện thoại, hoặc mời từ danh bạ: người dùng tự chọn người trong danh bạ (Mai không đọc cả danh bạ), Mai soạn sẵn tin nhắn mời kèm link để họ bấm gửi; Chrome trên Android mở được danh bạ, iPhone thì gửi link mời qua Zalo, tin nhắn. "
     "trò chuyện riêng (Mai không đọc) hoặc chung có Mai tham dự. "
     "Nhờ người thân, bạn bè trả hộ: ở màn thanh toán đơn quảng cáo hoặc nạp Xu, bấm Nhờ người thân trả hộ rồi chọn người; người đó mở tin nhắn là có mã QR, bấm mở app ngân hàng để trả. "
     "Gọi thoại, gọi video miễn phí giữa hai người đã kết bạn (cần mạng Internet, tính dung lượng 3G/4G): bấm nút gọi trong cuộc trò chuyện riêng, hoặc bảo Mai 'gọi video cho' kèm tên; chưa gọi được theo nhóm và không gọi ra số điện thoại thường. "
     "Có tin nhắn mới thì hiện số đỏ và thẻ báo khi đang mở Xanh24; bấm Bật thông báo trong mục này thì điện thoại báo cả khi không mở trang (iPhone cần thêm Xanh24 Go! vào Màn hình chính trước)."),
    ("K17", "App Xanh24 Go! Cho ông bà", "/tien-ich", _on("mai_app"),
     "App Android riêng cho người cao tuổi, cài lên điện thoại, máy tính bảng hoặc đồng hồ Wear OS: đăng nhập ngay trong app (nút Đăng nhập trên máy này) hoặc con cháu quét mã một lần là máy nhớ; đăng nhập trên trang web không thay được bước này, ông bà không phải đăng nhập. Gọi \"Mai ơi\" rồi nói chuyện, "
     "nghe nhạc, nghe tin, nút gọi người nhà và nút Báo khẩn. Trên đồng hồ thì chạm để nói. Chưa có cho iPhone, iPad, Apple Watch. Ai cũng tải được, miễn phí, ở tab Tiện ích (xanh24.com/tien-ich). Gắn và gỡ máy trong mục Người thân & bạn bè."),
    ("K20", "App Android Xanh24 Go!", "/tien-ich", _go_app,
     "App Android cho mọi người, tải miễn phí ở tab Tiện ích (xanh24.com/tien-ich), không có trên CH Play. Có đủ Khám phá, Giải trí, Hỏi Mai, Quảng cáo, Tiện ích như trên web, dùng chung tài khoản. "
     "Mai nhắc sạc pin khi máy còn 20%, 10%, 5% (buổi tối từ 30%): giọng nói, thông báo, và tin trong ô chat nếu đang trò chuyện; từ 22 giờ tới 6 giờ Mai không nhắc. App đã đóng thì lời nhắc có thể tới trễ chừng 15 phút hoặc hơn. "
     "Gọi \"Mai ơi\" được cả khi app đã đóng hoặc tắt màn hình (từ bản 0.6 mở app là tự bật, bản cũ hơn bật bằng nút dưới ô chat; tắt bằng chính nút đó hoặc nút Tắt nghe trên thông báo); máy đang khoá thì Mai chỉ trả lời chuyện chung, chuyện riêng phải mở khoá. "
     "Nói \"Tắt màn hình\" hoặc \"Khoá máy\" thì Mai khoá máy thật (từ bản 0.5; lần đầu bật quyền một lần, sau đó lần mở khoá kế tiếp máy hỏi mã PIN hoặc hình vẽ thay cho vân tay). "
     "App tự cập nhật khoảng 3 giờ sáng, không hỏi (Android 12 trở lên, bật Cho phép từ nguồn này một lần). "
     "App chưa báo cuộc gọi, tin nhắn khi đang đóng. Chưa có app cho iPhone: iPhone thêm xanh24.com vào Màn hình chính bằng nút Tải app ở trang chủ."),
    ("K15", "Nghe nhạc theo yêu cầu cùng Mai", "/guest/", _on("mai_music"),
     "Trong ô chat, nói hoặc gõ \"Mở bài Tình anh bán chiếu\", \"Mở nhạc bolero xưa\", \"Mở nhạc trẻ\", \"Mở nhạc remix\", \"Mở truyện đêm khuya\", \"Mở truyện ma Đình Soạn\", tên bài hoặc tên ca sĩ: Mai tìm trên YouTube và phát ngay trong trang. Muốn nghe khi tắt màn hình thì nói \"Mở nhạc bolero trên Zing MP3\": Mai mở app Zing MP3 trên máy, nhạc do Zing phát, Mai không dừng hay đổi bài giúp được khi đó. Hẹn giờ 15, 30, 60 phút tự nghỉ, nút to nhỏ, đổi bài; "
     "nói \"to lên\", \"nhỏ lại\", \"tắt nhạc\" cũng được. nói \"dừng nhạc\", \"bật tiếp\", \"phóng toàn màn hình\", \"thu nhỏ\", \"giảm độ sáng màn hình\" (chỉnh độ sáng thật cần app Android). Trong app Android, sang ứng dụng khác thì nhạc chạy tiếp trong khung nhỏ. Khoá màn hình thì nhạc tạm dừng, vì YouTube không cho phát khi khuất hình."),
    ("K22", "Xác thực tài khoản", "/xac-thuc", None,
     "Mở từ menu tài khoản ở đầu trang. Xác nhận giọng nói: đọc 6 câu, dấu giọng chỉ nằm trên máy đó; giọng khác hỏi thì Mai không kể chuyện riêng của chủ tài khoản. "
     "Xác thực chân dung (khi Xanh24 mở): chụp trực tiếp, quản trị viên duyệt. Không bắt buộc, xoá được bất cứ lúc nào, không thay cho xác thực căn cước của ngân hàng."),
    ("K21", "Mai gợi ý phim mỗi ngày", "/giai-tri", _on("mai_films"),
     "Hỏi \"Gợi ý phim hay hôm nay\", \"Phim cổ trang nào hay\", \"Mở phim số 1\": mỗi ngày Mai xem các kênh YouTube chính thức (VTV, VFC, THVL, iQIYI, WeTV, YOUKU, MangoTV, Muse) để chọn phim nhiều người xem theo thể loại, xem ngay trong trang. "
     "Đăng nhập thì Mai nhớ thể loại hay xem; nói \"Đừng nhớ sở thích phim\" là xoá. Phim đang chiếu rạp thì xem ở Lịch chiếu phim."),
    ("K16", "Mai kể tin thời sự", "/guest/", _on("mai_news"),
     "Hỏi \"Hôm nay có tin gì mới\", \"Có tin sức khoẻ nào mới\": Mai kể lại bằng lời dễ hiểu tin từ các báo chính thức (Nhân Dân, VietnamPlus, Thanh Niên, Tiền Phong, Dân trí), luôn nói rõ tên báo, cập nhật mỗi giờ, có link bài gốc."),
    ("K6", "Túi Xu Go!", "/dashboard/user#xu", _on("tui_xu"),
     "Điểm thưởng nội bộ, 100đ = 1 Xu; dùng để mời Mai nước và đổi Voucher Xanh24 khi voucher mở đổi. Không rút tiền mặt, không tặng người khác. Tài khoản mới được tặng 1.000 Xu (chỉ để mời Mai nước)."),
    ("K7", "Đăng quảng cáo Xanh24 Go!", "/partner", None,
     "Tự tạo quảng cáo theo mẫu, chọn màn hình và ngân sách, thanh toán QR, chạy sau khi được duyệt; xem lịch phát và báo cáo. Chạy được cả trên web xanh24.com."),
    ("K8", "Ghim cửa hàng lên bản đồ", "/cms/login?partner=1", None, "Chủ cửa hàng, quán ăn đăng ký để có mặt trên bản đồ Xanh24."),
    ("K9", "Quét QR màn hình", "/scan/", _on("x24_checkin"),
     "Quét mã cạnh Mai trên màn hình để mang cuộc trò chuyện về điện thoại, Mai chào tên, check-in toà nhà; có \"Mã của tôi\" để đưa vào máy quét."),
    ("K10", "Trang cá nhân", "/dashboard/user", None, "Mở bằng nút tài khoản ở góc trên bên phải; đăng xuất cũng ở đó. Hồ sơ, địa chỉ nhà, địa điểm đã lưu, Túi Xu, đổi mật khẩu. Địa chỉ nhà lưu một lần trong tài khoản, dùng chung cho web và app: nói với Mai \"Nhập địa chỉ nhà\" hoặc \"Đây là nhà tôi\" lúc đang ở nhà, sau đó nói \"Chỉ đường về nhà\". Quên mật khẩu thì lấy lại qua email."),
    ("K11", "Quản trị toà nhà", "/console", _on("console"), "Dành cho ban quản lý, lễ tân và doanh nghiệp thuê: mời khách, duyệt khách, theo dõi ra vào."),
    ("K12", "Cài ứng dụng Xanh24 Go!", "/#app", None, "Cài từ trang chủ xanh24.com, nút \"Tải app\": điện thoại Android, iPhone và máy tính."),
    ("K21", "Synera Group, liên hệ Xanh24", "/lien-he", None,
     "Synera Group (Công ty Cổ phần Hợp tác Toàn Cầu Synera Group) là đơn vị được uỷ quyền phát triển và khai thác thương mại Xanh24. Bản quyền Xanh24 thuộc về Công ty TNHH Công nghệ và Truyền thông Xanh24. Triết lý \"Synergy\" (cộng hưởng), khẩu hiệu \"Sức mạnh cộng hưởng, Kiến tạo giá trị tử tế\", "
     "giá trị cốt lõi: kinh doanh tử tế, sáng tạo đột phá, kết nối bền vững. Hệ sinh thái: Xanh24 (trạm số thông minh, quảng cáo ngoài trời kết hợp mua sắm trên điện thoại), Vyron (công nghệ, dữ liệu, AI và IoT), "
     "Mizuyo (lọc nước, thiết bị gia dụng theo tiêu chuẩn Nhật Bản). Hotline 0941651688: mở xanh24.com/alo để nhắn ngay trên Xanh24 Go! hoặc Zalo. Email quantri2@synera.com.vn. Địa chỉ 38 Bà Triệu, phường Cửa Nam, Hà Nội. Website synera.com.vn. "
     "Khách hỏi liên hệ, hợp tác, gặp người thật, khiếu nại, Xanh24 của ai thì dùng mục này."),
    ("K13", "Chính sách bảo mật", "/chinh-sach-bao-mat", None,
     "Cách Xanh24 xử lý dữ liệu cá nhân. Đơn vị được uỷ quyền khai thác thương mại: Công ty Cổ phần Hợp tác Toàn Cầu Synera Group, Tầng 5, 38 Bà Triệu, phường Cửa Nam, Hà Nội; "
     "điện thoại 0941651688, email quantri2@synera.com.vn."),
]
# Trang có thật nhưng không giới thiệu cho khách: nội bộ, bản thử, hoặc đường dẫn ngắn / phụ của trang đã có trong danh mục
NOT_LISTED = {"/admin", "/sb/admin", "/cms", "/hrm/login", "/dashboard/admin", "/dashboard/kiosk", "/demo", "/download", "/downloads", "/quen-mat-khau",
              "/", "/home", "/mai", "/shop", "/account", "/campaigns", "/campaigns/new", "/kiosk", "/tui-xu", "/phim-ngan",
              "/films/mai", "/films/man-hinh", "/m4l", "/sb/kiosk", "/sb/quet-thu", "/mai-oi", "/mai-nghe", "/alo"}

ASK_FILM = re.compile(r" (x24|comedy|films?|clips?|videos?|youtube|linh|tieu pham|phim hai|phim ngan|kenh hai|hai huoc|hai kich|phim (cua )?xanh24|giai tri|cuoi|chan qua|buon qua|tap (moi|nao|phim)) ")


ASK_SCREEN = re.compile(r" (man hinh|kiosk|man led) .*(o dau|cho nao|noi nao|bao nhieu|may (man|cai|diem)|gan (day|nhat|toi|minh))|(o dau|cho nao|noi nao|bao nhieu|may|gan day|gan nhat) .*(man hinh|kiosk|man led) ")


def fresh(question):
    """Câu cần số liệu đang có (phim mới, màn hình ở đâu) → không trả bằng câu soạn sẵn trong kho kiến thức."""
    n = _norm(question)
    return bool(ASK_FILM.search(n) or ASK_SCREEN.search(n))


def pages():
    return [c for c in CATALOG if c[3] is None or c[3]()]


def catalog_text():
    """Phần ổn định (được cache trong prompt)."""
    return "\nNỀN TẢNG XANH24 ĐANG CÓ (id | tên | trang | nội dung):\n" + "\n".join(f"- [{i}] {n} | xanh24.com{u} | {t}" for i, n, u, _, t in pages())


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def _one(sql, *a):
    try:
        return int((q(sql, a, one=True) or {"n": 0})["n"] or 0)
    except Exception:  # bảng của tính năng đang tắt
        return 0


def _load():
    import film_studio as F
    t = now()
    d = {"films": [], "series": {}, "nums": []}
    if _on("film_studio")():
        try:
            d["series"] = F._series_names()
            d["films"] = [dict(id=v["id"], title=v["title"], descr=(v["descr"] or "")[:140], at=v["published_at"] or 0, views=(v["views"] or 0) + (v["yt_views"] or 0),
                               series=d["series"].get(v["series_id"], ""), ep=v["ep_no"] or 0, dur=round(v["dur"] or 0),
                               poster=F._jl(v["files"], {}).get("poster") or "", key=_norm(f"{v['title']} {v['descr']}"))
                          for v in q("SELECT id,series_id,ep_no,title,descr,files,dur,views,yt_views,published_at FROM film_videos WHERE status='published' ORDER BY published_at DESC, id DESC LIMIT 400")]
        except Exception as e:
            print(f"  (mai nền tảng: phim {type(e).__name__}: {e})")
    try:  # "Màn hình Điểm 01 — Công viên Cầu Giấy" → gộp theo nơi đặt
        where = {}
        for r in q("SELECT code,name FROM devices WHERE active=1 AND code<>'WEB' ORDER BY code"):
            k = (r["name"] or r["code"]).split(" — ")[-1].strip()
            where[k] = where.get(k, 0) + 1
        if where:
            d["nums"].append(f"Màn hình Xanh24 Go!: {sum(where.values())} màn, gồm " + "; ".join(f"{k} ({n})" if n > 1 else k for k, n in list(where.items())[:25]))
    except Exception as e:
        print(f"  (mai nền tảng: màn hình {type(e).__name__}: {e})")
    n = _one("SELECT COUNT(*) n FROM pois WHERE status='published'")
    if n:
        d["nums"].append(f"Địa điểm trên bản đồ: {n}")
    if _on("x24_cinema")():
        n = _one("SELECT COUNT(DISTINCT cinema_id) n FROM x24_showtimes WHERE starts_at>?", t)
        if n:
            d["nums"].append(f"Rạp có lịch chiếu sắp tới: {n}")
    if d["films"]:
        d["nums"].append(f"Tập phim X24 Comedy đã đăng trong mục Films: {len(d['films'])}{' trở lên' if len(d['films']) == 400 else ''}")
    return d


def live():
    from db import DB_PATH
    with _lock:
        c = _live.get(DB_PATH)
    if c and time.time() - c[0] < LIVE_SEC:
        return c[1]
    d = _load()
    with _lock:
        _live[DB_PATH] = (time.time(), d)
    return d


def ctx(question, hist=None):
    """Phần thay đổi: số liệu lúc này + các tập phim hợp câu hỏi. Trả (văn bản, {id tập: tập})."""
    try:
        d = live()
        txt = "\nSỐ LIỆU NỀN TẢNG XANH24 LÚC NÀY:\n- " + "\n- ".join(d["nums"]) if d["nums"] else ""
        nq = _norm(question)
        if not d["films"] or not (ASK_FILM.search(nq) or any(ASK_FILM.search(_norm(h.get("q") or "")) for h in (hist or [])[-1:] if isinstance(h, dict))):
            return txt, {}
        words = {w for w in nq.split() if len(w) > 2} - set("xanh24 x24 comedy film films phim video clip kenh linh mai hai tap xem cho minh nghe noi gio youtube".split())
        hit = sorted((f for f in d["films"] if len(words & set(f["key"].split())) >= 2), key=lambda f: -len(words & set(f["key"].split())))[:5]
        top = [f for f in sorted(d["films"], key=lambda f: -f["views"])[:4] if f["views"]]
        pick = {f["id"]: f for f in hit + d["films"][:6] + top}
        day = lambda ts: time.strftime("%d/%m/%Y", time.gmtime(ts + 7 * 3600)) if ts else ""
        best = {f["id"] for f in top}
        txt += "\nTẬP PHIM X24 COMEDY (id | tên | loạt phim | đăng ngày | nội dung):\n" + "\n".join(
            f"- [V{f['id']}] {f['title']} | {f['series']}{' tập ' + str(f['ep']) if f['series'] and f['ep'] else ''} | {day(f['at'])}{', nhiều người xem' if f['id'] in best else ''} | {f['descr']}"
            for f in pick.values())
        return txt, {f"V{k}": f for k, f in pick.items()}
    except Exception as e:
        print(f"  (mai nền tảng: {type(e).__name__}: {e})")
        return "", {}


def links(out, vids):
    """Thẻ tập phim + nút mở trang từ id AI chọn ("videos": ["V3"], "pages": ["K1"]). Chỉ nhận id có thật."""
    get = lambda k: [x for x in (out.get(k) if isinstance(out.get(k), list) else []) if isinstance(x, str)]
    res = []
    for x in get("videos"):
        f = vids.get(x)
        if f and len(res) < 3:
            res.append({"kind": "x24", "label": f["title"][:46], "url": f"/films?v={f['id']}", "title": f["title"][:90], "img": f["poster"],
                        "sub": " · ".join(s for s in (f["series"], f"{f['dur']} giây" if f["dur"] else "") if s)[:60], "where": ""})
    by = {c[0]: c for c in pages()}
    return res + [{"kind": "open", "label": by[x][1], "url": by[x][2]} for x in dict.fromkeys(get("pages")) if x in by][:2]


def sync(log=print):
    """Chạy lúc khởi động: danh mục khác lần trước → bỏ các câu đã lưu trong kho hỏi–đáp (có thể là câu "chưa có")."""
    h = hashlib.sha256(catalog_text().encode()).hexdigest()[:16]
    if get_setting("mai_platform", "") == h:
        return False
    import mai_qa
    mai_qa.invalidate()
    set_setting("mai_platform", h)
    log("  (Mai: danh mục nền tảng có thay đổi, đã làm mới kho hỏi–đáp)")
    return True
