-- Xác thực chân dung (server/x24_kyc.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động có XANH24_KYC_KEY; tệp để đọc / chạy tay. front, side: ảnh đã mã hoá AES-GCM.
CREATE TABLE IF NOT EXISTS x24_kyc(
  account_id BIGINT PRIMARY KEY, status TEXT NOT NULL, front TEXT DEFAULT '', side TEXT DEFAULT '', turn TEXT DEFAULT '', reason TEXT DEFAULT '',
  consent_at BIGINT DEFAULT 0, at BIGINT DEFAULT 0, tries BIGINT DEFAULT 0, day BIGINT DEFAULT 0, reviewed_at BIGINT DEFAULT 0, reviewer TEXT DEFAULT ''
);
ALTER TABLE x24_kyc ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_kyc FORCE ROW LEVEL SECURITY;
