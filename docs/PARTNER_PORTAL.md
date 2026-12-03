# Cổng đối tác — giai đoạn 0 (khung kỹ thuật)

Trạng thái: khung dữ liệu và module; chưa có giao diện đối tác, chưa có thanh toán.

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
