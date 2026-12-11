-- Thu thập + AI biên tập sự kiện Hà Nội, lưu / thích / gợi ý (server/x24_events_auto.py).
-- Máy chủ tự tạo khi XANH24_EVENTS=1 và XANH24_EVENTS_AUTO=1; file này để xem trước / chạy tay.
CREATE TABLE IF NOT EXISTS x24_event_sources(       -- nguồn thu thập (trang bán vé, trang văn hoá, cổng Sở...)
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,                               -- hiện ở khung "Nguồn tổng hợp"
  kind TEXT DEFAULT 'html',                         -- html | rss
  list_url TEXT NOT NULL,                           -- trang danh sách sự kiện / RSS
  link_re TEXT DEFAULT '',                          -- mẫu link bài (regex), rỗng = đoán tự động
  enabled INTEGER DEFAULT 1,
  interval_min INTEGER DEFAULT 300,                 -- quét lại sau bao nhiêu phút
  last_run BIGINT, last_ok BIGINT,
  last_error TEXT DEFAULT '',
  n_found INTEGER DEFAULT 0, n_posted INTEGER DEFAULT 0,
  created_at BIGINT
);
CREATE TABLE IF NOT EXISTS x24_event_raw(           -- bài thô đã tải (lọc trùng theo link)
  id BIGSERIAL PRIMARY KEY,
  source_id BIGINT,
  url TEXT NOT NULL,
  fp TEXT NOT NULL UNIQUE,                          -- sha1 của link đã chuẩn hoá
  raw TEXT DEFAULT '',                              -- JSON: tiêu đề, meta, schema.org Event, ảnh, chữ
  status TEXT DEFAULT 'new',                        -- new | done | skip | dup | error
  note TEXT DEFAULT '',
  event_id BIGINT,
  tries INTEGER DEFAULT 0,
  created_at BIGINT, done_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_event_raw_s ON x24_event_raw(status, id);
CREATE TABLE IF NOT EXISTS x24_event_meta(          -- thông tin thêm của sự kiện thu thập tự động
  event_id BIGINT PRIMARY KEY,                      -- = x24_events.id
  source_id BIGINT,
  source_name TEXT DEFAULT '',
  source_url TEXT DEFAULT '',                       -- bài gốc / trang bán vé (rel="nofollow noopener")
  category TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',                           -- JSON
  area TEXT DEFAULT '',                             -- quận / huyện (để lọc + gợi ý)
  price_text TEXT DEFAULT '',
  price_min INTEGER,
  is_free INTEGER DEFAULT 0,
  dedup TEXT DEFAULT '',                            -- tiêu đề chuẩn hoá | ngày: gộp cùng sự kiện từ nhiều trang
  ai_note TEXT DEFAULT '',
  created_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_event_meta_d ON x24_event_meta(dedup);
CREATE TABLE IF NOT EXISTS x24_event_acts(          -- lưu / thích / xem của người xem
  id BIGSERIAL PRIMARY KEY,
  who TEXT NOT NULL,                                -- u:<cms_accounts.id> hoặc a_<mã ẩn danh trên máy>
  event_id BIGINT NOT NULL,
  kind TEXT NOT NULL,                               -- save | like | view
  dwell INTEGER DEFAULT 0,                          -- giây đọc (view)
  created_at BIGINT, updated_at BIGINT,
  UNIQUE(who, event_id, kind)
);
CREATE INDEX IF NOT EXISTS x24_event_acts_e ON x24_event_acts(event_id, kind);
