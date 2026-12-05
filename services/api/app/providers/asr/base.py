from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ASROptions:
    language: str | None = "zh"
    model_name: str = "medium"
    compute_type: str = "int8_float16"
    vad_filter: bool = True
    condition_on_previous_text: bool = False
    initial_prompt: str | None = None
    no_speech_threshold: float = 0.6
    avg_logprob_threshold: float = -1.0
    opencc_mode: str | None = None  # e.g. "t2s", "s2t", or None


@dataclass(frozen=True)
class ASRSegment:
    start_ms: int
    end_ms: int
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    confidence: float | None = None
    chunk_index: int = 0
    flags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ASRResult:
    provider_name: str
    model_name: str
    compute_type: str
    device: str
    language: str | None
    duration_ms: int
    segments: list[ASRSegment]
    raw_payload: dict[str, Any] = field(default_factory=dict)


class ASRProvider(ABC):
    """Provider-neutral ASR interface (faster-whisper lives in the isolated ASR worker)."""

    @abstractmethod
    def transcribe(self, audio_path: Path, options: ASROptions) -> ASRResult:
        """Transcribe an audio chunk and return normalized segments."""
