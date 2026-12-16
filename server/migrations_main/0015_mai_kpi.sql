-- KPI + báo cáo kinh doanh hằng ngày của Mai (server/mai_kpi.py) và bài học đã duyệt đưa vào prompt của Mai.
-- Máy chủ tự tạo khi XANH24_MAI_KPI=1; file này để xem trước / chạy tay. Chỉ THÊM bảng mới, không sửa bảng cũ.
-- Chạy lại enable_rls.sql sau khi bảng được tạo.
CREATE TABLE IF NOT EXISTS mai_reports(
  id BIGSERIAL PRIMARY KEY,
  day TEXT NOT NULL UNIQUE,              -- ngày theo giờ Hà Nội, YYYY-MM-DD
  metrics TEXT DEFAULT '{}',             -- JSON: số liệu thô + giá trị 15 KPI + điểm
  score INTEGER DEFAULT 0,               -- điểm KPI tổng 0–100
  summary TEXT DEFAULT '',
  body TEXT DEFAULT '{}',                -- JSON: tóm tắt, điểm tốt, vấn đề, việc ưu tiên
  status TEXT DEFAULT 'draft',           -- draft | reviewed
  note TEXT DEFAULT '',                  -- ghi chú của quản trị viên
  model TEXT DEFAULT '',
  usd DOUBLE PRECISION DEFAULT 0,
  created_at BIGINT, updated_at BIGINT, reviewed_by TEXT DEFAULT '', reviewed_at BIGINT
);
CREATE TABLE IF NOT EXISTS mai_lessons(
  id BIGSERIAL PRIMARY KEY,
  day TEXT DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'rule',     -- care | sale | learn | close | rule | knowledge
  scope TEXT NOT NULL DEFAULT 'all',     -- all | web | kiosk
  text TEXT DEFAULT '',
  why TEXT DEFAULT '',
  q TEXT DEFAULT '',                     -- kiến thức: câu hỏi
  a TEXT DEFAULT '',                     -- kiến thức: câu trả lời
  keywords TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'proposed', -- proposed | approved | rejected | retired
  answer_id BIGINT,                      -- kiến thức đã duyệt → sb_mai_answers.id
  created_at BIGINT, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS mai_lessons_s ON mai_lessons(status, scope);
