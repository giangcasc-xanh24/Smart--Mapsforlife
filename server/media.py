"""Lưu trữ tệp tải lên: ảnh (tự tạo bản thu nhỏ), video, ảnh 360."""
import io
import os
import uuid

from PIL import Image, ImageOps

from db import UPLOAD_DIR, store_media

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
VIDEO_EXT = {".mp4", ".webm", ".m4v", ".mov"}
MAX_IMAGE_SIDE = 2400
MAX_PANO_SIDE = 8192
THUMB_SIDE = 480


MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
        ".mp4": "video/mp4", ".webm": "video/webm", ".m4v": "video/mp4", ".mov": "video/quicktime"}


def _persist(rel, fn):
    """Sao lưu tệp vào CSDL khi chạy Postgres (máy chủ không có ổ đĩa bền như Vercel)."""
    full = os.path.join(UPLOAD_DIR, rel, fn)
    with open(full, "rb") as f:
        store_media(rel.replace(os.sep, "/") + "/" + fn, f.read(), MIME.get(os.path.splitext(fn)[1].lower(), "application/octet-stream"))


def _paths(ext, sub=""):
    from datetime import datetime
    d = datetime.now()
    rel = os.path.join(sub or f"{d:%Y}", f"{d:%m}")
    os.makedirs(os.path.join(UPLOAD_DIR, rel), exist_ok=True)
    name = uuid.uuid4().hex[:16]
    return rel, name


def save_image_bytes(data, kind="image", sub=""):
    """Chuẩn hoá ảnh: xoay theo EXIF, giới hạn kích thước, JPEG/PNG, tạo thumbnail.
    kind='pano' giữ độ phân giải cao cho ảnh 360 (tỉ lệ 2:1)."""
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    limit = MAX_PANO_SIDE if kind == "pano" else MAX_IMAGE_SIDE
    if max(im.size) > limit:
        im.thumbnail((limit, limit), Image.LANCZOS)
    rel, name = _paths(".jpg", sub)
    if has_alpha and kind != "pano":
        fn = name + ".png"
        im.save(os.path.join(UPLOAD_DIR, rel, fn), optimize=True)
    else:
        fn = name + ".jpg"
        im.convert("RGB").save(os.path.join(UPLOAD_DIR, rel, fn), quality=85, optimize=True, progressive=True)
    th = im.copy()
    th.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.LANCZOS)
    tfn = name + "_t.jpg"
    th.convert("RGB").save(os.path.join(UPLOAD_DIR, rel, tfn), quality=80)
    _persist(rel, fn)
    _persist(rel, tfn)
    base = "/uploads/" + rel.replace(os.sep, "/") + "/"
    return {"url": base + fn, "thumb": base + tfn, "w": im.size[0], "h": im.size[1]}


def save_file_bytes(data, ext, sub=""):
    rel, name = _paths(ext, sub)
    fn = name + ext
    with open(os.path.join(UPLOAD_DIR, rel, fn), "wb") as f:
        f.write(data)
    _persist(rel, fn)
    return {"url": "/uploads/" + rel.replace(os.sep, "/") + "/" + fn}


def save_upload(data, filename, kind="image"):
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in IMAGE_EXT:
        return save_image_bytes(data, kind=kind)
    if ext in VIDEO_EXT:
        return save_file_bytes(data, ext)
    raise ValueError("Định dạng tệp không được hỗ trợ: " + (ext or "?"))


# ------------------------------------------------------------------ tệp lớn (video): tải thẳng lên Supabase Storage
# Vercel giới hạn thân yêu cầu/phản hồi 4,5 MB nên video không thể đi qua máy chủ. Trình duyệt xin link tải lên có chữ ký
# (/api/admin/upload/sign), gửi tệp thẳng lên bucket riêng tư, rồi dùng đường dẫn /media/<…>. Khi phát, /media/<…>
# chuyển hướng 302 sang link ký có hạn, nên tệp vẫn riêng tư và máy chủ không phải truyền dữ liệu.
import json as _json
import re as _re
import time as _time
import urllib.parse as _up
import urllib.request as _ur

DIRECT_MAX_BYTES = 200 * 1024 * 1024
MEDIA_PATH_RE = _re.compile(r"^\d{4}/\d{2}/[0-9a-f]{16}\.(mp4|webm|m4v|mov|jpg|jpeg|png|webp|gif)$")
SIGN_TTL = 2 * 86400
_sign_cache = {}


def storage_cfg():
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bucket = (os.environ.get("XANH24_MEDIA_BUCKET") or os.environ.get("XANH24_RELEASE_BUCKET") or "kiosk-releases").strip()
    return url, key, bucket


def _sb_post(path, payload):
    url, key, _ = storage_cfg()
    req = _ur.Request(f"{url}/storage/v1/{path}", data=_json.dumps(payload).encode(), method="POST",
                      headers={"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": "application/json"})
    with _ur.urlopen(req, timeout=15) as resp:
        return _json.loads(resp.read().decode() or "{}")


def direct_upload_ticket(filename, size):
    """Trả {upload_url, url, content_type} hoặc ném ValueError (lỗi người dùng) / RuntimeError (kho chưa sẵn sàng)."""
    from datetime import datetime
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in VIDEO_EXT and ext not in IMAGE_EXT:
        raise ValueError("Định dạng tệp không được hỗ trợ: " + (ext or "?"))
    try:
        size = int(size or 0)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise ValueError("Tệp rỗng")
    if size > DIRECT_MAX_BYTES:
        raise ValueError(f"Tệp quá lớn ({size / 1048576:.0f} MB). Tối đa {DIRECT_MAX_BYTES // 1048576} MB")
    url, key, bucket = storage_cfg()
    if not url or not key:
        raise RuntimeError("Chưa cấu hình kho lưu trữ tệp lớn (SUPABASE_URL / SUPABASE_SERVICE_KEY)")
    d = datetime.now()
    rel = f"{d:%Y}/{d:%m}/{uuid.uuid4().hex[:16]}{ext}"
    obj = "media/" + rel
    res = _sb_post(f"object/upload/sign/{bucket}/{_up.quote(obj)}", {})
    signed = res.get("url") or res.get("signedURL") or ""
    if not signed:
        raise RuntimeError("Kho lưu trữ không trả về link tải lên")
    upload_url = f"{url}/storage/v1{signed}" if signed.startswith("/") else signed
    return {"upload_url": upload_url, "url": "/media/" + rel, "content_type": MIME.get(ext, "application/octet-stream"), "size": size}


def media_signed_url(rel):
    """Link đọc có hạn cho /media/<rel>; lưu đệm trong bộ nhớ để mỗi lượt phát không phải gọi Supabase."""
    if not MEDIA_PATH_RE.match(rel or ""):
        return None
    hit = _sign_cache.get(rel)
    t = _time.time()
    if hit and hit[1] > t + 3600:
        return hit[0]
    url, key, bucket = storage_cfg()
    if not url or not key:
        return None
    try:
        res = _sb_post(f"object/sign/{bucket}/{_up.quote('media/' + rel)}", {"expiresIn": SIGN_TTL})
    except Exception as e:  # noqa
        print(f"  (media: không tạo được link ký: {type(e).__name__})")
        return None
    s = res.get("signedURL") or res.get("signedUrl") or ""
    if not s:
        return None
    full = f"{url}/storage/v1{s}" if s.startswith("/") else s
    if len(_sign_cache) > 2000:
        _sign_cache.clear()
    _sign_cache[rel] = (full, t + SIGN_TTL)
    return full
