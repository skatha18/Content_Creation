"""Add captions, glow, narration and sound effects to rendered frames."""
import json
import subprocess
import sys
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(sys.argv[1])
T = json.loads((OUT / "timing.json").read_text())
FPS, TOTAL = T["fps"], T["total"]
B = {b["id"]: b for b in T["beats"]}
W, H, SR = 1080, 1920, 44100
FONT = ImageFont.truetype(r"C:\Windows\Fonts\ariblk.ttf", 78)
SMALL = ImageFont.truetype(r"C:\Windows\Fonts\ariblk.ttf", 64)


def at(beat, k):
    return B[beat]["start"] + B[beat]["length"] * k


COMPOSE = T.get("compose") or {}
LAMP = "reveal" in B and "peel" in B


def caption_high(t):
    if LAMP:
        return 2.0 <= t < 3.7 or t > at("reveal", 0.3)
    start = COMPOSE.get("caption_top_from")
    return bool(start) and start in B and t > at(start, 0.25)


def use_bloom(t):
    if LAMP:
        return 2.0 <= t < 3.7 or t > at("reveal", 0.1)
    start = COMPOSE.get("bloom_from")
    return bool(start) and start in B and t > at(start, 0.05)


# ------------------------------------------------------------ captions
chunks = []
for b in T["beats"]:
    groups, phrase = [], []
    for w in b["say"].split():
        phrase.append(w)
        if w[-1] in ".,?":
            n = -(-len(phrase) // 4)
            groups += [phrase[round(i * len(phrase) / n) : round((i + 1) * len(phrase) / n)] for i in range(n)]
            phrase = []
    if phrase:
        groups.append(phrase)
    weights = [sum(len(w) + 1 for w in g) + (4 if g[-1][-1] in ".," else 0) for g in groups]
    t = b["start"]
    for g, wt in zip(groups, weights):
        d = b["speech"] * wt / sum(weights)
        chunks.append((t, t + d, g))
        t += d


def caption(im, t):
    for i, (a, e, g) in enumerate(chunks):
        nxt = chunks[i + 1][0] if i + 1 < len(chunks) else e + 0.6
        if a <= t < min(nxt, e + 0.6):
            break
    else:
        return
    d = ImageDraw.Draw(im)
    words = [w.upper() for w in g]
    lens = [len(w) for w in words]
    pos = (t - a) / (e - a) * sum(lens)
    active = next((i for i in range(len(words)) if pos < sum(lens[: i + 1])), len(words) - 1)
    lines, cur = [], []
    for i, w in enumerate(words):
        if cur and FONT.getlength(" ".join(words[j] for j in cur + [i])) > 860:
            lines.append(cur)
            cur = []
        cur.append(i)
    lines.append(cur)
    y = 520 if caption_high(t) else 1330
    for line in lines:
        x = (W - FONT.getlength(" ".join(words[j] for j in line))) / 2 - 20
        for j in line:
            d.text((x, y), words[j], font=FONT, fill=(255, 206, 60) if j == active else "white",
                   stroke_width=9, stroke_fill=(15, 15, 20))
            x += FONT.getlength(words[j] + " ")
        y += 100


def bloom(im):
    small = im.resize((W // 4, H // 4), Image.BILINEAR)
    a = np.asarray(small, dtype=np.float32)
    a = np.clip((a - 150) * 1.6, 0, 255).astype(np.uint8)
    g = Image.fromarray(a).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)
    return Image.fromarray(np.clip(np.asarray(im, np.float32) + np.asarray(g, np.float32) * 0.8, 0, 255).astype(np.uint8))


# ------------------------------------------------------------ audio
rng = np.random.default_rng(3)
N = int(TOTAL * SR) + SR
mixbuf = np.zeros(N)


def put(sig, t, gain):
    i = int(t * SR)
    sig = sig[: N - i]
    mixbuf[i : i + len(sig)] += sig * gain


def tt(d):
    return np.arange(int(d * SR)) / SR


def noise(d, lo, hi):
    n = rng.standard_normal(int(d * SR))
    f = np.fft.rfft(n)
    fr = np.fft.rfftfreq(len(n), 1 / SR)
    f[(fr < lo) | (fr > hi)] = 0
    n = np.fft.irfft(f, len(n))
    return n / (np.abs(n).max() + 1e-9)


def env(d, a=0.05, r=0.1):
    x = tt(d)
    return np.minimum(1, np.minimum(x / a, (d - x) / r))


def tone(f, d, decay=6):
    x = tt(d)
    return np.sin(2 * np.pi * f * x) * np.exp(-decay * x)


def tink():
    return sum(tone(f, 0.25, 25) * g for f, g in [(2300, 1), (3700, 0.6), (5200, 0.4)]) + noise(0.25, 1000, 8000) * np.exp(-80 * tt(0.25))


def pop():
    x = tt(0.15)
    return np.sin(2 * np.pi * (300 + 900 * x * 6) * x) * np.exp(-25 * x)


def chime(base=880):
    out = np.zeros(int(2.5 * SR))
    for i, m in enumerate([1, 1.25, 1.5, 2, 2.5]):
        s = tone(base * m, 1.8, 3)
        j = int(i * 0.09 * SR)
        out[j : j + len(s)] += s
    return out / 2


def build_audio():
    if not LAMP:
        build_generic_audio()
        return
    put(pop(), 0.02, 0.25)
    put(chime(660), 2.0, 0.12)
    put(pop(), at("hook", 0.45), 0.2)
    d = at("peel", 0.8) - at("peel", 0)
    put(noise(d, 1500, 7000) * env(d) * (0.6 + 0.4 * np.sin(tt(d) * 90)), at("peel", 0.05), 0.12)
    d = at("freeze", 0.5) - at("freeze", 0.05)
    put(noise(d, 400, 3000) * env(d, 0.1, 0.2) * (0.7 + 0.3 * np.sin(tt(d) * 40)), at("freeze", 0.05), 0.15)
    put(chime(1320), at("freeze", 0.55), 0.1)
    k = int(at("punch", 0.12) * 5) + 1
    while k / 5 < at("punch", 0.9):
        put(tink(), k / 5, 0.09)
        k += 1
    d = at("paint", 0.85) - at("paint", 0.25)
    put(noise(d, 3000, 12000) * env(d), at("paint", 0.25), 0.08)
    put(pop(), at("light", 0.15), 0.2)
    put(noise(0.03, 2000, 9000) * np.exp(-150 * tt(0.03)), at("light", 0.4), 0.4)
    put(tink() + tone(180, 0.25, 20), at("light", 0.93), 0.15)
    put(noise(0.04, 800, 6000) * np.exp(-100 * tt(0.04)), at("reveal", 0.05), 0.5)
    put(chime(523), at("reveal", 0.12), 0.2)
    # soft pad underneath
    x = tt(TOTAL)
    pad = np.zeros_like(x)
    chords = [(220, 277.2, 329.6), (185, 220, 277.2), (146.8, 220, 293.7), (164.8, 207.7, 246.9)]
    for i in range(int(TOTAL / 3.4) + 1):
        s0 = i * 3.4
        seg_ = tt(3.8)
        c = sum(np.sin(2 * np.pi * f * seg_) + 0.3 * np.sin(4 * np.pi * f * seg_) for f in chords[i % 4])
        c = c * env(3.8, 0.8, 1.0) / 4
        j = int(s0 * SR)
        c = c[: max(0, len(pad) - j)]
        pad[j : j + len(c)] += c
    put(pad * env(TOTAL, 0.3, 1.5), 0, 0.07)
    finish_audio()


def build_generic_audio():
    put(pop(), 0.02, 0.22)
    for beat in T["beats"]:
        put(pop(), beat["start"] + 0.04, 0.12)
    last = T["beats"][-1]["id"]
    put(chime(523), at(last, 0.12), 0.18)
    x = tt(TOTAL)
    pad = np.zeros_like(x)
    chords = [(220, 277.2, 329.6), (185, 220, 277.2), (146.8, 220, 293.7), (164.8, 207.7, 246.9)]
    for i in range(int(TOTAL / 3.4) + 1):
        s0 = i * 3.4
        seg_ = tt(3.8)
        c = sum(np.sin(2 * np.pi * f * seg_) + 0.3 * np.sin(4 * np.pi * f * seg_) for f in chords[i % 4])
        c = c * env(3.8, 0.8, 1.0) / 4
        j = int(s0 * SR)
        c = c[: max(0, len(pad) - j)]
        pad[j : j + len(c)] += c
    put(pad * env(TOTAL, 0.3, 1.5), 0, 0.07)
    finish_audio()


def finish_audio():
    with wave.open(str(OUT / "voice.wav")) as w:
        v = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0] / 32768
    mixbuf[: len(v)] += v * 0.95
    out = np.clip(mixbuf[: int(TOTAL * SR)], -1, 1)
    with wave.open(str(OUT / "mix.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


def frame(i):
    t = i / FPS
    im = Image.open(OUT / "frames" / f"{i:04d}.jpg").convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    if use_bloom(t):
        im = bloom(im)
    caption(im, t)
    if t > TOTAL - 2.6:
        y = 520 if LAMP else 1480
        ImageDraw.Draw(im).multiline_text((W / 2 - 20, y), "WHAT SHOULD WE\nBUILD NEXT?", font=SMALL, fill="white",
                                          anchor="ma", align="center", stroke_width=8, stroke_fill=(15, 15, 20))
    return im


if __name__ == "__main__":
    if len(sys.argv) > 2:
        for s in sys.argv[2:]:
            frame(int(s)).save(OUT / f"check_{s}.jpg")
        sys.exit()
    build_audio()
    dest = OUT / f"{OUT.name}.mp4"
    p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(OUT / "mix.wav"),
                          "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
                          "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "160k",
                          "-shortest", "-movflags", "+faststart", str(dest)], stdin=subprocess.PIPE)
    for i in range(round(TOTAL * FPS)):
        p.stdin.write(frame(i).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    print(dest)
