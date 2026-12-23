-- Xưởng phim AI (server/film_studio.py). Ứng dụng tự tạo các bảng này khi XANH24_STUDIO=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS film_series(
  id BIGSERIAL PRIMARY KEY,
  title TEXT NOT NULL,
  premise TEXT DEFAULT '',
  arc TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'active',
  created_at BIGINT, updated_at BIGINT
);
CREATE TABLE IF NOT EXISTS film_scripts(
  id BIGSERIAL PRIMARY KEY,
  day TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL DEFAULT 'x24',
  format TEXT NOT NULL DEFAULT 'short',
  series_id BIGINT, ep_no BIGINT DEFAULT 0,
  title TEXT NOT NULL,
  logline TEXT DEFAULT '',
  hook TEXT DEFAULT '',
  feature TEXT DEFAULT '',
  body TEXT DEFAULT '{}',
  score BIGINT DEFAULT 0,
  notes TEXT DEFAULT '',
  flags TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'idea',
  feedback TEXT DEFAULT '',
  tries BIGINT DEFAULT 0,
  claimed_at BIGINT DEFAULT 0,
  error TEXT DEFAULT '',
  created_at BIGINT, updated_at BIGINT, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_scripts_s ON film_scripts(status, day);
CREATE TABLE IF NOT EXISTS film_videos(
  id BIGSERIAL PRIMARY KEY,
  script_id BIGINT, series_id BIGINT, ep_no BIGINT DEFAULT 0,
  channel TEXT NOT NULL DEFAULT 'x24',
  title TEXT NOT NULL,
  descr TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',
  files TEXT DEFAULT '{}',
  dur DOUBLE PRECISION DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'review',
  feedback TEXT DEFAULT '',
  kiosk TEXT NOT NULL DEFAULT 'auto',
  yt_id TEXT DEFAULT '', yt_at BIGINT DEFAULT 0, yt_state TEXT DEFAULT '', yt_error TEXT DEFAULT '',
  tiktok_url TEXT DEFAULT '',
  views BIGINT DEFAULT 0, yt_views BIGINT DEFAULT 0, yt_likes BIGINT DEFAULT 0,
  published_at BIGINT DEFAULT 0, created_at BIGINT, updated_at BIGINT, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_videos_s ON film_videos(status, published_at);
CREATE TABLE IF NOT EXISTS film_lessons(
  id BIGSERIAL PRIMARY KEY,
  day TEXT DEFAULT '',
  text TEXT NOT NULL,
  why TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'proposed',
  created_at BIGINT, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS film_meta(k TEXT PRIMARY KEY, v TEXT DEFAULT '', at BIGINT DEFAULT 0);
-- Sau khi tạo bảng, chạy lại enable_rls.sql.
