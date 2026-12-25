-- Thông báo đẩy cho mục Người thân & bạn bè (server/x24_push.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động (XANH24_CARE=1); tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_push(
  k TEXT PRIMARY KEY, uid BIGINT NOT NULL,
  endpoint TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
  ua TEXT DEFAULT '', fails BIGINT DEFAULT 0, created_at BIGINT, sent_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_push_u ON x24_push(uid);
ALTER TABLE x24_push ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_push FORCE ROW LEVEL SECURITY;
