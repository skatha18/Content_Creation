"""Generate one unique PatternNote psychology Reel as strict JSON."""

from __future__ import annotations

import json
import re
from typing import Any

from config import PATTERN_LOG, env, load_env

REQUIRED_KEYS = (
    "hook",
    "scene",
    "pattern_name",
    "mechanism",
    "usable_move",
    "cover_text",
    "visual_keyword",
    "voiceover_script",
    "caption_with_hashtags",
)

PATTERN_SCHEMA = {
    "type": "object",
    "properties": {key: {"type": "string"} for key in REQUIRED_KEYS},
    "required": list(REQUIRED_KEYS),
}

FALLBACK_BANK = [
    {
        "hook": "The argument is over. So why are you still in it?",
        "scene": "Hours later, you are still rewriting what you should have said.",
        "pattern_name": "Replay loop",
        "mechanism": "Your brain reopens unfinished social moments to search for a safer ending.",
        "usable_move": "Say the leftover sentence once, then close the file out loud.",
        "cover_text": "STILL REPLAYING IT?",
        "visual_keyword": "foggy bathroom mirror",
        "voiceover_script": "The argument is over. So why are you still in it? Hours later, you are still rewriting the perfect reply. This is a replay loop. Your brain reopens the moment to find a safer ending. Next time, say the leftover sentence once, then close it out loud.",
        "caption_with_hashtags": "The argument is over. So why are you still in it?\n\nThat late replay has a name: a replay loop. Your brain is hunting for a safer ending.\n\nNext time, say the leftover sentence once, then close it out loud.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #overthinking #selfawareness #mindset #habits #reels",
    },
    {
        "hook": "Why do you open your phone with no reason at all?",
        "scene": "You unlock it, scroll, and forget what you meant to do.",
        "pattern_name": "Micro-escape",
        "mechanism": "A tiny hit of novelty lets your brain dodge a harder feeling for a few seconds.",
        "usable_move": "Before unlocking, name the feeling in one word.",
        "cover_text": "WHY DID I OPEN THIS?",
        "visual_keyword": "phone glowing dark",
        "voiceover_script": "Why do you open your phone with no reason at all? You unlock it, scroll, and forget the original task. This is a micro-escape. Novelty helps your brain dodge a harder feeling. Next time, name that feeling in one word before you unlock.",
        "caption_with_hashtags": "Why do you open your phone with no reason at all?\n\nThat reflex is a micro-escape. Novelty lets your brain dodge a harder feeling.\n\nBefore you unlock, name the feeling in one word.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #doomscrolling #habits #focus #selfawareness #reels",
    },
    {
        "hook": "Why does a simple text sit unanswered for hours?",
        "scene": "You saw it, meant to reply, and then the day swallowed it.",
        "pattern_name": "Reply debt",
        "mechanism": "The longer a small task waits, the heavier it feels, so your brain keeps avoiding it.",
        "usable_move": "Send a one-line reply before you write the perfect one.",
        "cover_text": "STILL HAVEN'T REPLIED?",
        "visual_keyword": "unread phone message",
        "voiceover_script": "Why does a simple text sit unanswered for hours? You saw it, meant to reply, then the day swallowed it. This is reply debt. The longer it waits, the heavier it feels. Send a one-line reply before you write the perfect one.",
        "caption_with_hashtags": "Why does a simple text sit unanswered for hours?\n\nThat stall is reply debt. Delay makes a small task feel heavier.\n\nSend a one-line reply before you write the perfect one.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #procrastination #habits #communication #selfawareness #reels",
    },
    {
        "hook": "Why do you buy the thing and still feel nothing?",
        "scene": "The package arrives, the rush fades, and the wanting comes back.",
        "pattern_name": "Arrival drop",
        "mechanism": "Your brain rewards the chase more than the object, so the high ends at delivery.",
        "usable_move": "Wait one night before buying anything you do not need today.",
        "cover_text": "WHY THE RUSH DIED",
        "visual_keyword": "unopened delivery box",
        "voiceover_script": "Why do you buy the thing and still feel nothing? The package arrives, the rush fades, and the wanting comes back. This is an arrival drop. Your brain rewards the chase more than the object. Wait one night before buying anything you do not need today.",
        "caption_with_hashtags": "Why do you buy the thing and still feel nothing?\n\nThat crash is an arrival drop. The chase pays more than the object.\n\nWait one night before buying anything you do not need today.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #dopamine #habits #moneyhabits #selfawareness #reels",
    },
    {
        "hook": "Why do you say yes, then resent the plan?",
        "scene": "You agreed in the moment, and the dread showed up later.",
        "pattern_name": "Borrowed yes",
        "mechanism": "In the moment, avoiding awkwardness feels cheaper than protecting your later time.",
        "usable_move": "Use one line: let me check and get back to you.",
        "cover_text": "WHY DID I SAY YES?",
        "visual_keyword": "calendar notebook desk",
        "voiceover_script": "Why do you say yes, then resent the plan? You agreed in the moment, and the dread showed up later. This is a borrowed yes. Avoiding awkwardness felt cheaper than protecting your time. Next time say: let me check and get back to you.",
        "caption_with_hashtags": "Why do you say yes, then resent the plan?\n\nThat is a borrowed yes. Avoiding awkwardness felt cheaper than protecting your time.\n\nUse one line: let me check and get back to you.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #boundaries #peoplepleasing #habits #selfawareness #reels",
    },
    {
        "hook": "Why do you start strong, then vanish by Wednesday?",
        "scene": "Monday felt clean. By midweek the plan is already gone.",
        "pattern_name": "Fresh-start fade",
        "mechanism": "A new start gives motivation, but the habit still needs a tiny repeatable cue.",
        "usable_move": "Shrink the habit until it takes less than two minutes.",
        "cover_text": "GONE BY WEDNESDAY?",
        "visual_keyword": "empty morning desk",
        "voiceover_script": "Why do you start strong, then vanish by Wednesday? Monday felt clean. By midweek the plan is gone. This is fresh-start fade. Motivation is not a cue. Shrink the habit until it takes less than two minutes.",
        "caption_with_hashtags": "Why do you start strong, then vanish by Wednesday?\n\nThat drop is fresh-start fade. Motivation is not a cue.\n\nShrink the habit until it takes less than two minutes.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #habits #discipline #selfimprovement #selfawareness #reels",
    },
    {
        "hook": "Why do you check their profile after they go quiet?",
        "scene": "No new message, so you look for a clue in old posts.",
        "pattern_name": "Signal hunt",
        "mechanism": "Uncertainty feels unsafe, so your brain searches for any scrap of information.",
        "usable_move": "Close the app and send one clear question, or none.",
        "cover_text": "WHY ARE YOU CHECKING?",
        "visual_keyword": "night phone glow",
        "voiceover_script": "Why do you check their profile after they go quiet? No new message, so you look for a clue. This is a signal hunt. Uncertainty feels unsafe, so your brain searches for scraps. Close the app and send one clear question, or none.",
        "caption_with_hashtags": "Why do you check their profile after they go quiet?\n\nThat is a signal hunt. Uncertainty feels unsafe, so the brain searches for clues.\n\nClose the app and send one clear question, or none.\n\nSave this for the next time it happens.\n\n#patternnote #psychology #overthinking #relationships #habits #selfawareness #reels",
    },
]


