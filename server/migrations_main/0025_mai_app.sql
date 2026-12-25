-- App "Mai cho ông bà" (server/mai_app.py): máy đã gắn. Ứng dụng tự tạo bảng và tự bật RLS khi khởi động (XANH24_MAI_APP=1); tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_mai_devices(
  id BIGSERIAL PRIMARY KEY,
  hash TEXT NOT NULL UNIQUE, link TEXT NOT NULL, code TEXT NOT NULL,
  status TEXT DEFAULT 'waiting', kind TEXT DEFAULT 'phone', model TEXT DEFAULT '', ver TEXT DEFAULT '',
  uid BIGINT DEFAULT 0, by_uid BIGINT DEFAULT 0, care_id BIGINT DEFAULT 0,
  created_at BIGINT, expires_at BIGINT, last_seen BIGINT
);
CREATE INDEX IF NOT EXISTS x24_mai_devices_u ON x24_mai_devices(uid, status);
CREATE INDEX IF NOT EXISTS x24_mai_devices_l ON x24_mai_devices(link);
ALTER TABLE x24_mai_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_mai_devices FORCE ROW LEVEL SECURITY;
