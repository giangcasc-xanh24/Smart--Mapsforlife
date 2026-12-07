-- Xanh24 Go!: giá thầu "phát ngay", lượt phát ước tính, chỉ mục báo cáo. Idempotent. Cần 0001–0005.
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS bid_tier  smallint NOT NULL DEFAULT 0;   -- 0 chuẩn, 1 ưu tiên, 2 đầu hàng (chỉ phát ngay)
ALTER TABLE partner.campaigns ADD COLUMN IF NOT EXISTS plays_est integer  NOT NULL DEFAULT 0;   -- lượt phát ước tính khi đặt (báo giá)
CREATE INDEX IF NOT EXISTS idx_partner_campaigns_go_sched ON partner.campaigns (status, starts_on, ends_on) WHERE kind = 'go';
INSERT INTO partner.schema_migrations (version) VALUES ('0006_go_schedule') ON CONFLICT DO NOTHING;
