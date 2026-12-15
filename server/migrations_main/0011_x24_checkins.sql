-- Quét QR hai chiều với Mai trên kiosk toà nhà (server/x24_checkin.py): khách có tài khoản Xanh24 quét QR → Mai chào tên,
-- khách gửi thông tin check-in từ điện thoại. Máy chủ tự tạo khi XANH24_CHECKIN=1; file này để xem trước / chạy tay.
CREATE TABLE IF NOT EXISTS x24_checkins(
  id BIGSERIAL PRIMARY KEY,
  token TEXT NOT NULL UNIQUE,            -- mã phiên trong QR cạnh Mai (x24_guest_chats.token)
  building TEXT NOT NULL,                -- toà nhà
  screen TEXT DEFAULT '',                -- kiosk
  account_id BIGINT NOT NULL,            -- cms_accounts.id của khách đã quét
  name TEXT DEFAULT '',                  -- họ tên khách khai khi check-in
  greet TEXT DEFAULT '',                 -- tên gọi ngắn Mai chào trên màn hình ("anh Giang")
  phone TEXT DEFAULT '',                 -- chỉ BQL thấy, không hiện trên kiosk
  unit TEXT DEFAULT '',                  -- đơn vị đến gặp (trong danh bạ toà nhà)
  floor TEXT DEFAULT '',
  purpose TEXT DEFAULT '',               -- meeting | interview | delivery | visit | service | other
  people INTEGER DEFAULT 1,
  note TEXT DEFAULT '',
  code TEXT DEFAULT '',                  -- mã check-in CI-XXXX
  status TEXT NOT NULL DEFAULT 'hello',  -- hello (Mai đã chào) | checked_in
  hello_at BIGINT, checkin_at BIGINT, updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_checkins_b ON x24_checkins(building, checkin_at);
CREATE INDEX IF NOT EXISTS x24_checkins_a ON x24_checkins(account_id, hello_at);
-- Sau khi tạo bảng, chạy lại enable_rls.sql.
