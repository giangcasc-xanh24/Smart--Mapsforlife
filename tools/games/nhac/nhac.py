"""Soạn và thu nhạc nền, tiếng bấm cho mục Games bằng mẫu nhạc cụ thật (bộ tiếng FluidR3 GM, giấy phép MIT).
Cần: apt install fluidsynth fluid-soundfont-gm ffmpeg; pip install mido numpy. Chạy: python tools/games/nhac/nhac.py
Khung cách ly của game không được gọi mạng nên mỗi bản nhạc là một tệp .js mang mp3 dạng chữ, khung tự nạp bằng thẻ script.
Giai điệu viết riêng cho Xanh24. Mỗi nốt: tên nốt:số phách, '-' là lặng, dấu | chỉ để dễ đọc."""
import base64, json, os, re, subprocess, sys, tempfile
import mido, numpy as np
SF, OUT, SR = "/usr/share/sounds/sf2/FluidR3_GM.sf2", os.path.join(os.path.dirname(__file__), "../../../web/games/nhac"), 44100
N = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
def num(s): return 12 * (int(s[-1]) + 1) + N[s[0]] + (s.count("#") - s[1:].count("b"))
CH = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 10), "m7": (0, 3, 10), "maj7": (0, 4, 11), "sus": (0, 5, 7)}
def chord(s):
    m = re.fullmatch(r"([A-G][#b]?)(maj7|m7|m|7|sus)?(?:/([A-G][#b]?))?", s); r = num(m[1] + "3"); return r, [r + x for x in CH[m[2] or ""]], num((m[3] or m[1]) + "2")

