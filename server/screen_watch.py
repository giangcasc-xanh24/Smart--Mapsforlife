"""Giám sát màn hình từ ảnh chụp: phát hiện màn đen / trắng xoá / đứng hình / mất kết nối, cảnh báo Telegram.

- Mỗi ảnh app gửi lên (screen_shots.device_shot) được phân tích ngay bằng Pillow: thu nhỏ 64×36, đo độ sáng
  trung bình và độ tương phản (độ lệch chuẩn), tính dấu vân tay ảnh (dHash 64 bit) để so với ảnh trước.
    · black   : rất tối và gần như một màu (màn đen, mất hình)
    · blank   : rất sáng và gần như một màu (trắng xoá, trang lỗi)
    · flat    : một màu bất kỳ, không có nội dung
    · frozen  : FROZEN_N ảnh liên tiếp gần như giống hệt (màn quảng cáo luôn đổi nội dung nên giống hệt = đứng hình)
- Mất kết nối: heartbeat cũ hơn OFFLINE_SEC. Kiểm tra khi có heartbeat bất kỳ, khi mở trang quản trị và qua
  /api/public/screens/cron (đặt cron-job.org gọi mỗi 5 phút, header Authorization: Bearer <CRON_SECRET>).
- Trạng thái từng màn trong bảng settings (khoá watch:<mã màn>), không tạo bảng mới. Mỗi sự cố ghi vào dv_logs.
- Telegram: token bot ở biến môi trường TELEGRAM_BOT_TOKEN (bí mật), chat nhận cảnh báo đặt trong /admin.
  Cùng một sự cố một màn chỉ báo lại sau REMIND_SEC; hết sự cố thì báo "đã bình thường".
"""
import io
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

from flask import Blueprint, jsonify, request

from auth import audit, require
from db import ex, get_setting, now, q, set_setting

screen_watch = Blueprint("screen_watch", __name__)

OFFLINE_SEC = 10 * 60
FROZEN_N = 3
REMIND_SEC = 3 * 3600
RECENT_MAX = 300
_last_sweep = [0]

ISSUE_VI = {
    "black": "Màn hình đen",
    "blank": "Màn hình trắng xoá",
    "flat": "Màn hình chỉ một màu, không có nội dung",
    "frozen": "Màn hình đứng hình",
    "offline": "Mất kết nối",
}


# ------------------------------------------------------------------ phân tích ảnh
def analyze(jpeg):
    """→ {"mean", "std", "hash", "verdict"}; verdict ∈ ok | black | blank | flat. Lỗi đọc ảnh → None."""
    try:
        from PIL import Image, ImageStat
        im = Image.open(io.BytesIO(jpeg)).convert("L")
    except Exception:
        return None
    small = im.resize((64, 36))
    st = ImageStat.Stat(small)
    mean, std = st.mean[0], st.stddev[0]
    h = im.resize((9, 8)).getdata()
    px = list(h)
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0)
    # Phần lớn ảnh đen kịt (vùng quảng cáo đen, chỉ còn thanh logo/QR ở mép): vẫn là màn đen với người xem.
    dark = sum(1 for v in small.getdata() if v < 16) / (64 * 36)
    verdict = "ok"
    if (std < 6 and mean < 18) or dark >= 0.7:
        verdict = "black"
    elif std < 6 and mean > 238:
        verdict = "blank"
    elif std < 2.5:
        verdict = "flat"
    return {"mean": round(mean, 1), "std": round(std, 1), "dark": round(dark, 2), "hash": f"{bits:016x}", "verdict": verdict}


def _hamming(a, b):
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except (TypeError, ValueError):
        return 64


def _is_video(ad_id):
    if not ad_id:
        return False
    try:
        r = q("SELECT media_type FROM ads WHERE id=?", (int(ad_id),), one=True)
        return bool(r) and r["media_type"] == "video"
    except Exception:
        return False


def _playing(code):
    """App vẫn ghi lượt phát của 2 quảng cáo khác nhau trong 10 phút qua → không treo (ảnh giống nhau chỉ vì
    quảng cáo ảnh tĩnh lặp lại trùng lúc chụp)."""
    try:
        r = q("SELECT COUNT(DISTINCT ad_id) n FROM dv_plays WHERE device_code=? AND started_at>?", (code, now() - 600), one=True)
        return bool(r) and (r["n"] or 0) >= 2
    except Exception:
        return False


def _state(code):
    s = get_setting(f"watch:{code}", None)
    return s if isinstance(s, dict) else {}


def _save(code, s):
    set_setting(f"watch:{code}", s)


