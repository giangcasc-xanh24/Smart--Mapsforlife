-- Xanh24 Go! Kiosk — giai đoạn 2: nhật ký phát có chữ ký (CSDL chính, Postgres).
-- Máy chủ tự tạo khi XANH24_DEVICE_V1=1 (server/device_v1.py). File để xem trước / áp tay; KHÔNG áp lên CSDL thật khi chưa được duyệt.
-- Không sửa bảng cũ nào.

CREATE TABLE IF NOT EXISTS dv_plays(
  device_uid TEXT NOT NULL,
  event_id TEXT NOT NULL,
  device_code TEXT NOT NULL,
  ad_id BIGINT,
  campaign_id BIGINT,
  started_at BIGINT NOT NULL,
  duration_ms BIGINT DEFAULT 0,
  offline BIGINT DEFAULT 0,
  received_at BIGINT NOT NULL,
  PRIMARY KEY(device_uid, event_id)
);
CREATE INDEX IF NOT EXISTS dv_plays_ad ON dv_plays(ad_id, started_at);
CREATE INDEX IF NOT EXISTS dv_plays_dev ON dv_plays(device_code, started_at);
