from __future__ import annotations

from typing import Any

import httpx
from fastapi import status

from app.core.errors import AppError
from app.providers.translation.base import (
    ProviderHealth,
    TranslationProvider,
    TranslationRequest,
    TranslationResponse,
)
from app.providers.translation.prompt import PROMPT_VERSION, build_translation_messages
from app.providers.translation.validator import (
    extract_json_payload,
    validate_translation_batch_output,
)


class GeminiTranslationProvider(TranslationProvider):
    """Google Gemini API translation adapter (free-tier friendly, backend-only key)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout_s: float = 60.0,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "gemini-2.5-flash"
        self._timeout_s = timeout_s

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_cloud(self) -> bool:
        return True

    def health(self) -> ProviderHealth:
        if not self._api_key:
            return ProviderHealth(
                provider_name=self.provider_name,
                is_cloud=True,
                configured=False,
                available=False,
                status="not_configured",
                model_name=self._model,
                detail="GEMINI_API_KEY is not configured.",
            )
        return ProviderHealth(
            provider_name=self.provider_name,
            is_cloud=True,
            configured=True,
            available=True,
            status="ready",
            model_name=self._model,
            detail="Configured with backend API key.",
        )

    def translate(self, request: TranslationRequest) -> TranslationResponse:
        if not self._api_key:
            raise AppError(
                "PROVIDER_NOT_CONFIGURED",
                "Gemini API key is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        system_prompt, user_prompt = build_translation_messages(request)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        )
        body: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": request.max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        try:
            resp = httpx.post(
                url,
                params={"key": self._api_key},
                json=body,
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "PROVIDER_ERROR",
                f"Gemini request failed: {type(exc).__name__}",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if resp.status_code >= 400:
            raise AppError(
                "PROVIDER_ERROR",
                f"Gemini returned HTTP {resp.status_code}.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        data = resp.json()
        try:
            text_out = str(data["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise AppError(
                "PROVIDER_ERROR",
                "Unexpected Gemini response structure.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        parsed = extract_json_payload(text_out)
        validated = validate_translation_batch_output(request.segments, parsed)
        return TranslationResponse(
            request_id=request.request_id,
            provider_name=self.provider_name,
            model_name=self._model,
            prompt_version=PROMPT_VERSION,
            translations=validated,
            raw_payload={"usageMetadata": data.get("usageMetadata", {})},
        )
