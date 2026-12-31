"""Generate one unique world-history trivia item as strict JSON."""

from __future__ import annotations

import json
import re
from typing import Any

from config import HISTORY_LOG, env, load_env

REQUIRED_KEYS = (
    "question",
    "options",
    "correct_answer",
    "fun_fact",
    "visual_keyword",
    "voiceover_script",
    "caption_with_hashtags",
)

TRIVIA_SCHEMA = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {
            "type": "object",
            "properties": {
                "A": {"type": "string"},
                "B": {"type": "string"},
                "C": {"type": "string"},
                "D": {"type": "string"},
            },
            "required": ["A", "B", "C", "D"],
        },
        "correct_answer": {"type": "string"},
        "fun_fact": {"type": "string"},
        "visual_keyword": {"type": "string"},
        "voiceover_script": {"type": "string"},
        "caption_with_hashtags": {"type": "string"},
    },
    "required": list(REQUIRED_KEYS),
}

FALLBACK_BANK = [
    {
        "question": "Which empire built Machu Picchu high in the Andes?",
        "options": {"A": "Aztec", "B": "Maya", "C": "Inca", "D": "Olmec"},
        "correct_answer": "C",
        "fun_fact": "The Inca raised Machu Picchu in the 15th century, then abandoned it before the Spanish reached the site.",
        "visual_keyword": "andean mountain ruins",
        "voiceover_script": "Which empire built Machu Picchu? A Aztec, B Maya, C Inca, D Olmec? [PAUSE] C, the Inca. They built it in the 1400s, then left it in the clouds.",
        "caption_with_hashtags": "Which empire built Machu Picchu high in the Andes?\n\nA) Aztec\nB) Maya\nC) Inca\nD) Olmec\n\nDrop A, B, C, or D before the reveal.\n\n#historytrivia #dailytrivia #chronoquiz #inca #machupicchu #worldhistory #trivia",
    },
    {
        "question": "Who was the first emperor of a unified China?",
        "options": {"A": "Kublai Khan", "B": "Qin Shi Huang", "C": "Sun Tzu", "D": "Wu Zetian"},
        "correct_answer": "B",
        "fun_fact": "Qin Shi Huang unified China in 221 BC and began the early Great Wall and the Terracotta Army.",
        "visual_keyword": "terracotta army statues",
        "voiceover_script": "Who first unified China? A Kublai Khan, B Qin Shi Huang, C Sun Tzu, D Wu Zetian? [PAUSE] B, Qin Shi Huang. He unified China in 221 BC.",
        "caption_with_hashtags": "Who was the first emperor of a unified China?\n\nA) Kublai Khan\nB) Qin Shi Huang\nC) Sun Tzu\nD) Wu Zetian\n\nComment A, B, C, or D.\n\n#historytrivia #dailytrivia #chronoquiz #ancientchina #terracottaarmy #worldhistory #trivia",
    },
    {
        "question": "Which queen ruled Egypt as the last active pharaoh?",
        "options": {"A": "Nefertiti", "B": "Hatshepsut", "C": "Cleopatra VII", "D": "Nefertari"},
        "correct_answer": "C",
        "fun_fact": "Cleopatra VII was the last active ruler of Ptolemaic Egypt before Rome annexed the kingdom in 30 BC.",
        "visual_keyword": "egyptian temple columns",
        "voiceover_script": "Who was Egypt's last active pharaoh? A Nefertiti, B Hatshepsut, C Cleopatra, D Nefertari? [PAUSE] C, Cleopatra. After her, Egypt became Roman.",
        "caption_with_hashtags": "Which queen ruled Egypt as the last active pharaoh?\n\nA) Nefertiti\nB) Hatshepsut\nC) Cleopatra VII\nD) Nefertari\n\nDrop your answer below.\n\n#historytrivia #dailytrivia #chronoquiz #cleopatra #ancientegypt #worldhistory #trivia",
    },
    {
        "question": "In which city was the Magna Carta sealed in 1215?",
        "options": {"A": "London", "B": "York", "C": "Canterbury", "D": "Runnymede"},
        "correct_answer": "D",
        "fun_fact": "King John sealed Magna Carta at Runnymede, a meadow by the Thames, after rebelling barons forced the concession.",
        "visual_keyword": "medieval english castle",
        "voiceover_script": "Where was Magna Carta sealed in 1215? A London, B York, C Canterbury, D Runnymede? [PAUSE] D, Runnymede. King John sealed it by the Thames.",
        "caption_with_hashtags": "In which city was the Magna Carta sealed in 1215?\n\nA) London\nB) York\nC) Canterbury\nD) Runnymede\n\nComment A, B, C, or D.\n\n#historytrivia #dailytrivia #chronoquiz #magnacarta #medievalhistory #worldhistory #trivia",
    },
    {
        "question": "Which civilization built the city of Tenochtitlan on a lake?",
        "options": {"A": "Inca", "B": "Aztec", "C": "Maya", "D": "Toltec"},
        "correct_answer": "B",
        "fun_fact": "The Aztec capital Tenochtitlan stood on Lake Texcoco and later became the heart of Mexico City.",
        "visual_keyword": "ancient mesoamerican pyramid",
        "voiceover_script": "Who built Tenochtitlan on a lake? A Inca, B Aztec, C Maya, D Toltec? [PAUSE] B, the Aztec. Their island capital became Mexico City.",
        "caption_with_hashtags": "Which civilization built the city of Tenochtitlan on a lake?\n\nA) Inca\nB) Aztec\nC) Maya\nD) Toltec\n\nDrop A, B, C, or D.\n\n#historytrivia #dailytrivia #chronoquiz #aztec #mesoamerica #worldhistory #trivia",
    },
]


