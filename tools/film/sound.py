"""Âm thanh hậu kỳ: khán giả cười, vỗ tay ghép từ tiếng người thật (CC0, xem sfx/NGUON.md); tiếng dồn kịch tính tự tạo.
Bản đầu tạo tiếng cười bằng công thức, nghe như tiếng rít (anh Giang 24/12/2026)."""
import glob
import os
import subprocess

import numpy as np

SR = 44100
VERSION = 4   # tăng số này (cùng STAGE ở server/film_studio.py) khi tiếng hoặc hình đổi đáng kể: tập chưa lên YouTube được dựng lại
HERE = os.path.dirname(os.path.abspath(__file__))
_cache = {}


def _clips(kind):
    """Các đoạn tiếng người thật trong sfx/ (CC0, nguồn ở sfx/NGUON.md), cân cùng độ to."""
    if kind not in _cache:
        out = []
        for p in sorted(glob.glob(os.path.join(HERE, "sfx", kind + "*.ogg"))):
            b = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True, check=True).stdout
            x = np.frombuffer(b, np.int16).astype(np.float32) / 32768
            loud = np.sort(np.abs(x))[len(x) // 2:]
            out.append(x / (np.sqrt((loud ** 2).mean()) + 1e-6))
        if not out:
            raise RuntimeError("Thiếu tệp âm thanh " + kind)
        _cache[kind] = out
    return _cache[kind]


def _vary(rng, x, spread):
    """Đổi nhẹ cao độ và tốc độ để cùng một người cười hai lần không nghe y hệt."""
    k = rng.uniform(1 - spread, 1 + spread)
    return np.interp(np.arange(0, len(x) - 1, k), np.arange(len(x)), x).astype(np.float32)


def _reverb(rng, x, d=.45, wet=.16):
    n = int(d * SR)
    ir = np.convolve(rng.normal(size=n) * np.exp(-np.arange(n) / SR * (6 / d)), np.ones(14) / 14, "same")   # phòng ấm, không xì
    ir /= np.sqrt((ir ** 2).sum())
    m = 1 << int(np.ceil(np.log2(len(x) + n)))
    return x + wet * np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:len(x)].astype(np.float32)


def _sting(rng, d=1.7):
    """Tiếng dồn kịch tính: trống trầm rồi hợp âm thứ ngân dài, đặt sau câu gây sốc của hài drama."""
    t = np.arange(int(d * SR)) / SR
    boom = np.sin(2 * np.pi * (52 * t + 9 * (1 - np.exp(-t * 14)))) * np.exp(-t * 3.2) + .25 * np.convolve(rng.normal(size=len(t)), np.ones(60) / 60, "same") * np.exp(-t * 9)
    y = np.zeros(len(t))
    for f in (146.8, 174.6, 207.7, 293.7):   # rê thứ giảm
        for k in range(1, 7):
            y += np.sin(2 * np.pi * f * k * t * (1 + .0015 * k) + 1.2 * np.sin(2 * np.pi * 5.5 * t) * .12 * k) / k ** 1.4
    y *= np.minimum(1, t / .05) * np.exp(-t * 1.6) * .16
    y = (boom + y) * np.minimum(1, (d - t) / .25)
    return (y / np.abs(y).max()).astype(np.float32)


def audience(total, cues, seed=7):
    """cues = [(giây, "c"|"C"|"V"|"CV"|"D")] → mảng 2 kênh dài `total` giây."""
    rng = np.random.default_rng(seed)
    N = int(total * SR)
    out = np.zeros((2, N + SR * 4), np.float32)

    def put(t, y, g, pan):
        a = int(max(0, t) * SR)
        e = min(out.shape[1], a + len(y))
        if e > a:
            out[0, a:e] += y[:e - a] * g * np.cos(pan * np.pi / 2)
            out[1, a:e] += y[:e - a] * g * np.sin(pan * np.pi / 2)

    for t, r in cues:
        if r == "D":
            put(t, _sting(rng), .26, .5)
        if r in ("c", "C", "CV"):
            pool, (n, g, spread, stop) = _clips("cuoi"), (5, .021, .2, 1.25) if r == "c" else (12, .024, .45, 2.2)
            for k in np.concatenate([rng.permutation(len(pool)), rng.permutation(len(pool))])[:n]:
                y, at = _vary(rng, pool[k], .07), rng.uniform(0, spread)
                y = y[:int((stop - at) * SR)]
                y = y * np.minimum(1, np.arange(len(y), 0, -1) / SR / .7)   # lắng dần trước khi câu sau bắt đầu
                put(t + at, y, g * rng.uniform(.55, 1), rng.uniform(.15, .85))
        if "V" in r:
            y = _vary(rng, _clips("votay")[rng.integers(len(_clips("votay")))], .04)[:int(2.6 * SR)]
            y = y * np.minimum(1, np.arange(len(y), 0, -1) / SR / 1.1)   # nhỏ dần trong 1,1 giây cuối
            for d, pan in ((0, .25), (.021, .75)):
                put(t + d, y, .034, pan)
    return np.stack([_reverb(rng, c[:N]) for c in out]) if cues else out[:, :N]
