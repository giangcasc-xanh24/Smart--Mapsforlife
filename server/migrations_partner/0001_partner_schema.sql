-- Cổng đối tác (đặt quảng cáo tự phục vụ) — Postgres/Supabase, project MAPSFORLIFE.
-- Nguyên tắc:
--   * Toàn bộ bảng nằm trong schema `partner` (KHÔNG phải `public`) nên không lộ qua API tự sinh của Supabase.
--   * Bật và ÉP (FORCE) Row Level Security cho mọi bảng, không tạo policy nào: chỉ backend Flask,
--     kết nối bằng DATABASE_URL_PARTNER (vai trò có BYPASSRLS), mới đọc/ghi được. anon/authenticated bị thu hồi quyền.
--   * Tài khoản đối tác, thiết bị kiosk và chiến dịch gốc vẫn ở CSDL chính (cms_accounts, devices, m4l_campaigns, ads).
--     Ở đây chỉ lưu tham chiếu mềm (partner_account_id, device_code, main_campaign_id) — KHÔNG có khoá ngoại chéo CSDL.
--   * Giá gói để trống (NULL) cho tới khi chủ dự án chốt (quyết định mục 10 của tài liệu kim chỉ nam v3).
-- Chạy lặp lại an toàn (idempotent).

CREATE SCHEMA IF NOT EXISTS partner;
REVOKE ALL ON SCHEMA partner FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS partner.schema_migrations (
  version     text PRIMARY KEY,
  applied_at  timestamptz NOT NULL DEFAULT now()
);

-- Gói quảng cáo bán sẵn
CREATE TABLE IF NOT EXISTS partner.packages (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code          text NOT NULL UNIQUE,
  name          text NOT NULL,
  description   text NOT NULL DEFAULT '',
  unit          text NOT NULL CHECK (unit IN ('plays_per_day', 'plays_total', 'days')),
  quantity      integer NOT NULL CHECK (quantity > 0),
  duration_days integer NOT NULL CHECK (duration_days > 0),
  price_vnd     bigint CHECK (price_vnd IS NULL OR price_vnd >= 0),   -- NULL = chưa công bố giá
  active        boolean NOT NULL DEFAULT false,                       -- chỉ bán khi có giá và được bật
  sort          integer NOT NULL DEFAULT 0,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT packages_active_needs_price CHECK (NOT active OR price_vnd IS NOT NULL)
);

-- Đơn hàng: draft → pending_payment → paid → in_review → approved → scheduled → live → completed | refunded | cancelled
CREATE TABLE IF NOT EXISTS partner.orders (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  partner_account_id bigint NOT NULL,                 -- cms_accounts.id ở CSDL chính
  package_id         bigint NOT NULL REFERENCES partner.packages(id),
  status             text NOT NULL DEFAULT 'draft' CHECK (status IN
                       ('draft', 'pending_payment', 'paid', 'in_review', 'approved',
                        'scheduled', 'live', 'completed', 'refunded', 'cancelled')),
  amount_vnd         bigint NOT NULL CHECK (amount_vnd >= 0),   -- chụp giá tại thời điểm đặt
  note               text NOT NULL DEFAULT '',
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_orders_account ON partner.orders (partner_account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_partner_orders_status ON partner.orders (status);

-- Lịch sử chuyển trạng thái (kiểm soát, đối soát)
CREATE TABLE IF NOT EXISTS partner.order_events (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id    uuid NOT NULL REFERENCES partner.orders(id) ON DELETE CASCADE,
  from_status text,
  to_status   text NOT NULL,
  actor       text NOT NULL DEFAULT 'system',          -- 'partner:<id>' | 'admin:<username>' | 'system' | 'webhook:<provider>'
  reason      text NOT NULL DEFAULT '',
  at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_order_events_order ON partner.order_events (order_id, at);

-- Thanh toán. Webhook có thể gửi lặp: (provider, provider_txn_id) duy nhất để xử lý idempotent.
CREATE TABLE IF NOT EXISTS partner.payments (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id        uuid NOT NULL REFERENCES partner.orders(id),
  provider        text NOT NULL,                       -- vd 'vnpay', 'momo', 'manual_transfer'
  provider_txn_id text NOT NULL,
  amount_vnd      bigint NOT NULL CHECK (amount_vnd >= 0),
  status          text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'succeeded', 'failed', 'refunded')),
  raw             jsonb NOT NULL DEFAULT '{}'::jsonb,  -- bản ghi gốc từ cổng, KHÔNG chứa số thẻ
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (provider, provider_txn_id)
);
CREATE INDEX IF NOT EXISTS idx_partner_payments_order ON partner.payments (order_id);

-- Chiến dịch của đối tác (thiết lập sau khi đơn đã thanh toán)
CREATE TABLE IF NOT EXISTS partner.campaigns (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id         uuid NOT NULL REFERENCES partner.orders(id),
  name             text NOT NULL,
  starts_on        date NOT NULL,
  ends_on          date NOT NULL,
  target_devices   text[] NOT NULL DEFAULT '{}',       -- devices.code ở CSDL chính
  target_wards     text[] NOT NULL DEFAULT '{}',       -- wards.slug ở CSDL chính
  main_campaign_id bigint,                             -- m4l_campaigns.id hoặc ads.id sau khi được duyệt (tham chiếu mềm)
  status           text NOT NULL DEFAULT 'draft' CHECK (status IN
                     ('draft', 'in_review', 'approved', 'rejected', 'scheduled', 'live', 'paused', 'ended')),
  review_note      text NOT NULL DEFAULT '',
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_on >= starts_on)
);
CREATE INDEX IF NOT EXISTS idx_partner_campaigns_order ON partner.campaigns (order_id);

