-- Mục Khách xanh24.com/guest: khách quét QR cạnh Mai trên kiosk để trò chuyện tiếp trên điện thoại (server/x24_guest.py).
-- Máy chủ tự tạo khi XANH24_GUEST=1; file này để xem trước / chạy tay.
CREATE TABLE IF NOT EXISTS x24_guest_chats(
  id BIGSERIAL PRIMARY KEY,
  token TEXT NOT NULL UNIQUE,            -- mã ngẫu nhiên trong QR (xanh24.com/guest/<token>)
  building TEXT NOT NULL,                -- toà nhà (dữ liệu Mai dùng để trả lời)
  screen TEXT DEFAULT '',                -- kiosk tạo phiên
  lang TEXT DEFAULT 'vi',
  msgs TEXT DEFAULT '[]',                -- JSON [{q, a, units, t, src: kiosk|web}], tối đa 80 câu
  account_id BIGINT,                     -- cms_accounts.id khi khách đăng nhập (giữ mãi); rỗng = mở được 7 ngày
  source TEXT DEFAULT 'kiosk',           -- kiosk | web
  kiosk_open INTEGER DEFAULT 1,          -- kiosk còn ghi tiếp (0 khi khách rời kiosk)
  created_at BIGINT, updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_guest_chats_a ON x24_guest_chats(account_id, updated_at);
