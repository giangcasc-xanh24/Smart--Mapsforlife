"""Túi Xu Go! — ví điểm thưởng nội bộ của Xanh24 Go! (theo tài liệu "Xanh24 Go! / Túi Xu Go!").

Xu KHÔNG phải tiền: không rút, không chuyển cho người khác, không lãi, không hoàn tiền khi đã dùng (trừ lỗi hệ thống).
Ba số dư tách riêng trong `xu_wallets`:
- xu_qua    : Xu Go! tặng — quà chào mừng khi đăng ký (mặc định 1.000). CHỈ dùng mời Mai cốc nước, không đổi voucher,
              không mua hàng; mời Mai bằng Xu tặng thì Mai không tặng lại Xu thưởng (không đổi được Xu tặng thành Xu khác).
- xu_mua    : nạp tiền (QR chuyển khoản tới tài khoản công ty / VNPAY-QR). Dùng tặng quà cho Mai + đổi voucher.
- xu_thuong : Mai tặng khi làm việc tốt (cảm ơn Mai, check-in sự kiện…). Chỉ đổi voucher nhỏ, không dùng tặng quà.
Mời Mai: trừ Xu tặng trước, rồi (nếu bật) Xu thưởng, rồi Xu mua. Đổi voucher: trừ Xu thưởng trước, rồi Xu mua.

Nguyên tắc kỹ thuật (mục 12–16 tài liệu):
- Mọi thay đổi Xu qua máy chủ, trong một transaction; số dư có `version` (khoá lạc quan) và không bao giờ âm.
- Mỗi thay đổi có dòng sổ cái `xu_ledger` (trước/sau), không sửa/xoá ngược. Sửa sai = dòng bù có lý do + người làm.
- Mọi thao tác trừ Xu có `idem_key` (bảng `xu_ops`): gửi trùng trả lại đúng kết quả cũ, không trừ hai lần.
- Nạp Xu: đơn `xu_topups` mã XU…, chỉ cộng Xu khi tiền về đã xác thực (báo cáo VNPAY / admin xác nhận có mã GD); mã GD dùng 1 lần.
- Đối soát cuối ngày (`recon`): chỉ ghi cảnh báo `xu_alerts`, không tự sửa số.

Mai không bao giờ tự xin quà: quà chỉ gửi được cho một câu trả lời thật của Mai (kind answer/general) trong cuộc trò chuyện
của chính người dùng, mỗi câu một lần, trong 48 giờ. Màn hình công cộng không có nút tặng quà.

Giai đoạn 1 (mặc định): Xu thưởng miễn phí + quà miễn phí + đổi voucher nhỏ. Nạp Xu bằng tiền TẮT (`xu.topup_on`) cho tới khi
chốt tỷ lệ, gói nạp, giá quà. Bảng chỉ tạo khi XANH24_XU=1 (SQL xem trước: server/migrations_main/0012_tui_xu.sql).
"""
import json
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request

from db import IS_PG, connect, get_setting, now, q, set_setting

txu = Blueprint("txu", __name__)
ICT = timezone(timedelta(hours=7))
TOPUP_CODE_RE = re.compile(r"XU[A-HJ-NP-Z2-9]{7}")
CODE_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
GIFT_KINDS = ("answer", "general")       # câu trả lời thật của Mai (không tính "chưa có dữ liệu" / từ chối / lỗi)
GIFT_WINDOW = 48 * 3600
TERMS = ("Túi Xu “Xanh24 Go!” là điểm thưởng nội bộ, KHÔNG phải tiền mặt, KHÔNG rút được ra tiền mặt. Tỷ giá: 100đ = 1 Xu Go!. "
         "Xu Go! dùng để mời Mai cốc nước, đổi Voucher Xanh24, mua hàng và mua vật phẩm trong Xanh24 Games; không chuyển cho người khác như tiền, "
         "không có lãi, không hoàn tiền khi đã mua (trừ lỗi hệ thống).")

SCHEMA = """
CREATE TABLE IF NOT EXISTS xu_wallets(
  account_id INTEGER PRIMARY KEY,
  xu_mua INTEGER NOT NULL DEFAULT 0 CHECK (xu_mua >= 0),
  xu_thuong INTEGER NOT NULL DEFAULT 0 CHECK (xu_thuong >= 0),
  xu_qua INTEGER NOT NULL DEFAULT 0 CHECK (xu_qua >= 0),
  version INTEGER NOT NULL DEFAULT 0,
  parent_ok INTEGER NOT NULL DEFAULT 0,
  board_ok INTEGER NOT NULL DEFAULT 0,
  locked INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER, updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS xu_ops(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  idem_key TEXT NOT NULL,
  kind TEXT NOT NULL,
  result TEXT DEFAULT '',
  created_at INTEGER,
  UNIQUE(account_id, idem_key)
);
CREATE TABLE IF NOT EXISTS xu_ledger(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  bucket TEXT NOT NULL,
  kind TEXT NOT NULL,
  amount INTEGER NOT NULL,
  balance_before INTEGER NOT NULL,
  balance_after INTEGER NOT NULL,
  ref_type TEXT DEFAULT '',
  ref_id TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  op_id INTEGER,
  actor TEXT DEFAULT '',
  created_at INTEGER
);
CREATE INDEX IF NOT EXISTS xu_ledger_a ON xu_ledger(account_id, id);
CREATE INDEX IF NOT EXISTS xu_ledger_k ON xu_ledger(kind, created_at);
CREATE TABLE IF NOT EXISTS xu_topups(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  account_id INTEGER NOT NULL,
  amount_vnd INTEGER NOT NULL,
  xu_amount INTEGER NOT NULL,
  provider TEXT DEFAULT 'vnpayqr',
  status TEXT NOT NULL DEFAULT 'PENDING',
  provider_txn_id TEXT UNIQUE,
  note TEXT DEFAULT '',
  va TEXT NOT NULL DEFAULT '',
  created_at INTEGER, paid_at INTEGER, updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS xu_topups_a ON xu_topups(account_id, created_at);
CREATE TABLE IF NOT EXISTS xu_gift_catalog(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  emoji TEXT DEFAULT '',
  xu_cost INTEGER NOT NULL DEFAULT 0,
  line TEXT DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS xu_gifts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  gift_code TEXT NOT NULL,
  xu_cost INTEGER NOT NULL DEFAULT 0,
  line TEXT DEFAULT '',
  chat_token TEXT NOT NULL,
  msg_id TEXT NOT NULL,
  board INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER,
  UNIQUE(chat_token, msg_id)
);
CREATE INDEX IF NOT EXISTS xu_gifts_t ON xu_gifts(created_at);
CREATE TABLE IF NOT EXISTS xu_voucher_catalog(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  value_vnd INTEGER NOT NULL,
  min_order_vnd INTEGER NOT NULL DEFAULT 0,
  xu_cost INTEGER NOT NULL,
  small INTEGER NOT NULL DEFAULT 1,
  days_valid INTEGER NOT NULL DEFAULT 30,
  per_user_month INTEGER NOT NULL DEFAULT 2,
  stock INTEGER,
  note TEXT DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS xu_vouchers(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  account_id INTEGER NOT NULL,
  catalog_code TEXT NOT NULL,
  name TEXT DEFAULT '',
  value_vnd INTEGER NOT NULL,
  min_order_vnd INTEGER NOT NULL DEFAULT 0,
  expires_at INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  lock_ref TEXT DEFAULT '',
  locked_at INTEGER,
  used_at INTEGER,
  source TEXT DEFAULT 'redeem',
  spent_thuong INTEGER NOT NULL DEFAULT 0,
  spent_mua INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER
);
CREATE INDEX IF NOT EXISTS xu_vouchers_a ON xu_vouchers(account_id, status);
CREATE TABLE IF NOT EXISTS xu_voucher_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  voucher_id INTEGER NOT NULL,
  action TEXT NOT NULL,
  order_ref TEXT DEFAULT '',
  actor TEXT DEFAULT '',
  created_at INTEGER
);
CREATE TABLE IF NOT EXISTS xu_earns(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  rule TEXT NOT NULL,
  ref TEXT NOT NULL,
  xu INTEGER NOT NULL,
  day TEXT NOT NULL,
  phone_key TEXT DEFAULT '',
  created_at INTEGER,
  UNIQUE(account_id, rule, ref)
);
CREATE INDEX IF NOT EXISTS xu_earns_d ON xu_earns(day, phone_key);
CREATE TABLE IF NOT EXISTS xu_alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '',
  detail TEXT DEFAULT '',
  resolved INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER,
  UNIQUE(day, kind, ref)
)
"""

DEFAULT_CFG = {
    "welcome_xu": 1000,         # Xu Go! tặng cho mỗi tài khoản mới đăng ký (chỉ dùng mời Mai). 0 = tắt
    "topup_on": False,          # Giai đoạn 2: bật khi đã chốt tỷ lệ, gói nạp, giá quà
    "vnd_per_xu": 100,          # đề xuất 1 Xu = 100đ (chưa chốt)
    "packs": [20000, 50000, 100000, 200000],
    "bank": {"bank_name": "", "bin": "", "account_no": "", "holder": ""},  # nạp Xu bằng QR chuyển khoản (VietQR) khi chưa có VNPAY
    "topup_day_vnd": 2000000,
    "topup_week_vnd": 5000000,
    "u18_month_vnd": 50000,     # dưới 18 tuổi: tối đa/tháng + phụ huynh xác nhận lần đầu
    "earn_day_cap": 50,         # tổng Xu thưởng tối đa mỗi ngày cho một số điện thoại
    "using_timeout_min": 120,   # voucher bị khoá (USING) quá lâu → cảnh báo + mở lại khi chạy cron
    "gift_thuong": False,       # cho phép mời Mai nước bằng Xu thưởng (mặc định chỉ Xu mua)
    "u18_gifts_day": 2,         # dưới 18 tuổi: tối đa số cốc trả phí mỗi ngày (chương 3)
    "thirst": {"after_min": 10, "gap_min": 1, "every_min": 30},  # Mai "khát nước": nói liên tục 10 phút, nghỉ ≤1 phút, ≤1 lần/30 phút
    # Khuyến mại nạp Xu: đơn nạp TẠO trong thời gian khuyến mại được cộng thêm bonus_pct% số Xu dưới dạng Xu thưởng khi tiền về.
    # Mức thưởng chốt lúc tạo đơn (ghi vào note "bonus=N") nên đổi cài đặt sau đó không làm thay đổi lời hứa với khách.
    "promo": {"on": False, "title": "", "bonus_pct": 0, "min_vnd": 0, "until": ""},
    "earn": {
        "mai_thanks": {"xu": 10, "day": 3, "label": "Mời Mai trà đá / cà phê (Mai tặng lại)"},
        "event_checkin": {"xu": 10, "day": 2, "label": "Check-in tại sự kiện"},
        "building_checkin": {"xu": 5, "day": 1, "label": "Check-in toà nhà bằng tài khoản Xanh24"},
        "profile_complete": {"xu": 20, "once": True, "label": "Hoàn thiện hồ sơ cá nhân"},
    },
}

# Tài liệu 16/12 (chương 3): giai đoạn đầu chỉ Nước lọc (miễn phí) + Trà đá + Cà phê. Bánh quy, Trà sữa để sẵn nhưng TẮT.
# (mã, tên, emoji, giá Xu Go!, câu Mai đáp, đang dùng)
DEFAULT_GIFTS = [
    ("nuoc_loc", "Nước lọc + Tim", "💧", 0, "Cảm ơn bạn, Mai chỉ cần bạn nhớ uống nước cùng Mai là vui rồi.", 1),
    ("tra_da", "Trà đá", "🧊", 50, "Trà đá mát quá, cảm ơn bạn nhé, Mai tỉnh cả người rồi!", 1),
    ("ca_phe", "Cà phê", "☕", 100, "Cà phê ngon quá, Mai có năng lượng nói chuyện tiếp với bạn rồi!", 1),
    ("banh_quy", "Bánh quy", "🍪", 80, "Bánh quy giòn quá, Mai cảm ơn bạn nhiều nha!", 0),
    ("tra_sua", "Trà sữa", "🧋", 150, "Trà sữa luôn sao, Mai vui quá, cảm ơn bạn nhé!", 0),
]
# Voucher Xanh24 (chương 2.2): 50 Xu Go! = 5.000đ, 100 = 10.000đ, 1.000 = 100.000đ, hạn 30 ngày.
# Để TẮT sẵn: chỉ bật khi đã có nơi nhận voucher (quầy / chợ Xanh24). (mã, tên, giá trị đ, Xu Go!, loại nhỏ)
DEFAULT_VOUCHERS = [
    ("v5k", "Voucher Xanh24 5.000đ", 5000, 50, 1),
    ("v10k", "Voucher Xanh24 10.000đ", 10000, 100, 1),
    ("v100k", "Voucher Xanh24 100.000đ", 100000, 1000, 0),
]


