"""Render text-list Reels and text carousels from text_posts.json.

Usage: python text_posts.py [--source text_posts.json] [--no-music-preview]

Nothing here publishes. Reels are written with a silent audio track because
Instagram attaches the chosen music at publish time. A separate
preview_with_music.mp4 is written only so the preview can be heard.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

from config import GRAPH_BASE_URL, OUTPUT_DIR, ROOT, env

PAPER = (245, 240, 230)
INK = (22, 28, 43)
MUTED = (104, 104, 110)
ACCENT = (242, 184, 64)
TINT = (236, 224, 198)
RULE = (214, 206, 190)

FONTS = {
    "serif": "georgiab.ttf",
    "serif_italic": "georgiai.ttf",
    "sans": "segoeui.ttf",
    "sans_bold": "segoeuib.ttf",
    "sans_semi": "seguisb.ttf",
}
FPS = 30
OUT = OUTPUT_DIR / "text_posts"


@lru_cache(maxsize=None)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    path = Path(r"C:\Windows\Fonts") / FONTS[kind]
    if not path.exists():
        path = Path(r"C:\Windows\Fonts") / "segoeuib.ttf"
    return ImageFont.truetype(str(path), size)


def smart(text: str) -> str:
    text = re.sub(r'(^|[\s(])"', "\\1\u201c", text).replace('"', "\u201d")
    return text.replace("'", "\u2019")


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and f.getlength(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def balanced(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    """Narrow the measure while the line count holds, to avoid orphans."""
    lines = wrap(text, f, width)
    best, w = lines, width
    while len(lines) > 1 and w > width * 0.6:
        w -= 10
        trial = wrap(text, f, w)
        if len(trial) != len(lines):
            break
        best = trial
    return best


def para(d, text, f, x, y, width, fill=INK, lead=1.4, balance=False) -> int:
    lines = (balanced if balance else wrap)(smart(text), f, width)
    for line in lines:
        d.text((x, y), line, font=f, fill=fill)
        y += round(f.size * lead)
    return y


def para_h(text, f, width, lead=1.4) -> int:
    return len(wrap(smart(text), f, width)) * round(f.size * lead)


def headline(d, text, mark, f, x, y, width, lead=1.22) -> int:
    """Draw a headline with a marker band behind the chosen phrase."""
    words = smart(text).split()
    target = smart(mark or "").split()
    marked: set[int] = set()
    for i in range(len(words) - len(target) + 1):
        if target and words[i : i + len(target)] == target:
            marked = set(range(i, i + len(target)))
            break
    idx = 0
    for line in balanced(smart(text), f, width):
        parts = line.split()
        cx = x
        for j, word in enumerate(parts):
            w = f.getlength(word)
            if idx + j in marked:
                joined = idx + j + 1 in marked and j < len(parts) - 1
                end = cx + w + (f.getlength(" ") if joined else 10)
                d.rectangle([cx - 10, y + f.size * 0.42, end, y + f.size * 1.12], fill=ACCENT)
            cx += w + f.getlength(" ")
        d.text((x, y), line, font=f, fill=INK)
        idx += len(parts)
        y += round(f.size * lead)
    return y


def label(d, text, x, y, size=28, fill=MUTED):
    f = font("sans_bold", size)
    for ch in text.upper():
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + size * 0.14


def header(d, niche, x, y):
    d.rectangle([x, y + 8, x + 18, y + 26], fill=ACCENT)
    label(d, niche, x + 34, y, fill=INK)


def arrow(d, x, y, length, fill=INK, w=5):
    d.line([x, y, x + length, y], fill=fill, width=w)
    d.line([x + length - 16, y - 15, x + length + 1, y, x + length - 16, y + 15], fill=fill, width=w, joint="curve")


# ---------------------------------------------------------------- carousel

CW, CH, CM = 1080, 1350, 100


def slide_base(post, brand, n, total):
    im = Image.new("RGB", (CW, CH), PAPER)
    d = ImageDraw.Draw(im)
    header(d, post["niche"], CM, 96)
    f = font("sans_semi", 28)
    count = f"{n}/{total}"
    d.text((CW - CM - f.getlength(count), 96), count, font=f, fill=MUTED)
    d.line([CM, CH - 150, CW - CM, CH - 150], fill=RULE, width=2)
    d.text((CM, CH - 122), brand, font=font("serif_italic", 30), fill=MUTED)
    if n < total:
        arrow(d, CW - CM - 64, CH - 104, 60)
    return im, d


def fit(text, kind, size, width, max_lines):
    while size > 40 and len(wrap(smart(text), font(kind, size), width)) > max_lines:
        size -= 4
    return font(kind, size)


def render_carousel(post, brand) -> list[Image.Image]:
    width = CW - 2 * CM
    total = len(post["slides"]) + 2
    out = []

    im, d = slide_base(post, brand, 1, total)
    hf, sf = fit(post["title"], "serif", 112, width, 4), font("sans", 44)
    h = para_h(post["title"], hf, width, 1.22) + 50 + para_h(post.get("subtitle", ""), sf, width)
    y = headline(d, post["title"], post.get("highlight"), hf, CM, (CH - h) // 2 - 30, width)
    para(d, post.get("subtitle", ""), sf, CM, y + 50, width, MUTED, balance=True)
    out.append(im)

    for i, s in enumerate(post["slides"], start=2):
        im, d = slide_base(post, brand, i, total)
        m = re.match(r"(\d+)\.\s+(.*)", s["heading"])
        num, head = (m.group(1), m.group(2)) if m else (None, s["heading"])
        if num is None and all(not re.match(r"\d+\.", o["heading"]) for o in post["slides"]):
            num = str(i - 1)
        hf, bf = fit(head, "serif", 84, width, 3), font("sans", 54)
        h = (130 if num else 0) + para_h(head, hf, width, 1.22) + 44 + para_h(s["body"], bf, width, 1.45)
        y = (CH - h) // 2 - 20
        if num:
            d.rounded_rectangle([CM, y, CM + 88, y + 88], radius=14, fill=INK)
            d.text((CM + 44, y + 44), num, font=font("sans_bold", 50), fill=ACCENT, anchor="mm")
            y += 130
        y = para(d, head, hf, CM, y, width, lead=1.22, balance=True)
        para(d, s["body"], bf, CM, y + 44, width, (52, 58, 72), lead=1.45, balance=True)
        out.append(im)

    im, d = slide_base(post, brand, total, total)
    c = post["closing"]
    hf, bf = fit(c["heading"], "serif", 96, width, 3), font("sans", 48)
    h = 60 + para_h(c["heading"], hf, width, 1.22) + 44 + para_h(c["body"], bf, width, 1.45)
    y = (CH - h) // 2 - 20
    d.rectangle([CM, y, CM + 120, y + 14], fill=ACCENT)
    y = para(d, c["heading"], hf, CM, y + 60, width, lead=1.22, balance=True)
    para(d, c["body"], bf, CM, y + 44, width, (52, 58, 72), lead=1.45, balance=True)
    out.append(im)
    return out


# -------------------------------------------------------------------- reel

RW, RH = 1080, 1920
# Keep clear of Instagram's top bar, right-side buttons, and caption area.
RL, RR, RT, RB = 90, 950, 200, 1540


def reel_frame(post, brand, active: int | None) -> Image.Image:
    im = Image.new("RGB", (RW, RH), PAPER)
    d = ImageDraw.Draw(im)
    width = RR - RL
    items, layout = post["items"], post["layout"]
    hf = fit(post["title"], "serif", 78, width, 3)
    sf, ff = font("sans", 38), font("serif_italic", 40)
    sub = post.get("subtitle", "")

    head_h = 80 + para_h(post["title"], hf, width, 1.22) + (para_h(sub, sf, width) + 20 if sub else 0) + 50
    foot_h = 150
    row = min(150 if layout == "stacked" else 104, (RB - RT - head_h - foot_h) // len(items))
    y = RT + (RB - RT - head_h - foot_h - row * len(items)) // 2

    header(d, post["niche"], RL, y)
    y = headline(d, post["title"], post.get("highlight"), hf, RL, y + 80, width)
    if sub:
        y = para(d, sub, sf, RL, y + 20, width, MUTED)
    y += 50

    def common(kind, size, texts, room):
        while any(font(kind, size).getlength(smart(t)) > room for t in texts):
            size -= 1
        return font(kind, size)

    if layout == "pairs":
        left_w = max(font("sans_semi", 50).getlength(a) for a, _ in items)
        right_w = max(font("serif", 58).getlength(b) for _, b in items)
        ax = RL + (left_w + (width - left_w - right_w - 90) / 2 if left_w > 260 else 300)
    if layout == "stacked":
        body = common("sans", 38, [t[1] for t in items], width)
    elif layout == "list":
        body = common("sans_semi", 44, items, width - 90)

    for i, item in enumerate(items):
        top, mid = y + i * row, y + i * row + row // 2
        on = i == active
        if on:
            d.rounded_rectangle([RL - 24, top + 4, RR + 24, top + row - 4], radius=16, fill=TINT)
        elif i and active != i - 1:
            d.line([RL, top, RR, top], fill=RULE, width=2)
        if layout == "pairs":
            d.text((RL, mid), item[0], font=font("sans_semi", 50), fill=INK, anchor="lm")
            arrow(d, ax, mid, 90, fill=INK if on else MUTED, w=4)
            d.text((RR, mid), item[1], font=font("serif", 58), fill=INK, anchor="rm")
        elif layout == "stacked":
            d.text((RL, mid - 10), smart(item[0]), font=font("serif", 42), fill=INK, anchor="ls")
            d.text((RL, mid + 36), smart(item[1]), font=body, fill=(62, 68, 82), anchor="ls")
        else:
            d.text((RL, mid), f"{i + 1:02d}", font=font("serif", 40), fill=(176, 120, 20), anchor="lm")
            d.text((RL + 90, mid), smart(item), font=body, fill=INK, anchor="lm")

    y += row * len(items) + 40
    d.text((RL, y), smart(post.get("footer", "")), font=ff, fill=INK)
    d.text((RL, y + 70), brand, font=font("sans_semi", 28), fill=MUTED)
    return im


def ffmpeg(args, data=None):
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", *args], input=data, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="ignore")[-1500:])


def render_reel(post, brand, seconds, dest: Path) -> Image.Image:
    """Hold the full list on screen and walk a highlight down the rows."""
    n = len(post["items"])
    base = reel_frame(post, brand, None)
    b = np.asarray(base, dtype=np.float32)
    states = [np.asarray(reel_frame(post, brand, i), dtype=np.float32) for i in range(n)]
    total = int(seconds * FPS)
    lead, fade = int(0.4 * FPS), 5
    step = (total - lead) / n
    proc = subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{RW}x{RH}", "-r", str(FPS), "-i", "-",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-t", str(seconds), "-movflags", "+faststart", str(dest)],
        stdin=subprocess.PIPE,
    )
    cache = [s.astype(np.uint8).tobytes() for s in states]
    raw = np.asarray(base).tobytes()
    for k in range(total):
        if k < lead:
            proc.stdin.write(raw)
            continue
        i = min(int((k - lead) / step), n - 1)
        into = k - lead - i * step
        if into < fade:
            prev = states[i - 1] if i else b
            a = (into + 1) / (fade + 1)
            proc.stdin.write((prev * (1 - a) + states[i] * a).astype(np.uint8).tobytes())
        else:
            proc.stdin.write(cache[i])
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError(f"ffmpeg failed for {dest}")
    return base


def audio_url(audio_id: str) -> str | None:
    try:
        r = requests.get(
            f"{GRAPH_BASE_URL}/v22.0/{audio_id}",
            params={"user_id": env("IG_USER_ID")},
            headers={"Authorization": f"Bearer {env('IG_ACCESS_TOKEN')}"},
            timeout=30,
        ).json()
    except (requests.RequestException, ValueError):
        return None
    return r.get("download_url")


def sheet(images, cols, w, dest):
    h = round(images[0].height * w / images[0].width)
    gap = 16
    rows = -(-len(images) // cols)
    s = Image.new("RGB", (cols * w + (cols + 1) * gap, rows * h + (rows + 1) * gap), (60, 62, 68))
    for i, im in enumerate(images):
        s.paste(im.resize((w, h), Image.Resampling.LANCZOS), (gap + (i % cols) * (w + gap), gap + (i // cols) * (h + gap)))
    s.save(dest, quality=90)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", default=str(ROOT / "text_posts.json"))
    ap.add_argument("--no-music-preview", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-render posts that already exist")
    args = ap.parse_args()
    spec = json.loads(Path(args.source).read_text(encoding="utf-8"))
    brand, seconds, audio = spec["brand"], spec.get("reel_seconds", 8), spec.get("audio")
    OUT.mkdir(parents=True, exist_ok=True)
    music = audio_url(audio["audio_id"]) if audio and not args.no_music_preview else None
    if audio and not music and not args.no_music_preview:
        print("Music preview unavailable; writing silent Reels only.")

    manifest, covers = [], []
    mpath = OUT / "manifest.json"
    existing = {e["id"]: e for e in json.loads(mpath.read_text(encoding="utf-8"))} if mpath.exists() else {}
    for post in spec["posts"]:
        folder = OUT / post["id"]
        folder.mkdir(exist_ok=True)
        entry = {k: post[k] for k in ("id", "format", "niche", "title", "caption")}
        old = existing.get(post["id"])
        if old and not args.force and all(Path(f).exists() for f in old["files"]):
            manifest.append({**old, **entry})
            continue
        if post["format"] == "reel":
            video = folder / "reel.mp4"
            cover = render_reel(post, brand, seconds, video)
            cover.save(folder / "cover.jpg", quality=92)
            entry.update(files=[str(video)], cover=str(folder / "cover.jpg"), audio=audio)
            if music:
                ffmpeg(["-i", str(video), "-i", music, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-af", f"afade=t=out:st={seconds - 0.6}:d=0.6", "-c:a", "aac", "-b:a", "160k",
                        "-t", str(seconds), "-movflags", "+faststart", str(folder / "preview_with_music.mp4")])
            covers.append(cover)
        else:
            slides = render_carousel(post, brand)
            files = []
            for i, im in enumerate(slides, 1):
                p = folder / f"slide_{i:02d}.jpg"
                im.save(p, quality=92)
                files.append(str(p))
            sheet(slides, 4, 400, OUT / f"{post['id']}_overview.jpg")
            entry["files"] = files
        manifest.append(entry)
        print(f"Rendered {post['id']}")
    if covers:
        sheet(covers, min(len(covers), 3), 540, OUT / ("reels_overview_new.jpg" if existing and not args.force else "reels_overview.jpg"))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
