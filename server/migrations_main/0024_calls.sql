-- Gọi thoại, gọi video giữa người thân, bạn bè (server/mai_call.py). Ứng dụng tự tạo bảng và tự bật RLS khi khởi động (XANH24_CARE=1); tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_calls(
  id BIGSERIAL PRIMARY KEY,
  caller BIGINT NOT NULL, callee BIGINT NOT NULL, video BIGINT DEFAULT 0,
  status TEXT DEFAULT 'ringing', reason TEXT DEFAULT '', ka TEXT DEFAULT '', kb TEXT DEFAULT '',
  a_seen BIGINT, b_seen BIGINT, ring_at BIGINT, created_at BIGINT, answered_at BIGINT, ended_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_calls_b ON x24_calls(callee, status);
CREATE INDEX IF NOT EXISTS x24_calls_a ON x24_calls(caller, status);
CREATE TABLE IF NOT EXISTS x24_call_sig(
  id BIGSERIAL PRIMARY KEY,
  call_id BIGINT NOT NULL, uid BIGINT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, created_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_call_sig_c ON x24_call_sig(call_id, id);
ALTER TABLE x24_calls ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_calls FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_call_sig ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_call_sig FORCE ROW LEVEL SECURITY;
