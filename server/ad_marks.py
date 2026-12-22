"""Dấu "Meta AI" trong video: tìm bằng mẫu và GỠ LẠI đúng điểm ảnh nền, thay vì làm mờ.

Meta AI đóng chữ trắng bán trong suốt, cùng một hình, cùng độ đậm, và cứ ~4,5 giây lại mờ đi rồi hiện ở chỗ khác. Vì biết chính xác
hình chữ (ad_mark_meta.png = độ đậm từng điểm ảnh, dựng từ 7 video thật ở khung 720 điểm ảnh) nên tính ngược được nền:
    thấy = nền·(1 − a) + 255·a   →   nền = (thấy − 255·a) / (1 − a)
Nhờ vậy mép áo, hoạ tiết sau chữ còn nguyên; làm mờ cả dải (delogo) để lại vệt thấy rõ. Biểu tượng hoa cạnh chữ thì xoay liên tục,
không có mẫu cố định, nên vẫn dùng delogo cho ô nhỏ đó.

Ngôi sao Gemini cũng gỡ theo cách này: hình cố định, đứng yên suốt video, trắng đều một độ đậm (0,3 đến 0,7 tuỳ tệp) nên chỉ cần dò
đúng vị trí, cỡ và độ đậm quanh ô AI đã khoanh (snap). Mẫu ad_mark_gemini.png dựng từ 3 video thật.
"""
import functools
import os
import re
import subprocess

import numpy as np
from PIL import Image

BASE = 720                       # cạnh ngắn của khung hình lúc dựng mẫu
ICON = (-48, -1, 35, 35)         # biểu tượng hoa so với góc trên trái của mảnh chữ: x, y, rộng, cao
FIND, KEEP = .36, .12            # điểm khớp tối thiểu khi tìm (video thật: có dấu ≥ 0,43; không có ≤ 0,29) / độ đậm tối thiểu để gỡ
PADN = 12
SNAP = {"meta": .45, "gemini": .4}  # điểm khớp tối thiểu khi dò quanh ô AI đã khoanh


@functools.lru_cache(maxsize=16)
def template(s=1.0, name="meta"):
    im = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"ad_mark_{name}.png")).convert("L")
    if abs(s - 1) > 1e-3:
        im = im.resize((max(8, round(im.width * s)), max(4, round(im.height * s))), Image.BICUBIC)
    return np.asarray(im, np.float32) / 255


def _blur(x, r=7):
    """Trung bình ô vuông (2r+1), mép nhân bản."""
    k = 2 * r + 1
    for ax in (-2, -1):
        w = [(0, 0)] * x.ndim
        w[ax] = (r + 1, r)
        c = np.cumsum(np.pad(x, w, mode="edge"), axis=ax, dtype=np.float64)
        n = c.shape[ax]
        x = (np.take(c, range(k, n), axis=ax) - np.take(c, range(0, n - k), axis=ax)) / k
    return x.astype(np.float32)


def _hp(x):
    return x - _blur(x)


@functools.lru_cache(maxsize=16)
def _probe_tpl(s=1.0, name="meta"):
    t = _hp(np.pad(template(s, name), PADN))
    return t / np.linalg.norm(t)


def locate(gray):
    """(điểm khớp, x, y) của chỗ giống chữ Meta AI nhất trong ảnh xám đã đưa về cạnh ngắn 720."""
    h, t = _hp(gray), _probe_tpl()
    H, W = h.shape
    if H <= t.shape[0] or W <= t.shape[1]:
        return 0.0, 0, 0
    shape = (H + t.shape[0], W + t.shape[1])
    f = np.fft.irfft2(np.fft.rfft2(h, shape) * np.conj(np.fft.rfft2(t, shape)), shape)[:H - t.shape[0] + 1, :W - t.shape[1] + 1]
    c = np.pad(np.cumsum(np.cumsum(h.astype(np.float64) ** 2, 0), 1), ((1, 0), (1, 0)))
    th, tw = t.shape
    e = c[th:, tw:] - c[:-th, tw:] - c[th:, :-tw] + c[:-th, :-tw]
    s = f / np.sqrt(np.maximum(e, 1.0) + th * tw * .25)
    y, x = np.unravel_index(int(np.argmax(s)), s.shape)
    return float(s[y, x]), int(x) + PADN, int(y) + PADN