# ------------------------------------------------------------------ nhận một ảnh mới
def on_shot(dv, rel, jpeg, ad_id):
    """Gọi sau khi lưu ảnh. Không bao giờ làm hỏng việc nhận ảnh."""
    try:
        _on_shot(dv, rel, jpeg, ad_id)
    except Exception as e:  # noqa
        print(f"  (watch: phân tích ảnh {dv.get('device_code')} lỗi: {type(e).__name__}: {str(e)[:200]})")


def _asleep(dv):
    """Màn đang trong giờ tắt theo lịch hẹn giờ (app báo trong heartbeat): ảnh đen lúc này là bình thường."""
    try:
        r = q("SELECT metrics FROM dv_devices WHERE uid=?", (dv["uid"],), one=True)
        return ((json.loads((r["metrics"] if r else None) or "{}") or {}).get("power") or {}).get("state") == "off"
    except Exception:
        return False


def _on_shot(dv, rel, jpeg, ad_id):
    code = dv["device_code"]
    if _asleep(dv):
        return
    a = analyze(jpeg)
    if not a:
        return
    s = _state(code)
    same = s.get("same", 0) + 1 if s.get("hash") and _hamming(s["hash"], a["hash"]) <= 2 else 1
    s.update(hash=a["hash"], same=same, shot_at=now())
    verdict = a["verdict"]
    # Ảnh chụp cửa sổ CÓ thấy khung hình video trong WebView (đã kiểm trên OP-01), nên ảnh đen lúc đang phát video là
    # màn đen thật. Video có thể có cảnh đen ngắn (mở/kết), nên đen khi đang phát video chỉ báo động từ ảnh đen thứ 2 liên tiếp.
    dark_run = s.get("dark_run", 0) + 1 if verdict in ("black", "flat") else 0
    s["dark_run"] = dark_run
    frozen = same >= FROZEN_N and not _playing(code)
    shot_issue = verdict if verdict != "ok" else ("frozen" if frozen else "")
    issue = shot_issue
    if verdict in ("black", "flat") and _is_video(ad_id) and dark_run < 2:
        issue = (s.get("issues") or {}).get("screen", {}).get("kind", "")  # giữ nguyên trạng thái, chưa báo
    recent = s.get("recent") or {}
    recent[rel.rsplit("/", 1)[-1]] = shot_issue or "ok"
    if len(recent) > RECENT_MAX:
        recent = dict(sorted(recent.items())[-RECENT_MAX:])
    s["recent"] = recent
    s["last"] = {"mean": a["mean"], "std": a["std"], "verdict": issue or "ok"}
    _transition(dv, s, "screen", issue, jpeg)
    _save(code, s)


def _transition(dv, s, slot, issue, jpeg=None):
    """slot "screen" (từ ảnh) hoặc "net" (mất kết nối): báo khi bắt đầu, nhắc sau REMIND_SEC, báo khi hết."""
    code, t = dv["device_code"], now()
    cur = (s.get("issues") or {}).get(slot) or {}
    issues = s.setdefault("issues", {})
    if issue:
        if cur.get("kind") != issue:
            issues[slot] = {"kind": issue, "since": t, "alerted": t}
            _log(dv, "warn", f"watch.{issue}", ISSUE_VI.get(issue, issue))
            alert(code, f"⚠️ [CẢNH BÁO] Màn {code}: {ISSUE_VI.get(issue, issue)} lúc {_hm(t)}.\n{_hint(issue)}", jpeg)
        elif t - cur.get("alerted", 0) >= REMIND_SEC:
            cur["alerted"] = t
            alert(code, f"⏰ Màn {code} vẫn còn: {ISSUE_VI.get(issue, issue)} (từ {_hm(cur.get('since', t))}).", jpeg)
    elif cur:
        issues.pop(slot, None)
        _log(dv, "info", "watch.ok", f"Hết sự cố: {ISSUE_VI.get(cur.get('kind'), cur.get('kind'))}")
        alert(code, f"✅ Màn {code} đã bình thường lại lúc {_hm(t)} (sự cố: {ISSUE_VI.get(cur.get('kind'), '')}, "
                    f"kéo dài {max(1, (t - cur.get('since', t)) // 60)} phút).", jpeg)


def _hint(issue):
    return {
        "black": "Kiểm tra nguồn/đèn nền màn, cáp tín hiệu, hoặc app đang phát video lỗi.",
        "blank": "Thường do trang kiosk lỗi hoặc mất mạng ở app cũ: thử 'Tải lại nội dung' trong menu kỹ thuật.",
        "flat": "Màn không có nội dung: kiểm tra app và quảng cáo đang phát.",
        "frozen": "Nhiều ảnh liên tiếp giống hệt nhau: app có thể bị treo, hãy khởi động lại app.",
        "offline": "Màn không gửi tín hiệu: kiểm tra điện, Wi-Fi/mạng của màn.",
    }.get(issue, "")


