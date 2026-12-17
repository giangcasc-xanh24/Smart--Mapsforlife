"""Hẹn giờ bật/tắt màn hình kiosk, đồng bộ hai chiều giữa trang quản trị và thiết bị.

Lưu ở devices.config.power (JSON, không cần bảng/migration mới):
    {"on": true,                      # bật hẹn giờ
     "rules": [{"days": [1,2,3,4,5], "on": "07:00", "off": "21:30"}],   # 1 = Thứ 2 … 7 = Chủ nhật, giờ Việt Nam
     "hw": false,                     # thử gửi lệnh hẹn giờ nguồn cho bo mạch (chỉ một số bo màn quảng cáo hỗ trợ)
     "rev": 1765890000000,            # mốc sửa (mili giây): bản mới hơn thắng, dù sửa ở admin hay trên máy
     "by": "admin:giang" | "device"}
Mỗi quy tắc là một khung BẬT trong các ngày đã chọn; ngoài mọi khung là TẮT. Giờ tắt ≤ giờ bật nghĩa là bật qua đêm
(vd 18:00 → 02:00). Không có quy tắc nào khi đang bật hẹn giờ = luôn bật (để an toàn, không bao giờ tắt cả ngày vì nhập thiếu).

Hai chiều:
  - Admin sửa ở /admin → Đội màn hình: lưu với rev mới, app nhận qua heartbeat (config.power) trong ≤ 1 phút.
  - Kỹ thuật viên sửa trong Menu kỹ thuật trên máy: app gửi POST /api/device/v1/power (có chữ ký) với rev của máy;
    máy chủ nhận nếu rev mới hơn bản đang lưu. Mất mạng thì app giữ bản trên máy và gửi lại khi có mạng.
  - App báo trạng thái đã áp dụng trong heartbeat (metrics.power: rev, state on/off, next, cách tắt) → admin thấy
    thiết bị đã nhận lịch nào, đang bật hay đang ngủ.
"""
import re

TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
MAX_RULES = 6
DAY_NAMES = {1: "T2", 2: "T3", 3: "T4", 4: "T5", 5: "T6", 6: "T7", 7: "CN"}


def clean_power(raw):
    """Kiểm tra lịch hẹn giờ; trả dict sạch ({} = chưa đặt) hoặc chuỗi lỗi."""
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict):
        return "Lịch hẹn giờ không hợp lệ"
    rules = []
    for i, r in enumerate(raw.get("rules") or []):
        if not isinstance(r, dict):
            return "Lịch hẹn giờ không hợp lệ"
        try:
            days = sorted({int(d) for d in (r.get("days") or [])})
        except (TypeError, ValueError):
            return f"Khung giờ {i + 1}: ngày không hợp lệ"
        if not days or any(d < 1 or d > 7 for d in days):
            return f"Khung giờ {i + 1}: chọn ít nhất một ngày"
        on, off = str(r.get("on") or "").strip(), str(r.get("off") or "").strip()
        if not TIME_RE.match(on) or not TIME_RE.match(off):
            return f"Khung giờ {i + 1}: giờ bật / tắt dạng HH:MM (vd 07:00)"
        if on == off:
            return f"Khung giờ {i + 1}: giờ bật và giờ tắt phải khác nhau"
        rules.append({"days": days, "on": on, "off": off})
    if len(rules) > MAX_RULES:
        return f"Tối đa {MAX_RULES} khung giờ"
    out = {"on": bool(raw.get("on")) and bool(rules), "rules": rules, "hw": bool(raw.get("hw"))}
    try:
        rev = int(raw.get("rev") or 0)
    except (TypeError, ValueError):
        rev = 0
    if rev > 0:
        out["rev"] = rev
    by = str(raw.get("by") or "")[:60]
    if by:
        out["by"] = by
    return out


def from_config(conf):
    """Lịch đang lưu trong devices.config (dict đã parse)."""
    c = clean_power((conf or {}).get("power"))
    return c if isinstance(c, dict) else {}


def summary(p):
    """Mô tả ngắn cho admin / nhật ký: "T2–T6 07:00→21:30; T7, CN 08:00→18:00"."""
    if not p or not p.get("on"):
        return "Không hẹn giờ (luôn bật)"
    parts = []
    for r in p.get("rules") or []:
        d = r["days"]
        if d == list(range(1, 8)):
            ds = "Hằng ngày"
        elif len(d) > 2 and d == list(range(d[0], d[-1] + 1)):
            ds = f"{DAY_NAMES[d[0]]}–{DAY_NAMES[d[-1]]}"
        else:
            ds = ", ".join(DAY_NAMES[x] for x in d)
        parts.append(f"{ds} bật {r['on']} tắt {r['off']}")
    return "; ".join(parts)


def clean_report(raw):
    """Trạng thái app báo trong heartbeat (đã làm sạch, chỉ các trường biết trước)."""
    if not isinstance(raw, dict):
        return None
    out = {}
    try:
        out["rev"] = int(raw.get("rev") or 0)
    except (TypeError, ValueError):
        out["rev"] = 0
    st = raw.get("state")
    out["state"] = st if st in ("on", "off") else "on"
    sc = raw.get("screen")
    if sc in ("on", "off"):
        out["screen"] = sc  # đèn nền màn hình thật đang sáng hay tối (PowerManager.isInteractive)
    if raw.get("lock_bad") is True:
        out["lock_bad"] = True  # máy không bật lại được sau lockNow() → ngủ kiểu phủ đen
    for k, n in (("next", 40), ("method", 30), ("hw", 60), ("src", 10)):
        v = raw.get(k)
        if v not in (None, ""):
            out[k] = str(v)[:n]
    return out
