"""Render the first ChronoQuiz history trivia card as a 1080x1350 JPEG."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1350
NAVY = "#121622"
NAVY_CARD = "#1B2233"
GOLD = "#D4AF37"
CREAM = "#F6F1E7"
MUTED = "#C9C2B2"
OUTPUT = Path(__file__).resolve().parent / "first_post.jpg"

QUESTION = "Which ancient city was buried by the eruption of Mount Vesuvius in 79 AD?"
OPTIONS = [
    ("A", "Sparta"),
    ("B", "Pompeii"),
    ("C", "Carthage"),
    ("D", "Troy"),
]
BADGE = "DAILY HISTORY TRIVIA #1"
FOOTER = "Comment your answer below"


def font_paths(*names: str) -> list[Path]:
    roots = [
        Path(r"C:\Windows\Fonts"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"),
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts/Supplemental"),
    ]
    found: list[Path] = []
    for root in roots:
        for name in names:
            path = root / name
            if path.exists():
                found.append(path)
    return found


def load_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont:
    if serif and bold:
        names = ("georgiab.ttf", "timesbd.ttf", "palab.ttf", "GARABD.TTF", "DejaVuSerif-Bold.ttf")
    elif serif:
        names = ("georgia.ttf", "times.ttf", "pala.ttf", "GARA.TTF", "DejaVuSerif.ttf")
    elif bold:
        names = ("segoeuib.ttf", "calibrib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")
    else:
        names = ("segoeui.ttf", "calibri.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")

    for path in font_paths(*names):
        return ImageFont.truetype(str(path), size=size)
    raise FileNotFoundError(f"No TrueType font found for size={size}, bold={bold}, serif={serif}.")


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if text_size(draw, trial, font)[0] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_centered_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    top: int,
    fill: str,
    line_gap: int,
) -> int:
    y = top
    for line in lines:
        width, height = text_size(draw, line, font)
        x = (WIDTH - width) / 2
        draw.text((x, y), line, font=font, fill=fill)
        y += height + line_gap
    return y


def draw_down_chevron(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int = 16) -> None:
    points = [
        (cx - size, cy - size // 3),
        (cx, cy + size // 2),
        (cx + size, cy - size // 3),
    ]
    draw.line(points, fill=GOLD, width=5, joint="curve")


def main() -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), NAVY)
    draw = ImageDraw.Draw(image)

    frame_inset = 36
    draw.rounded_rectangle(
        [frame_inset, frame_inset, WIDTH - frame_inset, HEIGHT - frame_inset],
        radius=28,
        outline=GOLD,
        width=3,
    )

    badge_font = load_font(28, bold=True)
    badge_w, badge_h = text_size(draw, BADGE, badge_font)
    pill_pad_x, pill_pad_y = 28, 14
    pill_w = badge_w + pill_pad_x * 2
    pill_h = badge_h + pill_pad_y * 2
    pill_x = (WIDTH - pill_w) / 2
    pill_y = 92
    draw.rounded_rectangle(
        [pill_x, pill_y, pill_x + pill_w, pill_y + pill_h],
        radius=pill_h / 2,
        fill=GOLD,
    )
    draw.text(
        (pill_x + pill_pad_x, pill_y + pill_pad_y - 2),
        BADGE,
        font=badge_font,
        fill=NAVY,
    )

    question_font = load_font(52, bold=True, serif=True)
    question_max_width = WIDTH - 180
    question_lines = wrap_text(draw, QUESTION, question_font, question_max_width)
    question_bottom = draw_centered_lines(
        draw,
        question_lines,
        question_font,
        top=int(pill_y + pill_h + 56),
        fill=CREAM,
        line_gap=14,
    )

    option_font = load_font(40, bold=True)
    letter_font = load_font(36, bold=True)
    card_left = 96
    card_right = WIDTH - 96
    card_height = 118
    card_gap = 22
    cards_top = max(int(question_bottom + 48), 560)

    for index, (letter, label) in enumerate(OPTIONS):
        top = cards_top + index * (card_height + card_gap)
        bottom = top + card_height
        draw.rounded_rectangle(
            [card_left, top, card_right, bottom],
            radius=22,
            fill=NAVY_CARD,
            outline=GOLD,
            width=2,
        )

        badge_size = 64
        badge_x = card_left + 28
        badge_y = top + (card_height - badge_size) / 2
        draw.ellipse(
            [badge_x, badge_y, badge_x + badge_size, badge_y + badge_size],
            outline=GOLD,
            width=3,
        )
        letter_w, letter_h = text_size(draw, letter, letter_font)
        draw.text(
            (
                badge_x + (badge_size - letter_w) / 2,
                badge_y + (badge_size - letter_h) / 2 - 4,
            ),
            letter,
            font=letter_font,
            fill=GOLD,
        )

        label_x = badge_x + badge_size + 28
        label_w, label_h = text_size(draw, label, option_font)
        max_label_width = card_right - 36 - label_x
        if label_w > max_label_width:
            raise RuntimeError(f"Option label overflowed the card: {label}")
        draw.text(
            (label_x, top + (card_height - label_h) / 2 - 4),
            label,
            font=option_font,
            fill=CREAM,
        )

    footer_font = load_font(32, bold=True)
    footer_w, footer_h = text_size(draw, FOOTER, footer_font)
    footer_y = HEIGHT - 118
    chevron_gap = 18
    total_w = footer_w + chevron_gap + 28
    footer_x = (WIDTH - total_w) / 2
    draw.text((footer_x, footer_y), FOOTER, font=footer_font, fill=GOLD)
    draw_down_chevron(
        draw,
        int(footer_x + footer_w + chevron_gap + 12),
        int(footer_y + footer_h / 2 + 4),
    )

    hint_font = load_font(22)
    hint = "A  ·  B  ·  C  ·  D"
    hint_w, _ = text_size(draw, hint, hint_font)
    draw.text(((WIDTH - hint_w) / 2, footer_y + 46), hint, font=hint_font, fill=MUTED)

    image.save(OUTPUT, format="JPEG", quality=95, optimize=True, subsampling=0)
    print(f"Wrote {OUTPUT.name} ({WIDTH}x{HEIGHT})")


if __name__ == "__main__":
    main()