def _hm(t):
    from datetime import datetime, timedelta, timezone
    return datetime.fromtimestamp(t, timezone(timedelta(hours=7))).strftime("%H:%M %d/%m")


def _log(dv, level, typ, msg):
    try:
        ex("INSERT INTO dv_logs(device_uid,level,type,message,data,at) VALUES(?,?,?,?,?,?)",
           (dv["uid"], level, typ, msg[:500], "{}", now()))
    except Exception:
        pass


# ------------------------------------------------------------------ mất kết nối
def sweep(force=False):
    """Kiểm tra màn mất kết nối; chạy tối đa 1 lần/phút mỗi tiến trình (trừ khi force)."""
    t = now()
    if not force and t - _last_sweep[0] < 60:
        return 0
    _last_sweep[0] = t
    n = 0
    try:
        rows = q("SELECT uid, device_code, last_seen FROM dv_devices WHERE status='active'")
    except Exception:
        return 0
    for r in rows:
        dv = dict(r)
        if not dv.get("device_code"):
            continue
        try:
            s = _state(dv["device_code"])
            off = bool(dv.get("last_seen")) and t - int(dv["last_seen"]) > OFFLINE_SEC
            before = json.dumps(s.get("issues") or {}, sort_keys=True)
            _transition(dv, s, "net", "offline" if off else "")
            if json.dumps(s.get("issues") or {}, sort_keys=True) != before:
                _save(dv["device_code"], s)
                n += 1
        except Exception as e:  # noqa
            print(f"  (watch: kiểm tra {dv.get('device_code')} lỗi: {type(e).__name__})")
    return n


def status(code):
    s = _state(code)
    return {"issues": s.get("issues") or {}, "last": s.get("last") or {}, "recent": s.get("recent") or {}}


# ------------------------------------------------------------------ Telegram
def _token():
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()


def _chats():
    v = get_setting("watch_telegram_chats", "") or ""
    return [c.strip() for c in str(v).replace(";", ",").split(",") if c.strip()]


_last_error = [""]

TG_HINT = {
    "chat not found": "Không tìm thấy chat: người nhận chưa bấm Start với bot, hoặc mã chat sai (mã của bot là phần số đầu token, không dùng làm mã chat).",
    "bots can't send messages to bots": "Mã chat đang là mã của một bot. Hãy dùng mã tài khoản người nhận (hỏi @userinfobot) hoặc mã nhóm (-100…).",
    "bot was blocked by the user": "Người nhận đã chặn bot: mở bot trong Telegram và bấm Bỏ chặn / Start.",
    "upgraded to a supergroup": "Nhóm đã được nâng cấp nên đổi mã (-100…): bấm Tìm nhóm để lấy mã mới.",
    "unauthorized": "Token bot sai hoặc đã bị thu hồi: lấy lại token ở @BotFather, cập nhật TELEGRAM_BOT_TOKEN và Redeploy.",
    "not found": "Token bot sai: kiểm tra TELEGRAM_BOT_TOKEN.",
}


def _explain(e):
    """Lỗi Telegram → câu tiếng Việt dễ hiểu (Telegram trả JSON có 'description')."""
    desc = str(e)
    try:
        body = e.read().decode()  # urllib.error.HTTPError
        desc = json.loads(body).get("description") or body
    except Exception:
        pass
    low = desc.lower()
    for k, v in TG_HINT.items():
        if k in low:
            return f"{v} (Telegram: {desc[:120]})"
    return f"Telegram: {desc[:160]}"


def alert(code, text, jpeg=None, chats=None):
    """Gửi tới mọi chat đã cấu hình; ảnh kèm theo nếu có. Trả số chat gửi thành công."""
    tok, ok = _token(), 0
    if not tok:
        return 0
    for chat in (chats or _chats()):
        try:
            if jpeg:
                _tg_photo(tok, chat, text, jpeg)
            else:
                _tg(tok, "sendMessage", {"chat_id": chat, "text": text})
            ok += 1
        except Exception as e:  # noqa
            _last_error[0] = f"Chat {chat}: {_explain(e)}"
            print(f"  (watch: gửi Telegram tới {chat} lỗi: {_last_error[0][:300]})")
    return ok


def _tg(tok, method, payload):
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=urllib.parse.urlencode(payload).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode() or "{}")


def _tg_photo(tok, chat, caption, jpeg):
    b = uuid.uuid4().hex
    parts = []
    for k, v in (("chat_id", chat), ("caption", caption[:1000])):
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="screen.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + jpeg + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode() or "{}")


