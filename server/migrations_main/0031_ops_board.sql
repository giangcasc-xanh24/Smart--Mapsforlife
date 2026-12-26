-- Kiểm soát công việc (server/ops_board.py). Ứng dụng tự tạo bảng và tự bật RLS khi XANH24_OPS=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS ops_tasks(
  id BIGSERIAL PRIMARY KEY,
  title TEXT NOT NULL,
  note TEXT DEFAULT '',
  dept BIGINT NOT NULL,
  helpers TEXT DEFAULT '[]',
  stage TEXT NOT NULL DEFAULT 'new',
  prio BIGINT DEFAULT 2,
  waits BIGINT DEFAULT 0,
  due TEXT DEFAULT '',
  pr BIGINT DEFAULT 0,
  created_at BIGINT, updated_at BIGINT, updated_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ops_tasks_s ON ops_tasks(stage, dept);
CREATE TABLE IF NOT EXISTS ops_moves(
  id BIGSERIAL PRIMARY KEY,
  task_id BIGINT NOT NULL,
  from_dept BIGINT DEFAULT 0, to_dept BIGINT DEFAULT 0,
  from_stage TEXT DEFAULT '', to_stage TEXT DEFAULT '',
  by_who TEXT DEFAULT '', at BIGINT
);
CREATE INDEX IF NOT EXISTS ops_moves_a ON ops_moves(at);
ALTER TABLE ops_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops_tasks FORCE ROW LEVEL SECURITY;
ALTER TABLE ops_moves ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops_moves FORCE ROW LEVEL SECURITY;