def strength(patch, s=1.0):
    """Độ đậm hiện tại của chữ trong mảnh (0 = không có, 1 = đậm như mẫu): chọn mức mà gỡ xong không còn thấy nét chữ, kể cả nét âm."""
    a, t = template(s), _probe_tpl(s)[PADN:-PADN, PADN:-PADN]
    g = patch.mean(-1) if patch.ndim == 3 else patch
    k = np.linspace(0, 1.25, 26, dtype=np.float32)
    al = np.minimum(a[None] * k[:, None, None], .9)
    r = np.clip((g[None] - 255 * al) / (1 - al), 0, 255)
    c = (_hp(r) * t[None]).sum((1, 2))
    i = int(np.argmax(c <= 0)) if (c <= 0).any() else len(k) - 1
    if i == 0:
        return 0.0
    return float(k[i - 1] + (k[i] - k[i - 1]) * c[i - 1] / (c[i - 1] - c[i]) if c[i] < c[i - 1] else k[i])


def level(rgb, x, y, s, name):
    """Độ đậm của dấu tại (x, y) trong ảnh H×W×3. Ngôi sao Gemini chạm sát mép mẫu nên phải đo kèm viền nền quanh nó."""
    th, tw = template(s, name).shape
    if name == "meta":
        return strength(rgb[y:y + th, x:x + tw].astype(np.float32), s)
    m = max(4, round(tw * .12))
    H, W = rgb.shape[:2]
    p = rgb[np.clip(np.arange(y - m, y + th + m), 0, H - 1)][:, np.clip(np.arange(x - m, x + tw + m), 0, W - 1)].astype(np.float32).mean(-1)
    a = np.pad(template(s, name), m)
    n = _near_mask(s, name, m)
    k = np.linspace(0, .9, 91, dtype=np.float32)
    al = a[None] * k[:, None, None]
    r = (p[None] - 255 * al) / (1 - al)
    # gỡ đúng mức thì ngay trong và ngay ngoài viền sao sáng như nhau, ở từng đoạn viền (lấy trung vị để hoạ tiết nền không kéo lệch)
    d = np.stack([(r * i).sum((1, 2)) / i.sum() - (r * o).sum((1, 2)) / o.sum() for i, o in n], 1)
    z = [float(np.interp(0, -d[:, j], k)) for j in range(d.shape[1])]
    return float(np.median(z))


@functools.lru_cache(maxsize=16)
def _near_mask(s, name, m):
    """Các cặp mặt nạ (dải trong, dải ngoài) dọc viền, chia 16 đoạn theo góc."""
    a = np.pad(template(s, name), m)
    r = max(1, round(a.shape[1] / 24))
    w = _blur(a, r)
    e = _blur((np.abs(a - .5) < .45).astype(np.float32), 1) > 0
    i, o = (a > .97) & (w < .97) & ~e, (a < .03) & (w > .03) & ~e
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    g = ((np.arctan2(yy - a.shape[0] / 2 + .5, xx - a.shape[1] / 2 + .5) / np.pi + 1) * 8).astype(int) % 16
    out = [((i & (g == j)).astype(np.float32), (o & (g == j)).astype(np.float32)) for j in range(16)]
    return [(u, v) for u, v in out if u.sum() >= 2 and v.sum() >= 2]


@functools.lru_cache(maxsize=16)
def _edge(s=1.0, name="meta"):
    """1 = điểm nằm trên viền nét chữ (kể cả 1 điểm ảnh bao ngoài): nén video làm nhoè chỗ này nên tính ngược không chuẩn."""
    a = np.pad(template(s, name), 1)
    n = np.stack([a[1 + j:a.shape[0] - 1 + j, 1 + i:a.shape[1] - 1 + i] for j in (-1, 0, 1) for i in (-1, 0, 1)])
    return ((n.max(0) > .06) & (n.min(0) < .42)).astype(np.float32)


