"""Research today's niches from Instagram account data and available public signals."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import requests

from config import BASE_URL, OUTPUT_DIR, RESEARCH_LOG, load_env
from upload_and_post import load_credentials

CANDIDATE_NICHES = [
    {"niche": "practical psychology", "hashtag": "psychologyfacts", "label": "PSYCHOLOGY"},
    {"niche": "money habits", "hashtag": "moneytips", "label": "MONEY"},
    {"niche": "how things work", "hashtag": "howthingswork", "label": "HOW IT WORKS"},
    {"niche": "history moments", "hashtag": "historyfacts", "label": "HISTORY"},
    {"niche": "science surprises", "hashtag": "sciencefacts", "label": "SCIENCE"},
    {"niche": "career scripts", "hashtag": "careertips", "label": "CAREER"},
    {"niche": "geography mysteries", "hashtag": "geography", "label": "GEOGRAPHY"},
    {"niche": "myth vs fact", "hashtag": "mythvsfact", "label": "MYTH VS FACT"},
    {"niche": "productivity cues", "hashtag": "productivity", "label": "PRODUCTIVITY"},
    {"niche": "relationship patterns", "hashtag": "relationshipadvice", "label": "RELATIONSHIPS"},
]


def graph_get(path: str, token: str, **params: Any) -> tuple[int, dict[str, Any]]:
    query = dict(params)
    query["access_token"] = token
    response = requests.get(f"{BASE_URL}/{path}", params=query, timeout=30)
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text}
    return response.status_code, body if isinstance(body, dict) else {"raw": body}


def error_message(body: dict[str, Any]) -> str:
    error = body.get("error") or {}
    return str(error.get("message") or body)


def infer_niche(caption: str) -> str | None:
    text = (caption or "").lower()
    mapping = {
        "practical psychology": ("psychology", "overthinking", "habit", "brain"),
        "money habits": ("money", "save", "budget", "spend"),
        "how things work": ("how it works", "explained", "mechanism"),
        "history moments": ("history", "ancient", "trivia", "century"),
        "science surprises": ("science", "physics", "space"),
        "career scripts": ("career", "job", "workplace"),
        "geography mysteries": ("country", "map", "border", "city"),
        "myth vs fact": ("myth", "fact", "actually"),
        "productivity cues": ("focus", "productivity", "deep work"),
        "relationship patterns": ("relationship", "text", "reply"),
    }
    for niche, needles in mapping.items():
        if any(needle in text for needle in needles):
            return niche
    return None


def collect_own_account(user_id: str, token: str) -> dict[str, Any]:
    status, profile = graph_get(
        user_id,
        token,
        fields="id,username,followers_count,media_count",
    )
    media_status, media = graph_get(
        f"{user_id}/media",
        token,
        fields="id,caption,media_type,timestamp,like_count,comments_count,permalink",
        limit=25,
    )
    insights_status, insights = graph_get(
        f"{user_id}/insights",
        token,
        metric="reach,profile_views",
        period="day",
    )
    limit_status, publishing = graph_get(
        f"{user_id}/content_publishing_limit",
        token,
        fields="quota_usage,config",
    )

    posts = media.get("data") or [] if media_status == 200 else []
    scored_posts = []
    niche_scores: dict[str, float] = {}
    for post in posts:
        likes = int(post.get("like_count") or 0)
        comments = int(post.get("comments_count") or 0)
        score = likes + comments * 2
        niche = infer_niche(post.get("caption") or "")
        scored_posts.append(
            {
                "id": post.get("id"),
                "media_type": post.get("media_type"),
                "likes": likes,
                "comments": comments,
                "score": score,
                "niche": niche,
                "permalink": post.get("permalink"),
            }
        )
        if niche:
            niche_scores[niche] = niche_scores.get(niche, 0) + score

    quota = {}
    if limit_status == 200:
        quota = (publishing.get("data") or [{}])[0]

    return {
        "ok": status == 200,
        "profile": profile if status == 200 else {"error": error_message(profile)},
        "posts": scored_posts,
        "niche_scores": niche_scores,
        "insights_ok": insights_status == 200,
        "insights_error": None if insights_status == 200 else error_message(insights),
        "publishing_limit": quota,
        "publishing_limit_error": None if limit_status == 200 else error_message(publishing),
    }


def probe_hashtag(user_id: str, token: str, hashtag: str) -> dict[str, Any]:
    status, body = graph_get("ig_hashtag_search", token, user_id=user_id, q=hashtag)
    if status != 200:
        return {"hashtag": hashtag, "ok": False, "error": error_message(body)}

    hashtag_id = ((body.get("data") or [{}])[0]).get("id")
    if not hashtag_id:
        return {"hashtag": hashtag, "ok": False, "error": "No hashtag id returned"}

    top_status, top = graph_get(
        f"{hashtag_id}/top_media",
        token,
        user_id=user_id,
        fields="id,caption,like_count,comments_count,media_type,timestamp",
        limit=10,
    )
    if top_status != 200:
        return {"hashtag": hashtag, "ok": False, "hashtag_id": hashtag_id, "error": error_message(top)}

    items = top.get("data") or []
    scores = [int(item.get("like_count") or 0) + int(item.get("comments_count") or 0) * 2 for item in items]
    avg = sum(scores) / len(scores) if scores else 0
    return {
        "hashtag": hashtag,
        "ok": True,
        "hashtag_id": hashtag_id,
        "sample_size": len(items),
        "avg_engagement": round(avg, 2),
        "top_engagement": max(scores) if scores else 0,
    }


def remaining_quota(account: dict[str, Any]) -> int:
    quota = account.get("publishing_limit") or {}
    config = quota.get("config") or {}
    total = int(config.get("quota_total") or 100)
    usage = int(quota.get("quota_usage") or 0)
    return max(total - usage, 0)


def select_niches(account: dict[str, Any], hashtag_results: list[dict[str, Any]], max_posts: int) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    own_scores = account.get("niche_scores") or {}
    hashtag_ok = any(item.get("ok") for item in hashtag_results)
    by_tag = {item["hashtag"]: item for item in hashtag_results}

    for candidate in CANDIDATE_NICHES:
        own = float(own_scores.get(candidate["niche"], 0))
        tag = by_tag.get(candidate["hashtag"]) or {}
        public = float(tag.get("avg_engagement") or 0) if tag.get("ok") else 0
        # Prefer niches already working on this page, then public hashtag heat.
        score = own * 3 + public
        scored.append({**candidate, "score": round(score, 2), "own_score": own, "public_score": public})

    scored.sort(key=lambda item: item["score"], reverse=True)

    if hashtag_ok:
        viral = [item for item in scored if item["public_score"] > 0 or item["own_score"] > 0]
        chosen = viral or scored
        mode_note = "Selected from live Instagram hashtag and own-account signals."
    else:
        # No public Instagram firehose yet: keep a full daily slate from the watchlist,
        # ordered by any own-account signal first.
        chosen = scored
        mode_note = (
            "Instagram public hashtag research is blocked for this app, "
            "so today's slate uses the watchlist plus this page's own post scores."
        )

    limit = max(1, min(max_posts, remaining_quota(account) or max_posts, 10))
    selected = chosen[:limit]
    for item in selected:
        item["selection_note"] = mode_note
    return selected


def research_today(max_posts: int = 10) -> dict[str, Any]:
    load_env()
    user_id, token = load_credentials()
    print("  Collecting this page's Instagram data...")
    account = collect_own_account(user_id, token)
    username = (account.get("profile") or {}).get("username")
    print(f"  Account: @{username} | posts: {len(account.get('posts') or [])} | followers: {(account.get('profile') or {}).get('followers_count')}")
    if not account.get("insights_ok"):
        print(f"  Insights unavailable: {account.get('insights_error')}")

    print("  Checking public hashtag signals...")
    hashtag_results = []
    blocked_error = None
    for candidate in CANDIDATE_NICHES:
        result = probe_hashtag(user_id, token, candidate["hashtag"])
        hashtag_results.append(result)
        if result.get("ok"):
            print(f"  #{candidate['hashtag']}: avg engagement {result.get('avg_engagement')}")
        elif blocked_error is None:
            blocked_error = result.get("error")
            print(f"  Hashtag research blocked: {blocked_error}")
            break

    selected = select_niches(account, hashtag_results, max_posts=max_posts)
    report = {
        "researched_at": datetime.now(timezone.utc).isoformat(),
        "account": account,
        "hashtag_results": hashtag_results,
        "hashtag_research_ok": any(item.get("ok") for item in hashtag_results),
        "selected_niches": selected,
        "selected_count": len(selected),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RESEARCH_LOG.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUTPUT_DIR / "research_today.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"  Selected {len(selected)} niche(s) for today.")
    for item in selected:
        print(f"   - {item['niche']} (score {item['score']})")
    return report


if __name__ == "__main__":
    research_today()
