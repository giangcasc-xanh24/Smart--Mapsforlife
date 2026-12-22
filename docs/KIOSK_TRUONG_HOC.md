# Kiosk trường học (Đại học Đông Đô là trường đầu tiên)

Kiosk ở trường dùng chung ứng dụng Xanh24 Go! SB và chung máy chủ với kiosk toà nhà. Phần riêng của trường nằm trong các tệp dưới đây,
nên sửa kiosk trường không đụng tới Ocean Park.

| Việc cần sửa | Tệp |
|---|---|
| Thông tin trường, phòng, liên hệ, nút, link sau mã QR | `server/sb_data/buildings/dong-do.json` |
| Câu Mai trả lời về trường | `server/sb_data/knowledge/dong-do.json` |
| Giao diện màn hình | `web/sb/skins/campus/skin.css`, `skin.js` |
| Link ngắn `/c/<trường>/<việc>`, quán quanh trường, quy tắc của Mai | `server/sb_campus.py` |
| Bài kiểm tra | `python tests/test_sb_campus.py` |

## Nguyên tắc
- Không nối cơ sở dữ liệu của trường. Hỏi điểm, lịch học, học phí thì Mai nói không xem được và chỉ về nhà trường.
- Màn hình không hỏi họ tên, số điện thoại, mã sinh viên. Việc cần tài khoản làm trên điện thoại qua mã QR.
- Mã QR đi qua link ngắn `/c/...`, đổi đích trong JSON là đủ. Mỗi lượt mở có `utm_campaign=<trường>`, `utm_content=<việc>` để đếm.
- Quảng cáo chạy như kiosk toà nhà: 60% lượt màn chờ, xen kẽ với tin của trường; đối tác tự đặt được màn này. Giang quyết định 22/12/2026 bỏ các giới hạn của kiosk cũ (tối đa 25% thời lượng, trường duyệt trước). Muốn khoá lại: thêm `"partner_ads": false`, giảm `ads.idle_ads_percent`.
- Mục `verify` trong JSON là các thông tin còn phải xác nhận với trường, không đưa ra màn hình.

## Lắp màn DDU-01
1. Vào `/admin`, mục Đội màn hình, tạo màn mã `DDU-01`.
2. Tải thẻ "LCD Kiosk · Đại học Đông Đô" ở `xanh24.com/download` (là app Xanh24 Go! SB bản mới nhất, mỗi toà nhà có hồ sơ tự có một thẻ riêng, xem `download_sites` trong `server/device_v1.py`), ghép máy với mã `DDU-01`.
3. Máy đang chạy bản cũ (`vn.xanh24.kiosk.dongdo`) có thể còn đăng ký lưu trong máy: xuất ra trước khi gỡ, vì gỡ ứng dụng là mất.

4. Tệp tải về nằm ở thông báo "đã tải xong" hoặc thư mục Download của máy. Android không cho trang web tự cài, phải chạm vào tệp và cho phép "nguồn không xác định" một lần. Trang tải hiện sẵn 3 bước này sau khi bấm "Tải và cài". Kiosk báo "Tải xuống không thành công" thì tải trên máy tính, chép qua USB rồi mở tệp trên kiosk.

Màn `DDU-02` (kiosk thứ hai) làm y như trên, ghép với mã `DDU-02`. Máy đặt ở tầng 2, toà nhà Roman Plaza (Giang xác nhận 22/12/2026).

Cả hai màn nằm ở Roman Plaza, DDU-01 tầng 1, DDU-02 tầng 2 (Giang xác nhận 22/12/2026), không phải 60B Nguyễn Huy Tưởng như hồ sơ kiosk cũ. Mục Tìm phòng tắt cho tới khi có danh sách phòng ở Roman Plaza: điền `floors` rồi bỏ dòng `wayfinding` trong `features`. Chưa khai `exit`, màn khẩn cấp hiện "Đi theo biển EXIT gần nhất".

