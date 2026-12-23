"""Âm thanh hậu kỳ tự tạo (không dùng thư viện âm thanh có bản quyền): tiếng khán giả cười, vỗ tay."""
import numpy as np

SR = 44100


def _laugher(rng, d, f0):
    """Một người cười: chuỗi "ha" có thanh quản và ba formant."""
    rate = rng.uniform(4.2, 5.6)
    n = int(d * rate)
    y = np.zeros(int((d + .5) * SR), np.float32)
    fm = np.array([rng.uniform(620, 820), rng.uniform(1150, 1450), rng.uniform(2500, 2900)]) * rng.uniform(.93, 1.12)
    for j in range(max(2, n)):
        u, L = j / max(1, n), rng.uniform(.10, .15)
        m = int(L * SR)
        t = np.arange(m) / SR
        f = f0 * (1.25 - .45 * u) * (1 + .18 * np.exp(-t * 18)) * rng.uniform(.96, 1.04)
        ph, s = 2 * np.pi * np.cumsum(f) / SR, np.zeros(m)
        for h in range(1, 15):
            s += (sum(g / (1 + ((h * f0 - c) / bw) ** 2) for c, bw, g in zip(fm, (110, 140, 220), (1, .6, .25))) + .05 / h) * np.sin(h * ph)
        s *= np.sin(np.pi * np.minimum(1, t / L)) ** .7
        breath = np.convolve(rng.normal(size=m), np.ones(4) / 4, "same") * np.exp(-t * 30) * .5
        a = max(0, int((j / rate + rng.uniform(-.012, .012) + .02) * SR))
        e = min(len(y), a + m)
        y[a:e] += ((s * .5 + breath) * (1 - .65 * u)).astype(np.float32)[:e - a]
    return y / (np.abs(y).max() + 1e-6)


def _reverb(rng, x, d=.7, wet=.45):
    n = int(d * SR)
    ir = np.convolve(rng.normal(size=n) * np.exp(-np.arange(n) / SR * (6 / d)), np.ones(6) / 6, "same")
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
            n, d, g = (14, 1.1, .022) if r == "c" else (30, 1.9, .028)
            for _ in range(n):
                f0 = rng.uniform(120, 190) if rng.random() < .5 else rng.uniform(220, 340)
                put(t + abs(rng.normal(0, .16)), _laugher(rng, d * rng.uniform(.55, 1.05), f0), g * rng.uniform(.3, 1), rng.uniform(.05, .95))
        if "V" in r:
            for _ in range(45):
                rate, pan, x, end = rng.uniform(3.3, 5), rng.uniform(.1, .9), t + rng.uniform(0, .45), t + 2 * rng.uniform(.65, 1.05)
                tone, g = rng.uniform(900, 2200), .04 * rng.uniform(.3, 1)
                while x < end:
                    q = np.arange(int(.03 * SR)) / SR
                    y = np.convolve(rng.normal(size=len(q)), np.ones(5) / 5, "same") * np.exp(-q * 220) + .5 * np.sin(2 * np.pi * tone * q) * np.exp(-q * 260)
                    put(x, y.astype(np.float32), g * min(1, (end - x) / .5 + .2), pan)
                    x += 1 / rate * rng.uniform(.92, 1.08)
    return np.stack([_reverb(rng, c[:N]) for c in out]) if cues else out[:, :N]
