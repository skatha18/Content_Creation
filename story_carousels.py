"""Render founder-story carousels in the researched black, white, and green style.

The look follows @simplyougrow and @entrepreneursonig: a photo cover, white type
on black, and lime-green highlight words. Photos come from assets/story_images
and must already be freely licensed. Nothing here publishes.
"""
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

import text_posts as tp

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output" / "story_carousels"
ASSETS = ROOT / "assets" / "story_images"
W, H, M = 1080, 1350, 72
WIDTH = W - 2 * M

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (18, 196, 108)
MUTED = (196, 196, 196)
DIM = (150, 150, 150)


def face(name, size):
    path = Path(r"C:\Windows\Fonts") / name
    return ImageFont.truetype(str(path), size)


def year_of(text):
    m = re.search(r"\b(1[6-9]\d\d|20\d\d)\b", text)
    return m.group(1) if m else None


def load_credits():
    path = ASSETS / "credits.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


CREDITS = load_credits()


def open_photo(key):
    credit = CREDITS[key]
    return Image.open(ROOT / credit["path"]).convert("RGB")


def cover_crop(im, box, focus=(0.5, 0.38)):
    tw, th = box
    scale = max(tw / im.width, th / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
    left = int((im.width - tw) * focus[0])
    top = int((im.height - th) * focus[1])
    left = max(0, min(left, im.width - tw))
    top = max(0, min(top, im.height - th))
    return im.crop((left, top, left + tw, top + th))


def knock_white(im, thresh=242):
    """Turn a studio-white product background black so the object sits on the slide."""
    im = im.convert("RGBA")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if r >= thresh and g >= thresh and b >= thresh:
                px[x, y] = (0, 0, 0, 0)
    bg = Image.new("RGB", im.size, BLACK)
    bg.paste(im, mask=im.split()[-1])
    return bg


def product_shot(im, height):
    """Place a cut-out product photo on black, keeping the whole object visible."""
    canvas = Image.new("RGB", (W, height), BLACK)
    fitted = knock_white(im)
    fitted.thumbnail((W - 100, height - 120), Image.Resampling.LANCZOS)
    canvas.paste(fitted, ((W - fitted.width) // 2, 90 + (height - 90 - fitted.height) // 2))
    return canvas


def is_cutout(im):
    corners = [im.getpixel((2, 2)), im.getpixel((im.width - 3, 2)), im.getpixel((2, im.height - 3))]
    return all(sum(c) > 720 for c in corners)


def darken_bottom(im, start=0.42):
    overlay = Image.new("RGB", im.size, BLACK)
    mask = Image.new("L", im.size, 0)
    px = mask.load()
    y0 = int(im.height * start)
    for y in range(y0, im.height):
        alpha = int(255 * ((y - y0) / max(1, im.height - y0)) ** 0.85)
        for x in range(im.width):
            px[x, y] = alpha
    return Image.composite(overlay, im, mask)


def wrap(text, f, width):
    return tp.wrap(tp.smart(text), f, width)


def fit_face(text, name, size, width, max_lines):
    while size > 36 and len(wrap(text, face(name, size), width)) > max_lines:
        size -= 2
    return face(name, size)


def draw_marked(d, text, mark, f, x, y, width, lead=1.08):
    words = tp.smart(text).split()
    target = tp.smart(mark or "").split()
    marked = set()
    low = [w.lower().strip(".,") for w in words]
    want = [w.lower().strip(".,") for w in target]
    for i in range(len(words) - len(want) + 1):
        if want and low[i : i + len(want)] == want:
            marked = set(range(i, i + len(want)))
            break
    idx = 0
    for line in wrap(text, f, width):
        parts = line.split()
        cx = x
        for j, word in enumerate(parts):
            color = GREEN if idx + j in marked else WHITE
            d.text((cx, y), word, font=f, fill=color)
            cx += f.getlength(word + " ")
        idx += len(parts)
        y += round(f.size * lead)
    return y


def brand_bar(im, n, total):
    shade = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.rectangle([0, 0, W, 96], fill=(0, 0, 0, 150))
    im.paste(Image.alpha_composite(im.convert("RGBA"), shade).convert("RGB"))
    d = ImageDraw.Draw(im)
    d.rectangle([M, 46, M + 16, 62], fill=GREEN)
    d.text((M + 28, 40), "DAILY NOTES", font=face("arialbd.ttf", 26), fill=WHITE)
    label = f"{n}/{total}"
    f = face("arialbd.ttf", 26)
    d.text((W - M - f.getlength(label), 40), label, font=f, fill=WHITE)
    return d


def swipe(d):
    f = face("arialbd.ttf", 28)
    text = "SWIPE"
    tw = f.getlength(text)
    x1, y1 = W - M - tw - 36, H - 92
    d.rounded_rectangle([x1, y1, W - M, y1 + 48], radius=8, fill=GREEN)
    d.text((x1 + 18, y1 + 8), text, font=f, fill=BLACK)


def credit_line(d, key):
    if not key or key not in CREDITS:
        return
    c = CREDITS[key]
    artist = c.get("artist") or "Wikimedia Commons"
    artist = artist.replace("&amp;", "&")
    text = f"Photo: {artist} · {c['license']}"
    d.text((M, H - 42), text[:78], font=face("arial.ttf", 20), fill=DIM)


def photo_panel(key, height, focus=(0.5, 0.35)):
    im = open_photo(key)
    if is_cutout(im):
        return product_shot(im, height)
    photo = cover_crop(im, (W, height), focus)
    return ImageEnhance.Contrast(photo).enhance(1.05)


def render(post, brand):
    total = len(post["slides"]) + 2
    out = []

    cover = photo_panel(post["cover_image"], H, (0.5, 0.28))
    cover = darken_bottom(cover, 0.38)
    d = brand_bar(cover, 1, total)
    title = post["title"].upper()
    hf = fit_face(title, "ariblk.ttf", 64, WIDTH, 5)
    lines = wrap(title, hf, WIDTH)
    block = len(lines) * round(hf.size * 1.08) + 70
    y = H - 150 - block
    y = draw_marked(d, title, post.get("highlight", "").upper(), hf, M, y, WIDTH)
    d.text((M, y + 16), post["subtitle"], font=face("arial.ttf", 32), fill=MUTED)
    swipe(d)
    credit_line(d, post["cover_image"])
    out.append(cover)

    for i, s in enumerate(post["slides"], start=2):
        year = year_of(s["heading"])
        head = re.sub(r"^.*?:\s*", "", s["heading"]) if ":" in s["heading"] else s["heading"]
        key = s.get("image")
        if key:
            im = Image.new("RGB", (W, H), BLACK)
            panel_h = 820
            im.paste(photo_panel(key, panel_h), (0, 0))
            if not is_cutout(open_photo(key)):
                shade = darken_bottom(im.crop((0, panel_h - 160, W, panel_h)), 0.15)
                im.paste(shade, (0, panel_h - 160))
            d = brand_bar(im, i, total)
            y = panel_h + 24
            if year:
                d.text((M, y), year, font=face("ariblk.ttf", 54), fill=GREEN)
                y += 68
            hf = fit_face(head, "arialbd.ttf", 46, WIDTH, 2)
            y = tp.para(d, head, hf, M, y, WIDTH, WHITE, lead=1.12)
            tp.para(d, s["body"], face("arial.ttf", 32), M, y + 16, WIDTH, MUTED, lead=1.28)
            if i < total:
                swipe(d)
            credit_line(d, key)
        else:
            im = Image.new("RGB", (W, H), BLACK)
            d = brand_bar(im, i, total)
            y = 280
            if year:
                d.text((M, y), year, font=face("ariblk.ttf", 92), fill=GREEN)
                y += 120
            else:
                d.rectangle([M, y, M + 84, y + 10], fill=GREEN)
                y += 40
            hf = fit_face(head, "arialbd.ttf", 58, WIDTH, 3)
            y = tp.para(d, head, hf, M, y, WIDTH, WHITE, lead=1.12)
            tp.para(d, s["body"], face("arial.ttf", 38), M, y + 28, WIDTH, MUTED, lead=1.32)
            if i < total:
                swipe(d)
        out.append(im)

    im = Image.new("RGB", (W, H), BLACK)
    d = brand_bar(im, total, total)
    c = post["closing"]
    hf = fit_face(c["heading"], "ariblk.ttf", 68, WIDTH, 4)
    lines = wrap(c["heading"], hf, WIDTH)
    y = (H - len(lines) * round(hf.size * 1.08) - 80) // 2
    y = draw_marked(d, c["heading"], c.get("highlight"), hf, M, y, WIDTH, lead=1.08)
    tp.para(d, c["body"], face("arial.ttf", 36), M, y + 28, WIDTH, MUTED)
    out.append(im)
    return out


def caption_with_credits(post):
    keys = [post.get("cover_image")] + [s.get("image") for s in post["slides"]]
    seen = []
    for key in keys:
        if key and key in CREDITS and key not in seen:
            seen.append(key)
    if not seen:
        return post["caption"]
    lines = ["Photo credits:"]
    for key in seen:
        c = CREDITS[key]
        artist = (c.get("artist") or "Wikimedia Commons").replace("&amp;", "&")
        lines.append(f"{artist}, {c['license']}, via Wikimedia Commons.")
    return post["caption"] + "\n\n" + "\n".join(lines)


def main():
    spec = json.loads((ROOT / "story_carousels.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for post in spec["posts"]:
        folder = OUT / post["id"]
        folder.mkdir(exist_ok=True)
        slides = render(post, spec["brand"])
        files = []
        for i, im in enumerate(slides, 1):
            p = folder / f"slide_{i:02d}.jpg"
            im.save(p, quality=92)
            files.append(str(p))
        tp.sheet(slides, 4, 400, OUT / f"{post['id']}_overview.jpg")
        manifest.append({
            "id": post["id"],
            "niche": post["niche"],
            "title": post["title"],
            "caption": caption_with_credits(post),
            "format": "story_carousel",
            "files": files,
        })
        print("Rendered", post["id"], len(slides), "slides")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
