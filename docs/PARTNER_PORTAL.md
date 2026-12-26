# Cổng đối tác

Giai đoạn 0: khung dữ liệu và module. Giai đoạn 1 (cuối tài liệu): đăng ký bằng QR, chọn gói, đơn hàng, chuyển khoản đối soát tay, hoàn tiền. Chưa có: tải nội dung quảng cáo, duyệt nội dung, lên lịch, proof-of-play (giai đoạn 2).

## Thành phần
- Lược đồ Postgres `partner` (Supabase project `MAPSFORLIFE`): `server/migrations_partner/0001_partner_schema.sql`.
- Module máy chủ `server/modules/partner.py`: chỉ đăng ký route khi có biến môi trường `DATABASE_URL_PARTNER`.
- Kiểm thử: `python3 tests/test_partner_module.py`.

## Bật trên môi trường chạy thật
1. Áp migration vào Postgres (đã áp cho `MAPSFORLIFE`).
2. Đặt `DATABASE_URL_PARTNER` (chuỗi Transaction pooler, cổng 6543) trong biến môi trường Vercel, rồi Redeploy.
3. Kiểm tra: `GET /api/public/partner/packages` trả `{"items": []}` khi chưa có gói; `GET /api/modules/partner/health` (đăng nhập S0) trả `ok: true`.

## Quy ước
- Tài khoản đối tác, thiết bị, chiến dịch gốc ở CSDL chính; schema `partner` chỉ giữ gói, đơn, thanh toán, nội dung, proof-of-play. Tham chiếu giữa hai CSDL là mềm (không có khoá ngoại chéo).
- Giá gói để trống tới khi có quyết định; gói chỉ bán khi `price_vnd` có giá và `active = true`.
- Không lưu số thẻ hay mật khẩu; cột `payments.raw` chỉ chứa bản ghi gốc từ cổng thanh toán đã lược bỏ dữ liệu thẻ.

## Ghi chú
- 2026-12-03: commit thử kiểm tra Vercel tự build sau khi nối lại Git.


## Giai đoạn 1 — đăng ký, gói, đơn hàng, chuyển khoản

### Quyết định đã chốt (2026-12-03)
- Thu tiền: chuyển khoản, admin xác nhận đã nhận tiền (đối soát tay). Chưa nối cổng online; bảng `payments` đã có sẵn chỗ cho VNPay/MoMo sau này.
- Hoàn tiền: 100% nếu chưa duyệt nội dung (đơn ở `paid`/`in_review`); đã duyệt thì không hoàn. Hoàn tiền thực tế do admin chuyển khoản ngoài hệ thống, hệ thống chỉ ghi nhận.
- Hạn duyệt nội dung: 4 giờ làm việc kể từ lúc xác nhận nhận tiền. Giờ làm việc đang giả định 08:00–17:00 thứ Hai–thứ Sáu (giờ Việt Nam, chưa tính ngày lễ), chỉnh ở `server/partner_logic.py` (`WORK_START`, `WORK_END`).
- Gói mẫu: Cơ bản / Nổi bật / Cao cấp với giá tạm, đang TẮT. Admin sửa giá rồi bật.

### Luồng
1. Đối tác quét QR → `/partner/?src=<mã kiosk>` → đăng ký (`POST /api/public/partner/register`). Tài khoản là `cms_accounts` vai trò `USER`; thông tin doanh nghiệp ở `partner.profiles`. Đăng nhập dùng `POST /api/cms/login` với `section: "user"`.
2. Chọn gói → tạo đơn nháp → gửi đơn: `draft` → `pending_payment`, nhận mã đơn (nội dung chuyển khoản) và thông tin tài khoản nhận tiền.
3. Admin đối soát sao kê, gọi xác nhận: `pending_payment` → `in_review`, ghi `paid_at` và `review_due_at`.
4. Đối tác huỷ được đơn nháp/chờ thanh toán; đơn đã trả thì gửi yêu cầu hoàn tiền, admin xử lý.

