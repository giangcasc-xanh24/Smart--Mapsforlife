"""Xanh24 Go! — "đọc thiết kế": nhờ Claude (vision) mô tả từng khối chữ trong ảnh poster.

Kết quả là JSON đã chuẩn hoá (toạ độ 0..1): vị trí, nội dung, vai trò, kiểu chữ (lớp phông), màu, độ đậm, căn lề…
Phần trình duyệt (web/go/clean.js) dùng nó để xoá chữ cũ, còn web/go/render.js dùng nó để dàn chữ mới đúng phong cách thiết kế.

Cấu hình:  ANTHROPIC_API_KEY (hoặc GO_AI_KEY)   — bắt buộc
           GO_AI_MODEL (mặc định claude-sonnet-5-5), GO_AI_URL (mặc định https://api.anthropic.com/v1/messages)
Không có khoá → configured() = False; studio chuyển sang chế độ khoanh vùng chữ bằng tay.
"""
import base64
import json
import logging
import os
import re
import sys
import urllib.error
import urllib.request

FONT_CLASSES = ("serif_display", "serif_text", "serif_italic", "sans_heavy", "sans_text", "condensed", "condensed_heavy",
                "script_brush", "script_casual", "script_formal", "rounded")
ROLES = ("headline", "script", "subhead", "tagline", "badge", "info", "brand", "other")
ALIGNS = ("left", "center", "right")
MAX_BLOCKS = 30
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
NUMS = re.compile(r"-?\d+(?:\.\d+)?")

