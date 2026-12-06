-- Xanh24 Go!: chiến dịch từ mẫu có sẵn / ảnh của khách, lịch phát theo màn hình, ảnh tải lên. Idempotent. Cần 0001–0003.
-- Chiến dịch Go! = 1 đơn (partner.orders, gói ẩn 'go-flex') + 1 chiến dịch (partner.campaigns, kind='go').
-- Giá tính ở máy chủ theo số màn hình/thời lượng/khung giờ/ngày; mỗi đơn có mã QR riêng (VietQR/VNPay), không giữ tiền nạp trước.

INSERT INTO partner.packages (code, name, description, unit, quantity, duration_days, price_vnd, active, sort)
VALUES ('go-flex', 'Xanh24 Go! (tính theo đơn)', 'Gói ẩn dùng cho chiến dịch Go!, giá do máy chủ tính theo từng đơn.', 'plays_total', 1, 1, 0, false, 900)
ON CONFLICT (code) DO NOTHING;

ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS kind        text    NOT NULL DEFAULT 'package';
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS account_id  bigint;
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS mode        text;                          -- 'pre' (lời chúc mẫu) | 'custom' (tự viết, phải duyệt)
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS play_now    boolean NOT NULL DEFAULT false;
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS dur_sec     integer NOT NULL DEFAULT 30;
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS slot_keys   text[]  NOT NULL DEFAULT '{}';
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS content     jsonb   NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS ad_ids      jsonb   NOT NULL DEFAULT '[]'::jsonb;   -- id quảng cáo đã đẩy sang CSDL chính (kiosk)
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS reviewed_by text    NOT NULL DEFAULT '';
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS reviewed_at timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS uq_partner_campaigns_go_order ON partner.campaigns (order_id) WHERE kind = 'go';
CREATE INDEX IF NOT EXISTS idx_partner_campaigns_account ON partner.campaigns (account_id, created_at DESC) WHERE kind = 'go';

-- Lịch phát: mỗi dòng = một khung phát trên một màn hình. Khách xem để biết "bao lâu nữa, ở đâu".
CREATE TABLE IF NOT EXISTS partner.campaign_slots (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  campaign_id bigint NOT NULL REFERENCES partner.campaigns(id) ON DELETE CASCADE,
  device_code text   NOT NULL,                       -- devices.code ở CSDL chính
  starts_at   timestamptz NOT NULL,
  ends_at     timestamptz NOT NULL,
  status      text   NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled')),
  UNIQUE (campaign_id, device_code, starts_at),
  CHECK (ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS idx_partner_slots_campaign ON partner.campaign_slots (campaign_id, starts_at);
CREATE INDEX IF NOT EXISTS idx_partner_slots_time ON partner.campaign_slots (starts_at, ends_at);

-- Ảnh khách tải lên (đã nén ở trình duyệt, tối đa ~700KB). Lưu trong CSDL để không phụ thuộc nhà cung cấp lưu trữ.
CREATE TABLE IF NOT EXISTS partner.assets (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id bigint NOT NULL,
  mime       text   NOT NULL CHECK (mime IN ('image/jpeg', 'image/png', 'image/webp')),
  width      integer NOT NULL,
  height     integer NOT NULL,
  data       bytea  NOT NULL,
  status     text   NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_assets_account ON partner.assets (account_id, created_at DESC);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['campaign_slots', 'assets']
  LOOP
    EXECUTE format('ALTER TABLE partner.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE partner.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON partner.%I FROM PUBLIC, anon, authenticated', t);
  END LOOP;
END $$;

INSERT INTO partner.schema_migrations (version) VALUES ('0004_go_campaigns') ON CONFLICT DO NOTHING;