def load_history() -> list[str]:
    if not PATTERN_LOG.exists():
        return []
    try:
        data = json.loads(PATTERN_LOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    hooks = data.get("hooks", [])
    return [str(item) for item in hooks if str(item).strip()]


def save_history(hook: str) -> None:
    hooks = load_history()
    if hook not in hooks:
        hooks.append(hook)
    PATTERN_LOG.write_text(
        json.dumps({"hooks": hooks}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def validate_pattern(item: dict[str, Any], past_hooks: list[str]) -> dict[str, Any]:
    missing = [key for key in REQUIRED_KEYS if key not in item]
    if missing:
        raise ValueError(f"Pattern JSON missing keys: {', '.join(missing)}")

    cleaned = {key: str(item[key]).strip() for key in REQUIRED_KEYS}
    if not cleaned["hook"]:
        raise ValueError("hook is empty")
    if cleaned["hook"].lower() in {hook.lower() for hook in past_hooks}:
        raise ValueError("generated hook repeats a past post")

    keyword = " ".join(cleaned["visual_keyword"].split())
    word_count = len(keyword.split())
    if word_count < 2 or word_count > 4:
        raise ValueError("visual_keyword should be a short atmospheric search term")
    cleaned["visual_keyword"] = keyword

    banned = ("narcissist", "diagnose", "disorder", "therapy will", "high vibe")
    blob = " ".join(cleaned.values()).lower()
    if any(term in blob for term in banned):
        raise ValueError("pattern copy includes a banned clinical or vague claim")
    return cleaned


def build_prompt(past_hooks: list[str]) -> str:
    past_block = "\n".join(f"- {hook}" for hook in past_hooks[-40:]) or "- none yet"
    return f"""
You write one unique PatternNote Instagram Reel about practical psychology.
Return JSON only.

Brand promise: explain one everyday behavior in about 20 seconds, name the pattern, and give one move the viewer can use the same day.

Rules:
- One behavior only. No listicles.
- hook opens a curiosity gap and does not give the answer away.
- scene is one familiar lived moment.
- pattern_name is a short plain-language label.
- mechanism is one crisp sentence.
- usable_move is one concrete action, not a quote.
- cover_text is 2-4 words, all caps.
- visual_keyword is a 2-3 word faceless atmospheric search term.
- voiceover_script is speakable in 18-22 seconds: hook, scene, pattern, mechanism, move.
- caption_with_hashtags asks for a save and includes psychology hashtags.
- No face, no diagnosis, no medical claims, no narcissist labeling.
- Never repeat these past hooks:
{past_block}
""".strip()


def generate_with_gemini(prompt: str) -> dict[str, Any]:
    from google import genai

    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    models = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest")
    last_error: Exception | None = None
    for model in models:
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_json_schema": PATTERN_SCHEMA,
                },
            )
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, dict):
                return parsed
            return _extract_json(response.text or "")
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Gemini pattern generation failed: {last_error}")


