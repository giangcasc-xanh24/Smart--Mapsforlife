-- Kho hỏi–đáp theo nghĩa của Mai (server/mai_qa.py): câu AI đã trả lời, dùng lại cho câu hỏi cùng nghĩa không cần gọi AI.
-- Máy chủ tự tạo khi XANH24_QA_CACHE=1; file này để xem trước / chạy tay. Chỉ THÊM bảng mới, không sửa bảng cũ.
CREATE TABLE IF NOT EXISTS mai_qa_cache(
  id BIGSERIAL PRIMARY KEY,
  scope TEXT NOT NULL,                   -- slug toà nhà, hoặc '_chung' (Mai trên web/app)
  lang TEXT DEFAULT 'vi',
  question TEXT DEFAULT '',
  qnorm TEXT DEFAULT '',                 -- câu hỏi đã bỏ dấu, chuẩn hoá
  emb TEXT DEFAULT '',                   -- vector nghĩa (Gemini Embedding 768 chiều, 8 bit, base64); rỗng = chỉ so chữ
  answer TEXT DEFAULT '',                -- JSON câu trả lời (dạng gọi "anh/chị")
  kind TEXT DEFAULT '',
  topic TEXT DEFAULT '',                 -- general (30 ngày) | building (7 ngày) | place (3 ngày)
  model TEXT DEFAULT '',
  usd DOUBLE PRECISION DEFAULT 0,        -- chi phí lần gọi AI gốc = tiền tiết kiệm mỗi lần dùng lại
  created_at BIGINT NOT NULL,
  expires_at BIGINT NOT NULL,
  hits INTEGER DEFAULT 0,
  last_hit BIGINT DEFAULT 0
);
CREATE INDEX IF NOT EXISTS mai_qa_cache_scope ON mai_qa_cache(scope, lang);
