-- Nhờ người thân, bạn bè trả hộ (server/pay_ask.py). Ứng dụng tự tạo bảng và tự bật RLS khi XANH24_CARE=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_room_pays(
  msg_id BIGINT PRIMARY KEY, room_id BIGINT NOT NULL, owner BIGINT NOT NULL,
  kind TEXT NOT NULL, ref TEXT NOT NULL, code TEXT DEFAULT '', amount BIGINT DEFAULT 0,
  status TEXT DEFAULT 'pending', created_at BIGINT, updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_room_pays_r ON x24_room_pays(room_id);
ALTER TABLE x24_room_pays ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_room_pays FORCE ROW LEVEL SECURITY;
