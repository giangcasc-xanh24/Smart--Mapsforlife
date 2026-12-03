-- Cổng đối tác giai đoạn 1: hồ sơ đối tác, cấu hình chuyển khoản, mã đơn, hạn duyệt, gói mẫu.
-- Chạy lặp lại an toàn (idempotent). Cần đã áp 0001_partner_schema.
--
-- Quyết định đã chốt với chủ dự án (2026-12-03):
--   * Thu tiền: chuyển khoản + đối soát tay (admin xác nhận đã nhận tiền). payments.provider = 'manual_transfer'.
--   * Hoàn tiền: 100% nếu chưa duyệt nội dung (đơn ở paid / in_review). Đã duyệt trở đi thì không hoàn.
--   * Hạn duyệt nội dung: 4 giờ làm việc kể từ lúc xác nhận đã nhận tiền (orders.review_due_at).
--   * Gói mẫu có giá tạm và đang TẮT; admin sửa giá rồi bật.

-- Hồ sơ đối tác: tài khoản đăng nhập là cms_accounts (vai trò USER) ở CSDL chính, tham chiếu mềm qua account_id.
CREATE TABLE IF NOT EXISTS partner.profiles (
  account_id   bigint PRIMARY KEY,                   -- cms_accounts.id ở CSDL chính
  company_name text NOT NULL,
  tax_id       text NOT NULL DEFAULT '',
  contact_name text NOT NULL DEFAULT '',
  phone        text NOT NULL DEFAULT '',
  email        text NOT NULL DEFAULT '',
  source       text NOT NULL DEFAULT '' ,            -- vd mã thiết bị kiosk nơi quét QR
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);

-- Cấu hình do admin nhập (thông tin tài khoản nhận tiền...). Không chứa bí mật.
CREATE TABLE IF NOT EXISTS partner.settings (
  key        text PRIMARY KEY,
  value      text NOT NULL DEFAULT '',
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE partner.orders ADD COLUMN IF NOT EXISTS code          text;
ALTER TABLE partner.orders ADD COLUMN IF NOT EXISTS paid_at       timestamptz;
ALTER TABLE partner.orders ADD COLUMN IF NOT EXISTS review_due_at timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS uq_partner_orders_code ON partner.orders (code) WHERE code IS NOT NULL;

-- Bảng mới cũng bật và ép RLS, không policy.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['profiles', 'settings']
  LOOP
    EXECUTE format('ALTER TABLE partner.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE partner.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON partner.%I FROM PUBLIC, anon, authenticated', t);
  END LOOP;
END $$;

-- Gói mẫu (giá tạm, TẮT). Admin đổi giá rồi bật trong trang quản trị.
INSERT INTO partner.packages (code, name, description, unit, quantity, duration_days, price_vnd, active, sort) VALUES
  ('co-ban',   'Cơ bản',   'Hiển thị quảng cáo trên màn hình kiosk, tần suất tiêu chuẩn.', 'plays_per_day', 100, 30, 1000000, false, 10),
  ('noi-bat',  'Nổi bật',  'Tần suất cao hơn, ưu tiên xuất hiện trong giờ cao điểm.',       'plays_per_day', 300, 30, 2500000, false, 20),
  ('cao-cap',  'Cao cấp',  'Tần suất cao nhất, ưu tiên hiển thị và báo cáo chi tiết.',      'plays_per_day', 600, 30, 4500000, false, 30)
ON CONFLICT (code) DO NOTHING;

INSERT INTO partner.schema_migrations (version) VALUES ('0002_partner_portal_p1') ON CONFLICT DO NOTHING;
