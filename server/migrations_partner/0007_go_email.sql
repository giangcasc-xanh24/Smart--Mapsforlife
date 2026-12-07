-- Xanh24 Go!: email — hàng đợi gửi thư, đặt lại mật khẩu, tuỳ chọn thông báo. Idempotent. Cần 0001–0006.
CREATE TABLE IF NOT EXISTS partner.notify_prefs (
  account_id  bigint PRIMARY KEY,
  on_status   boolean NOT NULL DEFAULT true,    -- duyệt / từ chối / lên sóng
  on_ending   boolean NOT NULL DEFAULT true,    -- sắp kết thúc (còn ≤ 24 giờ)
  weekly      boolean NOT NULL DEFAULT false,   -- báo cáo tuần
  updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS partner.mail_queue (
  id          bigserial PRIMARY KEY,
  account_id  bigint,
  to_email    text NOT NULL,
  kind        text NOT NULL,
  subject     text NOT NULL,
  body_text   text NOT NULL,
  body_html   text,
  dedupe_key  text UNIQUE,                      -- chống gửi trùng (vd 'live:123')
  status      text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed')),
  tries       integer NOT NULL DEFAULT 0,
  last_error  text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  sent_at     timestamptz
);
CREATE INDEX IF NOT EXISTS idx_partner_mail_pending ON partner.mail_queue (id) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS partner.password_resets (
  id          bigserial PRIMARY KEY,
  account_id  bigint NOT NULL,
  token_hash  text NOT NULL UNIQUE,             -- sha256 của mã trong link, không lưu mã gốc
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_resets_acc ON partner.password_resets (account_id, created_at DESC);
ALTER TABLE partner.notify_prefs   ENABLE ROW LEVEL SECURITY; ALTER TABLE partner.notify_prefs   FORCE ROW LEVEL SECURITY;
ALTER TABLE partner.mail_queue     ENABLE ROW LEVEL SECURITY; ALTER TABLE partner.mail_queue     FORCE ROW LEVEL SECURITY;
ALTER TABLE partner.password_resets ENABLE ROW LEVEL SECURITY; ALTER TABLE partner.password_resets FORCE ROW LEVEL SECURITY;
INSERT INTO partner.schema_migrations (version) VALUES ('0007_go_email') ON CONFLICT DO NOTHING;
