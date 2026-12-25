-- Mai gợi ý phim mỗi ngày (server/mai_films.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_movies(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, series TEXT DEFAULT '', ch TEXT DEFAULT '', secs BIGINT DEFAULT 0, views BIGINT DEFAULT 0,
  pub BIGINT DEFAULT 0, genres TEXT DEFAULT '', ai BIGINT DEFAULT 0, at BIGINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS x24_movie_taste(
  account_id BIGINT NOT NULL, genre TEXT NOT NULL, pts BIGINT DEFAULT 0, at BIGINT DEFAULT 0, PRIMARY KEY(account_id, genre)
);
ALTER TABLE x24_movies ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_movies FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_movie_taste ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_movie_taste FORCE ROW LEVEL SECURITY;
