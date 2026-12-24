-- Thích và bình luận trên xanh24.com/films (server/film_social.py). Ứng dụng tự tạo bảng và tự bật RLS khi XANH24_STUDIO=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS film_likes(
  video_id BIGINT NOT NULL,
  who TEXT NOT NULL,
  at BIGINT DEFAULT 0,
  PRIMARY KEY(video_id, who)
);
CREATE TABLE IF NOT EXISTS film_site_comments(
  id BIGSERIAL PRIMARY KEY,
  video_id BIGINT NOT NULL,
  who TEXT NOT NULL,
  name TEXT DEFAULT '',
  text TEXT DEFAULT '',
  kind TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'new',
  reply TEXT DEFAULT '', replied_at BIGINT DEFAULT 0,
  idea TEXT DEFAULT '',
  note TEXT DEFAULT '',
  tries INTEGER DEFAULT 0,
  yt_state TEXT DEFAULT '', yt_thread TEXT DEFAULT '', yt_reply TEXT DEFAULT '', yt_at BIGINT DEFAULT 0, yt_tries INTEGER DEFAULT 0,
  created_at BIGINT, updated_at BIGINT, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_site_comments_v ON film_site_comments(video_id, status);
CREATE INDEX IF NOT EXISTS film_site_comments_s ON film_site_comments(status, created_at);
ALTER TABLE film_likes ENABLE ROW LEVEL SECURITY;
ALTER TABLE film_likes FORCE ROW LEVEL SECURITY;
ALTER TABLE film_site_comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE film_site_comments FORCE ROW LEVEL SECURITY;
