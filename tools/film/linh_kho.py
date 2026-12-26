#!/usr/bin/env python3
"""Tạo kho khung hình của Linh từ ảnh gốc: chạy tay khi có ảnh mới, máy dựng hằng ngày KHÔNG cần tệp này.

  pip install numpy opencv-python-headless onnxruntime
  python tools/film/linh_kho.py van-phong anh.png --models <thư mục onnx> [--thu]     --thu: chỉ ra một tấm xem thử các trạng thái

Ra stage/linh/<tên>.webp (ảnh gốc), .mp4 (256 tư thế đầu x 11 trạng thái), .json (vị trí mặt). Thêm bối cảnh mới: khai ở SETS dưới đây,
SHOT trong stage/page.html và SHOT trong render.py. Khoảng 4 giây một khung trên 4 nhân, cả kho chừng 20 phút.

Mô hình: LivePortrait (giấy phép MIT), bản onnx ở github.com/facefusion/facefusion-assets, release models-3.0.0:
live_portrait_{feature_extractor,motion_extractor,stitcher,generator}.onnx. Chỉ dùng cho Linh, nhân vật ảo của Xanh24; không dùng với ảnh người có thật.
"""
import argparse
import json
import math
import os
import subprocess

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
K, U = 16, 16             # số tư thế dựng bằng mô hình, số bước nội suy giữa hai tư thế
NS = 11   # số trạng thái mặt: 0-6 miệng khép hờ tới mở, 7-8 cười, 9-10 mắt lim dim và nhắm (chỉ lấy dải mắt)
# crop: phần ảnh dùng; box: tâm và cạnh ô vuông quanh mặt; pose: biên độ gật, quay, nghiêng (độ); keep: vùng giữ nguyên (tay, điện thoại);
# talk: 7 mức miệng, giữ nguyên độ cười để nét mặt không đổi khi nói (anh Giang 26/12: cười vừa phải, đừng mím chặt môi); laugh: 2 mức cười; face, top, chin, eye: toạ độ trong ảnh gốc cho máy quay;
# up (tuỳ chọn): phóng ảnh gốc lên mấy lần trước khi làm (ảnh nhỏ), mọi toạ độ tính trên ảnh đã phóng; zoom, y (tuỳ chọn): khung dọc quay gần hơn, khuôn mặt nằm ở phần nào của chiều cao; side=1: khung ngang kéo dài mép ảnh ra hai bên (chỉ hợp nền trời, biển)
# CHUẨN NÉT MẶT LINH (anh Giang duyệt 27/12/2026, tập mẫu mau-moi-ho-tu-nhien.mp4). Ảnh mới, khung hình mới đều theo chuẩn này:
#   nghe: môi khép hờ, không mím (aaa 52, smile .6); nói: khe hở răng trên, môi dưới từ 4% tới 17% bề ngang miệng (g), độ cười giữ nguyên .6-.65 ở mọi mức;
#   cười: smile .2-.3, mắt hơi nheo (blink 2-3); chớp mắt: blink 8 rồi 15; đầu gật 2-3 độ, quay 3,5-5 độ, nghiêng 2-2,6 độ.
#   Nhịp (plan() trong stage/page.html): khoảng 2,4 lần mở miệng mỗi giây, mỗi khung hình đổi tối đa 0,85 mức khi nói, 0,2 mức khi cười. 1,9 lần/giây là chậm quá.
#   Ảnh đang cười, môi dưới tựa vào răng: khai edge và dùng GAP. Ảnh đã há miệng thấy bên trong (van-phong, hanh-lang): không cần edge, tự chọn dãy aaa sao cho mức 0 khép hờ, mức 6 hở rõ.
# edge: mép trên của môi dưới trong ảnh gốc, cho ảnh Linh đang cười che hàm răng dưới (xem part); g: khe hở răng trên, môi dưới
GAP = [dict(aaa=52, smile=.6), dict(aaa=24, smile=.6)] + [dict(aaa=6, smile=.65, eee=e, g=g) for g, e in ((.04, 0), (.07, 2), (.1, 4), (.135, 6), (.17, 8))]
SETS = {
    "san-khau": dict(crop=(0, 0, 961, 1443), box=(451, 560, 1150), pose=(3.2, 5, 2.6), face=(451, 560), top=165, chin=862, eye=(180, 395, 520, 215),
                     edge=[(345, 724), (362, 738), (380, 752), (397, 763), (416, 772), (435, 773), (447, 772), (478, 768), (502, 756), (522, 745), (540, 736), (556, 724), (572, 708)],
                     talk=GAP, laugh=[dict(aaa=20, smile=.3, blink=2), dict(aaa=4, smile=.2, blink=3, g=.06)]),
    "van-phong": dict(crop=(0, 320, 1080, 1880), box=(545, 830, 620), pose=(2.2, 2.4, 1.4), face=(545, 830), top=540, chin=1075, eye=(400, 715, 330, 130),
                      keep=[(0, .5), (.235, .5), (.25, .6), (.27, .72), (.30, .85), (.36, 1), (0, 1)],
                      talk=[dict(aaa=a, smile=.4) for a in (68, 42, 24, 10, -2, -12, -22)], laugh=[dict(aaa=22, smile=.25, blink=2), dict(aaa=8, smile=.15, blink=3)]),
    "bien": dict(up=2, side=1, crop=(0, 8, 1256, 1216), box=(636, 410, 680), pose=(2.6, 4, 2), face=(636, 410), top=66, chin=650, eye=(470, 320, 310, 104),
                 edge=[(563, 517), (575, 527), (584, 534), (597, 541), (612, 546), (630, 548), (645, 548), (660, 545), (676, 538), (692, 531), (703, 524), (712, 514), (722, 500)],
                     talk=GAP, laugh=[dict(aaa=20, smile=.3, blink=2), dict(aaa=4, smile=.2, blink=3, g=.06)]),
    "hanh-lang": dict(crop=(0, 238, 1080, 1570), box=(575, 870, 720), pose=(2.6, 3.4, 2), face=(575, 860), top=530, chin=1132, eye=(405, 745, 300, 125),
                      talk=[dict(aaa=a, smile=.5) for a in (72, 63, 54, 45, 36, 27, 17)], laugh=[dict(aaa=64, smile=.25, blink=2), dict(aaa=46, smile=.15, blink=3)]),
    "san-truong": dict(crop=(100, 505, 985, 1885), box=(605, 900, 600), pose=(2.4, 3.6, 2), face=(605, 920), top=685, chin=1120, eye=(490, 868, 235, 80),
                       edge=[(552, 1020), (563, 1027), (572, 1034), (583, 1040), (593, 1045), (605, 1045), (618, 1044), (630, 1039), (641, 1036), (650, 1033), (658, 1029), (666, 1023), (674, 1015)],
                     talk=GAP, laugh=[dict(aaa=20, smile=.3, blink=2), dict(aaa=4, smile=.2, blink=3, g=.06)]),
}