-- Nội dung quảng cáo (media nằm ở object storage, ở đây chỉ lưu đường dẫn)
CREATE TABLE IF NOT EXISTS partner.creatives (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  campaign_id  bigint NOT NULL REFERENCES partner.campaigns(id) ON DELETE CASCADE,
  kind         text NOT NULL CHECK (kind IN ('image', 'video', 'html', 'url')),
  storage_path text NOT NULL DEFAULT '',
  duration_sec integer NOT NULL DEFAULT 10 CHECK (duration_sec BETWEEN 3 AND 120),
  status       text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
  review_note  text NOT NULL DEFAULT '',
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_creatives_campaign ON partner.creatives (campaign_id);

-- Bằng chứng đã phát (proof-of-play) từ kiosk. event_id do kiosk sinh để chống ghi trùng khi gửi lại.
CREATE TABLE IF NOT EXISTS partner.play_logs (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_id    text NOT NULL UNIQUE,
  campaign_id bigint NOT NULL REFERENCES partner.campaigns(id),
  creative_id bigint REFERENCES partner.creatives(id),
  device_code text NOT NULL,
  played_at   timestamptz NOT NULL,
  duration_ms integer NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
  received_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_partner_play_logs_campaign ON partner.play_logs (campaign_id, played_at);
CREATE INDEX IF NOT EXISTS idx_partner_play_logs_device ON partner.play_logs (device_code, played_at);

-- Báo cáo theo ngày cho đối tác
CREATE OR REPLACE VIEW partner.v_daily_plays AS
SELECT campaign_id,
       (played_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day,
       device_code,
       count(*)            AS plays,
       sum(duration_ms)    AS total_ms
FROM partner.play_logs
GROUP BY 1, 2, 3;

-- RLS: bật và ép cho mọi bảng, không có policy; thu hồi quyền của vai trò API công khai.
DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT unnest(ARRAY['schema_migrations', 'packages', 'orders', 'order_events', 'payments',
                               'campaigns', 'creatives', 'play_logs'])
  LOOP
    EXECUTE format('ALTER TABLE partner.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE partner.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON partner.%I FROM PUBLIC, anon, authenticated', t);
  END LOOP;
END $$;
REVOKE ALL ON partner.v_daily_plays FROM PUBLIC, anon, authenticated;
ALTER VIEW partner.v_daily_plays SET (security_invoker = true);

INSERT INTO partner.schema_migrations (version) VALUES ('0001_partner_schema') ON CONFLICT DO NOTHING;