def generate_with_openai(prompt: str) -> dict[str, Any]:
    from openai import OpenAI

    client = OpenAI(api_key=env("OPENAI_API_KEY"))
    models = ("gpt-4o-mini", "gpt-4.1-mini", "gpt-4o")
    last_error: Exception | None = None
    for model in models:
        try:
            response = client.chat.completions.create(
                model=model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "Return only valid JSON for one PatternNote Reel."},
                    {"role": "user", "content": prompt},
                ],
            )
            return _extract_json(response.choices[0].message.content or "")
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"OpenAI pattern generation failed: {last_error}")


def generate_fallback(past_hooks: list[str]) -> dict[str, Any]:
    used = {hook.lower() for hook in past_hooks}
    for item in FALLBACK_BANK:
        if item["hook"].lower() not in used:
            print("  No GEMINI_API_KEY or OPENAI_API_KEY found; using a local unique PatternNote item.")
            return dict(item)
    raise RuntimeError("Local PatternNote bank is exhausted and no AI API key is configured.")


def generate_pattern() -> dict[str, Any]:
    load_env()
    past_hooks = load_history()
    prompt = build_prompt(past_hooks)

    if env("GEMINI_API_KEY"):
        print("  Pattern source: Gemini")
        raw = generate_with_gemini(prompt)
    elif env("OPENAI_API_KEY"):
        print("  Pattern source: OpenAI")
        raw = generate_with_openai(prompt)
    else:
        raw = generate_fallback(past_hooks)

    pattern = validate_pattern(raw, past_hooks)
    save_history(pattern["hook"])
    return pattern


if __name__ == "__main__":
    item = generate_pattern()
    print(json.dumps(item, indent=2, ensure_ascii=False))
