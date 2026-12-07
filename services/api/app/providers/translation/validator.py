from __future__ import annotations

import json
import re
from typing import Any

from fastapi import status

from app.core.errors import AppError
from app.providers.translation.base import TranslatedSegmentOutput, TranslationSegmentInput

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def extract_json_payload(raw_text: str) -> Any:
    """Parse JSON from provider text, stripping optional markdown code fences."""
    cleaned = _CODE_FENCE_RE.sub("", raw_text).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AppError(
            "PROVIDER_ERROR",
            f"Translation provider returned invalid JSON: {exc.msg}",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc


def validate_translation_batch_output(
    expected_segments: list[TranslationSegmentInput],
    raw_payload: Any,
) -> list[TranslatedSegmentOutput]:
    """Validate strict 1-to-1 segment_id mapping, catching missing, extra, or duplicate IDs."""
    items_raw: Any = raw_payload
    if isinstance(raw_payload, dict):
        items_raw = raw_payload.get("translations")

    if not isinstance(items_raw, list):
        raise AppError(
            "PROVIDER_ERROR",
            "Translation response must contain a 'translations' array.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    expected_ids = [seg.segment_id for seg in expected_segments]
    expected_set = set(expected_ids)
    mapped: dict[str, str] = {}
    extra_ids: list[str] = []
    duplicate_ids: list[str] = []

    for idx, item in enumerate(items_raw):
        if not isinstance(item, dict):
            raise AppError(
                "PROVIDER_ERROR",
                f"Translation item at index {idx} is not an object.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        seg_id = item.get("segment_id") or item.get("id")
        text = item.get("translated_text")
        if text is None:
            text = item.get("translation")

        if not isinstance(seg_id, str) or not seg_id.strip():
            raise AppError(
                "PROVIDER_ERROR",
                f"Translation item at index {idx} is missing a valid segment_id.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        if not isinstance(text, str):
            raise AppError(
                "PROVIDER_ERROR",
                f"Translation item '{seg_id}' has non-string translated_text.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        if seg_id not in expected_set:
            extra_ids.append(seg_id)
            continue
        if seg_id in mapped:
            duplicate_ids.append(seg_id)
            continue
        mapped[seg_id] = text.strip()

    missing_ids = [sid for sid in expected_ids if sid not in mapped]
    if missing_ids or extra_ids or duplicate_ids:
        raise AppError(
            "PROVIDER_ERROR",
            "Translation provider response failed segment_id integrity check.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details={
                "missing_ids": missing_ids,
                "extra_ids": extra_ids,
                "duplicate_ids": duplicate_ids,
            },
        )

    return [
        TranslatedSegmentOutput(segment_id=sid, translated_text=mapped[sid]) for sid in expected_ids
    ]
