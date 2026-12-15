-- Túi Xu Go! (server/tui_xu.py): ví Xu thưởng / Xu mua, sổ cái, quà tặng Mai, voucher, nạp Xu (tắt mặc định), cảnh báo đối soát.
-- Xu là điểm thưởng nội bộ, KHÔNG phải tiền. Máy chủ tự tạo các bảng này khi đặt XANH24_XU=1; file này để xem trước / chạy tay.
-- Sau khi tạo bảng: chạy lại enable_rls.sql. Danh mục quà mặc định do máy chủ tự thêm lần đầu.
CREATE TABLE IF NOT EXISTS xu_wallets(
  account_id BIGINT PRIMARY KEY,
  xu_mua BIGINT NOT NULL DEFAULT 0 CHECK (xu_mua >= 0),
  xu_thuong BIGINT NOT NULL DEFAULT 0 CHECK (xu_thuong >= 0),
  xu_qua BIGINT NOT NULL DEFAULT 0 CHECK (xu_qua >= 0),
  version BIGINT NOT NULL DEFAULT 0,
  parent_ok BIGINT NOT NULL DEFAULT 0,
  board_ok BIGINT NOT NULL DEFAULT 0,
  locked BIGINT NOT NULL DEFAULT 0,
  created_at BIGINT, updated_at BIGINT
);
CREATE TABLE IF NOT EXISTS xu_ops(
  id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL,
  idem_key TEXT NOT NULL,
  kind TEXT NOT NULL,
  result TEXT DEFAULT '',
  created_at BIGINT,
  UNIQUE(account_id, idem_key)
);
CREATE TABLE IF NOT EXISTS xu_ledger(
  id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL,
  bucket TEXT NOT NULL,
  kind TEXT NOT NULL,
  amount BIGINT NOT NULL,
  balance_before BIGINT NOT NULL,
  balance_after BIGINT NOT NULL,
  ref_type TEXT DEFAULT '',
  ref_id TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  op_id BIGINT,
  actor TEXT DEFAULT '',
  created_at BIGINT
);
CREATE INDEX IF NOT EXISTS xu_ledger_a ON xu_ledger(account_id, id);
CREATE INDEX IF NOT EXISTS xu_ledger_k ON xu_ledger(kind, created_at);
CREATE TABLE IF NOT EXISTS xu_topups(
  id BIGSERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  account_id BIGINT NOT NULL,
  amount_vnd BIGINT NOT NULL,
  xu_amount BIGINT NOT NULL,
  provider TEXT DEFAULT 'vnpayqr',
  status TEXT NOT NULL DEFAULT 'PENDING',
  provider_txn_id TEXT UNIQUE,
  note TEXT DEFAULT '',
  created_at BIGINT, paid_at BIGINT, updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS xu_topups_a ON xu_topups(account_id, created_at);
CREATE TABLE IF NOT EXISTS xu_gift_catalog(
  id BIGSERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  emoji TEXT DEFAULT '',
  xu_cost BIGINT NOT NULL DEFAULT 0,
  line TEXT DEFAULT '',
  active BIGINT NOT NULL DEFAULT 1,
  sort BIGINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS xu_gifts(
  id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL,
  gift_code TEXT NOT NULL,
  xu_cost BIGINT NOT NULL DEFAULT 0,
  line TEXT DEFAULT '',
  chat_token TEXT NOT NULL,
  msg_id TEXT NOT NULL,
  board BIGINT NOT NULL DEFAULT 0,
  created_at BIGINT,
  UNIQUE(chat_token, msg_id)
);
CREATE INDEX IF NOT EXISTS xu_gifts_t ON xu_gifts(created_at);
CREATE TABLE IF NOT EXISTS xu_voucher_catalog(
  id BIGSERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  value_vnd BIGINT NOT NULL,
  min_order_vnd BIGINT NOT NULL DEFAULT 0,
  xu_cost BIGINT NOT NULL,
  small BIGINT NOT NULL DEFAULT 1,
  days_valid BIGINT NOT NULL DEFAULT 30,
  per_user_month BIGINT NOT NULL DEFAULT 2,
  stock BIGINT,
  note TEXT DEFAULT '',
  active BIGINT NOT NULL DEFAULT 1,
  sort BIGINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS xu_vouchers(
  id BIGSERIAL PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  account_id BIGINT NOT NULL,
  catalog_code TEXT NOT NULL,
  name TEXT DEFAULT '',
  value_vnd BIGINT NOT NULL,
  min_order_vnd BIGINT NOT NULL DEFAULT 0,
  expires_at BIGINT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  lock_ref TEXT DEFAULT '',
  locked_at BIGINT,
  used_at BIGINT,
  source TEXT DEFAULT 'redeem',
  spent_thuong BIGINT NOT NULL DEFAULT 0,
  spent_mua BIGINT NOT NULL DEFAULT 0,
  created_at BIGINT
);
CREATE INDEX IF NOT EXISTS xu_vouchers_a ON xu_vouchers(account_id, status);
CREATE TABLE IF NOT EXISTS xu_voucher_events(
  id BIGSERIAL PRIMARY KEY,
  voucher_id BIGINT NOT NULL,
  action TEXT NOT NULL,
  order_ref TEXT DEFAULT '',
  actor TEXT DEFAULT '',
  created_at BIGINT
);
CREATE TABLE IF NOT EXISTS xu_earns(
  id BIGSERIAL PRIMARY KEY,
  account_id BIGINT NOT NULL,
  rule TEXT NOT NULL,
  ref TEXT NOT NULL,
  xu BIGINT NOT NULL,
  day TEXT NOT NULL,
  phone_key TEXT DEFAULT '',
  created_at BIGINT,
  UNIQUE(account_id, rule, ref)
);
CREATE INDEX IF NOT EXISTS xu_earns_d ON xu_earns(day, phone_key);
CREATE TABLE IF NOT EXISTS xu_alerts(
  id BIGSERIAL PRIMARY KEY,
  day TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '',
  detail TEXT DEFAULT '',
  resolved BIGINT NOT NULL DEFAULT 0,
  created_at BIGINT,
  UNIQUE(day, kind, ref)
);
