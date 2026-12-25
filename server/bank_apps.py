"""Thanh toán ngay: mở thẳng app ngân hàng / ví trên điện thoại của khách với nội dung QR chuyển khoản.

Dùng deeplink công khai của VietQR (Casso) https://dl.vietqr.io/pay?app=<appId>&ba=<STK>@<mã NH>&am=<số tiền>&tn=<nội dung>
— app nào hỗ trợ tự điền thì mở sẵn màn chuyển khoản, app khác chỉ mở app (khách dán nội dung đã sao chép).
Danh sách app theo hệ điều hành lấy từ api.vietqr.io (cache 24 giờ, lưu vào settings để máy chủ khởi động lại không phải gọi lại),
lỗi mạng thì dùng danh sách dự phòng bên dưới. Không gửi số tài khoản hay mã đơn ra dịch vụ ngoài từ máy chủ:
deeplink được trình duyệt của khách mở trực tiếp.
"""
import json
import time
import unicodedata
import urllib.request
from urllib.parse import quote, urlencode

from flask import Blueprint, jsonify, request

from db import get_setting, set_setting

bank_apps = Blueprint("bank_apps", __name__)

DL = "https://dl.vietqr.io/pay"
SRC = "https://api.vietqr.io/v2/{os}-app-deeplinks"
TTL = 24 * 3600

# BIN NAPAS → mã ngân hàng VietQR dùng ở tham số ba= (deeplink cần mã, KHÔNG nhận BIN)
BIN_CODE = {
    "970418": "bidv", "970436": "vcb", "970415": "icb", "970422": "mb", "970407": "tcb", "970416": "acb",
    "970432": "vpb", "970423": "tpb", "970403": "stb", "970405": "vba", "970448": "ocb", "970441": "vib",
    "970443": "shb", "970437": "hdb", "970426": "msb", "970429": "scb", "970440": "seab", "970431": "eib",
    "970454": "vccb", "970428": "nab", "970449": "lpb", "970452": "klb", "970409": "bab", "970419": "ncb",
    "970412": "pvcb", "970406": "dob", "970400": "sgicb", "970430": "pgb", "970427": "vab", "970433": "vietbank",
    "970425": "abb", "970438": "bvb", "970414": "oceanbank", "970439": "pbvn", "970458": "uob", "970424": "shbvn",
}

FALLBACK = [  # khi api.vietqr.io không trả lời: các app phổ biến, cùng appId với deeplink
    ("bidv", "BIDV SmartBanking", "BIDV"), ("vcb", "VCB Digibank", "Vietcombank"), ("icb", "VietinBank iPay", "VietinBank"),
    ("mb", "MB Bank", "MB"), ("tcb", "Techcombank Mobile", "Techcombank"), ("acb", "ACB ONE", "ACB"),
    ("vpb", "VPBank NEO", "VPBank"), ("tpb", "TPBank Mobile", "TPBank"), ("vba", "Agribank Plus", "Agribank"),
    ("stb", "Sacombank Pay", "Sacombank"), ("ocb", "OCB OMNI", "OCB"), ("vib", "MyVIB", "VIB"),
    ("shb", "SHB Mobile", "SHB"), ("hdb", "HDBank", "HDBank"), ("msb", "MSB mBank", "MSB"),
]

# App nhận sẵn người nhận + số tiền + nội dung qua deeplink (theo bảng công bố của VietQR); app khác chỉ mở ra, khách chọn ảnh QR
AUTOFILL = {"bidv", "icb", "ocb", "acb", "mb"}

# Ví điện tử không có trong danh sách VietQR: mở thẳng bằng địa chỉ riêng của ví, khách quét ảnh QR trong ví.
# (mã, tên, scheme, gói Android). scheme rỗng: chỉ mở được trên Android, theo tên gói.
WALLETS = [("momo", "MoMo", "momo", "com.mservice.momotransfer"), ("zalopay", "Zalopay", "zalopay", "vn.com.vng.zalopay"),
           ("viettelmoney", "Viettel Money", "", "com.bplus.vtpay")]

_mem = {}