# ------------------------------------------------------------------ quản trị
@screen_watch.route("/api/admin/watch/config", methods=["GET", "PUT"])
@require("devices.manage")
def admin_watch_config():
    if request.method == "PUT":
        d = request.get_json(silent=True) or {}
        chats = [c.strip() for c in str(d.get("chats") or "").replace(";", ",").split(",") if c.strip()]
        if any(not c.lstrip("-").isdigit() and not c.startswith("@") for c in chats) or len(chats) > 10:
            return jsonify(error="Chat Telegram là số (VD 123456789 hoặc -100… cho nhóm) hoặc @tên_kênh, cách nhau dấu phẩy"), 400
        set_setting("watch_telegram_chats", ",".join(chats))
        audit("devices.watch_config", "settings", "watch_telegram_chats")
    return jsonify(chats=",".join(_chats()), token_set=bool(_token()), offline_min=OFFLINE_SEC // 60, frozen_n=FROZEN_N)


@screen_watch.route("/api/admin/watch/test", methods=["POST"])
@require("devices.manage")
def admin_watch_test():
    if not _token():
        return jsonify(error="Chưa đặt biến môi trường TELEGRAM_BOT_TOKEN trên Vercel (đặt xong cần Redeploy)"), 400
    if not _chats():
        return jsonify(error="Chưa nhập chat nhận cảnh báo"), 400
    _last_error[0] = ""
    n = alert("", "✅ Xanh24 Go!: cảnh báo màn hình đã kết nối Telegram. Khi màn đen, đứng hình hoặc mất kết nối, tin sẽ gửi về đây.")
    if not n:
        return jsonify(error=_last_error[0] or "Telegram không nhận. Kiểm tra token, và người nhận đã bấm Start với bot chưa"), 502
    return jsonify(ok=True, sent=n)


@screen_watch.route("/api/admin/watch/chats")
@require("devices.manage")
def admin_watch_chats():
    """Nút "Tìm nhóm": liệt kê các nhóm/kênh/người đã nhắn hoặc thêm bot (Telegram getUpdates, giữ 24 giờ),
    cộng các chat đã thấy trước đây (lưu ở settings watch_tg_seen) để khỏi phải chép mã tay."""
    tok = _token()
    if not tok:
        return jsonify(error="Chưa đặt biến môi trường TELEGRAM_BOT_TOKEN trên Vercel (đặt xong cần Redeploy)"), 400
    try:
        me = (_tg(tok, "getMe", {}) or {}).get("result") or {}
        ups = (_tg(tok, "getUpdates", {"limit": 100, "allowed_updates": json.dumps(
            ["message", "my_chat_member", "channel_post", "edited_message", "chat_member"])}) or {}).get("result") or []
    except Exception as e:  # noqa
        msg = _explain(e)
        if "webhook" in msg.lower():
            msg = "Bot đang dùng webhook nên không đọc được danh sách nhóm. Xoá webhook (deleteWebhook) hoặc nhập mã nhóm bằng tay. " + msg
        return jsonify(error=msg), 502
    seen = get_setting("watch_tg_seen", None) or {}
    if not isinstance(seen, dict):
        seen = {}
    for u in ups:
        for k in ("message", "edited_message", "channel_post", "my_chat_member", "chat_member"):
            ch = (u.get(k) or {}).get("chat") or {}
            if "id" not in ch:
                continue
            cid = str(ch["id"])
            title = ch.get("title") or " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) or ch.get("username") or cid
            st = ((u.get("my_chat_member") or {}).get("new_chat_member") or {}).get("status") if k == "my_chat_member" else None
            item = seen.get(cid) or {}
            item.update({"title": str(title)[:80], "type": ch.get("type") or "", "at": int(time.time())})
            if st:
                item["left"] = st in ("left", "kicked")
            seen[cid] = item
            mig = (u.get(k) or {}).get("migrate_to_chat_id")
            if mig:  # nhóm thường được nâng thành siêu nhóm: mã mới -100…, mã cũ không dùng được nữa
                item["left"] = True
                seen[str(mig)] = {"title": item["title"], "type": "supergroup", "at": int(time.time())}
    if len(seen) > 50:
        seen = dict(sorted(seen.items(), key=lambda kv: -kv[1].get("at", 0))[:50])
    set_setting("watch_tg_seen", seen)
    cur = set(_chats())
    items = [{"id": cid, "title": v.get("title"), "type": v.get("type"), "added": cid in cur}
             for cid, v in sorted(seen.items(), key=lambda kv: (kv[1].get("type") == "private", -kv[1].get("at", 0)))
             if not v.get("left")]
    return jsonify(items=items, bot=me.get("username") or "")


@screen_watch.route("/api/public/screens/cron", methods=["GET", "POST"])
def screens_cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    return jsonify(ok=True, changed=sweep(force=True), at=int(time.time()))
