# Xanh24 Go! — cài đặt email

Email dùng cho: quên và đặt lại mật khẩu, thông báo chiến dịch (được duyệt, bị từ chối, lên sóng, sắp kết thúc), báo cáo tuần.
Thư được xếp hàng trong bảng `partner.mail_queue` cùng giao dịch với thay đổi gây ra nó, nên không mất thư khi SMTP lỗi; thư lỗi được thử lại tối đa 5 lần.

## 1. Tạo mật khẩu ứng dụng Gmail
1. Dùng một tài khoản Gmail riêng cho hệ thống (ví dụ `go.xanh24@gmail.com`).
2. Bật Xác minh 2 bước: Tài khoản Google → Bảo mật → Xác minh 2 bước.
3. Vào https://myaccount.google.com/apppasswords, tạo mật khẩu ứng dụng tên "Xanh24 Go", copy chuỗi 16 ký tự (bỏ dấu cách).
4. Gmail miễn phí gửi tối đa khoảng 500 thư mỗi ngày. Nếu vượt, chuyển sang dịch vụ SMTP khác (Brevo, Amazon SES, Mailgun) chỉ bằng cách đổi 4 biến dưới đây.

## 2. Biến môi trường (Vercel → Project → Settings → Environment Variables, hoặc `.env` của máy chủ)
| Biến | Giá trị |
|---|---|
| `GO_SMTP_HOST` | `smtp.gmail.com` |
| `GO_SMTP_PORT` | `587` (hoặc `465`) |
| `GO_SMTP_USER` | địa chỉ Gmail |
| `GO_SMTP_PASSWORD` | mật khẩu ứng dụng 16 ký tự |
| `GO_SMTP_FROM` | `Xanh24 Go! <go.xanh24@gmail.com>` |
| `XANH24_PUBLIC_URL` | `https://www.xanh24.com` (không có dấu `/` cuối; dùng cho link trong thư) |
| `GO_CRON_TOKEN` | chuỗi ngẫu nhiên dài, ví dụ `openssl rand -hex 32` |

Nếu đã đặt `CMS_SMTP_*` cho email CMS thì có thể bỏ trống `GO_SMTP_*`, hệ thống dùng chung.
Muốn thử mà không gửi thật: đặt `GO_MAIL_MODE=outbox`, thư được ghi thành tệp `.eml` trong `$XANH24_DATA_DIR/go-mail-outbox`.

## 3. Áp migration
Chạy `server/migrations_partner/0007_go_email.sql` trên Supabase (SQL Editor). Cần đã có 0001–0006. Chạy lặp lại an toàn.

## 4. Lịch chạy định kỳ
Hai đường dẫn dưới đây cần được gọi đều đặn, kèm header `Authorization: Bearer <GO_CRON_TOKEN>`:
- `POST /api/public/go/cron/tick` mỗi 15 phút: cập nhật trạng thái lên sóng/kết thúc, gửi thư "lên sóng" và "sắp kết thúc", gửi thư còn trong hàng đợi.
- `POST /api/public/go/cron/weekly` mỗi sáng thứ Hai 8:00 giờ Hà Nội (`0 1 * * 1` giờ UTC): gửi báo cáo tuần cho khách đã bật.

Cách gọi, chọn một (không phụ thuộc nơi lưu trữ):
- cron-job.org (miễn phí): tạo hai job, thêm header Authorization.
- GitHub Actions `schedule`: một bước `curl -fsS -X POST -H "Authorization: Bearer $GO_CRON_TOKEN" https://www.xanh24.com/api/public/go/cron/tick`.
- Vercel Cron: gói Pro mới chạy được 15 phút một lần (Hobby chỉ mỗi ngày). Vercel gửi sẵn `Authorization: Bearer $CRON_SECRET`, nên đặt `CRON_SECRET` bằng giá trị `GO_CRON_TOKEN`; hệ thống chấp nhận cả hai tên biến.
- Máy chủ riêng: `crontab -e` với `*/15 * * * * curl -fsS -X POST -H "Authorization: Bearer …" http://localhost:8024/api/public/go/cron/tick`.

## 5. Kiểm tra
1. Ở màn Đăng nhập chọn "Quên mật khẩu?", nhập tên đăng nhập, kiểm tra hộp thư (cả thư rác), bấm link, đặt mật khẩu mới.
2. Cài đặt → bật "Gửi báo cáo lượt phát mỗi tuần", gọi tay `weekly` bằng curl, xem thư đến.
3. Admin duyệt một chiến dịch, thư "đã được duyệt" đến trong vài giây.
4. Xem hàng đợi: `select kind,status,tries,last_error from partner.mail_queue order by id desc limit 20;`

## Giới hạn và bảo mật
- Link đặt lại hết hạn sau 30 phút, dùng một lần, chỉ lưu mã băm; tối đa 3 yêu cầu mỗi giờ cho một tài khoản; phản hồi luôn giống nhau dù tài khoản có tồn tại hay không.
- Thư từ chối chiến dịch luôn được gửi (kèm lý do và việc hoàn tiền); các thư khác theo tuỳ chọn của khách.
- Chưa có Zalo: cần Zalo OA/ZNS và mẫu tin được duyệt trước.
