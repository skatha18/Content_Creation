"""Publish queued text Reels and carousels, and report their insights.

  python publish_text_posts.py plan                 show the next batch
  python publish_text_posts.py publish [--count 4]  publish today's batch
  python publish_text_posts.py publish --next       publish one post of today's batch
  python publish_text_posts.py publish3d NAME       publish one 3D video
  python publish_text_posts.py publishstories       publish the story carousels
  python publish_text_posts.py insights             collect and compare results

Each day's batch is split evenly between Reels and carousels. Published posts
are recorded in test_log.json and are never published twice.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from config import GRAPH_BASE_URL, OUTPUT_DIR, ROOT
from publish_reel import host_video
from upload_and_post import host_image, load_credentials, verify_direct_image

API = f"{GRAPH_BASE_URL}/v25.0"
MANIFEST = OUTPUT_DIR / "text_posts" / "manifest.json"
LOG = ROOT / "test_log.json"
REPORT = OUTPUT_DIR / "text_posts" / "insights.json"
LOCK = OUTPUT_DIR / "text_posts" / ".publish.lock"
PER_DAY = 4

COMMON = ["views", "reach", "likes", "comments", "saved", "shares", "total_interactions"]
METRICS = {
    "reel": COMMON + ["ig_reels_avg_watch_time", "reels_skip_rate"],
    "carousel": COMMON + ["follows", "profile_visits"],
}
METRICS["3d_reel"] = METRICS["reel"]
METRICS["story_carousel"] = METRICS["carousel"]
CAROUSEL_FORMATS = {"carousel", "story_carousel"}


class GraphError(RuntimeError):
    pass


def graph(method: str, path: str, **params) -> dict:
    _, token = load_credentials()
    kw = {"params": params} if method == "GET" else {"data": params}
    r = requests.request(method, f"{API}/{path}", headers={"Authorization": f"Bearer {token}"}, timeout=90, **kw)
    try:
        body = r.json()
    except ValueError:
        raise GraphError(f"HTTP {r.status_code}: {r.text[:200]}")
    if not r.ok or "error" in body:
        e = body.get("error", {})
        raise GraphError(f"HTTP {r.status_code}: {e.get('message')} {e.get('error_user_msg', '')} "
                         f"(code={e.get('code')}, subcode={e.get('error_subcode')})")
    return body


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def next_batch(manifest: list, log: list, count: int) -> list:
    """Pick remaining posts for today, alternating formats and spreading niches."""
    done = {e["id"] for e in log}
    log = [e for e in log if e["format"] != "3d_reel"]  # 3D tests sit outside the daily batch
    picked = [e for e in log if e["day"] == today()]
    queue = [p for p in manifest if p["id"] not in done]
    batch = []
    while queue and len(picked) < count:
        # Alternate which format opens each day so neither always gets the first slot.
        days = sorted({e["day"] for e in log} - {today()})
        last = picked[-1] if picked else {"format": "reel" if len(days) % 2 else "carousel"}

        def rank(p):
            same_fmt = sum(e["format"] == p["format"] for e in picked)
            same_niche = sum(e["niche"] == p["niche"] for e in picked)
            repeat = bool(last and last["format"] == p["format"])
            twin = sum(e["niche"] == p["niche"] and e["format"] == p["format"] for e in picked)
            history = sum(e["niche"] == p["niche"] and e["format"] == p["format"] for e in log)
            return (same_fmt, repeat, twin, same_niche, history)

        choice = min(queue, key=rank)
        queue.remove(choice)
        picked.append(choice)
        batch.append(choice)
    return batch


def wait_ready(container: str, timeout: int = 300) -> None:
    end = time.time() + timeout
    while time.time() < end:
        s = graph("GET", container, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            return
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise GraphError(f"Container {container} failed: {s}")
        time.sleep(5)
    raise TimeoutError(f"Container {container} not ready after {timeout}s")


def host_slide(path: Path) -> str:
    try:
        return host_image(path)
    except RuntimeError as first:
        print("  Host: litterbox.catbox.moe")
        with path.open("rb") as fh:
            r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php",
                              data={"reqtype": "fileupload", "time": "24h"},
                              files={"fileToUpload": (path.name, fh, "image/jpeg")},
                              headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        url = r.text.strip()
        if not url.startswith("https://"):
            raise RuntimeError(f"{first} | litterbox: {url[:100]}")
        verify_direct_image(url)
        return url


def retry(fn, tries=3):
    for i in range(tries):
        try:
            return fn()
        except (GraphError, RuntimeError, requests.RequestException) as exc:
            if i == tries - 1:
                raise
            print(f"  Retrying after: {exc}")
            time.sleep(10)


def direct_upload(user: str, path: Path, params: dict) -> str:
    """Send the video straight to Meta, with no third-party host."""
    _, token = load_credentials()
    c = graph("POST", f"{user}/media", upload_type="resumable", **params)
    data = path.read_bytes()
    r = requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v25.0/{c['id']}", data=data,
                      headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))},
                      timeout=300)
    if not r.ok:
        raise GraphError(f"Direct upload failed HTTP {r.status_code}: {r.text[:200]}")
    wait_ready(c["id"])
    return c["id"]


def reel_container(user: str, post: dict) -> str:
    if post["format"] == "3d_reel":
        base = {"media_type": "REELS", "caption": post["caption"], "share_to_feed": "true",
                "thumb_offset": str(post.get("thumb_offset", 0))}
        try:
            return direct_upload(user, Path(post["files"][0]), base)
        except (GraphError, TimeoutError, requests.RequestException) as exc:
            print(f"  {exc}; falling back to hosted upload")
            cid = graph("POST", f"{user}/media", video_url=host_video(Path(post["files"][0])), **base)["id"]
            wait_ready(cid)
            return cid
    params = {"media_type": "REELS", "video_url": host_video(Path(post["files"][0])),
              "caption": post["caption"], "share_to_feed": "true"}
    if post.get("audio"):
        params["audio_configuration"] = json.dumps(
            {"audio_id": post["audio"]["audio_id"], "audio_volume": 100, "video_volume": 1})
    cid = graph("POST", f"{user}/media", **params)["id"]
    wait_ready(cid)
    return cid


def carousel_container(user: str, post: dict) -> str:
    children = []
    for f in post["files"]:
        def child():
            cid = graph("POST", f"{user}/media", image_url=host_slide(Path(f)), is_carousel_item="true")["id"]
            wait_ready(cid, 120)
            return cid
        children.append(retry(child))
    cid = graph("POST", f"{user}/media", media_type="CAROUSEL", children=",".join(children),
                caption=post["caption"])["id"]
    wait_ready(cid, 120)
    return cid


def find_live(user: str, caption: str) -> dict | None:
    for m in graph("GET", f"{user}/media", fields="id,caption,permalink,timestamp", limit=25).get("data", []):
        if (m.get("caption") or "").strip() == caption.strip():
            return m
    return None


def publish_one(user: str, post: dict, log: list) -> dict:
    entry = {k: post[k] for k in ("id", "format", "niche", "title")}
    entry["day"] = today()
    live = find_live(user, post["caption"])
    if live:
        media_id = live["id"]
    else:
        cid = carousel_container(user, post) if post["format"] in CAROUSEL_FORMATS else retry(lambda: reel_container(user, post), 2)
        try:
            media_id = graph("POST", f"{user}/media_publish", creation_id=cid)["id"]
        except (GraphError, requests.RequestException):
            time.sleep(15)
            live = find_live(user, post["caption"])
            if not live:
                raise
            media_id = live["id"]
    entry.update(media_id=media_id, published_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    log.append(entry)
    save(LOG, log)
    try:
        info = graph("GET", media_id, fields="permalink,media_type,media_audio_type")
        entry["permalink"] = info.get("permalink")
        if post["format"] not in CAROUSEL_FORMATS:
            entry["audio_type"] = info.get("media_audio_type")
        save(LOG, log)
    except (GraphError, requests.RequestException) as exc:
        print(f"  Could not read details: {exc}")
    return entry


def cmd_publish(args) -> None:
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        if time.time() - LOCK.stat().st_mtime < 3600:
            sys.exit("Another publish run is active.")
        LOCK.unlink()
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL)
    os.close(fd)
    try:
        user, _ = load_credentials()
        log = load(LOG, [])
        batch = next_batch(load(MANIFEST, []), log, args.count)
        if args.next:
            batch = batch[:1]
        if not batch:
            print("Nothing to publish: today's batch is done or the queue is empty.")
            return
        for post in batch:
            print(f"Publishing {post['id']}: {post['title']}", flush=True)
            e = publish_one(user, post, log)
            print(f"  Live: {e.get('permalink')} {e.get('audio_type', '')}", flush=True)
            if post["format"] == "reel" and post.get("audio") and e.get("audio_type") != "MUSIC":
                sys.exit("Music was not attached to this Reel. Stopping so the rest are not published silent.")
    finally:
        LOCK.unlink(missing_ok=True)


def cmd_plan(args) -> None:
    log, manifest = load(LOG, []), load(MANIFEST, [])
    batch = next_batch(manifest, log, args.count)
    for p in batch:
        print(f"{p['format']:9} {p['niche']:11} {p['title']}")
    done = {e["id"] for e in log}
    print(f"{len(log)} published, {sum(p['id'] not in done for p in manifest)} queued.")


def cmd_publishstories(args) -> None:
    """Publish the rendered founder-story carousels."""
    manifest = load(OUTPUT_DIR / "story_carousels" / "manifest.json", [])
    if not manifest:
        sys.exit("No story carousels rendered.")
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        if time.time() - LOCK.stat().st_mtime < 3600:
            sys.exit("Another publish run is active.")
        LOCK.unlink()
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL)
    os.close(fd)
    try:
        user, _ = load_credentials()
        log = load(LOG, [])
        done = {e["id"] for e in log}
        todo = [p for p in manifest if p["id"] not in done]
        if not todo:
            print("Story carousels are already published.")
            return
        for post in todo:
            print(f"Publishing {post['id']}: {post['title']}", flush=True)
            e = publish_one(user, post, log)
            print(f"  Live: {e.get('permalink')}", flush=True)
    finally:
        LOCK.unlink(missing_ok=True)


def cmd_publish3d(args) -> None:
    """Publish one 3D video described by output/diy3d/<name>/post.json."""
    folder = OUTPUT_DIR / "diy3d" / args.name
    post = load(folder / "post.json", None)
    if not post:
        sys.exit(f"Missing {folder / 'post.json'}")
    log = load(LOG, [])
    if any(e["id"] == args.name for e in log):
        sys.exit(f"{args.name} is already published.")
    post.update(id=args.name, format="3d_reel", files=[str(folder / f"{args.name}.mp4")])
    user, _ = load_credentials()
    e = publish_one(user, post, log)
    print(f"Live: {e.get('permalink')}")


def fetch_metrics(entry: dict) -> dict:
    names = METRICS[entry["format"]]

    def get(ms):
        data = graph("GET", f"{entry['media_id']}/insights", metric=",".join(ms)).get("data", [])
        return {d["name"]: d["values"][0]["value"] for d in data}

    try:
        return get(names)
    except GraphError:
        out = {}
        for m in names:
            try:
                out.update(get([m]))
            except GraphError:
                pass
        return out


def cmd_insights(args) -> None:
    user, _ = load_credentials()
    log = load(LOG, [])
    now = datetime.now(timezone.utc)
    rows = []
    for e in log:
        age = (now - datetime.fromisoformat(e["published_at"])).total_seconds() / 3600
        rows.append({**e, "age_hours": round(age, 1), **fetch_metrics(e)})

    def group(key):
        out = {}
        for val in sorted({r[key] for r in rows}):
            g = [r for r in rows if r[key] == val]
            s = {"posts": len(g)}
            for m in METRICS["reel"] + ["follows", "profile_visits"]:
                vals = [r[m] for r in g if m in r]
                if vals:
                    s[f"median_{m}"] = statistics.median(vals)
                    if m not in ("ig_reels_avg_watch_time", "reels_skip_rate"):
                        s[f"total_{m}"] = sum(vals)
            out[val] = s
        return out

    report = {"collected_at": now.isoformat(timespec="seconds"),
              "followers": graph("GET", user, fields="followers_count").get("followers_count"),
              "by_format": group("format"), "by_niche": group("niche"), "posts": rows}
    save(REPORT, report)
    print(f"Followers: {report['followers']}")
    print(f"{'post':26}{'hrs':>6}{'views':>7}{'reach':>7}{'likes':>7}{'saves':>7}{'shares':>7}{'watch s':>9}{'skip%':>7}")
    for r in rows:
        w = f"{r['ig_reels_avg_watch_time'] / 1000:.1f}" if "ig_reels_avg_watch_time" in r else "-"
        print(f"{r['id']:26}{r['age_hours']:>6}{r.get('views', '-'):>7}{r.get('reach', '-'):>7}{r.get('likes', '-'):>7}"
              f"{r.get('saved', '-'):>7}{r.get('shares', '-'):>7}{w:>9}{r.get('reels_skip_rate', '-'):>7}")
    for kind in ("by_format", "by_niche"):
        for k, s in report[kind].items():
            print(f"{k:12} posts={s['posts']} median reach={s.get('median_reach', '-')} "
                  f"saves={s.get('total_saved', '-')} shares={s.get('total_shares', '-')}")
    print(f"Saved to {REPORT}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "publish", "publish3d", "publishstories", "insights"])
    ap.add_argument("name", nargs="?", default="", help="3D video folder name for publish3d")
    ap.add_argument("--count", type=int, default=PER_DAY, choices=range(1, 6), help="posts per day (default 4, max 5)")
    ap.add_argument("--next", action="store_true", help="publish only the next post of today's batch")
    args = ap.parse_args()
    {"plan": cmd_plan, "publish": cmd_publish, "publish3d": cmd_publish3d,
     "publishstories": cmd_publishstories, "insights": cmd_insights}[args.command](args)


if __name__ == "__main__":
    main()
