-- Mai mở nhạc và kể tin thời sự (server/mai_music.py, server/mai_news.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_music(
  key TEXT PRIMARY KEY, query TEXT DEFAULT '', items TEXT DEFAULT '[]', topic BIGINT DEFAULT 0, tried_at BIGINT DEFAULT 0, at BIGINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS x24_music_quota(
  day TEXT NOT NULL, who TEXT NOT NULL, n BIGINT DEFAULT 0, PRIMARY KEY(day, who)
);
CREATE TABLE IF NOT EXISTS x24_news(
  id BIGSERIAL PRIMARY KEY, url TEXT NOT NULL UNIQUE, src TEXT DEFAULT '', cat TEXT DEFAULT '',
  title TEXT DEFAULT '', lead TEXT DEFAULT '', say TEXT DEFAULT '', status TEXT DEFAULT 'new', pub_at BIGINT, created_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_news_s ON x24_news(status, pub_at);
ALTER TABLE x24_music ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_music FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_music_quota ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_music_quota FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_news ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_news FORCE ROW LEVEL SECURITY;
