"""Xanh24 Go! — email: quên/đặt lại mật khẩu, thông báo chiến dịch, báo cáo tuần, tuỳ chọn thông báo, tác vụ định kỳ."""
import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from flask import g, jsonify, request

import go_mail
import partner_logic
from auth import check_password, hash_password, password_problem
from db import ex as main_ex, now as main_now, q as main_q

RESET_MINUTES = 30
RESET_PER_HOUR = 3
GO_PATH = "/go/app"


def _hash(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def enqueue(cur, account_id, to, kind, subject, text, html=None, dedupe=None):
    if not to or "@" not in to:
        return False
    cur.execute("INSERT INTO partner.mail_queue (account_id,to_email,kind,subject,body_text,body_html,dedupe_key) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (dedupe_key) DO NOTHING RETURNING id", (account_id, to, kind, subject, text, html, dedupe))
    return cur.fetchone() is not None


def prefs(cur, account_id):
    cur.execute("SELECT on_status, on_ending, weekly FROM partner.notify_prefs WHERE account_id=%s", (account_id,))
    r = cur.fetchone()
    return {"on_status": r[0], "on_ending": r[1], "weekly": r[2]} if r else {"on_status": True, "on_ending": True, "weekly": False}


def _link(path=""):
    base = go_mail.public_url()
    return (base or "") + GO_PATH + path


def campaign_notify(cur, cid, kind, note=""):
    """kind: approved | rejected | live | ending. Xếp thư vào hàng đợi cùng giao dịch; gửi sau bằng flush()."""
    cur.execute("SELECT c.name, c.starts_on, c.ends_on, o.partner_account_id, p.email, p.contact_name FROM partner.campaigns c "
                "JOIN partner.orders o ON o.id=c.order_id LEFT JOIN partner.profiles p ON p.account_id=o.partner_account_id "
                "WHERE c.id=%s AND c.kind='go'", (cid,))
    r = cur.fetchone()
    if not r or not r[4]:
        return False
    name, s0, s1, acc, email, who = r
    pf = prefs(cur, acc)
    if kind == "ending" and not pf["on_ending"]:
        return False
    if kind in ("approved", "live") and not pf["on_status"]:
        return False
    hello = f"Chào {who or 'bạn'},"
    name = name or f"Chiến dịch #{cid}"
    btn = ("Xem chiến dịch", _link("#/upcoming"))
    if kind == "approved":
        sub, ps = f"Chiến dịch “{name}” đã được duyệt", [hello, f"Nội dung chiến dịch “{name}” đã được duyệt và xếp lịch phát từ {s0} đến {s1}."]
    elif kind == "rejected":
        sub, ps = f"Chiến dịch “{name}” chưa được duyệt", [hello, f"Nội dung chiến dịch “{name}” chưa được duyệt.", f"Lý do: {note or 'xem trong ứng dụng'}.",
                                                          "Tiền đã chuyển được hoàn 100% về tài khoản bạn đã chuyển. Bạn có thể sửa nội dung và đặt lại."]
    elif kind == "live":
        sub, ps = f"Chiến dịch “{name}” đang lên sóng", [hello, f"Quảng cáo “{name}” đã bắt đầu phát trên màn hình Công viên Cầu Giấy. Kết thúc ngày {s1}."]
        btn = ("Xem báo cáo", _link("#/report"))
    else:
        sub, ps = f"Chiến dịch “{name}” sắp kết thúc", [hello, f"Chiến dịch “{name}” còn dưới 24 giờ nữa là phát xong lịch. Muốn tiếp tục, bạn có thể đặt thêm chiến dịch mới."]
        btn = ("Đặt chiến dịch mới", _link())
    text, html = go_mail.compose(sub, ps, btn)
    return enqueue(cur, acc, email, kind, sub, text, html, f"{kind}:{cid}")


def welcome(cur, acc, email, who, username):
    """Thư chào mừng khi đăng ký thành công. Xếp hàng cùng giao dịch tạo hồ sơ; chỉ gửi một lần cho mỗi tài khoản."""
    ps = [f"Chào {who or 'bạn'},",
          "Tài khoản Xanh24 Go! của bạn đã được tạo thành công.",
          f"Tên đăng nhập: {username}",
          "Bạn có thể chọn mẫu, tải ảnh hoặc dán link giới thiệu, đặt lịch và gửi chiến dịch quảng cáo lên màn hình Công viên Cầu Giấy ngay bây giờ.",
          "Nếu không phải bạn đăng ký, hãy bỏ qua thư này."]
    text, html = go_mail.compose("Chào mừng bạn đến với Xanh24 Go!", ps, ("Vào Xanh24 Go!", _link()))
    return enqueue(cur, acc, email, "welcome", "Chào mừng bạn đến với Xanh24 Go!", text, html, f"welcome:{acc}")


def weekly_report(cur, acc, email, who, since):
    cur.execute("SELECT c.name, COALESCE(sum(v.plays),0) FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id "
                "LEFT JOIN partner.v_daily_plays v ON v.campaign_id=c.id AND v.day >= %s "
                "WHERE o.partner_account_id=%s AND c.kind='go' AND c.status IN ('live','scheduled','ended') AND c.ends_on >= %s "
                "GROUP BY c.id, c.name ORDER BY 2 DESC LIMIT 20", (since.date(), acc, since.date()))
    items = cur.fetchall()
    if not items:
        return False
    total = sum(i[1] for i in items)
    lines = [f"• {n or 'Chiến dịch'}: {p} lượt phát" for n, p in items]
    sub = f"Báo cáo tuần: {total} lượt phát quảng cáo của bạn"
    text, html = go_mail.compose(sub, [f"Chào {who or 'bạn'},", f"Từ {since.strftime('%d/%m')} đến nay quảng cáo của bạn được phát {total} lượt.", "\n".join(lines)],
                                 ("Xem báo cáo đầy đủ", _link("#/report")))
    return enqueue(cur, acc, email, "weekly", sub, text, html, f"weekly:{acc}:{datetime.now(timezone.utc).strftime('%G-%V')}")


def register(app, ctx, h, refresh):
    tx, rows, err, body = h.tx, h.rows, h.err, h.body
    KEY = "partner"

    # ---------------------------------------------------------------- kiểm tra tên đăng nhập khi đang gõ
    hits = {}

    @app.route("/api/public/go/username", methods=["GET"], endpoint=f"mod_{KEY}_go_username")
    def username_check():
        ip, now = request.remote_addr or "?", time.time()
        recent = [t for t in hits.get(ip, []) if now - t < 60]
        if len(recent) >= 30:  # tối đa 30 lượt/phút/IP: chống dò danh sách tên
            return err("Thử lại sau ít phút", 429)
        recent.append(now)
        hits[ip] = recent
        if len(hits) > 5000:
            hits.clear()
        u = (request.args.get("u") or "").strip().lower()
        if not partner_logic.USERNAME_RE.fullmatch(u):
            return jsonify(ok=True, valid=False, available=False, message="Tên đăng nhập phải có 3–40 ký tự a-z, 0-9, . _ -")
        taken = main_q("SELECT 1 FROM cms_accounts WHERE lower(username)=?", (u,), one=True) or main_q(
            "SELECT 1 FROM users WHERE lower(username)=?", (u,), one=True)
        return jsonify(ok=True, valid=True, available=not taken,
                       message="Tên này đã có người dùng, hãy chọn tên khác" if taken else "Tên này dùng được")

    # ---------------------------------------------------------------- quên / đặt lại mật khẩu
    @app.route("/api/public/go/forgot", methods=["POST"], endpoint=f"mod_{KEY}_go_forgot")
    def forgot():
        ident = str(body().get("identifier") or "").strip().lower()[:120]
        generic = jsonify(ok=True, message="Nếu tài khoản có email, chúng tôi đã gửi hướng dẫn đặt lại mật khẩu. Kiểm tra cả thư rác.")
        if not ident or not go_mail.ready():
            return err("Chưa cấu hình gửi email. Liên hệ quản trị để đặt lại mật khẩu.", 503) if ident else err("Nhập tên đăng nhập hoặc email")
        accs = main_q("SELECT id, username, email FROM cms_accounts WHERE active=1 AND role='USER' AND (lower(username)=? OR lower(email)=?) ORDER BY (lower(username)=?) DESC, id LIMIT 3",
                      (ident, ident, ident))
        accs = [a for a in accs if a["email"]]
        if accs and accs[0]["username"].lower() == ident:
            accs = accs[:1]
        try:
            for acc in accs:
                tok = secrets.token_urlsafe(32)
                with tx() as cur:
                    cur.execute("SELECT count(*) FROM partner.password_resets WHERE account_id=%s AND created_at > now() - interval '1 hour'", (acc["id"],))
                    if cur.fetchone()[0] >= RESET_PER_HOUR:
                        continue
                    cur.execute("INSERT INTO partner.password_resets (account_id, token_hash, expires_at) VALUES (%s,%s, now() + %s * interval '1 minute')",
                                (acc["id"], _hash(tok), RESET_MINUTES))
                    text, html = go_mail.compose("Đặt lại mật khẩu Xanh24 Go!", [
                        f"Chào {acc['username']},", f"Bạn (hoặc ai đó) đã yêu cầu đặt lại mật khẩu cho tên đăng nhập “{acc['username']}”. Link dưới đây dùng được một lần, hết hạn sau {RESET_MINUTES} phút.",
                        "Nếu không phải bạn, hãy bỏ qua thư này, mật khẩu hiện tại vẫn giữ nguyên."], ("Đặt mật khẩu mới", _link(f"#/reset?token={tok}")))
                    enqueue(cur, acc["id"], acc["email"], "reset", "Đặt lại mật khẩu Xanh24 Go!", text, html)
            go_mail.flush(tx, 5)
        except Exception as e:
            return h.db_failure("go_forgot", e)
        return generic

    @app.route("/api/public/go/reset", methods=["POST"], endpoint=f"mod_{KEY}_go_reset")
    def reset():
        d = body()
        tok, pw = str(d.get("token") or ""), str(d.get("password") or "")
        bad = password_problem(pw)
        if bad:
            return err(bad)
        try:
            with tx() as cur:
                cur.execute("SELECT id, account_id FROM partner.password_resets WHERE token_hash=%s AND used_at IS NULL AND expires_at > now() FOR UPDATE", (_hash(tok),))
                r = cur.fetchone()
                if not r:
                    return err("Link không hợp lệ hoặc đã hết hạn. Hãy yêu cầu link mới.", 400)
                cur.execute("UPDATE partner.password_resets SET used_at=now() WHERE account_id=%s AND used_at IS NULL", (r[1],))
                main_ex("UPDATE cms_accounts SET password_hash=? WHERE id=?", (hash_password(pw), r[1]))
                a = main_q("SELECT email, username FROM cms_accounts WHERE id=?", (r[1],), one=True)
                if a and a["email"]:
                    text, html = go_mail.compose("Mật khẩu đã được đổi", [f"Chào {a['username']},", "Mật khẩu tài khoản Xanh24 Go! của bạn vừa được đổi. Nếu không phải bạn, hãy liên hệ chúng tôi ngay."])
                    enqueue(cur, r[1], a["email"], "reset_done", "Mật khẩu Xanh24 Go! đã được đổi", text, html)
            go_mail.flush(tx, 5)
        except Exception as e:
            return h.db_failure("go_reset", e)
        return jsonify(ok=True)

    # ---------------------------------------------------------------- tuỳ chọn thông báo
    @app.route("/api/go/notify", methods=["GET"], endpoint=f"mod_{KEY}_go_notify_get")
    @h.partner_required
    def notify_get():
        try:
            with tx() as cur:
                p = prefs(cur, g.cms_user["id"])
        except Exception as e:
            return h.db_failure("go_notify", e)
        return jsonify(ok=True, prefs=p, email=g.partner.get("email") or "", mail_ready=go_mail.ready())

    @app.route("/api/go/notify", methods=["PUT"], endpoint=f"mod_{KEY}_go_notify_put")
    @h.partner_required
    def notify_put():
        d = body()
        try:
            with tx() as cur:
                cur.execute("INSERT INTO partner.notify_prefs (account_id,on_status,on_ending,weekly) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT (account_id) DO UPDATE SET on_status=EXCLUDED.on_status, on_ending=EXCLUDED.on_ending, weekly=EXCLUDED.weekly, updated_at=now()",
                            (g.cms_user["id"], bool(d.get("on_status", True)), bool(d.get("on_ending", True)), bool(d.get("weekly", False))))
        except Exception as e:
            return h.db_failure("go_notify", e)
        return jsonify(ok=True)

    # ---------------------------------------------------------------- tác vụ định kỳ (gọi từ cron của nơi lưu trữ)
    def tick():
        """Cập nhật trạng thái theo giờ thật, báo 'lên sóng' và 'sắp kết thúc', rồi gửi thư đang chờ."""
        with tx() as cur:
            cur.execute("SELECT id FROM partner.campaigns WHERE kind='go' AND status IN ('scheduled','live')")
            ids = [r[0] for r in cur.fetchall()]
            if ids:
                refresh(cur, ids)
                cur.execute("SELECT c.id FROM partner.campaigns c JOIN partner.campaign_slots s ON s.campaign_id=c.id AND s.status='scheduled' "
                            "WHERE c.id = ANY(%s) AND c.status='live' GROUP BY c.id HAVING min(s.starts_at) >= now() - interval '24 hours'", (ids,))
                for (cid,) in cur.fetchall():
                    campaign_notify(cur, cid, "live")
                cur.execute("SELECT DISTINCT c.id FROM partner.campaigns c JOIN partner.campaign_slots s ON s.campaign_id=c.id AND s.status='scheduled' "
                            "WHERE c.id = ANY(%s) AND c.status='live' GROUP BY c.id HAVING max(s.ends_at) BETWEEN now() AND now() + interval '24 hours'", (ids,))
                for (cid,) in cur.fetchall():
                    campaign_notify(cur, cid, "ending")
        return go_mail.flush(tx, 50)

    def weekly():
        since = datetime.now(timezone.utc) - timedelta(days=7)
        with tx() as cur:
            cur.execute("SELECT n.account_id, p.email, p.contact_name FROM partner.notify_prefs n JOIN partner.profiles p ON p.account_id=n.account_id WHERE n.weekly")
            for acc, email, who in cur.fetchall():
                weekly_report(cur, acc, email, who, since)
        return go_mail.flush(tx, 100)

    @app.route("/api/public/go/cron/<job>", methods=["GET", "POST"], endpoint=f"mod_{KEY}_go_cron")
    def cron(job):
        from cron_auth import cron_ok
        if not cron_ok():
            return err("Không có quyền", 401)
        try:
            if job == "tick":
                sent = tick()
                try:  # làm giàu dữ liệu bản đồ: mỗi 6 giờ một chu kỳ, chia lượt nhỏ theo cron 15 phút
                    import poi_enrich
                    enrich = poi_enrich.tick(budget=150)
                except Exception as e:  # noqa
                    enrich = {"error": f"{type(e).__name__}: {e}"[:200]}
                try:  # ảnh "Xem trực tiếp" của các màn: xoá sạch mỗi ngày một lần
                    import live_view
                    live_view.purge()
                except Exception as e:  # noqa
                    print(f"  (live: dọn ảnh lỗi: {type(e).__name__}: {str(e)[:200]})")
                return jsonify(ok=True, sent=sent, enrich=enrich)
            if job == "weekly":
                return jsonify(ok=True, sent=weekly())
            if job == "flush":
                return jsonify(ok=True, sent=go_mail.flush(tx, 100))
        except Exception as e:
            return h.db_failure("go_cron", e)
        return err("Không có tác vụ này", 404)
