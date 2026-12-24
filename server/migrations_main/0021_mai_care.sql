-- Mai chăm sóc người thân + kết nối người dùng (server/mai_care.py). Ứng dụng tự tạo bảng và tự bật RLS khi XANH24_CARE=1; tệp để đọc / chạy tay.
CREATE TABLE IF NOT EXISTS x24_care(
  id BIGSERIAL PRIMARY KEY,
  carer_id BIGINT NOT NULL, elder_id BIGINT NOT NULL,
  rel TEXT DEFAULT 'người thân', pron TEXT DEFAULT 'bác',
  note TEXT DEFAULT '', contacts TEXT DEFAULT '[]',
  silent_hours BIGINT DEFAULT 24,
  status TEXT DEFAULT 'invited', share BIGINT DEFAULT 0, made BIGINT DEFAULT 0,
  consent_at BIGINT, last_seen BIGINT, alert_n BIGINT DEFAULT 0, alert_at BIGINT DEFAULT 0,
  created_at BIGINT, updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_care_c ON x24_care(carer_id, status);
CREATE INDEX IF NOT EXISTS x24_care_e ON x24_care(elder_id, status);
CREATE TABLE IF NOT EXISTS x24_care_days(
  elder_id BIGINT NOT NULL, day TEXT NOT NULL,
  n BIGINT DEFAULT 0, sad BIGINT DEFAULT 0, syms TEXT DEFAULT '[]', feel TEXT DEFAULT '', last_at BIGINT,
  PRIMARY KEY(elder_id, day)
);
CREATE TABLE IF NOT EXISTS x24_care_notes(
  id BIGSERIAL PRIMARY KEY,
  care_id BIGINT, to_uid BIGINT NOT NULL, from_uid BIGINT DEFAULT 0,
  kind TEXT DEFAULT 'info', text TEXT DEFAULT '',
  mails TEXT DEFAULT '[]', mail_status TEXT DEFAULT '', tries BIGINT DEFAULT 0,
  created_at BIGINT, sent_at BIGINT, seen_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_care_notes_t ON x24_care_notes(to_uid, seen_at);
CREATE INDEX IF NOT EXISTS x24_care_notes_m ON x24_care_notes(mail_status);
CREATE TABLE IF NOT EXISTS x24_links(
  id BIGSERIAL PRIMARY KEY,
  hash TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, uid BIGINT NOT NULL, ref BIGINT DEFAULT 0,
  expires_at BIGINT, used_at BIGINT, created_at BIGINT
);
CREATE TABLE IF NOT EXISTS x24_friends(
  id BIGSERIAL PRIMARY KEY,
  a_id BIGINT NOT NULL, b_id BIGINT NOT NULL, by_id BIGINT NOT NULL,
  status TEXT DEFAULT 'pending', created_at BIGINT, updated_at BIGINT,
  UNIQUE(a_id, b_id)
);
CREATE INDEX IF NOT EXISTS x24_friends_b ON x24_friends(b_id);
CREATE TABLE IF NOT EXISTS x24_rooms(
  id BIGSERIAL PRIMARY KEY,
  name TEXT DEFAULT '', mai BIGINT DEFAULT 0, duo TEXT DEFAULT '', created_by BIGINT, created_at BIGINT, updated_at BIGINT
);
CREATE TABLE IF NOT EXISTS x24_room_members(
  room_id BIGINT NOT NULL, uid BIGINT NOT NULL, last_read BIGINT DEFAULT 0, joined_at BIGINT, left_at BIGINT,
  PRIMARY KEY(room_id, uid)
);
CREATE INDEX IF NOT EXISTS x24_room_members_u ON x24_room_members(uid);
CREATE TABLE IF NOT EXISTS x24_room_msgs(
  id BIGSERIAL PRIMARY KEY,
  room_id BIGINT NOT NULL, uid BIGINT DEFAULT 0, text TEXT DEFAULT '', re_id BIGINT DEFAULT 0, created_at BIGINT
);
CREATE INDEX IF NOT EXISTS x24_room_msgs_r ON x24_room_msgs(room_id, id);
ALTER TABLE x24_care ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_care FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_care_days ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_care_days FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_care_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_care_notes FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_links FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_friends ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_friends FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_rooms FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_room_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_room_members FORCE ROW LEVEL SECURITY;
ALTER TABLE x24_room_msgs ENABLE ROW LEVEL SECURITY;
ALTER TABLE x24_room_msgs FORCE ROW LEVEL SECURITY;
