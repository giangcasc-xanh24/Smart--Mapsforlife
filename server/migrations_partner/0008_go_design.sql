-- Xanh24 Go!: "đọc thiết kế" cho ảnh gốc. Idempotent. Cần 0005.
--  design         : kết quả đọc thiết kế (các khối chữ, kiểu chữ, màu, vị trí) — JSON do go_design.py chuẩn hoá
--  clean_asset_id : bản ảnh đã xoá chữ cũ (nằm trong partner.assets, account 0); mẫu dùng bản này, ảnh gốc giữ nguyên
ALTER TABLE partner.go_sources ADD COLUMN IF NOT EXISTS design jsonb;
ALTER TABLE partner.go_sources ADD COLUMN IF NOT EXISTS clean_asset_id uuid REFERENCES partner.assets(id) ON DELETE SET NULL;
