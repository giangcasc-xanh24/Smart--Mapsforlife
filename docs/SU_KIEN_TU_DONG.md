# Sự kiện Hà Nội tự động — xanh24.com/events

Mã: `server/x24_events_auto.py` (thu thập, AI biên tập, lưu/thích, gợi ý), `server/x24_events.py` (trang + API sự kiện, SEO),
`web/events/index.html` (giao diện), admin React → Sự kiện → **Thu thập tự động**. Kiểm thử: `tests/test_x24_events_auto.py`.

## 1. Kiến trúc

| Phần | Chọn | Lý do |
|---|---|---|
| Crawler | Python `urllib` + `HTMLParser` trong chính máy chủ Flask (Vercel) | Không cần máy riêng. Đa số trang bán vé có dữ liệu chuẩn schema.org `Event` (JSON-LD) + Open Graph; phần còn lại AI đọc chữ hiển thị. Playwright/Scrapy chỉ cần khi một nguồn chỉ hiện nội dung bằng JavaScript — khi đó chạy riêng trên một máy và đẩy kết quả vào `x24_event_raw`. |
| Lịch chạy | cron-job.org (hoặc Vercel Schedules) gọi `GET /api/public/x24-events/cron` mỗi 30 phút, header `Authorization: Bearer <CRON_SECRET>` | Mỗi lượt ≤ 200 giây (giới hạn hàm 300 giây). Mỗi nguồn quét lại sau `interval_min` (mặc định 120 phút = 2 giờ). |
| Hàng đợi | Bảng `x24_event_raw` (new → done / skip / dup / error, thử lại tối đa 3 lần) | Đủ cho vài trăm bài/ngày, không thêm dịch vụ. |
| AI biên tập | Claude (`EVENTS_AI_MODEL`, mặc định `claude-opus-5-5`), effort low, prompt caching phần hướng dẫn | Viết lại tiêu đề, tóm tắt, bài 200–350 từ, nhóm, thẻ, khu vực, giá; loại bài không phải sự kiện Hà Nội sắp tới. |
| Ảnh | Pillow: ≥ 800px, cắt về 4:3–16:9, rộng 1280, WebP q80 → Supabase Storage `media/…` (đã có), dự phòng `/uploads/events/` | Không phụ thuộc ảnh nguồn. |
| CSDL | Postgres hiện có (Supabase), 4 bảng mới | Xem `server/migrations_main/0006_x24_events_auto.sql`. |
| Frontend | Trang tĩnh `/events` (HTML + JS thuần, cùng nhận diện Xanh24), trang chi tiết có thẻ SEO dựng sẵn ở máy chủ | Nhẹ, chạy tốt trên điện thoại khi khách quét QR ở màn hình. |
| Tài khoản | Tài khoản Xanh24 hiện có (`cms_accounts`, `/api/cms/login`, `/api/cms/register`), token dùng chung với Xanh24 Go! | Đăng nhập một lần là tạo được chiến dịch quảng cáo ở `/go/app`. |

## 2. Bảng dữ liệu

- `x24_events` (đã có): bài sự kiện. Bài tự động có `created_by='auto'`, `url` = bài gốc, `status` `published` hoặc `review`.
- `x24_event_sources`: nguồn (tên, loại html/rss, link danh sách, mẫu link bài, chu kỳ, lỗi gần nhất, đếm).
- `x24_event_raw`: bài thô đã tải; `fp` = sha1 link chuẩn hoá → lọc trùng lần 1.
- `x24_event_meta`: nguồn, link gốc, nhóm, thẻ, khu vực, giá, `dedup` = tiêu đề chuẩn hoá | ngày → lọc trùng lần 2 (cùng sự kiện đăng ở nhiều trang).
- `x24_event_acts`: lưu / thích / xem (giây đọc) theo `u:<id tài khoản>` hoặc mã ẩn danh `a_…` trên máy.

## 3. API

| Đường dẫn | Việc |
|---|---|
| `GET /api/public/x24-events` | Danh sách sắp diễn ra (kèm nhóm, thẻ, khu vực, giá, nguồn, số lượt lưu/thích) |
| `GET /api/public/x24-events/<id>` | Chi tiết |
| `POST /api/public/x24-events/<id>/act` `{kind: save\|like\|view, on, dwell, anon}` | Lưu / thích / ghi thời gian đọc |
| `GET /api/public/x24-events/me?anon=` | Danh sách đã lưu, đã thích |
| `POST /api/public/x24-events/sync` `{anon}` (đã đăng nhập) | Gộp lịch sử trên máy vào tài khoản |
| `GET /api/public/x24-events/recommend?anon=&exclude=` | "Có thể bạn quan tâm" |
| `GET /api/public/x24-events/<id>/similar` | "Sự kiện tương tự" |
| `GET /api/public/x24-events/cron` | Chạy thu thập + biên tập (Bearer CRON_SECRET) |
| `/api/admin/x24-events/auto…` | Nguồn, chạy ngay, bật/tắt tự đăng, duyệt bài |

