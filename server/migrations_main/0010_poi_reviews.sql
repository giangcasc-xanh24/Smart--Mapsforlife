-- Đánh giá địa điểm của người dùng Xanh24 (server/poi_reviews.py): 1–5 sao + nhận xét, mỗi tài khoản một đánh giá / địa điểm.
-- Máy chủ tự tạo khi XANH24_REVIEWS=1; file này để xem trước / chạy tay. Chỉ THÊM bảng mới, không sửa bảng cũ.
-- Sau khi tạo bảng, chạy lại enable_rls.sql.
CREATE TABLE IF NOT EXISTS poi_reviews(
  id BIGSERIAL PRIMARY KEY,
  poi_id BIGINT NOT NULL,                -- pois.id
  account_id BIGINT NOT NULL,            -- cms_accounts.id (người đánh giá)
  stars INTEGER NOT NULL,                -- 1..5
  comment TEXT DEFAULT '',
  status TEXT DEFAULT 'published',       -- published | hidden (quản trị ẩn)
  created_at BIGINT NOT NULL,
  updated_at BIGINT NOT NULL,
  UNIQUE(poi_id, account_id)
);
CREATE INDEX IF NOT EXISTS poi_reviews_poi ON poi_reviews(poi_id, status);
