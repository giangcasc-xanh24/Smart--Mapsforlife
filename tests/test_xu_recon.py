"""Đối soát tài chính mỗi đêm: SePay ↔ đơn ↔ sổ cái, email khi lệch, đóng đơn treo, tiền về muộn, hạn mức và ngân sách đặt một lần."""
import email, email.policy, json, os, sys, tempfile
from datetime import datetime
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x", "XANH24_XU": "1", "XANH24_AI_USAGE": "1",
                   "CRON_SECRET": "cron-test-key", "GO_MAIL_MODE": "outbox", "SEPAY_API_TOKEN": "test"})
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "DATABASE_URL", "POSTGRES_URL", "XANH24_INVOICE_MAIL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.join(ROOT, "server"))
import db
from app import create_app
import ai_usage as U
import tui_xu as X
import xu_invoice as V
import xu_recon as R
from partner_payments.base import GatewayError

app = create_app(); c = app.test_client(); ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)
def tx(i, day, t, amount, content="", va=""):
    return {"id": f"u{i}", "transaction_date": f"{day} {t}", "va": va, "amount_in": amount, "transaction_content": content, "reference_number": f"FT{i}", "code": None}
def order(code, status="PENDING", at=0, txn=None, va="", note="", amount=20000, created=None):
    db.ex("INSERT INTO xu_topups(code,account_id,amount_vnd,xu_amount,status,provider_txn_id,va,note,created_at,paid_at) VALUES(?,1,?,?,?,?,?,?,?,?)",
          (code, amount, amount // 100, status, txn, va, note, created if created is not None else db.now(), at or None))
    if status == "PAID":
        with X.tx() as conn:
            X._apply(conn, 1, amount // 100, 0, "topup", "topup", code, "", "test")
def mails():
    return [email.message_from_string(p.read_text(encoding="utf-8"), policy=email.policy.default) for p in sorted((Path(tmp) / "go-mail-outbox").glob("*.eml"))]
def kinds(day=None):
    return sorted((r["kind"], r["ref"]) for r in db.q("SELECT kind, ref FROM xu_alerts" + (" WHERE day=?" if day else ""), (day,) if day else ()))
D = "2026-12-26"; T = lambda h, m=0, d=26: int(datetime(2026, 12, d, h, m, tzinfo=X.ICT).timestamp())
at = lambda d, h: datetime(2026, 12, d, h, 5, tzinfo=X.ICT)
DATA, down = {}, False
def fake(day):
    if down:
        raise GatewayError("SePay HTTP 500")
    return DATA.get(day, [])
V.sepay_in = fake; V.time.sleep = lambda s: None

with app.app_context():
    # ---- hạn mức, ngân sách: đặt đúng một lần
    check(U.budget()["monthly_usd"] == 200 and not U.budget()["hard_stop"] and U.budget()["emails"] == [V.MAIL_TO], "ngân sách AI 200 USD, chỉ cảnh báo, có email nhận")
    db.set_setting("xu_limits_dec2026", None); db.set_setting("xu", {"topup_on": True, "topup_day_vnd": 20000000, "topup_week_vnd": 140000000, "packs": [20000, 50000]})
    R.apply_limits_dec2026(lambda m: None); s = db.get_setting("xu")
    check((s["topup_day_vnd"], s["topup_week_vnd"], s["topup_on"], s["packs"]) == (2000000, 5000000, True, [20000, 50000]), "hạn mức nạp về 2 triệu/ngày, 5 triệu/tuần, cài đặt khác giữ nguyên")
    db.set_setting("xu", dict(s, topup_day_vnd=9000000)); db.set_setting("ai_budget", {"monthly_usd": 50, "hard_stop": True, "emails": []})
    R.apply_limits_dec2026(lambda m: None)
    check(X.cfg()["topup_day_vnd"] == 9000000 and db.get_setting("ai_budget")["monthly_usd"] == 50, "khởi động lại không ghi đè cài đặt quản trị đã đổi")

    # ---- mọi thứ khớp
    order("XUAAAAAA2", "PAID", T(7), "bank_webhook:1")
    order("XUBBBBBB2", "PAID", T(0, 0, 27), "bank_webhook:2")
    DATA[D] = [tx(1, D, "07:00:00", 20000, "XUAAAAAA2"), tx(2, D, "23:59:58", 20000, "XUBBBBBB2"), tx(3, D, "09:00:00", 70000, "chup anh")]
    r = R.run(at(27, 1))
    check(r["sepay"][D] == {"n": 3, "vnd": 110000, "matched": 2, "hand": 0, "new": 0} and not r["errors"] and not mails(), "khớp hết, tiền chụp ảnh không bị coi là lệch: không gửi email")
    check(R.run(at(27, 2))["sepay"] == {}, "ngày đã so xong thì không so lại")

    # ---- mọi kiểu lệch
    E = "2026-12-27"
    order("XUCCCCCC2"); order("XUDDDDDD2", "PAID", T(8, 0, 27), "bank_webhook:5"); order("XUEEEEEE2", "PAID", T(9, 0, 27), "bank_webhook:9")
    order("XUFFFFFF2", "PAID", T(10, 0, 27), "manual:FT-tay"); order("XUGGGGGG2", va='{"va": "V5A0008GG1"}')
    DATA[E] = [tx(4, E, "08:00:00", 20000, "XUCCCCCC2"), tx(5, E, "08:00:00", 20000, "XUDDDDDD2"), tx(6, E, "08:05:00", 20000, "XUDDDDDD2"),
               tx(7, E, "11:00:00", 15000, "", "V5A0008GG1"), tx(8, E, "12:00:00", 50000, "NGUYEN VAN A")]
    r = R.run(at(28, 1))
    check(kinds(E) == [("manual_paid", "XUFFFFFF2"), ("sepay_amount", "XUGGGGGG2"), ("sepay_double", "XUDDDDDD2"), ("sepay_missing", "XUEEEEEE2"),
                       ("sepay_unknown", "FT8"), ("sepay_unsettled", "XUCCCCCC2")], "bắt đủ: chưa ghi nhận, sai số tiền, trả hai lần, không rõ đơn, thiếu trong SePay, xác nhận tay")
    m = mails(); body = m[0].get_body(("plain",)).get_content()
    check(len(m) == 1 and m[0]["To"] == V.MAIL_TO and "6 điểm" in m[0]["Subject"] and "XUCCCCCC2" in body, "một email gom đủ sáu điểm, gửi kế toán")
    R.run(at(28, 2)); check(len(mails()) == 1, "chạy lại không gửi trùng")
    check(db.q("SELECT status FROM xu_topups WHERE code='XUCCCCCC2'", one=True)["status"] == "PENDING", "đối soát không tự sửa đơn")

    # ---- số dư bị sửa ngoài sổ cái
    db.ex("UPDATE xu_wallets SET xu_mua=xu_mua+5 WHERE account_id=1")
    import go_mail
    deliver = go_mail.deliver
    def boom(*a, **k): raise OSError("smtp")
    go_mail.deliver = boom; r = R.run(at(28, 2)); go_mail.deliver = deliver
    check(any("Email" in x for x in r["errors"]) and len(mails()) == 1, "email hỏng thì báo lỗi")
    R.run(at(28, 3)); check(len(mails()) == 2 and "Số dư lệch sổ cái" in mails()[-1].get_body(("plain",)).get_content(), "lượt sau gửi lại được cảnh báo số dư lệch")
    db.ex("UPDATE xu_wallets SET xu_mua=xu_mua-5 WHERE account_id=1")

    # ---- SePay hỏng
    down = True; n = len(mails())
    r = R.run(at(29, 1)); check(r["errors"] and len(mails()) == n, "SePay lỗi trước 3 giờ: chờ lượt sau")
    R.run(at(29, 3)); check(len(mails()) == n + 1 and ("sepay_down", "") in kinds("2026-12-28"), "từ 3 giờ vẫn lỗi: báo kế toán")
    down = False; check("2026-12-28" in R.run(at(30, 1))["sepay"], "đêm sau so bù ngày bị lỡ")

    # ---- đơn treo
    old = db.now() - 25 * 3600
    live = json.dumps({"va": "V5A0008LIVE", "exp": datetime.fromtimestamp(db.now() + 7200, X.ICT).isoformat()})
    order("XUHHHHHH2", created=old, note="bonus=20"); order("XUJJJJJJ2", created=old, va=live); order("XUKKKKKK2")
    X.close_stale_topups(); st = lambda k: db.q("SELECT status FROM xu_topups WHERE code=?", (k,), one=True)["status"]
    check((st("XUHHHHHH2"), st("XUJJJJJJ2"), st("XUKKKKKK2")) == ("CANCELLED", "PENDING", "PENDING"), "đóng đơn quá 24 giờ, giữ đơn mới và đơn còn số tài khoản đang nhận tiền")
    before = dict(db.q("SELECT * FROM xu_wallets WHERE account_id=1", one=True))
    check(X.settle_topup("XUHHHHHH2", 20000, "bank_webhook:77", "bank_webhook") == "ok", "tiền về muộn cho đơn tự đóng vẫn được ghi nhận")
    after = dict(db.q("SELECT * FROM xu_wallets WHERE account_id=1", one=True))
    check(after["xu_mua"] - before["xu_mua"] == 200 and after["xu_thuong"] - before["xu_thuong"] == 20, "cộng đủ Xu và khuyến mại đã hứa")
    check(X.settle_topup("XUHHHHHH2", 20000, "bank_webhook:78", "bank_webhook") == "duplicate", "không cộng lần hai")
    db.ex("UPDATE xu_topups SET status='CANCELLED', note='admin huy' WHERE code='XUKKKKKK2'")
    check(X.settle_topup("XUKKKKKK2", 20000, "bank_webhook:79", "bank_webhook") == "bad_status", "đơn quản trị huỷ thì không tự cộng")

check(c.get("/api/public/xu/cron").status_code == 401, "cron cần khoá")
r = c.get("/api/public/xu/cron", headers={"Authorization": "Bearer cron-test-key"}); check(r.status_code == 200 and r.json["ok"], "cron chạy được")
s = json.load(open(os.path.join(ROOT, "vercel.json")))["schedules"]["xu-recon"]
check(s["path"] == "/api/public/xu/cron" and s["timezone"] == "Asia/Ho_Chi_Minh" and s["schedule"].split()[1] == "1-3", "lịch chạy 1 tới 3 giờ sáng Việt Nam")
print("OK", ok)