Gợi ý: điểm = Σ(trọng số sở thích × đặc trưng của sự kiện) + độ quan tâm 14 ngày + ưu tiên sự kiện gần.
Trọng số: lưu 3, thích 2, đọc ≥ 20 giây 1, xem lướt 0,3. Đặc trưng: nhóm 1,5; thẻ 1; khu vực 0,8; mức giá 0,6.

## 4. Bật trên máy chủ

1. Vercel → biến `XANH24_EVENTS_AUTO=1` (đã có `XANH24_EVENTS=1`, `ANTHROPIC_API_KEY`) → triển khai lại. Máy chủ tự tạo 4 bảng và 12 nguồn mặc định.
2. Đặt `CRON_SECRET` (nếu chưa có) và một lịch cron-job.org gọi `https://www.xanh24.com/api/public/x24-events/cron` mỗi 30 phút với header `Authorization: Bearer <CRON_SECRET>`.
3. /admin → Sự kiện → Thu thập tự động → "Chạy" từng nguồn để kiểm tra. Nguồn báo lỗi / 0 link: sửa link danh sách hoặc mẫu link.

## 5. Lưu ý

- Tôn trọng `robots.txt`, tự nhận là `Xanh24EventsBot`, tối đa 8 bài mới/nguồn/lượt.
- Bài luôn ghi "Nguồn tổng hợp" + link gốc (`rel="nofollow noopener" target="_blank"`), nội dung được viết lại; ảnh vẫn là ảnh của nguồn/ban tổ chức — nếu chủ sở hữu yêu cầu gỡ, ẩn bài trong admin.
- Bài AI không chắc (confidence < 0,6) chờ duyệt; có thể tắt "Tự đăng" để duyệt tất cả.
- Chưa làm: nhắc lịch trước giờ diễn ra (cần kênh gửi: email đã có `go_mail`, Zalo ZNS chưa có).

## 6. Lịch chiếu phim rạp (`server/x24_cinema.py`)

Giang 12/12/2026: phim + giờ chiếu + rạp của CGV, Lotte Cinema, BHD Star, Galaxy, Beta, Trung tâm Chiếu phim Quốc gia,
hiện trên `/events`, màn chờ kiosk, và để Mai tư vấn.

| Phần | Cách làm |
|---|---|
| Nguồn | Chung bảng `x24_event_sources`, `kind = 'cinema'`, cột `link_re` = cấu hình JSON: `chain`, `book` (link đặt vé), `req = [{url, method, headers, form}]`; `{date}` `{ymd}` `{dmy}` trong url/form → đọc từng ngày (hôm nay, ngày mai). Lotte dùng `adapter: "lotte"` (API LCWS: tìm rạp ở Hà Nội → lịch từng rạp). |
| Lịch quét | Cùng cron sự kiện; mỗi nguồn rạp 6 giờ/lần, tối đa 2 chuỗi rạp mỗi lượt. Admin → Sự kiện → Thu thập tự động → "Chạy" để thử từng rạp. |
| Đọc dữ liệu | JSON (API, `__NEXT_DATA__`) và schema.org `ScreeningEvent` đọc thẳng, không tốn AI. Trang chỉ có chữ → AI nhẹ `CINEMA_AI_MODEL` (mặc định `claude-haiku-5-5`) trả JSON gọn phim / rạp / giờ. Không viết bài. |
| Lưu | `x24_films` (một thẻ phim cho mọi chuỗi rạp), `x24_cinemas` (tra toạ độ), `x24_showtimes`. Lần quét sau: suất không còn → xoá. Suất chiếu xong 30 phút → xoá. |
| Hiển thị | `/events`: hàng "Phim chiếu rạp hôm nay", trang `/events/phim` (ngày, chuỗi rạp, "Rạp gần tôi"), `/events/phim/<id>` (rạp + giờ 3 ngày, bấm giờ → web đặt vé của rạp). Kiosk: slide phim xen kẽ slide sự kiện ở slot quảng cáo, mục Sự kiện có danh sách phim, chạm → giờ chiếu + QR. |
| Mai | Câu hỏi có ý xem phim / rạp / giải trí → thêm lịch chiếu hôm nay + mai, 3 rạp gần toà nhà nhất; Mai trả `films` → thẻ poster + QR trên kiosk. |
| API | `GET /api/public/x24-cinema?date=&lat=&lng=&chain=`, `GET /api/public/x24-cinema/film/<id>?lat=&lng=` |

