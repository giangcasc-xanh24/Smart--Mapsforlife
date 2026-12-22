-- Rà soát quảng cáo tải lên (server/ad_review.py): kết quả tìm/che logo AI và rà nội dung, theo đường dẫn tệp.
-- Máy chủ tự tạo khi XANH24_AD_REVIEW=1; file này để xem trước / chạy tay. Chỉ THÊM bảng mới, không sửa bảng cũ.
-- Chạy lại enable_rls.sql sau khi bảng được tạo.
CREATE TABLE IF NOT EXISTS ad_reviews(
  id BIGSERIAL PRIMARY KEY,
  url TEXT NOT NULL,               -- tệp được rà ("go:<id>" với chiến dịch đối tác)
  orig_url TEXT DEFAULT '',        -- tệp gốc nếu url là bản đã che
  kind TEXT DEFAULT 'image',       -- image | video | go
  logo TEXT DEFAULT 'none',        -- none | found | covered | left | big
  boxes TEXT DEFAULT '[]',         -- JSON: [{tool, box:[x,y,w,h] 0..1, t0, t1}]
  verdict TEXT DEFAULT 'skip',     -- ok | hold | skip
  flags TEXT DEFAULT '[]',         -- JSON: [{code, label, why, frame}]
  summary TEXT DEFAULT '',
  sound TEXT DEFAULT 'none',       -- none | heard | unheard
  speech TEXT DEFAULT '',
  model TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  created_at BIGINT
);
CREATE INDEX IF NOT EXISTS ad_reviews_url ON ad_reviews(url, id);