def rot(p, y, r):
    p, y, r = (math.radians(v) for v in (p, y, r))
    X = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Y = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    Z = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    return (Z @ Y @ X).T.astype(np.float32)


def expr(aaa=0, eee=0, woo=0, smile=0, blink=0, g=0):
    """Độ lệch biểu cảm trên 21 điểm mốc của LivePortrait. aaa dương = ngậm, âm = há."""
    e = np.zeros((1, 21, 3), np.float32)
    for i, j, v in ((20, 1, smile * -.01), (14, 1, smile * -.02), (17, 1, smile * .0065), (17, 2, smile * .003), (13, 1, smile * -.00275), (16, 1, smile * -.00275), (3, 1, smile * -.0035), (7, 1, smile * -.0035),
                    (19, 1, aaa * .001), (19, 2, aaa * .0001), (17, 1, aaa * -.0001), (20, 2, eee * -.001), (20, 1, eee * -.001), (14, 1, eee * -.001),
                    (14, 1, woo * .001), (3, 1, woo * -.0005), (7, 1, woo * -.0005), (17, 2, woo * -.0005),
                    (11, 1, blink * -.001), (13, 1, blink * .0003), (15, 1, blink * -.001), (16, 1, blink * .0003)):
        e[0, i, j] += v
    return e


