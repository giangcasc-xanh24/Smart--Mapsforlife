# CSDL chính trên Postgres (Supabase)

Biến môi trường (Vercel):

| Biến | Giá trị |
|---|---|
| `DATABASE_URL` | Chuỗi **Session pooler** (cổng **5432**) của Supabase. Không dùng cổng 6543 cho CSDL chính. |
| `XANH24_PG_SCHEMA` | `app` (Production) · `app_preview` (Preview) |
| `XANH24_ADMIN_PASSWORD` | Mật khẩu admin S0 ban đầu. **Bắt buộc đặt trước lần khởi động đầu tiên** của schema trống: nếu không, mật khẩu sinh ngẫu nhiên chỉ nằm trong tệp tạm của máy chủ Vercel và không đọc lại được. |

Vì sao Session pooler: lúc khởi động ứng dụng dùng `pg_advisory_lock` và `SET search_path`, cả hai gắn với một phiên.
Transaction pooler (6543) có thể trả kết nối khác giữa hai câu lệnh nên làm khoá "kẹt" hoặc mất `search_path`.
Module `partner` vẫn dùng `DATABASE_URL_PARTNER` (cổng 6543) với tên bảng có tiền tố `partner.` nên không bị ảnh hưởng.

Thứ tự: `0001_app_schemas.sql` (một lần) → đặt biến → triển khai (ứng dụng tự tạo bảng + dữ liệu mẫu nếu trống)
→ `enable_rls.sql` (bật RLS; chạy lại khi có bảng mới).
