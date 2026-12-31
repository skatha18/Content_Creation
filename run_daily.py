"""Research today's niches, then render and optionally publish one Reel per niche."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from config import OUTPUT_DIR, PREVIEW_DIR, PREVIEW_REEL
from fetch_visual import fetch_visual
from post_ai import generate_post
from publish_reel import publish_reel
from render_reel import render_reel
from research_ig import research_today


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Multi-niche daily Instagram Reel pipeline")
    parser.add_argument("--dry-run", action="store_true", help="Research and render locally without posting")
    parser.add_argument("--limit", type=int, default=10, help="Maximum niches/posts for this run")
    parser.add_argument(
        "--preview-count",
        type=int,
        default=3,
        help="How many Reels to render during a dry run",
    )
    return parser.parse_args()


def slug(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")


def main() -> None:
    args = parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    print("Multi-niche daily Reel pipeline")
    print("Mode:", "dry-run" if args.dry_run else "publish")

    print("\n[1/4] Researching today's niches...")
    report = research_today(max_posts=args.limit)
    niches = report.get("selected_niches") or []
    if not niches:
        raise RuntimeError("Research returned no niches for today.")

    render_count = min(len(niches), args.preview_count if args.dry_run else len(niches))
    rendered: list[dict] = []

    for index, niche_info in enumerate(niches[:render_count], start=1):
        niche = niche_info["niche"]
        print(f"\n[{index}/{render_count}] Building Reel for: {niche}")
        post = generate_post(niche)
        post["badge"] = niche_info.get("label") or niche
        post_path = OUTPUT_DIR / f"post_{index:02d}_{slug(niche)}.json"
        post_path.write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  Hook: {post['hook']}")

        visual = fetch_visual(post["visual_keyword"])
        print(f"  Visual: {visual['source']} ({visual['kind']})")

        if args.dry_run:
            output_path = PREVIEW_DIR / f"preview_{index:02d}_{slug(niche)}.mp4"
        else:
            output_path = OUTPUT_DIR / f"daily_{index:02d}_{slug(niche)}.mp4"
        render_reel(post, visual, output_path)
        rendered.append({"niche": niche, "path": str(output_path), "caption": post["caption_with_hashtags"]})

        if index == 1:
            PREVIEW_REEL.write_bytes(Path(output_path).read_bytes())

    if args.dry_run:
        print("\nDry run complete.")
        print(f"  Research selected {len(niches)} niche(s).")
        print(f"  Rendered {len(rendered)} preview Reel(s) in {PREVIEW_DIR}")
        print(f"  First preview copied to {PREVIEW_REEL}")
        print("Instagram publish skipped.")
        return

    print("\n[4/4] Publishing today's Reels...")
    for item in rendered:
        print(f"\nPublishing {item['niche']}...")
        reel_id = publish_reel(Path(item["path"]), item["caption"])
        item["reel_id"] = reel_id

    summary_path = OUTPUT_DIR / "publish_summary.json"
    summary_path.write_text(json.dumps(rendered, indent=2) + "\n", encoding="utf-8")
    print(f"\nPublished {len(rendered)} Reel(s). Summary: {summary_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nPipeline failed: {exc}", file=sys.stderr)
        sys.exit(1)
