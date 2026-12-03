-- Chạy SAU khi ứng dụng đã khởi động ít nhất một lần (để bảng đã được tạo), và chạy lại khi thêm module có bảng mới.
-- Bật và ÉP Row Level Security trên mọi bảng trong schema app/app_preview, không tạo policy nào
-- (role `postgres` mà ứng dụng dùng có BYPASSRLS nên vẫn đọc/ghi bình thường; anon/authenticated bị chặn hoàn toàn).
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('app', 'app_preview') LOOP
    EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', r.schemaname, r.tablename);
    EXECUTE format('ALTER TABLE %I.%I FORCE ROW LEVEL SECURITY', r.schemaname, r.tablename);
    EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC, anon, authenticated', r.schemaname, r.tablename);
  END LOOP;
END $$;
