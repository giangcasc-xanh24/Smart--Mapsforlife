"""Gửi email cho Xanh24 Go!. Cấu hình SMTP lấy từ GO_SMTP_* hoặc dùng chung CMS_SMTP_* (Gmail).
Chế độ thử: GO_MAIL_MODE=outbox → ghi tệp .eml vào $XANH24_DATA_DIR/go-mail-outbox thay vì gửi.
Thư được xếp hàng trong partner.mail_queue cùng giao dịch với thay đổi gây ra nó, rồi gửi bằng flush()."""
import html
import mimetypes
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path


def _env(name):
    return (os.environ.get("GO_" + name) or os.environ.get("CMS_" + name) or "").strip()


def ready():
    if os.environ.get("GO_MAIL_MODE") == "outbox":
        return True
    return all(_env(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"))


def public_url():
    return (os.environ.get("XANH24_PUBLIC_URL") or os.environ.get("CMS_PUBLIC_URL") or "").strip().rstrip("/")


def _button(b):
    return (f'<p style="margin:14px 0"><a href="{html.escape(b[1], quote=True)}" style="background:#ff7a2f;color:#111;text-decoration:none;'
            f'font-weight:700;padding:12px 22px;border-radius:10px;display:inline-block">{html.escape(b[0])}</a></p>')


FOOTER = "Xanh24 Go! · Quảng cáo trên màn hình Công viên Cầu Giấy"


def _html(title, paragraphs, button=None, buttons=(), footer=FOOTER):
    ps = "".join(f'<p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:#222">{html.escape(p)}</p>' for p in paragraphs)
    btn = "".join(_button(b) for b in ([button] if button else []) + list(buttons or ()))
    if btn:
        btn = f'<div style="margin:22px 0">{btn}</div>'
    return (f'<div style="font-family:system-ui,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px"><h2 style="margin:0 0 16px;font-size:20px">'
            f'{html.escape(title)}</h2>{ps}{btn}<p style="margin:24px 0 0;font-size:12px;color:#777">{html.escape(footer)}</p></div>')


def compose(title, paragraphs, button=None, buttons=(), footer=FOOTER):
    """buttons: thêm nhiều nút (vd. mỗi tài khoản một nút), đặt sau `button`."""
    all_btn = ([button] if button else []) + list(buttons or ())
    text = "\n\n".join(paragraphs) + "".join(f"\n\n{b[0]}: {b[1]}" for b in all_btn) + "\n\nXanh24 Go!"
    return text, _html(title, paragraphs, button, buttons, footer)


def _message(to, subject, text, html_body, files=()):
    m = EmailMessage()
    m["From"] = _env("SMTP_FROM") or formataddr(("Xanh24 Go!", "go@localhost"))
    m["To"] = to
    m["Subject"] = subject
    m.set_content(text)
    if html_body:
        m.add_alternative(html_body, subtype="html")
    for name, data in files:
        kind = (mimetypes.guess_type(name)[0] or "application/octet-stream").split("/", 1)
        m.add_attachment(data, maintype=kind[0], subtype=kind[1], filename=name)
    return m


def deliver(to, subject, text, html_body=None, files=()):
    """Gửi một thư, files: [(tên tệp, bytes)] đính kèm. Ném OSError/SMTPException nếu lỗi."""
    m = _message(to, subject, text, html_body, files)
    if os.environ.get("GO_MAIL_MODE") == "outbox":
        folder = Path(os.environ.get("XANH24_DATA_DIR", ".")) / "go-mail-outbox"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{int(time.time())}-{secrets.token_hex(3)}.eml").write_text(m.as_string(), encoding="utf-8")
        return
    host, port = _env("SMTP_HOST"), int(_env("SMTP_PORT") or "587")
    user, pw = _env("SMTP_USER"), "".join(_env("SMTP_PASSWORD").split())  # mật khẩu ứng dụng Gmail hiển thị có dấu cách: bỏ hết
    try:
        _send(host, port, user, pw, m)
    except smtplib.SMTPServerDisconnected as e:
        if port == 465:
            raise
        print(f"[go_mail] cổng {port} bị đóng kết nối ({e}); thử lại bằng SSL 465", flush=True)
        _send(host, 465, user, pw, m)


def _send(host, port, user, pw, m):
    stage = "connect"
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            s = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
        else:
            s = smtplib.SMTP(host, port, timeout=20)
        with s:
            if port != 465:
                stage = "starttls"
                s.starttls(context=ctx)
            stage = "login"
            s.login(user, pw)
            stage = "send"
            s.send_message(m)
    except (OSError, smtplib.SMTPException) as e:
        print(f"[go_mail] {host}:{port} lỗi ở bước {stage}: {type(e).__name__}: {e}", flush=True)
        if isinstance(e, smtplib.SMTPServerDisconnected):
            raise smtplib.SMTPServerDisconnected(f"{host}:{port} bước {stage}: {e}") from e
        raise


def flush(tx, limit=20):
    """Gửi các thư đang chờ. Thất bại 5 lần thì đánh dấu failed. Trả về số thư đã gửi."""
    if not ready():
        return 0
    sent = 0
    with tx() as cur:
        cur.execute("SELECT id, to_email, subject, body_text, body_html FROM partner.mail_queue WHERE status='pending' "
                    "ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED", (limit,))
        for mid, to, sub, text, hb in cur.fetchall():
            try:
                deliver(to, sub, text, hb)
                cur.execute("UPDATE partner.mail_queue SET status='sent', sent_at=now(), tries=tries+1, last_error=NULL WHERE id=%s", (mid,))
                sent += 1
            except (OSError, smtplib.SMTPException, ValueError) as e:
                cur.execute("UPDATE partner.mail_queue SET tries=tries+1, last_error=%s, status=CASE WHEN tries+1>=5 THEN 'failed' ELSE 'pending' END WHERE id=%s",
                            (str(e)[:300], mid))
    return sent