### API
Đối tác (Bearer token CMS, vai trò USER, đã có hồ sơ): `GET /api/partner/me`, `GET|POST /api/partner/orders`, `GET /api/partner/orders/<id>`, `POST …/submit`, `POST …/cancel`, `POST …/refund-request`.

Admin S0 (token trang quản trị): `GET /api/modules/partner/admin/orders?status=`, `POST …/orders/<id>/confirm-payment` (`bank_ref`, `amount_vnd`), `POST …/orders/<id>/refund` (`reason`), `GET|POST /api/modules/partner/admin/packages`, `PUT|DELETE …/packages/<code>` (xoá chỉ khi gói chưa có đơn), `GET|PUT …/settings` (`bank_name`, `account_number`, `account_holder`).

Giao diện: trang quản trị `/admin/` → Vận hành → **Cổng đối tác** (3 tab: Gói quảng cáo, Đơn hàng, Tài khoản nhận tiền). Chỉ Admin S0 thấy tab này.

Gói có các trường: tên, mô tả, đơn vị + số lượng + thời hạn, giá (đồng), thứ tự, ảnh minh hoạ (địa chỉ `https://…` hoặc `/uploads/…`), danh sách quyền lợi (tối đa 12 dòng), bật/tắt bán. Lưu ý: tệp tải lên ở Vercel nằm trong `/tmp` nên mất khi hàm khởi động lại; dùng ảnh có địa chỉ `https://` cho tới khi có kho lưu trữ đối tượng.

### Việc cần làm trước khi mở cho đối tác
1. Áp `0002_partner_portal_p1.sql` và `0003_package_content.sql` (đã áp cho `MAPSFORLIFE`).
2. Nhập thông tin tài khoản nhận tiền ở tab *Tài khoản nhận tiền* (đã nhập ngày 2026-12-03 trực tiếp vào CSDL, không lưu trong mã nguồn). Chưa nhập thì đối tác không gửi được đơn (trả 409).
3. Giá 3 gói mẫu là giá tạm (1.000.000 / 2.500.000 / 4.500.000 đồng), đã bật bán. Sửa giá và nội dung ở tab *Gói quảng cáo*.

### Kiểm thử
`python3 tests/test_partner_logic.py` (logic thuần), `python3 tests/test_partner_routes.py` (xác thực, kiểm tra đầu vào, hoàn tác tài khoản mồ côi khi Postgres lỗi). Phần SQL được thử trên Supabase trong giao dịch có hoàn tác.

## Thanh toán tự động (VNPay / MoMo / VietQR / SePay VA BIDV)

Mã nguồn: `server/partner_payments/` (không phụ thuộc Flask/DB/hosting) + `server/partner_pay_routes.py`.
Cổng chỉ xuất hiện khi đủ biến môi trường; không cấu hình thì chỉ còn chuyển khoản + admin đối soát tay (như cũ).

| Cổng | Biến môi trường | Ghi chú |
|---|---|---|
| VNPay | `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_URL` (mặc định sandbox), `VNPAY_BANK_CODE` (mặc định `VNPAYQR`) | Trang VNPay hiện QR động đúng số tiền; VNPay đối soát rồi chuyển về BIDV theo hợp đồng. Chữ ký HMAC-SHA512, v2.1.0 |
| MoMo | `MOMO_PARTNER_CODE`, `MOMO_ACCESS_KEY`, `MOMO_SECRET_KEY`, `MOMO_ENDPOINT` (mặc định sandbox) | captureWallet, HMAC-SHA256 |
| VietQR | dùng tài khoản trong Admin → Cổng đối tác → Ngân hàng (BIN suy ra từ tên, BIDV=970418; có thể thêm `bank_bin` vào `partner.settings`) | Sinh QR EMVCo + CRC16 cục bộ, không gọi mạng, không cần khoá |
| SePay VA BIDV (VA động khớp tiền) | `SEPAY_API_TOKEN` (bắt buộc), `SEPAY_ACCOUNT_NUMBER` (vd `8603081688`) hoặc `SEPAY_BANK_ACCOUNT_ID` (UUID), `SEPAY_VA_TTL_MIN` (mặc định 1440) | Mỗi đơn một tài khoản ảo đầu `V5A0008…` đúng số tiền, có hạn; chuyển sai số tiền BIDV từ chối. Bấm thanh toán lại thì dùng lại VA còn hạn; huỷ đơn thì huỷ VA. Khi bật, thay chỗ VietQR trong màn thanh toán (VietQR là dự phòng nếu SePay lỗi). Xác nhận qua webhook bên dưới (`code` = mã VA) |
| Webhook ngân hàng | `BANK_WEBHOOK_KEY`, hoặc `SEPAY_WEBHOOK_SECRET` (HMAC-SHA256 của SePay) | Để VietQR tự xác nhận: dịch vụ như SePay/Casso gọi `POST /api/public/partner/webhook/bank` với `Authorization: Apikey <khoá>`; hệ thống tách mã `X24xxxxxx` trong nội dung |
| Chung | `XANH24_PUBLIC_URL` (vd `https://xanh24.com`) | Tạo URL return/IPN công khai |

