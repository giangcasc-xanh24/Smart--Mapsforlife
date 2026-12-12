-- Lịch chiếu phim rạp Hà Nội (server/x24_cinema.py).
-- Máy chủ tự tạo khi XANH24_EVENTS=1, XANH24_EVENTS_AUTO=1 và XANH24_CINEMA=1; file này để xem trước / chạy tay.
-- Nguồn (6 hệ thống rạp) nằm chung bảng x24_event_sources với kind = 'cinema', cấu hình JSON ở cột link_re.
CREATE TABLE IF NOT EXISTS x24_films(              -- thẻ phim, gộp giữa các chuỗi rạp theo tên chuẩn hoá
  id BIGSERIAL PRIMARY KEY,
  nkey TEXT NOT NULL UNIQUE,                       -- tên chuẩn hoá (bỏ dấu, độ tuổi, 2D/phụ đề)
  title TEXT NOT NULL,
  poster TEXT DEFAULT '',
  minutes INTEGER,
  age TEXT DEFAULT '',                             -- P | K | T13 | T16 | T18
  genre TEXT DEFAULT '',
  summary TEXT DEFAULT '',
  created_at BIGINT, updated_at BIGINT
);
CREATE TABLE IF NOT EXISTS x24_cinemas(            -- rạp (toạ độ để tìm rạp gần toà nhà / gần khách)
  id BIGSERIAL PRIMARY KEY,
  nkey TEXT NOT NULL UNIQUE,
  chain TEXT DEFAULT '',
  name TEXT NOT NULL,
  address TEXT DEFAULT '',
  area TEXT DEFAULT '',
  lat DOUBLE PRECISION, lng DOUBLE PRECISION,
  url TEXT DEFAULT '',
  created_at BIGINT, updated_at BIGINT
);
CREATE TABLE IF NOT EXISTS x24_showtimes(          -- suất chiếu; suất đã chiếu xong tự xoá
  id BIGSERIAL PRIMARY KEY,
  film_id BIGINT NOT NULL,
  cinema_id BIGINT NOT NULL,
  starts_at BIGINT NOT NULL,
  fmt TEXT DEFAULT '',                             -- 2D Phụ đề, 3D, IMAX...
  book_url TEXT DEFAULT '',
  source_id BIGINT,
  seen_at BIGINT,
  UNIQUE(film_id, cinema_id, starts_at, fmt)
);
CREATE INDEX IF NOT EXISTS x24_showtimes_t ON x24_showtimes(starts_at);
CREATE INDEX IF NOT EXISTS x24_showtimes_f ON x24_showtimes(film_id, starts_at);
