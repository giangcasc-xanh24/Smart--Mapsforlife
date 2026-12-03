# Migration cổng đối tác (Postgres / Supabase `MAPSFORLIFE`)

- Chạy các tệp `*.sql` theo thứ tự số. Mỗi tệp chạy lặp lại an toàn và tự ghi vào `partner.schema_migrations`.
- Biến môi trường cho backend: `DATABASE_URL_PARTNER` (chuỗi kết nối Postgres, dùng vai trò `postgres`/có BYPASSRLS).
  Không đặt tên kết thúc bằng `_URL` để `server/db.py` không nhận nhầm làm CSDL chính.
- Không đặt biến này thì module `server/modules/partner.py` không đăng ký route; ứng dụng chạy như cũ.
- Bảng nằm ở schema `partner`, bật + ép RLS, không có policy: chỉ backend truy cập được.
- Giá gói để trống cho tới khi có quyết định; gói chỉ bán được khi `price_vnd` có giá và `active = true`.