### Khoá máy (Device Owner)
1. Xuất đăng ký còn trong app cũ rồi gỡ app cũ. App cũ đang giữ Device Owner thì vào menu quản trị của nó, chọn "Gỡ quyền Device Owner" trước.
2. Cài đặt Android > Tài khoản: xoá hết tài khoản. Bật Tuỳ chọn nhà phát triển > Gỡ lỗi qua Wi-Fi (hoặc USB).
3. Trên máy tính (`adb pair`, `adb connect` nếu dùng Wi-Fi): `adb shell dpm set-device-owner com.xanh24.go.sb/com.xanh24.go.kiosk.AdminReceiver`
4. Tắt gỡ lỗi, khởi động lại. Đội màn hình phải ghi "Device Owner · khoá màn".

Menu kỹ thuật: chạm 5 lần trong 3 giây vào góc trên bên phải khi màn ngang, góc trên bên trái khi màn dọc.

## Thêm một trường khác
Chép hai tệp JSON sang tên mới, đổi `slug`, `screens`, `screen_prefix`, toạ độ và nội dung. Giữ `"kind": "campus"`, `"skin": "campus"`.

## Tin và sự kiện của trường trên màn chờ

`server/campus_news.py` tự đọc trang web chính thức của trường, lấy tin và sự kiện mới, chiếu xen kẽ trên màn chờ (cứ một tin một slide khác) và trong mục "Tin của trường".

- Lịch: Vercel Schedule `campus-news`, 2 giờ một lần cả ngày lẫn đêm, phút thứ 10 (giờ Việt Nam). Mỗi lượt lấy tối đa 6 bài mới, nghỉ 10 giây giữa hai lần tải theo `Crawl-delay` trong robots.txt của trang trường.
- Quản trị: `/admin` > Đội màn hình > nút "Tin của trường" ở dòng DDU-01, hoặc `/sb/admin?b=dong-do`, thẻ "Tin của trường trên màn chờ": quét ngay, ẩn hoặc hiện từng tin. Tin đã ẩn không tự hiện lại.
- Biên tập: AI viết tiêu đề và tóm tắt ngắn từ bài gốc. Con số hay ngày không có trong bài thì bỏ bản AI, dùng lời của trang trường. Không có AI vẫn chạy.
- Không chiếu: luận án, mời thầu, tin buồn, danh sách, nội dung có thông tin cá nhân. Tin quá 45 ngày tự rút; sự kiện sắp tới đứng đầu cho tới hết ngày diễn ra.
- Đọc tin: chạm một tin trên kiosk mở ảnh và toàn bài. Chân bài có mã `/c/<slug>/theo-doi`: đăng ký hoặc đăng nhập xong tới `/truong/<slug>` (tin của trường trên điện thoại).
- Toàn văn và ảnh trong bài ở khoá `campus_news_body:<slug>:<mã bài>`, tải bù dần qua các lượt quét.
- Lưu ở bảng `settings`, khoá `campus_news:<slug>`. Không cần migration, không cần biến môi trường mới.
- Mã QR là link ngắn `/c/<slug>/tin-<mã bài>`, mở bài gốc trên trang của trường.
- Thêm trường khác: khai `campus.news` trong hồ sơ (xem đầu tệp `server/campus_news.py`).

Kiểm tra: `python tests/test_campus_news.py`.

## Màn ngang

Giao diện có hai bố cục, dọc và ngang, cho cả trường học (`body.land` trong skin campus) và toà nhà như Ocean Park (`body.std` trong `web/sb/kiosk.html`). Quảng cáo dọc trên màn ngang được chiếu trọn khung, không cắt. Đổi ở `/admin` → Đội màn hình → chọn màn → "Chiều màn hình". Màn đang bật đổi theo sau khoảng 1 phút, không cần cài lại ứng dụng. Để "Theo hồ sơ" thì dùng `orientation` trong hồ sơ trường (mặc định dọc). Lựa chọn lưu ở `devices.config.orient` và dùng được cho mọi kiosk SB.

Xem thử trên máy tính: `/sb/kiosk/?b=dong-do&device=DDU-01&o=landscape`.
