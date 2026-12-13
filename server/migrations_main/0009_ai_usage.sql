-- Chi phí AI (server/ai_usage.py): mỗi lần máy chủ gọi Claude ghi một dòng (chức năng, model, token, USD ước tính).
-- Máy chủ tự tạo khi XANH24_AI_USAGE=1; file này để xem trước / chạy tay. Chỉ THÊM bảng mới, không sửa bảng cũ.
CREATE TABLE IF NOT EXISTS ai_usage(
  id BIGSERIAL PRIMARY KEY,
  at BIGINT NOT NULL,                    -- thời điểm (unix giây)
  feature TEXT DEFAULT '',               -- mai_web | mai_kiosk | mai_draft | mai_doc | events | cinema | go_design
  model TEXT DEFAULT '',
  input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0,
  cache_read INTEGER DEFAULT 0,          -- token đọc từ bộ nhớ đệm (rẻ ~5–10% giá gốc)
  cache_write INTEGER DEFAULT 0,         -- token ghi bộ nhớ đệm (1,25× giá gốc)
  web_searches INTEGER DEFAULT 0,
  usd DOUBLE PRECISION DEFAULT 0,        -- chi phí ước tính theo bảng giá niêm yết
  ok INTEGER DEFAULT 1,
  note TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ai_usage_at ON ai_usage(at);