def _sum5(x, r=2):
    p = np.pad(x, [(r, r), (r, r)] + [(0, 0)] * (x.ndim - 2), mode="edge")
    k = np.array([1, 3, 4, 3, 1], np.float32)
    H, W = x.shape[:2]
    p = sum(k[i] * p[i:i + H] for i in range(5))
    return sum(k[i] * p[:, i:i + W] for i in range(5))


def unmark(patch, g, s=1.0, name="meta"):
    al = np.minimum(template(s, name) * g, .9)[..., None]
    r = np.clip((patch - 255 * al) / (1 - al), 0, 255)
    e = _edge(s, name)[..., None]  # viền nét: lấy theo các điểm sạch ngay cạnh (bán kính 2), còn lại giữ nguyên
    w = 1 - e + .02
    near = _sum5(r * w) / _sum5(np.repeat(w, 3, 2))
    return np.clip(r * (1 - e) + near * e + .5, 0, 255).astype(np.uint8)


def _snap(g, name="meta"):
    if name != "meta":
        return g
    return 1.0 if .82 < g < 1.18 else min(g, 1.0)


def boxes_px(b, w, h):
    """((x, y, rộng, cao) mảnh chữ, (x, y, rộng, cao) biểu tượng, tỉ lệ) theo điểm ảnh của khung w×h."""
    s = b.get("ms") or min(w, h) / BASE
    th, tw = template(s, b["mark"]).shape
    x, y = min(max(0, round(b["mx"] * w)), w - tw), min(max(0, round(b["my"] * h)), h - th)
    if b["mark"] != "meta":
        return (x, y, tw, th), None, s
    ic = [round(v * s) for v in ICON]
    return (x, y, tw, th), (x + ic[0], y + ic[1], ic[2], ic[3]), s


def cover_still(rgb, b):
    """Gỡ chữ trên một khung (mảng H×W×3)."""
    (x, y, w, h), _, s = boxes_px(b, rgb.shape[1], rgb.shape[0])
    p = rgb[y:y + h, x:x + w].astype(np.float32)
    g = _snap(level(rgb, x, y, s, b["mark"]), b["mark"])
    if g > KEEP:
        rgb[y:y + h, x:x + w] = unmark(p, g, s, b["mark"])
    return rgb


def snap(ims, b):
    """Ô AI khoanh → ô kèm vị trí, cỡ và loại mẫu khớp đúng từng điểm ảnh; None nếu không giống mẫu nào (khi đó vẫn dùng delogo).
    ims: các khung (ảnh RGB cùng cỡ) có dấu; lấy trung bình nhiều khung thì nền động nhoà đi, dấu đứng yên hiện rõ."""
    W, H = ims[0].size
    bx, by, bw, bh = (v * k for v, k in zip(b["box"], (W, H, W, H)))
    m = max(bw, bh) * .35 + PADN
    x0, y0, x1, y1 = int(max(0, bx - m)), int(max(0, by - m)), int(min(W, bx + bw + m)), int(min(H, by + bh + m))
    if (x1 - x0) * (y1 - y0) > 1.5e6:
        return None
    crops = [np.asarray(im.crop((x0, y0, x1, y1)).convert("RGB"), np.float32) for im in ims]
    g = np.mean([_hp(c.mean(-1)) for c in crops], 0)
    tool = str(b.get("tool") or "").lower()
    best = None
    for name in ("meta",) if "meta" in tool else ("gemini",) if "gemini" in tool or "google" in tool else ("gemini", "meta"):
        base = template(1.0, name).shape[1]
        lo, hi = max(16, .3 * max(bw, bh)), 1.15 * bw
        ws = np.unique(np.round(np.geomspace(lo, max(lo, hi), 40)).astype(int))
        r = [(*_match(g, w / base, name), w) for w in ws]
        w = max(r)[3]
        r = max((*_match(g, v / base, name), v) for v in range(max(16, w - 6), w + 7))
        if r[0] >= SNAP[name] and (best is None or r[0] > best[0][0]):
            best = r, name, base
    if not best:
        return None
    (_, x, y, w), name, base = best
    s = w / base
    th, tw = template(s, name).shape
    k = float(np.median([level(c, x, y, s, name) for c in crops]))
    if k <= KEEP or (name != "meta" and k > .85):
        return None  # gần như không có, hoặc đặc kín: không còn nền phía sau để tính ngược
    o = {**b, "mark": name, "mx": round((x0 + x) / W, 6), "my": round((y0 + y) / H, 6), "ms": round(s, 5)}
    (X, Y, _, _), ic, _ = boxes_px(o, W, H)
    l, t, r, d = (X, Y, X + tw, Y + th) if not ic else (min(X, ic[0]), min(Y, ic[1]), X + tw, max(Y + th, ic[1] + ic[3]))
    l, t = max(0, l), max(0, t)
    return {**o, "box": [round(v, 5) for v in (l / W, t / H, (r - l) / W, (d - t) / H)]}


