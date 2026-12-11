-- Sự kiện chung xanh24.com/events (server/x24_events.py). Máy chủ tự tạo khi XANH24_EVENTS=1; file này để xem trước / chạy tay.
CREATE TABLE IF NOT EXISTS x24_events(
  id BIGSERIAL PRIMARY KEY,
  title TEXT NOT NULL,
  summary TEXT DEFAULT '',
  body TEXT DEFAULT '',
  place TEXT DEFAULT '',
  address TEXT DEFAULT '',
  lat DOUBLE PRECISION, lng DOUBLE PRECISION,
  building TEXT DEFAULT '',            -- '' = sự kiện chung (mọi kiosk); slug = sự kiện của toà nhà
  image_url TEXT DEFAULT '',
  url TEXT DEFAULT '',
  organizer TEXT DEFAULT '',
  starts_at BIGINT NOT NULL,
  ends_at BIGINT,
  checkin INTEGER DEFAULT 0,
  status TEXT DEFAULT 'published',     -- published | hidden | deleted
  created_by TEXT DEFAULT '',
  created_at BIGINT, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS x24_events_t ON x24_events(status, starts_at);
CREATE TABLE IF NOT EXISTS x24_event_checkins(
  id BIGSERIAL PRIMARY KEY,
  event_id BIGINT NOT NULL,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  company TEXT DEFAULT '',
  screen TEXT DEFAULT '',
  source TEXT DEFAULT 'web',           -- web | kiosk
  code TEXT DEFAULT '',
  created_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_event_checkins_e ON x24_event_checkins(event_id, phone);
