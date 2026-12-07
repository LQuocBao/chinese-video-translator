from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

TrackStyle = Literal["natural", "literal", "concise", "title_card"]


@dataclass(frozen=True)
class TranslationSegmentInput:
    segment_id: str
    text: str
    start_ms: int
    end_ms: int
    track_type: str


@dataclass(frozen=True)
class TranslationContextItem:
    text: str
    translated_text: str | None = None
    is_cross_episode: bool = False


@dataclass(frozen=True)
class GlossaryEntryInput:
    source_term: str
    target_term: str
    track_scope: str | None = None
    notes: str | None = None
    case_sensitive: bool = False


@dataclass(frozen=True)
class CharacterInput:
    name_source: str
    name_translated: str
    name_convention: str = "han_viet"
    preferred_pronouns: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class TranslationRequest:
    request_id: str
    source_language: str
    target_language: str
    segments: list[TranslationSegmentInput]
    context_before: list[TranslationContextItem] = field(default_factory=list)
    context_after: list[TranslationContextItem] = field(default_factory=list)
    glossary: list[GlossaryEntryInput] = field(default_factory=list)
    characters: list[CharacterInput] = field(default_factory=list)
    style: str = "natural"
    max_lines: int = 2
    max_chars_per_line: int = 42
    max_output_tokens: int = 4096


@dataclass(frozen=True)
class TranslatedSegmentOutput:
    segment_id: str
    translated_text: str


@dataclass(frozen=True)
class TranslationResponse:
    request_id: str
    provider_name: str
    model_name: str
    prompt_version: str
    translations: list[TranslatedSegmentOutput]
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderHealth:
    provider_name: str
    is_cloud: bool
    configured: bool
    available: bool
    status: Literal["ready", "not_configured", "unavailable"]
    model_name: str | None = None
    detail: str | None = None


class TranslationProvider(ABC):
    """Provider-neutral translation interface for cloud and local adapters."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Stable identifier such as 'gemini', 'groq', 'openai', 'deepseek', or 'local'."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @property
    @abstractmethod
    def is_cloud(self) -> bool:
        """True if text leaves the local machine to a third-party API."""

    @abstractmethod
    def health(self) -> ProviderHealth:
        """Check configuration and runtime reachability truthfully."""

    @abstractmethod
    def translate(self, request: TranslationRequest) -> TranslationResponse:
        """Translate a batch of segments and return validated 1-to-1 mappings."""
