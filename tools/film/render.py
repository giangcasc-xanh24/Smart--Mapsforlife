#!/usr/bin/env python3
"""Máy dựng phim Xanh24: lấy kịch bản đã duyệt ở xanh24.com → giọng đọc → dựng hình (stage/) → hậu kỳ → tải lên, báo về trang quản trị.

  python tools/film/render.py                      chạy thật, dựng tới khi hết hàng chờ hoặc hết --minutes
  python tools/film/render.py --local job.json     dựng một kịch bản trong tệp ra thư mục --out (chỉ gọi xanh24.com để lấy giọng)
  python tools/film/render.py --local job.json --at 1,5,12    chỉ chụp vài khung hình để xem thử

Biến môi trường: STUDIO_WORKER_KEY, X24_SERVER_URL (mặc định https://www.xanh24.com). Cần ffmpeg, node + playwright (Chromium).
Linh luôn là ảnh người thật; anh Giang 24/12 không dùng Linh hoạt hình ở bất kỳ cảnh nào.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sound  # noqa: E402

SR, TAIL = sound.SR, 2.6
BASE = (os.environ.get("X24_SERVER_URL") or "https://www.xanh24.com").rstrip("/")
MAI_SRC = os.path.join(HERE, "..", "..", "web", "assets", "home", "hero-mai-9x16.mp4")
VOICE = {"L": "asetrate=44100*1.13,aresample=44100,atempo=0.97", "M": "atempo=1.04", "nam": "anull", "nu": "asetrate=44100*0.95,aresample=44100"}   # N dùng giọng khác hẳn, theo ln["sex"]
MALE_MAX = 225   # Hz: giọng nam FPT đo thật 127-188, giọng nữ 276-306; cao hơn mức này là máy chủ trả nhầm giọng
GAP = {"": .22, "c": .95, "C": 1.7, "V": 1.5, "CV": 2.0, "D": 1.25}   # khoảng nghỉ cho khán giả sau câu
SHOT = {"san-khau": "san-khau", "dem": "san-khau", "pho-co": "san-khau", "van-phong": "van-phong", "hanh-lang": "hanh-lang", "san-truong": "san-truong", "bien": "bien", "hoang-hon": "bien"}   # bối cảnh → ảnh gốc của Linh, khớp SHOT trong stage/page.html
LINH_N = 2816   # 256 tư thế đầu x 11 trạng thái miệng, mắt
PLACES = ("san-khau", "pho-co", "van-phong", "hanh-lang", "san-truong", "bien", "hoang-hon", "dem")


def sh(*a, env=None):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, env=env)
    if r.returncode:
        raise RuntimeError(f"{os.path.basename(str(a[0]))}: {r.stderr[-600:]}")
    return r.stdout


def dur(p):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p))


def post(path, body, key=True):
    h = {"Content-Type": "application/json", "User-Agent": "x24-film-worker"}
    if key:
        h["Authorization"] = "Bearer " + os.environ["STUDIO_WORKER_KEY"].strip()
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + path, json.dumps(body).encode(), h), timeout=90) as r:
                b = r.read()
                return json.loads(b) if "json" in (r.headers.get("Content-Type") or "") else b
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429 or k == 3:
                raise RuntimeError(f"{path} {e.code}: {e.read()[:200].decode('utf-8', 'replace')}") from None
        except OSError:
            if k == 3:
                raise
        time.sleep(4 * (k + 1))


def pitch(x):
    """Cao độ giữa của giọng (Hz), 0 nếu không đo được. Câu hỏi, câu gọi thường cao hơn câu kể."""
    y, m, out = x[:SR * 6:4], int(SR / 4 * .05), []
    lo, hi = int(SR / 4 / 400), int(SR / 4 / 70)
    for a in range(0, len(y) - 2 * m, m // 2):
        w = y[a:a + 2 * m] - y[a:a + 2 * m].mean()
        if np.sqrt((w ** 2).mean()) < .3 * np.sqrt((y ** 2).mean()):
            continue
        r = np.correlate(w, w, "full")[len(w) - 1:] / (np.arange(len(w), 0, -1) / len(w))
        k = lo + int(np.argmax(r[lo:hi]))
        k = next((j for j in range(lo + 1, k) if r[j] > .88 * r[k] and r[j] >= r[j - 1] and r[j] >= r[j + 1]), k)   # tránh nhầm xuống nửa cao độ
        if r[k] > .5 * r[0]:
            out.append(SR / 4 / k)
    return float(np.median(out)) if out else 0.0


def speak(i, ln, d):
    """Giọng một câu: gọi giọng đọc của Mai, chỉnh cao độ theo nhân vật, cắt lặng hai đầu, cân bằng độ to."""
    cast = ("nu" if ln.get("sex") == "nu" else "nam") if ln["who"] == "N" else ""
    b = post("/api/public/mai/tts", {"text": ln["say"], "lang": "vi", "cast": cast}, key=False)
    if not isinstance(b, bytes) or len(b) < 500:
        raise RuntimeError("Không lấy được giọng đọc")
    open(f"{d}/v{i}.mp3", "wb").write(b)
    cut = "silenceremove=start_periods=1:start_threshold=-45dB"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/v{i}.mp3", "-af", f"aresample=44100,{VOICE[cast or ln['who']]},{cut},areverse,{cut},areverse", "-ac", "1", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    if len(x) < SR * .2:
        raise RuntimeError("Giọng đọc rỗng")
    if cast == "nam" and pitch(x) > MALE_MAX:
        raise RuntimeError(f"Vai nam nhưng nhận giọng nữ ({pitch(x):.0f} Hz)")
    return np.clip(x / (np.sqrt((x ** 2).mean()) + 1e-6) * .11, -1, 1)


def split_caps(ln, x):
    """Chia phụ đề theo '|', đoạn dài thì tự ngắt, canh mốc vào chỗ giọng ngừng gần nhất."""
    out = []
    for p in [p.strip() for p in ln["cap"].split("|") if p.strip()] or [ln["say"]]:
        ws, k = p.split(), -(-len(p) // 32)   # đoạn dài hơn 32 ký tự: chia thành k phần gần bằng nhau, ngắt ở dấu cách
        while k > 1:
            cut, got = 0, 0
            while cut < len(ws) - 1 and got + len(ws[cut]) / 2 < len(" ".join(ws)) / k:
                got += len(ws[cut]) + 1
                cut += 1
            out.append(" ".join(ws[:max(1, cut)]))
            ws, k = ws[max(1, cut):], k - 1
        if ws:
            out.append(" ".join(ws))
    sec, n = len(x) / SR, np.array([len(p) + 2 for p in out], float)
    cum = np.concatenate([[0], np.cumsum(n) / n.sum()]) * sec
    env = np.array([np.abs(x[k:k + 2205]).mean() for k in range(0, max(1, len(x) - 2205), 441)])
    for k in range(1, len(out)):
        a, b = max(0, int((cum[k] - .5) * 100)), int((cum[k] + .5) * 100)
        s = env[a:b]
        if len(s) > 8:
            pen = np.abs(np.arange(len(s)) - len(s) / 2) / len(s) * .03
            cum[k] = max(cum[k - 1] + .2, (a + int(np.argmin(np.convolve(s, np.ones(9) / 9, "same") + pen))) / 100 + .04)
    return [(float(cum[k]), float(cum[k + 1]), p) for k, p in enumerate(out)]


def rms30(x, total):
    n = int(total * 30)
    return [round(float(np.sqrt((x[..., int(f * SR / 30):int((f + 1) * SR / 30)] ** 2).mean())), 4) for f in range(n)]


def timeline(job, d):
    """Giọng + tiếng khán giả → mix.wav và tl.json (mốc câu, phụ đề, độ to để cử động miệng)."""
    with ThreadPoolExecutor(3) as ex:
        voices = list(ex.map(lambda t: speak(t[0], t[1], d), enumerate(job["lines"])))
    t, tr, cues, at = .25, [], [], []
    for ln, x in zip(job["lines"], voices):
        sec = len(x) / SR
        r = ln.get("react") if ln.get("react") in GAP else ""
        tr.append({"w": ln["who"], "s": t, "e": t + sec, "r": r, "c": [[t + a, t + b, s] for a, b, s in split_caps(ln, x)], "role": ln.get("role") or "", "p": ln.get("place") if ln.get("place") in PLACES else "", "k": ln.get("card")})
        at.append(int(t * SR))
        t += sec
        if r:
            cues.append((t - .06, r))
        t += GAP[r]
    total = t + TAIL
    N = int(total * SR) + 1
    v = np.zeros(N, np.float32)
    for a, x in zip(at, voices):
        v[a:a + len(x)] += x[:N - a]
    au = sound.audience(N / SR, cues, seed=int(job.get("id") or 7))[:, :N]
    au = np.pad(au, ((0, 0), (0, N - au.shape[1])))
    with wave.open(f"{d}/mix.wav", "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(v[None] * 1.2 + au, -1, 1).T * 32000).astype(np.int16).tobytes())
    tl = {"T": total, "end": t, "tr": tr, "env": rms30(v, total), "al": rms30(au, total), "noMai": all(x["who"] != "M" for x in job["lines"])}
    json.dump(tl, open(f"{d}/tl.json", "w"), ensure_ascii=False)
    return tl


def mai_frames():
    d = os.path.join(tempfile.gettempdir(), "x24-mai-frames")
    if not os.path.exists(d + "/298.jpg"):
        os.makedirs(d, exist_ok=True)
        sh("ffmpeg", "-v", "error", "-y", "-i", MAI_SRC, "-vf", "fps=30", "-q:v", 3, d + "/%03d.jpg")
    return d


def linh_frames(places):
    """Bung kho khung hình của Linh cho các bối cảnh trong tập (stage/linh/<ảnh>.mp4 → <ảnh>/0001.jpg…), giữ lại cho tập sau."""
    root = os.path.join(tempfile.gettempdir(), "x24-linh-frames")
    for n in {SHOT[p] for p in places}:
        d = f"{root}/{n}"
        if not os.path.exists(f"{d}/{LINH_N}.jpg"):
            os.makedirs(d, exist_ok=True)
            sh("ffmpeg", "-v", "error", "-y", "-i", f"{HERE}/stage/linh/{n}.mp4", "-q:v", 2, d + "/%04d.jpg")
    return root


def render(job, d, at=None):
    long = job.get("format") == "long"
    W, H = (1920, 1080) if long else (1080, 1920)
    for i, ln in enumerate(job["lines"]):   # ảnh minh hoạ của bảng tin; tải hỏng thì bảng vẫn hiện chữ
        c = ln.get("card") or {}
        if c.get("img"):
            try:
                if not re.fullmatch(r"/uploads/[\w/.-]+", c["img"]) or ".." in c["img"]:
                    raise ValueError("đường dẫn ảnh lạ")
                urllib.request.urlretrieve(BASE + c["img"], f"{d}/img{i}.jpg")
                c["img"] = f"img{i}.jpg"
            except (OSError, ValueError) as e:
                print(f"Bỏ ảnh minh hoạ: {e}", flush=True)
                for k in ("img", "by"):
                    c.pop(k, None)
    tl = timeline(job, d)
    json.dump({"w": W, "h": H, "title": job["title"], "channel": job.get("channel") or "x24", "series": job.get("series") or "", "ep": job.get("ep") or 0, "show": job.get("show") or "",
               "place": job.get("place") if job.get("place") in PLACES else "san-khau"}, open(f"{d}/job.json", "w"), ensure_ascii=False)
    main_place = job.get("place") if job.get("place") in PLACES else "san-khau"
    env = dict(os.environ, MAI_DIR=mai_frames(), LINH_DIR=linh_frames({main_place, *(x["p"] for x in tl["tr"] if x["p"])}))
    env.pop("STUDIO_WORKER_KEY", None)
    if at:
        sh("node", f"{HERE}/stage/shoot.js", d, *at, env=env)
        return {}, tl["T"]
    sh("node", f"{HERE}/stage/shoot.js", d, env=env)
    n = len([f for f in os.listdir(d) if f.startswith("part")])
    open(f"{d}/l.txt", "w").write("".join(f"file 'part{k}.mp4'\n" for k in range(n)))
    main = f"{d}/main.mp4"
    sh("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{d}/l.txt", "-i", f"{d}/mix.wav", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", main)
    files = {("h" if long else "v"): main}
    if long:  # trang phim ngắn cần bản dọc: khung ngang đặt giữa nền mờ
        files["v"] = f"{d}/v.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-i", main, "-filter_complex", "[0]split[a][b];[a]scale=180:320:force_original_aspect_ratio=increase,crop=180:320,boxblur=6,scale=1080:1920[g];[b]scale=1080:-2[f];[g][f]overlay=0:(H-h)/2",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", files["v"])
    files["poster"] = f"{d}/poster.jpg"
    sh("ffmpeg", "-v", "error", "-y", "-ss", "1.1", "-i", files["v"], "-frames:v", 1, "-vf", "scale=720:-2", "-q:v", 4, files["poster"])
    for k, p in files.items():
        if not 5000 < os.path.getsize(p) < 195 * 1024 * 1024:
            raise RuntimeError(f"Tệp {k} có kích thước lạ")
    if abs(dur(main) - tl["T"]) > .5:
        raise RuntimeError(f"Video dài {dur(main):.1f} giây, đáng lẽ {tl['T']:.1f}")
    files["sheet"] = f"{d}/sheet.jpg"   # 6 khung cho AI đạo diễn hình chấm trước khi đăng
    T, w = tl["T"], 480 if long else 360
    ts = [.9, T * .22, T * .4, T * .58, T * .76, T - 1.0]
    sh("ffmpeg", "-v", "error", "-y", *[a for x in ts for a in ("-ss", f"{x:.2f}", "-i", main)], "-filter_complex",
       "".join(f"[{i}:v]trim=end_frame=1,scale={w}:-2,setsar=1[s{i}];" for i in range(6)) + "[s0][s1][s2]hstack=3[a];[s3][s4][s5]hstack=3[b];[a][b]vstack", "-frames:v", 1, "-q:v", 4, files["sheet"])
    job["qc"] = check(main)
    return files, T


def check(p):
    """Đo kỹ thuật bản dựng: độ to, đoạn đen, đoạn câm. Hỏng thì báo lỗi để dựng lại, không đưa lên trang quản trị."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-vf", "scale=180:-2,blackdetect=d=0.4:pix_th=0.06", "-af", "silencedetect=n=-50dB:d=2.4,ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    lufs = [float(x) for x in re.findall(r"I:\s+(-?[\d.]+) LUFS", r)]
    qc = {"lufs": lufs[-1] if lufs else -70, "black": sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", r)), "silence": sum(float(x) for x in re.findall(r"silence_duration: ([\d.]+)", r))}
    if qc["lufs"] < -20 or qc["black"] > 1 or qc["silence"] > 6:
        raise RuntimeError(f"Bản dựng hỏng: tiếng {qc['lufs']:.0f} LUFS, đen {qc['black']:.1f} giây, câm {qc['silence']:.1f} giây")
    return qc


def upload(path, name):
    t = post("/api/public/studio/worker/ticket", {"filename": name, "size": os.path.getsize(path)})
    r = urllib.request.Request(t["upload_url"], open(path, "rb").read(), {"Content-Type": t["content_type"], "x-upsert": "false"}, method="PUT")
    urllib.request.urlopen(r, timeout=300).read()
    return t["url"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local")
    ap.add_argument("--out", default="film-out")
    ap.add_argument("--at")
    ap.add_argument("--minutes", type=float, default=50)
    a = ap.parse_args()
    if a.local:
        os.makedirs(a.out, exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            files, total = render(json.load(open(a.local, encoding="utf-8")), d, a.at.split(",") if a.at else None)
            for f in ([f"{d}/{f}" for f in os.listdir(d) if f.startswith("t_")] if a.at else []):
                shutil.copy(f, a.out)
            for k, p in files.items():
                shutil.copy(p, os.path.join(a.out, k + os.path.splitext(p)[1]))
        print(f"Xong {total:.1f} giây → {a.out}")
        return 0
    end, bad, n = time.time() + a.minutes * 60, 0, 0
    while time.time() < end and bad < 3:
        job = post("/api/public/studio/worker/next", {}).get("job")
        if not job:
            print(f"Hết kịch bản chờ dựng, đã dựng {n}")
            break
        print(f"Dựng kịch bản {job['id']}", flush=True)
        try:
            with tempfile.TemporaryDirectory() as d:
                files, total = render(job, d)
                urls = {k: upload(p, f"phim-{job['id']}-{k}" + os.path.splitext(p)[1]) for k, p in files.items()}
            post("/api/public/studio/worker/done", {"id": job["id"], "files": urls, "dur": round(total, 1), "qc": job.get("qc"), "sv": sound.VERSION, "redo": job.get("redo") or 0})
            n += 1
        except Exception as e:
            bad += 1
            traceback.print_exc()
            post("/api/public/studio/worker/done", {"id": job["id"], "redo": job.get("redo") or 0, "error": f"{type(e).__name__}: {e}"[:400]})
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