def load_history() -> list[str]:
    if not HISTORY_LOG.exists():
        return []
    try:
        data = json.loads(HISTORY_LOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    questions = data.get("questions", [])
    return [str(item) for item in questions if str(item).strip()]


def save_history(question: str) -> None:
    questions = load_history()
    if question not in questions:
        questions.append(question)
    HISTORY_LOG.write_text(
        json.dumps({"questions": questions}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def validate_trivia(item: dict[str, Any], past_questions: list[str]) -> dict[str, Any]:
    missing = [key for key in REQUIRED_KEYS if key not in item]
    if missing:
        raise ValueError(f"Trivia JSON missing keys: {', '.join(missing)}")

    options = item["options"]
    if not isinstance(options, dict) or set(options) != {"A", "B", "C", "D"}:
        raise ValueError("options must be a dict with keys A, B, C, D")

    answer = str(item["correct_answer"]).strip().upper()
    if answer not in {"A", "B", "C", "D"}:
        raise ValueError("correct_answer must be A, B, C, or D")

    question = str(item["question"]).strip()
    if not question:
        raise ValueError("question is empty")
    if question.lower() in {q.lower() for q in past_questions}:
        raise ValueError("generated question repeats a past topic")

    keyword = " ".join(str(item["visual_keyword"]).split())
    word_count = len(keyword.split())
    if word_count < 2 or word_count > 4:
        raise ValueError("visual_keyword should be a short atmospheric search term")

    script = str(item["voiceover_script"]).strip()
    if "[PAUSE]" not in script:
        script = script.rstrip(".") + " [PAUSE] The answer is revealed next."

    return {
        "question": question,
        "options": {key: str(options[key]).strip() for key in ("A", "B", "C", "D")},
        "correct_answer": answer,
        "fun_fact": str(item["fun_fact"]).strip(),
        "visual_keyword": keyword,
        "voiceover_script": script,
        "caption_with_hashtags": str(item["caption_with_hashtags"]).strip(),
    }


def build_prompt(past_questions: list[str]) -> str:
    past_block = "\n".join(f"- {q}" for q in past_questions[-40:]) or "- none yet"
    return f"""
You write one unique world-history trivia item for a 15-second Instagram Reel.
Return JSON only.

Rules:
- Accurate, classroom-safe world history.
- Four distinct options A-D, one correct.
- fun_fact is one crisp engaging sentence.
- visual_keyword is a 2-3 word atmospheric stock-footage search term.
- voiceover_script must be speakable in 14-16 seconds max and follow:
  quick hook + question + options briefly + [PAUSE] + answer + fun fact.
  Put the token [PAUSE] where a 4-second silent think break belongs.
- caption_with_hashtags asks viewers to comment A, B, C, or D and includes history hashtags.
- Never repeat these past questions:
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
                    "response_json_schema": TRIVIA_SCHEMA,
                },
            )
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, dict):
                return parsed
            return _extract_json(response.text or "")
        except Exception as exc:  # try the next available flash model
            last_error = exc
    raise RuntimeError(f"Gemini trivia generation failed: {last_error}")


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
                    {"role": "system", "content": "Return only valid JSON for one trivia item."},
                    {"role": "user", "content": prompt},
                ],
            )
            return _extract_json(response.choices[0].message.content or "")
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"OpenAI trivia generation failed: {last_error}")


def generate_fallback(past_questions: list[str]) -> dict[str, Any]:
    used = {q.lower() for q in past_questions}
    for item in FALLBACK_BANK:
        if item["question"].lower() not in used:
            print("  No GEMINI_API_KEY or OPENAI_API_KEY found; using a local unique trivia item.")
            return dict(item)
    raise RuntimeError("Local trivia bank is exhausted and no AI API key is configured.")


def generate_trivia() -> dict[str, Any]:
    load_env()
    past_questions = load_history()
    prompt = build_prompt(past_questions)

    raw: dict[str, Any] | None = None
    if env("GEMINI_API_KEY"):
        print("  Trivia source: Gemini")
        raw = generate_with_gemini(prompt)
    elif env("OPENAI_API_KEY"):
        print("  Trivia source: OpenAI")
        raw = generate_with_openai(prompt)
    else:
        raw = generate_fallback(past_questions)

    trivia = validate_trivia(raw, past_questions)
    save_history(trivia["question"])
    return trivia


if __name__ == "__main__":
    item = generate_trivia()
    print(json.dumps(item, indent=2, ensure_ascii=False))
