"""Upload first_post.jpg and publish it to Instagram via the Graph API."""

from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
IMAGE_PATH = ROOT / "first_post.jpg"

# Match the existing workspace connection test (test-instagram.js).
GRAPH_BASE_URL = "https://graph.facebook.com"
GRAPH_VERSION = "v21.0"
BASE_URL = f"{GRAPH_BASE_URL}/{GRAPH_VERSION}"

CAPTION = """Which ancient city was buried by the eruption of Mount Vesuvius in 79 AD?

A) Sparta
B) Pompeii
C) Carthage
D) Troy

Drop A, B, C, or D in the comments before the reveal. No spoilers — let's see who really knows their history.

#historytrivia #dailytrivia #chronoquiz #ancientrome #pompeii #vesuvius #historyquiz #learnhistory #worldhistory #trivia
"""


def load_credentials() -> tuple[str, str]:
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / "Config.env", override=False)

    user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not user_id or not token:
        raise SystemExit(
            "Missing IG_USER_ID or IG_ACCESS_TOKEN. "
            "Add them to .env or Config.env in this folder."
        )
    return user_id, token


def parse_cloudinary_url(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "cloudinary" or not parsed.hostname or not parsed.username or not parsed.password:
        raise ValueError("CLOUDINARY_URL must look like cloudinary://API_KEY:API_SECRET@CLOUD_NAME")
    return parsed.username, parsed.password, parsed.hostname


def upload_to_cloudinary(image_path: Path, cloudinary_url: str) -> str:
    api_key, api_secret, cloud_name = parse_cloudinary_url(cloudinary_url)
    timestamp = str(int(time.time()))
    signature = hashlib.sha1(f"timestamp={timestamp}{api_secret}".encode("utf-8")).hexdigest()

    print("  Host: Cloudinary (CLOUDINARY_URL found)")
    with image_path.open("rb") as handle:
        response = requests.post(
            f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload",
            data={
                "api_key": api_key,
                "timestamp": timestamp,
                "signature": signature,
            },
            files={"file": (image_path.name, handle, "image/jpeg")},
            timeout=60,
        )
    response.raise_for_status()
    payload = response.json()
    image_url = payload.get("secure_url") or payload.get("url")
    if not image_url:
        raise RuntimeError(f"Cloudinary upload did not return a URL: {payload}")
    return image_url


def verify_direct_image(image_url: str) -> None:
    response = requests.get(
        image_url,
        timeout=30,
        headers={"User-Agent": "facebookexternalhit/1.1"},
        allow_redirects=True,
    )
    content_type = (response.headers.get("Content-Type") or "").lower()
    if response.status_code != 200 or not response.content.startswith(b"\xff\xd8"):
        raise RuntimeError(
            f"Hosted URL is not a fetchable JPEG ({response.status_code}, "
            f"{content_type or 'no content-type'}, {len(response.content)} bytes): {image_url}"
        )


def upload_to_catbox(image_path: Path) -> str:
    print("  Host: catbox.moe (no extra API keys required)")
    with image_path.open("rb") as handle:
        response = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": (image_path.name, handle, "image/jpeg")},
            headers={"User-Agent": "Mozilla/5.0 ChronoQuizUploader/1.0"},
            timeout=60,
        )
    response.raise_for_status()
    image_url = response.text.strip()
    if not image_url.startswith("https://"):
        raise RuntimeError(f"catbox.moe did not return an HTTPS URL: {image_url}")
    verify_direct_image(image_url)
    return image_url


def upload_to_envs(image_path: Path) -> str:
    print("  Host: envs.sh (fallback public JPEG host)")
    with image_path.open("rb") as handle:
        response = requests.post(
            "https://envs.sh",
            files={"file": (image_path.name, handle, "image/jpeg")},
            headers={"User-Agent": "curl/8.0"},
            timeout=60,
        )
    response.raise_for_status()
    image_url = response.text.strip()
    if not image_url.startswith("https://"):
        raise RuntimeError(f"envs.sh did not return an HTTPS URL: {image_url}")
    verify_direct_image(image_url)
    return image_url


def host_image(image_path: Path) -> str:
    cloudinary_url = os.getenv("CLOUDINARY_URL", "").strip()
    if cloudinary_url:
        image_url = upload_to_cloudinary(image_path, cloudinary_url)
        verify_direct_image(image_url)
        return image_url

    errors: list[str] = []
    for uploader in (upload_to_catbox, upload_to_envs):
        try:
            return uploader(image_path)
        except Exception as exc:
            errors.append(f"{uploader.__name__}: {exc}")
            print(f"  Host failed: {exc}")
    raise RuntimeError("Could not host a public JPEG URL. " + " | ".join(errors))


def graph_post(path: str, token: str, data: dict[str, str]) -> dict:
    payload = dict(data)
    payload["access_token"] = token
    response = requests.post(f"{BASE_URL}/{path}", data=payload, timeout=60)
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text}

    if not response.ok:
        error = body.get("error", {}) if isinstance(body, dict) else {}
        message = error.get("message") or body
        code = error.get("code")
        subcode = error.get("error_subcode")
        raise RuntimeError(
            f"Graph API error HTTP {response.status_code}: {message} "
            f"(code={code}, subcode={subcode})"
        )
    return body


def main() -> None:
    print("ChronoQuiz Instagram publisher")
    print(f"Graph API: {BASE_URL}")

    if not IMAGE_PATH.exists():
        raise SystemExit(f"Missing {IMAGE_PATH.name}. Run generate_card.py first.")

    user_id, token = load_credentials()
    print(f"Instagram user ID: {user_id}")
    print("Access token: loaded (hidden)")

    print("\n[1/4] Uploading first_post.jpg to a public HTTPS host...")
    image_url = host_image(IMAGE_PATH)
    print(f"  Direct image URL: {image_url}")

    print("\n[2/4] Creating Instagram media container...")
    container = graph_post(
        f"{user_id}/media",
        token,
        {
            "image_url": image_url,
            "caption": CAPTION,
        },
    )
    creation_id = container.get("id")
    if not creation_id:
        raise RuntimeError(f"Media container response missing id: {container}")
    print(f"  creation_id: {creation_id}")

    print("\n[3/4] Waiting 5 seconds for Instagram to fetch the image...")
    time.sleep(5)

    print("\n[4/4] Publishing the post...")
    published = graph_post(
        f"{user_id}/media_publish",
        token,
        {"creation_id": creation_id},
    )
    post_id = published.get("id")
    if not post_id:
        raise RuntimeError(f"Publish response missing id: {published}")

    print("\nPublished successfully.")
    print(f"Post ID: {post_id}")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        print(f"\nNetwork error: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"\nPublish failed: {exc}", file=sys.stderr)
        sys.exit(1)