# Log đọc thiết kế: ra stderr để thấy trong Vercel Runtime Logs (Python mặc định chỉ in từ WARNING trở lên).
log = logging.getLogger("xanh24.go_design")
if not log.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("[go_design] %(levelname)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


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


def _json(v):
    """Mô hình đôi khi trả mảng/đối tượng lồng nhau dưới dạng chuỗi JSON — giải mã lại."""
    if isinstance(v, str) and v.strip()[:1] in ("[", "{"):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def _box(v, scale):
    """Đọc toạ độ khối về (x, y, w, h) theo thang `scale`. Chấp nhận [x,y,w,h], chuỗi "[...]", đối tượng
    {x,y,w|width,h|height} hoặc {x1,y1,x2,y2}/{left,top,right,bottom}, và [[x1,y1],[x2,y2]].
    Trả (box, ghi_chú) hoặc (None, lý_do)."""
    note = []
    v = _json(v)
    if isinstance(v, str):
        n = NUMS.findall(v)
        v = [float(t) for t in n] if len(n) == 4 else v
    if isinstance(v, dict):
        g = {str(k).lower(): x for k, x in v.items()}
        if all(k in g for k in ("x1", "y1", "x2", "y2")):
            v = [g["x1"], g["y1"], _num(g["x2"], -1e9, 1e9, 0) - _num(g["x1"], -1e9, 1e9, 0), _num(g["y2"], -1e9, 1e9, 0) - _num(g["y1"], -1e9, 1e9, 0)]
        elif all(k in g for k in ("left", "top", "right", "bottom")):
            v = [g["left"], g["top"], _num(g["right"], -1e9, 1e9, 0) - _num(g["left"], -1e9, 1e9, 0), _num(g["bottom"], -1e9, 1e9, 0) - _num(g["top"], -1e9, 1e9, 0)]
        else:
            v = [g.get("x"), g.get("y"), g.get("w", g.get("width")), g.get("h", g.get("height"))]
            if any(t is None for t in v):
                return None, "box_dict_keys:" + ",".join(sorted(g))[:60]
        note.append("box_dict")
    if isinstance(v, list) and len(v) == 2 and all(isinstance(t, (list, tuple)) and len(t) == 2 for t in v):
        (x1, y1), (x2, y2) = v
        v = [x1, y1, _num(x2, -1e9, 1e9, 0) - _num(x1, -1e9, 1e9, 0), _num(y2, -1e9, 1e9, 0) - _num(y1, -1e9, 1e9, 0)]
        note.append("box_pairs")
    if not isinstance(v, (list, tuple)) or len(v) != 4:
        return None, f"box_shape:{type(v).__name__}:{str(v)[:40]}"
    try:
        x, y, w, h = (float(t) for t in v)
    except (TypeError, ValueError):
        return None, f"box_nan:{str(v)[:40]}"
    if scale > 1 and 0 < max(x, y, w, h) <= 1:  # mô hình trả toạ độ 0..1 thay vì lưới 0-1000
        x, y, w, h = x * scale, y * scale, w * scale, h * scale
        note.append("box_fraction")
    # Dạng góc [x1,y1,x2,y2]: theo kiểu x,y,w,h thì tràn khỏi ảnh, theo kiểu góc thì nằm gọn trong ảnh.
    tol = scale * 1.02
    if (x + w > tol or y + h > tol) and x < w <= tol and y < h <= tol:
        w, h = w - x, h - y
        note.append("box_corners")
    return (x, y, w, h), ",".join(note)


def sanitize(raw, scale=1000, report=None):
    """Chuẩn hoá thiết kế: chỉ giữ trường biết, ép kiểu, toạ độ về 0..1. scale=1000 cho đầu ra của mô hình (lưới 0-1000),
    scale=1 cho thiết kế đã chỉnh từ studio (0..1). Trả về None nếu không có khối chữ nào.
    report (dict, tuỳ chọn) được điền: raw = số khối thô, kept = số khối giữ, dropped = [{i, id, text, reason}], fixed = [...]."""
    rep = report if isinstance(report, dict) else {}
    rep.update(raw=0, kept=0, dropped=[], fixed=[])
    raw = _json(raw)
    if not isinstance(raw, dict):
        rep["error"] = f"raw_not_dict:{type(raw).__name__}"
        return None
    src = _json(raw.get("blocks")) or []
    if not isinstance(src, list):
        rep["error"] = f"blocks_not_list:{type(src).__name__}"
        src = []
    rep["raw"] = len(src)
    if len(src) > MAX_BLOCKS:
        rep["dropped"] += [{"i": i, "reason": "over_max_blocks"} for i in range(MAX_BLOCKS, len(src))]
    blocks, ids = [], set()
    for i, b in enumerate(src[:MAX_BLOCKS]):
        b = _json(b)
        if not isinstance(b, dict):
            rep["dropped"].append({"i": i, "reason": f"not_object:{type(b).__name__}"})
            continue
        tag = {"i": i, "id": str(b.get("id") or "")[:12], "text": str(b.get("text") or "")[:40]}
        bx, why = _box(b.get("box"), scale)
        if bx is None:
            rep["dropped"].append({**tag, "reason": why})
            continue
        if why:
            rep["fixed"].append({**tag, "fix": why})
        x, y, w, h = (_num(v, 0, scale, 0) / scale for v in bx)
        x, y = min(x, .995), min(y, .995)
        w, h = min(w, 1 - x), min(h, 1 - y)
        if w < .008 or h < .004:
            rep["dropped"].append({**tag, "reason": f"too_small:{[round(t, 1) for t in bx]}"})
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
    rep["kept"] = len(blocks)
    if not blocks:
        return None
    p = _json(raw.get("palette"))
    p = p if isinstance(p, dict) else {}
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


def read(raw, mime, timeout=90, report=None):
    """Gọi Claude đọc ảnh → design đã chuẩn hoá. Ném AIError với thông báo tiếng Việt nếu lỗi.
    report (dict, tuỳ chọn) nhận thống kê của sanitize cùng stop_reason/model để ghi audit."""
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
        try:
            import ai_usage
            ai_usage.record("go_design", j.get("model") or body["model"], j.get("usage"))
        except Exception:
            pass
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (401, 403):
            raise AIError("Khoá ANTHROPIC_API_KEY không hợp lệ hoặc không có quyền")
        if code == 429:
            raise AIError("Dịch vụ AI đang quá tải, thử lại sau ít phút")
        raise AIError(f"Dịch vụ AI trả lỗi {code}")
    except Exception as e:  # mạng, hết giờ
        raise AIError(f"Không gọi được dịch vụ AI: {type(e).__name__}")
    rep = report if isinstance(report, dict) else {}
    rep.update(stop=j.get("stop_reason"), model=j.get("model"), out_tokens=(j.get("usage") or {}).get("output_tokens"))
    for c in (j.get("content") or []):
        if c.get("type") == "tool_use" and c.get("name") == TOOL["name"]:
            d = sanitize(c.get("input"), report=rep)
            texts = [b["text"][:30] for b in (d or {}).get("blocks", [])]
            log.info("read: model=%s stop=%s out_tokens=%s raw_blocks=%s kept=%s dropped=%s fixed=%s kept_texts=%s%s",
                     rep["model"], rep["stop"], rep["out_tokens"], rep["raw"], rep["kept"], len(rep["dropped"]), len(rep["fixed"]),
                     json.dumps(texts, ensure_ascii=False), f" error={rep['error']}" if rep.get("error") else "")
            for x in rep["dropped"]:
                log.warning("read: dropped %s", json.dumps(x, ensure_ascii=False))
            for x in rep["fixed"]:
                log.info("read: fixed %s", json.dumps(x, ensure_ascii=False))
            if rep["stop"] == "max_tokens":
                log.warning("read: output cut at max_tokens — blocks may be missing")
            if rep["dropped"] or rep["fixed"] or rep.get("error") or not rep["kept"]:
                log.warning("read: raw input head=%s", json.dumps(c.get("input"), ensure_ascii=False)[:1500])
            if d:
                return d
            raise AIError("AI không tìm thấy chữ nào trong ảnh")
    log.warning("read: no tool_use in response stop=%s content_types=%s", rep["stop"], [c.get("type") for c in (j.get("content") or [])])
    raise AIError("AI trả kết quả không đúng định dạng")
