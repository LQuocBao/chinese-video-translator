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


class OpenAICompatibleTranslationProvider(TranslationProvider):
    """OpenAI-compatible adapter for Groq, OpenAI, DeepSeek, and local Ollama servers."""

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        is_cloud: bool = True,
        timeout_s: float = 90.0,
    ) -> None:
        self._name = name
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._is_cloud = is_cloud
        self._timeout_s = timeout_s

    @property
    def provider_name(self) -> str:
        return self._name

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_cloud(self) -> bool:
        return self._is_cloud

    def health(self) -> ProviderHealth:
        if self._is_cloud:
            if not self._api_key:
                return ProviderHealth(
                    provider_name=self._name,
                    is_cloud=True,
                    configured=False,
                    available=False,
                    status="not_configured",
                    model_name=self._model,
                    detail=f"{self._name.upper()} API key is not configured.",
                )
            return ProviderHealth(
                provider_name=self._name,
                is_cloud=True,
                configured=True,
                available=True,
                status="ready",
                model_name=self._model,
                detail="Configured with backend API key.",
            )

        # Local inference server (e.g. Ollama): probe reachability truthfully
        if not self._base_url or not self._model:
            return ProviderHealth(
                provider_name=self._name,
                is_cloud=False,
                configured=False,
                available=False,
                status="not_configured",
                model_name=self._model or None,
                detail="Local translation base URL or model is not configured.",
            )
        try:
            resp = httpx.get(f"{self._base_url}/models", timeout=2.0)
            if resp.status_code < 400:
                return ProviderHealth(
                    provider_name=self._name,
                    is_cloud=False,
                    configured=True,
                    available=True,
                    status="ready",
                    model_name=self._model,
                    detail="Local inference server reachable.",
                )
            return ProviderHealth(
                provider_name=self._name,
                is_cloud=False,
                configured=True,
                available=False,
                status="unavailable",
                model_name=self._model,
                detail=f"Local server returned HTTP {resp.status_code}.",
            )
        except httpx.HTTPError:
            return ProviderHealth(
                provider_name=self._name,
                is_cloud=False,
                configured=True,
                available=False,
                status="unavailable",
                model_name=self._model,
                detail="Local inference server (Ollama) is not running or unreachable.",
            )

    def translate(self, request: TranslationRequest) -> TranslationResponse:
        if self._is_cloud and not self._api_key:
            raise AppError(
                "PROVIDER_NOT_CONFIGURED",
                f"Translation provider '{self._name}' API key is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not self._base_url or not self._model:
            raise AppError(
                "PROVIDER_NOT_CONFIGURED",
                f"Translation provider '{self._name}' is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        system_prompt, user_prompt = build_translation_messages(request)
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        body: dict[str, Any] = {
            "model": self._model,
            "temperature": 0.2,
            "max_tokens": request.max_output_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = httpx.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=body,
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "PROVIDER_ERROR",
                f"Provider '{self._name}' request failed: {type(exc).__name__}",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if resp.status_code >= 400:
            raise AppError(
                "PROVIDER_ERROR",
                f"Provider '{self._name}' returned HTTP {resp.status_code}.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        data = resp.json()
        try:
            content = str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise AppError(
                "PROVIDER_ERROR",
                f"Unexpected response structure from '{self._name}'.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        parsed = extract_json_payload(content)
        validated = validate_translation_batch_output(request.segments, parsed)
        return TranslationResponse(
            request_id=request.request_id,
            provider_name=self._name,
            model_name=self._model,
            prompt_version=PROMPT_VERSION,
            translations=validated,
            raw_payload={"usage": data.get("usage", {})},
        )
