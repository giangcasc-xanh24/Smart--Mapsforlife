-- Xanh24 Go! Smart Building (SB): bảng cho thông báo, sự kiện, hồ sơ toà nhà sửa trên web, nhật ký cấu hình.
-- Máy chủ tự tạo các bảng này khi khởi động NẾU đặt biến môi trường XANH24_SB=1 (xem server/sb.py).
-- File này để xem trước / áp tay. KHÔNG áp lên CSDL thật khi chưa được duyệt.
-- Không sửa bảng cũ. Khi bật, máy chủ thêm các màn hình của toà nhà (VD OP-01) vào bảng devices nếu chưa có.
-- Nếu dùng XANH24_PG_SCHEMA, chạy trong schema đó (SET search_path).

CREATE TABLE IF NOT EXISTS sb_buildings(
  slug TEXT PRIMARY KEY,
  data TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  emergency TEXT DEFAULT '',
  updated_at BIGINT, updated_by TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sb_notices(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT DEFAULT '',
  level TEXT DEFAULT 'info',
  start_at BIGINT, end_at BIGINT,
  created_at BIGINT, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_notices_b ON sb_notices(building, end_at);

CREATE TABLE IF NOT EXISTS sb_events(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL DEFAULT '*',
  title TEXT NOT NULL,
  place TEXT DEFAULT '',
  summary TEXT DEFAULT '',
  url TEXT DEFAULT '',
  image_url TEXT DEFAULT '',
  starts_at BIGINT NOT NULL, ends_at BIGINT,
  active INTEGER DEFAULT 1,
  created_at BIGINT, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_events_b ON sb_events(building, starts_at);

CREATE TABLE IF NOT EXISTS sb_config_log(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  actor TEXT DEFAULT '',
  role TEXT DEFAULT '',
  change TEXT DEFAULT '{}',
  version INTEGER,
  at BIGINT NOT NULL
);

-- Luồng giao hàng (Pilot V2): shipper để hàng ở sảnh, kiosk báo người nhận. Lưu tối thiểu, máy chủ tự xoá bản ghi quá 30 ngày.
CREATE TABLE IF NOT EXISTS sb_visits(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'delivery',
  code TEXT NOT NULL,
  token TEXT NOT NULL,
  screen TEXT DEFAULT '',
  receiver TEXT NOT NULL,
  receiver_floor TEXT DEFAULT '',
  shipper_name TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  order_code TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'waiting',
  note TEXT DEFAULT '',
  created_at BIGINT NOT NULL, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_visits_b ON sb_visits(building, created_at);
