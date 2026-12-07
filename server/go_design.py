"""Xanh24 Go! — "đọc thiết kế": nhờ Claude (vision) mô tả từng khối chữ trong ảnh poster.

Kết quả là JSON đã chuẩn hoá (toạ độ 0..1): vị trí, nội dung, vai trò, kiểu chữ (lớp phông), màu, độ đậm, căn lề…
Phần trình duyệt (web/go/clean.js) dùng nó để xoá chữ cũ, còn web/go/render.js dùng nó để dàn chữ mới đúng phong cách thiết kế.

Cấu hình:  ANTHROPIC_API_KEY (hoặc GO_AI_KEY)   — bắt buộc
           GO_AI_MODEL (mặc định claude-sonnet-5-5), GO_AI_URL (mặc định https://api.anthropic.com/v1/messages)
Không có khoá → configured() = False; studio chuyển sang chế độ khoanh vùng chữ bằng tay.
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request

FONT_CLASSES = ("serif_display", "serif_text", "serif_italic", "sans_heavy", "sans_text", "condensed", "condensed_heavy",
                "script_brush", "script_casual", "script_formal", "rounded")
ROLES = ("headline", "script", "subhead", "tagline", "badge", "info", "brand", "other")
ALIGNS = ("left", "center", "right")
MAX_BLOCKS = 30
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class AIError(Exception):
    pass


def _key():
    return (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("GO_AI_KEY") or "").strip()


def configured():
    return bool(_key())


SYSTEM = (
    "You are a meticulous art director reading a finished poster/ad image so that its text can be replaced by new text "
    "in exactly the same typographic style. Report every piece of visible text. Be precise with geometry: all boxes use a "
    "0-1000 grid (x, y, width, height) relative to the whole image, drawn as tight as possible around the glyphs of ONE block "
    "(include ascenders/descenders, exclude drop shadows). A block is one visually coherent text group with a single font, color "
    "and size (a two-line headline in one style is ONE block; a script word in another style is a separate block)."
)

PROMPT = (
    "Read this design. For each text block give: the exact text; role (headline = the main message, script = handwritten/brush/"
    "decorative lettering, subhead, tagline, badge = text on a button/pill/sticker, info = address/phone/hours/URL, brand, other); "
    "box; fill color of the letters as #rrggbb (not the outline or shadow); font class chosen by letterform from the allowed list; "
    "weight 100-900; italic; upper (is it set in ALL CAPS); track (letter-spacing in em, 0 for normal, ~0.3 for widely spaced caps); "
    "align (how the lines inside the block are aligned); lines (number of lines); shadow (true if it has a drop shadow, glow or outline). "
    "Set erase=false ONLY for lettering that is part of a photograph or product (shop sign, label on a package) or an actual logo mark "
    "that must stay; everything else is erase=true. Also give the overall palette (bg = dominant background color, text = main text "
    "color, accent = the most characteristic highlight color of the lettering), and name the blocks that a new message should map to: "
    "head = the block that holds the main message, acc = the block whose style suits emphasised words (usually the script/brush lettering "
    "in the accent color; omit if none), sub = the block for a secondary line (omit if none). Use ids b1, b2, ..."
)

TOOL = {
    "name": "report_design",
    "description": "Report the text blocks and typographic style of the design.",
    "input_schema": {
        "type": "object",
        "required": ["blocks", "palette"],
        "properties": {
            "summary": {"type": "string", "description": "One sentence: what the design is and its mood."},
            "palette": {"type": "object", "properties": {"bg": {"type": "string"}, "text": {"type": "string"}, "accent": {"type": "string"}}},
            "head": {"type": "string"}, "acc": {"type": "string"}, "sub": {"type": "string"},
            "blocks": {
                "type": "array", "maxItems": MAX_BLOCKS,
                "items": {
                    "type": "object", "required": ["id", "text", "role", "box", "color", "font"],
                    "properties": {
                        "id": {"type": "string"}, "text": {"type": "string"}, "role": {"type": "string", "enum": list(ROLES)},
                        "box": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                        "color": {"type": "string"}, "font": {"type": "string", "enum": list(FONT_CLASSES)},
                        "weight": {"type": "integer"}, "italic": {"type": "boolean"}, "upper": {"type": "boolean"},
                        "track": {"type": "number"}, "align": {"type": "string", "enum": list(ALIGNS)},
                        "lines": {"type": "integer"}, "shadow": {"type": "boolean"}, "erase": {"type": "boolean"},
                    },
                },
            },
        },
    },
}


def _num(v, lo, hi, d):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return d
    return max(lo, min(hi, v))


def _hex(v, d):
    return v.lower() if isinstance(v, str) and HEX.match(v) else d


def sanitize(raw, scale=1000):
    """Chuẩn hoá thiết kế: chỉ giữ trường biết, ép kiểu, toạ độ về 0..1. scale=1000 cho đầu ra của mô hình (lưới 0-1000),
    scale=1 cho thiết kế đã chỉnh từ studio (0..1). Trả về None nếu không có khối chữ nào."""
    if not isinstance(raw, dict):
        return None
    blocks, ids = [], set()
    for i, b in enumerate((raw.get("blocks") or [])[:MAX_BLOCKS]):
        if not isinstance(b, dict) or not isinstance(b.get("box"), list) or len(b["box"]) != 4:
            continue
        x, y, w, h = (_num(v, 0, scale, 0) / scale for v in b["box"])
        x, y = min(x, .995), min(y, .995)
        w, h = min(w, 1 - x), min(h, 1 - y)
        if w < .008 or h < .004:
            continue
        bid = re.sub(r"[^a-z0-9_]", "", str(b.get("id") or f"b{i + 1}").lower())[:12] or f"b{i + 1}"
        if bid in ids:
            bid = f"b{i + 1}"
        ids.add(bid)
        blocks.append({
            "id": bid, "text": str(b.get("text") or "")[:140],
            "role": b.get("role") if b.get("role") in ROLES else "other",
            "box": [round(x, 4), round(y, 4), round(w, 4), round(h, 4)],
            "color": _hex(b.get("color"), "#ffffff"),
            "font": b.get("font") if b.get("font") in FONT_CLASSES else "sans_heavy",
            "weight": int(_num(b.get("weight"), 100, 900, 600) // 100 * 100), "italic": bool(b.get("italic")),
            "upper": bool(b.get("upper")), "track": round(_num(b.get("track"), 0, .6, 0), 3),
            "align": b.get("align") if b.get("align") in ALIGNS else "center",
            "lines": int(_num(b.get("lines"), 1, 4, 1)), "shadow": bool(b.get("shadow")),
            "erase": b.get("erase") is not False,
        })
    if not blocks:
        return None
    p = raw.get("palette") if isinstance(raw.get("palette"), dict) else {}
    out = {"v": 1, "engine": raw.get("engine") if raw.get("engine") in ("claude", "manual") else "claude", "summary": str(raw.get("summary") or "")[:200],
           "palette": {"bg": _hex(p.get("bg"), "#111111"), "text": _hex(p.get("text"), "#ffffff"), "accent": _hex(p.get("accent"), "#ffc83d")},
           "blocks": blocks}
    for k in ("head", "acc", "sub"):
        if raw.get(k) in ids:
            out[k] = raw[k]
    c = raw.get("clean")
    if isinstance(c, dict):
        out["clean"] = {"masked": round(_num(c.get("masked"), 0, 1, 0), 4)}
    return out


def read(raw, mime, timeout=90):
    """Gọi Claude đọc ảnh → design đã chuẩn hoá. Ném AIError với thông báo tiếng Việt nếu lỗi."""
    key = _key()
    if not key:
        raise AIError("Chưa cấu hình ANTHROPIC_API_KEY")
    if mime not in ("image/jpeg", "image/png", "image/webp"):
        raise AIError("Định dạng ảnh không hỗ trợ")
    body = {
        "model": os.environ.get("GO_AI_MODEL", "claude-sonnet-5-5"), "max_tokens": 6000, "system": SYSTEM,
        "tools": [TOOL], "tool_choice": {"type": "tool", "name": TOOL["name"]},
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(raw).decode()}},
            {"type": "text", "text": PROMPT}]}],
    }
    req = urllib.request.Request(os.environ.get("GO_AI_URL", "https://api.anthropic.com/v1/messages"), data=json.dumps(body).encode(),
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (401, 403):
            raise AIError("Khoá ANTHROPIC_API_KEY không hợp lệ hoặc không có quyền")
        if code == 429:
            raise AIError("Dịch vụ AI đang quá tải, thử lại sau ít phút")
        raise AIError(f"Dịch vụ AI trả lỗi {code}")
    except Exception as e:  # mạng, hết giờ
        raise AIError(f"Không gọi được dịch vụ AI: {type(e).__name__}")
    for c in (j.get("content") or []):
        if c.get("type") == "tool_use" and c.get("name") == TOOL["name"]:
            d = sanitize(c.get("input"))
            if d:
                return d
            raise AIError("AI không tìm thấy chữ nào trong ảnh")
    raise AIError("AI trả kết quả không đúng định dạng")
