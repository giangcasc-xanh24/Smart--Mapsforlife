-- Túi Xu Go!: Xu Go! tặng (quà chào mừng khi đăng ký, chỉ dùng mời Mai). Máy chủ tự thêm cột khi khởi động với XANH24_XU=1;
-- file này để xem trước / chạy tay. Không tạo bảng mới nên không cần chạy lại enable_rls.sql.
ALTER TABLE xu_wallets ADD COLUMN IF NOT EXISTS xu_qua BIGINT NOT NULL DEFAULT 0 CHECK (xu_qua >= 0);
