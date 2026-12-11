-- Lễ tân ảo Mai: Kho dữ liệu trợ lý (câu hỏi chưa trả lời / Cảnh báo / câu đã duyệt / tài liệu đào tạo).
-- Máy chủ tự tạo các bảng này khi khởi động NẾU đặt biến môi trường XANH24_MAI=1 (xem server/sb_mai.py).
-- File này để xem trước / áp tay. KHÔNG áp lên CSDL thật khi chưa được duyệt. Không sửa bảng cũ.
-- Nếu dùng XANH24_PG_SCHEMA, chạy trong schema đó (SET search_path). Sau khi tạo, chạy lại enable_rls.sql.

CREATE TABLE IF NOT EXISTS sb_mai_questions(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'unanswered',   -- unanswered | warning | doc | ai
  question TEXT NOT NULL,
  qnorm TEXT DEFAULT '',
  lang TEXT DEFAULT 'vi',
  screen TEXT DEFAULT '',
  hits INTEGER DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'new',        -- new | drafted | approved | covered | dismissed
  reason TEXT DEFAULT '',
  draft TEXT DEFAULT '',
  draft_meta TEXT DEFAULT '{}',
  doc_id BIGINT,
  answer_id BIGINT,
  created_at BIGINT NOT NULL, last_at BIGINT, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_mai_questions_b ON sb_mai_questions(building, kind, status);

CREATE TABLE IF NOT EXISTS sb_mai_answers(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  questions TEXT NOT NULL DEFAULT '[]',
  keywords TEXT NOT NULL DEFAULT '[]',
  answer TEXT NOT NULL,
  answer_en TEXT DEFAULT '',
  topic TEXT DEFAULT '',
  source TEXT DEFAULT '',
  active INTEGER DEFAULT 1,
  created_at BIGINT, created_by TEXT DEFAULT '', updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sb_mai_answers_b ON sb_mai_answers(building, active);

CREATE TABLE IF NOT EXISTS sb_mai_docs(
  id BIGSERIAL PRIMARY KEY,
  building TEXT NOT NULL,
  name TEXT NOT NULL,
  size INTEGER DEFAULT 0,
  items INTEGER DEFAULT 0,
  status TEXT DEFAULT 'done',
  error TEXT DEFAULT '',
  created_at BIGINT, created_by TEXT DEFAULT ''
);
