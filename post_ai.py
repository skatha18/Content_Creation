"""Generate one unique faceless Reel script for a researched niche."""

from __future__ import annotations

import json
import re
from typing import Any

from config import POST_LOG, env, load_env

REQUIRED_KEYS = (
    "niche",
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

POST_SCHEMA = {
    "type": "object",
    "properties": {key: {"type": "string"} for key in REQUIRED_KEYS},
    "required": list(REQUIRED_KEYS),
}

FALLBACKS = {
    "practical psychology": {
        "hook": "Why do you open your phone with no reason at all?",
        "scene": "You unlock it, scroll, and forget what you meant to do.",
        "pattern_name": "Micro-escape",
        "mechanism": "A tiny hit of novelty lets your brain dodge a harder feeling for a few seconds.",
        "usable_move": "Before unlocking, name the feeling in one word.",
        "cover_text": "WHY DID I OPEN THIS?",
        "visual_keyword": "smartphone night",
        "voiceover_script": "Why do you open your phone with no reason at all? You unlock it, scroll, and forget the original task. This is a micro-escape. Novelty helps your brain dodge a harder feeling. Next time, name that feeling in one word before you unlock.",
        "caption_with_hashtags": "Why do you open your phone with no reason at all?\n\nThat reflex is a micro-escape.\n\nBefore you unlock, name the feeling in one word.\n\nSave this for later.\n\n#psychology #habits #focus #reels",
    },
    "money habits": {
        "hook": "Why does payday money disappear by Thursday?",
        "scene": "The balance looked fine on Friday. By midweek it feels thin.",
        "pattern_name": "Fresh cash fade",
        "mechanism": "A sudden jump in available money makes small spends feel cheaper than they are.",
        "usable_move": "Move a fixed amount out of checking the same day you get paid.",
        "cover_text": "WHERE DID IT GO?",
        "visual_keyword": "banknotes",
        "voiceover_script": "Why does payday money disappear by Thursday? The balance looked fine on Friday. By midweek it feels thin. This is fresh cash fade. Extra available money makes small spends feel cheap. Move a fixed amount out of checking the same day you get paid.",
        "caption_with_hashtags": "Why does payday money disappear by Thursday?\n\nThat leak is fresh cash fade.\n\nMove a fixed amount out of checking on payday.\n\nSave this for later.\n\n#moneyhabits #payday #savingmoney #reels",
    },
    "how things work": {
        "hook": "Why does a plane feel slower than it really is?",
        "scene": "You look out the window and the ground barely seems to move.",
        "pattern_name": "Scale illusion",
        "mechanism": "Faraway ground covers a huge distance, so the same speed looks tiny from above.",
        "usable_move": "Watch one landmark and count how fast it leaves the window.",
        "cover_text": "WHY SO SLOW?",
        "visual_keyword": "airplane wing",
        "voiceover_script": "Why does a plane feel slower than it really is? You look out the window and the ground barely seems to move. This is a scale illusion. Faraway ground hides huge distance. Watch one landmark and count how fast it leaves the window.",
        "caption_with_hashtags": "Why does a plane feel slower than it really is?\n\nThat is a scale illusion.\n\nWatch one landmark leave the window.\n\nSave this for later.\n\n#howthingswork #science #travel #reels",
    },
    "history moments": {
        "hook": "Why did a whole city vanish under ash in one day?",
        "scene": "In 79 AD, people in Pompeii were still going about ordinary work.",
        "pattern_name": "Buried city",
        "mechanism": "Mount Vesuvius covered Pompeii in ash and pumice, freezing a Roman town in place.",
        "usable_move": "Remember the date: 79 AD, Pompeii, Vesuvius.",
        "cover_text": "A CITY VANISHED",
        "visual_keyword": "pompeii ruins stone",
        "voiceover_script": "Why did a whole city vanish under ash in one day? In 79 AD, Pompeii was still living an ordinary morning. Mount Vesuvius buried it in ash and pumice. Remember the date: 79 AD, Pompeii, Vesuvius.",
        "caption_with_hashtags": "Why did a whole city vanish under ash in one day?\n\nPompeii, 79 AD, Mount Vesuvius.\n\nSave this for later.\n\n#history #pompeii #ancientrome #reels",
    },
    "science surprises": {
        "hook": "Why does metal feel colder than wood in the same room?",
        "scene": "Both objects sat there all day, yet one shocks your hand.",
        "pattern_name": "Heat thief",
        "mechanism": "Metal pulls heat out of your skin faster, so your nerves read it as colder.",
        "usable_move": "Touch both and notice the speed of the chill, not just the temperature.",
        "cover_text": "SAME ROOM. COLDER?",
        "visual_keyword": "metal wood table",
        "voiceover_script": "Why does metal feel colder than wood in the same room? Both sat there all day, yet one shocks your hand. Metal is a heat thief. It pulls warmth from your skin faster. Notice the speed of the chill, not just the temperature.",
        "caption_with_hashtags": "Why does metal feel colder than wood in the same room?\n\nMetal steals heat from your skin faster.\n\nSave this for later.\n\n#sciencefacts #physics #everyday science #reels",
    },
    "career scripts": {
        "hook": "Why do you freeze when someone asks for a quick update?",
        "scene": "You know the work, then the sentence disappears.",
        "pattern_name": "Blank update",
        "mechanism": "Without a tiny structure, your brain searches the whole project at once.",
        "usable_move": "Answer in three beats: done, next, blocked.",
        "cover_text": "NEED AN UPDATE?",
        "visual_keyword": "office notebook desk",
        "voiceover_script": "Why do you freeze when someone asks for a quick update? You know the work, then the sentence disappears. This is a blank update. Your brain searches the whole project at once. Answer in three beats: done, next, blocked.",
        "caption_with_hashtags": "Why do you freeze when someone asks for a quick update?\n\nUse three beats: done, next, blocked.\n\nSave this for later.\n\n#career #communication #worktips #reels",
    },
    "geography mysteries": {
        "hook": "Why is Africa split by a giant desert and still one continent?",
        "scene": "The Sahara looks like a wall across the top of the map.",
        "pattern_name": "Desert divide",
        "mechanism": "The Sahara is a climate barrier, not a continental edge, so cultures grew on different sides of one landmass.",
        "usable_move": "Look at a map and trace the Sahara as a belt, not a border.",
        "cover_text": "WHY THIS DESERT?",
        "visual_keyword": "sahara desert dunes",
        "voiceover_script": "Why is Africa split by a giant desert and still one continent? The Sahara looks like a wall across the map. It is a climate barrier, not a continental edge. Trace it as a belt, not a border.",
        "caption_with_hashtags": "Why is Africa split by a giant desert and still one continent?\n\nThe Sahara is a climate barrier, not a border.\n\nSave this for later.\n\n#geography #maps #africa #reels",
    },
    "myth vs fact": {
        "hook": "Do we really use only 10 percent of our brains?",
        "scene": "The line shows up in movies, ads, and pep talks.",
        "pattern_name": "Ten percent myth",
        "mechanism": "Brain scans show we use far more than 10 percent, even at rest.",
        "usable_move": "If a claim sounds cinematic, check whether scans actually support it.",
        "cover_text": "ONLY 10 PERCENT?",
        "visual_keyword": "brain scan medical",
        "voiceover_script": "Do we really use only 10 percent of our brains? The line shows up in movies and pep talks. Brain scans show we use far more than that, even at rest. If a claim sounds cinematic, check whether scans support it.",
        "caption_with_hashtags": "Do we really use only 10 percent of our brains?\n\nFact: scans show far more than 10 percent in use.\n\nSave this for later.\n\n#mythvsfact #science #brain #reels",
    },
    "productivity cues": {
        "hook": "Why can you work for hours once you finally start?",
        "scene": "The first ten minutes feel impossible. Then the task carries you.",
        "pattern_name": "Start friction",
        "mechanism": "Beginning costs more attention than continuing, so the hardest part is the doorway.",
        "usable_move": "Start a two-minute version before you negotiate with yourself.",
        "cover_text": "WHY CAN'T I START?",
        "visual_keyword": "laptop morning desk",
        "voiceover_script": "Why can you work for hours once you finally start? The first ten minutes feel impossible. Then the task carries you. This is start friction. Beginning costs more than continuing. Start a two-minute version first.",
        "caption_with_hashtags": "Why can you work for hours once you finally start?\n\nThat wall is start friction.\n\nBegin with a two-minute version.\n\nSave this for later.\n\n#productivity #focus #habits #reels",
    },
    "relationship patterns": {
        "hook": "Why do you check their profile after they go quiet?",
        "scene": "No new message, so you look for a clue in old posts.",
        "pattern_name": "Signal hunt",
        "mechanism": "Uncertainty feels unsafe, so your brain searches for any scrap of information.",
        "usable_move": "Close the app and send one clear question, or none.",
        "cover_text": "WHY ARE YOU CHECKING?",
        "visual_keyword": "night phone glow",
        "voiceover_script": "Why do you check their profile after they go quiet? No new message, so you look for a clue. This is a signal hunt. Uncertainty feels unsafe, so your brain searches for scraps. Close the app and send one clear question, or none.",
        "caption_with_hashtags": "Why do you check their profile after they go quiet?\n\nThat is a signal hunt.\n\nClose the app and send one clear question, or none.\n\nSave this for later.\n\n#relationships #overthinking #psychology #reels",
    },
}


def load_history() -> list[str]:
    if not POST_LOG.exists():
        return []
    try:
        data = json.loads(POST_LOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return [str(item) for item in data.get("hooks", []) if str(item).strip()]


def save_history(hook: str) -> None:
    hooks = load_history()
    if hook not in hooks:
        hooks.append(hook)
    POST_LOG.write_text(json.dumps({"hooks": hooks}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def validate_post(item: dict[str, Any], niche: str, past_hooks: list[str]) -> dict[str, Any]:
    missing = [key for key in REQUIRED_KEYS if key not in item]
    if missing:
        raise ValueError(f"Post JSON missing keys: {', '.join(missing)}")
    cleaned = {key: str(item[key]).strip() for key in REQUIRED_KEYS}
    cleaned["niche"] = niche
    if cleaned["hook"].lower() in {hook.lower() for hook in past_hooks}:
        raise ValueError("generated hook repeats a past post")
    keyword = " ".join(cleaned["visual_keyword"].split())
    if not 2 <= len(keyword.split()) <= 4:
        raise ValueError("visual_keyword should be a short search term")
    cleaned["visual_keyword"] = keyword
    return cleaned


def build_prompt(niche: str, past_hooks: list[str]) -> str:
    past_block = "\n".join(f"- {hook}" for hook in past_hooks[-40:]) or "- none yet"
    return f"""
Write one unique faceless Instagram Reel for the niche: {niche}.
Return JSON only.

Rules:
- One idea only.
- hook opens a curiosity gap and does not give the answer away.
- scene is one familiar moment.
- pattern_name is a short label.
- mechanism is one crisp sentence.
- usable_move is one concrete takeaway.
- cover_text is 2-4 words, all caps.
- visual_keyword is a 2-3 word atmospheric search term.
- voiceover_script is speakable in 18-22 seconds.
- caption_with_hashtags asks for a save and includes niche hashtags.
- No face, no diagnosis, no medical claims.
- Never repeat these past hooks:
{past_block}
""".strip()


def generate_with_gemini(prompt: str) -> dict[str, Any]:
    from google import genai

    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    last_error: Exception | None = None
    for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={"response_mime_type": "application/json", "response_json_schema": POST_SCHEMA},
            )
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, dict):
                return parsed
            return _extract_json(response.text or "")
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Gemini post generation failed: {last_error}")


def generate_with_openai(prompt: str) -> dict[str, Any]:
    from openai import OpenAI

    client = OpenAI(api_key=env("OPENAI_API_KEY"))
    last_error: Exception | None = None
    for model in ("gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"):
        try:
            response = client.chat.completions.create(
                model=model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "Return only valid JSON for one faceless Reel."},
                    {"role": "user", "content": prompt},
                ],
            )
            return _extract_json(response.choices[0].message.content or "")
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"OpenAI post generation failed: {last_error}")


def generate_fallback(niche: str, past_hooks: list[str]) -> dict[str, Any]:
    item = dict(FALLBACKS.get(niche) or FALLBACKS["practical psychology"])
    item["niche"] = niche
    if item["hook"].lower() in {hook.lower() for hook in past_hooks}:
        item["hook"] = f"{item['hook']} ({niche})"
    print(f"  No AI key found; using a local script for {niche}.")
    return item


def generate_post(niche: str) -> dict[str, Any]:
    load_env()
    past_hooks = load_history()
    prompt = build_prompt(niche, past_hooks)
    if env("GEMINI_API_KEY"):
        print(f"  Script source: Gemini ({niche})")
        raw = generate_with_gemini(prompt)
    elif env("OPENAI_API_KEY"):
        print(f"  Script source: OpenAI ({niche})")
        raw = generate_with_openai(prompt)
    else:
        raw = generate_fallback(niche, past_hooks)
    post = validate_post(raw, niche, past_hooks)
    save_history(post["hook"])
    return post