def _fallback():
    return [{"id": a, "name": n, "bank": b, "logo": ""} for a, n, b in FALLBACK]


def _clean(apps):
    out = []
    for a in apps or []:
        if not isinstance(a, dict):
            continue
        aid = str(a.get("appId") or "").strip().lower()
        if not aid or not aid.replace("-", "").replace("_", "").isalnum() or len(aid) > 30:
            continue
        logo = str(a.get("appLogo") or "")
        out.append({"id": aid, "name": str(a.get("appName") or aid)[:60], "bank": str(a.get("bankName") or "")[:80],
                    "logo": logo if logo.startswith("https://") else "", "n": int(a.get("monthlyInstall") or 0)})
    out.sort(key=lambda x: -x["n"])
    for a in out:
        a.pop("n", None)
    return out


def apps(os_):
    os_ = "android" if os_ == "android" else "ios"
    hit = _mem.get(os_)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    saved = get_setting(f"bank_apps_{os_}", {}) or {}
    if saved.get("apps") and time.time() - float(saved.get("at") or 0) < TTL:
        _mem[os_] = (float(saved["at"]), saved["apps"])
        return saved["apps"]
    lst = []
    try:
        req = urllib.request.Request(SRC.format(os=os_), headers={"User-Agent": "xanh24-go/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=6) as r:
            lst = _clean(json.loads(r.read().decode("utf-8")).get("apps"))
    except Exception as e:  # mạng lỗi: dùng bản đã lưu (dù cũ) hoặc danh sách dự phòng
        print(f"[bank_apps] {os_}: {e}")
    if lst:
        now = time.time()
        _mem[os_] = (now, lst)
        try:
            set_setting(f"bank_apps_{os_}", {"at": now, "apps": lst})
        except Exception:
            pass
        return lst
    return saved.get("apps") or _fallback()


def wallets(os_):
    out = []
    for wid, name, scheme, pkg in WALLETS:
        if os_ == "android":  # chưa cài thì ra trang của ví trên Google Play
            store = quote(f"https://play.google.com/store/apps/details?id={pkg}", safe="")
            url = f"intent://#Intent;scheme={scheme or wid};package={pkg};S.browser_fallback_url={store};end"
        elif scheme:
            url = f"{scheme}://"
        else:
            continue
        out.append({"id": wid, "name": name, "bank": "Ví điện tử", "logo": "", "auto": False, "url": url})
    return out


def listing(os_):
    """Danh sách cho bảng chọn: app tự điền trước, rồi ví, rồi các ngân hàng còn lại."""
    rows = [dict(a, auto=a["id"] in AUTOFILL) for a in apps(os_)]
    return [a for a in rows if a["auto"]] + wallets(os_) + [a for a in rows if not a["auto"]]


def pay_fields(bin_, account_no, amount, content, holder=""):
    """Tham số deeplink cho đơn nạp (trình duyệt tự ghép appId + url quay lại). None nếu không biết mã ngân hàng."""
    code = BIN_CODE.get(str(bin_ or "").strip())
    acc = "".join(ch for ch in str(account_no or "") if ch.isalnum())
    if not code or not acc:
        return None
    d = {"ba": f"{acc}@{code}", "am": str(int(amount or 0)), "tn": str(content or "")[:50]}
    if holder:  # tên người nhận không dấu (app ngân hàng hiển thị kiểu này)
        bn = unicodedata.normalize("NFD", str(holder).replace("Đ", "D").replace("đ", "d"))
        d["bn"] = "".join(ch for ch in bn if unicodedata.category(ch) != "Mn").upper()[:50]
    return d


def deeplink(app_id, fields=None, back=""):
    p = {"app": app_id}
    p.update(fields or {})
    if back:
        p["url"] = back
    return DL + "?" + urlencode(p)


@bank_apps.route("/api/public/bank-apps")
def api_bank_apps():
    os_ = (request.args.get("os") or "").lower()
    os_ = os_ if os_ in ("ios", "android") else "ios"
    r = jsonify(ok=True, os=os_, apps=listing(os_), base=DL)
    r.headers["Cache-Control"] = "public, max-age=3600"
    return r