def pose(i, a):
    t = 2 * math.pi * i / K
    return dict(dp=a[0] * (.7 * math.sin(2 * t + .6) + .4 * math.sin(t + 2)), dy=a[1] * (math.sin(t) + .2 * math.sin(2 * t + 1)), dr=a[2] * math.sin(t + .9))


def part(im, edge, chin, d):
    """Tách môi dưới khỏi hàm răng trên d điểm ảnh. Ảnh gốc đang cười, môi dưới tựa vào răng; mô hình chưa từng thấy bên trong miệng nên bảo há là nó vẽ thêm một hàm răng dưới rất giả.
    edge: đường mép trên của môi dưới, từ khoé trái sang khoé phải. Môi dưới và cằm trượt xuống, khe hở tô màu khoang miệng, hơi hồng ở chỗ lưỡi."""
    H, W = im.shape[:2]
    ex, ey = np.array(edge, np.float32).T
    x = np.arange(W, dtype=np.float32)
    yl = cv2.GaussianBlur(np.interp(x, ex, ey).astype(np.float32)[None], (0, 0), (ex[-1] - ex[0]) * .02)[0]
    u = (x - (ex[0] + ex[-1]) / 2) / ((ex[-1] - ex[0]) / 2)
    lip, jaw = d * np.clip(1 - u * u, 0, 1) ** .95, d * np.exp(-np.abs(u / 1.25) ** 4)
    ease = lambda q: (lambda t: t * t * (3 - 2 * t))(np.clip(q, 0, 1))
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    v = lambda y: (y - yl) / (chin - yl)
    down = lambda y: (lip * (1 - ease(v(y) / .8)) + jaw * ease(v(y) / .8)) * (1 - .4 * ease(v(y) - .1)) * (1 - ease((v(y) - 1) / .7)) * (y >= yl - .5)
    src = np.maximum(Y, yl)
    for _ in range(12):
        src = np.maximum(Y - down(src), yl)
    out = cv2.remap(im, X, np.where(Y < yl, Y, src).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    k = np.clip((Y - yl) / np.maximum(lip, 1), 0, 1)[..., None]
    tongue = (ease((k[..., 0] - .35) / .6) * np.clip(1 - (u / .75) ** 2, 0, 1))[..., None]
    fill = np.array([19, 17, 42], np.float32) * (1 - tongue) + np.array([54, 56, 132], np.float32) * tongue
    soft = max(1., (chin - ey.mean()) * .012)
    a = (np.clip((Y - yl) / soft + .5, 0, 1) * np.clip((yl + lip - Y) / soft + .5, 0, 1) * np.clip(lip / soft, 0, 1))[..., None]
    shade = np.exp(-np.clip(Y - yl - lip, 0, None) / (soft * 2)) * (Y > yl + lip) * np.clip(lip / soft, 0, 1) * .35   # mép trong môi dưới hơi tối
    return np.clip(out * (1 - shade[..., None]) * (1 - a) + fill * a, 0, 255).astype(np.uint8)


class Bank:
    def __init__(self, c, im, models):
        import onnxruntime as ort
        self.c = c
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(os.environ.get("LINH_THREADS", 0))   # chạy nhiều cảnh cùng lúc thì đặt 1
        self.net = {n: ort.InferenceSession(f"{models}/live_portrait_{n}.onnx", so) for n in ("feature_extractor", "motion_extractor", "stitcher", "generator")}
        (cx, cy, sz), (H, W) = c["box"], im.shape[:2]
        x0, y0 = int(cx - sz / 2), int(cy - sz / 2)
        M = np.array([[512 / sz, 0, 256 - cx * 512 / sz], [0, 512 / sz, 256 - cy * 512 / sz]], np.float32)
        crop = cv2.warpAffine(im, M, (512, 512), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        self.im, self.M, self.y0x0, self.srcs = im, M, (y0, x0), {}
        x = self._x(crop)
        p, y, r, self.s, t, *_ = self.net["motion_extractor"].run(None, {"input": x})
        self.pyr = [float(np.ravel(v)[0]) for v in (p, y, r)]
        self.t = t.copy()
        self.t[0, 2] = 0
        self.sz = sz
        self.box = [max(0, x0), max(0, y0), min(W, x0 + sz), min(H, y0 + sz)]
        self.off = (self.box[0] - x0, self.box[1] - y0)
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.use(0)
        self.hi0 = self.hi
        px = np.arange(sz)   # mép ô tan vào ảnh gốc; mép nằm ngoài ảnh thì không cần
        vx = np.minimum(np.where(x0 > 0, px, 1e9), np.where(x0 + sz < W, sz - 1 - px, 1e9))
        vy = np.minimum(np.where(y0 > 0, px, 1e9), np.where(y0 + sz < H, sz - 1 - px, 1e9))
        e = np.clip(np.minimum(vx[None], vy[:, None]) / (sz * .1), 0, 1)
        e = (e * e * (3 - 2 * e)).astype(np.float32)
        if c.get("keep"):
            m = np.ones((sz, sz), np.float32)
            cv2.fillPoly(m, [(np.array(c["keep"]) * sz).astype(np.int32)], 0)
            e *= cv2.GaussianBlur(m, (0, 0), sz * .012)
        self.edge = e[..., None]

    def _x(self, crop):
        return (cv2.resize(crop, (256, 256), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(np.float32) / 255).transpose(2, 0, 1)[None]

    def use(self, g):
        """Chọn ảnh nguồn: g = khe hở giữa răng trên và môi dưới, tính theo bề ngang miệng (0 là ảnh gốc)."""
        if g not in self.srcs:
            im, sz, (y0, x0), e = self.im, self.sz, self.y0x0, self.c.get("edge")
            if g:
                im = part(im, e, self.c["chin"], g * (e[-1][0] - e[0][0]))
            x = self._x(cv2.warpAffine(im, self.M, (512, 512), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE))
            self.feat = self.net["feature_extractor"].run(None, {"input": x})[0]
            self.e, self.k = self.net["motion_extractor"].run(None, {"input": x})[5:7]
            self.src = self.kp()
            self.hi = cv2.copyMakeBorder(im, sz, sz, sz, sz, cv2.BORDER_REPLICATE)[y0 + sz:y0 + 2 * sz, x0 + sz:x0 + 2 * sz].astype(np.float32)
            self.i0 = self.gen(0)
            self.srcs[g] = self.feat, self.e, self.k, self.src, self.hi, self.i0
        self.feat, self.e, self.k, self.src, self.hi, self.i0 = self.srcs[g]

    def kp(self, de=0, dp=0, dy=0, dr=0):
        p, y, r = self.pyr
        return (self.s * (self.k @ rot(p + dp, y + dy, r + dr) + self.e + de) + self.t[:, None]).astype(np.float32)

    def gen(self, de, **k):
        """Bộ khâu cổ chỉ áp cho phần quay đầu; đưa cả biểu cảm qua nó thì miệng, mắt bị xoá về như cũ."""
        a = self.kp(**k)
        fix = self.net["stitcher"].run(None, {"source": self.src, "target": a})[0] - a
        o = self.net["generator"].run(None, {"feature_volume": self.feat, "source": self.src, "target": (self.kp(de, **k) + fix).astype(np.float32)})[0][0]
        return (o.transpose(1, 2, 0)[:, :, ::-1].clip(0, 1) * 255).astype(np.uint8)

    def frame(self, i, j):
        """Mô hình chỉ ra ảnh 512: lấy chuyển động của nó để uốn ảnh gốc nét, chỗ nào ảnh gốc không có (răng, mí mắt) mới dùng điểm ảnh của mô hình."""
        k = (self.c["talk"] + self.c["laugh"] + [dict(self.c["talk"][0], blink=b) for b in (8, 15)])[j]
        self.use(k.get("g", 0))
        o, R = self.gen(expr(**k), **pose(i, self.c["pose"])), self.sz
        gray = lambda q: cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        fl = cv2.GaussianBlur(self.dis.calc(gray(o), gray(self.i0), None), (0, 0), 1.5)
        yy, xx = np.mgrid[0:512, 0:512].astype(np.float32)
        res = o.astype(np.float32) - cv2.remap(self.i0, xx + fl[..., 0], yy + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        F = cv2.resize(fl, (R, R), interpolation=cv2.INTER_CUBIC) * (R / 512)
        Y, X = np.mgrid[0:R, 0:R].astype(np.float32)
        sharp = cv2.remap(self.hi, X + F[..., 0], Y + F[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        new = cv2.GaussianBlur((np.abs(res).max(2) > 22).astype(np.float32), (0, 0), 4)
        new = cv2.resize(np.clip(new * 2.5, 0, 1), (R, R))[..., None]
        sharp += cv2.resize(cv2.GaussianBlur(res, (0, 0), 1), (R, R), interpolation=cv2.INTER_CUBIC)
        up = cv2.resize(o, (R, R), interpolation=cv2.INTER_LANCZOS4 if R > 512 else cv2.INTER_AREA).astype(np.float32)
        if R > 512:
            up += .7 * (up - cv2.GaussianBlur(up, (0, 0), 2))
        out = (sharp * (1 - new) + up * new) * self.edge + self.hi0 * (1 - self.edge)
        (x, y), b = self.off, self.box
        return np.clip(out, 0, 255).astype(np.uint8)[y:y + b[3] - b[1], x:x + b[2] - b[0]]


def pack(fr, path):
    """fr[trạng thái][tư thế] → video H.264, nội suy K tư thế thành K x U."""
    h, w = (v // 2 * 2 for v in fr[0][0].shape[:2])
    fr = [[q[:h, :w] for q in row] for row in fr]
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    Y, X = np.mgrid[0:h, 0:w].astype(np.float32)
    half = lambda q: cv2.resize(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    flow = lambda a, b: cv2.GaussianBlur(cv2.resize(dis.calc(half(a), half(b), None), (w, h)) * 2, (0, 0), 3)
    bend = lambda q, f, t: cv2.remap(q, X - f[..., 0] * t, Y - f[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    F = [(flow(fr[0][i], fr[0][(i + 1) % K]), flow(fr[0][(i + 1) % K], fr[0][i])) for i in range(K)]
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-g", "64",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE)
    for row in fr:
        for i in range(K):
            a, b, (f, g) = row[i], row[(i + 1) % K], F[i]
            for u in range(U):
                t = u / U
                ff.stdin.write((cv2.addWeighted(bend(a, f, t), 1 - t, bend(b, g, 1 - t), t, 0) if u else a).tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg lỗi")
    return w, h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=sorted(SETS))
    ap.add_argument("image")
    ap.add_argument("--models", required=True)
    ap.add_argument("--thu", action="store_true")
    a = ap.parse_args()
    c, im, out = SETS[a.name], cv2.imread(a.image), f"{HERE}/stage/linh/{a.name}"
    if c.get("up"):
        im = cv2.resize(im, None, fx=c["up"], fy=c["up"], interpolation=cv2.INTER_LANCZOS4)
        im = cv2.addWeighted(im, 1.5, cv2.GaussianBlur(im, (0, 0), 1.6), -.5, 0)
    bank = Bank(c, im, a.models)
    if a.thu:
        cv2.imwrite(f"{a.name}-thu.jpg", np.vstack([np.hstack([bank.frame(4, j) for j in r]) for r in (range(4), range(4, 8), (8, 9, 10, 0))]))
        return
    fr = [[None] * K for _ in range(NS)]
    for i in range(K):
        for j in range(NS):
            fr[j][i] = bank.frame(i, j)
        print(f"{i + 1}/{K}", flush=True)
    w, h = pack(fr, out + ".mp4")
    x0, y0, x1, y1 = c["crop"]
    cv2.imwrite(out + ".webp", im[y0:y1, x0:x1], [cv2.IMWRITE_WEBP_QUALITY, 92])
    bx, by = bank.box[:2]
    ex, ey, ew, eh = c["eye"]
    json.dump({"w": x1 - x0, "h": y1 - y0, "face": [c["face"][0] - x0, c["face"][1] - y0], "top": c["top"] - y0, "chin": c["chin"] - y0, "box": [bx - x0, by - y0, w, h], "eye": [ex - bx, ey - by, ew, eh], **{k: c[k] for k in ("zoom", "y", "side") if k in c}}, open(out + ".json", "w"))


if __name__ == "__main__":
    main()
