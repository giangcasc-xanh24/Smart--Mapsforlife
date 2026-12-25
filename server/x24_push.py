"""Thông báo đẩy ra điện thoại, máy tính (Web Push) cho mục "Người thân & bạn bè" (Giang 25/12/2026).

Người dùng bấm "Bật thông báo" trên từng máy; trình duyệt cấp một địa chỉ nhận tin (endpoint) và khoá mã hoá riêng, lưu ở x24_push.
Nội dung mã hoá theo RFC 8291 + 8188, ký VAPID theo RFC 8292, chỉ dùng thư viện cryptography có sẵn, không cần dịch vụ hay khoá mới:
khoá VAPID suy ra từ khoá bí mật của máy chủ (auth.secret). Đổi khoá bí mật thì trang tự đăng ký lại lần mở sau.
Thông báo KHÔNG mang nội dung tin nhắn hay tình trạng sức khoẻ, vì màn hình khoá ai cũng nhìn thấy.
Tắt: XANH24_PUSH=0. Bảng tạo cùng mục Mai chăm sóc người thân (XANH24_CARE=1).
"""
import base64
import hashlib
import json
import os
import re
import struct
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from db import ex, now, q

SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_push(
  k TEXT PRIMARY KEY, uid INTEGER NOT NULL,
  endpoint TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
  ua TEXT DEFAULT '', fails INTEGER DEFAULT 0, created_at INTEGER, sent_at INTEGER
);
CREATE INDEX IF NOT EXISTS x24_push_u ON x24_push(uid)
"""
MAX_DEVICES = 8          # mỗi tài khoản nhận trên nhiều nhất bấy nhiêu máy, máy cũ nhất bị thay
WAIT = 3                 # giây: người gửi không phải chờ lâu hơn khi dịch vụ đẩy tin chậm
MAX_FAILS = 20
# Chỉ gửi tới máy chủ đẩy tin của các hãng trình duyệt: địa chỉ do trình duyệt khách gửi lên nên không được tin
HOSTS = re.compile(r"^(fcm\.googleapis\.com|jmt17\.google\.com|updates\.push\.services\.mozilla\.com|[a-z0-9-]+\.push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)$")


def on():
    return os.environ.get("XANH24_PUSH", "1").strip() != "0"


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s):
    s = str(s or "").strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ------------------------------------------------------------------ khoá + mã hoá
def _point(pub):
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(salt, ikm, info, n):
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)


_KEY = {}


def _vapid():
    """Khoá P-256 suy ra từ khoá bí mật của máy chủ: mọi máy chủ cùng một khoá, không phải lưu thêm ở đâu."""
    from auth import secret
    s = secret()
    if _KEY.get("s") != s:
        n = int.from_bytes(_hkdf(b"xanh24-web-push", s.encode(), b"vapid-p256-v1", 48), "big") % (ec.SECP256R1().group_order - 1) + 1
        k = ec.derive_private_key(n, ec.SECP256R1())
        _KEY.clear()
        _KEY.update(s=s, k=k, pub=b64(_point(k.public_key())), jwt={})
    return _KEY


def public_key():
    return _vapid()["pub"]


def _auth(endpoint):
    v = _vapid()
    u = urlsplit(endpoint)
    aud = f"{u.scheme}://{u.netloc}"
    exp = (int(time.time()) // 21600 + 3) * 21600  # còn hạn 12-18 giờ, đổi mã 6 giờ một lần (Apple: không quá 1 lần/giờ, hạn không quá 1 ngày)
    if v["jwt"].get(aud, ("", 0))[1] != exp:
        import x24_guest
        head = b64(b'{"typ":"JWT","alg":"ES256"}') + "." + b64(json.dumps({"aud": aud, "exp": exp, "sub": x24_guest.public_base()}).encode())
        r, s = decode_dss_signature(v["k"].sign(head.encode(), ec.ECDSA(hashes.SHA256())))
        v["jwt"][aud] = (head + "." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big")), exp)
    return f"vapid t={v['jwt'][aud][0]}, k={v['pub']}"


def encrypt(data, p256dh, auth, salt=None, key=None):
    """RFC 8291 (aes128gcm, một bản ghi). salt, key chỉ truyền vào khi thử với ví dụ của RFC."""
    ua = unb64(p256dh)
    key = key or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    me = _point(key.public_key())
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
    ikm = _hkdf(unb64(auth), shared, b"WebPush: info\0" + ua + me, 32)
    body = AESGCM(_hkdf(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)).encrypt(_hkdf(salt, ikm, b"Content-Encoding: nonce\0", 12), data + b"\x02", None)
    return salt + struct.pack(">IB", 4096, len(me)) + me + body


# ------------------------------------------------------------------ máy nhận tin
def _k(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()


def save(uid, d, ua=""):
    """Lưu máy nhận tin. Máy đổi sang tài khoản khác thì chuyển hẳn sang tài khoản đó."""
    keys = d.get("keys") if isinstance(d.get("keys"), dict) else {}
    ep, p, a = str(d.get("endpoint") or "")[:1000], str(keys.get("p256dh") or "")[:200], str(keys.get("auth") or "")[:100]
    try:
        u = urlsplit(ep)
        if u.scheme != "https" or u.port or u.username or not HOSTS.match(u.hostname or ""):
            return False
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p))
        if len(unb64(a)) != 16:
            return False
    except ValueError:
        return False
    ex("INSERT INTO x24_push(k,uid,endpoint,p256dh,auth,ua,fails,created_at) VALUES(?,?,?,?,?,?,0,?) "
       "ON CONFLICT(k) DO UPDATE SET uid=excluded.uid, p256dh=excluded.p256dh, auth=excluded.auth, ua=excluded.ua, fails=0, created_at=excluded.created_at",
       (_k(ep), uid, ep, p, a, str(ua or "")[:200], now()))
    for r in q("SELECT k FROM x24_push WHERE uid=? ORDER BY created_at DESC, k", (uid,))[MAX_DEVICES:]:
        ex("DELETE FROM x24_push WHERE k=?", (r["k"],))
    return True


def drop(endpoint):
    """Ai biết địa chỉ nhận tin thì chính là máy đó, nên tắt được cả khi đã đăng xuất."""
    ex("DELETE FROM x24_push WHERE k=?", (_k(str(endpoint or "")[:1000]),))


# ------------------------------------------------------------------ gửi
def _post(endpoint, body, headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(endpoint, data=body, headers=headers, method="POST"), timeout=WAIT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        print(f"  (x24 push: {type(e).__name__})")
        return 0


_POOL = ThreadPoolExecutor(max_workers=12)


def send(items, only=""):
    """items: [(uid, {t: tiêu đề, b: nội dung, u: đường dẫn mở ra, g: nhóm tin, hot: khẩn})]. Không bao giờ ném lỗi: tin vẫn nằm trong ứng dụng.
    Trả số máy đã nhận."""
    try:
        return _send(items, only) if on() and items else 0
    except Exception as e:
        print(f"  (x24 push: {type(e).__name__}: {str(e)[:120]})")
        return 0


def _send(items, only):
    jobs = {}
    for uid, d in items:
        for r in q("SELECT p.* FROM x24_push p JOIN cms_accounts a ON a.id=p.uid AND a.active=1 WHERE p.uid=?", (uid,)):
            if only and r["k"] != _k(only):
                continue
            try:
                body = encrypt(json.dumps(d, ensure_ascii=False).encode(), r["p256dh"], r["auth"])
            except ValueError:
                ex("DELETE FROM x24_push WHERE k=?", (r["k"],))
                continue
            h = {"Content-Type": "application/octet-stream", "Content-Encoding": "aes128gcm", "TTL": str(int(d.get("ttl") or 86400)), "Urgency": "high", "Authorization": _auth(r["endpoint"])}
            if d.get("g") and not d.get("call"):  # chuông gọi đến phải kêu nhiều lần nên không gộp; máy đang tắt: chỉ giữ tin mới nhất của mỗi cuộc trò chuyện
                h["Topic"] = b64(hashlib.sha256(f"{uid}|{d['g']}".encode()).digest())[:32]
            jobs[_POOL.submit(_post, r["endpoint"], body, h)] = r
    n = 0
    for f in wait(jobs, timeout=WAIT + 1).done:
        r, st = jobs[f], f.result()
        if 200 <= st < 300:
            n += 1
            ex("UPDATE x24_push SET fails=0, sent_at=? WHERE k=?", (now(), r["k"]))
        elif st in (404, 410) or (st in (400, 401, 403) and (r["fails"] or 0) >= 2) or (r["fails"] or 0) >= MAX_FAILS:
            ex("DELETE FROM x24_push WHERE k=?", (r["k"],))  # khách đã gỡ quyền hoặc xoá ứng dụng
        else:
            print(f"  (x24 push: {urlsplit(r['endpoint']).hostname} trả {st})")
            ex("UPDATE x24_push SET fails=fails+1 WHERE k=?", (r["k"],))
    return n
