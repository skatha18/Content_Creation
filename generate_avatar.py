"""Generate a 1080x1080 Instagram profile picture for PatternNote."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 1080
NAVY = "#121622"
GOLD = "#D4AF37"
OUTPUT = Path(__file__).resolve().parent / "profile_pic.jpg"

SAFE_RADIUS = 430
OUTER_RING_RADIUS = 408
INNER_RING_RADIUS = 368
OUTER_RING_WIDTH = 6
INNER_RING_WIDTH = 3


def load_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        Path(r"C:\Windows\Fonts\georgiab.ttf"),
        Path(r"C:\Windows\Fonts\timesbd.ttf"),
        Path(r"C:\Windows\Fonts\palab.ttf"),
        Path(r"C:\Windows\Fonts\GARABD.TTF"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
        Path("/Library/Fonts/Georgia Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Georgia Bold.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    raise FileNotFoundError("No bold serif TrueType font found for the PN initials.")


def draw_ring(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, width: int) -> None:
    bbox = [cx - radius, cy - radius, cx + radius, cy + radius]
    draw.ellipse(bbox, outline=GOLD, width=width)


def main() -> None:
    image = Image.new("RGB", (SIZE, SIZE), NAVY)
    draw = ImageDraw.Draw(image)
    cx = cy = SIZE // 2

    draw_ring(draw, cx, cy, OUTER_RING_RADIUS, OUTER_RING_WIDTH)
    draw_ring(draw, cx, cy, INNER_RING_RADIUS, INNER_RING_WIDTH)

    font = load_font(280)
    initials = "PN"
    bbox = draw.textbbox((0, 0), initials, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = cx - text_w / 2 - bbox[0]
    y = cy - text_h / 2 - bbox[1] - 8
    draw.text((x, y), initials, font=font, fill=GOLD)

    mark_radius = max(text_w, text_h) / 2
    if mark_radius > SAFE_RADIUS - 40:
        raise RuntimeError("PN initials would sit too close to Instagram's circular crop.")

    image.save(OUTPUT, format="JPEG", quality=95, optimize=True, subsampling=0)
    print(f"Wrote {OUTPUT.name} ({SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
