"""Render a 1080x1920 PatternNote Reel with Ken Burns motion and voiceover."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import edge_tts
import imageio.v2 as imageio
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from config import CREAM, GOLD, NAVY, OUTPUT_DIR, ROOT

WIDTH = 1080
HEIGHT = 1920
FPS = 30
VOICE = "en-US-ChristopherNeural"
NAVY_RGB = (18, 22, 34)
GOLD_RGB = (212, 175, 55)
CREAM_RGB = (246, 241, 231)


def load_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont:
    if serif and bold:
        names = ("georgiab.ttf", "timesbd.ttf", "palab.ttf")
    elif serif:
        names = ("georgia.ttf", "times.ttf", "pala.ttf")
    elif bold:
        names = ("segoeuib.ttf", "calibrib.ttf", "arialbd.ttf")
    else:
        names = ("segoeui.ttf", "calibri.ttf", "arial.ttf")
    for name in names:
        path = Path(r"C:\Windows\Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines = [words[0]]
    for word in words[1:]:
        trial = f"{lines[-1]} {word}"
        if text_size(draw, trial, font)[0] <= max_width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str]) -> None:
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-2000:] or "ffmpeg failed")


async def _save_tts(text: str, dest: Path) -> None:
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(str(dest))


def audio_duration(path: Path) -> float:
    result = subprocess.run(
        [ffmpeg_exe(), "-i", str(path)],
        capture_output=True,
        text=True,
    )
    for line in (result.stderr or "").splitlines():
        if "Duration:" in line:
            stamp = line.split("Duration:")[1].split(",")[0].strip()
            hours, minutes, seconds = stamp.split(":")
            duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            if duration > 0:
                return duration
    raise RuntimeError(f"Could not read audio duration for {path}")


def generate_voiceover(script: str, dest: Path) -> float:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    spoken = script.replace("[PAUSE]", " ").strip()
    if not spoken:
        raise RuntimeError("voiceover_script is empty")
    asyncio.run(_save_tts(spoken, dest))
    duration = audio_duration(dest)
    if duration > 22.4:
        speed = min(max(duration / 20.5, 1.01), 1.35)
        print(f"  Voiceover is {duration:.2f}s; speeding up by {speed:.2f}x to fit the Reel.")
        sped = dest.with_name("voiceover_fast.mp3")
        run_ffmpeg(
            [
                ffmpeg_exe(),
                "-y",
                "-i",
                str(dest),
                "-filter:a",
                f"atempo={speed:.3f}",
                str(sped),
            ]
        )
        dest.write_bytes(sped.read_bytes())
        duration = audio_duration(dest)
    return duration


def cover_frame(image: Image.Image, zoom: float) -> Image.Image:
    src_w, src_h = image.size
    scale = max(WIDTH / src_w, HEIGHT / src_h) * zoom
    new_size = (max(WIDTH, int(src_w * scale)), max(HEIGHT, int(src_h * scale)))
    resized = image.resize(new_size, Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = (resized.height - HEIGHT) // 2
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def load_background_source(visual: dict[str, str]) -> tuple[str, Image.Image | list[Image.Image]]:
    path = Path(visual["path"])
    if visual.get("kind") == "video" and path.exists():
        reader = imageio.get_reader(str(path), format="FFMPEG")
        raw_frames: list[Image.Image] = []
        try:
            for frame in reader:
                raw_frames.append(Image.fromarray(frame).convert("RGB"))
                if len(raw_frames) >= FPS * 8:
                    break
        finally:
            reader.close()
        if raw_frames:
            return "video", raw_frames
    return "image", Image.open(path).convert("RGB")


def background_at(source_kind: str, source: Image.Image | list[Image.Image], index: int, frame_count: int) -> Image.Image:
    zoom = 1.0 + 0.08 * (index / max(frame_count - 1, 1))
    if source_kind == "video":
        frames = source  # type: ignore[assignment]
        image = frames[index % len(frames)]
    else:
        image = source  # type: ignore[assignment]
    return cover_frame(image, zoom)


def apply_navy_tint(frame: Image.Image) -> Image.Image:
    tinted = ImageEnhance.Brightness(frame).enhance(0.55)
    overlay = Image.new("RGB", frame.size, NAVY_RGB)
    return Image.blend(tinted, overlay, 0.75)


def draw_centered_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    top: int,
    fill: tuple[int, int, int, int] | tuple[int, int, int],
    gap: int = 12,
) -> int:
    y = top
    for line in lines:
        width, height = text_size(draw, line, font)
        draw.text(((WIDTH - width) / 2, y), line, font=font, fill=fill)
        y += height + gap
    return y


def draw_card(draw: ImageDraw.ImageDraw, top: int, height: int) -> None:
    draw.rounded_rectangle(
        [70, top, WIDTH - 70, top + height],
        radius=28,
        fill=(*NAVY_RGB, 230),
        outline=(*GOLD_RGB, 255),
        width=3,
    )


def build_ui_overlay(pattern: dict, phase: str) -> Image.Image:
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    badge_font = load_font(28, bold=True)
    hook_font = load_font(56, bold=True, serif=True)
    body_font = load_font(36, serif=True)
    label_font = load_font(26, bold=True)
    move_font = load_font(38, bold=True)

    badge = str(pattern.get("badge") or pattern.get("niche") or "DAILY NOTE").upper()[:22]
    badge_w, badge_h = text_size(draw, badge, badge_font)
    pill_w, pill_h = badge_w + 56, badge_h + 26
    pill_x = (WIDTH - pill_w) / 2
    pill_y = 140
    draw.rounded_rectangle(
        [pill_x, pill_y, pill_x + pill_w, pill_y + pill_h],
        radius=pill_h / 2,
        fill=(*GOLD_RGB, 255),
    )
    draw.text((pill_x + 28, pill_y + 10), badge, font=badge_font, fill=NAVY_RGB)

    hook_lines = wrap_text(draw, pattern["hook"], hook_font, WIDTH - 140)
    y = int(pill_y + pill_h + 56)
    y = draw_centered_lines(draw, hook_lines, hook_font, y, (*CREAM_RGB, 255), gap=14)

    if phase == "hook":
        scene_lines = wrap_text(draw, pattern["scene"], body_font, WIDTH - 180)
        card_h = 80 + len(scene_lines) * 48
        card_top = min(max(y + 80, 980), HEIGHT - card_h - 180)
        draw_card(draw, card_top, card_h)
        draw_centered_lines(draw, scene_lines, body_font, card_top + 36, (*CREAM_RGB, 255), gap=12)
    elif phase == "pattern":
        name = pattern["pattern_name"].upper()
        name_w, name_h = text_size(draw, name, label_font)
        draw.rounded_rectangle(
            [(WIDTH - name_w) / 2 - 24, y + 36, (WIDTH + name_w) / 2 + 24, y + 36 + name_h + 22],
            radius=20,
            fill=(*GOLD_RGB, 255),
        )
        draw.text(((WIDTH - name_w) / 2, y + 44), name, font=label_font, fill=NAVY_RGB)
        mech_lines = wrap_text(draw, pattern["mechanism"], body_font, WIDTH - 180)
        card_h = 80 + len(mech_lines) * 48
        card_top = HEIGHT - card_h - 220
        draw_card(draw, card_top, card_h)
        draw_centered_lines(draw, mech_lines, body_font, card_top + 36, (*GOLD_RGB, 255), gap=12)
    else:
        move_lines = wrap_text(draw, pattern["usable_move"], move_font, WIDTH - 180)
        card_h = 120 + len(move_lines) * 50
        card_top = HEIGHT - card_h - 240
        draw_card(draw, card_top, card_h)
        label = "ONE MOVE"
        label_w, _ = text_size(draw, label, label_font)
        draw.text(((WIDTH - label_w) / 2, card_top + 28), label, font=label_font, fill=(*GOLD_RGB, 255))
        draw_centered_lines(draw, move_lines, move_font, card_top + 74, (*CREAM_RGB, 255), gap=12)
        save = "SAVE THIS FOR NEXT TIME"
        save_w, _ = text_size(draw, save, label_font)
        draw.text(((WIDTH - save_w) / 2, HEIGHT - 150), save, font=label_font, fill=(*GOLD_RGB, 255))

    return canvas


def phase_for_time(t: float, duration: float) -> str:
    pattern_at = min(8.0, duration * 0.40)
    move_at = min(14.0, duration * 0.70)
    if t >= move_at:
        return "move"
    if t >= pattern_at:
        return "pattern"
    return "hook"


def render_reel(pattern: dict, visual: dict[str, str], output_path: Path, voice_path: Path | None = None) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    voice_path = voice_path or (OUTPUT_DIR / "voiceover.mp3")
    print("  Generating ChristopherNeural voiceover...")
    duration = generate_voiceover(pattern["voiceover_script"], voice_path)
    duration = max(duration, 16.0)
    frame_count = int(round(duration * FPS))
    print(f"  Voiceover duration: {duration:.2f}s | frames: {frame_count}")

    print("  Building Ken Burns background...")
    source_kind, source = load_background_source(visual)
    overlays = {
        "hook": build_ui_overlay(pattern, "hook"),
        "pattern": build_ui_overlay(pattern, "pattern"),
        "move": build_ui_overlay(pattern, "move"),
    }

    silent_video = OUTPUT_DIR / "reel_silent.mp4"
    writer = imageio.get_writer(
        str(silent_video),
        fps=FPS,
        codec="libx264",
        quality=5,
        pixelformat="yuv420p",
        macro_block_size=1,
        ffmpeg_log_level="error",
    )
    try:
        for index in range(frame_count):
            t = index / FPS
            background = background_at(source_kind, source, index, frame_count)
            frame = apply_navy_tint(background).convert("RGBA")
            frame = Image.alpha_composite(frame, overlays[phase_for_time(t, duration)]).convert("RGB")
            writer.append_data(np.asarray(frame))
            if index % 60 == 0:
                print(f"  Rendered frame {index + 1}/{frame_count}")
    finally:
        writer.close()

    output_path = Path(output_path)
    run_ffmpeg(
        [
            ffmpeg_exe(),
            "-y",
            "-i",
            str(silent_video),
            "-i",
            str(voice_path),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    print(f"  Wrote {output_path}")
    return output_path


if __name__ == "__main__":
    from fetch_visual import fetch_visual
    from pattern_ai import generate_pattern

    item = generate_pattern()
    visual = fetch_visual(item["visual_keyword"])
    render_reel(item, visual, ROOT / "preview_reel.mp4")
