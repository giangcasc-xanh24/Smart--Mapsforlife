#!/usr/bin/env python3
"""Tạo kho khung hình của Linh từ ảnh gốc: chạy tay khi có ảnh mới, máy dựng hằng ngày KHÔNG cần tệp này.

  pip install numpy opencv-python-headless onnxruntime
  python tools/film/linh_kho.py van-phong anh.png --models <thư mục onnx> [--thu]     --thu: chỉ ra một tấm xem thử 8 trạng thái

Ra stage/linh/<tên>.webp (ảnh gốc), .mp4 (256 tư thế đầu x 8 trạng thái), .json (vị trí mặt). Thêm bối cảnh mới: khai ở SETS dưới đây,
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
K, U = 32, 8              # số tư thế dựng bằng mô hình, số bước nội suy giữa hai tư thế
EYES = [0, 7, 18, 0, 0, 0, 0, 8]   # độ nhắm mắt của từng trạng thái
# crop: phần ảnh dùng; box: tâm và cạnh ô vuông quanh mặt; pose: biên độ gật, quay, nghiêng (độ); keep: vùng giữ nguyên (tay, điện thoại);
# mouth: 5 mức miệng ngậm tới há, 2 miệng tròn, 1 cười to; face, top, chin, eye: toạ độ trong ảnh gốc cho máy quay;
# zoom, y (tuỳ chọn): khung dọc quay gần hơn, khuôn mặt nằm ở phần nào của chiều cao
SETS = {
    "san-khau": dict(crop=(0, 0, 961, 1443), box=(451, 560, 1150), pose=(3.2, 5, 2.6), face=(451, 560), top=165, chin=862, eye=(180, 395, 520, 215),
                     mouth=[dict(aaa=78), dict(aaa=52), dict(aaa=28), dict(aaa=6), dict(aaa=-20), dict(aaa=22, eee=16), dict(aaa=0, eee=18), dict(aaa=-22, smile=-.5)]),
    "van-phong": dict(crop=(0, 320, 1080, 1880), box=(545, 830, 620), pose=(2.2, 2.4, 1.4), face=(545, 830), top=540, chin=1075, eye=(400, 715, 330, 130),
                      keep=[(0, .5), (.235, .5), (.25, .6), (.27, .72), (.30, .85), (.36, 1), (0, 1)],
                      mouth=[dict(aaa=95), dict(aaa=65), dict(aaa=38), dict(aaa=12), dict(aaa=-14), dict(aaa=35, eee=14), dict(aaa=14, eee=16), dict(aaa=-16, smile=-.5)]),
    "bien": dict(zoom=1.35, y=.33, crop=(240, 0, 2152, 1080), box=(1140, 222, 430), pose=(2.6, 4, 2), face=(1145, 225), top=70, chin=345, eye=(1070, 180, 145, 60),
                 mouth=[dict(aaa=0), dict(aaa=-14), dict(aaa=-30), dict(aaa=-48), dict(aaa=-72), dict(aaa=-16, eee=12), dict(aaa=-40, eee=16), dict(aaa=-48, smile=-1, woo=28)]),
}


def rot(p, y, r):
    p, y, r = (math.radians(v) for v in (p, y, r))
    X = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Y = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    Z = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    return (Z @ Y @ X).T.astype(np.float32)


def expr(aaa=0, eee=0, woo=0, smile=0, blink=0):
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
    return dict(dp=a[0] * (.7 * math.sin(2 * t + .6) + .4 * math.sin(t + 2)), dy=a[1] * (math.sin(t) + .25 * math.sin(3 * t + 1)), dr=a[2] * math.sin(t + .9))


class Bank:
    def __init__(self, c, im, models):
        import onnxruntime as ort
        self.c = c
        self.net = {n: ort.InferenceSession(f"{models}/live_portrait_{n}.onnx") for n in ("feature_extractor", "motion_extractor", "stitcher", "generator")}
        (cx, cy, sz), (H, W) = c["box"], im.shape[:2]
        x0, y0 = int(cx - sz / 2), int(cy - sz / 2)
        M = np.array([[512 / sz, 0, 256 - cx * 512 / sz], [0, 512 / sz, 256 - cy * 512 / sz]], np.float32)
        crop = cv2.warpAffine(im, M, (512, 512), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        x = (cv2.resize(crop, (256, 256), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(np.float32) / 255).transpose(2, 0, 1)[None]
        self.feat = self.net["feature_extractor"].run(None, {"input": x})[0]
        p, y, r, self.s, t, self.e, self.k = self.net["motion_extractor"].run(None, {"input": x})
        self.pyr = [float(np.ravel(v)[0]) for v in (p, y, r)]
        self.t = t.copy()
        self.t[0, 2] = 0
        self.src = self.kp()
        self.sz = sz
        self.hi = cv2.copyMakeBorder(im, sz, sz, sz, sz, cv2.BORDER_REPLICATE)[y0 + sz:y0 + 2 * sz, x0 + sz:x0 + 2 * sz].astype(np.float32)
        self.box = [max(0, x0), max(0, y0), min(W, x0 + sz), min(H, y0 + sz)]
        self.off = (self.box[0] - x0, self.box[1] - y0)
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.i0 = self.gen(0)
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
        k = dict(self.c["mouth"][j])
        o, R = self.gen(expr(**dict(k, blink=EYES[j])), **pose(i, self.c["pose"])), self.sz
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
        out = (sharp * (1 - new) + up * new) * self.edge + self.hi * (1 - self.edge)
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
    bank = Bank(c, im, a.models)
    if a.thu:
        cv2.imwrite(f"{a.name}-thu.jpg", np.vstack([np.hstack([bank.frame(4, j) for j in r]) for r in (range(4), range(4, 8))]))
        return
    fr = [[None] * K for _ in range(8)]
    for i in range(K):
        for j in range(8):
            fr[j][i] = bank.frame(i, j)
        print(f"{i + 1}/{K}", flush=True)
    w, h = pack(fr, out + ".mp4")
    x0, y0, x1, y1 = c["crop"]
    cv2.imwrite(out + ".webp", im[y0:y1, x0:x1], [cv2.IMWRITE_WEBP_QUALITY, 92])
    bx, by = bank.box[:2]
    ex, ey, ew, eh = c["eye"]
    json.dump({"w": x1 - x0, "h": y1 - y0, "face": [c["face"][0] - x0, c["face"][1] - y0], "top": c["top"] - y0, "chin": c["chin"] - y0, "box": [bx - x0, by - y0, w, h], "eye": [ex - bx, ey - by, ew, eh], **{k: c[k] for k in ("zoom", "y") if k in c}}, open(out + ".json", "w"))


if __name__ == "__main__":
    main()
