-- Địa chỉ nhà của người dùng (server/mai_home.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_homes(
  uid BIGINT PRIMARY KEY, address TEXT DEFAULT '', lat DOUBLE PRECISION, lng DOUBLE PRECISION, exact INTEGER DEFAULT 0, updated_at BIGINT
);
ALTER TABLE x24_homes ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_homes FORCE ROW LEVEL SECURITY;
