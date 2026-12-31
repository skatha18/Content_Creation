"""Publish a rendered Reel through the existing Instagram Graph API pipeline."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import requests

from config import BASE_URL, env, load_env
from upload_and_post import graph_post, load_credentials

POLL_SECONDS = 10
TIMEOUT_SECONDS = 180


def verify_direct_video(video_url: str) -> None:
    response = requests.get(
        video_url,
        timeout=60,
        headers={"User-Agent": "facebookexternalhit/1.1"},
        allow_redirects=True,
        stream=True,
    )
    chunk = next(response.iter_content(chunk_size=64), b"")
    content_type = (response.headers.get("Content-Type") or "").lower()
    response.close()
    looks_like_mp4 = b"ftyp" in chunk or chunk.startswith(b"\x00\x00")
    if response.status_code != 200 or not chunk or not looks_like_mp4:
        raise RuntimeError(
            f"Hosted URL is not a fetchable MP4 ({response.status_code}, "
            f"{content_type or 'no content-type'}): {video_url}"
        )


def upload_video_to_catbox(video_path: Path) -> str:
    print("  Host: catbox.moe")
    with video_path.open("rb") as handle:
        response = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": (video_path.name, handle, "video/mp4")},
            headers={"User-Agent": "Mozilla/5.0 ChronoQuizUploader/1.0"},
            timeout=120,
        )
    response.raise_for_status()
    video_url = response.text.strip()
    if not video_url.startswith("https://"):
        raise RuntimeError(f"catbox.moe did not return an HTTPS URL: {video_url}")
    verify_direct_video(video_url)
    return video_url


def upload_video_to_envs(video_path: Path) -> str:
    print("  Host: envs.sh")
    with video_path.open("rb") as handle:
        response = requests.post(
            "https://envs.sh",
            files={"file": (video_path.name, handle, "video/mp4")},
            headers={"User-Agent": "curl/8.0"},
            timeout=120,
        )
    response.raise_for_status()
    video_url = response.text.strip()
    if not video_url.startswith("https://"):
        raise RuntimeError(f"envs.sh did not return an HTTPS URL: {video_url}")
    verify_direct_video(video_url)
    return video_url


def upload_video_to_cloudinary(video_path: Path, cloudinary_url: str) -> str:
    from upload_and_post import parse_cloudinary_url
    import hashlib

    api_key, api_secret, cloud_name = parse_cloudinary_url(cloudinary_url)
    timestamp = str(int(time.time()))
    signature = hashlib.sha1(f"timestamp={timestamp}{api_secret}".encode("utf-8")).hexdigest()
    print("  Host: Cloudinary")
    with video_path.open("rb") as handle:
        response = requests.post(
            f"https://api.cloudinary.com/v1_1/{cloud_name}/video/upload",
            data={"api_key": api_key, "timestamp": timestamp, "signature": signature},
            files={"file": (video_path.name, handle, "video/mp4")},
            timeout=180,
        )
    response.raise_for_status()
    payload = response.json()
    video_url = payload.get("secure_url") or payload.get("url")
    if not video_url:
        raise RuntimeError(f"Cloudinary upload did not return a URL: {payload}")
    verify_direct_video(video_url)
    return video_url


def compress_video(video_path: Path) -> Path:
    from render_reel import ffmpeg_exe, run_ffmpeg

    compressed = video_path.with_name(video_path.stem + "_upload.mp4")
    print(f"  Compressing {video_path.name} for upload...")
    run_ffmpeg(
        [
            ffmpeg_exe(),
            "-y",
            "-i",
            str(video_path),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "28",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(compressed),
        ]
    )
    print(f"  Compressed size: {compressed.stat().st_size} bytes")
    return compressed


def host_video(video_path: Path) -> str:
    load_env()
    cloudinary_url = env("CLOUDINARY_URL")
    if cloudinary_url:
        return upload_video_to_cloudinary(video_path, cloudinary_url)

    errors: list[str] = []
    candidates = [video_path]
    if video_path.stat().st_size > 1_500_000:
        candidates.append(compress_video(video_path))

    for candidate in candidates:
        for uploader in (upload_video_to_catbox, upload_video_to_envs):
            try:
                return uploader(candidate)
            except Exception as exc:
                errors.append(f"{uploader.__name__} ({candidate.name}): {exc}")
                print(f"  Host failed: {exc}")
    raise RuntimeError("Could not host a public MP4 URL. " + " | ".join(errors))


def graph_get(path: str, token: str, fields: str) -> dict:
    response = requests.get(
        f"{BASE_URL}/{path}",
        params={"fields": fields, "access_token": token},
        timeout=30,
    )
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text}
    if not response.ok:
        error = body.get("error", {}) if isinstance(body, dict) else {}
        raise RuntimeError(f"Graph API GET failed HTTP {response.status_code}: {error.get('message') or body}")
    return body


def wait_until_finished(creation_id: str, token: str) -> None:
    deadline = time.time() + TIMEOUT_SECONDS
    while time.time() < deadline:
        status = graph_get(creation_id, token, "status_code")
        code = str(status.get("status_code") or "")
        print(f"  Container status: {code or status}")
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Reel container failed with status {code}: {status}")
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"Reel container {creation_id} was not FINISHED within {TIMEOUT_SECONDS} seconds")


def publish_reel(video_path: Path, caption: str) -> str:
    user_id, token = load_credentials()
    print(f"Graph API: {BASE_URL}")
    print(f"Instagram user ID: {user_id}")
    print("Access token: loaded (hidden)")

    print("\n[1/4] Uploading Reel to a public HTTPS host...")
    video_url = host_video(video_path)
    print(f"  Direct video URL: {video_url}")

    print("\n[2/4] Creating Instagram Reels container...")
    container = graph_post(
        f"{user_id}/media",
        token,
        {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
        },
    )
    creation_id = container.get("id")
    if not creation_id:
        raise RuntimeError(f"Media container response missing id: {container}")
    print(f"  creation_id: {creation_id}")

    print("\n[3/4] Polling container status every 10 seconds...")
    wait_until_finished(creation_id, token)

    print("\n[4/4] Publishing the Reel...")
    published = graph_post(
        f"{user_id}/media_publish",
        token,
        {"creation_id": creation_id},
    )
    reel_id = published.get("id")
    if not reel_id:
        raise RuntimeError(f"Publish response missing id: {published}")
    print("\nPublished successfully.")
    print(f"Reel ID: {reel_id}")
    return str(reel_id)


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("preview_reel.mp4")
    caption = sys.argv[2] if len(sys.argv) > 2 else "Daily history trivia from ChronoQuiz."
    publish_reel(path, caption)
