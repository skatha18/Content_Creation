"""Fetch a portrait background photo or clip for a PatternNote Reel."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFilter

from config import NAVY, OUTPUT_DIR, env, load_env

USER_AGENT = "PatternNoteReelBot/1.0 (faceless psychology pipeline)"
PEXELS_PHOTO_SEARCH = "https://api.pexels.com/v1/search"
PEXELS_VIDEO_SEARCH = "https://api.pexels.com/videos/search"
WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _session().get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with dest.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    handle.write(chunk)
    if dest.stat().st_size < 1024:
        raise RuntimeError(f"Downloaded file is too small: {dest}")
    return dest


def _pick_pexels_video(payload: dict[str, Any]) -> str | None:
    videos = payload.get("videos") or []
    best_url = None
    best_score = -1
    for video in videos:
        for file in video.get("video_files") or []:
            link = file.get("link")
            width = int(file.get("width") or 0)
            height = int(file.get("height") or 0)
            if not link or height < width:
                continue
            score = height * width
            if 720 <= width <= 1440:
                score += 1_000_000
            if score > best_score:
                best_score = score
                best_url = link
    return best_url


def fetch_from_pexels(keyword: str) -> dict[str, str] | None:
    api_key = env("PEXELS_API_KEY")
    if not api_key:
        print("  PEXELS_API_KEY missing; skipping Pexels.")
        return None

    headers = {"Authorization": api_key, "User-Agent": USER_AGENT}
    params = {"query": keyword, "orientation": "portrait", "per_page": 8}

    video_response = requests.get(PEXELS_VIDEO_SEARCH, headers=headers, params=params, timeout=30)
    if video_response.ok:
        video_url = _pick_pexels_video(video_response.json())
        if video_url:
            dest = OUTPUT_DIR / "background.mp4"
            print(f"  Pexels video match for '{keyword}'")
            _download(video_url, dest)
            return {"kind": "video", "path": str(dest), "source": "pexels"}

    photo_response = requests.get(PEXELS_PHOTO_SEARCH, headers=headers, params=params, timeout=30)
    photo_response.raise_for_status()
    photos = photo_response.json().get("photos") or []
    if not photos:
        print(f"  No Pexels match for '{keyword}'")
        return None

    src = photos[0].get("src") or {}
    photo_url = src.get("portrait") or src.get("large2x") or src.get("large") or src.get("original")
    if not photo_url:
        return None
    dest = OUTPUT_DIR / "background.jpg"
    print(f"  Pexels photo match for '{keyword}'")
    _download(photo_url, dest)
    return {"kind": "image", "path": str(dest), "source": "pexels"}


def fetch_from_wikimedia(keyword: str) -> dict[str, str] | None:
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": keyword,
        "gsrnamespace": 6,
        "gsrlimit": 12,
        "prop": "imageinfo",
        "iiprop": "url|mime|size",
        "iiurlwidth": 1600,
    }
    response = _session().get(WIKIMEDIA_API, params=params, timeout=30)
    response.raise_for_status()
    pages = (response.json().get("query") or {}).get("pages") or {}
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = str(info.get("mime") or "")
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        url = info.get("thumburl") or info.get("url")
        if not url:
            continue
        suffix = ".png" if mime == "image/png" else ".jpg"
        dest = OUTPUT_DIR / f"background{suffix}"
        print(f"  Wikimedia match for '{keyword}'")
        last_error = None
        for attempt in range(3):
            try:
                _download(url, dest)
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                time.sleep(1.5 * (attempt + 1))
        if last_error:
            continue
        if dest.suffix.lower() != ".jpg":
            converted = OUTPUT_DIR / "background.jpg"
            Image.open(dest).convert("RGB").save(converted, format="JPEG", quality=92)
            dest = converted
        return {"kind": "image", "path": str(dest), "source": "wikimedia"}
    print(f"  No Wikimedia match for '{keyword}'")
    return None


def make_navy_fallback() -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUTPUT_DIR / "background.jpg"
    image = Image.new("RGB", (1080, 1920), NAVY)
    overlay = Image.new("RGB", image.size, NAVY)
    draw = ImageDraw.Draw(overlay)
    seed = int(hashlib.sha1(NAVY.encode("utf-8")).hexdigest()[:8], 16)
    for i in range(180):
        x = (seed * (i + 3) * 17) % 1080
        y = (seed * (i + 7) * 29) % 1920
        shade = 18 + (i * 13) % 22
        draw.ellipse([x, y, x + 90, y + 90], fill=(shade, shade + 4, shade + 12))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=18))
    image = Image.blend(image, overlay, 0.35)
    image.save(dest, format="JPEG", quality=92)
    print("  Using textured navy fallback background.")
    return {"kind": "image", "path": str(dest), "source": "fallback"}


def fetch_visual(visual_keyword: str) -> dict[str, str]:
    load_env()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    keyword = visual_keyword.strip() or "cinematic night scene"

    try:
        pexels = fetch_from_pexels(keyword)
        if pexels:
            return pexels
    except Exception as exc:
        print(f"  Pexels fetch failed: {exc}")

    try:
        wiki = fetch_from_wikimedia(keyword)
        if wiki:
            return wiki
        short_keyword = " ".join(keyword.split()[:2])
        if short_keyword and short_keyword != keyword:
            wiki = fetch_from_wikimedia(short_keyword)
            if wiki:
                return wiki
    except Exception as exc:
        print(f"  Wikimedia fetch failed: {exc}")

    return make_navy_fallback()


if __name__ == "__main__":
    print(fetch_visual("foggy bathroom mirror"))
