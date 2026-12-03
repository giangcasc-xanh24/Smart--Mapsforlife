-- Gói quảng cáo: thêm ảnh minh hoạ và danh sách quyền lợi để admin tự soạn nội dung gói. Idempotent.
ALTER TABLE partner.packages ADD COLUMN IF NOT EXISTS image_url text  NOT NULL DEFAULT '';
ALTER TABLE partner.packages ADD COLUMN IF NOT EXISTS benefits  jsonb NOT NULL DEFAULT '[]'::jsonb;

UPDATE partner.packages SET benefits = '["Hiển thị trên màn hình kiosk công cộng","Báo cáo số lượt phát cuối kỳ"]'::jsonb WHERE code = 'co-ban'  AND benefits = '[]'::jsonb;
UPDATE partner.packages SET benefits = '["Tần suất phát cao hơn gói Cơ bản","Ưu tiên trong giờ cao điểm","Báo cáo số lượt phát theo tuần"]'::jsonb WHERE code = 'noi-bat' AND benefits = '[]'::jsonb;
UPDATE partner.packages SET benefits = '["Tần suất phát cao nhất","Ưu tiên hiển thị trên mọi màn hình","Báo cáo chi tiết theo ngày và theo thiết bị"]'::jsonb WHERE code = 'cao-cap' AND benefits = '[]'::jsonb;

INSERT INTO partner.schema_migrations (version) VALUES ('0003_package_content') ON CONFLICT DO NOTHING;
