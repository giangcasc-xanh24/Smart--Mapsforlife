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
- `partner_ads: false`: đối tác chưa tự đặt quảng cáo lên màn của trường. Chỉ đổi thành `true` khi nhà trường đồng ý.
- Mục `verify` trong JSON là các thông tin còn phải xác nhận với trường, không đưa ra màn hình.

## Lắp màn DDU-01
1. Vào `/admin`, mục Đội màn hình, tạo màn mã `DDU-01`.
2. Tải thẻ "LCD Kiosk · Đại học Đông Đô" ở `xanh24.com/download` (là app Xanh24 Go! SB bản mới nhất, khai ở `SITE_DOWNLOADS` trong `server/device_v1.py`), ghép máy với mã `DDU-01`.
3. Máy đang chạy bản cũ (`vn.xanh24.kiosk.dongdo`) có thể còn đăng ký lưu trong máy: xuất ra trước khi gỡ, vì gỡ ứng dụng là mất.

## Thêm một trường khác
Chép hai tệp JSON sang tên mới, đổi `slug`, `screens`, `screen_prefix`, toạ độ và nội dung. Giữ `"kind": "campus"`, `"skin": "campus"`.