def _match(h, s, name):
    """(điểm khớp, x, y) của mẫu cỡ s trong mảnh đã lọc nền h."""
    t = _probe_tpl(s, name)
    H, W = h.shape
    if H < t.shape[0] or W < t.shape[1]:
        return -1.0, 0, 0
    f = np.fft.irfft2(np.fft.rfft2(h, h.shape) * np.conj(np.fft.rfft2(t, h.shape)), h.shape)[:H - t.shape[0] + 1, :W - t.shape[1] + 1]
    c = np.pad(np.cumsum(np.cumsum(h.astype(np.float64) ** 2, 0), 1), ((1, 0), (1, 0)))
    th, tw = t.shape
    e = c[th:, tw:] - c[:-th, tw:] - c[th:, :-tw] + c[:-th, :-tw]
    v = f / np.sqrt(np.maximum(e, 1.0) + th * tw * .25)
    y, x = np.unravel_index(int(np.argmax(v)), v.shape)
    return float(v[y, x]), int(x) + PADN, int(y) + PADN


# ------------------------------------------------------------------ đọc luồng khung hình từ ffmpeg
def _stream(exe, path, vf, w, h, ch, timeout=120):
    p = subprocess.Popen([exe, "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24" if ch == 3 else "gray", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = w * h * ch
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape((h, w, ch) if ch == 3 else (h, w))
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def fps_of(text):
    m = re.search(r"Video:.*?([\d.]+) fps", text)
    f = float(m[1]) if m else 25.0
    return f if 1 <= f <= 120 else 25.0


def find(exe, path, size, fps):
    """Các lần dấu Meta AI xuất hiện: [{tool, mark, box, mx, my, t0, t1}] (mx, my = góc mảnh chữ, theo tỉ lệ khung)."""
    W, H = size
    k = BASE / min(W, H)
    w, h = round(W * k / 2) * 2, round(H * k / 2) * 2
    spots = []
    for i, f in enumerate(_stream(exe, path, f"fps=1,scale={w}:{h}:flags=area", w, h, 1)):
        sc, x, y = locate(f.astype(np.float32))
        if sc >= FIND:
            for sp in spots:
                if abs(sp[0] - x) <= 2 and abs(sp[1] - y) <= 2:
                    sp[2] += 1
                    break
            else:
                spots.append([x, y, 1])
    out = []
    s = min(W, H) / BASE
    th, tw = template(s).shape
    for x, y, _ in spots:
        x0, y0 = _exact(exe, path, round(x / k), round(y / k), tw, th, W, H, s)
        g = np.array([strength(f.astype(np.float32), s) for f in _stream(exe, path, f"fps={fps},format=rgb24,crop={tw}:{th}:{x0}:{y0}", tw, th, 3)])
        if not len(g):
            continue
        on = _smooth(g) > KEEP
        for a, b in _runs(on, int(fps * .5)):
            if np.median(g[a:b]) < .5:
                continue  # chỉ là hoạ tiết nền thoáng giống
            m = int(fps * .3)  # lấn thêm 0,3 giây mỗi đầu cho đoạn mờ dần
            a, b = int(max(0, a - m)), int(min(len(g), b + m))
            mx, my = x0 / W, y0 / H
            _, ic, _ = boxes_px({"mark": "meta", "mx": mx, "my": my}, W, H)
            bx = [ic[0] / W, min(ic[1], y0) / H, (x0 + tw - ic[0]) / W, max(ic[3] + 1, th) / H]
            bx[0] = max(0.0, bx[0])
            out.append({"tool": "Meta AI", "mark": "meta", "box": [round(float(v), 5) for v in bx], "mx": round(float(mx), 6), "my": round(float(my), 6),
                        "t0": None if a == 0 else round(a / fps, 3), "t1": None if b >= len(g) else round(b / fps, 3)})
    return sorted(out, key=lambda r: r["t0"] or 0)


def _exact(exe, path, x, y, tw, th, W, H, s):
    """Video không phải cỡ 720: chỉnh vị trí đúng tới từng điểm ảnh ở cỡ thật (sai 1 điểm ảnh là thấy viền)."""
    if abs(s - 1) < 1e-3:
        return x, y
    r = 4
    cx, cy = max(0, x - r - PADN), max(0, y - r - PADN)
    cw, ch = min(W - cx, tw + 2 * (r + PADN)), min(H - cy, th + 2 * (r + PADN))
    acc = None
    for f in _stream(exe, path, f"fps=2,format=rgb24,crop={cw}:{ch}:{cx}:{cy}", cw, ch, 1):
        v = _hp(f.astype(np.float32))
        acc = v if acc is None else acc + v
    t = _probe_tpl(s)
    if acc is None or acc.shape[0] < t.shape[0] or acc.shape[1] < t.shape[1]:
        return x, y
    best = max(((float((acc[j:j + t.shape[0], i:i + t.shape[1]] * t).sum()), i, j)
                for j in range(acc.shape[0] - t.shape[0] + 1) for i in range(acc.shape[1] - t.shape[1] + 1)))
    return cx + best[1] + PADN, cy + best[2] + PADN


def _smooth(g):
    return np.median(np.stack([np.pad(g, 2, mode="edge")[i:i + len(g)] for i in range(5)]), 0)


def _runs(on, gap):
    r = []
    for i in np.flatnonzero(on):
        if r and i - r[-1][1] <= gap:
            r[-1][1] = i + 1
        else:
            r.append([i, i + 1])
    return [x for x in r if x[1] - x[0] >= 3]


def patch_video(exe, path, b, size, fps, dst):
    """Video nhỏ chỉ gồm mảnh chữ đã gỡ dấu (nén không mất), để chồng lại đúng chỗ. Trả (x, y)."""
    (x, y, w, h), _, s = boxes_px(b, *size)
    name = b["mark"]
    m = 0 if name == "meta" else min(max(4, round(w * .12)), x, y, size[0] - x - w, size[1] - y - h)
    big = [f for f in _stream(exe, path, f"fps={fps},format=rgb24,crop={w + 2 * m}:{h + 2 * m}:{x - m}:{y - m}", w + 2 * m, h + 2 * m, 3)]
    g = np.array([level(f, m, m, s, name) for f in big])
    fr = [f[m:m + h, m:m + w] for f in big]
    g = _smooth(g) if len(g) else g
    lo, hi = (0 if b.get("t0") is None else b["t0"]) * fps, (1e9 if b.get("t1") is None else b["t1"]) * fps
    if name != "meta" and len(g):  # dấu đứng yên, độ đậm không đổi: lấy chung một mức cho cả đoạn, nền động không làm nhấp nháy
        k = float(np.median(g[int(lo):int(min(hi, len(g))) + 1])) if lo < len(g) else 0
        g = np.where(g > k * .4, k, 0)
    p = subprocess.Popen([exe, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
                          "-c:v", "ffv1", "-pix_fmt", "bgr0", dst], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i, f in enumerate(fr):
        k = _snap(float(g[i]), name)
        p.stdin.write((unmark(f.astype(np.float32), k, s, name) if lo <= i <= hi and k > KEEP / 2 else f).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg patch")
    return x, y
