-- Bình luận YouTube và trả lời của Mai (server/film_comments.py). Ứng dụng tự tạo bảng và tự bật RLS khi XANH24_STUDIO=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS film_comments(
  id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  yt_id TEXT DEFAULT '',
  author TEXT DEFAULT '', author_id TEXT DEFAULT '',
  text TEXT DEFAULT '',
  prev TEXT DEFAULT '',
  likes INTEGER DEFAULT 0,
  at BIGINT DEFAULT 0,
  kind TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'new',
  reply TEXT DEFAULT '', reply_id TEXT DEFAULT '', replied_at BIGINT DEFAULT 0,
  idea TEXT DEFAULT '',
  note TEXT DEFAULT '',
  tries INTEGER DEFAULT 0,
  created_at BIGINT, updated_at BIGINT, decided_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS film_comments_s ON film_comments(status, at);
ALTER TABLE film_comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE film_comments FORCE ROW LEVEL SECURITY;