class XuError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def enabled():
    return os.environ.get("XANH24_XU", "").strip() == "1"


def init_xu(log=print):
    if not enabled():
        return False
    conn = connect()
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt.strip())
        conn.commit()
        # bảng đã có từ trước (PR 118): thêm cột Xu tặng
        if IS_PG:
            if not conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='xu_wallets' "
                                "AND column_name='xu_qua'").fetchone():
                conn.execute("ALTER TABLE xu_wallets ADD COLUMN IF NOT EXISTS xu_qua BIGINT NOT NULL DEFAULT 0 CHECK (xu_qua >= 0)")
        elif "xu_qua" not in {r[1] for r in conn.execute("PRAGMA table_info(xu_wallets)").fetchall()}:
            conn.execute("ALTER TABLE xu_wallets ADD COLUMN xu_qua INTEGER NOT NULL DEFAULT 0 CHECK (xu_qua >= 0)")
            conn.commit()
        # đơn nạp: số tài khoản riêng của đơn do SePay cấp (JSON, xem _topup_va)
        if IS_PG:
            if not conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='xu_topups' "
                                "AND column_name='va'").fetchone():
                conn.execute("ALTER TABLE xu_topups ADD COLUMN IF NOT EXISTS va TEXT NOT NULL DEFAULT ''")
                conn.commit()
        elif "va" not in {r[1] for r in conn.execute("PRAGMA table_info(xu_topups)").fetchall()}:
            conn.execute("ALTER TABLE xu_topups ADD COLUMN va TEXT NOT NULL DEFAULT ''")
            conn.commit()
        if not conn.execute("SELECT 1 FROM xu_gift_catalog LIMIT 1").fetchone():
            for i, (code, name, emo, cost, line, act) in enumerate(DEFAULT_GIFTS):
                conn.execute("INSERT INTO xu_gift_catalog(code,name,emoji,xu_cost,line,active,sort) VALUES(?,?,?,?,?,?,?)",
                             (code, name, emo, cost, line, act, i))
            conn.commit()
        if not conn.execute("SELECT 1 FROM xu_voucher_catalog LIMIT 1").fetchone():
            for i, (code, name, val, xu, small) in enumerate(DEFAULT_VOUCHERS):
                conn.execute("INSERT INTO xu_voucher_catalog(code,name,value_vnd,min_order_vnd,xu_cost,small,days_valid,per_user_month,note,active,sort) "
                             "VALUES(?,?,?,0,?,?,30,4,'Chỉ dùng trên Xanh24',0,?)", (code, name, val, xu, small, i))
            conn.commit()
    finally:
        conn.close()
    log("  (Túi Xu Go!: đã bật, bảng xu_* sẵn sàng)")
    return True


def cfg():
    c = json.loads(json.dumps(DEFAULT_CFG))
    s = get_setting("xu", {}) or {}
    if isinstance(s, dict):
        for k, v in s.items():
            if k == "earn" and isinstance(v, dict):
                for rk, rv in v.items():
                    if isinstance(rv, dict):
                        c["earn"].setdefault(rk, {}).update(rv)
            elif k == "bank" and isinstance(v, dict):
                c["bank"].update({f: str(v.get(f) or "") for f in c["bank"] if f in v})
            elif k in c:
                c[k] = v
    return c


def today():
    return datetime.now(ICT).strftime("%Y-%m-%d")