# prog: nhạc cụ GM (đếm từ 0): 0 piano, 10 hộp nhạc, 12 marimba, 24 ghi-ta dây nylon, 25 dây thép, 32 bass gỗ, 45 pizzicato, 48 dàn dây, 73 sáo, 75 sáo pan, 107 đàn tranh (koto), 11 vibraphone
BAI = {
 "pho": dict(bpm=88, lead=73, echo=107, arp=24, pad=48, kieu="tia", chords="G D/F# Em Bm C G/B Am7 D G D/F# Em Bm C D G G Em C G D Em C D G", mel="""
  B4:1.5 D5:.5 G5:2 | A5:1 F#5:.5 E5:.5 D5:2 | E5:1.5 G5:.5 B5:1.5 A5:.5 | A5:.5 B5:.5 F#5:1 D5:2 | E5:1 G5:1 E5:1 D5:.5 C5:.5 | B4:1 D5:1 G5:1.5 A5:.5 | A5:.5 G5:.5 E5:1 C5:1 E5:1 | D5:3 -:1 |
  B5:1.5 A5:.5 G5:1 D5:1 | A5:1.5 G5:.5 F#5:1 A5:1 | G5:1.5 F#5:.5 E5:1 G5:1 | F#5:1 D5:1 B4:2 | C5:1 E5:1 G5:1 C6:1 | B5:.5 A5:1.5 F#5:1 A5:1 | G5:3 D5:1 | G5:2 -:2 |
  B5:.5 G5:.5 E5:1 G5:2 | A5:.5 G5:.5 E5:1 C5:2 | D5:.5 G5:.5 B5:1 D6:2 | A5:1.5 B5:.5 A5:2 | G5:1 B5:1 E6:1.5 D6:.5 | C6:1 G5:1 E5:2 | F#5:1 A5:1 D6:1 C6:1 | B5:3 -:1"""),
 "sang": dict(bpm=112, lead=75, echo=12, arp=25, pad=48, kieu="nhun", chords="D A/C# Bm F#m G D/F# Em7 A D A/C# Bm F#m G A D D G A F#m Bm G D/F# Em7 A", mel="""
  F#5:1 A5:1 D6:1.5 A5:.5 | C#6:1 B5:.5 A5:.5 E5:2 | D5:1 F#5:1 B5:1.5 A5:.5 | A5:1 F#5:1 C#5:2 | B4:.5 D5:.5 G5:1 B5:1 A5:1 | A5:1.5 F#5:.5 D5:2 | E5:1 G5:1 B5:1 G5:1 | A5:3 -:1 |
  F#5:1 A5:1 D6:1.5 E6:.5 | E6:1 C#6:.5 B5:.5 A5:2 | B5:1 D6:1 F#5:1.5 B5:.5 | A5:1 F#5:1 A5:2 | G5:1 B5:1 D6:1 B5:1 | C#6:1 A5:1 E5:1 C#6:1 | D6:3 A5:1 | D6:2 -:2 |
  B5:1.5 G5:.5 D5:1 G5:1 | A5:1.5 E5:.5 C#5:1 E5:1 | F#5:1 A5:1 C#6:1 A5:1 | B5:2 F#5:2 | G5:1 A5:1 B5:1 D6:1 | A5:1.5 F#5:.5 D5:2 | G5:1 B5:1 E5:1 G5:1 | A5:2 B5:1 C#6:1"""),
 "nha": dict(bpm=96, lead=10, echo=11, arp=0, pad=48, kieu="tia", chords="F C/E Dm Am Bb F/A Gm7 C F C/E Dm Am Bb C F F Bb C Am Dm Bb F/A Gm7 C", mel="""
  A5:1 C6:1 F5:2 | G5:1 E5:.5 F5:.5 G5:2 | F5:1 A5:1 D6:1.5 C6:.5 | C6:1 A5:1 E5:2 | D5:.5 F5:.5 Bb5:1 A5:1 F5:1 | A5:1.5 G5:.5 F5:2 | G5:1 Bb5:1 D6:1 Bb5:1 | C6:3 -:1 |
  A5:1 C6:1 F6:1.5 E6:.5 | E6:1 D6:.5 C6:.5 G5:2 | A5:1 D6:1 F6:1 D6:1 | C6:1 E6:1 A5:2 | Bb5:1 D6:1 F6:1 D6:1 | E6:1 C6:1 G5:1 Bb5:1 | A5:3 C6:1 | F5:2 -:2 |
  D6:1.5 C6:.5 Bb5:1 F5:1 | E5:1 G5:1 C6:2 | C6:1.5 B5:.5 C6:1 E6:1 | D6:2 A5:2 | Bb5:1 A5:1 G5:1 F5:1 | A5:1 C6:1 F6:2 | D6:1 Bb5:1 G5:1 Bb5:1 | C6:3 -:1"""),
 "que": dict(bpm=78, lead=107, echo=73, arp=24, pad=48, kieu="tia", chords="C Am F G C Am Dm7 G Am Em F C F Dm7 G C F G Em Am F C/E Dm7 G", mel="""
  G5:1 A5:.5 G5:.5 E5:1 D5:1 | C5:1 E5:1 A5:2 | A5:1 C6:.5 A5:.5 F5:1 A5:1 | G5:3 E5:1 | G5:1 C6:1 E6:1 D6:.5 C6:.5 | A5:1 C6:1 E5:2 | D5:1 F5:1 A5:1 F5:1 | G5:3 -:1 |
  C6:1 A5:.5 C6:.5 E6:2 | B5:1 G5:.5 A5:.5 E5:2 | A5:1 C6:1 F5:1 A5:1 | G5:1 E5:1 C5:2 | F5:1 A5:1 C6:1 D6:1 | D6:.5 C6:.5 A5:1 F5:1 A5:1 | G5:1 D5:1 G5:1 B5:1 | C6:3 -:1 |
  A5:1 C6:1 F6:1 E6:.5 C6:.5 | D6:2 B5:1 G5:1 | G5:1 B5:1 E6:1 D6:.5 B5:.5 | C6:2 A5:2 | F5:1 G5:1 A5:1 C6:1 | G5:1 C6:1 E5:2 | F5:1 A5:1 D6:1 C6:1 | D6:2 B5:1 G5:1"""),
}

