from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

OCRProfile = Literal["fast", "balanced", "accurate"]
ROIMode = Literal["full_frame", "bottom_band", "custom"]

PROFILE_FPS: dict[OCRProfile, float] = {
    "fast": 0.5,  # 1 frame every 2 seconds
    "balanced": 1.0,  # 1 frame per second
    "accurate": 2.0,  # 2 frames per second
}


@dataclass(frozen=True)
class ROIBox:
    """Normalized [0..1] region of interest rectangle."""

    x: float = 0.0
    y: float = 0.0
    w: float = 1.0
    h: float = 1.0


@dataclass(frozen=True)
class OCROptions:
    profile: OCRProfile = "balanced"
    roi_mode: ROIMode = "full_frame"
    custom_roi: ROIBox | None = None
    min_confidence: float = 0.55
    language: str = "ch"


@dataclass(frozen=True)
class OCRDetection:
    text: str
    confidence: float
    polygon: list[list[float]]
    bbox: dict[str, float]  # {"x": ..., "y": ..., "w": ..., "h": ...}
    language_script: str = "zh"


@dataclass(frozen=True)
class SampledFrame:
    pts_ms: int
    path: Path


@dataclass(frozen=True)
class GroupedOCREvent:
    start_ms: int
    end_ms: int
    text: str
    confidence: float
    bbox: dict[str, float]
    is_static_watermark: bool = False
    observation_ids: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class OCRProvider(ABC):
    """Provider-neutral OCR interface (PaddleOCR lives in the isolated OCR worker)."""

    @abstractmethod
    def detect(self, frame_path: Path, options: OCROptions) -> list[OCRDetection]:
        """Detect and recognize text in a single frame image."""