def _day_start():
    """Mốc 0 giờ hôm nay theo giờ Việt Nam (epoch)."""
    d = datetime.now(ICT)
    return int(d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def _code(prefix, n):
    return prefix + "".join(secrets.choice(CODE_ALPHA) for _ in range(n))


class tx:
    """Transaction trên kết nối của request (SQLite và Postgres), cùng cách với m4l_service.transaction."""

    def __enter__(self):
        from db import get_db
        self.conn = get_db()
        if IS_PG:
            self._t = self.conn.c.transaction()
            self._t.__enter__()
        else:
            if self.conn.in_transaction:
                self.conn.commit()
            self.conn.execute("BEGIN IMMEDIATE")
        return self.conn

    def __exit__(self, et, e, tb):
        if IS_PG:
            return self._t.__exit__(et, e, tb)
        if et:
            self.conn.rollback()
        else:
            self.conn.commit()
        return False


def _is_dup(e):
    return "unique" in str(e).lower() or "duplicate" in str(e).lower() or type(e).__name__ in ("UniqueViolation", "IntegrityError")


# ---------------------------------------------------------------- lõi số dư + sổ cái
def _wallet(conn, uid):
    r = conn.execute("SELECT * FROM xu_wallets WHERE account_id=?", (uid,)).fetchone()
    if not r:
        t = now()
        try:
            conn.execute("INSERT INTO xu_wallets(account_id, created_at, updated_at) VALUES(?,?,?)", (uid, t, t))
        except Exception as e:
            if not _is_dup(e):
                raise
        r = conn.execute("SELECT * FROM xu_wallets WHERE account_id=?", (uid,)).fetchone()
    return dict(r)


def _apply(conn, uid, mua, thuong, kind, ref_type="", ref_id="", reason="", actor="", op_id=None, qua=0):
    """Cộng/trừ số dư trong transaction đang mở, ghi sổ cái. Thiếu Xu → XuError. Khoá lạc quan theo version.
    Trả (xu_mua, xu_thuong) sau thay đổi; Xu tặng (`qua`) đọc lại bằng _wallet khi cần."""
    for _ in range(4):
        w = _wallet(conn, uid)
        wq = int(w.get("xu_qua") or 0)
        if w["locked"] and (mua < 0 or thuong < 0 or qua < 0):
            raise XuError("Túi Xu đang tạm khoá để kiểm tra, vui lòng liên hệ Xanh24", 423)
        nm, nt, nq = w["xu_mua"] + mua, w["xu_thuong"] + thuong, wq + qua
        if nm < 0 or nt < 0 or nq < 0:
            raise XuError("Không đủ Xu", 409)
        cur = conn.execute("UPDATE xu_wallets SET xu_mua=?, xu_thuong=?, xu_qua=?, version=version+1, updated_at=? WHERE account_id=? AND version=?",
                           (nm, nt, nq, now(), uid, w["version"]))
        if cur.rowcount == 1:
            t = now()
            for bucket, amt, before in (("mua", mua, w["xu_mua"]), ("thuong", thuong, w["xu_thuong"]), ("qua", qua, wq)):
                if amt:
                    conn.execute("INSERT INTO xu_ledger(account_id,bucket,kind,amount,balance_before,balance_after,ref_type,ref_id,reason,op_id,actor,created_at) "
                                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                 (uid, bucket, kind, amt, before, before + amt, ref_type, str(ref_id), reason[:300], op_id, actor[:80], t))
            return nm, nt
    raise XuError("Hệ thống đang bận, vui lòng thử lại", 503)


def _key(idem_key):
    key = re.sub(r"[^0-9A-Za-z:_\-.]", "", str(idem_key or ""))[:80]
    if len(key) < 8:
        raise XuError("Thiếu mã chống lặp (idem_key)")
    return key


def replay(uid, idem_key):
    """Kết quả cũ nếu yêu cầu này (cùng idem_key) đã chạy; None nếu chưa."""
    old = q("SELECT result FROM xu_ops WHERE account_id=? AND idem_key=?", (uid, _key(idem_key)), one=True)
    return dict(json.loads(old["result"] or "{}"), replay=True) if old and old["result"] else None


def run_op(uid, idem_key, kind, fn):
    """Bọc một thao tác trừ/cộng Xu bằng khoá chống lặp: cùng (tài khoản, idem_key) chỉ chạy một lần, lần sau trả kết quả cũ."""
    key = _key(idem_key)
    old = replay(uid, key)
    if old:
        return old
    try:
        with tx() as conn:
            op_id = conn.execute("INSERT INTO xu_ops(account_id, idem_key, kind, created_at) VALUES(?,?,?,?)",
                                 (uid, key, kind, now())).lastrowid
            res = fn(conn, op_id)
            conn.execute("UPDATE xu_ops SET result=? WHERE id=?", (json.dumps(res, ensure_ascii=False), op_id))
    except XuError:
        raise
    except Exception as e:
        if _is_dup(e):  # yêu cầu trùng chạy song song: lấy kết quả của yêu cầu đã thắng
            old = q("SELECT result FROM xu_ops WHERE account_id=? AND idem_key=?", (uid, key), one=True)
            if old and old["result"]:
                return dict(json.loads(old["result"]), replay=True)
            raise XuError("Yêu cầu đang được xử lý, vui lòng đợi", 409)
        raise
    return res


# ---------------------------------------------------------------- kiếm Xu thưởng (việc tốt)
def _phone_key(uid):
    r = q("SELECT phone FROM cms_accounts WHERE id=? AND active=1", (uid,), one=True)
    if not r:
        return None
    d = re.sub(r"\D", "", str(r["phone"] or ""))
    if d.startswith("84"):
        d = "0" + d[2:]
    return d if len(d) >= 9 else ""


def earn(uid, rule, ref, conn=None):
    """Mai tặng Xu thưởng cho một việc tốt. Trả số Xu được cộng (0 nếu hết lượt / không đủ điều kiện).
    Chống nhiều tài khoản: tài khoản phải có số điện thoại; giới hạn ngày tính theo SỐ ĐIỆN THOẠI (mọi tài khoản cùng số dùng chung)."""
    if not enabled() or not uid:
        return 0
    c = cfg()
    r = (c.get("earn") or {}).get(rule)
    if not r or int(r.get("xu") or 0) <= 0:
        return 0
    pk = _phone_key(uid)
    if not pk:
        return 0
    day, xu = today(), int(r["xu"])

    def body(cn):
        if r.get("once"):
            if cn.execute("SELECT 1 FROM xu_earns e JOIN cms_accounts a ON a.id=e.account_id WHERE e.rule=? AND (e.account_id=? OR e.phone_key=?)",
                          (rule, uid, pk)).fetchone():
                return 0
        elif r.get("day"):
            n = cn.execute("SELECT count(*) FROM xu_earns WHERE rule=? AND day=? AND phone_key=?", (rule, day, pk)).fetchone()[0]
            if n >= int(r["day"]):
                return 0
        got = cn.execute("SELECT COALESCE(SUM(xu),0) FROM xu_earns WHERE day=? AND phone_key=?", (day, pk)).fetchone()[0]
        give = min(xu, max(0, int(c.get("earn_day_cap") or 0) - int(got)))
        if give <= 0:
            return 0
        cn.execute("INSERT INTO xu_earns(account_id,rule,ref,xu,day,phone_key,created_at) VALUES(?,?,?,?,?,?,?)",
                   (uid, rule, str(ref)[:120], give, day, pk, now()))
        _apply(cn, uid, 0, give, "earn", "earn", f"{rule}:{ref}", r.get("label", rule), "mai")
        return give

    try:
        if conn is not None:
            return body(conn)
        with tx() as cn:
            return body(cn)
    except Exception as e:
        if _is_dup(e):
            return 0  # cùng việc tốt đã được thưởng
        print(f"  (túi xu earn {rule}: {type(e).__name__}: {e})")
        return 0


def earn_safe(uid, rule, ref):
    """Gọi từ các mô-đun khác (check-in sự kiện…): không bao giờ làm hỏng thao tác chính."""
    try:
        return earn(uid, rule, ref)
    except Exception as e:
        print(f"  (túi xu earn_safe: {type(e).__name__}: {e})")
        return 0


# ---------------------------------------------------------------- Xu Go! tặng chào mừng (chỉ dùng mời Mai)
WELCOME_KEY = "welcome-signup"


def welcome(uid, actor="system"):
    """Tặng Xu chào mừng cho tài khoản mới, MỘT lần cho mỗi tài khoản (khoá chống lặp xu_ops). Trả số Xu đã tặng (0 nếu tắt / đã nhận)."""
    if not enabled() or not uid:
        return 0
    amt = int(cfg().get("welcome_xu") or 0)
    if amt <= 0:
        return 0
    if replay(uid, WELCOME_KEY):
        return 0

    def body(conn, op_id):
        _apply(conn, uid, 0, 0, "welcome", "welcome", "signup", "Quà chào mừng: Xu Go! tặng để mời Mai cốc nước", actor, op_id, qua=amt)
        return {"ok": True, "xu": amt}

    res = run_op(uid, WELCOME_KEY, "welcome", body)
    return 0 if res.get("replay") else int(res.get("xu") or 0)


def welcome_safe(uid):
    """Gọi khi đăng ký: lỗi Túi Xu không bao giờ làm hỏng việc tạo tài khoản."""
    try:
        return welcome(uid)
    except Exception as e:
        print(f"  (túi xu welcome: {type(e).__name__}: {e})")
        return 0


def welcome_backfill(actor, limit=5000):
    """Tặng Xu chào mừng cho tài khoản người dùng (USER, đang hoạt động) đăng ký trước khi có chương trình và chưa nhận."""
    if int(cfg().get("welcome_xu") or 0) <= 0:
        raise XuError("Đang tắt Xu chào mừng (đặt số Xu > 0 ở Cài đặt)", 409)
    rows = q("SELECT a.id FROM cms_accounts a WHERE a.role='USER' AND a.active=1 AND NOT EXISTS "
             "(SELECT 1 FROM xu_ops o WHERE o.account_id=a.id AND o.idem_key=?) ORDER BY a.id LIMIT ?", (WELCOME_KEY, int(limit)))
    n = total = 0
    for r in rows:
        got = welcome(r["id"], actor)
        if got:
            n, total = n + 1, total + got
    return {"accounts": n, "xu": total}


# ---------------------------------------------------------------- tặng quà cho Mai
def gift_catalog(active_only=True, with_paid=True):
    rows = [dict(r) for r in q("SELECT code,name,emoji,xu_cost,line,active,sort FROM xu_gift_catalog ORDER BY sort, id")]
    if active_only:
        rows = [r for r in rows if r["active"]]
    if not with_paid:
        rows = [r for r in rows if not r["xu_cost"]]
    return rows


def _chat_msg(uid, token, mid):
    r = q("SELECT * FROM x24_guest_chats WHERE token=?", (token,), one=True)
    if not r or r["account_id"] != uid:
        raise XuError("Không tìm thấy cuộc trò chuyện của bạn", 404)
    try:
        msgs = json.loads(r["msgs"] or "[]")
    except ValueError:
        msgs = []
    m = next((x for x in msgs if isinstance(x, dict) and x.get("id") and x.get("id") == mid), None)
    if not m:
        raise XuError("Không tìm thấy câu trả lời", 404)
    if m.get("k") not in GIFT_KINDS or not m.get("a"):
        raise XuError("Chỉ tặng quà sau khi Mai đã giúp được bạn", 409)
    if (m.get("t") or 0) < now() - GIFT_WINDOW:
        raise XuError("Câu trả lời này đã quá lâu", 409)
    return r, msgs, m


def thanked(token):
    """Các câu trả lời trong cuộc trò chuyện đã được cảm ơn (để trang điện thoại ẩn nút)."""
    if not enabled():
        return {}
    return {r["msg_id"]: r["emoji"] or "💚" for r in q("SELECT g.msg_id, c.emoji FROM xu_gifts g LEFT JOIN xu_gift_catalog c ON c.code=g.gift_code "
                                                       "WHERE g.chat_token=?", (token,))}


def gift(uid, token, mid, gift_code, board, idem):
    """Luồng 2: người dùng chọn quà sau khi Mai giúp xong. Quà có giá trừ Xu tặng trước, rồi (nếu bật) Xu thưởng, rồi Xu mua.
    Mai tặng lại Xu thưởng chỉ khi có phần trả bằng Xu thưởng / Xu mua (Xu tặng không đổi được thành Xu khác)."""
    if not enabled():
        raise XuError("Túi Xu chưa bật", 404)
    old = replay(uid, idem)  # gửi trùng: trả lại kết quả cũ trước mọi kiểm tra khác
    if old:
        return old
    mid = re.sub(r"[^0-9a-f]", "", str(mid or ""))[:16]
    if not mid:
        raise XuError("Thiếu câu trả lời")
    _chat_msg(uid, token, mid)
    it = q("SELECT * FROM xu_gift_catalog WHERE code=? AND active=1", (str(gift_code or ""),), one=True)
    if not it:
        raise XuError("Không có món quà này", 404)
    if q("SELECT 1 FROM xu_gifts WHERE chat_token=? AND msg_id=?", (token, mid), one=True):
        raise XuError("Bạn đã cảm ơn Mai cho câu trả lời này rồi", 409)

    cost = int(it["xu_cost"] or 0)
    c = cfg()
    if cost:
        age = _age(uid)
        if age is not None and age < 18:
            n = (q("SELECT COUNT(*) n FROM xu_gifts WHERE account_id=? AND xu_cost>0 AND created_at>=?", (uid, _day_start()), one=True) or {"n": 0})["n"]
            if n >= int(c.get("u18_gifts_day") or 0):
                raise XuError("Hôm nay bạn đã mời Mai đủ rồi. Bạn vẫn có thể mời Mai nước lọc nhé!", 409)

    def body(conn, op_id):
        qq = 0
        if cost:
            w = _wallet(conn, uid)
            qq = min(int(w.get("xu_qua") or 0), cost)
            t = min(int(w["xu_thuong"]), cost - qq) if c.get("gift_thuong") else 0
            _apply(conn, uid, -(cost - qq - t), -t, "gift", "gift", it["code"], f"Mời Mai {it['name']}", "user", op_id, qua=-qq)
        conn.execute("INSERT INTO xu_gifts(account_id,gift_code,xu_cost,line,chat_token,msg_id,board,created_at) VALUES(?,?,?,?,?,?,?,?)",
                     (uid, it["code"], cost, it["line"], token, mid, 1 if board else 0, now()))
        if board:
            _wallet(conn, uid)
            conn.execute("UPDATE xu_wallets SET board_ok=1 WHERE account_id=?", (uid,))
        # Mai tặng lại Xu Go! chỉ khi được mời đồ có giá (nước lọc miễn phí không kèm Xu, tránh bấm liên tục để kiếm Xu)
        reward = earn(uid, "mai_thanks", f"{token}:{mid}", conn=conn) if cost > qq else 0
        w = _wallet(conn, uid)
        return {"ok": True, "gift": {"code": it["code"], "name": it["name"], "emoji": it["emoji"]}, "line": it["line"],
                "reward": reward, "xu_mua": w["xu_mua"], "xu_thuong": w["xu_thuong"], "xu_qua": int(w.get("xu_qua") or 0)}

    return run_op(uid, idem, "gift", body)


def board(limit=20):
    """Bạn thân của Mai: chỉ tên gọi + quà + lời cảm ơn, KHÔNG có số Xu / số tiền; chỉ người đã đồng ý hiện tên."""
    out = []
    for r in q("SELECT g.gift_code, g.line, g.created_at, a.full_name, a.username, c.name, c.emoji FROM xu_gifts g "
               "JOIN cms_accounts a ON a.id=g.account_id LEFT JOIN xu_gift_catalog c ON c.code=g.gift_code "
               "WHERE g.board=1 ORDER BY g.id DESC LIMIT ?", (int(limit),)):
        full = re.sub(r"\s+", " ", str(r["full_name"] or "")).strip()
        out.append({"name": full.split(" ")[-1] if full else str(r["username"] or "")[:1] + "***", "gift": r["name"] or r["gift_code"],
                    "emoji": r["emoji"] or "", "line": r["line"] or "", "at": r["created_at"]})
    return out


# ---------------------------------------------------------------- voucher
def voucher_catalog(active_only=True):
    rows = [dict(r) for r in q("SELECT * FROM xu_voucher_catalog ORDER BY sort, id")]
    return [r for r in rows if r["active"]] if active_only else rows


def _split_cost(w, cost, small):
    """Luồng 3: trừ Xu thưởng trước, rồi Xu mua. Voucher không phải loại nhỏ chỉ trả bằng Xu mua."""
    t = min(w["xu_thuong"], cost) if small else 0
    m = cost - t
    if m > w["xu_mua"]:
        raise XuError("Không đủ Xu" + ("" if small else " mua (voucher này không dùng Xu thưởng)"), 409)
    return t, m


def redeem(uid, catalog_code, idem):
    if not enabled():
        raise XuError("Túi Xu chưa bật", 404)
    old = replay(uid, idem)
    if old:
        return old

    def body(conn, op_id):
        it = conn.execute("SELECT * FROM xu_voucher_catalog WHERE code=? AND active=1", (str(catalog_code or ""),)).fetchone()
        if not it:
            raise XuError("Voucher không còn", 404)
        it = dict(it)
        if it["stock"] is not None and it["stock"] <= 0:
            raise XuError("Voucher đã hết lượt đổi", 409)
        if conn.execute("SELECT 1 FROM xu_vouchers WHERE account_id=? AND catalog_code=? AND status IN ('ACTIVE','USING') AND expires_at>?",
                        (uid, it["code"], now())).fetchone():
            raise XuError("Bạn đang có voucher này chưa dùng", 409)
        month0 = int(datetime.now(ICT).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
        n = conn.execute("SELECT count(*) FROM xu_vouchers WHERE account_id=? AND catalog_code=? AND created_at>=?",
                         (uid, it["code"], month0)).fetchone()[0]
        if n >= int(it["per_user_month"] or 1):
            raise XuError("Bạn đã đổi đủ số lần cho phép trong tháng", 409)
        w = _wallet(conn, uid)
        t, m = _split_cost(w, int(it["xu_cost"]), bool(it["small"]))
        code = _code("XV", 8)
        _apply(conn, uid, -m, -t, "redeem", "voucher", code, f"Đổi voucher {it['name']} (thưởng {t}, mua {m})", "user", op_id)
        if it["stock"] is not None:
            cur = conn.execute("UPDATE xu_voucher_catalog SET stock=stock-1 WHERE id=? AND stock>0", (it["id"],))
            if cur.rowcount != 1:
                raise XuError("Voucher đã hết lượt đổi", 409)
        exp = now() + int(it["days_valid"] or 30) * 86400
        vid = conn.execute("INSERT INTO xu_vouchers(code,account_id,catalog_code,name,value_vnd,min_order_vnd,expires_at,status,source,spent_thuong,spent_mua,created_at) "
                           "VALUES(?,?,?,?,?,?,?,'ACTIVE','redeem',?,?,?)",
                           (code, uid, it["code"], it["name"], it["value_vnd"], it["min_order_vnd"], exp, t, m, now())).lastrowid
        conn.execute("INSERT INTO xu_voucher_events(voucher_id,action,actor,created_at) VALUES(?,?,?,?)", (vid, "issue", "user", now()))
        w = _wallet(conn, uid)
        return {"ok": True, "voucher": {"code": code, "name": it["name"], "value_vnd": it["value_vnd"], "min_order_vnd": it["min_order_vnd"],
                                        "expires_at": exp, "spent_thuong": t, "spent_mua": m},
                "xu_mua": w["xu_mua"], "xu_thuong": w["xu_thuong"]}

    return run_op(uid, idem, "redeem", body)


def _voucher(conn, code):
    r = conn.execute("SELECT * FROM xu_vouchers WHERE code=?", (str(code or "").strip().upper(),)).fetchone()
    if not r:
        raise XuError("Không tìm thấy voucher", 404)
    return dict(r)


def voucher_check(code, order_amount=None, owner=None):
    with tx() as conn:
        v = _voucher(conn, code)
    if owner is not None and v["account_id"] != owner:
        raise XuError("Voucher không thuộc tài khoản này", 403)
    problem = ""
    if v["status"] != "ACTIVE":
        problem = {"USING": "Voucher đang được dùng cho một đơn khác", "USED": "Voucher đã dùng", "EXPIRED": "Voucher đã hết hạn"}.get(v["status"], "Voucher không dùng được")
    elif v["expires_at"] <= now():
        problem = "Voucher đã hết hạn"
    elif order_amount is not None and int(order_amount) < int(v["min_order_vnd"] or 0):
        problem = f"Đơn tối thiểu {v['min_order_vnd']:,}đ".replace(",", ".")
    return v, problem


def voucher_lock(code, order_ref, order_amount, owner, actor):
    """Luồng 4: khoá voucher (ACTIVE → USING) trước khi tạo đơn. Chỉ một đơn giữ được voucher."""
    order_ref = str(order_ref or "").strip()[:60]
    if not order_ref:
        raise XuError("Thiếu mã đơn hàng")
    v, problem = voucher_check(code, order_amount, owner)
    if problem:
        raise XuError(problem, 409)
    with tx() as conn:
        cur = conn.execute("UPDATE xu_vouchers SET status='USING', lock_ref=?, locked_at=? WHERE id=? AND status='ACTIVE' AND expires_at>?",
                           (order_ref, now(), v["id"], now()))
        if cur.rowcount != 1:
            raise XuError("Voucher vừa được dùng cho đơn khác", 409)
        conn.execute("INSERT INTO xu_voucher_events(voucher_id,action,order_ref,actor,created_at) VALUES(?,?,?,?,?)", (v["id"], "lock", order_ref, actor, now()))
    return {"ok": True, "code": v["code"], "value_vnd": v["value_vnd"], "status": "USING"}


def voucher_finish(code, order_ref, paid, actor):
    """Thanh toán thành công → USED; thất bại / huỷ → mở lại ACTIVE. Phải đúng mã đơn đang giữ voucher."""
    order_ref = str(order_ref or "").strip()[:60]
    with tx() as conn:
        v = _voucher(conn, code)
        if v["status"] != "USING" or v["lock_ref"] != order_ref:
            raise XuError("Voucher không do đơn này giữ", 409)
        if paid:
            conn.execute("UPDATE xu_vouchers SET status='USED', used_at=? WHERE id=? AND status='USING'", (now(), v["id"]))
        else:
            conn.execute("UPDATE xu_vouchers SET status='ACTIVE', lock_ref='', locked_at=NULL WHERE id=? AND status='USING'", (v["id"],))
        conn.execute("INSERT INTO xu_voucher_events(voucher_id,action,order_ref,actor,created_at) VALUES(?,?,?,?,?)",
                     (v["id"], "use" if paid else "unlock", order_ref, actor, now()))
    return {"ok": True, "code": v["code"], "status": "USED" if paid else "ACTIVE"}


# ---------------------------------------------------------------- nạp Xu (Giai đoạn 2, mặc định tắt)
def _age(uid):
    r = q("SELECT birth_date FROM cms_accounts WHERE id=?", (uid,), one=True)
    try:
        b = date.fromisoformat(str(r["birth_date"] or "")[:10])
    except (TypeError, ValueError):
        return None
    t = date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def promo_now(c=None):
    """Khuyến mại nạp Xu đang chạy (hoặc None). until = 'YYYY-MM-DD' (hết ngày đó, giờ VN); trống = chưa đặt hạn."""
    c = c or cfg()
    p = c.get("promo") or {}
    pct = int(p.get("bonus_pct") or 0)
    if not p.get("on") or pct <= 0:
        return None
    until = str(p.get("until") or "")[:10]
    if until:
        try:
            end = datetime.strptime(until, "%Y-%m-%d").replace(tzinfo=ICT) + timedelta(days=1)
        except ValueError:
            return None
        if datetime.now(ICT) >= end:
            return None
    return {"title": str(p.get("title") or "")[:80], "bonus_pct": pct, "min_vnd": int(p.get("min_vnd") or 0), "until": until}


def promo_bonus(xu_amount, amount_vnd, c=None):
    p = promo_now(c)
    if not p or int(amount_vnd) < p["min_vnd"]:
        return 0
    return int(xu_amount) * p["bonus_pct"] // 100


def _note_bonus(note):
    m = re.search(r"bonus=(\d+)", str(note or ""))
    return int(m.group(1)) if m else 0


def topup_create(uid, amount_vnd, idem):
    """Luồng 1, bước 1–3: tạo đơn PENDING (mã XU…) và QR VNPAY điền sẵn số tiền + mã đơn."""
    c = cfg()
    if not enabled() or not c.get("topup_on"):
        raise XuError("Nạp Xu chưa mở", 404)
    try:
        amount = int(amount_vnd)
    except (TypeError, ValueError):
        raise XuError("Số tiền không hợp lệ")
    if amount not in [int(x) for x in c.get("packs") or []]:
        raise XuError("Hãy chọn một gói nạp")
    rate = int(c.get("vnd_per_xu") or 0)
    if rate <= 0:
        raise XuError("Chưa cấu hình tỷ lệ quy đổi", 503)
    age = _age(uid)
    if age is None:
        raise XuError("Vui lòng cập nhật ngày sinh trong hồ sơ trước khi nạp Xu lần đầu", 409)
    w = q("SELECT * FROM xu_wallets WHERE account_id=?", (uid,), one=True)
    t, d0 = now(), datetime.now(ICT)
    day0 = int(d0.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())

    def paid_since(ts):
        return int(q("SELECT COALESCE(SUM(amount_vnd),0) s FROM xu_topups WHERE account_id=? AND status IN ('PAID','PENDING') AND created_at>=?",
                     (uid, ts), one=True)["s"])
    if age < 18:
        if not (w and w["parent_ok"]):
            raise XuError("Bạn dưới 18 tuổi: lần nạp đầu cần phụ huynh xác nhận. Liên hệ Xanh24 để được hướng dẫn.", 409)
        month0 = int(d0.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
        if paid_since(month0) + amount > int(c.get("u18_month_vnd") or 0):
            raise XuError(f"Bạn dưới 18 tuổi: giới hạn nạp {int(c.get('u18_month_vnd') or 0):,}đ/tháng".replace(",", "."), 409)
    if paid_since(day0) + amount > int(c.get("topup_day_vnd") or 0) or paid_since(t - 7 * 86400) + amount > int(c.get("topup_week_vnd") or 0):
        raise XuError("Vượt giới hạn nạp theo ngày / tuần", 409)
    provider = pay_channel(c)[0]
    if not provider:
        raise XuError("Cổng thanh toán chưa sẵn sàng", 503)
    pending = q("SELECT COUNT(*) n FROM xu_topups WHERE account_id=? AND status='PENDING'", (uid,), one=True)["n"]
    if int(pending) >= 3:
        raise XuError("Bạn đang có 3 đơn nạp chờ thanh toán. Hãy chuyển khoản đơn cũ hoặc đợi Xanh24 xử lý.", 409)

    def body(conn, op_id):
        code = _code("XU", 7)
        bonus = promo_bonus(amount // rate, amount, c)
        conn.execute("INSERT INTO xu_topups(code,account_id,amount_vnd,xu_amount,provider,status,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                     (code, uid, amount, amount // rate, provider, "PENDING", f"bonus={bonus}" if bonus else "", now(), now()))
        return {"ok": True, "code": code, "amount_vnd": amount, "xu_amount": amount // rate, "bonus_xu": bonus, "provider": provider}

    res = run_op(uid, idem, "topup", body)
    res.update(topup_pay(res["code"], res["amount_vnd"]))
    return res


def pay_channel(c=None):
    """Kênh nhận tiền nạp Xu: VNPAY-QR điểm thu (khi đã bật) hoặc QR chuyển khoản VietQR tới tài khoản công ty (Cài đặt → Tài khoản nhận)."""
    c = c or cfg()
    v = get_setting("vnpay_qr", {}) or {}
    if v.get("on") and v.get("payload"):
        return "vnpayqr", v
    b = c.get("bank") or {}
    if b.get("bin") and b.get("account_no"):
        return "bank", b
    return "", {}


def topup_pay(code, amount):
    """Thông tin trả tiền của một đơn đang chờ. auto=True: đơn có số tài khoản riêng của SePay nên tiền về là Xu tự cộng.
    SePay không báo tiền vào thẳng tài khoản chính (đơn thật 26/12/2026), nên không xin được số riêng thì phải xác nhận tay."""
    prov, pay = pay_channel()
    if not prov:
        return {}
    va = _topup_va(code, pay) if prov == "bank" else None
    if va:
        pay = {"bin": pay["bin"], "bank_name": va.get("bank") or pay.get("bank_name", ""), "account_no": va["va"], "holder": va.get("holder") or pay.get("holder", "")}
    return {**topup_qr(prov, pay, amount, code), "auto": bool(va)}


_VA_DOWN = [0.0]  # SePay vừa lỗi: nghỉ một phút, khách không phải chờ lỗi lại ở mỗi lần mở đơn


def _va_gateway(pay):
    from partner_payments.sepay import BIDV_BIN, SepayVA
    gw = SepayVA()
    # chỉ dùng khi tài khoản nhận Xu chính là tài khoản đã nối SePay, để tiền không sang tài khoản khác
    same = str(pay.get("bin")) == BIDV_BIN and gw.acct_no and re.sub(r"\D", "", str(pay.get("account_no") or "")) == gw.acct_no
    return gw if gw.enabled() and same else None


def _va_info(raw):
    """JSON ở xu_topups.va → dict khi còn hạn ít nhất 5 phút, không thì None."""
    try:
        info = json.loads(raw or "{}")
        exp = datetime.fromisoformat(str(info.get("exp") or "").replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    if exp.tzinfo is None:  # SePay trả giờ Việt Nam không kèm múi giờ
        exp = exp.replace(tzinfo=ICT)
    return info if info.get("va") and exp > datetime.now(ICT) + timedelta(minutes=5) else None


def _topup_va(code, pay):
    """Số tài khoản riêng (VA khớp đúng số tiền) của đơn: còn hạn thì dùng lại, hết hạn thì xin số mới. None: dùng QR chuyển khoản thường."""
    from partner_payments.base import GatewayError, PaymentRequest
    gw = _va_gateway(pay)
    r = q("SELECT amount_vnd, status, va FROM xu_topups WHERE code=?", (code,), one=True) if gw else None
    if not r or r["status"] != "PENDING":
        return None
    info = _va_info(r["va"])
    if info or time.time() < _VA_DOWN[0]:
        return info
    try:
        link = gw.create_payment(PaymentRequest(txn_ref=code + secrets.token_hex(3).upper(), order_code=code, amount_vnd=int(r["amount_vnd"]),
                                                description=f"Nap Xu {code}", return_url="", ipn_url=""))
    except GatewayError as e:
        _VA_DOWN[0] = time.time() + 60
        print(f"  (nạp Xu: chưa xin được số tài khoản riêng cho {code}: {e})")
        return None
    x = link.extra
    info = {"va": x["va_number"], "holder": x["account_holder"], "bank": x["bank_name"], "exp": x["expired_at"], "ba": x["ba"], "oid": x["sepay_order_id"]}
    with tx() as conn:
        won = conn.execute("UPDATE xu_topups SET va=? WHERE code=? AND status='PENDING' AND va=?", (json.dumps(info), code, r["va"])).rowcount == 1
    if won:
        return info
    _va_cancel(info)  # hai lần mở cùng lúc, hoặc đơn vừa xong: chỉ giữ một số tài khoản cho mỗi đơn
    r = q("SELECT va FROM xu_topups WHERE code=? AND status='PENDING'", (code,), one=True)
    return _va_info(r["va"]) if r else None


def _va_cancel(info):
    from partner_payments.sepay import SepayVA
    gw = SepayVA()
    if not (gw.enabled() and info.get("oid")):
        return
    try:
        gw.cancel(info.get("ba"), info["oid"])
    except Exception as e:
        print(f"  (nạp Xu: chưa đóng được số tài khoản riêng: {e})")


def topup_va_close(code):
    """Đơn đã huỷ hoặc đã xác nhận tay: đóng số tài khoản riêng để khách không chuyển nhầm thêm lần nữa."""
    r = q("SELECT va FROM xu_topups WHERE code=?", (str(code or "").upper(),), one=True)
    info = _va_info(r["va"]) if r else None
    if info:
        _va_cancel(info)


def topup_code_of_va(number):
    """Mã đơn theo số tài khoản riêng: ngân hàng của khách có thể cắt mất nội dung chuyển khoản."""
    number = re.sub(r"[^A-Z0-9]", "", str(number or "").upper())
    if len(number) < 8:
        return ""
    r = q("SELECT code FROM xu_topups WHERE va LIKE ? ORDER BY id DESC LIMIT 1", (f'%"va": "{number}"%',), one=True)
    return r["code"] if r else ""


def topup_qr(provider, pay, amount, code):
    """QR có sẵn số tiền + nội dung = mã đơn (trình duyệt tự vẽ từ ma trận, không gửi số tài khoản ra dịch vụ ngoài)."""
    import go_qr
    if provider == "vnpayqr":
        from partner_payments.vnpayqr import build_dynamic
        return {"qr": {"m": go_qr.encode(build_dynamic(pay["payload"], amount, code), max_len=300)}, "transfer_content": code}
    from partner_payments.vietqr import build_payload
    from bank_apps import pay_fields
    return {"qr": {"m": go_qr.encode(build_payload(pay["bin"], pay["account_no"], amount, code), max_len=300)}, "transfer_content": code,
            "bank": {"bank_name": pay.get("bank_name", ""), "account_no": pay.get("account_no", ""), "holder": pay.get("holder", "")},
            "dl": pay_fields(pay["bin"], pay["account_no"], amount, code, pay.get("holder", ""))}  # "Thanh toán ngay": mở app ngân hàng tự điền


def topup_view(uid, code, qr=True):
    """Đơn nạp của đúng chủ đơn, cho người thân mở để trả hộ (pay_ask). None: không có đơn."""
    r = q("SELECT code, amount_vnd, xu_amount, status FROM xu_topups WHERE code=? AND account_id=?", (str(code or "").upper(), uid), one=True)
    if not r:
        return None
    out = {"code": r["code"], "amount_vnd": r["amount_vnd"], "xu_amount": r["xu_amount"],
           "status": {"PENDING": "pending", "PAID": "paid"}.get(r["status"], "off")}
    if qr and out["status"] == "pending":
        out.update(topup_pay(r["code"], r["amount_vnd"]))
    return out


USER_CANCEL = "khach-huy"
AUTO_CANCEL = "qua-han"
STALE_H = 24


def close_stale_topups():
    """Đóng đơn nạp chờ quá 24 giờ. Đơn còn số tài khoản riêng đang nhận tiền thì để đêm sau. Tiền về muộn vẫn được cộng (settle_topup)."""
    n = 0
    for r in q("SELECT id, note, va FROM xu_topups WHERE status='PENDING' AND created_at<?", (now() - STALE_H * 3600,)):
        if _va_info(r["va"]):
            continue
        with tx() as conn:
            n += conn.execute("UPDATE xu_topups SET status='CANCELLED', note=?, updated_at=? WHERE id=? AND status='PENDING'",
                              ((str(r["note"] or "") + " " + AUTO_CANCEL).strip(), now(), r["id"])).rowcount
    return n


def topup_cancel(uid, code):
    """Khách tự huỷ đơn nạp chưa chuyển tiền của mình. False: không có đơn đang chờ nào như vậy (đã trả, đã huỷ, của người khác)."""
    with tx() as conn:
        r = conn.execute("SELECT id, note FROM xu_topups WHERE code=? AND account_id=? AND status='PENDING'", (str(code or "").upper(), uid)).fetchone()
        if not r:
            return False
        note = (str(r["note"] or "") + " " + USER_CANCEL).strip()  # giữ bonus=… để tiền về muộn vẫn cộng đúng khuyến mại
        return conn.execute("UPDATE xu_topups SET status='CANCELLED', note=?, updated_at=? WHERE id=? AND status='PENDING'", (note, now(), r["id"])).rowcount == 1


class _Changed(Exception):
    pass


def settle_topup(code, amount_vnd, txn_id, actor, _retry=True):
    """Luồng 1, bước 4–6: tiền về đã xác thực → PAID + cộng Xu mua trong MỘT transaction. Gửi trùng → 'duplicate'.
    Trả 'ok' | 'duplicate' | 'not_found' | 'bad_amount' | 'bad_status'."""
    txn_id = str(txn_id or "").strip()[:100]
    if not enabled() or not txn_id:
        return "not_found"
    try:
        with tx() as conn:
            r = conn.execute("SELECT * FROM xu_topups WHERE code=?", (str(code or "").upper(),)).fetchone()
            if not r:
                return "not_found"
            r = dict(r)
            if r["status"] == "PAID":
                return "duplicate"
            # khách huỷ, hoặc đơn tự đóng vì quá hạn, rồi vẫn chuyển (ảnh QR đã lưu): tiền về thật thì vẫn cộng
            late = r["status"] == "CANCELLED" and any(m in str(r.get("note") or "").split() for m in (USER_CANCEL, AUTO_CANCEL))
            if r["status"] != "PENDING" and not late:
                return "bad_status"
            if int(amount_vnd) != r["amount_vnd"]:
                return "bad_amount"
            if conn.execute("SELECT 1 FROM xu_topups WHERE provider_txn_id=?", (txn_id,)).fetchone():
                return "duplicate"
            cur = conn.execute("UPDATE xu_topups SET status='PAID', provider_txn_id=?, paid_at=?, updated_at=? WHERE id=? AND status=?",
                               (txn_id, now(), now(), r["id"], r["status"]))
            if cur.rowcount != 1:  # đơn vừa đổi trạng thái (đang được đóng, hoặc lượt báo khác vừa cộng): đọc lại một lần
                raise _Changed()
            bonus = _note_bonus(r.get("note"))
            _apply(conn, r["account_id"], r["xu_amount"], bonus, "topup", "topup", r["code"],
                   f"Nạp {r['amount_vnd']}đ ({txn_id})" + (f" + khuyến mại {bonus} Xu thưởng" if bonus else ""), actor)
    except _Changed:
        return settle_topup(code, amount_vnd, txn_id, actor, False) if _retry else "bad_status"
    except Exception as e:
        if _is_dup(e):
            return "duplicate"
        raise
    return "ok"


# ---------------------------------------------------------------- đối soát cuối ngày (chỉ cảnh báo)
def _alert(day, kind, ref, detail):
    try:
        with tx() as conn:
            conn.execute("INSERT INTO xu_alerts(day,kind,ref,detail,resolved,created_at) VALUES(?,?,?,?,0,?)",
                         (day, kind, str(ref), detail[:500], now()))
        return 1
    except Exception as e:
        if _is_dup(e):
            return 0
        raise


def recon():
    """Kiểm tra (mục 15): Xu cộng − Xu trừ = số dư; mỗi đơn nạp PAID có đúng một dòng cộng Xu bằng số Xu của đơn;
    không có dòng nạp cho đơn chưa PAID; voucher kẹt ở USING quá lâu. Không sửa số liệu."""
    day, new, checks = today(), 0, {}
    sums = {}
    for r in q("SELECT account_id, bucket, COALESCE(SUM(amount),0) s FROM xu_ledger GROUP BY account_id, bucket"):
        sums[(r["account_id"], r["bucket"])] = int(r["s"])
    ws = q("SELECT account_id, xu_mua, xu_thuong, xu_qua FROM xu_wallets")
    checks["wallets"] = len(ws)
    for w in ws:
        for b, col in (("mua", "xu_mua"), ("thuong", "xu_thuong"), ("qua", "xu_qua")):
            if sums.get((w["account_id"], b), 0) != int(w[col]):
                new += _alert(day, "balance_mismatch", f"{w['account_id']}:{b}",
                              f"Tài khoản {w['account_id']}: sổ cái {b} = {sums.get((w['account_id'], b), 0)}, số dư = {w[col]}")
    led = {}
    for r in q("SELECT ref_id, COUNT(*) n, COALESCE(SUM(amount),0) s FROM xu_ledger WHERE kind='topup' AND bucket='mua' GROUP BY ref_id"):
        led[r["ref_id"]] = (int(r["n"]), int(r["s"]))
    bon = {r["ref_id"]: int(r["s"]) for r in q("SELECT ref_id, COALESCE(SUM(amount),0) s FROM xu_ledger WHERE kind='topup' AND bucket='thuong' GROUP BY ref_id")}
    paid = q("SELECT code, xu_amount, amount_vnd, status, note FROM xu_topups")
    checks["topups_paid_vnd"] = sum(int(p["amount_vnd"]) for p in paid if p["status"] == "PAID")
    for p in paid:
        n, s = led.pop(p["code"], (0, 0))
        if p["status"] == "PAID" and (n != 1 or s != int(p["xu_amount"])):
            new += _alert(day, "topup_mismatch", p["code"], f"Đơn {p['code']} đã PAID nhưng sổ cái có {n} dòng nạp, tổng {s} Xu (đúng: {p['xu_amount']})")
        elif p["status"] == "PAID" and bon.get(p["code"], 0) != _note_bonus(p["note"]):
            new += _alert(day, "topup_mismatch", p["code"], f"Đơn {p['code']}: Xu thưởng khuyến mại trong sổ cái {bon.get(p['code'], 0)}, đúng: {_note_bonus(p['note'])}")
        elif p["status"] != "PAID" and n:
            new += _alert(day, "topup_unpaid_credit", p["code"], f"Đơn {p['code']} ({p['status']}) chưa thanh toán nhưng đã có {s} Xu nạp")
    for ref in led:
        new += _alert(day, "topup_orphan", ref, f"Dòng nạp Xu không có đơn: {ref}")
    lim = now() - int(cfg().get("using_timeout_min") or 120) * 60
    for v in q("SELECT code, lock_ref FROM xu_vouchers WHERE status='USING' AND locked_at < ?", (lim,)):
        new += _alert(day, "voucher_stuck", v["code"], f"Voucher {v['code']} bị khoá cho đơn {v['lock_ref']} quá lâu")
    checks["new_alerts"] = new
    set_setting("xu_recon_last", {"at": now(), **checks})
    return checks


def expire_vouchers():
    with tx() as conn:
        cur = conn.execute("UPDATE xu_vouchers SET status='EXPIRED' WHERE status='ACTIVE' AND expires_at<=?", (now(),))
    return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0


# ---------------------------------------------------------------- dữ liệu cho người dùng
def last_gift(uid, days=7):
    """Mai nhớ lần được mời gần nhất (chương 3.3): để hôm sau Mai nhắc lại."""
    r = q("SELECT g.created_at, g.xu_cost, c.name, c.emoji FROM xu_gifts g LEFT JOIN xu_gift_catalog c ON c.code=g.gift_code "
          "WHERE g.account_id=? AND g.created_at>=? ORDER BY g.id DESC LIMIT 1", (uid, now() - days * 86400), one=True)
    return {"name": r["name"], "emoji": r["emoji"], "at": r["created_at"], "paid": bool(r["xu_cost"])} if r else None


def me(uid):
    c = cfg()
    w = q("SELECT * FROM xu_wallets WHERE account_id=?", (uid,), one=True)
    w = dict(w) if w else {"xu_mua": 0, "xu_thuong": 0, "xu_qua": 0, "board_ok": 0}
    hist = [dict(r) for r in q("SELECT bucket, kind, amount, balance_after, reason, created_at FROM xu_ledger WHERE account_id=? ORDER BY id DESC LIMIT 40", (uid,))]
    vs = [dict(r) for r in q("SELECT code, name, value_vnd, min_order_vnd, expires_at, status, used_at, created_at FROM xu_vouchers "
                             "WHERE account_id=? ORDER BY id DESC LIMIT 30", (uid,))]
    for v in vs:
        if v["status"] == "ACTIVE" and v["expires_at"] <= now():
            v["status"] = "EXPIRED"
    pk = _phone_key(uid)
    day = today()
    used = {r["rule"]: int(r["n"]) for r in q("SELECT rule, COUNT(*) n FROM xu_earns WHERE day=? AND phone_key=? GROUP BY rule", (day, pk or "-"))}
    once = {r["rule"] for r in q("SELECT DISTINCT rule FROM xu_earns WHERE account_id=?", (uid,))}
    earn_list = [{"rule": k, "label": r.get("label", k), "xu": int(r.get("xu") or 0), "once": bool(r.get("once")),
                  "left": (0 if k in once else 1) if r.get("once") else max(0, int(r.get("day") or 0) - used.get(k, 0))}
                 for k, r in (c.get("earn") or {}).items() if int(r.get("xu") or 0) > 0]
    paid_on = bool(c.get("topup_on")) and bool(pay_channel(c)[0])
    pend = [dict(r) for r in q("SELECT code, amount_vnd, xu_amount, status, created_at, paid_at FROM xu_topups WHERE account_id=? "
                               "ORDER BY id DESC LIMIT 10", (uid,))]
    return {"ok": True, "xu_mua": int(w["xu_mua"]), "xu_thuong": int(w["xu_thuong"]), "xu_qua": int(w.get("xu_qua") or 0),
            "board_ok": bool(w.get("board_ok")), "topups": pend,
            "terms": TERMS, "history": hist, "vouchers": vs, "voucher_catalog": [
                {k: v[k] for k in ("code", "name", "value_vnd", "min_order_vnd", "xu_cost", "small", "days_valid", "note")}
                for v in voucher_catalog() if v["stock"] is None or v["stock"] > 0],
            "gifts": gift_catalog(), "gift_thuong": bool(c.get("gift_thuong")), "thirst": c.get("thirst"),
            "last_gift": last_gift(uid), "earn": earn_list, "has_phone": bool(pk),
            "topup": {"on": paid_on, "packs": c.get("packs") if paid_on else [], "vnd_per_xu": c.get("vnd_per_xu") if paid_on else None,
                      "promo": promo_now(c) if paid_on else None}}


# ---------------------------------------------------------------- HTTP
def _uid():
    try:
        import x24_events_auto
        return x24_events_auto.account_id()
    except Exception:
        return None


def _fail(e):
    return jsonify(ok=False, error=str(e)), getattr(e, "status", 400)


def _need():
    if not enabled():
        return None, (jsonify(ok=False, error="Túi Xu chưa bật"), 404)
    uid = _uid()
    if not uid:
        return None, (jsonify(ok=False, error="Vui lòng đăng nhập tài khoản Xanh24"), 401)
    return uid, None


@txu.route("/api/xu/me")
def api_me():
    uid, bad = _need()
    if bad:
        return bad
    r = jsonify(me(uid))
    r.headers["Cache-Control"] = "no-store"
    return r


@txu.route("/api/xu/gift", methods=["POST"])
def api_gift():
    uid, bad = _need()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(gift(uid, str(d.get("token") or ""), d.get("mid"), d.get("gift"), bool(d.get("board")), d.get("idem")))
    except XuError as e:
        return _fail(e)


@txu.route("/api/xu/redeem", methods=["POST"])
def api_redeem():
    uid, bad = _need()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(redeem(uid, d.get("code"), d.get("idem")))
    except XuError as e:
        return _fail(e)


@txu.route("/api/xu/board", methods=["POST"])
def api_board_opt():
    uid, bad = _need()
    if bad:
        return bad
    on = bool((request.get_json(silent=True) or {}).get("on"))
    with tx() as conn:
        _wallet(conn, uid)
        conn.execute("UPDATE xu_wallets SET board_ok=? WHERE account_id=?", (1 if on else 0, uid))
        if not on:  # rút lại đồng ý: ẩn tên khỏi bảng Bạn thân
            conn.execute("UPDATE xu_gifts SET board=0 WHERE account_id=?", (uid,))
    return jsonify(ok=True, board_ok=on)


@txu.route("/api/xu/topup", methods=["POST"])
def api_topup():
    uid, bad = _need()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(topup_create(uid, d.get("amount_vnd"), d.get("idem")))
    except XuError as e:
        return _fail(e)


@txu.route("/api/xu/topup/<code>")
def api_topup_get(code):
    uid, bad = _need()
    if bad:
        return bad
    r = q("SELECT code, amount_vnd, xu_amount, provider, status, created_at, paid_at FROM xu_topups WHERE code=? AND account_id=?", (code.upper(), uid), one=True)
    if not r:
        return jsonify(ok=False, error="Không tìm thấy đơn nạp"), 404
    out = dict(r)
    if out["status"] == "PENDING" and not request.args.get("st"):  # mở lại đơn đang chờ: vẽ lại QR theo kênh nhận tiền hiện tại (st=1: chỉ hỏi trạng thái)
        out.update(topup_pay(out["code"], out["amount_vnd"]))
    resp = jsonify(ok=True, **out)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@txu.route("/api/xu/topup/<code>/cancel", methods=["POST"])
def api_topup_cancel(code):
    uid, bad = _need()
    if bad:
        return bad
    if not topup_cancel(uid, code):
        return jsonify(ok=False, error="Đơn này đã được trả hoặc đã huỷ rồi"), 409
    topup_va_close(code)
    return jsonify(ok=True)


@txu.route("/api/public/xu/board")
def api_board():
    if not enabled():
        return jsonify(items=[])
    return jsonify(items=board())


@txu.route("/api/public/xu/cron", methods=["GET", "POST"])
def api_cron():
    """Chạy mỗi đêm (vercel.json → xu-recon, Bearer CRON_SECRET): đóng voucher, đơn quá hạn, đối soát sổ Xu và SePay, email khi lệch."""
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(ok=False), 401
    if not enabled():
        return jsonify(ok=True, skipped=True)
    import xu_recon
    r = xu_recon.run()
    return jsonify(ok=not r["errors"], **r), 500 if r["errors"] else 200


# ---- quản trị (/admin → Túi Xu)
from auth import audit, require  # noqa: E402


def _admin_name():
    u = getattr(g, "user", None)
    try:
        return str(u["username"]) if u else "admin"
    except (KeyError, IndexError, TypeError):
        return "admin"


def _admin_guard():
    if not enabled():
        return jsonify(ok=False, error="Túi Xu chưa bật (đặt XANH24_XU=1 trên Vercel)", disabled=True), 404
    return None


@txu.route("/api/admin/xu/overview")
@require("users.manage")
def admin_overview():
    bad = _admin_guard()
    if bad:
        return bad
    one = lambda sql, a=(): (q(sql, a, one=True) or {"n": 0})["n"]  # noqa: E731
    stats = {
        "wallets": one("SELECT COUNT(*) n FROM xu_wallets"),
        "xu_mua": one("SELECT COALESCE(SUM(xu_mua),0) n FROM xu_wallets"),
        "xu_thuong": one("SELECT COALESCE(SUM(xu_thuong),0) n FROM xu_wallets"),
        "xu_qua": one("SELECT COALESCE(SUM(xu_qua),0) n FROM xu_wallets"),
        "welcome_accounts": one("SELECT COUNT(*) n FROM xu_ops WHERE idem_key=?", (WELCOME_KEY,)),
        "welcome_missing": one("SELECT COUNT(*) n FROM cms_accounts a WHERE a.role='USER' AND a.active=1 AND NOT EXISTS "
                               "(SELECT 1 FROM xu_ops o WHERE o.account_id=a.id AND o.idem_key=?)", (WELCOME_KEY,)),
        "earned_today": one("SELECT COALESCE(SUM(xu),0) n FROM xu_earns WHERE day=?", (today(),)),
        "gifts_7d": one("SELECT COUNT(*) n FROM xu_gifts WHERE created_at>=?", (now() - 7 * 86400,)),
        "vouchers_active": one("SELECT COUNT(*) n FROM xu_vouchers WHERE status='ACTIVE' AND expires_at>?", (now(),)),
        "topups_pending": one("SELECT COUNT(*) n FROM xu_topups WHERE status='PENDING'"),
        "topup_paid_vnd": one("SELECT COALESCE(SUM(amount_vnd),0) n FROM xu_topups WHERE status='PAID'"),
    }
    alerts = [dict(r) for r in q("SELECT * FROM xu_alerts WHERE resolved=0 ORDER BY id DESC LIMIT 100")]
    prov = pay_channel()[0]
    return jsonify(ok=True, stats=stats, alerts=alerts, cfg=cfg(), recon_last=get_setting("xu_recon_last", None), recon_sepay=get_setting("xu_recon_sepay", None), terms=TERMS,
                   pay_channel=prov, finance=finance())


def finance(days=30):
    """Báo cáo tài chính Túi Xu: phát hành / tiêu theo từng loại Xu (30 ngày + toàn bộ), tiền đã thu, nghĩa vụ còn lại (Xu mua chưa dùng)."""
    since = now() - int(days) * 86400
    flows = {}
    for r in q("SELECT bucket, kind, COALESCE(SUM(CASE WHEN amount>0 THEN amount ELSE 0 END),0) plus, "
               "COALESCE(SUM(CASE WHEN amount<0 THEN -amount ELSE 0 END),0) minus, "
               "COALESCE(SUM(CASE WHEN amount>0 AND created_at>=? THEN amount ELSE 0 END),0) plus_d, "
               "COALESCE(SUM(CASE WHEN amount<0 AND created_at>=? THEN -amount ELSE 0 END),0) minus_d "
               "FROM xu_ledger GROUP BY bucket, kind", (since, since)):
        flows.setdefault(r["bucket"], {})[r["kind"]] = {k: int(r[k]) for k in ("plus", "minus", "plus_d", "minus_d")}
    rate = int(cfg().get("vnd_per_xu") or 100)
    paid = q("SELECT COALESCE(SUM(amount_vnd),0) s, COUNT(*) n FROM xu_topups WHERE status='PAID'", one=True)
    paid_d = q("SELECT COALESCE(SUM(amount_vnd),0) s, COUNT(*) n FROM xu_topups WHERE status='PAID' AND paid_at>=?", (since,), one=True)
    mua = int((q("SELECT COALESCE(SUM(xu_mua),0) n FROM xu_wallets", one=True) or {"n": 0})["n"])
    return {"days": int(days), "flows": flows, "vnd_per_xu": rate, "topup_paid_vnd": int(paid["s"]), "topup_paid_n": int(paid["n"]),
            "topup_paid_vnd_d": int(paid_d["s"]), "topup_paid_n_d": int(paid_d["n"]), "liability_vnd": mua * rate}


@txu.route("/api/admin/xu/config", methods=["PUT"])
@require("users.manage")
def admin_config():
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    c = cfg()
    try:
        for k in ("vnd_per_xu", "topup_day_vnd", "topup_week_vnd", "u18_month_vnd", "earn_day_cap", "using_timeout_min"):
            if k in d:
                c[k] = max(0, int(d[k]))
        if "packs" in d:
            c["packs"] = sorted({int(x) for x in d["packs"] if 1000 <= int(x) <= 10000000})[:8]
        if "welcome_xu" in d:
            c["welcome_xu"] = max(0, min(100000, int(d["welcome_xu"])))
        if isinstance(d.get("bank"), dict):
            from partner_payments.vietqr import resolve_bin
            b = d["bank"]
            acc = re.sub(r"\s", "", str(b.get("account_no") or ""))
            name = str(b.get("bank_name") or "").strip()[:40]
            if acc and not re.fullmatch(r"[0-9A-Za-z]{4,19}", acc):
                return jsonify(ok=False, error="Số tài khoản không hợp lệ"), 400
            bin_ = resolve_bin(name, str(b.get("bin") or "").strip()) if acc else ""
            if acc and not bin_:
                return jsonify(ok=False, error="Không nhận ra ngân hàng: nhập tên viết tắt (BIDV, VCB, MB…) hoặc mã BIN 6 số"), 400
            c["bank"] = {"bank_name": name, "bin": bin_, "account_no": acc, "holder": re.sub(r"\s+", " ", str(b.get("holder") or "")).strip().upper()[:60]}
        if isinstance(d.get("promo"), dict):
            pr = d["promo"]
            until = str(pr.get("until") or "").strip()[:10]
            if until and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until):
                return jsonify(ok=False, error="Hạn khuyến mại dạng YYYY-MM-DD"), 400
            c["promo"] = {"on": bool(pr.get("on")), "title": re.sub(r"\s+", " ", str(pr.get("title") or "")).strip()[:80],
                          "bonus_pct": max(0, min(100, int(pr.get("bonus_pct") or 0))), "min_vnd": max(0, int(pr.get("min_vnd") or 0)), "until": until}
        if "topup_on" in d:
            c["topup_on"] = bool(d["topup_on"])
        if "gift_thuong" in d:
            c["gift_thuong"] = bool(d["gift_thuong"])
        if "u18_gifts_day" in d:
            c["u18_gifts_day"] = max(0, min(20, int(d["u18_gifts_day"])))
        if isinstance(d.get("thirst"), dict):
            for f, lo, hi in (("after_min", 0, 180), ("gap_min", 1, 30), ("every_min", 1, 1440)):
                if f in d["thirst"]:
                    c["thirst"][f] = max(lo, min(hi, int(d["thirst"][f])))
        if isinstance(d.get("earn"), dict):
            for rk, rv in d["earn"].items():
                if rk in c["earn"] and isinstance(rv, dict):
                    for f in ("xu", "day"):
                        if f in rv:
                            c["earn"][rk][f] = max(0, min(1000, int(rv[f])))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Giá trị không hợp lệ"), 400
    if c["topup_on"] and (not c["packs"] or int(c["vnd_per_xu"]) <= 0):
        return jsonify(ok=False, error="Cần tỷ lệ quy đổi và ít nhất một gói nạp trước khi mở nạp Xu"), 400
    if c["topup_on"] and not pay_channel(c)[0]:
        return jsonify(ok=False, error="Cần nhập tài khoản ngân hàng nhận tiền (hoặc bật VNPAY-QR) trước khi mở nạp Xu"), 400
    set_setting("xu", c)
    audit("xu.config", "settings", "xu", {"topup_on": c["topup_on"], "vnd_per_xu": c["vnd_per_xu"], "welcome_xu": c["welcome_xu"],
                                          "bank": (c["bank"].get("bank_name", "") + " ***" + c["bank"].get("account_no", "")[-4:]) if c["bank"].get("account_no") else ""})
    return jsonify(ok=True, cfg=c)


def _catalog_routes(table, fields, label):
    def upsert(code=None):
        bad = _admin_guard()
        if bad:
            return bad
        d = request.get_json(silent=True) or {}
        code = code or re.sub(r"[^a-z0-9_]", "", str(d.get("code") or "").lower())[:30]
        if not code:
            return jsonify(ok=False, error="Thiếu mã"), 400
        vals = {}
        try:
            for f, typ in fields.items():
                if f in d:
                    v = d[f]
                    vals[f] = (None if v in (None, "") else int(v)) if typ == "int?" else int(bool(v)) if typ == "bool" else \
                        max(0, int(v)) if typ == "int" else str(v or "").strip()[:200]
        except (TypeError, ValueError):
            return jsonify(ok=False, error="Giá trị không hợp lệ"), 400
        ex_ = q(f"SELECT id FROM {table} WHERE code=?", (code,), one=True)
        with tx() as conn:
            if ex_:
                if vals:
                    conn.execute(f"UPDATE {table} SET " + ",".join(f"{k}=?" for k in vals) + " WHERE code=?", (*vals.values(), code))
            else:
                if not vals.get("name"):
                    return jsonify(ok=False, error="Thiếu tên"), 400
                if table == "xu_voucher_catalog" and (not vals.get("value_vnd") or not vals.get("xu_cost")):
                    return jsonify(ok=False, error="Cần giá trị voucher và số Xu đổi"), 400
                cols = ["code"] + list(vals)
                conn.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", (code, *vals.values()))
        audit(f"xu.{label}_save", table, code, vals)
        return jsonify(ok=True, code=code)
    return upsert


_gift_save = _catalog_routes("xu_gift_catalog", {"name": "str", "emoji": "str", "xu_cost": "int", "line": "str", "active": "bool", "sort": "int"}, "gift")
_voucher_save = _catalog_routes("xu_voucher_catalog", {"name": "str", "value_vnd": "int", "min_order_vnd": "int", "xu_cost": "int", "small": "bool",
                                                       "days_valid": "int", "per_user_month": "int", "stock": "int?", "note": "str",
                                                       "active": "bool", "sort": "int"}, "voucher")


@txu.route("/api/admin/xu/catalog")
@require("users.manage")
def admin_catalog():
    bad = _admin_guard()
    if bad:
        return bad
    return jsonify(ok=True, gifts=gift_catalog(active_only=False), vouchers=voucher_catalog(active_only=False))


@txu.route("/api/admin/xu/gifts", methods=["POST"])
@txu.route("/api/admin/xu/gifts/<code>", methods=["PUT"])
@require("users.manage")
def admin_gift_save(code=None):
    return _gift_save(code)


@txu.route("/api/admin/xu/vouchers", methods=["POST"])
@txu.route("/api/admin/xu/vouchers/<code>", methods=["PUT"])
@require("users.manage")
def admin_voucher_save(code=None):
    return _voucher_save(code)


_ACC_COLS = "id, username, full_name, phone, email, role, active, created_at, last_login"


def _find_accounts(s, limit=20):
    """Mọi tài khoản khớp: mã (số ngắn) / tên đăng nhập / SĐT / email. Một SĐT hay email có thể gắn với nhiều tài khoản
    (khách đăng ký nhiều lần) nên KHÔNG được lặng lẽ chọn tài khoản đầu tiên. Tên đăng nhập trùng khớp đứng đầu."""
    s = str(s or "").strip()
    if not s:
        return []
    if s.isdigit() and len(s) < 9:
        rows = q(f"SELECT {_ACC_COLS} FROM cms_accounts WHERE id=?", (int(s),))
    else:
        rows = q(f"SELECT {_ACC_COLS} FROM cms_accounts WHERE username=? OR phone=? OR LOWER(email)=LOWER(?) ORDER BY id DESC LIMIT ?",
                 (s, s, s, int(limit)))
    out = [dict(r) for r in rows]
    out.sort(key=lambda a: 0 if a.get("username") == s else 1)
    return out


def _find_account(s):
    """Đúng MỘT tài khoản, hoặc None. Trùng nhiều tài khoản thì chỉ nhận khi gõ đúng tên đăng nhập / mã; xem _ambiguous()."""
    acc = _find_accounts(s)
    if len(acc) == 1 or (acc and acc[0].get("username") == str(s or "").strip()):
        return acc[0]
    return None


def _ambiguous(s):
    """Trả lỗi 409 liệt kê các tài khoản trùng SĐT/email để admin gõ lại tên đăng nhập hoặc mã."""
    acc = _find_accounts(s)
    if len(acc) < 2:
        return jsonify(ok=False, error="Không tìm thấy tài khoản"), 404
    names = ", ".join(f"{a['username']} (mã {a['id']})" for a in acc[:6])
    return jsonify(ok=False, error=f"Có {len(acc)} tài khoản dùng chung SĐT/email này: {names}. Nhập tên đăng nhập hoặc mã tài khoản.",
                   matches=[{"id": a["id"], "username": a["username"]} for a in acc]), 409


def _with_wallets(accs):
    out = []
    for a in accs:
        w = q("SELECT xu_mua, xu_thuong, xu_qua, locked FROM xu_wallets WHERE account_id=?", (a["id"],), one=True)
        a = dict(a)
        a.update({"xu_mua": 0, "xu_thuong": 0, "xu_qua": 0, "locked": 0} if not w else dict(w))
        a["last_ledger"] = (q("SELECT MAX(created_at) AS t FROM xu_ledger WHERE account_id=?", (a["id"],), one=True) or {"t": None})["t"]
        out.append(a)
    return out


@txu.route("/api/admin/xu/account")
@require("users.manage")
def admin_account():
    bad = _admin_guard()
    if bad:
        return bad
    s = request.args.get("q")
    found = _find_accounts(s)
    if not found:
        return jsonify(ok=False, error="Không tìm thấy tài khoản"), 404
    a = _find_account(s)
    if not a:
        # SĐT / email dùng chung cho nhiều tài khoản: cho admin chọn đúng ví, không đoán
        return jsonify(ok=True, matches=_with_wallets(found))
    w = q("SELECT * FROM xu_wallets WHERE account_id=?", (a["id"],), one=True)
    led = [dict(r) for r in q("SELECT * FROM xu_ledger WHERE account_id=? ORDER BY id DESC LIMIT 100", (a["id"],))]
    tops = [dict(r) for r in q("SELECT * FROM xu_topups WHERE account_id=? ORDER BY id DESC LIMIT 30", (a["id"],))]
    vs = [dict(r) for r in q("SELECT * FROM xu_vouchers WHERE account_id=? ORDER BY id DESC LIMIT 30", (a["id"],))]
    # tài khoản khác dùng chung SĐT / email: hiện cảnh báo để admin không ghi nhầm ví
    keys = [k for k in (a.get("phone"), a.get("email")) if k]
    twins = []
    for k in keys:
        twins += [x for x in _find_accounts(k) if x["id"] != a["id"] and x["id"] not in [t["id"] for t in twins]]
    welcomed = bool(q("SELECT 1 FROM xu_ops WHERE account_id=? AND idem_key=?", (a["id"], WELCOME_KEY), one=True))
    return jsonify(ok=True, account=a, wallet=dict(w) if w else None, ledger=led, topups=tops, vouchers=vs, age=_age(a["id"]),
                   twins=_with_wallets(twins), welcomed=welcomed, welcome_xu=int(cfg().get("welcome_xu") or 0))


@txu.route("/api/admin/xu/welcome/<int:uid>", methods=["POST"])
@require("users.manage")
def admin_welcome_one(uid):
    """Tặng bù Xu chào mừng cho MỘT khách (vd tài khoản bị khoá / không phải USER nên lượt tặng bù chung bỏ qua). Mỗi tài khoản một lần."""
    bad = _admin_guard()
    if bad:
        return bad
    if not q("SELECT 1 FROM cms_accounts WHERE id=?", (uid,), one=True):
        return jsonify(ok=False, error="Không tìm thấy tài khoản"), 404
    if int(cfg().get("welcome_xu") or 0) <= 0:
        return jsonify(ok=False, error="Đang tắt Xu chào mừng (đặt số Xu > 0 ở Cài đặt)"), 409
    if q("SELECT 1 FROM xu_ops WHERE account_id=? AND idem_key=?", (uid, WELCOME_KEY), one=True):
        return jsonify(ok=False, error="Tài khoản này đã nhận Xu chào mừng"), 409
    got = welcome(uid, _admin_name())
    audit("xu.welcome_one", "xu_wallet", uid, {"xu": got})
    return jsonify(ok=True, xu=got)


@txu.route("/api/admin/xu/wallets/<int:uid>", methods=["PUT"])
@require("users.manage")
def admin_wallet_flags(uid):
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    with tx() as conn:
        _wallet(conn, uid)
        for f in ("parent_ok", "locked"):
            if f in d:
                conn.execute(f"UPDATE xu_wallets SET {f}=? WHERE account_id=?", (1 if d[f] else 0, uid))
    audit("xu.wallet_flags", "xu_wallet", uid, {k: d[k] for k in ("parent_ok", "locked") if k in d})
    return jsonify(ok=True)


@txu.route("/api/admin/xu/adjust", methods=["POST"])
@require("users.manage")
def admin_adjust():
    """Luồng 5: cộng bù / điều chỉnh khi lỗi hệ thống. Bắt buộc lý do; ghi người làm; không hoàn Xu đã tặng / đã đổi."""
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        uid, amt = int(d.get("account_id")), int(d.get("amount"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Thiếu tài khoản / số Xu"), 400
    bucket = d.get("bucket") if d.get("bucket") in ("mua", "qua") else "thuong"
    reason = re.sub(r"\s+", " ", str(d.get("reason") or "")).strip()
    if len(reason) < 10:
        return jsonify(ok=False, error="Ghi rõ lý do (ít nhất 10 ký tự)"), 400
    if not amt or abs(amt) > 100000:
        return jsonify(ok=False, error="Số Xu không hợp lệ"), 400
    if not q("SELECT 1 FROM cms_accounts WHERE id=?", (uid,), one=True):
        return jsonify(ok=False, error="Không tìm thấy tài khoản"), 404
    admin = _admin_name()
    try:
        res = run_op(uid, d.get("idem") or f"adj-{secrets.token_hex(8)}", "adjust", lambda conn, op: dict(zip(
            ("xu_mua", "xu_thuong"), _apply(conn, uid, amt if bucket == "mua" else 0, amt if bucket == "thuong" else 0,
                                            "adjust", "admin", admin, reason, admin, op, qua=amt if bucket == "qua" else 0))))
    except XuError as e:
        return _fail(e)
    audit("xu.adjust", "xu_wallet", uid, {"bucket": bucket, "amount": amt, "reason": reason})
    return jsonify(ok=True, **res)


@txu.route("/api/admin/xu/topups")
@require("users.manage")
def admin_topups():
    bad = _admin_guard()
    if bad:
        return bad
    st = request.args.get("status", "")
    rows = [dict(r) for r in q("SELECT t.*, a.username, a.phone FROM xu_topups t LEFT JOIN cms_accounts a ON a.id=t.account_id "
                               "WHERE (?='' OR t.status=?) ORDER BY t.id DESC LIMIT 300", (st, st))]
    return jsonify(ok=True, items=rows)


@txu.route("/api/admin/xu/topups/<code>/paid", methods=["POST"])
@require("users.manage")
def admin_topup_paid(code):
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    ref = str(d.get("txn") or "").strip()
    if not ref:
        return jsonify(ok=False, error="Cần mã giao dịch VNPAY / ngân hàng để đối soát"), 400
    try:
        amount = int(d.get("amount_vnd"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Cần số tiền đã nhận"), 400
    r = settle_topup(code, amount, "manual:" + ref, _admin_name())
    if r == "ok":
        topup_va_close(code)
    audit("xu.topup_paid", "xu_topup", code, {"txn": ref, "result": r})
    msg = {"ok": None, "duplicate": "Đơn đã được cộng Xu hoặc mã GD đã dùng", "not_found": "Không tìm thấy đơn",
           "bad_amount": "Số tiền khác số tiền đơn", "bad_status": "Đơn không ở trạng thái chờ"}.get(r, "Lỗi")
    return (jsonify(ok=True, result=r) if r == "ok" else (jsonify(ok=False, error=msg, result=r), 409))


@txu.route("/api/admin/xu/topups/<code>/cancel", methods=["POST"])
@require("users.manage")
def admin_topup_cancel(code):
    bad = _admin_guard()
    if bad:
        return bad
    with tx() as conn:
        cur = conn.execute("UPDATE xu_topups SET status='CANCELLED', note=?, updated_at=? WHERE code=? AND status='PENDING'",
                           (str((request.get_json(silent=True) or {}).get("note") or "")[:200], now(), code.upper()))
    if cur.rowcount != 1:
        return jsonify(ok=False, error="Chỉ huỷ được đơn đang chờ"), 409
    topup_va_close(code)
    audit("xu.topup_cancel", "xu_topup", code, {})
    return jsonify(ok=True)


@txu.route("/api/admin/xu/voucher/<code>", methods=["GET"])
@txu.route("/api/admin/xu/voucher/<code>/<action>", methods=["POST"])
@require("users.manage")
def admin_voucher(code, action=None):
    """Quầy / Chợ Xanh24: kiểm tra, khoá cho đơn, xác nhận đã dùng, mở lại khi đơn huỷ."""
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        if action is None:
            v, problem = voucher_check(code, request.args.get("amount"))
            return jsonify(ok=True, voucher={k: v[k] for k in ("code", "name", "value_vnd", "min_order_vnd", "expires_at", "status", "lock_ref")},
                           problem=problem)
        if action == "lock":
            res = voucher_lock(code, d.get("order_ref"), d.get("order_amount"), None, _admin_name())
        elif action in ("use", "unlock"):
            res = voucher_finish(code, d.get("order_ref"), action == "use", _admin_name())
        else:
            return jsonify(ok=False, error="Thao tác không hợp lệ"), 400
    except XuError as e:
        return _fail(e)
    audit(f"xu.voucher_{action}", "xu_voucher", code, {"order_ref": d.get("order_ref")})
    return jsonify(res)


@txu.route("/api/admin/xu/recon", methods=["POST"])
@require("users.manage")
def admin_recon():
    bad = _admin_guard()
    if bad:
        return bad
    return jsonify(ok=True, expired=expire_vouchers(), recon=recon())


@txu.route("/api/admin/xu/alerts/<int:aid>/resolve", methods=["POST"])
@require("users.manage")
def admin_alert_resolve(aid):
    bad = _admin_guard()
    if bad:
        return bad
    with tx() as conn:
        conn.execute("UPDATE xu_alerts SET resolved=1 WHERE id=?", (aid,))
    audit("xu.alert_resolve", "xu_alert", aid, {"note": str((request.get_json(silent=True) or {}).get("note") or "")[:200]})
    return jsonify(ok=True)


@txu.route("/api/admin/xu/ledger")
@require("users.manage")
def admin_ledger():
    """Sổ cái toàn hệ thống: lọc theo tài khoản / loại / ví / khoảng ngày; ?format=csv để tải về (Excel mở được)."""
    bad = _admin_guard()
    if bad:
        return bad
    a = request.args
    where, args = ["1=1"], []
    if a.get("q"):
        acc = _find_account(a.get("q"))
        if not acc:
            return _ambiguous(a.get("q"))
        where.append("l.account_id=?")
        args.append(acc["id"])
    if a.get("kind"):
        where.append("l.kind=?")
        args.append(a.get("kind"))
    if a.get("bucket") in ("mua", "thuong", "qua"):
        where.append("l.bucket=?")
        args.append(a.get("bucket"))
    for f, op, add in (("from", ">=", 0), ("to", "<", 86400)):
        if a.get(f):
            try:
                d0 = datetime.strptime(a.get(f)[:10], "%Y-%m-%d").replace(tzinfo=ICT)
            except ValueError:
                return jsonify(ok=False, error="Ngày không hợp lệ (YYYY-MM-DD)"), 400
            where.append(f"l.created_at{op}?")
            args.append(int(d0.timestamp()) + add)
    csv_out = a.get("format") == "csv"
    lim = 20000 if csv_out else max(1, min(500, int(a.get("limit") or 200)))
    rows = [dict(r) for r in q("SELECT l.*, c.username, c.full_name, c.phone FROM xu_ledger l LEFT JOIN cms_accounts c ON c.id=l.account_id "
                               f"WHERE {' AND '.join(where)} ORDER BY l.id DESC LIMIT ?", (*args, lim))]
    tot = {}
    for r in rows:
        t = tot.setdefault(r["bucket"], {"plus": 0, "minus": 0})
        t["plus" if r["amount"] > 0 else "minus"] += abs(int(r["amount"]))
    if not csv_out:
        return jsonify(ok=True, items=rows, totals=tot, truncated=len(rows) >= lim)
    import csv
    import io
    from flask import Response
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    BUCKET = {"mua": "Xu mua", "thuong": "Xu thưởng", "qua": "Xu tặng"}
    w.writerow(["Mã dòng", "Thời gian (giờ VN)", "Tài khoản", "Tên đăng nhập", "Họ tên", "Loại Xu", "Nghiệp vụ", "Số Xu", "Số dư trước",
                "Số dư sau", "Tham chiếu", "Lý do", "Người làm"])
    for r in rows:
        w.writerow([r["id"], datetime.fromtimestamp(r["created_at"] or 0, ICT).strftime("%Y-%m-%d %H:%M:%S"), r["account_id"], r["username"] or "",
                    r["full_name"] or "", BUCKET.get(r["bucket"], r["bucket"]), r["kind"], r["amount"], r["balance_before"], r["balance_after"],
                    f"{r['ref_type']}:{r['ref_id']}", r["reason"] or "", r["actor"] or ""])
    audit("xu.ledger_export", "xu_ledger", "", {"rows": len(rows), "filters": {k: a.get(k) for k in ("q", "kind", "bucket", "from", "to") if a.get(k)}})
    return Response(buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=so-cai-xu-{today()}.csv", "Cache-Control": "no-store"})


@txu.route("/api/admin/xu/topups/manual", methods=["POST"])
@require("users.manage")
def admin_topup_manual():
    """Nạp Xu hộ khách tại quầy / khi khách chuyển khoản không có mã đơn: tạo đơn rồi xác nhận đã nhận tiền ngay (cần mã GD)."""
    bad = _admin_guard()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    acc = _find_account(d.get("account"))
    if not acc:
        return _ambiguous(d.get("account"))
    try:
        amount = int(d.get("amount_vnd"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Cần số tiền đã nhận"), 400
    rate = int(cfg().get("vnd_per_xu") or 0)
    if rate <= 0 or amount < rate or amount > 10000000:
        return jsonify(ok=False, error="Số tiền không hợp lệ (tối đa 10.000.000đ)"), 400
    ref = re.sub(r"\s+", " ", str(d.get("txn") or "")).strip()[:80]
    if len(ref) < 4:
        return jsonify(ok=False, error="Cần mã giao dịch ngân hàng / số phiếu thu để đối soát"), 400
    note = re.sub(r"\s+", " ", str(d.get("note") or "")).strip()[:200]
    channel = "cash" if d.get("channel") == "cash" else "bank"
    if q("SELECT 1 FROM xu_topups WHERE provider_txn_id=?", ("manual:" + ref,), one=True):
        return jsonify(ok=False, error="Mã giao dịch này đã được dùng"), 409
    code = _code("XU", 7)
    with tx() as conn:
        conn.execute("INSERT INTO xu_topups(code,account_id,amount_vnd,xu_amount,provider,status,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                     (code, acc["id"], amount, amount // rate, "manual-" + channel, "PENDING", note, now(), now()))
    r = settle_topup(code, amount, "manual:" + ref, _admin_name())
    audit("xu.topup_manual", "xu_topup", code, {"account": acc["id"], "amount_vnd": amount, "txn": ref, "result": r})
    if r != "ok":
        with tx() as conn:
            conn.execute("UPDATE xu_topups SET status='CANCELLED', note=?, updated_at=? WHERE code=? AND status='PENDING'",
                         (("Lỗi xác nhận: " + r)[:200], now(), code))
        return jsonify(ok=False, error="Không cộng được Xu (" + r + ")"), 409
    return jsonify(ok=True, code=code, xu_amount=amount // rate, account=acc)


@txu.route("/api/admin/xu/welcome/backfill", methods=["POST"])
@require("users.manage")
def admin_welcome_backfill():
    bad = _admin_guard()
    if bad:
        return bad
    try:
        res = welcome_backfill(_admin_name())
    except XuError as e:
        return _fail(e)
    audit("xu.welcome_backfill", "xu_wallet", "", res)
    return jsonify(ok=True, **res)