Bật: Vercel → `XANH24_CINEMA=1` → triển khai lại. Máy chủ tự tạo 3 bảng (`server/migrations_main/0008_x24_cinema.sql`) và 6 nguồn rạp
(một lần). Link / API mặc định là phỏng đoán (máy phát triển không vào được trang rạp): nguồn báo lỗi thì sửa cấu hình ở nút "Sửa".
Trang trả 403 hoặc robots.txt cấm → để nguồn báo lỗi / tắt nguồn, không giả trình duyệt để vượt chặn.

Lần chạy thật đầu (12/12/2026, PR sau 78): giữ cookie qua chuyển hướng (Galaxy báo vòng lặp 302), lỗi mạng / hết thời gian thử lại qua IPv4
(CGV Errno 110), trang danh sách chỉ có tên phim → vào tối đa `follow_max` (6) trang phim theo mẫu `follow` (mặc định link `/phim/...`,
`/chi-tiet-phim...`, `/dat-ve/...`) để lấy giờ chiếu (BHD, Beta), một link lỗi không bỏ cả nguồn, Lotte thử thêm `CinemaData.aspx`
(`GetCinemaItems`) và ghi tên rạp + cấu trúc dữ liệu vào lỗi nếu chưa nhận ra rạp Hà Nội. Chiếu phim Quốc gia: robots.txt chặn trang
lịch chiếu → thử trang chủ; vẫn chặn thì giữ nguyên lỗi (không vượt robots.txt).

Bộ đọc riêng (12/12/2026, sau khi mở trang thật của từng rạp bằng trình duyệt, cấu hình `adapter`; nguồn còn cấu hình cũ tự chuyển
một lần, cờ `settings.cinema_src_v3`; nguồn admin tự sửa thì giữ):

| Chuỗi | `adapter` | Trang rạp tải lịch thế nào |
|---|---|---|
| Galaxy | `galaxy` | `GET /api/v2/mobile/sessions2?includeCinema=true&includeMovie=true&cityId=<Hà Nội>` kèm header công khai của bản web `clientid`, `platform: website` (thiếu → 403). Trả mọi suất kèm phim (poster dọc, tuổi, thời lượng, slug → `/dat-ve/<slug>`) và rạp (toạ độ). Không lọc thành phố thì 11 MB. |
| Lotte | `lotte` | `TicketingData.aspx` `GetTicketingPage` (rạp: `DivisionCode 1`, `DetailDivisionCode "0002"` = Hà Nội, địa chỉ, toạ độ) → `GetPlaySequence` (`cinemaID "1|0002|<id>"`, từng ngày). Tên phim chỉ có ở `PlaySeqsHeader`, ghép theo `MovieCode`. |
| BHD | `bhd` | Trang dựng sẵn `/lich-chieu-rap?c=<rạp>&date=YYYY-MM-DD`; danh sách rạp ở `/lich-chieu-rap` (lọc địa chỉ Hà Nội). Mỗi suất có link đặt vé riêng. |
| Beta | `beta` | Theo phiên: `POST Ajax.aspx/ChooseCinema {"aData":[mã rạp, tên]}` → `lich-chieu.htm` (tab ngày có mã) → `POST Ajax.aspx/LoadData {"aData":[mã tab]}` trả HTML lịch ngày đó. 6 rạp Hà Nội trong `BETA_HN` (đổi được bằng `cinemas`). |
| Chiếu phim QG | `ncc` | `/movies` (Next.js): lịch nằm trong dữ liệu dựng trang `self.__next_f` (`lstFilm` → `lstSession.ProjectTime`). Máy chủ Vercel nhận 403 ngay cả với robots.txt (Cloudflare chặn máy đọc) → lỗi ghi rõ "trang chặn máy đọc"; vẫn chặn thì nên tắt. |
| CGV | (không) | Trang có lớp chống máy đọc (TSPD) và không trả lời máy chủ Vercel (Errno 110) → nên tắt nguồn. |
