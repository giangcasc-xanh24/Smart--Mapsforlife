-- Trung tâm điều hành toà nhà (server/console.py). Máy chủ tự tạo khi XANH24_CONSOLE=1; file này để xem trước / chạy tay.
CREATE TABLE IF NOT EXISTS cs_users(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  role TEXT NOT NULL,
  unit TEXT DEFAULT '',
  name TEXT NOT NULL,
  email TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  password_hash TEXT NOT NULL,
  must_change BIGINT DEFAULT 1,
  active BIGINT DEFAULT 1,
  last_login BIGINT,
  created_at BIGINT, created_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS cs_users_b ON cs_users(building, role);
CREATE TABLE IF NOT EXISTS cs_visits(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  code TEXT NOT NULL,
  nonce TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'desk',
  ref TEXT DEFAULT '',
  name TEXT NOT NULL,
  phone TEXT DEFAULT '',
  unit TEXT NOT NULL,
  floor TEXT DEFAULT '',
  purpose TEXT DEFAULT 'other',
  people BIGINT DEFAULT 1,
  note TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'issued',
  reason TEXT DEFAULT '',
  valid_from BIGINT NOT NULL,
  expires_at BIGINT NOT NULL,
  in_at BIGINT, out_at BIGINT,
  in_gate TEXT DEFAULT '', out_gate TEXT DEFAULT '',
  auto_closed BIGINT DEFAULT 0,
  decided_by TEXT DEFAULT '', decided_at BIGINT,
  created_at BIGINT NOT NULL, created_by TEXT DEFAULT '', updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS cs_visits_b ON cs_visits(building, valid_from);
CREATE INDEX IF NOT EXISTS cs_visits_s ON cs_visits(building, status);
CREATE TABLE IF NOT EXISTS cs_events(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  type TEXT NOT NULL,
  level TEXT DEFAULT 'info',
  title TEXT NOT NULL,
  detail TEXT DEFAULT '',
  ref BIGINT,
  actor TEXT DEFAULT '',
  status TEXT DEFAULT '',
  uid TEXT,
  at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS cs_events_b ON cs_events(building, at);
CREATE UNIQUE INDEX IF NOT EXISTS cs_events_uid ON cs_events(uid);
CREATE TABLE IF NOT EXISTS cs_gates(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  name TEXT NOT NULL,
  direction TEXT NOT NULL DEFAULT 'both',
  key_hash TEXT NOT NULL,
  active BIGINT DEFAULT 1,
  last_seen BIGINT,
  created_at BIGINT, created_by TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS cs_gates_k ON cs_gates(key_hash);
CREATE TABLE IF NOT EXISTS cs_handover(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  shift TEXT DEFAULT '',
  body TEXT NOT NULL,
  author TEXT DEFAULT '',
  at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS cs_handover_b ON cs_handover(building, at);
CREATE TABLE IF NOT EXISTS cs_ad_reviews(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  campaign_id BIGINT NOT NULL,
  decision TEXT NOT NULL,
  note TEXT DEFAULT '',
  author TEXT DEFAULT '',
  at BIGINT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS cs_ad_reviews_u ON cs_ad_reviews(building, campaign_id);
-- Sau khi tạo bảng, chạy lại enable_rls.sql.
