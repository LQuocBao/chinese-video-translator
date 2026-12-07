from __future__ import annotations

import json

from app.providers.translation.base import TranslationRequest

PROMPT_VERSION = "v1"

_STYLE_GUIDES: dict[str, str] = {
    "natural": "Natural conversational Vietnamese suitable for spoken drama/video dialogue.",
    "literal": "Faithful, accurate Vietnamese preserving sentence structure closely.",
    "concise": "Concise Vietnamese optimized for fast-paced short-form video reading.",
    "title_card": "Short, punchy Vietnamese suitable for on-screen titles, signs, and captions.",
}


def build_translation_messages(request: TranslationRequest) -> tuple[str, str]:
    """Build (system_prompt, user_prompt) with glossary, characters, style, and bounded context."""
    style_desc = _STYLE_GUIDES.get(request.style, _STYLE_GUIDES["natural"])

    system_prompt = (
        "You are a professional Chinese-to-Vietnamese subtitle translator.\n"
        f"Style: {style_desc}\n"
        f"Subtitle limits: at most {request.max_lines} lines per entry, "
        f"at most {request.max_chars_per_line} characters per line.\n"
        "Rules:\n"
        "1. Translate every segment into natural Vietnamese; do NOT leave Chinese characters.\n"
        "2. Strictly follow the provided glossary and character name conventions.\n"
        "3. Return ONLY valid JSON matching: "
        '{"translations": [{"segment_id": "<exact id>", "translated_text": "<vietnamese>"}]}.\n'
        "4. Preserve every segment_id exactly once; never omit, merge, or invent IDs."
    )

    payload: dict[str, object] = {
        "request_id": request.request_id,
        "source_language": request.source_language,
        "target_language": request.target_language,
        "glossary": [
            {
                "source": g.source_term,
                "target": g.target_term,
                "notes": g.notes,
            }
            for g in request.glossary
        ],
        "characters": [
            {
                "source": c.name_source,
                "translated": c.name_translated,
                "convention": c.name_convention,
                "pronouns": c.preferred_pronouns,
                "notes": c.notes,
            }
            for c in request.characters
        ],
        "context_before": [
            {
                "source": c.text,
                "vietnamese": c.translated_text,
                "previous_episode": c.is_cross_episode,
            }
            for c in request.context_before
        ],
        "segments_to_translate": [
            {
                "segment_id": s.segment_id,
                "track_type": s.track_type,
                "start_ms": s.start_ms,
                "end_ms": s.end_ms,
                "text": s.text,
            }
            for s in request.segments
        ],
        "context_after": [{"source": c.text} for c in request.context_after],
    }
    user_prompt = json.dumps(payload, ensure_ascii=False)
    return system_prompt, user_prompt
