-- CSDL chính trên Supabase (MAPSFORLIFE): schema riêng cho ứng dụng, không dùng `public`.
--   app          → Production
--   app_preview  → Preview (thử nghiệm, có thể xoá/làm lại)
-- Bảng do ứng dụng tự tạo khi khởi động (db.init_db). Không cấp quyền cho anon/authenticated và
-- schema không nằm trong danh sách "Exposed schemas" của Data API → khoá API công khai không đọc được.
DO $$
DECLARE s text;
BEGIN
  FOREACH s IN ARRAY ARRAY['app', 'app_preview'] LOOP
    EXECUTE format('CREATE SCHEMA IF NOT EXISTS %I', s);
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC', s);
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM anon, authenticated', s);
    EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated', s);
    EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated', s);
    EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON FUNCTIONS FROM PUBLIC, anon, authenticated', s);
  END LOOP;
END $$;
