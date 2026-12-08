-- Xanh24 Go! Kiosk — giai đoạn 1: bảng cho danh tính màn hình (CSDL chính, Postgres).
-- Máy chủ tự tạo các bảng này khi khởi động NẾU đặt biến môi trường XANH24_DEVICE_V1=1
-- (xem server/device_v1.py). File này để xem trước / áp tay. KHÔNG áp lên CSDL thật khi chưa được duyệt.
-- Không sửa bảng cũ nào. Nếu dùng XANH24_PG_SCHEMA, chạy trong schema đó (SET search_path).

CREATE TABLE IF NOT EXISTS dv_pairings(
  pair_id TEXT PRIMARY KEY,
  code TEXT NOT NULL,
  public_key TEXT NOT NULL,
  info TEXT DEFAULT '{}',
  ip TEXT DEFAULT '',
  status TEXT DEFAULT 'pending',
  device_uid TEXT,
  created_at BIGINT, expires_at BIGINT
);
CREATE INDEX IF NOT EXISTS dv_pairings_code ON dv_pairings(code, status);

CREATE TABLE IF NOT EXISTS dv_devices(
  uid TEXT PRIMARY KEY,
  device_code TEXT NOT NULL,
  profile TEXT NOT NULL DEFAULT 'lcd',
  public_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  pin_salt TEXT DEFAULT '', pin_hash TEXT DEFAULT '',
  info TEXT DEFAULT '{}',
  metrics TEXT DEFAULT '{}',
  channel TEXT NOT NULL DEFAULT 'stable',
  last_seen BIGINT, last_ip TEXT DEFAULT '',
  paired_at BIGINT, paired_by TEXT DEFAULT '',
  revoked_at BIGINT, revoked_by TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS dv_devices_code ON dv_devices(device_code, status);

CREATE TABLE IF NOT EXISTS dv_nonces(
  device_uid TEXT NOT NULL,
  nonce TEXT NOT NULL,
  at BIGINT NOT NULL,
  PRIMARY KEY(device_uid, nonce)
);

CREATE TABLE IF NOT EXISTS dv_logs(
  id BIGSERIAL PRIMARY KEY,
  device_uid TEXT NOT NULL,
  level TEXT DEFAULT 'info',
  type TEXT NOT NULL,
  message TEXT DEFAULT '',
  data TEXT DEFAULT '{}',
  at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS dv_logs_dev ON dv_logs(device_uid, at);

-- Bản phát hành APK (file nằm ở bucket riêng tư Supabase Storage hoặc thư mục máy chủ thuê, không nằm trong CSDL)
CREATE TABLE IF NOT EXISTS dv_releases(
  id BIGSERIAL PRIMARY KEY,
  app TEXT NOT NULL DEFAULT 'go-kiosk',
  channel TEXT NOT NULL DEFAULT 'pilot',
  version_code BIGINT NOT NULL,
  version_name TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  signer_sha256 TEXT DEFAULT '',
  size BIGINT DEFAULT 0,
  storage TEXT NOT NULL,
  path TEXT NOT NULL,
  notes TEXT DEFAULT '',
  active BIGINT DEFAULT 1,
  created_at BIGINT, created_by TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS dv_releases_ver ON dv_releases(app, version_code);

-- Nếu Supabase bật RLS mặc định cho schema public: các bảng này chỉ được backend (kết nối trực tiếp) đọc/ghi.
-- ALTER TABLE dv_pairings ENABLE ROW LEVEL SECURITY; (tương tự cho dv_devices, dv_nonces, dv_logs, dv_releases — không tạo policy nào)