def render(ev, dur, gain=.7):
    """ev: [(giây, kênh, nhạc cụ|None, nốt, lực, dài)] → mảng âm thanh hai kênh"""
    m = mido.MidiFile(ticks_per_beat=480); t = mido.MidiTrack(); m.tracks.append(t); t.append(mido.MetaMessage("set_tempo", tempo=500000)); L = []
    for s, c, p, n, v, d in ev:
        if p is not None: L.append((0, 0, mido.Message("program_change", channel=c, program=p)))
        L += [(s, 2, mido.Message("note_on", channel=c, note=n, velocity=int(max(1, min(127, v))))), (s + d, 1, mido.Message("note_off", channel=c, note=n))]
    pan = {0: 64, 1: 88, 2: 42, 3: 64, 4: 64, 9: 64}
    for c in pan: L += [(0, 0, mido.Message("control_change", channel=c, control=10, value=pan[c])), (0, 0, mido.Message("control_change", channel=c, control=91, value=62 if c < 4 else 30))]
    now = 0
    for s, _, x in sorted(L, key=lambda e: (e[0], e[1])):
        k = max(0, round(s * 960)); x.time = k - now; now = k; t.append(x)
    with tempfile.TemporaryDirectory() as d:
        m.save(d + "/a.mid"); subprocess.run(["fluidsynth", "-ni", "-q", "-g", str(gain), "-r", str(SR), "-o", "synth.reverb.room-size=0.55", "-o", "synth.reverb.level=0.5", "-F", d + "/a.raw", "-T", "raw", "-O", "s16", SF, d + "/a.mid"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        a = np.fromfile(d + "/a.raw", "<i2").reshape(-1, 2).astype(np.float32) / 32768
    k = int(dur * SR); return np.vstack([a, np.zeros((max(0, k - len(a)), 2), np.float32)])[:k]

def bai(b):
    q, R, ev = 60 / b["bpm"], np.random.default_rng(5), []; hum = lambda: float(R.uniform(-.008, .012)); cs = b["chords"].split(); bars = len(cs)
    t, mel = 0, []
    for x in b["mel"].replace("|", " ").split():
        n, d = x.split(":"); d = float(d)
        if n != "-": mel.append((t, num(n), d))
        t += d
    assert abs(t - bars * 4) < 1e-6, t
    for rep in range(2):                    # chơi hai lượt, lấy lượt hai để đuôi vang của cuối bài nối liền vào đầu bài
        o = rep * bars * 4
        for s, n, d in mel:
            sec = int(s // 32); v = 84 + (8 if s % 4 == 0 else 0) + 6 * np.sin(s / 32 * np.pi * 2) + R.uniform(-4, 4); who = b["echo"] if sec == 2 else b["lead"]
            ev.append(((o + s) * q + hum(), 0 if sec != 2 else 1, who, n, v if sec != 2 else v - 4, d * q * .96))
            if sec == 1 and d >= 2: ev.append(((o + s + 1) * q + hum(), 1, b["echo"], n + (0 if n < 84 else -12), 52, q)); ev.append(((o + s + 1.5) * q + hum(), 1, b["echo"], n - 5 if (n - 5) % 12 in {x % 12 for x in chord(cs[int(s // 4)])[1]} else n - 12, 46, q))
        for i, c in enumerate(cs):
            r, ns, bs = chord(c); B = o + i * 4; hi = [n + 12 for n in ns]
            ev.append((B * q + hum(), 3, 32, bs, 66, 1.8 * q)); ev.append(((B + 2) * q + hum(), 3, 32, bs + (7 if b["kieu"] == "nhun" and (bs + 7 - r) % 12 in {(x - r) % 12 for x in ns} else 0), 56, 1.7 * q))
            for n in ns: ev.append((B * q, 4, b["pad"], n + 12, 32, 4 * q))
            if b["kieu"] == "tia":
                for k, n in enumerate([ns[0], ns[1], ns[2], hi[0], hi[1], hi[0], ns[2], ns[1]]): ev.append(((B + k * .5) * q + hum(), 2, b["arp"], n + (12 if b["arp"] == 0 else 0), 50 + (8 if k % 4 == 0 else 0) + R.uniform(-4, 4), 1.4 * q))
            else:
                for k in (0, 1, 1.5, 2.5, 3, 3.5):
                    for j, n in enumerate(ns + hi[:1]): ev.append(((B + k) * q + j * .012 + hum(), 2, b["arp"], n + 12, 44 + (10 if k in (1, 3) else 0), .55 * q))
    dur = bars * 4 * q; a = render(ev, dur * 2 + 1); p = int(.25 * SR); s = int(dur * SR); return a[s - p: 2 * s + p], .25, dur

def go_nhip():      # bộ gõ mộc hai ô nhịp ở 96 phách/phút: lắc, bông-gô, thanh la nhẹ; dùng khi ván khó hoặc sắp thua
    q, ev = 60 / 96, []
    for rep in range(3):
        for k in range(16):
            B = rep * 8 + k * .5; ev.append((B * q, 9, None, 70, 74 if k % 2 else 52, .1))
            if k % 8 in (0, 3, 6): ev.append((B * q, 9, None, 61 if k % 8 else 64, 78, .2))
            if k % 8 == 4: ev.append((B * q, 9, None, 60, 70, .2)); ev.append((B * q, 9, None, 77, 60, .1))
            if k in (7, 15): ev.append(((B + .25) * q, 9, None, 60, 52, .1))
    a = render(ev, 24 * q + 1, .8); s = int(8 * q * SR); p = int(.1 * SR); return a[s - p:2 * s + p], .1, 8 * q

# tiếng bấm: (giây, nhạc cụ, nốt, lực, dài); nhạc cụ -1 là bộ gõ
def arp(p, ns, v=84, g=.07, d=.5): return [(i * g, p, num(n), v, d) for i, n in enumerate(ns.split())]
TIENG = {
 "tap": [(0, 12, 79, 62, .2)], "pick": [(0, 12, 76, 66, .2), (.045, 12, 83, 54, .2)], "drop": [(0, 12, 67, 84, .25), (0, -1, 77, 40, .1)], "pop": arp(12, "C5 G5", 92, .06) + arp(9, "C7", 48, .06), "coin": arp(9, "E6 B6", 74, .07, .6),
 "bump": [(0, -1, 64, 96, .2), (0, 32, 33, 92, .25)], "go": arp(24, "G4 D5 G5", 78, .05), "jump": arp(13, "E5 B5", 74, .06), "tick": [(0, -1, 76, 54, .05)], "wrong": arp(45, "E4 C4", 92, .13, .2), "bell": arp(14, "E6", 66) + arp(9, "E6 B6", 60, .01, .7),
 "win": arp(46, "C5 E5 G5 C6 E6 G6", 88, .085, 1) + arp(9, "C7", 60) + [(.5, 48, num(n), 58, 1) for n in ("C4", "G4", "E5")], "lose": arp(24, "A4 F4 D4 A3", 78, .17, .8), "horn": [(0, 60, num(n), 92, .22) for n in ("F4", "A4")] + [(.27, 60, num(n), 96, .3) for n in ("F4", "A4")], "train": [(t, 21, num(n), 88, d) for t, d in ((0, .35), (.45, .8)) for n in ("D4", "F4", "A4", "C5")] + [(.3 + i * .16, -1, 70, 60, .05) for i in range(9)], "chim": arp(75, "E7 G7 E7", 40, .05, .05)}

def mp3(a, rate):
    with tempfile.TemporaryDirectory() as d:
        (np.clip(a, -1, 1) * 32767).astype("<i2").tofile(d + "/a.raw"); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", d + "/a.raw", "-c:a", "libmp3lame", "-b:a", rate, "-ar", "32000", "-joint_stereo", "1", d + "/a.mp3"], check=True); return open(d + "/a.mp3", "rb").read()
def ghi(ten, a, meta, rate):
    raw = mp3(a, rate); open(os.path.join(OUT, ten + ".js"), "w").write("X24Nhac(" + json.dumps(ten) + "," + json.dumps(meta) + ",'" + base64.b64encode(raw).decode() + "');\n"); print(ten, len(raw) // 1024, "KB", {k: v for k, v in meta.items() if k != "at"}); return raw
def level(a, rms): g = rms / (np.sqrt((a ** 2).mean()) + 1e-9); a = a * g; return np.tanh(a * 1.05) / 1.05

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); only = sys.argv[1:]
    for k, b in BAI.items():
        if only and k not in only: continue
        a, s, d = bai(b); raw = ghi(k, level(a, .11), {"s": s, "d": round(d, 5), "bpm": b["bpm"]}, "56k"); open("/tmp/nhac-" + k + ".mp3", "wb").write(raw)
    if not only or "tieng" in only:
        at, parts, pos = {}, [], 0; a, s, d = go_nhip(); a = level(a, .07); parts.append(a); at["nhip"] = [round(s, 4), round(d, 5)]; pos = len(a) / SR + .1; parts.append(np.zeros((int(.1 * SR), 2), np.float32))
        for k, L in TIENG.items():
            ev = [(.02 + t, 9 if p < 0 else i % 9, None if p < 0 else p, n, v, dd) for i, (t, p, n, v, dd) in enumerate(L)]; dur = max(e[0] + e[5] for e in ev) + (.9 if k in ("win", "lose") else .35); x = render(ev, dur, .9); f = int(.12 * SR); x[-f:] *= np.linspace(1, 0, f)[:, None]; x *= .7 / max(.05, np.abs(x).max())
            at[k] = [round(pos, 4), round(dur, 3)]; parts += [x, np.zeros((int(.1 * SR), 2), np.float32)]; pos += len(x) / SR + .1
        ghi("tieng", np.vstack(parts), {"at": at}, "64k")