Endpoint: `GET /api/partner/payment-methods`, `POST /api/partner/orders/<id>/pay {method}` (đối tác);
`GET /api/public/partner/pay/vnpay/ipn`, `POST /api/public/partner/pay/momo/ipn`, `…/return` (cổng gọi); đăng ký các URL IPN này trong trang quản trị của VNPay/MoMo.

An toàn: chỉ IPN/webhook đã xác thực chữ ký + khớp số tiền mới chuyển đơn sang `in_review` (hạn duyệt 4 giờ làm việc);
trang return chỉ hiển thị. Idempotent nhờ `UNIQUE(provider, provider_txn_id)`. Tiền đến khi đơn đã huỷ/hoàn → không tự đổi trạng thái, ghi sự kiện “CẦN XỬ LÝ”.
Webhook trả đúng `{"success": true}` (HTTP 200) cho mọi giao dịch đã xác thực, kể cả giao dịch không liên quan, để SePay không gửi lại mãi;
chỉ lỗi CSDL mới trả 500 để SePay thử lại. Tiền vào có mã nạp Xu `XU…` được chuyển sang Túi Xu.
Nạp Xu cũng dùng số tài khoản riêng từng đơn như quảng cáo (cột `xu_topups.va`, `tui_xu._topup_va`): đơn thật 26/12/2026 chuyển thẳng vào tài khoản chính không hiện trong SePay dù webhook đã chọn "TK chính", nên QR chuyển khoản thường chỉ là dự phòng và phải xác nhận tay.

### Cài SePay (một lần)
1. my.sepay.vn → Ngân hàng: tài khoản BIDV doanh nghiệp 8603081688 đã liên kết, có mục VA theo đơn hàng (BIDV khai báo: mã dịch vụ 05K00F, đầu VA V5A0008, nền tảng SEPAY; chỉ VA động khớp tiền, không VA tĩnh).
2. API Access → tạo API Token → Vercel `SEPAY_API_TOKEN`; thêm `SEPAY_ACCOUNT_NUMBER=8603081688`.
3. Webhooks → thêm: URL `https://www.xanh24.com/api/public/partner/webhook/bank` (phải có www: xanh24.com chuyển hướng 308, SePay có thể không gửi tiếp), chọn tài khoản BIDV, xác thực API Key (→ `BANK_WEBHOOK_KEY`) hoặc HMAC-SHA256 (→ `SEPAY_WEBHOOK_SECRET`).
4. Redeploy, tạo một đơn nhỏ, chuyển thử, xem đơn tự sang “chờ duyệt”. Kiểm thử Postgres: `TEST_PARTNER_PG_URL=… python3 tests/test_sepay_va_pg.py`.

Thêm cổng mới: tạo lớp `Gateway` và thêm vào `gateways()`.
Cần làm trước khi chạy thật: có tài khoản merchant sandbox rồi thử đầu-cuối; chưa có giao diện chọn cổng trong `/partner/` (API đã sẵn).
